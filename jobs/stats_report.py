"""Weekly stats email: which post series get views, on which platform, at what time.

Reads the numbers of last week's posts from the platforms (read-only) and emails a
report: per platform and per series the posts, views and engagement, the posting
hours (Thai time), the best and weakest posts, and each series' change from the
week before.

A post's series is found by the series name in its date line (e.g. "📚
ความรู้การลงทุนประจำสัปดาห์ | ..."); the longest name that fits wins, so
"เจาะหุ้นก่อนงบ" is not counted as "เจาะหุ้น".

Platforms:
  - Threads: views, likes, replies, reposts, quotes, shares of each main post
    (THREADS_ACCESS_TOKEN with threads_manage_insights).
  - YouTube: views, likes, comments of each Short / long video (YOUTUBE_* with the
    youtube.readonly scope jobs/youtube_post.py already asks for).
  - Facebook Reels: likes and comments; plays only when the Page token has
    read_insights (the report says when it is missing). Facebook text posts are
    not read (that needs pages_read_user_content); Threads carries the same texts.
  - TikTok: not read (the app has only video.publish; reading videos needs video.list).

The week: the 7 Thai days before today. The newest posts have had less time to
collect views, so the week before is compared with the numbers stored when that
report ran (Upstash Redis, SNAP_KEY), not with today's numbers of older posts.

Usage:
    python -m jobs.stats_report            # email the report
    python -m jobs.stats_report --dry      # write jobs/.cache/stats_preview.html and print it only
    python -m jobs.stats_report --days 28  # a longer period (not stored for the week-over-week)
"""
import argparse
import html
import statistics
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import requests

from . import config, redis_store

WHO = "stats_report"
TH = timezone(timedelta(hours=7))
GRAPH_URL = "https://graph.facebook.com/v21.0"
THREADS_URL = "https://graph.threads.net/v1.0"
SNAP_KEY = "stock-screener:stats-week:"     # + the week's last day (YYYY-MM-DD): {platform: {series: [posts, views]}}
SNAP_DAYS = 120
LONG_SECONDS = 180                           # YouTube: longer than this is a long video, else a Short
_TH_METRICS = "views,likes,replies,reposts,quotes,shares"
OTHER = "(other)"


def _log(msg: str) -> None:
    print("[{}] {}".format(WHO, msg), flush=True)


def _get(url: str, **params) -> Tuple[int, dict]:
    try:
        r = requests.get(url, params=params, timeout=30)
    except requests.RequestException as exc:
        return 0, {"error": {"message": type(exc).__name__}}
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {"error": {"message": r.text[:200]}}


def _err(body: dict) -> str:
    e = body.get("error") or {}
    return str(e.get("message") or e)[:200]


# ---------- series ----------

def series_names() -> Dict[str, list]:
    """{"series": every series name a date line can carry, longest first; "stories":
    (a story's name, its series' name), longest first}. Story posts carry the story's
    name (e.g. "Nokia", "วิกฤตต้มยำกุ้ง 1997"), not the series'."""
    names = [getattr(config, k) for k in dir(config) if k.endswith("_SERIES") and isinstance(getattr(config, k), str)]
    stories = []
    try:   # the story videos and the on-demand topic label live in their modules
        import json
        from . import story_video, topic_post
        names += [s["name_th"] for s in story_video.SERIES.values()] + [topic_post._TH_DEEP]
        for s in story_video.SERIES.values():
            path = config.REPO_ROOT / "jobs" / s["file"]
            for st in json.loads(path.read_text(encoding="utf-8"))["stories"]:
                key = str(st.get("name_th") or "").split(":")[0].strip()
                if len(key) >= 4:
                    stories.append((key, s["name_th"]))
    except Exception as exc:   # noqa: BLE001 -- only a few names fewer
        _log("story / topic names not loaded ({}); those posts may show as {}".format(type(exc).__name__, OTHER))
    return {"series": sorted({n.strip() for n in names if n and n.strip()}, key=len, reverse=True),
            "stories": sorted(set(stories), key=lambda kv: len(kv[0]), reverse=True)}


def series_of(text: str, names: Dict[str, list]) -> str:
    """The series of a post: the series name in its first lines (the date line); else a
    topic post's 📌 headline; else a story's name in its first lines; else a series name
    anywhere; else OTHER."""
    text = text or ""
    head = text[:500]
    got = next((n for n in names["series"] if n in head), None)
    if got:
        return got
    if text.lstrip().startswith("\U0001f4cc"):   # the topic post opens with its headline (jobs/topic_post.py)
        return config.TOPIC_SERIES
    got = next((label for key, label in names["stories"] if key in head), None)
    return got or next((n for n in names["series"] if n in text), OTHER)


def _first_line(text: str) -> str:
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    return line if len(line) <= 90 else line[:89] + "…"


def _when(stamp: str) -> Optional[datetime]:
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            t = datetime.strptime(stamp, fmt)
            return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(TH)
        except (TypeError, ValueError):
            continue
    return None


def _item(platform: str, when: datetime, text: str, link: str, names: Dict[str, list], views: Optional[int],
          acts: int, label: Optional[str] = None) -> Dict:
    return {"platform": platform, "when": when, "series": label or series_of(text, names),
            "line": _first_line(text), "link": link, "views": views, "acts": acts}


# ---------- platforms ----------

def threads_items(start: datetime, end: datetime, names: Dict[str, list], notes: List[str]) -> List[Dict]:
    """Main Threads posts of [start, end) with their insights."""
    if not config.THREADS_ACCESS_TOKEN:
        notes.append("Threads: THREADS_ACCESS_TOKEN is not set; left out.")
        return []
    tok = config.THREADS_ACCESS_TOKEN
    url = "{}/{}/threads".format(THREADS_URL, config.THREADS_USER_ID)
    params = {"fields": "id,text,timestamp,permalink,media_type", "limit": 100, "access_token": tok,
              "since": int(start.timestamp()), "until": int(end.timestamp())}
    posts = []
    while url:
        code, body = _get(url, **params)
        if code != 200:
            notes.append("Threads: reading the posts failed ({}).".format(_err(body)))
            break
        posts += body.get("data") or []
        url, params = (body.get("paging") or {}).get("next"), {}
    out, denied = [], False
    for p in posts:
        when = _when(p.get("timestamp"))
        if not when or not (start <= when < end) or p.get("media_type") == "REPOST_FACADE":
            continue
        vals = {}
        if not denied:
            code, body = _get("{}/{}/insights".format(THREADS_URL, p["id"]), metric=_TH_METRICS, access_token=tok)
            if code == 200:
                vals = {m.get("name"): ((m.get("values") or [{}])[0].get("value") or 0) for m in body.get("data") or []}
            else:
                denied = True
                notes.append("Threads: insights refused ({}); the token needs threads_manage_insights.".format(_err(body)))
        acts = sum(int(vals.get(k) or 0) for k in ("likes", "replies", "reposts", "quotes", "shares"))
        out.append(_item("Threads", when, p.get("text") or "", p.get("permalink") or "", names,
                         int(vals["views"]) if "views" in vals else None, acts))
    _log("Threads: {} posts".format(len(out)))
    return out


def youtube_items(start: datetime, end: datetime, names: Dict[str, list], notes: List[str]) -> List[Dict]:
    """YouTube uploads of [start, end): Shorts and long videos."""
    if not (config.YOUTUBE_CLIENT_ID and config.YOUTUBE_REFRESH_TOKEN):
        notes.append("YouTube: YOUTUBE_CLIENT_ID / YOUTUBE_REFRESH_TOKEN are not set; left out.")
        return []
    from . import youtube_post as yp
    try:
        head = {"Authorization": "Bearer " + yp.access_token()}
        r = requests.get(yp.API + "/channels", params={"part": "contentDetails", "mine": "true"},
                         headers=head, timeout=30)
        r.raise_for_status()
        uploads = r.json()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids, page = [], None
        while True:   # newest first: stop at the first upload before `start`
            r = requests.get(yp.API + "/playlistItems", headers=head, timeout=30, params=dict(
                {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}, **({"pageToken": page} if page else {})))
            r.raise_for_status()
            body = r.json()
            old = False
            for it in body.get("items") or []:
                when = _when(it["contentDetails"].get("videoPublishedAt"))
                if when and when < start:
                    old = True
                elif when and when < end:
                    ids.append(it["contentDetails"]["videoId"])
            page = body.get("nextPageToken")
            if old or not page:
                break
        videos = []
        for i in range(0, len(ids), 50):
            r = requests.get(yp.API + "/videos", headers=head, timeout=30, params={
                "part": "snippet,statistics,contentDetails,status", "id": ",".join(ids[i:i + 50])})
            r.raise_for_status()
            videos += r.json().get("items") or []
    except (requests.RequestException, RuntimeError, KeyError, IndexError, ValueError) as exc:
        notes.append("YouTube: reading the videos failed ({}).".format(str(exc)[:200]))
        return []
    out = []
    for v in videos:
        if v.get("status", {}).get("privacyStatus") != "public":
            continue
        sn, st = v["snippet"], v.get("statistics") or {}
        long = _seconds(v["contentDetails"].get("duration", "")) > LONG_SECONDS
        text = "{}\n{}".format(sn.get("title", ""), sn.get("description", ""))
        label = series_of(text, names)
        if label == OTHER and long:
            label = "(long video)"
        out.append(_item("YouTube long" if long else "YouTube Shorts", _when(sn.get("publishedAt")), text,
                         "https://youtu.be/" + v["id"], names, int(st.get("viewCount") or 0),
                         int(st.get("likeCount") or 0) + int(st.get("commentCount") or 0), label))
    _log("YouTube: {} videos".format(len(out)))
    return out


def _seconds(iso: str) -> int:
    """ISO 8601 duration ("PT1M5S") in seconds."""
    n, total = "", 0
    for ch in iso.replace("PT", "").replace("P", ""):
        if ch.isdigit():
            n += ch
        else:
            total += int(n or 0) * {"H": 3600, "M": 60, "S": 1}.get(ch, 0)
            n = ""
    return total


def facebook_items(start: datetime, end: datetime, names: Dict[str, list], notes: List[str]) -> List[Dict]:
    """Facebook Reels of [start, end) (likes, comments; plays with read_insights)."""
    if not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
        notes.append("Facebook: FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN are not set; left out.")
        return []
    tok = config.FACEBOOK_PAGE_ACCESS_TOKEN
    notes.append("Facebook text posts: not included (reading them needs the pages_read_user_content and "
                 "read_insights permissions on the Page token); Threads carries the same texts.")
    url = "{}/{}/video_reels".format(GRAPH_URL, config.FACEBOOK_PAGE_ID)
    params = {"fields": "description,created_time,permalink_url,likes.summary(true).limit(0),"
                        "comments.summary(true).limit(0)", "limit": 50, "access_token": tok}
    reels, done = [], False
    while url and not done:
        code, body = _get(url, **params)
        if code != 200:
            notes.append("Facebook Reels: reading them failed ({}).".format(_err(body)))
            break
        for v in body.get("data") or []:
            when = _when(v.get("created_time"))
            if when and when < start:
                done = True
            elif when and when < end:
                reels.append((when, v))
        url, params = (body.get("paging") or {}).get("next"), {}
    out, plays = [], True
    for when, v in reels:
        views = None
        if plays:
            code, body = _get("{}/{}/video_insights".format(GRAPH_URL, v["id"]),
                              metric="blue_reels_play_count", access_token=tok)
            if code == 200:
                views = int(((body.get("data") or [{}])[0].get("values") or [{}])[0].get("value") or 0)
            else:
                plays = False
                notes.append("Facebook Reels: plays left out; they need the read_insights permission "
                             "on the Page token (likes and comments are shown).")
        acts = sum(int(((v.get(k) or {}).get("summary") or {}).get("total_count") or 0) for k in ("likes", "comments"))
        out.append(_item("Facebook Reels", when, v.get("description") or "", v.get("permalink_url") or "",
                         names, views, acts))
    for it in out:
        if it["link"].startswith("/"):
            it["link"] = "https://www.facebook.com" + it["link"]
    _log("Facebook Reels: {} reels".format(len(out)))
    return out


# ---------- numbers ----------

def summarize(items: List[Dict]) -> Dict[str, Dict]:
    """Per series: posts, views (sum, average, median; None without views), interactions,
    engagement (interactions / views), best item."""
    groups: Dict[str, List[Dict]] = {}
    for it in items:
        groups.setdefault(it["series"], []).append(it)
    out = {}
    for name, its in groups.items():
        views = [it["views"] for it in its if it["views"] is not None]
        acts = sum(it["acts"] for it in its)
        total = sum(views) if views else None
        out[name] = {"posts": len(its), "views": total, "avg": total / len(views) if views else None,
                     "median": statistics.median(views) if views else None, "acts": acts,
                     "eng": acts / total if total else None,
                     "best": max(its, key=lambda i: (i["views"] or 0, i["acts"]))}
    return out


def by_hour(items: List[Dict]) -> List[Tuple[int, int, Optional[float]]]:
    """(Thai hour, posts, average views) for each hour with posts."""
    hours: Dict[int, List[Dict]] = {}
    for it in items:
        hours.setdefault(it["when"].hour, []).append(it)
    out = []
    for h in sorted(hours):
        views = [it["views"] for it in hours[h] if it["views"] is not None]
        out.append((h, len(hours[h]), sum(views) / len(views) if views else None))
    return out


def snapshot(items: List[Dict]) -> Dict[str, Dict[str, List[int]]]:
    snap: Dict[str, Dict[str, List[int]]] = {}
    for it in items:
        row = snap.setdefault(it["platform"], {}).setdefault(it["series"], [0, 0])
        row[0] += 1
        row[1] += it["views"] or 0
    return snap


# ---------- the email ----------

_CSS = ("body{font-family:Arial,sans-serif;color:#222;max-width:820px}h2{margin:26px 0 6px;font-size:18px}"
        "table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0 4px}"
        "th,td{border-bottom:1px solid #e5e5e5;padding:5px 7px;text-align:left;vertical-align:top}"
        "th{background:#f5f5f5}td.n,th.n{text-align:right;white-space:nowrap}"
        ".up{color:#0a7d33}.down{color:#c0392b}.note{color:#666;font-size:12px;margin:2px 0}"
        "a{color:#1a5fb4;text-decoration:none}")


def _n(v, pct=False) -> str:
    if v is None:
        return "–"
    return "{:.1f}%".format(v * 100) if pct else "{:,.0f}".format(v)


def _change(now: Optional[float], before: Optional[float]) -> str:
    if now is None or not before:
        return "–"
    ch = now / before - 1
    return '<span class="{}">{:+.0f}%</span>'.format("up" if ch >= 0 else "down", ch * 100)


def _link(it: Dict) -> str:
    e = html.escape
    return '<a href="{}">{}</a>'.format(e(it["link"]), e(it["line"] or it["series"])) if it["link"] else e(it["line"])


def platform_html(platform: str, items: List[Dict], before: Dict[str, List[int]]) -> str:
    e = html.escape
    rows = summarize(items)
    with_views = any(r["views"] is not None for r in rows.values())
    order = sorted(rows.items(), key=lambda kv: (kv[1]["avg"] or 0, kv[1]["acts"] / kv[1]["posts"]), reverse=True)
    out = ["<h2>{}</h2>".format(e(platform))]
    total_v = sum(r["views"] or 0 for r in rows.values())
    total_a = sum(r["acts"] for r in rows.values())
    prev_posts = sum(v[0] for v in before.values())
    prev_avg = sum(v[1] for v in before.values()) / prev_posts if prev_posts else None
    avg = total_v / len(items) if with_views and items else None
    out.append('<p class="note">{} posts · {} views · {} interactions · {} views a post{}</p>'.format(
        len(items), _n(total_v if with_views else None), _n(total_a), _n(avg),
        " (week before: {}, {})".format(_n(prev_avg), _change(avg, prev_avg)) if prev_avg else ""))
    if not with_views and not total_a:   # nothing to rank (e.g. Reels without read_insights)
        return "\n".join(out)
    out.append('<table><tr><th>Series</th><th class="n">Posts</th><th class="n">Avg views</th>'
               '<th class="n">Median</th><th class="n">Engagement</th><th class="n">vs week before</th>'
               '<th>Best post</th></tr>')
    for name, r in order:
        b = before.get(name)
        out.append('<tr><td>{}</td><td class="n">{}</td><td class="n">{}</td><td class="n">{}</td>'
                   '<td class="n">{}</td><td class="n">{}</td><td>{} <span class="note">({})</span></td></tr>'.format(
                       e(name), r["posts"], _n(r["avg"]), _n(r["median"]),
                       _n(r["eng"], pct=True) if with_views else _n(r["acts"] / r["posts"]) + " a post",
                       _change(r["avg"], b[1] / b[0] if b and b[0] else None), _link(r["best"]),
                       _n(r["best"]["views"]) + " views" if with_views else _n(r["best"]["acts"]) + " interactions"))
    out.append("</table>")
    if with_views and len(items) >= 4:
        hours = by_hour(items)
        out.append('<p class="note"><b>By posting hour (Thai time), average views:</b> {}</p>'.format(" · ".join(
            "{:02d}:00 {} ({} post{})".format(h, _n(v), n, "" if n == 1 else "s") for h, n, v in hours)))
        ranked = sorted((i for i in items if i["views"] is not None), key=lambda i: i["views"], reverse=True)
        k = min(5, len(ranked) // 2)
        if k:
            out.append('<p class="note"><b>Top {}:</b></p><ol class="note">{}</ol>'.format(k, "".join(
                "<li>{} views · {} – {}</li>".format(_n(i["views"]), e(i["series"]), _link(i)) for i in ranked[:k])))
            out.append('<p class="note"><b>Weakest {}:</b></p><ol class="note">{}</ol>'.format(k, "".join(
                "<li>{} views · {} – {}</li>".format(_n(i["views"]), e(i["series"]), _link(i)) for i in ranked[-k:])))
    return "\n".join(out)


def build_html(items: List[Dict], start: datetime, end: datetime, before: Dict, notes: List[str]) -> str:
    e = html.escape
    last = end - timedelta(days=1)
    head = "<h1 style='font-size:21px'>Post stats {} – {}</h1>".format(start.strftime("%d %b"), last.strftime("%d %b %Y"))
    parts = [head, '<p class="note">Views and interactions so far (posts of the last day are still growing). '
                   'Engagement = (likes + replies + reposts + quotes + shares, or likes + comments) / views. '
                   'Hours mix series: a good hour may just be a good series.</p>']
    for platform in ("Threads", "YouTube Shorts", "YouTube long", "Facebook Reels"):
        its = [i for i in items if i["platform"] == platform]
        if its:
            parts.append(platform_html(platform, its, before.get(platform) or {}))
    if notes:
        parts.append("<h2>Notes</h2><ul class='note'>{}</ul>".format("".join("<li>{}</li>".format(e(n)) for n in notes)))
    return "<!doctype html><html><head><meta charset='utf-8'><style>{}</style></head><body>{}</body></html>".format(
        _CSS, "\n".join(parts))


def text_summary(items: List[Dict]) -> str:
    lines = []
    for platform in ("Threads", "YouTube Shorts", "YouTube long", "Facebook Reels"):
        its = [i for i in items if i["platform"] == platform]
        if not its:
            continue
        lines.append("== {} ({} posts)".format(platform, len(its)))
        for name, r in sorted(summarize(its).items(), key=lambda kv: kv[1]["avg"] or 0, reverse=True):
            lines.append("  {:<44} posts {:>3}  avg views {:>7}  median {:>7}  eng {:>6}".format(
                name[:44], r["posts"], _n(r["avg"]), _n(r["median"]), _n(r["eng"], pct=True)))
    return "\n".join(lines)


# ---------- job ----------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry", action="store_true", help="write jobs/.cache/stats_preview.html; no email, nothing stored")
    ap.add_argument("--days", type=int, default=7, help="the period: the N Thai days before today (default 7)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    end = datetime.now(TH).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=args.days)
    names, notes = series_names(), []
    items = (threads_items(start, end, names, notes) + youtube_items(start, end, names, notes)
             + facebook_items(start, end, names, notes))
    notes.append("TikTok: not included (the app can only publish; reading videos needs the video.list scope).")
    if not items:
        _log("no posts found in the period; nothing to report")
        for n in notes:
            _log(n)
        return 1

    weekly = args.days == 7
    before = {}
    if weekly and redis_store.is_configured():
        try:
            before = redis_store.get_json(SNAP_KEY + (start - timedelta(days=1)).date().isoformat()) or {}
        except redis_store.RedisError as exc:
            notes.append("Week before: not read ({}).".format(type(exc).__name__))
    if weekly and not before:
        notes.append("Week before: no stored numbers yet (they are stored from this report on).")

    page = build_html(items, start, end, before, notes)
    print(text_summary(items))
    for n in notes:
        _log(n)
    if args.dry:
        out = config.REPO_ROOT / "jobs" / ".cache" / "stats_preview.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page, encoding="utf-8")
        _log("preview: {}".format(out))
        return 0

    from .notify import send_email
    last = end - timedelta(days=1)
    send_email(page, subject="Post stats {} – {}".format(start.strftime("%d %b"), last.strftime("%d %b %Y")))
    if weekly and redis_store.is_configured():
        try:
            redis_store.set_json(SNAP_KEY + last.date().isoformat(), snapshot(items), ex=SNAP_DAYS * 86400)
        except redis_store.RedisError as exc:
            _log("this week's numbers not stored ({})".format(type(exc).__name__))
    return 0


if __name__ == "__main__":
    sys.exit(main())
