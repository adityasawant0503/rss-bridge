"""Offline tests for pulse.py: reading a PulsEdge pre-market file against the fade's direction."""
import importlib.util
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
spec = importlib.util.spec_from_file_location("pulse", os.path.join(ROOT, "ict-india", "pulse.py"))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

PM = {"date": "2026-11-13", "sentiment": "Mildly bearish",
      "checklist": [{"title": "Nifty 50 last close", "dir": "down"}, {"title": "US close", "dir": "down"},
                    {"title": "Asia", "dir": "flat"}, {"title": "DXY", "dir": "flat"},
                    {"title": "Brent", "dir": "flat"}, {"title": "India VIX", "dir": "up"}]}


class TestPulse(unittest.TestCase):
    def test_counts_and_agreement(self):
        r = P.reading(PM, "PE")
        self.assertEqual((r["lean"], r["up"], r["down"], r["flat"], r["agree"]), ("bear", 1, 2, 3, True))
        self.assertFalse(P.reading(PM, "CE")["agree"])

    def test_neutral_sentiment_neither_agrees_nor_disagrees(self):
        self.assertIsNone(P.reading(dict(PM, sentiment="Neutral"), "PE")["agree"])
        self.assertEqual(P.lean("Bullish"), "bull")

    def test_only_a_reading_written_this_morning_counts(self):
        today = __import__("datetime").date(2026, 12, 11)
        fresh = dict(P.reading(dict(PM, date="2026-12-11", updated="2026-12-11T10:01:58+05:30"), "PE"))
        self.assertIsNone(P.staleness(fresh, today))
        overnight = dict(fresh, pm_updated="2026-12-11T01:00:49+05:30")
        self.assertIn("01:00", P.staleness(overnight, today))
        old_day = dict(fresh, pm_date="2026-12-12", pm_updated="2026-12-12T12:20:05+05:30")
        self.assertEqual(P.staleness(old_day, __import__("datetime").date(2026, 12, 14)), "NOT TODAY'S")


class TestFadeSide(unittest.TestCase):
    def test_a_session_the_daily_series_lacks_is_filled_from_5m_bars(self):
        import datetime as dt
        days = [dt.date(2026, 12, d) for d in (7, 8, 9, 10, 11, 14)]
        closes = [84478, 84407, 84512, 83840, 84605, 84602]           # 14 Dec above 8 Dec: a stale read says PUTS
        d = {day: (None, c, c, c, c) for day, c in zip(days, closes)}
        t0 = dt.datetime(2026, 12, 15, 9, 15)
        bars = [(t0 + dt.timedelta(minutes=5 * k), 84500, 84510, 84480, 84489) for k in range(20)]
        self.assertEqual(P.fade_side(d, bars, dt.date(2026, 12, 16)), "CE")   # 15 Dec 84,489 below 9 Dec 84,512
        self.assertEqual(d[dt.date(2026, 12, 15)][4], 84489)


if __name__ == "__main__":
    unittest.main()
