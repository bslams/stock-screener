"""Post the topic of the day (the financial news topic most publishers covered)
to the Facebook Page and to Threads: one of its articles' headline and opening
translated into Thai, and the AI's analysis of what it may mean.

Run by .github/workflows/topic_post.yml (started by an Upstash QStash schedule,
every day 16:00 Thai time). It needs no data of the daily run:
  - reads the headlines of the last TOPIC_LOOKBACK_HOURS hours from the news
    feeds of jobs/news.py and groups them into topics (headlines that share
    keywords: names, tickers, subjects),
  - ranks the topics by how many different publishers covered them (Google News
    headlines carry their publisher: Reuters, Bloomberg...; CNBC and CNBC World
    count as one), and takes the first one that the Page has not posted in its
    recent topic posts (their "original news" line) and that has a text to
    translate: a readable article (jobs/ai_news.fetch_article: robots.txt
    respected; Google News links can't be read) or else a feed description.
    No post when no topic has TOPIC_MIN_SOURCES publishers and such a text.
  - the translated part: that article's headline and its first 2-3 sentences
    (about 50-80 words; a short excerpt with the source named, never the whole
    article). Its headline is the post's "original news" line.
  - asks Gemini for the post: the faithful translation of that headline (the
    post's first line) and opening, its analysis (the upside, the risk), what to watch next,
    the question and hashtags (from all the topic's headlines and up to 2
    articles). A line with a number that isn't in the news is dropped, and a
    translation that leaves out one of the opening's numbers is refused (the AI
    is asked again). Without Gemini (no key / no answer) nothing is posted (exit 1).
  - draws a card image (jobs/post_card.py: the translated headline, what the
    analysis covers, the publisher; skipped when Chrome is missing) and posts
    it with the text (Facebook: a photo post; Threads: on the main post).

A day is posted once: the job skips a platform where a post of today (Thai date)
has the "วิเคราะห์จากข่าว" heading.

Usage:
    python -m jobs.topic_post            # write the post and publish it
    python -m jobs.topic_post --dry-run  # only print it
    python -m jobs.topic_post --topics   # only print the ranked topics (no AI)
    python -m jobs.topic_post --force    # publish even if today's post is up
"""
import argparse
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set

import requests

from . import ai_news as ai, config, fb_post, news, post_card
from .movers_post import _tags

_TH_WHAT = "เกิดอะไรขึ้น"                                  # "what happened"
_TH_VIEW = "วิเคราะห์จากข่าว"                              # "analysis from the news"
_TH_UPSIDE = "มุมบวก"                                      # "the upside"
_TH_RISK = "ต้องระวัง"                                     # "the risk"
_TH_WATCH = "จับตาต่อ"                                     # "watch next"
_TH_MORE = "วิเคราะห์จากข่าวในเธรดด้านล่าง"                # "the analysis of this news in the thread below"
_TH_MORE_NEWS = "อ่านข่าวและวิเคราะห์จากข่าวในเธรดด้านล่าง"  # "the news and its analysis in the thread below"
_TH_FOLLOW = "กดติดตามเพจไว้ เจาะประเด็นข่าวร้อนให้ทุกวัน"  # "follow the Page: a hot topic explained every day"
_TH_OUTRO = "กดติดตามไว้ เจาะประเด็นข่าวร้อนให้ทุกวัน"    # "follow: a hot topic explained every day"
_TH_DISCLAIMER = "เพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"     # "for education, not investment advice"
_TH_READ_ON = "อ่านต่อในโพสต์"                            # "read on in the post"
_TH_ORIGINAL = "ข่าวต้นฉบับ"                               # "original news": also how a posted topic is spotted
_UP, _DOWN = "\U0001f7e2", "\U0001f534"                     # green / red circle

# One outlet with several feeds counts once.
_OUTLET = {"CNBC World": "CNBC", "Investing.com Crypto": "Investing.com"}

# Words of market wraps and headline style: shared by stories about different
# things, so they don't make two headlines one topic.
_GENERIC = set("""
wall street dow nasdaq futures index indexes indices investors investor trading traders trade's
rally rallies gains gain losses loss higher lower rise rises rising fall falls falling drop drops
jump jumps slide slides surge surges sink sinks climb climbs record high highs lows close closes
open opens live updates update week weeks ahead morning evening night price prices points percent
what know need here heres here's could more most best top amid after into over still just like
first last next year's today's month months quarter session sessions analyst analysts expert
experts watch watching sees expects expected deal deals plan plans move moves time big biggest
stock-market wall-street us ceo etf etfs uk eu nyse economy economic economies central bank
banks geopolitics monday tuesday wednesday thursday friday saturday sunday
""".split())
# Major outlets count twice when topics are ranked (keys of _outlet_key).
_MAJOR = set("""
reuters bloomberg cnbc wallstreetjournal wsj financialtimes ft marketwatch yahoofinance yahoo barrons
apnews associatedpress investing foxbusiness cnn cnnbusiness newyorktimes nytimes businessinsider
forbes fortune axios economist nikkeiasia coindesk bbc bbcnews washingtonpost morningstar seekingalpha
benzinga thestreet kiplinger politico southchinamorningpost guardian motleyfool fool
""".split())
_MIN_SHARED = 2      # keywords two headlines share to be one topic
_MIN_OVERLAP = 0.34  # ... and at least this share of the shorter headline's keywords
_MAX_HEADLINES = 25  # given to the AI
_MAX_ARTICLES = 2

TOPIC_PROMPT = """You write a social media post for Thai retail investors that explains today's
most-covered financial news topic and gives your analysis of it. The topic is the one covered by
the most publishers in the last {hours} hours; everything you know about it is below.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "headline": "a faithful translation of TO TRANSLATE / HEADLINE below: its full meaning, nothing
               added or left out (not a teaser, not a summary)",
  "what": "a faithful, complete translation of TO TRANSLATE / TEXT below, sentence by sentence:
           every fact, name and number in it, nothing added, left out or summarised, in natural
           news style",
  "upside": "max ~30 words: your analysis - the positive reading, why it matters and who may
             benefit (markets, sectors, currencies or the companies in the text), with the
             reason; empty string only when the text gives no basis for one",
  "risk": "max ~30 words: your analysis - the risk or negative reading and what it may mean,
           with the reason; empty string only when the text gives no basis for one",
  "watch": "max ~20 words: the next event, data, date or decision to watch, ONLY when the text
            names one; else empty string",
  "question": "one specific question that is easy to answer in a few words, asking readers'
               opinion about this news; not about buying or selling",
  "hashtags": ["#2 to #4 hashtags in {lang}, no spaces, for this topic"],
  "hashtags_en": ["#1 to #3 English hashtags for this topic, no spaces, e.g. #Fed #Nvidia"]
}}}}
"upside" and "risk" are your opinion (say different things in each, no repeats), so write them as one ("may", "could", "likely"
in {lang}), never as a certainty, and never forecast prices or index levels. Base them on the
facts below; you may name sectors, asset classes, currencies and well-known market relationships
(e.g. higher rates weigh on growth stocks), but companies, people, numbers and events only when
they are in the text. Balanced: no hype, no fear.
Numbers anywhere: only numbers written in the text below, written the same way (years as
written, not Buddhist-era years).
When the articles and headlines disagree, follow the articles. When there is only headlines,
say no more than they support.
Write fully in {lang}; English only for names, tickers and well-known terms such as AI, Fed or
CPI. No emoji in the texts (they are added); no engagement bait ("like / share / type 1 if...");
no "buy" / "sell", price targets or nudges to trade.

{topic}
"""


# --- Topics ------------------------------------------------------------------
def _keywords(title: str) -> Set[str]:
    kws = {re.sub(r"['’]s$", "", k) for k in news._keywords(title.replace("’", "'"))}
    return {k for k in kws if k not in _GENERIC and len(k) > 1}


def _same(a: Set[str], b: Set[str]) -> bool:
    """Two keyword sets are about the same topic."""
    shared = len(a & b)
    return shared >= _MIN_SHARED and shared / max(1, min(len(a), len(b))) >= _MIN_OVERLAP


def _outlet_key(name: str) -> str:
    """"Reuters" / "reuters.com" / "The Wall Street Journal" -> one key per outlet."""
    k = re.sub(r"^the\s+", "", name.lower().strip())
    k = re.sub(r"[^a-z0-9]", "", re.sub(r"\.(com|co\.uk|net|org)$", "", k))
    return {"yahoofinance": "yahoo", "wsj": "wallstreetjournal", "ft": "financialtimes",
            "nytimes": "newyorktimes", "ap": "apnews", "associatedpress": "apnews"}.get(k, k)


def headlines(hours: int) -> List[Dict]:
    """The news feeds' headlines of the last `hours` hours (no repeats), newest first."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    out, seen = [], set()
    for name, url in news.NAMED_FEEDS:
        google = name.startswith("Google")
        feed = news._parse_feed(url)
        if not feed.entries and name in news.FEED_FALLBACKS:
            feed, google = news._parse_feed(news.FEED_FALLBACKS[name]), True  # via Google News
        for e in feed.entries:
            dt = news._entry_time(e)
            raw = news._strip_html(e.get("title", "")).strip()
            if not raw or not dt or dt < since:
                continue
            title, publisher = raw, _OUTLET.get(name, name)
            if google:
                m = news._PUBLISHER_SUFFIX_RE.search(raw)
                title = news._PUBLISHER_SUFFIX_RE.sub("", raw).strip()
                publisher = ((e.get("source") or {}).get("title")
                             or (m.group(0).strip(" -") if m else "") or name)
            kws = _keywords(title)
            if title.lower() in seen or len(kws) < _MIN_SHARED:
                continue
            seen.add(title.lower())
            desc = "" if google else news._strip_html(e.get("summary") or e.get("description") or "")
            out.append({"title": title, "publisher": publisher, "link": e.get("link", ""),
                        "time": dt, "kws": kws, "desc": desc[:800], "google": google})
    out.sort(key=lambda h: h["time"], reverse=True)
    return out


def _profile(g: List[Dict]) -> Set[str]:
    """A group's keywords: those of a third of its headlines (all of a single one's)."""
    if len(g) == 1:
        return g[0]["kws"]
    common = Counter(k for h in g for k in h["kws"])
    return {k for k, n in common.items() if n >= max(2, len(g) / 3)}


def topics(heads: List[Dict]) -> List[Dict]:
    """Headlines grouped into topics, the most (major) publishers first:
    [{"items": [...], "publishers": [...], "score", "lead": headline, "keywords": [...]}]."""
    groups: List[List[Dict]] = []
    for h in heads:
        best, hits = None, 0
        for g in groups:
            n = sum(_same(h["kws"], m["kws"]) for m in g)
            if n > hits:
                best, hits = g, n
        if best is None:
            groups.append([h])
        else:
            best.append(h)
    merged = True  # then groups about the same topic become one
    while merged:
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if _same(_profile(groups[i]), _profile(groups[j])):
                    groups[i] += groups.pop(j)
                    merged = True
                    break
            if merged:
                break
    out = []
    for g in groups:
        g.sort(key=lambda h: h["time"], reverse=True)
        pubs = {}
        for h in g:
            pubs.setdefault(_outlet_key(h["publisher"]), h["publisher"])

        def major(h):
            return _outlet_key(h["publisher"]) in _MAJOR
        # the lead: the headline most like the others (a major outlet, a readable article, newest first)
        lead = max(g, key=lambda h: (sum(_same(h["kws"], m["kws"]) for m in g if m is not h),
                                     major(h), not h["google"], h["time"]))
        common = Counter(k for h in g for k in h["kws"])
        names = sorted(pubs.items(), key=lambda kv: kv[0] not in _MAJOR)  # major outlets first
        out.append({"items": g, "publishers": [v for _, v in names], "lead": lead,
                    "score": sum(2 if k in _MAJOR else 1 for k in pubs),
                    "keywords": [k for k, n in common.most_common(6) if n > 1 or len(g) == 1]})
    out.sort(key=lambda t: (t["score"], len(t["publishers"]), len(t["items"]), t["items"][0]["time"]),
             reverse=True)
    return out


def posted_titles() -> List[str]:
    """The original headlines of the Page's recent topic posts (Facebook), so a
    topic isn't posted again on the next days. [] when it can't be read."""
    if not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
        print("[topic_post] Facebook not set; recent topics not checked")
        return []
    try:
        r = requests.get("{}/{}/posts".format(fb_post.GRAPH_URL, config.FACEBOOK_PAGE_ID),
                         params={"fields": "message", "limit": 25,
                                 "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=30)
        r.raise_for_status()
    except requests.RequestException as exc:
        print("[topic_post] reading the Page's posts failed ({}); recent topics not checked".format(
            type(exc).__name__))
        return []
    out = []
    for post in r.json().get("data") or []:
        m = re.search(r"{}: \"(.+?)\"".format(_TH_ORIGINAL), post.get("message") or "")
        if m:
            out.append(m.group(1))
    return out


def _posted(topic: Dict, done: List[Set[str]]) -> bool:
    """The topic was in a recent post: one of its headlines is about that post's original news."""
    for d in done:
        if any(_same(h["kws"], d) for h in topic["items"]):
            return True
    return False


def pick(ranked: List[Dict], done_titles: List[str], most: int = 6):
    """(topic, its readable articles, the text to translate) of the first topic with
    TOPIC_MIN_SOURCES publishers that wasn't posted recently and has a text to
    translate (at most `most` topics are tried), or None. A text with a plain news
    headline first; only when no topic tried has one, the first topic's other text."""
    done = [_keywords(t) for t in done_titles]
    fallback = None
    for t in ranked:
        if most <= 0:
            break
        if len(t["publishers"]) < config.TOPIC_MIN_SOURCES:
            continue
        if _posted(t, done):
            print("[topic_post] already posted recently: {}".format(t["lead"]["title"][:90]))
            continue
        most -= 1
        articles = _articles(t)
        source = _source(t, articles)
        if source and source["plain"]:
            return t, articles, source
        if source:
            print("[topic_post] no plain news text (only: {}); next topic".format(source["title"][:80]))
            fallback = fallback or (t, articles, source)
        else:
            print("[topic_post] nothing to translate (no readable article or description): {}".format(
                t["lead"]["title"][:90]))
    if fallback:
        print("[topic_post] no topic has a plain news text; using: {}".format(fallback[2]["title"][:80]))
    return fallback


# --- The post ------------------------------------------------------------------
def _articles(topic: Dict) -> List[Dict]:
    """Up to _MAX_ARTICLES readable articles of the topic (the lead first)."""
    order = [topic["lead"]] + [h for h in topic["items"] if h is not topic["lead"]]
    out, tried = [], 0
    for h in order:
        if len(out) >= _MAX_ARTICLES or tried >= 5:
            break
        if h["google"] or not h["link"]:
            continue  # Google News links are redirects, not articles
        tried += 1
        got = ai.fetch_article(h["link"])
        print("[topic_post] article {}: {}".format(h["publisher"], got["status"]))
        if got["status"] == "ok":
            out.append({"publisher": h["publisher"], "title": h["title"], "text": got["text"]})
    return out


_DATELINE = re.compile(r"^[A-Z][A-Z .'/]{1,30}(?:,[^()\-\u2013\u2014]{1,20})?\s*(?:\([^)]{2,30}\))?\s*[-\u2013\u2014]+\s+")
_SENTENCE_END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"\u201d\u2019]))\s+(?=[\"\u201c\u2018']?[A-Z0-9])")
_ABBREV = re.compile(r"(?:\b(?:[A-Z]\.){1,3}|\b(?:Mr|Mrs|Ms|Dr|Inc|Corp|Co|Ltd|Jr|Sr|St|vs|No|Gov|Sen|Rep|Gen|"
                     r"Jan|Feb|Mar|Apr|Aug|Sept?|Oct|Nov|Dec)\.)$")
_MIN_EXCERPT, _MAX_EXCERPT = 50, 80  # words of the translated opening (at least 12)


def _excerpt(text: str) -> str:
    """The text's first 2-3 whole sentences (about 50-80 words), without a dateline
    ("NEW YORK, Nov 28 (Reuters) -"); "" when it has no usable sentence."""
    text = _DATELINE.sub("", re.sub(r"\s+", " ", text or "").strip())
    parts = []
    for p in _SENTENCE_END.split(text):
        if parts and _ABBREV.search(parts[-1]):  # "U.S." / "Nov." doesn't end a sentence
            parts[-1] += " " + p
        else:
            parts.append(p)
    out, words = [], 0
    for p in parts:
        if not re.search(r"[.!?][\"\u201d\u2019]?$", p):
            break  # a cut sentence (feed descriptions are cut)
        n = len(p.split())
        if out and (words + n > _MAX_EXCERPT or words >= _MIN_EXCERPT or len(out) == 3):
            break
        out.append(p)
        words += n
    return " ".join(out) if words >= 12 else ""


# Headlines that aren't a plain news report (stock lists, tips, questions, first
# person, opinion): translated word for word they read like advice or clickbait.
_NOT_NEWS = re.compile(
    r"^\d+\s|\b\d+\s+(?:\w+\s+)?(?:stocks?|shares|reasons|things|ways|picks)\b|\?|\b(?:I|I'm|I've|my|me)\b|"
    r"\bpoised to\b|\bshould you\b|\bwhat to do\b|\bto buy\b|\bbuy now\b|\bdon't miss\b|\bmillionaire\b|"
    r"\bopinion\b|\bcolumn\b|\byou\b|\byour\b", re.I)


def _source(topic: Dict, articles: List[Dict]) -> Optional[Dict]:
    """What the post translates: the headline and opening of a readable article,
    or else of a feed description; a plain news headline first (then an article
    before a description). None when the topic has neither."""
    found = [{"title": a["title"], "publisher": a["publisher"], "excerpt": _excerpt(a["text"]), "rank": 0}
             for a in articles]
    found += [{"title": h["title"], "publisher": h["publisher"], "excerpt": _excerpt(h["desc"]), "rank": 1}
              for h in [topic["lead"]] + [h for h in topic["items"] if h is not topic["lead"]]]
    found = [f for f in found if f["excerpt"]]
    if not found:
        return None
    for f in found:  # a plain news headline, and an opening that isn't a question
        f["plain"] = not _NOT_NEWS.search(f["title"]) and not re.search(r"\?[\"”’]?$", f["excerpt"])
    return min(found, key=lambda f: (not f["plain"], f["rank"]))


def _context(topic: Dict, articles: List[Dict], source: Dict) -> str:
    parts = ["TOPIC: covered by {} publishers: {}".format(
        len(topic["publishers"]), ", ".join(topic["publishers"])), "", "HEADLINES (newest first):"]
    for n, h in enumerate(topic["items"][:_MAX_HEADLINES], 1):
        parts.append("- [{}] {}, {}: {}".format(n, h["time"].strftime("%b %d %H:%M UTC"), h["publisher"], h["title"]))
        if h["desc"] and h["desc"].lower() != h["title"].lower():
            parts.append("  " + h["desc"])
    for n, a in enumerate(articles, 1):
        parts += ["", "ARTICLE {} ({}): {}".format(n, a["publisher"], a["title"]), a["text"]]
    if not articles:
        parts += ["", "(no article text could be read: only the headlines above)"]
    parts += ["", "TO TRANSLATE (from {}):".format(source["publisher"]),
              "HEADLINE: " + source["title"], "TEXT: " + source["excerpt"]]
    return "\n".join(parts)


def _numbers(text: str) -> Set[str]:
    """Numbers in a text, without thousands commas: "1,250.5" -> "1250.5"."""
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def _numbers_ok(text: str, allowed: Set[str]) -> bool:
    """Every number of 2+ digits (or with a decimal point) is in the source text."""
    return all(n in allowed for n in _numbers(text) if len(n) > 1)


HEADLINE_PROMPT = """Translate this news headline into {lang}: its full meaning, nothing added
or left out, in natural news style. Keep company names, people's names, tickers and numbers
exactly as written. Return JSON: {{"headline": "..."}}

HEADLINE: {title}
"""


def _translate_headline(key: str, model: str, title: str) -> str:
    """The source headline translated by one small request, or ""."""
    try:
        out = ai._generate(key, model, HEADLINE_PROMPT.format(lang=config.AI_SOCIAL_LANG, title=title))
        return str(out.get("headline") or "") if isinstance(out, dict) else ""
    except Exception as exc:  # noqa: BLE001
        print("[topic_post] headline translation failed: {}".format(" ".join(str(exc).split())[:160]))
        return ""


def _ask_ai(topic: Dict, articles: List[Dict], source: Dict) -> Optional[Dict]:
    """The AI's pieces, checked, or None."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[topic_post] GEMINI_API_KEY not set")
        return None
    context = _context(topic, articles, source)
    # the news text only (not the headlines' times)
    allowed = _numbers(" ".join([h["title"] + " " + h["desc"] for h in topic["items"][:_MAX_HEADLINES]]
                                + [a["title"] + " " + a["text"] for a in articles]
                                + [source["title"], source["excerpt"]]))
    # the translation keeps every number of the opening (nothing left out)
    must = {n for n in _numbers(source["excerpt"]) if len(n) > 1}
    prompt = TOPIC_PROMPT.format(hours=config.TOPIC_LOOKBACK_HOURS, lang=config.AI_SOCIAL_LANG,
                                 topic=context)
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = ai._social_in_lang(key, model, out.get("social", out)) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[topic_post] AI attempt {}: no answer".format(attempt))
            continue

        def line(v, name):
            s = ai._social_line(v)
            if s and not _numbers_ok(s, allowed):
                print("[topic_post] {} dropped (a number not in the news): {}".format(name, s[:80]))
                return ""
            return s if s and ai._lang_ok(s) else ""

        def lines(name, most):
            vals = raw.get(name)
            vals = vals if isinstance(vals, list) else [vals]
            return [s for s in (line(v, name) for v in vals) if s][:most]

        what = " ".join(lines("what", 6))
        if what and must - _numbers(what):
            print("[topic_post] translation leaves out {}: {}".format(
                ", ".join(sorted(must - _numbers(what))), what[:80]))
            what = ""
        got = {"headline": line(raw.get("headline"), "headline"),
               "what": what}
        if not got["headline"]:
            # lighter models often leave the headline in English or drop it:
            # one small request translates just the headline
            print("[topic_post] headline unusable ({!r}); asking {} to translate it alone".format(
                str(raw.get("headline") or "")[:80], model))
            got["headline"] = line(_translate_headline(key, model, source["title"]), "headline")
        missing = [k for k, v in got.items() if not v]
        got.update({k: line(raw.get(k), k) for k in ("upside", "risk", "watch")})
        if not (got["upside"] or got["risk"]):
            missing.append("upside / risk")
        if missing:
            print("[topic_post] AI attempt {}: no usable {}".format(attempt, ", ".join(missing)))
            continue
        got.update(question=ai._social_line(raw.get("question")),
                   hashtags=raw.get("hashtags") or [], hashtags_en=raw.get("hashtags_en") or [],
                   model=model)
        return got
    return None


def card(got: Dict, source: Dict):
    """The post's card image (headline, what the analysis covers), or None."""
    covers = [t for k, t in (("upside", _TH_UPSIDE), ("risk", _TH_RISK), ("watch", _TH_WATCH)) if got.get(k)]
    return post_card.topic_card(
        _TH_VIEW, ai.th_date(datetime.now(timezone(timedelta(hours=7))).date()), got["headline"],
        " · ".join(covers), _TH_READ_ON, "{}: {}".format(_TH_ORIGINAL, source["publisher"]))


def build_post(got: Dict, source: Dict) -> Dict:
    """{"facebook": text, "threads": [parts]} from the AI's pieces and
    the translated source."""
    original = "\U0001f4c4 {}: \"{}\" ({})".format(_TH_ORIGINAL, source["title"].replace('"', "'"),
                                                   source["publisher"])
    headline = "\U0001f4cc " + got["headline"]
    what = "\U0001f4dd {}\n{}".format(_TH_WHAT, got["what"])
    sides = [s for s in (
        "{} {}: {}".format(_UP, _TH_UPSIDE, got["upside"]) if got.get("upside") else "",
        "{} {}: {}".format(_DOWN, _TH_RISK, got["risk"]) if got.get("risk") else "",
        "\U0001f440 {}: {}".format(_TH_WATCH, got["watch"]) if got.get("watch") else "") if s]
    # the analysis: its heading over the upside / risk / watch lines
    view = "\n".join(["\U0001f9e0 " + _TH_VIEW] + sides)
    question = "\U0001f4ac " + got["question"] if got.get("question") else ""
    tags = []
    _tags(got.get("hashtags"), 4, tags)
    _tags(str(config.TOPIC_TAGS).split(), 8, tags)
    _tags(got.get("hashtags_en"), 3, tags)

    # Facebook: blocks split by "." lines (Facebook drops plain empty lines)
    blocks = [[headline], what.split("\n"), view.split("\n")]
    if question:
        blocks.append([question])
    blocks.append(["\U0001f514 " + _TH_FOLLOW, "⚠️ " + _TH_DISCLAIMER, original])
    if tags:
        blocks.append([" ".join(tags)])
    fb = []
    for b in blocks:
        fb += ([ai._SEP] if fb else []) + b

    # Threads: the news in the main post, the AI's view in the replies
    topic_tag = ai.topic_tag(config.TOPIC_THREADS_TOPIC)
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic_tag] if topic_tag else tags[:1])
    head = [headline, ""]
    # the translation whole: in the main post when it fits, else in the first reply
    replies = []
    if ai._tlen("\n".join(head + [what] + tail)) <= ai._THREADS_MAX:
        main = "\n".join(head + [what] + tail)
    else:
        tail[1] = "\U0001f447 " + _TH_MORE_NEWS
        main = ai._cut("\n".join(head[:-1] + tail), ai._THREADS_MAX)
        replies.append(ai._cut(what, ai._THREADS_MAX))
    replies.append(ai._cut(view, ai._THREADS_MAX))
    end = ([question, ""] if question else []) + ["\U0001f514 " + _TH_OUTRO, "⚠️ " + _TH_DISCLAIMER,
                                                  original]
    replies.append(ai.tag_line(ai._cut("\n".join(end), ai._THREADS_MAX),
                               ([topic_tag] if topic_tag else []) + tags))
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(replies)}


def _show_topics(ranked: List[Dict], most: int = 8) -> None:
    for n, t in enumerate(ranked[:most], 1):
        print("{:>2}. score {}: {} publishers, {} headlines [{}]\n    {} ({})\n    {}".format(
            n, t["score"], len(t["publishers"]), len(t["items"]), ", ".join(t["keywords"]),
            t["lead"]["title"], t["lead"]["publisher"], ", ".join(t["publishers"][:8])))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--topics", action="store_true", help="only print the ranked topics (no AI)")
    ap.add_argument("--force", action="store_true", help="post even if today's post is already up")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    todo, failed = [], False
    if not (args.dry_run or args.topics):
        # today's topic post: one from today (Thai date) with the analysis heading
        # (Facebook) or the "analysis in the thread below" line (Threads)
        todo, failed = fb_post.platforms(args.force, _TH_VIEW,
                                         day=datetime.now(timezone(timedelta(hours=7))).date())
        if not todo:
            print("[topic_post] nothing to post")
            return 1 if failed else 0

    heads = headlines(config.TOPIC_LOOKBACK_HOURS)
    ranked = topics(heads)
    print("[topic_post] {} headlines of the last {}h in {} topics".format(
        len(heads), config.TOPIC_LOOKBACK_HOURS, len(ranked)))
    if args.topics:
        _show_topics(ranked)
        return 0
    picked = pick(ranked, posted_titles())
    if not picked:
        print("[topic_post] no new topic with {}+ publishers and a text to translate; nothing posted".format(
            config.TOPIC_MIN_SOURCES))
        _show_topics(ranked, 3)
        return 0
    topic, articles, source = picked
    print("[topic_post] topic: {} ({} publishers, {} headlines)\n[topic_post] translating {}: {}".format(
        topic["lead"]["title"], len(topic["publishers"]), len(topic["items"]),
        source["publisher"], source["title"]))
    print("[topic_post] text: " + source["excerpt"])

    got = _ask_ai(topic, articles, source)
    if not got:
        print("[topic_post] the AI gave no usable post; nothing posted")
        return 1
    post = build_post(got, source)
    image = card(got, source)
    print("[topic_post] image: {}".format(image or "none (text only)"))
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run ({}); this would be posted".format(got["model"]))
        return 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], got["model"],
                                image=image) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
