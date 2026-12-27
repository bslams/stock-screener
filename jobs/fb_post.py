"""Write a news post from the news of this moment and post it to the Facebook
Page and to Threads.

Run at 07:30 Thai time by .github/workflows/fb_post.yml (started by an Upstash
QStash schedule). Independent of the daily email run: it fetches all news
feeds itself (jobs/news.gather_news), ranks them like the email's Top News,
asks Gemini for the post only (jobs/ai_news.build_social) and posts it right
away. Nothing is committed (the posted stories are kept in Redis).

Threads allows 500 characters a post, so there the post goes up as a thread:
the main post (hook, date, headlines) and replies with the details.
The post carries a card image (jobs/post_card.news_card: the hook and the
numbered headlines); without Chrome it goes up as text only.

Each platform is skipped (with a log line) when:
  - its settings are not set (FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN,
    THREADS_ACCESS_TOKEN, INSTAGRAM_USER_ID),
  - today's post is already up there (its "🗞️ <series> | <Thai date>" line;
    e.g. the workflow was triggered twice; Instagram: a mark in Redis), unless --force.
Instagram (jobs/ig_post.py) gets the card image as a photo post with the caption plus
a photo Story; it has no text-only posts, so a post without an image skips it.
A job may add an image (jobs/post_card.py) with publish(..., image=): Facebook
gets a photo post; Threads only takes an image link, so it gets the Facebook
photo's link (or a hidden Page photo's). When the image is refused the post goes
up as text only.
Fails (exit 1, red in GitHub Actions) when the AI gives no usable post or a
platform refuses it; the other platform is still posted. Nothing is retried:
a timed-out request may still have posted.

The 07:30 post is US news only (news.US_FEEDS from the last
NEWS_POST_LOOKBACK_HOURS). With --region asia it makes the Asia + Europe post
instead (17:30 Thai time, .github/workflows/asia_post.yml): news.ASIA_FEEDS from
the last ASIA_LOOKBACK_HOURS, the same layout under its own series line
(ASIA_SERIES), so the two posts don't block each other. With --region th it makes
the Thai stock market post (Monday to Friday 09:30 Thai time, before the SET opens,
.github/workflows/th_post.yml): news.TH_FEEDS from the last TH_LOOKBACK_HOURS
(Monday: +48 for the weekend), TH_POINTS stories under TH_SERIES; skipped on
weekends and SET holidays (jobs/th_calendar.json) unless --force. With --region tech
it makes the technology news post (every day 12:30 Thai time,
.github/workflows/tech_post.yml): news.TECH_FEEDS from the last TECH_LOOKBACK_HOURS,
the TECH_POINTS (8) biggest technology stories in the world under TECH_SERIES.
No repeats: the stories of the news posts of the last 48 hours (kept in Upstash
Redis, jobs/news_rank.py) are removed before ranking, and the AI is also given
the points of those posts on the Page so it doesn't pick the same events in
other words. Headlines of the other region are removed too, and stories are
ranked by market impact + coverage (jobs/news_rank.impact).

--save-parts FILE writes the post's pieces (hook, news points, sources, hashtags) as
JSON, also in a dry run, for its short video (jobs/news_video.py: TikTok and
YouTube). Nothing is written when no post is made (e.g. it is already up everywhere).

Usage:
    python -m jobs.fb_post            # fetch news, write the post, publish it
    python -m jobs.fb_post --dry-run  # fetch news, write the post, only print it
    python -m jobs.fb_post --force    # publish even if today's post is already up
    python -m jobs.fb_post --region asia [--dry-run]  # the Asia + Europe post
    python -m jobs.fb_post --region th [--dry-run]    # the Thai stock market post
    python -m jobs.fb_post --region tech [--dry-run]  # the technology news post
    python -m jobs.fb_post --save-parts parts.json    # also the pieces for jobs/news_video.py
"""
import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import requests

from . import config

GRAPH_URL = "https://graph.facebook.com/v21.0"
THREADS_URL = "https://graph.threads.net/v1.0"


def _error(r: requests.Response) -> str:
    try:
        body = r.json()
        err = body.get("error") or {}
        if not err and isinstance(body.get("debug_info"), dict):  # rupload.facebook.com replies
            dbg = body["debug_info"]
            return "HTTP {}: {} ({}, retriable {})".format(
                r.status_code, dbg.get("message"), dbg.get("type"), dbg.get("retriable"))
        if not err:
            return "HTTP {}: {}".format(r.status_code, r.text[:300])
        return "HTTP {}: {} (code {})".format(r.status_code, err.get("message"), err.get("code"))
    except (ValueError, AttributeError):
        return "HTTP {}: {}".format(r.status_code, r.text[:200])


# --- Facebook --------------------------------------------------------------
def _on_day(stamp, day) -> bool:
    """A post's time ("2026-11-29T09:00:00+0000") is on `day` (Thai date);
    always True when no day is given."""
    if day is None:
        return True
    try:
        t = datetime.strptime(str(stamp), "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return False
    return t.astimezone(timezone(timedelta(hours=7))).date() == day


def _fb_todays_post(date_line: str, day=None, limit: int = 10) -> Optional[str]:
    """Id of one of the Page's last `limit` posts that has date_line (and, with
    `day`, was posted on that Thai date), else None. Raises on an API error (then
    nothing is posted there)."""
    r = requests.get("{}/{}/posts".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                     params={"fields": "message,created_time", "limit": limit,
                             "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError("reading the Page's posts failed: " + _error(r))
    for post in r.json().get("data") or []:
        if date_line in (post.get("message") or "") and _on_day(post.get("created_time"), day):
            return post.get("id")
    return None


def recent_points(hours: int = 48) -> List[str]:
    """The numbered points ("1️⃣ ...") of the 07:30, 09:30, 12:30 and 17:30
    posts on the Page in the last `hours` (empty when Facebook isn't set or on an error)."""
    if not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
        return []
    from .ai_news import _NUM_EMOJI
    series = [s for s in (config.AI_SOCIAL_SERIES, config.ASIA_SERIES, config.TH_SERIES,
                          config.TECH_SERIES) if s]
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    try:
        r = requests.get("{}/{}/posts".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                         params={"fields": "message,created_time", "limit": 25,
                                 "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=30)
        r.raise_for_status()
        posts = r.json().get("data") or []
    except (requests.RequestException, ValueError) as exc:
        print("[fb_post] reading the recent posts failed ({}); no repeat check by the Page".format(
            type(exc).__name__))
        return []
    points = []
    for post in posts:
        msg = post.get("message") or ""
        try:
            t = datetime.strptime(str(post.get("created_time")), "%Y-%m-%dT%H:%M:%S%z")
        except ValueError:
            continue
        if t < since or not any("{} |".format(s) in msg for s in series):
            continue
        for line in msg.splitlines():
            line = line.strip()
            for e in _NUM_EMOJI:
                if line.startswith(e) and line[len(e):].strip():
                    points.append(line[len(e):].strip())
                    break
    return points


def _fb_post(message: str) -> str:
    """Post to the Page; the post's link. Raises when it fails."""
    r = requests.post("{}/{}/feed".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                      data={"message": message,
                            "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=60)
    post_id = (r.json() if r.status_code == 200 else {}).get("id")
    if not post_id:
        raise RuntimeError("Facebook refused the post: " + _error(r))
    return "https://www.facebook.com/" + post_id


def _fb_photo(image: Path, caption: str = "", published: bool = True) -> dict:
    """Upload a photo to the Page: a post with caption, or (published=False) a
    hidden photo only used for its image link. Facebook's answer ({"id": photo,
    "post_id": post}). Raises when it fails."""
    with open(image, "rb") as fh:
        r = requests.post("{}/{}/photos".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                          data={"caption": caption, "published": "true" if published else "false",
                                "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN},
                          files={"source": (image.name, fh, "image/png")}, timeout=120)
    got = r.json() if r.status_code == 200 else {}
    if not got.get("id"):
        raise RuntimeError("Facebook refused the photo: " + _error(r))
    return got


def _fb_image_url(photo_id: str) -> str:
    """The public link (Meta's CDN) of a Page photo's largest size."""
    r = requests.get("{}/{}".format(GRAPH_URL, photo_id), timeout=30,
                     params={"fields": "images", "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN})
    images = (r.json() if r.status_code == 200 else {}).get("images") or []
    if not images:
        raise RuntimeError("no link for photo {}: {}".format(photo_id, _error(r)))
    return max(images, key=lambda i: i.get("width") or 0)["source"]


# --- Threads ---------------------------------------------------------------
def _th_get(path: str, **params) -> dict:
    r = requests.get("{}/{}".format(THREADS_URL, path), timeout=30,
                     params=dict(params, access_token=config.THREADS_ACCESS_TOKEN))
    if r.status_code != 200:
        raise RuntimeError("Threads: " + _error(r))
    return r.json()


def _th_todays_post(date_line: str, day=None, limit: int = 10) -> Optional[str]:
    """Id of one of the last `limit` Threads posts that has date_line (and, with
    `day`, was posted on that Thai date), else None."""
    data = _th_get("{}/threads".format(config.THREADS_USER_ID), fields="text,timestamp", limit=limit)
    for post in data.get("data") or []:
        if date_line in (post.get("text") or "") and _on_day(post.get("timestamp"), day):
            return post.get("id")
    return None


def _th_publish(text: str, reply_to: Optional[str] = None, image_url: Optional[str] = None) -> str:
    """One post (a reply when reply_to is given; with the image at image_url, a
    public link, when given); its id. Raises when it fails."""
    data = {"media_type": "TEXT", "text": text, "access_token": config.THREADS_ACCESS_TOKEN}
    if image_url:
        data.update(media_type="IMAGE", image_url=image_url)
    if reply_to:
        data["reply_to_id"] = reply_to
    r = requests.post("{}/{}/threads".format(THREADS_URL, config.THREADS_USER_ID),
                      data=data, timeout=60)
    container = (r.json() if r.status_code == 200 else {}).get("id")
    if not container:
        raise RuntimeError("Threads refused the post: " + _error(r))
    # Meta asks to wait until the container is processed (text: a few seconds)
    for _ in range(12):
        time.sleep(3)
        try:
            status = _th_get(container, fields="status,error_message")
        except (RuntimeError, requests.RequestException):
            continue
        if status.get("status") == "FINISHED":
            break
        if status.get("status") in ("ERROR", "EXPIRED"):
            raise RuntimeError("Threads post {}: {}".format(
                status["status"], status.get("error_message") or "unknown"))
    return _th_publish_container(container, text, reply_to)


class PublishUnknown(RuntimeError):
    """Publishing answered an error and whether the post is up can't be read: posting
    it again (e.g. as text only) might post it twice."""


def _th_published_id(container: str, text: str, reply: bool) -> Optional[str]:
    """The post's id when the container is already published, else None.
    PublishUnknown when its status can't be read."""
    try:
        status = _th_get(container, fields="status").get("status")
    except (RuntimeError, requests.RequestException, ValueError):
        status = None
    if status is None:
        raise PublishUnknown("Threads publish failed and its status can't be read; "
                             "check the profile before running again")
    if status != "PUBLISHED":
        return None
    # the container doesn't name its post: find it among the newest by its text
    want = text.strip()[:100]
    try:
        got = _th_get("{}/{}".format(config.THREADS_USER_ID, "replies" if reply else "threads"),
                      fields="id,text", limit=10)
        for p in got.get("data") or []:
            if (p.get("text") or "").strip()[:100] == want:
                return p["id"]
    except (RuntimeError, requests.RequestException, ValueError):
        pass
    # up but not found: its replies can't go under it, and posting it again would repeat it
    raise PublishUnknown("the Threads post is up but wasn't found among the newest")


def _th_publish_container(container: str, text: str, reply_to: Optional[str]) -> str:
    """Publish the container; the post id. Threads (like Instagram) sometimes answers an
    error although the post went up: then the container reads PUBLISHED and the post is
    looked up, so the replies still go under it. Not up: tried again (a container
    publishes once, so a retry never posts twice)."""
    err = ""
    for attempt in range(1, 4):
        r = requests.post("{}/{}/threads_publish".format(THREADS_URL, config.THREADS_USER_ID),
                          data={"creation_id": container,
                                "access_token": config.THREADS_ACCESS_TOKEN}, timeout=60)
        post_id = (r.json() if r.status_code == 200 else {}).get("id")
        if post_id:
            return post_id
        err = _error(r)
        time.sleep(15 * attempt)
        post_id = _th_published_id(container, text, bool(reply_to))
        if post_id:
            print("[fb_post] Threads: threads_publish answered {}, but the post is up".format(err))
            return post_id
        print("[fb_post] Threads: publish try {} failed ({}); trying again".format(attempt, err))
    raise RuntimeError("Threads refused the post: " + err)


def _th_post(texts: List[str], image_url: Optional[str] = None) -> str:
    """The main post (with the image when given), then each reply under the one
    before; the main post's link."""
    main = None
    if image_url:
        try:
            main = _th_publish(texts[0], image_url=image_url)
        except PublishUnknown:   # it may be up: posting the text too could repeat it
            raise
        except RuntimeError as exc:  # refused: nothing is up, so post it as text
            print("[fb_post] Threads: the image post failed ({}); posting text only".format(exc))
    main = main or _th_publish(texts[0])
    try:
        link = _th_get(main, fields="permalink").get("permalink") or main
    except (RuntimeError, requests.RequestException):
        link = main
    prev = main
    for n, text in enumerate(texts[1:], 2):
        try:
            prev = _th_publish(text, reply_to=prev)
        except (RuntimeError, requests.RequestException) as exc:
            raise RuntimeError("main post is up ({}) but part {} of {} failed: {}".format(
                link, n, len(texts), exc)) from exc
    return link


# --- Instagram ---------------------------------------------------------------
def _ig_todays_post(date_line: str, day=None, limit: int = 10) -> Optional[str]:
    """The Instagram post of date_line (its mark in Redis, jobs/ig_post.py), else None."""
    from . import ig_post
    got = ig_post.posted("post", date_line)
    return (got or {}).get("url") or (got or {}).get("id")


def _ig_post(message: str, image: Optional[Path], photo: dict, date_line: str) -> str:
    """The card image as an Instagram photo post (the caption) and a photo Story; the
    post's link. Instagram has no text-only posts: no image -> RuntimeError."""
    from . import ig_post
    if not image:
        raise RuntimeError("no card image (Instagram has no text-only posts); skipped")
    url = _image_link(image, photo)
    if not url:
        raise RuntimeError("no public link for the image; skipped")
    media, link = ig_post.post_image(url, message)
    ig_post.mark("post", date_line, media, link)
    try:
        story_url = _fb_image_url(_fb_photo(ig_post.story_frame(image), published=False)["id"])
        sid, slink = ig_post.post_image_story(story_url)
        ig_post.mark("story", date_line, sid, slink)
        print("[fb_post] Instagram: Story posted")
    except (RuntimeError, OSError, requests.RequestException) as exc:
        print("[fb_post] Instagram: the post is up, the Story failed ({})".format(exc))
    return link


def _date_line(message: str) -> str:
    """The post's first non-empty line: the Instagram mark key when platforms() wasn't called."""
    return next((ln.strip() for ln in message.splitlines() if ln.strip()), message[:80])[:200]


# the date line platforms() checked Instagram with; publish() marks the post under it
_IG_LINE = {"line": ""}


# --- Job -------------------------------------------------------------------
def platforms(force: bool, date_line: str, day=None, limit: int = 10):
    """(platforms to post to, whether a check failed). A platform is left out
    when its settings are missing or one of its last `limit` posts has date_line
    (and, with `day`, was posted on that Thai date)."""
    checks = {
        "Facebook": (bool(config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN),
                     [k for k in ("FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_ACCESS_TOKEN")
                      if not getattr(config, k)], _fb_todays_post),
        "Threads": (bool(config.THREADS_ACCESS_TOKEN), ["THREADS_ACCESS_TOKEN"], _th_todays_post),
        "Instagram": (bool(config.INSTAGRAM_USER_ID and (config.INSTAGRAM_ACCESS_TOKEN or
                                                         config.FACEBOOK_PAGE_ACCESS_TOKEN)),
                      ["INSTAGRAM_USER_ID"], _ig_todays_post),
    }
    todo, failed = [], False
    _IG_LINE["line"] = date_line
    only = {{"ig": "instagram", "fb": "facebook"}.get(p, p)
            for p in (p.strip().lower() for p in config.POST_PLATFORMS.split(",")) if p}
    for name, (ready, keys, todays) in checks.items():
        if only and name.lower() not in only:
            print("[fb_post] {}: not in POST_PLATFORMS; skipped".format(name))
            continue
        if not ready:
            print("[fb_post] {}: {} empty; skipped. Add it as a repository secret under "
                  "Settings -> Secrets and variables -> Actions (not as an environment "
                  "secret).".format(name, " and ".join(keys)))
            continue
        if force:
            todo.append(name)
            continue
        try:
            dup = todays(date_line, day, limit)
        except (RuntimeError, requests.RequestException) as exc:
            print("[fb_post] {}: {}; skipped".format(name, exc))
            failed = True
            continue
        if dup:
            print("[fb_post] {}: this post is already up (post {}, \"{}\"); skipped. "
                  "Use --force to post again.".format(name, dup, date_line))
        else:
            todo.append(name)
    return todo, failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true",
                    help="post even if today's post is already up")
    ap.add_argument("--region", choices=["asia", "th", "tech"],
                    help="another news post instead of the 07:30 one: asia = Asia + Europe "
                         "(17:30), th = the Thai stock market (09:30), tech = technology (12:30)")
    ap.add_argument("--save-parts", metavar="FILE",
                    help="write the post's pieces (JSON) for its video (jobs/news_video.py)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    from . import ai_news, news_rank
    if args.region == "th" and not args.force and th_closed_today():
        return 0
    todo, failed = [], False
    if not args.dry_run:
        # before the slow news fetch + AI call
        todo, failed = platforms(args.force, ai_news.post_date_line(args.region))
        if not todo:
            print("[fb_post] nothing to post")
            return 1 if failed else 0

    news = fetch_news(args.region)
    # no other region's news, nothing our last posts had
    done = news_rank.posted()
    dropped = news_rank.drop(news, args.region, done)
    print("[fb_post] {} stories of the last posts remembered; dropped {} headlines:".format(
        len(done), len(dropped)))
    for line in dropped:
        print("  " + line)
    points = recent_points()
    print("[fb_post] {} points of the recent posts on the Page go to the AI as already posted".format(
        len(points)))
    social = ai_news.build_social(news, args.region, points)
    if not social or not social.get("facebook"):
        print("[fb_post] the AI gave no usable post; nothing posted")
        return 1
    message = social["facebook"].strip()
    thread = [t.strip() for t in social.get("threads") or [] if t.strip()]
    image = news_card(social.get("card") or {}, args.region)
    print("[fb_post] image: {}".format(image or "none (text only)"))
    if args.save_parts:
        save_parts(Path(args.save_parts), social, args.region)

    if args.dry_run:
        show(message, thread, "dry run ({}); this would be posted".format(social.get("model")))
        print("[fb_post] the stories it would remember: " + " | ".join(
            s["title"][:60] for s in social.get("picked") or []))
        return 0
    posted = []
    failed = publish(todo, message, thread, social.get("model"), image=image, done=posted) or failed
    if posted:
        news_rank.remember(social.get("picked") or [], args.region)
    return 1 if failed else 0


def save_parts(path: Path, social: dict, region: Optional[str]) -> None:
    """Write the post's pieces for its video (jobs/news_video.py); a failure is only logged."""
    from . import ai_news
    parts = dict(social.get("video") or {}, region=region, series=ai_news._profile(region)["series"],
                 day=datetime.now(timezone(timedelta(hours=7))).date().isoformat())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(parts, ensure_ascii=False, indent=1), encoding="utf-8")
        print("[fb_post] the post's pieces for its video: {}".format(path))
    except OSError as exc:
        print("[fb_post] can't write the pieces for the video ({})".format(exc))


def fetch_news(region: Optional[str]) -> dict:
    """The news of the post's feeds (US, or the region's), from its lookback."""
    from . import news as news_job, news_rank
    print("[fb_post] fetching the {} news...".format(
        {"asia": "Asia + Europe", "th": "Thai stock market", "tech": "technology"}.get(region, "US")))
    if region == "asia":
        news = news_job.gather_news(news_job.ASIA_FEEDS, config.ASIA_LOOKBACK_HOURS,
                                    config.ASIA_PER_SOURCE)
    elif region == "th":
        news = news_job.gather_news(news_job.TH_FEEDS, th_lookback(), config.TH_PER_SOURCE)
    elif region == "tech":
        news = news_job.gather_news(news_job.TECH_FEEDS, config.TECH_LOOKBACK_HOURS,
                                    config.TECH_PER_SOURCE, keep=news_rank.tech_ok)
    else:
        news = news_job.gather_news(news_job.US_FEEDS, config.NEWS_POST_LOOKBACK_HOURS)
    print("[fb_post] news: " + ", ".join(
        "{} {}".format(s["source"], len(s["items"])) for s in news["sections"]))
    return news


def set_closed(day) -> Optional[str]:
    """Why the SET is closed on `day` (a weekend or a holiday in
    jobs/th_calendar.json), else None. An unreadable calendar counts as open."""
    if day.weekday() >= 5:
        return "weekend"
    try:
        events = json.loads(config.TH_CALENDAR_JSON.read_text(encoding="utf-8")).get("events") or []
    except (OSError, ValueError) as exc:
        print("[fb_post] can't read {} ({}); holidays not checked".format(
            config.TH_CALENDAR_JSON.name, exc))
        return None
    holidays = [e for e in events if e.get("kind") == "holiday"]
    for e in holidays:
        if e.get("date") == day.isoformat():
            return e.get("title") or "holiday"
    if not any(str(e.get("date", "")).startswith(str(day.year)) for e in holidays):
        print("[fb_post] WARNING: {} lists no SET holidays for {}; add them (see its note) "
              "or holiday posts go out".format(config.TH_CALENDAR_JSON.name, day.year))
    return None


def th_closed_today() -> bool:
    """True (logged) when the SET is closed today: no Thai post."""
    closed = set_closed(datetime.now(timezone(timedelta(hours=7))).date())
    if closed:
        print("[fb_post] the SET is closed today ({}); no Thai post. "
              "Use --force to post anyway.".format(closed))
    return bool(closed)


def th_lookback() -> int:
    """Hours of news for the Thai post: TH_LOOKBACK_HOURS, plus the weekend on Monday."""
    monday = datetime.now(timezone(timedelta(hours=7))).weekday() == 0
    return config.TH_LOOKBACK_HOURS + (48 if monday else 0)


def news_card(card: dict, region: Optional[str] = None) -> Optional[Path]:
    """The news post's card image (the hook and the news points), or None."""
    from . import ai_news, post_card
    return post_card.news_card(
        ai_news._profile(region)["series"],
        ai_news.th_date(datetime.now(timezone(timedelta(hours=7))).date()),
        card.get("hook") or "", card.get("points") or [], card.get("sources") or "")


def show(message: str, thread: List[str], title: str) -> None:
    """Print the Facebook post and each Threads part with its length."""
    from .ai_news import _tlen
    print("[fb_post] {}.".format(title))
    if message:
        print("\n===== Facebook =====\n" + message)
    for n, t in enumerate(thread, 1):
        print("\n===== Threads {}/{} ({} characters) =====\n{}".format(n, len(thread), _tlen(t), t))


def _fb_with_image(message: str, image: Path, photo: dict) -> str:
    """The Facebook post with the image (its photo id kept in `photo` for the
    Threads link); as text only when Facebook refuses the photo."""
    try:
        got = _fb_photo(image, message)
    except RuntimeError as exc:  # refused: nothing is up, so post it as text
        print("[fb_post] Facebook: {}; posting text only".format(exc))
        return _fb_post(message)
    photo["id"] = got["id"]
    return "https://www.facebook.com/" + (got.get("post_id") or got["id"])


def _image_link(image: Path, photo: dict) -> Optional[str]:
    """A public link to the image for Threads (which only takes a link): the
    Facebook post's photo, else a hidden Page photo. None (logged) when there is
    none; Threads then goes up as text."""
    try:
        if not photo.get("id"):
            if not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
                print("[fb_post] Threads: no Facebook settings to host the image; text only")
                return None
            photo["id"] = _fb_photo(image, published=False)["id"]
        return _fb_image_url(photo["id"])
    except (RuntimeError, requests.RequestException) as exc:
        print("[fb_post] Threads: no link for the image ({}); text only".format(exc))
        return None


def publish(todo: List[str], message: str, thread: List[str], model=None,
            image: Optional[Path] = None, done: Optional[List[str]] = None) -> bool:
    """Post to each platform in todo (Facebook: message, Threads: the thread),
    with the image when given; True when one of them failed (the others are
    still posted). The platforms posted to are added to `done`."""
    failed, photo, ok = False, {}, []
    ig_line = _IG_LINE["line"]
    posts = {"Facebook": lambda: _fb_with_image(message, image, photo) if image else _fb_post(message),
             "Threads": lambda: _th_post(thread, _image_link(image, photo) if image else None),
             "Instagram": lambda: _ig_post(message, image, photo, ig_line or _date_line(message))}
    for name in todo:
        if name == "Threads" and not thread:
            print("[fb_post] Threads: no thread in the post; skipped")
            failed = True
            continue
        if name == "Instagram" and not image:
            print("[fb_post] Instagram: no card image (Instagram has no text-only posts); skipped")
            continue
        try:
            link = posts[name]()
        except requests.RequestException as exc:
            print("[fb_post] {}: request failed ({}); check it before running again".format(
                name, type(exc).__name__))
            failed = True
            continue
        except RuntimeError as exc:
            print("[fb_post] {}: {}".format(name, exc))
            failed = True
            continue
        print("[fb_post] {}: posted{}: {}".format(name, " ({})".format(model) if model else "", link))
        ok.append(name)
        if done is not None:
            done.append(name)
    show(message if "Facebook" in todo else "",
         thread if "Threads" in todo else [], "posted to " + (", ".join(ok) or "nothing"))
    return failed


if __name__ == "__main__":
    sys.exit(main())
