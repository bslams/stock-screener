"""Host a file for a few minutes at a public link: an asset of a hidden pre-release
of this (public) GitHub repository. Used by jobs/ig_post.py: Instagram takes a video
from a link (video_url) reliably, while its own file upload (rupload) fails at random.
(A Facebook Page video's link doesn't work: Instagram refuses fbcdn.net links.)

Needs GITHUB_TOKEN (a workflow's ${{ github.token }} with contents: write) and
GITHUB_REPOSITORY (set by GitHub Actions); without them ready() is False.
"""
import os
import time
from pathlib import Path
from typing import Optional, Tuple

import requests

API = "https://api.github.com"
TAG = "ig-upload"   # the pre-release whose assets are the hosted files (kept empty)


def _repo() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "").strip()


def _headers() -> dict:
    return {"Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", "").strip(),
            "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}


def ready() -> bool:
    return bool(_repo() and os.environ.get("GITHUB_TOKEN", "").strip())


def _release() -> dict:
    r = requests.get("{}/repos/{}/releases/tags/{}".format(API, _repo(), TAG), headers=_headers(), timeout=30)
    if r.status_code == 200:
        return r.json()
    r = requests.post("{}/repos/{}/releases".format(API, _repo()), headers=_headers(), timeout=30, json={
        "tag_name": TAG, "name": "Instagram upload (temporary files)", "prerelease": True,
        "body": "Files here live for a few minutes while Instagram downloads them (jobs/gh_host.py)."})
    if r.status_code != 201:
        raise RuntimeError("can't make the {} release: HTTP {} {}".format(TAG, r.status_code, r.text[:200]))
    return r.json()


def host(path: Path) -> Tuple[str, str]:
    """Upload `path`; (asset id, public download link). Raises when it fails."""
    rel = _release()
    name = "{}-{}{}".format(path.stem, int(time.time() * 1000), path.suffix)
    upload = rel["upload_url"].split("{", 1)[0]
    with path.open("rb") as f:
        r = requests.post(upload, params={"name": name}, data=f, timeout=600,
                          headers=dict(_headers(), **{"Content-Type": "video/mp4" if path.suffix == ".mp4"
                                                       else "application/octet-stream"}))
    if r.status_code != 201:
        raise RuntimeError("hosting the file on GitHub failed: HTTP {} {}".format(r.status_code, r.text[:200]))
    return str(r.json()["id"]), r.json()["browser_download_url"]


def drop(asset: Optional[str]) -> None:
    """Delete a hosted file; a failure is only logged."""
    if not asset:
        return
    try:
        r = requests.delete("{}/repos/{}/releases/assets/{}".format(API, _repo(), asset),
                            headers=_headers(), timeout=30)
        if r.status_code != 204:
            print("[gh_host] deleting asset {} failed: HTTP {}".format(asset, r.status_code))
    except requests.RequestException as exc:
        print("[gh_host] deleting asset {} failed ({})".format(asset, type(exc).__name__))
