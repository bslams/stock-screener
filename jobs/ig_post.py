"""Post to Instagram (Instagram Graph API, Business / Creator account linked to the Page):
Reels and Stories (video, from a public link to the file) and photo posts / photo
Stories (from a public JPEG link; jobs/fb_post.py hosts the card image on the Page).

Used by jobs/fb_post.py (text posts with a card: a photo post + a photo Story),
jobs/video_post.py (destinations ig_reel / ig_story) and the long-video jobs
(destination instagram: the teaser as a Reel). Setup: docs/instagram-setup.md;
python -m jobs.ig_post --setup prints the ids and a never-expiring token.

Repeat check: Instagram's API can't search captions cheaply, so each post leaves a
mark in Upstash Redis (POSTED_KEY + kind + date line), written once it is published.

Flow: (video) host the file at a public link (jobs/gh_host.py), create a container
from it, wait until it is FINISHED, publish it, read the permalink, delete the file.
"""
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

import requests

from . import config, redis_store
from .fb_post import GRAPH_URL, _error

RUPLOAD_URL = "https://rupload.facebook.com/ig-api-upload/" + GRAPH_URL.rsplit("/", 1)[-1]
POSTED_KEY = "stock-screener:ig-posted:"


def _token() -> str:
    return config.INSTAGRAM_ACCESS_TOKEN or config.FACEBOOK_PAGE_ACCESS_TOKEN


def ready() -> Optional[str]:
    """None when Instagram can be posted to, else what is missing."""
    if not config.INSTAGRAM_USER_ID:
        return "INSTAGRAM_USER_ID empty"
    if not _token():
        return "INSTAGRAM_ACCESS_TOKEN / FACEBOOK_PAGE_ACCESS_TOKEN empty"
    return None


def posted(kind: str, line: str) -> Optional[Dict]:
    """The mark of this kind (post / story / reel) and date line, or None (also without Redis)."""
    if not redis_store.is_configured():
        return None
    return redis_store.get_json(POSTED_KEY + kind + ":" + line)


def mark(kind: str, line: str, media: str, link: str) -> None:
    """Remember the post (40 days); a failed mark is only logged."""
    if not redis_store.is_configured():
        return
    try:
        redis_store.set_json(POSTED_KEY + kind + ":" + line,
                             {"id": media, "url": link, "at": int(time.time())}, ex=40 * 86400)
    except (redis_store.RedisError, requests.RequestException) as exc:
        print("[ig_post] {} is up but its mark failed ({})".format(kind, exc))


_MAX = 2200   # characters in a caption or a comment
_MORE = "\U0001f447 อ่านต่อในคอมเมนต์"


def _ilen(s: str) -> int:
    """Length on the safe side (an emoji counts as 2)."""
    return len(s.encode("utf-16-le")) // 2


def _fit_lines(lines, most: int):
    """Whole lines that fit in `most` characters (a longer line split at a space), and the rest."""
    out = []
    for i, ln in enumerate(lines):
        if _ilen("\n".join(out + [ln])) <= most:
            out.append(ln)
            continue
        room = most - _ilen("\n".join(out + [""]))
        cut = ln[:max(room, 0)].rfind(" ") if room > 0 else -1
        if not out and cut <= 0:   # one line with no space: a hard cut is all there is
            cut = room
        if cut > 0:
            out.append(ln[:cut].rstrip())
            return out, [ln[cut:].lstrip()] + list(lines[i + 1:])
        return out, list(lines[i:])
    return out, []


def split_caption(text: str):
    """(caption, [comments]): the caption at most 2200 characters and 30 hashtags, cut
    between lines (never inside a word); what doesn't fit goes to comments of the same size.
    The hashtag line stays in the caption."""
    out, tags = [], 0
    for word in text.split(" "):
        if word.startswith("#"):
            tags += 1
            if tags > 30:
                continue
        out.append(word)
    text = " ".join(out)
    if _ilen(text) <= _MAX:
        return text, []
    lines = text.split("\n")
    tag_line = lines.pop() if lines and lines[-1].lstrip().startswith("#") else ""
    tail = ["", _MORE] + (["", tag_line] if tag_line else [])
    head, rest = _fit_lines(lines, _MAX - _ilen("\n".join([""] + tail)))
    while head and head[-1].strip() in ("", "."):   # no dangling separator line
        head.pop()
    while rest and rest[0].strip() in ("", "."):
        rest.pop(0)
    comments = []
    while rest:
        part, rest = _fit_lines(rest, _MAX)
        if not part:   # cannot happen (a hard cut always fits), but never loop forever
            break
        while part and part[-1].strip() in ("", "."):
            part.pop()
        comments.append("\n".join(part).strip())
    return "\n".join(head + tail), [c for c in comments if c]


def caption(text: str) -> str:
    """Instagram: at most 2200 characters and 30 hashtags; links aren't clickable."""
    return split_caption(text)[0]


def _comment(media: str, text: str) -> None:
    """A comment under the post (needs instagram_manage_comments); a failure is only logged."""
    try:
        r = requests.post("{}/{}/comments".format(GRAPH_URL, media), timeout=60,
                          data={"message": text, "access_token": _token()})
        if r.status_code != 200:
            print("[ig_post] the rest of the caption as a comment failed: " + _error(r))
    except requests.RequestException as exc:
        print("[ig_post] the rest of the caption as a comment failed: {}".format(exc))


def _comments(media: str, rest) -> None:
    for i, c in enumerate(rest):
        if i:
            time.sleep(2)   # in order
        _comment(media, c)


def _wait(container: str, token: str, most: int = 600) -> None:
    end, status = time.time() + most, ""
    while time.time() < end:
        try:
            r = requests.get("{}/{}".format(GRAPH_URL, container), timeout=30,
                             params={"fields": "status_code,status", "access_token": token})
            got = r.json() if r.status_code == 200 else {}
        except (requests.RequestException, ValueError):
            got = {}
        status = got.get("status_code") or status
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError("Instagram couldn't process the media: {}".format(got.get("status")))
        time.sleep(5)
    raise RuntimeError("Instagram still processing after {}s ({})".format(most, status or "?"))


def _post(params: Dict, video: Optional[Path] = None) -> Tuple[str, str]:
    """Container with `params` (+ the video file) -> published; (media id, permalink).
    A video goes up from a public link (jobs/gh_host.py: a GitHub release asset, deleted
    once Instagram has it): Instagram's own file upload (rupload) fails at random with
    "ProcessingFailedError". Without GITHUB_TOKEN (a local run) that upload is used, retried."""
    if video is None:
        return _publish(params)
    from . import gh_host
    if not gh_host.ready():
        print("[ig_post] GITHUB_TOKEN / GITHUB_REPOSITORY empty; uploading the file directly")
        return _publish(params, Path(video))
    asset, url = gh_host.host(Path(video))
    try:
        return _publish(dict(params, video_url=url))
    finally:
        gh_host.drop(asset)


def _rupload(container: Dict, body: bytes, token: str) -> requests.Response:
    return requests.post(container.get("uri") or "{}/{}".format(RUPLOAD_URL, container["id"]),
                         data=body, timeout=600, headers={
                             "Authorization": "OAuth " + token, "offset": "0", "file_size": str(len(body))})


def _ts(s: str) -> float:
    """An Instagram timestamp ("2026-12-19T00:31:05+0000") as epoch seconds; 0 if unreadable."""
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (TypeError, ValueError):
        return 0.0


def _find_post(params: Dict, token: str, since: float) -> Optional[str]:
    """The id of the post made from `params`: among the account's newest, one created
    after `since` (when the container was made) with the same caption start; else None."""
    edge = "stories" if params.get("media_type") == "STORIES" else "media"
    want = (params.get("caption") or "").strip()[:100]
    try:
        r = requests.get("{}/{}/{}".format(GRAPH_URL, config.INSTAGRAM_USER_ID, edge), timeout=30,
                         params={"fields": "id,caption,timestamp", "limit": 5, "access_token": token})
        for m in (r.json().get("data") or []) if r.status_code == 200 else []:
            if _ts(m.get("timestamp")) < since - 120:   # older than this run (clock slack)
                continue
            if not want or (m.get("caption") or "").strip()[:100] == want:
                return m["id"]
    except (requests.RequestException, ValueError):
        pass
    return None


def _published_id(container: str, params: Dict, token: str, since: float) -> Optional[str]:
    """The media id when the container is already published, else None. The post itself
    is looked for too: the container can read FINISHED for a while after it went up.
    RuntimeError when neither can be read (then nobody knows whether the post is up)."""
    try:
        r = requests.get("{}/{}".format(GRAPH_URL, container), timeout=30,
                         params={"fields": "status_code", "access_token": token})
        status = r.json().get("status_code") if r.status_code == 200 else None
    except (requests.RequestException, ValueError):
        status = None
    # the container doesn't name its post: find it among the newest by its caption
    media = _find_post(params, token, since)
    if media:
        return media
    if status is None:
        raise RuntimeError("Instagram publish failed and its status can't be read; "
                           "check the account before running again")
    if status != "PUBLISHED":
        return None
    print("[ig_post] the post is up but wasn't found among the newest; its comments will fail")
    return container


def _media_publish(container: str, params: Dict, token: str, since: float) -> str:
    """Publish the container; the media id. Instagram sometimes answers an error
    (e.g. HTTP 403 "Application request limit reached") although the post went up, and
    publishing that container again answers "Fatal" (code -1): after each error the post
    is looked up, so the comments with the rest of the caption still go up. Not up: tried
    again (a container publishes once, so a retry never posts twice)."""
    err = ""
    # 3 tries, then a last look: the post can show up in the account's list a while after the error
    for attempt in range(1, 5):
        if attempt < 4:
            media, err = _publish_once(container, token)
            if media:
                return media
        time.sleep(15 * attempt)
        media = _published_id(container, params, token, since)
        if media:
            print("[ig_post] media_publish answered {}, but the post is up".format(err))
            return media
        if attempt < 3:
            print("[ig_post] publish try {} failed ({}); trying again".format(attempt, err))
    raise RuntimeError("Instagram publish failed: " + err)


def _publish_once(container: str, token: str) -> Tuple[Optional[str], str]:
    """One media_publish call: (media id, "") or (None, the error)."""
    r = requests.post("{}/{}/media_publish".format(GRAPH_URL, config.INSTAGRAM_USER_ID),
                      timeout=60, data={"creation_id": container, "access_token": token})
    try:
        if r.status_code == 200 and r.json().get("id"):
            return r.json()["id"], ""
    except ValueError:
        pass
    return None, _error(r)


def _publish(params: Dict, video: Optional[Path] = None) -> Tuple[str, str]:
    """Container -> (the file, uploaded; retried with a new container) -> published."""
    token, user = _token(), config.INSTAGRAM_USER_ID
    data = dict(params, access_token=token, **({"upload_type": "resumable"} if video else {}))
    body = video.read_bytes() if video else None
    tries = 6 if video else 1
    since = time.time()
    for attempt in range(1, tries + 1):
        r = requests.post("{}/{}/media".format(GRAPH_URL, user), timeout=60, data=data)
        if r.status_code != 200 or not r.json().get("id"):
            raise RuntimeError("Instagram refused the container: " + _error(r))
        container = r.json()["id"]
        if body is None:
            break
        up = _rupload(r.json(), body, token)
        if up.status_code == 200:
            break
        if attempt == tries:
            raise RuntimeError("the Instagram upload failed ({} tries): {}".format(tries, _error(up)))
        print("[ig_post] upload try {} failed ({}); trying again".format(attempt, _error(up)))
        time.sleep(10 * attempt)
    _wait(container, token)
    media = _media_publish(container, params, token, since)
    link = "https://www.instagram.com/"
    try:
        p = requests.get("{}/{}".format(GRAPH_URL, media), timeout=30,
                         params={"fields": "permalink", "access_token": token})
        link = (p.json() or {}).get("permalink") or link
    except (requests.RequestException, ValueError):
        pass
    return media, link


def post_reel(video: Path, text: str, share_to_feed: bool = True) -> Tuple[str, str]:
    """The video as a Reel with the caption; (media id, permalink). Raises when it fails."""
    cap, rest = split_caption(text)
    media, link = _post({"media_type": "REELS", "caption": cap,
                         "share_to_feed": "true" if share_to_feed else "false"}, video)
    _comments(media, rest)
    return media, link


def post_story(video: Path) -> Tuple[str, str]:
    """The video as a Story (at most 60 seconds); (media id, link). Raises when it fails."""
    return _post({"media_type": "STORIES"}, video)


def post_image(image_url: str, text: str) -> Tuple[str, str]:
    """A photo post from a public JPEG link with the caption; (media id, permalink)."""
    cap, rest = split_caption(text)
    media, link = _post({"image_url": image_url, "caption": cap})
    _comments(media, rest)
    return media, link


def post_image_story(image_url: str) -> Tuple[str, str]:
    """A photo Story from a public JPEG link; (media id, link)."""
    return _post({"media_type": "STORIES", "image_url": image_url})

def story_frame(image: Path) -> Path:
    """The card in the middle of a 1080x1920 (9:16) JPEG on a blurred, darkened copy of
    itself, so a Story shows all of it (Instagram crops a 4:5 image to fill the screen)."""
    from PIL import Image, ImageEnhance, ImageFilter
    W, H = 1080, 1920
    card = Image.open(image).convert("RGB")
    card = card.resize((W, round(card.height * W / card.width)), Image.LANCZOS)
    if card.height > H:
        card = card.resize((round(card.width * H / card.height), H), Image.LANCZOS)
    scale = max(W / card.width, H / card.height)
    bg = card.resize((round(card.width * scale) + 1, round(card.height * scale) + 1), Image.LANCZOS)
    left, top = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(40))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)
    bg.paste(card, ((W - card.width) // 2, (H - card.height) // 2))
    out = Path(image).with_name(Path(image).stem + "_story.jpg")
    bg.save(out, "JPEG", quality=92)
    return out


def setup(app_id: str, app_secret: str, short_token: str) -> int:
    """Short-lived user token (Graph API Explorer) -> the never-expiring Page token,
    the Instagram user id and a permission check. Prints the values for the secrets."""
    r = requests.get("{}/oauth/access_token".format(GRAPH_URL), timeout=30, params={
        "grant_type": "fb_exchange_token", "client_id": app_id, "client_secret": app_secret,
        "fb_exchange_token": short_token})
    user_token = r.json().get("access_token") if r.status_code == 200 else None
    if not user_token:
        print("1) token exchange failed: " + _error(r))
        return 1
    print("1) long-lived user token: OK")
    r = requests.get("{}/me/accounts".format(GRAPH_URL), timeout=30, params={
        "fields": "id,name,access_token,instagram_business_account{id,username}",
        "access_token": user_token})
    pages = (r.json().get("data") or []) if r.status_code == 200 else []
    if not pages:
        print("2) no Page found ({}); in the Explorer popup, select your Page".format(_error(r)))
        return 1
    ok = False
    for p in pages:
        ig_acc = p.get("instagram_business_account") or {}
        print("\n2) Page: {} (id {})".format(p.get("name"), p.get("id")))
        if not ig_acc:
            print("   no Instagram linked: make IG Professional and link it to this Page")
            continue
        d = requests.get("{}/debug_token".format(GRAPH_URL), timeout=30, params={
            "input_token": p["access_token"], "access_token": "{}|{}".format(app_id, app_secret)})
        info = (d.json() or {}).get("data") or {}
        scopes = info.get("scopes") or []
        need = [s for s in ("instagram_basic", "instagram_content_publish", "instagram_manage_comments",
                                  "pages_show_list")
                if s not in scopes]
        print("   Instagram: @{} (id {})".format(ig_acc.get("username"), ig_acc.get("id")))
        print("   token expires: {}".format("never" if not info.get("expires_at") else info["expires_at"]))
        print("   missing permissions: {}".format(", ".join(need) or "none"))
        lim = requests.get("{}/{}/content_publishing_limit".format(GRAPH_URL, ig_acc["id"]), timeout=30,
                           params={"access_token": p["access_token"]})
        print("   publish check: {}".format("OK" if lim.status_code == 200 else _error(lim)))
        print("\n   --- put these in GitHub Secrets / .env ---")
        print("   FACEBOOK_PAGE_ID={}".format(p["id"]))
        print("   INSTAGRAM_USER_ID={}".format(ig_acc["id"]))
        print("   INSTAGRAM_ACCESS_TOKEN={}".format(p["access_token"]))
        ok = ok or (not need and lim.status_code == 200)
    return 0 if ok else 1


if __name__ == "__main__":
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="Instagram setup: get the ids and a never-expiring token")
    ap.add_argument("--setup", action="store_true", required=True)
    ap.add_argument("--app-id", required=True)
    ap.add_argument("--app-secret", required=True)
    ap.add_argument("--token", required=True, help="short-lived user token from the Graph API Explorer")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(setup(a.app_id, a.app_secret, a.token))
