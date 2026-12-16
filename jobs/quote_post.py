"""Explain one investor quote and post it to the Facebook Page and to Threads.

Run by .github/workflows/quote_post.yml: every Wednesday and Saturday at 11:45 Thai time (an
Upstash QStash schedule) the week's quote, or on demand (Actions -> Quote Post
-> Run workflow) the quote given. Locally:
    python -m jobs.quote_post --dry-run                                  # the week's quote
    python -m jobs.quote_post --quote buffett-fearful-1986 --dry-run     # a quote of the list, by id
    python -m jobs.quote_post --quote "buffett greedy" --dry-run         # ... or by search words
    python -m jobs.quote_post --source people --dry-run                  # a new quote from a role model
    python -m jobs.quote_post --person marks --dry-run                   # ... from Howard Marks's memos
    python -m jobs.quote_post --person buffett --year 1986 --dry-run     # ... from Buffett's 1986 letter
    python -m jobs.quote_post --list                                     # the list and what was posted
    python -m jobs.quote_post --dry-run --save-parts parts.json          # ... and the pieces for its video

Where the quotes come from (an AI can't be trusted with quotes: it misquotes
and misattributes, so every quote is checked against its original):
  - the list, jobs/quotes.json: each with its exact wording, the Thai
    translation, who said it and where, a link to the original (url), how it
    was checked, notes on its context and (optional) a jobs/proof_post.py study
    whose real numbers back it. Only entries with "checked": true are posted;
  - role models' own writing, jobs/quote_people.json (Buffett's shareholder
    letters, Howard Marks's memos, John Bogle's speeches, Prem Watsa's
    letters; jobs/quote_source.py): Gemini picks a passage of one document,
    and the code posts it only when it finds it there word for word.
No quote is posted twice: each one posted is remembered in Upstash Redis. The
week's quote is always a new one from the role models' writing: a document
new on its index first (a new memo or letter), else a random person (not the
one quoted last time) and a random document of theirs not quoted yet; the
list's next checked quote only when nothing fits that week. --source list /
people takes only one. Without Redis settings nothing is remembered: the
list's checked quotes are then taken in turn by week, and no quotes from documents. --quote
takes a checked entry of the list by its id or by search words (who said it,
words of the quote); --person (and --year) a new quote from that person.

The post opens with the series line and the quote (no hook). Gemini writes
what the quote means, its context, the key points, a caveat and how to apply
it; a line with a number that isn't in the quote's entry (or its study) is
dropped. With a study, the post adds that study's real
numbers (its question, answer and top results) and the card shows its headline
number. Without Gemini nothing is posted (a quote alone isn't a post).

The series line "🗣️ <QUOTE_SERIES>" (no date) is the post's first line; a post
with it made on the same Thai day is a repeat (--force posts a second one that day).
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from . import ai_news as ai, config, fb_post, post_card
from . import hashtags as ht
from . import outlook_post as op
from . import proof_post as pp
from . import quote_source as qs

WHO = "quote_post"
_ICON = "\U0001f5e3️"  # speaking head: the series line
_ROTATION_START = date(2026, 12, 5)  # a Saturday: turn 0 of the rotation (without Redis)
_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_STOP = set("""a an and are as at be but by do does don't for from has have he her his i if in is it its
me my not of on or our she so than that the their them then there they this to was we were what when which
who will with you your""".split())

_TH_MEANING = "\U0001f4d6 ความหมาย"                    # "what it means"
_TH_CONTEXT = "\U0001f570️ ที่มาและบริบท"              # "where it comes from"
_TH_POINTS = "\U0001f50e ประเด็นสำคัญ"                  # "key points"
_TH_DATA = "\U0001f4ca ข้อมูลจริงว่าอย่างไร"              # "what the real data says"
_TH_DATA_CARD = "ข้อมูลจริง"                              # "real data" (on the card)
_TH_CAVEAT = "⚖️ ข้อควรระวัง"                         # "be careful"
_TH_APPLY = "\U0001f4a1 นำไปใช้อย่างไร"                  # "how to use it"
_TH_FOLLOW = "ติดตามเพจไว้ ทุกสัปดาห์เราหยิบคำคมของนักลงทุนระดับโลกมาอธิบายให้ฟัง"  # no weekday: the schedule may change
_TH_MORE = "ความหมาย ที่มา และวิธีนำไปใช้ อยู่ในเธรดด้านล่าง"   # "meaning, context, how to use it: in the thread"
_TH_SAID = "คำกล่าวของ {}"                              # "words of {}" (a source line without a source)
_TH_NUMBERS = "ตัวเลข"                                   # "the numbers"


# --- the quotes ----------------------------------------------------------------
def load(path: Optional[Path] = None) -> List[Dict]:
    """The quotes of jobs/quotes.json that have every field they need."""
    raw = json.loads(Path(path or config.QUOTES_JSON).read_text(encoding="utf-8"))
    out, seen = [], set()
    for q in raw.get("quotes") or []:
        q = {k: v.strip() if isinstance(v, str) else v for k, v in q.items()}
        missing = [k for k in ("id", "by", "by_th", "en", "th") if not q.get(k)]
        if missing or not _ID.match(q["id"]) or q["id"] in seen:
            print("[{}] quote {!r} skipped: {}".format(WHO, q.get("id"), "missing " + ", ".join(missing)
                                                       if missing else "bad or repeated id"))
            continue
        if q.get("study") and q["study"] not in pp.STUDIES:
            print("[{}] quote {}: no study {!r}; posted without data".format(WHO, q["id"], q["study"]))
            q["study"] = ""
        seen.add(q["id"])
        out.append(q)
    return out


def turn_index(day: date) -> int:
    """Half weeks from the rotation's first Saturday: a turn for each of two posts
    a week (Saturday 0, Wednesday 1, the next Saturday 2...)."""
    return (day - _ROTATION_START).days * 2 // 7


def weekly(quotes: List[Dict], day: date) -> Optional[Dict]:
    """The day's quote without the memory of what was posted: the checked ones in turn."""
    ok = [q for q in quotes if q.get("checked")]
    return ok[turn_index(day) % len(ok)] if ok else None


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9']+|[฀-๿]+", text.lower().replace("’", "'"))
            if len(w) > 1 and w not in _STOP}


def find(quotes: List[Dict], text: str) -> Optional[Dict]:
    """The quote whose id is `text`, else the one that has most of its words
    (who said it, the quote's words; all of 1-2 words, else 3 in 5), or None."""
    t = text.strip().lower()
    for q in quotes:
        if q["id"] == t:
            return q
    terms = _words(t)
    if not terms:
        return None

    def score(q):
        return len(terms & _words(" ".join([q["id"].replace("-", " "), q["by"], q["by_th"], q["en"], q["th"]])))

    def in_id(q):  # a tie goes to the quote whose id has more of the words
        return len(terms & _words(q["id"].replace("-", " ")))
    best = max(quotes, key=lambda q: (score(q), in_id(q), bool(q.get("checked"))))
    need = len(terms) if len(terms) <= 2 else max(2, -(-3 * len(terms) // 5))
    return best if score(best) >= need else None


# --- the data behind it ------------------------------------------------------
def study(q: Dict, day: date) -> Optional[Dict]:
    """The quote's study (real numbers), or None."""
    key = q.get("study")
    if not key:
        return None
    st = pp.make_study(key, pp.Market(day), fallback=False)
    print("[{}] study {}: {}".format(WHO, key, "ok" if st else "failed; posted without data"))
    return st


def data_lines(st: Optional[Dict]) -> List[str]:
    """What the AI and the post get of the study: its question, answer and top results."""
    if not st:
        return []
    return ["Question: " + st["question"], "Answer: " + st["answer"]] + st["results"][:5]


# --- AI ------------------------------------------------------------------------
QUOTE_PROMPT = """You write a social media post for Thai investors who like to learn in depth: one famous investor
quote, explained. Tone: calm, warm and clear, like a well-read mentor explaining an idea in plain Thai.
Return JSON with only the "social" key, written in {lang} in the "social" style:
{{"social": {{
  "meaning": "2-3 sentences: what the quote means in plain words; explain any image or term in it",
  "context": "2-3 sentences: who said it and in what situation, using only WHO, SOURCE and NOTE below and
              well-known facts about the person",
  "points": ["3 or 4 key points, each 1-2 sentences (max ~40 words): the reasoning behind the quote, why it
              works, what it asks of the investor; each about something different"],
  "data": "only when DATA is given (else an empty string): 2 sentences. First say plainly whether the real
           numbers support the quote, support it only in part, or don't; then why, citing one or two of the
           numbers exactly. Be honest: when the numbers cut against a simple reading of the quote, say so and
           what that teaches. Don't just restate the numbers",
  "caveat": "2 sentences: how the quote is often misread or misused, or when it does not apply",
  "apply": "2-3 sentences: how an ordinary investor can use the idea (habits, process, mindset); no buy / sell
            advice, no named stocks, no market timing",
  "question": "one specific question that is easy to answer in a few words, about the reader's own experience
               with this idea; not about buying or selling",
  "hashtags": ["2 or 3 hashtags in {lang} that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]
}}}}
The post shows the quote (in Thai and the original) and who said it already: don't repeat the quote word for word.
Facts: only the facts below and well-known facts about the person; don't invent events, places, dates, books or
what the person "also said". Numbers: use only numbers that appear below, copied exactly as written (same
rounding, same sign); no other numbers or dates, no forecasts, no targets, no "buy" / "sell". Keep people's
names, company names and book titles as written below; no emoji in the texts.
Thai style: plain, standard written Thai, short sentences, one idea per sentence, no slang, no filler
("นั่นเอง", "ก็คือ"), no exaggeration. Call the person by the Thai name below. No numbers written as words
("หนึ่งปี", "สองเท่า", "ครึ่งหนึ่ง"). Check the spelling of every Thai word before answering.

QUOTE (original): {en}
QUOTE (Thai, as shown in the post): {th}
WHO: {by} ({by_th})
SOURCE: {where}
NOTE: {note}

DATA (real numbers computed from market history):
{data}
"""


def thai_name(text: str, q: Dict) -> str:
    """The person as the post names them (their Thai name), also where the AI
    wrote the English one: "Warren Buffett เขียน..." -> "วอร์เรน บัฟเฟตต์ เขียน..."."""
    text = re.sub(r"{}\s*\(\s*{}\s*\)".format(re.escape(q["by_th"]), re.escape(q["by"])), q["by_th"], text)
    text = re.sub(r"\(\s*{}\s*\)".format(re.escape(q["by"])), "", text)
    return re.sub(r" {2,}", " ", text.replace(q["by"], q["by_th"])).strip()


def ask_ai(q: Dict, st: Optional[Dict]) -> Optional[Dict]:
    """The AI's meaning, context, points, data line, caveat, how to apply
    it and question, or None (no key, or no usable answer in 2 attempts)."""
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set".format(WHO))
        return None
    data = data_lines(st)
    own = "\n".join([q["en"], q["th"], q.get("where") or "", q.get("where_th") or "", q.get("note") or ""] + data)
    allowed = set(pp._NUM.findall(own))
    prompt = QUOTE_PROMPT.format(
        lang=config.AI_SOCIAL_LANG, en=q["en"], th=q["th"], by=q["by"],
        by_th=q["by_th"], where=q.get("where") or "(only the person is known)", note=q.get("note") or "-",
        data="\n".join("- " + x for x in data) or "(none)")

    def line(s, what):
        s = qs.mend_thai(ai._social_line(s), what)
        if s and not pp._numbers_ok(s, allowed):
            print("[{}] {} dropped (a number not in the quote or its data): {}".format(WHO, what, s[:90]))
            return ""
        return thai_name(s, q) if s and ai._lang_ok(s) else ""
    best = None
    for attempt in (1, 2):
        out, model = ai._ask(key, prompt)
        raw = out.get("social", out) if isinstance(out, dict) else None
        if not isinstance(raw, dict):
            print("[{}] AI attempt {}: no answer".format(WHO, attempt))
            continue
        points = [p for p in (line(x, "point {}".format(i)) for i, x in enumerate(raw.get("points") or [], 1)
                              if isinstance(x, str)) if p]
        got = {"meaning": line(raw.get("meaning"), "meaning"),
               "context": line(raw.get("context"), "context"), "points": points[:4],
               "data": line(raw.get("data"), "data line") if st else "",
               "caveat": line(raw.get("caveat"), "caveat"), "apply": line(raw.get("apply"), "apply"),
               "question": line(raw.get("question"), "question"),
               "hashtags": raw.get("hashtags") or [], "hashtags_en": raw.get("hashtags_en") or [], "model": model}
        if not (got["meaning"] and len(points) >= 2):
            print("[{}] AI attempt {}: no usable meaning or points".format(WHO, attempt))
            continue
        if best is None or len(points) > len(best["points"]):
            best = got
        if len(points) >= 3:
            break
        print("[{}] AI attempt {}: only {} usable points".format(WHO, attempt, len(points)))
    return best


# --- post ----------------------------------------------------------------------
def series_line() -> str:
    """The series line (the post's first line); no date in it, so a repeat is a post
    with it made on the same Thai day."""
    return "{} {}".format(_ICON, config.QUOTE_SERIES)


def by_line(q: Dict) -> str:
    """"— Thai name (English name), source" (the source when there is one)."""
    return "— {} ({}){}".format(q["by_th"], q["by"], ", " + q["where_th"] if q.get("where_th") else "")


def source_line(q: Dict, st: Optional[Dict]) -> str:
    src = q.get("where_th") or _TH_SAID.format(q["by_th"])
    return "{}: {}{}".format(ai._TH_SOURCES, src, " · {}: {}".format(_TH_NUMBERS, st["source"]) if st else "")


def build_post(q: Dict, st: Optional[Dict], got: Dict) -> Dict:
    line = series_line()
    bullets = lambda xs: ["• " + x for x in xs]  # noqa: E731
    quote = ["❝ {} ❞".format(q["th"]), "\"{}\"".format(q["en"]), by_line(q)]
    data = []
    if st:
        data = ([_TH_DATA, "❓ " + st["question"], "✅ " + st["answer"]] + bullets(st["results"][:3])
                + ([got["data"]] if got.get("data") else []))
    src = source_line(q, st)
    tags = ht.pick(config.QUOTE_TAGS, got.get("hashtags"), got.get("hashtags_en"))
    parts = [[_TH_MEANING, got["meaning"]]]
    if got.get("context"):
        parts.append([_TH_CONTEXT, got["context"]])
    if got.get("points"):
        parts.append([_TH_POINTS] + bullets(got["points"]))
    if data:
        parts.append(data)
    if got.get("caveat"):
        parts.append([_TH_CAVEAT, got["caveat"]])
    if got.get("apply"):
        parts.append([_TH_APPLY, got["apply"]])

    fb = [line, ai._SEP] + quote  # opens with the series line and the quote (no hook)
    for p in parts:
        fb += [ai._SEP] + p
    if got.get("question"):
        fb += [ai._SEP, "\U0001f4ac " + got["question"]]
    fb += [ai._SEP, _TH_FOLLOW, "⚠️ " + op._TH_DISCLAIMER, src]
    if tags:
        fb += [ai._SEP, " ".join(tags)]

    # Threads: the series line and the quote in the main post, the rest in the replies
    topic = ai.topic_tag(config.QUOTE_THREADS_TOPIC)
    head = [line, ""]
    tail = ["", "\U0001f447 " + _TH_MORE] + ([topic] if topic else ht.lead(got.get("hashtags"), topic, tags))
    main = "\n".join(head + ["❝ {} ❞".format(q["th"]), "— " + q["by_th"]] + tail)
    if ai._tlen(main) > ai._THREADS_MAX:
        main = ai._cut("\n".join(head + tail), ai._THREADS_MAX)
    blocks = pp._chunks(["\"{}\"".format(q["en"]), by_line(q)])
    for p in parts:
        blocks += pp._chunks(p)
    last = "\n".join((["\U0001f4ac " + got["question"], ""] if got.get("question") else [])
                     + [_TH_FOLLOW, "⚠️ " + op._TH_DISCLAIMER, src])
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "model": got.get("model")}


def show_card(day: date, q: Dict, st: Optional[Dict]):
    """The card: the quote, who said it and where; with a study, its question and answer."""
    image = post_card.quote_card(config.QUOTE_SERIES, ai.th_date(day), q["th"], q["en"],
                                 "{} ({})".format(q["by_th"], q["by"]), q.get("where_th") or "",
                                 _TH_DATA_CARD, st["question"] if st else "", st["answer"] if st else "",
                                 "{}: {}".format(_TH_NUMBERS, st["source"]) if st else "")
    print("[{}] image: {}".format(WHO, image or "none (text only)"))
    return image


def next_listed(quotes: List[Dict], done: List[Dict]) -> Optional[Dict]:
    """The first checked quote of the list not posted yet, or None."""
    return next((q for q in quotes if q.get("checked") and not qs.is_posted(q["en"], done)), None)


def avoid_lines(quotes: List[Dict], done: List[Dict]) -> List[str]:
    """What a pick from a document must not repeat: the list's checked quotes and the last ones posted."""
    lines = [q["en"] for q in quotes if q.get("checked")] + [d.get("en") or "" for d in done[-60:]]
    return [x[:160] for x in dict.fromkeys(x for x in lines if x)]


def weekly_quote(quotes: List[Dict], day: date, done: Optional[List[Dict]], source: str) -> Optional[Dict]:
    """The week's quote. With the memory of what was posted: a new quote from a
    role model's writing (a new document first, else a random person), or the
    list's next quote not posted yet when none fits that week; `source` "list" /
    "people" takes only that one. Without the memory: the list's checked quotes
    in turn by week (documents would risk a repeat)."""
    if done is None:
        if source == "people":
            print("[{}] a quote from a document needs the memory of what was posted (Upstash Redis)".format(WHO))
            return None
        return weekly(quotes, day)
    if source == "list":
        return next_listed(quotes, done)
    q = qs.from_people(day, done, avoid_lines(quotes, done))
    if q or source == "people":
        return q
    print("[{}] no new quote from the role models' writing: the list's next quote".format(WHO))
    return next_listed(quotes, done)


def show_list(quotes: List[Dict], day: date) -> None:
    done = qs.posted()
    for q in quotes:
        mark = "✓" if q.get("checked") else "·"
        if done is not None and q.get("checked") and qs.is_posted(q["en"], done):
            mark = "x"
        print("{} {:<34} {:<20} {}".format(mark, q["id"], q.get("study") or "-", q["en"][:70]))
    print("\n✓ = to be posted, x = posted already, · = not checked against its source (never posted)")
    if done is None:
        print("No memory of what was posted: the checked quotes in turn. The coming Wednesdays and Saturdays:")
        days = [day + timedelta(days=i) for i in range(28)]
        for d in [d for d in days if d.weekday() in (2, 5)][:8]:  # the QStash schedule's days
            pick = weekly(quotes, d)
            print("  {} {}: {}".format(d, d.strftime("%a"), pick["id"] if pick else "-"))
        return
    left = sum(1 for q in quotes if q.get("checked") and not qs.is_posted(q["en"], done))
    print("{} quotes posted so far; {} of the list left (used when the role models' writing gives none); "
          "role models: {}".format(len(done), left, ", ".join(p["id"] for p in qs.people())))
    for d in done[-10:]:
        print("  {} {:<28} {}".format(d.get("day"), d.get("id"), (d.get("en") or "")[:60]))


def pick_quote(args, quotes: List[Dict], day: date, done: Optional[List[Dict]]) -> Optional[Dict]:
    """The quote to post (logged why when there is none)."""
    text = re.sub(r"\s+", " ", args.quote).strip()
    if args.person or args.year:
        if done is None:
            print("[{}] no memory of what was posted: a repeat isn't ruled out".format(WHO))
        return qs.from_people(day, done or [], avoid_lines(quotes, done or []),
                              person=args.person or ("buffett" if args.year else None), year=args.year)
    if not text:
        q = weekly_quote(quotes, day, done, args.source)
        print("[{}] the week's quote: {}".format(WHO, q["id"] if q else "none"))
        return q
    q = find(quotes, text)
    if not q:
        print("[{}] no quote of the list matches {!r}. See --list, or add the quote to {} with its "
              "source.".format(WHO, text, config.QUOTES_JSON.name))
        return None
    if not q.get("checked"):
        print("[{}] {} isn't checked against its source yet. Check its wording and source, then set "
              "\"checked\": true in {}.".format(WHO, q["id"], config.QUOTES_JSON.name))
        return None
    if done and qs.is_posted(q["en"], done) and not args.force:
        print("[{}] {} was posted before (use --force to post it again)".format(WHO, q["id"]))
        return None
    print("[{}] quote of the list: {}".format(WHO, q["id"]))
    return q


def save_parts(path: str, day: date, q: Dict, st: Optional[Dict], got: Dict) -> None:
    """The post's pieces for its video (jobs/quote_video.py): the quote, who said it
    and where, and the AI's checked lines (meaning, points, how to apply it), with
    the study's question and answer when there is one."""
    parts = {"day": day.isoformat(), "model": got.get("model"),
             "quote": {k: q.get(k) or "" for k in ("id", "by", "by_th", "en", "th", "where_th", "url")},
             "meaning": got.get("meaning") or "", "points": got.get("points") or [],
             "apply": got.get("apply") or "", "hashtags": got.get("hashtags") or [],
             "hashtags_en": got.get("hashtags_en") or [],
             "study": {k: st.get(k) or "" for k in ("question", "answer", "source")} if st else None}
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(parts, f, ensure_ascii=False)
    except OSError as exc:
        print("[{}] can't save the pieces for the video: {}".format(WHO, exc))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quote", default="", help="a checked quote of the list (its id or search words); "
                                                "empty: the week's quote")
    ap.add_argument("--source", choices=["auto", "list", "people"], default="auto",
                    help="the week's quote from: auto (role models' writing, the list when none fits), "
                         "list, people")
    ap.add_argument("--person", help="a new quote from this role model (an id of quote_people.json, e.g. marks)")
    ap.add_argument("--year", type=int, help="with --person: only that year's documents (alone: Buffett's letter)")
    ap.add_argument("--study", choices=sorted(pp.STUDIES), help="back the quote with this study's numbers")
    ap.add_argument("--no-data", action="store_true", help="leave out the quote's study")
    ap.add_argument("--dry-run", action="store_true", help="only print the post (and make the card)")
    ap.add_argument("--force", action="store_true", help="post even if a quote post is up today (or this "
                                                         "quote was posted before)")
    ap.add_argument("--date", help="the day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--list", action="store_true", help="list the quotes and what was posted")
    ap.add_argument("--save-parts", metavar="FILE", help="also save the post's pieces for its video")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    quotes = load()
    if args.list:
        show_list(quotes, day)
        return 0

    todo, failed = [], False
    if not args.dry_run:  # before the letter and the AI: nothing to do when today's post is up
        todo, failed = fb_post.platforms(args.force, series_line(), day)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0
    q = pick_quote(args, quotes, day, qs.posted())
    if not q:
        print("[{}] no quote to post; nothing posted".format(WHO))
        return 1
    if args.study:
        q = dict(q, study=args.study)
    if args.no_data:
        q = dict(q, study="")

    st = study(q, day)
    got = ask_ai(q, st)
    if not got:
        print("[{}] the AI gave no usable explanation; nothing posted".format(WHO))
        return 1
    post = build_post(q, st, got)
    print("[{}] written by {}".format(WHO, post["model"]))
    if args.save_parts:
        save_parts(args.save_parts, day, q, st, got)
    image = show_card(day, q, st)
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    done = []
    bad = fb_post.publish(todo, post["facebook"], post["threads"], post["model"], image=image, done=done)
    if done:  # up on at least one platform: never picked again
        qs.remember(q, day)
    return 1 if bad or failed else 0


if __name__ == "__main__":
    sys.exit(main())
