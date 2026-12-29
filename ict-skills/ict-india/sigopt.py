#!/usr/bin/env python3
"""Rupee versions: the intraday index signals that met the forward half of the capital bar, traded as options.

The capital bar has a rupee drawdown check that strategies scored in index risk units (R) can't meet. This
prices each of their trades as the option a trader would actually buy, so they can be judged on the full bar.
Rules fixed on 29 Dec 2026, before the first run, and not to be tuned (forward test from 30 Dec 2026):

  Signals: or-0.00 (sweep.py) and ifvg-close-1m-or, ifvg-close-3m-or, ifvg-close-5m-or, ifvg-tap-1m-or
    (liquidity.py), Nifty and Sensex (Bank Nifty has monthly options only, so it is left out). These five were
    picked because they had met the forward half of the bar on 29 Dec, which flatters them: their own forward
    test only starts on 30 Dec.
  Contract: the at-the-money option of the index level at entry (calls for a long, puts for a short), nearest
    expiry at least 4 days out, 1 exchange lot. The same contract rule as the Morning Fade.
  Entry and exit: exactly when the index trade enters and exits (no option stop or target of its own). Entries
    at a bar's close are priced at that bar's end; fills and exits inside a bar at its middle.
  Price: Black-Scholes on the index level, with an implied volatility fitted to that contract's real exchange
    open and close (NSE/BSE daily files), moved linearly through the day and kept inside the contract's real
    high and low. Costs as versions.py: 0.5% of the entry premium per fill plus Rs 40 per fill.

  python3 sigopt.py build        # price every signal in the forward logs and the backfill (deterministic)
  python3 sigopt.py summary      # backfill and forward records per version

Writes ict/research/sigopt.jsonl. Run backfill.py build once first for the days before each forward test.
"""
import argparse
import collections
import json
import os
import sys
from datetime import date, datetime, timedelta, time as T

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmxm       # noqa: E402
import optbt      # noqa: E402
import sweep      # noqa: E402
import liquidity  # noqa: E402
import variants   # noqa: E402
import versions   # noqa: E402
import backfill   # noqa: E402

FORWARD_START = date(2026, 12, 30)
PICKS = ["or-0.00", "ifvg-close-1m-or", "ifvg-close-3m-or", "ifvg-close-5m-or", "ifvg-tap-1m-or"]
IX = {"NIFTY": {"yahoo": "^NSEI", "ex": "nse", "step": 50}, "SENSEX": {"yahoo": "^BSESN", "ex": "bse", "step": 100}}
LOG = os.path.join(mmxm.STATE_DIR, "research", "sigopt.jsonl")
OPEN, CLOSE = T(9, 15), T(15, 30)


def name(v):
    return "opt-" + v


def parse(v):
    """(engine, mode, bar minutes) of a signal version."""
    if v.startswith(("or-", "pd-")):
        return "sweep", "close", 5
    _, mode, tf, _lvl = v.split("-")
    return "ifvg", mode, int(tf[:-1])


def signals():
    """Signal rows (with a trade) for the picks on Nifty and Sensex: forward logs plus the backfill, one per day."""
    rows = {}
    for log in ("sweep-forward.jsonl", "liquidity-forward.jsonl"):
        p = os.path.join(mmxm.STATE_DIR, "research", log)
        if os.path.exists(p):
            with open(p) as f:
                for line in f:
                    if line.strip():
                        r = json.loads(line)
                        rows[(r["day"], r["index"], r["version"])] = r
    for r in backfill.read():
        rows.setdefault((r["day"], r["index"], r["version"]), r)
    return [r for k, r in sorted(rows.items()) if r["version"] in PICKS and r["index"] in IX and r.get("r") is not None]


def plus(t, minutes):
    return (datetime.combine(date(2000, 1, 1), t) + timedelta(minutes=minutes)).time()


def timing(sig, bars):
    """(entry time, exit time, exit index level, how) of a logged signal, rebuilt with the engine's own exit code.
    None if the rebuilt trade doesn't match the logged one (the check that nothing drifted)."""
    engine, mode, tf = parse(sig["version"])
    k = next((i for i, b in enumerate(bars) if b[0].strftime("%H:%M") == sig["entry_time"]), None)
    if k is None:
        return None
    sign = 1 if sig["side"] == "long" else -1
    entry, stop = sig["entry"], sig["stop"]
    risk = abs(entry - stop)
    if engine == "sweep":
        side, target = sig["side"], sig["target"]
        run = lambda j: sweep.manage(bars[k + 1:j + 1], side, entry, stop, target, risk)
        start = k + 1
        t_in = plus(bars[k][0], tf)
    else:
        bb = bars if sign > 0 else liquidity.flip(bars)
        e, s, g = sign * entry, sign * stop, sign * sig["target"]
        run = lambda j: liquidity.manage_swing(bb[:j + 1], k, e, s, g, mode == "close")
        start = k if mode == "tap" else k + 1
        t_in = plus(bars[k][0], tf) if mode == "close" else plus(bars[k][0], tf / 2)
    full = run(len(bars) - 1)
    if full is None or abs(full[0] - sig["r"]) > 1e-3:
        return None
    exit_t = None
    for j in range(start, len(bars)):
        if bars[j][0] > liquidity.EXIT_BAR:
            break
        got = run(j)
        if got and got[1] != "close":
            exit_t = plus(bars[j][0], tf / 2)
            break
    if exit_t is None:
        exit_t = plus(liquidity.EXIT_BAR, tf)
    return t_in, exit_t, entry + sign * full[0] * risk, full[1]


class Pricer:
    """The fitted-volatility option price for one contract on one day."""

    def __init__(self, day, q, sess, K, kind, exp):
        self.day, self.q, self.K, self.kind, self.exp = day, q, K, kind, exp
        at = lambda t: datetime.combine(day, t)
        self.v0 = versions.implied(q["o"], sess[0][1], K, optbt.tau_years(at(OPEN), exp), kind)
        self.v1 = versions.implied(q["c"], sess[-1][4], K, optbt.tau_years(at(CLOSE), exp), kind)

    def ok(self):
        return bool(self.v0 and self.v1)

    def __call__(self, S, t):
        dt = datetime.combine(self.day, t)
        frac = min(1.0, max(0.0, ((t.hour - 9) * 60 + t.minute - 15 + t.second / 60) / 375))
        vol = self.v0 + (self.v1 - self.v0) * frac
        p = optbt.bs(S, self.K, optbt.tau_years(dt, self.exp), vol, self.kind)
        return min(max(p, self.q["l"]), self.q["h"])


def price(sig, bars, sess, rows):
    """The signal's option trade as a log row (pnl None with a reason when it can't be priced)."""
    day = date.fromisoformat(sig["day"])
    out = {"day": sig["day"], "index": sig["index"], "version": name(sig["version"]), "signal_r": sig["r"],
           "side": sig["side"], "phase": "f" if day >= FORWARD_START else "b", "pnl": None}
    tm = timing(sig, bars)
    if tm is None:
        return dict(out, why="signal didn't rebuild")
    t_in, t_out, s_out, how = tm
    if rows is None or not sess:
        return dict(out, why="no exchange prices")
    kind = "CE" if sig["side"] == "long" else "PE"
    step = IX[sig["index"]]["step"]
    K = round(sig["entry"] / step) * step
    exps = sorted({r["exp"] for r in rows if (r["exp"] - day).days >= 4})
    if not exps:
        return dict(out, why="no expiry 4+ days out")
    exp = exps[0]
    q = next((r for r in rows if r["exp"] == exp and r["k"] == K and r["typ"] == kind and r["vol"] > 0 and r["o"] > 0), None)
    if q is None:
        return dict(out, why="contract didn't trade")
    px = Pricer(day, q, sess, K, kind, exp)
    if not px.ok():
        return dict(out, why="no implied volatility")
    lot = optbt.lot_size(sig["index"], day)
    p0, p1 = px(sig["entry"], t_in), px(s_out, t_out)
    pnl = (p1 - p0) * lot - 2 * (versions.SLIP * p0 * lot + versions.FEE)
    return dict(out, kind=kind, strike=K, expiry=str(exp), lot=lot, entry_time=t_in.strftime("%H:%M:%S"),
                exit_time=t_out.strftime("%H:%M:%S"), how=how, p0=round(p0, 2), p1=round(p1, 2), pnl=round(pnl))


def build():
    sigs = signals()
    bars_cache, sess_cache, bhav_cache = {}, {}, {}
    out = []
    for sig in sigs:
        engine, mode, tf = parse(sig["version"])
        sym = IX[sig["index"]]["yahoo"]
        key = (sym, engine, tf)
        if key not in bars_cache:
            bars_cache[key] = sweep.load_days(sym) if engine == "sweep" else liquidity.load_days(sym, tf)
        if sym not in sess_cache:
            sess_cache[sym] = variants.sessions(sym)
        day = date.fromisoformat(sig["day"])
        bars = bars_cache[key].get(day)
        if bars is None:
            out.append({"day": sig["day"], "index": sig["index"], "version": name(sig["version"]), "pnl": None,
                        "why": "no bars", "phase": "f" if day >= FORWARD_START else "b"})
            continue
        bk = (day, IX[sig["index"]]["ex"])
        if bk not in bhav_cache:
            bhav_cache[bk] = variants.bhavcopy(day, bk[1])
        out.append(price(sig, bars, sess_cache[sym].get(day), bhav_cache[bk]))
    return out


def read():
    if not os.path.exists(LOG):
        return []
    with open(LOG) as f:
        return [json.loads(x) for x in f if x.strip()]


def cmd_build(args):
    rows = build()
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG + ".part", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    os.replace(LOG + ".part", LOG)
    bad = collections.Counter(r["why"] for r in rows if r["pnl"] is None)
    print("sigopt: %d signals, %d priced%s -> %s" % (len(rows), sum(1 for r in rows if r["pnl"] is not None),
          "".join(", %d %s" % (n, w) for w, n in bad.items()), LOG))


def cmd_summary(args):
    by = collections.defaultdict(lambda: {"b": [], "f": []})
    for r in read():
        if r["pnl"] is not None:
            by[r["version"]][r["phase"]].append(r["pnl"])
    for v in sorted(by):
        parts = []
        for ph, label in (("b", "backfill"), ("f", "forward")):
            x = by[v][ph]
            if not x:
                parts.append("%s: none" % label)
                continue
            pos, neg = sum(a for a in x if a > 0), -sum(a for a in x if a < 0)
            eq = pk = dd = 0
            for a in x:
                eq += a
                pk = max(pk, eq)
                dd = min(dd, eq - pk)
            parts.append("{} {} trades, total Rs {:+,.0f}, PF {}, worst drawdown Rs {:,.0f}".format(
                label, len(x), sum(x), "%.2f" % (pos / neg) if neg else "-", dd))
        print("%-22s %s" % (v, " | ".join(parts)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sub.add_parser("summary")
    a = ap.parse_args(argv)
    {"build": cmd_build, "summary": cmd_summary}[a.cmd](a)


if __name__ == "__main__":
    main()
