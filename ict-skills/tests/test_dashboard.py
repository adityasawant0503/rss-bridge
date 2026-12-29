"""Offline tests for dashboard.py: the track-record arithmetic and the capital-bar wording."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
spec = importlib.util.spec_from_file_location("dashboard", os.path.join(ROOT, "ict-india", "dashboard.py"))
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)


class TestRecord(unittest.TestCase):
    def test_record_counts_wins_pf_and_drawdown(self):
        r = D.record([100, -50, None, -50, 200])
        self.assertEqual(r["trades"], 4)
        self.assertEqual(r["win"], 0.5)
        self.assertEqual(r["total"], 200)
        self.assertEqual(r["pf"], 3.0)
        self.assertEqual(r["worst_dd"], -100)

    def test_empty_record(self):
        self.assertEqual(D.record([None])["trades"], 0)


class TestReadiness(unittest.TestCase):
    def rec(self, trades, pf, total=1.0, dd=0.0):
        return {"trades": trades, "pf": pf, "total": total, "worst_dd": dd}

    def test_needs_trades_and_pf(self):
        self.assertEqual(D.readiness(self.rec(12, 1.1), "R"), "Not yet: 12/30 trades, PF below 1.3")

    def test_without_a_backfill_only_the_forward_bar_is_met(self):
        self.assertEqual(D.readiness(self.rec(31, 1.6), "R"), "Forward bar met: no backfill yet")

    def test_risk_unit_record_with_a_good_backfill_needs_a_rupee_version(self):
        self.assertEqual(D.readiness(self.rec(31, 1.6), "R", self.rec(40, 1.4)),
                         "Forward and backfill bars met: needs a rupee version")

    def test_rupee_record_with_a_good_backfill_is_ready(self):
        self.assertEqual(D.readiness(self.rec(31, 1.6), "Rs", self.rec(80, 1.4)), "Ready")

    def test_backfill_and_drawdown_are_checked(self):
        self.assertEqual(D.readiness(self.rec(31, 1.6, dd=-25000), "Rs", self.rec(80, 0.9)),
                         "Not yet: backfill PF below 1.3, drawdown over 20%")


class TestTrades(unittest.TestCase):
    def test_real_money_and_index_ideas(self):
        rows = [{"id": "india-1", "market": "india", "day": "2026-11-12", "setup": "real-discretionary",
                 "contract": "SENSEX 12 NOV 82000 CE", "entry": 230.0, "exit": 0.1, "qty": 80.0, "status": "closed"},
                {"id": "india-2", "market": "india", "day": "2026-11-13", "setup": "ict-idea", "symbol": "NIFTY",
                 "entry": 25190.6, "exit": 25241.6, "qty": None, "status": "closed"},
                {"id": "india-3", "market": "india", "day": "2026-12-03", "setup": "discretionary-real", "real": True,
                 "contract": "NIFTY 08 DEC 25700 CE", "entry": 129.45, "exit": 169.65, "qty": 65.0, "pnl": 2613.0,
                 "status": "closed"},
                {"id": "us-1", "market": "us", "day": "2026-11-01", "entry": 1, "exit": 2, "qty": 1}]
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "journal.jsonl"), "w") as f:
                f.write("\n".join(json.dumps(r) for r in rows) + "\n")
            with mock.patch.object(D.mmxm, "STATE_DIR", d):
                out = {r["id"]: r for r in D.trades_rows()}
        self.assertEqual(set(out), {"india-1", "india-2", "india-3"})
        self.assertEqual(out["india-1"]["money"], "real")
        self.assertEqual(out["india-1"]["pnl"], -18392)
        self.assertIsNone(out["india-2"]["pnl"])
        self.assertEqual(out["india-2"]["money"], "paper")
        self.assertEqual(out["india-3"]["pnl"], 2613)


class TestQuantLabCopy(unittest.TestCase):
    def test_paper_only_drops_real_money_rows_plan_and_meta(self):
        desk = {"plan": [{"index": "NIFTY"}], "scoreboard": [{"name": "V1"}], "equity": [{"cum": 1}],
                "trades": [{"id": "a", "money": "real"}, {"id": "b", "money": "paper"}],
                "exported": "2026-12-15T10:05:00+05:30", "meta": [{"label": "dashboard.py"}]}
        out = D.paper_only(desk)
        self.assertEqual([t["id"] for t in out["trades"]], ["b"])
        self.assertNotIn("meta", out)
        self.assertEqual(out["plan"], [])
        self.assertEqual(out["scoreboard"], desk["scoreboard"])
        self.assertEqual(out["exported"], desk["exported"])


if __name__ == "__main__":
    unittest.main()
