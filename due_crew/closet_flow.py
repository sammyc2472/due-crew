"""3.8.2: Pip's closet, the glue. closet.py says what a thing needs; this
finds out what you've done:

- your reviews: the days and hours studied, from the revlog by the hour
  (3.9.1: the days before the last week kept in closet_days.json and
  checked with two counts, the last week read fresh, a small query), and
  the cards learned and leeches turned around (cards, one query each);
- the board: your crew, your squads and the plans you follow;
- a few tallies this computer keeps (wrap.json's "closet"): Fifteens,
  rooms with your crew, cheers you sent and got, a whole crew's day, days
  with nothing left due, cards you added, bingo lines.

3.8.22: the tallies keep a year too ("years": {"2026": {...}}), for your
Wrapped: Fifteens and the hours they began,
rooms, cheers sent and got, crew days, bingo lines, and the days each thing
Pip has on was worn. Six years at most; nothing of it is sent.

What's earned goes to the account (sev_closet), and what Pip has on
(sev_look): both follow you to every computer, and the look rides with your
accent to mutual friends. Nothing new is asked of the server: a new thing
is a settings save, the same one any setting makes.

Main thread: collection and config. No network here.
"""

import datetime
import json
import os
import time

from aqt import mw

from . import closet, store
from .app import _profile_files, _state, cfg, save_cfg
from .errs import oops

LOOK_KEY, CLOSET_KEY = "sev_look", "sev_closet"
_TALLIES = ("fifteens", "fifteen_go", "fifteen_am", "rooms", "big_cheer", "cheered_by", "own_cards",
            "clear", "bingo_line", "bingo_card", "crew_day", "crew", "followed", "gave_day", "ai_app")
_LISTS = {"cheered": 40, "cheer_days": 40, "plans_done": 40}
AM = 9  # a Fifteen begun before nine is a morning one
YEAR_KEYS = ("fifteens", "rooms", "cheers_sent", "cheered_by", "crew_days")  # 3.8.22: a year's counts
YEARS_KEPT = 6
_BIG = 10 ** 7


def _n_ok(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < _BIG


def clean_year(v):
    """One year's counts, as this add-on writes them, or less: the counts,
    {hour: Fifteens begun}, {thing: days worn}, {week:squad: lines}, and
    the day the look was last counted."""
    out = {}
    if not isinstance(v, dict):
        return out
    for k in YEAR_KEYS:
        if _n_ok(v.get(k)):
            out[k] = v[k]
    keep = {"hours": lambda h: h.isdigit() and int(h) < 24, "worn": lambda k: k in closet.BY,
            "bingo": lambda k: 0 < len(k) <= 48}
    for k, ok in keep.items():
        d = v.get(k)
        if isinstance(d, dict):
            got = {str(a): b for a, b in d.items() if isinstance(a, str) and ok(a) and _n_ok(b)}
            if got:
                out[k] = dict(list(got.items())[-80:])
    if isinstance(v.get("worn_last"), str) and len(v["worn_last"]) == 10:
        out["worn_last"] = v["worn_last"]
    return out


# ---- the tallies (wrap.json) ----

def clean_tallies(v):
    """wrap.json's "closet", as this add-on writes it, or less."""
    out = {}
    if not isinstance(v, dict):
        return out
    for k in _TALLIES:
        if isinstance(v.get(k), int) and not isinstance(v.get(k), bool) and 0 <= v[k] < 10 ** 7:
            out[k] = v[k]
    for k, n in _LISTS.items():
        if isinstance(v.get(k), list):
            out[k] = [x for x in v[k] if isinstance(x, str) and 0 < len(x) <= 128][-n:]
    for k in ("clear_last", "crew_day_last"):
        if isinstance(v.get(k), str) and len(v[k]) == 10:
            out[k] = v[k]
    if isinstance(v.get("clear_run"), int) and not isinstance(v.get("clear_run"), bool):
        out["clear_run"] = max(0, v["clear_run"])
    if isinstance(v.get("years"), dict):
        ys = {y: clean_year(d) for y, d in v["years"].items() if isinstance(y, str) and len(y) == 4 and y.isdigit()}
        out["years"] = {y: ys[y] for y in sorted(ys)[-YEARS_KEPT:]}
    return out


def _tallies():
    from .wrap import _wrap_data
    w = _wrap_data()
    t = clean_tallies(w.get("closet"))
    w["closet"] = t
    return t


def _save():
    from .wrap import _save_wrap
    _save_wrap()


def _bump(key, by=1):
    t = _tallies()
    t[key] = t.get(key, 0) + by
    _save()


def _most(key, n):
    t = _tallies()
    if n > t.get(key, 0):
        t[key] = n
        _save()


def _year(day=None):
    """The year a count goes in: the Anki day's (today's, unless given)."""
    d = str(day or (_state["labels"][0] if _state.get("labels") else "") or "")
    return d[:4] if len(d) >= 4 and d[:4].isdigit() else str(datetime.date.today().year)


def _the_year(day=None):
    t = _tallies()
    ys = t.setdefault("years", {})
    y = _year(day)
    if y not in ys:
        ys[y] = {}
        for old in sorted(ys)[:-YEARS_KEPT]:
            del ys[old]
    return ys[y]


def _ybump(key, by=1, day=None, within=None):
    """A year's count up by `by` (within: one of its {name: n}), saved."""
    y = _the_year(day)
    if within:
        d = y.setdefault(within, {})
        d[key] = d.get(key, 0) + by
    else:
        y[key] = y.get(key, 0) + by
    _save()


def year_counts(year):
    """3.8.22: a year's counts, for Wrapped (clean_year's shape)."""
    return clean_year(_tallies().get("years", {}).get(str(year)))


def _add(key, item):
    t = _tallies()
    seen = t.setdefault(key, [])
    if item and item not in seen:
        seen.append(item)
        del seen[:-_LISTS[key]]
        _save()


def note_fifteens(n, began=None):
    """A session of fifteens ended: n of them; how many in one go; a morning's."""
    if n <= 0:
        return
    _bump("fifteens", n)
    _most("fifteen_go", n)
    _ybump("fifteens", n)
    if began is not None:
        try:
            hour = began.astimezone().hour
            _ybump(str(hour), n, within="hours")
            if hour < AM:
                _bump("fifteen_am", n)
        except Exception:
            pass


def note_room(with_crew):
    """A study room ended; with crewmates in it, it counts."""
    if with_crew:
        _bump("rooms")
        _ybump("rooms")


def note_cheer(to_uid, day, big=False):
    """I cheered someone: a crewmate more, a day more; a big streak's."""
    _add("cheered", str(to_uid or ""))
    _add("cheer_days", str(day or ""))
    _ybump("cheers_sent", day=day)
    if big:
        _most("big_cheer", 1)


def note_cheered():
    """A crewmate's cheer landed."""
    _bump("cheered_by")
    _ybump("cheered_by")


# 3.9.6, the plan joys' things: from what the add-on already has; nothing new is sent or asked

def note_plan_done(pid):
    """A plan I follow, every set done (plan_flow.joy saw it): it counts
    toward the Finisher's ribbon, here once I stop following it too."""
    _add("plans_done", str(pid or ""))


def note_followed():
    """A plan I made has someone following it (the plan window's list of my
    plans says so): the Folded map."""
    _most("followed", 1)


def note_ai_app():
    """My AI app asked this Anki something and got its answer (ai_flow.tool), the first time: the Antenna."""
    _most("ai_app", 1)


def note_gave_day():
    """Give everyone a day, saved on a plan I write (the plan window's
    breather): the Kite."""
    _bump("gave_day")


# ---- 3.9.1: the fridge, around the Decks screen (wrap.json's "fridge") ----
# wrap.json is this Anki profile's, and more than one account can sign in
# on a profile: the fridge keeps whose drawings it holds ("fridge_uid"), shows
# them to that account alone, and empties at sign-out (clear_fridge). One
# that came before this (no owner) is whoever's signed in.

def _ours(w, uid):
    owner = w.get("fridge_uid")
    return not owner or owner == (uid or "")


def fridge(uid=None):
    """The doodles on my fridge, oldest first (fridge.clean); none when
    they came to another account."""
    from . import fridge as fr
    from .wrap import _wrap_data
    w = _wrap_data()
    if uid and w.get("fridge") and not w.get("fridge_uid"):
        w["fridge_uid"] = uid  # whose they are, said the first time they're drawn for someone (older files had no owner)
        _save()
    return fr.clean(w.get("fridge")) if _ours(w, uid) else []


def _make_way(w, uid):
    """Another account's drawings on this computer go to that account's scrapbook, each with its spot, when a
    different one needs the fridge (3.9.12: it was emptied, and they were gone)."""
    from . import fridge as fr
    owner = w.get("fridge_uid")
    if owner and uid and owner != uid:
        for x in fr.clean(w.get("fridge")):
            _scrap(lambda sf, x=x: sf.polaroid(x, owner))
        w["fridge"] = []


def keep_doodles(cheers, entries, uid=None):
    """Stick the cheers that carried a drawing or a sign on the fridge, as
    they land. Another account's fridge here makes way for this one's.
    Main thread (wrap.json)."""
    from . import fridge as fr
    from .wrap import _wrap_data
    if not any(ch.get("doodle") for ch in cheers or []):
        return
    w = _wrap_data()
    _make_way(w, uid)
    if uid:
        w["fridge_uid"] = uid
    accents = {e.get("user_id"): e.get("accent") for e in entries or [] if not e.get("you")}
    # 3.9.10: twelve fit around the board; the one a newer one pushes out goes to the scrapbook
    # (one cheer at a time, so a busy refresh's own drawings push each other there too)
    now, out = fr.clean(w.get("fridge")), []
    for ch in cheers or []:
        nxt = fr.add(now, [ch], accents)
        kept = {fr.key(x) for x in nxt}
        out += [x for x in now if fr.key(x) not in kept]
        now = nxt
    w["fridge"] = now
    _save()
    for x in out:
        _scrap(lambda sf, x=x: sf.polaroid(x, uid))


def clear_fridge():
    """Signed out: the drawings are that account's, so they're off the screen (fridge() shows them to their owner
    alone) and wait where they hung for it to sign in again. 3.9.12: 3.9.10 moved them all into the scrapbook here, their
    places lost, and a sign-in that ran out did it to people who never chose to sign out. A different account
    signing in sends them to their owner's scrapbook (_make_way). One with no owner on file can't be kept for
    anyone: it goes, as before."""
    from .wrap import _wrap_data
    w = _wrap_data()
    _GONE.clear()
    if w.get("fridge") and not w.get("fridge_uid"):
        w.pop("fridge", None)
        _save()


# the one just taken down, for its Undo: this session only, the last one
_GONE = {}
UNDO_SECS = 8  # how long "In your scrapbook · Undo" stays where it was


def _scrap(fn):
    """The scrapbook's part of a fridge step: never in its way."""
    try:
        from . import scrap_flow
        fn(scrap_flow)
    except Exception:
        oops()


def pin_up(item, uid=None):
    """3.9.10, the scrapbook's Pin up: a kept polaroid back on the fridge (the newest there; the
    oldest makes room, into the scrapbook). True when it went up."""
    from . import fridge as fr
    from .wrap import _wrap_data
    w = _wrap_data()
    _make_way(w, uid)
    if uid:
        w["fridge_uid"] = uid
    before = fr.clean(w.get("fridge"))
    if any(fr.key(x) == fr.key(item) for x in before):
        return False
    after = fr.clean(before + [dict(item)])
    if not any(fr.key(x) == fr.key(item) for x in after):
        return False
    w["fridge"] = after
    _save()
    kept = {fr.key(x) for x in after}
    for x in before:
        if fr.key(x) not in kept:
            _scrap(lambda sf, x=x: sf.polaroid(x, uid))
    return True


def take_down(k):
    """Take one off the fridge; True when it was there. It's kept for its
    Undo (put_back) till the next one comes down."""
    from . import fridge as fr
    from .wrap import _wrap_data
    w = _wrap_data()
    before = fr.clean(w.get("fridge"))
    at = next((i for i, x in enumerate(before) if fr.key(x) == k), None)
    if at is None:
        return False
    _GONE.clear()
    _GONE.update(k=k, item=before[at], i=at, t=time.time())
    w["fridge"] = fr.take_down(before, k)
    _save()
    _scrap(lambda sf: sf.polaroid(before[at], w.get("fridge_uid")))  # 3.9.10: taken down, it's in the scrapbook (it was gone for good)
    return True


def gone():
    """{k, item, i, ago}: the one just taken down, while its Undo shows;
    else None."""
    ago = time.time() - _GONE["t"] if _GONE else UNDO_SECS
    return dict(_GONE, ago=ago) if ago < UNDO_SECS else None


def put_back(k):
    """Undo: the one just taken down goes back where it was, with its spot;
    True when it did."""
    from . import fridge as fr
    from .wrap import _wrap_data
    if _GONE.get("k") != k:
        return False
    w = _wrap_data()
    items = fr.clean(w.get("fridge"))
    if not any(fr.key(x) == k for x in items):
        items.insert(min(_GONE["i"], len(items)), _GONE["item"])
    w["fridge"] = fr.clean(items)
    back = _GONE.get("item")
    _GONE.clear()
    _save()
    if back:
        _scrap(lambda sf: sf.polaroid_back(back, w.get("fridge_uid")))  # on the fridge again: out of the scrapbook
    return True


def move_fridge(k, side, dx, y):
    """Where I dragged a doodle to (fridge.move); True when it was there."""
    from . import fridge as fr
    from .wrap import _wrap_data
    w = _wrap_data()
    before = fr.clean(w.get("fridge"))
    if not any(fr.key(x) == k for x in before):
        return False
    w["fridge"] = fr.move(before, k, side, dx, y)
    _save()
    return True


def note_card_added(*_args):
    """A note added in Anki's Add window: a card of my own."""
    try:
        _bump("own_cards")
    except Exception:
        oops()


def note_bingo(lines, full, week=None):
    """My squad's card: a line made, the whole card. week (3.8.22): the
    card's week and squad, so the year counts each card's lines once."""
    if lines > 0:
        _most("bingo_line", 1)
        if week:
            y = _the_year()
            if lines > y.get("bingo", {}).get(str(week)[:48], 0):
                y.setdefault("bingo", {})[str(week)[:48]] = lines
                _save()
    if full:
        _most("bingo_card", 1)


def note_day(today, entries, studied, due_left):
    """At a refresh: a day with nothing left due (and studied), a run of
    them; a day my whole crew studied (a crewmate whose day is ahead of mine
    studied on their today, my tomorrow); the most crewmates I've had."""
    t = _tallies()
    changed = False
    others = [e for e in entries or [] if not e.get("you") and not e.get("paused")]
    if len([e for e in entries or [] if not e.get("you")]) > t.get("crew", 0):
        t["crew"] = len([e for e in entries or [] if not e.get("you")])
        changed = True
    if studied and due_left == 0 and t.get("clear_last") != today:
        try:
            yday = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
        except ValueError:
            yday = ""
        t["clear_run"] = t.get("clear_run", 0) + 1 if t.get("clear_last") == yday else 1
        t["clear_last"] = today
        t["clear"] = max(t.get("clear", 0), t["clear_run"])
        changed = True
    try:
        soon = (today, (datetime.date.fromisoformat(today) + datetime.timedelta(days=1)).isoformat())
    except ValueError:
        soon = (today,)
    if (studied and others and t.get("crew_day_last") != today
            and all(any(_showed((e.get("days") or {}).get(lb)) for lb in soon) for e in others)):
        t["crew_day"] = t.get("crew_day", 0) + 1
        t["crew_day_last"] = today
        y = _the_year(today)
        y["crew_days"] = y.get("crew_days", 0) + 1
        changed = True
    y = _the_year(today)
    if y.get("worn_last") != today:  # 3.8.22: what Pip wore today, once a day, for Wrapped's "worn most"
        y["worn_last"] = today
        for k in closet.shown(look()):
            y.setdefault("worn", {})[k] = y.get("worn", {}).get(k, 0) + 1
        changed = True
    if changed:
        _save()


def _showed(day):
    from .board import _showed as showed
    try:
        return showed(day)
    except Exception:
        return False


# ---- the revlog: days and hours ----

HISTORY = "closet_days.json"  # 3.9.1: user_files/<profile>/, never sent
SETTLED = 7  # the days before the last week are kept there; the last week is read each time
_RF = {"key": None, "hist": None}  # that file as last read or written (key: its path)


def _buckets(col, lo_ms, hi_ms):
    """{hours before the cutoff: answers} for answers in [lo, hi)."""
    cut = int(col.sched.day_cutoff)
    rows = col.db.all("SELECT CAST((? - id / 1000) / 3600 AS INTEGER), COUNT(*) FROM revlog "
                      "WHERE ease > 0 AND id >= ? AND id < ? GROUP BY 1", cut - 1, lo_ms, hi_ms)
    return {int(h): int(n) for h, n in rows or []}


def _span(col, cut, lo_ms, hi_ms):
    """What the answers in [lo, hi) give the closet, hour by hour: the days
    (Anki's, as labels), the mornings, the evenings, the year turning, and
    how many."""
    hours = _buckets(col, lo_ms, hi_ms)
    end = datetime.date.fromtimestamp(cut)
    morn, eve, turn = closet.hour_sets(datetime.datetime.fromtimestamp(cut - (h + 1) * 3600) for h in hours)
    return {"days": {(end - datetime.timedelta(days=h // 24 + 1)).isoformat() for h in hours},
            "morn": morn, "eve": eve, "turn": turn, "reviews": sum(hours.values())}


CHUNK_MS = 60 * 86400 * 1000   # a history never read comes this much a step (3.11.5), newest first
WINDOW_MS = 60 * 86400 * 1000  # the days before the kept edge that are counted at a launch: a sync that changes them reads it again


def _count(col, lo_ms, hi_ms):
    """The revlog's rows (any ease) in [lo, hi): a count over a short range of its index, never the log."""
    return int(col.db.scalar("SELECT COUNT(*) FROM revlog WHERE id >= ? AND id < ?", lo_ms, hi_ms) or 0)


def _zone():
    return [time.timezone, time.altzone, list(time.tzname)]


def _history(col, cut):
    """3.9.1: the days before the last week as the closet counts them, kept
    in closet_days.json (per profile). A day's hours go in as it settles.
    It's read again when its hours no longer line up with today's (another
    rollover hour or time zone, or DST) or a sync changed the two months
    before its edge (a phone's older answers). 3.11.5: read again never
    means the whole log at once on the main thread (0.4 s on a million
    reviews, at a launch): the newest two months now, the rest two months a
    turn of Anki's loop (_fill_later), the facts filling in as it goes; and
    a launch counts those two months, not the whole log twice. Main thread."""
    hi = (cut - SETTLED * 86400) * 1000
    path = os.path.join(_profile_files(), HISTORY)
    if _RF["key"] != path:
        _RF.update(key=path, hist=_load_history(path))
    h = _RF["hist"]
    ok = bool(h and h["zone"] == _zone() and (cut - h["cut"]) % 86400 == 0 and h["hi"] <= hi)
    if ok and not h["lo"] and h["hi"] == hi and h.get("wn") is not None and _count(col, hi - WINDOW_MS, hi) != h["wn"]:
        ok = False  # a sync brought older answers in
    changed = True
    if not ok:
        lo = _lower(col, hi)
        h = dict(_span(col, cut, lo, hi), cut=cut, zone=_zone(), hi=hi, lo=lo, wn=None)
    elif h["hi"] < hi:
        more = _span(col, cut, h["hi"], hi)
        h = dict(h, cut=cut, hi=hi, wn=None, reviews=h["reviews"] + more["reviews"],
                 turn=h["turn"] or more["turn"], **{k: h[k] | more[k] for k in ("days", "morn", "eve")})
    else:
        changed = False
    if not h["lo"] and h.get("wn") is None:
        h["wn"] = _count(col, hi - WINDOW_MS, hi)
        changed = True
    _RF["hist"] = h
    if changed:
        _save_history(path, h)
    if h["lo"] and not _RF.get("filling"):
        _fill_later(path)
    return h


def _lower(col, below_ms):
    """Where the next step back reads from: two months before, or the log's start when that's within reach."""
    lo = below_ms - CHUNK_MS
    first = int(col.db.scalar("SELECT min(id) FROM revlog") or 0)
    return 0 if lo <= first else lo


def _save_history(path, h):
    store.write_json(path, dict(h, **{k: sorted(h[k]) for k in ("days", "morn", "eve")}))


SAVE_EVERY = 6  # a fill writes its file every so many steps and at the end, not at each (3.11.5)


def _fill_step(col, save=True):
    """Two more months back into the history; True when the log's first day is in."""
    h = _RF["hist"]
    if not h or not h["lo"]:
        return True
    lo = _lower(col, h["lo"])
    more = _span(col, h["cut"], lo, h["lo"])
    h = dict(h, lo=lo, reviews=h["reviews"] + more["reviews"], turn=h["turn"] or more["turn"],
             **{k: h[k] | more[k] for k in ("days", "morn", "eve")})
    _RF["hist"] = h
    if save or not lo:
        _save_history(_RF["key"], h)
    return not lo


def finish(col):
    """The rest of a history being read, now (the suite's; Anki does it a step a turn)."""
    for _ in range(4000):
        if _fill_step(col):
            break


def _fill_later(path):
    from aqt import mw
    from aqt.qt import QTimer
    _RF["filling"] = True
    steps = [0]

    def turn():
        try:
            steps[0] += 1
            if mw.col is None or _RF["key"] != path or _fill_step(mw.col, save=steps[0] % SAVE_EVERY == 0):
                _RF["filling"] = False
                return
            QTimer.singleShot(20, turn)
        except Exception:
            _RF["filling"] = False
            oops()
    QTimer.singleShot(20, turn)


def _load_history(path):
    try:
        with open(path) as f:
            d = json.load(f)
        h = {k: int(d[k]) for k in ("cut", "hi", "reviews", "turn")}
        h["zone"] = d["zone"]
        h["lo"] = int(d.get("lo") or 0)  # how far back it has read (0: all of it); a file from before 3.11.5 is whole
        h["wn"] = int(d["wn"]) if isinstance(d.get("wn"), int) else None
        for k in ("days", "morn", "eve"):
            if not isinstance(d[k], list):
                return None
            h[k] = {str(x) for x in d[k]}
        return h
    except Exception:
        return None


def revlog_facts(col):
    """The facts the revlog gives: days, runs, comebacks, seasons, secrets,
    mornings and evenings, reviews, cards learned, leeches turned around.
    The days before the last week come from closet_days.json (_history);
    the last week's hours, today's among them, are read each time, a small
    query, so a phone's reviews count as soon as they sync."""
    cut = int(col.sched.day_cutoff)
    h = _history(col, cut)
    week = _span(col, cut, h["hi"], cut * 1000)
    out = closet.from_days(h["days"] | week["days"])
    out.update(closet.hour_facts(h["morn"] | week["morn"], h["eve"] | week["eve"], h["turn"] or week["turn"]))
    out["reviews"] = h["reviews"] + week["reviews"]
    out["learned"] = int(col.db.scalar("SELECT COUNT() FROM cards WHERE type IN (2, 3)") or 0)
    out["leeches"] = int(col.db.scalar("SELECT COUNT() FROM cards WHERE lapses >= 8 AND type = 2 "
                                       "AND ivl >= 21 AND queue >= 0") or 0)
    return out


# ---- the board ----

def board_facts(c, entries, me_uid, plans, progress, today, have, finished=(), followed=0):
    """What the board knows: squads (founded one?), plans followed and done,
    a year with my Pip. 3.9.6: finished, the plans this computer saw done
    (a tally: they count once I stop following them too); followed, the
    tally of a plan I made with someone following it, which a plan of mine
    I follow says too (its followers, me among them). Pure over its arguments."""
    squads = [q for q in (c.get("squads") or []) if isinstance(q, dict)]
    out = {"squads": len(squads), "founder": int(any(me_uid and q.get("founder") == me_uid for q in squads)),
           "plans": len(plans or [])}
    exam, done = 0, {str(x) for x in finished or () if x}
    for p in plans or []:
        prog = (progress or {}).get(p.get("id")) or {}
        units = [u for u in (p.get("doc") or {}).get("units") or [] if isinstance(u, dict) and u.get("id")]
        if units and all(int((prog.get(u["id"]) or [0, 0, 0])[2]) and
                         int((prog.get(u["id"]) or [0, 0, 0])[1]) >= int((prog.get(u["id"]) or [0, 0, 0])[2]) for u in units):
            done.add(str(p.get("id") or len(done)))
            evs = [str(e.get("day")) for e in (p.get("doc") or {}).get("events") or [] if isinstance(e, dict) and e.get("day")]
            if evs and max(evs) < today:
                exam += 1
    mine = any(me_uid and p.get("owner") == me_uid and int(p.get("followers") or 0) >= 2 for p in plans or [])
    out.update(plan_done=len(done), plan_exam=exam, followed=max(int(followed or 0), int(mine)))
    first = min(closet.clean_closet(have).values() or [today])
    try:
        out["sev_days"] = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(first)).days
    except ValueError:
        out["sev_days"] = 0
    return out


def facts(c=None):
    """Everything the closet asks, from here. Main thread."""
    c = c or cfg()
    out = dict(_tallies())
    if mw.col:
        try:
            out.update(revlog_facts(mw.col))
        except Exception:
            oops()
    try:
        from . import plan_flow
        from .app import client
        today = _state["labels"][0] if _state["labels"] else datetime.date.today().isoformat()
        out.update(board_facts(c, _state["entries"], client().session.get("user_id"), plan_flow.followed(),
                               _state.get("plan_progress") or {}, today, c.get(CLOSET_KEY),
                               finished=out.get("plans_done") or (), followed=out.get("followed") or 0))
    except Exception:
        oops()
    out["crew"] = max(out.get("crew", 0), len([e for e in _state["entries"] or [] if not e.get("you")]))
    for k in ("cheered", "cheer_days"):
        out[k] = len(out.get(k) or [])
    return out


# ---- what's earned, what's worn ----

def have(c=None):
    return closet.clean_closet((c or cfg()).get(CLOSET_KEY))


def look(c=None):
    """What my Pip has on: things I have, as the closet draws them."""
    c = c or cfg()
    mine = have(c)
    return [k for k in closet.clean(c.get(LOOK_KEY)) if k in mine]


def check(today):
    """At a refresh: anything newly earned goes in the closet (one settings
    save, only when there's something), the newest for the board to say.
    The revlog's older days are kept (_history); the tallies count as they
    happen."""
    c = cfg()
    try:
        f = facts(c)
    except Exception:
        oops()
        return []
    got = closet.new(f, have(c), today)
    if not got:
        return []
    c = dict(c)
    c[CLOSET_KEY] = dict(have(c), **got)
    first = not have()
    save_cfg(c)
    # the day the closet comes, what you'd earned already arrives all at once: one line for it
    _state["closet_new"] = {"keys": list(got), "first": first, "day": today}
    if not first:  # 3.9.10: what Pip earns is kept in the scrapbook (not the day the closet came, all at once)
        for k in got:
            name = closet.BY[k]["name"] if k in closet.BY else ""
            if name:
                _scrap(lambda sf, name=name: sf.moment("pip", f"Pip earned the {name}", "", "hop", today))
    return list(got)


def wear(k):
    """Put a thing on, or take it off. Only what's mine."""
    c = cfg()
    if k not in have(c):
        return False
    c = dict(c)
    c[LOOK_KEY] = closet.wear(look(c), k)
    save_cfg(c)
    return True


def near(c=None):
    return standing(c)[0]


def standing(c=None):
    """(near, progress) for the closet: the few I'm close to, and how far
    along every thing that counts up is. One read of the facts."""
    try:
        f, mine = facts(c), have(c)
        return closet.near(f, mine), closet.progress(f, mine)
    except Exception:
        oops()
        return [], {}


# ---- Halloween week (3.8.22) ----

BATS_SECONDS = 7  # the bats' flight across the line, the day's first board, and a little after


def halloween_view(today, entries, c=None):
    """Halloween week's line for the board (board.halloween_html), or None:
    outside 24 to 31 Oct, with Pip off, or hidden till next year. My days
    are my row's (its eight are the whole week); the cobweb's every row's
    Pip, mine as on my row, a crewmate's as theirs comes (mutual friends'
    looks, the rest plain). The bats fly the day's first board, once."""
    c = c or cfg()
    if not c.get("sev", True):
        return None
    try:
        from .wrap import _wrap_data
        if str(_wrap_data().get("hw_hidden") or "") == str(today)[:4]:
            return None
        me = next((e for e in entries or [] if e.get("you")), None) or {}
        days = me.get("days") or {}
        hw = closet.halloween(today, [lb for lb, d in days.items() if _showed(d)], have(c))
        if hw is None:
            return None
        rows = [look(c) if e.get("you") else e.get("look") for e in entries or []]
        hw["spooky"] = len(rows) if closet.spooky(rows) else 0
        flown = _state.setdefault("hw_bats", {})
        ago = time.time() - flown.setdefault(str(today), time.time())
        hw["bats"] = round(ago, 2) if ago < BATS_SECONDS else None
        return hw
    except Exception:
        oops()
        return None


def hide_halloween(today):
    """The line's ×: hidden till next year's week (the closet keeps the things)."""
    from .wrap import _wrap_data
    _wrap_data()["hw_hidden"] = str(today)[:4]
    _save()


_HOOKED = {"done": False}


def hook():
    """Cards I add in Anki's Add window count as my own."""
    if _HOOKED["done"]:
        return
    _HOOKED["done"] = True
    try:
        from aqt import gui_hooks
        gui_hooks.add_cards_did_add_note.append(note_card_added)
    except Exception:
        oops()

