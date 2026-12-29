#!/usr/bin/env python3
"""Gamma read: the 3-step gamma exposure (GEX) read on Nifty and Sensex, as a paper strategy.

Taken from the principles of ASND's public guide "The 3-Step Read: how to read gamma exposure" (asndtrading.com,
read on 29 Dec 2026 at Aditya's request). The guide reads SPX; this applies the same three checks to Nifty and Sensex
weekly options. "All three checks, or nothing": until all three line up there is no trade (cash is a position).

  1. One side about double the other. Gamma exposure (GEX) of the calls against the puts, counting only strikes
     price hasn't reached yet today: calls above the day's high so far, puts below the day's low so far (a strike
     price has traded through is hedged, and an in-the-money one is past). Calls 2x puts or more: the read is up.
     Puts 2x calls or more: down. Anything closer: no read.
  2. Price breaks a key level the same way as the heavier side (GEX gives the direction, price the timing).
  3. Target the biggest unreached strike on the heavier side: put support (the biggest put GEX below) going down,
     call resistance (the biggest call GEX above) going up.

Rules fixed on 29 Dec 2026, before the first run, and not to be tuned (forward test from 30 Dec 2026):

  Open interest: the exchange's closing open interest per contract from the previous trading day (NSE/BSE daily
    files, the near-the-money rows variants.py keeps: strikes within 4% of the index, expiries within 21 days).
    The guide's tool uses live open interest; India's exchanges publish it per strike only at the end of the day,
    so this is yesterday's positioning read against today's prices. Contracts expiring before today are dropped;
    today's expiry counts until 15:30.
  Volatility: each strike's implied volatility from the previous day's closing price of its out-of-the-money side
    (the put below the index close, the call at or above it; the other side if that fails), Black-Scholes with
    optbt's 6.5% rate; failing both, the median of that expiry's strikes, then of the whole day's.
  GEX of a contract: Black-Scholes gamma at the current index level and the time left to its expiry (15:30 on the
    expiry day, at least 10 minutes) times its open interest. (The usual x index^2 x 1% scale is the same for every
    strike at a moment, so it is left out: only the balance and the biggest strike are used.)
  Versions: gex-or, key level = the 09:15-09:30 opening range; gex-pd, key level = yesterday's high and low.
  Break: a 5-minute bar closing beyond the level (below the low, above the high) when the close before it was not
    beyond it (for gex-pd the first bar counts against yesterday's close). gex-or breaks start with the 09:30 bar.
    Each break is checked at that bar's close, with the day's high and low through that bar; the first break
    that passes all three checks is the trade, one per index a day, breaks up to the bar closing at 13:00.
  Trade: enter at the break bar's close; stop at that bar's other end (its high for a short, its low for a long);
    target the step-3 strike (touched to count); otherwise out at the 15:10 bar's close. A bar that reaches both
    the stop and the target counts as the stop. Results in R (1R = entry to stop), and net of 0.01% of the index
    per round trip like liquidity.py.

V5 gamma-skip (added on 29 Dec 2026 after the first run, forward test from 30 Dec 2026): the Morning Fade's V5
  pyramid-trail exactly as versions.py scores it, but no trade on a day when the step-1 read at 10:15 (bars before
  10:15, the day's high and low so far) points against the fade's side (up when the fade buys puts, down when it
  buys calls). Its backfill is where the pattern was found (the first run's 10:15 comparison, `gex.py fade`), so
  the backfill flatters it; only the forward test counts. V5's own rules don't change.

Also logged each day, for research: the 09:30 read alone (step 1 at the opening range's close) and the index move
from 09:30 to the 15:10 bar's close, to see whether the balance on its own points the right way.

  python3 gex.py build      # every finished day from the archive: backfill before 30 Dec 2026, forward from it
  python3 gex.py summary    # records per version and index, and the 09:30 read on its own
  python3 gex.py today      # this morning's read: balance, put support, call resistance (research only)
  python3 gex.py fade       # the 10:15 read next to the Morning Fade's side and its V5 results (research only)
  (build also writes V5 gamma-skip from versions.jsonl, so run it after versions.py score)

Writes ict/research/gex.jsonl (git-ignored). Standard library only. Education and paper research only: never an
instruction to trade.
"""
import argparse
import collections
import csv
import json
import math
import os
import statistics
import sys
import time
from datetime import date, datetime, timedelta, time as T

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmxm       # noqa: E402
import optbt      # noqa: E402
import variants   # noqa: E402
import liquidity  # noqa: E402

FORWARD_START = date(2026, 12, 30)
INDICES = {"NIFTY": {"yahoo": "^NSEI", "ex": "nse"}, "SENSEX": {"yahoo": "^BSESN", "ex": "bse"}}
VERSIONS = {"gex-or": "or", "gex-pd": "pd"}
RATIO = 2.0
OR_END, LAST_BREAK, EXIT_BAR = T(9, 30), T(12, 55), T(15, 10)     # bar start times (5-minute bars)
COST = 0.0001
RATE = 0.065
LOG = os.path.join(mmxm.STATE_DIR, "research", "gex.jsonl")


# ---------------------------------------------------------------- the options chain

def chain(day, ex):
    """[{exp, k, typ, c, oi, u}] of one day's near-the-money index options, from the cached exchange file
    (downloaded once by variants.bhavcopy). None when the exchange file isn't there."""
    if variants.bhavcopy(day, ex) is None:
        return None
    out = []
    with open(os.path.join(variants.OPT_DIR, "%s-%s.csv" % (day, ex))) as f:
        for r in csv.DictReader(f):
            try:
                out.append({"exp": date.fromisoformat(r["XpryDt"]), "k": float(r["StrkPric"]), "typ": r["OptnTp"],
                            "c": float(r["ClsPric"]), "oi": float(r["OpnIntrst"] or 0), "u": float(r["UndrlygPric"])})
            except (KeyError, ValueError):
                pass
    return out or None


def implied_vol(price, S, K, tau, kind, r=RATE):
    """Black-Scholes implied volatility by bisection, None when the price has no solution (at or under intrinsic)."""
    if price <= 0 or tau <= 0:
        return None
    lo, hi = 0.005, 4.0
    if not optbt.bs(S, K, tau, lo, kind, r) < price < optbt.bs(S, K, tau, hi, kind, r):
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        if optbt.bs(S, K, tau, mid, kind, r) < price:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def gamma(S, K, tau, vol, r=RATE):
    if S <= 0 or K <= 0 or tau <= 0 or vol <= 0:
        return 0.0
    st = vol * math.sqrt(tau)
    d1 = (math.log(S / K) + (r + vol * vol / 2) * tau) / st
    return math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi) / (S * st)


def surface(rows, prev_day):
    """The previous day's contracts with open interest and an implied volatility per (expiry, strike):
    [{exp, k, typ, oi, iv}]."""
    t_close = datetime.combine(prev_day, T(15, 30))
    by = collections.defaultdict(dict)
    for r in rows:
        by[(r["exp"], r["k"])][r["typ"]] = r
    iv = {}
    for (exp, k), pair in by.items():
        if exp <= prev_day:
            continue
        tau = optbt.tau_years(t_close, exp)
        u = next(iter(pair.values()))["u"]
        first = "PE" if k < u else "CE"
        for typ in (first, "PE" if first == "CE" else "CE"):
            if typ in pair:
                v = implied_vol(pair[typ]["c"], u, k, tau, typ)
                if v:
                    iv[(exp, k)] = v
                    break
    if not iv:
        return []
    by_exp = collections.defaultdict(list)
    for (exp, k), v in iv.items():
        by_exp[exp].append(v)
    day_med = statistics.median(iv.values())
    out = []
    for (exp, k), pair in by.items():
        if exp <= prev_day:
            continue
        v = iv.get((exp, k)) or (statistics.median(by_exp[exp]) if by_exp.get(exp) else day_med)
        for typ, r in pair.items():
            if r["oi"] > 0:
                out.append({"exp": exp, "k": k, "typ": typ, "oi": r["oi"], "iv": v})
    return out


def gex_map(contracts, S, t, hi, lo):
    """({strike: call GEX}, {strike: put GEX}) at index level S and time t, unreached strikes only: calls above the
    day's high so far, puts below its low so far; contracts already expired at t are left out."""
    calls, puts = collections.defaultdict(float), collections.defaultdict(float)
    for c in contracts:
        end = datetime.combine(c["exp"], T(15, 30))
        if end <= t:
            continue
        if c["typ"] == "CE" and c["k"] > hi:
            calls[c["k"]] += gamma(S, c["k"], optbt.tau_years(t, c["exp"]), c["iv"]) * c["oi"]
        elif c["typ"] == "PE" and c["k"] < lo:
            puts[c["k"]] += gamma(S, c["k"], optbt.tau_years(t, c["exp"]), c["iv"]) * c["oi"]
    return dict(calls), dict(puts)


def read(calls, puts):
    """(direction, call total, put total): 'up' when calls are 2x puts or more, 'down' for the reverse, else None."""
    C, P = sum(calls.values()), sum(puts.values())
    if C > 0 and C >= RATIO * P:
        return "up", C, P
    if P > 0 and P >= RATIO * C:
        return "down", C, P
    return None, C, P


def biggest(side):
    return max(side, key=lambda k: (side[k], -k)) if side else None


# ---------------------------------------------------------------- the trade

def at(day, bar_start, minutes=5):
    """The datetime a bar that starts at bar_start ends."""
    return datetime.combine(day, bar_start) + timedelta(minutes=minutes)


def levels(days, d, kind):
    """(high, low, first bar index that can break, the close before it) of the key level, or None."""
    bars = days[d]
    if kind == "or":
        rng = [b for b in bars if b[0] < OR_END]
        if not rng:
            return None
        k = len(rng)
        return max(b[2] for b in rng), min(b[3] for b in rng), k, rng[-1][4]
    keys = list(days)
    i = keys.index(d)
    if i == 0:
        return None
    prev = days[keys[i - 1]]
    return max(b[2] for b in prev), min(b[3] for b in prev), 0, prev[-1][4]


def manage(bars, k, side, entry, stop, target):
    """(R, how, exit price) for a trade entered at bar k's close."""
    risk = abs(entry - stop)
    last = entry
    for t, o, h, l, c in bars[k + 1:]:
        if t > EXIT_BAR:
            break
        if side == "short":
            if h >= stop:
                return -1.0, "stop", stop
            if l <= target:
                return (entry - target) / risk, "target", target
        else:
            if l <= stop:
                return -1.0, "stop", stop
            if h >= target:
                return (target - entry) / risk, "target", target
        last = c
    return ((entry - last) if side == "short" else (last - entry)) / risk, "close", last


def trade_day(day, bars, hi, lo, start, before, contracts):
    """The day's trade for one key level (dict with side, entry, stop, target, r, ...) or a dict with r None and
    why there was no trade. bars: [(start time, o, h, l, c)] of 5-minute bars."""
    day_hi = max(b[2] for b in bars[:start]) if start else -math.inf
    day_lo = min(b[3] for b in bars[:start]) if start else math.inf
    prev_close = before
    breaks = []
    for k in range(start, len(bars)):
        t, o, h, l, c = bars[k]
        day_hi, day_lo = max(day_hi, h), min(day_lo, l)
        if t > LAST_BREAK:
            break
        side = "short" if c < lo <= prev_close else "long" if c > hi >= prev_close else None
        prev_close = c
        if side is None:
            continue
        calls, puts = gex_map(contracts, c, at(day, t), day_hi, day_lo)
        way, C, P = read(calls, puts)
        breaks.append(way)
        want = "down" if side == "short" else "up"
        if way != want:
            continue
        stop = h if side == "short" else l
        target = biggest(puts if side == "short" else calls)
        if target is None or stop == c:
            continue
        r, how, px = manage(bars, k, side, c, stop, target)
        return {"side": side, "entry_time": at(day, t).strftime("%H:%M"), "entry": round(c, 2), "stop": round(stop, 2),
                "target": target, "ratio": round(max(C, P) / max(min(C, P), 1e-12), 2), "exit": how,
                "exit_price": round(px, 2), "r": round(r, 3),
                "r_net": round(r - COST * c / abs(c - stop), 3), "breaks": len(breaks)}
    why = "no break" if not breaks else "no read on the break" if all(w is None for w in breaks) else "read against the break"
    return {"side": None, "r": None, "exit": why, "breaks": len(breaks)}


def open_read(day, bars, contracts):
    """The 09:30 read alone: (direction, calls/puts ratio, % move from 09:30 to the 15:10 bar's close)."""
    rng = [b for b in bars if b[0] < OR_END]
    rest = [b for b in bars if OR_END <= b[0] <= EXIT_BAR]
    if not rng or not rest:
        return None, None, None
    S = rng[-1][4]
    calls, puts = gex_map(contracts, S, at(day, rng[-1][0]), max(b[2] for b in rng), min(b[3] for b in rng))
    way, C, P = read(calls, puts)
    return way, (round(C / P, 2) if P else None), round(100 * (rest[-1][4] / S - 1), 3)


def build(today=None):
    today = today or mmxm.to_local(time.time(), "Asia/Kolkata").date()
    out = []
    for name, ix in INDICES.items():
        days = liquidity.load_days(ix["yahoo"], 5)
        keys = list(days)
        for i, d in enumerate(keys):
            if d >= today or i == 0:
                continue
            rows = chain(keys[i - 1], ix["ex"])
            contracts = surface(rows, keys[i - 1]) if rows else []
            base = {"day": str(d), "index": name, "phase": "f" if d >= FORWARD_START else "b", "oi_day": str(keys[i - 1])}
            if not contracts:
                for v in VERSIONS:
                    out.append(dict(base, version=v, side=None, r=None, exit="no open interest file"))
                continue
            way, ratio, move = open_read(d, days[d], contracts)
            for v, kind in VERSIONS.items():
                lv = levels(days, d, kind)
                row = dict(base, version=v, read_0930=way, ratio_0930=ratio, move_pct=move)
                if lv is None:
                    row.update(side=None, r=None, exit="no level")
                else:
                    row.update(trade_day(d, days[d], lv[0], lv[1], lv[2], lv[3], contracts))
                    row.update(level_hi=round(lv[0], 2), level_lo=round(lv[1], 2))
                out.append(row)
    return out


def load_log():
    if not os.path.exists(LOG):
        return []
    with open(LOG) as f:
        return [json.loads(x) for x in f if x.strip()]


# ---------------------------------------------------------------- commands

def cmd_build(args):
    rows = build()
    skips = skip_rows(fade_reads())
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG + ".part", "w") as f:
        for r in rows + skips:
            f.write(json.dumps(r) + "\n")
    os.replace(LOG + ".part", LOG)
    fwd = [r for r in rows if r["phase"] == "f" and r["r"] is not None]
    print("gex: %d rows, %d trades (%d forward) -> %s" % (len(rows), sum(1 for r in rows if r["r"] is not None),
                                                        len(fwd), LOG))
    sk = [r for r in skips if r["phase"] == "f"]
    print("%s: %d fade days (%d forward, %d of them skipped)" % (SKIP, len(skips), len(sk),
                                                              sum(1 for r in sk if r["pnl"] is None)))
    for r in fwd[-4:]:
        print("  %s %-6s %-6s %s %s at %.2f, stop %.2f, target %.0f -> %s %+.2fR" % (
            r["day"], r["index"], r["version"], r["side"], r["entry_time"], r["entry"], r["stop"], r["target"],
            r["exit"], r["r"]))


def stats(v):
    if not v:
        return "none"
    pos, neg = sum(x for x in v if x > 0), -sum(x for x in v if x < 0)
    return "%d trades, %d%% won, total %+.2fR, avg %+.2fR, PF %s" % (
        len(v), round(100 * sum(1 for x in v if x > 0) / len(v)), sum(v), sum(v) / len(v),
        "%.2f" % (pos / neg) if neg else "-")


def cmd_summary(args):
    rows = load_log()
    for v in VERSIONS:
        for ph, label in (("b", "backfill"), ("f", "forward")):
            sub = [r for r in rows if r["version"] == v and r["phase"] == ph]
            if not sub:
                continue
            print("%s %s: %s" % (v, label, stats([r["r"] for r in sub if r["r"] is not None])))
            print("   net of costs: %s" % stats([r["r_net"] for r in sub if r.get("r_net") is not None]))
            for ix in INDICES:
                print("   %-6s %s" % (ix, stats([r["r"] for r in sub if r["index"] == ix and r["r"] is not None])))
            why = collections.Counter(r["exit"] for r in sub if r["r"] is None)
            print("   days without a trade: " + ", ".join("%d %s" % (n, w) for w, n in why.most_common()))
    for ph, label in (("b", "backfill (where the skip was found)"), ("f", "forward")):
        sub = [r for r in rows if r["version"] == SKIP and r["phase"] == ph]
        if sub:
            x = [r["pnl"] for r in sub if r["pnl"] is not None]
            print("{} {}: {} trades, total Rs {:+,.0f}, skipped {} days (V5 made Rs {:+,.0f} on them)".format(
                SKIP, label, len(x), sum(x), sum(1 for r in sub if r["pnl"] is None),
                sum(r["v5"] for r in sub if r["pnl"] is None)))
    days = [r for r in rows if r["version"] == "gex-or" and r.get("move_pct") is not None]
    with_read = [r for r in days if r["read_0930"]]
    right = [r for r in with_read if (r["move_pct"] > 0) == (r["read_0930"] == "up")]
    print("09:30 read alone: %d of %d index-days had a read; the index moved its way to 15:15 on %d (%s)" % (
        len(with_read), len(days), len(right), "%d%%" % round(100 * len(right) / len(with_read)) if with_read else "-"))
    for way in ("up", "down"):
        sub = [r["move_pct"] for r in with_read if r["read_0930"] == way]
        if sub:
            print("   read %-4s %2d days, average move %+.2f%%" % (way, len(sub), sum(sub) / len(sub)))


def cmd_today(args):
    now = mmxm.to_local(time.time(), "Asia/Kolkata")
    today = now.date()
    for name, ix in INDICES.items():
        bars = [b for b in optbt.load(ix["yahoo"], "5m", max_age=300) if b[0].date() == today]
        bars = [(b[0].time(), b[1], b[2], b[3], b[4]) for b in bars if b[0].time() < T(15, 30)]
        if not bars:
            print("%s: no bars for today yet" % name)
            continue
        prev = today - timedelta(days=1)
        rows = None
        for _ in range(7):
            if prev.weekday() < 5:
                rows = chain(prev, ix["ex"])
                if rows:
                    break
            prev -= timedelta(days=1)
        contracts = surface(rows, prev) if rows else []
        if not contracts:
            print("%s: no open interest file for the last session" % name)
            continue
        S = bars[-1][4]
        t = datetime.combine(today, bars[-1][0]) + timedelta(minutes=5)
        calls, puts = gex_map(contracts, S, min(t, now.replace(tzinfo=None)),
                              max(b[2] for b in bars), min(b[3] for b in bars))
        way, C, P = read(calls, puts)
        rng = [b for b in bars if b[0] < OR_END]
        orh, orl = (max(b[2] for b in rng), min(b[3] for b in rng)) if rng else (None, None)
        heavy = ("calls %.1fx puts" % (C / P) if P else "calls only") if C >= P else (
            "puts %.1fx calls" % (P / C) if C else "puts only")
        print("%s %s: %s (%s; %s's open interest) | put support %s, call resistance %s | opening range "
              "%s | research only" % (
                  name, t.strftime("%H:%M"), {"up": "read UP", "down": "read DOWN"}.get(way, "no read"),
                  heavy, prev.strftime("%d %b"),
                  "{:,.0f}".format(biggest(puts)) if puts else "-", "{:,.0f}".format(biggest(calls)) if calls else "-",
                  "{:,.0f}-{:,.0f}".format(orl, orh) if rng else "-"))


SKIP = "V5 gamma-skip"
FADE_READ = T(10, 15)


def fade_reads(today=None):
    """[(day, index, fade side 'up'/'down', 10:15 read or None, V5 result in Rs)] for every scored fade day."""
    import dashboard as D
    today = today or mmxm.to_local(time.time(), "Asia/Kolkata").date()
    cache, out = {}, []
    for r in sorted(D.read("versions.jsonl"), key=lambda r: (r["day"], r["index"])):
        ix, d = r["index"], date.fromisoformat(r["day"])
        if ix not in INDICES or "V5 pyramid-trail" not in r.get("results", {}) or d >= today:
            continue
        if ix not in cache:
            cache[ix] = liquidity.load_days(INDICES[ix]["yahoo"], 5)
        days = cache[ix]
        keys = list(days)
        if d not in days or keys.index(d) == 0:
            continue
        prev = keys[keys.index(d) - 1]
        rows = chain(prev, INDICES[ix]["ex"])
        contracts = surface(rows, prev) if rows else []
        upto = [b for b in days[d] if b[0] < FADE_READ]
        if not contracts or not upto:
            continue
        calls, puts = gex_map(contracts, upto[-1][4], at(d, upto[-1][0]), max(b[2] for b in upto),
                              min(b[3] for b in upto))
        out.append((r["day"], ix, "up" if r["fade"] == "CE" else "down", read(calls, puts)[0],
                    r["results"]["V5 pyramid-trail"]))
    return out


def skip_rows(reads):
    """The V5 gamma-skip log rows: V5's result, or no trade when the 10:15 read is against the fade."""
    out = []
    for day, ix, fade_way, way, v5 in reads:
        against = way is not None and way != fade_way
        out.append({"day": day, "index": ix, "version": SKIP, "phase": "f" if date.fromisoformat(day) >= FORWARD_START
                    else "b", "fade": fade_way, "read_1015": way, "v5": v5, "pnl": None if against else v5,
                    "exit": "skipped: read against the fade" if against else "traded"})
    return out


def cmd_fade(args):
    """The 10:15 read next to the Morning Fade's side (research; V5's own rules don't change)."""
    groups = collections.defaultdict(list)
    for day, ix, fade_way, way, v5 in fade_reads():
        groups["no read" if way is None else "read agrees with the fade" if way == fade_way
               else "read against the fade"].append(v5)
    for label in ("read agrees with the fade", "read against the fade", "no read"):
        x = groups.get(label)
        if x:
            print("{:<26} {:3d} days, V5 total Rs {:+,.0f}, avg Rs {:+,.0f}, won {}%".format(
                label, len(x), sum(x), sum(x) / len(x), round(100 * sum(1 for a in x if a > 0) / len(x))))
    print("Research only: V5's rules don't change; %s is the forward-tested version that skips." % SKIP)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("build", "summary", "today", "fade"):
        sub.add_parser(c)
    args = ap.parse_args(argv)
    {"build": cmd_build, "summary": cmd_summary, "today": cmd_today, "fade": cmd_fade}[args.cmd](args)


if __name__ == "__main__":
    main()
