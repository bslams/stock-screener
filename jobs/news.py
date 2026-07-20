"""Fetch top financial news headlines and produce short summaries.

Primary strategy is RSS (fast, no scraping/blocking). Each article body is
summarised with `sumy` (extractive LexRank) to <= SUMMARY_MAX_WORDS words.
Writes `data/news.json`.

Usage:
    python -m jobs.news
"""
import json
import re
from typing import List, Dict

import feedparser

from . import config

# sumy is optional at import time so the rest of the pipeline still runs if the
# NLTK data is unavailable in a constrained environment.
try:
    from sumy.parsers.plaintext import PlaintextParser
    from sumy.nlp.tokenizers import Tokenizer
    from sumy.summarizers.lex_rank import LexRankSummarizer
    _SUMY_OK = True
except Exception:  # noqa: BLE001
    _SUMY_OK = False


def _ensure_nltk():
    try:
        import nltk
        for pkg in ("punkt", "punkt_tab"):
            try:
                nltk.data.find("tokenizers/{}".format(pkg))
            except LookupError:
                try:
                    nltk.download(pkg, quiet=True)
                except Exception:  # noqa: BLE001
                    pass
    except Exception:  # noqa: BLE001
        pass


def _strip_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def summarize(text: str, max_words: int = config.SUMMARY_MAX_WORDS) -> str:
    text = _strip_html(text)
    if not text:
        return ""
    if _SUMY_OK:
        try:
            parser = PlaintextParser.from_string(text, Tokenizer("english"))
            summarizer = LexRankSummarizer()
            sentences = summarizer(parser.document, 3)
            summary = " ".join(str(s) for s in sentences).strip()
            if summary:
                text = summary
        except Exception:  # noqa: BLE001
            pass
    words = text.split()
    if len(words) > max_words:
        text = " ".join(words[:max_words]).rstrip(",.;:") + "..."
    return text


def fetch_feed(url: str, source: str, limit: int) -> List[Dict]:
    items: List[Dict] = []
    feed = feedparser.parse(url)
    for entry in feed.entries[:limit]:
        body = entry.get("summary", "") or entry.get("description", "")
        items.append({
            "source": source,
            "title": _strip_html(entry.get("title", "")).strip(),
            "link": entry.get("link", ""),
            "published": entry.get("published", ""),
            "summary": summarize(body),
        })
    return items


def gather_news() -> Dict:
    _ensure_nltk()
    investing = fetch_feed(config.INVESTING_RSS, "Investing.com",
                           config.NEWS_PER_SOURCE)
    yahoo = fetch_feed(config.YAHOO_RSS, "Yahoo Finance",
                       config.NEWS_PER_SOURCE)
    import pandas as pd
    return {
        "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "investing": investing,
        "yahoo": yahoo,
    }


def main() -> None:
    config.ensure_dirs()
    data = gather_news()
    config.NEWS_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print("[news] Investing.com: {} topics, Yahoo: {} topics".format(
        len(data["investing"]), len(data["yahoo"])))


if __name__ == "__main__":
    main()

