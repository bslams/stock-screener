"""What the news posts (jobs/fb_post.py: 07:30 US, 09:30 Thailand, 12:30 technology,
17:30 Asia + Europe) may pick, how big a story is, and which stories were posted already.

- region_ok(): the 07:30 post is US news only, the 09:30 post Thailand only, the
  17:30 post Asia (without Thailand) + Europe only (by the places / markets a
  headline names; a headline that names none is left to the AI's rules). The
  Thai post also drops the general news of its feeds (crime, sport...). The 12:30
  post ("tech") is technology news from anywhere, without geopolitics, economics,
  stock market news, gadget reviews, games and shopping deals.
- impact(): a headline's market impact + reader interest from its words (central
  banks, key data, index / bond / oil moves, tariffs, results and deals, big
  names), minus features, tips and general news. top_news(by_impact=True) ranks
  by it together with how many outlets carried the story.
- Posted stories are kept in Upstash Redis (POSTED_KEY, POSTED_HOURS) so the next
  posts (the other one today and tomorrow's) don't repeat them: drop_posted()
  removes them from the news before ranking.
"""
import re
import time
from typing import Dict, Iterable, List, Optional

from . import redis_store

POSTED_KEY = "stock-screener:news-posted"
POSTED_HOURS = 48   # today's and yesterday's posts (07:30 and 17:30)
POSTED_MAX = 120    # stories kept

# --- regions ---------------------------------------------------------------
_I = re.I
_US_CASED = re.compile(r"\b(?:US|USA|America)\b|\bU\.S\.")   # "us" in lower case is the pronoun
# strong US signs (a market, the Fed, data, US companies)
_US = re.compile(
    r"\b(u\.s\.-|united states|american|wall street|federal reserve|fed|fomc|powell|treasur(?:y|ies)|"
    r"s&p|s&p 500|nasdaq|dow|nyse|russell 2000|congress|senate|nonfarm|payrolls|"
    r"nvidia|apple|microsoft|alphabet|google|amazon|meta|tesla|broadcom|berkshire|openai|netflix|"
    r"amd|intel|jpmorgan|goldman|walmart|boeing|exxon|chevron|palantir|coinbase|spacex)\b", _I)
# US signs that also come with foreign stories ("Trump praises India's leader")
_US_WEAK = re.compile(r"\b(trump|white house|washington|dollar|biden|vance|bessent)\b", _I)
_ASIA = re.compile(
    r"\b(asia\w*|apac|china|chinese|beijing|shanghai|shenzhen|hong kong|hang seng|pboc|yuan|"
    r"japan\w*|tokyo|nikkei|topix|boj|bank of japan|yen|takaichi|korea\w*|seoul|kospi|"
    r"taiwan\w*|taiex|tsmc|india\w*|sensex|nifty|rbi|rupee|modi|singapore\w*|malaysia\w*|"
    r"indonesia\w*|jakarta|thai\w*|baht|bangkok|vietnam\w*|philippin\w*|australia\w*|asx|rba|"
    r"new zealand|alibaba|tencent|byd|xiaomi|baidu|sony|toyota|samsung|sk hynix|softbank)\b", _I)
_EUROPE = re.compile(
    r"\b(europe\w*|euro zone|eurozone|euro|ecb|lagarde|eu|brussels|stoxx|german\w*|dax|bundesbank|"
    r"france|french|paris|cac|uk|britain|british|london|ftse|boe|bank of england|sterling|"
    r"pound|reeves|starmer|ital\w*|milan|spain|spanish|madrid|ibex|swiss|switzerland|snb|"
    r"nordic|sweden|swedish|norway|norwegian|denmark|danish|dutch|netherlands|belgi\w*|"
    r"poland|polish|ukraine|russia\w*|kremlin|sanchez|macron|merz|meloni|asml|novo nordisk|"
    r"lvmh|sap|siemens|nestle|hsbc|barclays|ubs|volkswagen|shell|bp)\b", _I)


_CRYPTO = re.compile(r"\b(bitcoin|btc|crypto\w*|ethereum|ether|stablecoins?|solana|xrp|dogecoin)\b", _I)

# Thailand: its own 09:30 post (region "th"); the 17:30 post leaves these stories out.
_TH = re.compile(
    r"\b(thai\w*|baht|bangkok|set index|set50|set100|stock exchange of thailand|"
    r"anutin|krungthai|kasikorn\w*|pattaya|phuket|chiang mai|eec)\b", _I)
_TH_SET_RE = re.compile(r"\bSET\b")   # the index in capitals ("SET falls"), not the verb
# general news of the Thai feeds (crime, accidents, sport, society): never in the Thai post
_TH_GENERAL = re.compile(
    r"\b(shooting|shot dead|gunman|murder\w*|stabb\w*|meth|drug bust|drunk driv\w*|"
    r"influencer|football|boxing|premier league|funeral|cremation|monks?|temples?|unesco)\b", _I)
# Kaohoon's daily data lists ("Top 30 Short-Selling Thai Stocks on 3 December 2026")
_TH_LISTS = re.compile(r"^top \d+\b", _I)

# Technology: the 12:30 post (region "tech") only carries headlines that name a technology
# subject or company (its Google News searches also match unrelated stories).
_TECH = re.compile(
    r"\b(tech|technolog\w*|ai|a\.i\.|artificial intelligence|chatbots?|chatgpt|gpt-?\d*|llms?|"
    r"chips?|chipmak\w*|semiconductors?|memory|dram|hbm\w*|gpus?|processors?|foundry|quantum|"
    r"data cent(?:er|re)s?|cloud|software|saas|cyber\w*|hack\w*|ransomware|malware|data breach|"
    r"robots?|robotics?|robotaxis?|humanoids?|self-driving|autonomous|satellites?|"
    r"smartphones?|iphones?|android|smart glasses|wearables?|app store|apps?|social media|"
    r"internet|broadband|5g|6g|startups?|evs?|electric vehicles?|"
    r"nvidia|apple|microsoft|alphabet|google|amazon|aws|meta|tesla|broadcom|amd|intel|qualcomm|"
    r"micron|arm|asml|tsmc|samsung|sk hynix|softbank|sony|foxconn|oracle|salesforce|adobe|ibm|"
    r"cisco|palantir|netflix|spotify|uber|openai|anthropic|xai|deepseek|mistral|perplexity|"
    r"hugging face|coreweave|spacex|starlink|tiktok|bytedance|tencent|alibaba|baidu|huawei|"
    r"xiaomi|byd|waymo|crowdstrike|cloudflare|snowflake|databricks|dell|super micro|supermicro|"
    r"musk|altman|zuckerberg|jensen huang|nadella|pichai)\b", _I)
# never in the technology post: reviews, shopping, games, leaks, event promotion, stock tips
_TECH_GENERAL = re.compile(
    r"\b(reviews?|reviewed|hands-on|unboxing|gifts?|best deals?|discounts?|cheapest|on sale|"
    r"xbox|playstation|nintendo|steam deck|fortnite|gta|game pass|wallpapers?|leaks?|rumou?rs?|"
    r"settings|best (?:tech|features?|apps?|phones?|laptops?)|(?:its|the) best features|how to get|"
    r"get the most out of|does the work of|upgrade to|wild predictions|"
    r"stock price & latest|market talk|etf|crossword|startup battlefield|techcrunch disrupt|newsletter|playlist|"
    r"price targets?|stocks? to (?:buy|watch|own)|prediction|motley fool|cramer\w*|"
    r"(?:buy|sell|own) (?:this|these|now|the dip)|better buy|time to (?:buy|sell)|our stocks)\b"
    r"|^i (?:tried|tested|used|spent)\b", _I)

# nor geopolitics and government policy, economics, or stock market news: the other news
# posts have those ("price war" / "talent war" between companies are fine)
_TECH_POLITICS = re.compile(
    r"\b(geopolit\w*|tariffs?|trade (?:war|truce|deal|talks?|curbs?|tensions?)|sanctions?|"
    r"(?:chip|export|ai|tech) (?:controls?|curbs?|bans?|bills?|restrictions?)|export\w*|"
    r"u\.?s\.?[-–/ ]china|china[-–/ ]u\.?s|trump\w*|biden|vance|xi jinping|putin|modi|white house|"
    r"congress|senat\w*|house passes|regulations?|lawmakers?|parliament|ministers?|governments?|elections?|"
    r"democrats?|republicans?|national security|pentagon|military|army|navy|troops|missiles?|"
    r"weapons?|warfare|warship|(?<!price )(?<!talent )(?<!streaming )wars?|ukrain\w*|russia\w*|"
    r"israel\w*|iran\w*|gaza|houthis?|north korea\w*|kremlin|embassy|"
    r"inflation|the fed|federal reserve|(?:interest )?rate (?:cuts?|hikes?)|interest rates?|"
    r"central banks?|gdp|recession|econom\w*|jobs report|payrolls?|unemployment|imf|"
    r"stocks?|wall street|nasdaq|s&p|dow jones|kospi|nikkei|hang seng|sell-?off|market cap|"
    r"share price|shares (?:of|in|fall|fell|rise|rose|jump\w*|drop\w*|slid\w*|sink|sank|surge\w*|"
    r"soar\w*|plunge\w*|tumble\w*|gain\w*|climb\w*|slump\w*|hit)|hedge funds?|billionaire investor)\b", _I)


def tech_ok(title: str) -> bool:
    """The headline is technology news for the 12:30 post: it names a technology subject
    or company, and isn't about geopolitics, economics, the stock market or crypto (the
    other posts have those), nor a review, shopping deal..."""
    title = title or ""
    return bool(_TECH.search(title)) and not any(
        rx.search(title) for rx in (_CRYPTO, _TECH_POLITICS, _TECH_GENERAL))


def thai(title: str) -> bool:
    """The headline is about Thailand."""
    return bool(_TH.search(title or "") or _TH_SET_RE.search(title or ""))


def _first(rx, title: str) -> Optional[int]:
    m = rx.search(title)
    return m.start() if m else None


def regions(title: str) -> Dict[str, int]:
    """Places a headline names, with where each is first named:
    {"us": pos, "us_weak": pos, "asia": pos, "europe": pos}."""
    found = {"us": [_first(_US_CASED, title), _first(_US, title)], "us_weak": [_first(_US_WEAK, title)],
             "asia": [_first(_ASIA, title)], "europe": [_first(_EUROPE, title)]}
    return {k: min(p for p in v if p is not None) for k, v in found.items() if any(p is not None for p in v)}


def region_ok(title: str, region: Optional[str]) -> bool:
    """May the post of `region` (None: the 07:30 US post, "asia": the 17:30
    Asia + Europe post, "th": the 09:30 Thai post, "tech": the 12:30 technology
    post, news from anywhere) carry this headline? A
    headline naming both the US and Asia / Europe belongs to the one named first
    ("Nvidia ... amid China curbs": US; "China hits back at US tariffs": Asia).
    Trump, the dollar... alone don't make a story American ("Trump praises
    India's economy": Asia). A headline about Thailand goes to the Thai post
    whatever else it names ("US tariffs hit Thai exports"), and to the 17:30
    post only when it also names another Asian / European place (a regional wrap)."""
    if region == "tech":
        return tech_ok(title)
    r = regions(title)
    if region == "th":
        if thai(title):
            return True
        # nothing about Thailand: only a story of no place from a Thai feed
        # ("Hotels say bribery measures ineffective"), not crypto
        return not r and not _CRYPTO.search(title)
    abroad = min([r[k] for k in ("asia", "europe") if k in r], default=None)
    us = r.get("us")
    if region == "asia":
        if thai(title) and "europe" not in r and not _ASIA.search(_TH.sub(" ", title)):
            return False  # Thailand only: the 09:30 Thai post has it
        if abroad is not None:
            return us is None or abroad < us
        # nothing about Asia / Europe: only a story of no region (oil...), not crypto
        return not ("us" in r or "us_weak" in r or _CRYPTO.search(title))
    if abroad is None:
        return True
    return us is not None and us < abroad


# --- impact ----------------------------------------------------------------
# (pattern, points); a pattern counts once
_SCORES = [
    # central banks and rates
    (r"\b(fed|fomc|powell|federal reserve|rate (?:cut|hike|decision)s?|interest rates?|central bank|"
     r"ecb|boj|boe|pboc|rba|rbi|bank of (?:japan|england|thailand))\b", 3),
    # key economic data
    (r"\b(inflation|cpi|pce|ppi|jobs report|payrolls?|nonfarm|unemployment|jobless|gdp|recession|"
     r"retail sales|pmi|ism|consumer (?:confidence|sentiment|spending)|industrial output|exports|"
     r"factory activity|manufacturing|economic growth|economy (?:grows|grew|shrinks|shrank|contracts))\b", 3),
    # policy with a market link
    (r"\b(tariffs?|trade (?:war|deal|talks|deficit)|sanctions?|export (?:ban|controls?)|"
     r"shutdown|debt ceiling|stimulus|budget|tax cuts?|antitrust)\b", 2),
    # results, deals, failures of companies
    (r"\b(earnings|quarterly|results|revenue|profit|guidance|forecast|merger|acquisitions?|acquires?|"
     r"buyout|takeover|ipo|bankrupt\w*|default|layoffs?|job cuts|downgrade|upgrade)\b", 2),
    # markets ...
    (r"\b(stocks|shares|equities|futures|s&p|nasdaq|dow|wall street|treasur(?:y|ies)|yields?|bonds?|"
     r"dollar|yen|yuan|euro|oil|crude|opec|gold|nikkei|hang seng|stoxx|dax|ftse|kospi|sensex|set index)\b", 1),
    # ... that moved
    (r"\b(record|surges?|soars?|plunges?|tumbles?|slumps?|rall(?:y|ies)|sell-?off|rout|jumps?|sinks?|"
     r"slides?|worst|best|biggest|all-time)\b", 1),
    # big money
    (r"(\$\s?\d[\d.,]*\s?(?:billion|bn|trillion|tn)\b|\b\d[\d.,]*\s?(?:billion|trillion)\b)", 1),
    (r"\d+(?:\.\d+)?\s?%", 1),
    # names Thai investors follow (engagement)
    (r"\b(nvidia|apple|microsoft|alphabet|google|amazon|meta|tesla|broadcom|berkshire|buffett|openai|"
     r"netflix|amd|tsmc|palantir|musk|bitcoin|thai\w*|baht)\b", 2),
    # the Thai market and its biggest companies (the 09:30 Thai post)
    (r"\b(set index|set50|set100|stock exchange of thailand|thai (?:stocks|shares|bourse)|nvdr|"
     r"foreign (?:investors?|inflows?|outflows?|selling|buying|funds?)|net (?:buy|sell)\w*|"
     r"bank of thailand|monetary policy committee|mpc|airports of thailand|kasikorn\w*|"
     r"siam commercial|scb x|bangkok bank|krungthai|cp all|cp axtra|charoen pokphand|siam cement|"
     r"central pattana|bangkok dusit|bumrungrad|thai beverage|thaibev|true corp\w*|advanced info|"
     r"gulf development|gulf energy|delta electronics|pttep|ptt|egat|digital wallet|"
     r"tourist arrivals|foreign arrivals)\b", 2),
    # features, tips, general news (low impact)
    (r"\b(scams?|scammers?|fraud alert|tips?|how to|holiday shopping|gift guide|black friday deals|"
     r"cyber monday deals|retire\w*|social security|savings accounts?|mortgage rates today|credit cards?|"
     r"personal finance|celebrit\w*|should you|what to know|things to know|here's (?:why|what|how)|"
     r"quiz|podcast|opinion|explainer|wedding|recipe|lottery|horoscope|trust gap|survey finds|"
     r"study finds|baby|kids?|children|parents|giving tuesday)\b", -4),
    (r"^(why|how|what|can|is|are|should|could|will)\b", -1),   # feature-style headline
]
_SCORES = [(re.compile(p, _I), s) for p, s in _SCORES]


def impact(title: str) -> int:
    """Market impact + reader interest of a headline (about -5 to 12)."""
    return sum(s for rx, s in _SCORES if rx.search(title or ""))


JUNK = -4   # impact at or below this: tips, scams, surveys... never posted
# ads and advice columns, never posted whatever else the headline says
_JUNK_RE = re.compile(
    r"\b(last chance|limited time|sale ends|\d+% off|few hours left|sponsored|promo code|"
    r"my (?:husband|wife|dad|mom|mother|father|son|daughter|sister|brother|partner|boyfriend|girlfriend)|"
    r"i'm \d+|money advice|season \d+ kicks)", _I)


def junk(title: str) -> bool:
    return bool(_JUNK_RE.search(title or "")) or impact(title) <= JUNK


def rank_key(sources: int, title: str) -> float:
    """Sort key of top_news(by_impact=True): outlets that carried the story
    (capped: a wrap carried everywhere doesn't beat a Fed decision) + impact."""
    return 1.5 * min(sources, 6) + impact(title)


# --- posted stories -----------------------------------------------------------
def posted() -> List[Dict]:
    """Stories of the news posts of the last POSTED_HOURS: [{t, region, title, links}]
    (empty without Redis or on an error)."""
    if not redis_store.is_configured():
        return []
    try:
        got = redis_store.get_json(POSTED_KEY) or []
    except Exception as exc:  # noqa: BLE001
        print("[news_rank] reading the posted stories failed: {}".format(exc))
        return []
    since = time.time() - POSTED_HOURS * 3600
    return [s for s in got if isinstance(s, dict) and s.get("t", 0) >= since]


def remember(stories: Iterable[Dict], region: Optional[str]) -> None:
    """Add a post's stories ({title, links}, and the headlines folded into them)."""
    if not redis_store.is_configured():
        print("[news_rank] Redis not set; the posted stories are not remembered")
        return
    now = time.time()
    new = [{"t": now, "region": region or "us", "title": st.get("title") or "",
            "links": list(st.get("links") or [])} for st in stories if st.get("title")]
    try:
        keep = (posted() + new)[-POSTED_MAX:]
        redis_store.set_json(POSTED_KEY, keep, ex=POSTED_HOURS * 3600)
        print("[news_rank] remembered {} posted stories".format(len(new)))
    except Exception as exc:  # noqa: BLE001
        print("[news_rank] saving the posted stories failed: {}".format(exc))


def drop(news: Dict, region: Optional[str], done: List[Dict]) -> List[str]:
    """Remove from news["sections"] the headlines the post of `region` may not
    carry (region_ok), junk (impact <= JUNK) and those of the stories in `done` (same link or the same
    story in other words). Returns log lines of what was dropped."""
    from .notify import _same_story, _story_title, _story_words
    links = {l for s in done for l in s.get("links") or []}
    words = [_story_words(s["title"]) for s in done if s.get("title")]
    def _why(it) -> Optional[str]:
        title = _story_title(it)[0]
        if not region_ok(title, region):
            return "region"
        if region == "th" and (_TH_GENERAL.search(title) or _TH_LISTS.search(title)):
            return "general"
        if junk(title):
            return "low"
        if it.get("link") in links or any(_same_story(_story_words(title), w) for w in words):
            return "posted"
        return None

    log = []
    for sec in news.get("sections") or []:
        keep = []
        for it in sec.get("items") or []:
            title = _story_title(it)[0]
            why = _why(it)
            if why:
                log.append("{:<7} {}".format(why, title[:90]))
            else:
                keep.append(it)
        sec["items"] = keep
    return log
