"""Render the real board.py output into a standalone page for visual audit.

Mimics Anki's deck browser context: same body font scale, a theme toggle
that flips the nightMode class, and buttons that run the real overlay JS.
"""

import html
import datetime
import json
import re
import sys

import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "tests"))  # the fake collection/aqt
import fakes  # noqa: E402

fakes.install_fake_requests(fakes.FakeWorker())
fakes.install_fake_aqt()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from due_crew import board  # noqa: E402
from due_crew import words as _words  # noqa: E402
_words.use(os.environ.get("DC_LANG", "en"))  # 3.10.0: DC_LANG=es python3 tools/preview.py draws it in Spanish

TODAY = datetime.date(2026, 9, 1)
L = [(TODAY - datetime.timedelta(days=i)).isoformat() for i in range(7)]
TOMORROW = (TODAY + datetime.timedelta(days=1)).isoformat()
NOW = datetime.datetime.now(datetime.timezone.utc)


def ago(**kw):
    return (NOW - datetime.timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%SZ")


def day(reviews, ms, acc, streak):
    return {"reviews": reviews, "studyTimeMs": ms, "accuracy": acc,
            "streak": streak, "studied": reviews > 0}


SIG = ["g%02d" % i for i in range(20)]
SIG2 = ["j%02d" % i for i in range(20)]

ENTRIES = [
    {"user_id": "sam", "name": "Sammy", "you": True, "paused": False,
     "last_updated": ago(minutes=1), "exam_date": (TODAY + datetime.timedelta(days=10)).isoformat(),
     "days": {L[0]: day(512, 4320000, 91.6, 12), L[1]: day(430, 3900000, 90.2, 11),
              L[2]: day(388, 3300000, 88.9, 10), L[4]: day(510, 4000000, 92.0, 8),
              L[5]: day(220, 2000000, 85.5, 7), L[6]: day(240, 2100000, 86.5, 6)},
     "decks": [{"name": "Big Step 1", "sig": SIG, "total": 32104, "seen": 4012, "mature": 2100, "open": 9800, "today": 212, "day": L[0], "ret": 91.2},
               {"name": "Japanese Core 2k", "sig": SIG2, "total": 2000, "seen": 1820, "mature": 1540}]},
    {"user_id": "dre", "name": "Dre", "you": False, "paused": False,
     "last_updated": ago(minutes=12), "exam_date": "",
     "days": {lb: day(700 + i * 30, 7440000, 93.1, 41 - i) for i, lb in enumerate(L)},
     "decks": [{"name": "Big Step 1", "sig": SIG, "total": 32104, "seen": 11240, "mature": 8020, "open": 12900, "today": 640, "day": L[0], "ret": 88.4}]},
    {"user_id": "marisa", "name": "Marisa K.", "you": False, "paused": False,
     "last_updated": ago(hours=1),
     "exam_date": (TODAY + datetime.timedelta(days=3)).isoformat(),
     "days": {L[0]: day(640, 5820000, 88.4, 17), L[2]: day(500, 4600000, 87.0, 15),
              L[3]: day(410, 3600000, 89.1, 14), L[5]: day(380, 3400000, 86.2, 12)},
     "decks": []},
    {"user_id": "long", "name": "Bartholomew Fitzgerald-Montgomery the Third of Pharmacology",
     "you": False, "paused": False, "last_updated": ago(minutes=3), "exam_date": "",
     "days": {L[0]: day(12345, 359940000, 100.0, 1234)}, "decks": []},
    {"user_id": "priya", "name": "Priya", "you": False, "paused": False,
     "last_updated": ago(hours=26), "exam_date": "",
     "days": {L[1]: day(233, 2400000, 86.0, 9), L[3]: day(310, 2900000, 84.4, 7)},
     "decks": [{"name": "Core 2k (JP)", "sig": SIG2, "total": 2000, "seen": 1281, "mature": 760}]},
    {"user_id": "noah", "name": "Noah", "you": False, "paused": False,
     "last_updated": ago(minutes=3), "exam_date": "", "back": True,
     "days": {L[0]: day(118, 1320000, 88.0, 1)}, "decks": []},
    {"user_id": "theo", "name": "Theo", "you": False, "paused": True,
     "last_updated": ago(days=2), "exam_date": "", "days": {}, "decks": []},
]

# v2.2: statuses ride today's doc; an away spell flags days ahead of time.
ENTRIES[0]["days"][L[0]]["status"] = "coffee, then 400 cards"
ENTRIES[2]["days"][L[0]]["status"] = ("Step 2 in 30 days, send help and also snacks, "
                                       "this is a long one to test the ellipsis")
ENTRIES[4]["days"][L[0]] = {"away": True,
                             "awayTo": (TODAY + datetime.timedelta(days=4)).isoformat()}

DATA = {"entries": ENTRIES, "labels": L, "tomorrow": TOMORROW, "pending": ["Jules"]}

# a crew past the row cap: the table scrolls inside the card and opens
# with your row in view (Sammy lands mid-table here)
MANY = ENTRIES + [
    {"user_id": f"m{i}", "name": n, "you": False, "paused": False,
     "last_updated": ago(minutes=5 + i), "exam_date": "",
     "days": {L[0]: day(980 - i * 41, 3000000 - i * 90000, 85.0 + i * 0.4, 20 - i)},
     "decks": [{"name": "Big Step 1", "sig": SIG, "total": 32104,
                "seen": 900 * (i + 1), "mature": 400 * (i + 1), "open": 1200 * (i + 1)}]}
    for i, n in enumerate(["Riley", "Sasha", "Jun", "Tomás", "Nia", "Owen", "Zara",
                           "Kai", "Lena", "Mateo", "Inés", "Yara", "Bo", "Eli"])
]
DATA_MANY = {"entries": MANY, "labels": L, "tomorrow": TOMORROW, "pending": []}

# show-up only: two crewmates who share presence and nothing else
SHOWUP = [
    {"user_id": "kai", "name": "Kai", "you": False, "paused": False, "last_updated": ago(minutes=9),
     "exam_date": "", "days": {lb: {"studied": i not in (2, 5)} for i, lb in enumerate(L)}, "decks": []},
    {"user_id": "nia", "name": "Nia", "you": False, "paused": False, "last_updated": ago(hours=3),
     "exam_date": "", "days": {lb: {"studied": i not in (1, 3, 4)} for i, lb in enumerate(L)}, "decks": []},
]
DATA_SHOWUP = {"entries": ENTRIES + SHOWUP, "labels": L, "tomorrow": TOMORROW, "pending": []}
WRAP = {"reviews": 21430, "time_ms": 148320000, "best_name": "Marisa K.", "full_days": 5}
DELTAS = {("sam", "Big Step 1"): 124}

now_ts = datetime.datetime.now().timestamp()
sections = []
EVE = {"people": [("marisa", "Marisa K.")]}
for period, wrap in (("today", WRAP), ("week", None), ("decks", None)):
    cfg = {"period": period}
    html_out = board.render(DATA, cfg, now_ts - 180, wrap=wrap, deltas=DELTAS,
                            exam_eve=EVE if period == "today" else None,
                            rules_stale=(period == "today"),
                            sticking={"Big Step 1": 10} if period == "decks" else None)  # 3.8.0: to Insights
    sections.append(f'<h3>{period}</h3>{html_out}')
SROWS = [
    {"user_id": "u1", "name": "StepQueen", "day": L[0], "reviews": 1412,
     "time_ms": 10920000, "streak": 88},
    {"user_id": "dre", "name": "Dre", "day": L[0], "reviews": 812,
     "time_ms": 7440000, "retention": 92.1, "streak": 41, "crew": True},
    {"user_id": "sam", "name": "Sammy", "day": L[0], "reviews": 512,
     "time_ms": 4320000, "retention": 91.6, "streak": 12, "you": True},
    {"user_id": "u2", "name": "Maya R.", "day": L[0], "reviews": 488,
     "time_ms": 3900000, "retention": 89.0, "streak": 31, "pending": True},
    {"user_id": "u3", "name": "Jordan", "day": L[0], "reviews": 302,
     "time_ms": 2400000, "retention": 94.2, "streak": 9, "knocked_me": True},
    {"user_id": "u4", "name": "Marcus", "day": L[1], "reviews": 220,
     "time_ms": 1860000, "retention": 87.4, "streak": 0},
]
SQUAD_VIEW = {"state": "ok", "squads": [{"id": "abc", "name": "orca"}, {"id": "def", "name": "MS2"}],
              "current": "abc", "name": "orca", "open": True, "founder_me": True,
              "rows": SROWS, "day": L[0], "yesterday": L[1], "people": 5, "studying": 4,
              "reviews": 2114}
KNOCKS = [{"uid": "u3", "name": "Jordan", "squad": "orca"}]
sections.append("<h3>today, two crewmates on show-up only (as everyone else sees them)</h3>"
                + board.render(DATA_SHOWUP, {"period": "today"}, now_ts - 60))
sections.append("<h3>week, same crew</h3>" + board.render(DATA_SHOWUP, {"period": "week"}, now_ts - 60))
sections.append("<h3>3.9.9: Due Crew can't be reached: the line on top, and a cheer waiting to send</h3>"
                + board.render(dict(DATA_SHOWUP, held={ENTRIES[1]["user_id"]}), {"period": "today"}, now_ts - 3 * 3600,
                               offline=True, sync_error=True))
sections.append("<h3>show-up mode: the one crew view (what a show-up person sees)</h3>"
                + board.render(DATA_SHOWUP, {"period": "today", "show_up": True}, now_ts - 60,
                               wrap={"reviews": 21430, "time_ms": 148320000, "full_days": 5}))
SROWS_SHOWUP = SROWS + [
    {"user_id": "s_kai", "name": "Kai", "day": L[0], "week": 5},
    {"user_id": "s_nia", "name": "Nia", "day": L[1], "week": 3}]
sections.append("<h3>squad with two show-up-only members</h3>" + board.render(
    DATA, {"period": "squads"}, now_ts - 60,
    squad_view=dict(SQUAD_VIEW, rows=SROWS_SHOWUP, people=8, studying=6)))
sections.append("<h3>squad in show-up mode</h3>" + board.render(
    DATA, {"period": "squads", "show_up": True}, now_ts - 60,
    squad_view=dict(SQUAD_VIEW, rows=SROWS_SHOWUP, people=8, studying=6)))
for period in ("today", "decks"):
    sections.append(f"<h3>{period}, 21 in the crew (the row cap)</h3>"
                    + board.render(DATA_MANY, {"period": period}, now_ts - 60))
SROWS_MANY = SROWS + [
    {"user_id": f"s{i}", "name": n, "day": L[0], "reviews": 700 - i * 15,
     "time_ms": 5000000 - i * 100000, "retention": 90.0 - i * 0.3, "streak": 30 - i}
    for i, n in enumerate(["Riley", "Sasha", "Jun", "Tomás", "Nia", "Owen", "Zara",
                           "Kai", "Lena", "Mateo", "Inés", "Yara"])]
sections.append("<h3>squad of 18 (the row cap)</h3>" + board.render(
    DATA, {"period": "squads"}, now_ts - 60,
    squad_view=dict(SQUAD_VIEW, rows=SROWS_MANY, people=18, studying=17)))
# 3.1-3.3: a plan I follow, on my schedule, on the Decks tab
# Due: Today, Upcoming and Later, the You bubble's lists (3.8.0)
from due_crew import due as _D
_T = L[0]
_d = lambda n: (TODAY + datetime.timedelta(days=n)).isoformat()
_DATES = [
    {"pid": "p1", "uid": "u0", "plan": "Big Step 1 · F3", "name": "F2-4 SLGs 6–8", "opens": _d(-2), "seen": 40, "total": 96},
    {"pid": "p1", "uid": "u1", "plan": "Big Step 1 · F3", "name": "F3-1 SLGs 1-3 · Absorption, distribution, elimination",
     "opens": _T, "seen": 31, "later": 6, "total": 109, "parts": [["Video Series", 6, 85, 4], ["Path Book", 24, 24, 2]],
     "todo": [{"k": "watch", "t": "lecture 14, renal clearance", "url": "https://example.com/l14"}],
     "what": "Video Series: Pharmacokinetics · Path Book: Drug elimination", "crew": [3, 8], "prep": "KSA F3-2",
     "topics": [["Video Series", [["Pharmacokinetics", 0]]], ["Path Book", [["Drug elimination", 1]]]],  # 3.8.0: links
     "rm": [[1, "Pages 40-44 only; the rest is next week"]]},  # 3.8.1: an author's note on a tag, under its topic
    {"pid": "p1", "uid": "u2", "plan": "Big Step 1 · F3", "name": "F3-2 SLG 5 · Clinical trial phases", "opens": _T, "seen": 24, "total": 24},
    {"pid": "p1", "uid": "u3", "plan": "Big Step 1 · F3", "name": "F3-2 SLGs 6a–6b · Drug interactions", "opens": _d(1), "seen": 0, "total": 129},
    {"pid": "p1", "uid": "u4", "plan": "Big Step 1 · F3", "name": "F3-2 SLG 7 · Autonomic drugs", "opens": _d(2), "seen": 0, "total": 96,
     "todo": [{"k": "watch", "t": "lecture 15"}]},
    {"pid": "p1", "uid": "u5", "plan": "Big Step 1 · F3", "name": "F4-1 SLGs 1–2 · Cardio phys", "opens": _d(9), "seen": 0, "total": 110},
]
_ITEMS = [
    {"id": "i0001", "t": "Email the course director about the retake", "d": _d(-2), "done": "", "at": _d(-3)},
    {"id": "i0002", "t": "Book the practice exam room", "d": _T, "done": "", "at": _T},
    {"id": "i0003", "t": "Practice exam 3", "d": _d(1), "done": "", "at": _T},
    {"id": "i0004", "t": "Return library books", "d": "", "done": "", "at": _T},
    {"id": "i0005", "t": "Ask Dre about the renal deck", "d": "", "done": "", "at": _T},
    # 3.8.0: a repeat, on today's weekday (TODAY is a Tuesday)
    {"id": "i0006", "t": "Practice block", "d": _T, "done": "", "at": _T, "r": "13"},
]
_DV = _D.view(_T, _DATES, _ITEMS, {}, events=[{"day": _d(4), "name": "KSA F3-2", "plan": "Big Step 1"}],
              review_days=[{"day": _d(3), "plan": "Big Step 1"}],
              # 3.9.3: the day's reviews through for today, some back later; new cards outside the plan's dates
              reviews={"due": 214, "done": 120, "whole": 214, "through": 96, "later": 8, "left": 110, "back": 5,
                       "at": "15:40", "other": {"whole": 6, "through": 2, "later": 4, "decks": [["Pharm", 2, 6, 4]]}},
              suggestions=[{"key": "leeches", "text": "4 new leeches this week", "go": "See them"}],
              # 3.8.0: a plan's lines every week
              every=[{"pid": "p1", "plan": "Big Step 1", "first": _d(-30), "last": _d(40),
                      "lines": [{"k": "do", "t": "Practice questions (40)", "r": "0123456"},
                                {"k": "watch", "t": "Weekly review session", "r": str((_D.d(_T).weekday() + 3) % 7),
                                 "url": "https://example.com/r"}]}])
from due_crew import plans as PL  # noqa: E402
_PT = "2026-10-07"
_PDOC = {"pace": {"days": [1, 1, 1, 1, 1, 0, 0]},
         "units": [{"id": "a", "name": "Path Book 1 · Cell injury", "opens": "2026-10-05", "n": 283},
                   {"id": "b", "name": "V&B Biochem · Enzymes", "opens": "2026-10-06", "n": 96},
                   {"id": "c", "name": "Path Book 2 · Inflammation", "opens": "2026-10-07", "n": 42,
                    "tags": ["#Deck::#Path_Book::02_Inflammation::Acute", "#Deck::#Path_Book::02_Inflammation::Chronic",
                             "#Deck::#Video_Series::Immunology::Complement"], "search": ["tag:extra::mediators"]},
                   {"id": "d", "name": "V&B Metabolism 1", "opens": "2026-10-08", "n": 38, "for": "q"},
                   {"id": "e", "name": "Path Book 3 · Neoplasia", "opens": "2026-10-09", "n": 55, "for": "q"}],
         "events": [{"id": "q", "day": "2026-10-09", "name": "Cardio quiz"}]}
PLAN_CARD = {"id": "p1", "title": "MS2 Block 1 · Dre's plan", "sub": "week 3 of 9 · 6 following",
             "rows": [{"name": "Path Book 1 · Cell injury", "state": "open", "crew": [5, 6]}],
             "week": PL.week_view(_PDOC, {"a": [283, 283, 283], "b": [96, 80, 96], "c": [42, 18, 42]}, _PT, PL.week_start(_PT)),
             "week_offset": 0, "session": {"kind": "study", "target": 42, "done": 18, "due": 311, "minutes": 48, "behind": 0},
             "lines": [], "change": None, "no_deck": False, "paused": False,
             "waiting": 16, "aside": [0, 0, 0], "aside_ok": [0, 0],
             "status": {"togo": 24, "behind": 0, "since": ""},  # round five: the card's line about its day
             "ins": {"n": 53, "did": 10, "name": "KSA F3-3", "day": "2026-10-13"}}  # 3.8.0: the next exam's cards, from Insights
PLANS = {"cards": [PLAN_CARD], "offers": []}
_YOU = lambda tab, **kw: dict({"tab": tab, "plans": PLANS}, **kw)  # noqa: E731
sections.append("<h3>3.8.0: You › Plans, a plan I follow (round five: its day's line, then seven small "
                "days, each its bar and what's left)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans")))
_PX = {"cards": [dict(PLAN_CARD, exam_ask={"pid": "p1", "name": "MS2 Block 1", "day": "2026-10-23", "ename": "Block 1 exam", "was": ""})],
       "offers": []}
sections.append("<h3>3.9.9: a plan's exam, asked once on its card</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=_PX, due=_DV, you=_YOU("plans", plans=_PX))
    .replace("dc-pd-p1-", "dc-pdx-p1-").replace('id="du-', 'id="dux-'))
# pick A: a day's click opens its assignments under the week, whole (today's here; the quiz day's next)
for _i, _what in ((2, "today, its date's topics and what's left"), (4, "the quiz day, the date for it and the quiz by name")):
    _PF = {"cards": [dict(PLAN_CARD, focus=PLAN_CARD["week"][_i]["day"])], "offers": []}
    sections.append(f"<h3>round five, pick A: a day opened ({_what})</h3>" + board.render(
        DATA, {"period": "today"}, now_ts - 60, plans=_PF, due=_DV, you=_YOU("plans", plans=_PF))
        .replace("dc-pd-p1-", f"dc-pd{_i}-p1-").replace('id="du-', f'id="du{_i}-'))  # its own ids on this page
# round five: a plan's date opens its details on Today and Upcoming, a click on its name (open here)
_DVD = dict(_DV, rows=[dict(r, moved=True, why={"lee": 2, "miss": 0}) if r.get("uid") == "u1" else r for r in _DV["rows"]])
sections.append("<h3>round five: Today, a plan's date opened (a click on its name)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DVD, you=_YOU("today"))
    .replace('id="dc-dd-p1-u1" hidden>', 'id="dc-dd-p1-u1">').replace('id="du-', 'id="dud-'))
sections.append("<h3>round five: Upcoming, a date ahead opened</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=dict(_DV, tab="upcoming"), you=_YOU("upcoming"))
    .replace('id="dc-dd-p1-u3" hidden>', 'id="dc-dd-p1-u3">').replace('id="du-', 'id="duu-'))
# 3.9.5 (Five mocks, reviewed): reviews done, today's misses by part
_DONE = _D.view(_T, [_DATES[2]], [_ITEMS[1]], {}, reviews={"due": 0, "done": 214, "whole": 214, "through": 214, "later": 0,
                                                       "left": 0, "back": 0, "at": ""})
_DONE.update(misses={"n": 23, "reviews": 214, "elsewhere": 4,
                     "topics": [("Renal \u00b7 Physiology", list(range(9))), ("Pharm", list(range(6))), ("Cardio", list(range(4)))]})
sections.append("<h3>3.9.5: Today, reviews done: today's misses by part</h3>"
                + board.render(DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DONE, you=_YOU("today"))
                .replace('id="du-', 'id="dun-'))
sections.append("<h3>3.9.5: Today, a plan topic's two ways (a click on its name: Study, Browse)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("today"))
    .replace('class="du-tpgo" id="dc-tp-p1u1-0" hidden>', 'class="du-tpgo" id="dc-tp-p1u1-0">')
    .replace('class="tp dc-tpn" href="#" onclick="var x=document.getElementById(\'dc-tp-p1u1-0\')',
             'class="tp dc-tpn on" href="#" onclick="var x=document.getElementById(\'dc-tp-p1u1-0\')').replace('id="du-', 'id="dut-'))
# 3.8.0: the plan's squad: a line on the plan card, and a pill on the Squads tab
_SQ = {"cards": [dict(PLAN_CARD, tabs={"unread": 2, "summary": {
    "shown": 5, "of": 12, "faces": ["\U0001F419", "\U0001F98A", "\U0001F331"], "who": ["dre", "marisa", "sam"],  # 3.8.22: their Pips
    "last": {"name": "Maya"}}})], "offers": []}
sections.append("<h3>3.8.0: a plan I follow, in its squad (the line goes there); Due off</h3>" + board.render(
    DATA, {"period": "week", "due_show": False}, now_ts - 60, plans=_SQ, you=_YOU("plans", plans=_SQ)))
# two plans followed: one at a time, their names a switch in the head (round five, the maintainer's pick 3)
_MD = {"pace": {"days": [1, 1, 1, 1, 1, 0, 0]}, "events": [],
       "units": [{"id": "m1", "name": "Micro · Gram positives", "opens": "2026-10-05", "n": 120},
                 {"id": "m2", "name": "Micro · Gram negatives", "opens": "2026-10-07", "n": 140},
                 {"id": "m3", "name": "Micro · Viruses 1", "opens": "2026-10-09", "n": 90}]}
_TWO = {"cards": [_SQ["cards"][0], dict(PLAN_CARD, id="p2", title="Micro · Priya's plan", sub="week 1 of 6 · 3 following",
                                         week=PL.week_view(_MD, {"m1": [120, 120, 120], "m2": [140, 30, 140]}, _PT, PL.week_start(_PT)),
                                         status={"togo": 110, "behind": 0, "since": ""}, ins=None, waiting=0, rows=[])], "offers": []}
sections.append("<h3>round five, pick 3: two plans followed, one at a time (their names a switch, one Your plans&hellip;, "
                "an amber dot on the one behind)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=_TWO, due=_DV, you=_YOU("plans", plans=_TWO))
    .replace("dc-pd-p", "dc-pd2-p").replace('id="du-', 'id="du2-'))
# 3.8.0: at my own pace: the next set, what follows, the last step's Undo (no Behind)
# 3.11.5: its top line (its dates or my pace, by date or by set, the next by itself), Unsuspend and Filtered deck
_OWN = {"mode": "ready", "by": "date", "counts": [4, 2, 27],
        "open": [{"uid": "u0", "name": "SLG 11 · Cardiac cycle", "left": 31}, {"uid": "u1", "name": "SLG 12 · Cardiac receptors", "left": 84}],
        "sets": [{"uid": "u2", "name": "SLG 13 · Heart failure", "n": 180}, {"uid": "u3", "name": "SLG 14 · Arrhythmias", "n": 96},
                 {"uid": "u4", "name": "SLG 15 · Valves", "n": 122}, {"uid": "u5", "name": "SLG 16", "n": 140}]
        + [{"uid": f"v{i}", "name": f"SLG {17 + i}", "n": 60 + i * 7} for i in range(23)],
        "next": {"uid": "u2", "name": "SLG 13 · Heart failure", "n": 180},
        "then": ["SLG 14 · Arrhythmias · 96", "SLG 15 · Valves · 122", "SLG 16 · 140"], "more": 29,
        "at": "The plan's sets are at SLG 14 today.", "pace": "You opened 5 sets in the last two weeks.",
        "finish": "At that pace you open the last date on Tue 8 Dec, 3 days after Block exam.",
        "last": "Started SLG 12 · Cardiac receptors · 214 cards unsuspended.", "back": None}
sections.append("<h3>3.8.0: a plan at my own pace (When I'm ready), just after Open</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [dict(
        PLAN_CARD, sub="at your pace · 6 following", tabs={"summary": None}, ins=None, lines=[], waiting=0, own=_OWN)], "offers": []})))
sections.append("<h3>3.11.5: at my own pace, by set, the next by itself</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [dict(
        PLAN_CARD, sub="at your pace · 6 following", tabs={"summary": None}, ins=None, lines=[], waiting=0,
        own=dict(_OWN, by="set", mode="next", last=None))], "offers": []})))
sections.append("<h3>3.8.0: at my own pace, later (Undo start of), every set started</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [dict(
        PLAN_CARD, sub="at your pace · 6 following", tabs={"summary": None}, ins=None, lines=[], waiting=0,
        own=dict(_OWN, last=None, back={"name": "SLG 13 · Heart failure", "n": 180})),
        dict(PLAN_CARD, id="p2", title="Micro · Dre's plan", sub="at your pace · 2 following", tabs={"summary": None}, ins=None, lines=[],
             own=dict(_OWN, next=None, then=[], more=0, last=None, back=None, finish=None, pace=None,
                      at="The plan's dates ended Fri 4 Dec."))], "offers": []})))
sections.append("<h3>3.8.0: a plan I follow, not in its squad, behind</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [dict(
        PLAN_CARD, tabs={"summary": None}, ins=None, status={"togo": 24, "behind": 54, "since": "Monday"},
        lines=[("behind", [("Path Book 1 · Cell injury", True), (" was due Mon. 54 cards not seen yet.", False)])])], "offers": []})))
# plans, end to end (frames 1, 16, 18): the whole plan as a path above the week, "set 3 of 19";
# Behind as one line with Behind… (its sheet: the "behind" button up top); the empty tab
_ET = "2026-11-05"  # Thu 5 Nov, as frame 16
_EDAYS = ["2026-11-02", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09", "2026-11-10", "2026-11-12", "2026-11-16",
          "2026-11-18", "2026-11-20", "2026-11-23", "2026-11-25", "2026-11-27", "2026-11-30", "2026-12-02", "2026-12-04",
          "2026-12-07", "2026-12-09", "2026-12-11"]
_ENAMES = ["Cell injury", "Inflammation", "Neoplasia", "Hemodynamics", "Immunology", "Genetics", "Environment", "Infectious",
           "Blood vessels", "Heart", "Hematopoietic", "Lung", "Head and neck", "GI tract", "Liver", "Pancreas", "Kidney",
           "Endocrine", "Skin"]
_EDOC = {"pace": {"days": [1, 1, 1, 1, 1, 0, 0]},
         "units": [dict({"id": f"e{i}", "name": f"{i + 1} · {n}", "opens": d, "n": 40 + (i * 13) % 50},
                        **({"tags": ["#Path_Book::03_Neoplasia::Nomenclature", "#Path_Book::03_Neoplasia::Tumor_progression",
                                     "#Path_Book::03_Neoplasia::Carcinogenesis"], "todo": [{"k": "read", "t": "Chapter 3"}]}
                           if i == 2 else {}))
                   for i, (d, n) in enumerate(zip(_EDAYS, _ENAMES))],
         "events": [{"id": "ex", "day": "2026-12-18", "name": "Exam"}]}
_EAPPLIED = {"e0": "s", "e1": "s", "e2": "s"}


def _end_card(prog, **kw):
    path = PL.path(_EDOC, prog, _ET, applied=_EAPPLIED)
    late = PL.behind_of(path, _ET)
    left = lambda uid: max(0, prog.get(uid, [0, 0, 0])[2] - prog.get(uid, [0, 0, 0])[1])  # noqa: E731
    return dict(PLAN_CARD, id="pe", title="Path Book, high yield · Dre's plan", name="Path Book, high yield",
                sub=f"set {path['at']} of {path['of']} · 6 following", tabs={"summary": None}, ins=None, waiting=0,
                week=PL.week_view(_EDOC, prog, _ET, PL.week_start(_ET)), path=path, behind=late,
                status={"togo": left("e2"), "behind": late["left"] if late else 0, "since": ""}, **kw)


_ON = _end_card({"e0": [40, 40, 40], "e1": [53, 53, 53], "e2": [84, 30, 84]})
_BEHIND = _end_card({"e0": [40, 40, 40], "e1": [53, 22, 53], "e2": [84, 0, 84]})
sections.append("<h3>plans, end to end: You › Plans, a plan on track (the path above the week, set 3 of 19)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [_ON], "offers": []}))
    .replace("dc-pd-pe-", "dc-pd-pe1-").replace('id="du-', 'id="due1-'))
sections.append("<h3>plans, end to end: a plan behind (Behind &middot; its set, with Behind&hellip;; the button 'behind' "
                "up top opens its sheet)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [_BEHIND], "offers": []}))
    .replace("dc-pd-pe-", "dc-pd-pe2-").replace('id="du-', 'id="due2-'))
# 3.9.10, catching up: the line in Behind's place, the week under it
_LPROG = {"e0": [40, 40, 40], "e1": [53, 22, 53], "e2": [84, 0, 84], "e3": [0, 0, 66], "e4": [0, 0, 31]}
_LPATH = PL.path(_EDOC, _LPROG, "2026-11-09", applied=_EAPPLIED)
_LINE = PL.line_view(_LPATH, PL.line_waits(_EDOC, _EAPPLIED, "2026-11-09"), "2026-11-09")
for _r in _LINE["rows"]:
    _dd = datetime.date.fromisoformat(_r["day"])
    _r["when"] = f"{_dd:%a} {_dd.day}"
_LCARD = dict(PLAN_CARD, id="pl", title="Path Book, high yield · Dre's plan", name="Path Book, high yield",
              sub=f"set {_LPATH['at']} of {_LPATH['of']} · 6 following", tabs={"summary": None}, ins=None, waiting=0,
              week=PL.week_view(_EDOC, _LPROG, "2026-11-09", PL.week_start("2026-11-09")), path=_LPATH, behind=None, line=_LINE,
              status={"togo": 0, "behind": 0, "since": ""})
sections.append("<h3>3.9.10: catching up (three days owed: Study or Ignore on each, today's set waiting, the week under it)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [_LCARD], "offers": []}))
    .replace("dc-pd-pe-", "dc-pd-pl-").replace('id="du-', 'id="due-line-'))
# 3.9.6, the plan joys: each moment as the board draws it,
# mid-moment (motion.js plays it from --ago; still with Reduce motion) and the rest of its day
from due_crew import sev as _SV  # noqa: E402


def _joy_prog(k, **x):
    full = {f"e{i}": [n, n, n] for i, n in ((i, u["n"]) for i, u in enumerate(_EDOC["units"])) if i < k}
    full.update(x)
    return full


def _joy_card(today, before, after, ago=0.4, then=None):
    """A card at `today`, its joys from the step `before` (on `then`) -> `after` (progress), on screen `ago` s."""
    st = None
    for day, prog, shown, now in ((then or today, before, False, 1000.0), (today, after, True, 1001.0), (today, after, True, 1001.0 + ago)):
        applied = {u["id"]: "s" for u in _EDOC["units"] if u["opens"] <= day}
        path = PL.path(_EDOC, prog, day, applied=applied)
        late = PL.behind_of(path, day)
        st, view = PL.joy_step(st, path, late, day, now, shown=shown, name="Path Book, high yield")
    if view.get("pop") and view["pop"].get("ago") is not None:
        view["pop"]["pip"] = re.sub(r'<rect class="cf"[^>]*/>', "", _SV.move("hop", "hop", label="Pip: a set done"))
    if view.get("day1") and view["day1"].get("ago") is not None:
        view["day1"]["pip"] = _SV.move("ready", "ready", label="Pip: day one")
    togo = sum(max(0, x["total"] - x["seen"]) for x in path["lessons"] if x["opens"] == today)
    n = len(PL.joy_sets(path))
    return dict(PLAN_CARD, id="pj", title="Path Book, high yield · Dre's plan", name="Path Book, high yield",
                sub=(f"all {n} sets done" if PL.joy_finished(path) else f"set {path['at']} of {path['of']}") + " · 6 following",
                tabs={"summary": None}, ins=None, waiting=0, week=PL.week_view(_EDOC, after, today, PL.week_start(today)),
                path=path, behind=late, status={"togo": togo, "behind": late["left"] if late else 0, "since": ""}, joy=view)


_JOY = [("a set done: its segment fills, the squares burst, Pip hops on (0.4 s in)",
         _joy_card("2026-11-05", _joy_prog(2, e2=[84, 30, 84]), _joy_prog(3))),
        ("halfway: a line under the path, Share and &times;", _joy_card("2026-11-20", _joy_prog(9), _joy_prog(10))),
        ("three-quarters", _joy_card("2026-12-02", _joy_prog(14), _joy_prog(15))),
        ("the last set, the morning it opens", _joy_card("2026-12-11", _joy_prog(17), _joy_prog(18, e18=[40, 0, 40]), then="2026-12-09")),
        ("finished: the line the card keeps after the show", _joy_card("2026-12-11", _joy_prog(18, e18=[40, 0, 40]), _joy_prog(19))),
        ("caught up: Behind cleared, for the rest of the day", _joy_card("2026-11-05", _joy_prog(1, e1=[53, 22, 53], e2=[84, 0, 84]),
                                                                        _joy_prog(2, e2=[84, 0, 84]))),
        ("day one: the line all day, Pip's let's-go once", _joy_card("2026-11-02", {}, {"e0": [40, 0, 40]}))]
for _i, (_what, _c) in enumerate(_JOY):
    sections.append(f"<h3>3.9.6, the plan joys: {_what}</h3>" + board.render(
        DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [_c], "offers": []}))
        .replace("dc-pd-pj-", f"dc-pd-pj{_i}-").replace('id="du-', f'id="duej{_i}-'))
_JOY_FIN = board.finish_js({"pid": "pj", "name": "Path Book, high yield", "sets": 19, "cards": 1716, "weeks": 6,
                            "a": ["#2e7d32", "#7cc47f"],
                            "pip": {"hop": re.sub(r'<rect class="cf"[^>]*/>', "", _SV.move("hop", "hop", rest=True)),
                                    "jump": re.sub(r'<rect class="cf"[^>]*/>', "", _SV.move("hop", "jump")),
                                    "still": _SV.svg("hop", rest=True, look=["gradcap"]),
                                    "cap": __import__("due_crew.closet_art", fromlist=["ART"]).ART["gradcap"][0]}})
_BS = PL.behind_sheet(_BEHIND["name"], _BEHIND["behind"], _BEHIND["path"], 31)
SHEET_BEHIND = {"id": "p5", "title": _BS["title"], "text": _BS["text"], "yes": _BS["ways"][0]["yes"], "no": "Not now",
                "field": {"kind": "pick", "at": 0, "items": [w["label"] for w in _BS["ways"]],
                          "notes": [w["note"] for w in _BS["ways"]], "go": [w["yes"] for w in _BS["ways"]]}}
sections.append("<h3>plans, end to end: the empty tab, an exam ahead and no plan ending by it</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV,
    you=_YOU("plans", plans={"cards": [], "offers": [], "exam": {"day": "2026-12-18", "days": 47}, "writes": True}))
    .replace('id="dc-plancode"', 'id="dc-plancode1"').replace('id="du-', 'id="due3-'))
sections.append("<h3>plans, end to end: the empty tab, no exam</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [], "offers": []}))
    .replace('id="du-', 'id="due4-'))
# 3.8.1, plans round three: an invite to co-write and a hand-over above the plans; today's date
# with an author's note under the topic it names, and its picked cards named by their resource here
_R3DOC = dict(_PDOC, remarks=[{"id": "r1", "tag": "#Deck::#Path_Book::02_Inflammation", "text": "Figures 2-4 are on the quiz <b>"}],
              units=[dict(u, notes=[f"g{i}" for i in range(91)], _pl=[["#Deck::#Video_Series::Microbiology::Herpes_Viruses", 88], ["", 3]])
                     if u["id"] == "c" else u for u in _PDOC["units"]])
_R3 = {"cards": [dict(PLAN_CARD, tabs={"summary": None}, ins=None,
                      week=PL.week_view(_R3DOC, {"a": [283, 283, 283], "b": [96, 80, 96], "c": [42, 18, 42]}, _PT, PL.week_start(_PT)))],
       "offers": [], "invites": [{"id": "p9", "name": "MS2 Block 2", "kind": "coauthor", "by": {"name": "Kim", "emoji": ""}},
                                 {"id": "p8", "name": "Renal <b> block", "kind": "owner", "by": {"name": "Dre", "emoji": ""}}]}
sections.append("<h3>3.8.1: invites above the plans; a tag's note under its topic; picks named by their resource</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=_R3, due=_DV, you=_YOU("plans", plans=_R3)))
# 3.8.1, plans round three: a follower's day. The morning's line by date; Study on a plan's date (the week,
# and Due); why a date left cards shut; a date after its event; the plan's day line apart from my own load;
# Then's dates as links, and what Open did; Welcome back's Not today
_PDOC3 = dict(_PDOC, units=_PDOC["units"] + [
    {"id": "f", "name": "Path Book 2 · Review", "opens": "2026-10-10", "n": 30, "for": "q"}])  # after the quiz
_W3 = PL.week_view(_PDOC3, {"a": [283, 283, 283], "b": [96, 80, 96], "c": [42, 18, 42]}, _PT, PL.week_start(_PT))
for _d in _W3:  # what plan_flow._week_more adds from this computer
    if _d["day"] >= _PT:
        _d["mine"] = {"2026-10-07": 311, "2026-10-08": 240, "2026-10-09": 198, "2026-10-10": 260}.get(_d["day"], 0)
    for _r in _d["units"]:
        if _r["state"] in ("open", "done"):
            _r["study"] = True
        if _r["uid"] == "a":
            _r["why"] = {"lee": 2, "miss": 3}
_C3 = dict(PLAN_CARD, week=_W3, tabs={"summary": None}, ins=None, waiting=0)
_DV3 = dict(_DV, rows=[dict(r, study=True) if r.get("kind") == "plan" and r["uid"] in ("u1", "u2") else r for r in _DV["rows"]],
            opened={"n": 120, "dates": [["p1", "u1", "Renal physiology", 80], ["p1", "u2", "Antiarrhythmics", 40]]})
_DV3["rows"] = [dict(r, after=True, prep="KSA F3-1") if r.get("uid") == "u2" else r for r in _DV3["rows"]]
# 3.8.1 (plans, rethought): Study for a quiz, from three days out, on what the plan says about now
sections.append("<h3>3.8.1: Study for a quiz, three days out</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [
        dict(_C3, prep={"name": "Cardio <quiz>", "day": "2026-10-09", "when": "Fri", "left": 2, "today": False},
             quiz={"id": "q", "name": "Cardio <quiz>", "day": "2026-10-09", "when": "Fri", "today": False, "units": ["a", "b"], "open": 412})],
        "offers": []})).replace('id="du-', 'id="duq-'))
# 3.9.9: Magic search's field, under Anki's deck list and over its "Studied…" line (a stand-in for both)
_ANKI_DECKS = ('<table style="width:440px;max-width:92%;margin:0 auto;border-collapse:collapse"><tr><th style="text-align:left">Deck</th><th>New</th>'
               '<th>Learn</th><th>Due</th></tr><tr><td style="text-align:left">Big Step 1</td><td>42</td><td>5</td><td>110</td></tr></table>')
sections.append("<h3>3.9.9: Magic search's field under the deck list (Anki's list and line are stand-ins)</h3>" + _ANKI_DECKS
                + "<br>" + board.magic_field({}) + '<div style="margin:10px 0;font-size:13px">Studied 96 cards in 12 minutes today (7.5s/card)</div>'
                + board.render(DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("today")).replace('id="du-', 'id="dumg-'))
# 3.9.9: the week across plans, under the plan's card: a heavy day and its one move; then after the move
from due_crew import plans as _PL
_LS = [{"pid": "a", "plan": "Block 2 · Heme", "uid": "h%d" % i, "name": n, "day": "2026-10-%02d" % (5 + i), "ask": k, "moved": 0, "cap": ""}
       for i, (n, k) in enumerate([("Anemias I", 46), ("Coagulation", 112), ("Platelets", 34), ("Leukemias", 54), ("Lymphomas", 40)])]
_LS += [{"pid": "b", "plan": "Pharm weekly", "uid": "p6", "name": "Pharm 6", "day": "2026-10-06", "ask": 60, "moved": 0, "cap": ""}]
_LR = {"2026-10-05": 380, "2026-10-06": 610, "2026-10-07": 360, "2026-10-08": 400, "2026-10-09": 330, "2026-10-10": 280, "2026-10-11": 250}
_LP = {"new_s": 40, "rev_s": 7, "day_min": 85, "known": True}
_LW = _PL.load_week(_LS, _LR, "2026-10-05", _LP)
_LW2 = _PL.load_week([dict(x, day="2026-10-11", moved=5) if x["uid"] == "p6" else x for x in _LS], _LR, "2026-10-05", _LP, back=("b", "p6"))
sections.append("<h3>3.9.9: the week across plans: a heavy day and its move</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [_C3], "offers": [], "load": _LW})
    ).replace('id="du-', 'id="dulw-'))
sections.append("<h3>3.9.9: the week across plans: after the move</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [_C3], "offers": [], "load": _LW2})
    ).replace('id="du-', 'id="dulw2-'))
sections.append("<h3>3.8.1: Today: the morning's line by date, Study on a plan's date, a date after its quiz</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV3, you=_YOU("today")).replace('id="du-', 'id="du3-'))
sections.append("<h3>3.8.1: the morning's line, four or more dates</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=dict(_DV3, opened={"n": 344, "dates": [
        ["p1", f"u{i}", n, k] for i, (n, k) in enumerate((("Renal physiology", 80), ("Antiarrhythmics", 40),
                                                          ("Heart failure", 96), ("Valves", 128)))]}),
    you=_YOU("today")).replace('id="du-', 'id="du4-'))
# Today's lesson, B (the plans redesign): each open lesson a deck of its own; the card's line and the morning's say so
_LB = {"cards": [dict(PLAN_CARD, tabs={"summary": None}, ins=None, status={"togo": 84, "behind": 31, "since": "Wednesday"},
                      lesson_deck={"today": "b", "held": 0})], "offers": []}
sections.append("<h3>Today's set, B: the card's line (in your decks, Study)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=_LB, due=_DV, you=_YOU("plans", plans=_LB)).replace('id="du-', 'id="dub-'))
sections.append("<h3>Today's set, B: the morning's line</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=dict(_DV3, opened={"n": 78, "decks": True, "dates": [
        ["p1", "u1", "Cell injury", 78]]}), you=_YOU("today")).replace('id="du-', 'id="dub2-'))
sections.append("<h3>3.8.1: You › Plans: a past date left cards shut (its details open); Study on each open date</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [
        dict(_C3, focus="2026-10-05")], "offers": []})))
sections.append("<h3>3.8.1: today's details: what the plan opens, then my own load; a date after its quiz</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [
        dict(_C3, focus="2026-10-07"), dict(_C3, id="p2", focus="2026-10-10", title="MS2 Block 1 · after the quiz")],
        "offers": []})))
sections.append("<h3>3.8.1: Welcome back's Not today: the dates wait; at my own pace, Then's dates are links</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("plans", plans={"cards": [
        dict(_C3, put_off=["F3-1 SLGs 1-3", "F3-2 SLG 5", "F3-2 SLG 7", "F3-3 SLG 1"], put_off_ask=True),
        dict(PLAN_CARD, id="p3", sub="at your pace · 6 following", tabs={"summary": None}, ins=None, lines=[], waiting=0,
             own=dict(_OWN, then_items=[{"uid": "u3", "name": "SLG 14 · Arrhythmias", "n": 96},
                                         {"uid": "u4", "name": "SLG 15 · Valves", "n": 122},
                                         {"uid": "u5", "name": "SLG 16", "n": 140}],
                      last="Opened SLG 15 · Valves (ahead of SLG 13 · Heart failure) · 122 cards, first in line."))],
        "offers": []})))
_EV = {"squares": [{"done": i in (0, 2, 5)} for i in range(8)], "middle": {"done": False, "have": 7, "goal": 9}, "lines": 0}
_TEAM = {"on": True, "count": 12, "shown": 5, "streak": 4, "more": 4, "bingo": {"card": {"wk": "2026-W41"}, "ev": _EV},
         "faces": [{"uid": "u1", "name": "Maya", "emoji": "\U0001F419", "shown": True},
                   {"uid": "me", "name": "Sam", "emoji": "\U0001F331", "shown": True},
                   {"uid": "u2", "name": "Dre", "emoji": "", "shown": True},
                   {"uid": "u3", "name": "Kai", "emoji": "\U0001F98A", "shown": True},
                   {"uid": "u4", "name": "Ameya", "emoji": "", "shown": True},
                   {"uid": "u5", "name": "Jordan", "emoji": "", "shown": False},
                   {"uid": "u6", "name": "Lee", "emoji": "\U0001F43C", "shown": False},
                   {"uid": "u7", "name": "Priya", "emoji": "", "shown": False}],
         "asks": [{"id": 1, "uid": "u1", "name": "Maya", "emoji": "\U0001F419", "text": "Why does isoproterenol drop diastolic pressure?",
                   "at": int(NOW.timestamp()) - 7200, "act": int(NOW.timestamp()) - 3600, "topic": "Direct Sympathomimetics",
                   "guid": "g1", "ord": 0, "mine": False, "remove": False, "author": False,
                   "replies": [{"id": 2, "uid": "u2", "name": "Dre", "emoji": "", "text": "\u03b22 vasodilation in skeletal muscle beds",
                                "at": int(NOW.timestamp()) - 3600, "helped": False, "author": True, "mine": False, "remove": False}]},
                  {"id": 3, "uid": "u3", "name": "Kai", "emoji": "\U0001F98A", "text": "Is Friday's quiz open-book for the PK formulas?",
                   "at": int(NOW.timestamp()) - 18000, "act": int(NOW.timestamp()) - 18000, "topic": "", "guid": "", "ord": 0,
                   "mine": False, "remove": False, "author": False, "replies": []}]}
_PSQ = {"kind": "plan", "pid": "p1", "name": "MS2 Block 1 \u00b7 Dre's plan", "current": "plan:p1",
        "squads": [{"id": "abc", "name": "orca"}, {"id": "def", "name": "MS2"}],
        "plan_squads": [{"id": "plan:p1", "pid": "p1", "name": "MS2 Block 1 \u00b7 Dre's plan", "unread": 0},
                        {"id": "plan:p2", "pid": "p2", "name": "Step 1 dedicated", "unread": 3}],
        "team": _TEAM, "team_state": "ok", "me": "me", "known": {"down": ["g1"], "have": ["g1"]}}
sections.append("<h3>3.8.0: a plan's squad on the Squads tab</h3>" + board.render(
    DATA, {"period": "squads"}, now_ts - 60, squad_view=_PSQ))
# 3.7.9: Insights, with the numbers of the maintainer's own snapshot (Wed 7 Oct)
_INS = {"target": 90, "right": {"now": [1308, 1519], "before": [1590, 1836],
                                "days": [84, 80, 88, 89, 85, 75, 94, 79, 82, 88, 91, 84, 94, 88][::-1]},
        "aim": {"day": "2026-10-13", "name": "KSA F3-3", "in": 6, "scoped": True}, "hero": list(range(53)), "behind": 0,
        "rows": [{"name": "Direct Sympathomimetics", "src": "Video Series › Autonomic System", "of": 27, "stuck": 9, "forgot": 0, "cids": [1]},
                 {"name": "Sympathomimetics", "src": "Picture Series › Sympathetic", "of": 44, "stuck": 8, "forgot": 2, "cids": [1]},
                 {"name": "Cholinomimetics", "src": "Picture Series › Parasympathetic", "of": 31, "stuck": 6, "forgot": 0, "cids": [1]},
                 {"name": "Muscarinic antagonists", "src": "Picture Series › Parasympathetic", "of": 47, "stuck": 4, "forgot": 0, "cids": [1]}],
        "fsrs": {"right": 85, "n": 486, "target": 90}}


def _ahead(pace, batch, exam_in, off=None, seed=5, unlocked=300, left=4000, done=46, trust=True, secs=9.0):
    """3.9.2: Reviews ahead as ahead_flow.deck_view makes it, from a simple
    simulated learner's 200 days (today Wed 7 Oct): a batch a week, or the
    same every day."""
    import random
    from due_crew import ahead as AH
    rng, cards, log, nxt = random.Random(seed), {}, [], 0
    for t in range(200):
        if rng.random() < 0.08:
            continue  # a day off
        for cid, (due, ivl) in sorted(cards.items()):
            if due <= t:
                if rng.random() < (0.2 if ivl < 7 else 0.1):
                    log += [(t, cid, 1, -600, ivl, 1), (t, cid, 3, 1, -600, 2)]
                    cards[cid] = (t + 1, 1)
                else:
                    n = max(ivl + 1, int(round(ivl * rng.uniform(1.9, 3.1))))
                    log.append((t, cid, 3, n, ivl, 1))
                    cards[cid] = (t + n, n)
        for _ in range((pace * 7 if t % 7 == 5 else 0) if batch else pace):
            log += [(t, nxt, 3, -600, 0, 0), (t, nxt, 3, 1, -600, 0)]
            cards[nxt] = (t + 1, 1)
            nxt += 1
    rows = [(d - 200, c, e, i, li, ty) for d, c, e, i, li, ty in log]
    first = {}
    for d, c, e, *_ in rows:
        if e > 0 and (c not in first or d < first[c]):
            first[c] = d
    now = {c: (due - 200, ivl) for c, (due, ivl) in cards.items()}
    hab, extra = AH.habits(rows)
    cv = AH.curve(rows, first)
    t0 = datetime.date(2026, 10, 7)
    rate = AH.pace(first, t0.weekday())
    past = [len({c for d, c, e, *_ in rows if d == k and e > 0}) for k in range(-7, 0)]
    exam = (exam_in, None)[exam_in is None]
    pause = {"kind": "now", "exam": exam is not None and exam >= 1, "from": off[0]} if off else None  # as Do it made it
    v = AH.view(AH.existing(list(now.values()), hab, extra), cv or AH.GENERIC, rate, t0.weekday(), left, unlocked, past,
                exam_in=exam, off=off, off_kind=(pause or {}).get("kind"))
    v.update(did=10, today=t0.isoformat(), days=[(t0 + datetime.timedelta(days=k)).isoformat() for k in range(-7, AH.H)],
             exam=exam, done=done, own=cv is not None, secs=secs, rate=sum(rate), unlocked=unlocked, left=left, off=bool(off),
             trust=AH.trust(AH.backtest(rows, first, now)) if trust else None, pause=pause)
    return v


_AHEAD_BIG = _ahead(40, True, 6, unlocked=180, left=9000)       # a lecture's batch a week, the block exam Tue 13 Oct
_AHEAD_SP = _ahead(20, False, 7, seed=9, unlocked=2400, left=2400, done=120, secs=7.0)  # Spanish, 20 a day, exam Wed 14 Oct
_INS = dict(_INS, ahead=_AHEAD_BIG, deck_name="Big Step 1")
# 3.9.2 (a real deck): a week of new cards, right % apart for them
_INS["right"] = dict(_INS["right"], young=[560, 700], older=[748, 819])
_DECKS = [{"did": 10, "name": "Big Step 1", "full": "Big Step 1"}, {"did": 20, "name": "Spanish", "full": "Languages::Spanish"}]
_NEXT_CID = [1]


def _tile(name, n, kn, kids=(), st=None):
    if kids:  # 3.9.5: a part's cards are its parts' (the trail's Study counts them)
        cids = [c for k in kids for c in k["_cids"]]
    else:
        cids = list(range(_NEXT_CID[0], _NEXT_CID[0] + n))
        _NEXT_CID[0] += n
    t = {"key": name.lower(), "name": name, "n": n, "know": kn, "started": n if st is None else st,
         "find": {"tags": ["Big::^Systems::" + name]}, "_cids": cids}
    return dict(t, kids=list(kids)) if kids else t


# 3.8.0: the cards in play split a level down (one block open: Cardio's parts), a bar where some aren't started
_MAP = [_tile("Cardio · Physiology", 412, 86, [_tile("Cardiac output", 160, 91), _tile("Valves", 132, 79), _tile("ECG", 84, 88),
                                               _tile("Vessels", 36, 94)]),
        _tile("Cardio · Pathology", 318, 77, st=240), _tile("Cardio · Pharm", 260, 84, st=120), _tile("Renal · Physiology", 190, 66),
        _tile("Pulm · Pathology", 150, 88), _tile("Heme", 120, None, st=0), _tile("Endo", 96, 71, st=60), _tile("MSK", 64, 94)]
# 3.9.5 (Study where the cards are): Again these 4 weeks, as QBank QIDs' topics count them: 41 in Renal, 30 in Cardio · Pathology, some in Cardio's parts
_MISSED = set(_MAP[3]["_cids"][:41]) | set(_MAP[1]["_cids"][:30]) | set(_MAP[0]["_cids"][::18])
_PLAN_INS = {"decks": _DECKS, "did": 10, "exam": True, "plan": {"id": "p1", "name": "MS2 Block 1 · Dre's plan"},
             "view": dict(_INS, did=10, pid="p1", leeches=3, map=_MAP, map_by="right", _map_missed=_MISSED,
                          map_ways=[{"key": "s", "name": "Systems", "on": True}, {"key": "b", "name": "Videos", "on": False},
                                    {"key": "y", "name": "HighYield", "on": False}, {"key": "~decks", "name": "Subdecks", "on": False}])}
sections.append("<h3>3.8.0: You › Insights, a deck with my plan on it (a real deck's numbers)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("insights", insights=_PLAN_INS)))
_DECK_INS = dict(_INS, did=20, behind=0, leeches=0, fsrs=None,
                 aim={"day": "2026-10-14", "name": "Your exam", "in": 7, "scoped": False, "kind": "exam"},
                 rows=[{"name": "Subjunctive", "src": "Grammar", "of": 41, "stuck": 7, "forgot": 3, "cids": [1]},
                       {"name": "Preterite", "src": "Grammar", "of": 63, "stuck": 5, "forgot": 1, "cids": [1]}],
                 ahead=_AHEAD_SP, deck_name="Spanish")
sections.append("<h3>3.8.0: You › Insights, the map opened on Cardio</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV,
    you=_YOU("insights", insights=dict(_PLAN_INS, view=dict(_PLAN_INS["view"], map_at=["cardio · physiology"])))))
sections.append("<h3>3.8.0: You › Insights, a deck with no plan (my exam date, its tags), Due off</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": True, "plan": None, "view": _DECK_INS})))
# 3.11.6 (Labs), You › AI: off; on with two changes waiting and what it did lately; on, not running (signed out)
_AI = {"on": True, "running": True, "said": "", "heard": "2 min ago", "switches": {"numbers": True, "cards": True, "changes": True},
       "waiting": [{"id": "4", "kind": "lecture", "title": "Renal 5 · Wed 16 Dec 2026: 38 cards you have and 6 new", "why": "Wednesday's slides",
                    "lines": ["Your deck already covered 31 of its 37 ideas", "What makes the medulla salty?",
                              "Which diuretic acts on the <macula densa>?"], "look": True}],
       "lectures": [{"id": "2", "name": "Renal 4", "when": "Tue 15 Dec 2026", "n": 41, "new": 3},
                    {"id": "3", "name": "Cardio: heart sounds", "when": "Thu 17 Dec 2026", "n": 26, "new": 0}],
       "log": [{"when": "now", "what": "Waiting: 6 new cards in Big Step 1"}, {"when": "1 min ago", "what": "Read 24 cards"},
               {"when": "2 min ago", "what": "Looked for a topic"}, {"when": "9 min ago", "what": "Worked out your finish line"}]}
_APPS3 = [{"key": "claude", "name": "Claude", "state": "none", "file": False, "found": True},
          {"key": "gemini", "name": "Gemini", "state": "none", "file": True, "found": True},
          {"key": "chatgpt", "name": "ChatGPT", "state": "none", "file": False, "found": True}]
_AI = dict(_AI, apps={"rows": _APPS3, "more": 1, "first": ""})
_app_st = lambda **st: {"rows": [dict(r, state=st.get(r["key"], "none")) for r in _APPS3], "more": 1, "first": ""}  # noqa: E731
for _h, _v, _n in (("off, one app found", {"on": False, "apps": {"rows": _APPS3[:1], "more": 3, "first": "claude"}}, 0),
                   ("off, no app found", {"on": False, "apps": {"rows": [], "more": 4, "first": ""}}, 0),
                   ("connect: Gemini added and waiting, Claude sent", dict(_AI, waiting=[], lectures=[], log=[], apps=_app_st(gemini="added", claude="added")), 0),
                   ("connect: Gemini connected", dict(_AI, waiting=[], lectures=[], log=[], apps=_app_st(gemini="on", claude="on")), 0),
                   ("on, a lecture waiting and two scheduled", _AI, 1),
                   ("on, ChatGPT's fields open", dict(_AI, waiting=[], lectures=[], log=[], guide={"app": "chatgpt", "says": "In ChatGPT: Settings, MCP servers, Add", "rows": [
                       {"label": "Type", "shows": "Streamable HTTP"}, {"label": "URL", "shows": "http://127.0.0.1:45123/mcp", "copy": "url"},
                       {"label": "Header name", "shows": "Authorization", "copy": "name"}, {"label": "Header value", "shows": "Bearer and your key", "copy": "value"}]}), 0),
                   ("on, nothing waiting, cards and changes off", dict(_AI, waiting=[], lectures=[], log=[], switches={"numbers": True, "cards": False, "changes": False}), 0),
                   ("switched on but not running (signed out)", dict(_AI, running=False, waiting=[], lectures=[], log=[], said="It starts once you're signed in to Due Crew."), 0)):
    sections.append(f"<h3 data-fl>3.11.6 (Labs): You › AI, {_h}</h3>" + board.render(
        DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("ai", ai_on=True, ai_n=_n, ai=_v)))
# 3.11.7, You › AI: an AI app's cards with pictures and sound (the strip; Look opened), a card I have before and
# after (a picture added; a reword I asked for, on a shared deck's card), an image occlusion's boxes
def _svg(body, w=264, h=192):
    import base64 as _b64
    return "data:image/svg+xml;base64," + _b64.b64encode(
        (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="#f2f2ec"/>{body}</svg>').encode()).decode()


# stand-ins for ai_flow._thumb's pictures (those are data:image/png or jpeg of the person's own file)
_P1 = _svg('<path d="M20 150Q70 10 120 110T244 50" fill="none" stroke="#2e7d32" stroke-width="5"/>')
_P2 = _svg('<circle cx="100" cy="96" r="52" fill="none" stroke="#b26a00" stroke-width="5"/><circle cx="168" cy="96" r="52" fill="none" stroke="#2e7d32" stroke-width="5"/>')
_P3 = _svg('<path d="M360 120c-60-68-184-36-172 68 8 80 100 144 172 208 72-64 164-128 172-208 12-104-112-136-172-68z" fill="none" stroke="#aaa" stroke-width="6"/>', 720, 460)
_F = lambda k, name, size, pic="": {"k": k, "kind": "image" if pic else "audio", "name": name, "size": size, "pic": pic}  # noqa: E731
_MW = {"id": "7", "kind": "cards", "title": "12 new cards in Cardiology · 5 pictures, 2 sounds", "why": "From Tuesday's murmurs lecture, only what your deck was missing",
       "lines": ["The murmur of {{c1::aortic stenosis}} radiates to the {{c2::carotids}}", "{{c1::Mitral regurgitation}} is heard best at the {{c2::apex}}"],
       "look": True, "own": False}
_MSTRIP = dict(_MW, strip=[_F(0, "as_murmur.png", "212 KB", _P1), _F(2, "mr_apex.png", "380 KB", _P2), _F(3, "s2.png", "90 KB", _P1), _F(4, "loop.png", "140 KB", _P2),
                           _F(1, "as_murmur.mp3", "88 KB"), _F(6, "mr <b>apex</b>.mp3", "120 KB")], more=1)
_MOPEN = dict(_MW, open={"kind": "cards", "note_type": "Cloze", "x": True, "items": [
    {"i": 0, "text": "The murmur of {{c1::aortic stenosis}} radiates to the {{c2::carotids}}",
     "files": [_F(0, "as_murmur.png", "212 KB", _P1), _F(1, "as_murmur.mp3", "88 KB")]},
    {"i": 1, "text": "{{c1::Mitral regurgitation}} is heard best at the {{c2::apex}}", "files": [_F(2, "mr_apex.png", "380 KB", _P2)]},
    {"i": 2, "text": "A fixed split S2 points to an {{c1::atrial septal defect}}", "files": []}]})
_MEDIT = {"id": "8", "kind": "edit", "title": "Add a picture to a card you have", "why": "You've missed it 6 times; the loop shows the shift", "lines": [], "look": False, "own": True,
          "open": {"kind": "edit", "field": "Extra", "before": "Rightward shift: more preload, same contractility", "after": "Rightward shift: more preload, same contractility",
                   "files": [_F(0, "pv_loop.png", "140 KB", _P2)], "asked": "", "shared": False}}
_MWORD = {"id": "9", "kind": "edit", "title": "Reword Text on a card you have", "why": "As you asked", "lines": [], "look": False, "own": True,
          "open": {"kind": "edit", "field": "Text", "before": "The murmur of {{c1::AS}} radiates to the {{c2::carotids}}",
                   "after": "The murmur of {{c1::aortic stenosis}} radiates to the {{c2::carotids}}", "files": [],
                   "asked": "spell out AS on that <murmur> card", "shared": True}}
_MIO = {"id": "10", "kind": "occlusion", "title": "Heart, anterior view · 4 boxes, 4 cards in image occlusion", "why": "From lab 3's slide", "lines": [], "look": True, "own": False,
        "open": {"kind": "occlusion", "files": [_F(0, "heart_anterior.png", "640 KB", _P3)], "boxes": [
            {"i": 0, "left": 0.05, "top": 0.1, "width": 0.27, "height": 0.09, "label": "Superior vena cava"},
            {"i": 1, "left": 0.69, "top": 0.08, "width": 0.26, "height": 0.09, "label": "Pulmonary trunk"},
            {"i": 2, "left": 0.04, "top": 0.52, "width": 0.24, "height": 0.09, "label": "Right atrium"},
            {"i": 3, "left": 0.73, "top": 0.58, "width": 0.23, "height": 0.09, "label": ""}]}}
_TAGW = {"id": "11", "kind": "tags", "title": "Tag 40 cards: add Renal::Week_3", "why": "So they share a tag with your plan's set", "lines": [], "look": True, "own": False}
for _h, _w in (("new cards with pictures and sound, waiting", [_MSTRIP, _TAGW]), ("Look, opened", [_MOPEN]),
               ("a card you have: a picture added, a reword you asked for", [_MEDIT, _MWORD, _TAGW, dict(_TAGW, id="12")]),
               ("image occlusion, opened", [_MIO])):
    sections.append(f"<h3 data-fl>3.11.7: You › AI, {_h}</h3>" + board.render(
        DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV,
        you=_YOU("ai", ai_on=True, ai_n=len(_w), ai=dict(_AI, waiting=_w, lectures=[], log=[], apps=_app_st(claude="on")))))
# 3.9.5's last round, round three: You › Pip Party, after Insights (testers for now): the games
# up top, the map to pick on (Systems, Tags, Decks), find, which of their cards, the picks at the foot, Host
_PG = lambda t, i, l, a: [{"id": "trivia", "label": "Trivia", "n": t, "need": 10, "first": a == "trivia"},  # noqa: E731
                          {"id": "imposter", "label": "Imposter", "n": i, "need": 1, "first": a == "imposter"},
                          {"id": "links", "label": "Links", "n": l, "need": 25, "first": a == "links"}]
_PT = lambda name, n, know, st=None, kids=True, pick="": {"key": name.lower(), "name": name, "n": n, "know": know,  # noqa: E731
                                                          "started": n if st is None else st, "kids": [1] if kids else [], "pick": pick}
_SYS = [_PT("Cardio", 1840, 84), _PT("Renal", 1205, 71), _PT("Pulm", 990, 88), _PT("Neuro", 1630, 66, 1100),
        _PT("Heme / Onc", 1410, 92), _PT("GI", 1120, 79), _PT("Endo", 860, 81), _PT("Repro", 720, None, 0, False),
        _PT("MSK & Skin", 940, 74, 400), _PT("Psych", 610, 90, kids=False), _PT("Biochem", 1290, 69), _PT("Micro", 1760, 77)]
_OFS = [("all", "all"), ("seen", "seen before"), ("missed", "missed in the last 7 days"), ("often", "missed 3 times or more"),
        ("due", "due in the next 3 days"), ("flagged", "flagged"), ("slow", "slow but right")]
_PARTY = {"open": None, "burst": False, "games": _PG(400, 80, 300, "trivia"), "first": "trivia", "kept": [],
          "by": "sys", "decks": [{"did": 1, "name": "Big Step 1"}, {"did": 2, "name": "Block 2 <lectures>"}], "did": 1,
          "trail": [], "tiles": _SYS, "ids": None, "more": 9, "where": "Big Step 1", "find": "", "hits": [], "of": "all", "ofs": _OFS,
          "search": '"deck:Big Step 1"', "picks": [], "n": 14375, "all": "All of Big Step 1", "busy": False, "said": ""}
_PICKED = dict(_PARTY, tiles=[dict(t, pick="in" if t["name"] in ("Renal", "Cardio") else "out" if t["name"] == "Pulm" else "") for t in _SYS],
               picks=[{"name": "Renal", "deck": "Big Step 1", "kind": "sys", "out": False},
                      {"name": "Cardio", "deck": "Big Step 1", "kind": "sys", "out": False},
                      {"name": "Pulm", "deck": "Big Step 1", "kind": "sys", "out": True},
                      {"name": "Renal <3>", "deck": "", "kind": "tag", "out": False}],
               n=3087, all="", kept=["Renal and Cardio", "Block 2 <weekend>"], games=_PG(400, 32, 300, "links"), first="links")
_TAGS = dict(_PARTY, by="tag", decks=[], trail=["Big_Step1", "Renal"], more=0, where="Big_Step1 › Renal", n=1205, all="All of Renal",
             tiles=[_PT("Pharm", 310, 68, kids=False), _PT("Nephritic", 220, 83, kids=False), _PT("Nephrotic", 190, 91, kids=False),
                    _PT("Acid-base", 260, 62, 200, kids=False), _PT("Anatomy", 125, None, 0, kids=False)],
             ids={"n": 412, "tags": 388, "pick": ""}, search='"tag:Big_Step1::Renal"')
_FIND = dict(_PARTY, find="renal ph", hits=[dict(_PT("Pharm", 310, 68, kids=False), where="Tag · Big_Step1 › Renal"),
                                            dict(_PT("Physiology", 402, 81, kids=False), where="Deck · Big Step 1 › Renal", pick="in"),
                                            dict(_PT("Renal phys <video>", 96, None, 0, kids=False), where="Tag · Videos › Renal")],
             picks=[{"name": "Physiology", "deck": "", "kind": "deck", "out": False}], n=402, all="")
_FEW = dict(_PARTY, games=_PG(4, 0, 6, None), first=None, n=6, all="", tiles=[], more=0,
            picks=[{"name": "Odd <ones>", "deck": "", "kind": "deck", "out": False}])
for _h, _pv in (("by Systems, nothing picked: the whole deck, the tiles the table's vote", _PARTY),
                ("three picked, one left out, kept picks; Links first up", _PICKED),
                ("by Tags, opened into Renal: its question numbers folded into one tile, the trail back", _TAGS),
                ("Find typed: the matches in the map's place, each saying where it sits", _FIND),
                ("Of their cards: missed in the last 7 days", dict(_PICKED, of="missed", n=212)),
                ("Host clicked: opening a table", dict(_PICKED, busy=True, said="Opening a table…")),
                ("a refusal, said by Host", dict(_PICKED, said="That's a lot of tables for one hour. Try again in a while.")),
                ("too few cards for any game: Host off, the boxes say so", _FEW),
                ("a deck that doesn't split by system", dict(_PARTY, did=2, tiles=[], more=0, n=880, all="All of Block 2 <lectures>")),
                ("the TV is open: its code, where phones join (the burst, once)",
                 dict(_PARTY, burst=True, open={"bots": False, "code": "RRJA", "url": "https://duecrew.com/t/RRJA"}))):
    sections.append(f"<h3>3.9.5: You › Pip Party, {_h}</h3>" + board.render(
        DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV, you=_YOU("party", party=_pv, party_on=True)))
sections.append("<h3>3.9.5: You › Pip Party, Due off</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS, you=_YOU("party", party=_PARTY, party_on=True)))
sections.append("<h3>3.9.2: Reviews ahead, new cards stopped till the exam (Turn back on)</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": "2026-10-14", "plan": None,
                                   "view": dict(_DECK_INS, ahead=_ahead(20, False, 7, seed=9, unlocked=2400, left=2400, off=(0, 7)))})))
sections.append("<h3>3.9.2: Reviews ahead, no exam, a batch person (only what's unlocked), a typical curve</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 10, "exam": "", "plan": None,
                                   "view": dict(_DECK_INS, aim={}, hero=[], ahead=dict(_ahead(40, True, None, unlocked=120, left=9000),
                                                                                        own=False, trust=None))})))
_LEECH = {"n_gone": 14, "n_near": 9, "out": 2, "gone": [
    {"cid": 1, "front": "La fiesta ____ en mi casa (ser/estar)", "topic": "Ser vs estar", "lapses": 10, "at": 1791000000000, "secs": 9,
     "tip": [{"name": "Maya", "text": "Events take ser: la fiesta es en mi casa."}], "knows": ["Maya"], "exam": True, "susp": True},
    {"cid": 2, "front": "estar listo vs ser listo", "topic": "Ser vs estar", "lapses": 8, "at": 1790600000000, "secs": 12,
     "tip": [], "knows": [], "exam": True, "susp": True},
    {"cid": 3, "front": "fui / fue / fuimos: ser or ir? (5 sentences)", "topic": "Preterite", "lapses": 8, "at": 1790000000000,
     "secs": 44, "tip": [], "knows": ["Dre"], "exam": False, "susp": True}],
    "near": [{"cid": 4, "front": "hubiera vs hubiese", "topic": "Subjunctive", "lapses": 7, "secs": 11, "due": 1,
              "tip": [{"name": "Dre", "text": "Same meaning; hubiera is the one you'll hear."}], "knows": ["Dre"], "susp": False},
             {"cid": 5, "front": "ojalá que yo […] (tener) más tiempo", "topic": "Subjunctive", "lapses": 7, "secs": 14,
              "due": 3, "tip": [], "knows": [], "susp": False}],
    "n_kept": 2, "kept": [{"cid": 6, "front": "se me olvidó vs olvidé", "topic": "Se", "lapses": 9, "secs": 8, "due": 0,
                           "tip": [], "knows": ["Maya"], "susp": False, "kept": True},
                          {"cid": 7, "front": "por vs para: el regalo es ___ ti", "topic": "Por vs para", "lapses": 8, "secs": 6,
                           "due": 2, "tip": [], "knows": [], "susp": False, "kept": True}]}
from due_crew import team as _TM  # noqa: E402
# each card carries the shared deck it first came from too; a week's name is the map's topics, never that
#; this week's, started, none reviewed yet: too soon
_TAGS = {c: ["Big::#Systems::" + ("Cardio::Pharm" if c < 260 else "Cardio::Physiology" if c < 560 else "Renal::Physiology"
                                  if c < 760 else "Pulm::Pathology"), "Big::#Source_Decks::Deck_" + "ABCD"[c % 4]]
         for c in range(1080)}
_TAGS.update({c: ["Big::#Systems::GI::Liver", "Big::#Source_Decks::Deck_E"] for c in range(1000, 1080)})
_FIRST = {c: (9 if c < 260 else 16 if c < 560 else 23 if c < 760 else 37 + c % 40) for c in range(1000)}
_FIRST.update({c: 0 for c in range(1000, 1080)})
_KNOW = {c: (0.93 if c % 7 else 0.55) if c < 560 else (0.71 if c % 3 else 0.4) for c in range(1000)}
_KNOW.update({c: None for c in range(1000, 1080)})
_STARTED = _TM.started_tiles(_FIRST, _TAGS, _KNOW, set(range(1180)), "2026-10-18", "big::#systems")
sections.append("<h3>3.9.2: the map by when you started them, and the exam's scope in its box</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 10, "exam": "2026-10-13", "plan": None,
                                   "view": dict(_INS, rows=[], ahead=None, behind=0, fsrs=None, map=_STARTED, map_by="right",
                                                aim={"day": "2026-10-13", "name": "Your exam", "in": 6, "scoped": False, "kind": "exam",
                                                     "since": "2026-09-05", "since_why": "last", "since_n": 1240, "since_pick": ""},
                                                map_ways=[{"key": "s", "name": "Systems", "on": False},
                                                          {"key": "~start", "name": "When you started them", "on": True}])})))
sections.append("<h3>3.9.2: Insights' leeches line</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": "2026-10-14", "plan": None,
                                   "view": dict(_DECK_INS, leeches=14, near=9, kept=6)})))
sections.append("<h3>3.9.2: Insights' leeches line, Tag Only (Anki's default since 23.10)</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": "2026-10-14", "plan": None,
                                   "view": dict(_DECK_INS, leeches=0, near=0, kept=11)})))
sections.append("<h3>3.9.2: Leeches, in Insights' place (one button a card)</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": "2026-10-14", "plan": None,
                                   "view": dict(_DECK_INS, leech=_LEECH)})))
# 3.9.5: How you study (habits.summary's shape, as habits_flow.board_view hands it over)
_HV = {"open": True, "mins": 113.0, "secs": 9.2, "span": 56, "study": 46, "track": None,
       "matured": {"n": 38, "weeks": [12, 18, 15, 22, 26, 24, 31, 38],
                   "from": [(datetime.date(2026, 10, 20) - datetime.timedelta(days=7 * k)).isoformat() for k in reversed(range(8))]},
       "speed": {"slow": 0.221, "quick": 0.131, "gap": 0.081, "lo": 0.042, "hi": 0.118, "n_slow": 310, "n_quick": 2400},
       "sit": {"curve": [[0, 15, 84.1, 900], [15, 30, 83.4, 800], [30, 45, 78.9, 700], [45, 60, 79.9, 500],
                         [60, 90, 75.5, 300], [90, None, 73.7, 90]], "from": 84.1, "to": 79.9, "gap": -0.05, "lo": -0.08,
               "hi": -0.02, "n": 26}}
_HV_INS = {"decks": _DECKS, "did": 10, "exam": "", "plan": None, "view": dict(_INS, ahead=None)}
sections.append("<h3>3.9.5: Insights, How you study's line on top</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights=dict(_HV_INS, habits=dict(_HV, open=False)))))
sections.append("<h3>3.9.5: How you study, both findings pass</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights=dict(_HV_INS, habits=_HV))))
sections.append("<h3>3.9.5: How you study, Slow but right's track record (and its Study)</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights=dict(_HV_INS, habits=dict(_HV, sit=None, track={"studied": 0.14, "rest": 0.22, "n": 34})))))
sections.append("<h3>3.9.5: How you study, nothing passed yet</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights=dict(_HV_INS, habits=dict(_HV, speed=None, sit=None, study=0, mins=48.0, secs=7.4,
                                                              matured=dict(_HV["matured"], n=9, weeks=[0, 0, 2, 3, 5, 4, 7, 9]))))))
sections.append("<h3>3.9.2: the board's line when reviews climb</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, ahead={"did": 10, "name": "Big Step 1", "day": "2026-10-12", "n": 420, "week": 310,
                                                   "cause": 1180}))
sections.append("<h3>3.8.0: You › Insights, no exam date, nothing yet</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS[1:], "did": 20, "exam": False, "plan": None, "view": {}})))
sections.append("<h3>3.8.0: You › Plans, following nothing</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, due=_DV, you=_YOU("plans", plans={"cards": [], "offers": []})))
sections.append("<h3>3.8.0: Due off, folded: Plans and Insights on one line</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS, you=_YOU("plans", folded=True)))
# 3.5.0: Settings in the board, each tab, and a Decks tab with asks both ways
SET_VIEW = {"signed_in": True, "name": "Sammy", "emoji": "\U0001F98A", "status": "coffee, then 400 cards",
            "sync": "sam@school.edu · Synced 2m ago · v3.5.0", "crew": 6, "squads": ["Orca crew", "Block 3"],
            "decks": ["Big Step 1"]}
SET_CFG = {"accent": "green", "hidden_tabs": ["squads"], "crew_label": "orca", "exam_date": "2026-10-14"}
for tab in ("you", "board", "study", "privacy"):
    sections.append(f"<h3>3.5.0: Settings, {tab}</h3>" + board.settings_html(dict(SET_VIEW, tab=tab), SET_CFG))
sections.append("<h3>3.5.0: decks, asked of you and your asks</h3>" + board.render(
    DATA, {"period": "decks"}, now_ts - 60,
    tricky=[{"name": "Maya", "text": "Which nerve innervates the deltoid?", "deck": "Big Deck", "q": "why axillary?",
             "uid": "m", "index": 0, "known": True}],
    asks=[{"text": "The external iliac artery becomes the femoral artery as it c", "who": [], "state": "open", "index": 0},
          {"text": "Warfarin inhibits vitamin K epoxide reductase", "who": ["Dre"], "state": "answered"}]))
# 3.11.0: an ask for one person, on the board of the one asked: one line a person
sections.append('<div id="pv-asked"><h3>3.11.0: asked you about a card (one line a person)</h3>' + board.render(
    DATA, {"period": "today"}, now_ts - 60,
    asked=[{"uid": "m", "name": "Maya", "n": 2, "accent": "purple"}, {"uid": "d", "name": "Dre <b>", "n": 1, "accent": "blue"}]) + "</div>")
for _tab in ("today", "upcoming", "later"):
    sections.append(f"<h3>You: {_tab}</h3>" + board.render(DATA, {"period": "today"}, now_ts - 60, plans=PLANS,
                                                            due=dict(_DV, tab=_tab, opened={"n": 42} if _tab == "today" else None),
                                                            you=_YOU(_tab)).replace('id="du-', f'id="du{_tab}-'))
# 3.8.0: reviews done but learning cards back later; the morning's line with Sync now
_DV2 = _D.view(_T, _DATES[:2], _ITEMS, {}, reviews={"due": 0, "done": 120, "whole": 120, "through": 116, "later": 4,
                                                   "left": 0, "back": 4, "at": "9:42"})
sections.append("<h3>3.8.0: learning back at 9:42, a repeat, the morning's Sync now</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=dict(_DV2, opened={"n": 42, "sync": True}),
    you=_YOU("today")).replace('id="du-', 'id="dub-'))
# 3.9.3: no plan's date today: Reviews and New cards, each with its bar, a line a deck
_DV3 = _D.view(_T, [], [], {}, reviews={"due": 70, "done": 64, "whole": 120, "through": 52, "later": 3, "left": 65,
                                        "back": 3, "at": "14:30",
                                        "new": {"whole": 30, "through": 8, "later": 4,
                                                "decks": [["Big Step 1", 8, 20, 4], ["Pharm", 0, 10, 0]]}})
sections.append("<h3>3.9.3: Today's bars, no plan: Reviews and New cards</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DV3, you=_YOU("today")).replace('id="du-', 'id="duc-'))
sections.append("<h3>3.8.0: Insights, no plan, the exam date in its head; the Hard habit</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": "2026-10-14", "plan": None,
                                   "view": dict(_DECK_INS, hard={"pct": 22, "n": 640})})))
# 3.9.1: two buttons: Try it from the Hard habit line, then it's on with its Undo; Settings › Board › Reviewing
sections.append("<h3>3.9.1: two buttons, just tried from the Hard habit line (Undo)</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS,
    you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": "2026-10-14", "plan": None,
                                   "view": dict(_DECK_INS, hard={"pct": 22, "n": 640}, two="tried")})))
sections.append("<h3>3.9.1: Settings › Study › Reviewing: two buttons, FSRS off (its note)</h3>" + board.settings_html(
    dict(SET_VIEW, tab="study", fsrs=False), dict(SET_CFG, two_buttons=True)))
sections.append("<h3>Due: folded</h3>" + board.render(DATA, {"period": "week"}, now_ts - 60, due=dict(_DV, folded=True),
                                                       plans=PLANS, you=_YOU("today", folded=True)))
sections.append("<h3>Due: done for today, a long tomorrow</h3>" + board.render(
    DATA, {"period": "week"}, now_ts - 60, due=dict(_DV, folded=True, done=True, behind_n=0, start=None, tomorrow=[
        "F3-1 SLGs 1-3 - Drug delivery and elimination kinetics", "F3-2 SLG 7 - Autonomic wiring and muscarinic antagonists"])))
sections.append("<h3>Due: added somewhere else</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, due=dict(_DV, toast={"text": "Added to Fri 9 Oct", "tab": "upcoming"},
                                                     rows=[], behind_n=0, behind_plans=[], behind_mine=[], suggestions=[])))
# the preview holds many boards; the add-on runs this once, for its one
sections.append("<script>" + board.keep_me_in_view_js().replace(
    "var box = document.querySelector('#due-crew .dc-scroll');\n        if (!box) { return; }",
    "document.querySelectorAll('#due-crew .dc-scroll').forEach(function(box) {")
    .replace("if (want > 0) { box.scrollTop = want; }\n    })();", "if (want > 0) { box.scrollTop = want; }\n    }); })();") + "</script>")
sections.append("<h3>squads (founder view)</h3>" + board.render(
    DATA, {"period": "squads"}, now_ts - 60, squad_view=SQUAD_VIEW))
# 3.6: squad bingo, as the Worker draws it (seeded squares from migration 0011)
from due_crew import bingo as _B
_SQ = [
    ("early", "m", "🌅", "Early bird", "Before 8am, on 2 days", "window", {"from": 0, "to": 8, "days": 2}, "third"),
    ("often", "m", "🧦", "Weekend", "Saturday and Sunday", "days", {"days": 2, "dow": [5, 6]}, "third"),
    ("clean", "e", "🧹", "Due zero", "A day with nothing left due", "zero", {"days": 1}, "half"),
    ("wild", "h", "🕰️", "Same time", "Start in the same hour, 4 days running", "samehour", {"run": 4}, 1),
    ("fresh", "m", "🌿", "New done", "All your new cards, 3 days in a row", "newdone", {"days": 3, "row": True}, "third"),
    ("focus", "e", "⏱️", "Twenty minutes", "20 minutes, no break", "focus", {"minutes": 20, "gap": 5}, "half"),
    ("volume", "h", "🚀", "Best in a month", "Your biggest day in 30", "best", {"days": 30}, 1),
    ("spread", "e", "🔁", "Two sittings", "2 sessions in a day, an hour apart", "sittings", {"n": 2, "gap": 60}, "half"),
]
_WK = _B.week_key(L[0])
_CARD = _B.clean_card({"wk": _WK, "squares": [
    {"id": f"s{i}", "fam": f, "diff": d, "icon": ic, "title": t, "rule": r, "detail": r + ".", "type": ty, "params": pa, "need": n}
    for i, (f, d, ic, t, r, ty, pa, n) in enumerate(_SQ)],
    "middle": {"id": "room", "group": "crew", "icon": "🏕️", "name": "Campfire", "rule": "3 of you in a study room",
               "detail": "Three of you join a study room this week.", "type": "people", "params": {"key": "rm"}, "goal": "third", "unit": "joined"}})
_MON = _B.week_labels(L[0])[0]
_ROWS = [dict(r, user_id=u, emoji=e, day=L[0], joined="2026-01-01", play={"wk": _B.wk_num(_WK), "s": s_, "rm": rm})
         for (u, e, s_, rm), r in zip([("sam", "😺", 0b10110101, 1), ("dre", "🦊", 0b10100111, 1), ("maya", "🐸", 0b00100001, 0),
                                        ("theo", "🐧", 0b00000001, 0), ("noah", "🦄", 0, 0)], [{}] * 5)] + [
    {"user_id": "pat", "emoji": "🐢", "day": L[0], "joined": "2026-01-01"}]  # on 3.5: no play
def _bv(rows, new=False, show_up=False):
    ev = _B.evaluate(_CARD, rows)
    return {"card": _CARD, "ev": ev, "me": "sam", "new": new, "show_up": show_up, "today": L[0],
            "progress": [(True, "Done"), (False, "1 of 2 days"), (True, "Done"), (False, "2 of 4 days running"),
                         (False, "1 of 3 days"), (True, "Done"), (False, "38 to go today (your best is 212)"), (True, "Done")],
            "names": {"pat": ("Pat", "🐢"), "sam": ("Sammy", "😺"), "dre": ("Dre", "🦊"), "maya": ("Maya", "🐸"), "theo": ("Theo", "🐧"), "noah": ("Noah", "🦄")},
            "squad": "Orca crew", "squad_id": "sq1", "closest": _B.closest(_CARD, ev)}
_LINE = [dict(r, play=dict(r["play"], rm=1, s=r["play"]["s"] | (0b1000 if r["user_id"] == "sam" else 0)))
         for r in _ROWS if "play" in r]  # everyone updated; the maintainer also kept the same hour: the left column is a line
sections.append("<h3>3.6: squad bingo on the Squads tab (Monday)</h3>" + board.render(
    DATA, {"period": "squads"}, now_ts - 60, squad_view=dict(SQUAD_VIEW, bingo=_bv(_ROWS, new=True))))
sections.append("<h3>3.6: squad bingo on the Squads tab (midweek)</h3>" + board.render(
    DATA, {"period": "squads"}, now_ts - 60, squad_view=dict(SQUAD_VIEW, bingo=_bv(_ROWS))))
sections.append("<h3>3.6: the whole card, midweek</h3>" + board.bingo_html(_bv(_ROWS), {}))
sections.append("<h3>3.6: the whole card, the middle unlocked: BINGO</h3>" + board.bingo_html(_bv(_LINE), {}))
sections.append("<h3>3.6: no card yet</h3>" + board.bingo_html(None, {}))
sections.append("<h3>squads (none yet)</h3>" + board.render(
    DATA, {"period": "squads"}, now_ts - 60,
    squad_view={"state": "none", "squads": [], "current": ""}))
sections.append("<h3>today with a knock banner</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, knocks=KNOCKS))
sections.append("<h3>someone added my code (2.9)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60,
    knocks=[{"uid": "p1", "name": "Priya", "squad": "", "via_code": True}]))
LIVE_AT = (NOW + datetime.timedelta(minutes=40)).strftime("%Y-%m-%dT%H:%M:%SZ")
TOGETHER = [dict(e) for e in ENTRIES]
TOGETHER[1]["live_until"] = LIVE_AT
TOGETHER[0]["live_until"] = LIVE_AT
TOGETHER[0]["days"] = dict(TOGETHER[0]["days"], **{L[0]: dict(TOGETHER[0]["days"][L[0]], status="600 cards, then bed")})
TOGETHER[2]["days"] = dict(TOGETHER[2]["days"], **{L[0]: dict(TOGETHER[2]["days"][L[0]], status="500 before lunch")})
sections.append("<h3>2.10: studying now, a plan, a 100-day streak</h3>" + board.render(
    dict(DATA, entries=TOGETHER), {"period": "today"}, now_ts - 60, live=True,
    milestones=[("dre", "Dre", 100)]))
sections.append("<h3>2.10: a flagged card on the Decks tab</h3>" + board.render(
    DATA, {"period": "decks"}, now_ts - 60,
    tricky=[{"uid": "dre", "name": "Dre", "index": 0, "text": "Heart sounds: S3 is heard in [\u2026]",
             "deck": "Cardio"}]))
SOLO = {"entries": [ENTRIES[0]], "labels": L, "tomorrow": TOMORROW, "pending": [],
        "my_code": "K7Q2ZP"}
# 2.12: study rooms, in the room, invited, and done
from due_crew import room_model  # noqa: E402
_room = room_model.make_room(DATA["entries"][1]["user_id"],
                             NOW - datetime.timedelta(minutes=36), 4, 25, 5)
ROOMED = [dict(e, room=_room) if i in (1, 2) or e["you"] else e for i, e in enumerate(DATA["entries"])]
sections.append("<h3>2.12: in a study room</h3>" + board.render(
    dict(DATA, entries=ROOMED), {"period": "today"}, now_ts - 60,
    room=room_model.board_view(_room, ROOMED)))
INVITED = [dict(e, room=_room) if i in (1, 2) else e for i, e in enumerate(DATA["entries"])]
sections.append("<h3>2.12: invited, and a room I finished</h3>" + board.render(
    dict(DATA, entries=INVITED), {"period": "today"}, now_ts - 60,
    room=dict(room_model.board_view(None, INVITED),
              done={"rounds": 4, "minutes": 115, "with": "Dre and Ameya"})))
sections.append("<h3>just me, the day I joined (2.9)</h3>" + board.render(SOLO, {"period": "today"}, now_ts - 60))
# 3.8.1: the Fifteen and Pip: the nudge with Pip napping by the logo, a fifteen
# under way, its question on the Decks screen, the session's line
from due_crew import sev as _sev  # noqa: E402
_DVN = dict(_DV, nudge=True, nudge_sev=_sev.svg("peek"), done_n=0)
sections.append("<h3>3.8.1: not started by my usual time: the nudge</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, plans=PLANS, due=_DVN, you=_YOU("today")).replace('id="du-', 'id="dun-'))
_fif = room_model.make_fifteen("sam", NOW - datetime.timedelta(minutes=6))
sections.append("<h3>3.8.1: a fifteen under way (Pip heads down)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60,
    room={"mine": dict(room_model.fifteen_view(_fif), sev=_sev.svg("focus")), "invites": [], "done": None}))
_ask = room_model.make_fifteen("sam", NOW - datetime.timedelta(minutes=16))
sections.append("<h3>3.8.1: the fifteen's question on the Decks screen</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60,
    room={"mine": dict(room_model.fifteen_view(_ask), cards=38, sev=_sev.svg("ring")), "invites": [], "done": None}))
_brk = room_model.fifteen_next(_ask)
sections.append("<h3>3.8.1: its break</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60,
    room={"mine": dict(room_model.fifteen_view(_brk), sev=_sev.svg("rest")), "invites": [], "done": None}))
sections.append("<h3>3.8.1: the session's line; Pip hops by the logo for a moment (the day's done)</h3>" + board.render(
    DATA, {"period": "today"}, now_ts - 60, sev={"svg": _sev.svg("hop"), "ago": 0},
    room={"mine": None, "invites": [], "done": None,
          "fifteen_done": {"n": 3, "minutes": 45, "cards": 212, "walked": False, "sev": _sev.svg("stack", stack=3)}}))
sections.append("<h3>3.8.1: a crewmate's 100-day streak: Pip hops in the emoji's place</h3>" + board.render(
    dict(DATA, entries=TOGETHER), {"period": "today"}, now_ts - 60, live=True,
    milestones=[("dre", "Dre", 100)], milestone_sev={"dre": _sev.move("hop", label="Pip: a big streak")}))
sections.append("<h3>3.8.1: by the logo for a moment: a cheer lands; exam eve; back from away</h3>" + "".join(board.render(
    SOLO, {"period": "today"}, now_ts - 60, sev={"svg": _sev.svg(k), "ago": 0}) for k in ("cheer", "exam", "hello")))
# 3.8.1: a crew room with Pip on: each member is their Pip, in their own accent
# (mine is the board's), blinking at its own moment
_ACC = {"dre": "blue", "marisa": "teal", "noah": "rose"}
SEATED = [dict(e, room=_room, accent=_ACC.get(e["user_id"], "")) if e["user_id"] in _ACC or e["you"] else e
          for e in DATA["entries"]]
sections.append("<h3>3.8.1: a crew room, Pip on: each member is their Pip, in their accent</h3>" + board.render(
    dict(DATA, entries=SEATED), {"period": "today"}, now_ts - 60,
    room=room_model.board_view(_room, SEATED, sev=True, accent_pair=board.accent_pair(board.DEFAULT_ACCENT))))
sections.append("<h3>3.8.1: the same room, Pip off: the initials</h3>" + board.render(
    dict(DATA, entries=SEATED), {"period": "today", "sev": False}, now_ts - 60,
    room=room_model.board_view(_room, SEATED)))
# 3.8.2: Pip's closet. Crew rows: each person's Pip in the emoji's place, in their colour and look
_LOOKS = {"dre": ["dino"], "marisa": ["wizard"], "noah": ["partyhat", "scarf"], "priya": ["sprout", "shades", "balloon"]}
DRESSED = [dict(e, accent=_ACC.get(e["user_id"], "amber" if e["user_id"] == "priya" else ""), look=_LOOKS.get(e["user_id"], []))
           for e in DATA["entries"]]
_MINE = {"sev_look": ["headphones", "glasses", "starpin", "mug"],
         "sev_closet": {k: "2026-09-01" for k in ("sprout", "beanie", "headphones", "bowtie", "blush", "partyhat", "glasses",
                                                  "lanyard", "starpin", "backpack", "umbrella", "mug", "pencil", "pumpkin",
                                                  "witch", "winter", "newyear", "bee", "dino")}}
sections.append("<h3>3.8.2: crew rows, Pip on: each person's Pip in the emoji's place, in their colour and look (mine opens the closet)</h3>"
                + board.render(dict(DATA, entries=DRESSED), dict(_MINE, period="today"), now_ts - 60))
sections.append("<h3>3.8.2: something new for Pip: its line on the board</h3>" + board.render(
    dict(DATA, entries=DRESSED), dict(_MINE, period="today"), now_ts - 60, closet={"keys": ["propeller"]}))
sections.append("<h3>3.8.2: the day the closet comes: one line for what your days earned</h3>" + board.render(
    dict(DATA, entries=DRESSED), dict(_MINE, period="today"), now_ts - 60, closet={"keys": list(_MINE["sev_closet"]), "first": True}))
_CV = {"tab": "Yours", "have": _MINE["sev_closet"], "look": _MINE["sev_look"],
       "progress": {"cap": (11, 14), "propeller": (7, 10), "magnifier": (6, 10), "cape": (21, 60), "stetho": (8400, 10000)},
       "near": [("cap", 11, 14, "days in a row"), ("propeller", 7, 10, "Fifteens"), ("magnifier", 6, 10, "leeches turned around")],
       "new": ["dino"], "msg": "", "rest": True}
sections.append("<h3>3.8.2: Pip's closet, in the board's place: Yours, by place; what's on is filled, with a tick</h3>"
                + board.closet_html(_CV, {"accent": "green"}))
sections.append("<h3>3.8.2: a costume over the look (the things under it say Under)</h3>" + board.closet_html(
    dict(_CV, look=_MINE["sev_look"] + ["dino"]), {"accent": "purple"}))
sections.append("<h3>3.8.2: To earn: what's close, then the rest by how it's earned</h3>" + board.closet_html(
    dict(_CV, tab="To earn"), {"accent": "green", "theme": "dark"}))
# 3.9.1: the fridge, the doodles my crew sent (a heart, a sun, a star, two signs)
import math as _m  # noqa: E402
_HEART = [n for a in [i / 24 * 2 * _m.pi for i in range(25)]
          for n in (round(150 + 52 * _m.sin(a) ** 3), round(84 - 3.4 * (13 * _m.cos(a) - 5 * _m.cos(2 * a) - 2 * _m.cos(3 * a) - _m.cos(4 * a))))]
_SUN = [[1] + [n for i in range(21) for n in (round(150 + 32 * _m.cos(i / 20 * 2 * _m.pi)), round(85 + 32 * _m.sin(i / 20 * 2 * _m.pi)))]] + [
    [1, round(150 + 44 * _m.cos(k * _m.pi / 4)), round(85 + 44 * _m.sin(k * _m.pi / 4)),
     round(150 + 60 * _m.cos(k * _m.pi / 4)), round(85 + 60 * _m.sin(k * _m.pi / 4))] for k in range(8)]
_STAR = [[2] + [n for i in range(11) for n in (round(150 + (60 if i % 2 == 0 else 26) * _m.cos(-_m.pi / 2 + i * _m.pi / 5)),
                                                  round(88 + (60 if i % 2 == 0 else 26) * _m.sin(-_m.pi / 2 + i * _m.pi / 5)))]]
_FRIDGE = [{"from": "dre", "name": "Dre", "at": "2026-10-03T09:00:00Z", "a": "blue", "d": {"k": "sign", "t": "proud of u"}},
           {"from": "marisa", "name": "Marisa", "at": "2026-10-09T09:00:00Z", "a": "rose", "d": {"k": "draw", "s": _STAR}},
           {"from": "noah", "name": "Noah", "at": "2026-10-12T09:00:00Z", "a": "teal", "d": {"k": "draw", "s": _SUN}},
           {"from": "dre", "name": "Dre", "at": "2026-10-15T09:00:00Z", "a": "blue", "d": {"k": "sign", "t": "one more block!"}},
           {"from": "priya", "name": "Priya", "at": "2026-10-17T09:00:00Z", "a": "purple", "d": {"k": "draw", "s": [[1] + _HEART]}}]
sections.append("<h3>3.9.1: the Cheer pill after a name, only while the pointer's on it (point at a name); no 🎉 column</h3>"
                + board.render(dict(DATA, entries=DRESSED), dict(_MINE, period="today"), now_ts - 60))
# the fridge around the Decks screen: in a box of its own here (a transform holds the
# pinned notes to it, as the window holds them in Anki), placed by its own script
_NOTES = ["proud of you", "", "you've got this, see you at the library", "", "good luck tomorrow!!"]
sections.append("<h3>3.9.1: the fridge, pinned around the Decks screen: drag one anywhere, × takes it down</h3>"
                '<div style="position:relative;height:620px;transform:translateZ(0);overflow:hidden;border:1px dashed #ccc">'
                + board.render(dict(DATA, entries=DRESSED), dict(_MINE, period="today"), now_ts - 60,
                               fridge=[dict(x, n=_NOTES[i]) for i, x in enumerate(_FRIDGE)])
                + "<script>" + board.fridge_js() + "</script></div>")
# 3.8.22: Halloween week (24 to 31 Oct): the line, the five things, the bats (at the day's first board) and,
# with every Pip on the rows in a Halloween thing, the cobweb
from due_crew import closet as _cl  # noqa: E402
_HW = _cl.halloween("2026-10-26", ["2026-10-24", "2026-10-25"], _MINE["sev_closet"])
_SPOOK = {"dre": ["ghost"], "marisa": ["witch"], "noah": ["mummy"], "priya": ["batwings"], "long": ["pumpkin"]}
SPOOKY = [dict(e, accent=_ACC.get(e["user_id"], "amber"), look=_SPOOK.get(e["user_id"], ["pumpkin"])) for e in DATA["entries"]]
sections.append("<h3>3.8.22: Halloween week: the line, the bats' flight once a day, and the cobweb when the whole crew is dressed up</h3>"
                + board.render(dict(DATA, entries=SPOOKY), dict(_MINE, period="today", sev_look=["pumpkin"]), now_ts - 60,
                               halloween=dict(_HW, spooky=len(SPOOKY), bats=0)))
sections.append("<h3>3.8.22: Halloween week, its last day: all five, no bats (they flew this morning), not everyone dressed</h3>"
                + board.render(dict(DATA, entries=DRESSED), dict(_MINE, period="today"), now_ts - 60,
                               halloween=dict(_cl.halloween("2026-10-31", ["2026-10-%d" % d for d in range(24, 32)], {}), spooky=0, bats=None)))
# 3.9.10: the scrapbook, in the board's place (Wrapped's, 3.9.0), and its line on the board
from due_crew import scrapbook as _sb  # noqa: E402
_DRAW = {"k": "draw", "s": [[0, 40, 120, 90, 40, 150, 120, 210, 40, 260, 120], [2, 60, 140, 240, 140]]}
_SIGN = {"k": "sign", "t": "YOU GOT THIS"}
_KEPT = _sb.clean([
    {"k": "pz", "from": "maya", "name": "Maya", "at": "2026-11-09T10:00:00Z", "a": "purple", "n": "for renal week", "d": _DRAW},
    {"k": "pz", "from": "theo", "name": "Theo", "at": "2026-11-04T10:00:00Z", "a": "teal", "n": "", "d": _SIGN},
    {"k": "luck", "from": "maya", "name": "Maya", "at": "2026-11-06", "n": "Breathe. You know more than you think."},
    {"k": "tip", "from": "theo", "name": "Theo", "at": "2026-11-02", "n": "Think of the loop as a countercurrent, not a pipe.", "part": "Renal"},
    {"k": "cheer", "from": "priya", "name": "Priya", "at": "2026-11-08T08:00:00Z", "n": "200 days!! unreal", "e": "🔥"},
    {"k": "mine", "w": "plan", "head": "Finished Heme block", "sub": "Every set of it done.", "at": "2026-11-07"},
    {"k": "mine", "w": "pip", "head": "Pip earned the Headphones", "pose": "hop", "at": "2026-10-14"},
    {"k": "pz", "from": "priya", "name": "Priya", "at": "2026-10-20T10:00:00Z", "a": "amber", "n": "see you at the library", "d": _DRAW},
])
_SBV = {"year": 2026, "years": [2026, 2025], "so_far": True, "yline": _sb.year_line(2026, 212, 48210, True),
        "ystats": _sb.year_stats(41, 1, _sb.counts(_KEPT, 2026), 37, 1), "n": len(_KEPT), "any": True, "sev": True,
        "months": [{"m": _m, "name": _sb.MONTHS[_m - 1], "line": _sb.month_line([x for x in _xs if x["k"] == "mine"], 24),
                    "sub": _sb.month_sub(24, 5120, 9), "items": [dict(x, key=_sb.key(x)) for x in _xs]}
                   for _m, _xs in _sb.months(_KEPT, 2026)]}
_SBP = {e["user_id"]: e for e in DRESSED if not e.get("you")}
sections.append("<h3>3.9.10: the scrapbook, in the board's place: the year's page, then months of keepsakes (point at one: Pin up, Delete)</h3>"
                + board.scrapbook_html(_SBV, dict(_MINE, accent="green"), _SBP, _MINE["sev_look"]))
sections.append("<h3>3.9.10: the scrapbook, nothing kept yet</h3>" + board.scrapbook_html(
    {"year": 2026, "years": [2026], "so_far": True, "yline": _sb.year_line(2026, 0, 0, True), "months": [], "n": 0}, dict(_MINE, accent="green")))
sections.append("<h3>3.9.10: 1 December to 15 January: the scrapbook's line on the board</h3>" + board.render(
    dict(DATA, entries=DRESSED), dict(_MINE, period="today"), now_ts - 60, wrapped={"year": 2026, "so_far": True, "look": _MINE["sev_look"]}))
# Each board styles `#due-crew`; on one page the last <style> would win for
# all of them, so every accent gets its own document via srcdoc.
def _framed(markup, dark):
    page = ("<body class='%s' style='margin:0;padding:12px;background:%s'>%s</body>"
            % ("night_mode" if dark else "", "#2a2a2a" if dark else "#ececec", markup))
    return ("<iframe class='dc-acc' data-theme='%s' style='width:470px;height:430px;border:0;margin:0 6px 6px 0' "
            "srcdoc=\"%s\"></iframe>" % ("dark" if dark else "light", html.escape(page, quote=True)))


# 3.11.8, exam readiness: the exam box as three counts (solid, slipping, not seen), what to do, the weakest topics
_RDY = {"of": 2527, "solid": 1830, "slip": 310, "unseen": 387, "checked": True, "mins": 45,
        "by": {"pace": 24.0, "by": "2026-10-10", "late": 0},
        "topics": [{"name": "Arrhythmias", "n": 412, "solid": 292, "slip": 96, "unseen": 24, "cids": [1]},
                   {"name": "Valve <disease>", "n": 236, "solid": 122, "slip": 24, "unseen": 90, "cids": [1]},
                   {"name": "Heart failure", "n": 388, "solid": 341, "slip": 31, "unseen": 16, "cids": [1]}]}
for _h, _rv in (("solid, slipping, not seen; the weakest topics", dict(_DECK_INS, hero=list(range(310)), ready=_RDY)),
                ("nothing slipping; at my pace some still not seen on the day",
                 dict(_DECK_INS, hero=[], ready={"of": 900, "solid": 610, "slip": 0, "unseen": 290, "checked": True,
                                                 "by": {"pace": 12.0, "by": "2026-11-01", "late": 206}})),
                ("FSRS off: seen and not seen", dict(_DECK_INS, hero=[], fsrs_on=False,
                                                     ready={"of": 900, "solid": 610, "slip": 0, "unseen": 290, "checked": False,
                                                            "by": {"pace": 60.0, "by": "2026-10-12", "late": 0}})),
                ("a plan's event, its prep sets", dict(_INS, did=20, hero=list(range(53)),
                                                       ready={"of": 480, "solid": 427, "slip": 53, "unseen": 0, "checked": True, "mins": 8}))):
    sections.append(f"<h3>3.11.8: exam readiness, {_h}</h3><div class='pv-ready' style='display:flex;flex-wrap:wrap'>" + "".join(
        _framed(board.render(DATA, {"period": "today", "due_show": False, "theme": _th}, now_ts - 60, plans=PLANS,
                             you=_YOU("insights", insights={"decks": _DECKS, "did": 20, "exam": "2026-10-14", "plan": None,
                                                            "view": dict(_rv, map=[], ahead=None)})), _th == "dark").replace("height:430px", "height:560px")
        for _th in ("light", "dark")) + "</div>")
# 3.11.8, lecture coverage: Look on a lecture whose app listed its ideas: what the deck has, the gaps, the rest folded
_CV_ITEMS = [{"i": 0, "idea": "Pulse pressure in aortic stenosis", "text": "Aortic stenosis gives a {{c1::narrow}} pulse pressure.", "files": []},
             {"i": 1, "idea": "When to replace a valve with no <symptoms>", "text": "Replace it once the ejection fraction falls under {{c1::50%}}.", "files": []},
             {"i": 2, "idea": "Your school's referral rule", "text": "Refer to valve clinic at a gradient over {{c1::40 mmHg}}.", "files": []}]
_CV = {"of": 30, "have": 26, "gaps": 4, "cards": 62, "new": 3, "when": "Thu 17 Dec 2026", "open": ["Echo signs that mean surgery"], "seen": False, "ideas": []}
_CV_W = {"id": "7", "kind": "lecture", "title": "Valve disease · Thu 17 Dec 2026: 62 cards you have and 3 new", "why": "Thursday's slides",
         "lines": ["Your deck has 26 of this lecture's 30 ideas", "Aortic stenosis gives a {{c1::narrow}} pulse pressure."], "look": True}
for _h, _w in (("the row", _CV_W),
               ("Look: the gaps with their new cards, the rest folded",
                dict(_CV_W, open={"kind": "cards", "x": True, "items": _CV_ITEMS, "cover": _CV})),
               ("Look: See, the ideas the deck has",
                dict(_CV_W, open={"kind": "cards", "x": True, "items": _CV_ITEMS[:1], "cover": dict(
                    _CV, new=1, seen=True, open=[], gaps=1, of=27, ideas=[{"k": 0, "idea": "The murmur of each valve lesion", "n": 14},
                                                         {"k": 1, "idea": "Why aortic stenosis causes <syncope>", "n": 6},
                                                         {"k": 2, "idea": "Rheumatic fever's criteria", "n": 2}])})),
               ("Look: nothing new, every idea covered",
                dict(_CV_W, title="Valve disease · today: 62 cards you have", open={"kind": "cards", "x": True, "items": [], "cover": dict(
                    _CV, new=0, gaps=0, have=30, when="", open=[])}))):
    sections.append(f"<h3>3.11.8: lecture coverage, {_h}</h3><div class='pv-cover' style='display:flex;flex-wrap:wrap'>" + "".join(
        _framed(board.render(DATA, {"period": "today", "due_show": False, "theme": _th}, now_ts - 60, plans=PLANS,
                             you=_YOU("ai", ai_on=True, ai_n=1, ai=dict(_AI, waiting=[_w], lectures=[], log=[], apps={}))), _th == "dark")
        .replace("height:430px", "height:640px") for _th in ("light", "dark")) + "</div>")
# 3.11.8, the README's picture of You › AI (tools/readme_shots.js cuts it): a lecture waiting with what the deck has of it, one scheduled, two apps
_AI_RM = dict(_AI, heard="2 min ago", log=[],
              waiting=[dict(_CV_W, lines=["Your deck has 26 of this lecture's 30 ideas"])],
              lectures=[{"id": "3", "name": "Cardio: heart sounds", "when": "Fri 18 Dec 2026", "n": 26, "new": 0}],
              apps={"rows": [dict(_APPS3[0], state="on", asked="2 min ago"), dict(_APPS3[1], state="none"), _APPS3[2]], "more": 1, "first": ""})
sections.append("<h3>3.11.8: You › AI for the README</h3>" + board.render(
    DATA, {"period": "today", "due_show": False}, now_ts - 60, plans=PLANS, you=_YOU("ai", ai_on=True, ai_n=1, ai=_AI_RM)))
# 3.11.8, Start here: a new person's board, three things to do; one done; narrow
for _h, _sv in (("nothing done yet", {"rows": [{"key": "friend", "done": False}, {"key": "plan", "done": False}, {"key": "ai", "done": False}]}),
                ("a friend added", {"rows": [{"key": "friend", "done": True}, {"key": "plan", "done": False}, {"key": "ai", "done": False}]})):
    sections.append(f"<h3>3.11.8: Start here, {_h}</h3><div class='pv-start' style='display:flex;flex-wrap:wrap'>" + "".join(
        _framed(board.render(dict(DATA, entries=[x for x in DATA["entries"] if x.get("me")] if not _sv["rows"][0]["done"] else DATA["entries"][:2]),
                             {"period": "today", "theme": _th, "calm": True, "calm_open": []}, now_ts - 60, start=_sv), _th == "dark")
        for _th in ("light", "dark")) + "</div>")
for accent in board.ACCENTS:
    frames = "".join(
        _framed(board.render(DATA, {"period": "today", "accent": accent, "theme": theme},
                             now_ts - 60), theme == "dark")
        for theme in ("light", "dark"))
    sections.append(f"<h3>accent: {accent}</h3><div style='display:flex;flex-wrap:wrap'>{frames}</div>")
sections.append("<h3>signed-out card</h3>" + board.signed_out_card({}))
sections.append("<h3>3.8.1: signed out, Pip on: it waves beside the words</h3>" + board.signed_out_card({}, sev=_sev.move("hello")))

profile_js = board.profile_overlay_js({
    "name": "Dre", "streak": 41, "last_active": ago(minutes=12),
    # until 2.9 this was `[...][i * 7 % 7]`, always 0: the preview never lit a cell
    "cells": [([0, 1, 3, 12, 30, 70, 160][(i * 3) % 7] if (i % 9) else 0) for i in range(182)],
    "start": (TODAY - datetime.timedelta(days=181)).isoformat(),
    "same_days": 118, "decks_line": "Big Step 1", "uid": "dre",
    "you": False, "paused": False, "exam": "",
    # 3.8.2: their Pip in the emoji's place, in their colour and look
    "sev": board.card_sev({"name": "Dre", "accent": "blue", "look": ["partyhat", "bowtie", "balloon"]}, {}),
    "song": {"t": "Second Wind", "a": "Northbound", "id": 1702, "url": "https://music.apple.com/us/album/x/1?i=1702"},  # 3.9.6
    "duet": {"run": 5, "best": 23,
             "mine_week": [True, True, False, True, True, True, True],
             "theirs_week": [True, True, True, True, True, True, True]},
})
flurry = board.flurry_js(["\U0001F389"], "Dre sent cheers", back=("dre", "\U0001F389"),
                         season=board.season_emoji(TODAY))
luck_js = board.luck_card_js("Marisa", [("Dre", "You've done the work. Go get it."),
                                        ("Sammy", "Breakfast first. Then crush it."),
                                        ("Adina", "Proud of you either way \U0001F49A")])
# 3.9.8: the board's seven windows share one overlay (board.POP_JS); the bar opens each
cheer_js = board.cheer_overlay_js({"uid": "dre", "name": "Dre", "emojis": ["\U0001F389", "\U0001F525", "\U0001F4AA", "\U0001F340"],
                                   "pip": board.card_sev({"name": "Dre", "accent": "blue", "look": ["partyhat"]}, {})})
from due_crew import magic as _magic  # noqa: E402
magic_how_js = board.magic_howto_js(_magic.howto("Ctrl+Shift+F"))
stranger_js = board.stranger_card_js({"uid": "u2", "name": "Maya R.",
                                      "reviews": 488, "time_ms": 3900000,
                                      "retention": 89.0, "streak": 31, "rank": 3,
                                      "squad": "orca", "today": True,
                                      "pending": False, "knocked_me": False,
                                      "founder_me": True})

# 3.9.1: the board's sheets (sheets.py): a line, a step that can't be taken back, one of a few
sheet_text = board.sheet_js({"id": "p1", "title": "Status", "yes": "Set",
                             "text": "One line under your name, for your crew. Start with a number "
                                     "(\u201c200 cards, then bed\u201d) and it ticks itself off. Empty clears it.",
                             "field": {"kind": "text", "value": "200 cards, then bed", "max": 80}})
sheet_danger = board.sheet_js({"id": "p2", "title": "Stop following Step 1 \u00b7 Micro block?", "yes": "Stop",
                               "text": "Cards already open stay open. The crew stops seeing your progress on this plan.",
                               "check": {"label": "Take Step 1 \u00b7 Micro block's tags off your notes too", "on": True}})
sheet_delete = board.sheet_js({"id": "p3", "title": "Delete account?", "yes": "Delete Account", "danger": True,
                               "text": "This deletes your stats, your code, and your account for good. No undo."})
sheet_behind = board.sheet_js(SHEET_BEHIND)  # plans, end to end: Behind\u2026, one of a few with a line under each
sheet_pick = board.sheet_js({"id": "p4", "title": "Change deck", "text": "Run Step 1 \u00b7 Micro block on",
                             "field": {"kind": "pick", "at": 3, "items": ["Big Step 1"] + [f"Big Step 1::{x}" for x in (
                                 "Biochem", "Cardio", "Endo", "GI", "Heme", "Immuno", "Micro", "Neuro", "Pharm",
                                 "Physio", "Psych", "Renal", "Repro", "Resp")] + ["Japanese Core 2k"]}})

# 3.9.6, song of the moment: the dance floor in the Decks screen's bottom-right corner. Each case is a
# Decks screen of its own (an iframe: the floor is fixed to its window), the board's real output and
# dance_js, which puts the floor on the page from the board's template; data-floor names each for the
# screenshots (light, dark, narrow).
def _song(i, t, a, al, y, at="2026-08-28"):
    # no cover here (the preview can't reach Apple's image host): each shows its colour tile
    return {"t": t, "a": a, "al": al, "y": y, "id": 1700000000 + i, "at": at,
            "url": f"https://music.apple.com/us/album/x/{1600000000 + i}?i={1700000000 + i}"}


_SONGS = [_song(1, "Lantern Hours", "Mira Vale", "Lantern Hours", 2025, "2026-08-31"),
          _song(2, "Second Wind", "Northbound", "Mile Markers", 2022, "2026-08-27"),
          _song(3, "Coffee at 2 a.m.", "Velvet Room", "Late Shift", 2021, "2026-08-20"),
          _song(4, "Slow Burn", "Tide & Ember", "Slow Burn", 2026, "2026-08-11"),
          _song(5, "Paper Cranes", "Ivy Lane", "Folded", 2026, "2026-08-08"),
          _song(6, "Static Bloom", "Hollow Pines", "Static Bloom", 2025, "2026-08-05"),
          _song(7, "Golden Hour Again", "June Atlas", "Small Weathers", 2023, "2026-08-02"),
          _song(8, "Night Rounds", "Paper Harbor", "Night Rounds", 2024, "2026-07-30"),
          _song(9, "Long Way Round <i>(Live)</i>", "Northbound & \"Friends\"", "Mile Markers", 2022, "2026-07-21")]
_MY_SONG = _song(20, "Study Hall", "Mira Vale", "Lantern Hours", 2025, "2026-08-30")
_DANCERS = [("dre", "Dre", "blue", ["dino"]), ("marisa", "Marisa K.", "teal", ["wizard"]), ("noah", "Noah", "rose", ["partyhat", "scarf"]),
            ("priya", "Priya", "amber", ["sprout", "shades", "balloon"]), ("kai", "Kai", "purple", []), ("nia", "Nia", "green", ["beanie"]),
            ("jun", "Jun", "teal", ["cap"]), ("lena", "Lena", "blue", []), ("bo", "Bartholomew Fitzgerald-Montgomery", "rose", ["bowtie"])]


def _dance_view(n, me=True, fresh=(), **kw):
    crew = [{"uid": u, "name": nm, "accent": a, "look": lk, "song": _SONGS[i], "fresh": u in fresh}
            for i, (u, nm, a, lk) in enumerate(_DANCERS[:n])]
    return dict({"me": _MY_SONG if me else None, "crew": crew, "motion": "gentle", "app": "spotify", "pip": True}, **kw)


def _dance_frame(name, view, cfg=None, dark=False, width=1000, height=560, then=""):
    """A Decks screen with the board and its floor: Anki's <center> and button look, the deck list above."""
    cfg = dict({"period": "today", "sev_look": ["partyhat", "glasses"], "sev_closet": {"partyhat": "2026-09-01", "glasses": "2026-09-01"}},
               **(cfg or {}))
    board_html = board.render(dict(DATA, entries=DRESSED), cfg, now_ts - 60, dance=view)
    decks = ("<table class='decks' style='margin:8px auto 0;font-size:13px'><tr><th align=left>Deck</th><th>Due</th><th>New</th></tr>"
             + "".join(f"<tr><td style='padding:4px 18px 4px 0'>{d}</td><td style='color:#2b6fd1'>{a}</td><td style='color:#2e8b57'>{b}</td></tr>"
                       for d, a, b in (("Big Step 1", 312, 20), ("Path Book", 84, 0), ("Pharm", 41, 10))) + "</table>")
    script = ("function pycmd(c) { console.log('pycmd', c); return false; }\nwindow.dcBK = 'preview';\n"
              + board.dance_js() + "\n" + then)
    page = ("<!doctype html><html><head><meta charset='utf-8'><style>"
            "body { margin: 0; padding: 12px; background: %s; color: %s; font-family: -apple-system, sans-serif; }"
            "center button { margin: 4px 6px; padding: 6px 14px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,.3); min-width: 60px; }"
            "</style></head><body class='%s'><center>%s<br>%s</center><script>%s</script></body></html>"
            % ("#2c2c2c" if dark else "#f5f5f5", "#d7d7d7" if dark else "#222", "nightMode" if dark else "", decks,
               board_html, script.replace("</", "<\\/")))
    return (f"<iframe data-floor='{name}' style='width:{width}px;height:{height}px;border:1px solid #ccc;margin:0 0 8px;display:block' "
            f"srcdoc=\"{html.escape(page, quote=True)}\"></iframe>")


sections.append("<h3>3.9.6: the dance floor, four songs (Gentle; one bubble at a time)</h3>" + _dance_frame("four", _dance_view(4)))
sections.append("<h3>3.9.6: Noah's new song: he hops on, a star on his bubble</h3>"
                + _dance_frame("fresh", _dance_view(4, fresh=("noah",))))
sections.append("<h3>3.9.6: nine songs: five dance, +4 in the sixth's place (the list)</h3>"
                + _dance_frame("nine", _dance_view(9), then="dcDance.show('*');"))
sections.append("<h3>3.9.6: no songs yet, none of mine: Put on a song?</h3>" + _dance_frame("none", _dance_view(0, me=False)))
sections.append("<h3>3.9.6: a narrow window: the booth, one dancer, a count</h3>"
                + _dance_frame("narrow", _dance_view(4), width=760))
sections.append("<h3>3.9.6: one song: its dancer by the booth, the floor under just them</h3>" + _dance_frame("one", _dance_view(1)))
sections.append("<h3>3.9.6: dark, Lively (the booth plays along)</h3>"
                + _dance_frame("dark", _dance_view(6, motion="lively"), cfg={"theme": "dark"}, dark=True))
sections.append("<h3>3.9.6: a crewmate's song card (Listen in Spotify; Apple's credit and badge at its foot)</h3>"
                + _dance_frame("card", _dance_view(4), then="dcDance.show('dre');"))
sections.append("<h3>3.9.6: folded into the corner (a star: a new song), and opened again with a tap</h3>"
                + _dance_frame("folded", _dance_view(4, fresh=("noah",), folded=True), height=300))
sections.append("<h3>3.9.6: the song card, dark, no music app yet (the apps on the card)</h3>"
                + _dance_frame("card-dark", _dance_view(4, app=""), cfg={"theme": "dark"}, dark=True,
                               then="dcDance.show('marisa');"))
sections.append("<h3>3.9.6: my song's card</h3>" + _dance_frame("mine", _dance_view(4), then="dcDance.show('me');"))
sections.append("<h3>3.9.6: Still this one? (my song's last day, 3.9.12)</h3>" + _dance_frame("ask", _dance_view(4, ask=True)))
sections.append("<h3>3.9.6: Still this one?, dark</h3>" + _dance_frame("ask-dark", _dance_view(4, ask=True), cfg={"theme": "dark"}, dark=True))
sections.append("<h3>3.9.6: the floor turned off: its line with Undo (3.9.12)</h3>"
                + _dance_frame("off", _dance_view(4), then=board.dance_off_js()))
_RESULTS = json.dumps({"q": "lantern", "error": False, "songs": [
    {"id": 1701, "t": "Lantern Hours", "a": "Mira Vale", "al": "Lantern Hours", "y": 2025},
    {"id": 1702, "t": "Lanterns on the Water", "a": "June Atlas", "al": "Small Weathers", "y": 2023},
    {"id": 1703, "t": "Lantern (Acoustic) <img src=x onerror=alert(1)>", "a": "Paper Harbor", "al": "Night Rounds", "y": 2024,
     "art": "javascript:alert(1)"}]})
_SEARCH = ("dcDance.search(); var q = document.querySelector('#dc-song .sq'); q.value = 'lantern'; "
           "q.dispatchEvent(new Event('input')); setTimeout(function () { dcSong.results(%s); "
           "document.querySelectorAll('#dc-song .sr button')[1].click(); }, 450);" % _RESULTS)
sections.append("<h3>3.9.6: the search sheet (a result picked; Use this, Take it off)</h3>" + _dance_frame("search", _dance_view(4), then=_SEARCH))
sections.append("<h3>3.9.6: the search sheet, dark</h3>" + _dance_frame("search-dark", _dance_view(4), cfg={"theme": "dark"}, dark=True, then=_SEARCH))
sections.append("<h3>3.9.6: Settings › Board, study soundtrack</h3>" + board.settings_html(
    dict(SET_VIEW, tab="board"), dict(SET_CFG, dance="lively", music_app="spotify")))

page = f"""<!doctype html><html><head><meta charset="utf-8">
<title>Due Crew board preview</title>
<style>
  body {{ margin: 0; padding: 24px 12px 60px; background: #f5f5f5;  /* Anki's canvas (26.x) */
         font-family: -apple-system, sans-serif; }}
  body.nightMode {{ background: #2c2c2c; color: #d7d7d7; }}
  /* Anki 26.x deck screen: every table gets a translucent glass fill */
  :root {{ --canvas-glass: rgba(255, 255, 255, 0.7); }}
  body.nightMode {{ --canvas-glass: rgba(255, 255, 255, 0.10); }}
  .fancy table {{ background: var(--canvas-glass); }}
  h3 {{ max-width: 640px; margin: 26px auto 4px; font-size: 13px;
        font-family: monospace; opacity: 0.6; }}
  /* Anki's Decks screen, as the board meets it (3.5.0): the page sits in
     a <center> and every button gets Anki's own look. A board part that
     leans on either shows it here, not first in someone's Anki. */
  center button {{ margin: 4px 6px; padding: 6px 14px; border-radius: 10px;
                   box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3); min-width: 60px; }}
  .bar {{ position: fixed; top: 8px; right: 12px; z-index: 99; display: flex; gap: 6px; }}
  .bar button {{ font-size: 12px; padding: 4px 10px; }}
</style></head><body class="fancy">
<div class="bar">
  <button onclick="document.body.classList.toggle('nightMode')">theme</button>
  <button onclick="eval(PROFILE_JS)">profile</button>
  <button onclick="eval(FLURRY_JS)">flurry</button>
  <button onclick="eval(CHEER_JS)">cheer</button>
  <button onclick="eval(MAGIC_HOW_JS)">magic</button>
  <button onclick="eval(STRANGER_JS)">stranger</button>
  <button onclick="eval(LUCK_JS)">luck</button>
  <button onclick="eval(SHEET_TEXT)">status</button>
  <button onclick="eval(SHEET_DANGER)">stop</button>
  <button onclick="eval(SHEET_DELETE)">delete</button>
  <button onclick="eval(SHEET_PICK)">deck</button>
  <button onclick="eval(SHEET_BEHIND)">behind</button>
  <button onclick="eval(JOY_FIN)">finished</button>
</div>
<center>{''.join(sections)}</center>
<script>
  function pycmd(cmd) {{ console.log('pycmd', cmd); return false; }}
  var PROFILE_JS = {json.dumps(profile_js)};
  var FLURRY_JS = {json.dumps(flurry)};
  var CHEER_JS = {json.dumps(cheer_js)};
  var MAGIC_HOW_JS = {json.dumps(magic_how_js)};
  var STRANGER_JS = {json.dumps(stranger_js)};
  var LUCK_JS = {json.dumps(luck_js)};
  var SHEET_TEXT = {json.dumps(sheet_text)};
  var SHEET_DANGER = {json.dumps(sheet_danger)};
  var SHEET_DELETE = {json.dumps(sheet_delete)};
  var SHEET_PICK = {json.dumps(sheet_pick)};
  var SHEET_BEHIND = {json.dumps(sheet_behind)};
  var JOY_FIN = {json.dumps(_JOY_FIN)};
</script>
</body></html>"""

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview.html")
with open(out, "w") as f:
    f.write(page)
print("wrote", out, len(page), "bytes")
