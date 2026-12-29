"""Offline tests for sigopt.py and backfill.py: rebuilding a signal's timing and pricing it as an option."""
import os
import sys
import unittest
from datetime import date, datetime, time as T

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
import sigopt     # noqa: E402
import backfill   # noqa: E402
import sweep      # noqa: E402


def bars5(path):
    """5m bars from 09:15 with the given (o, h, l, c), then flat bars to 15:25."""
    out, m = [], 9 * 60 + 15
    for o, h, l, c in path:
        out.append((T(m // 60, m % 60), o, h, l, c))
        m += 5
    last = out[-1][4]
    while m <= 15 * 60 + 25:
        out.append((T(m // 60, m % 60), last, last + 1, last - 1, last))
        m += 5
    return out


class TestParse(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(sigopt.parse("or-0.00"), ("sweep", "close", 5))
        self.assertEqual(sigopt.parse("ifvg-tap-1m-or"), ("ifvg", "tap", 1))
        self.assertEqual(sigopt.parse("ifvg-close-3m-or"), ("ifvg", "close", 3))

    def test_backfill_notes(self):
        self.assertIn("In-sample", backfill.note_for("or-0.00"))
        self.assertIn("before their first backtest", backfill.note_for("ifvg-close-1m-or"))
        self.assertIsNone(backfill.note_for("spring-20"))


class TestTiming(unittest.TestCase):
    def test_sweep_target_found_in_the_right_bar(self):
        # opening range 100-110; 09:30 bar sweeps below 100 and closes back inside at 101: long, stop 98, target 107
        b = bars5([(105, 110, 104, 106), (106, 108, 102, 103), (103, 104, 100, 102),
                   (102, 103, 98, 101), (101, 104, 100.5, 103), (103, 107.5, 102, 107)])
        tr = sweep.trade_day(b, 110, 100, 0.0, sweep.FIRST_ENTRY)
        self.assertEqual((tr["side"], tr["entry"], tr["stop"], tr["target"], tr["exit"]), ("long", 101, 98, 107, "target"))
        sig = dict(tr, version="or-0.00", day="2026-12-01", index="NIFTY")
        t_in, t_out, s_out, how = sigopt.timing(sig, b)
        self.assertEqual((t_in, t_out, s_out, how), (T(9, 35), T(9, 42, 30), 107, "target"))

    def test_a_logged_row_that_doesnt_rebuild_is_refused(self):
        b = bars5([(105, 110, 104, 106), (106, 108, 102, 103), (103, 104, 100, 102),
                   (102, 103, 98, 101), (101, 104, 100.5, 103), (103, 107.5, 102, 107)])
        sig = {"version": "or-0.00", "side": "long", "entry_time": "09:30", "entry": 101, "stop": 98, "target": 107,
               "r": -1.0}
        self.assertIsNone(sigopt.timing(sig, b))


class TestPricer(unittest.TestCase):
    def test_price_moves_with_the_index_and_stays_in_the_days_range(self):
        day, exp = date(2026, 12, 1), date(2026, 12, 8)
        sess = [(datetime(2026, 12, 1, 9, 15), 25000, 25010, 24990, 25000),
                (datetime(2026, 12, 1, 15, 25), 25000, 25010, 24990, 25000)]
        q = {"o": 200.0, "c": 180.0, "h": 260.0, "l": 120.0}
        px = sigopt.Pricer(day, q, sess, 25000, "CE", exp)
        self.assertTrue(px.ok())
        lo, hi = px(24950, T(10, 0)), px(25050, T(10, 0))
        self.assertLess(lo, hi)
        self.assertLessEqual(px(26000, T(10, 0)), 260.0)
        self.assertGreaterEqual(px(24000, T(10, 0)), 120.0)


if __name__ == "__main__":
    unittest.main()
