"""Offline tests for liquidity.py: the sweep -> IFVG -> retest entry and the multi-day spring, on hand-made bars."""
import importlib.util
import os
import sys
import unittest
from datetime import date, time as T, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
spec = importlib.util.spec_from_file_location("liquidity", os.path.join(ROOT, "ict-india", "liquidity.py"))
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)


def session(rows):
    """5m bars from 09:15 out of (o, h, l, c) rows."""
    out, m = [], 9 * 60 + 15
    for o, h, l, c in rows:
        out.append((T(m // 60, m % 60), o, h, l, c))
        m += 5
    return out


OR = [(105, 110, 100, 106), (106, 109, 101, 104), (104, 108, 102, 104)]          # opening range 100-110
DROP = [(104, 105, 101, 101),        # 09:30
        (101, 101, 97, 98),          # 09:35
        (98, 99, 94, 95),            # 09:40 sweeps 100; FVG 99-101 (09:30 low above 09:40 high)
        (95, 103, 95, 102)]          # 09:45 closes above 101: the FVG is inverted
RUN = [(102, 106, 102, 105),         # 09:50
       (105, 105, 100.5, 104),       # 09:55 back to the IFVG top 101: long fills at 101, stop 94 (risk 7)
       (104, 109, 103, 108),
       (108, 116, 107, 115)]         # 10:05 reaches 115 = 2R


class TestIntraday(unittest.TestCase):
    def test_sweep_inversion_and_retest_fill(self):
        bars = session(OR + DROP + RUN)
        self.assertEqual(L.long_setup(bars, 100, T(9, 30)), (8, 101, 94, None))
        tr = L.trade_day(bars, 110, 100, T(9, 30))
        self.assertEqual((tr["side"], tr["entry_time"], tr["entry"], tr["stop"], tr["exit"], tr["r"]),
                         ("long", "09:55", 101, 94, "target", 2.0))

    def test_entry_bar_can_only_stop(self):
        bars = session(OR + DROP + [(102, 106, 102, 105), (103, 104, 93, 95), (95, 130, 95, 128)])
        tr = L.trade_day(bars, 110, 100, T(9, 30))
        self.assertEqual((tr["entry"], tr["exit"], tr["r"]), (101, "stop", -1.0))

    def test_no_inversion_no_trade(self):
        flat = [(95, 99.5, 95, 99)] * 14                  # never closes above the FVG top of 101
        self.assertIsNone(L.long_setup(session(OR + DROP[:3] + flat), 100, T(9, 30)))

    def test_short_is_the_mirror(self):
        mirror = [(t, 200 - o, 200 - l, 200 - h, 200 - c) for t, o, h, l, c in session(OR + DROP + RUN)]
        tr = L.trade_day(mirror, 100, 90, T(9, 30))       # the mirrored opening range is 90-100
        self.assertEqual((tr["side"], tr["entry"], tr["stop"], tr["r"]), ("short", 99, 106, 2.0))

    def test_closes_at_the_last_bar_without_target_or_stop(self):
        bars = session(OR + DROP + RUN[:2] + [(104, 105, 103, 104.5)])
        self.assertAlmostEqual(L.trade_day(bars, 120, 100, T(9, 30))["r"], 3.5 / 7, places=3)


class TestSwingEntries(unittest.TestCase):
    """Aditya's two entries (27 Nov 2026): the inversion candle's close, or a tap of the IFVG top on the next candle;
    target the previous swing high, stop to break-even at +1R."""
    def test_close_entry_targets_the_high_before_the_sweep(self):
        bars = session(OR + DROP + RUN)
        self.assertEqual(L.long_setup(bars, 100, T(9, 30), "close"), (6, 102, 94, 110))
        tr = L.trade_day(bars, 120, 100, T(9, 30), "close")
        self.assertEqual((tr["entry_time"], tr["entry"], tr["target"], tr["exit"], tr["r"]), ("09:45", 102, 110, "target", 1.0))

    def test_tap_only_on_the_next_candle(self):
        self.assertIsNone(L.long_setup(session(OR + DROP + RUN), 100, T(9, 30), "tap"))      # 09:50 low 102 never taps 101
        bars = session(OR + DROP + [(102, 104, 100.8, 103)] + RUN[1:])
        tr = L.trade_day(bars, 120, 100, T(9, 30), "tap")
        self.assertEqual((tr["entry_time"], tr["entry"], tr["exit"]), ("09:50", 101, "target"))
        self.assertAlmostEqual(tr["r"], 9 / 7, places=2)

    def test_stop_moves_to_break_even_at_1r(self):
        bars = session(OR + DROP + [(102, 104, 100.8, 103), (103, 109, 103, 108), (108, 108, 99, 100)])
        tr = L.trade_day(bars, 120, 100, T(9, 30), "tap")
        self.assertEqual((tr["exit"], tr["r"]), ("breakeven", 0.0))

    def test_swing_target_is_the_latest_pivot_above_the_entry(self):
        bars = session([(0, h, 0, 0) for h in (100, 101, 105, 102, 101, 99, 98)])
        self.assertEqual(L.swing_target(bars, 6, 103), 105)
        self.assertIsNone(L.swing_target(bars, 6, 106))


class TestDiscount(unittest.TestCase):
    """Bias + discount: previous range 100-110 (EQ 105, half-range 5)."""
    def test_touch_buys_eq_and_reaches_the_previous_high(self):
        bars = session([(107, 108, 106, 107), (107, 107, 104, 104.5), (104.5, 111, 104, 110.5)])
        self.assertEqual(L.disc_run(bars, 105, 110, 100, "touch"), (5, 105))

    def test_reclaim_waits_for_a_close_back_above(self):
        bars = session([(107, 108, 106, 107), (107, 107, 104, 104.5), (104.5, 106, 104, 105.5), (105.5, 110.2, 105, 110)])
        self.assertEqual(L.disc_run(bars, 105, 110, 100, "reclaim"), (4.5, 105.5))

    def test_stop_first_inside_a_bar(self):
        bars = session([(107, 108, 104, 106), (106, 111, 99, 105)])
        self.assertEqual(L.disc_run(bars, 105, 110, 100, "touch"), (-5, 105))

    def test_day_takes_the_fade_bias_and_skips_news(self):
        days = {}
        for k, c in enumerate([120, 118, 116, 114, 112]):
            days[date(2026, 1, 5 + k)] = session([(c, c + 1, c - 1, c)] * 3)
        days[date(2026, 1, 12)] = session([(105, 110, 100, 106)])       # previous day: range 100-110, close 106
        days[date(2026, 1, 13)] = session([(107, 108, 106, 107), (107, 107, 104, 104.5), (104.5, 111, 104, 110.5)])
        tr = L.disc_day(days, date(2026, 1, 13), "half", "touch")
        self.assertEqual((tr["side"], tr["entry"], tr["r"], tr["exit"]), ("long", 105, 1.0, "target"))   # 5-day fall: bullish
        self.assertEqual(L.disc_day(days, date(2026, 1, 13), "half", "touch", vix_up=True), {"skip": "news"})


class TestLoadDays(unittest.TestCase):
    def test_a_1530_print_is_not_a_bar(self):
        import calendar, datetime as dt, json, tempfile
        from unittest import mock
        start = calendar.timegm(dt.datetime(2026, 12, 15, 3, 45).timetuple())      # 09:15 IST
        raw = [[start + 300 * k, 100, 101, 99, 100, 0] for k in range(75)]          # 09:15 to 15:25
        raw.append([start + 300 * 75, 90, 90, 90, 90, 0])                           # the 15:30 print
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"bars": raw}, f)
        with mock.patch.object(L.optbt, "archive_name", return_value=f.name):
            b = L.load_days("^NSEI", 5)[dt.date(2026, 12, 15)]
        os.unlink(f.name)
        self.assertEqual((len(b), b[-1][0], min(x[3] for x in b), b[-1][4]), (75, dt.time(15, 25), 99, 100))


class TestDiscBox(unittest.TestCase):
    """disc-box: previous range 100-110 (EQ 105, target 107.5 = the 75% level, stop 100)."""
    def test_higher_low_in_discount_enters_and_reaches_the_75_percent_level(self):
        bars = session([(107, 108, 106, 107), (106, 106, 103, 103.5), (103.5, 104, 101, 101.5),
                        (101.5, 104.5, 101.2, 104.2), (104.2, 108, 104, 107.8)])
        pts, entry, t, why = L.box_run(bars, 110, 100)
        self.assertEqual((round(pts, 6), entry, t, why), (3.3, 104.2, bars[3][0], "target"))

    def test_previous_low_first_means_no_trade(self):
        bars = session([(107, 108, 106, 107), (106, 106, 103, 103.5), (103.5, 104, 99.9, 101.5),
                        (101.5, 104.5, 101.2, 104.2), (104.2, 108, 104, 107.8)])
        self.assertIsNone(L.box_run(bars, 110, 100))

    def test_first_higher_low_close_above_eq_is_left_to_the_reclaim_version(self):
        bars = session([(107, 108, 106, 107), (106, 106, 103, 103.5), (103.5, 106.8, 103.2, 106.5),
                        (106.5, 108, 106, 107.8)])
        self.assertIsNone(L.box_run(bars, 110, 100))

    def test_day_takes_the_fade_bias_and_reports_entry_stop_and_target(self):
        days = {}
        for k, c in enumerate([120, 118, 116, 114, 112]):
            days[date(2026, 1, 5 + k)] = session([(c, c + 1, c - 1, c)] * 3)
        days[date(2026, 1, 12)] = session([(105, 110, 100, 106)])
        days[date(2026, 1, 13)] = session([(107, 108, 106, 107), (106, 106, 103, 103.5), (103.5, 104, 101, 101.5),
                                           (101.5, 104.5, 101.2, 104.2), (104.2, 108, 104, 107.8)])
        tr = L.box_day(days, date(2026, 1, 13))
        self.assertEqual((tr["side"], tr["entry"], tr["stop"], tr["target"], tr["exit"]), ("long", 104.2, 100, 107.5, "target"))
        self.assertAlmostEqual(tr["r"], 0.786, places=3)
        self.assertEqual(L.box_day(days, date(2026, 1, 13), vix_up=True), {"skip": "news"})

    def test_short_is_the_mirror(self):
        days = {}
        for k, c in enumerate([88, 90, 92, 94, 96]):
            days[date(2026, 1, 5 + k)] = session([(c, c + 1, c - 1, c)] * 3)
        days[date(2026, 1, 12)] = session([(105, 110, 100, 104)])       # 5-day rise: bearish bias
        days[date(2026, 1, 13)] = session([(103, 104, 102, 103), (104, 107, 104, 106.5), (106.5, 109, 106, 108.5),
                                           (108.5, 108.8, 105.5, 105.8), (105.8, 106, 102, 102.2)])
        tr = L.box_day(days, date(2026, 1, 13))
        self.assertEqual((tr["side"], tr["entry"], tr["stop"], tr["target"], tr["exit"]), ("short", 105.8, 110, 102.5, "target"))


class TestDiscBoxHalf(unittest.TestCase):
    """disc-box-half: entry 104.2, stop 100, first target 107.5, second target the previous high 110."""
    START = [(107, 108, 106, 107), (106, 106, 103, 103.5), (103.5, 104, 101, 101.5), (101.5, 104.5, 101.2, 104.2)]

    def walk(self, rest):
        pts, entry, t, why = L.box_run(session(self.START + rest), 110, 100, "half")
        return round(pts, 6), why

    def test_second_half_reaches_the_previous_high(self):
        self.assertEqual(self.walk([(104.2, 108, 104, 107.8), (107.8, 110.5, 107, 110.2)]), (4.55, "target+high"))

    def test_second_half_back_to_entry_is_break_even(self):
        self.assertEqual(self.walk([(104.2, 108, 104, 107.8), (107.8, 108, 104.1, 104.5)]), (1.65, "target+breakeven"))

    def test_second_half_out_at_the_close(self):
        self.assertEqual(self.walk([(104.2, 108, 104, 107.8), (107.8, 109, 106, 108.5)]), (3.8, "target+close"))

    def test_one_bar_through_both_targets_books_both(self):
        self.assertEqual(self.walk([(104.2, 110.5, 104, 110)]), (4.55, "target+high"))

    def test_stop_before_the_first_target_takes_both_halves(self):
        self.assertEqual(self.walk([(104.2, 105, 99.5, 100)]), (-4.2, "stop"))

    def test_short_mirror_reaches_the_previous_low(self):
        days = {}
        for k, c in enumerate([88, 90, 92, 94, 96]):
            days[date(2026, 1, 5 + k)] = session([(c, c + 1, c - 1, c)] * 3)
        days[date(2026, 1, 12)] = session([(105, 110, 100, 104)])
        days[date(2026, 1, 13)] = session([(103, 104, 102, 103), (104, 107, 104, 106.5), (106.5, 109, 106, 108.5),
                                           (108.5, 108.8, 105.5, 105.8), (105.8, 106, 102, 102.2), (102.2, 102.4, 99.8, 100.2)])
        tr = L.box_day(days, date(2026, 1, 13), style="half")
        self.assertEqual((tr["side"], tr["entry"], tr["exit"]), ("short", 105.8, "target+high"))
        self.assertAlmostEqual(tr["r"], 4.55 / 4.2, places=3)


class TestDiscBoxRunner(unittest.TestCase):
    """disc-box-run / -add: entry 104.2, stop 100, partial at 107.5, previous high 110, 15-minute trail."""
    START = TestDiscBoxHalf.START
    TRAIL = [(104.2, 108, 104, 107.8), (107.8, 109, 107, 108.8), (108.8, 109.5, 108, 109.2),
             (109.2, 109.6, 108.5, 109), (109, 109.1, 106.5, 106.8)]
    BREAK = [(104.2, 108, 104, 107.8), (107.8, 110.6, 107, 110.4), (110.4, 112, 110, 111.8), (111.8, 112.5, 111, 112),
             (112, 112.2, 111.5, 112.1), (112.1, 113, 111.6, 112.8), (112.8, 112.9, 110.8, 111)]

    def walk(self, rest, style):
        pts, entry, t, why = L.box_run(session(self.START + rest), 110, 100, style)
        return round(pts, 6), why

    def test_runner_trails_under_the_last_three_lows(self):
        # partial 3.3; the trail reaches 107 (lows 107, 108, 108.5) and the next bar takes it: (3.3 + 2.8) / 2
        self.assertEqual(self.walk(self.TRAIL, "run"), (3.05, "target+trail"))
        self.assertEqual(self.walk(self.TRAIL, "add"), (3.05, "target+trail"))     # never above 110: no add

    def test_add_above_the_previous_high_rides_the_same_trail(self):
        # out at 111: partial 3.3 + runner 6.8 (+ add 1.0 from 110)
        self.assertEqual(self.walk(self.BREAK, "run"), (5.05, "target+trail"))
        self.assertEqual(self.walk(self.BREAK, "add"), (5.55, "target+trail+add"))

    def test_one_bar_through_both_levels_books_and_adds(self):
        self.assertEqual(self.walk([(104.2, 110.5, 104, 110.2)], "add"), (4.75, "target+close+add"))

    def test_stop_before_the_partial_takes_both_units(self):
        self.assertEqual(self.walk([(104.2, 105, 99.5, 100)], "add"), (-4.2, "stop"))

    def test_no_add_after_the_cutoff(self):
        bars = session(self.START) + [(T(14, 0), 104.2, 108, 104, 107.8), (T(14, 35), 107.8, 110.6, 107, 110.4)]
        pts, entry, t, why = L.box_run(bars, 110, 100, "add")
        self.assertEqual((round(pts, 6), why), (round((3.3 + 6.2) / 2, 6), "target+close"))


class TestDaily(unittest.TestCase):
    def bars(self, last):
        d0 = date(2026, 1, 1)
        rows = [(d0 + timedelta(days=k), 102, 104, 100, 102) for k in range(25)]
        return rows + [(d0 + timedelta(days=25),) + last]

    def test_spring_needs_a_close_back_above_the_low(self):
        self.assertEqual(L.daily_events(self.bars((101, 102, 99, 101)), "spring-20"), [(25, 1)])
        self.assertEqual(L.daily_events(self.bars((101, 102, 99, 99.5)), "spring-20"), [])

    def test_upthrust_needs_a_tight_range(self):
        self.assertEqual(L.daily_events(self.bars((103, 105, 102, 103)), "upthrust-20"), [(25, -1)])
        wide = [(date(2026, 1, 1) + timedelta(days=k), 100, 120 if k == 10 else 104, 100, 102) for k in range(25)]
        wide.append((date(2026, 1, 26), 103, 125, 102, 103))
        self.assertEqual(L.daily_events(wide, "upthrust-20"), [])      # 20-day range 20% > 6%

    def test_one_hold_at_a_time(self):
        ev = [(30, 1), (31, 1), (39, 1), (40, 1), (52, 1)]
        self.assertEqual(L.one_at_a_time(ev), [(30, 1), (40, 1), (52, 1)])     # holds last HOLD = 10 sessions


if __name__ == "__main__":
    unittest.main()
