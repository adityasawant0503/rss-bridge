"""Offline tests for factsheet.py: the tear-sheet statistics, the capital-bar checks and the daily series."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
import factsheet as F   # noqa: E402


class TestStats(unittest.TestCase):
    def test_wins_losses_payoff_and_streak(self):
        s = F.stats([100, -50, None, -50, -25, 200])
        self.assertEqual((s["trades"], s["wins"], s["losses"]), (5, 2, 3))
        self.assertEqual(s["avg_win"], 150)
        self.assertAlmostEqual(s["avg_loss"], -41.667, places=3)
        self.assertEqual(s["payoff"], 3.6)
        self.assertEqual(s["streak"], 3)
        self.assertEqual((s["best"], s["worst"]), (200, -50))
        self.assertEqual(s["worst_dd"], -125)

    def test_empty(self):
        s = F.stats([None])
        self.assertEqual(s["trades"], 0)
        self.assertIsNone(s["payoff"])

    def test_slug(self):
        self.assertEqual(F.slug("V1 pyramid-avg"), "v1-pyramid-avg")
        self.assertEqual(F.slug("or-0.00"), "or-0-00")


class TestRobust(unittest.TestCase):
    def test_seeded_and_sensible(self):
        v = [100, -50, 80, -40, 120, -60, 90, -30, 70, -20] * 3
        a, b = F.robust(v), F.robust(v)
        self.assertEqual(a, b)
        self.assertLess(a["p_loss"], 0.05)
        self.assertLessEqual(a["pf_lo"], a["pf_mid"])
        self.assertLessEqual(a["pf_mid"], a["pf_hi"])
        self.assertLessEqual(a["dd_bad"], a["dd_mid"])
        self.assertGreater(a["t"], 2)

    def test_losing_list_and_short_list(self):
        self.assertGreater(F.robust([-10, 5, -10, 5, -10, 5])["p_loss"], 0.5)
        self.assertIsNone(F.robust([1, 2, 3]))


class TestBar(unittest.TestCase):
    def test_backfill_and_drawdown_only_where_measurable(self):
        fwd = F.stats([100] * 30 + [-50])
        checks = F.bar_checks(fwd, None, "R")
        self.assertEqual([c["pass"] for c in checks], [True, True, None, None])
        checks = F.bar_checks(fwd, F.stats([10, -20]), "Rs")
        self.assertEqual([c["pass"] for c in checks], [True, True, False, True])


class TestBuild(unittest.TestCase):
    def test_versions_split_into_backfill_and_forward_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [{"day": "2026-11-20", "index": "NIFTY", "entry": 200.0, "results": {"V3 plain": -2600.0}},
                    {"day": "2026-11-27", "index": "NIFTY", "entry": 180.0, "results": {"V3 plain": 4680.0}},
                    {"day": "2026-11-27", "index": "SENSEX", "entry": 700.0, "results": {"V3 plain": -2800.0}}]
            with open(os.path.join(tmp, "versions.jsonl"), "w") as f:
                f.write("\n".join(json.dumps(r) for r in rows))
            with mock.patch.object(F.D, "RESEARCH", tmp):
                sheets = {s["id"]: s for s in F.build()}
        s = sheets["v3-plain"]
        self.assertEqual(s["backfill"]["trades"], 1)
        self.assertEqual(s["forward"]["trades"], 2)
        self.assertEqual(s["daily"], [{"d": "2026-11-20", "v": -2600.0, "n": 1, "p": "b"},
                                      {"d": "2026-11-27", "v": 1880.0, "n": 2, "p": "f"}])
        self.assertEqual(s["outlay_per_lot"], round((200 * 65 + 180 * 65 + 700 * 20) / 3))
        self.assertEqual(sorted(s["by_index"]), ["NIFTY", "SENSEX"])
        self.assertTrue(s["status"].startswith("Not yet"))


if __name__ == "__main__":
    unittest.main()
