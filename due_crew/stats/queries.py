"""Revlog queries. Day bounds follow Anki's rollover hour (default 4 AM),
and only actual answers count (ease > 0) — manual scheduling operations like
Set Due Date write ease-0 revlog rows and must not inflate reviews or
streaks."""

import datetime
import time


_FRESH = {"key": None, "days": 0, "rows": {}}  # new_cards_by_day's widest window lately read


def first_answers(db, cards_sql):
    """{card id: the id (ms) of its first answer} for the cards `cards_sql`
    selects, over the whole log. 3.9.9: the same as `SELECT cid, min(id)
    FROM revlog WHERE ease > 0 AND cid IN (...) GROUP BY cid`, read the
    quick way: each card's first log row comes off the cid index alone
    (no row read), and only a card whose first row isn't an answer (a Set
    Due Date, a Forget: ease 0) is looked at again with the filter. The
    filtered read visits every row of the deck's log: 0.4 s on a 300,000
    row log where this takes 0.05 s, and it ran once a day on the main
    thread (Reviews ahead, its track record, Insights by start week)."""
    first = {int(c): int(t) for c, t in db.all(f"SELECT cid, min(id) FROM revlog WHERE cid IN ({cards_sql}) GROUP BY cid")}
    if not first:
        return first
    odd = [int(c) for c in db.list(f"SELECT cid FROM revlog WHERE ease = 0 AND id IN ({','.join(map(str, first.values()))})")]
    if odd:
        for c in odd:
            first.pop(c, None)
        ids = ",".join(map(str, odd))
        first.update({int(c): int(t) for c, t in db.all(
            f"SELECT cid, min(id) FROM revlog WHERE ease > 0 AND cid IN ({ids}) GROUP BY cid")})
    return first


def _midnight(day):
    """The first second of a date by this computer's clock (one that skips or repeats its midnight included)."""
    t = int(time.mktime(day.timetuple()))
    while datetime.date.fromtimestamp(t) < day:
        t += 900
    while datetime.date.fromtimestamp(t - 1) >= day:
        t -= 900
    return t


class StatsQueries:
    PER_CARD_DAYS = 31  # 3.9.1: new_cards_by_day over more days than this looks each card up once

    def __init__(self, col):
        self.col = col

    def _cutoff_s(self):
        return int(self.col.sched.day_cutoff)

    def _day_end_s(self, days_ago=0):
        """When the Anki day `days_ago` back ended, by the clock on the wall that day: the cutoff's own
        hour on that date. 3.10.4: counted back in dates, not 86400s, so the days on the far side of a
        clock change keep the bounds they had (they were an hour off, and a day studied only in that hour
        read as a day missed: a long streak cut short weeks after the clocks changed)."""
        cut = datetime.datetime.fromtimestamp(self._cutoff_s()) - datetime.timedelta(days=days_ago)
        return int(time.mktime(cut.timetuple()))

    def day_bounds_ms(self, days_ago=0):
        return self._day_end_s(days_ago + 1) * 1000, self._day_end_s(days_ago) * 1000

    def day_label(self, days_ago=0):
        """The Anki day `days_ago` before today, as a date: the day before
        the cutoff's date. Counted in dates, not 86400s, so a 23- or 25-hour
        day (DST) with rollover at midnight still names the right day."""
        cutoff = datetime.date.fromtimestamp(self._cutoff_s())
        return (cutoff - datetime.timedelta(days=days_ago + 1)).isoformat()

    def last_review_ms(self):
        """When my last review was, in ms (0: none): the newest row's id, read from the log's end.
        3.9.10: the studying dot shows by itself for an hour after it."""
        return int(self.col.db.scalar("SELECT id FROM revlog WHERE ease > 0 ORDER BY id DESC LIMIT 1") or 0)

    def reviews_for_day(self, days_ago=0):
        start, end = self.day_bounds_ms(days_ago)
        return self.col.db.scalar(
            "SELECT COUNT(*) FROM revlog WHERE id >= ? AND id < ? AND ease > 0",
            start, end) or 0

    def study_time_ms_for_day(self, days_ago=0):
        start, end = self.day_bounds_ms(days_ago)
        return self.col.db.scalar(
            "SELECT SUM(time) FROM revlog WHERE id >= ? AND id < ? AND ease > 0",
            start, end) or 0

    def study_time_ms_today(self):
        return self.study_time_ms_for_day(0)

    def accuracy_for_day(self, days_ago=0):
        """(correct, total) over learn/review/relearn answers; Again = incorrect."""
        start, end = self.day_bounds_ms(days_ago)
        row = self.col.db.first(
            "SELECT COUNT(CASE WHEN ease > 1 THEN 1 END), COUNT(*) FROM revlog "
            "WHERE id >= ? AND id < ? AND ease > 0 AND type IN (0, 1, 2)",
            start, end)
        if not row:
            return 0, 0
        return row[0] or 0, row[1] or 0

    def accuracy_today(self):
        return self.accuracy_for_day(0)

    def studied_days_ago(self, max_days=None):
        """Set of days-ago ints (0 = today) that have at least one answer,
        each answer's Anki day by that day's own clock (3.10.4). 3.11.8: a
        look per day for one answer inside it, off the log's own order; every
        answer's date was worked out before, half a second on a million."""
        cut = datetime.datetime.fromtimestamp(self._cutoff_s())
        today = (cut - datetime.timedelta(days=1)).date()
        start_ms = 0 if max_days is None else self._day_end_s(max_days) * 1000
        end_ms = self._cutoff_s() * 1000
        oldest = self.col.db.scalar("SELECT id FROM revlog WHERE ease > 0 AND id >= ? ORDER BY id LIMIT 1", start_ms)
        if not oldest:
            return set()
        off = cut.hour * 3600 + cut.minute * 60 + cut.second
        far = (today - datetime.date.fromtimestamp(int(oldest) // 1000 - off)).days
        out, begin = set(), end_ms
        spans = []
        for ago in range(0, far + 1):
            was, begin = begin, (_midnight(today - datetime.timedelta(days=ago)) + off) * 1000
            spans.append(f"({ago},{max(begin, start_ms)},{was})")
            if len(spans) == 1000 or ago == far:
                out.update(int(n) for n in self.col.db.list(
                    f"WITH d(n, a, b) AS (VALUES {','.join(spans)}) SELECT n FROM d WHERE EXISTS "
                    f"(SELECT 1 FROM revlog WHERE id >= d.a AND id < d.b AND ease > 0)"))
                spans = []
        return out

    def daily_totals(self, days, skip=0):
        """{day_label: (answers, time_ms, correct, graded)} for the last
        `days` days (the `skip` newest left out: the history import reads a
        year further back each time). One query; graded = learn/review/
        relearn answers, the ones retention is measured on."""
        cutoff = self._cutoff_s()
        start_ms = (cutoff - (days + skip) * 86400) * 1000
        rows = self.col.db.all(
            "SELECT CAST((? - id / 1000) / 86400 AS INTEGER), COUNT(*), SUM(time), "
            "COUNT(CASE WHEN ease > 1 AND type IN (0, 1, 2) THEN 1 END), "
            "COUNT(CASE WHEN type IN (0, 1, 2) THEN 1 END) "
            "FROM revlog WHERE ease > 0 AND id >= ? AND id < ? GROUP BY 1",
            cutoff - 1, start_ms, (cutoff - skip * 86400) * 1000)
        return {self.day_label(int(ago)): (int(n), int(t or 0), int(c or 0), int(g or 0))
                for ago, n, t, c, g in rows or []}

    def new_cards_by_day(self, days, skip=0):
        """3.9.8 (the energy review): a sync asked this three times (today, the
        week, my log's days), each its own pass over the log. A day's count
        doesn't depend on the window around it, so the widest window lately
        read (a week at least) answers the narrower ones while the day and
        the log's newest answer are the same."""
        if skip or days > self.PER_CARD_DAYS:
            return self._new_cards_by_day(days, skip)
        key = (id(self.col), self._cutoff_s(), self.col.db.scalar("SELECT max(id) FROM revlog"))
        if _FRESH["key"] != key or _FRESH["days"] < days:
            want = max(days, 8)
            _FRESH.update(key=key, days=want, rows=self._new_cards_by_day(want))
        labels = {self.day_label(i) for i in range(days)}
        return {k: v for k, v in _FRESH["rows"].items() if k in labels}

    def _new_cards_by_day(self, days, skip=0):
        """{day_label: n} for the last `days` days: cards whose first answer
        ever fell on that day. Each card counts once, on its first day; a
        card seen before is a review, even relearned. A short window has
        about one answer a card, so each answer checks revlog's card index
        for an earlier one (2.13). 3.9.1: a longer one (the log's first 120
        days, the history import's years) has many a card, so each card
        answered in it has its first answer read once, and counts when
        that's inside (LIMIT -1 keeps the inner select whole: read once a
        card, not once a mention). The same answer; a year of the import
        was 0.6 to 0.9 s at 1.1 million reviews, now 0.11 to 0.18 s."""
        cutoff = self._cutoff_s()
        start_ms = (cutoff - (days + skip) * 86400) * 1000
        end_ms = (cutoff - skip * 86400) * 1000
        if days <= self.PER_CARD_DAYS:
            rows = self.col.db.all(
                "SELECT CAST((? - r.id / 1000) / 86400 AS INTEGER), COUNT(DISTINCT r.cid) "
                "FROM revlog r WHERE r.ease > 0 AND r.id >= ? AND r.id < ? AND NOT EXISTS "
                "(SELECT 1 FROM revlog p WHERE p.cid = r.cid AND p.ease > 0 AND p.id < r.id) "
                "GROUP BY 1", cutoff - 1, start_ms, end_ms)
        else:
            rows = self.col.db.all(
                "SELECT CAST((? - a / 1000) / 86400 AS INTEGER), COUNT(*) FROM "
                "(SELECT (SELECT p.id FROM revlog p WHERE p.cid = w.cid AND p.ease > 0 ORDER BY p.id LIMIT 1) AS a "
                "FROM (SELECT DISTINCT cid FROM revlog WHERE ease > 0 AND id >= ? AND id < ?) w LIMIT -1) "
                "WHERE a >= ? GROUP BY 1", cutoff - 1, start_ms, end_ms, start_ms)
        return {self.day_label(int(ago)): int(n) for ago, n in rows or []}

    def first_seen(self, days):
        """{cid: days ago} for cards whose first answer ever fell in the last
        `days` days (0 = today). 3.2's plan card counts a plan's new cards
        by day from it."""
        cutoff = self._cutoff_s()
        start_ms = (cutoff - days * 86400) * 1000
        rows = self.col.db.all(
            "SELECT r.cid, CAST((? - MIN(r.id) / 1000) / 86400 AS INTEGER) FROM revlog r "
            "WHERE r.ease > 0 AND r.id >= ? AND r.id < ? AND NOT EXISTS "
            "(SELECT 1 FROM revlog p WHERE p.cid = r.cid AND p.ease > 0 AND p.id < ?) GROUP BY r.cid",
            cutoff - 1, start_ms, cutoff * 1000, start_ms)
        return {int(c): int(a) for c, a in rows or []}

    def pace(self, days=30):
        """(seconds a review, seconds a new card on its first day) over the
        last `days`: what turns cards into minutes. Typical values until
        there's enough to go on."""
        cutoff = self._cutoff_s()
        start_ms = (cutoff - days * 86400) * 1000
        rev = self.col.db.first(
            "SELECT SUM(time), COUNT(*) FROM revlog WHERE ease > 0 AND type IN (1, 2) AND id >= ?", start_ms)
        learn = self.col.db.first(
            "SELECT SUM(time), COUNT(DISTINCT cid) FROM revlog WHERE ease > 0 AND type = 0 AND id >= ?", start_ms)
        secs_review = (rev[0] / rev[1] / 1000) if rev and rev[1] and rev[1] >= 50 else 8.0
        secs_new = (learn[0] / learn[1] / 1000) if learn and learn[1] and learn[1] >= 20 else 30.0
        return max(2.0, min(60.0, secs_review)), max(5.0, min(300.0, secs_new))

    def answers_in_days(self, first, last):
        """Answers on the days `first` to `last - 1` ago, the span
        heatmap_counts(last) keeps once `first` days have settled: one count
        over an id range, to check a cache still holds."""
        cutoff = self._cutoff_s()
        return self.col.db.scalar(
            "SELECT COUNT(*) FROM revlog WHERE ease > 0 AND id >= ? AND id < ?",
            (cutoff - last * 86400) * 1000, (cutoff - first * 86400) * 1000) or 0

    def heatmap_counts(self, days=182):
        """{day_label: answer_count} for the last `days` days. One query."""
        cutoff = self._cutoff_s()
        start_ms = (cutoff - days * 86400) * 1000
        rows = self.col.db.all(
            "SELECT CAST((? - id / 1000) / 86400 AS INTEGER), COUNT(*) "
            "FROM revlog WHERE ease > 0 AND id >= ? AND id < ? "
            "GROUP BY 1", cutoff - 1, start_ms, cutoff * 1000)
        return {self.day_label(int(ago)): int(n) for ago, n in rows or []}
