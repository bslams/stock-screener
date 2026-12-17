"""Post a vertical video to Instagram as a Reel (Instagram Graph API, resumable upload).
Used by jobs/story_video.py for the story teaser.

Setup (once): the Instagram account is a Business / Creator account linked to the
Facebook Page; the Meta app has instagram_basic + instagram_content_publish. The id is
the Page's instagram_business_account (GET /{page-id}?fields=instagram_business_account).
The token defaults to FACEBOOK_PAGE_ACCESS_TOKEN.

Flow: create a REELS container (upload_type=resumable), upload the file to
rupload.facebook.com, wait until the container is FINISHED, publish it, read the permalink.
"""
import time
from pathlib import Path
from typing import Optional, Tuple

import requests

from . import config
from .fb_post import GRAPH_URL, _error

RUPLOAD_URL = "https://rupload.facebook.com/ig-api-upload/" + GRAPH_URL.rsplit("/", 1)[-1]


def _token() -> str:
    return config.INSTAGRAM_ACCESS_TOKEN or config.FACEBOOK_PAGE_ACCESS_TOKEN


def ready() -> Optional[str]:
    """None when Instagram can be posted to, else what is missing."""
    if not config.INSTAGRAM_USER_ID:
        return "INSTAGRAM_USER_ID empty"
    if not _token():
        return "INSTAGRAM_ACCESS_TOKEN / FACEBOOK_PAGE_ACCESS_TOKEN empty"
    return None


def caption(text: str) -> str:
    """Instagram: at most 2200 characters and 30 hashtags; links aren't clickable."""
    out, tags = [], 0
    for word in text.split(" "):
        if word.startswith("#"):
            tags += 1
            if tags > 30:
                continue
        out.append(word)
    return " ".join(out)[:2200]


def _wait(container: str, token: str, most: int = 600) -> None:
    end, status = time.time() + most, ""
    while time.time() < end:
        time.sleep(10)
        try:
            r = requests.get("{}/{}".format(GRAPH_URL, container), timeout=30,
                             params={"fields": "status_code,status", "access_token": token})
            got = r.json() if r.status_code == 200 else {}
        except (requests.RequestException, ValueError):
            continue
        status = got.get("status_code") or status
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError("Instagram couldn't process the video: {}".format(got.get("status")))
    raise RuntimeError("Instagram still processing after {}s ({})".format(most, status or "?"))


def post_reel(video: Path, text: str, share_to_feed: bool = True) -> Tuple[str, str]:
    """Post the video as a Reel with the caption; (media id, permalink). Raises when it fails."""
    token, user = _token(), config.INSTAGRAM_USER_ID
    r = requests.post("{}/{}/media".format(GRAPH_URL, user), timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption(text),
        "share_to_feed": "true" if share_to_feed else "false", "access_token": token})
    if r.status_code != 200 or not r.json().get("id"):
        raise RuntimeError("Instagram refused the container: " + _error(r))
    container = r.json()["id"]
    data = Path(video).read_bytes()
    up = requests.post("{}/{}".format(RUPLOAD_URL, container), data=data, timeout=600, headers={
        "Authorization": "OAuth " + token, "offset": "0", "file_size": str(len(data))})
    if up.status_code != 200:
        raise RuntimeError("the Instagram upload failed: " + _error(up))
    _wait(container, token)
    r = requests.post("{}/{}/media_publish".format(GRAPH_URL, user), timeout=60,
                      data={"creation_id": container, "access_token": token})
    if r.status_code != 200 or not r.json().get("id"):
        raise RuntimeError("Instagram publish failed: " + _error(r))
    media = r.json()["id"]
    link = "https://www.instagram.com/"
    try:
        p = requests.get("{}/{}".format(GRAPH_URL, media), timeout=30,
                         params={"fields": "permalink", "access_token": token})
        link = (p.json() or {}).get("permalink") or link
    except (requests.RequestException, ValueError):
        pass
    return media, link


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
        need = [s for s in ("instagram_basic", "instagram_content_publish", "pages_show_list")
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
