"""Offline tests for alerts.py and tgsend.py: deployments, the Telegram messages and sending each message once."""
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ict-india"))
import alerts   # noqa: E402
import tgsend   # noqa: E402

FADE = {"id": "v5-pyramid-trail", "name": "V5 pyramid-trail", "group": "Fade versions", "unit": "Rs",
        "rule": "Morning Fade with the add; after +40% trail the stop at +25%", "status": "Not yet: backfill PF below 1.3",
        "forward": {"total": 5000.0, "trades": 6, "pf": 1.5},
        "bar": [{"check": "30+ forward trades", "pass": False, "value": 6}],
        "daily": [{"d": "2026-12-18", "v": 900.0, "n": 2, "p": "f"}, {"d": "2026-12-21", "v": -400.0, "n": 2, "p": "f"},
                  {"d": "2026-12-22", "v": 1500.0, "n": 2, "p": "f"}, {"d": "2026-08-20", "v": 50.0, "n": 1, "p": "b"}]}
IFVG = {"id": "ifvg-tap-1m-or", "name": "ifvg-tap-1m-or", "group": "IFVG (sweep -> inversion)", "unit": "R",
        "rule": "Sweep, close through a <gap>, tap entry", "status": "Forward and backfill bars met: needs a rupee version",
        "forward": {"total": 3.5, "trades": 9, "pf": 1.9}, "bar": [],
        "daily": [{"d": "2026-12-22", "v": -1.25, "n": 1, "p": "f"}]}
PLAN = [{"index": "NIFTY", "day": "2026-12-23", "contract": "NIFTY 29 DEC 25000 PE", "premium": 200.0, "stop": 160.0,
         "add": 230.0, "avg_stop": 215.0},
        {"index": "SENSEX", "day": "2026-12-23", "contract": "SENSEX 31 DEC 82000 PE", "premium": 700.0, "stop": 560.0,
         "add": 805.0, "avg_stop": 752.5}]


class TestFormat(unittest.TestCase):
    def test_units(self):
        self.assertEqual(alerts.fmt(12345.4, "Rs"), "+₹12,345")
        self.assertEqual(alerts.fmt(-400, "Rs"), "−₹400")
        self.assertEqual(alerts.fmt(-1.25, "R"), "−1.25R")
        self.assertEqual(alerts.fmt(0.5, "%"), "+0.50%")
        self.assertEqual(alerts.costs("Rs"), "after costs")
        self.assertEqual(alerts.costs("R"), "before costs")


class TestDeployments(unittest.TestCase):
    def test_deploy_once_then_stop_and_restart(self):
        deps, d, new = alerts.deploy([], "V5 pyramid-trail", "2026-12-21")
        self.assertTrue(new)
        self.assertEqual((d["id"], d["mode"], d["status"]), ("dep-v5-pyramid-trail-telegram", "paper", "active"))
        deps, _, new = alerts.deploy(deps, "V5 pyramid-trail", "2026-12-22")
        self.assertFalse(new)
        self.assertEqual(len(deps), 1)
        self.assertTrue(alerts.stop(deps, "V5 pyramid-trail", "2026-12-23"))
        self.assertFalse(alerts.stop(deps, "V5 pyramid-trail", "2026-12-23"))
        deps, d, new = alerts.deploy(deps, "V5 pyramid-trail", "2026-12-24")
        self.assertTrue(new)
        self.assertEqual((d["since"], d["status"], d["stopped"]), ("2026-12-24", "active", None))

    def test_saved_and_loaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "d.json")
            deps, _, _ = alerts.deploy([], "ifvg-tap-1m-or", "2026-12-21")
            alerts.save_deployments(deps, p)
            self.assertEqual(alerts.load_deployments(p), deps)
            self.assertEqual(alerts.load_deployments(os.path.join(tmp, "none.json")), [])


class TestCompose(unittest.TestCase):
    def setUp(self):
        self.deps, _, _ = alerts.deploy([], "V5 pyramid-trail", "2026-12-21")
        self.deps, _, _ = alerts.deploy(self.deps, "ifvg-tap-1m-or", "2026-12-21")

    def test_messages_for_a_day(self):
        msgs = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-23", set(), weekly=False)
        kinds = [(m["strategy"], m["kind"]) for m in msgs]
        self.assertEqual(kinds, [("V5 pyramid-trail", "welcome"), ("V5 pyramid-trail", "plan"),
                                 ("V5 pyramid-trail", "result"), ("V5 pyramid-trail", "result"),
                                 ("ifvg-tap-1m-or", "welcome"), ("ifvg-tap-1m-or", "result")])
        for m in msgs:
            self.assertIn("Paper research, not investment advice", m["text"])
            self.assertNotIn("buy", m["text"].lower())

    def test_results_count_only_days_since_deployment_and_run_up_to_that_day(self):
        msgs = alerts.compose(self.deps, [FADE], [], "2026-12-23", set(), weekly=False)
        res = [m for m in msgs if m["kind"] == "result"]
        self.assertEqual([m["id"].split(":")[-1] for m in res], ["2026-12-21", "2026-12-22"])
        self.assertIn("Since deployed on Mon 21 Dec: −₹400 over 2 trades", res[0]["text"])
        self.assertIn("Since deployed on Mon 21 Dec: +₹1,100 over 4 trades", res[1]["text"])

    def test_plan_only_for_fade_versions_and_only_for_today(self):
        msgs = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-24", set(), weekly=False)
        self.assertFalse([m for m in msgs if m["kind"] == "plan"])        # the plan is for the 23rd
        msgs = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-23", set(), weekly=False)
        plan = [m for m in msgs if m["kind"] == "plan"]
        self.assertEqual(len(plan), 1)
        t = plan[0]["text"]
        self.assertLess(t.index("SENSEX"), t.index("NIFTY"))
        self.assertIn("SENSEX 31 DEC 82000 PE at about ₹700.0 · stop ₹560.0", t)
        self.assertIn("add 1 lot at ₹805.0; the stop stays where it is", t)     # V5 keeps its stop after the add
        self.assertIn("at ₹980.0 the stop moves up to ₹875.0, then it runs", t)
        self.assertNotIn("target", t)

    def test_nothing_twice(self):
        ids = set()
        first = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-23", ids, weekly=True)
        again = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-23", ids, weekly=True)
        self.assertTrue(first)
        self.assertEqual(again, [])

    def test_text_is_escaped_for_telegram_html(self):
        odd = dict(IFVG, name="x<y>", group="Lab ideas")
        deps, _, _ = alerts.deploy([], "x<y>", "2026-12-21")
        msgs = alerts.compose(deps, [odd], [], "2026-12-23", set(), weekly=False)
        self.assertIn("x&lt;y&gt;", msgs[0]["text"])

    def test_messages_never_give_the_method_away(self):
        msgs = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-23", set(), weekly=True)
        for m in msgs:
            for secret in ("pyramid", "ifvg", "trail the stop", "Sweep", "gap", "V5"):
                self.assertNotIn(secret.lower(), m["text"].lower(), m["id"])
        names = {m["strategy"]: m["text"] for m in msgs if m["kind"] == "welcome"}
        self.assertIn("Sextant 5", names["V5 pyramid-trail"])
        self.assertIn("Quadrant 1", names["ifvg-tap-1m-or"])

    def test_every_message_carries_the_licence_seen_and_hidden(self):
        lic = self.deps[0]["licence"]
        self.assertRegex(lic, r"^QL-[A-Z2-7]{5}$")
        for m in alerts.compose(self.deps[:1], [FADE], PLAN, "2026-12-23", set(), weekly=True):
            self.assertIn("Licence %s" % lic, m["text"])
            self.assertEqual(alerts.read_fingerprint(m["text"]), lic)
        self.assertIsNone(alerts.read_fingerprint("plain text"))

    def test_licence_is_stable_and_changes_on_redeploy(self):
        deps, d1, _ = alerts.deploy([], "V5 pyramid-trail", "2026-12-21")
        _, again, _ = alerts.deploy([], "V5 pyramid-trail", "2026-12-21")
        self.assertEqual(d1["licence"], again["licence"])
        alerts.stop(deps, "V5 pyramid-trail", "2026-12-22")
        _, d2, _ = alerts.deploy(deps, "V5 pyramid-trail", "2026-12-28")
        self.assertNotEqual(d2["licence"], again["licence"])

    def test_stopped_deployments_get_nothing(self):
        alerts.stop(self.deps, "V5 pyramid-trail", "2026-12-22")
        msgs = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-23", set(), weekly=False)
        self.assertEqual({m["strategy"] for m in msgs}, {"ifvg-tap-1m-or"})

    def test_web_board_leaves_the_plan_and_the_codes_out(self):
        msgs = alerts.compose(self.deps, [FADE, IFVG], PLAN, "2026-12-23", set(), weekly=False)
        b = alerts.board(self.deps, [FADE, IFVG], msgs, {msgs[0]["id"]})
        v5 = [d for d in b if d["name"] == "Sextant 5"][0]
        self.assertEqual((v5["total"], v5["trades"], v5["days"]), (1100.0, 4, 2))
        self.assertNotIn("plan", [m["kind"] for m in v5["messages"]])
        self.assertTrue(v5["messages"][0]["sent"])
        for secret in ("pyramid", "ifvg"):
            self.assertNotIn(secret, json.dumps(b, ensure_ascii=False).lower())


class TestPlanLevelsMatchTheEngine(unittest.TestCase):
    """The plan's levels must be what versions.run_exit does, so a message never states an exit the scoring doesn't use."""

    def test_each_version(self):
        import versions
        P = 100.0
        for rule, x in alerts.FADE_EXITS.items():
            # a stop-out straight away
            pts, fills = versions.run_exit(rule, P, [(x["stop"] * P - 1, P, P)])
            self.assertAlmostEqual(pts, (x["stop"] - 1) * P, msg=rule)
            # a rise to the add level and back down: the add happens only where the plan says so
            pts, fills = versions.run_exit(rule, P, [(P, 1.16 * P, 1.16 * P), (0.5 * P, P, P)])
            if x.get("add"):
                self.assertEqual(fills, 4, rule)
                stop = x.get("after_add", x["stop"])
                self.assertAlmostEqual(pts, (stop - 1) * P + (stop - x["add"]) * P, msg=rule)
            else:
                self.assertEqual(fills, 2, rule)
            # a run past +40% that later slips to +20%: each rule exits at its own level (lows checked first in a bar)
            path = [(P, 1.16 * P, 1.16 * P), (1.2 * P, 1.5 * P, 1.45 * P), (1.2 * P, 1.3 * P, 1.2 * P)]
            pts, _ = versions.run_exit(rule, P, path)
            e = x.get("target") or (x["trail"][1] if x.get("trail") else 1.2)
            exp = (e - 1) * P + ((e - x["add"]) * P if x.get("add") and e > 1.15 else 0)
            self.assertAlmostEqual(pts, exp, msg=rule)


class TestCatalogue(unittest.TestCase):
    def test_names_keys_and_listing(self):
        import catalogue
        self.assertEqual(catalogue.display(FADE), "Sextant 5")
        self.assertEqual(catalogue.resolve("sextant-5", [FADE, IFVG]), "V5 pyramid-trail")
        self.assertEqual(catalogue.resolve("V5 pyramid-trail", [FADE]), "V5 pyramid-trail")
        self.assertIsNone(catalogue.resolve("nothing", [FADE]))
        lst = catalogue.listing([FADE, IFVG])
        self.assertEqual([f["name"] for f in lst], ["Sextant", "Quadrant"])
        self.assertEqual(lst[0]["editions"][0]["key"], "sextant-5")
        text = json.dumps(lst).lower()
        for secret in ("pyramid", "ifvg", "rule", "trail"):
            self.assertNotIn(secret, text)


class FakeTelegram:
    def __init__(self, fail_at=None):
        self.texts, self.fail_at = [], fail_at

    def __call__(self, req, timeout=30):
        if self.fail_at is not None and len(self.texts) == self.fail_at:
            raise OSError("network down")
        self.texts.append(json.loads(req.data)["text"])
        return io.StringIO('{"ok": true}')


class TestSend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.box, self.sent = os.path.join(self.tmp.name, "o.jsonl"), os.path.join(self.tmp.name, "s.txt")
        with open(self.box, "w") as f:
            for i in range(3):
                f.write(json.dumps({"id": "m%d" % i, "text": "hello %d" % i}) + "\n")
        tgsend.time.sleep = lambda s: None

    def tearDown(self):
        self.tmp.cleanup()

    def test_without_a_token_nothing_is_sent(self):
        out = []
        self.assertEqual(tgsend.send(self.box, self.sent, token="", chat="", out=out.append), 0)
        self.assertIn("3 message(s) waiting", out[0])
        self.assertFalse(os.path.exists(self.sent))

    def test_messages_are_protected_from_forwarding(self):
        tg = FakeTelegram()
        seen = []
        orig = tg.__call__

        def spy(req, timeout=30):
            seen.append(json.loads(req.data))
            return orig(req, timeout)
        tgsend.send(self.box, self.sent, "t", "c", spy, out=lambda s: None)
        self.assertTrue(all(b["protect_content"] for b in seen))

    def test_each_message_once_and_resume_after_a_failure(self):
        tg = FakeTelegram(fail_at=2)
        self.assertEqual(tgsend.send(self.box, self.sent, "t", "c", tg, out=lambda s: None), 2)
        tg2 = FakeTelegram()
        self.assertEqual(tgsend.send(self.box, self.sent, "t", "c", tg2, out=lambda s: None), 1)
        self.assertEqual(tg2.texts, ["hello 2"])
        self.assertEqual(tgsend.send(self.box, self.sent, "t", "c", FakeTelegram(), out=lambda s: None), 0)


if __name__ == "__main__":
    unittest.main()
