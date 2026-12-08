"""3.11.5 The Test tab: know a share of a test's cards by its day. Pure: the settings, the forecast, the days'
plan and the tab's view. `examday_flow` is its glue.

For a school test coming soon (a block exam, a quiz), not the big one months off: Anki's own schedule is the answer
to that. So the tab is there only from SOON days before my exam date (Settings › You), and Later hides it till
closer or for this test. What's on it is a basket kept as rules, read again each time: the cards I started since my
last exam, decks, topics (tags), marks (note guids, the one list), less what I left out. Each started card has a
memory (FSRS's, read here), so its chance on the day is arithmetic. The cards I'd forget by then (overdue now, or
due after the day and under my target on it) are studied in one filtered deck that reschedules by my answers: the
overdue today, the rest as late as fits under a limit of cards a day, the fragile nearest the day. Anki credits an
early review by the real gap (checked on its own engine), and an unanswered card goes home as it was. Mine alone,
never sent; kept per profile in plans.json's `exam`.
"""

from . import team as _T
from .words import t

TARGET_MIN, TARGET_MAX, TARGET = 80, 97, 90
SOON = 30  # days: the tab is there from this close to the day
LATERS = (14, 7, 0)  # Later: hide it till this many days before (0: not for this test)
FLOOR = 0.75  # on average: no card is left under this on the day
CEILINGS = (25, 50, 100, 200, 0)  # cards a day brought forward (0: no limit). Cards, as Anki's own limits are: nothing estimated
CEILING = 50
SECS = 12.0  # a card's answer, till my own average is known
LEAD = 4  # a new card needs this many days before the day to count
NEW_AT = 0.85  # a card started in time, on the day (a guess, said as one)
MARKS_MAX = 2000
RULES_MAX = 40
FRAGILE, MIDDLING = 4.0, 15.0  # a memory's stability in days: under the first, fragile; under the second, middling
WINDOWS = (2, 5, 8)  # how far before the day each kind may be reviewed: fragile, middling, solid
TRUST_KEEP = 6
# FSRS's growth of a memory on a right answer (its default settings: the shape is right, a person's own differ a
# little; the record of what was said against what happened corrects the rest)
_W8, _W9, _W10 = 1.54575, 0.1192, 1.01925


def grow(s, d, r):
    """A memory's stability after a right answer given at recall r (difficulty d, 1-10)."""
    import math
    s, d = max(float(s), 0.1), min(10.0, max(1.0, float(d or 5.0)))
    return s * (1.0 + math.exp(_W8) * (11.0 - d) * s ** -_W9 * (math.exp(_W10 * (1.0 - r)) - 1.0))


def after(ago, s, d, at, k, decay=None, dr=0.9):
    """A card's chance on the day (k days off) if it's reviewed `at` days from now: right, its memory grows;
    wrong, it's relearned and comes back at about my everyday setting."""
    r = _T.recall(ago + at, s, decay)
    return r * _T.recall(k - at, grow(s, d, r), decay) + (1.0 - r) * dr


def clean(st):
    """plans.json's `exam` as it can be used: {target, every, ceiling, eve, basket: {since, decks, tags,
    marks, out, out_tags}, trust, said}."""
    st = st if isinstance(st, dict) else {}
    b = st.get("basket") if isinstance(st.get("basket"), dict) else {}
    ints = lambda xs: [int(x) for x in (xs if isinstance(xs, list) else []) if str(x).lstrip("-").isdigit()][:RULES_MAX]  # noqa: E731
    strs = lambda xs, n, cap: [str(x)[:n] for x in (xs if isinstance(xs, list) else []) if isinstance(x, str) and x][:cap]  # noqa: E731
    target = st.get("target")
    ceiling = st.get("ceiling")
    return {"target": min(TARGET_MAX, max(TARGET_MIN, target)) if isinstance(target, int) and not isinstance(target, bool) else TARGET,
            "every": bool(st.get("every")), "eve": bool(st.get("eve")),
            "ceiling": ceiling if ceiling in CEILINGS else CEILING,
            "basket": {"since": b.get("since") is not False, "decks": ints(b.get("decks")), "tags": strs(b.get("tags"), 200, RULES_MAX),
                       "marks": strs(b.get("marks"), 64, MARKS_MAX), "out": strs(b.get("out"), 64, MARKS_MAX),
                       "out_tags": strs(b.get("out_tags"), 200, RULES_MAX)},
            "later": st.get("later") if isinstance(st.get("later"), dict) else None,
            "trust": [x for x in (st.get("trust") if isinstance(st.get("trust"), list) else []) if isinstance(x, dict)][-TRUST_KEEP:],
            "said": st.get("said") if isinstance(st.get("said"), dict) else None}


def lean(trust):
    """How far the forecast has run over what happened, in points (0 with no record): taken off what's said."""
    gaps = [float(x.get("said", 0)) - float(x.get("got", 0)) for x in trust or [] if int(x.get("n") or 0) >= 20]
    return max(-3.0, min(8.0, sum(gaps) / len(gaps))) if gaps else 0.0


def kind(s):
    return 0 if s < FRAGILE else 1 if s < MIDDLING else 2


def forecast(cards, k, st, secs=SECS, dr=0.9):
    """The day's forecast and the days' plan. cards: [{cid, state, s, d, ago, due, decay}], state "new" (not
    started), "off" (suspended, buried, a leech: counted out), "none" (started, no memory yet) or "ok"; ago:
    days since its last review; due: days until Anki shows it (under 0: overdue). k: days to the exam, the day
    itself not counted. Returns {n, now, reach, mix, picked, plan: [[cid] per day], unplaced, new_per_day, new_by,
    cap, minutes}: now, the average as things stand (overdue left, unseen unknown); reach, with today's part done
    each day (overdue cleared, the picked brought forward, new cards started in time)."""
    target = st["target"] / 100.0
    k = max(int(k), 0)
    mix = {"ontrack": 0, "coming": 0, "forward": 0, "overdue": 0, "new": 0, "off": 0, "none": 0}
    now, reach, cands, n, late = [], [], [], 0, []
    for c in cards:
        state = c.get("state")
        if state == "off":
            mix["off"] += 1
            continue
        n += 1
        if state == "new":
            mix["new"] += 1
            now.append(0.0)
            reach.append(NEW_AT if k > LEAD else 0.0)
            continue
        if state != "ok":
            mix["none"] += 1
            now.append(dr)
            reach.append(dr)
            continue
        s, d, ago, due, decay = c["s"], c.get("d") or 5.0, max(int(c.get("ago") or 0), 0), int(c.get("due") or 0), c.get("decay")
        alone = _T.recall(ago + k, s, decay)
        if due < 0:
            mix["overdue"] += 1
            late.append(c["cid"])
            now.append(alone)
            reach.append(after(ago, s, d, 0, k, decay, dr) if k else alone)
        elif due < k:
            mix["coming"] += 1
            r = after(ago, s, d, due, k, decay, dr)
            now.append(r)
            reach.append(r)
        else:
            now.append(alone)
            reach.append(alone)
            if alone < target or alone < FLOOR:
                cands.append((alone, len(reach) - 1, c))
            else:
                mix["ontrack"] += 1
    # which of them: every card under the target, or the weakest until the average is there (and none under the floor)
    cands.sort(key=lambda x: x[0])
    days = [i for i in range(k) if not (st.get("eve") and i == k - 1 and k > 1)]
    cap = int(st["ceiling"]) or 10 ** 9
    plan, load = [[] for _ in range(k)], [0] * k
    picked, unplaced = 0, 0
    total = sum(reach)
    for alone, at, c in cands:
        need = st.get("every") or alone < FLOOR or (n and total / n < target)
        if not need or not days:
            mix["ontrack"] += 1
            continue
        w = WINDOWS[kind(c["s"])]
        # as late as fits: the day in its window (from the last one back) with the least on it; then earlier
        win = [i for i in days if i >= k - w] or days[-1:]
        open_ = [i for i in win if load[i] < cap] or [i for i in reversed(days) if load[i] < cap][:1]
        mix["forward"] += 1
        if not open_:
            unplaced += 1
            continue
        day = min(open_, key=lambda i: (load[i], -i))
        plan[day].append(c["cid"])
        load[day] += 1
        picked += 1
        got = after(max(int(c.get("ago") or 0), 0), c["s"], c.get("d") or 5.0, day, k, c.get("decay"), dr)
        total += got - reach[at]
        reach[at] = got
    new_days = max(k - LEAD, 0)
    return {"n": n, "now": (sum(now) / n) if n else 0.0, "reach": (total / n) if n else 0.0, "mix": mix, "picked": picked,
            "plan": plan, "unplaced": unplaced, "cap": cap, "late": late,
            "new_per_day": -(-mix["new"] // new_days) if mix["new"] and new_days else 0, "new_days": new_days,
            "minutes": [int(round(x * float(secs) / 60.0)) for x in load]}


def pct(x, lean_by=0.0):
    return int(round(max(0.0, min(1.0, x)) * 100 - lean_by))


def shown(st, day, k):
    """Whether the tab is there: a test within SOON days, not hidden by Later for now or for this test."""
    if not day or not 0 < int(k) <= SOON:
        return False
    later = st.get("later") or {}
    if later.get("day") == day:
        until = later.get("until")
        return until in LATERS and until != 0 and int(k) <= until
    return True


def tab_view(f, st, day, k, when="", fsrs=True, rows=()):
    """What the Test tab is told to draw (views.TEST). f: forecast()'s, or None (FSRS off, or nothing on it)."""
    out = {"day": str(day), "in": int(k), "label": t("Test · {n}d", n=int(k)), "when": str(when), "fsrs": bool(fsrs), "empty": not f,
           "target": st["target"], "every": st["every"], "eve": st["eve"], "ceiling": st["ceiling"], "rows": list(rows)}
    if not fsrs or not f:
        return out
    by, m = lean(st.get("trust")), f["mix"]
    study = len(f["late"]) + (len(f["plan"][0]) if f["plan"] else 0)
    out.update(n=f["n"], now=pct(f["now"], by), reach=pct(f["reach"], by), fine=m["ontrack"] + m["coming"] + m["none"],
               forget=m["forward"] + m["overdue"], new=m["new"], new_per_day=f["new_per_day"], study=study,
               fit=f["picked"], unfit=f["unplaced"], first=next((i for i, d in enumerate(f["plan"]) if d), 0))
    out["there"] = out["now"] >= st["target"] and not out["forget"]
    return out


def tag_match(tags, rules):
    """A note's tags (as Anki keeps them, space-separated) against topic rules: a rule is a tag or one above it."""
    have = [x.lower() for x in str(tags or "").split()]
    for r in rules:
        r = r.lower()
        if any(x == r or x.startswith(r + "::") for x in have):
            return True
    return False
