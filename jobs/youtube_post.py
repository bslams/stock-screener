"""Post a video to YouTube as a Short (YouTube Data API v3, resumable upload).
Used by jobs/video_post.py, so every video job (market, topic, quote, house view,
concept, earnings, health, proof) also goes to YouTube.

A vertical (1080x1920) video of at most 3 minutes is a Short by itself; the title
also gets "#Shorts".

Tokens: a Google Cloud project with the YouTube Data API v3 on, and an OAuth
client of type "Desktop app". The channel's owner authorizes it once on their
own computer:
    python -m jobs.youtube_post --authorize
which prints the refresh token for the GitHub secret YOUTUBE_REFRESH_TOKEN. Each
run trades it for an access token (valid 1 hour). The OAuth consent screen must
be "In production": in "Testing", Google drops the refresh token after 7 days.

Repeat check: each posted video leaves a mark in Upstash Redis (POSTED_KEY +
date line), written once YouTube has the video (no quota used, unlike a search).

Quota: uploads have their own quota, by default 100 a day per Google Cloud project
(1 unit each); the other calls (a thumbnail: 50) share 10,000 units a day. Both reset
at midnight Pacific. See docs/post-schedule.md ("YouTube quota").

Privacy: YOUTUBE_PRIVACY (public / unlisted / private), default public. Until
Google has audited the API project, YouTube locks every API upload to private
(the upload itself works); then switch it to public in YouTube Studio, or ask
for the audit.

Usage:
    python -m jobs.youtube_post --authorize          # once: get the refresh token
    python -m jobs.youtube_post --check              # is it set up? which channel?
    python -m jobs.youtube_post --upload FILE.mp4    # test upload (private unless --privacy)
"""
import argparse
import base64
import hashlib
import http.server
import json
import re
import secrets
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional

import requests

from . import config, redis_store

TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPES = ("https://www.googleapis.com/auth/youtube.upload "
          "https://www.googleapis.com/auth/youtube.readonly")
POSTED_KEY = "stock-screener:youtube-posted:"
_TITLE_MAX = 100            # YouTube's limit (characters)
_DESC_MAX = 4900            # YouTube's limit is 5,000 bytes; Thai is 3 bytes a letter, cut by bytes below


def ready() -> Optional[str]:
    """None when YouTube can be posted to, else what is missing."""
    missing = [k for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
               if not getattr(config, k)]
    if missing:
        return "{} empty".format(" / ".join(missing))
    if not redis_store.is_configured():
        return "UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN empty (needed for the repeat check)"
    return None


def posted(date_line: str) -> Optional[Dict]:
    """The mark of this date line's video ({"video_id", "at"}), or None."""
    return redis_store.get_json(POSTED_KEY + date_line)


def _mark(date_line: str, video_id: str) -> None:
    # 40 days: long after any rerun of the same session / week
    redis_store.set_json(POSTED_KEY + date_line, {"video_id": video_id, "at": int(time.time())},
                         ex=40 * 86400)


def _hint(reasons: str) -> str:
    """What to do about a refusal that isn't the video's fault."""
    if "quotaExceeded" in reasons:
        return (" (the day's API quota is used up: see Google Cloud Console, YouTube Data API v3, Quotas; "
                "it resets at midnight Pacific time, 15:00 in Thailand in winter, 14:00 in summer: "
                "a rerun after that posts only where the video isn't up)")
    if "uploadLimitExceeded" in reasons:
        return " (the channel's own daily upload limit; try again tomorrow)"
    return ""


def _error(r: requests.Response) -> str:
    try:
        body = r.json()
        err = body.get("error")
        if isinstance(err, dict):
            reasons = ",".join(e.get("reason", "") for e in err.get("errors") or [])
            return "HTTP {}: {} {}{}".format(r.status_code, reasons or err.get("status"), err.get("message", ""),
                                             _hint(reasons))
        return "HTTP {}: {} {}".format(r.status_code, err, body.get("error_description", ""))
    except ValueError:
        return "HTTP {}: {}".format(r.status_code, r.text[:200])


def access_token() -> str:
    """A fresh access token from the refresh token. Raises."""
    r = requests.post(TOKEN_URL, timeout=30, data={
        "client_id": config.YOUTUBE_CLIENT_ID, "client_secret": config.YOUTUBE_CLIENT_SECRET,
        "refresh_token": config.YOUTUBE_REFRESH_TOKEN, "grant_type": "refresh_token"})
    token = (r.json() if r.status_code == 200 else {}).get("access_token")
    if not token:
        raise RuntimeError("YouTube token refresh failed ({}); if it says invalid_grant, the refresh "
                           "token expired or was revoked: run python -m jobs.youtube_post --authorize "
                           "again and update YOUTUBE_REFRESH_TOKEN".format(_error(r)))
    return token


# --- Title / description -------------------------------------------------------
def _clean(s: str) -> str:
    return s.replace("<", "‹").replace(">", "›")   # YouTube refuses < and > in title and description


def title(text: str, date_line: str) -> str:
    """The caption's first line (the hook), else the date line, plus #Shorts; max 100 characters."""
    first = next((ln.strip() for ln in text.split("\n") if ln.strip()), "") or date_line.split("\n")[0]
    first = re.sub(r"\s+", " ", _clean(first))
    tail = " #Shorts"
    if len(first) + len(tail) > _TITLE_MAX:
        first = first[:_TITLE_MAX - len(tail) - 1].rstrip() + "…"
    return first + tail


def description(text: str) -> str:
    """The caption, max ~5,000 bytes (YouTube counts bytes)."""
    out = _clean(text)
    while len(out.encode("utf-8")) > _DESC_MAX:
        out = out[:int(len(out) * 0.95)]
    return out


def _tags(text: str):
    """The caption's hashtags as video tags (without #; max 500 characters in all)."""
    tags, size = [], 0
    for t in re.findall(r"#([^\s#]+)", text):
        if t.lower() not in (x.lower() for x in tags) and size + len(t) + 1 <= 450:
            tags.append(t)
            size += len(t) + 1
    return tags


# --- Upload ----------------------------------------------------------------------
def upload_video(video: Path, video_title: str, desc: str, tags: List[str],
                 privacy: Optional[str] = None, category: Optional[str] = None) -> str:
    """Upload any video (a Short or a long one) with this title, description and
    tags; its video id. The file is streamed, not read into memory. Raises when it fails."""
    token = access_token()
    privacy = privacy or config.YOUTUBE_PRIVACY or "public"
    meta = {
        "snippet": {"title": _clean(video_title)[:_TITLE_MAX], "description": description(desc),
                    "tags": tags, "categoryId": str(category or config.YOUTUBE_CATEGORY_ID),
                    "defaultLanguage": "th", "defaultAudioLanguage": "th"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                   "embeddable": True, "license": "youtube",
                   "containsSyntheticMedia": config.YOUTUBE_SYNTHETIC == "on"},
    }
    size = video.stat().st_size
    r = requests.post(UPLOAD_URL, timeout=60, json=meta,
                      params={"uploadType": "resumable", "part": "snippet,status"},
                      headers={"Authorization": "Bearer " + token,
                               "X-Upload-Content-Type": "video/mp4",
                               "X-Upload-Content-Length": str(size)})
    where = r.headers.get("Location")
    if r.status_code != 200 or not where:
        raise RuntimeError("YouTube refused to start the upload: " + _error(r))
    with open(video, "rb") as f:
        up = requests.put(where, data=f, timeout=3600, headers={
            "Authorization": "Bearer " + token, "Content-Type": "video/mp4",
            "Content-Length": str(size)})
    got = up.json() if up.status_code in (200, 201) else {}
    if not got.get("id"):
        raise RuntimeError("the YouTube upload failed: " + _error(up))
    status = (got.get("status") or {})
    if status.get("uploadStatus") in ("rejected", "failed"):
        raise RuntimeError("YouTube rejected the video: {} {}".format(
            status.get("rejectionReason") or "", status.get("failureReason") or ""))
    if privacy != "private" and status.get("privacyStatus") == "private":
        print("[youtube_post] YouTube made it private: the API project isn't audited yet "
              "(make it public in YouTube Studio, or ask Google for the audit)")
    return got["id"]


def upload(video: Path, text: str, date_line: str, privacy: Optional[str] = None) -> str:
    """Upload the video as a Short with the caption; its video id. Raises when it fails."""
    return upload_video(video, title(text, date_line), text, _tags(text), privacy)


def set_thumbnail(video_id: str, image: Path) -> bool:
    """Set the video's thumbnail (JPEG or PNG, at most 2 MB). False (logged) when
    YouTube refuses, e.g. a channel not yet verified for custom thumbnails."""
    kind = "image/png" if image.suffix.lower() == ".png" else "image/jpeg"
    try:
        r = requests.post(UPLOAD_URL.replace("/videos", "/thumbnails/set"), timeout=120,
                          params={"videoId": video_id}, data=image.read_bytes(),
                          headers={"Authorization": "Bearer " + access_token(), "Content-Type": kind})
    except (requests.RequestException, RuntimeError, OSError) as exc:
        print("[youtube_post] thumbnail not set: {}".format(exc))
        return False
    if r.status_code != 200:
        print("[youtube_post] thumbnail not set ({}); custom thumbnails need a phone-verified channel: "
              "YouTube Studio -> Settings -> Channel -> Feature eligibility".format(_error(r)))
        return False
    return True


def publish(video: Path, text: str, date_line: str) -> str:
    """Post the video as a Short; its link. Marks the date line as posted once YouTube
    has the video. Raises when it fails."""
    video_id = upload(video, text, date_line)
    _mark(date_line, video_id)
    return "https://youtube.com/shorts/" + video_id


# --- One-time setup -------------------------------------------------------------
def channel(token: str) -> Dict:
    """The authorized account's channel ({"id", "title"}). Raises."""
    r = requests.get(API + "/channels", timeout=30, params={"part": "snippet", "mine": "true"},
                     headers={"Authorization": "Bearer " + token})
    items = (r.json() if r.status_code == 200 else {}).get("items") or []
    if not items:
        raise RuntimeError("no YouTube channel on this account ({})".format(_error(r)))
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]}


def authorize() -> int:
    """Open Google's consent page, catch the answer on a local port, print the refresh token."""
    if not (config.YOUTUBE_CLIENT_ID and config.YOUTUBE_CLIENT_SECRET):
        print("Set YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET first (in .env at the repo root, "
              "or the environment).")
        return 1
    got: Dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - http.server's name
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if "code" not in q and "error" not in q:
                self.send_response(404)
                self.end_headers()
                return
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h3>Done. You can close this tab and go back to the terminal.</h3>".encode())

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = "http://127.0.0.1:{}/".format(server.server_port)
    verifier = secrets.token_urlsafe(64)
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": config.YOUTUBE_CLIENT_ID, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=").decode(), "code_challenge_method": "S256"})
    print("Opening your browser. Sign in with the Google account that owns the channel\n"
          "(if the channel is a Brand Account, pick the channel, not your own name).\n"
          "If no browser opens, open this link:\n\n" + url + "\n")
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        server.handle_request()
    server.server_close()
    if got.get("error") or got.get("state") != state:
        print("Authorization failed: {}".format(got.get("error") or "state mismatch"))
        return 1
    r = requests.post(TOKEN_URL, timeout=30, data={
        "client_id": config.YOUTUBE_CLIENT_ID, "client_secret": config.YOUTUBE_CLIENT_SECRET,
        "code": got["code"], "code_verifier": verifier, "grant_type": "authorization_code",
        "redirect_uri": redirect})
    body = r.json() if r.status_code == 200 else {}
    if not body.get("refresh_token"):
        print("No refresh token from Google: " + _error(r))
        return 1
    try:
        ch = channel(body["access_token"])
        print("Channel: {} ({})".format(ch["title"], ch["id"]))
    except RuntimeError as exc:
        print("Warning: {}".format(exc))
    print("\nPut this in the GitHub secret YOUTUBE_REFRESH_TOKEN (and in .env to test locally):\n")
    print(body["refresh_token"])
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--authorize", action="store_true", help="once: authorize the channel, print the refresh token")
    g.add_argument("--check", action="store_true", help="check the settings and show the channel")
    g.add_argument("--upload", metavar="FILE", help="test: upload this MP4")
    ap.add_argument("--privacy", choices=["public", "unlisted", "private"], default="private",
                    help="for --upload (default private)")
    ap.add_argument("--caption", default="ทดสอบอัปโหลด\n#Shorts", help="for --upload")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.authorize:
        return authorize()
    if not config.YOUTUBE_REFRESH_TOKEN:
        print("[youtube_post] not set up: {}".format(ready()))
        return 1
    try:
        token = access_token()
        ch = channel(token)
    except (RuntimeError, requests.RequestException) as exc:
        print("[youtube_post] {}".format(exc))
        return 1
    print("[youtube_post] channel: {} ({})".format(ch["title"], ch["id"]))
    if args.check:
        why = ready()
        print("[youtube_post] {}".format("ready to post" if not why else "not ready: " + why))
        return 0 if not why else 1
    try:
        vid = upload(Path(args.upload), args.caption, "test", privacy=args.privacy)
    except (RuntimeError, requests.RequestException, OSError) as exc:
        print("[youtube_post] {}".format(exc))
        return 1
    print("[youtube_post] uploaded ({}): https://youtube.com/shorts/{}".format(args.privacy, vid))
    return 0


if __name__ == "__main__":
    sys.exit(main())
