#!/usr/bin/env python3
"""Backfill: the intraday strategies' fixed rules run on the archive days before each one's forward test began.

Nothing here changes a rule. It calls the same functions sweep.py and liquidity.py score with, on the days
they never logged (the forward logs only start at each forward date), so every strategy gets the second half of
the capital bar: a profit factor on past days as well as forward. The 5m archive starts on 17 Aug 2026 and the
1m archive (also the source of the 3m bars) on 3 Nov 2026, so the 1m and 3m versions have short backfills.

How clean each backfill is differs, and the factsheets say so (NOTES):
  sweep (or-, pd-): the six versions were run on Aug-Oct before the forward test and or-0.00 was picked because it
    passed the bar set beforehand, so its backfill is the period it was chosen on (in-sample).
  IFVG: rules fixed before their first backtest (26-27 Nov); the backfill is those same days.
  disc-half / disc-pdl: rules fixed 3 Dec before the first run. disc-box: drawn from Aditya's winning chart of
    15 Dec, so that day and the weeks around it were seen.

  python3 backfill.py build          # rewrite ict/research/backfill.jsonl from the archive (deterministic)
  python3 backfill.py summary        # backfill record per version
"""
import argparse
import collections
import json
import os
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmxm       # noqa: E402
import sweep      # noqa: E402
import liquidity  # noqa: E402

LOG = os.path.join(mmxm.STATE_DIR, "research", "backfill.jsonl")
NOTES = {
    "sweep": "In-sample: the sweep versions were compared on these days and or-0.00 was picked because it passed "
             "the bar set beforehand.",
    "ifvg": "Rules fixed on 26-27 Nov 2026 before their first backtest; these are the days of that backtest.",
    "disc": "Rules fixed on 3 Dec 2026 before the first run.",
    "box": "Partly in-sample: the rule was drawn from a winning chart of 15 Dec 2026.",
}


def note_for(version):
    if version.startswith(("or-", "pd-")):
        return NOTES["sweep"]
    if version.startswith("ifvg-"):
        return NOTES["ifvg"]
    if version.startswith("disc-box"):
        return NOTES["box"]
    if version.startswith("disc-"):
        return NOTES["disc"]
    return None


def sweep_rows():
    out = []
    for name, sym in sweep.INDICES.items():
        days = sweep.load_days(sym)
        for d in days:
            if d >= sweep.FORWARD_START or not any(b[0] == sweep.EXIT_BAR for b in days[d]):
                continue
            for lvl, buf in sweep.ALL_VERSIONS:
                lv = sweep.levels(days, d, lvl)
                if lv is None:
                    continue
                tr = sweep.trade_day(days[d], lv[0], lv[1], buf, lv[2])
                row = {"day": str(d), "index": name, "version": sweep.vname(lvl, buf), "engine": "sweep"}
                row.update(tr or {"side": None, "r": None, "exit": "no trade"})
                out.append(row)
    return out


def liquidity_rows():
    L = liquidity
    out = []
    jumps = L.vix_jumps()
    for name, sym in L.INDICES.items():
        cache = {}
        for tf, lvl, mode in L.INTRADAY:
            days = cache[tf] if tf in cache else cache.setdefault(tf, L.load_days(sym, tf))
            for d in days:
                if d >= L.FORWARD_START:
                    continue
                lv = L.levels(days, d, lvl)
                if lv is None:
                    continue
                row = {"day": str(d), "index": name, "version": L.vname(tf, lvl, mode), "engine": "ifvg"}
                row.update(L.trade_day(days[d], lv[0], lv[1], lv[2], mode) or {"side": None, "r": None, "exit": "no trade"})
                out.append(row)
        days5 = cache[5] if 5 in cache else cache.setdefault(5, L.load_days(sym, 5))
        for trig, mode in L.DISCOUNT:
            for d in days5:
                if d >= L.DISC_FROM:
                    continue
                tr = L.disc_day(days5, d, trig, mode, jumps.get(d, False))
                row = {"day": str(d), "index": name, "version": L.dname(trig, mode), "engine": "disc"}
                row.update(tr if tr and "r" in tr else {"side": None, "r": None, "exit": (tr or {}).get("skip", "no trade")})
                out.append(row)
        for v, style in L.BOX.items():
            for d in days5:
                if d >= L.BOX_FROM:
                    continue
                tr = L.box_day(days5, d, jumps.get(d, False), style)
                row = {"day": str(d), "index": name, "version": v, "engine": "box"}
                row.update(tr if tr and "r" in tr else {"side": None, "r": None, "exit": (tr or {}).get("skip", "no trade")})
                out.append(row)
    return out


def read():
    if not os.path.exists(LOG):
        return []
    with open(LOG) as f:
        return [json.loads(x) for x in f if x.strip()]


def cmd_build(args):
    rows = sorted(sweep_rows() + liquidity_rows(), key=lambda r: (r["day"], r["index"], r["version"]))
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG + ".part", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    os.replace(LOG + ".part", LOG)
    print("backfill: %d rows (%d trades), %s to %s -> %s" % (len(rows), sum(1 for r in rows if r.get("r") is not None),
                                                           rows[0]["day"], rows[-1]["day"], LOG))


def cmd_summary(args):
    by = collections.defaultdict(list)
    for r in read():
        if r.get("r") is not None:
            by[r["version"]].append(r["r"])
    for v in sorted(by):
        x = by[v]
        pos, neg = sum(a for a in x if a > 0), -sum(a for a in x if a < 0)
        print("%-20s %4d trades  total %+7.2fR  avg %+.3fR  PF %s" % (v, len(x), sum(x), sum(x) / len(x),
                                                                   "%.2f" % (pos / neg) if neg else "-"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sub.add_parser("summary")
    a = ap.parse_args(argv)
    {"build": cmd_build, "summary": cmd_summary}[a.cmd](a)


if __name__ == "__main__":
    main()
