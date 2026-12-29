"""Quant Lab's product catalogue: the names and plain descriptions buyers see, kept apart from the research codes.

The research codes (V5 pyramid-trail, ifvg-tap-1m-or, ...) describe the method, so they stay in the owner's views.
Anything a buyer sees (the Store, Telegram messages, a client report) uses these names and says only what a buyer needs
to judge fit: what is traded, when, how long a position is held and how much capital and risk it takes. The entry and
exit rules never leave Quant Lab: signals are sent, or (after exchange empanelment) orders are placed through the
buyer's broker, but the logic is not handed over. That is a black-box algo in SEBI's terms, which needs Research Analyst
registration and a research report per algo kept for the exchange (report.py writes that report).

Names follow one theme, instruments that measure angles (a gnomon is the sundial's pointer), so the line reads as one range ("Quant Lab instruments"),
and the words say nothing about the method or about returns. They are working names until a trademark search
(IP India, classes 36 and 9) clears them. No index names in them: Nifty and Sensex are their owners' trademarks.
"""

PROPOSED = True       # working names until Aditya picks and a trademark search clears them

FAMILIES = {
    "Fade versions": {
        "name": "Sextant", "key": "sextant",
        "style": "Index options, one trade a day at 10:15 IST, positioned against the move of the last few sessions",
        "window": "Entry at 10:15 IST, out by the close", "holding": "Same day", "instrument": "Weekly index options, at the money",
        "risk": "Buys options only, so the most a trade can lose is the premium paid; some editions add a second lot",
    },
    "IFVG (sweep -> inversion)": {
        "name": "Quadrant", "key": "quadrant",
        "style": "Index, a reversal set-up after an early extreme of the day, timed on one-minute bars",
        "window": "Entries 09:30 to 11:25 IST, out by 15:15", "holding": "Same day", "instrument": "Index (signals)",
        "risk": "Tight stops, so trading costs weigh heavily; the index-level results are before costs",
    },
    "Options versions": {
        "name": "Quadrant Options", "key": "quadrant-options",
        "style": "The Quadrant signals traded as at-the-money weekly options, priced with real option costs",
        "window": "Entries 09:30 to 11:25 IST, out by 15:15", "holding": "Same day", "instrument": "Weekly index options",
        "risk": "Buys options only; the most a trade can lose is the premium paid",
    },
    "Sweep and reclaim": {
        "name": "Octant", "key": "octant",
        "style": "Index, a return to a key level of the session after it is briefly broken",
        "window": "Entries 09:30 to 10:55 IST, out by 15:15", "holding": "Same day", "instrument": "Index (signals)",
        "risk": "Tight stops; the index-level results are before costs",
    },
    "Bias + discount": {
        "name": "Astrolabe", "key": "astrolabe",
        "style": "Index, trades with the day's direction after a pullback",
        "window": "Entries to 14:00 IST, out by 15:15", "holding": "Same day", "instrument": "Index (signals)",
        "risk": "Tight stops; the index-level results are before costs",
    },
    "Gamma read": {
        "name": "Gnomon", "key": "gnomon",
        "style": "Index, trades a break of a key level only when the options market's positioning points the same way",
        "window": "Entries 09:20 to 13:00 IST, out by 15:15", "holding": "Same day", "instrument": "Index (signals)",
        "risk": "Tight stops; the index-level results are before costs",
    },
}

# research code -> edition label within its family; only these are listed in the Store
EDITIONS = {
    "V5 pyramid-trail": "5", "V1 pyramid-avg": "1", "V3 plain": "3",
    "ifvg-tap-1m-or": "1", "ifvg-close-1m-or": "2",
    "opt-ifvg-tap-1m-or": "1", "opt-ifvg-close-1m-or": "2",
    "or-0.00": "1", "disc-half-reclaim": "1",
    "gex-or": "1", "gex-pd": "2",
}
FLAGSHIP = "V5 pyramid-trail"


def family(sheet):
    return FAMILIES.get(sheet["group"])


def display(sheet_or_name, group=None):
    """The buyer-facing name: 'Sextant 5'. Strategies outside the catalogue keep a neutral code ('Quant Lab R-12')."""
    name, grp = (sheet_or_name, group) if isinstance(sheet_or_name, str) else (sheet_or_name["name"], sheet_or_name["group"])
    fam = FAMILIES.get(grp)
    if fam and name in EDITIONS:
        return "%s %s" % (fam["name"], EDITIONS[name])
    return "Quant Lab research strategy"


def key_of(name, group):
    """The buyer-facing id of an edition ('sextant-5'): what the Store and deploy requests use, never the code."""
    return "%s-%s" % (FAMILIES[group]["key"], EDITIONS[name])


def resolve(key_or_name, sheets):
    """The research name for a Store key ('sextant-5') or a research name; None if neither."""
    for s in sheets:
        if s["name"] == key_or_name or (s["name"] in EDITIONS and s["group"] in FAMILIES
                                        and key_of(s["name"], s["group"]) == key_or_name):
            return s["name"]
    return None


def stage(status):
    if status == "Ready":
        return "ready", "Cleared the capital bar"
    if status.startswith("Forward"):
        return "forward", "In forward test: forward bar met"
    return "testing", "In forward test"


def listing(sheets):
    """The Store's catalogue: families with their listed editions. No rules, no results (SEBI: no quoting of past or
    expected algo returns to sell an algo), only what is traded, when, and how far along the testing is."""
    out = []
    for grp, fam in FAMILIES.items():
        eds = []
        for s in sheets:
            if s["group"] == grp and s["name"] in EDITIONS:
                key, label = stage(s["status"])
                eds.append({"key": key_of(s["name"], grp), "name": display(s), "edition": EDITIONS[s["name"]],
                            "stage": key, "stage_label": label, "unit": s["unit"],
                            "outlay_per_lot": s.get("outlay_per_lot"), "flagship": s["name"] == FLAGSHIP})
        if eds:
            eds.sort(key=lambda e: (not e["flagship"], e["edition"]))
            out.append(dict(fam, editions=eds))     # the research group name stays out: it names the method
    return out
