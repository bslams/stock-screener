"""Image cards for the social posts: an HTML page (Kanit font, the Page's
logo, the colours of the video slides) that headless Chrome saves as a
1080x1350 PNG (4:5, the tallest feed image on Facebook and Threads).

Every number on a card comes from the post's data, never from an AI. The
cards use no emoji (Linux runners may have no emoji font): arrows are CSS.

    path = post_card.movers_card(...)   # None when Chrome is missing or fails
"""
import html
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
.foot{position:absolute;left:64px;right:64px;bottom:44px;font-size:22px;color:#7f93c4;
  display:flex;justify-content:space-between;gap:24px}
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


def _change(v) -> str:
    if not isinstance(v, (int, float)):
        return '<span class="c flat">-</span>'
    cls = "flat" if not v else ("up" if v > 0 else "down")
    tri = '<span class="tri {}"></span>'.format(cls) if v else ""
    return '<span class="c {}">{}{:+.2f}%</span>'.format(cls, tri, v)


def _price(v) -> str:
    return "${:,.2f}".format(v) if isinstance(v, (int, float)) else ""


def movers_card(series: str, date_text: str, headline: str,
                groups: Sequence[Tuple[str, List[Dict]]], prices_note: str) -> Optional[Path]:
    """The movers card: series pill, session date, headline, then a column per
    group (title, rows of {"symbol", "price", "change_pct"}). None (logged)
    when it can't be made; the post then goes up without an image."""
    e = html.escape
    most = max((len(rows) for _, rows in groups), default=0)
    if not most:
        return None
    big, dense = most <= 5, most >= 8
    cols = []
    for title, rows in groups:
        up = (rows[0].get("change_pct") or 0) > 0
        cols.append('<div class="col"><div class="k {}"><span class="tri {}"></span>{}</div>'
                    '<div class="rows">{}</div></div>'.format(
                        "up" if up else "down", "up" if up else "down", e(title), "".join(
                            '<div class="row"><span class="n">{}<span class="p">{}</span></span>{}</div>'.format(
                                e(r["symbol"]), e(_price(r.get("price"))), _change(r.get("change_pct")))
                            for r in rows)))
    body = ('<div class="pill">{}</div><div class="date">{}</div><div class="h">{}</div>'
            '<div class="cols">{}</div>').format(e(series), e(date_text), e(headline), "".join(cols))
    page = (_page(body, prices_note)
            .replace("VAR_GAP", "14px" if big else "8px" if dense else "10px")
            .replace("VAR_SYM", "38px" if big else "28px" if dense else "32px")
            .replace("VAR_PRICE", "24px" if big else "19px" if dense else "21px"))
    try:
        return render(page, "movers")
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print("[post_card] movers card failed: {}".format(" ".join(str(exc).split())[:200]))
        return None
