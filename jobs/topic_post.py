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
  - asks Gemini for the post, for investors who want the details: the faithful
    translation of that headline (the post's first line) and opening, the story's
    key points (in the AI's own words, from all the topic's headlines and up to 2
    articles), its background, the analysis (the upside, the risk, what it may mean
    for investors), what to watch next, the question and hashtags. A line with a
    number that isn't in the news is dropped, and a translation that leaves out
    one of the opening's numbers is refused (the AI is asked again). Without
    Gemini (no key / no answer) nothing is posted (exit 1).
  - draws a card image (jobs/post_card.py: the translated headline, what the
    analysis covers, the publisher; skipped when Chrome is missing) and posts
    it with the text (Facebook: a photo post; Threads: on the main post).

A day is posted once: the job skips a platform where a post of today (Thai date)
has the "วิเคราะห์จากข่าว" heading.

On demand (--url / --topic, the workflow's inputs): a story you pick, posted at
once in the same format, labelled "เจาะข่าว" instead. It doesn't count as the
day's post (the 16:00 post still goes up, about another topic, since this one is
then a recent topic) and is posted unless the same article is in a recent post.
  - --url: that page only, translated whole: the headline, the text and the source,
    no key points, analysis or question. A long page (over about 800 words) is
    translated in parts, one Gemini request each; a part with a wrong number or
    something left out is asked again, and nothing is posted unless every part is
    fine. Flash-Lite isn't used: when Gemini Flash is busy or out of quota on every
    key, nothing is posted (exit 1; run it again later). No feeds' headlines, other article or
    search: a page that can't be read (robots.txt, a site that refuses bots, a
    paywall) posts nothing (exit 1). --topic and --kind are not used with it. A
    Thai news site's article works too.
  - --topic: words (English, or Thai: then translated for the search) searched
    in the feeds' headlines of the last 48 hours or more; the best-covered
    matching story with a readable text is posted. Thai words that the English
    feeds don't have are searched in Thai news (from_thai: Kaohoon, InfoQuest,
    HoonSmart and Mitihoon's search, the latest Thairath Money and Prachachat
    stories, Google News in Thai as context). Short words find more ("TISA").
  - a Thai source (a Thai article or Thai news) isn't translated: the AI writes its
    headline and opening again in its own words (every fact and number kept; a text
    that mostly copies the source is refused), the rest of the post as usual.
  - --kind person (with --topic): a story about a person (a death, illness, retirement, new CEO,
    arrest...). The analysis is their path and what they built, what comes next
    and the impact on investors (no upside / risk), in a respectful tone.
  - --alert: a breaking alert instead, labelled "🚨 ข่าวด่วน": the translated
    headline and article, the source and a card image, no key points, analysis or
    video. Like any topic post it then counts as a recent topic, so a full post of
    the same article later needs --force.
  - the workflow's "video" input also tells it as a video (jobs/topic_video.py
    --on-demand: Reel, Story, TikTok; its own repeat line, so the day's video
    still goes up).

Usage:
    python -m jobs.topic_post            # write the post and publish it
    python -m jobs.topic_post --dry-run  # only print it
    python -m jobs.topic_post --topics   # only print the ranked topics (no AI)
    python -m jobs.topic_post --force    # publish even if today's post is up
    python -m jobs.topic_post --url URL  # translate this page (only) and post it now
    python -m jobs.topic_post --topic "Nvidia earnings"   # post the story about it now
    python -m jobs.topic_post --topic "Warren Buffett" --kind person   # a story about a person (path / next / impact)
    python -m jobs.topic_post --url URL --alert           # the same, labelled as breaking news
    python -m jobs.topic_post --url URL --video-only --save-parts F   # only the video's facts, no text
                                              # post (the article's post is up, its video failed)
    python -m jobs.topic_post --save-parts F  # also save the post's facts for the video
                                              # (jobs/topic_video.py; the AI's view left out)
    python -m jobs.topic_post --output reel   # what the day's post is on Facebook (TOPIC_OUTPUT):
                                              # all / post / reel / story / reel_story

What goes on Facebook (--output, else TOPIC_OUTPUT; the day's post only, an on-demand
post is always the text post): "all" (default) the text post and the video (Reel +
Story), "post" the post only (card image + text), "reel" / "story" / "reel_story" the video only
(jobs/topic_video.py posts it, and then keeps the topic in Upstash Redis, RECENT_KEY,
since no text post on the Page tells it was posted). Threads always gets the text post.
"ig_post" (an on-demand post too): the Instagram post only (card image + caption), no
Facebook, no Threads, no video.
"""
import argparse
import difflib
import html
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set
from urllib.parse import quote_plus, urlencode, urlparse

import requests

from . import ai_news as ai, config, fb_post, news, post_card, redis_store
from .movers_post import _tags

_TH_WHAT = "เกิดอะไรขึ้น"                                  # "what happened"
_TH_VIEW = "วิเคราะห์จากข่าว"                              # "analysis from the news"
_TH_UPSIDE = "มุมมองเชิงบวก"                               # "the positive view"
_TH_RISK = "ความเสี่ยงที่ควรระวัง"                              # "what to be careful of"
_TH_WATCH = "ประเด็นที่ควรติดตามต่อ"                          # "what to watch next"
_TH_MORE = "บทวิเคราะห์ของข่าวนี้ อยู่ในเธรดด้านล่าง"                # "the analysis of this news in the thread below"
_TH_MORE_NEWS = "เนื้อหาข่าวและบทวิเคราะห์ อยู่ในเธรดด้านล่าง"  # "the news and its analysis in the thread below"
_TH_FOLLOW = "ติดตามเพจไว้ ทุกวันเราวิเคราะห์ประเด็นข่าวสำคัญให้อย่างเจาะลึก"  # "follow the Page: a hot topic explained every day"
_TH_OUTRO = "ติดตามไว้ ทุกวันเราวิเคราะห์ประเด็นข่าวสำคัญให้อย่างเจาะลึก"    # "follow: a hot topic explained every day"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"     # "for education, not investment advice"
_TH_READ_ON = "อ่านต่อในโพสต์"                            # "read on in the post"
_TH_ORIGINAL = "ข่าวต้นฉบับ"                               # "original news": also how a posted topic is spotted
_TH_LINK = "อ่านข่าวเต็ม"                                  # "read the full article"
_TH_POINTS = "ประเด็นสำคัญ"                                # "key points"
_TH_BACKGROUND = "เบื้องหลัง"                              # "background"
_TH_IMPACT = "ผลต่อนักลงทุน"                               # "what it means for investors"
# The on-demand post (--url / --topic): its own label and headings, without
# _TH_VIEW, so it isn't taken for the day's 16:00 post.
_TH_DEEP = "เจาะข่าว"                                      # "the news, in depth"
_TH_DEEP_VIEW = "บทวิเคราะห์"                              # "analysis"
_TH_DEEP_MORE = "บทวิเคราะห์เชิงลึก อยู่ในเธรดด้านล่าง"             # "read the deep dive in the thread below"
# --alert (on demand): a short breaking flash, the translation only (no analysis)
_TH_ALERT = "ข่าวด่วน"                                      # "breaking news"
_ALERT_ICON = "\U0001f6a8"                                  # rotating light
_UP, _DOWN = "\U0001f7e2", "\U0001f534"                     # green / red circle
_BULLET = "• "                                              # a key point's mark
# --kind person (on demand): a story about a person (a death, retirement, new CEO...):
# their path and what comes next instead of the upside / risk
_TH_PATH = "เส้นทางและผลงาน"                               # "their path and what they built"
_TH_NEXT = "ต่อจากนี้"                                     # "what comes next"
KINDS = ("news", "person")
# the analysis' keys by kind (in the post's order); a post needs one of the first two
VIEWS = {"news": ("upside", "risk", "impact"), "person": ("legacy", "next", "impact")}
_VIEW_HEAD = {"upside": (_UP, _TH_UPSIDE), "risk": (_DOWN, _TH_RISK), "impact": ("\U0001f3af", _TH_IMPACT),
              "legacy": ("\U0001f9ed", _TH_PATH), "next": ("⏭️", _TH_NEXT)}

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

_ABOUT_TOP = ("today's most-covered financial news topic and gives your analysis of it. The topic is "
              "the one covered by the most publishers in the last {hours} hours")
_ABOUT_PICKED = ("a financial news story the Page's editor picked to post now (it may be breaking "
                 "news) and gives your analysis of it")

TOPIC_PROMPT = """You write a social media post for Thai investors who want to read the news in
depth: it explains {about}; everything you know about it is below.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "headline": {headline_rule},
  "what": {what_rule},
  "points": ["4 to 6 key facts of the story for investors who want the details, from all the
              ARTICLES and HEADLINES below (not only TO TRANSLATE): one sentence each, max ~35
              words, in your own words (never copied sentences), with the names, numbers and
              dates that matter; facts only, no opinion; not a repeat of the 'what' text"],
  "background": "max ~50 words: the context - what led to this or why it is happening, from the
                 text; general well-known context (e.g. what the Fed does) is fine, but no facts,
                 numbers or dates that aren't below; empty string when there is none",
{views}
  "watch": "max ~30 words: the next events, data, dates or decisions to watch, ONLY when the
            text names them; else empty string",
  "question": "one specific question that is easy to answer in a few words, asking readers'
               opinion about this news; not about buying or selling",
  "hashtags": ["#2 to #4 hashtags in {lang}, no spaces, for this topic"],
  "hashtags_en": ["#1 to #3 English hashtags for this topic, no spaces, e.g. #Fed #Nvidia"]
}}}}
{view_rule}
Numbers anywhere: only numbers written in the text below, written the same way ({year_rule}).
When the articles and headlines disagree, follow the articles. When there is only headlines,
say no more than they support.
Write fully in {lang}; English only for names, tickers and well-known terms such as AI, Fed or
CPI. No emoji in the texts (they are added); no engagement bait ("like / share / type 1 if...");
no "buy" / "sell", price targets or nudges to trade.
{focus}
{topic}
"""
_VIEWS_PROMPT = {"news": """  "upside": "max ~45 words: your analysis - the positive reading, why it matters and who may
             benefit (markets, sectors, currencies or the companies in the text), with the
             reason; empty string only when the text gives no basis for one",
  "risk": "max ~45 words: your analysis - the risk or negative reading and what it may mean,
           with the reason; empty string only when the text gives no basis for one",
  "impact": "max ~50 words: your analysis - what it may mean for investors: the markets, sectors,
             asset classes or currencies it touches, and for Thai investors (Thai stocks of that
             sector, the baht, gold, exporters...) only where the link is clear; empty string
             when the text gives no basis for one",""",
                 "person": """  "legacy": "max ~55 words: who this person is for investors and what they built or are known
             for (their company, role, record, ideas, the lessons investors take from them),
             from the text; well-known facts about them are fine, but numbers and dates only
             when they are in the text; empty string when there is no basis",
  "next": "max ~45 words: what comes next - who takes over or what changes at the company or
           institution, the plans and open questions, from the text; anything beyond the text
           as your reading ("may"); empty string when there is no basis",
  "impact": "max ~50 words: your analysis - what it may mean for investors: the company's shares,
             the companies, funds or markets tied to this person, and for Thai investors only where
             the link is clear; empty string when the text gives no basis for one","""}
_VIEW_RULE = {"news": """"upside", "risk" and "impact" are your opinion (say different things in each, no repeats), so write them as one ("may", "could", "likely"
in {lang}), never as a certainty, and never forecast prices or index levels. Base them on the
facts below; you may name sectors, asset classes, currencies and well-known market relationships
(e.g. higher rates weigh on growth stocks), but companies, people, numbers and events only when
they are in the text. Balanced: no hype, no fear.""",
              "person": """This story is about a person (e.g. a death, illness, retirement, resignation, appointment or
arrest). Be respectful and sober: never present a person's death, illness or misfortune as good
news or an opportunity, no jokes, no guessing about causes, health or private life beyond the
text. For a death, the headline and texts say it plainly and with respect. "legacy", "next" and
"impact" say different things (no repeats); "next" and "impact" are your opinion, so write them
as one ("may", "could", "likely" in {lang}), never as a certainty, and never forecast prices or
index levels. Companies, people, numbers and events only when they are in the text (well-known
facts about this person in "legacy" excepted, without numbers). Balanced: no hype, no fear."""}
_HEADLINE_TRANSLATE = ('"a faithful translation of TO TRANSLATE / HEADLINE below: its full meaning, '
                       'nothing added or left out (not a teaser, not a summary)"')
_WHAT_TRANSLATE = '''"a faithful, complete translation of TO TRANSLATE / TEXT below, sentence by sentence:
           every fact, name and number in it, nothing added, left out or summarised, in natural
           news style"'''
# a Thai source (a Thai news site): written again in the AI's own words, not copied
_HEADLINE_REWRITE = ('"TO TRANSLATE / HEADLINE below is already in Thai: write it again in your own '
                     'words (not copied), its full meaning, nothing added or left out (not a teaser, '
                     'not a summary)"')
_WHAT_REWRITE = '''"TO TRANSLATE / TEXT below is already in Thai: write it again in your own words,
           sentence by sentence (never copy its sentences): every fact, name and number in it,
           nothing added, left out or summarised, in natural news style"'''
_YEARS_TRANSLATE = "years as written, not Buddhist-era years"
_YEARS_REWRITE = "years as written: the Thai text's Buddhist-era years stay Buddhist-era"
# a --topic story whose only text is in an article about several stories (a market wrap)
_HEADLINE_OWN = ('"a short, factual news headline about ONLY the FOCUS story, from its facts below '
                 '(TO TRANSLATE / HEADLINE also covers other stories: do not translate it); not a teaser"')
_FOCUS = """FOCUS: this post is only about "{query}". Every part (headline, what, points,
background, analysis, watch, question, hashtags) is about this one story: leave out the other
news in the articles and headlines below (a market wrap or roundup covers several stories).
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


def _topic(g: List[Dict], lead: Optional[Dict] = None) -> Dict:
    """A group of headlines as a topic: {"items" (newest first), "publishers" (major
    outlets first), "lead", "score", "keywords"}. The lead, when not given: the
    headline most like the others (a major outlet, a readable article, newest first)."""
    g.sort(key=lambda h: h["time"], reverse=True)
    pubs = {}
    for h in g:
        pubs.setdefault(_outlet_key(h["publisher"]), h["publisher"])

    def major(h):
        return _outlet_key(h["publisher"]) in _MAJOR
    lead = lead or max(g, key=lambda h: (sum(_same(h["kws"], m["kws"]) for m in g if m is not h),
                                         major(h), not h["google"], h["time"]))
    common = Counter(k for h in g for k in h["kws"])
    names = sorted(pubs.items(), key=lambda kv: kv[0] not in _MAJOR)
    return {"items": g, "publishers": [v for _, v in names], "lead": lead,
            "score": sum(2 if k in _MAJOR else 1 for k in pubs),
            "keywords": [k for k, n in common.most_common(6) if n > 1 or len(g) == 1]}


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
    out = [_topic(g) for g in groups]
    out.sort(key=lambda t: (t["score"], len(t["publishers"]), len(t["items"]), t["items"][0]["time"]),
             reverse=True)
    return out


OUTPUTS = ("all", "post", "reel", "story", "reel_story", "reel_story_tiktok_youtube", "ig_post")   # what the day's post is
VIDEO_ONLY = ("reel", "story", "reel_story", "reel_story_tiktok_youtube")                 # ... without the text post
RECENT_KEY = "stock-screener:topic-recent"   # the original headlines of recent video-only topics


def output_mode(given: Optional[str] = None) -> str:
    """--output, else TOPIC_OUTPUT, else "all"; raises ValueError when unknown."""
    out = (given or str(config.TOPIC_OUTPUT or "") or "all").strip().lower()
    if out not in OUTPUTS:
        raise ValueError("TOPIC_OUTPUT must be one of {}: {!r}".format(" / ".join(OUTPUTS), out))
    return out


def recent_titles() -> List[str]:
    """The original headlines kept in Redis (the days without a text post on
    Facebook), newest first; [] when Redis isn't set or can't be read."""
    if not redis_store.is_configured():
        return []
    try:
        got = redis_store.get_json(RECENT_KEY)
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[topic_post] reading the recent topics from Redis failed ({})".format(type(exc).__name__))
        return []
    return [str(t) for t in got] if isinstance(got, list) else []


def remember_title(title: str) -> None:
    """Keep a posted topic's original headline in Redis (the last 30, for 30 days)."""
    if not redis_store.is_configured():
        print("[topic_post] Upstash Redis not set; this topic may be posted again on the next days")
        return
    title = title.replace('"', "'")
    try:
        redis_store.set_json(RECENT_KEY, ([title] + [t for t in recent_titles() if t != title])[:30],
                             ex=30 * 86400)
    except (redis_store.RedisError, requests.RequestException) as exc:
        print("[topic_post] saving the topic in Redis failed ({})".format(type(exc).__name__))


def posted_titles() -> List[str]:
    """The original headlines of the Page's recent topic posts (Facebook) and of the
    recent topics kept in Redis, so a topic isn't posted again on the next days.
    [] when they can't be read."""
    kept = recent_titles()
    if not (config.FACEBOOK_PAGE_ID and config.FACEBOOK_PAGE_ACCESS_TOKEN):
        print("[topic_post] Facebook not set; recent topics on the Page not checked")
        return kept
    try:
        r = requests.get("{}/{}/posts".format(fb_post.GRAPH_URL, config.FACEBOOK_PAGE_ID),
                         params={"fields": "message", "limit": 25,
                                 "access_token": config.FACEBOOK_PAGE_ACCESS_TOKEN}, timeout=30)
        r.raise_for_status()
    except requests.RequestException as exc:
        print("[topic_post] reading the Page's posts failed ({}); recent topics on the Page not checked".format(
            type(exc).__name__))
        return kept
    out = list(kept)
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


# --- On demand: a story you pick (--url / --topic) -----------------------------
PICK_HOURS = 48  # headlines searched (at least): a story you heard of may be a day old
_QUERY_STOP = set("the a an and or of in on to for with from by at is are was were be its it as "
                  "new news latest breaking says said why how what today".split())
_WORD = re.compile(r"[a-z0-9][a-z0-9&.'-]*")

QUERY_PROMPT = """Translate these news search words into short English search keywords: names,
companies, tickers and subjects as English financial news headlines write them (e.g. "Fed rate
cut", "Nvidia earnings"). Return JSON: {{"query": "..."}}

WORDS: {words}
"""


def _norm(w: str) -> str:
    """A word for matching: no "'s", no plural s, no edge punctuation."""
    w = re.sub(r"['’]s$", "", w.strip(".'-"))
    return w[:-1] if len(w) > 4 and w.endswith("s") else w


def _terms(query: str) -> List[str]:
    out = []
    for w in _WORD.findall(query.lower()):
        w = _norm(w)
        if len(w) > 1 and w not in _QUERY_STOP and w not in out:
            out.append(w)
    return out


def _english(query: str) -> str:
    """The search words in English: Thai words are translated by the AI (Latin
    words in them, e.g. names, are kept as they are)."""
    if not re.search("[฀-๿]", query) or not config.GEMINI_API_KEY:
        return query
    out, model = ai._ask(config.GEMINI_API_KEY, QUERY_PROMPT.format(words=query))
    q = str(out.get("query") or "") if isinstance(out, dict) else ""
    print("[topic_post] search words in English ({}): {}".format(model, q or "none"))
    return " ".join([q] + re.findall(r"[A-Za-z0-9][A-Za-z0-9&.'-]*", query))


def _edits(a: str, b: str, most: int) -> int:
    """Levenshtein distance of a and b, or most + 1 when it is larger."""
    if abs(len(a) - len(b)) > most:
        return most + 1
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
        if min(row) > most:
            return most + 1
    return row[-1]


def _same_word(w: str, t: str) -> bool:
    """A headline word w is the search term t: the same, t's longer form ("Buffet" ->
    "Buffett"), or t with a typo or another ending ("Warrent" -> "Warren", "died" ->
    "dies"): 1 letter off from 4 letters, 2 from 8."""
    if w == t or (len(t) > 3 and w.startswith(t)):
        return True
    most = 2 if len(t) >= 8 else 1 if len(t) >= 4 else 0
    return most > 0 and len(w) >= 3 and _edits(w, t, most) <= most


def _hits(text: str, terms: List[str]) -> int:
    """How many of the search terms the text has ("SpaceX-Tesla" has both)."""
    words = [_norm(w) for x in _WORD.findall(text.lower()) for w in x.split("-") if w]
    return sum(any(_same_word(w, t) for w in words) for t in terms)


def _matches(title: str, terms: List[str], need: int) -> bool:
    return _hits(title, terms) >= need


# A headline is about the searched story alone when the search terms are at least
# this share of its words: "SpaceX and Tesla near all-stock merger deal, WSJ reports"
# (3 of 9) is; a market wrap's "After a big rebound, tech stocks face ... as Jensen
# Huang heads to Capitol Hill while SpaceX and Tesla reportedly near merger" (3 of 20) isn't.
_FOCUSED = 0.3


def _focus(title: str, terms: List[str]) -> float:
    words = [w for x in _terms(title) for w in x.split("-") if w]
    return _hits(title, terms) / max(1, len(words))


def from_topic(query: str, heads: List[Dict], hours: int = PICK_HOURS):
    """(topic, articles, source) of the searched story, or None: in the English
    feeds' headlines (_from_feeds); for Thai search words that find nothing there,
    in Thai news (from_thai)."""
    got = _from_feeds(query, heads)
    if got or not re.search("[฀-๿]", query):
        return got
    print("[topic_post] nothing in the English news; searching Thai news for: " + query)
    return from_thai(query, hours)


def _need(terms: List[str]) -> int:
    """How many of the search terms a match has: all of 1-2, else half and at least 2."""
    return len(terms) if len(terms) <= 2 else max(2, (len(terms) + 1) // 2)


def _from_feeds(query: str, heads: List[Dict]):
    """(topic, articles, source) of the best-covered story whose headlines have the
    search words (all of 1-2 words, else half and at least 2) and a text about it
    to translate, or None. The text: the sentences about the story (the start of
    a report on it, or its part of a market wrap), from the source whose headline
    is most about it alone; when that headline also covers other stories, the AI
    writes the post's headline (about the story alone) instead of translating it."""
    english = _english(query)
    terms = _terms(english)
    if not terms:
        print("[topic_post] no search words in {!r}".format(query))
        return None
    need = _need(terms)
    found = [h for h in heads if _matches(h["title"], terms, need)]
    print("[topic_post] search \"{}\": {} matching headlines".format(" ".join(terms), len(found)))
    if not found:   # what came closest, to fix the search words by
        near = sorted((h for h in heads if _hits(h["title"], terms)), key=lambda h: -_hits(h["title"], terms))
        for h in near[:3]:
            print("[topic_post]   closest ({} of {} words, need {}): {}".format(
                _hits(h["title"], terms), len(terms), need, h["title"][:100]))

    def about(s):
        return _matches(s, terms, need)

    def goes_on(s):
        return _hits(s, terms) > 0
    for t in topics(found)[:3]:
        articles = _articles(t)
        found_texts = [dict(a, rank=0, excerpt=_excerpt(_body(a), about, goes_on)) for a in articles]
        found_texts += [{"title": h["title"], "publisher": h["publisher"], "rank": 1,
                         "excerpt": _excerpt(h["desc"], about, goes_on),
                         "link": "" if h["google"] else h["link"]} for h in t["items"]]
        found_texts = [f for f in found_texts if f["excerpt"]]
        if not found_texts:
            print("[topic_post] no text about it to translate (no readable article or description): {}".format(
                t["lead"]["title"][:90]))
            continue
        for f in found_texts:
            f["plain"] = not _NOT_NEWS.search(f["title"]) and not re.search(r"\?[\"”’]?$", f["excerpt"])
            f["focus"] = _focus(f["title"], terms)
        # a plain news headline, about the story alone, an article before a description
        best = max(found_texts, key=lambda f: (f["plain"], f["focus"] >= _FOCUSED, -f["rank"], f["focus"]))
        source = {"title": best["title"], "publisher": best["publisher"], "excerpt": best["excerpt"],
                  "link": best["link"], "plain": best["plain"], "rank": best["rank"],
                  "focus": english, "own_headline": best["focus"] < _FOCUSED}
        if source["own_headline"]:
            print("[topic_post] the source covers more stories; translating only its part about "
                  "\"{}\", with a headline about it alone".format(english))
        return t, articles, source
    return None


def _page_title(title: str, site: str) -> str:
    """The page's headline without its site name ("... | Reuters", "... - CNBC")."""
    title = re.sub(r"\s+\|\s+[^|]{2,40}$", "", title).strip()
    if site and title.lower().endswith(site.lower()):
        title = re.sub(r"[\s\-–—|:]+$", "", title[:-len(site)]).strip() or title
    return title


def from_url(url: str):
    """(topic, articles, source) of the page at url, or None when it can't be read. The
    page is the only source: its whole text is translated (a Thai one written again in
    the AI's words), with no feeds' headlines, no other article and no search."""
    got = ai.fetch_article(url, whole=True)
    print("[topic_post] article {}: {}".format(url, got["status"]))
    if got["status"] != "ok":
        return None
    # the site's name without its tagline ("มิติหุ้น | ชี้ชัดทุกการลงทุน")
    site = re.split(r"\s+[|–—]\s+", got.get("site") or "")[0].strip()
    title = _page_title(got.get("title") or "", site)
    if not title:
        print("[topic_post] the page has no headline")
        return None
    publisher = site or re.sub(r"^www\.", "", urlparse(url).netloc)
    lead = {"title": title, "publisher": publisher, "link": url, "time": datetime.now(timezone.utc),
            "kws": _keywords(title), "desc": "", "google": False}
    text = _TICKER.sub("", _body({"text": got["text"], "title": title})).strip()
    source = {"title": title, "publisher": publisher, "excerpt": text, "link": url, "rank": 0, "plain": True, "page_only": True}
    print("[topic_post] translating the whole page, the only source ({} characters)".format(len(text)))
    return _topic([lead], lead), [], source


# --- On demand: Thai news (Thai search words that the English feeds don't have) ----
# Thai sites' WordPress search feeds ({q}: the search words, searched in the whole
# story): links to readable articles and their openings; robots.txt checked first
THAI_SEARCH_FEEDS = [
    ("Kaohoon", "https://www.kaohoon.com/?s={q}&feed=rss2"),
    ("InfoQuest", "https://www.infoquest.co.th/?s={q}&feed=rss2"),
    ("HoonSmart", "https://hoonsmart.com/?s={q}&feed=rss2"),
    ("Mitihoon", "https://www.mitihoon.com/?s={q}&feed=rss2"),
]
# the latest Thai business news (a story counts when its headline and opening have the words)
THAI_FEEDS = [
    ("Thairath Money", "https://www.thairath.co.th/rss/money"),
    ("Prachachat", "https://www.prachachat.net/feed"),
]
# Thai stories searched (at least): the sites' search finds older ones too, and a Thai
# policy story (a tax scheme...) runs for days
THAI_HOURS = 7 * 24
_THAI_ARTICLES = 4   # read to pick the opening from (the AI is given _MAX_ARTICLES)
# a WordPress feed's end of an opening: "[…] The post ... appeared first on ..."
_WP_TAIL = re.compile(r"\s*(?:\[(?:…|\.\.\.)\]|\bThe post\b).*$", re.S)


def _thai_terms(query: str) -> List[str]:
    """A Thai search's words: its parts between spaces (Thai has no spaces between
    words, so a part may be a phrase), lower case."""
    return [w for w in dict.fromkeys(query.lower().split()) if len(w) > 1]


def _thai_key(terms: List[str]) -> List[str]:
    """The words a Thai search's story must have: its English ones (a name, ticker or
    acronym: "TISA", "PTT") when it has any, else all its words. "เงื่อนไข TISA": a
    story about TISA, the Thai words only rank the stories (Thai news words vary)."""
    return [t for t in terms if re.match("[a-z0-9]", t)] or terms


def _thai_hits(text: str, terms: List[str]) -> int:
    """How many of the terms the text has: a Thai one anywhere, an English one as a word."""
    t = text.lower()
    return sum(bool(re.search(r"(?<![a-z0-9]){}(?![a-z0-9])".format(re.escape(w)), t))
               if re.match("[a-z0-9]", w) else w in t for w in terms)


def _feed_desc(entry) -> str:
    """A feed story's opening as plain text; a Thai one without its last (likely cut) phrase."""
    d = html.unescape(news._strip_html(entry.get("summary") or entry.get("description") or ""))
    d = re.sub(r"\s+", " ", _WP_TAIL.sub("", d)).strip()
    return d.rsplit(" ", 1)[0] if ai.is_thai(d) and " " in d else d


def thai_headlines(query: str, hours: int, search: str = "") -> List[Dict]:
    """Thai news of the last `hours` hours for the search words, newest first, no
    repeats, in headlines()' form ("searched": found by a site's search of the whole
    story): the Thai sites' search results for `search` (default: the words), their
    latest stories and Google News in Thai for the words (its links are redirects:
    headlines only, as context). No keywords: Thai headlines aren't grouped into
    topics (no spaces between words)."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    google = "https://news.google.com/rss/search?" + urlencode(
        {"q": "{} when:{}d".format(query, max(1, -(-hours // 24))), "hl": "th", "gl": "TH", "ceid": "TH:th"})
    sources = ([(n, u.format(q=quote_plus(search or query)), True) for n, u in THAI_SEARCH_FEEDS]
               + [(n, u, False) for n, u in THAI_FEEDS] + [("Google News", google, True)])
    out, seen, older = [], set(), 0
    for name, url, searched in sources:
        is_google = name.startswith("Google")
        if searched and not is_google and not ai._robots_allows(url):
            print("[topic_post] {}: robots.txt disallows its search; skipped".format(name))
            continue
        # a search may rightly find nothing: read once
        feed = news._parse_feed(url, retries=1 if searched else 3)
        for e in feed.entries:
            dt = news._entry_time(e)
            raw = html.unescape(news._strip_html(e.get("title", ""))).strip()
            if not raw or not dt:
                continue
            if dt < since:
                older += searched
                continue
            title, publisher = raw, name
            if is_google:
                m = news._PUBLISHER_SUFFIX_RE.search(raw)
                title = news._PUBLISHER_SUFFIX_RE.sub("", raw).strip()
                publisher = (e.get("source") or {}).get("title") or (m.group(0).strip(" -") if m else name)
            if title.lower() in seen:
                continue
            seen.add(title.lower())
            out.append({"title": title, "publisher": publisher, "link": e.get("link", ""), "time": dt,
                        "kws": set(), "desc": "" if is_google else _feed_desc(e)[:800],
                        "google": is_google, "searched": searched})
    if older:
        print("[topic_post] {} older search results (over {}h) left out".format(older, hours))
    out.sort(key=lambda h: h["time"], reverse=True)
    return out


def from_thai(query: str, hours: int):
    """(topic, articles, source) of the searched story in Thai news, or None. The
    story must have the search's key words (_thai_key: its English words, else all
    of 1-2 words / half). Its headlines (thai_headlines: the sites' search results
    for the key words, the latest stories whose headline and opening have them, and
    Google News in Thai) make one topic; the post is written from the opening of a
    readable article or feed story about them: a plain news headline, with the most
    of all the words, first. The AI writes it again in its own words (_rewrite); a
    headline without the key words (the story only mentions them) isn't used: the
    AI writes one about them."""
    terms = _thai_terms(query)
    if not terms:
        print("[topic_post] no search words in {!r}".format(query))
        return None
    key = _thai_key(terms)
    need = _need(key)
    hours = max(hours, THAI_HOURS)
    heads = [h for h in thai_headlines(query, hours, search=" ".join(key) if key != terms else "")
             if h["searched"] or _thai_hits(h["title"] + " " + h["desc"], key) >= need]
    print("[topic_post] Thai news \"{}\" (must have: {}; last {} days): {} headlines".format(
        " ".join(terms), " ".join(key), hours // 24, len(heads)))
    if not heads:
        return None
    # the headlines with the key words and the most of all the words first, then the
    # newest (their articles are read first)
    heads.sort(key=lambda h: (_thai_hits(h["title"], key) >= need, _thai_hits(h["title"], terms),
                              not h["google"], h["time"]), reverse=True)
    topic = _topic(list(heads), heads[0])
    articles = _articles({"lead": heads[0], "items": heads}, most=_THAI_ARTICLES)
    of = {h["link"]: h for h in heads}
    texts = [{"title": a["title"], "publisher": a["publisher"], "link": a["link"], "rank": 0,
              "time": of.get(a["link"], heads[0])["time"], "searched": of.get(a["link"], {}).get("searched"),
              "excerpt": _excerpt(_body(a))} for a in articles]
    texts += [{"title": h["title"], "publisher": h["publisher"], "link": h["link"], "rank": 1,
               "time": h["time"], "searched": h["searched"], "excerpt": _excerpt(h["desc"])}
              for h in heads if not h["google"]]
    for t in texts:
        t["all"] = _thai_hits(t["title"] + " " + t["excerpt"], key) >= need
        t["words"] = _thai_hits(t["title"] + " " + t["excerpt"], terms)
    # an opening about it: it has a key word, and with its headline all of them (or
    # a site's search found them all in the story)
    texts = [t for t in texts if t["excerpt"] and _thai_hits(t["excerpt"], key) and (t["all"] or t["searched"])]
    if not texts:
        print("[topic_post] no Thai text about it (an article or opening with the words); closest headlines:")
        for h in heads[:3]:
            print("[topic_post]   {} ({})".format(h["title"][:100], h["publisher"]))
        return None
    for t in texts:
        t["plain"] = not _NOT_NEWS.search(t["title"]) and not re.search(r"\?[\"”’]?$", t["excerpt"])
    best = max(texts, key=lambda t: (t["plain"], t["all"], t["words"], -t["rank"], t["time"]))
    source = {k: best[k] for k in ("title", "publisher", "excerpt", "link", "rank", "plain")}
    source.update(focus=query, own_headline=not _thai_hits(best["title"], key))
    if source["own_headline"]:
        print("[topic_post] its headline is about another story; the AI writes one about \"{}\"".format(query))
    # the source's article first, as many as the AI is given
    articles = sorted(articles, key=lambda a: a["link"] != best["link"])[:_MAX_ARTICLES]
    return topic, articles, source


# --- The post ------------------------------------------------------------------
def _articles(topic: Dict, have: Optional[List[Dict]] = None, most: int = _MAX_ARTICLES) -> List[Dict]:
    """Up to `most` readable articles of the topic (the lead first), after the ones
    already read (`have`)."""
    order = [topic["lead"]] + [h for h in topic["items"] if h is not topic["lead"]]
    out, tried = list(have or []), 0
    for h in order:
        if len(out) >= most or tried >= most + 3:
            break
        if h["google"] or not h["link"] or any(a["link"] == h["link"] for a in out):
            continue  # Google News links are redirects, not articles
        tried += 1
        got = ai.fetch_article(h["link"])
        print("[topic_post] article {}: {}".format(h["publisher"], got["status"]))
        if got["status"] == "ok":
            out.append({"publisher": h["publisher"], "title": h["title"], "text": got["text"],
                        "link": h["link"]})
    return out


_DATELINE = re.compile(r"^[A-Z][A-Z .'/]{1,30}(?:,[^()\-\u2013\u2014]{1,20})?\s*(?:\([^)]{2,30}\))?\s*[-\u2013\u2014]+\s+")
_SENTENCE_END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"\u201d\u2019]))\s+(?=[\"\u201c\u2018']?[A-Z0-9])")
_ABBREV = re.compile(r"(?:\b(?:[A-Z]\.){1,3}|\b[ap]\.m\.|\b(?:Mr|Mrs|Ms|Dr|Inc|Corp|Co|Ltd|Jr|Sr|St|vs|No|Gov|Sen|Rep|Gen|"
                     r"Jan|Feb|Mar|Apr|Aug|Sept?|Oct|Nov|Dec)\.)$")
_MIN_EXCERPT, _MAX_EXCERPT = 50, 80  # words of the translated opening (at least 12)
# A newsletter's or show's opening line, not news: "Hello, this is Leonie Kidd with
# today's edition of Morning Squawk.", "Good morning.", "Welcome to ...", "You're reading
# ...", "Sign up here ...". Left out at the start of an excerpt.
_OPENER = re.compile(
    r"^(?i:(?:hello|hi|hey)[,!.]|good (?:morning|afternoon|evening|day)\b|welcome (?:to|back)\b|"
    r"greetings\b|(?:you're|you are) (?:reading|watching|listening)\b)|"
    # "this is Leonie Kidd with": a name (capitalised words), then with / from / for / and
    r"\b(?i:this is|i'm|i am) [A-Z][a-z'-]+(?: [A-Z][a-z'-]+){1,3},? (?i:with|from|for|and)\b|"
    r"(?i:\b(?:today's|this week's|this morning's|tonight's) (?:edition|issue|newsletter|briefing|episode)\b|"
    r"\b(?:newsletter|sign up|subscribe)\b)")


# a price-ticker widget scraped with the text: "(BTCBTC-6.73%)", "(AAPL+1.2%)"
_TICKER = re.compile(r"\s*\(\s*[A-Z]{2,12}\s*[+\-\u2212\u25b2\u25bc]?\s*\d[\d.,]*%\s*\)")


def _sentences(text: str) -> List[str]:
    """An English text's sentences."""
    parts = []
    for p in _SENTENCE_END.split(text):
        if parts and _ABBREV.search(parts[-1]):  # "U.S." / "Nov." doesn't end a sentence
            parts[-1] += " " + p
        else:
            parts.append(p)
    return parts


def _excerpt(text: str, starts=None, goes_on=None) -> str:
    """The text's first 2-3 whole sentences (about 50-80 words), without a dateline
    ("NEW YORK, Nov 28 (Reuters) -") or a newsletter's greeting ("Hello, this is ...
    with today's edition of ..."); "" when it has no usable sentence. With
    `starts`: from the first sentence it accepts ("" when none), then only the
    next sentences `goes_on` accepts (one story's part of a market wrap). A Thai
    text: its opening by length (_thai_excerpt)."""
    if ai.is_thai(text):
        return _thai_excerpt(text)
    text = _DATELINE.sub("", _TICKER.sub("", re.sub(r"\s+", " ", text or "")).strip())
    parts = _sentences(text)
    while parts and _OPENER.search(parts[0]):
        parts.pop(0)   # the greeting, not the news
    if starts:
        first = next((i for i, p in enumerate(parts) if starts(p)), None)
        if first is None:
            return ""
        parts = parts[first:]
    out, words = [], 0
    for p in parts:
        if not re.search(r"[.!?][\"\u201d\u2019]?$", p) or re.search(r"\b[ap]\.m\.$", p):
            break  # a cut sentence (feed descriptions are cut; "As of 9:52 p.m." goes on)
        if out and goes_on and not goes_on(p):
            break  # the next story
        n = len(p.split())
        if out and (words + n > _MAX_EXCERPT or words >= _MIN_EXCERPT or len(out) == 3):
            break
        out.append(p)
        words += n
    return " ".join(out) if words >= 12 else ""


# Thai news: the site's name in front ("มิติหุ้น – ", "HoonSmart.com>>", "InfoQuest -")
_THAI_LEAD = re.compile(r"^[^\s>–—-]{2,25}(?:\s*(?:>{1,2}|[–—])\s*|\s+-\s+)")
# a Thai opening's characters: about the 50-80 words of an English one
_THAI_MIN, _THAI_MAX, _THAI_SHORTEST, _THAI_LEAD_MIN = 250, 450, 100, 150
_THAI_CHAR = re.compile("[ก-๛]")
# words that start a Thai sentence: "ทั้งนี้", "โดย", "นอกจากนี้"..., and a person
# named as the next sentence's speaker ("นายวินิจ ... เปิดเผยว่า"; not "นายกฯ", the PM).
# Not "ส่วน" / "ด้าน" / "แต่": also "part" ("2 ส่วน"), "side", "but" inside a sentence.
_THAI_STARTS = re.compile("(?:ทั้งนี้|โดย|นอกจากนี้|อย่างไรก็ตาม|ขณะเดียวกัน|อีกทั้ง|ล่าสุด|"
                          "นาย(?!ก)|นาง|ดร\\.|รศ\\.|ผศ\\.|ศ\\.)")


def _thai_excerpt(text: str) -> str:
    """A Thai text's opening, up to about 450 characters, cut at a space. Thai has no
    full stops and puts spaces between phrases and sentences (also around numbers and
    English words), so the cut is before the last word past 150 characters that starts
    a sentence (_THAI_STARTS), else at the last space between two Thai words past 250
    characters, else the last space; "" when the text is under 100 characters."""
    text = _THAI_LEAD.sub("", re.sub(r"\s+", " ", text or "").strip())
    if len(text) <= _THAI_MAX:
        return text if len(text) >= _THAI_SHORTEST else ""
    head = text[:_THAI_MAX + 1]
    cuts = [i for i, c in enumerate(head) if c == " " and i >= _THAI_SHORTEST]
    if not cuts:
        return ""
    starts = [i for i in cuts if i >= _THAI_LEAD_MIN and not head[i - 1].isdigit()
              and _THAI_STARTS.match(text, i + 1)]
    thai = [i for i in cuts if i >= _THAI_MIN and _THAI_CHAR.match(head[i - 1]) and _THAI_CHAR.match(head[i + 1])]
    return head[:(starts or thai or cuts)[-1]].rstrip()


# Headlines that aren't a plain news report (stock lists, tips, questions, first
# person, opinion): translated word for word they read like advice or clickbait.
_NOT_NEWS = re.compile(
    r"^\d+\s|\b\d+\s+(?:\w+\s+)?(?:stocks?|shares|reasons|things|ways|picks)\b|\?|\b(?:I|I'm|I've|my|me)\b|"
    r"\bpoised to\b|\bshould you\b|\bwhat to do\b|\bto buy\b|\bbuy now\b|\bdon't miss\b|\bmillionaire\b|"
    r"\bopinion\b|\bcolumn\b|\byou\b|\byour\b", re.I)


def _body(article: Dict) -> str:
    """The article's text without its headline in front (some pages' text starts with it)."""
    text, title = article["text"].lstrip(), article["title"].strip()
    return text[len(title):].lstrip() if title and text.lower().startswith(title.lower()) else text


_TRACKING = re.compile(r"^(?:utm_\w+|\.?tsrc|ncid|guccounter|cmpid|mod|taid|yptr|soc_src|soc_trk)$", re.I)


def _clean_link(url: str) -> str:
    """The link without tracking parameters (utm_..., .tsrc=rss...)."""
    p = urlparse(url)
    if not p.query:
        return url
    keep = [q for q in p.query.split("&") if q and not _TRACKING.match(q.split("=", 1)[0])]
    return p._replace(query="&".join(keep)).geturl()


def _source(topic: Dict, articles: List[Dict]) -> Optional[Dict]:
    """What the post translates: the headline and opening of a readable article,
    or else of a feed description; a plain news headline first (then an article
    before a description). None when the topic has neither."""
    found = [{"title": a["title"], "publisher": a["publisher"], "excerpt": _excerpt(_body(a)), "rank": 0,
              "link": a["link"]} for a in articles]
    found += [{"title": h["title"], "publisher": h["publisher"], "excerpt": _excerpt(h["desc"]), "rank": 1,
               "link": "" if h["google"] else h["link"]}
              for h in [topic["lead"]] + [h for h in topic["items"] if h is not topic["lead"]]]
    found = [f for f in found if f["excerpt"]]
    if not found:
        return None
    for f in found:  # a plain news headline, and an opening that isn't a question
        f["plain"] = not _NOT_NEWS.search(f["title"]) and not re.search(r"\?[\"”’]?$", f["excerpt"])
    return min(found, key=lambda f: (not f["plain"], f["rank"]))


def _context(topic: Dict, articles: List[Dict], source: Dict) -> str:
    if source.get("page_only"):   # --url: the page itself, nothing else
        return "\n".join(["TO TRANSLATE (from {}):".format(source["publisher"]),
                          "HEADLINE: " + source["title"], "TEXT: " + source["excerpt"]])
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
    return not _bad_numbers(text, allowed)


def _bad_numbers(text: str, allowed: Set[str]) -> List[str]:
    """The numbers of 2+ digits (or with a decimal point) that are not in the source text."""
    return sorted(n for n in _numbers(text) if len(n) > 1 and n not in allowed)


# a clock time: "9:19 p.m.", "21:30", "9.19 pm" (a dot only with am/pm, else it is a decimal)
_CLOCK = re.compile(r"\b(\d{1,2})(?::(\d{2})(?:\s*([ap])\.?\s?m\b\.?)?|\.(\d{2})\s*([ap])\.?\s?m\b\.?)", re.I)


def _clock_forms(text: str) -> Set[str]:
    """The ways a translation may write the clock times of a text: Thai news writes
    "9:19 p.m." as "21.19 น." or "9.19 น.", and US Eastern time + 12h is Thai time,
    so both the 12- and the 24-hour hour, with ":" or "."."""
    out = set()
    for m in _CLOCK.finditer(text):
        h, mm = int(m.group(1)), m.group(2) or m.group(4)
        if h > 23:
            continue
        for hh in {h, h % 12, h % 12 + 12}:
            out |= {str(hh), "{:02d}".format(hh), mm, "{}.{}".format(hh, mm), "{:02d}.{}".format(hh, mm)}
    return out


HEADLINE_PROMPT = """Translate this news headline into {lang}: its full meaning, nothing added
or left out, in natural news style. Keep company names, people's names, tickers and numbers
exactly as written. Return JSON: {{"headline": "..."}}

HEADLINE: {title}
"""
HEADLINE_REWRITE_PROMPT = """Write this Thai news headline again in your own words, in {lang}: its
full meaning, nothing added or left out, in natural news style, not copied. Keep company names,
people's names, tickers and numbers exactly as written. Return JSON: {{"headline": "..."}}

HEADLINE: {title}
"""
_MAX_COPY = 0.9   # a rewritten Thai opening this much the same as the source is a copy


def _translate_headline(key: str, model: str, title: str, rewrite: bool = False) -> str:
    """The source headline translated (`rewrite`: a Thai one written again) by one
    small request, or ""."""
    try:
        out = ai._generate(key, model, (HEADLINE_REWRITE_PROMPT if rewrite else HEADLINE_PROMPT).format(
            lang=config.AI_SOCIAL_LANG, title=title))
        return str(out.get("headline") or "") if isinstance(out, dict) else ""
    except Exception as exc:  # noqa: BLE001
        print("[topic_post] headline translation failed: {}".format(" ".join(str(exc).split())[:160]))
        return ""


def _checked(v, name: str, allowed: Set[str]) -> str:
    """An AI text, cleaned, or "" when it is garbled, not in the post's language or
    has a number that isn't in the news."""
    s = ai._social_line(v)
    bad = _bad_numbers(s, allowed) if s else []
    if bad:
        print("[topic_post] {} dropped ({} not in the news): {}".format(name, ", ".join(bad), s[:80]))
        return ""
    return s if s and ai._lang_ok(s) else ""


# a Thai short Buddhist-era year: "1 ม.ค. 70", "ปี'70", "ปี 69" (2570, 2569 written in full)
_TH_YEAR = re.compile(r"(?:(?:ม\.ค|ก\.พ|มี\.ค|เม\.ย|พ\.ค|มิ\.ย|ก\.ค|ส\.ค|ก\.ย|ต\.ค|พ\.ย|ธ\.ค)\.|ปี)\s?['’]?(\d{2})(?!\d)")


def _news_numbers(topic: Dict, articles: List[Dict], source: Dict):
    """(the numbers the post may use, the numbers the translation must keep)."""
    news = " ".join([h["title"] + " " + h["desc"] for h in topic["items"][:_MAX_HEADLINES]]
                    + [a["title"] + " " + a["text"] for a in articles]
                    + [source["title"], source["excerpt"]])
    # clock times may be written another way (_clock_forms), so they aren't a must;
    # a Thai short year may be written in full, a Thai amount in figures
    return (_numbers(news) | _clock_forms(news) | {"25" + y for y in _TH_YEAR.findall(news)}
            | _thai_amounts(news) | _english_amounts(news),
            {n for n in _numbers(_CLOCK.sub(" ", source.get("must_from") or source["excerpt"])) if len(n) > 1})


# a Thai amount: "8 แสน" (800,000), "1.5 หมื่น" (15,000), "6 แสนล้าน", "1.41 ล้าน"
_TH_AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s?(พัน|หมื่น|แสน)?(ล้าน)?")
_TH_UNIT = {"พัน": 1000, "หมื่น": 10000, "แสน": 100000}


def _thai_amounts(text: str) -> Set[str]:
    """The Thai amounts of a text in figures, without commas: "8 แสน" -> "800000"."""
    out = set()
    for n, unit, million in _TH_AMOUNT.findall(text):
        if unit or million:
            v = round(float(n.replace(",", "")) * _TH_UNIT.get(unit, 1) * (1000000 if million else 1), 2)
            out.add(str(int(v)) if v == int(v) else str(v))
    return out


# an English amount: "$100B", "$10 billion", "1.2 trillion", "350 million", "5k"
_EN_AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s?(trillion|tn|billion|bn|b|million|mn|m|thousand|k)\b", re.I)
_EN_UNIT = {"trillion": 10 ** 12, "tn": 10 ** 12, "billion": 10 ** 9, "bn": 10 ** 9, "b": 10 ** 9,
            "million": 10 ** 6, "mn": 10 ** 6, "m": 10 ** 6, "thousand": 1000, "k": 1000}


def _figure(v: float) -> str:
    v = round(v, 2)
    return str(int(v)) if v == int(v) else str(v)


def _english_amounts(text: str) -> Set[str]:
    """The English amounts of a text as Thai writes them, without commas: in full and
    in millions (ล้าน), "$100B" -> "100000000000", "100000"; "$10 billion" -> "10000"."""
    out = set()
    for n, unit in _EN_AMOUNT.findall(text):
        v = float(n.replace(",", "")) * _EN_UNIT[unit.lower()]
        out.add(_figure(v))
        if v >= 10 ** 6:
            out.add(_figure(v / 10 ** 6))
            if v >= 10 ** 12:  # "1.2 ล้านล้าน"
                out.add(_figure(v / 10 ** 12))
    return out


def _left_out(must: Set[str], text: str) -> List[str]:
    """The numbers of `must` the text doesn't have (a Thai short year "70" is there as 2570;
    "10" of "$10 billion" is there as 10,000 ล้าน or 1 หมื่นล้าน)."""
    have = _numbers(text) | _thai_amounts(text)

    def there(n: str) -> bool:
        if n in have or (len(n) == 2 and "25" + n in have):
            return True
        v = float(n)
        return any(_figure(v * k) in have for k in (1000, 10 ** 6, 10 ** 9, 10 ** 12))
    return sorted(n for n in must if not there(n))


def _rewrite(source: Dict) -> bool:
    """The source is Thai and so is the post: written again in the AI's words, not translated."""
    return ai.is_thai(source["excerpt"]) and "thai" in str(config.AI_SOCIAL_LANG).lower()


def _rules(source: Dict) -> Dict[str, str]:
    """The prompt's rules for this source: headline_rule, what_rule, year_rule."""
    if _rewrite(source):
        head, what, years = _HEADLINE_REWRITE, _WHAT_REWRITE, _YEARS_REWRITE
    else:
        head, what, years = _HEADLINE_TRANSLATE, _WHAT_TRANSLATE, _YEARS_TRANSLATE
    return {"headline_rule": _HEADLINE_OWN if source.get("own_headline") else head,
            "what_rule": what, "year_rule": years}


def _what_ok(what: str, must: Set[str], source: Dict, headline: str = "") -> str:
    """The translated (or, from Thai, rewritten) opening, or "" when it leaves out
    one of the opening's numbers (one in the post's headline counts: a Thai opening
    often starts with a line repeating the headline) or (from Thai) mostly copies
    the source."""
    left = _left_out(must, what + " " + headline) if what else []
    if left:
        print("[topic_post] translation leaves out {}: {}".format(", ".join(left), what[:80]))
        return ""
    if what and _rewrite(source):
        same = difflib.SequenceMatcher(None, what, source["excerpt"], autojunk=False).ratio()
        if same >= _MAX_COPY:
            print("[topic_post] the Thai text is copied, not rewritten ({:.0%} the same): {}".format(
                same, what[:80]))
            return ""
    return what


def _ask_ai(topic: Dict, articles: List[Dict], source: Dict, picked: bool = False,
            kind: str = "news") -> Optional[Dict]:
    """The AI's pieces, checked, or None. `picked`: a story picked on demand; `kind`:
    "person" for a story about a person (KINDS)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[topic_post] GEMINI_API_KEY not set")
        return None
    context = _context(topic, articles, source)
    # the news text only (not the headlines' times); the translation keeps every
    # number of the opening (nothing left out)
    allowed, must = _news_numbers(topic, articles, source)
    about = (_ABOUT_PICKED if picked else _ABOUT_TOP).format(hours=config.TOPIC_LOOKBACK_HOURS)
    focus = source.get("focus") or ""
    own_headline = bool(source.get("own_headline"))
    prompt = TOPIC_PROMPT.format(about=about, lang=config.AI_SOCIAL_LANG, topic=context, **_rules(source),
                                 focus=_FOCUS.format(query=focus) if focus else "",
                                 views=_VIEWS_PROMPT[kind],
                                 view_rule=_VIEW_RULE[kind].format(lang=config.AI_SOCIAL_LANG))
    views = VIEWS[kind]
    short = None  # an answer with few key points, used when the second one has none either
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = ai._social_in_lang(key, model, out.get("social", out)) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[topic_post] AI attempt {}: no answer".format(attempt))
            continue

        def line(v, name):
            return _checked(v, name, allowed)

        def lines(name, most):
            vals = raw.get(name)
            vals = vals if isinstance(vals, list) else [vals]
            return [s for s in (line(v, name) for v in vals) if s][:most]

        headline = line(raw.get("headline"), "headline")
        got = {"headline": headline, "what": _what_ok(" ".join(lines("what", 6)), must, source, headline)}
        if not got["headline"] and not own_headline:
            # lighter models often leave the headline in English or drop it:
            # one small request translates just the headline
            print("[topic_post] headline unusable ({!r}); asking {} to translate it alone".format(
                str(raw.get("headline") or "")[:80], model))
            got["headline"] = line(_translate_headline(key, model, source["title"], _rewrite(source)),
                                   "headline")
        missing = [k for k, v in got.items() if not v]
        got.update({k: line(raw.get(k), k) for k in ("background",) + views + ("watch",)})
        got["points"] = lines("points", 6)
        if not (got[views[0]] or got[views[1]]):
            missing.append(" / ".join(views[:2]))
        if missing:
            print("[topic_post] AI attempt {}: no usable {}".format(attempt, ", ".join(missing)))
            continue
        got.update(question=ai._social_line(raw.get("question")),
                   hashtags=raw.get("hashtags") or [], hashtags_en=raw.get("hashtags_en") or [],
                   model=model, kind=kind)
        if len(got["points"]) < 3 and attempt == 1:
            # the details are what this post is for: ask once more
            print("[topic_post] AI attempt 1: only {} usable key points; asking again".format(
                len(got["points"])))
            short = got
            continue
        return got
    if short:
        print("[topic_post] posting with {} key points".format(len(short["points"])))
    return short


_PARA_MAX = 350   # characters of a paragraph of a whole-article alert (a fallback cut)
# a whole article (an alert with a link): a list of short paragraphs, easy to read on Facebook
_WHAT_PARAGRAPHS = '''["a list of short paragraphs (2-3 sentences each, one idea each; a subheading
           of the text is its own short item) that together are: {}"]'''


_ABOUT_ALERT = ("You write a breaking-news flash for Thai investors: a financial news story the\n"
                "Page's editor picked to post right now.")
_ABOUT_PAGE = ("You translate a news article for Thai investors: a page the Page's editor picked to\n"
               "post. The post is the translation of that page only.")
ALERT_PROMPT = """{about} Everything you know about it is below.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "headline": {headline_rule},
  "what": {what_rule},
  "hashtags": ["#1 or #2 hashtags in {lang}, no spaces, for this story"],
  "hashtags_en": ["#1 or #2 English hashtags for this story, no spaces, e.g. #Fed #Nvidia"]
}}}}
Facts only: no analysis, opinion, background, forecast or "what it means". For a death, illness
or other misfortune, say it plainly and with respect.
Numbers: only numbers written in the text below, written the same way ({year_rule}).
Write fully in {lang}; English only for names, tickers and well-known terms such as AI, Fed or
CPI. No emoji in the texts (they are added); no engagement bait; no "buy" / "sell", price targets
or nudges to trade.
{focus}
{topic}
"""


def _ask_alert(topic: Dict, articles: List[Dict], source: Dict) -> Optional[Dict]:
    """The translated headline and text of a --topic breaking alert, checked, or None
    (a --url page: _ask_page)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[topic_post] GEMINI_API_KEY not set")
        return None
    allowed, must = _news_numbers(topic, articles, source)
    focus = source.get("focus") or ""
    own_headline = bool(source.get("own_headline"))
    full = bool(source.get("must_from"))   # the whole article (_full_source): in paragraphs
    rules = _rules(source)
    if full:
        rules["what_rule"] = _WHAT_PARAGRAPHS.format(rules["what_rule"].strip().strip('"'))
    prompt = ALERT_PROMPT.format(about=_ABOUT_ALERT, lang=config.AI_SOCIAL_LANG,
                                 topic=_context(topic, articles, source), **rules, focus=_FOCUS.format(query=focus) if focus else "")
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = ai._social_in_lang(key, model, out.get("social", out)) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[topic_post] AI attempt {}: no answer".format(attempt))
            continue
        vals = raw.get("what")
        headline = _checked(raw.get("headline"), "headline", allowed)
        paras = [s for s in (_checked(v, "what", allowed)
                             for v in (vals if isinstance(vals, list) else [vals])) if s]
        if full and len(paras) == 1 and ai._tlen(paras[0]) > _PARA_MAX * 3 // 2:
            paras = _split(paras[0], _PARA_MAX)   # one block anyway: cut at spaces
        what = _what_ok(("\n\n" if full else " ").join(paras), must, source, headline)
        if not headline and not own_headline:
            print("[topic_post] headline unusable ({!r}); asking {} to translate it alone".format(
                str(raw.get("headline") or "")[:80], model))
            headline = _checked(_translate_headline(key, model, source["title"], _rewrite(source)),
                                "headline", allowed)
        if not (headline and what):
            print("[topic_post] AI attempt {}: no usable {}".format(
                attempt, ", ".join(k for k, v in (("headline", headline), ("what", what)) if not v)))
            continue
        return {"headline": headline, "what": what, "hashtags": raw.get("hashtags") or [],
                "hashtags_en": raw.get("hashtags_en") or [], "model": model, "kind": "alert"}
    return None


PART_PROMPT = """{about} It is long, so it is translated in {n} parts, one at a time; this is part {i}.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{"what": {what_rule}}}}}
The post's headline and the paragraph before this part are already translated (below), only so
that names, terms and tone stay the same: never repeat or translate them. Start right with this
part's first sentence and stop after its last one: no introduction, summary or closing line.
Facts only: no analysis, opinion or anything that isn't in the text.
Numbers: only numbers written in the text below, written the same way ({year_rule}).
Write fully in {lang}; English only for names, tickers and well-known terms such as AI, Fed or
CPI. No emoji.

ALREADY TRANSLATED, HEADLINE: {headline}
ALREADY TRANSLATED, THE PARAGRAPH BEFORE: {before}

TO TRANSLATE (from {publisher}, part {i} of {n}):
TEXT: {text}
"""
# A page (--url) longer than _SPLIT_OVER characters (about 800 English words) is translated in
# parts of about _PART_CHARS (600 words): shorter requests, and only a part that fails is asked
# again. Thai text is about as long in characters. Each part is one request of the day's quota.
_SPLIT_OVER, _PART_CHARS = 4800, 3600
_PART_TRIES = 3       # requests for a part: the first and two more that say what was wrong
# a Thai vowel or tone mark with no letter under it ("ผู้เพาะ ูก"): a slip of a lighter model
_BROKEN_THAI = re.compile("(?:^|[^\u0e01-\u0e4e])[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]")
_MIN_LENGTH = 0.4     # a translation shorter than this share of its text left something out


def _page_parts(text: str) -> List[str]:
    """A page's text (a paragraph a line) in parts to translate: whole when it is short, else
    cut between paragraphs, and inside a very long one between sentences (Thai has no full
    stops: at a space between two Thai words, so a number keeps its unit)."""
    if len(text) <= _SPLIT_OVER:
        return [text]
    most = len(text) / -(-len(text) // _PART_CHARS) * 1.1   # parts of about the same length
    bits = []   # (what joins it to the one before, text)
    for para in text.split("\n"):
        if len(para) <= most:
            bits.append(("\n", para))
            continue
        inside = (re.split(r"(?<=[ก-๛]) (?=[ก-๛])", para) if ai.is_thai(para) else _sentences(para))
        bits += [("\n" if i == 0 else " ", s) for i, s in enumerate(inside)]
    parts = []
    for join, bit in bits:
        if parts and len(parts[-1]) + len(bit) < most:
            parts[-1] += join + bit
        else:
            parts.append(bit)
    if len(parts) > 1 and len(parts[-1]) < _PART_CHARS // 4:   # a few last lines: no request of their own
        last = parts.pop()
        parts[-1] += "\n" + last
    return parts


def _part_paragraphs(raw, text: str, source: Dict, first: bool):
    """(the translated paragraphs of a part, what is wrong with them). Nothing is dropped
    quietly: any problem refuses the answer, so a part is whole or asked again."""
    # every number of the part must be there: one swapped for another of the text ("45%"
    # written as an "80%" from the next line) shows only as the missing one
    allowed, must = _news_numbers({"items": []}, [], {"title": source["title"], "excerpt": text})
    vals = raw.get("what")
    vals = [v for v in (vals if isinstance(vals, list) else [vals]) if str(v or "").strip()]
    paras, wrong = [], []
    for v in vals:
        s = ai._social_line(v)
        bad = _bad_numbers(s, allowed)
        if not s:
            wrong.append("garbled text (stray letters): " + str(v)[:60])
        elif _BROKEN_THAI.search(s):
            wrong.append("a broken Thai word: " + s[max(0, _BROKEN_THAI.search(s).start() - 20):][:50])
        elif bad:
            wrong.append("numbers that are not written in the text: " + ", ".join(bad))
        elif not ai._lang_ok(s) and len(s) > 40:   # a short one may be only a name
            wrong.append("a paragraph not in {}: {}".format(config.AI_SOCIAL_LANG, s[:60]))
        paras.append(s)
    what = " ".join(paras)
    if not wrong:
        left = _left_out(must, what + " " + (ai._social_line(raw.get("headline")) if first else ""))
        if len(what) < _MIN_LENGTH * len(text):
            wrong.append("it is much shorter than the text: translate every sentence")
        elif left:
            wrong.append("numbers of the text left out: " + ", ".join(left))
        elif not _what_ok(what, set(), dict(source, excerpt=text)):
            wrong.append("sentences copied from the text: write them in your own words")
    if len(paras) == 1 and ai._tlen(paras[0]) > _PARA_MAX * 3 // 2:
        paras = _split(paras[0], _PARA_MAX)   # one block anyway: cut at spaces
    return paras, wrong


def _ask_page(source: Dict, alert: bool = False) -> Optional[Dict]:
    """The translated headline and whole text of a page (--url), or None. A long page is
    translated part by part (_page_parts), each checked and asked again alone; when one
    part fails every time, nothing is posted (never a page with a piece missing). Only the
    full Flash models are asked: when they are busy or out of quota, nothing is posted."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[topic_post] GEMINI_API_KEY not set")
        return None
    parts = _page_parts(source["excerpt"])
    if len(parts) > 1:
        print("[topic_post] a long page: translating it in {} parts ({} characters)".format(
            len(parts), " + ".join(str(len(p)) for p in parts)))
    rules = _rules(source)
    rules["what_rule"] = _WHAT_PARAGRAPHS.format(rules["what_rule"].strip().strip('"'))
    about = _ABOUT_ALERT if alert else _ABOUT_PAGE
    got, paras = {}, []
    for i, text in enumerate(parts, 1):
        if i == 1:
            prompt = ALERT_PROMPT.format(
                about=about, lang=config.AI_SOCIAL_LANG, topic=_context({}, [], dict(source, excerpt=text)), **rules,
                focus="TEXT below is the first of {} parts: translate all of it and only it.\n".format(len(parts))
                if len(parts) > 1 else "")
        else:
            prompt = PART_PROMPT.format(about=about, lang=config.AI_SOCIAL_LANG, i=i, n=len(parts), text=text,
                                        what_rule=rules["what_rule"], year_rule=rules["year_rule"],
                                        headline=got["headline"], before=paras[-1], publisher=source["publisher"])
        name = "part {} of {}".format(i, len(parts)) if len(parts) > 1 else "the page"
        done, wrong, silent = None, [], 0
        for attempt in range(1, _PART_TRIES + 1):
            again = ("\nYour last answer was refused. Fix this and answer again in full: {}\n".format(
                "; ".join(dict.fromkeys(wrong))) if wrong else "")
            # no Flash-Lite: it garbles words the checks can't see ("การนำตาล" for "การนำเข้า")
            out, model = ai._ask(key, prompt + again, lite=False)
            raw = out.get("social", out) if isinstance(out, dict) else None
            if not isinstance(raw, dict):
                print("[topic_post] {}, attempt {}: no answer".format(name, attempt))
                silent += 1
                if silent == 2:   # every model busy or out of quota, twice
                    break
                continue
            new, wrong = _part_paragraphs(raw, text, source, i == 1)
            if wrong:
                print("[topic_post] {}, attempt {} refused: {}".format(name, attempt, "; ".join(wrong)[:300]))
                continue
            if i == 1:
                allowed = _news_numbers({"items": []}, [], source)[0]
                headline = _checked(raw.get("headline"), "headline", allowed) or _checked(
                    _translate_headline(key, model, source["title"], _rewrite(source)), "headline", allowed)
                if not headline:
                    print("[topic_post] {}, attempt {}: no usable headline".format(name, attempt))
                    wrong = ["the headline was not usable"]
                    continue
                got = {"headline": headline, "hashtags": raw.get("hashtags") or [],
                       "hashtags_en": raw.get("hashtags_en") or [], "model": model,
                       "kind": "alert" if alert else "news"}
            done = new
            break
        if not done:
            print("[topic_post] {} could not be translated; nothing is posted".format(name))
            return None
        if len(parts) > 1:
            print("[topic_post] {} translated ({})".format(name, model))
        paras += done
    return dict(got, what="\n\n".join(paras))


def _full_source(source: Dict, articles: List[Dict]) -> None:
    """A --topic alert translates the whole article when it is readable, not only its opening."""
    art = next((a for a in articles if source.get("plain") and a["link"] == source.get("link")), None)
    if not art:
        return
    full = _TICKER.sub("", _body(art)).strip()
    if len(full) > len(source["excerpt"]):
        # a whole page may carry stray numbers (tickers, sidebars): only the opening's are a must
        source["must_from"] = source["excerpt"]
        source["excerpt"] = full
        print("[topic_post] alert: translating the whole article ({} words)".format(len(full.split())))


def build_alert(got: Dict, source: Dict, alert: bool = True) -> Dict:
    """The breaking alert (or, not `alert`, a --url post: the same without the breaking
    label): the translated headline and text, the source, no analysis. Its "original
    news" line makes it a recent topic like any topic post."""
    head = ("{} {}: {}".format(_ALERT_ICON, _TH_ALERT, got["headline"]) if alert
            else "\U0001f4cc " + got["headline"])
    original = "\U0001f4c4 {}: \"{}\" ({})".format(_TH_ORIGINAL, source["title"].replace('"', "'"),
                                                   source["publisher"])
    sources = [original] + (["\U0001f517 {}: {}".format(_TH_LINK, _clean_link(source["link"]))]
                            if source.get("link") else [])
    tags = []
    _tags(got.get("hashtags"), 2, tags)
    _tags(str(config.TOPIC_TAGS).split(), 3, tags)
    _tags(got.get("hashtags_en"), 2, tags)
    # each paragraph (one line or split by empty lines) with a "." line between them
    paras = [p.strip() for p in got["what"].split("\n") if p.strip()]
    fb = [head, ai._SEP, ("\n" + ai._SEP + "\n").join(paras), ai._SEP, "⚠️ " + _TH_DISCLAIMER] + sources
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: the text in the main post (the translation in a reply when it doesn't
    # fit), the source in the last reply
    topic_tag = ai.topic_tag(config.TOPIC_THREADS_TOPIC)
    tail = [topic_tag] if topic_tag else tags[:1]
    main = "\n".join([head, "", got["what"], ""] + tail)
    replies = []
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join([head, ""] + tail), ai._THREADS_MAX)
        replies += _pieces(got["what"].split("\n\n"))
    replies.append(ai.tag_line(ai._cut("\n".join(["⚠️ " + _TH_DISCLAIMER] + sources), ai._THREADS_MAX),
                               ([topic_tag] if topic_tag else []) + tags))
    return {"facebook": _fb_text(fb), "threads": [main] + ai.pack_replies(replies)}


def alert_card(got: Dict, source: Dict, alert: bool = True):
    """The card image of an alert (the topic card with the alert label) or, not
    `alert`, of a --url post, or None."""
    return post_card.topic_card(
        "{} {}".format(_ALERT_ICON, _TH_ALERT) if alert else _TH_DEEP, ai.th_date(datetime.now(timezone(timedelta(hours=7))).date()),
        got["headline"], "", _TH_READ_ON, "{}: {}".format(_TH_ORIGINAL, source["publisher"]))


def card(got: Dict, source: Dict, picked: bool = False):
    """The post's card image (headline, what the post covers), or None."""
    covers = [_TH_POINTS] if got.get("points") else []
    covers += [_VIEW_HEAD[k][1] for k in VIEWS[got.get("kind") or "news"] if got.get(k)]
    return post_card.topic_card(
        _TH_DEEP if picked else _TH_VIEW, ai.th_date(datetime.now(timezone(timedelta(hours=7))).date()),
        got["headline"], " · ".join(covers), _TH_READ_ON,
        "{}: {}".format(_TH_ORIGINAL, source["publisher"]))


def _fb_text(lines: List[str]) -> str:
    """The Facebook (and Instagram) text: each empty line (between the translation's
    paragraphs) a "." line, as Facebook drops empty lines; never two "." lines in a row."""
    out = []
    for ln in "\n".join(lines).split("\n"):
        ln = ai._SEP if not ln.strip() else ln
        if not (ln == ai._SEP and out and out[-1] == ai._SEP):
            out.append(ln)
    return "\n".join(out)


def _split(text: str, most: int) -> List[str]:
    """text in parts of at most `most` characters, broken at spaces (Thai text has
    spaces between phrases), so nothing is cut off."""
    out = []
    while ai._tlen(text) > most:
        head = text
        while ai._tlen(head) > most:
            head = head[:len(head) * most // ai._tlen(head)]
        cut = head.rfind(" ")
        cut = cut if cut > len(head) // 2 else len(head)
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return out + ([text] if text else [])


def _pieces(lines: List[str]) -> List[str]:
    """Lines joined into Threads posts of at most 500 characters (a longer line is split)."""
    out = []
    for long_line in lines:
        for ln in _split(long_line, ai._THREADS_MAX):
            if out and ai._tlen(out[-1] + "\n" + ln) <= ai._THREADS_MAX:
                out[-1] += "\n" + ln
            else:
                out.append(ln)
    return out


def build_post(got: Dict, source: Dict, picked: bool = False) -> Dict:
    """{"facebook": text, "threads": [parts]} from the AI's pieces and the
    translated source. `picked`: a story picked on demand (its own headings)."""
    original = "\U0001f4c4 {}: \"{}\" ({})".format(_TH_ORIGINAL, source["title"].replace('"', "'"),
                                                   source["publisher"])
    link = "\U0001f517 {}: {}".format(_TH_LINK, _clean_link(source["link"])) if source.get("link") else ""
    headline = "\U0001f4cc " + got["headline"]
    what = "\U0001f4dd {}\n{}".format(_TH_WHAT, got["what"])
    # bullets (not 1️⃣ 2️⃣ 3️⃣): the points have no order
    points = ((["\U0001f50e " + _TH_POINTS] + [_BULLET + p for p in got["points"]])
              if got.get("points") else [])
    background = ["\U0001f4da " + _TH_BACKGROUND, got["background"]] if got.get("background") else []
    sides = ["{} {}: {}".format(*_VIEW_HEAD[k], got[k]) for k in VIEWS[got.get("kind") or "news"] if got.get(k)]
    # the analysis: its heading over the upside / risk / impact (person: path / next /
    # impact) lines; what to watch
    # next in its own block below (a "." line / an empty line above it)
    view = ["\U0001f9e0 " + (_TH_DEEP_VIEW if picked else _TH_VIEW)] + sides
    watch = ["\U0001f440 {}: {}".format(_TH_WATCH, got["watch"])] if got.get("watch") else []
    question = "\U0001f4ac " + got["question"] if got.get("question") else ""
    tags = []
    _tags(got.get("hashtags"), 4, tags)
    _tags(str(config.TOPIC_TAGS).split(), 8, tags)
    _tags(got.get("hashtags_en"), 3, tags)
    sources = [original] + ([link] if link else [])

    # Facebook: blocks split by "." lines (Facebook drops plain empty lines)
    def _spaced(block):  # a "." line between a block's items (its heading stays on top)
        out = block[:2]
        for ln in block[2:]:
            out += [ai._SEP, ln]
        return out
    blocks = [b for b in ([headline], what.split("\n"), _spaced(points), background,
                          _spaced(view), watch) if b]
    if question:
        blocks.append([question])
    blocks.append(["\U0001f514 " + _TH_FOLLOW, "⚠️ " + _TH_DISCLAIMER] + sources)
    if tags:
        blocks.append([" ".join(tags)])
    fb = []
    for b in blocks:
        fb += ([ai._SEP] if fb else []) + b

    # Threads: the news in the main post, the details and the AI's view in the replies
    topic_tag = ai.topic_tag(config.TOPIC_THREADS_TOPIC)
    tail = ["", "\U0001f447 " + (_TH_DEEP_MORE if picked else _TH_MORE)] + ([topic_tag] if topic_tag else tags[:1])
    head = [headline, ""]
    # the translation whole: in the main post when it fits, else in the first reply
    replies = []
    if ai._tlen("\n".join(head + [what] + tail)) <= ai._THREADS_MAX:
        main = "\n".join(head + [what] + tail)
    else:
        if not picked:
            tail[1] = "\U0001f447 " + _TH_MORE_NEWS
        main = ai._cut("\n".join(head[:-1] + tail), ai._THREADS_MAX)
        replies += _pieces(what.split("\n"))
    for part in (points, background, view, watch):
        replies += _pieces(part) if part else []
    end = ([question, ""] if question else []) + ["\U0001f514 " + _TH_OUTRO, "⚠️ " + _TH_DISCLAIMER] + sources
    replies.append(ai.tag_line(ai._cut("\n".join(end), ai._THREADS_MAX),
                               ([topic_tag] if topic_tag else []) + tags))
    return {"facebook": _fb_text(fb), "threads": [main] + ai.pack_replies(replies)}


def save_parts(path: str, got: Dict, source: Dict, picked: bool) -> None:
    """The post's facts for the video (jobs/topic_video.py): the headline, the
    translation, the key points, background and what to watch, and the source.
    The AI's view (upside / risk / impact; for a person: path / next / impact) and
    the question are left out: the video tells the facts only."""
    parts = {"day": datetime.now(timezone(timedelta(hours=7))).date().isoformat(), "picked": picked,
             "model": got.get("model"), "kind": got.get("kind") or "news",
             "page_only": bool(source.get("page_only")),   # --url: the video's script without Flash-Lite too
             "source": {k: source.get(k) or "" for k in ("title", "publisher", "link", "excerpt")}}
    parts.update({k: got.get(k) or ([] if k in ("points", "hashtags", "hashtags_en") else "")
                  for k in ("headline", "what", "points", "background", "watch", "hashtags", "hashtags_en")})
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(parts, f, ensure_ascii=False)
    except OSError as exc:
        print("[topic_post] can't save the pieces for the video: {}".format(exc))


def _show_topics(ranked: List[Dict], most: int = 8) -> None:
    for n, t in enumerate(ranked[:most], 1):
        print("{:>2}. score {}: {} publishers, {} headlines [{}]\n    {} ({})\n    {}".format(
            n, t["score"], len(t["publishers"]), len(t["items"]), ", ".join(t["keywords"]),
            t["lead"]["title"], t["lead"]["publisher"], ", ".join(t["publishers"][:8])))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--topics", action="store_true", help="only print the ranked topics (no AI)")
    ap.add_argument("--force", action="store_true",
                    help="post even if today's post (with --url / --topic: this article) is already up")
    ap.add_argument("--url", default="", help="translate this page and post it now (on demand): the page is the only "
                         "source, no analysis")
    ap.add_argument("--topic", default="", help="post the story about these words now (on demand)")
    ap.add_argument("--kind", choices=KINDS, default="news",
                    help="with --topic: person = a story about a person (a death, retirement, "
                         "new CEO...): their path, what comes next and the impact instead of upside / risk")
    ap.add_argument("--alert", action="store_true",
                    help="with --url / --topic: a breaking alert (the translated headline and "
                         "text, the source), no analysis and no video")
    ap.add_argument("--save-parts", metavar="FILE",
                    help="also save the post's facts (JSON) for the video (jobs/topic_video.py)")
    ap.add_argument("--video-only", action="store_true",
                    help="with --url / --topic and --save-parts: only save the facts for the video "
                         "(jobs/topic_video.py), no text post, also when the article is already posted")
    ap.add_argument("--output", choices=OUTPUTS, default=None,
                    help="the day's post on Facebook: all / post (with the post) or reel / story / "
                         "reel_story (the video only); ig_post = the Instagram post only (on-demand "
                         "too: no Facebook, Threads or video); default TOPIC_OUTPUT, else all")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    url, query = args.url.strip(), args.topic.strip()
    if url and not re.match(r"https?://", url):
        print("[topic_post] --url must start with http:// or https://: {!r}".format(url[:100]))
        return 1
    on_demand = bool(url or query)
    if args.kind != "news" and not on_demand:
        print("[topic_post] --kind {} is for an on-demand post (--topic)".format(args.kind))
        return 1
    if url and query:
        print("[topic_post] --url translates that page only; --topic is not used")
    if url and args.kind != "news":
        print("[topic_post] --url translates that page only (no analysis); --kind is not used")
    if args.alert and not on_demand:
        print("[topic_post] --alert needs the story: give --url or --topic")
        return 1
    try:
        output = output_mode(args.output)
    except ValueError as exc:
        print("[topic_post] {}".format(exc))
        return 1
    if args.video_only and not (on_demand and args.save_parts and output != "ig_post"):
        print("[topic_post] --video-only needs the story (--url or --topic) and --save-parts, and "
              "an output other than ig_post")
        return 1
    # the day's post as a video only: no text post on Facebook (Threads still gets it)
    video_only = not on_demand and output in VIDEO_ONLY
    if video_only:
        print("[topic_post] output {}: no text post on Facebook (jobs/topic_video.py posts "
              "the video)".format(output))

    todo, failed = [], False
    if not (args.dry_run or args.topics or args.video_only):
        # today's topic post: one from today (Thai date) with the analysis heading
        # (Facebook) or the "analysis in the thread below" line (Threads). An
        # on-demand post isn't the day's post: only the settings are checked.
        todo, failed = fb_post.platforms(args.force or on_demand, _TH_VIEW,
                                         day=datetime.now(timezone(timedelta(hours=7))).date())
        if video_only:
            todo = [t for t in todo if t != "Facebook"]
        if output == "ig_post":
            todo = [t for t in todo if t == "Instagram"]
            if not todo:
                print("[topic_post] output ig_post: Instagram isn't set or the post is already up")
                return 1 if failed else 0
        # video only: on even with no text post to publish, for the video's facts
        # (the video has its own repeat check)
        if not todo and not video_only:
            print("[topic_post] nothing to post")
            return 1 if failed else 0

    hours = max(config.TOPIC_LOOKBACK_HOURS, PICK_HOURS) if on_demand else config.TOPIC_LOOKBACK_HOURS
    heads = []
    if args.topics or not url:   # --url: the page is the only source
        heads = headlines(hours)
        print("[topic_post] {} headlines of the last {}h".format(len(heads), hours))
    if args.topics:
        _show_topics(topics(heads))
        return 0
    if on_demand:
        picked = from_url(url) if url else from_topic(query, heads, hours)
        if not picked:
            print("[topic_post] {} {!r}; nothing posted".format(
                "can't read the page" if url else "no readable story found for", url or query))
            return 1
    else:
        ranked = topics(heads)
        print("[topic_post] {} topics".format(len(ranked)))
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
    print("[topic_post] text{}: {}".format(" (Thai: written again, not translated)" if _rewrite(source) else "",
                                          source["excerpt"]))
    if on_demand and not (args.dry_run or args.force or args.video_only) and \
            source["title"].replace('"', "'").lower() in [t.lower() for t in posted_titles()]:
        print("[topic_post] this article is already in a recent post; nothing posted. "
              "Use --force to post it again.")
        return 0

    translate_only = args.alert or bool(url)   # no key points, no analysis
    if url:
        got = _ask_page(source, alert=args.alert)
    elif args.alert:
        _full_source(source, articles)
        got = _ask_alert(topic, articles, source)
    else:
        got = _ask_ai(topic, articles, source, picked=on_demand, kind=args.kind)
    if not got:
        print("[topic_post] the AI gave no usable post; nothing posted")
        return 1
    if args.video_only:
        save_parts(args.save_parts, got, source, on_demand)
        print("[topic_post] video only: no text post; the video's facts are saved\n{}\n\n{}".format(
            got["headline"], got["what"]))
        return 0
    if translate_only:   # the video (with "video" ticked) tells the headline and what happened
        post = build_alert(got, source, alert=args.alert)
        image = alert_card(got, source, alert=args.alert)
        if args.save_parts:
            save_parts(args.save_parts, got, source, on_demand)
    else:
        post = build_post(got, source, picked=on_demand)
        if args.save_parts:
            save_parts(args.save_parts, got, source, on_demand)
        image = card(got, source, picked=on_demand)
    print("[topic_post] image: {}".format(image or "none (text only)"))
    if args.dry_run:
        if output == "ig_post":
            print("[topic_post] output ig_post: only Instagram would get this (card image + caption)")
        fb_post.show("" if video_only else post["facebook"], [] if output == "ig_post" else post["threads"],
                     "dry run ({}); this would be posted".format(got["model"]))
        return 0
    if not todo:   # video only, Threads already up or not set
        print("[topic_post] no text post to publish; the video's facts are saved")
        return 1 if failed else 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], got["model"],
                                image=image) or failed else 0


if __name__ == "__main__":
    sys.exit(main())
