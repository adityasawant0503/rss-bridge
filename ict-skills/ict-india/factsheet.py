#!/usr/bin/env python3
"""Strategy factsheets: one tear sheet per strategy under test, built from the forward-test logs.

Each factsheet holds the strategy's rule, its status against the capital bar, forward and backfill statistics
(trades, win rate, average win and loss, payoff, profit factor, expectancy, drawdown, losing streak, best and
worst day), the split by index, and the daily results in time order (the page draws the equity curve, the
drawdown and the monthly table from them).

  python3 factsheet.py show "V1 pyramid-avg"     # print one factsheet as text
  python3 factsheet.py list                      # every strategy with its status

`dashboard.py export` puts the factsheets into ict/dashboard/quantlab-desk.json for the Quant Lab's strategy
pages. They hold paper research only (no journal rows), and like every result they stay out of this repo.
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dashboard as D   # noqa: E402

LOTS = {"NIFTY": 65, "SENSEX": 20, "BANKNIFTY": 30}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def stats(values):
    """The tear-sheet numbers for a list of results in time order (None = no trade, skipped)."""
    v = [x for x in values if x is not None]
    base = D.record(v)
    if not v:
        return dict(base, wins=0, losses=0, avg_win=None, avg_loss=None, payoff=None, best=None, worst=None, streak=0)
    wins, losses = [x for x in v if x > 0], [x for x in v if x < 0]
    run = streak = 0
    for x in v:
        run = run + 1 if x < 0 else 0
        streak = max(streak, run)
    avg_win = sum(wins) / len(wins) if wins else None
    avg_loss = sum(losses) / len(losses) if losses else None
    return dict(base, wins=len(wins), losses=len(losses),
                avg_win=None if avg_win is None else round(avg_win, 3),
                avg_loss=None if avg_loss is None else round(avg_loss, 3),
                payoff=round(avg_win / -avg_loss, 2) if avg_win and avg_loss else None,
                best=round(max(v), 3), worst=round(min(v), 3), streak=streak)


def series():
    """Every strategy's results as (name, group, unit, rows), each row {day, index, v, phase, outlay}."""
    out = []
    ver = sorted(D.read("versions.jsonl"), key=lambda r: (r["day"], r["index"]))
    for name in sorted({k for r in ver for k in r.get("results", {})}):
        rows = [{"day": r["day"], "index": r["index"], "v": r["results"][name],
                 "phase": "f" if r["day"] >= D.FORWARD_START else "b",
                 "outlay": round(r["entry"] * LOTS.get(r["index"], 1)) if r.get("entry") else None}
                for r in ver if name in r.get("results", {})]
        out.append((name, "Fade versions", "Rs", rows))
    var = sorted(D.read("variants-forward.jsonl"), key=lambda r: (r["day"], r["index"]))
    for name in ("fade", "fade-gap", "gap"):
        rows = [{"day": r["day"], "index": r["index"], "v": round(100 * r["real_ret"], 1), "phase": "f", "outlay": None}
                for r in var if r["version"] == name and r.get("side") and r.get("real_ret") is not None]
        out.append((name, "Variants (real prices)", "%", rows))
    sw = sorted(D.read("sweep-forward.jsonl"), key=lambda r: (r["day"], r["index"]))
    for name in ("or-0.00", "pd-0.00"):
        rows = [{"day": r["day"], "index": r["index"], "v": r["r"], "phase": "f", "outlay": None}
                for r in sw if r["version"] == name and r.get("r") is not None]
        out.append((name, "Sweep and reclaim", "R", rows))
    liq = sorted(D.read("liquidity-forward.jsonl"), key=lambda r: (r["day"], r["index"]))
    for name in sorted({r["version"] for r in liq}):
        sub = [r for r in liq if r["version"] == name]
        daily = any("ret_pct" in r for r in sub)
        key = "ret_pct" if daily else "r"
        rows = [{"day": r["day"], "index": r["index"], "v": r[key], "phase": "f", "outlay": None}
                for r in sub if r.get(key) is not None]
        group = "Wyckoff (multi-day)" if daily else ("Bias + discount" if name.startswith("disc-") else "IFVG (sweep -> inversion)")
        out.append((name, group, "%" if daily else "R", rows))
    return out


def bar_checks(fwd, back, unit):
    """The capital bar as four checks: True passed, False failed, None not measurable for this strategy."""
    return [
        {"check": "30+ forward trades", "pass": fwd["trades"] >= D.BAR["trades"], "value": fwd["trades"]},
        {"check": "Forward profit factor 1.3+", "pass": bool(fwd["trades"]) and (fwd["pf"] if fwd["pf"] is not None else (99 if fwd["total"] > 0 else 0)) >= D.BAR["pf"],
         "value": fwd["pf"]},
        {"check": "Backfill profit factor 1.3+", "pass": None if back is None else bool(back["trades"]) and (back["pf"] or 0) >= D.BAR["pf"],
         "value": None if back is None else back["pf"]},
        {"check": "Drawdown within 20% of the paper account", "pass": None if unit != "Rs" else (fwd["worst_dd"] or 0) >= D.BAR["dd"],
         "value": fwd["worst_dd"] if unit == "Rs" else None},
    ]


def build():
    sheets, seen = [], set()
    liq_rules = {x["name"]: x["rule"] for x in D.liquidity_rows()}
    for name, group, unit, rows in series():
        sid = slug(name)
        assert sid not in seen, "duplicate factsheet id " + sid
        seen.add(sid)
        f_rows, b_rows = [r for r in rows if r["phase"] == "f"], [r for r in rows if r["phase"] == "b"]
        fwd = stats([r["v"] for r in f_rows])
        back = stats([r["v"] for r in b_rows]) if b_rows else None
        by_index = {}
        for ix in sorted({r["index"] for r in rows}):
            by_index[ix] = {"forward": stats([r["v"] for r in f_rows if r["index"] == ix]),
                            "backfill": stats([r["v"] for r in b_rows if r["index"] == ix]) if b_rows else None}
        days = collections.OrderedDict()
        for r in rows:
            d = days.setdefault(r["day"], {"d": r["day"], "v": 0.0, "n": 0, "p": r["phase"]})
            d["v"] = round(d["v"] + r["v"], 3)
            d["n"] += 1
        outlays = [r["outlay"] for r in rows if r["outlay"]]
        rule = D.RULES.get(name) or liq_rules.get(name, "")
        sheets.append({
            "id": sid, "name": name, "group": group, "unit": unit, "rule": rule,
            "status": D.readiness(fwd, unit, back), "bar": bar_checks(fwd, back, unit),
            "forward": dict(fwd, start=f_rows[0]["day"] if f_rows else None, end=f_rows[-1]["day"] if f_rows else None),
            "backfill": None if back is None else dict(back, start=b_rows[0]["day"], end=b_rows[-1]["day"]),
            "by_index": by_index, "daily": list(days.values()),
            "outlay_per_lot": round(sum(outlays) / len(outlays)) if outlays else None,
        })
    return sheets


def fmt(x, unit):
    if x is None:
        return "-"
    if unit == "Rs":
        return ("-" if x < 0 else "+") + "Rs " + format(abs(round(x)), ",")
    return "%+.2f%s" % (x, "R" if unit == "R" else "%")


def show(sheet):
    u = sheet["unit"]
    print("%s  (%s)" % (sheet["name"], sheet["group"]))
    print("  " + sheet["rule"])
    print("  status: " + sheet["status"])
    for label, s in (("forward", sheet["forward"]), ("backfill", sheet["backfill"])):
        if not s:
            continue
        print("  %-8s %s to %s: %d trades, win %s, PF %s, total %s, avg win %s, avg loss %s, worst drawdown %s, longest losing run %d" % (
            label, s.get("start"), s.get("end"), s["trades"], "-" if s["win"] is None else "%.0f%%" % (100 * s["win"]),
            "-" if s["pf"] is None else "%.2f" % s["pf"], fmt(s["total"], u), fmt(s["avg_win"], u), fmt(s["avg_loss"], u),
            fmt(s["worst_dd"], u), s["streak"]))
    for c in sheet["bar"]:
        print("  [%s] %s" % ({True: "x", False: " ", None: "-"}[c["pass"]], c["check"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("name")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    sheets = build()
    if a.cmd == "list":
        for sh in sheets:
            print("%-22s %-26s %4d fwd trades  %s" % (sh["name"], sh["group"], sh["forward"]["trades"], sh["status"]))
        return
    match = [sh for sh in sheets if sh["name"] == a.name or sh["id"] == slug(a.name)]
    if not match:
        sys.exit("no strategy called %r (try: factsheet.py list)" % a.name)
    show(match[0])


if __name__ == "__main__":
    main()
