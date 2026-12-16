#!/usr/bin/env python3
"""Liquidity models on two timeframes: intraday sweep -> inversion FVG -> retest, and the multi-day Wyckoff spring.

Both come from Aditya's read of 26 Nov 2026 (Nifty swept the opening-range low, a candle closed back through the
fair value gaps of the drop, the pullback held above them and price ran) and the Wyckoff idea that the same
"take the liquidity, reclaim, go" pattern works days apart. The rules were fixed on 26 Nov 2026 (the close and tap
entries on 27 Nov, before 09:50 IST), each before its first backtest, and must not be tuned during the forward test
(from 27 Nov 2026).

Intraday (per index per day, bars of 5, 3 or 1 minutes; a long is described, a short is the mirror image):
  1. Level: the opening-range low (09:15-09:30; sweeps count from 09:30) or the previous day's low (from 09:15).
  2. Sweep: a bar trades below the level. The sweep low is the lowest low until the inversion.
  3. Bearish FVGs: three bars where bar 1's low is above bar 3's high, completed from 6 bars before the sweep on.
  4. Inversion: within 12 bars of the sweep, a bar closes above an FVG's top. That FVG (the highest one closed
     through) is the IFVG.
  5. Entry, three ways (each its own version):
     retest: the first later bar that trades back to the IFVG's top fills there (at the open if it opens below),
       bars up to 11:25. If the sweep low trades before the price returns, the setup is off.
     close: at the close of the inversion candle itself (Aditya, 27 Nov).
     tap: only the candle right after the inversion, if it trades back to the IFVG's top (Aditya, 27 Nov).
  6. Stop at the sweep low. retest: target 2R. close and tap: target the most recent swing high (a high not
     exceeded by two bars either side) confirmed before the sweep and above the entry, else the session's high
     before the sweep, else no trade; the stop moves to the entry once price reaches +1R. Otherwise out at the
     close of the 15:10 bar. Inside a bar the stop comes first; a filled entry bar can only stop.
     One trade per index per day and version, the first entry of either side.

  Backtest before the forward test (rules fixed before running; 5m 17 Aug - 25 Nov 2026, 1m/3m Nov only;
  Nifty, Sensex, Bank Nifty x opening range / previous day; R at index level, net of 0.01% costs):
    retest  5m Aug-Oct +0.02R (130, PF 1.03), Nov -0.13R (44); 3m +0.06R (38); 1m -0.18R (58).
    close   5m Aug-Oct +0.03R (125, PF 1.06), Nov -0.40R (34); 3m -0.07R (39); 1m -0.07R (57). Longs +0.06R (92),
            shorts -0.14R (163). Average swing target about 2R.
    tap     5m Aug-Oct -0.19R (79), Nov -0.42R (22); 3m -0.43R (27); 1m +0.19R (33). About 1 in 4 fills.
  No entry style shows an edge on its own yet. The 1m tap and the long side of the close entry are the only
  positives, on small samples. Options add decay and spread on top.

Bias + discount (Aditya, 3 Dec 2026; rules fixed that day, forward from 4 Dec; 5m bars):
  Bias = the Morning Fade's direction. Range = the previous session's high/low, EQ its middle. When price moves
  against the bias into discount (bullish bias) or premium (bearish), trade back with the bias toward the range:
  disc-half: entry at EQ, target the previous high, stop the previous low (1:1). disc-pdl: entry at the previous low,
  target EQ, stop one half-range lower (1:1). touch = limit at the level; reclaim = first 5m close back on the bias
  side. Entries to 14:00, out at the 15:15 close. Skips news days (gap of 1% or more, or India VIX up 10%+ the day
  before). R in half-ranges. Backtest (fixed before running): hourly bars, about 2 years, Nifty+Sensex, with the
  fade bias: half touch 0.00R (749), half reclaim +0.04R (411, 67% wins), pdl touch -0.10R (586), pdl reclaim
  +0.01R (314); against the bias all worse (-0.04 to -0.13R). 5m Aug-Dec 2026: touch -0.05 to -0.28R, reclaim
  -0.17 to +0.05R. So: buying the discount on the touch loses; waiting for the reclaim is about break-even before
  option decay; the bias only makes it less bad. Tracked to see if that changes.

disc-box (from Aditya's chart box of 15 Dec 2026; rules fixed that day at 13:15 IST before the first run, forward
from 16 Dec; 5m bars). Same bias, range, EQ and news skip as above. Bullish (bearish is the mirror): once price
trades below EQ (by 14:00), the bar with the lowest low is the low bar; the first bar to close above the low bar's
high is the higher low, and the entry is that close if it is still below EQ (if it is above EQ that is the reclaim
version: no trade). If the previous low trades first, no trade. Stop the previous low, target the 75% level of the
previous range (the middle of the premium half). Out at the 15:15 close. R = points / (entry - stop).
  Backtest (rules fixed before running): 5m Aug-Dec 2026, Nifty 9 trades +0.48R, Sensex 14 +0.41R, Bank Nifty 13
  about +0.45R; from Nov only about +0.1R (Nifty -0.22R on 3). Hourly bars are too coarse for the trigger (9-10
  trades in two years). Small samples from one season and a rule drawn from a winning day: tracked to see if it holds.
disc-box-half (partial exit, Aditya 15 Dec 2026; fixed at 13:20 IST before the first run, forward from 16 Dec):
  the same entry and stop, the position in two equal halves. Half one books at the 75% target. Half two then moves
  its stop to the entry (from the next bar) and targets the previous high (the top of the range); otherwise out at
  15:15. Before the first target both halves share the stop at the previous low; when one bar reaches both targets,
  both book. R = the average of the two halves.
  Backtest (first run, 5m Aug-Dec 2026, same 36 trades): Nifty +0.03R a trade better than disc-box, Sensex +0.14R,
  Bank Nifty +0.02R (about +0.07R overall). Of 17 trades reaching the first target, half two then reached the
  previous high 10 times, was out at 15:15 6 times and came back to the entry once. Same small-sample caveat.
disc-box-run and disc-box-add (Aditya 15 Dec 2026, from how he traded in 2025: book a partial, leave a runner,
  sometimes add near the end when convinced; fixed at 13:30 IST before the first run, forward from 16 Dec). The same
  entry and stop, two units. At the 75% target one unit books. The runner's stop moves to the entry, then after
  every bar to the lowest low of the last three 5m bars (a 15-minute trail) if that is higher; no fixed target; out
  at 15:15. disc-box-add also adds one unit the first time price trades above the previous high (at that high, or
  the bar's open if above it), by 14:30 and only once the first unit has booked (so the runner's stop is at or
  above the entry, as the journal gate asks); the add shares the runner's trailing stop. R = total points over the
  units / (2 x the first risk), the same base as disc-box-half.
  Backtest (first run, 5m Aug-Dec 2026, the same 36 trades, average R): disc-box +0.44, disc-box-half +0.51,
  disc-box-run +0.46, disc-box-add +0.46. The runner made the biggest single days (Sensex 21 Oct: +2.92 plain,
  +3.57 half, +3.96 run, +4.36 with the add) but gave more back on ordinary days than the fixed second target did.
  The add fired 6 times and netted about zero (it helped on Sensex, hurt on Bank Nifty).

Multi-day (daily closes, index level, no stop):
  spring-20 / spring-60: the day trades below the lowest low of the previous 20 / 60 sessions and closes back
  above it. Buy at that close, hold 10 sessions. One hold at a time per index and rule: events inside an open
  hold are skipped (springs cluster on consecutive days in a falling market).
  upthrust-20: the mirror at the 20-session high, only when that 20-session range is at most 6% of the close.
  Sell at the close, hold 10 sessions.

  10-year check (Nov 2016 - Nov 2026, one hold at a time; the index's average 10-session move was about +0.7% in
  2017-21 and +0.3% to +0.5% in 2022-26): spring-20 made +0.5% to +1.9% a hold in 2022-26 on all three indices
  but about 0 in 2017-21 (below drift). spring-60 was strong in 2022-26 (+1.3% to +3.0%, 14-16 holds) and lost
  in 2017-21 (-0.6% to -2.6%). upthrust-20 shorts made about +0.5% in 2022-26 on Nifty and Sensex, lost in
  2017-21, and lost in both halves on Bank Nifty. It depends on the regime: worth tracking, not proven.

  python3 liquidity.py backtest          # intraday on the archive (Aug-Oct vs Nov), and the 10-year daily check
  python3 liquidity.py score             # score each finished day / finished 10-day hold since 27 Nov (idempotent)
  python3 liquidity.py summary           # forward-test results so far

Results go to ict/research/liquidity-forward.jsonl (git-ignored). Standard library only.
"""
import argparse
import collections
import json
import os
import sys
from datetime import date, datetime, time as T

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmxm    # noqa: E402
import optbt   # noqa: E402

INDICES = {"NIFTY": "^NSEI", "SENSEX": "^BSESN", "BANKNIFTY": "^NSEBANK"}
INTRADAY = [(tf, lvl, mode) for mode in ("retest", "close", "tap") for tf in (5, 3, 1) for lvl in ("or", "pd")]
DAILY = {"spring-20": (20, None, 1), "spring-60": (60, None, 1), "upthrust-20": (20, 0.06, -1)}
DISCOUNT = [(trig, mode) for trig in ("half", "pdl") for mode in ("touch", "reclaim")]
DISC_FROM = date(2026, 12, 4)                   # forward start of the bias + discount versions (rules fixed 3 Dec)
DISC_LAST, DISC_EXIT = T(14, 0), T(15, 15)
BOX_FROM = date(2026, 12, 16)                    # forward start of disc-box (rules fixed 15 Dec 2026, 13:15 IST)
BOX = {"disc-box": "plain", "disc-box-half": "half", "disc-box-run": "run", "disc-box-add": "add"}  # version -> exits
ADD_LAST = T(14, 30)                             # disc-box-add: last time to add above the previous high
HOLD = 10
FORWARD_START = date(2026, 11, 27)
OR_END, LAST_ENTRY, EXIT_BAR = T(9, 30), T(11, 25), T(15, 10)
FVG_BEFORE, INVERT_WITHIN = 6, 12
COST = 0.0001                                    # 0.01% of the price per round trip, for the net column
LOG = os.path.join(mmxm.STATE_DIR, "research", "liquidity-forward.jsonl")


# ---------------------------------------------------------------- intraday

def load_days(symbol, tf):
    """{date: [(time, o, h, l, c), ...]} of tf-minute bars, full sessions only (needs a bar at or after 15:10)."""
    src = "5m" if tf == 5 else "1m"
    with open(optbt.archive_name(symbol, src)) as f:
        raw = json.load(f)["bars"]
    days = collections.OrderedDict()
    for t, o, h, l, c, v in raw:
        lt = mmxm.to_local(t, "Asia/Kolkata")
        if lt.hour * 60 + lt.minute >= 930:       # a 15:30 print is the closing figure, not a traded bar, and can
            continue                              # be a bad tick (Nifty 15 Dec 2026: 25,791 after a 25,940 close)
        m = (lt.hour * 60 + lt.minute - 555) // tf * tf + 555
        key = T(m // 60, m % 60)
        b = days.setdefault(lt.date(), [])
        if b and b[-1][0] == key:
            b[-1] = (key, b[-1][1], max(b[-1][2], h), min(b[-1][3], l), c)
        else:
            b.append((key, o, h, l, c))
    return collections.OrderedDict((d, b) for d, b in days.items()
                                   if len(b) >= 240 // tf and any(x[0] >= EXIT_BAR for x in b))


def flip(bars):
    """Mirror prices so a short can be found and managed with the long code."""
    return [(t, -o, -l, -h, -c) for t, o, h, l, c in bars]


def structure(bars, level, start):
    """(sweep bar, sweep low, (IFVG bottom, top), inversion bar) of the first long structure, or None."""
    s = next((i for i, b in enumerate(bars) if start <= b[0] <= LAST_ENTRY and b[3] < level), None)
    if s is None:
        return None
    low = bars[s][3]
    for j in range(s, min(len(bars), s + INVERT_WITHIN + 1)):
        t, o, h, l, c = bars[j]
        if t > LAST_ENTRY:
            return None
        low = min(low, l)
        gaps = [(bars[i][2], bars[i - 2][3]) for i in range(max(2, s - FVG_BEFORE), j) if bars[i - 2][3] > bars[i][2]]
        through = [g for g in gaps if c > g[1]]
        if through:
            return s, low, max(through, key=lambda g: g[1]), j
    return None


def swing_target(bars, s, entry):
    """The most recent swing high (a high not exceeded by the two bars either side) confirmed before the sweep bar
    and above the entry; else the session's high before the sweep if it is above the entry; else None."""
    pivots = [bars[i][2] for i in range(2, s - 2) if bars[i][2] == max(b[2] for b in bars[i - 2:i + 3])]
    above = [h for h in pivots if h > entry]
    if above:
        return above[-1]
    pre = max((b[2] for b in bars[:s]), default=None)
    return pre if pre is not None and pre > entry else None


def long_setup(bars, level, start, mode="retest"):
    """(entry bar index, entry price, stop, target or None) of the first long, or None.
    retest: the first later bar back to the IFVG top (2R target). close: the inversion candle's close.
    tap: only the candle right after the inversion, if it trades back to the IFVG top. close and tap target
    the previous swing high."""
    st = structure(bars, level, start)
    if st is None:
        return None
    s, low, (bot, top), inv = st
    if mode == "close":
        entry = bars[inv][4]
        tgt = swing_target(bars, s, entry)
        return (inv, entry, low, tgt) if tgt else None
    last = len(bars) if mode == "retest" else min(len(bars), inv + 2)
    for k in range(inv + 1, last):
        t, o, h, l, c = bars[k]
        if t > LAST_ENTRY or o <= low:
            return None
        if l <= top:
            entry = min(o, top)
            if mode == "retest":
                return k, entry, low, None
            tgt = swing_target(bars, s, entry)
            return (k, entry, low, tgt) if tgt else None
    return None


def manage(bars, k, entry, stop):
    """(R, how) for a long from bar k: 2R target, stop first, the entry bar can only stop, out at the 15:10 bar."""
    risk = entry - stop
    if risk <= 0:
        return None
    target = entry + 2 * risk
    if bars[k][3] <= stop:
        return -1.0, "stop"
    last = bars[k][4]
    for t, o, h, l, c in bars[k + 1:]:
        if t > EXIT_BAR:
            break
        if l <= stop:
            return -1.0, "stop"
        if h >= target:
            return 2.0, "target"
        last = c
    return (last - entry) / risk, "close"


def manage_swing(bars, k, entry, stop, target, at_close):
    """(R, how) for a long aimed at a swing high: stop first inside a bar, then the target; the stop moves to the
    entry once a later bar reaches +1R. at_close: entered at bar k's close, so bar k itself can't stop it."""
    risk = entry - stop
    if risk <= 0 or target <= entry:
        return None
    if not at_close and bars[k][3] <= stop:
        return -1.0, "stop"
    cur, last = stop, bars[k][4]
    for t, o, h, l, c in bars[k + 1:]:
        if t > EXIT_BAR:
            break
        if l <= cur:
            return (cur - entry) / risk, "stop" if cur < entry else "breakeven"
        if h >= target:
            return (target - entry) / risk, "target"
        if h >= entry + risk:
            cur = max(cur, entry)
        last = c
    return (last - entry) / risk, "close"


def levels(days, d, lvl):
    bars = days[d]
    if lvl == "or":
        orb = [b for b in bars if b[0] < OR_END]
        return max(b[2] for b in orb), min(b[3] for b in orb), OR_END
    keys = list(days)
    k = keys.index(d)
    if k == 0 or (d - keys[k - 1]).days > 5:     # no previous session in the data
        return None
    prev = days[keys[k - 1]]
    return max(b[2] for b in prev), min(b[3] for b in prev), T(9, 15)


def trade_day(bars, hi, lo, start, mode="retest"):
    """The day's first entry of either side as a dict, or None."""
    found = []
    L = long_setup(bars, lo, start, mode)
    if L:
        found.append(("long", L, bars))
    fb = flip(bars)
    S = long_setup(fb, -hi, start, mode)
    if S:
        found.append(("short", S, fb))
    if not found:
        return None
    side, (k, entry, stop, tgt), bb = min(found, key=lambda x: x[1][0])
    m = manage(bb, k, entry, stop) if mode == "retest" else manage_swing(bb, k, entry, stop, tgt, mode == "close")
    if m is None:
        return None
    sign = 1 if side == "long" else -1
    row = {"side": side, "entry_time": bb[k][0].strftime("%H:%M"), "entry": round(sign * entry, 2),
           "stop": round(sign * stop, 2), "risk_pct": round(100 * (entry - stop) / abs(entry), 3),
           "r": round(m[0], 3), "exit": m[1]}
    if tgt is not None:
        row["target"] = round(sign * tgt, 2)
        row["target_r"] = round((tgt - entry) / (entry - stop), 2)
    return row


def vname(tf, lvl, mode="retest"):
    return "ifvg-%dm-%s" % (tf, lvl) if mode == "retest" else "ifvg-%s-%dm-%s" % (mode, tf, lvl)


# ---------------------------------------------------------------- bias + discount (Aditya, 3 Dec 2026)

def disc_run(bars, lvl, tgt, stop, mode):
    """(points made, entry) for a long, or None. touch: limit at lvl from its first trade (the open if it opens
    below), and the touch bar can only stop. reclaim: the first close back above lvl after the touch. Entries up to
    14:00; stop first inside a bar; otherwise out at the 15:15 bar's close."""
    k = next((i for i, b in enumerate(bars) if b[0] <= DISC_LAST and b[3] <= lvl), None)
    if k is None:
        return None
    if mode == "touch":
        entry, j = min(bars[k][1], lvl), k
        if entry <= stop:
            return None
        if bars[k][3] <= stop:
            return stop - entry, entry
    else:
        j = next((i for i in range(k, len(bars)) if bars[i][0] <= DISC_LAST and bars[i][4] > lvl), None)
        if j is None:
            return None
        entry = bars[j][4]
        if entry >= tgt or entry <= stop:
            return None
    last = bars[j][4]
    for t, o, h, l, c in bars[j + 1:]:
        if t > DISC_EXIT:
            break
        if l <= stop:
            return stop - entry, entry
        if h >= tgt:
            return tgt - entry, entry
        last = c
    return last - entry, entry


def disc_day(days, d, trig, mode, vix_up=False):
    """The day's bias + discount trade as a dict, {"skip": ...} on a news day, or None.
    Bias = the Morning Fade's direction (against the last 5 sessions' close-to-close move). Range = the previous
    session's high/low, EQ its middle. Bullish: half buys EQ (target previous high, stop previous low); pdl buys the
    previous low (target EQ, stop one half-range lower). Bearish is the mirror. R is in half-ranges."""
    keys = list(days)
    k = keys.index(d)
    if k < 5:
        return None
    prev = days[keys[k - 1]]
    H, L, C = max(b[2] for b in prev), min(b[3] for b in prev), prev[-1][4]
    direction = -1 if C > days[keys[k - 5]][-1][4] else 1
    bars = days[d]
    if abs(bars[0][1] / C - 1) >= 0.01 or vix_up:
        return {"skip": "news"}
    half = (H - L) / 2
    if half <= 0:
        return None
    bb = bars if direction > 0 else flip(bars)
    h_, l_, eq = (H, L, (H + L) / 2) if direction > 0 else (-L, -H, -(H + L) / 2)
    lvl, tgt, stop = (eq, h_, l_) if trig == "half" else (l_, eq, l_ - half)
    got = disc_run(bb, lvl, tgt, stop, mode)
    if not got:
        return None
    pts, entry = got
    return {"side": "long" if direction > 0 else "short", "entry": round(direction * entry, 2),
            "risk_pct": round(100 * half / abs(entry), 3), "r": round(pts / half, 3),
            "exit": "target" if pts >= (tgt - entry) - 1e-9 else ("stop" if pts <= (stop - entry) + 1e-9 else "close")}


def box_run(bars, H, L, style="plain"):
    """disc-box for a long (mirror the bars for a short): (points made, entry, entry bar time, exit) or None.
    style "half" is disc-box-half: points are the average of two halves (one at the 75% target, one with its stop at
    the entry from the next bar and its target at H). "run" and "add": see runner_walk.
    H, L = the previous session's high/low. Discount = below EQ by 14:00; the low bar is the lowest-low bar since;
    entry = the first close above the low bar's high while still below EQ; no trade if the previous low trades first
    or the first such close is above EQ. Stop L, target L + 0.75 x range, stop first inside a bar, out at 15:15."""
    eq, tgt = (H + L) / 2, L + 0.75 * (H - L)
    k = next((i for i, b in enumerate(bars) if b[0] <= DISC_LAST and b[3] < eq), None)
    if k is None or bars[k][3] <= L:
        return None
    low, j = k, None
    for i in range(k + 1, len(bars)):
        t, o, h, l, c = bars[i]
        if t > DISC_LAST or l <= L:
            return None
        if c > bars[low][2]:
            if c >= eq:
                return None
            j = i
            break
        if l < bars[low][3]:
            low = i
    if j is None:
        return None
    entry, last, t_in = bars[j][4], bars[j][4], bars[j][0]
    if style in ("run", "add"):
        pts, why = runner_walk(bars, j, entry, L, tgt, H, style == "add")
        return pts, entry, t_in, why
    half = style == "half"
    first = None                                  # points booked by half one, once the 75% target is hit
    for t, o, h, l, c in bars[j + 1:]:
        if t > DISC_EXIT:
            break
        if first is None:
            if l <= L:
                return L - entry, entry, t_in, "stop"
            if h >= tgt:
                if not half:
                    return tgt - entry, entry, t_in, "target"
                first = tgt - entry
                if h >= H:
                    return (first + H - entry) / 2, entry, t_in, "target+high"
        else:
            if l <= entry:
                return first / 2, entry, t_in, "target+breakeven"
            if h >= H:
                return (first + H - entry) / 2, entry, t_in, "target+high"
        last = c
    if first is not None:
        return (first + last - entry) / 2, entry, t_in, "target+close"
    return last - entry, entry, t_in, "close"


def runner_walk(bars, j, entry, L, tgt, H, add):
    """disc-box-run / disc-box-add after the entry bar j: (points per first unit, exit). Two units share the stop L
    until the 75% target books one; the runner's stop then moves to the entry and after each bar to the lowest low of
    the last three bars if higher. add=True buys one more unit the first time price trades above H (at H, or the
    open if above it), by ADD_LAST and only after the first unit booked; it shares the runner's stop. Stop first
    inside a bar; out at 15:15. Points = total over the units / 2."""
    first, stop, add_px, lows, last = None, L, None, [], bars[j][4]
    tag = lambda: "+add" if add_px is not None else ""
    for t, o, h, l, c in bars[j + 1:]:
        if t > DISC_EXIT:
            break
        if first is None:
            if l <= L:
                return L - entry, "stop"
            if h >= tgt:
                first, stop = tgt - entry, entry
                if add and h >= H and t <= ADD_LAST:
                    add_px = max(o, H)
        else:
            if l <= stop:
                pts = first + stop - entry + (stop - add_px if add_px is not None else 0)
                return pts / 2, "target+trail" + tag()
            if add and add_px is None and h >= H and t <= ADD_LAST:
                add_px = max(o, H)
        lows.append(l)
        last = c
        if first is not None:
            stop = max(stop, min(lows[-3:]))
    if first is None:
        return last - entry, "close"
    return (first + last - entry + (last - add_px if add_px is not None else 0)) / 2, "target+close" + tag()


def box_day(days, d, vix_up=False, style="plain"):
    """The day's disc-box trade (style: see BOX) as a dict, {"skip": ...} on a news day, or None.
    Bias and range as disc_day."""
    keys = list(days)
    k = keys.index(d)
    if k < 5:
        return None
    prev = days[keys[k - 1]]
    H, L, C = max(b[2] for b in prev), min(b[3] for b in prev), prev[-1][4]
    direction = -1 if C > days[keys[k - 5]][-1][4] else 1
    bars = days[d]
    if abs(bars[0][1] / C - 1) >= 0.01 or vix_up:
        return {"skip": "news"}
    if H <= L:
        return None
    got = box_run(bars, H, L, style) if direction > 0 else box_run(flip(bars), -L, -H, style)
    if not got:
        return None
    pts, entry, t, why = got
    stop = L if direction > 0 else H
    tgt = (L + 0.75 * (H - L)) if direction > 0 else (H - 0.75 * (H - L))
    risk = abs(entry - direction * stop)
    return {"side": "long" if direction > 0 else "short", "entry": round(direction * entry, 2),
            "entry_time": t.strftime("%H:%M"), "stop": round(stop, 2), "target": round(tgt, 2),
            "risk_pct": round(100 * risk / abs(entry), 3), "r": round(pts / risk, 3), "exit": why}


def vix_jumps():
    """{date: True} for days after India VIX rose 10% or more (a stand-in for news days)."""
    try:
        v = load_days("^INDIAVIX", 5)
    except (OSError, ValueError):
        return {}
    keys, out = list(v), {}
    for a, b, c in zip(keys, keys[1:], keys[2:]):
        out[c] = v[b][-1][4] / v[a][-1][4] - 1 >= 0.10
    return out


def dname(trig, mode):
    return "disc-%s-%s" % (trig, mode)


# ---------------------------------------------------------------- multi-day

def daily_events(bars, name_rule):
    """[(index, direction)] of the rule's event days in bars [(date, o, h, l, c)]."""
    n, max_range, direction = DAILY[name_rule]
    out = []
    for i in range(n, len(bars)):
        prev = bars[i - n:i]
        lo, hi = min(b[3] for b in prev), max(b[2] for b in prev)
        d, o, h, l, c = bars[i]
        if max_range is not None and (hi - lo) / c > max_range:
            continue
        if direction > 0 and l < lo and c > lo:
            out.append((i, 1))
        if direction < 0 and h > hi and c < hi:
            out.append((i, -1))
    return out


def one_at_a_time(events):
    """Drop events that come while the rule's previous hold is still open (springs cluster in falling markets)."""
    out, free = [], -1
    for i, d in events:
        if i >= free:
            out.append((i, d))
            free = i + HOLD
    return out


def daily_bars(symbol, rng=None):
    if rng:
        doc = optbt.fetch(symbol, "1d", rng)
        b = optbt.ist_bars(doc)
    else:
        b = optbt.load(symbol, "1d", max_age=6 * 3600)
    return [(x[0].date(), x[1], x[2], x[3], x[4]) for x in b if x[4]]


# ---------------------------------------------------------------- commands

def stats(rows):
    if not rows:
        return "  0 trades"
    rs = [r["r"] for r in rows]
    net = [r["r"] - 100 * COST / r["risk_pct"] for r in rows]
    w = sum(1 for r in rs if r > 0)
    pos, neg = sum(x for x in net if x > 0), -sum(x for x in net if x <= 0)
    return "%3d trades  win %3.0f%%  avg %+5.2fR  net %+5.2fR  total %+6.1fR  PF %4.2f" % (
        len(rs), 100.0 * w / len(rs), sum(rs) / len(rs), sum(net) / len(net), sum(net), pos / neg if neg else float("inf"))


def dstats(rows):
    if not rows:
        return "  0 events"
    rs = [r["ret_pct"] for r in rows]
    return "%3d events  win %3.0f%%  avg %+5.2f%%  total %+6.2f%%" % (
        len(rs), 100.0 * sum(1 for x in rs if x > 0) / len(rs), sum(rs) / len(rs), sum(rs))


def cmd_backtest(args):
    split = date(2026, 11, 1)
    for name, sym in INDICES.items():
        cache = {}
        for tf, lvl, mode in INTRADAY:
            days = cache[tf] if tf in cache else cache.setdefault(tf, load_days(sym, tf))
            before, after = [], []
            for d in days:
                lv = levels(days, d, lvl)
                tr = lv and trade_day(days[d], lv[0], lv[1], lv[2], mode)
                if tr:
                    (before if d < split else after).append(tr)
            print("%-9s %-18s before Nov: %s | Nov on: %s" % (name, vname(tf, lvl, mode), stats(before), stats(after)))
    jumps = vix_jumps()
    for name, sym in INDICES.items():
        days = load_days(sym, 5)
        for trig, mode in DISCOUNT:
            before, after = [], []
            for d in days:
                tr = disc_day(days, d, trig, mode, jumps.get(d, False))
                if tr and "r" in tr:
                    (before if d < split else after).append(tr)
            print("%-9s %-18s before Nov: %s | Nov on: %s" % (name, dname(trig, mode), stats(before), stats(after)))
        for v, style in BOX.items():
            before, after = [], []
            for d in days:
                tr = box_day(days, d, jumps.get(d, False), style)
                if tr and "r" in tr:
                    (before if d < split else after).append(tr)
            print("%-9s %-18s before Nov: %s | Nov on: %s" % (name, v, stats(before), stats(after)))
    if args.no_daily:
        return
    print("\nmulti-day, 10 years of daily bars, hold %d sessions (return in the trade's direction):" % HOLD)
    for name, sym in INDICES.items():
        bars = daily_bars(sym, "10y")
        for rule in DAILY:
            rows = [{"day": bars[i][0], "ret_pct": 100 * dr * (bars[i + HOLD][4] / bars[i][4] - 1)}
                    for i, dr in one_at_a_time(daily_events(bars, rule)) if i + HOLD < len(bars)]
            a = [r for r in rows if r["day"].year <= 2021]
            b = [r for r in rows if r["day"].year >= 2022]
            print("%-9s %-12s 2017-21: %s | 2022-26: %s" % (name, rule, dstats(a), dstats(b)))


def read_log():
    if not os.path.exists(LOG):
        return []
    with open(LOG) as f:
        return [json.loads(line) for line in f if line.strip()]


def cmd_score(args):
    """Log every finished day (intraday) and every finished 10-session hold (multi-day) from --since.
    Run `optbt.py archive` first: the intraday part reads the 5m and 1m archive."""
    since = date.fromisoformat(args.since)
    today = mmxm.to_local(datetime.now().timestamp(), "Asia/Kolkata").date()
    done = {(r["day"], r["index"], r["version"]) for r in read_log()}
    new = []
    for name, sym in INDICES.items():
        cache = {}
        for tf, lvl, mode in INTRADAY:
            days = cache[tf] if tf in cache else cache.setdefault(tf, load_days(sym, tf))
            for d in days:
                key = (str(d), name, vname(tf, lvl, mode))
                if d < since or d >= today or key in done:
                    continue
                lv = levels(days, d, lvl)
                if lv is None:
                    continue
                row = {"day": str(d), "index": name, "version": vname(tf, lvl, mode)}
                row.update(trade_day(days[d], lv[0], lv[1], lv[2], mode) or {"side": None, "r": None, "exit": "no trade"})
                new.append(row)
        days5 = cache[5] if 5 in cache else cache.setdefault(5, load_days(sym, 5))
        jumps = vix_jumps()
        for trig, mode in DISCOUNT:
            for d in days5:
                key = (str(d), name, dname(trig, mode))
                if d < max(since, DISC_FROM) or d >= today or key in done:
                    continue
                tr = disc_day(days5, d, trig, mode, jumps.get(d, False))
                row = {"day": str(d), "index": name, "version": dname(trig, mode)}
                row.update(tr if tr and "r" in tr else {"side": None, "r": None, "exit": (tr or {}).get("skip", "no trade")})
                row.setdefault("entry_time", "-")
                row.setdefault("stop", 0.0)
                new.append(row)
        for v, style in BOX.items():
            for d in days5:
                key = (str(d), name, v)
                if d < max(since, BOX_FROM) or d >= today or key in done:
                    continue
                tr = box_day(days5, d, jumps.get(d, False), style)
                row = {"day": str(d), "index": name, "version": v}
                row.update(tr if tr and "r" in tr else {"side": None, "r": None, "exit": (tr or {}).get("skip", "no trade")})
                row.setdefault("entry_time", "-")
                row.setdefault("stop", 0.0)
                new.append(row)
        bars = [b for b in daily_bars(sym) if b[0] < today]
        for rule in DAILY:
            for i, dr in one_at_a_time(daily_events(bars, rule)):
                d = bars[i][0]
                key = (str(d), name, rule)
                if d < since or key in done or i + HOLD >= len(bars):
                    continue
                new.append({"day": str(d), "index": name, "version": rule, "side": "long" if dr > 0 else "short",
                            "entry": round(bars[i][4], 2), "exit_day": str(bars[i + HOLD][0]),
                            "exit": round(bars[i + HOLD][4], 2),
                            "ret_pct": round(100 * dr * (bars[i + HOLD][4] / bars[i][4] - 1), 3)})
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        for row in new:
            f.write(json.dumps(row) + "\n")
    for row in new:
        if "ret_pct" in row:
            print("%s %-9s %-12s %s at %.2f, %s %.2f -> %+.2f%%" % (row["day"], row["index"], row["version"], row["side"],
                                                                 row["entry"], row["exit_day"], row["exit"], row["ret_pct"]))
        else:
            print("%s %-9s %-12s %s" % (row["day"], row["index"], row["version"], "no trade" if row["r"] is None else
                  "%s %s at %.2f, stop %.2f -> %s %+.2fR" % (row["side"], row["entry_time"], row["entry"], row["stop"],
                                                            row["exit"], row["r"])))
    print("%d new rows -> %s" % (len(new), LOG))
    if args.watch:
        for name, sym in INDICES.items():
            bars = [b for b in daily_bars(sym) if b[0] < today]
            for rule in DAILY:
                for i, dr in one_at_a_time(daily_events(bars, rule)):
                    if i + HOLD >= len(bars) and bars[i][0] >= since:
                        print("open: %s %s %s from %s at %.2f, %d of %d sessions held" % (
                            name, rule, "long" if dr > 0 else "short", bars[i][0], bars[i][4], len(bars) - 1 - i, HOLD))


def cmd_summary(args):
    rows = read_log()
    if not rows:
        print("liquidity forward test: nothing scored yet (from %s)" % FORWARD_START)
        return
    days = sorted({r["day"] for r in rows})
    print("liquidity forward test %s to %s, rules fixed 26 Nov 2026" % (days[0], days[-1]))
    for tf, lvl, mode in INTRADAY:
        v = vname(tf, lvl, mode)
        allr = []
        for name in INDICES:
            rs = [r for r in rows if r["version"] == v and r["index"] == name and r.get("r") is not None]
            allr += rs
            print("  %-18s %-9s %s" % (v, name, stats(rs)))
        print("  %-18s %-9s %s" % (v, "all", stats(allr)))
    for trig, mode in DISCOUNT:
        v = dname(trig, mode)
        rs = [r for r in rows if r["version"] == v and r.get("r") is not None]
        print("  %-18s %-9s %s" % (v, "all", stats(rs)))
    for v in BOX:
        rs = [r for r in rows if r["version"] == v and r.get("r") is not None]
        print("  %-18s %-9s %s" % (v, "all", stats(rs)))
    for rule in DAILY:
        rs = [r for r in rows if r["version"] == rule]
        print("  %-12s %-9s %s" % (rule, "all", dstats(rs)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backtest")
    b.add_argument("--no-daily", action="store_true", help="skip the 10-year daily download")
    s = sub.add_parser("score")
    s.add_argument("--since", default=str(FORWARD_START))
    s.add_argument("--watch", action="store_true", help="also list multi-day holds still running")
    sub.add_parser("summary")
    a = ap.parse_args(argv)
    return {"backtest": cmd_backtest, "score": cmd_score, "summary": cmd_summary}[a.cmd](a)


if __name__ == "__main__":
    main()
