"""3.9.2, Reviews ahead, the glue (ahead.py is pure): Insights' chart of
the next six weeks of a deck, its choices about new cards, the pause one
of them asks for, the board's line when reviews climb, and the track
record (the forecast against my own past). Mine alone, never sent.

Queries: once per Anki day a deck, its log (LOOK days, today left out)
and each card's first answer: the habits, the curve and my pace come from
them and keep all day. Each time Insights is worked out, the cards as
they are now (their next due day) and today's counts. The track record
reads further back (BACK) once a week, worked out off the main thread.

The pause ("Stop new cards", Do it): this profile's plans.json
(`new_off`, {deck id: {kind, at, exam}}), never the deck's options; each
morning (and at Do it) sets Anki's today-only new limit to 0 on the deck
and its subdecks while it runs, as a catch-up sets its own; Turn back on
takes today's off again. Main thread, but for the track record's sums."""

import datetime

from aqt import mw
from aqt.utils import tooltip

from . import ahead as A
from . import app
from .app import _bg, _state, cfg
from .runtime import whole
from .stats.queries import first_answers
from .errs import oops
from .words import month as _month, t as _t, weekday as _weekday


def _wdm(x):
    """"Fri 16 Oct", in the language in use."""
    return _t("{wd} {day} {month}", wd=_weekday(x.weekday()), day=x.day, month=_month(x.month))

FRESH = 600         # seconds a deck's view keeps (Insights' own)
TRUST_DAYS = 7      # the track record is worked out again after a week
LINE_HIDE = 7       # the board's line, put away, stays away a week (a deck)
MIN_STARTED = 100   # started cards before a deck has a forecast
SUBDECKS_MAX = 300  # the decks a pause sets, at most
READ_DAYS = 31      # 3.11.8: days of the log read in one go, so no read holds Anki long
TRUST_AFTER = 2500  # ms after the forecast before its track record starts: Insights is drawn by then


def _pf():
    from . import plan_flow
    return plan_flow


def _today():
    return _pf()._today()


def _in(ids):
    return ",".join(str(int(c)) for c in ids) or "0"


def _wd(iso):
    try:
        return datetime.date.fromisoformat(str(iso)).weekday()
    except ValueError:
        return 0


def _days_to(iso, today):
    try:
        return (datetime.date.fromisoformat(str(iso)) - datetime.date.fromisoformat(str(today))).days
    except ValueError:
        return None


def _iso(today, k):
    return (datetime.date.fromisoformat(str(today)) + datetime.timedelta(days=int(k))).isoformat()


# ---- the log's part, once a day ----

def _log(col, deck, cutoff, back, upto=0):
    """The deck's answers of the days before today's end, from `back` days ago up to `upto` (0: today in it), as
    (day, card, ease, interval, the one before, type), a card's own in order. In steps, READ_DAYS a step."""
    log = []
    for far in range(back, upto, -READ_DAYS):
        near = max(upto, far - READ_DAYS)
        log += [(-int(a), int(c), int(e), int(i), int(li), int(t)) for a, c, e, i, li, t in col.db.all(
            f"SELECT CAST((? - id / 1000) / 86400 AS INTEGER), cid, ease, ivl, lastIvl, type FROM revlog "
            f"WHERE id >= ? AND id < ? AND cid IN ({deck})",
            cutoff - 1, (cutoff - far * 86400) * 1000, (cutoff - near * 86400) * 1000)]
        yield
    return log


def _day_part(col, did, deck, today):
    """day_steps, whole."""
    return whole(day_steps(col, did, deck, today))


def day_steps(col, did, deck, today):
    """{hab, extra, cv, own, rate, past, n}: what the log says, worked out
    once per Anki day per deck (today's answers aren't in it). In steps
    (3.11.8: it held Anki a second and more on a million answers)."""
    have = (_state.get("ahead_day") or {}).get(did)
    if have and have.get("day") == today:
        return have
    cutoff = int(col.sched.day_cutoff)
    start = (cutoff - 86400) * 1000
    first = {c: -int((cutoff - 1 - t // 1000) // 86400) for c, t in first_answers(col.db, deck).items()}
    first = {c: d for c, d in first.items() if d < 0}  # started today: today's count, not the log's
    yield
    log = yield from _log(col, deck, cutoff, A.LOOK + 1, 1)
    hab, extra = A.habits(log)
    yield
    cv = A.curve(log, first)
    past = [set() for _ in range(7)]
    for day, cid, ease, *_ in log:
        if ease > 0 and -7 <= day < 0:
            past[day + 7].add(cid)
    n_ans, ms = col.db.first(f"SELECT count(), total(time) FROM revlog WHERE id >= ? AND id < ? AND ease > 0 "
                             f"AND cid IN ({deck})", (cutoff - 15 * 86400) * 1000, start) or (0, 0)
    part = {"day": today, "hab": hab, "extra": extra, "cv": cv or A.GENERIC, "own": cv is not None,
            "rate": A.pace(first, _wd(today)), "past": [len(s) for s in past], "n": len(first),
            "new14": sum(1 for d in first.values() if -14 <= d), "new14_before": sum(1 for d in first.values() if -28 <= d < -14),
            "secs": (float(ms) / 1000.0 / int(n_ans)) if int(n_ans or 0) >= 200 else None}
    if not isinstance(_state.get("ahead_day"), dict):
        _state["ahead_day"] = {}
    _state["ahead_day"][did] = part
    if len(first) >= MIN_STARTED and _trust_due(did, today):
        _state["ahead_log"] = {"did": did, "day": today, "first": first, "log": log}  # the track record starts from it
    return part


# ---- the cards now ----

def _state_now(col, deck, sday, done=()):
    """[(due day, interval)] of the deck's started cards, unsuspended, from
    today: a card in a filtered deck by its own due (odue), one in its
    learning steps today, a buried one tomorrow at the soonest. done: the
    cards answered today, today's bar's already (3.9.2's audit: one still
    in its steps was counted twice), so theirs is tomorrow."""
    out = []
    for cid, ctype, queue, due, ivl in col.db.all(
            f"SELECT id, type, queue, CASE WHEN odid THEN odue ELSE due END, ivl FROM cards "
            f"WHERE id IN ({deck}) AND type != 0 AND queue != -1"):
        if queue in (1, 4):
            out.append((1 if cid in done else 0, max(1, int(ivl or 0))))
        elif queue in (-2, -3):
            out.append((max(1, int(due) - sday) if ctype == 2 else 1, max(1, int(ivl or 0))))
        else:
            out.append((int(due) - sday, max(1, int(ivl or 0))))
    return out


def plan_days(units, ld, today):
    """{day from today: cards} a plan opens on its dates the next six weeks
    (what's still locked then), from P.load's counts."""
    out = {}
    for u in units:
        k = _days_to(u.get("opens"), today)
        if k is not None and 0 <= k < A.H:
            out[k] = out.get(k, 0) + int((ld.get(u["id"]) or [0, 0, 0])[2])
    return out


def deck_view(col, did, deck, exam="", plan=None):
    """Reviews ahead for a deck, as the board draws it, or None (too few
    cards started): ahead.view's, with the days it names, my seconds an
    answer, the pause and the track record. plan: plan_days()' for a plan
    I follow on it. Main thread."""
    today = _today()
    sday = int(getattr(col.sched, "today", 0) or 0)
    if not today or not sday:
        return None
    part = _day_part(col, did, deck, today)
    if part["n"] < MIN_STARTED:
        return None
    cutoff = int(col.sched.day_cutoff)
    start = (cutoff - 86400) * 1000
    left, unlocked = col.db.first(f"SELECT total(type = 0), total(queue = 0) FROM cards WHERE id IN ({deck})") or (0, 0)
    done, new_today = col.db.first(
        f"SELECT count(DISTINCT cid), count(DISTINCT CASE WHEN type = 0 AND lastIvl = 0 THEN cid END) FROM revlog "
        f"WHERE id >= ? AND ease > 0 AND cid IN ({deck})", start) or (0, 0)
    exam_in = _days_to(exam, today) if exam else None
    pause = _off().get(str(did))
    off = A.stop_of(pause, exam_in, today)
    answered = set(col.db.list(f"SELECT DISTINCT cid FROM revlog WHERE id >= ? AND ease > 0 AND cid IN ({deck})", start))
    started = A.existing(_state_now(col, deck, sday, answered), part["hab"], part["extra"])
    v = A.view(started, part["cv"], part["rate"], _wd(today), int(left or 0), int(unlocked or 0), part["past"],
               exam_in=exam_in, off=off, new_today=int(new_today or 0),
               plan=plan, pool=int(unlocked or 0) if plan is not None else None,
               off_kind=pause.get("kind") if off and isinstance(pause, dict) else None)
    if not _v3(col):
        # 3.9.2: Anki's old v2 scheduler (2.1.55 to 23.x, by choice) has no today-only limit, so no stop is offered
        v["ways"] = [w for w in v["ways"] if not w.get("stop") or w["key"] == v["on"]]
    v.update(did=did, today=today, days=[_iso(today, k) for k in range(-7, A.H)], exam=exam_in,
             done=int(done or 0), own=part["own"], secs=part["secs"], rate=sum(part["rate"]),
             unlocked=int(unlocked or 0), left=int(left or 0), off=bool(off),
             # 3.9.2's audit: what the pause I made says comes from it, not from whether there's an exam now
             pause={"kind": pause.get("kind"), "exam": bool(pause.get("exam")), "from": int(off[0])} if off else None,
             cause=A.cause(part.get("new14"), part.get("new14_before")),
             trust=_trust(col, did, deck, today))
    return v


# ---- the pause ----

def _off():
    pc = _pf()._pcfg()
    return pc.get("new_off") if isinstance(pc.get("new_off"), dict) else {}


def _v3(col):
    """Whether this collection studies on Anki's v3 scheduler (the only one
    since 23.10), whose today-only new limit Stop new sets."""
    try:
        return bool(col.v3_scheduler())
    except Exception:
        return True


def _decks(col, did):
    try:
        ids = [int(x) for x in col.decks.deck_and_child_ids(int(did))][:SUBDECKS_MAX]
    except Exception:
        return []
    return [d for d in ids if _pf()._deck_ok(col, d)]


def _set_zero(col, did, on, keep=(), then=None):
    """Today's new cards to 0 on the deck and its subdecks (on), or today's
    0 taken off again: Anki's today-only limit, the deck's options as they
    were; never on a deck in keep (another pause running today has it);
    then(), run inside the same undo step. True when a deck changed."""
    today, todo = int(col.sched.today), []
    for d in _decks(col, did):
        if d in keep:
            continue
        deck = col.decks.get(d)
        t = deck.get("newLimitToday") if isinstance(deck.get("newLimitToday"), dict) else {}
        mine = t.get("today") == today and t.get("limit") == 0
        if on and not mine:
            deck["newLimitToday"] = {"limit": 0, "today": today}
        elif not on and mine:
            deck.pop("newLimitToday", None)
        else:
            continue
        todo.append(deck)
    if not todo:
        return False
    # 3.9.2's audit: every deck's save was its own undo step; one Edit › Undo now takes the day's 0 off them all
    try:
        pos = col.add_custom_undo_entry(_t("Due Crew: new cards stopped") if on else _t("Due Crew: new cards back on"))
    except Exception:
        pos = None
    for deck in todo:
        col.decks.save(deck)
    if then:
        then()  # 3.9.2's QoL pass: a catch-up's limit back in the same step, not a bare "Update Deck"
    if pos is not None:
        try:
            col.merge_undo_entries(pos)
        except Exception:
            oops(quiet=True)  # counted, not printed: the step went through, its tidy-up didn't
    return True


def apply_morning():
    """Each morning (after a catch-up's own limit): the pauses that run
    today set today's new cards to 0; one that's over is forgotten. Main
    thread."""
    col = mw.col
    if not col:
        return False
    today, exam = _today(), str(cfg().get("exam_date") or "")
    if not today:
        return False
    pc = _pf()._pcfg()
    offs, keep, changed, idle, on = _off(), {}, False, [], set()
    for key, off in offs.items():
        if not col.decks.get(int(key), default=False):
            continue
        stop = A.stop_of(off, _days_to(exam, today) if exam else None, today)
        if stop is not None:
            keep[key] = off  # else over: forgotten
        if stop is not None and stop[0] <= 0 <= stop[1]:
            on |= set(_decks(col, int(key)))
            try:
                changed = _set_zero(col, int(key), True) or changed
            except Exception:
                oops()
        else:
            idle.append(int(key))
    # 3.9.2's QoL pass: one over or not today (its exam moved or went) takes today's 0 off, the catch-up's back
    lifted = False
    for key in idle:
        try:
            lifted = _set_zero(col, key, False, keep=on) or lifted
        except Exception:
            oops()
    if lifted:
        _pf().apply_catch()
    if keep != offs:
        pc["new_off"] = keep
        _pf()._psave(pc)
    return changed or lifted


def on_state(new_state, *_args):
    """3.9.2's audit: the pause is set before I study, not only in the plans'
    morning (that waits for a sign-in, the Decks screen and AnkiWeb's sync)."""
    if new_state in ("overview", "review") and mw.col and _off():
        try:
            if apply_morning():
                _pf()._after_change()
        except Exception:
            oops()


def paused(col, did):
    """The pause in effect today on this deck or one it's under (its
    deck's id, {kind, at, exam}), else None: a plan's Raise and Catch up
    and Why stand aside for it."""
    offs = _off()
    if not offs or not col:
        return None
    from .stats.queries import StatsQueries
    today, exam = StatsQueries(col).day_label(0), str(cfg().get("exam_date") or "")
    for key, off in offs.items():
        stop = A.stop_of(off, _days_to(exam, today) if exam else None, today)
        if stop is None or not stop[0] <= 0 <= stop[1]:
            continue
        try:
            if int(did) in {int(x) for x in col.decks.deck_and_child_ids(int(key))}:
                return int(key), off
        except Exception:
            continue
    return None


def stop_new(did, kind):
    """Do it: no new cards in this deck "now" (to my exam, or till I turn
    them back on) or the "week" before my exam. Main thread."""
    col = mw.col
    if not col or kind not in ("now", "week") or not col.decks.get(int(did), default=False) or not _v3(col):
        return
    today, exam = _today(), str(cfg().get("exam_date") or "")
    exam_in = _days_to(exam, today) if exam else None
    has_exam = exam_in is not None and exam_in >= 1
    if kind == "week" and not has_exam:
        return
    pc = _pf()._pcfg()
    pc["new_off"] = dict(_off(), **{str(int(did)): {"kind": kind, "at": today, "exam": has_exam}})
    _pf()._psave(pc)
    stop = A.stop_of(pc["new_off"][str(int(did))], exam_in, today)
    if stop and stop[0] <= 0:
        try:
            _set_zero(col, int(did), True)
            _pf()._after_change()
        except Exception:
            oops()
    name = str(col.decks.name(int(did)) or "").split("::")[-1]
    try:
        x = datetime.date.fromisoformat(exam) if has_exam else None
    except ValueError:
        x = None
    if kind == "week" and x:
        w = x - datetime.timedelta(days=A.STOP_BEFORE)
        tooltip(_t("No new cards in {name} from {start} to your exam.", name=name, start=_wdm(w)))
    elif x:
        tooltip(_t("No new cards in {name} till your exam, {day}.", name=name, day=_wdm(x)))
    else:
        tooltip(_t("No new cards in {name} till you turn them back on.", name=name))
    _forget(did)


def start_new(did):
    """Turn back on: the pause gone, today's 0 off (a catch-up's limit
    back). Main thread."""
    col = mw.col
    pc = _pf()._pcfg()
    offs = dict(_off())
    offs.pop(str(int(did)), None)
    pc["new_off"] = offs
    _pf()._psave(pc)
    if col and col.decks.get(int(did), default=False):
        try:
            if _set_zero(col, int(did), False, then=_pf().apply_catch):
                _pf()._after_change()
        except Exception:
            oops()
        tooltip(_t("New cards back on in {name}.", name=str(col.decks.name(int(did)) or "").split("::")[-1]))
    _forget(did)


def exam_moved():
    """3.9.2's QoL pass: my exam moved or went (here or from another
    computer): a pause to it follows today, its 0 on or off now."""
    if mw.col and _off():
        try:
            if apply_morning():
                _pf()._after_change()
        except Exception:
            oops()
        _state["insights"] = {}
        _line_gone()


def _forget(did):
    (_state.get("insights") or {}).pop(int(did), None)
    _line_gone()  # the line again, with the pause in it
    try:
        _pf().refresh_progress()  # 3.9.2's QoL pass: the plan card's line follows (stopped, or Raise)
    except Exception:
        oops()
    app.swap(cfg())


# ---- the track record ----

def _trust_kept(did):
    book = _pf()._pcfg().get("ahead_trust")
    have = book.get(str(did)) if isinstance(book, dict) else None
    return have if isinstance(have, dict) else {}


def _trust_due(did, today):
    """The track record is older than a week (or never was), and not asked for yet this session."""
    if not isinstance(_state.get("ahead_asked"), set):
        _state["ahead_asked"] = set()
    age = _days_to(_trust_kept(did).get("day"), today)
    return (age is None or age <= -TRUST_DAYS) and did not in _state["ahead_asked"]


def _trust(col, did, deck, today):
    """(mean error, [by week]) as plans.json last kept it, or None. When
    it's due, it's worked out again off the main thread, once a session a
    deck, for the next draw."""
    have = _trust_kept(did)
    if _trust_due(did, today):
        _state["ahead_asked"].add(did)
        try:
            _start_trust(col, did, deck, today)
        except Exception:
            oops()
    if have.get("by"):
        return (float(have.get("err") or 0), [float(x) for x in have["by"]])
    return None


def _start_trust(col, did, deck, today):
    """3.11.8: once the forecast is on screen, from the log it read a moment ago (it was read twice, and the sums
    ran beside the rest of Insights, slowing it); a step a turn, never while a card is up. Whole, now, outside
    Anki's own run."""
    from . import team_flow
    steps, gen = _trust_steps(col, did, deck, today), app.generation
    if not team_flow.in_parts():
        whole(steps)
        return

    def go():
        if app.generation != gen or not mw.col:
            return
        if getattr(mw, "state", "") == "review":
            team_flow._later(go, 3000)
            return
        try:
            next(steps)
        except StopIteration:
            return
        except Exception:
            oops()
            return
        team_flow._later(go, 1)
    team_flow._later(go, TRUST_AFTER)


def _trust_steps(col, did, deck, today):
    cutoff = int(col.sched.day_cutoff)
    sday = int(col.sched.today)
    back = max(A.BACK) + A.LOOK + 1
    kept, _state["ahead_log"] = _state.get("ahead_log"), None
    if kept and (kept["did"], kept["day"]) == (did, today):
        first = kept["first"]  # but for the cards started today, which no past day's forecast looks at
        log = (yield from _log(col, deck, cutoff, back, A.LOOK + 1)) + kept["log"] + (yield from _log(col, deck, cutoff, 1))
    else:
        first = {c: -int((cutoff - 1 - t // 1000) // 86400) for c, t in first_answers(col.db, deck).items()}
        yield
        log = yield from _log(col, deck, cutoff, back)
    now = {int(c): (int(d) - sday, max(1, int(i or 0))) for c, d, i in col.db.all(
        f"SELECT id, CASE WHEN odid THEN odue ELSE due END, ivl FROM cards WHERE id IN ({deck}) AND type = 2 AND queue != -1")}
    gone = set(col.db.list(f"SELECT id FROM cards WHERE id IN ({deck}) AND queue = -1"))
    gen = app.generation

    def job():
        return A.trust(A.backtest(log, first, now, gone))

    def done(res):
        if app.generation != gen or not mw.col:
            return
        pc = _pf()._pcfg()
        book = dict(pc.get("ahead_trust") or {}) if isinstance(pc.get("ahead_trust"), dict) else {}
        book[str(did)] = {"day": today, "err": round(res[0], 4), "by": [round(x, 4) for x in res[1]]} if res else {"day": today}
        pc["ahead_trust"] = book
        _pf()._psave(pc)
        v = ((_state.get("insights") or {}).get(did) or {}).get("view") or {}
        if v.get("ahead") and res:
            v["ahead"]["trust"] = res
            app.swap(cfg())

    _bg(job, done)


# ---- the board's line ----

def board_line(c):
    """The board's line when reviews climb (ahead.climb) in my most
    reviewed deck: {did, name, day, n, week}, from today's view of it, or
    None. Worked out only by check() (after the board draws)."""
    have = _state.get("ahead_line")
    today = _today() if mw.col else ""
    if not have or have.get("day") != today or not have.get("line"):
        return None
    ln = have["line"]
    hid = _pf()._pcfg().get("ahead_line_x") or {}
    x = hid.get(str(ln["did"])) if isinstance(hid, dict) else None
    if x and (_days_to(x, today) or 0) > -LINE_HIDE:
        return None
    return ln


def _line_gone():
    """The line is worked out again (a pause made or lifted, my exam moved): the one in mind and the day's kept one."""
    _state["ahead_line"] = None
    try:
        pc = _pf()._pcfg()
        if pc.get("ahead_line_day"):
            pc.pop("ahead_line_day", None)
            _pf()._psave(pc)
    except Exception:
        oops()


def _line_kept(today, exam):
    """Today's line as an earlier launch worked it out (plans.json's `ahead_line_day`), or None when there's none
    kept for today and this exam. {"line": the line or None}."""
    k = _pf()._pcfg().get("ahead_line_day")
    if not isinstance(k, dict) or k.get("day") != today or str(k.get("exam") or "") != exam:
        return None
    ln = k.get("line")
    if ln is not None and not (isinstance(ln, dict) and all(x in ln for x in ("did", "name", "day", "n", "week"))):
        return None
    if ln is not None and not mw.col.decks.get(int(ln["did"]), default=False):
        return None  # its deck went since
    return {"line": ln}


def kept_today(today, exam):
    """Today's line is kept already (worked out by an earlier launch): nothing to read for it."""
    try:
        return _line_kept(today, exam) is not None
    except Exception:
        oops()
        return False


def check():
    """Once per Anki day, after the board draws: my most reviewed deck's
    forecast, for the board's line (a plan on it: Insights' own, its
    dates in it); a redraw only when there's a line. 3.11.6: the day's answer is kept
    (plans.json's `ahead_line_day`), so a second launch that day reads no log for it:
    on a big collection this held Anki's window for a second, two seconds into every launch."""
    if not mw.col or not _state.get("board_shown") or _state.get("entries") is None:
        return  # 3.9.2's QoL pass: no board drawn (signed out, or it's off), nothing to put a line on
    today = _today()
    if not today or (_state.get("ahead_line") or {}).get("day") == today:
        return
    _state["ahead_line"] = {"day": today, "line": None}
    exam = str(cfg().get("exam_date") or "")
    try:
        kept = _line_kept(today, exam)
    except Exception:
        oops()
        kept = None
    if kept is not None:
        if kept["line"]:
            _state["ahead_line"]["line"] = kept["line"]
            app.swap(cfg())
        return
    from . import team_flow
    if team_flow.warm_due():
        # 3.11.6: Insights' warm-up (20 s after a profile opens, a step a turn of the screen) works this deck's
        # Reviews ahead out anyway: the line waits for it instead of reading the same log here, in one go
        _state["ahead_line"] = None
        return
    line = None
    try:
        decks = team_flow.you_decks()
        if decks:
            d = decks[0]
            w = _state.pop("ahead_warm", None)  # 3.11.8: worked out in quiet steps for this (team_flow.warm_line)
            if d.get("pid") or team_flow.insights_ready(d["did"], None, exam):
                v = team_flow.insights(d["did"], d.get("pid"), exam).get("ahead")  # a plan's own, or at hand
            elif w and (w.get("did"), w.get("day"), w.get("exam")) == (int(d["did"]), today, exam):
                v = w.get("view")
            else:
                v = deck_view(mw.col, d["did"], team_flow._deck_sql(mw.col, d["did"]), exam)
            if v and v.get("climb"):
                day, n = v["climb"]
                line = {"did": d["did"], "name": d["name"], "day": v["days"][7 + int(day)],
                        "n": A.r(n), "week": A.r(sum(v["past"]) / 7.0), "cause": int(v.get("cause") or 0)}
    except Exception:
        oops()
        return
    try:
        pc = _pf()._pcfg()
        pc["ahead_line_day"] = {"day": today, "exam": exam, "line": line}
        _pf()._psave(pc)
    except Exception:
        oops()
    if line:
        _state["ahead_line"]["line"] = line
        app.swap(cfg())


def hide_line(did):
    pc = _pf()._pcfg()
    pc["ahead_line_x"] = dict(pc.get("ahead_line_x") or {}, **{str(int(did)): _today()})
    _pf()._psave(pc)
    app.swap(cfg())
