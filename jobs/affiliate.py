"""Comment a Shopee affiliate link on the Page's own Reel, right after it goes up.

Used by jobs/video_post.py (post_reel), so every Reel of every video job gets one;
text and photo posts don't. The products are in jobs/shopee_links.json: each run
picks one of the enabled ones at random, so the Reels don't all show the same one.

The comment never stops a job: the Reel is already up, so a failure (no products,
Facebook refused it) is only logged. SHOPEE_COMMENTS=off turns it off.

The Page token needs the pages_manage_engagement permission to comment as the Page.

Usage (to try it on a Reel that is already up):
    python -m jobs.affiliate --show              # print the comment it would write
    python -m jobs.affiliate --on VIDEO_ID       # comment on that Reel
"""
import argparse
import json
import random
import sys
from typing import List, Optional

import requests

from . import config
from .fb_post import GRAPH_URL, _error


def products() -> List[dict]:
    """The enabled products of jobs/shopee_links.json (each with "link" and "text");
    [] when the file is missing or broken (logged)."""
    try:
        got = json.loads(config.SHOPEE_LINKS_JSON.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        print("[affiliate] can't read {}: {}".format(config.SHOPEE_LINKS_JSON.name, exc))
        return []
    return [p for p in got.get("links") or []
            if p.get("enabled", True) and str(p.get("link", "")).startswith("https://")]


def message(product: dict) -> str:
    """The comment for one product: its line, its link, then the disclosure."""
    try:
        footer = json.loads(config.SHOPEE_LINKS_JSON.read_text(encoding="utf-8")).get("footer") or ""
    except (OSError, ValueError):
        footer = ""
    lines = [product.get("text", "").strip(), product["link"].strip(), footer.strip()]
    return "\n".join(line for line in lines if line)


def pick() -> Optional[str]:
    """The comment for a random enabled product; None when comments are off or
    there is no product."""
    if config.SHOPEE_COMMENTS.lower() in ("off", "0", "false", "no"):
        return None
    got = products()
    return message(random.choice(got)) if got else None


def comment_on(object_id: str) -> Optional[str]:
    """Comment a product link on the Page's post or Reel `object_id`; the comment's
    id, or None (logged) when there is none to write or Facebook refused it. Never raises."""
    text = pick()
    if not text:
        return None
    try:
        r = requests.post("{}/{}/comments".format(GRAPH_URL, object_id),
                          data={"message": text, "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN},
                          timeout=30)
    except requests.RequestException as exc:
        print("[affiliate] comment failed ({})".format(type(exc).__name__))
        return None
    comment_id = (r.json() if r.status_code == 200 else {}).get("id")
    if not comment_id:
        print("[affiliate] Facebook refused the comment: " + _error(r))
        return None
    print("[affiliate] commented the Shopee link: " + comment_id)
    return comment_id


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--show", action="store_true", help="print the comment it would write")
    ap.add_argument("--on", metavar="VIDEO_ID", help="comment on this Reel (or post) of the Page")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.on:
        return 0 if comment_on(args.on) else 1
    text = pick()
    print(text or "[affiliate] no comment (SHOPEE_COMMENTS is off or there is no enabled product)")
    return 0 if text else 1


if __name__ == "__main__":
    sys.exit(main())
