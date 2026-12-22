"""3.11.8: Past you, a row under mine on the Crew tab: the same day a month or a year ago, the same
distance from my last exam, or in my first week. Company, not a contest: it never moves, is never sorted,
and nothing says who did more. A day I took off says so.

From my own review log, read as the board is drawn (one short range of days by the log's own key) and
never sent. This computer's `past_you`: a time of WHEN, "off", or "auto" (the default: on by itself while
nobody has joined my crew yet, gone once someone has).

Pure but for `row`, which reads the log it's handed."""
import datetime

from .words import later as _later

WHEN = ("month", "year", "block", "first")
NAMES = {"month": _later("You, a month ago"), "year": _later("You, a year ago"),
         "block": _later("You, last block"), "first": _later("You, in your first week")}
CHOICES = ("auto", "off") + WHEN
AUTO = ("year", "month", "first")  # by itself: the furthest back there's a log for


def _day(text):
    try:
        return datetime.date.fromisoformat(str(text or ""))
    except ValueError:
        return None


def _months_back(day, n):
    """The same date n months before, or that month's last day."""
    y, m = divmod(day.year * 12 + day.month - 1 - n, 12)
    last = (datetime.date(y + (m == 11), (m + 1) % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return datetime.date(y, m + 1, min(day.day, last))


def days(today, first, exam="", exam_last=""):
    """{when: the day then} for the times my log reaches. today, first (my log's first day): dates.
    "block": as many days before my last exam as today is before this one, so both have to be set.
    "first": the same weekday in my first seven days, once they're behind me."""
    if first is None or first >= today:
        return {}
    out = {"month": _months_back(today, 1), "year": _months_back(today, 12)}
    now, last = _day(exam), _day(exam_last)
    if now and last and today <= now and last < today:
        out["block"] = last - (now - today)
    out["first"] = first + datetime.timedelta(days=(today - first).days % 7)
    return {k: d for k, d in out.items() if first <= d < today}


def pick(choice, have, alone):
    """The time to draw, or None: what was chosen if the log reaches it; by itself only while I'm the whole crew."""
    if choice in WHEN:
        return choice if choice in have else None
    if choice == "off" or not alone:
        return None
    return next((k for k in AUTO if k in have), None)


def first_day(q):
    """My log's first day, a date, or None."""
    ms = q.col.db.scalar("SELECT id FROM revlog WHERE ease > 0 ORDER BY id LIMIT 1")
    if not ms:
        return None
    cut = datetime.datetime.fromtimestamp(q._cutoff_s())
    clock = datetime.timedelta(hours=cut.hour, minutes=cut.minute, seconds=cut.second)
    return (datetime.datetime.fromtimestamp(int(ms) / 1000) - clock).date()


def known(q, cfg):
    """{when: day} for this log and these exams, today being the log's own day."""
    return days(_day(q.day_label(0)), first_day(q), cfg.get("exam_date"), cfg.get("exam_last"))


def row(q, cfg, period, alone):
    """What the row draws: {when, day, week, reviews, time_ms, retention}, reviews 0 on a day (or a week so far)
    taken off; None for no row. In the week, the days then that match this week's so far."""
    if cfg.get("show_up") or period not in ("today", "week") or cfg.get("past_you") == "off":
        return None
    have = known(q, cfg)
    when = pick(cfg.get("past_you"), have, alone)
    if when is None:
        return None
    today, then = _day(q.day_label(0)), have[when]
    ago = (today - then).days
    span = today.weekday() + 1 if period == "week" else 1
    lo, hi = q.day_bounds_ms(ago + span - 1)[0], q.day_bounds_ms(ago)[1]
    n, ms, right, graded = q.col.db.first(
        "SELECT COUNT(*), SUM(time), COUNT(CASE WHEN ease > 1 AND type IN (0, 1, 2) THEN 1 END), "
        "COUNT(CASE WHEN type IN (0, 1, 2) THEN 1 END) FROM revlog WHERE id >= ? AND id < ? AND ease > 0", lo, hi)
    return {"when": when, "day": then.isoformat(), "week": period == "week", "reviews": int(n or 0), "time_ms": int(ms or 0),
            "retention": 100 * right / graded if graded else None}
