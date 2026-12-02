"""Quotes for jobs/quote_post.py taken straight from a role model's own writing,
and the memory of the quotes already posted (so none is posted twice).

Who: jobs/quote_people.json, each person with the official page that links all
their documents (Buffett's shareholder letters, Howard Marks's memos, John
Bogle's speeches, Prem Watsa's letters...). Web pages are read as text, PDFs
with pypdf (without it, only web pages are used). Gemini reads one whole
document and picks one passage; the code then finds it in the document word
for word (letters and digits compared, so punctuation and spacing can't hide a
changed word) and takes the document's own text of it. A passage that isn't
in the document, has quotation marks in or around it (it may be someone else's
words the author is quoting), or was posted before is rejected. So every
quote is checked against its source when it is picked, and its source line and
link are the document's own.

Which: each run reads every person's index. A document that appeared there in
the last 45 days and isn't quoted yet goes first (a new memo or letter: newest
first); otherwise a random person (not the one quoted last time) and their
documents not quoted yet, in a random order. The randomness is fixed by the
day, so a dry run shows what the real run that day will pick.

Memory (Upstash Redis): quote_post:posted, the quotes posted, a list of {"key"
(the quote's letters and digits, hashed), "id", "person", "url", "en", "day"},
newest last; quote_post:seen, when each document was first seen on its index
({person: {document: "YYYY-MM-DD"}}, "" for those there at the first look).
Without Redis settings nothing is remembered (quote_post.py then takes the
list's quotes in turn by week and no quotes from documents).
"""
import hashlib
import html
import io
import json
import random
import re
import unicodedata
from datetime import date
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

import requests

from . import ai_news as ai, config, fetch_data, redis_store
from . import proof_post as pp

WHO = "quote_post"
POSTED_KEY = "quote_post:posted"
SEEN_KEY = "quote_post:seen"  # when each document was first seen on its index
_NEW_DAYS = 45  # a document this new goes first
_KEEP = 500           # posted quotes remembered
_MAX_CHARS = 200_000  # of a document given to the AI (a long PDF is cut)
_MIN_WORDS, _MAX_WORDS = 10, 70
_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                     "Chrome/120 Safari/537.36"}
_A = re.compile(r"""<a\b[^>]*?href\s*=\s*(?:"([^"]*)"|'([^']*)')[^>]*>(.*?)</a>""", re.I | re.S)
_YEAR = re.compile(r"(?<!\d)(19[5-9]\d|20[0-4]\d)(?!\d)")
_DATE_YY = re.compile(r"(?<!\d)\d{1,2}[-_](?:\d{1,2}[-_])?(\d\d)(?!\d)")  # 11-14-07, 6-2-08, 11-07
_NO_TITLE = {"en", "pdf", "download", "read", "read more", "here", "link"}
_QUOTE_MARKS = "\"“”«»"

# the studies (jobs/proof_post.py) a quote may be backed with: key -> what it shows
STUDY_HINTS = {
    "vix": "what the S&P 500 did after fear spiked (the VIX first closed above 30)",
    "bear-buy": "returns from buying the S&P 500 once it was down 20% (a bear market)",
    "holding": "how long you had to hold the S&P 500 to avoid a loss",
    "best-days": "what missing the 10 best days did to a long-term holder of the S&P 500",
    "intra-year": "how deep the S&P 500 falls within a year, and how the year still ends",
    "annual": "how rarely a year's S&P 500 return is near the long-run average",
    "drawdown-10": "how often the S&P 500 fell 10% and how long it took to recover",
    "drawdown-20": "how often the S&P 500 fell 20% and how long it took to recover",
    "big-down": "what the S&P 500 did after a day it fell 3% or more",
    "bull": "how long bull markets lasted and how far they went",
    "dca": "investing a lump sum at once versus in monthly steps",
    "wait-dip": "waiting for a dip before buying versus buying right away",
    "ath": "buying the S&P 500 at an all-time high",
    "dividends": "how much reinvested dividends added to S&P 500 returns",
    "inflation": "whether stocks beat inflation, including high-inflation years",
    "after-big-year": "what the S&P 500 did the year after a year up more than 20%",
}

PICK_PROMPT = """Below is the full text of {by}'s {doc}{what}. {by}: {about}.
Pick the ONE passage that would make the best quote for a post that teaches ordinary investors.
The passage: 1 to 3 consecutive sentences, {least} to {most} words; a timeless lesson about investing, business
quality, risk, temperament or decision-making that makes sense on its own, without the text around it. Not
about the firm's own results, holdings, deals, staff, accounting or taxes; no digits; not a joke or an image
that needs the text around it to be understood. {by}'s OWN words only: never a passage the author quotes from
someone else (another investor, a writer, a song, a proverb...), and nothing in quotation marks.
Copy the passage EXACTLY, character for character, as it is in the text: it is checked against the text, and a
changed, added or missing word rejects it. If no passage fits, return an empty "quote".
Don't pick any of these, or a passage that says the same thing:
{avoid}
Return JSON only:
{{"quote": "the passage, copied exactly",
  "th": "a faithful, natural Thai translation of the passage, in standard written Thai",
  "context": "1-2 English sentences: what the document is discussing around this passage (only from the text)",
  "study": "one key of STUDIES below whose question this passage speaks to directly, or an empty string"}}
STUDIES:
{studies}

TEXT:
{text}
"""


# --- the people and their documents -----------------------------------------
def people() -> List[Dict]:
    """The role models of jobs/quote_people.json that have every field they need."""
    raw = json.loads(config.QUOTE_PEOPLE_JSON.read_text(encoding="utf-8"))
    need = ("id", "by", "by_th", "about", "doc", "doc_th", "index", "link")
    out = []
    for p in raw.get("people") or []:
        missing = [k for k in need if not str(p.get(k) or "").strip()]
        if missing:
            print("[{}] person {!r} skipped: missing {}".format(WHO, p.get("id"), ", ".join(missing)))
            continue
        out.append(p)
    return out


def _plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _row(page: str, at: int, end: int) -> str:
    """The text of the table row around page[at:end], or ""."""
    start = page.rfind("<tr", 0, at)
    stop = page.find("</tr>", end)
    if start < 0 or stop < 0 or at - start > 4000 or page.rfind("</tr>", 0, at) > start:
        return ""
    return _plain(page[start:stop])


def _year(url: str, label: str, row: str, before: str = "") -> Optional[int]:
    """The document's year: from its file name, else a date tag just before the
    link (<time datetime="2021-03-04...">), else the link text or its table row."""
    name = urlsplit(url).path.rsplit("/", 1)[-1]
    m = _YEAR.search(name)
    if m:
        return int(m.group(1))
    m = _DATE_YY.search(name)
    if m:
        return 2000 + int(m.group(1))
    m = re.search(r"datetime=\W*((?:19|20)\d\d)-", before)
    if m:
        return int(m.group(1))
    for text in (label, row):
        m = _YEAR.search(text)
        if m:
            return int(m.group(1))
    return None


def documents(p: Dict) -> List[Dict]:
    """The person's documents linked from their index page: [{"url", "year", "title"}]."""
    r = fetch_data._get(p["index"], headers=_UA, timeout=40)
    r.raise_for_status()
    page = r.text
    link = re.compile(p["link"], re.I)
    skip = re.compile(p["skip"], re.I) if p.get("skip") else None
    out, seen = [], set()
    for m in _A.finditer(page):
        href, label = html.unescape(m.group(1) or m.group(2) or "").strip(), _plain(m.group(3))
        if href.lower().startswith("javascript:"):  # javascript:openPDF('Title','url')
            u = re.search(r"""['"]((?:https?://|/)[^'"]+)['"]""", href)
            t = re.match(r"""javascript:\s*\w+\(\s*['"]([^'"]+)['"]""", href, re.I)
            if not u:
                continue
            label, href = (t.group(1).strip() if t else label), u.group(1)
        if not link.search(href):
            continue
        url = urljoin(p["index"], href)
        bare = url.split("?")[0].split("#")[0]
        row = _row(page, m.start(), m.end())
        if bare in seen or (skip and skip.search(" ".join([url, label, row]))):
            continue
        seen.add(bare)
        title = label if len(label) >= 4 and label.lower() not in _NO_TITLE else ""
        before = page[max(0, m.start() - 400):m.start()]
        before = before[before.rfind("</a>") + 1:]  # not the date of the link before
        out.append({"url": url, "year": _year(url, label, row, before), "title": title})
    return out


def _pdf_reader():
    try:
        from pypdf import PdfReader
        return PdfReader
    except ImportError:
        return None


def readable(url: str) -> bool:
    """A web page, or a PDF when pypdf is installed."""
    return ".pdf" not in urlsplit(url).path.lower() or _pdf_reader() is not None


def doc_text(url: str, follow: bool = True) -> str:
    """The document's text, single-spaced (at most _MAX_CHARS). Raises when it can't be read.
    A short web page that only points to the document as a PDF on the same site
    (Buffett's 1998-2003 letters: "presented in PDF format") is followed to it."""
    r = fetch_data._get(url, headers=_UA, timeout=60)
    r.raise_for_status()
    pdf = None
    if ".pdf" in urlsplit(url).path.lower() or r.content[:5] == b"%PDF-":
        reader = _pdf_reader()
        if reader is None:
            raise RuntimeError("pypdf is not installed (pip install pypdf)")
        text = " ".join(page.extract_text() or "" for page in reader(io.BytesIO(r.content)).pages)
    else:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(r.content, "html.parser")
        text = soup.get_text(" ")
        host = urlsplit(url).netloc
        pdf = next((u for u in (urljoin(url, a["href"]) for a in soup.find_all("a", href=True))
                    if urlsplit(u).netloc == host and urlsplit(u).path.lower().endswith(".pdf")), None)
    # NFKC: a PDF's ligatures ("ﬁ" -> "fi") match the quote's plain letters
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text.replace("\xad", ""))).strip()
    if len(text) < 3000:
        if follow and pdf:
            return doc_text(pdf, follow=False)
        raise RuntimeError("only {} characters".format(len(text)))
    return text[:_MAX_CHARS]


# --- stray English in Thai -----------------------------------------------------
_TH = "฀-๿"
_JOINERS = {"and": "และ", "or": "หรือ", "in": "ใน", "but": "แต่", "with": "กับ"}
_JOINER = re.compile(r"(?<=[{0}]) ?\b({1})\b ?(?=[{0}])".format(_TH, "|".join(_JOINERS)))
_STRAY = re.compile(r"(?<=[{0}]) ?\b(the|of|to|is|are|for|by|an?|that|this|from|on|at)\b ?(?=[{0}])"
                    .format(_TH))


def mend_thai(s: str, what: str = "line") -> str:
    """A Thai line with an English word slipped in between Thai words (the AI's
    "การคาด and เก็งกำไร"): a joining word becomes its Thai one, any other makes
    the line unusable (""). English inside names and titles isn't touched."""
    if not s or config.AI_SOCIAL_LANG.lower() != "thai":
        return s
    if _STRAY.search(s):
        print("[{}] {} dropped (an English word in the Thai): {}".format(WHO, what, s[:90]))
        return ""
    fixed = _JOINER.sub(lambda m: _JOINERS[m.group(1)], s)
    if fixed != s:
        print("[{}] {}: English word in the Thai mended: {}".format(WHO, what, fixed[:90]))
    return fixed


# --- word-for-word check -----------------------------------------------------
def _folded(s: str) -> Tuple[str, List[int]]:
    """s as lowercase letters and digits with single spaces between words, and
    for each of its characters the position in s it came from."""
    out, where, gap = [], [], True
    for i, c in enumerate(s):
        if c.isalnum():
            out.append(c.lower())
            where.append(i)
            gap = False
        elif not gap:
            out.append(" ")
            where.append(i)
            gap = True
    return "".join(out), where


def _letters(s: str) -> Tuple[str, List[int]]:
    """s as its lowercase letters and digits only (no spaces: text taken from a
    PDF can break or join words, "O ur gai n"), and where each came from in s."""
    where = [i for i, c in enumerate(s) if c.isalnum()]
    return "".join(s[i].lower() for i in where), where


def key(text: str) -> str:
    """A quote's key: its letters and digits, hashed (the same quote whatever its punctuation or spacing)."""
    return hashlib.sha1(_letters(text)[0].encode("utf-8")).hexdigest()[:16]


def _span(source: str, quote: str) -> Optional[Tuple[int, int]]:
    """Where `quote` is in the source, letter for letter (start, end), or None."""
    hay, where = _letters(source)
    needle = _letters(quote)[0]
    if len(needle) < 16:
        return None
    at = hay.find(needle)
    if at < 0:
        return None
    start, end = where[at], where[at + len(needle) - 1] + 1
    mark = end + len(source[end:end + 3]) - len(source[end:end + 3].lstrip())  # a PDF may put a space before it
    if mark < len(source) and source[mark] in ".!?;:":  # the sentence's own end mark
        end = mark + 1
    return start, end


def _respaced(text: str, quote: str) -> str:
    """`text` (the source's letters and punctuation) with its words broken where
    `quote` breaks them: mends a PDF's broken or joined words ("O ur gai n")."""
    breaks, n = set(), 0
    for w in _folded(quote)[0].split()[:-1]:
        n += len(w)
        breaks.add(n)
    out, gap, n = [], "", 0
    for c in text:
        if not c.isalnum():
            gap += c
            continue
        if n and n in breaks:  # a word starts here: keep the source's gap, or add a space
            out.append(re.sub(r"\s+", " ", gap) if gap else " ")
        elif n:  # inside a word: the source's spaces here are the PDF's
            out.append(re.sub(r"\s+", "", gap))
        out.append(c)
        gap, n = "", n + 1
    return "".join(out) + gap.strip()


def exact(source: str, quote: str) -> Optional[str]:
    """The source's own text of `quote` (found letter for letter), or None. Where
    the source's word spacing differs (a PDF's broken words), the quote's is used."""
    span = _span(source, quote)
    if span is None:
        return None
    text = re.sub(r"\s+", " ", source[span[0]:span[1]]).strip()
    text = re.sub(r" ([.,;:!?])", r"\1", text)  # "enemy ." / "example ," in PDF text
    if _folded(text)[0].strip() == _folded(quote)[0].strip():
        return text
    return _respaced(text, quote)


def quoted(source: str, passage: str) -> bool:
    """The passage has quotation marks in it or right around it in the source:
    then it may be someone else's words the author is quoting (Buffett quotes
    Graham, Munger, Keynes...), so it can't be credited to the author."""
    if any(c in passage for c in _QUOTE_MARKS):
        return True
    span = _span(source, passage)
    if span is None:
        return True  # can't tell: treat as quoted
    at, end = span
    around = source[max(0, at - 3):at] + source[end:end + 3]
    return any(c in around for c in _QUOTE_MARKS)


# --- what was posted ---------------------------------------------------------
def posted() -> Optional[List[Dict]]:
    """The quotes posted before (oldest first), or None when there is no memory
    (no Redis settings, or Redis can't be read)."""
    if not redis_store.is_configured():
        print("[{}] Upstash Redis not set: no memory of the quotes posted".format(WHO))
        return None
    try:
        got = redis_store.get_json(POSTED_KEY)
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; no memory of the quotes posted".format(WHO, exc))
        return None
    return got if isinstance(got, list) else []


def remember(q: Dict, day: date) -> None:
    """Add a posted quote to the memory (logged when it can't be saved)."""
    if not redis_store.is_configured():
        return
    try:
        got = redis_store.get_json(POSTED_KEY)
        got = got if isinstance(got, list) else []
        got.append({"key": key(q["en"]), "id": q["id"], "person": q.get("person") or "", "url": q.get("url") or "",
                    "en": q["en"][:200], "day": day.isoformat()})
        redis_store.set_json(POSTED_KEY, got[-_KEEP:])
        print("[{}] remembered as posted: {}".format(WHO, q["id"]))
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; this quote isn't remembered as posted".format(WHO, exc))


def is_posted(text: str, done: List[Dict]) -> bool:
    """`text` was posted before: the same quote, or one inside the other."""
    k, mine = key(text), _letters(text)[0]
    for d in done:
        if d.get("key") == k:
            return True
        theirs = _letters(d.get("en") or "")[0]
        if len(theirs) >= 32 and (theirs[:100] in mine or mine[:100] in theirs):
            return True
    return False


# --- a quote from a document -------------------------------------------------
def _reject(en: Optional[str], th: str, done: List[Dict], text: str) -> str:
    """Why a picked passage can't be used ("" when it can)."""
    if not en:
        return "not in the document word for word"
    if quoted(text, en):
        return "in quotation marks (may be someone else's words)"
    if re.search(r"\d", en):
        return "has digits"
    n = len(en.split())
    if not _MIN_WORDS <= n <= _MAX_WORDS + 5:
        return "{} words".format(n)
    if is_posted(en, done):
        return "posted before"
    if not (th and ai._lang_ok(th)):
        return "no usable Thai translation"
    return ""


def _source_lines(p: Dict, d: Dict) -> Tuple[str, str]:
    """(where, where_th): the document's kind, title (when shown) and year."""
    title = ' "{}"'.format(d["title"]) if p.get("titled") and d.get("title") else ""
    year = d.get("year")
    return ("{}{}{}".format(p["doc"], title, ", {}".format(year) if year else ""),
            "{}{}{}".format(p["doc_th"], title, " ปี {}".format(year) if year else ""))


def _from_doc(p: Dict, d: Dict, text: str, avoid: List[str], done: List[Dict]) -> Optional[Dict]:
    """One quote of this document, checked word for word, or None."""
    gkey = config.GEMINI_API_KEY
    if not gkey:
        print("[{}] GEMINI_API_KEY not set (needed to pick a quote from a document)".format(WHO))
        return None
    what = "".join([' "{}"'.format(d["title"]) if d.get("title") else "",
                    " ({})".format(d["year"]) if d.get("year") else ""])
    prompt = PICK_PROMPT.format(by=p["by"], doc=p["doc"], what=what, about=p["about"], least=_MIN_WORDS,
                                most=_MAX_WORDS, text=text, avoid="\n".join("- " + a for a in avoid) or "-",
                                studies="\n".join("- {}: {}".format(k, v) for k, v in STUDY_HINTS.items()))
    out, model = ai._ask(gkey, prompt)
    name = "{} {}".format(p["id"], d.get("year") or d["url"].rsplit("/", 1)[-1][:40])
    if not isinstance(out, dict):
        print("[{}] {}: no answer from the AI".format(WHO, name))
        return None
    picked = re.sub(r"\s+", " ", str(out.get("quote") or "")).strip()
    if not picked:
        print("[{}] {}: {} found no passage that fits".format(WHO, name, model))
        return None
    en = exact(text, picked)
    th = mend_thai(ai._social_line(out.get("th")), "Thai translation")
    why = _reject(en, th, done, text)
    if why:
        print("[{}] {}: {} rejected ({}): {}".format(WHO, name, model, why, picked[:100]))
        return None
    en = en[0].upper() + en[1:]  # a passage from mid-sentence starts with a capital
    study = str(out.get("study") or "").strip().lower()
    where, where_th = _source_lines(p, d)
    print("[{}] {}: picked by {}, found word for word: {}".format(WHO, name, model, en[:100]))
    return {"id": "{}-{}-{}".format(p["id"], d.get("year") or "x", key(en)[:6]), "person": p["id"],
            "by": p["by"], "by_th": p["by_th"], "en": en, "th": th, "where": where, "where_th": where_th,
            "url": d["url"], "verified": "Found word for word in the document by the code when it was picked.",
            "note": "{}. {}".format(p["about"], re.sub(r"\s+", " ", str(out.get("context") or "")).strip()).strip(),
            "study": study if study in STUDY_HINTS and study in pp.STUDIES else "", "checked": True,
            "from_doc": True}


# --- new documents -----------------------------------------------------------
def _doc_key(url: str) -> str:
    """A document's address without its query (Oaktree's ?sfvrsn=... changes with each upload)."""
    u = urlsplit(url)
    return u.netloc + u.path


def seen() -> Optional[Dict[str, Dict[str, str]]]:
    """When each document was first seen on its index, by person: {id: {doc: "YYYY-MM-DD"}}
    ("" = already there at the first look). None without Redis."""
    if not redis_store.is_configured():
        return None
    try:
        got = redis_store.get_json(SEEN_KEY)
    except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
        print("[{}] Redis: {}; new documents can't be told".format(WHO, exc))
        return None
    return got if isinstance(got, dict) else {}


def new_documents(listed: Dict[str, List[Dict]], known: Optional[Dict], day: date) -> Dict[str, List[Dict]]:
    """The documents that appeared on an index in the last _NEW_DAYS days, by person,
    newest first; records the ones seen for the first time in `known`. A person's
    first look only records what is there (the archive isn't new)."""
    new = {}
    if known is None:
        return new
    for pid, docs in listed.items():
        first_look = not isinstance(known.get(pid), dict)
        mine = {} if first_look else known[pid]
        for d in docs:
            mine.setdefault(_doc_key(d["url"]), "" if first_look else day.isoformat())
        known[pid] = mine
        recent = [d for d in docs if mine[_doc_key(d["url"])]
                  and 0 <= (day - date.fromisoformat(mine[_doc_key(d["url"])])).days <= _NEW_DAYS]
        if recent:
            new[pid] = sorted(recent, key=lambda d: (mine[_doc_key(d["url"])], d.get("year") or 0), reverse=True)
    return new


def by_chance(ps: List[Dict], done: List[Dict], day: date, new: Dict[str, List[Dict]]) -> List[Dict]:
    """The people in a random order (fixed by the day, so a dry run and the real run
    agree): anyone with a new document first, the person quoted last time last."""
    last = next((d.get("person") for d in reversed(done) if d.get("person")), None)
    ps = random.Random(day.toordinal()).sample(ps, len(ps))
    return sorted(ps, key=lambda p: (not new.get(p["id"]), p["id"] == last))


def from_people(day: date, done: List[Dict], avoid: List[str], person: Optional[str] = None,
                year: Optional[int] = None, tries: int = 3) -> Optional[Dict]:
    """A new quote from a role model's document: `person` (an id), or anyone, in
    the order of by_chance (the next when theirs can't be read or has nothing
    that fits); `year`: only that year's documents. A document new on its index
    goes first, then ones not quoted yet, in a random order fixed by the day.
    None after `tries` documents of each of 3 people."""
    ps = people()
    if person:
        ps = [p for p in ps if p["id"] == person]
        if not ps:
            print("[{}] no person {!r} in {}".format(WHO, person, config.QUOTE_PEOPLE_JSON.name))
            return None
    listed = {}
    for p in ps:  # every index, so a new document anywhere is seen
        try:
            listed[p["id"]] = [d for d in documents(p) if readable(d["url"])]
        except (requests.RequestException, re.error) as exc:
            print("[{}] {}: index can't be read ({})".format(WHO, p["id"], exc))
    used = {_doc_key(x.get("url") or "") for x in done}
    known = seen()
    new = new_documents(listed, known, day)
    new = {pid: [d for d in docs if _doc_key(d["url"]) not in used] for pid, docs in new.items()}
    new = {pid: docs for pid, docs in new.items() if docs}
    if known is not None:
        try:
            redis_store.set_json(SEEN_KEY, known)
        except (redis_store.RedisError, requests.RequestException, ValueError) as exc:
            print("[{}] Redis: {}; the documents seen aren't saved".format(WHO, exc))
    for pid, docs in new.items():
        print("[{}] {}: new on the index: {}".format(WHO, pid, ", ".join(d["url"].rsplit("/", 1)[-1][:50]
                                                                          for d in docs)))
    for p in by_chance([p for p in ps if p["id"] in listed], done, day, new)[:3]:
        docs = listed[p["id"]]
        if year:
            docs = [d for d in docs if d["year"] == year]
        fresh = [d for d in docs if _doc_key(d["url"]) not in used] or docs
        first = [d for d in new.get(p["id"], []) if d in fresh]
        rest = [d for d in fresh if d not in first]
        order = first + random.Random(day.toordinal()).sample(rest, len(rest))
        print("[{}] {}: {} documents ({} not quoted yet, {} new)".format(WHO, p["id"], len(docs), len(fresh),
                                                                        len(first)))
        for d in order[:tries]:
            try:
                text = doc_text(d["url"])
            except (requests.RequestException, RuntimeError, ValueError) as exc:
                print("[{}] {}: can't be read ({})".format(WHO, d["url"], exc))
                continue
            q = _from_doc(p, d, text, avoid, done)
            if q:
                return q
    return None
