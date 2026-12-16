"""Exam readiness (3.11.8): Insights' exam box as three counts and what to do about them. Mine alone, never sent.

Pure. The cards an exam covers (team_flow's aim: my own exam's scope, or a plan's event's sets) are each one of:

- on track: started, and Anki shows it again before the day or has it at my target or better on the day;
- slipping: started, not shown again before the day, and under my target by then (FSRS's memory numbers:
  Insights' `hero`, as it always was);
- not seen: never answered.

Without FSRS nothing says how a card will stand on the day: started and not seen are all there is to say, and
the view says so (`checked` False). It never works out a score.
"""

import datetime
import math

TOPICS = 3       # rows under the box, the weakest first
TOPIC_MIN = 20   # a topic shows with this many of the exam's cards in it
PACE_DAYS = 28   # new cards a day, from this many days of my own log


def counts(started, slip, unseen, checked=True):
    """{of, solid, slip, unseen, checked}: started and unseen are how many; slip, the slipping ones among the
    started (none said without FSRS)."""
    started, unseen = max(0, int(started)), max(0, int(unseen))
    slip = min(started, max(0, int(slip))) if checked else 0
    return {"of": started + unseen, "solid": started - slip, "slip": slip, "unseen": unseen, "checked": bool(checked)}


def seen_by(unseen, started_lately, today, day, days=PACE_DAYS):
    """When the not-seen cards are all seen at my own pace (the cards I started in the last `days`):
    {"pace": new a day, "by": the day, "late": how many are still not seen on the exam's day}; {} when I've
    started none lately or there's nothing left."""
    unseen = int(unseen)
    pace = float(started_lately) / max(1, int(days))
    if unseen <= 0 or pace <= 0:
        return {}
    try:
        t0, t1 = datetime.date.fromisoformat(str(today)), datetime.date.fromisoformat(str(day))
    except ValueError:
        return {}
    need = int(math.ceil(unseen / pace))
    left = max(0, (t1 - t0).days)
    by = t0 + datetime.timedelta(days=min(need, 3650))
    return {"pace": round(pace, 1), "by": by.isoformat(), "late": max(0, int(math.ceil(unseen - pace * left)))}


def minutes(n, ms):
    """About how long n cards take at my seconds a card (ms an answer, from my log); 0 when unknown."""
    return int(round(int(n) * float(ms or 0) / 60000.0))


def topics(tiles, solid, slip, unseen, rows=TOPICS, min_n=TOPIC_MIN):
    """The exam's cards by the map's own tiles, the weakest first: [{name, n, solid, slip, unseen, cids}], cids
    the slipping ones (their Study). tiles: [{"name", "cids"}]. A topic with nothing slipping or unseen isn't
    listed, nor one with fewer than min_n of the exam's cards."""
    solid, slip, unseen = set(solid), set(slip), set(unseen)
    out = []
    for t in tiles or []:
        cids = set(t.get("cids") or ())
        a, b, c = len(cids & solid), cids & slip, len(cids & unseen)
        n = a + len(b) + c
        if n < min_n or not (b or c):
            continue
        out.append({"name": str(t.get("name") or ""), "n": n, "solid": a, "slip": len(b), "unseen": c, "cids": sorted(b)})
    out.sort(key=lambda r: (r["solid"] / float(r["n"]), -r["n"], r["name"].lower()))
    return out[:max(0, int(rows))]
