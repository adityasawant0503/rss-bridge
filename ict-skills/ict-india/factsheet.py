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
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dashboard as D   # noqa: E402
import backfill         # noqa: E402

LOTS = {"NIFTY": 65, "SENSEX": 20, "BANKNIFTY": 30}
REPORTS = os.path.join(D.mmxm.STATE_DIR, "research", "reports")     # report.py's PDFs, linked from the factsheets


# What each family of strategies does, how it is scored and what can go wrong: shown on the factsheets and in
# the research reports (report.py).
FAMILY = {
    'Fade versions': {
        'how': ('At 10:15 IST, buy the at-the-money weekly option with at least four days to expiry, against the last '
                "five sessions' close-to-close move: calls after a fall, puts after a rise. One exchange lot (Nifty "
                '65, Sensex 20). Out by the close.'),
        'method': ('Each finished day the option is priced along the day with Black-Scholes on the 5-minute index bars, '
                   "using a volatility fitted to that contract's real exchange open and close and kept inside its real "
                   'high and low. Costs: 0.5% of the premium per fill plus ₹40 per fill. Forward results count from 26 '
                   'Nov 2026; earlier days are the backfill.'),
        "risks": [
            ('Option buying loses its premium quickly on quiet days; a −20% stop on a weekly option can be hit by '
             'time decay alone.'),
            ('Fills are modelled. Real 10:15 prices, spreads and slippage differ from the model, sometimes by more '
             'than 10%.'),
            ("A gap against the position at the open of a later day can't happen here (flat by the close), but a "
             'fast intraday reversal can skip the stop.'),
        ],
    },
    'Variants (real prices)': {
        'how': ("Buy at the open on the exchange's real opening price of the chosen option, stop −20%, target +40%, "
                'out by the close. One lot.'),
        'method': ("Scored from the exchanges' official daily option prices (open, high, low, close). When both the stop "
                   "and the target sit inside the day's range, the stop is assumed first."),
        "risks": [
            ('Real opening prices can be thin and wide in the first minutes.'),
            ("Daily prices don't show the order of the high and low, so results are a cautious estimate."),
        ],
    },
    'Sweep and reclaim': {
        'how': ("Wait for price to run past the opening range (or yesterday's high or low) and close a 5-minute bar "
                'back inside. Enter on that close, stop beyond the sweep, target 2R.'),
        'method': ("Scored on the index's 5-minute bars. 1R is the distance from entry to stop, so results don't depend "
                   'on how the trade is expressed (futures or options).'),
        "risks": [
            ('Results are in index risk units, not rupees: an options version would behave differently.'),
            ('Results are before costs. Priced as real option trades, every signal tested so far lost money on '
             'past days: see Options versions.'),
            ('The backfill is the period the rule was chosen on, so it flatters the rule.'),
        ],
    },
    'IFVG (sweep -> inversion)': {
        'how': ("After a sweep of the opening range or the previous day's high or low, wait for price to close "
                'through a fair value gap on 1, 3 or 5-minute bars (the inversion), then enter on the close, the '
                'retest or a tap of the gap. Stop at the sweep.'),
        'method': ("Scored on the index's intraday bars; 1R is the distance from entry to stop."),
        "risks": [
            ('Many related versions are tested at once, so some will look good by chance.'),
            ('Results are before costs. Priced as real option trades, every signal tested so far lost money on '
             'past days: see Options versions.'),
            ('1-minute and 3-minute versions have only about three weeks of backfill (the 1-minute archive starts '
             'on 3 Nov 2026).'),
        ],
    },
    'Bias + discount': {
        'how': ("Trade with the day's bias from yesterday's range: buy in the discount (below yesterday's midpoint) "
                'on an up-bias day, sell in the premium on a down-bias day, with the entry trigger and target the '
                'version names.'),
        'method': ("Scored on the index's 5-minute bars; 1R is the distance from entry to stop."),
        "risks": [
            ('Few trades: the box versions trigger rarely.'),
            ('Index risk units, not rupees, and before costs.'),
        ],
    },
    'Options versions': {
        'how': ('The index signal traded as the option a retail trader would buy: the at-the-money call for a long, '
                'the put for a short, nearest expiry at least four days out, one exchange lot. In and out exactly '
                'when the index trade is.'),
        'method': ('Each trade is priced with Black-Scholes on the index level at entry and exit, using a volatility '
                   "fitted to that contract's real exchange open and close and kept inside its real high and low. Costs: "
                   '0.5% of the premium per fill plus ₹40 per fill. The option rule was fixed on 29 Dec 2026; its '
                   'forward test starts on 30 Dec 2026, so everything before that is backfill.'),
        "risks": [
            ("The index signals' stops are often only 10 to 50 points, so an option moves only a few rupees before "
             'the trade ends and costs take a large share.'),
            ('These five signals were chosen because their index results looked good, which flatters the backfill.'),
            ('Modelled option prices, not real fills.'),
        ],
    },
    'Gamma read': {
        'how': ("The three checks, all or nothing. 1: gamma exposure of the calls against the puts, counting only "
                "strikes the index hasn't reached today, is 2:1 or more. 2: a 5-minute bar closes through the key level "
                "(the opening range, or yesterday's high or low) the same way as the heavier side. 3: target the biggest "
                "unreached strike on that side (put support below, call resistance above). Stop at the break bar's "
                "other end; out by 15:15. Breaks up to 13:00."),
        'method': ("Gamma exposure per strike is Black-Scholes gamma times the exchange's open interest (previous day's "
                   "close, NSE/BSE daily files), each strike's volatility implied from its previous close, recomputed at "
                   "the index level and time of each break. Scored on 5-minute bars; 1R is entry to stop. Forward results "
                   "count from 30 Dec 2026."),
        "risks": [
            ("India's exchanges publish open interest per strike only at the end of the day, so the read is "
             "yesterday's positioning; a live read would see positions opened today."),
            ("Stops are tight (a 5-minute bar), so costs weigh heavily; results are before costs unless marked net."),
            ("The opening-range version's backfill depends on a few large winners."),
        ],
    },
    'Wyckoff (multi-day)': {
        'how': ('After a close back inside a swept 20 or 60-session low (spring) or high (upthrust), hold for 10 '
                'sessions.'),
        'method': ('Scored on daily closes, in % of the index.'),
        "risks": [
            ('Multi-day holds carry overnight gaps.'),
            ('Signals are rare, so the sample grows slowly.'),
        ],
    },
}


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


def robust(values, n=1000, seed=7):
    """Bootstrap of the trade list: resample the trades with replacement n times (seeded, so the same data gives
    the same answer) and report how often the strategy lost money, the profit factor's 5th-95th percentile range,
    the typical and bad-case (95th percentile) worst drawdown, a 90% range for the average trade, and its t-stat."""
    v = [x for x in values if x is not None]
    if len(v) < 5:
        return None
    rng = random.Random(seed)
    k = len(v)
    totals, pfs, dds, means = [], [], [], []
    for _ in range(n):
        smp = [v[rng.randrange(k)] for _ in range(k)]
        pos, neg = sum(x for x in smp if x > 0), -sum(x for x in smp if x < 0)
        eq = pk = dd = 0.0
        for x in smp:
            eq += x
            pk = max(pk, eq)
            dd = min(dd, eq - pk)
        totals.append(eq)
        means.append(eq / k)
        pfs.append(pos / neg if neg else 99.0)
        dds.append(dd)
    q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))]
    mean = sum(v) / k
    sd = (sum((x - mean) ** 2 for x in v) / (k - 1)) ** 0.5
    return {"n": n, "trades": k, "p_loss": round(sum(1 for t in totals if t <= 0) / n, 3),
            "pf_lo": round(q(pfs, 0.05), 2), "pf_mid": round(q(pfs, 0.5), 2), "pf_hi": round(q(pfs, 0.95), 2),
            "dd_mid": round(q(dds, 0.5), 3), "dd_bad": round(q(dds, 0.05), 3),
            "avg_lo": round(q(means, 0.05), 3), "avg_hi": round(q(means, 0.95), 3),
            "t": round(mean / (sd / k ** 0.5), 2) if sd else None}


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
    bf = collections.defaultdict(list)
    for r in sorted(D.read("backfill.jsonl"), key=lambda r: (r["day"], r["index"])):
        if r.get("r") is not None:
            bf[r["version"]].append({"day": r["day"], "index": r["index"], "v": r["r"], "phase": "b", "outlay": None})
    sw = sorted(D.read("sweep-forward.jsonl"), key=lambda r: (r["day"], r["index"]))
    for name in ("or-0.00", "pd-0.00"):
        rows = bf.get(name, []) + [{"day": r["day"], "index": r["index"], "v": r["r"], "phase": "f", "outlay": None}
                                   for r in sw if r["version"] == name and r.get("r") is not None]
        out.append((name, "Sweep and reclaim", "R", rows))
    liq = sorted(D.read("liquidity-forward.jsonl"), key=lambda r: (r["day"], r["index"]))
    for name in sorted({r["version"] for r in liq}):
        sub = [r for r in liq if r["version"] == name]
        daily = any("ret_pct" in r for r in sub)
        key = "ret_pct" if daily else "r"
        rows = ([] if daily else bf.get(name, [])) + [
            {"day": r["day"], "index": r["index"], "v": r[key], "phase": "f", "outlay": None} for r in sub if r.get(key) is not None]
        group = "Wyckoff (multi-day)" if daily else ("Bias + discount" if name.startswith("disc-") else "IFVG (sweep -> inversion)")
        out.append((name, group, "%" if daily else "R", rows))
    gx = sorted(D.read("gex.jsonl"), key=lambda r: (r["day"], r["index"]))
    for name in ("gex-or", "gex-pd"):
        rows = [{"day": r["day"], "index": r["index"], "v": r["r"], "phase": r["phase"], "outlay": None}
                for r in gx if r["version"] == name and r.get("r") is not None]
        if rows:
            out.append((name, "Gamma read", "R", rows))
    entry = {(r["day"], r["index"]): r.get("entry") for r in ver}
    rows = [{"day": r["day"], "index": r["index"], "v": r["pnl"], "phase": r["phase"],
             "outlay": round(entry[(r["day"], r["index"])] * LOTS.get(r["index"], 1))
             if entry.get((r["day"], r["index"])) else None}
            for r in gx if r["version"] == "V5 gamma-skip" and r.get("pnl") is not None]
    if rows:
        out.append(("V5 gamma-skip", "Fade versions", "Rs", rows))
    so = sorted((r for r in D.read("sigopt.jsonl") if r.get("pnl") is not None), key=lambda r: (r["day"], r["index"]))
    for name in sorted({r["version"] for r in so}):
        rows = [{"day": r["day"], "index": r["index"], "v": r["pnl"], "phase": r["phase"], "outlay": round(r["p0"] * r["lot"])}
                for r in so if r["version"] == name]
        out.append((name, "Options versions", "Rs", rows))
    return out


def backfill_note(name):
    """Where this strategy's backfill comes from and how clean it is (None when it has none)."""
    if name.startswith("opt-"):
        return ("Priced from the index signal's past trades with the option model; the option rule was fixed on 29 Dec "
                "2026, after these five signals had met the forward half of the bar, so the whole backfill was seen "
                "before the rule was set. " + (backfill.note_for(name[4:]) or ""))
    if name == "V5 gamma-skip":
        return ("V5's own results with the skip applied. The skip was found on these days (29 Dec 2026: the days "
                "whose 10:15 gamma read was against the fade lost money), so this backfill flatters it; only the "
                "forward test from 30 Dec 2026 counts.")
    if name.startswith("gex-"):
        return ("Rules fixed on 29 Dec 2026 from the published 3-step gamma read, before the first run, and run once on "
                "every archived day (18 Aug - 29 Dec 2026) without tuning. Open interest is the previous day's closing "
                "figure, not live.")
    if name[:1] in "VE" and " " in name:
        return "Rules fixed on 25 Nov 2026; the backfill is the same rules on 24 Aug - 25 Nov 2026."
    return backfill.note_for(name)


def bar_checks(fwd, back, unit):
    """The capital bar as four checks: True passed, False failed, None not measurable for this strategy."""
    return [
        {"check": "30+ forward trades", "pass": fwd["trades"] >= D.BAR["trades"], "value": fwd["trades"]},
        {"check": "Forward profit factor 1.3+", "pass": bool(fwd["trades"]) and (fwd["pf"] if fwd["pf"] is not None else (99 if fwd["total"] > 0 else 0)) >= D.BAR["pf"],
         "value": fwd["pf"]},
        {"check": "Backfill profit factor 1.3+", "pass": None if back is None else bool(back["trades"]) and (back["pf"] or 0) >= D.BAR["pf"],
         "value": None if back is None else back["pf"]},
        {"check": "Drawdown within 20% of the paper account",
         "pass": None if unit != "Rs" else bool(fwd["trades"]) and (fwd["worst_dd"] or 0) >= D.BAR["dd"],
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
            "id": sid, "name": name, "group": group, "unit": unit, "rule": rule, **FAMILY.get(group, {}),
            "status": D.readiness(fwd, unit, back), "bar": bar_checks(fwd, back, unit),
            "forward": dict(fwd, start=f_rows[0]["day"] if f_rows else None, end=f_rows[-1]["day"] if f_rows else None),
            "backfill": None if back is None else dict(back, start=b_rows[0]["day"], end=b_rows[-1]["day"]),
            "by_index": by_index, "daily": list(days.values()),
            "backfill_note": backfill_note(name) if b_rows else None,
            "report": "reports/%s.pdf" % sid if os.path.exists(os.path.join(REPORTS, sid + ".pdf")) else None,
            "robust": {"forward": robust([r["v"] for r in f_rows]),
                       "all": robust([r["v"] for r in rows]) if b_rows else None},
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
    for label, rb in (("forward", sheet["robust"]["forward"]), ("all days", sheet["robust"]["all"])):
        if rb:
            print("  robustness, %s (%d resamples of %d trades): lost money in %.0f%%, PF %.2f-%.2f, worst drawdown "
                  "typically %s (bad case %s), average trade %s to %s, t %s" % (
                      label, rb["n"], rb["trades"], 100 * rb["p_loss"], rb["pf_lo"], rb["pf_hi"], fmt(rb["dd_mid"], u),
                      fmt(rb["dd_bad"], u), fmt(rb["avg_lo"], u), fmt(rb["avg_hi"], u), rb["t"]))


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
