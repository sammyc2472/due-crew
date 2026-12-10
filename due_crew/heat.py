"""3.11.5: the heat map. My reviews by day as a year of squares (this year, or the last 365
days) with the days ahead in grey (cards due); a day opens its cards in Browse. Under it, to
pull down: a strip each for me and the crewmates who share theirs, the last hundred days: who
showed up, when. No amounts, no order by them.

The idea is the Review Heatmap add-on's (Glutanimate, AGPL-3.0), a calendar of squares for a
year of reviews with the days ahead; this is drawn from nothing of its code. A crew in it is
ours.

Pure: my counts (my review log, read by the glue), the cards due ahead (my collection; never
sent), and the crew's days as the server hands them, a shade a day (never a count). A panel
under the deck list, off till Look turns it on; this computer's (`heat_map`, `heat_by`,
`heat_crew`).
"""
import datetime

LEVELS = ((1, 1), (10, 2), (50, 3), (150, 4))    # a day's answers as its shade: board.windows.HEAT_LEVELS, the Worker's
DUE_LEVELS = ((1, 1), (60, 2), (160, 3))         # the days ahead, in grey
TIME_LEVELS = ((1, 1), (600, 2), (1800, 3), (3600, 4))  # shaded by time: seconds studied (any, ten minutes, half an hour, an hour)
BY = ("count", "time")
MODES = ("now",)   # around today: four months behind, this one, four ahead (a calendar year was a choice for a day: it read worse)
NOW_BACK, NOW_AHEAD = 4, 4
AHEAD_DAYS = 400         # how far ahead the glue reads what is due
CREW_DAYS = 100
CREW_MAX = 20
CREW_KEEP = 130      # days of the crew's that are kept (the Worker's HEAT_DAYS): the strips' hundred and a little


FLOORS = {"count": 20, "time": 600, "due": 20}  # a full shade is never less than this: answers, seconds studied, cards due


def shade(n, top):
    """A square's shade, 0 to 100, against `top`, the most of what's shown: nothing is none, any is seen (20),
    and it deepens with the amount all the way up, so two days that differ look different (300 against 900
    is 61 against 100; four steps called both of them the darkest)."""
    if n <= 0 or top <= 0:
        return 0
    return round(20 + 80 * min(1.0, n / top) ** 0.6)


def top_of(values, floor):
    """The most of what's shown, for the shades: its highest day, but for one freak day (a day over twice the
    next is held to that), and never under `floor`."""
    vals = sorted((int(v) for v in values if int(v) > 0), reverse=True)
    if not vals:
        return floor
    top = vals[0] if len(vals) < 2 or vals[0] <= 2 * vals[1] else 2 * vals[1]
    return max(floor, top)


def level(n, steps=LEVELS):
    out = 0
    for start, lvl in steps:
        if n >= start:
            out = lvl
    return out


def months_of(today, mode=None, back=0):
    """[(year, month)] drawn, `back` steps ago (a step is the whole view; ahead when it's negative): the nine
    months round this one."""
    n = NOW_BACK + NOW_AHEAD + 1
    at = today.year * 12 + (today.month - 1) - int(back or 0) * n
    return [(y, m + 1) for y, m in (divmod(at + k, 12) for k in range(-NOW_BACK, NOW_AHEAD + 1))]


def _month_days(year, month):
    d = datetime.date(year, month, 1)
    while d.month == month:
        yield d
        d += datetime.timedelta(days=1)


def runs(days, today):
    """(current, longest) days in a row. days: the set of dates studied; today not started yet doesn't break it."""
    best = n = 0
    prev = None
    for d in sorted(days):
        n = n + 1 if prev is not None and (d - prev).days == 1 else 1
        best = max(best, n)
        prev = d
    d = today if today in days else today - datetime.timedelta(days=1)
    cur = 0
    while d in days:
        cur += 1
        d -= datetime.timedelta(days=1)
    return cur, best


def clean_crew(v):
    """What the server said of the crew's days, kept only as it should be: {uid: {iso day: 1 to 4}}."""
    out = {}
    if not isinstance(v, dict):
        return out
    for uid, days in list(v.items())[:200]:
        if not isinstance(uid, str) or not isinstance(days, dict):
            continue
        keep = {}
        for day, lvl in list(days.items())[:400]:
            if isinstance(day, str) and len(day) == 10 and isinstance(lvl, int) and not isinstance(lvl, bool) and 1 <= lvl <= 4:
                keep[day] = lvl
        out[uid] = keep
    return out


def view(today_iso, counts, due, mode, crew=None, names=None, opened=False, back=0, times=None, by="count", deck=None,
         today_with=None):
    """The panel's view. counts: {iso day: my answers}, every day I have; due: {days ahead (1…): cards due};
    crew: clean_crew's; names: [(uid, name)] in the board's order (mine not in it); back: years ago; times:
    {iso day: seconds studied}, by: what a square's shade says; deck: a deck's own map (its name): what's
    shown only, no way back, no crew; today_with: the crewmates who studied today (names, from the board)."""
    today = datetime.date.fromisoformat(today_iso)
    mode = "now"
    times, by = times or {}, by if by in BY else "count"
    studied = set()
    for iso, n in counts.items():
        try:
            if int(n) > 0:
                studied.add(datetime.date.fromisoformat(iso))
        except (TypeError, ValueError):
            continue
    began = min(studied) if studied else today
    step = NOW_BACK + NOW_AHEAD + 1
    gone = (today.year * 12 + today.month) - (began.year * 12 + began.month) - NOW_BACK  # steps back till the view holds my first month
    far = max(0, -(-gone // step))
    y0, m0 = months_of(today, mode, 0)[-1]
    ends = (datetime.date(y0 + m0 // 12, m0 % 12 + 1, 1) - today).days  # the first day past the view with nothing back
    near = -1 if any(ends <= int(k) <= AHEAD_DAYS for k in due) else 0              # a step ahead, while something is due past it
    back = 0 if deck is not None else max(near, min(int(back or 0), far))
    shown_months = months_of(today, mode, back)
    first = datetime.date(shown_months[0][0], shown_months[0][1], 1)
    cells, blocks = [], []   # cells: column by column, seven to a column; a month is a block, a gap between two
    for k, (y, m) in enumerate(shown_months):
        if k:
            cells.extend(["gap"] * 7)
        cols = 0
        for d in _month_days(y, m):
            if d.day == 1:
                cells.extend([None] * d.weekday())
                cols = 1
            elif d.weekday() == 0:
                cols += 1
            iso, off = d.isoformat(), (d - today).days
            if off > 0:
                n = int(due.get(off) or 0)
                cells.append({"day": iso, "n": n, "l": level(n, DUE_LEVELS), "k": "due"})
            else:
                n, secs = int(counts.get(iso) or 0), int(times.get(iso) or 0)
                cells.append({"day": iso, "n": n, "s": secs, "l": (max(level(secs, TIME_LEVELS), 1 if n else 0) if by == "time" else level(n)),
                              "k": "today" if off == 0 else "past"})
            last = d
        cells.extend([None] * (6 - last.weekday()))
        blocks.append({"cols": cols, "month": m, "year": y})
    weeks = sum(b["cols"] for b in blocks)
    # the shades, against the most of what's shown: my days by one measure, the days ahead by their own
    mine_cells = [c for c in cells if isinstance(c, dict) and c["k"] != "due"]
    due_cells = [c for c in cells if isinstance(c, dict) and c["k"] == "due"]
    key = "s" if by == "time" else "n"
    top = top_of((c.get(key) or 0 for c in mine_cells), FLOORS["time" if by == "time" else "count"])
    top_due = top_of((c["n"] for c in due_cells), FLOORS["due"])
    for c in mine_cells:
        c["p"] = max(shade(c.get(key) or 0, top), 20 if c["n"] else 0)
    for c in due_cells:
        c["p"] = shade(c["n"], top_due)
    # what's shown, from my first day to today: how much a day I studied, and how many of its days I did
    lo, hi = max(first, began), min(last, today)
    shown = [d for d in studied if lo <= d <= hi]
    total = sum(int(counts.get(d.isoformat()) or 0) for d in shown)
    secs = sum(int(times.get(d.isoformat()) or 0) for d in shown)
    span_days = (hi - lo).days + 1
    cur, best = runs(studied, today)
    crew, rows = crew or {}, []
    sharing = [(uid, name) for uid, name in (names or []) if uid in crew][:CREW_MAX] if deck is None else []
    days = [today - datetime.timedelta(days=CREW_DAYS - 1 - i) for i in range(CREW_DAYS)]
    rows.append({"name": "", "you": True, "cells": [level(int(counts.get(d.isoformat()) or 0)) for d in days]})
    for uid, name in sharing:
        rows.append({"name": str(name or "?"), "you": False, "uid": str(uid), "cells": [int(crew[uid].get(d.isoformat()) or 0) for d in days]})
    # my run of days in a row shared with one crewmate: the longest running now, and the best there is
    # (of the days the server keeps of theirs); never one person set against another, each is a pair with me
    duet = {"cur": None, "best": None}
    for uid, name in sharing:
        both = {d for d in studied if crew[uid].get(d.isoformat())}
        c2, b2 = runs(both, today)
        if c2 > 1 and (duet["cur"] is None or c2 > duet["cur"][1]):
            duet["cur"] = (str(name or "?"), c2)
        if b2 > 1 and (duet["best"] is None or b2 > duet["best"][1]):
            duet["best"] = (str(name or "?"), b2)
    return {"with": [str(n) for n in (today_with or [])] if deck is None else [], "me_today": today in studied, "duet": duet,
            "mode": mode, "weeks": weeks, "cells": cells, "blocks": blocks, "today": today_iso,
            "first": first.isoformat(), "last": last.isoformat(),
            "back": back, "older": deck is None and back < far,
            "newer": deck is None and back > near,
            "by": by, "deck": deck, "arrows": deck is None, "avg_secs": round(secs / len(shown)) if shown else 0,
            "avg": round(total / len(shown)) if shown else 0, "pct": round(100 * len(shown) / span_days) if span_days > 0 else 0,
            "streak": cur, "best": best, "rows": rows, "row_days": [d.isoformat() for d in days], "crew": len(sharing), "open": bool(opened) and bool(sharing)}


def search(today_iso, day_iso):
    """Anki's search for a day's cards: the ones answered that day, or due on it. None for a day too far back
    (Anki's own limit, 365) or not a day."""
    try:
        off = (datetime.date.fromisoformat(str(day_iso)) - datetime.date.fromisoformat(today_iso)).days
    except ValueError:
        return None
    if off > 0:
        return f"prop:due={off}" if off <= AHEAD_DAYS else None
    return f"prop:rated={off}" if off >= -365 else ""  # "": further back than Anki's search goes: by its cards' ids
