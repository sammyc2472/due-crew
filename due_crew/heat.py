"""3.11.5: the heat map. My reviews by day as a year of squares (this year, or the last 365
days) with the days ahead in grey (cards due); a day opens its cards in Browse. Under it, to
pull down: a strip each for me and the crewmates who share theirs, the last hundred days: who
showed up, when. No amounts, no order by them.

The idea is the Review Heatmap add-on's (Glutanimate, AGPL-3.0), a calendar of squares for a
year of reviews with the days ahead; this is drawn from nothing of its code. A crew in it is
ours.

Pure: my counts (my review log, read by the glue), the cards due ahead (my collection; never
sent), and the crew's days as the server hands them, a shade a day (never a count). A panel
under the deck list, off till Look turns it on; this computer's (`heat_map`, `heat_mode`,
`heat_crew`).
"""
import datetime

LEVELS = ((1, 1), (10, 2), (50, 3), (150, 4))    # a day's answers as its shade: board.windows.HEAT_LEVELS, the Worker's
DUE_LEVELS = ((1, 1), (60, 2), (160, 3))         # the days ahead, in grey
MODES = ("year", "365")
AHEAD_WEEKS = 4      # the last 365 days, and this much ahead
CREW_DAYS = 100
CREW_MAX = 20


def level(n, steps=LEVELS):
    out = 0
    for start, lvl in steps:
        if n >= start:
            out = lvl
    return out


def span(today, mode, back=0):
    """(first, last) day drawn, `back` years ago: that calendar year, or 364 days up to today (and four weeks
    ahead) or up to the same day those years before."""
    back = max(0, int(back or 0))
    if mode == "year":
        return datetime.date(today.year - back, 1, 1), datetime.date(today.year - back, 12, 31)
    end = today - datetime.timedelta(days=364 * back)
    return end - datetime.timedelta(days=363), end + datetime.timedelta(days=7 * AHEAD_WEEKS if not back else 0)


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


def view(today_iso, counts, due, mode, crew=None, names=None, opened=False, back=0):
    """The panel's view. counts: {iso day: my answers}, every day I have; due: {days ahead (1…): cards due};
    crew: clean_crew's; names: [(uid, name)] in the board's order (mine not in it); back: years ago."""
    today = datetime.date.fromisoformat(today_iso)
    mode = mode if mode in MODES else "365"
    studied = set()
    for iso, n in counts.items():
        try:
            if int(n) > 0:
                studied.add(datetime.date.fromisoformat(iso))
        except (TypeError, ValueError):
            continue
    began = min(studied) if studied else today
    far = (today.year - began.year) if mode == "year" else max(0, (today - began).days // 364)
    back = max(0, min(int(back or 0), far))
    first, last = span(today, mode, back)
    start = first - datetime.timedelta(days=first.weekday())  # the column's Monday
    weeks = ((last - start).days) // 7 + 1
    cells, months = [], []
    for i in range(weeks * 7):
        d = start + datetime.timedelta(days=i)
        if d < first or d > last:
            cells.append(None)
            continue
        if d.day == 1 or d == first:
            col = i // 7
            if months and col - months[-1][0] < 3:
                months.pop()  # a part of a month at the edge: its name gives way to the next
            months.append((col, d.month))
        iso, off = d.isoformat(), (d - today).days
        if off > 0:
            n = int(due.get(off) or 0)
            cells.append({"day": iso, "n": n, "l": level(n, DUE_LEVELS), "k": "due"})
        else:
            n = int(counts.get(iso) or 0)
            cells.append({"day": iso, "n": n, "l": level(n), "k": "today" if off == 0 else "past"})
    # what's shown, from my first day to today: how much a day I studied, and how many of its days I did
    lo, hi = max(first, began), min(last, today)
    shown = [d for d in studied if lo <= d <= hi]
    total = sum(int(counts.get(d.isoformat()) or 0) for d in shown)
    span_days = (hi - lo).days + 1
    cur, best = runs(studied, today)
    crew, rows = crew or {}, []
    sharing = [(uid, name) for uid, name in (names or []) if uid in crew][:CREW_MAX]
    days = [today - datetime.timedelta(days=CREW_DAYS - 1 - i) for i in range(CREW_DAYS)]
    rows.append({"name": "", "you": True, "cells": [level(int(counts.get(d.isoformat()) or 0)) for d in days]})
    for uid, name in sharing:
        rows.append({"name": str(name or "?"), "you": False, "cells": [int(crew[uid].get(d.isoformat()) or 0) for d in days]})
    return {"mode": mode, "weeks": weeks, "cells": cells, "months": months, "today": today_iso,
            "first": first.isoformat(), "last": min(last, today).isoformat() if back else last.isoformat(),
            "year": first.year if mode == "year" else None, "back": back, "older": back < far, "newer": back > 0,
            "avg": round(total / len(shown)) if shown else 0, "pct": round(100 * len(shown) / span_days) if span_days > 0 else 0,
            "streak": cur, "best": best, "rows": rows, "crew": len(sharing), "open": bool(opened) and bool(sharing)}


def search(today_iso, day_iso):
    """Anki's search for a day's cards: the ones answered that day, or due on it. None for a day too far back
    (Anki's own limit, 365) or not a day."""
    try:
        off = (datetime.date.fromisoformat(str(day_iso)) - datetime.date.fromisoformat(today_iso)).days
    except ValueError:
        return None
    if off > 0:
        return f"prop:due={off}" if off <= 400 else None
    return f"prop:rated={off}" if off >= -365 else ""  # "": further back than Anki's search goes: by its cards' ids
