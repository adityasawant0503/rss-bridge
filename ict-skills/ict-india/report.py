#!/usr/bin/env python3
"""Strategy research reports: a formal, printable report per strategy, built from its factsheet.

The report has a summary and verdict against the capital bar, key figures, the equity curve and drawdown, the exact
rules, the data and scoring method, forward and backfill statistics, results by index and by month, robustness
(a bootstrap of the trades), what can go wrong, disclosures and document control (code version, data dates). It is
the base for the research report SEBI asks a black-box algo provider to keep for each algo.

  python3 report.py build                  # the candidates: strategies that met at least the forward bar, the
                                           # current paper plan (V1), the best fade version and their rupee versions
  python3 report.py build --name or-0.00   # one strategy
  python3 report.py build --all            # every strategy

Writes ict/research/reports/<id>.pdf (and <id>.html with --html; private: results stay out of this repo). The PDF is printed
with the pre-installed Chromium through Node's Playwright. In the PulsEdge design (brand.py): Anek Latin, embedded
from ict/market/fonts/AnekLatin.ttf (downloaded once, SIL Open Font License), one blue, black and greys.
"""
import argparse
import base64
import html
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmxm        # noqa: E402
import factsheet   # noqa: E402
import brand       # noqa: E402

OUT_DIR = os.path.join(mmxm.STATE_DIR, "research", "reports")
FONT = os.path.join(mmxm.STATE_DIR, "market", "fonts", "AnekLatin.ttf")
PLAN = "V1 pyramid-avg"
INK, VIOLET, GREY, RED, GREEN, LINE, MUTED = brand.INK, brand.BLUE, "#9e9e9e", brand.RED, brand.GREEN, brand.LINE, brand.MUTED

esc = html.escape


def money(x, unit, signed=True):
    if x is None:
        return "–"
    if unit == "Rs":
        s = "₹" + format(abs(round(x)), ",")
        return ("−" if x < 0 else "+" if signed else "") + s
    return ("−" if x < 0 else "+" if signed else "") + "%.2f%s" % (abs(x), "R" if unit == "R" else "%")


def num(x, d=2):
    return "–" if x is None else ("∞" if x >= 99 else "%.*f" % (d, x))


def pct(x, d=0):
    return "–" if x is None else "%.*f%%" % (d, 100 * x)


def day(s, year=True):
    if not s:
        return "–"
    d = date.fromisoformat(s)
    return d.strftime("%-d %b %Y") if year else d.strftime("%-d %b")


def nice_ticks(lo, hi, n=5):
    span = hi - lo or 1.0
    raw = span / n
    mag = 10 ** len(str(int(raw))) / 10 if raw >= 1 else 10 ** -len(str(int(1 / raw)))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10)), key=lambda s: abs(span / s - n))
    t = (lo // step) * step
    out = []
    while t <= hi + 1e-9:
        if t >= lo - 1e-9:
            out.append(round(t, 6))
        t += step
    return out


def axis_fmt(v, unit):
    if unit == "Rs":
        return "₹0" if abs(v) < 1 else ("−" if v < 0 else "") + "₹%gk" % round(abs(v) / 1000, 1)
    return ("0" if abs(v) < 1e-9 else ("−" if v < 0 else "") + "%g" % round(abs(v), 1)) + ("R" if unit == "R" else "%")


def charts(sheet, W=680, H1=230, H2=96):
    """(equity SVG, drawdown SVG) of the daily results: backfill dashed grey, forward solid violet."""
    D = sheet["daily"]
    if len(D) < 2:
        return "", ""
    cum, c = [], 0.0
    for d in D:
        c += d["v"]
        cum.append(c)
    pk, dd = 0.0, []
    for v in cum:
        pk = max(pk, v)
        dd.append(v - pk)
    n, m = len(D), {"l": 52, "r": 10, "t": 8, "b": 22}
    X = lambda i: m["l"] + i / (n - 1) * (W - m["l"] - m["r"])

    def frame(vals, H):
        lo, hi = min(min(vals), 0), max(max(vals), 0)
        pad = (hi - lo) * 0.06 or 1
        y0, y1 = lo - pad, hi + pad
        Y = lambda v: m["t"] + (1 - (v - y0) / (y1 - y0)) * (H - m["t"] - m["b"])
        parts = []
        for t in nice_ticks(y0, y1, 4):
            parts.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="%s"/>' % (m["l"], W - m["r"], Y(t), Y(t), LINE))
            parts.append('<text x="%d" y="%.1f" text-anchor="end">%s</text>' % (m["l"] - 6, Y(t) + 3.5, esc(axis_fmt(t, sheet["unit"]))))
        for i in sorted({0, (n - 1) // 2, n - 1}):
            anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
            parts.append('<text x="%.1f" y="%d" text-anchor="%s">%s</text>' % (X(i), H - 6, anchor, esc(day(D[i]["d"], False))))
        parts.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="%s"/>' % (m["l"], W - m["r"], Y(0), Y(0), MUTED))
        return Y, "".join(parts)

    Y, grid = frame(cum, H1)
    last_b = max((i for i, d in enumerate(D) if d["p"] == "b"), default=-1)
    lines = []
    if last_b >= 0:
        pts = " ".join("%.1f,%.1f" % (X(i), Y(cum[i])) for i in range(last_b + 1))
        lines.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.6" stroke-dasharray="4 3"/>' % (pts, GREY))
    if last_b < n - 1:
        pts = " ".join("%.1f,%.1f" % (X(i), Y(cum[i])) for i in range(max(last_b, 0), n))
        lines.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2.2"/>' % (pts, VIOLET))
    eq = '<svg viewBox="0 0 %d %d" class="chart">%s%s</svg>' % (W, H1, grid, "".join(lines))
    Y2, grid2 = frame(dd, H2)
    bw = max(1.0, (W - m["l"] - m["r"]) / n * 0.7)
    bars = "".join('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (
        X(i) - bw / 2, Y2(0), bw, max(0.5, Y2(v) - Y2(0)), RED) for i, v in enumerate(dd) if v < 0)
    return eq, '<svg viewBox="0 0 %d %d" class="chart">%s%s</svg>' % (W, H2, grid2, bars)


def months(sheet):
    out = {}
    for d in sheet["daily"]:
        e = out.setdefault(d["d"][:7], {"v": 0.0, "n": 0, "p": "b"})
        e["v"] += d["v"]
        e["n"] += d["n"]
        if d["p"] == "f":
            e["p"] = "f"
    return out


def verdict(sheet, sheets):
    st = sheet["status"]
    if st == "Ready":
        return "Cleared every part of the capital bar.", "ok"
    opt = sheets.get("opt-" + sheet["name"])
    tail = ""
    if opt and opt["backfill"]:
        b = opt["backfill"]
        tail = (" Traded as the at-the-money option (its rupee version, %s), the same signals made %s over %d past "
                "trades with a profit factor of %s." % (opt["name"], money(b["total"], "Rs"), b["trades"], num(b["pf"])))
    if st.startswith("Forward and backfill"):
        return ("Passes the forward and backfill profit-factor tests in index risk units, before costs. It is not offered: "
                "risk units can't meet the rupee drawdown check." + tail), "mid"
    if st.startswith("Forward"):
        return "Meets the forward half of the bar but has no backfill, so it is not offered." + tail, "mid"
    return "It stays in the forward test until it meets the bar: %s." % st.replace("Not yet: ", "") + tail, "no"


def stat_rows(sheet):
    u, f, b = sheet["unit"], sheet["forward"], sheet["backfill"]
    rows = [("Period", lambda s: "%s – %s" % (day(s["start"], False), day(s["end"], False)) if s.get("start") else "–"),
            ("Trades", lambda s: str(s["trades"])), ("Win rate", lambda s: pct(s["win"])),
            ("Average win", lambda s: money(s["avg_win"], u)), ("Average loss", lambda s: money(s["avg_loss"], u)),
            ("Payoff (win ÷ loss)", lambda s: num(s["payoff"])), ("Profit factor", lambda s: num(s["pf"])),
            ("Expectancy per trade", lambda s: money(s["avg"], u)), ("Total", lambda s: money(s["total"], u)),
            ("Worst drawdown", lambda s: money(s["worst_dd"], u)), ("Best trade", lambda s: money(s["best"], u)),
            ("Worst trade", lambda s: money(s["worst"], u)), ("Longest losing run", lambda s: str(s["streak"]))]
    head = "<tr><th>Measure</th><th class=r>Forward</th>%s</tr>" % ("<th class=r>Backfill</th>" if b else "")
    body = "".join("<tr><td>%s</td><td class=r>%s</td>%s</tr>" % (l, fn(f), "<td class=r>%s</td>" % fn(b) if b else "")
                   for l, fn in rows)
    return head + body


def robust_rows(sheet):
    u, rb = sheet["unit"], sheet.get("robust") or {}
    cols = [(l, rb.get(k)) for l, k in (("Forward", "forward"), ("All days", "all")) if rb.get(k)]
    if not cols:
        return None
    rows = [("Chance it lost money overall", lambda r: pct(r["p_loss"])),
            ("Profit factor, 90% range", lambda r: "%s – %s" % (num(r["pf_lo"]), num(r["pf_hi"]))),
            ("Average trade, 90% range", lambda r: "%s to %s" % (money(r["avg_lo"], u), money(r["avg_hi"], u))),
            ("Worst drawdown, typical", lambda r: money(r["dd_mid"], u)),
            ("Worst drawdown, bad case (1 in 20)", lambda r: money(r["dd_bad"], u)),
            ("t-statistic of the average trade", lambda r: num(r["t"]))]
    head = "<tr><th>Measure</th>%s</tr>" % "".join("<th class=r>%s (%d trades)</th>" % (l, r["trades"]) for l, r in cols)
    return head + "".join("<tr><td>%s</td>%s</tr>" % (l, "".join("<td class=r>%s</td>" % fn(r) for _, r in cols))
                          for l, fn in rows)


def git_version():
    try:
        return subprocess.run(["git", "-C", HERE, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=10).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


CSS = """
@page { size: A4; margin: 14mm 14mm 16mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font: 400 10pt/1.42 "Anek Latin", "Noto Sans", Arial, sans-serif; color: %(ink)s; font-synthesis: none; }
.mono, td.r, th.r, .kpi b, .docno { font-stretch: 84%%; font-variant-numeric: tabular-nums lining-nums; }
header.top { display: flex; justify-content: space-between; align-items: center; padding-bottom: 3mm; border-bottom: .5mm solid %(ink)s; }
.brand { display: flex; align-items: center; gap: 2.2mm; font-stretch: 125%%; font-weight: 700; font-size: 13pt; letter-spacing: -.03em; color: %(violet)s; }
.brand small { font-stretch: 100%%; font-weight: 400; letter-spacing: 0; color: %(muted)s; font-size: 9.5pt; }
.docno { font-size: 9pt; color: %(muted)s; text-align: right; }
h1 { font-stretch: 125%%; font-weight: 700; font-size: 27pt; line-height: 1; letter-spacing: -.035em; margin: 5mm 0 1.5mm; }
.fam { color: %(muted)s; font-size: 10.4pt; margin-top: 5mm; }
.rule { font-size: 12pt; color: #333; margin: 1mm 0 4mm; }
h2 { font-stretch: 125%%; font-weight: 700; font-size: 14pt; letter-spacing: -.025em; margin: 5mm 0 1.6mm; padding-top: 1.6mm; border-top: .5mm solid %(ink)s; break-after: avoid; }
h3 { font-size: 11pt; font-weight: 600; margin: 4mm 0 1mm; break-after: avoid; }
p { margin: 1.2mm 0; }
.verdict { border-left: 1.2mm solid %(ink)s; background: #f2f2f2; padding: 3mm 4mm; margin: 3mm 0; border-radius: 1mm; }
.verdict.ok { border-color: %(violet)s; } .verdict.no { border-color: %(ink)s; }
.verdict b { display: block; font-size: 11pt; font-weight: 600; margin-bottom: .5mm; }
.kpis { display: grid; grid-template-columns: repeat(6, 1fr); border-top: .25mm solid %(line)s; border-bottom: .25mm solid %(line)s; margin: 3mm 0; }
.kpi { padding: 2.5mm 2mm 2.5mm 0; }
.kpi span { display: block; font-size: 9pt; color: %(muted)s; }
.kpi b { display: block; font-size: 16pt; font-weight: 600; letter-spacing: -.01em; }
.pos { color: %(green)s; } .neg { color: %(red)s; }
svg.chart { width: 100%%; height: auto; display: block; font: 8.5pt "Anek Latin", Arial, sans-serif; font-stretch: 84%%; fill: %(muted)s; }
.legend { font-size: 9pt; color: %(muted)s; }
.legend i { display: inline-block; width: 16px; height: 0; border-top: 2px solid %(violet)s; vertical-align: middle; margin: 0 4px 0 10px; }
.legend i.b { border-top: 2px dashed %(grey)s; }
table { width: 100%%; border-collapse: collapse; font-size: 9.2pt; break-inside: avoid; }
th { text-align: left; font-weight: 500; color: %(muted)s; border-bottom: .5mm solid %(ink)s; padding: 1mm 1.6mm; }
td { border-bottom: .25mm solid %(line)s; padding: 1mm 1.6mm; }
.r { text-align: right; white-space: nowrap; }
.keep { break-inside: avoid; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 6mm; }
.checks td:first-child { width: 22px; }
.ck { display: inline-block; width: 15px; height: 15px; border-radius: 50%%; color: #333; text-align: center; font: 700 9px/15px Arial; background: %(line)s; }
.ck.y { background: %(violet)s; color: #fff; } .ck.n { background: %(ink)s; color: #fff; }
ul { margin: 1mm 0; padding-left: 5mm; } li { margin: .6mm 0; }
.fine { font-size: 8.8pt; color: #333; }
.fine p { margin: 1.2mm 0; }
.page-break { break-before: page; }
.control { font-size: 8.8pt; } .control td { padding: .7mm 1.6mm; }
.control td:first-child { color: %(muted)s; width: 34%%; }
""" % {"ink": INK, "line": LINE, "muted": MUTED, "violet": VIOLET, "red": RED, "green": GREEN, "grey": GREY}

LOGO = brand.mark_svg(brand.ON_WHITE, height=22)


_FONT = []


def font_face():
    """Anek Latin as an embedded variable font (every weight and width), fetched once into ict/market/fonts."""
    if not _FONT:
        if not os.path.exists(FONT):
            try:
                os.makedirs(os.path.dirname(FONT), exist_ok=True)
                with urllib.request.urlopen(brand.FONT_TTF, timeout=40) as r, open(FONT, "wb") as f:
                    f.write(r.read())
            except OSError:
                pass
        css = ""
        if os.path.exists(FONT):
            with open(FONT, "rb") as f:
                css = ('@font-face { font-family: "Anek Latin"; src: url(data:font/ttf;base64,%s) format("truetype"); '
                       'font-weight: 100 800; font-stretch: 75%% 125%%; }' % base64.b64encode(f.read()).decode())
        _FONT.append(css)
    return _FONT[0]


def render(sheet, sheets, exported, version):
    u, f, b = sheet["unit"], sheet["forward"], sheet["backfill"]
    today = datetime.now().astimezone().strftime("%-d %b %Y")
    docno = "QL-RR-%s-%s" % (sheet["id"].upper(), datetime.now().astimezone().strftime("%Y%m%d"))
    text, tone = verdict(sheet, sheets)
    H = f if f["trades"] or not b else b
    lab = "Forward" if H is f else "Backfill"
    kpis = [(lab + " result", money(H["total"], u), "pos" if H["total"] > 0 else "neg" if H["total"] < 0 else ""),
            ("Profit factor", num(H["pf"]), ""), ("Win rate", pct(H["win"]), ""), (lab + " trades", str(H["trades"]), ""),
            ("Worst drawdown", money(H["worst_dd"], u), "neg" if (H["worst_dd"] or 0) < 0 else ""),
            ("Expectancy", money(H["avg"], u), "pos" if (H["avg"] or 0) > 0 else "neg" if (H["avg"] or 0) < 0 else "")]
    eq, ddsvg = charts(sheet)
    has_b = any(d["p"] == "b" for d in sheet["daily"])
    legend = '<span class="legend">%s<i></i>Forward</span>' % ('<i class="b"></i>Backfill' if has_b else "")
    checks = "".join('<tr><td><span class="ck %s">%s</span></td><td>%s</td><td class=r>%s</td></tr>' % (
        {True: "y", False: "n", None: ""}[c["pass"]], {True: "✓", False: "✕", None: "–"}[c["pass"]], esc(c["check"]),
        "not measured" if c["pass"] is None else "–" if c["value"] is None else
        money(c["value"], u) if "drawdown" in c["check"].lower() else str(c["value"]) if "trades" in c["check"] else num(c["value"]))
        for c in sheet["bar"])
    idx = "".join("<tr><td>%s</td><td class=r>%d</td><td class=r>%s</td><td class=r>%s</td><td class=r>%s</td>%s</tr>" % (
        esc(k), r["forward"]["trades"], pct(r["forward"]["win"]), num(r["forward"]["pf"]),
        money(r["forward"]["total"], u) if r["forward"]["trades"] else "–",
        "<td class=r>%s</td><td class=r>%s</td>" % (num(r["backfill"]["pf"]), money(r["backfill"]["total"], u)) if b else "")
        for k, r in sheet["by_index"].items())
    idx_head = "<tr><th>Index</th><th class=r>Trades</th><th class=r>Win</th><th class=r>PF</th><th class=r>Forward</th>%s</tr>" % (
        "<th class=r>Backfill PF</th><th class=r>Backfill</th>" if b else "")
    mon = "".join("<tr><td>%s%s</td><td class=r>%d</td><td class='r %s'>%s</td></tr>" % (
        date.fromisoformat(k + "-01").strftime("%b %Y"), " <span style='color:%s'>backfill</span>" % MUTED if e["p"] == "b" else "",
        e["n"], "pos" if e["v"] > 0 else "neg" if e["v"] < 0 else "", money(e["v"], u)) for k, e in months(sheet).items())
    rob = robust_rows(sheet)
    rb = sheet.get("robust") or {}
    t = (rb.get("all") or rb.get("forward") or {}).get("t")
    risks = list(sheet.get("risks") or [])
    risks.append("Small sample: %d forward trade%s%s. Results this short can be luck." % (
        f["trades"], "" if f["trades"] == 1 else "s", " since " + day(f["start"]) if f.get("start") else ""))
    if b and b["pf"] is not None and f["pf"] is not None and b["pf"] < f["pf"]:
        risks.append("The backfill was weaker than the forward test (profit factor %s against %s): recent days may "
                     "flatter it." % (num(b["pf"]), num(f["pf"])))
    fonts = font_face()
    unit_word = {"Rs": "₹ per trade, 1 exchange lot", "R": "risk units (R) per trade, at index level", "%": "% per trade"}[u]
    data_through = sheet["daily"][-1]["d"] if sheet["daily"] else None
    return """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>%(title)s</title>
<style>%(fonts)s%(css)s</style></head><body>
<header class="top"><div class="brand">%(logo)s Quant Lab <small>Research</small></div>
<div class="docno">Strategy research report · %(docno)s<br>%(today)s · paper research</div></header>
<div class="fam">%(group)s</div><h1>%(name)s</h1><p class="rule">%(rule)s</p>
<div class="verdict %(tone)s"><b>%(head)s</b>%(verdict)s</div>
<div class="kpis">%(kpis)s</div>
<p class="legend" style="margin:6px 0 2px">Cumulative result, %(unit_word)s, per trading day %(legend)s</p>%(eq)s
<p class="legend" style="margin:8px 0 2px">Drawdown from the running peak</p>%(dd)s
<h2>The capital bar</h2>
<p>Before any strategy can be offered it must show 30 or more forward trades, a profit factor of 1.3 or more both
forward and on the backfill, and a worst drawdown within 20%% of a ₹1 lakh paper account. Risk-unit and percentage
strategies can't be measured on the last check.</p>
<table class="checks">%(checks)s</table>

<h2 class="page-break">Rules</h2>
<h3>How it trades</h3><p>%(how)s</p><p><b>This version:</b> %(rule)s</p>
<h3>Data and scoring</h3><p>%(method)s</p>%(bnote)s
<p>Results are in %(unit_word)s. The forward test counts each finished day after the rules were fixed, scored the same
way every day with no discretion. The backfill is the same rules run on earlier days.</p>
<h2>Results</h2>
<div class="two"><div><h3>Statistics</h3><table>%(stats)s</table></div>
<div><h3>By index</h3><table>%(idx_head)s%(idx)s</table><h3>By month</h3>
<table><tr><th>Month</th><th class=r>Trades</th><th class=r>Result</th></tr>%(mon)s</table></div></div>
%(robust)s
<div class=keep><h2>What can go wrong</h2><ul>%(risks)s</ul></div>

<div class=keep><h2>Disclosures</h2><div class="fine">
<p><b>Not registered, not advice.</b> Quant Lab is not registered with SEBI as a research analyst or investment
adviser. This report is paper research for education. It is not investment advice, an offer or a recommendation to
buy or sell any security or derivative.</p>
<p><b>Hypothetical results.</b> No real orders were placed. Fills are modelled as described above, with the costs
stated; real prices, spreads, slippage and charges differ, sometimes by more than 10%% at the open. Past results, real
or hypothetical, don't predict future results.</p>
<p><b>Derivatives are risky.</b> SEBI's study found that 9 out of 10 individual traders in equity futures and options
incurred net losses. Options can lose their whole premium.</p>
<p><b>Conflicts of interest.</b> The author paper-trades the Morning Fade every trading day and may trade index
options personally.</p>
<p><b>Use of AI.</b> The research code, the data processing and this report were prepared with the help of an AI
assistant under the author's direction. Every figure can be reproduced from the code version and data dates below.</p>
<p><b>Data.</b> Index bars: Yahoo Finance (unofficial, can lag). Option prices: the NSE and BSE daily derivatives
files. Nifty, Sensex and Bank Nifty are index names of their owners, used here only to describe the data; Quant Lab
is not affiliated with NSE, BSE or their index providers.</p></div></div>
<div class=keep><h2>Document control</h2><table class="control">
<tr><td>Document</td><td>%(docno)s</td></tr>
<tr><td>Strategy</td><td>%(name)s (%(group)s)</td></tr>
<tr><td>Status against the bar</td><td>%(status)s</td></tr>
<tr><td>Forward test</td><td>%(fwd_period)s</td></tr>
<tr><td>Backfill</td><td>%(bk_period)s</td></tr>
<tr><td>Data through</td><td>%(through)s</td></tr>
<tr><td>Report generated</td><td>%(exported)s</td></tr>
<tr><td>Code version</td><td>%(version)s (ict-skills, factsheet.py and report.py)</td></tr>
<tr><td>Prepared by</td><td>Quant Lab Research</td></tr></table></div>
</body></html>""" % {
        "title": esc("%s research report" % sheet["name"]), "fonts": fonts, "css": CSS, "logo": LOGO, "docno": docno,
        "today": today, "group": esc(sheet["group"]), "name": esc(sheet["name"]), "rule": esc(sheet["rule"]),
        "tone": tone, "head": "Cleared the bar" if tone == "ok" else "Not offered", "verdict": esc(text),
        "kpis": "".join('<div class="kpi"><span>%s</span><b class="%s">%s</b></div>' % (l, c, v) for l, v, c in kpis),
        "unit_word": unit_word, "legend": legend, "eq": eq, "dd": ddsvg, "checks": checks,
        "how": esc(sheet.get("how") or ""), "method": esc(sheet.get("method") or ""),
        "bnote": "<p><b>About the backfill:</b> %s</p>" % esc(sheet["backfill_note"]) if sheet.get("backfill_note") else "",
        "stats": stat_rows(sheet), "idx_head": idx_head, "idx": idx, "mon": mon,
        "robust": "" if not rob else ("<div class=keep><h2>How much could be luck</h2><p>The trades are resampled 1,000 times with "
                                      "replacement to see how the result could have turned out with the same edge and "
                                      "different luck.</p><table>%s</table><p>%s</p>" % (
                                          rob, "" if t is None else "A t-statistic above 2 is the usual sign that an "
                                          "average this size is unlikely to be luck alone; this one is %s." % num(t))) + "</div>",
        "risks": "".join("<li>%s</li>" % esc(r) for r in risks), "status": esc(sheet["status"]),
        "fwd_period": "%s to %s, %d trades" % (day(f["start"]), day(f["end"]), f["trades"]) if f.get("start") else "not started",
        "bk_period": "%s to %s, %d trades" % (day(b["start"]), day(b["end"]), b["trades"]) if b else "none",
        "through": day(data_through), "exported": esc(exported), "version": esc(version)}


PRINT_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const jobs = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
  const b = await chromium.launch();
  const p = await b.newPage();
  for (const [src, dst, docno] of jobs) {
    await p.goto('file://' + src, { waitUntil: 'load' });
    await p.evaluate(() => document.fonts.ready);
    await p.pdf({ path: dst, format: 'A4', printBackground: true, preferCSSPageSize: true, displayHeaderFooter: true,
      headerTemplate: '<span></span>',
      footerTemplate: '<div style="font:7.5px Arial;color:#5c5c5c;width:100%;padding:0 14mm;display:flex;justify-content:space-between">' +
        '<span>' + docno + ' · Paper research, not investment advice</span><span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>',
      margin: { top: '14mm', bottom: '16mm', left: '14mm', right: '14mm' } });
  }
  await b.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


def pick(sheets, args):
    if args.all:
        return list(sheets.values())
    if args.name:
        s = sheets.get(args.name) or next((x for x in sheets.values() if x["id"] == factsheet.slug(args.name)), None)
        if not s:
            sys.exit("no strategy called %r (try: factsheet.py list)" % args.name)
        return [s]
    names = {n for n, s in sheets.items() if s["status"] == "Ready" or s["status"].startswith("Forward")}
    names.add(PLAN)
    fade = [s for s in sheets.values() if s["group"] == "Fade versions"]
    if fade:
        names.add(max(fade, key=lambda s: s["forward"]["total"])["name"])
    names |= {"opt-" + n for n in list(names) if "opt-" + n in sheets}
    return [sheets[n] for n in sorted(names) if n in sheets]


def cmd_build(args):
    sheets = {s["name"]: s for s in factsheet.build()}
    exported = datetime.now().astimezone().isoformat(timespec="seconds")
    version = git_version()
    os.makedirs(OUT_DIR, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        for s in pick(sheets, args):
            page = render(s, sheets, exported, version)
            path = os.path.join(OUT_DIR if args.html else tmp, s["id"] + ".html")
            with open(path, "w") as f:
                f.write(page)
            jobs.append([path, os.path.join(OUT_DIR, s["id"] + ".pdf"),
                         "QL-RR-%s-%s" % (s["id"].upper(), exported[:10].replace("-", ""))])  # same as render()
        if not args.no_pdf:
            js, jl = os.path.join(tmp, "print.js"), os.path.join(tmp, "jobs.json")
            with open(js, "w") as f:
                f.write(PRINT_JS)
            with open(jl, "w") as f:
                json.dump(jobs, f)
            subprocess.run(["node", js, jl], check=True, timeout=600)
    for src, dst, _ in jobs:
        print("report: %s" % (src if args.no_pdf else dst))
    print("%d report%s -> %s" % (len(jobs), "" if len(jobs) == 1 else "s", OUT_DIR))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--name")
    b.add_argument("--all", action="store_true")
    b.add_argument("--html", action="store_true", help="also keep the HTML next to the PDF")
    b.add_argument("--no-pdf", action="store_true", help="skip the PDF (with --html: the HTML only)")
    a = ap.parse_args(argv)
    {"build": cmd_build}[a.cmd](a)


if __name__ == "__main__":
    main()
