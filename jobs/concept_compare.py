"""The worked comparison of an investing concept (jobs/concept_post.py): the calculation that is the point of
the post's example, done here, not by the AI, so every number in it is right and the post's number check lets
the AI quote it.

A concept of jobs/concepts.json opts in with "compare": {"kind": ..., <the kind's settings>}. Each kind returns
    {"kind", "th": [the Thai lines the post shows, step by step], "en": [the English lines the AI gets],
     "live": the numbers come from this week's markets (else a made-up example: no market data source),
     "show": the video slide: {"formula": [label, big], "bars": [{"name", "value", "num", "on"}],
                               "result": [label, big, sub], "note": str}}
or None when its numbers are missing (the post then falls back to the plain data lines).

The kinds (today's numbers in brackets):
  earnings_vs_bond  earnings yield 1 / P/E against a bond yield, the gap, the P/E at which they'd be equal
                    (S&P 500 4.16% vs 5.08%: -0.92 points; equal at P/E 19.69)
  fx_return         a foreign index's year in dollars and in baht, the currency's share, the other way round
                    ("view": "hedge" labels the two as hedged / unhedged) (+8.37% -> +15.14% in baht)
  vix_range         the VIX as the expected 1-month swing (VIX / sqrt 12) and the index's range; last week's
                    (18.38 -> +/-5.31%: 7,008 - 7,794)
  bond_duration     a 10-year par bond's duration and its price move for the week's and the year's yield
                    change, the week's move in months of interest (+23 bp -> about -1.79%)
  pe_compare        two indexes' P/E, how much more one costs per unit of profit, their earnings yields
  dividend_income   dividends per 100,000 baht of each index and a bond's interest, the yield if prices fell 10%
  pbv_compare       two indexes' P/BV, the ratio, the ROE each implies (P/BV / P/E)
  curve             the 10-year and 3-month yields, the gap, the shape (normal / flat / inverted), a year ago
  fees              a made-up 100,000 baht over 20 years at 7% with two fees, the gap at the end
"""
import math
from typing import Callable, Dict, Optional

_TH_BOND = {"us10y": "พันธบัตรสหรัฐฯ 10 ปี"}   # short names for the comparison
_TH_PP = "จุดเปอร์เซ็นต์"                        # "percentage points"
_TH_X = "เท่า"                                  # "times"


def num(v: float) -> str:
    """12.5, 4.16, 7,401 (the post's own number style)."""
    return "{:,.2f}".format(v).rstrip("0").rstrip(".") if abs(v) < 1000 else "{:,.0f}".format(v)


def sgn(v: float) -> str:
    """+8.37 / -0.92 / 0."""
    return ("+" if v > 0 else "") + num(v)


def _plus(v: float) -> str:
    """"+ 8.37%" / "- 6.25%": a term in a formula."""
    return "{} {}%".format("+" if v >= 0 else "-", num(abs(v)))


def _row(rows: Dict, key: str, field: str = "close") -> Optional[float]:
    v = (rows.get(key) or {}).get(field)
    return float(v) if isinstance(v, (int, float)) else None


def _val(vals: Dict, key: str, field: str) -> Optional[float]:
    v = (((vals.get(key) or [{}])[-1]) or {}).get(field)
    return float(v) if isinstance(v, (int, float)) and v > 0 else None


def _bar(name: str, value: str, n: float, on: bool = False) -> Dict:
    return {"name": name, "value": value, "num": n, "on": on}


# --- the kinds ----------------------------------------------------------------------------------
def earnings_vs_bond(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    pe, bond = _val(vals, spec["index"], "pe"), _row(rows, spec["bond"])
    if not pe or not bond or bond <= 0:
        return None
    ey, bond = round(100 / pe, 2), round(bond, 2)
    gap, even = round(ey - bond, 2), round(100 / bond, 2)
    stock, b = name(spec["index"]), _TH_BOND.get(spec["bond"], name(spec["bond"]))
    verdict = "พันธบัตรให้ผลตอบแทนสูงกว่ากำไรของหุ้น" if gap < 0 else "กำไรของหุ้นสูงกว่าผลตอบแทนพันธบัตร"
    th = ["Earnings Yield ของ {} = 1 ÷ P/E {} เท่า = {}%".format(stock, num(pe), num(ey)),
          "ผลตอบแทน{} = {}%".format(b, num(bond)),
          "ส่วนต่าง (Equity Risk Premium) = {}% - {}% = {} {}: {}".format(num(ey), num(bond), sgn(gap), _TH_PP,
                                                                          verdict),
          "P/E ที่ทำให้ Earnings Yield เท่ากับผลตอบแทน{} = 1 ÷ {}% = {} เท่า (ปัจจุบัน {} เท่า)".format(
              b, num(bond), num(even), num(pe))]
    en = ["Earnings yield of {} = 1 / P/E {} = {}%".format(stock, num(pe), num(ey)),
          "10-year US Treasury yield = {}%".format(num(bond)),
          "Gap (equity risk premium) = {}% - {}% = {} percentage points: {}".format(
              num(ey), num(bond), sgn(gap), "bonds pay more than stocks earn" if gap < 0
              else "stocks earn more than bonds pay"),
          "P/E at which the earnings yield would equal the bond yield = 1 / {}% = {}; the P/E now is {}".format(
              num(bond), num(even), num(pe)),
          "Per 100 dollars invested: the index's companies earn {} dollars a year; the bond pays {} dollars a "
          "year".format(num(ey), num(bond))]
    return {"th": th, "en": en, "show": {
        "formula": ["Earnings Yield = 1 ÷ P/E", "1 ÷ {} = {}%".format(num(pe), num(ey))],
        "bars": [_bar("Earnings Yield ของ " + stock, num(ey) + "%", ey, gap >= 0),
                 _bar("ผลตอบแทน" + b, num(bond) + "%", bond, gap < 0)],
        "result": ["ส่วนต่าง", "{} {}".format(sgn(gap), _TH_PP), verdict],
        "note": "P/E ที่ทำให้สองฝั่งเท่ากัน: {} เท่า (ปัจจุบัน {} เท่า)".format(num(even), num(pe))}}


def fx_return(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    r, f = _row(rows, spec["market"], "yoy_pct"), _row(rows, spec["fx"], "yoy_pct")
    if r is None or f is None:
        return None
    r, f = round(r, 2), round(f, 2)
    thb = round(((1 + r / 100) * (1 + f / 100) - 1) * 100, 2)
    part = round(thb - r, 2)
    other = round(((1 + r / 100) * (1 - f / 100) - 1) * 100, 2)
    idx, hedge = name(spec["market"]), spec.get("view") == "hedge"
    baht = "บาทอ่อนค่า" if f > 0 else "บาทแข็งค่า"
    flip = "บาทแข็งค่า" if f > 0 else "บาทอ่อนค่า"
    helps = "{}ช่วยเพิ่มผลตอบแทนเมื่อคิดเป็นเงินบาท".format(baht) if f > 0 else \
        "{}ทำให้ผลตอบแทนเมื่อคิดเป็นเงินบาทลดลง".format(baht)
    th = ["ผลตอบแทน {} รอบ 1 ปี ในสกุลดอลลาร์ = {}%".format(idx, sgn(r)),
          "ค่าเงินดอลลาร์เทียบบาท (USD/THB) รอบ 1 ปี = {}% ({})".format(sgn(f), baht),
          "ผลตอบแทนเมื่อคิดเป็นเงินบาท = (1 {}) × (1 {}) - 1 = {}%".format(_plus(r), _plus(f), sgn(thb)),
          "ส่วนที่มาจากค่าเงิน = {}% - {}% = {} {}".format(num(thb), num(r), sgn(part), _TH_PP)]
    en = ["{} over 1 year in dollars: {}%".format(idx, sgn(r)),
          "USD/THB over 1 year: {}% (the baht {})".format(sgn(f), "weakened" if f > 0 else "strengthened"),
          "The same investment in baht: (1 {}) x (1 {}) - 1 = {}%".format(_plus(r), _plus(f), sgn(thb)),
          "The currency's share: {}% - {}% = {} percentage points".format(num(thb), num(r), sgn(part)),
          "Had the baht moved {}% the other way: (1 {}) x (1 {}) - 1 = {}%".format(
              num(abs(f)), _plus(r), _plus(-f), sgn(other))]
    if hedge:
        th.append("กองทุนที่ป้องกันความเสี่ยงค่าเงิน: ได้ใกล้เคียง {}% ก่อนหักต้นทุนการป้องกัน, "
                  "กองทุนที่ไม่ป้องกัน: {}%".format(sgn(r), sgn(thb)))
        th.append("หาก{} {}% แทน: กองทุนที่ไม่ป้องกันได้ {}% ส่วนกองทุนที่ป้องกันยังได้ใกล้เคียง {}%".format(
            flip, num(abs(f)), sgn(other), sgn(r)))
        en.append("A fully hedged fund gets close to {}% before the hedging cost; an unhedged one {}%; had the "
                  "baht moved the other way, unhedged {}% and hedged still close to {}%".format(
                      sgn(r), sgn(thb), sgn(other), sgn(r)))
        names = ["ป้องกันค่าเงิน (ก่อนหักต้นทุน)", "ไม่ป้องกันค่าเงิน"]
    else:
        th.append("หาก{} {}% แทน: (1 {}) × (1 {}) - 1 = {}%".format(flip, num(abs(f)), _plus(r), _plus(-f),
                                                                     sgn(other)))
        names = ["{} ในสกุลดอลลาร์".format(idx), "คิดเป็นเงินบาท"]
    return {"th": th, "en": en, "show": {
        "formula": ["ผลตอบแทนในเงินบาท = (1 + ผลตอบแทนดอลลาร์) × (1 + ค่าเงิน) - 1",
                    "(1 {}) × (1 {}) - 1 = {}%".format(_plus(r), _plus(f), sgn(thb))],
        "bars": [_bar(names[0], sgn(r) + "%", r, part < 0), _bar(names[1], sgn(thb) + "%", thb, part >= 0)],
        "result": ["ส่วนที่มาจากค่าเงิน (รอบ 1 ปี)", "{} {}".format(sgn(part), _TH_PP), helps],
        "note": "หาก{} {}% แทน: {}{}%".format(flip, num(abs(f)), "ไม่ป้องกันได้ " if hedge else "", sgn(other))}}


def vix_range(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    v, px = _row(rows, spec["vix"]), _row(rows, spec["index"])
    if not v or not px:
        return None
    v = round(v, 2)
    m = round(v / math.sqrt(12), 2)
    lo, hi = px * (1 - m / 100), px * (1 + m / 100)
    idx = name(spec["index"])
    th = ["ดัชนีความผันผวน VIX = {}: ตลาดคาดว่า {} จะแกว่งราว ±{}% ใน 1 ปี".format(num(v), idx, num(v)),
          "แปลงเป็น 1 เดือน = {} ÷ √12 = ±{}%".format(num(v), num(m)),
          "{} ที่ {} จุด: ช่วงที่ตลาดคาดใน 1 เดือน = {} - {} จุด (ราว 68% ของกรณี)".format(
              idx, num(px), num(lo), num(hi))]
    en = ["VIX = {}: options price a swing of about +/-{}% over a year for {}".format(num(v), num(v), idx),
          "Over 1 month: {} / sqrt(12) = +/-{}%".format(num(v), num(m)),
          "{} at {}: the range priced for the next month is {} to {} (about 68% of outcomes)".format(
              idx, num(px), num(lo), num(hi))]
    bars = [_bar("สัปดาห์นี้ (VIX {})".format(num(v)), "±{}%".format(num(m)), m, True)]
    w = _row(rows, spec["vix"], "wow_pct")
    if w is not None and w > -100:
        prev = round(v / (1 + w / 100), 2)
        pm = round(prev / math.sqrt(12), 2)
        th.append("สัปดาห์ก่อน VIX อยู่ราว {}: ±{}% ต่อเดือน (VIX เปลี่ยนแปลง {}% ในรอบสัปดาห์)".format(
            num(prev), num(pm), sgn(round(w, 1))))
        en.append("Last week the VIX was about {} (+/-{}% a month); it moved {}% this week".format(
            num(prev), num(pm), sgn(round(w, 1))))
        bars.insert(0, _bar("สัปดาห์ก่อน (VIX {})".format(num(prev)), "±{}%".format(num(pm)), pm))
    return {"th": th, "en": en, "show": {
        "formula": ["การแกว่งที่ตลาดคาดใน 1 เดือน = VIX ÷ √12", "{} ÷ √12 = ±{}%".format(num(v), num(m))],
        "bars": bars,
        "result": ["ช่วงที่ตลาดคาดสำหรับ {} ใน 1 เดือน".format(idx), "{} - {}".format(num(lo), num(hi)),
                   "ราว 68% ของกรณีอยู่ในช่วงนี้"],
        "note": "{} ปัจจุบัน {} จุด".format(idx, num(px))}}


def bond_duration(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    y = _row(rows, spec["bond"])
    wk, yr = _row(rows, spec["bond"], "wow_bp"), _row(rows, spec["bond"], "yoy_bp")
    if not y or y <= 0 or wk is None:
        return None
    y = round(y, 2)
    i, n = y / 200, 20   # a 10-year bond paying its coupon twice a year, priced at par
    dur = round((1 + i) / i * (1 - (1 + i) ** -n) / 2 / (1 + i), 2)   # modified duration, in years
    b = _TH_BOND.get(spec["bond"], name(spec["bond"]))

    def move(bp):
        return round(-dur * bp / 100, 2)

    pw = move(wk)
    months = round(abs(pw) / y * 12, 1)
    th = ["{} ผลตอบแทน {}%: Duration (modified) ราว {} ปี".format(b, num(y), num(dur)),
          "ราคาเปลี่ยน ≈ -Duration × ผลตอบแทนที่เปลี่ยน",
          "รอบสัปดาห์ ({:+d} bp): -{} × {}% ≈ {}%".format(int(wk), num(dur), num(wk / 100), sgn(pw))]
    en = ["{} yield {}%: modified duration about {} years (a 10-year bond at par)".format(b, num(y), num(dur)),
          "Price change = -duration x yield change",
          "This week ({:+d} bp): -{} x {}% = about {}%".format(int(wk), num(dur), num(wk / 100), sgn(pw))]
    bars = [_bar("รอบสัปดาห์ ({:+d} bp)".format(int(wk)), sgn(pw) + "%", pw, True)]
    if yr is not None:
        py = move(yr)
        th.append("รอบ 1 ปี ({:+d} bp): -{} × {}% ≈ {}%".format(int(yr), num(dur), num(yr / 100), sgn(py)))
        en.append("Over 1 year ({:+d} bp): -{} x {}% = about {}%".format(int(yr), num(dur), num(yr / 100), sgn(py)))
        bars.append(_bar("รอบ 1 ปี ({:+d} bp)".format(int(yr)), sgn(py) + "%", py))
    if pw:
        word = "ลดลง" if pw < 0 else "เพิ่มขึ้น"
        th.append("ราคาที่{}ในสัปดาห์นี้ {}% เท่ากับดอกเบี้ยรับราว {} เดือน (ดอกเบี้ย {}% ต่อปี)".format(
            word, num(abs(pw)), num(months), num(y)))
        en.append("This week's price move of {}% equals about {} months of interest at {}% a year".format(
            num(abs(pw)), num(months), num(y)))
    return {"th": th, "en": en, "show": {
        "formula": ["ราคาเปลี่ยน ≈ -Duration × ผลตอบแทนที่เปลี่ยน",
                    "-{} × {}% ≈ {}%".format(num(dur), num(wk / 100), sgn(pw))],
        "bars": bars,
        "result": ["ราคา{} รอบสัปดาห์".format(b), sgn(pw) + "%",
                   "เท่ากับดอกเบี้ยรับราว {} เดือน".format(num(months)) if pw else "ราคาแทบไม่เปลี่ยน"],
        "note": "Duration ราว {} ปี ที่ผลตอบแทน {}%".format(num(dur), num(y))}}


def pe_compare(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    a, b = spec["indexes"][:2]
    pa, pb = _val(vals, a, "pe"), _val(vals, b, "pe")
    if not pa or not pb:
        return None
    na, nb = name(a), name(b)
    ratio, ea, eb = round(pa / pb, 2), round(100 / pa, 2), round(100 / pb, 2)
    th = ["{}: P/E {} เท่า หมายถึงราคา {} หน่วยต่อกำไร 1 หน่วยต่อปี".format(na, num(pa), num(pa)),
          "{}: P/E {} เท่า หมายถึงราคา {} หน่วยต่อกำไร 1 หน่วยต่อปี".format(nb, num(pb), num(pb)),
          "{} แพงกว่า {} ต่อกำไร 1 หน่วย = {} ÷ {} = {} เท่า".format(na, nb, num(pa), num(pb), num(ratio)),
          "Earnings Yield (1 ÷ P/E): {} {}%, {} {}%".format(na, num(ea), nb, num(eb))]
    en = ["{}: P/E {}, i.e. a price of {} per 1 of yearly profit".format(na, num(pa), num(pa)),
          "{}: P/E {}, i.e. a price of {} per 1 of yearly profit".format(nb, num(pb), num(pb)),
          "{} costs {} / {} = {} times as much as {} per unit of profit".format(na, num(pa), num(pb), num(ratio), nb),
          "Earnings yield (1 / P/E): {} {}%, {} {}%".format(na, num(ea), nb, num(eb))]
    hi = pa >= pb
    return {"th": th, "en": en, "show": {
        "formula": ["P/E = ราคา ÷ กำไรต่อปี", "{} ÷ {} = {} เท่า".format(num(pa), num(pb), num(ratio))],
        "bars": [_bar(na, "{} {}".format(num(pa), _TH_X), pa, hi), _bar(nb, "{} {}".format(num(pb), _TH_X), pb, not hi)],
        "result": ["Earnings Yield (1 ÷ P/E)", "{}% กับ {}%".format(num(ea), num(eb)),
                   "ตลาดที่ P/E สูงกว่า ได้กำไรต่อเงินลงทุนน้อยกว่า"],
        "note": "{} แพงกว่า {} ต่อกำไร 1 หน่วย {} เท่า".format(na if hi else nb, nb if hi else na,
                                                            num(ratio if hi else round(pb / pa, 2)))}}


def dividend_income(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    amount, drop = int(spec.get("amount") or 100000), int(spec.get("drop") or 10)
    got = [(k, _val(vals, k, "div_yield")) for k in spec["indexes"]]
    got = [(k, round(v, 2)) for k, v in got if v]
    if not got:
        return None
    th, en, bars = [], [], []
    for j, (k, v) in enumerate(got):
        th.append("{}: อัตราเงินปันผล {}% = เงินปันผลราว {} บาทต่อปี ต่อเงินลงทุน {} บาท".format(
            name(k), num(v), num(amount * v / 100), num(amount)))
        en.append("{}: dividend yield {}% = about {} baht a year per {} baht invested".format(
            name(k), num(v), num(amount * v / 100), num(amount)))
        bars.append(_bar(name(k), num(v) + "%", v, j == 0))
    bond = _row(rows, spec.get("bond") or "")
    if bond:
        bond, b = round(bond, 2), _TH_BOND.get(spec["bond"], name(spec["bond"]))
        th.append("ผลตอบแทน{}: {}% = ดอกเบี้ยราว {} บาทต่อปี (ไม่รวมผลจากค่าเงิน)".format(
            b, num(bond), num(amount * bond / 100)))
        en.append("The 10-year US Treasury: {}% = about {} baht a year (before currency moves)".format(
            num(bond), num(amount * bond / 100)))
        bars.append(_bar(b, num(bond) + "%", bond))
    k, v = got[0]
    after = round(v / (1 - drop / 100), 2)
    th.append("หากราคา{} ลดลง {}% ขณะที่เงินปันผลเท่าเดิม: {}% ÷ {} = {}%".format(
        name(k), drop, num(v), num(1 - drop / 100), num(after)))
    en.append("If {} fell {}% with the same dividends: {}% / {} = {}% (the yield rises because the price fell)".format(
        name(k), drop, num(v), num(1 - drop / 100), num(after)))
    return {"th": th, "en": en, "show": {
        "formula": ["เงินปันผลต่อปี = เงินลงทุน × อัตราเงินปันผล",
                    "{} × {}% = {} บาท".format(num(amount), num(v), num(amount * v / 100))],
        "bars": bars,
        "result": ["หากราคา{} ลดลง {}% (เงินปันผลเท่าเดิม)".format(name(k), drop),
                   "{}% → {}%".format(num(v), num(after)), "อัตราเงินปันผลสูงขึ้นเพราะราคาลดลง ไม่ใช่เพราะจ่ายมากขึ้น"],
        "note": "อัตราเงินปันผล = เงินปันผลต่อปี ÷ ราคา"}}


def pbv_compare(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    a, b = spec["indexes"][:2]
    ba, bb = _val(vals, a, "pb"), _val(vals, b, "pb")
    if not ba or not bb:
        return None
    na, nb = name(a), name(b)
    hi = ba >= bb
    ratio = round(ba / bb, 2) if hi else round(bb / ba, 2)
    th = ["{}: P/BV {} เท่า = ราคา {} ต่อมูลค่าทางบัญชี 100".format(na, num(ba), num(ba * 100)),
          "{}: P/BV {} เท่า = ราคา {} ต่อมูลค่าทางบัญชี 100".format(nb, num(bb), num(bb * 100)),
          "{} แพงกว่า {} เมื่อเทียบมูลค่าทางบัญชี = {} ÷ {} = {} เท่า".format(
              na if hi else nb, nb if hi else na, num(ba if hi else bb), num(bb if hi else ba), num(ratio))]
    en = ["{}: P/BV {} = a price of {} per 100 of book value".format(na, num(ba), num(ba * 100)),
          "{}: P/BV {} = a price of {} per 100 of book value".format(nb, num(bb), num(bb * 100)),
          "{} costs {} times as much per unit of book value".format(na if hi else nb, num(ratio))]
    pa, pb = _val(vals, a, "pe"), _val(vals, b, "pe")
    roe = None
    if pa and pb:
        ra, rb = round(ba / pa * 100, 2), round(bb / pb * 100, 2)
        roe = "{}% กับ {}%".format(num(ra), num(rb))
        th.append("ROE โดยประมาณ (P/BV ÷ P/E): {} = {} ÷ {} = {}%, {} = {} ÷ {} = {}%".format(
            na, num(ba), num(pa), num(ra), nb, num(bb), num(pb), num(rb)))
        en.append("Implied return on equity (P/BV / P/E): {} {} / {} = {}%, {} {} / {} = {}%".format(
            na, num(ba), num(pa), num(ra), nb, num(bb), num(pb), num(rb)))
    return {"th": th, "en": en, "show": {
        "formula": ["P/BV = ราคา ÷ มูลค่าทางบัญชีต่อหุ้น",
                    "{} ÷ {} = {} เท่า".format(num(ba if hi else bb), num(bb if hi else ba), num(ratio))],
        "bars": [_bar(na, "{} {}".format(num(ba), _TH_X), ba, hi), _bar(nb, "{} {}".format(num(bb), _TH_X), bb, not hi)],
        "result": (["ROE โดยประมาณ (P/BV ÷ P/E)", roe, "ตลาดที่ทำกำไรต่อส่วนของผู้ถือหุ้นได้สูงกว่า มักมี P/BV สูงกว่า"]
                   if roe else ["ส่วนต่าง", "{} {}".format(num(ratio), _TH_X), ""]),
        "note": "{} แพงกว่า {} เมื่อเทียบมูลค่าทางบัญชี {} เท่า".format(na if hi else nb, nb if hi else na,
                                                                       num(ratio))}}


def curve(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    long, gap = _row(rows, spec["bond"]), _row(rows, spec["curve"])
    if long is None or gap is None:
        return None
    long, gap = round(long, 2), round(gap, 2)
    short = round(long - gap, 2)
    if abs(gap) < 0.1:
        shape, why = "แบนราบ", "ผลตอบแทนระยะสั้นและระยะยาวใกล้เคียงกัน"
    elif gap > 0:
        shape, why = "ปกติ", "ผลตอบแทนระยะยาวสูงกว่าระยะสั้น"
    else:
        shape, why = "หัวกลับ", "ผลตอบแทนระยะสั้นสูงกว่าระยะยาว"
    th = ["ผลตอบแทนพันธบัตรสหรัฐฯ 10 ปี = {}%".format(num(long)),
          "ผลตอบแทนตั๋วเงินคลังสหรัฐฯ 3 เดือน = {}% - {} = {}%".format(num(long), num(gap), num(short)),
          "ส่วนต่าง 10 ปี ลบ 3 เดือน = {} {}: เส้นอัตราผลตอบแทน{} ({})".format(sgn(gap), _TH_PP, shape, why)]
    en = ["10-year US Treasury yield = {}%".format(num(long)),
          "3-month US Treasury bill yield = {}% - {} = {}%".format(num(long), num(gap), num(short)),
          "10-year minus 3-month = {} percentage points: a {} curve".format(
              sgn(gap), {"แบนราบ": "flat", "ปกติ": "normal (upward-sloping)", "หัวกลับ": "inverted"}[shape])]
    note = ""
    yr = _row(rows, spec["curve"], "yoy_bp")
    if yr is not None:
        ago = round(gap - yr / 100, 2)
        th.append("1 ปีก่อน ส่วนต่างอยู่ที่ {} {} (เปลี่ยน {:+d} bp)".format(sgn(ago), _TH_PP, int(yr)))
        en.append("A year ago the gap was {} percentage points ({:+d} bp since)".format(sgn(ago), int(yr)))
        note = "1 ปีก่อน ส่วนต่างอยู่ที่ {} {}".format(sgn(ago), _TH_PP)
    return {"th": th, "en": en, "show": {
        "formula": ["ส่วนต่าง = ผลตอบแทน 10 ปี - 3 เดือน",
                    "{}% - {}% = {}".format(num(long), num(short), sgn(gap))],
        "bars": [_bar("ตั๋วเงินคลัง 3 เดือน", num(short) + "%", short, gap < 0),
                 _bar("พันธบัตร 10 ปี", num(long) + "%", long, gap >= 0)],
        "result": ["รูปแบบเส้นอัตราผลตอบแทน", shape, why], "note": note}}


def fees(spec: Dict, rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    amount, gross, years = int(spec.get("amount") or 100000), float(spec.get("gross") or 7), int(spec.get("years") or 20)
    lo, hi = sorted(float(x) for x in (spec.get("fees") or [0.2, 1.5]))[:2]
    v_lo, v_hi = amount * (1 + (gross - lo) / 100) ** years, amount * (1 + (gross - hi) / 100) ** years
    gap = round(v_lo) - round(v_hi)
    share = round(gap / round(v_lo) * 100, 1)

    def line(fee, v):
        return "ค่าธรรมเนียม {}% ต่อปี: {} × (1 + {}%)^{} = {} บาท".format(
            num(fee), num(amount), num(gross - fee), years, num(round(v)))

    th = ["ตัวอย่างสมมติ: เงินลงทุน {} บาท ผลตอบแทนก่อนหักค่าธรรมเนียม {}% ต่อปี เป็นเวลา {} ปี".format(
              num(amount), num(gross), years),
          line(hi, v_hi), line(lo, v_lo),
          "ส่วนต่าง = {} บาท หรือ {}% ของผลลัพธ์ ทั้งที่ค่าธรรมเนียมต่างกันเพียง {}% ต่อปี".format(
              num(gap), num(share), num(round(hi - lo, 2)))]
    en = ["Made-up example: {} baht invested, {}% a year before fees, for {} years".format(num(amount), num(gross), years),
          "Fee {}% a year: {} x (1 + {}%)^{} = {} baht".format(num(hi), num(amount), num(gross - hi), years, num(round(v_hi))),
          "Fee {}% a year: {} x (1 + {}%)^{} = {} baht".format(num(lo), num(amount), num(gross - lo), years, num(round(v_lo))),
          "The gap: {} baht, {}% of the result, from a fee difference of only {}% a year".format(
              num(gap), num(share), num(round(hi - lo, 2)))]
    return {"live": False, "th": th, "en": en, "show": {
        "formula": ["มูลค่าปลายทาง = เงินต้น × (1 + ผลตอบแทนหลังหักค่าธรรมเนียม)^ปี",
                    "{} บาท, {}% ต่อปี, {} ปี".format(num(amount), num(gross), years)],
        "bars": [_bar("ค่าธรรมเนียม {}% ต่อปี".format(num(lo)), num(round(v_lo)) + " บาท", v_lo, True),
                 _bar("ค่าธรรมเนียม {}% ต่อปี".format(num(hi)), num(round(v_hi)) + " บาท", v_hi)],
        "result": ["ส่วนต่างหลัง {} ปี".format(years), "{} บาท".format(num(gap)),
                   "ค่าธรรมเนียมต่างกันเพียง {}% ต่อปี".format(num(round(hi - lo, 2)))],
        "note": "ตัวเลขสมมติเพื่ออธิบายกลไก"}}


KINDS = {"earnings_vs_bond": earnings_vs_bond, "fx_return": fx_return, "vix_range": vix_range,
         "bond_duration": bond_duration, "pe_compare": pe_compare, "dividend_income": dividend_income,
         "pbv_compare": pbv_compare, "curve": curve, "fees": fees}


def compare(spec: Optional[Dict], rows: Dict, vals: Dict, name: Callable) -> Optional[Dict]:
    """The comparison of a concept's "compare" settings, or None (no settings, an unknown kind, numbers
    missing)."""
    fn = KINDS.get((spec or {}).get("kind"))
    if not fn:
        return None
    try:
        got = fn(spec, rows, vals, name)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        print("[concept_compare] {}: {}: {}".format(spec.get("kind"), type(exc).__name__, exc))
        return None
    if not got:
        print("[concept_compare] {}: numbers missing; plain data lines instead".format(spec.get("kind")))
        return None
    got.setdefault("live", True)
    return {"kind": spec["kind"], **got}
