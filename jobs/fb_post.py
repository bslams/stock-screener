"""Post the morning AI news post to the Facebook Page.

The 05:00 daily run (jobs/ai_news.py) writes a Thai Facebook post to
data/news.json["ai"]["social"]["facebook"]; it is in that morning email too,
so it can be checked before this posts it at 07:30 Thai time
(.github/workflows/fb_post.yml, started by an Upstash QStash schedule).
No AI call here: the same text as in the email is posted.

Skipped (exit 0, with a log line) when:
  - FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN are not set,
  - news.json has no post (no Gemini key, the AI failed, AI_SOCIAL off),
  - the post is older than FB_POST_MAX_AGE_HOURS (the morning run failed:
    last evening's news is not posted as today's),
  - the Page already has this exact text (e.g. the workflow ran twice).
A Facebook error fails the job (exit 1), so it shows red in GitHub Actions.
Nothing is retried: a timed-out request may still have posted.

Usage:
    python -m jobs.fb_post            # post
    python -m jobs.fb_post --dry-run  # only print what would be posted
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Optional, Tuple

import requests

from . import config

GRAPH_URL = "https://graph.facebook.com/v21.0"


def _draft() -> Tuple[str, str]:
    """(generated_at, Facebook text) from news.json; empty strings if none."""
    try:
        news = json.loads(config.NEWS_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "", ""
    ai = news.get("ai") or {}
    return ai.get("generated_at") or "", ((ai.get("social") or {}).get("facebook") or "").strip()


def _age_hours(generated_at: str) -> Optional[float]:
    try:
        made = datetime.strptime(generated_at, "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - made).total_seconds() / 3600


def _error(r: requests.Response) -> str:
    try:
        err = r.json().get("error") or {}
        return "HTTP {}: {} (code {})".format(r.status_code, err.get("message"), err.get("code"))
    except ValueError:
        return "HTTP {}: {}".format(r.status_code, r.text[:200])


def _already_posted(message: str) -> Optional[str]:
    """Id of a recent Page post with exactly this text, else None. Raises on
    an API error (then nothing is posted)."""
    r = requests.get("{}/{}/posts".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                     params={"fields": "message", "limit": 10,
                             "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError("reading the Page's posts failed: " + _error(r))
    for post in r.json().get("data") or []:
        if (post.get("message") or "").strip() == message:
            return post.get("id")
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print what would be posted")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    generated_at, message = _draft()
    if not message:
        print("[fb_post] no Facebook post in news.json; nothing posted")
        return 0
    age = _age_hours(generated_at)
    if age is None or age > config.FB_POST_MAX_AGE_HOURS:
        print("[fb_post] the post in news.json is from {} ({} h old, max {} h): the morning "
              "run didn't make a new one; nothing posted".format(
                  generated_at or "?", "?" if age is None else round(age, 1),
                  config.FB_POST_MAX_AGE_HOURS))
        return 0
    if args.dry_run:
        print("[fb_post] dry run; this would be posted (made {}):\n".format(generated_at))
        print(message)
        return 0
    if not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
        print("[fb_post] FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN not set; nothing posted")
        return 0

    try:
        dup = _already_posted(message)
    except (RuntimeError, requests.RequestException) as exc:
        print("[fb_post] {}; nothing posted".format(exc))
        return 1
    if dup:
        print("[fb_post] already on the Page (post {}); nothing posted".format(dup))
        return 0

    try:
        r = requests.post("{}/{}/feed".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                          data={"message": message,
                                "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=60)
    except requests.RequestException as exc:
        print("[fb_post] request failed ({}); check the Page before running again".format(
            type(exc).__name__))
        return 1
    post_id = (r.json() if r.status_code == 200 else {}).get("id")
    if not post_id:
        print("[fb_post] Facebook refused the post: " + _error(r))
        return 1
    print("[fb_post] posted the news from {}: https://www.facebook.com/{}".format(
        generated_at, post_id))
    return 0


if __name__ == "__main__":
    sys.exit(main())
