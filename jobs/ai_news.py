"""AI news summaries (Google Gemini, free tier).

For the day's top-ranked stories (the same ranking as the email's Top News):
  1. fetch each article page honestly (plain bot User-Agent, robots.txt
     respected, no retries on a block) and extract the story text;
  2. send all of them to Gemini in ONE request, which returns
       - "brief":   a short summary across all AI_NEWS_STORIES stories, and
       - "stories": a 2-3 sentence summary of each of the top AI_NEWS_DETAILED,
       - "social":  Thai Facebook / TikTok post drafts (AI_SOCIAL; copy-paste
                    only). The Facebook Page and Threads get their own post:
                    jobs/fb_post.py fetches the news at 07:30 Thai time and calls
                    build_social() (its "threads" key: the post split for Threads).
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
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import urlparse

import requests

from . import config

# Honest identity: no fake browser, no fake referrer. Sites that refuse it are
# skipped (their story uses the RSS description instead).
USER_AGENT = "news-digest-bot/1.0 (+personal daily news summary; respects robots.txt)"
FETCH_TIMEOUT = 8
MAX_ARTICLE_WORDS = 1200      # per article sent to the AI (several in one request)
MIN_ARTICLE_WORDS = 80        # less than this = not a real article body
# Thai puts spaces only between phrases (a 2,000-character article has ~70 "words"),
# so a Thai text is measured in characters
MAX_THAI_CHARS = 7000
MIN_THAI_CHARS = 500


def is_thai(text: str) -> bool:
    """The text is mostly Thai: more Thai letters than Latin ones (its first 1,000 characters)."""
    head = (text or "")[:1000]
    return len(re.findall("[ก-๛]", head)) > len(re.findall("[A-Za-z]", head))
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


def _meta(html_text: str, *names: str) -> str:
    """The first of these <meta property/name="..." content="..."> values, or ""."""
    for name in names:
        for pat in (r'<meta[^>]+(?:property|name)=["\']{}["\'][^>]*content=["\']([^"\']+)',
                    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\']{}["\']'):
            m = re.search(pat.format(re.escape(name)), html_text, re.I)
            if m:
                return html.unescape(m.group(1)).strip()
    return ""


def fetch_article(url: str, whole: bool = False) -> Dict:
    """{"text": str, "status": "ok" | why it was skipped, "title": the page's
    headline, "site": its publisher name} ("" when unknown). The text is cut at
    MAX_ARTICLE_WORDS / MAX_THAI_CHARS, on one line, unless `whole` (then one
    paragraph a line). Never raises."""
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
    text = _extract_text(r.text, r.url)
    if whole:   # its paragraphs stay on their own lines
        text = "\n".join(p for p in (re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()) if p)
    else:
        text = re.sub(r"\s+", " ", text).strip()
    words = text.split()
    thai = is_thai(text)
    if (len(text) < MIN_THAI_CHARS) if thai else (len(words) < MIN_ARTICLE_WORDS):
        return {"text": "", "status": "too short (blocked or paywalled?)"}
    if whole:
        pass
    elif thai:   # cut at a space
        text = text if len(text) <= MAX_THAI_CHARS else text[:MAX_THAI_CHARS].rsplit(" ", 1)[0]
    else:
        text = " ".join(words[:MAX_ARTICLE_WORDS])
    title = _meta(r.text, "og:title", "twitter:title")
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", r.text, re.I | re.S)
        title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    return {"text": text, "status": "ok",
            "title": title, "site": _meta(r.text, "og:site_name", "application-name")}


# ---- Gemini ------------------------------------------------------------------

# per model, the keys whose day's quota ran out in this run (HTTP 429 per day): not asked again
_SPENT_KEYS: Dict[str, set] = {}


def gemini_post(key: str, model: str, body: Dict, timeout: int) -> requests.Response:
    """POST `body` to `model`'s generateContent with `key`; when that key's quota refuses it
    (HTTP 429), the same request with the backup keys in turn (config.GEMINI_API_KEY_2, then
    GEMINI_API_KEY_3: other Google accounts' projects, each its own quota). A key whose day's quota ran out for this
    model is skipped for the rest of the run. The last answer (a 429 when every key is
    refused); a network error raises, as requests does."""
    keys = list(dict.fromkeys(k for k in (key, config.GEMINI_API_KEY_2, config.GEMINI_API_KEY_3) if k))
    spent = _SPENT_KEYS.setdefault(model, set())
    todo = [k for k in keys if k not in spent] or keys[-1:]
    r = None
    for n, k in enumerate(todo):
        r = requests.post("{}/models/{}:generateContent".format(GEMINI_URL, model),
                          headers={"x-goog-api-key": k, "Content-Type": "application/json"},
                          json=body, timeout=timeout)
        if r.status_code != 429:
            return r
        if "PerDay" in r.text:
            spent.add(k)
        if n + 1 < len(todo):
            print("[gemini] {}: key {} refused (quota); trying key {}".format(
                model, keys.index(k) + 1, keys.index(todo[n + 1]) + 1))
    return r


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
    system = 'Style for "brief", "takeaway" and "stories": {}\n'.format(config.AI_NEWS_STYLE.strip())
    if config.AI_SOCIAL:
        system += ('Style for "social": {} Write every "social" text in {}, whatever '
                   'language the stories are in.\n').format(config.AI_SOCIAL_STYLE.strip(),
                                                          config.AI_SOCIAL_LANG)
    system += "\n" + RULES
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    r = gemini_post(key, model, body, 120)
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
- No investment advice: no "buy", "sell" or price targets, and no questions or
  lines that nudge readers to trade (e.g. "time to buy?", "buy the dip?").
- No exaggeration: words like "crash", "collapse" or "soar" only if the story
  text itself says so.
- Answer only with the JSON asked for."""

PROMPT = """You summarise financial news for a stock investor's daily email.

Return JSON exactly in this shape:
{{
  "brief": ["3 to 5 bullet points, each one sentence, covering the most important
             themes across ALL {n_all} stories (stocks, world, crypto); mention the story ids in brackets, e.g. (1, 4)"],
  "takeaway": "one sentence: what today's news means for stock investors overall",
  "stories": [{{"id": 1, "summary": "2-3 sentences for story 1"}}, ...]
}}
"stories" must contain exactly stories 1 to {n_detail}, in order.
{social}
STORIES:
{stories}
"""

SOCIAL_PROMPT = """
Also add a "social" key: a Facebook / TikTok post about today's news, written in
{lang} in the "social" style. Only the first two lines show before "See more", so
they must make a scrolling investor stop and want to read on.
"social": {{
  "hook": "first line, max ~12 words: the most surprising fact, a striking number or a contrast
           between today's stories (e.g. 'X is up, but Y is worrying'); it must be true and
           the post must answer it - no clickbait",
  "hook_icon": "one of: {icons}",
  "subhook": "second line, max ~14 words: why an ordinary investor should care today",
  "points": [{{"id": 1,
              "title": "the fact, max ~14 words, with its key number if the story has one",
              "detail": "max ~18 words: the key details of the story (numbers, names, dates)
                         that the title leaves out, only from the story text; not a repeat of
                         the title; empty string for a 'basis: headline' story",
              "why": "always filled, max ~18 words: why it matters to investors - what it may
                      mean for markets, sectors, rates, currencies, commodities, crypto or the
                      companies, in plain words, as a possibility ('may', 'could'), not a repeat
                      of the title or detail; only from the story text and well-known market
                      relationships; for a 'basis: headline' story, explain the headline in
                      plain words (no new facts or causes)",
              "impact": "1 to 5: how much the story can move markets or change the outlook
                         (5 = a central bank decision, key data such as inflation / jobs / GDP,
                         a big index, bond, oil or currency move, tariffs or policy with a big
                         market effect, results or a big deal of a mega-cap; 1 = no clear
                         market effect)",
              "interest": "1 to 5: how much Thai retail investors care and would react (5 =
                           the Fed, Nvidia / Apple / Tesla and other famous companies, gold,
                           oil, bitcoin, a record or a big drop, Thailand; 1 = niche)"}}],
  "question": "one specific question that is easy to answer in a few words, asking readers'
               opinion or experience about the news (two clear sides to pick from is fine);
               not about buying or selling",
  "tiktok_hook": "big on-screen text for the first 3 seconds of a video, max ~8 words",
  "tiktok_caption": "one or two short lines for the TikTok caption, ending with a question",
  "hashtags": ["#3 to #5 hashtags in {lang}, no spaces: one or two broad ones plus today's topics"],
  "hashtags_en": ["#2 to #4 English hashtags for the topics of today's points, no spaces,
                  e.g. #Stocks #Gold #Crypto #Bitcoin #Bonds #Oil #Fed #InterestRates #AI #Tech
                  #China; only topics that are in the points"]
}}
"points": exactly {n_points} stories (fewer only if the STORIES list is shorter), each about
a different story; ids from the STORIES list. Pick the {n_points} most critical stories first
(highest impact), then the ones readers care about most (interest), and list them in that
order. A story carried by more sources is usually bigger. Never fill places with low-impact
stories (features, surveys, tips, opinion, politics without a market effect) while a story
with a clear market effect is left out. No two points about
the same thing (e.g. two market wraps that both say futures / indexes rose: keep one).
Investment news only: stories that can move stock markets, sectors, interest rates, currencies,
commodities, crypto or large listed companies (company results and deals, central banks,
economic data, trade and policy with a market link). Leave out general news (consumer tips,
scams, crime, celebrities, local or political news without a market link) unless there aren't
enough other stories.
{pick_rules}
{posted}Write like a professional analyst briefing investors: short, clear sentences in standard
written Thai, no jargon (or explain it in a few words).
Social rules: calm, precise wording; the facts must not change (no "crash" for a small fall;
nothing scarier or more certain than the story: "could hurt" stays "could", not "will smash");
no time spans, numbers or causes the story text doesn't give;
days and times: readers are in Thailand, but stories give them in the source's local time
(US stories: US Eastern time, ET = Thai time minus 12 hours from November to mid-March, minus
11 hours otherwise); when the story gives a clock time, convert the day and time to Thai time
(e.g. "Sunday 8 p.m. ET" is "Monday 08:00 Thai time"); when it gives only a day for a US event,
keep the day and say it is US time (e.g. "วันอาทิตย์ตามเวลาสหรัฐฯ");
a point about a "basis: headline" story says no more than its headline; no emoji in the text
(they are added); no engagement bait ("like / share / type 1 if...").
"""

# Icons the AI may pick for a post's first line (the hook).
_ICONS = {"up": "\U0001f4c8", "down": "\U0001f4c9", "tech": "\U0001f4bb", "ai": "\U0001f916",
          "crypto": "\U0001fa99", "rates": "\U0001f3e6", "oil": "\U0001f6e2️",
          "trade": "\U0001f6a2", "politics": "\U0001f3db️", "company": "\U0001f3e2",
          "money": "\U0001f4b0", "world": "\U0001f30f", "warning": "⚠️",
          "hot": "\U0001f525", "eyes": "\U0001f440"}

# Fixed lines of the post (Thai). The AI writes the hook, points, question and
# hashtags; the date, disclaimer and sources are added here so they're always right.
_TH_DAYS = ["จันทร์", "อังคาร",
            "พุธ", "พฤหัสบดี",
            "ศุกร์", "เสาร์",
            "อาทิตย์"]
_TH_MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.",
              "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.",
              "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]
_TH_SUMMARY = "กล่าวโดยสรุป"          # "in summary"
_TH_DISCLAIMER = ("สรุปข่าวเพื่อ"
                  "การศึกษา ไม่ใช"
                  "่คำแนะนำการลง"
                  "ทุน")  # "news summary for education, not investment advice"
_TH_SOURCES = "ที่มา"                                   # "sources"
_TH_OUTRO = "ติดตามไว้ เราสรุปข่าวและภาวะตลาดการลงทุนให้ทุกวัน"  # "follow: the news and markets summed up daily"
_SEP = "."  # line between blocks of the Facebook post
_NUM_EMOJI = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣",
              "6️⃣", "7️⃣", "8️⃣", "9️⃣", "\U0001f51f"]
_TH_FOLLOW = "ติดตามเพจไว้ เราสรุปข่าวและภาวะตลาดการลงทุนให้ทุกวัน"  # "follow the page: the news and markets summed up daily"
_TH_MORE = "ข่าวทั้ง {} เรื่องพร้อมคำอธิบาย อยู่ในเธรดด้านล่าง"  # "all {n} stories, with explanations, in the thread below"
_THREADS_MAX = 500  # characters per Threads post


_HTML_TAG = re.compile(r"</?(?:b|i|u|s|em|strong|mark|span|font|sup|sub|small|br|p)\b[^<>]*>", re.I)


def _clean_line(s) -> str:
    """One line of AI text: no HTML tags (the AI's "<b>(rotation)</b>"), no list markers / leading emoji,
    single spaces."""
    s = _HTML_TAG.sub(lambda m: " " if re.match(r"</?(?:br|p)\b", m.group(0), re.I) else "", str(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^(?:\d+[.)]\s|\d️?⃣|[-*•]|[\U0001F000-\U0001FAFF☀-➿️⃣])+\s*",
                  "", s).strip()


def _lang_ok(text: str) -> bool:
    """Thai drafts must contain Thai script (other languages aren't checked)."""
    return config.AI_SOCIAL_LANG.lower() != "thai" or bool(re.search("[฀-๿]", text))


REWRITE_PROMPT = """Rewrite every text value in this JSON in {lang}, in the "social" style.
Keep the same keys, ids and facts; keep company names, people's names and tickers
exactly as written, and keep "hashtags_en" and "hook_icon" values unchanged. Return only the JSON.

{json}
"""


def _social_in_lang(key: str, model: str, raw):
    """Lighter models sometimes write the social draft in the stories' language
    (English). Then one small extra request rewrites just that part."""
    if not isinstance(raw, dict):
        return raw
    texts = [raw.get("hook"), raw.get("headline")] + [p.get("title") or p.get("text")
                                 for p in raw.get("points") or [] if isinstance(p, dict)]
    if _lang_ok(" ".join(str(t or "") for t in texts)):
        return raw
    print("[ai_news] social draft not in {}; asking {} to rewrite it".format(config.AI_SOCIAL_LANG, model))
    try:
        fixed = _generate(key, model, REWRITE_PROMPT.format(
            lang=config.AI_SOCIAL_LANG, json=json.dumps(raw, ensure_ascii=False, indent=1)))
        return fixed.get("social", fixed) if isinstance(fixed, dict) else raw
    except Exception as exc:  # noqa: BLE001
        print("[ai_news] rewrite failed: {}".format(" ".join(str(exc).split())[:160]))
        return raw


def th_date(d) -> str:
    """A date in Thai, e.g. "ศุกร์ 27 พ.ย. 2569" (Buddhist year)."""
    return "{} {} {} {}".format(_TH_DAYS[d.weekday()], d.day, _TH_MONTHS[d.month - 1], d.year + 543)


# Which stories the 07:30 post picks: US news only (the 17:30 post has Asia + Europe).
_PICK_US = """This is the US post at 07:30 Thai time, after Wall Street's session: points only
about the US - Wall Street and US stock futures, US companies, the Fed and US rates, US
economic data, US policy, tariffs and trade decided by the US, the dollar and Treasuries, and
global markets (oil, gold) as they move US markets. No stories about Asia or Europe (China,
India, Japan, Malaysia, euro zone, UK...: the 17:30 post covers them) unless the story is
mainly about the US (e.g. US tariffs on China), and no politics or diplomacy without a clear
market effect (e.g. a leader praising another country). At most one crypto point, only for a
big move or a US decision (ETF, regulation, a listed crypto company).
No repeats: at most one market wrap, and no point that only repeats what another point (or the
wrap) already says."""
# Which stories the Asia + Europe post picks (jobs/fb_post.py --region asia, 17:30).
_PICK_ASIA = """This is the Asia + Europe post at 17:30 Thai time: Asian markets have closed and
Europe is trading. Points only about Asia-Pacific (China, Japan, Hong Kong, South Korea, Taiwan,
India, Southeast Asia) or Europe (euro zone, UK, Switzerland, Nordics): their stock markets,
companies, central banks, economies, currencies and policy. No Thailand stories (the SET,
Thai companies, the baht, the Bank of Thailand: the 09:30 Thai post covers them) unless the
story is mainly about the region. No US stories (Wall Street, US companies such as an American
IPO, US data: the morning post covers them) unless the story is mainly about the effect on Asia
or Europe; a global story (e.g. oil) only when it moves these markets today. About two thirds
Asia, the rest Europe: at least 2 Europe points when the list has Europe stories.
Pick by impact, the biggest first: what moves these markets or changes the outlook for
investors (central bank decisions and signals, key economic data, big index / currency /
commodity moves, results and deals of large listed companies, government policy and trade). A
story more sources carried is usually bigger. A "basis: headline" story counts as much as one
with article text: pick by impact, not by how much text there is (its point then says only what
the headline says). Leave out small companies, single-stock tips ("can X build on...", "why X is
drawing attention"), features and explainers ("why investors...", "how investors are..."),
opinion, personal finance and anything without a clear market effect.
No repeats: at most one market wrap for Asia and one for Europe, and no point that only repeats
what another point (or a wrap) already says, e.g. "China stocks rally" next to an Asia wrap led
by the China rally."""

# Which stories the Thai stock market post picks (jobs/fb_post.py --region th, 09:30).
_PICK_TH = """This is the Thai stock market post at 09:30 Thai time, before the SET opens: points
only about Thailand that matter to investors in Thai stocks - the SET index and its sectors,
foreign fund flows, SET-listed companies (results, deals, new shares, IPOs, dividends, big
contracts, management changes, regulators' actions), the Bank of Thailand and its rate
decisions, the baht, Thai economic data (GDP, inflation, exports, tourist arrivals, consumer
confidence), government policy and the budget (stimulus, taxes, energy prices, trade deals,
investment promotion), and world news only as it affects Thailand (e.g. US tariffs on Thai
exports). The stories come from English-language Thai media: write about them in Thai, and
write Thai people's names in Thai script, with their title (e.g. "นายกรัฐมนตรี อนุทิน" for
"PM Anutin"); this overrides the style's rule on names. Foreign people's names, company
names, tickers and index names stay in English. Every
point must have a clear link to the SET or a listed company; leave out general news (crime,
accidents, society, sport, culture, weather) and politics without a market effect.
Pick by impact, the biggest first: what moves the SET or a large listed company today or
changes the outlook (rate decisions, key data, big policy, results and deals of large
companies such as PTT, AOT, DELTA, ADVANC, GULF, CPALL, the big banks). A story more sources
carried is usually bigger. A "basis: headline" story counts as much as one with article text:
pick by impact, not by how much text there is (its point then says only what the headline
says). Leave out single-stock tips, broker recommendations and price targets, data lists
(top gainers, short selling) and features without a clear market effect.
No repeats: at most one SET market wrap or outlook, and no point that only repeats what
another point (or the wrap) already says."""

# Which stories the technology post picks (jobs/fb_post.py --region tech, 12:30).
_PICK_TECH = """This is the technology news post at 12:30 Thai time: points only about technology itself, from
anywhere in the world - AI (new models, products, research), chips and computers, products and
services of technology companies (Nvidia, Apple, Microsoft, Alphabet, Amazon, Meta, Tesla, TSMC,
Samsung, Tencent, Alibaba, OpenAI...), software, cloud and data centers, cybersecurity (attacks,
data leaks, serious flaws), robots and self-driving cars, electric cars, space, telecoms, science
behind them, and the technology business (large deals, funding, results, court cases of a
technology company). This replaces the rules above on investment news: a point needs no market
effect, and "impact" is how much the story changes technology or the people and companies that
use it (5 = a major launch or breakthrough, a very large deal, an attack or outage that hits
millions; 1 = minor), "interest" how much Thai readers care about it.
Never pick, whatever their impact: geopolitics and government policy (export controls, tariffs,
trade disputes, sanctions, wars, elections, politicians, new laws), economics (growth, inflation,
interest rates, jobs, central banks) and the stock market (share prices, chip or tech stocks
falling or rising, investors buying or selling, analysts, ratings). Keep them out of the hook,
subhook, details, "why", question and hashtags too, even when the story's text mentions them.
"why" says what the news means for users, companies or the technology's future, not for share
prices or portfolios. The question is about the technology (e.g. would you use it), not investing.
Also leave out product reviews, shopping deals, games, rumours and leaks of gadgets, tips, opinion,
interviews, predictions, year-end lists and features. A "basis: headline" story counts as much as
one with article text (its point then says only what the headline says). A deal or plan that is
only being discussed is written as talks (e.g. "กำลังเจรจา"), never as done, in the title too.
Each event once: if two stories are about the same event, law, product or deal, use only one. At
most two points about the same company; cover different parts of technology (not only AI) when the
list has them. If the list has too few stories that fit, give fewer points: never fill a place
with a story from the "never pick" list."""

# Regional and topic posts of jobs/fb_post.py (--region).
REGIONS = ("asia", "th", "tech")
# words in most technology headlines: no theme of their own in the technology post's ranking
_TECH_THEME_SKIP = ("ai", "tech", "technology", "chip", "semiconductor", "startup", "openai's")


def _profile(region: Optional[str] = None) -> Dict:
    """What differs between the 07:30 post (region None) and a regional post:
    the date line's icon and series, the Threads topic, the tags that lead the
    hashtags, the AI's rules for picking stories, how many top stories it
    picks from and how many of those one feed may give (None: notify's default;
    a regional Google News search spans many publishers, so it gets more), the
    reserved world / crypto places among them, the news points in the post and
    (optional) the words that make no theme in its ranking."""
    if region == "asia":
        return {"icon": "\U0001f30f", "series": config.ASIA_SERIES,
                "topic": config.ASIA_THREADS_TOPIC, "tags": str(config.ASIA_TAGS).split(),
                "pick": _PICK_ASIA, "stories": config.ASIA_STORIES, "per_feed": 6,
                "mins": {"world": 0, "crypto": 0}, "points": config.AI_SOCIAL_POINTS}
    if region == "th":
        return {"icon": "\U0001f1f9\U0001f1ed", "series": config.TH_SERIES,
                "topic": config.TH_THREADS_TOPIC, "tags": str(config.TH_TAGS).split(),
                "pick": _PICK_TH, "stories": config.TH_STORIES, "per_feed": 6,
                "mins": {"world": 0, "crypto": 0}, "points": config.TH_POINTS}
    if region == "tech":
        return {"icon": "\U0001f4bb", "series": config.TECH_SERIES,
                "topic": config.TECH_THREADS_TOPIC, "tags": str(config.TECH_TAGS).split(),
                "pick": _PICK_TECH, "stories": config.TECH_STORIES, "per_feed": 8,
                "mins": {"world": 0, "crypto": 0}, "points": config.TECH_POINTS,
                "theme_skip": _TECH_THEME_SKIP}
    if region:
        raise ValueError("unknown region: {}".format(region))
    return {"icon": "\U0001f5de️", "series": config.AI_SOCIAL_SERIES,
            "topic": config.THREADS_TOPIC, "tags": [], "pick": _PICK_US,
            "stories": config.NEWS_POST_STORIES, "per_feed": 5,
            "mins": {"world": 0, "crypto": min(1, config.NEWS_MIN_CRYPTO)},
            "points": config.AI_SOCIAL_POINTS}


def post_date_line(region: Optional[str] = None) -> str:
    """The post's series + Thai date line, e.g. "🗞️ <series> | ศุกร์ 27 พ.ย. 2569"
    (also how jobs/fb_post.py spots that today's post is already on the Page)."""
    now = datetime.now(timezone(timedelta(hours=7)))  # Thai date
    p = _profile(region)
    return "{} {} | {}".format(p["icon"], p["series"], th_date(now))


def _points_wanted(region: Optional[str] = None) -> int:
    """News points in the Facebook post (the region's: AI_SOCIAL_POINTS,
    TH_POINTS or TECH_POINTS, 2 to 10)."""
    return max(2, min(len(_NUM_EMOJI), _profile(region)["points"]))


# Letters of other scripts (Greek, Cyrillic, Hebrew, Arabic, Indic, Myanmar, Japanese,
# Chinese, Korean): lighter models sometimes slip them into Thai words ("ภาคอستกษม").
_FOREIGN_SCRIPT = re.compile("[Ͱ-ϿЀ-ӿ֐-ۿऀ-෿"
                             "က-႟぀-ヿ㐀-鿿가-힯]")
# One or two Latin letters inside a Thai word ("ดีDดตัว"): English names and tickers
# stand apart from Thai words, so this is a slip, not a name.
_LATIN_IN_THAI = re.compile("[ก-๛][A-Za-z]{1,2}[ก-๛]")


def _social_line(s) -> str:
    """_clean_line, or "" when a Thai line has stray letters of another script."""
    s = _clean_line(s)
    if s and config.AI_SOCIAL_LANG.lower() == "thai" and (
            _FOREIGN_SCRIPT.search(s) or _LATIN_IN_THAI.search(s)):
        print("[ai_news] social line dropped (garbled text): {}".format(s[:80]))
        return ""
    return s


def _point_lines(n: int, point) -> List[str]:
    """A news point's lines: "1️⃣ fact", "↳ details", "💡 why it matters" (each when given)."""
    _, text, detail, why = point
    return (["{} {}".format(_NUM_EMOJI[n], text)] + (["↳ " + detail] if detail else [])
            + (["\U0001f4a1 " + why] if why else []))


def _social(raw, stories: List[Dict], region: Optional[str] = None) -> Optional[Dict]:
    """Assemble the Facebook caption and TikTok script / caption from the AI's
    pieces, or None when the AI didn't return usable ones."""
    profile = _profile(region)
    if not isinstance(raw, dict):
        print("[ai_news] social draft missing from the AI's answer")
        return None
    points = []
    for p in raw.get("points") or []:
        try:
            i = int(p.get("id"))
        except Exception:  # noqa: BLE001
            continue
        text = _social_line(p.get("title") or p.get("text"))
        if 1 <= i <= len(stories) and text and i not in [q[0] for q in points]:
            detail, why = _social_line(p.get("detail")), _social_line(p.get("why"))
            # only the headline was read: details would be the AI's guesses
            if stories[i - 1].get("basis") == "headline" or detail == why:
                detail = ""
            points.append((i, text, detail, why, _score(p)))
    # most critical first, then what readers care about (the AI's order breaks ties)
    wanted = _points_wanted(region)
    points = sorted(points, key=lambda q: -q[4])[:wanted]
    points = [q[:4] for q in points]
    if len(points) < wanted:
        print("[ai_news] social draft has {} of {} news points".format(len(points), wanted))
    hook = _social_line(raw.get("hook"))
    if not hook or len(points) < 2:
        print("[ai_news] social draft unusable: {}".format(
            "no hook" if not hook else "only {} usable news points".format(len(points))))
        return None
    if not _lang_ok(hook + " ".join(p[1] for p in points)):
        print("[ai_news] social draft not in {}; skipped".format(config.AI_SOCIAL_LANG))
        return None
    question = _social_line(raw.get("question"))
    # Thai tags from the AI, then the fixed English ones, then the AI's English topic tags
    tags = []

    def _add_tags(items, most):
        n = 0
        for t in items or []:
            t = "#" + re.sub(r"[\s#]+", "", str(t))
            if n < most and len(t) > 1 and t.lower() not in [x.lower() for x in tags]:
                tags.append(t)
                n += 1

    lead = profile["tags"]  # a regional post: its series tags first (#ข่าวการลงทุน leads)
    _add_tags(lead, 6)
    _add_tags(raw.get("hashtags"), 3 if lead else 5)
    if not lead:
        _add_tags(str(config.AI_SOCIAL_TAGS).split(), 6)
    _add_tags(raw.get("hashtags_en"), 3 if lead else 4)
    sources = []
    for i, *_ in points:
        for s in stories[i - 1]["sources"]:
            if s not in sources:
                sources.append(s)

    # first two lines = what shows before "See more": hook + why it matters
    hook_icon = _ICONS.get(str(raw.get("hook_icon") or "").strip().lower(), "\U0001f525")
    fb = ["{} {}".format(hook_icon, hook)]
    subhook = _social_line(raw.get("subhook"))
    if subhook:
        fb.append(subhook)
    # blocks are split by a "." line: Facebook drops plain empty lines
    fb += [_SEP, post_date_line(region)]
    # each story: its fact, ↳ the details, 💡 why it matters to investors
    for n, point in enumerate(points):
        fb += [_SEP] + _point_lines(n, point)
    if question:
        fb += [_SEP, "\U0001f4ac " + question]
    fb += [_SEP, "\U0001f514 " + _TH_FOLLOW,
           "⚠️ " + _TH_DISCLAIMER,
           "\U0001f4f0 {}: {}".format(_TH_SOURCES, ", ".join(sources[:5]))]
    if tags:
        fb += [_SEP, " ".join(tags)]

    tiktok_caption = _clean_line(raw.get("tiktok_caption")) or question or hook
    return {
        "facebook": "\n".join(fb),
        "threads": _threads(fb[0], subhook, points, question, tags, sources, region),
        "tiktok_script": {
            "hook": _clean_line(raw.get("tiktok_hook")) or hook,
            "points": [p[1] for p in points[:3]],
            "outro": _TH_OUTRO + " \U0001f514",
        },
        "tiktok_caption": tiktok_caption + ("\n" + " ".join(tags[:6]) if tags else ""),
        "story_ranks": [p[0] for p in points],
        # the posted stories, with the headlines folded into them (jobs/news_rank.remember)
        "picked": [{"title": t["title"], "links": t.get("links") or [t.get("link")]}
                   for st in (stories[p[0] - 1] for p in points)
                   for t in [st] + list(st.get("related") or [])],
        # for the post's card image (jobs/post_card.news_card)
        "card": {"hook": hook, "points": [p[1] for p in points],
                 "sources": "{}: {}".format(_TH_SOURCES, ", ".join(sources[:3]))},
        # for the news post's short video (jobs/news_video.py), most critical point first
        "video": {"hook": hook, "subhook": subhook, "screen": _clean_line(raw.get("tiktok_hook")),
                  "question": question, "sources": sources[:5], "tags": tags,
                  "points": [{"text": p[1], "detail": p[2], "why": p[3]} for p in points]},
    }


def _score(p: Dict) -> int:
    """Order of a point: impact counts double, then interest (1 to 5 each;
    3 when the AI gave none)."""
    def _n(v):
        try:
            return max(1, min(5, int(v)))
        except (TypeError, ValueError):
            return 3
    return 2 * _n(p.get("impact")) + _n(p.get("interest"))


def _tlen(s: str) -> int:
    """Length as Threads counts it, on the safe side (emoji count as 2 or more)."""
    return len(s.encode("utf-16-le")) // 2


def _cut(s: str, most: int) -> str:
    """s, shortened with "…" to at most `most` characters."""
    if _tlen(s) <= most:
        return s
    while s and _tlen(s) > most - 1:
        s = s[:-1]
    return s.rstrip() + "…"


def topic_tag(name: str) -> str:
    """"#name" without spaces (Threads turns one hashtag of a post into its topic), or ""."""
    name = re.sub(r"[\s#]+", "", str(name or ""))
    return "#" + name if name else ""


def tag_line(text: str, tags: List[str]) -> str:
    """text + a line of whole hashtags (no repeats) while it fits in one Threads post."""
    line = ""
    for t in tags:
        if t.lower() not in line.lower().split() and _tlen(text + "\n\n" + (line + " " + t).strip()) <= _THREADS_MAX:
            line = (line + " " + t).strip()
    return text + ("\n\n" + line if line else "")


def pack_replies(blocks: List[str]) -> List[str]:
    """Blocks (each at most 500 characters) joined into as few Threads replies as fit."""
    replies = []
    for b in blocks:
        if replies and _tlen(replies[-1] + "\n\n" + b) <= _THREADS_MAX:
            replies[-1] += "\n\n" + b
        else:
            replies.append(b)
    return replies


def _threads(hook_line: str, subhook: str, points, question: str,
             tags: List[str], sources: List[str], region: Optional[str] = None) -> List[str]:
    """The Facebook post as a Threads thread (500 characters a post): the main
    post (hook, date, the headlines that fit, the THREADS_TOPIC tag (the region's);
    Threads turns only one hashtag into a topic), then replies with each story's
    ↳ details and 💡 line, then the question / disclaimer / sources / hashtags."""
    date_line = post_date_line(region)
    head = [hook_line] + ([subhook] if subhook else []) + ["", date_line]
    topic = topic_tag(_profile(region)["topic"])
    tail = ["", "\U0001f447 " + _TH_MORE.format(len(points))] + ([topic] if topic else tags[:1])
    titles = ["{} {}".format(_NUM_EMOJI[n], p[1]) for n, p in enumerate(points)]
    while titles and _tlen("\n".join(head + titles + tail)) > _THREADS_MAX:
        titles.pop()
    main = "\n".join(head + titles + tail)
    if _tlen(main) > _THREADS_MAX:  # very long hook: drop the subhook, then cut
        main = _cut("\n".join([hook_line, "", date_line] + tail), _THREADS_MAX)

    blocks = []
    for n, point in enumerate(points):
        blocks.append(_cut("\n".join(_point_lines(n, point)), _THREADS_MAX))
    end = []
    if question:
        end.append("\U0001f4ac " + question)
    end += ["", "\U0001f514 " + _TH_OUTRO, "⚠️ " + _TH_DISCLAIMER,
            "\U0001f4f0 {}: {}".format(_TH_SOURCES, ", ".join(sources[:5]))]
    # the Facebook hashtags at the end (the topic first); whole tags only, while they fit
    blocks.append(tag_line(_cut("\n".join(end).strip(), _THREADS_MAX),
                           ([topic] if topic else []) + tags))
    return [main] + pack_replies(blocks)


def _story_block(i: int, st: Dict) -> str:
    # only the count of same-theme headlines folded into this story (how big the
    # theme is); their text is left out so it can't leak into this summary
    related = " | same-theme headlines: {}".format(len(st["related"])) if st.get("related") else ""
    head = "### Story {} | category: {} | sources: {}{} | basis: {}\nHeadline: {}\n".format(
        i, st.get("category") or "stocks", ", ".join(st["sources"][:4]) or "-", related,
        st["basis"], st["title"])
    if st["basis"] == "article":
        return head + "Article text: " + st["_text"] + "\n"
    snippet = st.get("_snippet") or ""
    return head + ("RSS description: " + snippet + "\n" if snippet else "")


def _social_prompt(region: Optional[str] = None, posted: Optional[List[str]] = None) -> str:
    done = ""
    if posted:
        done = ("ALREADY POSTED in our last posts (don't pick these events again, in any words; "
                "only a big new development of one may be a point, and then it says what is new):\n"
                + "\n".join("- " + t for t in posted[:60]) + "\n")
    return SOCIAL_PROMPT.format(
        lang=config.AI_SOCIAL_LANG, n_points=_points_wanted(region),
        icons=", ".join(_ICONS), pick_rules=_profile(region)["pick"], posted=done)


def build_social(news: Dict, region: Optional[str] = None,
                 posted: Optional[List[str]] = None) -> Optional[Dict]:
    """Only the social post (Facebook text + TikTok parts) from the given news,
    for jobs/fb_post.py (the 07:30 post, or with `region` a regional one): one
    small Gemini request (no brief / summaries), and a second one when that
    answer is missing or unusable. None without a key or when both fail. The
    result also has "model". `posted`: the points of our recent posts (any
    language), which the AI is told not to pick again. Stories are ranked by
    impact (jobs/news_rank)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[ai_news] GEMINI_API_KEY not set; no social post.")
        return None
    profile = _profile(region)
    stories = _prepare_stories(news, profile["stories"], profile["per_feed"],
                               by_impact=True, mins=profile["mins"],
                               theme_skip=profile.get("theme_skip") or ())
    if not stories:
        print("[ai_news] no news stories; no social post.")
        return None
    prompt = SOCIAL_ONLY_PROMPT.format(
        social=_social_prompt(region, posted),
        stories="\n".join(_story_block(i + 1, st) for i, st in enumerate(stories)))
    for attempt in (1, 2):
        out, model = _ask(key, prompt)
        if isinstance(out, dict):
            got = _social(_social_in_lang(key, model, out.get("social", out)), stories, region)
            if got:
                got["model"] = model
                return got
        print("[ai_news] social post attempt {}: no usable post".format(attempt))
    return None


def _prepare_stories(news: Dict, n: Optional[int] = None,
                     per_feed: Optional[int] = None, by_impact: bool = False,
                     mins: Optional[Dict[str, int]] = None, theme_skip=()) -> List[Dict]:
    """Today's top `n` stories (default AI_NEWS_STORIES; the email's Top News
    ranking, at most `per_feed` from one feed when given), each with its article
    text when it can be read (basis "article") or else "headline"."""
    from .notify import top_news  # same ranking as the email's Top News
    # reserved world / crypto stories land inside the detailed top 10
    stories = top_news(news, n or config.AI_NEWS_STORIES, reserve_within=config.AI_NEWS_DETAILED,
                       by_impact=by_impact, mins=mins, theme_skip=theme_skip,
                       **({"per_feed_max": per_feed} if per_feed else {}))
    if not stories:
        return []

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
    return stories


def build(news: Dict) -> Optional[Dict]:
    """The "ai" block for news.json, or None (no key / failure)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[ai_news] GEMINI_API_KEY not set; skipping AI summaries.")
        return None
    stories = _prepare_stories(news)
    if not stories:
        return None

    n_detail = min(config.AI_NEWS_DETAILED, len(stories))
    social = _social_prompt() if config.AI_SOCIAL else ""
    stories_text = "\n".join(_story_block(i + 1, st) for i, st in enumerate(stories))
    prompt = PROMPT.format(n_all=len(stories), n_detail=n_detail, social=social,
                           stories=stories_text)

    out, model = _ask(key, prompt)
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
            "category": st.get("category") or "stocks",
            "related": st.get("related") or [],
            "basis": st["basis"],
            "summary": by_id.get(i + 1, "") if i < n_detail else "",
        } for i, st in enumerate(stories)],
        "social": _social_draft(key, model, out.get("social"), social, stories_text, stories)
                  if config.AI_SOCIAL else None,
    }


def _ask(key: str, prompt: str, lite: bool = True):
    """(JSON answer, model) from the first model in the chain that answers,
    or (None, last model tried). Not `lite`: no Flash-Lite model is asked."""
    out, model = None, None
    for model in [m for m in _model_chain(key) if lite or "lite" not in m]:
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
    return out, model


SOCIAL_ONLY_PROMPT = """You write a social media post about today's financial news.
Return JSON with only the "social" key: {{"social": {{...}}}}.
{social}
STORIES:
{stories}
"""


def _social_draft(key: str, model: str, raw, social_prompt: str, stories_text: str,
                  stories: List[Dict]) -> Optional[Dict]:
    """The social post from the main answer; when that one is missing or
    unusable (lighter models sometimes drop or garble it), one smaller request
    asks for the post alone."""
    got = _social(_social_in_lang(key, model, raw), stories)
    if got:
        return got
    print("[ai_news] no usable social draft in the main answer; asking for it alone")
    out, model = _ask(key, SOCIAL_ONLY_PROMPT.format(social=social_prompt, stories=stories_text))
    if not isinstance(out, dict):
        return None
    raw = out.get("social", out)
    got = _social(_social_in_lang(key, model, raw), stories)
    print("[ai_news] social draft from the second request: {}".format("ok" if got else "unusable"))
    return got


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
