"""Post the topic of the day (the financial news topic most publishers covered)
to the Facebook Page and to Threads: what happened, in Thai, and the AI's view
of what it may mean.

Run by .github/workflows/topic_post.yml (started by an Upstash QStash schedule,
every day 16:00 Thai time). It needs no data of the daily run:
  - reads the headlines of the last TOPIC_LOOKBACK_HOURS hours from the news
    feeds of jobs/news.py and groups them into topics (headlines that share
    keywords: names, tickers, subjects),
  - ranks the topics by how many different publishers covered them (Google News
    headlines carry their publisher: Reuters, Bloomberg...; CNBC and CNBC World
    count as one), and takes the first one that the Page has not posted in its
    recent topic posts (their "original news" line). No post when no topic has
    TOPIC_MIN_SOURCES publishers.
  - reads up to 2 of that topic's articles (jobs/ai_news.fetch_article: robots.txt
    respected) and asks Gemini for the post: the hook, a Thai headline, what
    happened (in its own words, not a translation), its view, the upside, the
    risk, what to watch next, the question and hashtags. A line with a number
    that isn't in the headlines / articles is dropped. Without Gemini (no key /
    no answer) nothing is posted (exit 1): the post is the AI's view.

The post's date line has the Thai date ("🔎 <series> | <date>"), so a day is
posted once.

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

from . import ai_news as ai, config, fb_post, news
from .movers_post import _tags

_TH_WHAT = "เกิดอะไรขึ้น"                                  # "what happened"
_TH_VIEW = "วิเคราะห์จากข่าว"                              # "analysis from the news"
_TH_UPSIDE = "มุมบวก"                                      # "the upside"
_TH_RISK = "ต้องระวัง"                                     # "the risk"
_TH_WATCH = "จับตาต่อ"                                     # "watch next"
_TH_MORE = "วิเคราะห์จากข่าวในเธรดด้านล่าง"                # "the analysis of this news in the thread below"
_TH_FOLLOW = "กดติดตามเพจไว้ เจาะประเด็นข่าวร้อนให้ทุกวัน"  # "follow the Page: a hot topic explained every day"
_TH_OUTRO = "กดติดตามไว้ เจาะประเด็นข่าวร้อนให้ทุกวัน"    # "follow: a hot topic explained every day"
_TH_DISCLAIMER = "เพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"     # "for education, not investment advice"
_TH_MORE_PUBS = "และอีก {} แห่ง"                           # "and {n} more"
_TH_ORIGINAL = "ข่าวต้นฉบับ"                               # "original news": also how a posted topic is spotted
_ICON = "\U0001f50e"                                        # magnifying glass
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
  "hook": "first line, max ~12 words: the heart of the story, true to the text - no clickbait",
  "hook_icon": "one of: {icons}",
  "headline": "the topic as one news headline, max ~18 words: the main fact, not a teaser",
  "lead": "the number [n] of the headline below that states the main fact most plainly (a news
           report, not an opinion, a question or a personal story)",
  "what": ["2 to 4 short sentences: what happened, who, and the key facts, in your own words
            (not a sentence-by-sentence translation of an article)"],
  "view": ["2 or 3 points, max ~30 words each: your analysis - why it matters and what it may
            mean for markets, sectors, currencies or the companies in the text, with the reason"],
  "upside": "max ~25 words: the positive reading or who may benefit; empty string when the
             text gives no basis for one",
  "risk": "max ~25 words: the risk or the negative reading; empty string when the text gives
           no basis for one",
  "watch": "max ~20 words: the next event, data, date or decision to watch, ONLY when the text
            names one; else empty string",
  "question": "one specific question that is easy to answer in a few words, asking readers'
               opinion about this news; not about buying or selling",
  "hashtags": ["#2 to #4 hashtags in {lang}, no spaces, for this topic"],
  "hashtags_en": ["#1 to #3 English hashtags for this topic, no spaces, e.g. #Fed #Nvidia"]
}}}}
"view", "upside" and "risk" are your opinion, so write them as one ("may", "could", "likely"
in {lang}), never as a certainty, and never forecast prices or index levels. Base them on the
facts below; you may name sectors, asset classes, currencies and well-known market relationships
(e.g. higher rates weigh on growth stocks), but companies, people, numbers and events only when
they are in the text. Balanced: no hype, no fear.
Numbers anywhere: only numbers written in the text below, written the same way.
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
                        "time": dt, "kws": kws, "desc": desc[:400], "google": google})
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


def pick(ranked: List[Dict], done_titles: List[str]) -> Optional[Dict]:
    """The first topic with TOPIC_MIN_SOURCES publishers that wasn't posted recently."""
    done = [_keywords(t) for t in done_titles]
    for t in ranked:
        if len(t["publishers"]) < config.TOPIC_MIN_SOURCES:
            continue
        if _posted(t, done):
            print("[topic_post] already posted recently: {}".format(t["lead"]["title"][:90]))
            continue
        return t
    return None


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


def _context(topic: Dict, articles: List[Dict]) -> str:
    parts = ["TOPIC: covered by {} publishers: {}".format(
        len(topic["publishers"]), ", ".join(topic["publishers"])), "", "HEADLINES (newest first):"]
    for n, h in enumerate(topic["items"][:_MAX_HEADLINES], 1):
        parts.append("[{}] {}, {}: {}".format(n, h["time"].strftime("%b %d %H:%M UTC"), h["publisher"], h["title"]))
        if h["desc"] and h["desc"].lower() != h["title"].lower():
            parts.append("  " + h["desc"])
    for n, a in enumerate(articles, 1):
        parts += ["", "ARTICLE {} ({}): {}".format(n, a["publisher"], a["title"]), a["text"]]
    if not articles:
        parts += ["", "(no article text could be read: only the headlines above)"]
    return "\n".join(parts)


def _numbers(text: str) -> Set[str]:
    """Numbers in a text, without thousands commas: "1,250.5" -> "1250.5"."""
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def _numbers_ok(text: str, allowed: Set[str]) -> bool:
    """Every number of 2+ digits (or with a decimal point) is in the source text."""
    return all(n in allowed for n in _numbers(text) if len(n) > 1)


def _ask_ai(topic: Dict, articles: List[Dict]) -> Optional[Dict]:
    """The AI's pieces, checked, or None."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[topic_post] GEMINI_API_KEY not set")
        return None
    context = _context(topic, articles)
    # the news text only (not the headlines' times)
    allowed = _numbers(" ".join([h["title"] + " " + h["desc"] for h in topic["items"][:_MAX_HEADLINES]]
                                + [a["title"] + " " + a["text"] for a in articles]))
    prompt = TOPIC_PROMPT.format(hours=config.TOPIC_LOOKBACK_HOURS, lang=config.AI_SOCIAL_LANG,
                                 icons=", ".join(ai._ICONS), topic=context)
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

        got = {"hook": line(raw.get("hook"), "hook"), "headline": line(raw.get("headline"), "headline"),
               "what": lines("what", 4), "view": lines("view", 3)}
        missing = [k for k, v in got.items() if not v]
        if missing:
            print("[topic_post] AI attempt {}: no usable {}".format(attempt, ", ".join(missing)))
            continue
        got.update({k: line(raw.get(k), k) for k in ("upside", "risk", "watch")})
        try:  # the headline the AI calls the plainest report of the main fact
            lead = topic["items"][:_MAX_HEADLINES][int(str(raw.get("lead")).strip(" []")) - 1]
        except (ValueError, IndexError):
            lead = topic["lead"]
        got.update(lead=lead, hook_icon=ai._ICONS.get(str(raw.get("hook_icon") or "").strip().lower(), "\U0001f525"),
                   question=ai._social_line(raw.get("question")),
                   hashtags=raw.get("hashtags") or [], hashtags_en=raw.get("hashtags_en") or [],
                   model=model)
        return got
    return None


def date_line(now: Optional[datetime] = None) -> str:
    """'🔎 <series> | <Thai date>': also how a repeat is spotted."""
    now = now or datetime.now(timezone(timedelta(hours=7)))
    return "{} {} | {}".format(_ICON, config.TOPIC_SERIES, ai.th_date(now))


def build_post(topic: Dict, got: Dict) -> Dict:
    """{"facebook": text, "threads": [parts]} from the topic and the AI's pieces."""
    pubs = topic["publishers"]
    sources = "\U0001f4f0 {}: {}".format(ai._TH_SOURCES, ", ".join(pubs[:4]) + (
        " " + _TH_MORE_PUBS.format(len(pubs) - 4) if len(pubs) > 4 else ""))
    lead = got.get("lead") or topic["lead"]
    original = "\U0001f4c4 {}: \"{}\" ({})".format(_TH_ORIGINAL, lead["title"].replace('"', "'"),
                                                   lead["publisher"])
    hook = "{} {}".format(got["hook_icon"], got["hook"])
    headline = "\U0001f4cc " + got["headline"]
    what = "\U0001f4dd {}\n{}".format(_TH_WHAT, " ".join(got["what"]))
    view = "\U0001f9e0 {}\n{}".format(_TH_VIEW, "\n".join("• " + v for v in got["view"]))
    sides = [s for s in (
        "{} {}: {}".format(_UP, _TH_UPSIDE, got["upside"]) if got.get("upside") else "",
        "{} {}: {}".format(_DOWN, _TH_RISK, got["risk"]) if got.get("risk") else "",
        "\U0001f440 {}: {}".format(_TH_WATCH, got["watch"]) if got.get("watch") else "") if s]
    question = "\U0001f4ac " + got["question"] if got.get("question") else ""
    tags = []
    _tags(got.get("hashtags"), 4, tags)
    _tags(str(config.TOPIC_TAGS).split(), 8, tags)
    _tags(got.get("hashtags_en"), 3, tags)
    line = date_line()

    # Facebook: blocks split by "." lines (Facebook drops plain empty lines)
    blocks = [[hook], [line], [headline], what.split("\n"), view.split("\n")]
    if sides:
        blocks.append(sides)
    if question:
        blocks.append([question])
    blocks.append(["\U0001f514 " + _TH_FOLLOW, "⚠️ " + _TH_DISCLAIMER, sources, original])
    if tags:
        blocks.append([" ".join(tags)])
    fb = []
    for b in blocks:
        fb += ([ai._SEP] if fb else []) + b

    # Threads: the news in the main post, the AI's view in the replies
    topic_tag = ai.topic_tag(config.TOPIC_THREADS_TOPIC)
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic_tag] if topic_tag else tags[:1])
    head = [hook, "", line, "", headline, ""]
    room = ai._THREADS_MAX - ai._tlen("\n".join(head + tail)) - 1
    said = list(got["what"])  # whole sentences while they fit; cut only a too long first one
    while len(said) > 1 and ai._tlen("\U0001f4dd {}\n{}".format(_TH_WHAT, " ".join(said))) > room:
        said.pop()
    short = ai._cut("\U0001f4dd {}\n{}".format(_TH_WHAT, " ".join(said)), room)
    main = "\n".join(head + [short] + tail) if room > 40 else ai._cut("\n".join(head[:3] + tail), ai._THREADS_MAX)
    replies = [ai._cut(view, ai._THREADS_MAX)]
    if sides:
        replies.append(ai._cut("\n".join(sides), ai._THREADS_MAX))
    end = ([question, ""] if question else []) + ["\U0001f514 " + _TH_OUTRO, "⚠️ " + _TH_DISCLAIMER,
                                                  sources, original]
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

    line = date_line()
    todo, failed = [], False
    if not (args.dry_run or args.topics):
        todo, failed = fb_post.platforms(args.force, line)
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
    topic = pick(ranked, posted_titles())
    if not topic:
        print("[topic_post] no new topic with {}+ publishers; nothing posted".format(config.TOPIC_MIN_SOURCES))
        _show_topics(ranked, 3)
        return 0
    print("[topic_post] topic: {} ({} publishers, {} headlines)".format(
        topic["lead"]["title"], len(topic["publishers"]), len(topic["items"])))

    got = _ask_ai(topic, _articles(topic))
    if not got:
        print("[topic_post] the AI gave no usable post; nothing posted")
        return 1
    post = build_post(topic, got)
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run ({}); this would be posted".format(got["model"]))
        return 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], got["model"]) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
