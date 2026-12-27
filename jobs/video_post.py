"""Post the world market video (jobs/market_video.py) to the Facebook Page as a
Reel and a Story, to TikTok, to YouTube (a Short) and to Instagram (a Reel and a
Story: ig_reel / ig_story, jobs/ig_post.py; repeat marks in Redis).

Run by .github/workflows/market_post.yml right after the 08:00 post: it uses the
pieces that post saved (--parts), so it makes no second AI request for the text.
Without them (e.g. the post was already up) it builds them itself.

Repeat check, before the video is made (each destination on its own):
  - Reel: its description has the post's date line ("🌐 <series> | ปิดตลาด
    <date>"), so the Page's recent reels show whether it is up.
  - Story: goes up only together with its Reel (a Story has no text to check),
    so the Sunday / Monday runs post neither. --only story posts it alone.
  - TikTok: a mark in Upstash Redis, written once TikTok accepted the video
    (jobs/tiktok_post.py).
  - YouTube: the same kind of mark, written once YouTube has the video
    (jobs/youtube_post.py).
A destination whose settings are empty is skipped. Nothing is posted when there
is no voice-over (the TTS quota is used up), so the next run tries again, unless
--allow-silent: then the video goes up without sound.

A Story may be at most 60 seconds: the full video when it fits, else its short
version (title, US and closing slide). publish() measures the file right before the
upload (every video job posts through it); one that is still too long is played up to
STORY_SPEED_MAX times faster to fit, for the Story only.

Usage:
    python -m jobs.video_post                     # make the video, post it everywhere it isn't yet
    python -m jobs.video_post --dry-run           # only make the video (out/video/)
    python -m jobs.video_post --parts FILE        # the pieces market_post --save-parts wrote
    python -m jobs.video_post --force             # post even where it is already up
    python -m jobs.video_post --only instagram    # a comma list of reel / story / tiktok / youtube /
                                                  # ig_reel / ig_story or platforms (facebook, instagram, ...)
    python -m jobs.video_post --mode weekly       # daily / weekly instead of by the day
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

import requests

from . import affiliate, config, market_post as mp, market_video as mv, redis_store, tiktok_post as tt
from . import ig_post as ig, youtube_post as yt
from .fb_post import GRAPH_URL, _error

RUPLOAD_URL = "https://rupload.facebook.com/video-upload/" + GRAPH_URL.rsplit("/", 1)[-1]
_NAMES = {"reel": "Reel", "story": "Story", "tiktok": "TikTok", "youtube": "YouTube",
          "ig_reel": "Instagram Reel", "ig_story": "Instagram Story"}
DESTINATIONS = ["reel", "story", "tiktok", "youtube", "ig_reel", "ig_story"]
STORY_SPEED_MAX = 1.3   # a longer video is played at most this much faster for the Story (77 s fits)
# platform name (as in POST_PLATFORMS) -> its video destinations; Threads has no video post
_PLATFORMS = {"facebook": ["reel", "story"], "instagram": ["ig_reel", "ig_story"], "ig": ["ig_reel", "ig_story"],
              "tiktok": ["tiktok"], "youtube": ["youtube"], "threads": []}


def pick(only: Optional[str]) -> List[str]:
    """The destinations of a comma list of destinations / platforms (empty: all of them)."""
    names = [n.strip().lower() for n in (only or "").split(",") if n.strip()]
    if not names:
        return list(DESTINATIONS)
    got = set()
    for n in names:
        if n in DESTINATIONS:
            got.add(n)
        elif n in _PLATFORMS:
            got.update(_PLATFORMS[n])
        else:
            raise ValueError("unknown destination \"{}\" (use {} or {})".format(
                n, ", ".join(DESTINATIONS), ", ".join(_PLATFORMS)))
    return [d for d in DESTINATIONS if d in got]


def _token() -> str:
    return config.FACEBOOK_PAGE_ACCESS_TOKEN


# --- Facebook ----------------------------------------------------------------
def reel_up(date_line: str) -> Optional[str]:
    """Id of a recent Reel of the Page whose description has date_line, else None.
    Raises on an API error (then nothing is posted)."""
    r = requests.get("{}/{}/video_reels".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                     params={"fields": "description,created_time", "limit": 10,
                             "access_token": _token()}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError("reading the Page's reels failed: " + _error(r))
    for v in r.json().get("data") or []:
        if date_line in (v.get("description") or ""):
            return v.get("id")
    return None


def _upload(edge: str, path: Path, **finish) -> dict:
    """Start an upload on the Page's `edge` (video_reels / video_stories), send the
    file, finish it with `finish`; the finish answer plus "video_id". Raises when it fails."""
    r = requests.post("{}/{}/{}".format(GRAPH_URL, config.FACEBOOK_PAGE_ID, edge),
                      data={"upload_phase": "start", "access_token": _token()}, timeout=60)
    video_id = (r.json() if r.status_code == 200 else {}).get("video_id")
    if not video_id:
        raise RuntimeError("Facebook refused to start the upload: " + _error(r))
    data = path.read_bytes()
    url = r.json().get("upload_url") or "{}/{}".format(RUPLOAD_URL, video_id)
    up = requests.post(url, data=data, timeout=600, headers={
        "Authorization": "OAuth " + _token(), "offset": "0", "file_size": str(len(data))})
    if up.status_code != 200 or not (up.json() or {}).get("success"):
        raise RuntimeError("the video upload failed: " + _error(up))
    r = requests.post("{}/{}/{}".format(GRAPH_URL, config.FACEBOOK_PAGE_ID, edge),
                      data=dict(finish, upload_phase="finish", video_id=video_id,
                                access_token=_token()), timeout=120)
    got = r.json() if r.status_code == 200 else {}
    if not got.get("success"):
        raise RuntimeError("Facebook refused to publish it: " + _error(r))
    got["video_id"] = video_id
    return got


def _wait(video_id: str, what: str, most: int = 300) -> None:
    """Wait (up to `most` seconds) until Facebook has processed the video; raises on
    an error status. Still processing after that is only logged (it may yet go up)."""
    end = time.time() + most
    status = {}
    while time.time() < end:
        time.sleep(10)
        try:
            r = requests.get("{}/{}".format(GRAPH_URL, video_id),
                             params={"fields": "status", "access_token": _token()}, timeout=30)
            status = (r.json() if r.status_code == 200 else {}).get("status") or {}
        except (requests.RequestException, ValueError):
            continue
        if status.get("video_status") == "error":
            raise RuntimeError("{} processing failed: {}".format(what, json.dumps(status)[:300]))
        publishing = (status.get("publishing_phase") or {}).get("status")
        if status.get("video_status") == "ready" and publishing in (None, "complete"):
            return
    print("[video_post] {}: still processing after {}s ({}); check the Page".format(
        what, most, status.get("video_status")))


def post_reel(path: Path, description: str, comment: bool = True) -> str:
    """Publish the Reel, then (`comment`) comment a Shopee affiliate link on it
    (jobs/affiliate.py; a failed comment is only logged); its link. Raises when the Reel fails."""
    got = _upload("video_reels", path, video_state="PUBLISHED", description=description)
    _wait(got["video_id"], "Reel")
    if comment:
        affiliate.comment_on(got["video_id"])
    return "https://www.facebook.com/reel/{}".format(got["video_id"])


GRAPH_VIDEO_URL = GRAPH_URL.replace("//graph.", "//graph-video.")


def _page_video_upload(path: Path, **finish) -> str:
    """Upload `path` as a Page video in chunks (Facebook's resumable upload) and finish
    it with `finish` (title, description, published...); the video id. Raises when it fails."""
    url = "{}/{}/videos".format(GRAPH_VIDEO_URL, config.FACEBOOK_PAGE_ID)
    r = requests.post(url, data={"upload_phase": "start", "file_size": path.stat().st_size,
                                 "access_token": _token()}, timeout=60)
    got = r.json() if r.status_code == 200 else {}
    session, video_id = got.get("upload_session_id"), got.get("video_id")
    if not session or not video_id:
        raise RuntimeError("Facebook refused to start the video upload: " + _error(r))
    start, end = int(got["start_offset"]), int(got["end_offset"])
    with path.open("rb") as f:
        while start < end:
            f.seek(start)
            chunk = f.read(end - start)
            for attempt in range(3):
                try:
                    r = requests.post(url, timeout=300, data={
                        "upload_phase": "transfer", "upload_session_id": session, "start_offset": start,
                        "access_token": _token()}, files={"video_file_chunk": ("chunk", chunk)})
                    if r.status_code == 200:
                        break
                    why = _error(r)
                except requests.RequestException as exc:
                    why = type(exc).__name__
                if attempt == 2:
                    raise RuntimeError("the video upload failed at byte {}: {}".format(start, why))
                time.sleep(5 * (attempt + 1))
            got = r.json()
            start, end = int(got["start_offset"]), int(got["end_offset"])
    r = requests.post(url, timeout=120, data=dict(
        finish, upload_phase="finish", upload_session_id=session, access_token=_token()))
    if r.status_code != 200 or not (r.json() or {}).get("success"):
        raise RuntimeError("Facebook refused to publish the video: " + _error(r))
    return video_id


def post_page_video(path: Path, title: str, description: str, thumb: Optional[Path] = None) -> str:
    """A normal (long, not Reel) video on the Page, uploaded in chunks, with a custom
    thumbnail when given (a failed thumbnail is only logged); its link. Raises when the video fails."""
    video_id = _page_video_upload(path, title=title[:250], description=description, published="true")
    _wait(video_id, "Page video", most=900)
    if thumb:
        try:
            with thumb.open("rb") as f:
                t = requests.post("{}/{}/thumbnails".format(GRAPH_URL, video_id), timeout=60,
                                  data={"is_preferred": "true", "access_token": _token()},
                                  files={"source": (thumb.name, f, "image/jpeg")})
            if t.status_code != 200:
                print("[video_post] the video's thumbnail was refused: " + _error(t))
        except (requests.RequestException, OSError) as exc:
            print("[video_post] the video's thumbnail failed ({})".format(type(exc).__name__))
    return "https://www.facebook.com/{}/videos/{}".format(config.FACEBOOK_PAGE_ID, video_id)


def post_story(path: Path) -> str:
    """Publish the Story; its post id. Raises when it fails."""
    got = _upload("video_stories", path)
    _wait(got["video_id"], "Story")
    return got.get("post_id") or got["video_id"]


# --- Story length --------------------------------------------------------------
def duration(path: Path) -> Optional[float]:
    """The video file's length in seconds, None when it can't be read."""
    r = subprocess.run([mv._ffmpeg(), "-hide_banner", "-i", str(path)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)   # exit 1: no output file asked
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr.decode("utf-8", "replace"))
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def story_file(got: dict) -> Optional[Path]:
    """The file for the Story, measured: got["story"] (else the full video) when it is at most
    mv.STORY_MAX seconds, else a copy played just fast enough to fit (<name>_fit.mp4); None when
    that would take more than STORY_SPEED_MAX. Raises RuntimeError when the length can't be read
    or ffmpeg fails."""
    src = Path(got.get("story") or got["video"])
    seconds = duration(src)
    if seconds is None:
        raise RuntimeError("can't read the length of {}; not posted".format(src.name))
    if seconds <= mv.STORY_MAX:
        return src
    speed = seconds / (mv.STORY_MAX - 0.5)   # half a second of room for rounding to whole frames
    if speed > STORY_SPEED_MAX:
        print("[video_post] {} is {:.1f}s: too long to speed up for a Story".format(src.name, seconds))
        return None
    out = src.with_name(src.stem + "_fit.mp4")
    try:
        # -filter:a is ignored when the video is silent (no audio stream)
        subprocess.run([mv._ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
                        "-filter:v", "setpts=PTS/{:.5f}".format(speed), "-filter:a", "atempo={:.5f}".format(speed),
                        "-r", str(mv.FPS), "-t", str(mv.STORY_MAX), "-c:v", "libx264", "-preset", "medium",
                        "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                        "-movflags", "+faststart", str(out)], check=True, stdin=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, OSError) as exc:
        raise RuntimeError("can't shorten the video for the Story ({})".format(type(exc).__name__))
    fits = duration(out)
    if fits is None or fits > mv.STORY_MAX + 0.1:
        raise RuntimeError("the shortened Story is {}s; not posted".format(fits))
    print("[video_post] {} is {:.1f}s: played {:.2f}x faster for the Story ({:.1f}s)".format(
        src.name, seconds, speed, fits))
    return out


# --- Job -----------------------------------------------------------------------
def destinations(want: List[str], line: str, force: bool) -> Tuple[List[str], bool]:
    """(where the video still has to go, whether a check failed)."""
    todo, failed = [], False
    fb = [w for w in want if w in ("reel", "story")]
    if fb and not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
        print("[video_post] Facebook: FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN empty; skipped")
    elif fb == ["story"] or (fb and force):
        todo += fb
    elif fb:
        try:
            dup = reel_up(line)
        except (RuntimeError, requests.RequestException) as exc:
            print("[video_post] Facebook: {}; skipped".format(exc))
            dup, failed = None, True
            fb = []
        if dup:
            print("[video_post] Facebook: this video is already up (Reel {}); Reel and Story "
                  "skipped. Use --force to post again.".format(dup))
        else:
            todo += fb
    if "tiktok" in want:
        why = tt.ready()
        if why:
            print("[video_post] TikTok: {}; skipped".format(why))
        elif force:
            todo.append("tiktok")
        else:
            try:
                mark = tt.posted(line)
            except (redis_store.RedisError, requests.RequestException) as exc:
                print("[video_post] TikTok: can't read the repeat mark ({}); skipped".format(exc))
                mark, failed = False, True
            if mark:
                print("[video_post] TikTok: this video is already up (publish id {}); skipped. "
                      "Use --force to post again.".format(mark.get("publish_id")))
            elif mark is None:
                todo.append("tiktok")
    if "youtube" in want:
        why = yt.ready()
        if why:
            print("[video_post] YouTube: {}; skipped".format(why))
        elif force:
            todo.append("youtube")
        else:
            try:
                mark = yt.posted(line)
            except (redis_store.RedisError, requests.RequestException) as exc:
                print("[video_post] YouTube: can't read the repeat mark ({}); skipped".format(exc))
                mark, failed = False, True
            if mark:
                print("[video_post] YouTube: this video is already up (https://youtube.com/shorts/{}); "
                      "skipped. Use --force to post again.".format(mark.get("video_id")))
            elif mark is None:
                todo.append("youtube")
    for dest, kind in (("ig_reel", "reel"), ("ig_story", "story")):
        if dest not in want:
            continue
        why = ig.ready()
        if why:
            print("[video_post] {}: {}; skipped".format(_NAMES[dest], why))
            continue
        if force:
            todo.append(dest)
            continue
        try:
            mark = ig.posted(kind, line)
        except (redis_store.RedisError, requests.RequestException) as exc:
            print("[video_post] {}: can't read the repeat mark ({}); skipped".format(_NAMES[dest], exc))
            failed = True
            continue
        if mark:
            print("[video_post] {}: this video is already up ({}); skipped. "
                  "Use --force to post again.".format(_NAMES[dest], mark.get("url")))
        else:
            todo.append(dest)
    return todo, failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only make the video")
    ap.add_argument("--force", action="store_true", help="post even where it is already up")
    ap.add_argument("--only", metavar="LIST",
                    help="comma list of destinations ({}) or platforms ({}); empty: all".format(
                        ", ".join(DESTINATIONS), ", ".join(_PLATFORMS)))
    ap.add_argument("--mode", choices=["auto", "daily", "weekly"], default="auto")
    ap.add_argument("--parts", metavar="FILE", help="the pieces market_post --save-parts wrote")
    ap.add_argument("--out", default="out/video/market.mp4", help="where to write the video")
    ap.add_argument("--no-voice", action="store_true", help="silent video (no text-to-speech request)")
    ap.add_argument("--allow-silent", action="store_true",
                    help="post the video even when it got no voice-over (TTS quota used up)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        markets = json.loads(config.MARKETS_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("[video_post] can't read the data: {}".format(exc))
        return 1
    problem = mp._check(markets)
    if problem:
        print("[video_post] {}; nothing posted".format(problem))
        return 1
    as_of, mode, line = mv.session(markets, args.mode)
    try:
        want = pick(args.only)
    except ValueError as exc:
        print("[video_post] {}".format(exc))
        return 1
    if not want:
        print("[video_post] no video destination in --only \"{}\"; nothing posted".format(args.only))
        return 0
    print("[video_post] {} video, US session {} (\"{}\")".format(mode, as_of, line))

    todo, failed = (want, False) if args.dry_run else destinations(want, line, args.force)
    if not todo:   # before the slow video and voice requests
        print("[video_post] nothing to post")
        return 1 if failed else 0
    print("[video_post] to post: {}".format(", ".join(_NAMES[t] for t in todo)))

    parts = mv.load_parts(Path(args.parts), line, mode) if args.parts else None
    if parts:
        print("[video_post] using the post's pieces from {}".format(args.parts))
    else:
        try:
            post = mp.build_post(markets, mode)
        except (RuntimeError, ValueError, KeyError) as exc:
            print("[video_post] can't write the post: {}".format(exc))
            return 1
        parts = post["parts"]
    try:
        got = mv.make(parts, Path(args.out), with_voice=not args.no_voice)
    except Exception as exc:  # noqa: BLE001 - Chrome / ffmpeg failures: logged, then exit 1
        print("[video_post] can't make the video: {}: {}".format(type(exc).__name__, exc))
        return 1
    print("[video_post] video {:.0f}s ({}); Story file: {}".format(
        got["seconds"], got["voice"] or "no voice", got["story"]))
    if args.dry_run:
        print("[video_post] dry run; nothing posted. Description:\n" + got["caption"])
        return 0
    if not got["voice"] and not args.no_voice:
        if not args.allow_silent:
            # by default a silent slideshow isn't posted; the next run (nothing is up) tries again
            print("[video_post] no voice-over (text-to-speech quota used up?); nothing posted. "
                  "--allow-silent posts it anyway.")
            return 1
        print("[video_post] no voice-over (text-to-speech quota used up?); posting it silent")
    return 1 if publish(todo, got, line) or failed else 0


def publish(todo: List[str], got: dict, line: str, done: Optional[List[str]] = None) -> bool:
    """Post the video (got: "video", "story", "caption") to each of `todo`; True when
    one of them failed. A Story goes up only after its Reel (when both are to do).
    `done` (when given) gets the names of the ones posted."""
    failed = False
    done = [] if done is None else done
    story = None   # the Story's file, made once for Facebook and Instagram

    def ig_step(kind: str, fn):
        media, link = fn()
        ig.mark(kind, line, media, link)
        return link

    steps = {"reel": lambda: post_reel(got["video"], got["caption"]),
             "story": lambda: post_story(story),
             "tiktok": lambda: tt.publish(got["video"], got["caption"], line),
             "youtube": lambda: yt.publish(got["video"], got["caption"], line),
             "ig_reel": lambda: ig_step("reel", lambda: ig.post_reel(got["video"], got["caption"])),
             "ig_story": lambda: ig_step("story", lambda: ig.post_story(story))}
    for name in todo:
        if name == "story" and "reel" in todo and "reel" not in done:
            # a Story without its Reel would go up again with the next run's Reel
            print("[video_post] Story: skipped (the Reel didn't go up)")
            continue
        if name == "ig_story" and "ig_reel" in todo and "ig_reel" not in done:
            print("[video_post] Instagram Story: skipped (the Instagram Reel didn't go up)")
            continue
        if name in ("story", "ig_story") and not story:
            try:
                story = story_file(got)
            except RuntimeError as exc:
                print("[video_post] {}: {}".format(_NAMES[name], exc))
                failed = True
                continue
            if not story:
                print("[video_post] {}: no version short enough (max 60s); skipped".format(_NAMES[name]))
                failed = True
                continue
        try:
            link = steps[name]()
        except (requests.RequestException, redis_store.RedisError) as exc:
            print("[video_post] {}: request failed ({}); check it before running again".format(
                _NAMES[name], type(exc).__name__))
            failed = True
            continue
        except RuntimeError as exc:
            print("[video_post] {}: {}".format(_NAMES[name], exc))
            failed = True
            continue
        done.append(name)
        print("[video_post] {}: posted: {}".format(_NAMES[name], link))
    return failed


if __name__ == "__main__":
    sys.exit(main())
