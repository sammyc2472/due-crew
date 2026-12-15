"""3.11.6, Finish line: when I finish the cards I choose, and what each day
costs until then. Mine alone: worked out in my Anki, never sent.

Reviews ahead (ahead.py) counts the next six weeks from my own log. This
carries the same counting as far as the last new card:
  1. the cards I've started go on by my habits at their interval
     (ahead.existing, run to the horizon);
  2. a card I start follows my own six-week curve, then joins the first
     (unit(): at six weeks it has an interval of its own and goes on by
     the same habits);
  3. new cards arrive at a pace, on the weekdays I really study, in my
     own proportions (ahead.pace's shape, scaled to the pace asked for),
     until the cards I chose run out.
A day's answers times my seconds an answer are its minutes.

What finishing means is the person's: which cards (scope, blocks, high
yield), and when a card is done (seen once, or mature: three weeks between
reviews). The date is an answer, never a setting.

Pure: numbers in, numbers out. Days are offsets from today (0)."""

from . import ahead as A

H_MAX = 1100        # as far as it looks: three years
HAND = A.H          # a new card's own curve, then my habits
IVL_AT = 25         # a card's interval six weeks in, till my own is known
MATURE_IVL = 21     # Anki's mature
MATURE_LAG = 35     # days from a card's start to mature, till my own is known
CAP = 120           # "stay under" minutes a day, till I pick
CAPS = (90, 120, 150, 180)
PACE_MAX = 300
WEEKS = 18          # a block's new cards a week, this far back
NOW_MIN = 40        # new cards in two weeks: I'm in the block
BURST = 300         # a two-week burst that stopped: I've been through it
THROUGH = 0.25      # or a quarter of it seen
THROUGH_MIN = 50
SIX_MONTHS = 180    # "your time" on a card: its answers this long


def unit(cv, hab, extra, h, ivl_at=IVL_AT):
    """(cards, answers) a day for one new card, each day after it starts:
    my curve for six weeks, then its reviews by my habits from the
    interval it has by then (due spread evenly over that interval)."""
    cards, answers = list(cv[0][:HAND]), list(cv[1][:HAND])
    if h <= HAND:
        return cards[:h], answers[:h]
    ivl = max(2, int(ivl_at))
    ec, ea = A.existing([(HAND + j, ivl, 1.0 / ivl) for j in range(ivl)], hab, extra, h, cut=1e-6)
    return cards + ec[HAND:], answers + ea[HAND:]


def shape(rate, on=None):
    """My week as shares that average 1: rate, new cards a day by weekday
    (ahead.pace); on, the weekdays kept ([7] of bools). A week with no new
    cards in it is an even one."""
    r = [float(x) if (on is None or on[i]) else 0.0 for i, x in enumerate(rate)]
    if sum(r) <= 0:
        r = [1.0 if (on is None or on[i]) else 0.0 for i in range(7)]
    live = sum(1 for x in r if x > 0)
    if not live:
        return [0.0] * 7
    mean = sum(r) / 7.0
    return [x / mean for x in r]


def days_for(left, pace, sh, wd0, h=H_MAX):
    """The day the last of `left` new cards starts at `pace` a day (the
    week's average), or None past the horizon. 0: none left."""
    if left <= 0:
        return 0
    if pace <= 0 or sum(sh) <= 0:
        return None
    got = 0.0
    for d in range(h):
        got += pace * sh[(wd0 + d) % 7]
        if got >= left - 0.5:
            return d + 1
    return None


def pace_for(left, days, sh, wd0):
    """The least whole pace that starts the last card within `days`, or None."""
    if left <= 0:
        return 0
    if days is None or days < 1 or sum(sh) <= 0:
        return None
    lo, hi = 1, PACE_MAX
    got = days_for(left, hi, sh, wd0)
    if got is None or got > days:
        return None
    while lo < hi:
        mid = (lo + hi) // 2
        d = days_for(left, mid, sh, wd0)
        if d is not None and d <= days:
            hi = mid
        else:
            lo = mid + 1
    return lo


def response(ka, sh, wd0, h):
    """A day's answers from new cards started at one a day (the week's
    average, in my shape) from today on, never stopping."""
    out = [0.0] * h
    for s in range(h):
        w = sh[(wd0 + s) % 7]
        if not w:
            continue
        for k in range(h - s):
            out[s + k] += w * ka[k]
    return out


def answers(ex, resp, pace, done):
    """A day's answers: the cards I've started (ex) and new ones at `pace`
    until day `done` (resp is response()'s; what would have started after
    `done` is taken off again, a week's shape apart)."""
    h = len(ex)
    if not pace or done == 0:
        return list(ex)
    out = []
    for d in range(h):
        new = resp[d] - (resp[d - done] if done is not None and d >= done else 0.0)
        out.append(ex[d] + pace * max(0.0, new))
    return out


def weekly(xs):
    """Each week's mean of a day's numbers."""
    return [sum(xs[i:i + 7]) / len(xs[i:i + 7]) for i in range(0, len(xs), 7)]


def minutes(ans, secs):
    return [a * secs / 60.0 for a in ans]


def peak(ex, resp, pace, done, secs, upto=None):
    """The busiest week's minutes a day, to the end of the new cards (and
    the six weeks after, when their reviews crest)."""
    end = len(ex) if done is None else min(len(ex), done + HAND)
    end = end if upto is None else min(end, upto)
    wk = weekly(minutes(answers(ex, resp, pace, done)[:max(7, end)], secs))
    return max(wk) if wk else 0.0


def cap_pace(left, ex, resp, sh, wd0, secs, cap):
    """The fastest whole pace whose busiest week stays within `cap`
    minutes a day; 0 when the reviews I already have pass it."""
    def ok(p):
        return peak(ex, resp, p, days_for(left, p, sh, wd0, len(ex)), secs) <= cap
    if not ok(0) or not ok(1):
        return 0
    lo, hi = 1, PACE_MAX
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if ok(mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def block_state(weeks_new, seen, total):
    """"now", "done" or "ahead": new cards in the last two weeks is a block
    I'm in; a burst that stopped, or a good part of it seen, one I've been
    through; the rest is ahead. weeks_new: new cards a week, oldest first."""
    w = list(weeks_new or [])
    last2 = sum(w[-2:])
    if last2 >= min(NOW_MIN, max(10, 0.1 * (total or 0))):  # a small block: a tenth of it in two weeks
        return "now"
    burst = max((w[i] + w[i + 1] for i in range(len(w) - 1)), default=0)
    if burst >= BURST or (seen >= THROUGH_MIN and total and seen / float(total) >= THROUGH):
        return "done"
    return "ahead"


def burst_week(weeks_new):
    """Which week (0 the oldest) a block's biggest fortnight began."""
    w = list(weeks_new or [])
    best, at = -1, 0
    for i in range(len(w) - 1):
        if w[i] + w[i + 1] > best:
            best, at = w[i] + w[i + 1], i
    return at


def card_secs(ka, secs, days=SIX_MONTHS):
    """My seconds on one new card over its first six months."""
    return sum(ka[:days]) * secs


def view(left, togo, total, seen, mature, goal, pace, rate, on, wd0, ex_a, ka, secs,
         exam_in=None, cap=CAP, usual=None, lag=MATURE_LAG, paces=None, due_next=0):
    """What Finish line draws for one choice: {days, end, kind, weeks,
    ways, ...}. left: the chosen cards not seen yet; togo: not done yet by
    the goal ("seen" or "mature"); pace: new cards a day asked for; rate:
    my week (ahead.pace); on: the weekdays kept; ex_a: a day's answers
    from the cards I've started (to the horizon); ka: unit()'s answers;
    secs: my seconds an answer; paces: {"4": n, "12": n}, my own."""
    h = len(ex_a)
    sh = shape(rate, on)
    resp = response(ka, sh, wd0, h)
    lagd = int(lag) if goal == "mature" else 0
    done = days_for(left, pace, sh, wd0, h)
    end = None if done is None else (done + lagd if togo > 0 else 0)
    kind = "done" if togo <= 0 else "none" if done is None else goal
    span = min(h, (done if done is not None else 120) + HAND + 28)
    mins = minutes(answers(ex_a, resp, pace, done)[:span], secs)
    out = {"days": done, "end": end, "kind": kind, "weeks": weekly(mins), "span": span,
           "peak": peak(ex_a, resp, pace, done, secs), "shape": [pace * x for x in sh],
           "left": left, "togo": togo, "total": total, "seen": seen, "mature": mature,
           "pace": pace, "cap": cap, "usual": usual, "lag": lagd, "exam_in": exam_in,
           "next": {"new": min(left, int(round(pace * sh[(wd0 + 1) % 7]))), "reviews": int(due_next),
                    "mins": (due_next * secs + min(left, pace * sh[(wd0 + 1) % 7]) * (ka[0] if ka else 1.0) * secs) / 60.0}}
    ways = []

    def way(key, p, why=None):
        if p is None or why:
            ways.append({"key": key, "pace": None, "why": why or ""})
            return
        d = days_for(left, p, sh, wd0, h)
        ways.append({"key": key, "pace": int(p), "end": None if d is None else d + lagd,
                     "peak": peak(ex_a, resp, p, d, secs), "on": int(p) == int(pace)})
    if left > 0:
        for k in ("4", "12"):
            if (paces or {}).get(k):
                way("pace" + k, int(round(paces[k])))
        if exam_in is None:
            way("exam", None, "noexam")
        else:
            need = pace_for(left, exam_in - 7 - lagd, sh, wd0)
            way("exam", need, None if need else "nopace")
        fit = cap_pace(left, ex_a, resp, sh, wd0, secs, cap)
        way("cap", fit, None if fit >= 1 else "over")
    out["ways"] = ways
    return out


SIM_H = 3650  # a what-if looks ten years out, by week past the first three


def _tail(xs, n):
    """xs to n long: past its end, the mean of its last four weeks (a long run's steady state)."""
    xs = list(xs)
    if len(xs) >= n:
        return xs[:n]
    last = xs[-28:] or [0.0]
    return xs + [sum(last) / len(last)] * (n - len(xs))


def simulate(left, togo, goal, ex_a, ka, secs, rate, wd0, lag, pace, off=(), breaks=(), paces=(), extra=(), h=SIM_H):
    """A what-if for the AI app: new cards on a calendar of my own. pace: new cards a day (the week's average
    over the weekdays kept); off: weekdays with none (0 = Monday); breaks: [(first day, last day)] with no new
    cards (reviews go on); paces: [(from day, new a day)], each holding till the next; extra: [(first day, last
    day, cards, counts)], a block's cards started evenly over those days on top of the pace, counts: whether they
    are among `left`. Days are offsets from today. {done, end, weeks: [(new cards, minutes a day)], peak,
    left_after}: done None when cards are left at the horizon. By week: a week's answers are the cards I've
    started plus each earlier week's new cards at their age."""
    h = int(h) - int(h) % 7
    on = [i not in set(off) for i in range(7)]
    sh = shape(rate, on)
    lagd = int(lag) if goal == "mature" else 0
    steps = sorted((int(d), float(p)) for d, p in paces)
    more = [0.0] * h
    more_counts = [0.0] * h
    for a, b, n, counts in extra:
        days = [d for d in range(max(0, int(a)), min(h, int(b) + 1)) if on[(wd0 + d) % 7]] or [d for d in (max(0, min(h - 1, int(a))),)]
        for d in days:
            (more_counts if counts else more)[d] += float(n) / len(days)
    new, rest, done, cur = [0.0] * h, float(left), (0 if left <= 0 else None), float(pace)
    for d in range(h):
        while steps and steps[0][0] <= d:
            cur = steps.pop(0)[1]
        n = more[d]
        if done is None:
            mine = more_counts[d]
            if not any(a <= d <= b for a, b in breaks):
                mine += cur * sh[(wd0 + d) % 7]
            mine = min(mine, rest)
            rest -= mine
            n += mine
            if rest <= 0.5:
                done = d + 1
        new[d] = n
    weeks = h // 7
    w_new = [sum(new[i * 7:i * 7 + 7]) for i in range(weeks)]
    ka_w = [sum(x) for x in zip(*[iter(_tail(ka, h))] * 7)]
    ex_w = [sum(x) for x in zip(*[iter(_tail(ex_a, h))] * 7)]
    last = max((i for i, n in enumerate(w_new) if n > 0), default=-1)
    span = min(weeks, max(last + 1, (done or 0) // 7 + 1) + HAND // 7 + 4)
    out = []
    for i in range(span):
        a = ex_w[i] + sum(w_new[j] * ka_w[i - j] for j in range(min(i, last) + 1) if w_new[j])
        out.append((w_new[i], a * secs / 60.0 / 7.0))
    return {"done": done, "end": None if done is None else (done + lagd if togo > 0 else 0), "weeks": out,
            "peak": max((m for _n, m in out), default=0.0), "left_after": max(0, int(round(rest)))}
