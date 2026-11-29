"""Post a video to TikTok (Content Posting API, direct post, file upload).
Used by jobs/video_post.py for the world market video.

Tokens: the account authorizes the TikTok app once (TikTok login, scope
video.publish); that gives an access token (valid 24 hours) and a refresh token
(valid a year). The first pair comes from the GitHub secrets TIKTOK_ACCESS_TOKEN
/ TIKTOK_REFRESH_TOKEN; each refresh is saved in Upstash Redis (TOKEN_KEY), which
later runs read first. When the refresh token expires, authorize the account
again and put the new pair in the secrets.

Repeat check: TikTok gives no list of the account's videos without another
permission, so each posted video leaves a mark in Redis (POSTED_KEY + date line).
The mark is written only after TikTok accepted the video.

Privacy: TIKTOK_PRIVACY_LEVEL, else public when the account allows it. Until
TikTok has audited the app, it refuses public posts; then the video goes up
private (SELF_ONLY) instead.
"""
import time
from pathlib import Path
from typing import Dict, Optional

import requests

from . import config, redis_store

API = "https://open.tiktokapis.com/v2"
TOKEN_KEY = "stock-screener:tiktok-token"
POSTED_KEY = "stock-screener:tiktok-posted:"
_EARLY = 300            # refresh when the access token has less than this many seconds left


def ready() -> Optional[str]:
    """None when TikTok can be posted to, else what is missing."""
    missing = [k for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN")
               if not getattr(config, k)]
    if missing:
        return "{} empty".format(" / ".join(missing))
    if not redis_store.is_configured():
        return "UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN empty (needed for tokens and the repeat check)"
    return None


def posted(date_line: str) -> Optional[Dict]:
    """The mark of this date line's video ({"publish_id", "at"}), or None."""
    return redis_store.get_json(POSTED_KEY + date_line)


def _mark(date_line: str, publish_id: str) -> None:
    # 40 days: long after any rerun of the same session / week
    redis_store.set_json(POSTED_KEY + date_line, {"publish_id": publish_id, "at": int(time.time())},
                         ex=40 * 86400)


def _error(r: requests.Response) -> str:
    try:
        body = r.json()
        err = body.get("error") or {}
        return "HTTP {}: {} {}".format(r.status_code, err.get("code") or body.get("error"),
                                       err.get("message") or body.get("error_description") or "")
    except ValueError:
        return "HTTP {}: {}".format(r.status_code, r.text[:200])


def _ok(r: requests.Response) -> bool:
    if r.status_code != 200:
        return False
    try:
        return (r.json().get("error") or {}).get("code", "ok") == "ok"
    except ValueError:
        return False


def access_token() -> str:
    """A valid access token: the saved one, or a refreshed one (then saved). Raises."""
    saved = redis_store.get_json(TOKEN_KEY) or {}
    if saved.get("access_token") and saved.get("expires_at", 0) > time.time() + _EARLY:
        return saved["access_token"]
    refresh = saved.get("refresh_token") or config.TIKTOK_REFRESH_TOKEN
    r = requests.post("{}/oauth/token/".format(API), timeout=30, data={
        "client_key": config.TIKTOK_CLIENT_KEY, "client_secret": config.TIKTOK_CLIENT_SECRET,
        "grant_type": "refresh_token", "refresh_token": refresh},
        headers={"Content-Type": "application/x-www-form-urlencoded", "Cache-Control": "no-cache"})
    body = r.json() if r.status_code == 200 else {}
    if not body.get("access_token") or not body.get("refresh_token"):
        raise RuntimeError("TikTok token refresh failed ({}); if the refresh token expired, authorize "
                           "the account again and update TIKTOK_REFRESH_TOKEN".format(_error(r)))
    now = time.time()
    redis_store.set_json(TOKEN_KEY, {
        "access_token": body["access_token"], "refresh_token": body["refresh_token"],
        "expires_at": now + int(body.get("expires_in") or 0),
        "refresh_expires_at": now + int(body.get("refresh_expires_in") or 0),
        "open_id": body.get("open_id")})
    return body["access_token"]


def caption(text: str) -> str:
    """TikTok merges plain line breaks and drops empty lines in API captions:
    CRLF breaks, and an invisible braille blank (U+2800) on empty lines."""
    return "\r\n".join(line if line.strip() else "⠀" for line in text.split("\n"))[:2200]


def publish(video: Path, text: str, date_line: str) -> str:
    """Post the video with the caption; TikTok's publish id. Marks the date line as
    posted once TikTok has accepted it. Raises when it fails."""
    token = access_token()
    auth = {"Authorization": "Bearer " + token, "Content-Type": "application/json; charset=UTF-8"}
    r = requests.post("{}/post/publish/creator_info/query/".format(API), headers=auth, timeout=30)
    if not _ok(r):
        raise RuntimeError("TikTok creator info failed: " + _error(r))
    options = (r.json().get("data") or {}).get("privacy_level_options") or []
    privacy = config.TIKTOK_PRIVACY_LEVEL or (
        "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in options else (options or ["SELF_ONLY"])[0])
    data = video.read_bytes()

    def init(level: str) -> requests.Response:
        return requests.post("{}/post/publish/video/init/".format(API), headers=auth, timeout=60, json={
            "post_info": {"title": caption(text), "privacy_level": level,
                          "disable_comment": False, "disable_duet": False, "disable_stitch": False,
                          "is_aigc": True},          # TikTok's "AI-generated" label (AI voice)
            "source_info": {"source": "FILE_UPLOAD", "video_size": len(data),
                            "chunk_size": len(data), "total_chunk_count": 1}})

    r = init(privacy)
    if not _ok(r) and privacy != "SELF_ONLY" and "unaudited_client" in r.text:
        print("[tiktok_post] the app isn't audited by TikTok yet: {} refused, posting private "
              "(SELF_ONLY)".format(privacy))
        privacy = "SELF_ONLY"
        r = init(privacy)
    if not _ok(r):
        raise RuntimeError("TikTok refused the post: " + _error(r))
    got = r.json().get("data") or {}
    publish_id, upload_url = got.get("publish_id"), got.get("upload_url")
    if not publish_id or not upload_url:
        raise RuntimeError("TikTok gave no upload address: {}".format(r.text[:200]))
    up = requests.put(upload_url, data=data, timeout=600, headers={
        "Content-Type": "video/mp4", "Content-Range": "bytes 0-{}/{}".format(len(data) - 1, len(data))})
    if up.status_code not in (200, 201):
        raise RuntimeError("the TikTok upload failed: HTTP {} {}".format(up.status_code, up.text[:200]))
    _mark(date_line, publish_id)   # TikTok has the video: don't post it again
    try:
        _wait(auth, publish_id)
    except RuntimeError:
        redis_store._command("DEL", POSTED_KEY + date_line)   # it didn't go up: the next run tries again
        raise
    print("[tiktok_post] privacy: {}".format(privacy))
    return publish_id


def _wait(auth: Dict, publish_id: str, most: int = 300) -> None:
    """Follow the post until TikTok has published it; raises when TikTok reports it failed."""
    end, status = time.time() + most, ""
    while time.time() < end:
        time.sleep(10)
        try:
            r = requests.post("{}/post/publish/status/fetch/".format(API), headers=auth, timeout=30,
                              json={"publish_id": publish_id})
            got = (r.json().get("data") or {}) if r.status_code == 200 else {}
        except (requests.RequestException, ValueError):
            continue
        status = got.get("status") or status
        if status == "PUBLISH_COMPLETE":
            return
        if status == "FAILED":
            raise RuntimeError("TikTok couldn't publish the video: {}".format(got.get("fail_reason")))
    print("[tiktok_post] still processing after {}s ({}); check the account".format(most, status or "?"))
