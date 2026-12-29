#!/usr/bin/env python3
"""Export the live desk for the Quant Lab Live Desk dashboard: today's plan, every strategy's forward record,
the fade versions' equity curves and the trade log, as one JSON file.

The dashboard (a claude.ai Data artifact) reads this file: the 10:05 task runs `export`, uploads the file to the
dashboard and points its datasets at it. The file holds results and P&L, so it is written to ict/dashboard/
(git-ignored) and never to this repo.

  python3 dashboard.py export            # write ict/dashboard/desk.json and print a one-line summary

`export` also writes ict/dashboard/quantlab-desk.json for the research record of the Quant Lab page (plus the Store
catalogue from catalogue.py and the paper deployments from alerts.py, with no plans in them): the same
desk with paper trades only and no live plan (no real-money rows, no meta). The Quant Lab can be shared by link
and is meant to be sold: real-money trades and the day's trade plan (a buy/sell call, which needs SEBI Research
Analyst registration before it can be offered) stay on the private Live Desk.
"""
import argparse
import collections
import json
import os
import sys
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmxm      # noqa: E402
import optbt     # noqa: E402

RESEARCH = os.path.join(mmxm.STATE_DIR, "research")
OUT = os.path.join(mmxm.STATE_DIR, "dashboard", "desk.json")
QL_OUT = os.path.join(mmxm.STATE_DIR, "dashboard", "quantlab-desk.json")
FORWARD_START = "2026-11-26"            # versions.py: the forward record counts from here
CAPITAL = 100000                        # paper account
BAR = {"trades": 30, "pf": 1.3, "dd": -0.20 * CAPITAL}

RULES = {
    "V1 pyramid-avg": "Morning Fade, -20% / +40%, add a lot at +15% and move both stops to the average (the current plan)",
    "V2 pyramid-keep": "Morning Fade, add a lot at +15%, keep the -20% stop",
    "V3 plain": "Morning Fade, 1 lot, -20% stop, +40% target",
    "V4 quick": "Morning Fade, 1 lot, -20% stop, +15% target",
    "V5 pyramid-trail": "Morning Fade with the add; after +40% trail the stop at +25%",
    "V6 plain-trail": "Morning Fade, 1 lot; after +40% trail the stop at +25%",
    "V7 plain-close": "Morning Fade, 1 lot, -20% stop, no target, out at the close",
    "V8 itm": "Morning Fade one strike in the money, 1 lot, -20% / +40%",
    "E1 fade-gap": "Fade only when the opening gap (0.1%+) agrees, 1 lot",
    "E2 gap": "Follow the opening gap instead of fading, 1 lot",
    "E3 turn-short": "Puts after a 5-day rise that turned down yesterday, 1 lot",
    "E4 fade-pulse": "Fade only when PulsEdge pre-market agrees, 1 lot",
    "fade": "Variants: the fade bought at the open, real exchange prices, -20% / +40%",
    "fade-gap": "Variants: fade only when the gap agrees, real prices",
    "gap": "Variants: follow the gap, real prices",
    "or-0.00": "Sweep of the opening range, 5m close back inside, stop at the sweep, 2R",
    "pd-0.00": "Sweep of yesterday's high/low, 5m close back inside, stop at the sweep, 2R",
    "disc-half-touch": "Bias + discount: sell/buy at yesterday's midpoint against the move, target yesterday's far end",
    "disc-half-reclaim": "Bias + discount: wait for a 5m close back on the bias side of the midpoint",
    "disc-pdl-touch": "Bias + discount: at yesterday's low/high, target the midpoint",
    "disc-pdl-reclaim": "Bias + discount: yesterday's low/high, on a 5m reclaim",
    "disc-box": "Bias + discount: a 5m higher low inside the discount, stop yesterday's low/high, target its 75% level",
    "disc-box-half": "disc-box with a partial exit: half at the 75% level, half to yesterday's high/low with the stop at entry",
    "disc-box-run": "disc-box, book half at the 75% level and trail a runner under the last 15 minutes' low",
    "disc-box-add": "disc-box-run plus one add when price breaks yesterday's high/low (after the partial books)",
    "spring-20": "Wyckoff spring: close back above a swept 20-session low, hold 10 sessions",
    "spring-60": "Wyckoff spring: close back above a swept 60-session low, hold 10 sessions",
    "upthrust-20": "Wyckoff upthrust: close back below a swept 20-session high in a tight range, hold 10 sessions",
    "momentum": "Nifty 50 momentum top 10, monthly, cash below the 200-day average",
    "gex-or": ("Gamma read: unreached calls vs puts gamma exposure 2:1 or more (yesterday's open interest), a 5m close "
               "through the opening range the same way, target the biggest unreached strike, stop at the break bar's end"),
    "gex-pd": "Gamma read as gex-or, with yesterday's high and low as the key level",
    "V5 gamma-skip": "V5 pyramid-trail, but no trade when the 10:15 gamma read points against the fade",
}
for _v in ("or-0.00", "ifvg-close-1m-or", "ifvg-close-3m-or", "ifvg-close-5m-or", "ifvg-tap-1m-or"):
    RULES["opt-" + _v] = ("The %s signal bought as the at-the-money option (calls long, puts short), nearest expiry "
                          "4+ days out, 1 lot, in and out with the index trade" % _v)


def read(name):
    p = os.path.join(RESEARCH, name)
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [json.loads(line) for line in f if line.strip()]


def record(values):
    """trades, win rate, average, total, profit factor and worst drawdown of a list of results in time order."""
    v = [x for x in values if x is not None]
    if not v:
        return {"trades": 0, "win": None, "avg": None, "total": 0, "pf": None, "worst_dd": None}
    pos, neg = sum(x for x in v if x > 0), -sum(x for x in v if x < 0)
    eq = peak = dd = 0.0
    for x in v:
        eq += x
        peak = max(peak, eq)
        dd = min(dd, eq - peak)
    return {"trades": len(v), "win": round(sum(1 for x in v if x > 0) / len(v), 3), "avg": round(sum(v) / len(v), 3),
            "total": round(sum(v), 3), "pf": round(pos / neg, 2) if neg else None, "worst_dd": round(dd, 3)}


def readiness(r, unit, back=None):
    """Words for the capital bar: 30+ forward trades, PF 1.3+ forward (and in the backfill where there is one),
    worst rupee drawdown within 20% of the paper account."""
    need = []
    if r["trades"] < BAR["trades"]:
        need.append("%d/%d trades" % (r["trades"], BAR["trades"]))
    if r["trades"] and (r["pf"] is None and r["total"] <= 0 or r["pf"] is not None and r["pf"] < BAR["pf"]):
        need.append("PF below %.1f" % BAR["pf"])
    if back is not None and back["trades"] and (back["pf"] or 0) < BAR["pf"]:
        need.append("backfill PF below %.1f" % BAR["pf"])
    if unit == "Rs" and r["worst_dd"] is not None and r["worst_dd"] < BAR["dd"]:
        need.append("drawdown over 20%")
    if need:
        return "Not yet: " + ", ".join(need)
    # Without a backfill, or a rupee drawdown, only part of the bar can be met.
    if back is None:
        return "Forward bar met: no backfill yet"
    return "Ready" if unit == "Rs" else "Forward and backfill bars met: needs a rupee version"


def backfill_values():
    """{version: [results in time order]} from backfill.py's run of the fixed rules on the pre-forward days."""
    by = collections.defaultdict(list)
    for r in sorted(read("backfill.jsonl"), key=lambda r: (r["day"], r["index"])):
        by[r["version"]].append(r.get("r"))
    return by


def versions_rows():
    rows = sorted(read("versions.jsonl"), key=lambda r: (r["day"], r["index"]))
    names = sorted({k for r in rows for k in r.get("results", {})})
    board, equity = [], []
    for v in names:
        fwd = [r["results"][v] for r in rows if r["day"] >= FORWARD_START and v in r.get("results", {})]
        back = [r["results"][v] for r in rows if r["day"] < FORWARD_START and v in r.get("results", {})]
        f, b = record(fwd), record(back)
        board.append(dict(group="Fade versions", name=v, rule=RULES.get(v, ""), unit="Rs", **f,
                          backfill_trades=b["trades"], backfill_total=b["total"], backfill_pf=b["pf"],
                          status=readiness(f, "Rs", b)))
        cum = 0.0
        by_day = collections.OrderedDict()
        for r in rows:
            if r["day"] >= FORWARD_START and v in r.get("results", {}):
                by_day[r["day"]] = by_day.get(r["day"], 0) + r["results"][v]
        for day, x in by_day.items():
            cum += x
            equity.append({"day": day, "version": v, "cum": round(cum)})
    return board, equity


def back_fields(vals):
    """(backfill record or None, the scoreboard's backfill columns)."""
    b = record(vals) if vals and any(x is not None for x in vals) else None
    return b, dict(backfill_trades=b and b["trades"], backfill_total=b and b["total"], backfill_pf=b and b["pf"])


def simple_rows(log, group, field, unit, versions=None):
    rows = read(log)
    names = versions or sorted({r["version"] for r in rows})
    bf = backfill_values()
    out = []
    for v in names:
        vals = [r.get(field) for r in sorted(rows, key=lambda r: r["day"]) if r["version"] == v]
        f = record(vals)
        b, cols = back_fields(bf.get(v))
        out.append(dict(group=group, name=v, rule=RULES.get(v, RULES.get(v.replace("ifvg-", ""), "")), unit=unit, **f,
                        **cols, status=readiness(f, unit, b)))
    return out


def liquidity_rows():
    rows = read("liquidity-forward.jsonl")
    bf = backfill_values()
    out = []
    for v in sorted({r["version"] for r in rows}):
        sub = sorted((r for r in rows if r["version"] == v), key=lambda r: r["day"])
        daily = any("ret_pct" in r for r in sub)
        vals = [r.get("ret_pct") if daily else r.get("r") for r in sub]
        f = record(vals)
        group = "Wyckoff (multi-day)" if daily else ("Bias + discount" if v.startswith("disc-") else "IFVG (sweep -> inversion)")
        rule = RULES.get(v) or ("Sweep of the %s, close through a fair value gap, %s entry, %s bars" % (
            "opening range" if v.endswith("-or") else "previous day", "retest" if v.count("-") == 2 else v.split("-")[1],
            v.split("-")[-2]))
        b, cols = back_fields(None if daily else bf.get(v))
        out.append(dict(group=group, name=v, rule=rule, unit="%" if daily else "R", **f,
                        **cols, status=readiness(f, "%" if daily else "R", b)))
    return out


def sigopt_rows():
    """The rupee (options) versions of the forward-bar index signals: sigopt.py, forward from 30 Dec 2026."""
    rows = sorted((r for r in read("sigopt.jsonl") if r.get("pnl") is not None), key=lambda r: (r["day"], r["index"]))
    out = []
    for v in sorted({r["version"] for r in rows}):
        f = record([r["pnl"] for r in rows if r["version"] == v and r["phase"] == "f"])
        b, cols = back_fields([r["pnl"] for r in rows if r["version"] == v and r["phase"] == "b"])
        out.append(dict(group="Options versions", name=v, rule=RULES.get(v, ""), unit="Rs", **f, **cols,
                        status=readiness(f, "Rs", b)))
    return out


def gex_rows():
    """The 3-step gamma read (gex.py): gex-or and gex-pd in R, and V5 gamma-skip in rupees, forward from 30 Dec 2026."""
    rows = sorted(read("gex.jsonl"), key=lambda r: (r["day"], r["index"]))
    out = []
    for v in ("gex-or", "gex-pd", "V5 gamma-skip"):
        sub = [r for r in rows if r["version"] == v]
        if not sub:
            continue
        unit, field = ("Rs", "pnl") if v == "V5 gamma-skip" else ("R", "r")
        f = record([r.get(field) for r in sub if r["phase"] == "f"])
        b, cols = back_fields([r.get(field) for r in sub if r["phase"] == "b"])
        out.append(dict(group="Fade versions" if unit == "Rs" else "Gamma read", name=v, rule=RULES[v], unit=unit, **f,
                        **cols, status=readiness(f, unit, b)))
    return out


def variants_rows():
    rows = read("variants-forward.jsonl")
    out = []
    for v in ("fade", "fade-gap", "gap"):
        vals = [None if r.get("real_ret") is None else round(100 * r["real_ret"], 1)
                for r in sorted(rows, key=lambda r: r["day"]) if r["version"] == v and r.get("side")]
        f = record(vals)
        out.append(dict(group="Variants (real prices)", name=v, rule=RULES[v], unit="%", **f,
                        backfill_trades=None, backfill_total=None, backfill_pf=None, status=readiness(f, "%")))
    return out


def momentum_rows():
    rows = read("momentum-paper.jsonl")
    res = [r for r in rows if r.get("type") == "result"]
    vals = [round(100 * r["portfolio"], 2) for r in res]
    f = record(vals)
    hold = [r for r in rows if r.get("type") == "rebalance"]
    picks = ", ".join(p["sym"] for p in hold[-1]["picks"]) if hold and hold[-1].get("invested") else "cash"
    return [dict(group="Momentum portfolio", name="momentum", rule=RULES["momentum"] + ". Holding: " + picks, unit="%", **f,
                 backfill_trades=None, backfill_total=None, backfill_pf=None,
                 status="Not yet: %d finished month%s" % (len(res), "" if len(res) == 1 else "s"))]


def trades_rows():
    path = os.path.join(mmxm.STATE_DIR, "journal.jsonl")
    rows = []
    if os.path.exists(path):
        with open(path) as f:
            js = [json.loads(line) for line in f if line.strip()]
        for j in js:
            if j.get("market") != "india":
                continue
            pnl = j.get("pnl")
            if pnl is None and j.get("exit") is not None and j.get("qty"):
                pnl = (j["exit"] - j["entry"]) * j["qty"]      # index ideas have no quantity: no rupee P&L
            real = j.get("real") or "real" in j.get("setup", "")
            rows.append({"id": j["id"], "day": j["day"], "contract": j.get("contract") or j.get("symbol"),
                         "setup": j.get("setup", ""), "money": "real" if real else "paper",
                         "entry": j.get("entry"), "exit": j.get("exit"), "qty": j.get("qty"),
                         "pnl": None if pnl is None else round(pnl), "status": j.get("status", "")})
    return sorted(rows, key=lambda r: (r["day"], r["id"]), reverse=True)


def plan_rows():
    cfg = {}
    try:
        with open(os.path.join(mmxm.STATE_DIR, "config-india.json")) as f:
            cfg = json.load(f)
    except OSError:
        pass
    p = optbt.params(cfg, argparse.Namespace())
    pulse = {r.get("day"): r for r in read("premarket-log.jsonl")}
    out = []
    for name in ("SENSEX", "NIFTY"):
        t = optbt.today_plan(name, p)
        est, k = t["premium"], t["kind"]
        pl = pulse.get(str(t["day"]), {})
        out.append({"index": name, "day": str(t["day"]), "direction": "PUTS" if k == "PE" else "CALLS",
                    "contract": "%s %s %d %s" % (name, t["expiry"].strftime("%d %b").upper(), t["strike"], k),
                    "premium": round(est, 1), "stop": round(est * (1 - p["stop"]), 1),
                    "target": round(est * (1 + p["target"]), 1), "add": round(est * (1 + p["add_step"]), 1),
                    "avg_stop": round(est * (1 + p["add_step"] / 2), 1), "spot": round(t["spot"], 1),
                    "five_ago": round(t["five"], 1), "prev_close": round(t["prev"], 1), "lot": t["lot"],
                    "pulse": pl.get("sentiment", "not logged"),
                    "pulse_agrees": {True: "agrees", False: "disagrees"}.get(pl.get("agree"), "neutral")})
    return out


def paper_only(desk):
    """The Quant Lab copy of the desk: scoreboard and equity as they are, paper trades only, no plan, no meta."""
    return {"plan": [], "scoreboard": desk["scoreboard"], "equity": desk["equity"],
            "trades": [t for t in desk["trades"] if t.get("money") != "real"], "exported": desk["exported"]}


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(path + ".part", path)


def cmd_export(args):
    board, equity = versions_rows()
    board += variants_rows()
    board += simple_rows("sweep-forward.jsonl", "Sweep and reclaim", "r", "R", ["or-0.00", "pd-0.00"])
    board += liquidity_rows()
    board += sigopt_rows()
    board += gex_rows()
    board += momentum_rows()
    desk = {"plan": plan_rows(), "scoreboard": board, "equity": equity, "trades": trades_rows(),
            "exported": datetime.now().astimezone().isoformat(timespec="seconds")}
    with open(os.path.abspath(__file__)) as f:
        code = f.read()
    desk["meta"] = [{"label": "dashboard.py", "value": code, "type": "code", "lang": "python"},
                    {"label": "Inputs", "value": "the paper journal and the forward-test logs in ict/research (private)"}]
    write(OUT, desk)
    import factsheet                    # noqa: E402  (imports this module, so it is loaded here)
    ql = paper_only(desk)
    ql["factsheets"] = factsheet.build()
    import catalogue                    # noqa: E402
    import alerts                       # noqa: E402
    ql["store"] = {"families": catalogue.listing(ql["factsheets"]), "proposed_names": catalogue.PROPOSED}
    ql["deployments"] = alerts.board(alerts.load_deployments(), ql["factsheets"], alerts.read_outbox(),
                                     alerts.sent_ids())
    write(QL_OUT, ql)
    best = max((r for r in board if r["group"] == "Fade versions"), key=lambda r: r["total"], default=None)
    print("dashboard: %d strategies, %d trades, best fade version %s %+.0f -> %s" % (
        len(board), len(desk["trades"]), best["name"] if best else "-", best["total"] if best else 0, OUT))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("export")
    a = ap.parse_args(argv)
    return {"export": cmd_export}[a.cmd](a)


if __name__ == "__main__":
    main()
