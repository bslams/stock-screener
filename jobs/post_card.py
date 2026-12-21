"""Image cards for the social posts: an HTML page (Kanit font, the Page's
logo, the colours of the video slides) that headless Chrome saves as a
1080x1350 PNG (4:5, the tallest feed image on Facebook and Threads).

Every number on a card comes from the post's data, never from an AI. The
cards use no emoji (Linux runners may have no emoji font): arrows are CSS.

    path = post_card.movers_card(...)   # None when Chrome is missing or fails
    path = post_card.topic_card(...)
    path = post_card.news_card(...)
    path = post_card.market_card(...)
    path = post_card.agenda_card(...)   # tonight's / the week's events and earnings
    path = post_card.study_card(...)    # the weekly "proof by numbers" study
    path = post_card.stock_card(...)    # one stock: price chart, 52-week range, valuation
    path = post_card.quote_card(...)    # an investor quote, who said it, the data behind it
"""
import html
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

W, H = 1080, 1350
_ASSETS = Path(__file__).resolve().parent / "assets"
_FONTS = _ASSETS / "fonts"
_LOGO = _ASSETS / "logo.png"                                   # the Page's round logo
_TH_BRAND = "ลงทุนยังไง · How To Invest"
_TH_DISCLAIMER = "ข้อมูลเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน"  # "information for education, not investment advice"


def _css() -> str:
    faces = "".join("@font-face{{font-family:K;src:url('{}');font-weight:{}}}".format(
        (_FONTS / "Kanit-{}.ttf".format(n)).as_uri(), w)
        for n, w in (("Regular", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700)))
    return faces + """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px;overflow:hidden}
body{font-family:K,sans-serif;color:#eef3ff;background:
  radial-gradient(900px 700px at 100% -10%,#1e4fd8 0%,rgba(30,79,216,0) 62%),
  radial-gradient(800px 700px at -10% 110%,#0c7c74 0%,rgba(12,124,116,0) 58%),
  linear-gradient(180deg,#081633 0%,#050d22 100%)}
.brand{position:absolute;left:64px;top:56px;display:flex;align-items:center;gap:16px;
  font-size:28px;font-weight:500;color:#9fb4e6}
.brand img{width:72px;height:72px}
.wrap{position:absolute;left:64px;right:64px;top:170px;bottom:110px;display:flex;flex-direction:column}
.pill{align-self:flex-start;font-size:30px;font-weight:600;color:#081633;background:#ffd43b;
  border-radius:40px;padding:6px 26px}
.date{font-size:30px;color:#c6d3f5;margin-top:14px}
.h{font-size:52px;font-weight:700;line-height:1.25;margin-top:20px;
  display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:28px;margin-top:36px;flex:1;min-height:0}
.col{display:flex;flex-direction:column;min-height:0}
.col .k{font-size:30px;font-weight:600;margin-bottom:14px;white-space:nowrap}
.rows{display:flex;flex-direction:column;gap:VAR_GAP;flex:1;min-height:0}
.row{flex:1;max-height:126px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);
  border-radius:22px;padding:0 22px;display:flex;justify-content:space-between;align-items:center;gap:12px}
.row .n{font-size:VAR_SYM;font-weight:600;line-height:1.1}
.row .p{display:block;font-size:VAR_PRICE;color:#9fb4e6;font-weight:400}
.row .c{font-size:VAR_SYM;font-weight:700;white-space:nowrap}
.up{color:#34d399}.down{color:#fb7185}.flat{color:#c6d3f5}
.tri{display:inline-block;width:0;height:0;margin-right:10px;vertical-align:middle;
  border-left:.32em solid transparent;border-right:.32em solid transparent}
.tri.up{border-bottom:.5em solid #34d399;position:relative;top:-.08em}
.tri.down{border-top:.5em solid #fb7185;position:relative;top:-.04em}
.hl{font-size:VAR_HL;font-weight:700;line-height:1.28;margin:auto 0;
  display:-webkit-box;-webkit-line-clamp:7;-webkit-box-orient:vertical;overflow:hidden}
.tease{font-size:34px;color:#c6d3f5;line-height:1.4;border-left:8px solid #ffd43b;padding-left:24px}
.tease b{color:#ffd43b;font-weight:600}
.pts{display:flex;flex-direction:column;justify-content:space-evenly;flex:1;min-height:0;margin-top:24px}
.pt{display:flex;gap:20px;align-items:flex-start}
.pt i{flex:none;width:VAR_NUM;height:VAR_NUM;border-radius:50%;background:#ffd43b;color:#081633;
  font-style:normal;font-weight:700;font-size:VAR_NUMF;display:flex;align-items:center;justify-content:center}
.pt span{font-size:VAR_PT;line-height:1.32;font-weight:500;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.grid{display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:1fr;gap:16px;margin-top:32px;flex:1;min-height:0}
.tile{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:22px;
  padding:0 24px;display:flex;flex-direction:column;justify-content:center;min-height:0}
.tile:last-child:nth-child(odd){grid-column:span 2}
.tile .n{font-size:26px;font-weight:500;color:#c6d3f5;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tile .v{display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin-top:2px}
.tile .l{font-size:34px;font-weight:600;white-space:nowrap}
.tile .l small{font-size:22px;font-weight:400;color:#9fb4e6;margin-left:8px}
.tile .c{font-size:34px;font-weight:700;white-space:nowrap}
.secs{display:flex;flex-direction:column;justify-content:center;flex:1;min-height:0;gap:VAR_SECGAP;margin-top:20px}
.sec .k{font-size:30px;font-weight:600;color:#ffd43b;margin-bottom:12px}
.sec .k small{font-size:22px;font-weight:400;color:#9fb4e6;margin-left:10px}
.ev{display:grid;grid-template-columns:max-content max-content 1fr;column-gap:18px;row-gap:VAR_ROWGAP;align-items:center}
.ev .w{font-size:VAR_EV;font-weight:600;white-space:nowrap;line-height:1.1}
.ev .w small{display:block;font-size:VAR_EVS;font-weight:400;color:#9fb4e6}
.ev .b{font-size:20px;font-weight:600;color:#c6d3f5;border:1.5px solid rgba(198,211,245,.45);border-radius:10px;
  padding:2px 10px;text-align:center}
.ev .t{font-size:VAR_EV;line-height:1.28;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.ev .hot{color:#ffd43b;font-weight:600}
.ev .b.hot{border-color:#ffd43b}
.chips{display:flex;flex-wrap:wrap;gap:12px}
.chips span{font-size:30px;font-weight:600;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.14);
  border-radius:16px;padding:6px 18px}
.big{display:flex;align-items:center;gap:30px;margin-top:26px}
.big b{font-size:VAR_BIG;font-weight:700;color:#ffd43b;line-height:1;white-space:nowrap}
.big span{font-size:32px;line-height:1.3;font-weight:500}
.tiles{display:grid;grid-template-columns:repeat(VAR_TILES,1fr);gap:16px;margin-top:26px}
.tiles div{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:20px;
  padding:12px 20px;min-width:0}
.tiles small{display:block;font-size:22px;color:#9fb4e6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tiles b{display:block;font-size:34px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chart{flex:1;min-height:0;display:flex;flex-direction:column;margin-top:28px}
.chart .k{font-size:26px;font-weight:600;color:#c6d3f5;margin-bottom:8px}
.bars{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:space-evenly}
.br{display:grid;grid-template-columns:VAR_LBLW 1fr VAR_VALW;align-items:center;gap:18px;font-size:VAR_BF}
.br .lb{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#c6d3f5}
.br .vl{text-align:right;font-weight:600;white-space:nowrap}
.trk{position:relative;height:VAR_BH}
.trk.two::before{content:"";position:absolute;left:50%;top:-5px;bottom:-5px;width:2px;background:rgba(255,255,255,.3)}
.bar{position:absolute;top:0;bottom:0;border-radius:8px;background:#5b8def}
.bar.neg{background:#fb7185}
.br.hot .bar{background:#ffd43b}.br.hot .lb,.br.hot .vl{color:#ffd43b}
.foot{position:absolute;left:64px;right:64px;bottom:44px;font-size:22px;color:#7f93c4;
  display:flex;justify-content:space-between;gap:24px}
.top{display:flex;align-items:center;gap:22px}.top .date{margin-top:0}
.sk{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;margin-top:22px}
.sk .tk{font-size:68px;font-weight:700;line-height:1}
.sk .nm{display:block;font-size:26px;color:#9fb4e6;margin-top:6px;white-space:nowrap;overflow:hidden;
  text-overflow:ellipsis;max-width:560px}
.sk .px{text-align:right;white-space:nowrap}
.sk .px b{display:block;font-size:52px;font-weight:700;line-height:1.05}
.sk .px .c{font-size:32px}
.cht{margin-top:20px;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.1);border-radius:22px;
  padding:16px 20px 6px}
.lg{display:flex;gap:26px;font-size:22px;color:#c6d3f5}
.lg span{display:flex;align-items:center;gap:8px}
.lg i{display:inline-block;width:30px;height:5px;border-radius:3px}
.cht svg{display:block;margin-top:6px}
.cht2{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:20px}
.cht2 .cht{margin-top:0;padding:14px 16px 6px;min-width:0}
.cht2 .lg{gap:11px;font-size:19px;white-space:nowrap}
.cht2 .lg span{gap:5px}
.cht2 .lg i{width:24px}
.cht2 .lg i.sq,.cht2 .lg i.dt{width:16px;height:16px}
.lg i.sq{width:18px;height:18px;border-radius:4px}
.lg i.dt{width:16px;height:16px;border-radius:50%;background:linear-gradient(90deg,#34d399 50%,#fb7185 50%)}
.kp .mk{display:inline-flex;gap:7px;margin-left:14px;vertical-align:middle;position:relative;top:-3px}
.kp .mk i{display:block;width:15px;height:15px;border-radius:50%;background:#9fb4e6}
.kp .mk i.y{background:#34d399}.kp .mk i.n{background:#fb7185}
.rg{margin-top:18px}
.rg .k{display:flex;justify-content:space-between;font-size:22px;color:#9fb4e6}
.rg .tr{position:relative;height:12px;border-radius:6px;margin:10px 0 8px;
  background:rgba(255,255,255,.18)}
.rg .dot{position:absolute;top:50%;width:30px;height:30px;margin:-15px 0 0 -15px;border-radius:50%;
  background:#ffd43b;border:5px solid #081633}
.rg .v{display:flex;justify-content:space-between;font-size:26px;font-weight:600}
.kp{display:grid;grid-template-columns:repeat(3,1fr);grid-auto-rows:1fr;gap:14px;margin-top:18px;flex:1;min-height:0}
.kp div{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:20px;
  padding:10px 20px;display:flex;flex-direction:column;justify-content:center;min-width:0}
.kp small{font-size:22px;color:#9fb4e6;white-space:nowrap}
.kp b{font-size:36px;font-weight:700;line-height:1.15;white-space:nowrap}
.kp em{font-style:normal;font-size:21px;color:#c6d3f5;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.h.sm{font-size:44px}
.qa{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:28px}
.qa div{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);border-radius:24px;
  padding:20px 26px;min-width:0}
.qa small{display:block;font-size:28px;color:#9fb4e6;font-weight:500;white-space:nowrap}
.qa b{display:block;font-size:76px;font-weight:700;color:#ffd43b;line-height:1.15;white-space:nowrap}
.qa span{display:block;font-size:24px;color:#c6d3f5;line-height:1.35}
.pairs{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:space-evenly}
.prh,.pr{display:grid;grid-template-columns:VAR_LBLW 1fr 1fr;align-items:center}
.prh{font-size:26px;font-weight:600;margin-bottom:4px}
.prh .a{color:#fb7185;text-align:right;padding-right:18px}.prh .b{color:#5b8def;padding-left:18px}
.pr{font-size:25px}
.pr .lb{color:#c6d3f5;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pr.hot .lb{color:#ffd43b}
.pr .l,.pr .r{position:relative;height:30px}
.pr .l{border-right:2px solid rgba(255,255,255,.35)}
.pr .l i{position:absolute;right:0;top:0;bottom:0;background:#fb7185;border-radius:8px 0 0 8px}
.pr .r i{position:absolute;left:0;top:0;bottom:0;background:#5b8def;border-radius:0 8px 8px 0}
.pr em{position:absolute;top:50%;transform:translateY(-50%);font-style:normal;font-weight:600;white-space:nowrap}
.pr em.no{color:#ffd43b}
.chart.up .pr .l i{background:#34d399}.chart.up .prh .a{color:#34d399}
.take{margin-top:22px;font-size:30px;line-height:1.4;border-left:8px solid #ffd43b;padding:4px 0 4px 24px}
.take b{color:#ffd43b;font-weight:600}
.qbox{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;margin-top:10px}
.qmark{font-size:230px;font-weight:700;color:#ffd43b;line-height:.7;height:120px;margin-left:-6px}
.qt{font-size:VAR_QT;font-weight:600;line-height:1.38}
.qe{font-size:28px;color:#9fb4e6;line-height:1.4;margin-top:26px;font-style:italic}
.qby{margin-top:34px;border-left:8px solid #ffd43b;padding-left:24px}
.qby b{display:block;font-size:36px;font-weight:600;color:#ffd43b;line-height:1.3}
.qby span{display:block;font-size:24px;color:#c6d3f5;line-height:1.35;margin-top:4px}
.qfact{margin-top:30px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12);
  border-radius:22px;padding:18px 26px}
.qfact small{display:block;font-size:24px;color:#9fb4e6;line-height:1.35}
.qfact small i{font-style:normal;color:#ffd43b;font-weight:600}
.qfact b{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;
  font-size:30px;font-weight:600;line-height:1.38;margin-top:6px}
"""


def _page(body: str, foot_right: str = "") -> str:
    e = html.escape
    logo = '<img src="{}">'.format(_LOGO.as_uri()) if _LOGO.exists() else ""
    return ('<!doctype html><html><head><meta charset="utf-8"><style>{}</style></head><body>'
            '<div class="brand">{}{}</div><div class="wrap">{}</div>'
            '<div class="foot"><span>{}</span><span>{}</span></div></body></html>').format(
        _css(), logo, e(_TH_BRAND), body, e(_TH_DISCLAIMER), e(foot_right))


def _chrome() -> str:
    for c in (os.environ.get("CHROME_PATH", ""), shutil.which("google-chrome"), shutil.which("chromium"),
              shutil.which("chromium-browser"), shutil.which("chrome"),
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if c and Path(c).exists():
            return c
    raise RuntimeError("no Chrome found (set CHROME_PATH)")


def render(page: str, name: str) -> Path:
    """The HTML page as a W x H PNG in a new temp folder. Raises when it fails."""
    folder = Path(tempfile.mkdtemp(prefix="post_card_"))
    src, png = folder / (name + ".html"), folder / (name + ".png")
    src.write_text(page, encoding="utf-8")
    # Linux runners (Ubuntu 24.04) block Chrome's sandbox; the page is our own file
    sandbox = ["--no-sandbox"] if sys.platform.startswith("linux") else []
    subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars"] + sandbox + [
                    "--force-device-scale-factor=1", "--allow-file-access-from-files",
                    "--window-size={},{}".format(W, H), "--virtual-time-budget=3000",
                    "--screenshot={}".format(png), src.as_uri()],
                   check=True, capture_output=True, timeout=120)
    if not png.exists() or png.stat().st_size < 1000:
        raise RuntimeError("Chrome saved no image")
    return png


def _move(v, text: str) -> str:
    """A change in colour with its arrow and sign; `text` is unsigned ("1.25%", "9 bp")."""
    if not isinstance(v, (int, float)) or not v:
        return '<span class="c flat">{}</span>'.format(html.escape(text or "-"))
    cls, sign = ("up", "+") if v > 0 else ("down", "-")
    return '<span class="c {0}"><span class="tri {0}"></span>{1}{2}</span>'.format(cls, sign, html.escape(text))


def _change(v) -> str:
    return _move(v, "{:.2f}%".format(abs(v)) if isinstance(v, (int, float)) else "-")


def _price(v, fmt: str = "${:,.2f}") -> str:
    return fmt.format(v) if isinstance(v, (int, float)) else ""


def movers_card(series: str, date_text: str, headline: str,
                groups: Sequence[Tuple[str, List[Dict]]], prices_note: str,
                price_fmt: str = "${:,.2f}") -> Optional[Path]:
    """The movers card: series pill, session date, headline, then a column per
    group (title, rows of {"symbol", "price", "change_pct"}; prices written with
    `price_fmt`). None (logged) when it can't be made; the post then goes up
    without an image."""
    e = html.escape
    most = max((len(rows) for _, rows in groups), default=0)
    if not most:
        return None
    cols = []
    for title, rows in groups:
        side = "up" if (rows[0].get("change_pct") or 0) > 0 else "down"
        cells = "".join('<div class="row"><span class="n">{}<span class="p">{}</span></span>{}</div>'.format(
            e(r["symbol"]), e(_price(r.get("price"), price_fmt)), _change(r.get("change_pct"))) for r in rows)
        cols.append('<div class="col"><div class="k {0}"><span class="tri {0}"></span>{1}</div>'
                    '<div class="rows">{2}</div></div>'.format(side, e(title), cells))
    body = ('<div class="pill">{}</div><div class="date">{}</div><div class="h">{}</div>'
            '<div class="cols">{}</div>').format(e(series), e(date_text), e(headline), "".join(cols))
    # (row gap, ticker / % size, price size) for up to 5, 6-7, 8+ rows a column
    gap, sym, price = next(s for n, s in ((5, ("14px", "38px", "24px")), (7, ("10px", "32px", "21px")),
                                          (99, ("8px", "28px", "19px"))) if most <= n)
    page = _page(body, prices_note).replace("VAR_GAP", gap).replace("VAR_SYM", sym).replace("VAR_PRICE", price)
    if len(groups) == 1:   # one group (a video slide of the gainers or the losers): full width
        page = page.replace(".cols{display:grid;grid-template-columns:1fr 1fr;", ".cols{display:grid;grid-template-columns:1fr;")
    return _make(page, "movers")


def topic_card(label: str, date_text: str, headline: str, tease: str, more: str,
               source_note: str) -> Optional[Path]:
    """The topic card: label pill, date, the headline in big type, then a
    line saying what the post adds (`tease`, `more` in yellow). None (logged)
    when it can't be made."""
    e = html.escape
    if not headline:
        return None
    n = len(headline)
    body = ('<div class="pill">{}</div><div class="date">{}</div><div class="hl">{}</div>'
            '<div class="tease">{} <b>{}</b></div>').format(
                e(label), e(date_text), e(headline), e(tease), e(more))
    size = next(s for most, s in ((45, "76px"), (75, "68px"), (110, "60px"), (10 ** 9, "52px")) if n <= most)
    page = _page(body, source_note).replace("VAR_HL", size)
    return _make(page, "topic")


def news_card(series: str, date_text: str, headline: str, points: Sequence[str],
              source_note: str) -> Optional[Path]:
    """The news card: series pill, date, the hook, then the numbered news
    points (each up to 2 lines). None (logged) when it can't be made."""
    e = html.escape
    if not headline or not points:
        return None
    items = "".join('<div class="pt"><i>{}</i><span>{}</span></div>'.format(n, e(p))
                    for n, p in enumerate(points, 1))
    body = ('<div class="pill">{}</div><div class="date">{}</div><div class="h">{}</div>'
            '<div class="pts">{}</div>').format(e(series), e(date_text), e(headline), items)
    # (number circle, its font, point font) for up to 5, 8, 10 points
    num, numf, pt = next(s for most, s in ((5, ("56px", "30px", "36px")), (8, ("48px", "26px", "30px")),
                                           (99, ("42px", "23px", "27px"))) if len(points) <= most)
    page = (_page(body, source_note).replace("VAR_NUMF", numf).replace("VAR_NUM", num)
            .replace("VAR_PT", pt))
    return _make(page, "news")


def market_card(series: str, date_text: str, headline: str, tiles: Sequence[Dict],
                prices_note: str) -> Optional[Path]:
    """The market summary card: series pill, date, the hook, then a 2-column
    grid of tiles {"name", "level", "note" (small, after the level), "value"
    (for the arrow / colour), "change" (text without sign: "1.25%", "9 bp")}.
    None (logged) when it can't be made."""
    e = html.escape
    if not tiles:
        return None
    cells = ['<div class="tile"><div class="n">{}</div><div class="v"><span class="l">{}{}</span>'
             '{}</div></div>'.format(e(t["name"]), e(t["level"]), _small(t.get("note")),
                                     _move(t.get("value"), t.get("change") or "")) for t in tiles]
    body = ('<div class="pill">{}</div><div class="date">{}</div><div class="h">{}</div>'
            '<div class="grid">{}</div>').format(e(series), e(date_text), e(headline), "".join(cells))
    return _make(_page(body, prices_note), "market")


def _small(text) -> str:
    return "<small>{}</small>".format(html.escape(text)) if text else ""


def _section(s: Dict) -> str:
    """An agenda section: its title, the event rows (when, country, text), the chips."""
    e = html.escape
    inner = ""
    if s.get("rows"):
        inner += '<div class="ev">{}</div>'.format("".join(
            '<span class="w{0}">{1}{2}</span><span class="b{0}">{3}</span><span class="t{0}">{4}</span>'.format(
                " hot" if r.get("hot") else "", e(r.get("when") or ""), _small(r.get("sub")),
                e(r.get("code") or ""), e(r["text"])) for r in s["rows"]))
    if s.get("chips"):
        inner += '<div class="chips">{}</div>'.format("".join("<span>{}</span>".format(e(c)) for c in s["chips"]))
    return '<div class="sec"><div class="k">{}{}</div>{}</div>'.format(e(s["title"]), _small(s.get("note")), inner)


def agenda_card(series: str, date_text: str, headline: str, sections: Sequence[Dict],
                source_note: str, name: str = "agenda") -> Optional[Path]:
    """A card of what's coming (tonight's / the week's events and earnings):
    series pill, date, the hook, then sections {"title", "note" (small, after
    the title), "rows": [{"when", "sub" (small, under it), "code" (country:
    "US"), "text", "hot" (the key one: yellow)}], "chips": [tickers]}.
    None (logged) when it can't be made."""
    e = html.escape
    sections = [s for s in sections if s.get("rows") or s.get("chips")]
    if not sections:
        return None
    body = ('<div class="pill">{}</div><div class="date">{}</div><div class="h">{}</div>'
            '<div class="secs">{}</div>').format(e(series), e(date_text), e(headline),
                                                 "".join(map(_section, sections)))
    n = sum(len(s.get("rows") or []) for s in sections)
    # (event font, its small font, row gap, section gap): bigger when there are few events
    ev, evs, gap, secgap = next(v for most, v in (
        (3, ("40px", "24px", "30px", "72px")), (5, ("34px", "22px", "22px", "56px")),
        (7, ("30px", "20px", "16px", "44px")), (99, ("27px", "19px", "12px", "32px"))) if n <= most)
    page = (_page(body, source_note).replace("VAR_EVS", evs).replace("VAR_EV", ev)
            .replace("VAR_ROWGAP", gap).replace("VAR_SECGAP", secgap))
    return _make(page, name)


def _bar_rows(bars: Sequence[Dict]) -> str:
    """Horizontal bars: from the left edge, or from a middle line when a value is negative."""
    e = html.escape
    most = max((abs(b["value"]) for b in bars), default=0) or 1
    # a middle line only when there are both signs; all negative: from the left, red
    two = any(b["value"] < 0 for b in bars) and any(b["value"] > 0 for b in bars)
    rows = []
    for b in bars:
        v = b["value"]
        w = max(abs(v) / most * (50 if two else 100), 0.6)
        left = (50 if v >= 0 else 50 - w) if two else 0
        rows.append('<div class="br{}"><span class="lb">{}</span><div class="trk{}"><div class="bar{}" '
                    'style="left:{:.2f}%;width:{:.2f}%"></div></div><span class="vl">{}</span></div>'.format(
                        " hot" if b.get("hot") else "", e(b["label"]), " two" if two else "",
                        " neg" if v < 0 else "", left, w, e(b["text"])))
    return "".join(rows)


def _pair_rows(pairs: Sequence[Dict]) -> str:
    """Rows of two bars from a middle line: "left" (red, to the left) and "right"
    (blue, to the right; None: "right_text" alone, yellow), each with its text.
    A negative value gets a stub bar (its text says the sign)."""
    e = html.escape
    most_l = max((max(p["left"], 0) for p in pairs), default=0) or 1
    most_r = max((max(p["right"] or 0, 0) for p in pairs), default=0) or 1
    rows = []
    for p in pairs:
        wl = max(p["left"] / most_l * 70, 0.6)
        if p["right"] is None:
            right = '<em class="no" style="left:18px">{}</em>'.format(e(p["right_text"]))
        else:
            wr = max(p["right"] / most_r * 70, 0.6)
            right = '<i style="width:{0:.2f}%"></i><em style="left:calc({0:.2f}% + 12px)">{1}</em>'.format(
                wr, e(p["right_text"]))
        rows.append('<div class="pr{}"><span class="lb">{}</span><div class="l"><i style="width:{:.2f}%"></i>'
                    '<em style="right:calc({:.2f}% + 12px)">{}</em></div><div class="r">{}</div></div>'.format(
                        " hot" if p.get("hot") else "", e(p["label"]), wl, wl, e(p["left_text"]), right))
    return "".join(rows)


def _marked(text: str) -> str:
    """Escaped text with *these parts* in bold (yellow on the card)."""
    return "".join("<b>{}</b>".format(html.escape(t)) if i % 2 else html.escape(t)
                   for i, t in enumerate(text.split("*")))


# Fits the study card to whatever its numbers turn out to be: one-line texts
# shrink until they fit their box, pair texts until they stay in their half,
# then the headline, the closing line and the answers shrink until the chart
# rows fit. body data-fit lists what was shrunk, data-left what still doesn't fit.
_FIT_JS = """<script>(async()=>{try{await document.fonts.ready}catch(e){}
const q=s=>[...document.querySelectorAll(s)],px=el=>parseFloat(getComputedStyle(el).fontSize),did=new Set();
const shrink=(el,min,bad)=>{let s=px(el);while(bad(el)&&s>min){s-=1;el.style.fontSize=s+'px';did.add(el.className||el.tagName)}};
const wide=el=>el.scrollWidth>el.clientWidth,rc=el=>el.getBoundingClientRect();
const emOut=em=>em.parentElement.classList.contains('l')?rc(em).left<rc(em.parentElement).left-1:rc(em).right>rc(em.closest('.pr')).right+1;
q('.qa small,.qa b,.br .lb,.br .vl,.pr .lb,.prh span').forEach(el=>shrink(el,14,wide));
q('.pr em').forEach(el=>shrink(el,14,emOut));
// lines, not scrollHeight: Thai marks above the line make every line "overflow"
const lines=el=>{el.style.webkitLineClamp='none';el.style.display='block';const n=rc(el).height/parseFloat(getComputedStyle(el).lineHeight);
 el.style.webkitLineClamp='';el.style.display='';return Math.round(n)};
const h=document.querySelector('.h'),hLong=el=>lines(el)>3;if(h)shrink(h,30,hLong);
// the rows' own heights (their line height already spaces them), not scrollHeight: a bar's
// middle line pokes out past the last row
const rows=document.querySelector('.bars,.pairs'),tall=()=>!!rows&&
 [...rows.children].reduce((t,c)=>t+rc(c).height,0)>rc(rows).height+2;
// too tall: everything a step smaller per round, down to its floor, so no one part gets tiny
const parts=[['.take',22],['.qa span',18],['.h',32],['.qa b',56],['.qa small',22],['.chart .k',20],['.br,.pr',18]];
let r=0;for(;r<60&&tall();r++){let any=false;for(const[s,m]of parts)q(s).forEach(el=>{const v=px(el);
 if(v>m){el.style.fontSize=(v-1)+'px';any=true}});if(!any)break}if(r)did.add('-'+r+'px');
q('.qa small,.qa b,.br .lb,.br .vl,.pr .lb,.prh span').forEach(el=>shrink(el,14,wide));
const left=[...q('.qa small,.qa b,.br .lb,.br .vl,.pr .lb,.prh span').filter(wide),...q('.pr em').filter(emOut)]
 .map(el=>el.className||el.tagName);if(tall())left.push('rows');if(h&&hLong(h))left.push('h');
document.body.dataset.fit=[...did].join(',');document.body.dataset.left=left.join(',');})()</script>"""


def study_card(series: str, date_text: str, headline: str, big: str, big_label: str,
               tiles: Sequence[Tuple[str, str]], bars_title: str, bars: Sequence[Dict],
               source_note: str, qa: Sequence[Tuple[str, str, str]] = (), pairs: Sequence[Dict] = (),
               pair_heads: Tuple[str, str] = ("", ""), pairs_up: bool = False, take: str = "") -> Optional[Path]:
    """The "proof by numbers" card: series pill, date, the question, then either
    the headline number (yellow) with its label and up to 3 tiles (label, value),
    or 2 answer boxes `qa` (question, answer, note). Then a chart titled
    `bars_title`: bars {"label", "value" (bar length; negative: to the left of a
    middle line), "text" (shown at the end), "hot" (yellow)}, or, when `pairs`
    is given, two bars per row (see _pair_rows) under `pair_heads`, the left bar
    green instead of red when `pairs_up` (a gain, not a fall). `take`: a
    closing line, *parts* in bold. None (logged) when it can't be made."""
    e = html.escape
    if not headline or not (bars or pairs):
        return None
    if qa:
        top = '<div class="qa">{}</div>'.format("".join(
            "<div><small>{}</small><b>{}</b><span>{}</span></div>".format(e(q), e(a), e(n)) for q, a, n in qa[:2]))
    else:
        cells = "".join("<div><small>{}</small><b>{}</b></div>".format(e(a), e(b)) for a, b in tiles[:3])
        top = '<div class="big"><b>{}</b><span>{}</span></div>{}'.format(
            e(big), e(big_label), '<div class="tiles">{}</div>'.format(cells) if cells else "")
    if pairs:
        chart = ('<div class="chart{}"><div class="k">{}</div><div class="prh"><span></span><span class="a">{}</span>'
                 '<span class="b">{}</span></div><div class="pairs">{}</div></div>').format(
            " up" if pairs_up else "", e(bars_title), e(pair_heads[0]), e(pair_heads[1]), _pair_rows(pairs))
    else:
        chart = '<div class="chart"><div class="k">{}</div><div class="bars">{}</div></div>'.format(
            e(bars_title), _bar_rows(bars))
    body = '<div class="pill">{}</div><div class="date">{}</div><div class="h{}">{}</div>{}{}{}'.format(
        e(series), e(date_text), " sm" if qa else "", e(headline), top, chart,
        '<div class="take">{}</div>'.format(_marked(take)) if take else "")
    rows = pairs or bars
    n = len(rows)
    font, bar_h = next(v for most, v in ((5, ("32px", "34px")), (8, ("27px", "26px")), (99, ("24px", "20px")))
                       if n <= most)
    lbl = max(len(b["label"]) for b in rows)
    lbl_w = next(v for most, v in ((6, "120px"), (12, "230px"), (18, "330px"), (99, "380px")) if lbl <= most)
    val = max((len(b["text"]) for b in bars), default=0)
    val_w = next(v for most, v in ((7, "140px"), (10, "180px"), (12, "220px"), (99, "290px")) if val <= most)
    big_size = next(v for most, v in ((4, "150px"), (7, "120px"), (99, "92px")) if len(big) <= most)
    page = (_page(body, source_note).replace("VAR_BIG", big_size).replace("VAR_TILES", str(max(1, len(tiles[:3]))))
            .replace("VAR_LBLW", lbl_w).replace("VAR_VALW", val_w).replace("VAR_BF", font).replace("VAR_BH", bar_h)
            .replace("</body>", _FIT_JS + "</body>"))
    return _make(page, "study")


# the quote card: smaller type until the quote, the original and the name fit
_QUOTE_FIT_JS = """<script>(async()=>{try{await document.fonts.ready}catch(e){}
const box=document.querySelector('.qbox'),fit=()=>box.scrollHeight<=box.clientHeight+1;
for(const [sel,min] of [['.qt',34],['.qe',20]]){const el=document.querySelector(sel);if(!el)continue;
 let s=parseFloat(getComputedStyle(el).fontSize);while(!fit()&&s>min){s-=1;el.style.fontSize=s+'px'}}
})()</script>"""


def quote_card(series: str, date_text: str, quote: str, original: str, who: str, where: str,
               fact_head: str = "", fact_q: str = "", fact: str = "", source_note: str = "") -> Optional[Path]:
    """The investor quote card: series pill, date, a big yellow quote mark, the
    quote (Thai) in big type, the original wording, who said it and where, and
    (optional) a box with the data behind it: `fact_head` (yellow) and the
    question `fact_q` in small type, the answer `fact` under them. None (logged)
    when it can't be made."""
    e = html.escape
    if not quote or not who:
        return None
    if fact:
        fact = '<div class="qfact"><small><i>{}</i> · {}</small><b>{}</b></div>'.format(e(fact_head), e(fact_q), e(fact))
    body = ('<div class="top"><div class="pill">{}</div><div class="date">{}</div></div>'
            '<div class="qbox"><div class="qmark">“</div><div class="qt">{}</div>{}'
            '<div class="qby"><b>{}</b>{}</div></div>{}').format(
        e(series), e(date_text), e(quote), '<div class="qe">“{}”</div>'.format(e(original)) if original else "",
        e(who), "<span>{}</span>".format(e(where)) if where else "", fact)
    n = len(quote)
    size = next(s for most, s in ((40, "64px"), (70, "56px"), (110, "50px"), (10 ** 9, "44px")) if n <= most)
    page = _page(body, source_note).replace("VAR_QT", size).replace("</body>", _QUOTE_FIT_JS + "</body>")
    return _make(page, "quote")


def _nice_step(span: float, most: int = 5) -> float:
    """A round grid step (1, 2, 2.5, 5 x 10^n) giving at most `most` lines over span."""
    raw = span / max(most, 1)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    return next((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), 10 * mag)


def _line_svg(series: Sequence[Dict], ticks: Sequence[Tuple[int, str]], fmt, w: int = 1000,
              h: int = 400, right: int = 118, marks: Sequence[Tuple[int, str]] = ()) -> str:
    """A price chart as inline SVG: series [{"values" (None = gap), "color", "width",
    "area" (fill under it)}] on one y-scale, round grid lines labelled on the right
    (a `right`-wide margin) with fmt(v), x labels at ticks [(index, text)], a dot at the
    first series' last value. marks [(index, colour)]: a dot of that colour on the first
    series at each index, over a faint dashed line down the chart (e.g. report days)."""
    n = max(len(s["values"]) for s in series)
    vals = [v for s in series for v in s["values"] if isinstance(v, (int, float))]
    if n < 2 or not vals:
        return ""
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.06 or abs(hi) * 0.05 or 1
    lo, hi = lo - pad, hi + pad
    bottom, top = 40, 12
    pw, ph = w - right, h - bottom - top

    def x(i):
        return i / (n - 1) * pw

    def y(v):
        return top + (hi - v) / (hi - lo) * ph
    out = ['<svg width="{}" height="{}" viewBox="0 0 {} {}" xmlns="http://www.w3.org/2000/svg">'
           '<defs><linearGradient id="ga" x1="0" y1="0" x2="0" y2="1">'
           '<stop offset="0" stop-color="{}" stop-opacity=".32"/>'
           '<stop offset="1" stop-color="{}" stop-opacity="0"/></linearGradient></defs>'.format(
               w, h, w, h, series[0]["color"], series[0]["color"])]
    step = _nice_step(hi - lo, 6)
    g = step * math.ceil(lo / step)
    while g <= hi:
        out.append('<line x1="0" x2="{:.1f}" y1="{:.1f}" y2="{:.1f}" stroke="rgba(255,255,255,.1)" '
                   'stroke-width="1.5"/><text x="{:.1f}" y="{:.1f}" fill="#9fb4e6" font-size="22" '
                   'font-family="K">{}</text>'.format(pw, y(g), y(g), pw + 14, y(g) + 8, html.escape(fmt(g))))
        g += step
    for i, label in ticks:
        out.append('<text x="{:.1f}" y="{}" fill="#9fb4e6" font-size="22" font-family="K" '
                   'text-anchor="middle">{}</text>'.format(min(max(x(i), 24), pw - 24), h - 8,
                                                          html.escape(label)))
    first = series[0]["values"]
    marks = [(i, c) for i, c in marks if 0 <= i < len(first) and isinstance(first[i], (int, float))]
    for i, _ in marks:
        out.append('<line x1="{:.1f}" x2="{:.1f}" y1="{}" y2="{}" stroke="rgba(255,255,255,.28)" '
                   'stroke-width="2" stroke-dasharray="5 6"/>'.format(x(i), x(i), top, top + ph))
    for s in reversed(series):   # the first series (the price) on top
        runs, cur = [], []
        for i, v in enumerate(s["values"]):
            if isinstance(v, (int, float)):
                cur.append((x(i), y(v)))
            elif cur:
                runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
        for r in runs:
            pts = " ".join("{:.1f},{:.1f}".format(a, b) for a, b in r)
            if s.get("area"):
                out.append('<polygon points="{:.1f},{:.1f} {} {:.1f},{:.1f}" fill="url(#ga)"/>'.format(
                    r[0][0], top + ph, pts, r[-1][0], top + ph))
            out.append('<polyline points="{}" fill="none" stroke="{}" stroke-width="{}" '
                       'stroke-linejoin="round" stroke-linecap="round"/>'.format(pts, s["color"], s.get("width", 3)))
    for i, c in marks:
        out.append('<circle cx="{:.1f}" cy="{:.1f}" r="8" fill="{}" stroke="#081633" stroke-width="3"/>'.format(
            x(i), y(first[i]), c))
    last = next((v for v in reversed(series[0]["values"]) if isinstance(v, (int, float))), None)
    if last is not None:
        out.append('<circle cx="{:.1f}" cy="{:.1f}" r="9" fill="{}" stroke="#081633" stroke-width="4"/>'.format(
            x(n - 1), y(last), series[0]["color"]))
    return "".join(out) + "</svg>"


_GREEN, _RED, _BLUE, _YELLOW = "#34d399", "#fb7185", "#5b8def", "#ffd43b"


def _eps_svg(groups: Sequence[Dict], fmt, w: int, h: int) -> str:
    """EPS a quarter as inline SVG bars: groups [{"label", "actual" (None: not reported
    yet, a dashed bar at the estimate), "estimate" (a yellow mark across the bar), "beat"
    (True green, False red, None blue), "hot" (label in yellow)}], each value above its bar."""
    vals = [v for g in groups for v in (g.get("actual"), g.get("estimate")) if isinstance(v, (int, float))]
    if len(groups) < 2 or not vals:
        return ""
    lo, hi = min(0.0, min(vals)), max(0.0, max(vals))
    if hi == lo:
        hi = lo + 1
    top, bottom = 40, 40
    ph = h - top - bottom
    neg_room = 28 if lo < 0 else 0   # a label under a negative bar

    def y(v):
        return top + (hi - v) / (hi - lo) * (ph - neg_room)
    slot = w / len(groups)
    bw = min(58.0, slot * 0.5)
    out = ['<svg width="{}" height="{}" viewBox="0 0 {} {}" xmlns="http://www.w3.org/2000/svg">'.format(w, h, w, h),
           '<line x1="0" x2="{}" y1="{:.1f}" y2="{:.1f}" stroke="rgba(255,255,255,.3)" stroke-width="2"/>'.format(
               w, y(0), y(0))]
    for i, g in enumerate(groups):
        cx, a, est = slot * (i + 0.5), g.get("actual"), g.get("estimate")
        hot = g.get("hot")
        if isinstance(a, (int, float)):
            color = {True: _GREEN, False: _RED}.get(g.get("beat"), _BLUE)
            out.append('<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="6" fill="{}"/>'.format(
                cx - bw / 2, min(y(a), y(0)), bw, max(abs(y(a) - y(0)), 2), color))
            shown = a
        else:   # not reported yet: the estimate as a dashed bar
            out.append('<rect x="{:.1f}" y="{:.1f}" width="{:.1f}" height="{:.1f}" rx="6" fill="rgba(255,212,59,.16)" '
                       'stroke="{}" stroke-width="3" stroke-dasharray="8 6"/>'.format(
                           cx - bw / 2, min(y(est), y(0)), bw, max(abs(y(est) - y(0)), 2), _YELLOW))
            shown = est
        if isinstance(a, (int, float)) and isinstance(est, (int, float)):
            out.append('<line x1="{:.1f}" x2="{:.1f}" y1="{:.1f}" y2="{:.1f}" stroke="{}" stroke-width="5" '
                       'stroke-linecap="round"/>'.format(cx - bw / 2 - 9, cx + bw / 2 + 9, y(est), y(est), _YELLOW))
        tops = [y(v) for v in (a, est) if isinstance(v, (int, float))] + [y(0)]
        ty = min(tops) - 12 if shown >= 0 else max(tops) + 26
        out.append('<text x="{:.1f}" y="{:.1f}" fill="{}" font-size="21" font-weight="600" font-family="K" '
                   'text-anchor="middle">{}</text>'.format(cx, ty, _YELLOW if hot else "#eef3ff", html.escape(fmt(shown))))
        out.append('<text x="{:.1f}" y="{}" fill="{}" font-size="20" font-family="K" text-anchor="middle">{}</text>'.format(
            cx, h - 8, _YELLOW if hot else "#9fb4e6", html.escape(g["label"])))
    return "".join(out) + "</svg>"


def stock_card(label: str, date_text: str, symbol: str, name_line: str, price_text: str,
               change_value, change_text: str, chart: Dict, range52: Optional[Dict],
               tiles: Sequence[Tuple], source_note: str, eps: Optional[Dict] = None) -> Optional[Path]:
    """The stock card: label pill, date, the ticker (name / sector under it) with
    its price and change, a 1-year price chart with its moving averages
    (chart: {"series": [{"name", "values", "color", "width", "area"}], "ticks",
    "fmt", "marks" (optional [(index, colour)]: dots on the price, see _line_svg),
    "marks_label" (their legend text)}), the 52-week range with today's place in it (range52: {"pos" 0..1,
    "low", "high", "lo_label", "hi_label"}) and up to 6 tiles (name, value,
    note: the stock's own average[, marks: a dot each, True green / False red /
    None grey]). `eps` ({"groups" (see _eps_svg), "fmt", "legend" [(colour, text)],
    "est_label"}): an EPS chart next to the price chart, each half as wide. None
    (logged) when it can't be made."""
    e = html.escape
    half = bool(eps)
    svg = _line_svg(chart["series"], chart.get("ticks") or [], chart["fmt"],
                    *((434, 330, 96) if half else (950, 330)), marks=chart.get("marks") or ())
    if not svg:
        return None
    legend = "".join('<span><i style="background:{}"></i>{}</span>'.format(s["color"], e(s["name"]))
                     for s in chart["series"])
    if chart.get("marks") and chart.get("marks_label"):
        legend += '<span><i class="dt"></i>{}</span>'.format(e(chart["marks_label"]))
    charts = '<div class="cht"><div class="lg">{}</div>{}</div>'.format(legend, svg)
    if half:
        bars = _eps_svg(eps["groups"], eps["fmt"], 434, 330)
        keys = "".join('<span><i class="sq" style="background:{}"></i>{}</span>'.format(c, e(t))
                       for c, t in eps.get("legend") or [])
        keys += '<span><i style="background:{}"></i>{}</span>'.format(_YELLOW, e(eps.get("est_label") or ""))
        charts = '<div class="cht2">{}<div class="cht"><div class="lg">{}</div>{}</div></div>'.format(
            charts, keys, bars) if bars else charts
    rng = ""
    if range52:
        rng = ('<div class="rg"><div class="k"><span>{}</span><span>{}</span></div>'
               '<div class="tr"><div class="dot" style="left:{:.1f}%"></div></div>'
               '<div class="v"><span>{}</span><span>{}</span></div></div>').format(
            e(range52["lo_label"]), e(range52["hi_label"]), max(0.0, min(1.0, range52["pos"])) * 100,
            e(range52["low"]), e(range52["high"]))
    def marks(t):
        if len(t) < 4 or not t[3]:
            return ""
        return '<span class="mk">{}</span>'.format("".join(
            '<i class="{}"></i>'.format({True: "y", False: "n"}.get(m, "")) for m in t[3]))
    cells = "".join("<div><small>{}</small><b>{}{}</b><em>{}</em></div>".format(e(t[0]), e(t[1]), marks(t), e(t[2]))
                    for t in tiles[:6])
    body = ('<div class="top"><div class="pill">{}</div><div class="date">{}</div></div>'
            '<div class="sk"><div><b class="tk">{}</b><span class="nm">{}</span></div>'
            '<div class="px"><b>{}</b>{}</div></div>'
            '{}{}<div class="kp">{}</div>').format(
        e(label), e(date_text), e(symbol), e(name_line), e(price_text), _move(change_value, change_text),
        charts, rng, cells)
    return _make(_page(body, source_note), "stock")


def _make(page: str, name: str) -> Optional[Path]:
    try:
        return render(page, name)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print("[post_card] {} card failed: {}".format(name, " ".join(str(exc).split())[:200]))
        return None
