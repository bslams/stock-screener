"""The weekly US market health check, posted to the Facebook Page and Threads every
Monday at 08:00 Thai time (before the week's US sessions and the Thai market's open).

Run by .github/workflows/health_post.yml (started by an Upstash QStash schedule),
whose next step tells the check as a short video (jobs/health_video.py: Reel,
Story, TikTok).

The check:
  - breadth: the share of S&P 500 stocks above their 200-day average
    (data/breadth.json): now, a week and a month ago, its 1-year low and high;
  - the S&P 500 (data/markets.json): the week's change, distance from its 52-week
    high and 200-day average, RSI, the VIX, P/E, P/BV and dividend yield (SPY);
  - single stocks (data/screener.json): how far each S&P 500 stock is below its
    own peak (weekly closes, the whole history): how many are near it / 20% and
    50% below, the median, by sector (the card's bars).
Every number is computed here. Gemini writes the hook, 3 points on what the
numbers show together and the question; a line with a number that isn't in the
data or an opinion word is dropped. Without Gemini the post has the numbers only.
Its date line: "🩺 <HEALTH_SERIES> | <date>": a day is posted once.

Data older than 4 days is not used (the daily 05:00 run failed): no check without
breadth.json and screener.json (exit 1, nothing posted).

Usage:
    python -m jobs.health_post --dry-run                     # only print it
    python -m jobs.health_post --date 2026-12-14 --dry-run   # as the run of that (Thai) day
"""
import argparse
import statistics
import sys
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from . import ai_news as ai, config, fb_post, post_card
from . import hashtags as ht
from . import outlook_post as op, stock_post as sp
from .proof_post import _NUM, _bars, _numbers_ok

WHO = "health_post"
_ICON = "\U0001fa7a"   # stethoscope: the date line
_SECTOR_TH = {  # the screener's (GICS) sector names in Thai
    "Information Technology": "เทคโนโลยี", "Health Care": "สุขภาพ", "Financials": "การเงิน",
    "Consumer Discretionary": "สินค้าฟุ่มเฟือย", "Consumer Staples": "สินค้าจำเป็น",
    "Industrials": "อุตสาหกรรม", "Energy": "พลังงาน", "Materials": "วัสดุ", "Utilities": "สาธารณูปโภค",
    "Real Estate": "อสังหาฯ", "Communication Services": "สื่อสาร",
}
_TH_BREADTH = "\U0001f4ca ความกว้างของตลาด"                        # "market breadth"
_TH_INDEX = "\U0001f4c8 ดัชนี S&P 500"                             # "the S&P 500 index"
_TH_STOCKS = "\U0001f3e2 หุ้นรายตัว: ห่างจากจุดสูงสุดเดิมแค่ไหน"        # "single stocks: how far below their peak"
_TH_POINTS = "\U0001f50d ตัวเลขบอกอะไร"                            # "what the numbers show"
_TH_METHOD = ("จุดสูงสุดเดิม: ราคาปิดรายสัปดาห์สูงสุดของหุ้นแต่ละตัวตลอดช่วงข้อมูล · "
              "เส้นเฉลี่ย 200 วัน: ค่าเฉลี่ยราคาปิด 200 วันทำการ")          # how the peak / the average are measured
_TH_SRC = "Yahoo Finance · คำนวณโดยเพจ"
_TH_MORE = "ตัวเลขทั้งหมด อยู่ในเธรดด้านล่าง"                          # "all numbers in the thread below"
_TH_MORE_AI = "ตัวเลขทั้งหมดและบทวิเคราะห์ อยู่ในเธรดด้านล่าง"             # "... and the analysis" (the AI points)
_TH_HEADLINE = "ตลาดหุ้นสหรัฐฯ สัปดาห์นี้ แข็งแรงแค่ไหน"                # the card's question: "how healthy is the US market"

HEALTH_PROMPT = """You write a weekly "market health check" post for Thai investors about the US
stock market, posted on Monday morning before the week's sessions. The numbers below were computed
by code and are correct. Return JSON with only the "social" key, written in {lang}:
{{"social": {{
  "hook": "first line, max ~14 words: the most notable level or change below, with its number",
  "subhook": "second line, max ~16 words: what this check looks at, in plain words",
  "points": ["3 items, 1-2 sentences each, max ~45 words: what two or more of the numbers below
              show TOGETHER (e.g. the index near its high while fewer stocks are above their
              200-day average; how this week compares with a week or a month ago, and with the
              1-year range). Describe only: higher / lower, more / fewer, wider / narrower."],
  "question": "one specific question that is easy to answer in a few words, about the reader's own
               view or experience; not about buying or selling",
  "hashtags": ["2 or 3 hashtags in {lang} that people search or follow for this post's subject: the name of the person, central bank, asset, index, market or event in it (e.g. #ธนาคารกลางสหรัฐ #อัตราดอกเบี้ย #ทองคำ #วอร์เรนบัฟเฟตต์ #หุ้นอเมริกา), never a made-up phrase; no spaces"],
  "hashtags_en": ["1 or 2 English hashtags of the same subject, the names people search (e.g. #Fed #Gold #WarrenBuffett #SP500); no spaces"]
}}}}
Facts only: no forecast of what happens next, no buy / sell / hold, no advice, no "opportunity",
no "should", no "strong" / "weak" judgements of the market. Numbers: only ones below, written the
same way (same rounding, same sign). Keep index names in English (S&P 500, VIX); no emoji.

DATA:
{data}
"""



# --- market health check ---------------------------------------------------------
def _pc(v, nd: int = 1, sign: bool = True) -> str:
    return ("{:+.%df}%%" % nd if sign else "{:.%df}%%" % nd).format(v)


def _th_short(d: date) -> str:
    return "{} {} {}".format(d.day, ai._TH_MONTHS[d.month - 1], (d.year + 543) % 100)


def _at_or_before(series: List[Dict], day: date) -> Optional[Dict]:
    got = None
    for p in series:
        if p["date"] <= day:
            got = p
    return got


def health_data() -> Optional[Dict]:
    """Every number of the health check, or None when breadth.json or screener.json
    is missing or stale."""
    breadth, screener = op._fresh(config.BREADTH_JSON), op._fresh(config.SCREENER_JSON)
    if not breadth or not screener:
        return None
    series = []
    for p in breadth.get("series") or []:
        try:
            series.append({"date": date.fromisoformat(p["date"]), "pct": float(p["pct"])})
        except (KeyError, TypeError, ValueError):
            continue
    if len(series) < 30:
        print("[{}] breadth.json has {} days only".format(WHO, len(series)))
        return None
    now = series[-1]
    year = [p for p in series if p["date"] > now["date"] - timedelta(days=365)]
    lo, hi = min(year, key=lambda p: p["pct"]), max(year, key=lambda p: p["pct"])
    b = {"now": now, "week": _at_or_before(series, now["date"] - timedelta(days=7)),
         "month": _at_or_before(series, now["date"] - timedelta(days=30)), "lo": lo, "hi": hi,
         "symbols": breadth.get("symbols")}

    rows = [r for r in screener.get("all") or [] if isinstance(r.get("drawdown_pct"), (int, float))]
    dd = [float(r["drawdown_pct"]) for r in rows]
    by_sector: Dict[str, List[float]] = {}
    for r in rows:
        by_sector.setdefault(r.get("sector") or "", []).append(float(r["drawdown_pct"]))
    sectors = sorted(((s, statistics.median(v), len(v)) for s, v in by_sector.items() if s and len(v) >= 5),
                     key=lambda x: x[1])
    s = {"n": len(dd), "near": sum(1 for x in dd if x <= 10), "deep": sum(1 for x in dd if x >= 20),
         "half": sum(1 for x in dd if x >= 50), "median": statistics.median(dd) if dd else None,
         "sectors": sectors}

    markets = op._fresh(config.MARKETS_JSON) or {}
    mk = {r.get("key"): r for r in markets.get("markets") or []}
    return {"breadth": b, "stocks": s, "us": mk.get("us") or {}, "vix": mk.get("vix") or {},
            "as_of": now["date"]}


def health_lines(h: Dict) -> Dict[str, List[str]]:
    """The health check's numbers as Thai lines, by section (all written by code)."""
    b, s, us, vix = h["breadth"], h["stocks"], h["us"], h["vix"]
    br = ["• หุ้นใน S&P 500 ที่ราคาอยู่เหนือเส้นเฉลี่ย 200 วัน {} ({})".format(   # "S&P 500 stocks above the 200-day average"
        _pc(b["now"]["pct"], sign=False), _th_short(b["now"]["date"]))]
    past = [("1 สัปดาห์ก่อน", b["week"]), ("1 เดือนก่อน", b["month"])]                      # "a week / a month ago"
    if any(p for _, p in past):
        br.append("• " + " · ".join("{} {}".format(t, _pc(p["pct"], sign=False)) for t, p in past if p))
    br.append("• ช่วง 1 ปี: ต่ำสุด {} ({}) · สูงสุด {} ({})".format(                          # "1-year low / high"
        _pc(b["lo"]["pct"], sign=False), _th_short(b["lo"]["date"]), _pc(b["hi"]["pct"], sign=False),
        _th_short(b["hi"]["date"])))

    ix = []
    if isinstance(us.get("close"), (int, float)):
        parts = ["ปิด {:,.2f}".format(us["close"])]
        if isinstance(us.get("wow_pct"), (int, float)):
            parts.append("1 สัปดาห์ {}".format(_pc(us["wow_pct"], 2)))
        ix.append("• " + " · ".join(parts))
        parts = []
        if isinstance(us.get("from_52w_high_pct"), (int, float)):
            parts.append("ห่างจุดสูงสุด 52 สัปดาห์ {}".format(_pc(us["from_52w_high_pct"])))
        if isinstance(us.get("vs_ema200_pct"), (int, float)):
            # markets.json: the 200-day EMA, or Yahoo's simple average when it says so (ma_basis)
            ma = "เส้นเฉลี่ย 200 วัน" if us.get("ma_basis") else "เส้น EMA 200 วัน"
            parts.append("{}{} {}".format("เหนือ" if us["vs_ema200_pct"] >= 0 else "ใต้", ma,
                                          _pc(us["vs_ema200_pct"])))
        if isinstance(us.get("rsi"), (int, float)):
            parts.append("RSI {:.0f}".format(us["rsi"]))
        if parts:
            ix.append("• " + " · ".join(parts))
    if isinstance(vix.get("close"), (int, float)):
        ix.append("• VIX (ดัชนีความกลัว) {:.2f}{}".format(vix["close"], " (1 สัปดาห์ {})".format(
            _pc(vix["wow_pct"])) if isinstance(vix.get("wow_pct"), (int, float)) else ""))
    val = us.get("valuation") or {}
    vp = [("P/E", val.get("pe"), " เท่า"), ("P/BV", val.get("pb"), " เท่า"), ("ปันผล", val.get("div_yield"), "%")]
    vp = ["{} {:.2f}{}".format(n, v, u) for n, v, u in vp if isinstance(v, (int, float))]
    if vp:
        ix.append("• มูลค่า (กองทุน {}): {}".format(val.get("source") or "SPY", " · ".join(vp)))

    n = s["n"]
    st = ["• ห่างจุดสูงสุดเดิมไม่เกิน 10%: {} จาก {} ตัว ({})".format(s["near"], n, _pc(s["near"] / n * 100, 0, False)),
          "• ต่ำกว่าจุดสูงสุดเดิม 20% ขึ้นไป: {} ตัว ({})".format(s["deep"], _pc(s["deep"] / n * 100, 0, False)),
          "• ต่ำกว่าจุดสูงสุดเดิม 50% ขึ้นไป: {} ตัว ({})".format(s["half"], _pc(s["half"] / n * 100, 0, False))]
    if s["median"] is not None:
        st.append("• หุ้นตัวกลาง (ค่ามัธยฐาน) ต่ำกว่าจุดสูงสุดเดิม {}".format(_pc(s["median"], sign=False)))
    if len(s["sectors"]) >= 2:
        a, z = s["sectors"][0], s["sectors"][-1]
        st.append("• กลุ่มที่ใกล้จุดสูงสุดเดิมที่สุด: {} (มัธยฐาน -{}) · ไกลที่สุด: {} (-{})".format(
            _SECTOR_TH.get(a[0], a[0]), _pc(a[1], sign=False), _SECTOR_TH.get(z[0], z[0]), _pc(z[1], sign=False)))
    return {"breadth": br, "index": ix, "stocks": st}


def _health_ai(lines: Dict[str, List[str]]) -> Dict:
    key = config.GEMINI_API_KEY
    if not key:
        print("[{}] GEMINI_API_KEY not set; numbers only".format(WHO))
        return {}
    data = "\n".join(lines["breadth"] + lines["index"] + lines["stocks"])
    allowed = set(_NUM.findall(data)) | {"200", "52"}
    out, model = ai._ask(key, HEALTH_PROMPT.format(lang=config.AI_SOCIAL_LANG, data=data))
    raw = out.get("social", out) if isinstance(out, dict) else None
    if not isinstance(raw, dict):
        print("[{}] AI: no answer; numbers only".format(WHO))
        return {}

    def line(x, what):
        x = ai._social_line(x)
        if x and (not _numbers_ok(x, allowed) or sp._OPINION.search(x) or not ai._lang_ok(x)):
            print("[{}] AI {} dropped (a number not in the data, an opinion word, or not Thai): {}".format(
                WHO, what, x[:90]))
            return ""
        return x
    return {"hook": line(raw.get("hook"), "hook"), "subhook": line(raw.get("subhook"), "subhook"),
            "points": [p for p in (line(x, "point") for x in (raw.get("points") or [])[:3]) if p],
            "question": line(raw.get("question"), "question"), "hashtags": raw.get("hashtags") or [],
            "hashtags_en": raw.get("hashtags_en") or [], "model": model}


def health_line(day: date) -> str:
    return "{} {} | {}".format(_ICON, config.HEALTH_SERIES, ai.th_date(day))


def health_card(day: date, h: Dict, hook: str) -> Optional[object]:
    b, s, us, vix = h["breadth"], h["stocks"], h["us"], h["vix"]
    tiles = []
    if isinstance(us.get("from_52w_high_pct"), (int, float)):
        tiles.append(("S&P 500 จากจุดสูงสุด 1 ปี", _pc(us["from_52w_high_pct"])))
    if isinstance(vix.get("close"), (int, float)):
        tiles.append(("VIX ดัชนีความกลัว", "{:.2f}".format(vix["close"])))
    pe = (us.get("valuation") or {}).get("pe")
    if isinstance(pe, (int, float)):
        tiles.append(("P/E ของ S&P 500", "{:.1f} เท่า".format(pe)))
    week = " (1 สัปดาห์ก่อน {})".format(_pc(b["week"]["pct"], sign=False)) if b["week"] else ""
    bars = _bars((_SECTOR_TH.get(sec, sec), -med, "-" + _pc(med, sign=False), False) for sec, med, _ in s["sectors"])
    take = "ต่ำกว่าจุดสูงสุดเดิม 20% ขึ้นไป *{} จาก {} ตัว* · ห่างไม่เกิน 10% {} ตัว".format(s["deep"], s["n"], s["near"])
    return post_card.study_card(config.HEALTH_SERIES, ai.th_date(day), hook or _TH_HEADLINE,
                                _pc(b["now"]["pct"], sign=False),
                                "ของหุ้นใน S&P 500 อยู่เหนือเส้นเฉลี่ย 200 วัน" + week, tiles,
                                "ค่ามัธยฐาน: หุ้นแต่ละกลุ่มต่ำกว่าจุดสูงสุดเดิม", bars,
                                "{}: {}".format(ai._TH_SOURCES, _TH_SRC), take=take)


def build_health(day: date, h: Dict, with_ai: bool = True) -> Dict:
    lines = health_lines(h)
    got = _health_ai(lines) if with_ai else {}
    b = h["breadth"]
    hook = got.get("hook") or "หุ้นใน S&P 500 {} อยู่เหนือเส้นเฉลี่ย 200 วัน".format(_pc(b["now"]["pct"], sign=False))
    line = health_line(day)
    tags = ht.pick(config.HEALTH_TAGS, got.get("hashtags"), got.get("hashtags_en"))
    sections = [(_TH_BREADTH, lines["breadth"]), (_TH_INDEX, lines["index"]), (_TH_STOCKS, lines["stocks"])]
    if got.get("points"):
        sections.append((_TH_POINTS, ["{} {}".format(ai._NUM_EMOJI[i], p) for i, p in enumerate(got["points"])]))
    src = "\U0001f4f0 {}: {} (ข้อมูลถึง {})".format(ai._TH_SOURCES, _TH_SRC, _th_short(h["as_of"]))
    end = ["ℹ️ " + _TH_METHOD]
    if got.get("question"):
        end.append("\U0001f4ac " + got["question"])

    fb = [_ICON + " " + hook] + ([got["subhook"]] if got.get("subhook") else []) + [ai._SEP, line]
    for title, rows in sections:
        if rows:
            fb += [ai._SEP, title] + rows
    fb += [ai._SEP] + end + [ai._SEP, "\U0001f514 " + ai._TH_FOLLOW, "⚠️ " + op._TH_DISCLAIMER, src,
                             ai._SEP, " ".join(tags)]

    topic = ai.topic_tag(config.PROOF_THREADS_TOPIC)   # "investing knowledge"
    head = [_ICON + " " + hook] + ([got["subhook"]] if got.get("subhook") else []) + ["", line, ""]
    tail = ["", "\U0001f447 " + (_TH_MORE_AI if got.get("points") else _TH_MORE)] + ht.lead(got.get("hashtags"), topic, tags)
    first = list(lines["breadth"])
    while first and ai._tlen("\n".join(head + first + tail)) > ai._THREADS_MAX:
        first.pop()
    main = ai._cut("\n".join(head + first + tail), ai._THREADS_MAX)
    blocks = [ai._cut("\n".join([t] + r), ai._THREADS_MAX) for t, r in sections[1:] if r]
    if lines["breadth"][len(first):]:
        blocks.insert(0, "\n".join(lines["breadth"][len(first):]))
    last = "\n".join(end + ["", "\U0001f514 " + ai._TH_OUTRO, "⚠️ " + op._TH_DISCLAIMER, src])
    blocks.append(ai.tag_line(ai._cut(last, ai._THREADS_MAX), ([topic] if topic else []) + tags))
    image = health_card(day, h, got.get("hook") or "")
    return {"facebook": "\n".join(fb), "threads": [main] + ai.pack_replies(blocks), "line": line,
            "model": got.get("model"), "image": image}


def health_post(day: date, args) -> int:
    line = health_line(day)
    todo, failed = [], False
    if not args.dry_run:
        todo, failed = fb_post.platforms(args.force, line, day)
        if not todo:
            print("[{}] nothing to post".format(WHO))
            return 1 if failed else 0
    h = health_data()
    if not h:
        print("[{}] no health check: breadth.json / screener.json missing or stale; nothing posted".format(WHO))
        return 1
    post = build_health(day, h, with_ai=not args.no_ai)
    print("[{}] health check written by {} | image: {}".format(WHO, post["model"] or "no AI",
                                                              post["image"] or "none"))
    if args.dry_run:
        fb_post.show(post["facebook"], post["threads"], "dry run; this would be posted")
        return 0
    return 1 if fb_post.publish(todo, post["facebook"], post["threads"], post["model"],
                                image=post["image"]) or failed else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", help="the run's day (Thai date, YYYY-MM-DD); default: today")
    ap.add_argument("--dry-run", action="store_true", help="only print the post")
    ap.add_argument("--force", action="store_true", help="post even if it is already up")
    ap.add_argument("--no-ai", action="store_true", help="numbers only (no Gemini)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    day = date.fromisoformat(args.date) if args.date else datetime.now(op.TH_TZ).date()
    print("[{}] {}".format(WHO, day))
    return health_post(day, args)


if __name__ == "__main__":
    sys.exit(main())
