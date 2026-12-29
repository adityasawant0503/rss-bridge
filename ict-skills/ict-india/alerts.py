"""Quant Lab deployments: run a strategy on paper and get it as Telegram messages.

A deployment is a strategy, a channel (Telegram for now; the web page shows the same record) and the day it started.
Each run of `compose` adds that day's messages to an outbox; `send` posts what isn't sent yet (tgsend.py).

  welcome   once, when a strategy is deployed: what will arrive and when
  plan      the 10:15 paper plan, for the fade versions that buy the plan's contract (V1-V7), with that version's
            exit levels
  result    each finished forward day of the strategy since it was deployed, with the running record
  weekly    on Fridays: the week, the record since deployment and where the strategy stands against the bar

Results come from the forward-test logs through factsheet.py, scored by the same engines as every other number in
Quant Lab, so a message never says more than the factsheet does. Every message is marked as paper research.
Paper only: nothing here places orders, and the messages never tell anyone to trade.

Nothing in a message gives the method away: strategies go by their catalogue names (catalogue.py), never the research
codes or rules. Each deployment has a licence code, printed on every message and hidden in it as zero-width
characters (read_fingerprint recovers it from pasted text), and the sender switches Telegram's protect_content on,
so messages can't be forwarded or saved. A leak can still be photographed; the licence code says whose it was.

  python3 alerts.py deploy "V5 pyramid-trail"     start (paper, Telegram); a Store key works too: sextant-5
  python3 alerts.py stop sextant-5                stop
  python3 alerts.py list
  python3 alerts.py compose [--day YYYY-MM-DD] [--weekly] [--fresh-plan]
  python3 alerts.py preview                       the messages not sent yet
  python3 alerts.py send                          needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID

Files (private, git-ignored, backed up): ict/research/deployments.json, telegram-outbox.jsonl, telegram-sent.txt.
"""
import argparse
import base64
import hashlib
import html
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmxm        # noqa: E402
import tgsend      # noqa: E402
import catalogue   # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
RESEARCH = os.path.join(mmxm.STATE_DIR, "research")
DEPLOYMENTS = os.path.join(RESEARCH, "deployments.json")
OUTBOX = os.path.join(RESEARCH, "telegram-outbox.jsonl")
SENT = os.path.join(RESEARCH, "telegram-sent.txt")
DESK = os.path.join(mmxm.STATE_DIR, "dashboard", "desk.json")
FOOT = "<i>Paper research, not investment advice. Quant Lab is not registered with SEBI.</i>"
FADE = "Fade versions"
esc = html.escape


# ---------- formatting ----------
def fmt(v, unit, signed=True):
    if unit == "Rs":
        s = "₹" + format(abs(round(v)), ",")
        return (("+" if v > 0 else "−" if v < 0 else "") if signed else ("−" if v < 0 else "")) + s
    sign = ("+" if v > 0 else "−" if v < 0 else "") if signed else ("−" if v < 0 else "")
    return sign + ("%.2fR" % abs(v) if unit == "R" else "%.2f%%" % abs(v))


def costs(unit):
    return "after costs" if unit == "Rs" else "before costs"


def day_label(d):
    return date.fromisoformat(d).strftime("%a %-d %b")


def today_ist():
    return datetime.now(IST).date().isoformat()


# ---------- deployments ----------
def load_deployments(path=DEPLOYMENTS):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f).get("deployments", [])


def save_deployments(deps, path=DEPLOYMENTS):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"deployments": deps}, f, indent=1, ensure_ascii=False)
        f.write("\n")


def dep_id(name, channel="telegram"):
    return "dep-%s-%s" % ("".join(c if c.isalnum() else "-" for c in name.lower()).strip("-"), channel)


def deploy(deps, name, day, channel="telegram", by="owner"):
    """Add (or restart) a paper deployment. Returns (deps, the deployment, whether it is new)."""
    i = dep_id(name, channel)
    for d in deps:
        if d["id"] == i:
            if d["status"] == "active":
                return deps, d, False
            d.update(status="active", since=day, stopped=None, licence=None)
            d["licence"] = licence(d)
            return deps, d, True
    d = {"id": i, "strategy": name, "channel": channel, "since": day, "status": "active", "mode": "paper", "by": by}
    d["licence"] = licence(d)
    return deps + [d], d, True


def stop(deps, name, day, channel="telegram"):
    i = dep_id(name, channel)
    for d in deps:
        if d["id"] == i and d["status"] == "active":
            d.update(status="stopped", stopped=day)
            return True
    return False


# ---------- licence ----------
ZW = ("\u200b", "\u200c")        # zero-width space / non-joiner: 0 / 1
ZW_END = "\u2060"                 # word joiner closes the mark


def licence(dep):
    """A short code per deployment, printed on every message, so a screenshot shows whose copy it was."""
    if dep.get("licence"):
        return dep["licence"]
    h = hashlib.sha1(("%s|%s" % (dep["id"], dep["since"])).encode()).digest()
    return "QL-" + base64.b32encode(h)[:5].decode()


def fingerprint(code):
    """The licence code again as invisible characters: they survive copy and paste, so pasted text can be traced."""
    return "".join(ZW[int(b)] for ch in code.encode() for b in format(ch, "08b")) + ZW_END


def read_fingerprint(text):
    """The licence code hidden in a pasted message, or None."""
    bits = "".join("0" if c == ZW[0] else "1" for c in text.split(ZW_END)[0] if c in ZW)
    if not bits or len(bits) % 8:
        return None
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)).decode(errors="replace")


# ---------- messages ----------
def record_since(sheet, since, through="9999"):
    rows = [r for r in sheet["daily"] if r["p"] == "f" and since <= r["d"] <= through]
    return rows, sum(r["v"] for r in rows), sum(r["n"] for r in rows)


def title(sheet):
    """Buyer-facing name from the catalogue; research codes only for strategies outside it (owner deployments)."""
    return catalogue.display(sheet) if sheet["name"] in catalogue.EDITIONS and catalogue.family(sheet) else sheet["name"]


def status_line(sheet):
    st = sheet["status"]
    if st == "Ready":
        return "Status: cleared the capital bar."
    if st.startswith("Forward"):
        return "Status: in forward test, forward bar met; not offered yet."
    return "Status: in forward test; not offered yet."


def head(text, dep):
    return "<b>%s</b>%s" % (text, fingerprint(licence(dep)))


def foot(dep):
    return ("<i>Licence %s · for this chat only. Paper research, not investment advice. "
            "Quant Lab is not registered with SEBI.</i>" % licence(dep))


def msg_welcome(dep, sheet):
    u, fam = sheet["unit"], catalogue.family(sheet)
    lines = [head("Quant Lab · deployed on paper", dep),
             "<b>%s</b> now runs on paper and reports here." % esc(title(sheet))]
    if fam:
        lines += ["%s. %s." % (esc(fam["style"]), esc(fam["window"]))]
    lines += ["", "Each trading day:"]
    if sheet["name"] in FADE_EXITS:
        lines.append("• about 10:10 IST, the 10:15 paper plan: contract, premium and exit levels")
    lines += ["• the paper result of each finished day, %s, with the running record" % costs(u),
              "• on Fridays, a summary against the capital bar", "",
              "Messages can't be forwarded or saved, and each carries this chat's licence code. "
              "To share Quant Lab, use a referral link (from launch).", status_line(sheet), "", foot(dep)]
    return "\n".join(lines)


# The exits of the fade versions as price levels (multiples of the entry premium), the same as versions.run_exit
# (test_alerts checks them against it). Only versions that buy the plan's at-the-money contract at 10:15 are here;
# the entry variants (V8, E1-E4) buy other contracts, so they get results but no plan message.
FADE_EXITS = {
    "V1 pyramid-avg":   {"stop": 0.80, "add": 1.15, "after_add": 1.075, "target": 1.40},
    "V2 pyramid-keep":  {"stop": 0.80, "add": 1.15, "target": 1.40},
    "V3 plain":         {"stop": 0.80, "target": 1.40},
    "V4 quick":         {"stop": 0.80, "target": 1.15},
    "V5 pyramid-trail": {"stop": 0.80, "add": 1.15, "trail": (1.40, 1.25)},
    "V6 plain-trail":   {"stop": 0.80, "trail": (1.40, 1.25)},
    "V7 plain-close":   {"stop": 0.80},
}


def plan_lines(rule, p):
    """The levels for one index's contract under one version's exits."""
    x, P = FADE_EXITS[rule], p["premium"]
    rp = lambda m: "₹" + "{:,.1f}".format(P * m)      # noqa: E731
    out = ["%s at about %s · stop %s" % (esc(p["contract"]), rp(1), rp(x["stop"]))]
    if x.get("add"):
        out.append("   add 1 lot at %s; %s" % (rp(x["add"]), "both stops then move to %s" % rp(x["after_add"])
                                               if x.get("after_add") else "the stop stays where it is"))
    if x.get("target"):
        out.append("   target %s" % rp(x["target"]))
    if x.get("trail"):
        out.append("   at %s the stop moves up to %s, then it runs" % (rp(x["trail"][0]), rp(x["trail"][1])))
    out.append("   otherwise out at the close")
    return out


def msg_plan(dep, sheet, plan):
    lines = [head("10:15 paper plan · %s" % esc(title(sheet)), dep)]
    for p in sorted(plan, key=lambda p: p["index"] != "SENSEX"):
        lines += plan_lines(sheet["name"], p)
    lines += ["Levels come from the model's premium; on paper they're redone from the real 10:15 price. "
              "The paper result follows the next morning, once the day is scored.", "", foot(dep)]
    return "\n".join(lines)


def msg_result(dep, sheet, row):
    u = sheet["unit"]
    rows, tot, n = record_since(sheet, dep["since"], row["d"])
    lines = [head("Paper result · %s" % esc(title(sheet)), dep),
             "%s: %s, %s %s" % (day_label(row["d"]), "%d trade%s" % (row["n"], "" if row["n"] == 1 else "s"),
                                fmt(row["v"], u), costs(u)),
             "Since deployed on %s: %s over %d trade%s" % (day_label(dep["since"]), fmt(tot, u), n, "" if n == 1 else "s"),
             status_line(sheet), "", foot(dep)]
    return "\n".join(lines)


def msg_weekly(dep, sheet, day):
    u = sheet["unit"]
    d0 = (date.fromisoformat(day) - timedelta(days=date.fromisoformat(day).weekday())).isoformat()
    week = [r for r in sheet["daily"] if r["p"] == "f" and d0 <= r["d"] <= day]
    rows, tot, n = record_since(sheet, dep["since"], day)
    wt, wn = sum(r["v"] for r in week), sum(r["n"] for r in week)
    lines = [head("Week to %s · %s" % (day_label(day), esc(title(sheet))), dep),
             "This week: %s over %d trade%s, %s" % (fmt(wt, u), wn, "" if wn == 1 else "s", costs(u)),
             "Since deployed on %s: %s over %d trade%s" % (day_label(dep["since"]), fmt(tot, u), n, "" if n == 1 else "s")]
    bar = sheet.get("bar") or []
    if bar:
        lines.append("Capital bar: " + ", ".join(("✓ " if c.get("pass") else "✗ " if c.get("pass") is False else "· ")
                                                  + esc(c["check"]) for c in bar))
    lines += [status_line(sheet), "", foot(dep)]
    return "\n".join(lines)


def compose(deps, sheets, plan, day, outbox_ids, weekly=None):
    """The new messages for `day` as [{id, at, deployment, kind, text}], skipping ids already in the outbox."""
    by_name = {s["name"]: s for s in sheets}
    weekly = date.fromisoformat(day).weekday() == 4 if weekly is None else weekly
    out = []

    def add(dep, kind, key, text):
        i = "%s:%s:%s" % (kind, dep["id"], key)
        if i not in outbox_ids:
            outbox_ids.add(i)
            out.append({"id": i, "at": day, "deployment": dep["id"], "strategy": dep["strategy"], "kind": kind, "text": text})

    for dep in deps:
        if dep["status"] != "active" or dep["channel"] != "telegram":
            continue
        sheet = by_name.get(dep["strategy"])
        if not sheet:
            continue
        add(dep, "welcome", dep["since"], msg_welcome(dep, sheet))
        if sheet["name"] in FADE_EXITS and plan and all(p.get("day") == day for p in plan):
            add(dep, "plan", day, msg_plan(dep, sheet, plan))
        for row in sheet["daily"]:
            if row["p"] == "f" and dep["since"] <= row["d"] < day:
                add(dep, "result", row["d"], msg_result(dep, sheet, row))
        if weekly:
            add(dep, "weekly", day, msg_weekly(dep, sheet, day))
    return out


def read_outbox(path=OUTBOX):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def sent_ids(path=SENT):
    if not os.path.exists(path):
        return set()
    with open(path) as f:
        return {line.strip() for line in f if line.strip()}


def board(deps, sheets, outbox, sent, requests=()):
    """Deployments for the web page: buyer-facing name, the record since each started and its last messages. No
    research codes, rules or plans: the Quant Lab can be shared by link and carries no live plan."""
    by_name = {s["name"]: s for s in sheets}
    out = []
    for dep in deps:
        s = by_name.get(dep["strategy"])
        if not s:
            continue
        rows, tot, n = record_since(s, dep["since"])
        msgs = [{"at": m["at"], "kind": m["kind"], "text": m["text"], "sent": m["id"] in sent}
                for m in outbox if m["deployment"] == dep["id"] and m["kind"] != "plan"]
        key, label = catalogue.stage(s["status"])
        out.append({"id": licence(dep), "name": title(s), "channel": dep["channel"], "mode": dep["mode"],
                    "since": dep["since"], "status": dep["status"], "stopped": dep.get("stopped"),
                    "licence": licence(dep), "unit": s["unit"], "stage": key, "stage_label": label,
                    "total": round(tot, 2), "trades": n, "days": len(rows), "messages": msgs[-8:]})
    return out


# ---------- commands ----------
def _sheets():
    import factsheet
    return factsheet.build()


def _plan(fresh=False):
    if fresh:                   # straight from the engine (fetches today's prices), for the 10:05 run
        import dashboard
        return dashboard.plan_rows()
    try:
        with open(DESK) as f:
            return json.load(f).get("plan") or []
    except (OSError, ValueError):
        return []


def cmd_deploy(a):
    name = catalogue.resolve(a.name, _sheets())
    if not name:
        sys.exit("alerts: no strategy or Store key %r (see factsheet.py list)" % a.name)
    deps, d, new = deploy(load_deployments(), name, a.day or today_ist(), by=a.by)
    save_deployments(deps)
    print("alerts: %s %s (paper, %s) from %s, licence %s" % ("deployed" if new else "already running:", name,
                                                             d["channel"], d["since"], d["licence"]))


def cmd_stop(a):
    name = catalogue.resolve(a.name, _sheets()) or a.name
    deps = load_deployments()
    ok = stop(deps, name, a.day or today_ist())
    save_deployments(deps)
    print("alerts: %s %s" % ("stopped" if ok else "not running:", name))


def cmd_list(a):
    for d in load_deployments():
        print("%-8s %-28s %-9s since %s%s" % (d["status"], d["strategy"], d["channel"], d["since"],
                                              " (stopped %s)" % d["stopped"] if d.get("stopped") else ""))


def cmd_compose(a):
    day = a.day or today_ist()
    box = read_outbox()
    late = day == today_ist() and datetime.now(IST).strftime("%H:%M") >= "10:15"    # a plan after 10:15 is stale
    new = compose(load_deployments(), _sheets(), [] if late else _plan(a.fresh_plan), day, {m["id"] for m in box},
                  weekly=True if a.weekly else None)
    with open(OUTBOX, "a") as f:
        for m in new:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    kinds = {}
    for m in new:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    print("alerts: %d new message(s)%s" % (len(new), "".join(" · %s %d" % kv for kv in sorted(kinds.items()))))


def cmd_preview(a):
    sent = sent_ids()
    todo = [m for m in read_outbox() if m["id"] not in sent]
    for m in todo:
        print("---- %s" % m["id"])
        print(m["text"])
    print("alerts: %d message(s) not sent" % len(todo))


def cmd_send(a):
    tgsend.send(OUTBOX, SENT)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("deploy", cmd_deploy), ("stop", cmd_stop)):
        p = sp.add_parser(name)
        p.add_argument("name", help="research name or Store key (sextant-5)")
        p.add_argument("--day")
        p.add_argument("--by", default="owner", help="who asked: owner, or web for a Store request")
        p.set_defaults(fn=fn)
    sp.add_parser("list").set_defaults(fn=cmd_list)
    p = sp.add_parser("compose")
    p.add_argument("--day")
    p.add_argument("--weekly", action="store_true")
    p.add_argument("--fresh-plan", action="store_true", help="build today's plan now instead of reading desk.json")
    p.set_defaults(fn=cmd_compose)
    sp.add_parser("preview").set_defaults(fn=cmd_preview)
    sp.add_parser("send").set_defaults(fn=cmd_send)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
