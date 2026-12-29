"""Offline tests for gex.py: the 3-step gamma read (balance of unreached GEX, a key-level break, the biggest strike)."""
import math
import os
import sys
import unittest
from datetime import date, datetime, time as T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
import gex     # noqa: E402
import optbt   # noqa: E402

DAY = date(2026, 12, 1)          # a Tuesday
EXP = date(2026, 12, 8)


def bars5(path, fill=None):
    """5m bars from 09:15 with the given (o, h, l, c), then flat bars to 15:25 at the last close (or fill)."""
    out, m = [], 9 * 60 + 15
    for o, h, l, c in path:
        out.append((T(m // 60, m % 60), o, h, l, c))
        m += 5
    last = out[-1][4] if fill is None else fill
    while m <= 15 * 60 + 25:
        out.append((T(m // 60, m % 60), last, last + 1, last - 1, last))
        m += 5
    return out


def contracts(put_oi=None, call_oi=None, iv=0.12):
    put_oi = put_oi or {}
    call_oi = call_oi or {}
    return ([{"exp": EXP, "k": k, "typ": "PE", "oi": oi, "iv": iv} for k, oi in put_oi.items()] +
            [{"exp": EXP, "k": k, "typ": "CE", "oi": oi, "iv": iv} for k, oi in call_oi.items()])


OR_PATH = [(25000, 25020, 24990, 25010), (25010, 25030, 25000, 25020), (25020, 25025, 25000, 25005)]  # OR 24990-25030


class TestGreeks(unittest.TestCase):
    def test_implied_vol_round_trip(self):
        tau = optbt.tau_years(datetime(2026, 11, 30, 15, 30), EXP)
        for kind, K in (("CE", 25200), ("PE", 24800)):
            p = optbt.bs(25000, K, tau, 0.137, kind)
            self.assertAlmostEqual(gex.implied_vol(p, 25000, K, tau, kind), 0.137, places=4)

    def test_no_solution_under_intrinsic(self):
        tau = optbt.tau_years(datetime(2026, 11, 30, 15, 30), EXP)
        self.assertIsNone(gex.implied_vol(150, 25000, 24800, tau, "CE"))     # intrinsic is 200
        self.assertIsNone(gex.implied_vol(0, 25000, 25200, tau, "CE"))

    def test_gamma_matches_finite_difference_and_peaks_at_the_money(self):
        tau, v, K = 5 / 365, 0.13, 25000
        h = 1.0
        fd = (optbt.bs(K + h, K, tau, v, "CE") - 2 * optbt.bs(K, K, tau, v, "CE") + optbt.bs(K - h, K, tau, v, "CE")) / h ** 2
        self.assertAlmostEqual(gex.gamma(K, K, tau, v), fd, delta=abs(fd) * 0.01)
        self.assertGreater(gex.gamma(25000, 25000, tau, v), gex.gamma(25000, 25400, tau, v))


class TestSurface(unittest.TestCase):
    def test_otm_side_sets_the_strike_volatility_and_expired_rows_go(self):
        prev = date(2026, 11, 30)
        tau = optbt.tau_years(datetime.combine(prev, T(15, 30)), EXP)
        rows = [
            {"exp": EXP, "k": 24800, "typ": "PE", "c": optbt.bs(25000, 24800, tau, 0.15, "PE"), "oi": 100, "u": 25000},
            {"exp": EXP, "k": 24800, "typ": "CE", "c": 200.0, "oi": 50, "u": 25000},          # under intrinsic
            {"exp": EXP, "k": 25200, "typ": "CE", "c": optbt.bs(25000, 25200, tau, 0.11, "CE"), "oi": 70, "u": 25000},
            {"exp": prev, "k": 25000, "typ": "CE", "c": 5.0, "oi": 999, "u": 25000},          # expired yesterday
        ]
        s = {(c["k"], c["typ"]): c for c in gex.surface(rows, prev)}
        self.assertEqual(set(s), {(24800, "PE"), (24800, "CE"), (25200, "CE")})
        self.assertAlmostEqual(s[(24800, "CE")]["iv"], 0.15, places=3)    # the call borrows its put's volatility
        self.assertAlmostEqual(s[(25200, "CE")]["iv"], 0.11, places=3)


class TestRead(unittest.TestCase):
    def test_only_unreached_strikes_count(self):
        c = contracts(put_oi={24900: 10, 25000: 1000}, call_oi={25100: 10, 25000: 1000})
        calls, puts = gex.gex_map(c, 25010, datetime(2026, 12, 1, 10, 0), hi=25040, lo=24980)
        self.assertEqual(set(calls), {25100})       # the 25000 call is below the day's high: reached
        self.assertEqual(set(puts), {24900})        # the 25000 put is above the day's low: reached

    def test_expired_contracts_are_left_out(self):
        c = [{"exp": DAY, "k": 24900, "typ": "PE", "oi": 1000, "iv": 0.12}]
        self.assertTrue(gex.gex_map(c, 25000, datetime(2026, 12, 1, 15, 0), 25010, 24990)[1])
        self.assertFalse(gex.gex_map(c, 25000, datetime(2026, 12, 1, 15, 30), 25010, 24990)[1])

    def test_two_to_one_or_nothing(self):
        self.assertEqual(gex.read({1: 2.0}, {2: 1.0})[0], "up")
        self.assertEqual(gex.read({1: 1.0}, {2: 2.0})[0], "down")
        self.assertIsNone(gex.read({1: 1.9}, {2: 1.0})[0])
        self.assertIsNone(gex.read({}, {})[0])

    def test_biggest_strike(self):
        self.assertEqual(gex.biggest({24900: 3.0, 24800: 5.0, 24700: 1.0}), 24800)
        self.assertIsNone(gex.biggest({}))


class TestTrade(unittest.TestCase):
    def run_or(self, path, c, fill=None):
        bars = bars5(path, fill)
        days = {DAY: bars}
        hi, lo, start, before = gex.levels(days, DAY, "or")
        self.assertEqual((hi, lo, start), (25030, 24990, 3))
        return gex.trade_day(DAY, bars, hi, lo, start, before, c)

    def test_puts_heavy_break_down_hits_put_support(self):
        c = contracts(put_oi={24900: 5000, 24800: 1000}, call_oi={25100: 500})
        path = OR_PATH + [(25000, 25000, 24970, 24980),          # 09:30 bar closes under the OR low: the break
                          (24980, 24985, 24940, 24950), (24950, 24955, 24895, 24900)]
        t = self.run_or(path, c)
        self.assertEqual((t["side"], t["entry_time"], t["entry"], t["stop"], t["target"]), ("short", "09:35", 24980, 25000, 24900))
        self.assertEqual(t["exit"], "target")
        self.assertAlmostEqual(t["r"], 4.0)
        self.assertLess(t["r_net"], t["r"])

    def test_read_against_the_break_is_no_trade(self):
        c = contracts(put_oi={24900: 100}, call_oi={25100: 5000})   # calls heavy
        path = OR_PATH + [(25000, 25000, 24970, 24980), (24980, 24985, 24940, 24950)]
        t = self.run_or(path, c)
        self.assertIsNone(t["r"])
        self.assertEqual(t["exit"], "read against the break")

    def test_even_balance_is_no_trade(self):
        c = contracts(put_oi={24900: 1000}, call_oi={25100: 1000})
        t = self.run_or(OR_PATH + [(25000, 25000, 24970, 24980)], c)
        self.assertEqual((t["r"], t["exit"]), (None, "no read on the break"))

    def test_stop_first_when_a_bar_reaches_both(self):
        c = contracts(put_oi={24900: 5000}, call_oi={25100: 500})
        path = OR_PATH + [(25000, 25000, 24970, 24980), (24980, 25001, 24890, 24950)]
        self.assertEqual(self.run_or(path, c)["exit"], "stop")

    def test_out_at_the_close_when_neither_is_reached(self):
        c = contracts(put_oi={24900: 5000}, call_oi={25100: 500})
        t = self.run_or(OR_PATH + [(25000, 25000, 24970, 24980)], c, fill=24970)
        self.assertEqual(t["exit"], "close")
        self.assertAlmostEqual(t["r"], (24980 - 24970) / 20)

    def test_a_fresh_break_is_needed_and_a_second_break_can_pass(self):
        # The first break (up) has the puts heavier, so it fails; price comes back inside and the later break down passes.
        c = contracts(put_oi={24900: 5000}, call_oi={25060: 500})
        path = OR_PATH + [(25020, 25040, 25020, 25035),          # breaks up: puts heavy -> against
                          (25035, 25036, 25010, 25015),          # back inside
                          (25015, 25016, 24975, 24980),          # breaks down: passes
                          (24980, 24982, 24895, 24900)]
        t = self.run_or(path, c)
        self.assertEqual((t["side"], t["entry_time"], t["breaks"]), ("short", "09:45", 2))
        self.assertEqual(t["exit"], "target")

    def test_no_look_ahead_in_the_read(self):
        # The big put strike 24950 is reached only after the break; at the break it still counts as put support.
        c = contracts(put_oi={24950: 5000, 24800: 100}, call_oi={25100: 100})
        path = OR_PATH + [(25000, 25000, 24970, 24980), (24980, 24985, 24945, 24950)]
        t = self.run_or(path, c)
        self.assertEqual((t["target"], t["exit"]), (24950, "target"))

    def test_no_break_after_the_last_break_bar(self):
        c = contracts(put_oi={24900: 5000}, call_oi={25100: 500})
        path = list(OR_PATH)
        m = 9 * 60 + 30
        while m < 13 * 60:                                  # inside the range until 13:00
            path.append((25005, 25010, 25000, 25005))
            m += 5
        path.append((25005, 25006, 24960, 24970))           # 13:00 bar breaks: too late
        self.assertEqual(self.run_or(path, c)["exit"], "no break")

    def test_previous_day_level(self):
        prev = date(2026, 11, 30)
        days = {prev: bars5([(25000, 25100, 24950, 25050)], fill=25050), DAY: bars5([(25050, 25060, 24930, 24940)])}
        hi, lo, start, before = gex.levels(days, DAY, "pd")
        self.assertEqual((start, before), (0, 25050))
        self.assertLessEqual(lo, 24950)
        c = contracts(put_oi={24850: 5000}, call_oi={25200: 100})
        t = gex.trade_day(DAY, days[DAY], hi, lo, start, before, c)
        self.assertEqual((t["side"], t["entry_time"], t["target"]), ("short", "09:20", 24850))


class TestFadeSkip(unittest.TestCase):
    def test_skips_only_when_the_read_is_against_the_fade(self):
        reads = [("2026-12-01", "NIFTY", "down", "up", -3000.0),      # puts against a call-heavy read: skipped
                 ("2026-12-01", "SENSEX", "up", "down", -1000.0),     # calls against a put-heavy read: skipped
                 ("2026-12-02", "NIFTY", "down", "down", 2500.0),     # agrees: traded
                 ("2026-12-31", "NIFTY", "up", None, 400.0)]          # no read: traded (forward)
        rows = gex.skip_rows(reads)
        self.assertEqual([r["pnl"] for r in rows], [None, None, 2500.0, 400.0])
        self.assertEqual([r["phase"] for r in rows], ["b", "b", "b", "f"])
        self.assertTrue(all(r["version"] == gex.SKIP for r in rows))
        self.assertEqual(rows[0]["v5"], -3000.0)


if __name__ == "__main__":
    unittest.main()
