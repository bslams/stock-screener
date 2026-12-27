"""Fetch top financial news headlines and produce short summaries.

Primary strategy is RSS (fast, no scraping/blocking). Each article body is
summarised with `sumy` (extractive LexRank) to <= SUMMARY_MAX_WORDS words.
Writes `data/news.json`.

Usage:
    python -m jobs.news
"""
import json
import re
import time
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional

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
    # Remove common UI navigation/metadata text from feeds
    text = re.sub(r"Screeners? Calendar Stock Comparison Advanced Chart Currency Converter", "", text, flags=re.IGNORECASE)
    text = re.sub(r"All / [A-Za-z ]+ Argus", "", text, flags=re.IGNORECASE)
    text = re.sub(r"Download Full Report Summary", "", text, flags=re.IGNORECASE)
    text = re.sub(r"Exclusive reports,.*?to the next level Upgrade", "", text, flags=re.IGNORECASE)
    text = re.sub(r"Related Reports.*?(?=\n|$)", "", text, flags=re.IGNORECASE | re.DOTALL)
    # Remove date artifacts like "• Jul 22, 2026" at start
    text = re.sub(r"^[•\s]*\w+ \d{1,2}, \d{4}\s+", "", text, flags=re.IGNORECASE)
    # Remove metadata like "Symbols", "Sector(s)", "Rating", "Price Target" lines
    text = re.sub(r"Symbols \w+\s+", "", text)
    text = re.sub(r"Sector\(s\)[^•]*", "", text)
    text = re.sub(r"Rating[^•]*", "", text)
    text = re.sub(r"Current Price[^•]*Estimate[^•]*Price Target", "", text)
    text = re.sub(r"Market Outlook\s+\w+\s*-\s*\w+\s+", "", text, flags=re.IGNORECASE)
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
            if summary and len(summary) > 10:  # Only use if meaningful
                text = summary
        except Exception:  # noqa: BLE001
            pass
    words = text.split()
    if len(words) > max_words:
        text = " ".join(words[:max_words]).rstrip(",.;:") + "..."
    return text


def _get_article_summary(url: str, title: str) -> str:
    """Extractive summary of the article page, fetched honestly (plain bot
    User-Agent, robots.txt respected; blocked sites are skipped, never worked
    around). Falls back to the title."""
    if not url or not title:
        return ""
    from .ai_news import fetch_article
    got = fetch_article(url)
    return summarize(got["text"]) if got["text"] else title


# Named finance sources. Investing.com and Yahoo are the primary two; the rest
# are surfaced as their own "other" sections AND used as a popularity signal
# (a story covered by many outlets on the same day is the day's most popular).
NAMED_FEEDS = [
    ("Investing.com", config.INVESTING_RSS),
    ("Yahoo Finance", config.YAHOO_RSS),
    ("MarketWatch", config.MARKETWATCH_RSS),
    ("CNBC", config.CNBC_RSS),
    ("Google News", config.GOOGLE_NEWS_RSS),
    ("CNBC World", config.CNBC_WORLD_RSS),
    ("Google News World", config.GOOGLE_WORLD_RSS),
    ("Investing.com Crypto", config.INVESTING_CRYPTO_RSS),
    ("CoinDesk", config.COINDESK_RSS),
]

# Category of each feed's stories ("stocks" when not listed). A story about
# bitcoin etc. from any feed is still tagged crypto (notify.story_category).
FEED_CATEGORY = {
    "CNBC World": "world",
    "Google News World": "world",
    "Investing.com Crypto": "crypto",
    "CoinDesk": "crypto",
}

# Feeds of the 07:30 post (jobs/fb_post.py): US news only, so no world feeds
# (the 17:30 post has Asia + Europe).
US_FEEDS = [f for f in NAMED_FEEDS if FEED_CATEGORY.get(f[0]) != "world"]

# Feeds of the Asia + Europe post (jobs/fb_post.py --region asia, 17:30 Thai time).
# Google News headlines carry their publisher (Reuters, Nikkei...), so they rank
# by how many outlets covered a story like the other feeds.
ASIA_FEEDS = [
    ("CNBC Asia", config.ASIA_CNBC_RSS),
    ("SCMP", config.ASIA_SCMP_RSS),
    ("Google News Asia", config.ASIA_GOOGLE_RSS),
    ("CNBC Europe", config.EUROPE_CNBC_RSS),
    ("Google News Reuters", config.EUROPE_REUTERS_RSS),
    ("DW", config.EUROPE_DW_RSS),
    ("Google News Europe", config.EUROPE_GOOGLE_RSS),
]

# Feeds of the Thai stock market post (jobs/fb_post.py --region th, 09:30 Thai time).
# English-language, so the ranking and repeat check (word based) work on them.
TH_FEEDS = [
    ("Bangkok Post", config.TH_BANGKOKPOST_RSS),
    ("Kaohoon International", config.TH_KAOHOON_RSS),
    ("Thailand Business News", config.TH_TBN_RSS),
    ("Google News Nation", config.TH_NATION_RSS),
    ("Google News Thailand", config.TH_GOOGLE_RSS),
]

# Feeds of the technology news post (jobs/fb_post.py --region tech, 12:30 Thai time).
TECH_FEEDS = [
    ("CNBC Tech", config.TECH_CNBC_RSS),
    ("TechCrunch", config.TECH_TECHCRUNCH_RSS),
    ("SCMP Tech", config.TECH_SCMP_RSS),
    ("The Verge", config.TECH_VERGE_RSS),
    ("Ars Technica", config.TECH_ARS_RSS),
    ("Google News Technology", config.TECH_TOPIC_RSS),
    ("Google News Reuters", config.TECH_REUTERS_RSS),
    ("Google News Tech", config.TECH_GOOGLE_RSS),
]

# Alternate feed per source, used when the primary returns no items.
FEED_FALLBACKS = {
    "Yahoo Finance": config.YAHOO_FALLBACK_RSS,
}

# Feeds used to build the cross-source popularity index (all named sources).
POPULARITY_FEEDS = list(NAMED_FEEDS)

# Google News headlines end with " - Publisher" (Reuters, Bloomberg...). The
# publisher name repeats across many headlines, so it must not count as a topic.
_PUBLISHER_SUFFIX_RE = re.compile(r"\s+-\s+[^-]{2,40}$")

# A headline's popularity = mean trending strength of its strongest keywords.
POPULARITY_TOP_KEYWORDS = 3

_STOPWORDS = set("""
a an and the of to in on for with from at by as is are was were be been being this that these those
it its it's you your we our they their he she his her not no yes will would can could should may might
after before over under up down out about into than then them what which who whom how why when where
new says say said report reports update stock stocks market markets shares share today week day year
""".split())

_TICKER_RE = re.compile(r"\b[A-Z]{2,5}\b")


# Browser-like headers: Yahoo answers 429 to feedparser's / python-requests'
# default user agents (especially from datacenter IPs like GitHub Actions).
_FEED_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
    "Accept": "application/rss+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5",
    "Accept-Language": "en-US,en;q=0.9",
}
_FEED_CACHE: Dict[str, object] = {}


def _parse_feed(url: str, retries: int = 3):
    """Download a feed with browser headers + retry, then parse it (cached per run)."""
    if url in _FEED_CACHE:
        return _FEED_CACHE[url]
    import requests
    feed = feedparser.parse(b"")
    for attempt in range(retries):
        try:
            resp = requests.get(url, headers=_FEED_HEADERS, timeout=20)
            if resp.status_code == 200:
                feed = feedparser.parse(resp.content)
                if feed.entries:
                    break
            print("  [news] {} -> HTTP {} ({} entries), attempt {}/{}".format(
                url[:60], resp.status_code, len(feed.entries), attempt + 1, retries))
        except Exception as exc:  # noqa: BLE001
            print("  [news] {} -> {} (attempt {}/{})".format(url[:60], exc, attempt + 1, retries))
        time.sleep(2 * (attempt + 1))
    _FEED_CACHE[url] = feed
    return feed


def _entry_time(entry) -> Optional[datetime]:
    """Return the entry's publish time as an aware UTC datetime, if available."""
    for key in ("published_parsed", "updated_parsed"):
        st = entry.get(key)
        if st:
            try:
                return datetime.fromtimestamp(time.mktime(st), tz=timezone.utc)
            except Exception:  # noqa: BLE001
                pass
    return None


def _within_lookback(entry, hours: int) -> bool:
    """Keep items published within the lookback window (or with no date)."""
    dt = _entry_time(entry)
    if dt is None:
        return True  # don't drop items that simply lack a timestamp
    return dt >= datetime.now(timezone.utc) - timedelta(hours=hours)


def _keywords(title: str) -> set:
    words = re.findall(r"[A-Za-z][A-Za-z'&-]+", title.lower())
    kws = {w for w in words if len(w) > 3 and w not in _STOPWORDS}
    # Uppercase tokens in the original title are likely tickers/companies -> strong signal.
    kws |= {t.lower() for t in _TICKER_RE.findall(title)}
    return kws


def _scoring_title(title: str, source: str) -> str:
    """The part of the headline that describes the story."""
    if source.startswith("Google"):
        return _PUBLISHER_SUFFIX_RE.sub("", title)
    return title


def _build_popularity_index(lookback_hours: int, feeds=None) -> Dict[str, int]:
    """Document-frequency of keywords across many feeds (default POPULARITY_FEEDS)
    = 'trending' strength."""
    df: Dict[str, int] = {}
    for name, url in feeds or POPULARITY_FEEDS:
        try:
            feed = _parse_feed(url)
        except Exception:  # noqa: BLE001
            continue
        for entry in feed.entries:
            if not _within_lookback(entry, lookback_hours):
                continue
            title = _scoring_title(_strip_html(entry.get("title", "")), name)
            for kw in _keywords(title):
                df[kw] = df.get(kw, 0) + 1
    return df


def _popularity_score(title: str, df: Dict[str, int]) -> float:
    """Mean frequency of the headline's top keywords. A mean, not a sum, so a
    long headline doesn't outrank a short one just by having more words."""
    counts = sorted((df.get(kw, 0) for kw in _keywords(title)), reverse=True)
    top = counts[:POPULARITY_TOP_KEYWORDS]
    return round(sum(top) / len(top), 1) if top else 0.0


def _clean_title(entry, strip_suffix: str = "") -> str:
    title = _strip_html(entry.get("title", "")).strip()
    if strip_suffix and title.endswith(strip_suffix):
        title = title[: -len(strip_suffix)].strip()
    return title


def fetch_feed(url: str, source: str, limit: int,
               df: Dict[str, int], lookback_hours: int,
               strip_suffix: str = "", keep=None) -> List[Dict]:
    """Fetch a feed, keep same-day items, rank by popularity, take top `limit`.
    `keep` (headline -> bool): other headlines are left out before the limit."""
    feed = _parse_feed(url)
    candidates = []
    for entry in feed.entries:
        if not _within_lookback(entry, lookback_hours):
            continue
        title = _clean_title(entry, strip_suffix)
        if not title or (keep and not keep(_scoring_title(title, source))):
            continue
        dt = _entry_time(entry)
        candidates.append({
            "entry": entry,
            "title": title,
            "score": _popularity_score(_scoring_title(title, source), df),
            "ts": dt.timestamp() if dt else 0.0,
        })

    # Fallback: if date filtering removed everything (feed lacks timestamps or
    # is quiet), use the raw newest items so we always return content.
    if not candidates:
        for entry in feed.entries[: limit * 2]:
            title = _clean_title(entry, strip_suffix)
            if title and not (keep and not keep(_scoring_title(title, source))):
                candidates.append({"entry": entry, "title": title,
                                   "score": _popularity_score(_scoring_title(title, source), df),
                                   "ts": 0.0})

    # Most popular first, then most recent as a tie-breaker.
    candidates.sort(key=lambda c: (c["score"], c["ts"]), reverse=True)

    items: List[Dict] = []
    for c in candidates[:limit]:
        entry = c["entry"]
        body = entry.get("summary", "") or entry.get("description", "")
        if strip_suffix:
            body = ""  # aggregator bodies just repeat the headline
        summary = ""

        # Try to summarize RSS body first
        if body and len(_strip_html(body)) > 50:
            summary = summarize(body)

        # If RSS summary is missing or too short, try to fetch from URL
        if (not summary or len(summary) < 30) and not strip_suffix:
            link = entry.get("link", "")
            if link:
                summary = _get_article_summary(link, c["title"])

        # Final fallback: if still empty, use the title as summary
        if not summary:
            summary = c["title"]

        items.append({
            "source": source,
            "category": FEED_CATEGORY.get(source, "stocks"),
            "title": c["title"],
            "link": entry.get("link", ""),
            "published": entry.get("published", ""),
            "popularity": c["score"],
            "summary": summary,
        })
    return items


def gather_news(feeds=None, lookback=None, per_source=None, keep=None) -> Dict:
    """News of the feeds (default NAMED_FEEDS) from the last `lookback` hours
    (default NEWS_LOOKBACK_HOURS), each feed's `per_source` (default
    NEWS_PER_SOURCE) most popular stories (only headlines `keep` accepts, when given)."""
    _ensure_nltk()
    lookback = lookback or config.NEWS_LOOKBACK_HOURS
    per_source = per_source or config.NEWS_PER_SOURCE
    df = _build_popularity_index(lookback, feeds)

    sections = []
    for name, url in feeds or NAMED_FEEDS:
        items = fetch_feed(url, name, per_source, df, lookback, keep=keep)
        fallback = FEED_FALLBACKS.get(name)
        if not items and fallback:
            print("[news] {} feed empty; using fallback feed.".format(name))
            items = fetch_feed(fallback, name, per_source, df, lookback,
                               strip_suffix=" - " + name, keep=keep)
        sections.append({"source": name, "category": FEED_CATEGORY.get(name, "stocks"),
                         "items": items})

    # Convenience aliases (Investing.com / Yahoo) for any consumer that still
    # references them directly.
    by_source = {s["source"]: s["items"] for s in sections}

    import pandas as pd
    return {
        "generated_at": pd.Timestamp.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        "ranking": "most-popular (cross-source coverage, last {}h)".format(lookback),
        "sections": sections,
        "investing": by_source.get("Investing.com", []),
        "yahoo": by_source.get("Yahoo Finance", []),
    }


def main() -> None:
    config.ensure_dirs()
    data = gather_news()
    try:
        from . import ai_news
        data["ai"] = ai_news.build(data)
    except Exception as exc:  # noqa: BLE001  (AI is optional; never block the email)
        print("[news] AI summary failed: {}".format(exc))
        data["ai"] = None
    config.NEWS_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")
    counts = ", ".join("{}: {}".format(s["source"], len(s["items"]))
                       for s in data["sections"])
    print("[news] " + counts)


if __name__ == "__main__":
    main()

