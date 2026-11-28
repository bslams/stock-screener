"""Write a news post from the news of this moment and post it to the Facebook Page.

Run at 07:30 Thai time by .github/workflows/fb_post.yml (started by an Upstash
QStash schedule). Independent of the daily email run: it fetches all news
feeds itself (jobs/news.gather_news), ranks them like the email's Top News,
asks Gemini for the post only (jobs/ai_news.build_social) and posts it right
away. Nothing is saved or committed.

Not posted (exit 0, with a log line) when:
  - FACEBOOK_PAGE_ID / FACEBOOK_PAGE_ACCESS_TOKEN are not set,
  - today's post is already on the Page (its "🗞️ <series> | <Thai date>" line;
    e.g. the workflow was triggered twice), unless --force.
Fails (exit 1, red in GitHub Actions) when the AI gives no usable post or
Facebook refuses it. Nothing is retried: a timed-out request may still have posted.

Usage:
    python -m jobs.fb_post            # fetch news, write the post, publish it
    python -m jobs.fb_post --dry-run  # fetch news, write the post, only print it
    python -m jobs.fb_post --force    # publish even if today's post is already up
"""
import argparse
import sys
from typing import Optional

import requests

from . import config

GRAPH_URL = "https://graph.facebook.com/v21.0"


def _error(r: requests.Response) -> str:
    try:
        err = r.json().get("error") or {}
        return "HTTP {}: {} (code {})".format(r.status_code, err.get("message"), err.get("code"))
    except ValueError:
        return "HTTP {}: {}".format(r.status_code, r.text[:200])


def _todays_post(date_line: str) -> Optional[str]:
    """Id of a recent Page post that has today's date line, else None. Raises
    on an API error (then nothing is posted)."""
    r = requests.get("{}/{}/posts".format(GRAPH_URL, config.FACEBOOK_PAGE_ID),
                     params={"fields": "message", "limit": 10,
                             "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError("reading the Page's posts failed: " + _error(r))
    for post in r.json().get("data") or []:
        if date_line in (post.get("message") or ""):
            return post.get("id")
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true",
                    help="post even if today's post is already on the Page")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    from . import ai_news
    has_page = bool(config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN)
    if not args.dry_run:
        if not has_page:
            missing = [k for k in ("FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_ACCESS_TOKEN")
                       if not getattr(config, k)]
            print("[fb_post] {} empty; nothing posted. Add it as a repository secret (or "
                  "variable) under Settings -> Secrets and variables -> Actions, not as an "
                  "environment secret.".format(" and ".join(missing)))
            return 0
        # before the slow news fetch + AI call
        try:
            dup = None if args.force else _todays_post(ai_news.post_date_line())
        except (RuntimeError, requests.RequestException) as exc:
            print("[fb_post] {}; nothing posted".format(exc))
            return 1
        if dup:
            print("[fb_post] today's post is already on the Page (post {}); nothing posted. "
                  "Use --force to post again.".format(dup))
            return 0

    from . import news as news_job
    print("[fb_post] fetching the news...")
    news = news_job.gather_news()
    print("[fb_post] news: " + ", ".join(
        "{} {}".format(s["source"], len(s["items"])) for s in news["sections"]))
    social = ai_news.build_social(news)
    if not social or not social.get("facebook"):
        print("[fb_post] the AI gave no usable post; nothing posted")
        return 1
    message = social["facebook"].strip()

    if args.dry_run:
        print("[fb_post] dry run ({}); this would be posted:\n".format(social.get("model")))
        print(message)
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
    print("[fb_post] posted ({}): https://www.facebook.com/{}\n".format(social.get("model"), post_id))
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
