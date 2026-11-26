"""AI news summaries (Google Gemini, free tier).

For the day's top-ranked stories (the same ranking as the email's Top News):
  1. fetch each article page honestly (plain bot User-Agent, robots.txt
     respected, no retries on a block) and extract the story text;
  2. send all of them to Gemini in ONE request, which returns
       - "brief":   a short summary across all AI_NEWS_STORIES stories, and
       - "stories": a 2-3 sentence summary of each of the top AI_NEWS_DETAILED.
Articles that can't be read (blocked, paywalled, Google News redirect, too
short) fall back to the headline + RSS description, and are marked
basis="headline" so the reader knows.

Without GEMINI_API_KEY, or when anything fails, `build()` returns None and the
email / site show the plain headline list as before.

Usage (writes data/news.json["ai"] in place):
    python -m jobs.ai_news
"""
import html
import json
import re
import time
import urllib.robotparser
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urlparse

import requests

from . import config

# Honest identity: no fake browser, no fake referrer. Sites that refuse it are
# skipped (their story uses the RSS description instead).
USER_AGENT = "news-digest-bot/1.0 (+personal daily news summary; respects robots.txt)"
FETCH_TIMEOUT = 8
MAX_ARTICLE_WORDS = 1200      # per article sent to the AI
MIN_ARTICLE_WORDS = 80        # less than this = not a real article body
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"

try:
    import trafilatura
    _TRAF_OK = True
except Exception:  # noqa: BLE001
    _TRAF_OK = False


# ---- honest article fetch --------------------------------------------------

_robots_cache: Dict[str, Optional[urllib.robotparser.RobotFileParser]] = {}


def _robots_allows(url: str) -> bool:
    """robots.txt check for our User-Agent. Unreachable robots.txt = allowed
    (the standard behaviour); a 401/403 on robots.txt = not allowed."""
    p = urlparse(url)
    base = "{}://{}".format(p.scheme, p.netloc)
    if base not in _robots_cache:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = requests.get(base + "/robots.txt", timeout=FETCH_TIMEOUT,
                             headers={"User-Agent": USER_AGENT})
            if r.status_code in (401, 403):
                rp.disallow_all = True
                rp.blocked = True  # the whole site refuses bots (e.g. Cloudflare)
            elif r.status_code >= 400:
                rp.allow_all = True
            else:
                rp.parse(r.text.splitlines())
        except Exception:  # noqa: BLE001
            rp.allow_all = True
        _robots_cache[base] = rp
    try:
        return _robots_cache[base].can_fetch(USER_AGENT, url)
    except Exception:  # noqa: BLE001
        return False


def _extract_text(html_text: str, url: str) -> str:
    if _TRAF_OK:
        try:
            text = trafilatura.extract(html_text, url=url, include_comments=False,
                                       include_tables=False, favor_precision=True) or ""
            if text:
                return text
        except Exception:  # noqa: BLE001
            pass
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html_text, "html.parser")
        for el in soup(["script", "style", "nav", "header", "footer", "aside"]):
            el.decompose()
        root = soup.select_one("article") or soup.select_one("main") or soup
        return " ".join(p.get_text(" ", strip=True) for p in root.find_all("p"))
    except Exception:  # noqa: BLE001
        return ""


def fetch_article(url: str) -> Dict:
    """{"text": str, "status": "ok" | why it was skipped}. Never raises."""
    if not url or not url.startswith("http"):
        return {"text": "", "status": "no link"}
    host = urlparse(url).netloc.lower()
    if host.endswith("news.google.com"):
        # Google News links are script redirects, not articles.
        return {"text": "", "status": "aggregator link"}
    if not _robots_allows(url):
        rp = _robots_cache.get("{}://{}".format(urlparse(url).scheme, urlparse(url).netloc))
        return {"text": "", "status": "site blocks bots" if getattr(rp, "blocked", False)
                else "robots.txt disallows"}
    try:
        r = requests.get(url, timeout=FETCH_TIMEOUT, allow_redirects=True,
                         headers={"User-Agent": USER_AGENT,
                                  "Accept": "text/html,application/xhtml+xml"})
    except Exception as exc:  # noqa: BLE001
        return {"text": "", "status": "error: {}".format(type(exc).__name__)}
    if r.status_code != 200:
        return {"text": "", "status": "HTTP {}".format(r.status_code)}
    if "html" not in r.headers.get("Content-Type", "html"):
        return {"text": "", "status": "not html"}
    text = re.sub(r"\s+", " ", _extract_text(r.text, r.url)).strip()
    words = text.split()
    if len(words) < MIN_ARTICLE_WORDS:
        return {"text": "", "status": "too short (blocked or paywalled?)"}
    return {"text": " ".join(words[:MAX_ARTICLE_WORDS]), "status": "ok"}


# ---- Gemini ------------------------------------------------------------------

def _pick_model(key: str) -> Optional[str]:
    """Newest general 'flash' model this key can use (when the configured one
    has been retired)."""
    try:
        r = requests.get(GEMINI_URL + "/models", headers={"x-goog-api-key": key},
                         params={"pageSize": 200}, timeout=20)
        r.raise_for_status()
        names = [m["name"].split("/", 1)[-1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception:  # noqa: BLE001
        return None
    skip = ("lite", "image", "tts", "audio", "live", "embedding", "thinking", "exp")
    flash = [n for n in names if "flash" in n and not any(s in n for s in skip)]

    def ver(n):
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
        return (float(m.group(1)) if m else 0.0, "preview" not in n, -len(n))
    return max(flash, key=ver) if flash else None


def _model_chain(key: str) -> List[str]:
    """Models to try in order: the configured one, the newest Flash this key
    can use, then the lighter Flash-Lite (used when the others are busy)."""
    chain = [config.GEMINI_MODEL, "gemini-flash-latest", _pick_model(key),
             "gemini-flash-lite-latest"]
    seen, out = set(), []
    for m in chain:
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


def _generate(key: str, model: str, prompt: str) -> Dict:
    system = "Style: {}\n\n{}".format(config.AI_NEWS_STYLE.strip(), RULES)
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    r = requests.post("{}/models/{}:generateContent".format(GEMINI_URL, model),
                      headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                      json=body, timeout=120)
    if r.status_code != 200:
        raise RuntimeError("HTTP {}: {}".format(r.status_code, r.text[:300]))
    cand = (r.json().get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    return json.loads(text)


# The AI's character: config.AI_NEWS_STYLE (env / .env / GitHub variable).
# RULES below always apply on top of it and can't be switched off by a style.
RULES = """Fixed rules (always apply, whatever the style says):
- Use ONLY the text given for each story. Do not add facts, numbers, names or
  events that are not in that text. If a story only has a headline, say no
  more than the headline supports. Copy names and tickers exactly.
- No investment advice (no "buy", "sell" or price targets).
- Answer only with the JSON asked for."""

PROMPT = """You summarise financial news for a stock investor's daily email.

Return JSON exactly in this shape:
{{
  "brief": ["3 to 5 bullet points, each one sentence, covering the most important
             themes across ALL {n_all} stories; mention the story ids in brackets, e.g. (1, 4)"],
  "takeaway": "one sentence: what today's news means for stock investors overall",
  "stories": [{{"id": 1, "summary": "2-3 sentences for story 1"}}, ...]
}}
"stories" must contain exactly stories 1 to {n_detail}, in order.

STORIES:
{stories}
"""


def _story_block(i: int, st: Dict) -> str:
    head = "### Story {} | sources: {} | basis: {}\nHeadline: {}\n".format(
        i, ", ".join(st["sources"][:4]) or "-", st["basis"], st["title"])
    if st["basis"] == "article":
        return head + "Article text: " + st["_text"] + "\n"
    snippet = st.get("_snippet") or ""
    return head + ("RSS description: " + snippet + "\n" if snippet else "")


def build(news: Dict) -> Optional[Dict]:
    """The "ai" block for news.json, or None (no key / failure)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[ai_news] GEMINI_API_KEY not set; skipping AI summaries.")
        return None
    from .notify import top_news  # same ranking as the email's Top News
    stories = top_news(news, config.AI_NEWS_STORIES)
    if not stories:
        return None

    # RSS descriptions by link, for stories whose article can't be read.
    # (Google News descriptions only repeat the headline + publisher: skipped.)
    def _norm(s):
        return re.sub(r"\W+", " ", html.unescape(s or "")).strip().lower()

    snippets = {}
    for sec in news.get("sections", []):
        for it in sec.get("items", []):
            desc = re.sub(r"\s+", " ", html.unescape(it.get("summary") or "")).strip()
            if it.get("link") and desc and not _norm(desc).startswith(_norm(it.get("title"))):
                snippets[it["link"]] = desc

    for st in stories:
        got = {"text": "", "status": "no link"}
        for link in st.get("links") or [st.get("link")]:
            got = fetch_article(link)
            if got["text"]:
                st["link"] = link
                break
        st["basis"] = "article" if got["text"] else "headline"
        st["fetch"] = got["status"]
        st["_text"] = got["text"]
        st["_snippet"] = next((snippets[l] for l in (st.get("links") or [st.get("link")])
                               if l in snippets), "")
        print("[ai_news] {:<8} {:<34} {}".format(st["basis"], st["fetch"][:34], st["title"][:70]))

    n_detail = min(config.AI_NEWS_DETAILED, len(stories))
    prompt = PROMPT.format(n_all=len(stories), n_detail=n_detail,
                           stories="\n".join(_story_block(i + 1, st) for i, st in enumerate(stories)))

    out, model = None, None
    for model in _model_chain(key):
        for attempt in range(2):
            try:
                out = _generate(key, model, prompt)
                break
            except RuntimeError as exc:
                msg = str(exc)
                print("[ai_news] Gemini error ({}): {}".format(model, " ".join(msg.split())[:160]))
                if msg.startswith(("HTTP 429", "HTTP 500", "HTTP 503")) and attempt == 0:
                    time.sleep(15)  # busy: one retry, then the next model
                    continue
                break  # retired / bad request -> next model
            except Exception as exc:  # noqa: BLE001  (bad JSON, timeout...)
                print("[ai_news] Gemini failed ({}): {}".format(model, exc))
                break
        if isinstance(out, dict):
            break
    if not isinstance(out, dict):
        return None

    brief = [str(b).strip() for b in out.get("brief") or [] if str(b).strip()][:6]
    by_id = {}
    for s in out.get("stories") or []:
        try:
            by_id[int(s.get("id"))] = str(s.get("summary") or "").strip()
        except Exception:  # noqa: BLE001
            continue
    if not brief and not by_id:
        return None

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "model": model,
        "story_count": len(stories),
        "brief": brief,
        "takeaway": str(out.get("takeaway") or "").strip(),
        "stories": [{
            "rank": i + 1,
            "title": st["title"],
            "link": st["link"],
            "sources": st["sources"],
            "basis": st["basis"],
            "summary": by_id.get(i + 1, "") if i < n_detail else "",
        } for i, st in enumerate(stories)],
    }


def main() -> None:
    """Add / refresh news.json["ai"] from the news.json already on disk."""
    news = json.loads(config.NEWS_JSON.read_text(encoding="utf-8"))
    news["ai"] = build(news)
    config.NEWS_JSON.write_text(json.dumps(news, indent=2), encoding="utf-8")
    ai = news["ai"]
    print("[ai_news] " + ("{} stories, {} with article text, model {}".format(
        ai["story_count"], sum(s["basis"] == "article" for s in ai["stories"]), ai["model"])
        if ai else "no AI summary"))


if __name__ == "__main__":
    main()
