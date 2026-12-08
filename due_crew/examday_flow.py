"""3.11.5 The exam target's glue (`examday.py` is the pure part): the basket read from the collection, the
forecast (kept for a minute: a board draw doesn't read thirty thousand cards), Today's line, the window, Study
(one filtered deck of today's cards, rescheduled by my answers), a mark from the review screen, and the record
of what was said against what happened. Main thread throughout: the collection is never read from another."""

import datetime
import json
import time

from aqt import mw

from . import app, examday as E, team as T
from .errs import oops
from .words import t

AHEAD_MAX = 120  # days: an exam further off than this has no line yet
KEEP_SECS = 90
_kept = {"key": None, "at": 0.0, "out": None}


def _pf():
    from . import plan_flow
    return plan_flow


def _st():
    return E.clean(_pf()._pcfg().get("exam"))


def _save(st):
    data = _pf()._pcfg()
    data["exam"] = st
    _pf()._psave(data)
    _kept["key"] = None
    share(st)


def share(st=None):
    """What rides my week when I share my exam's set with my crew: its topics and its decks' names (never a card,
    never a mark). Kept in the session for the next sync's week (api.week_doc); off, nothing rides."""
    try:
        from .app import client
        st = st or _st()
        col = mw.col
        if not st.get("share") or not col:
            client().session.pop("exam_set", None)
            return
        b = st["basket"]
        decks = [str(col.decks.name(d) or "").split("::")[-1] for d in b["decks"] if col.decks.get(d, default=False)]
        client().session["exam_set"] = {"tags": b["tags"][:20], "decks": [d for d in decks if d][:10]}
    except Exception:
        oops()


def _aim():
    """(my exam's day, days to it, today) when it's ahead and near enough, else (None, 0, today)."""
    today = _pf()._today() if mw.col else ""
    day = str(app.cfg().get("exam_date") or "")
    try:
        k = (datetime.date.fromisoformat(day) - datetime.date.fromisoformat(str(today))).days
    except ValueError:
        return None, 0, today
    return (day, k, today) if 0 < k <= AHEAD_MAX else (None, 0, today)


def _since(day, today):
    c = app.cfg()
    return T.scope(day, c.get("exam_last"), c.get("exam_since"), today)[0]


def _tag_nids(col, rules):
    if not rules:
        return set()
    return {nid for nid, tags in col.db.all("SELECT id, tags FROM notes WHERE tags != ''") if E.tag_match(tags, rules)}


def _guid_nids(col, guids):
    out = set()
    guids = list(guids)
    for i in range(0, len(guids), 500):
        part = guids[i:i + 500]
        out |= set(col.db.list("SELECT id FROM notes WHERE guid IN (%s)" % ",".join("?" * len(part)), *part))
    return out


def _counts(col, st, first_day, today):
    """Each rule's own cards: {"since": n, ("deck", id): n, ("tag", t): n, "marks": n}."""
    from . import team_flow as TF
    b, out = st["basket"], {}
    cutoff = int(col.sched.day_cutoff)
    if b["since"] and first_day:
        out["since"] = set(TF._first_since(col, "SELECT id FROM cards", TF._since_ms(first_day, cutoff, today)))
    for did in b["decks"]:
        try:
            ids = [int(i) for i in col.decks.deck_and_child_ids(int(did))]
        except Exception:
            ids = []
        out[("deck", did)] = set(col.db.list("SELECT id FROM cards WHERE did IN (%s) OR odid IN (%s)" % (TF._in(ids), TF._in(ids)))) if ids else set()
    for tag in b["tags"]:
        nids = _tag_nids(col, [tag])
        out[("tag", tag)] = set(col.db.list("SELECT id FROM cards WHERE nid IN (%s)" % TF._in(nids))) if nids else set()
    nids = _guid_nids(col, b["marks"])
    out["marks"] = set(col.db.list("SELECT id FROM cards WHERE nid IN (%s)" % TF._in(nids))) if nids else set()
    return out


def _basket(col, st, first_day, today):
    """(the exam's card ids, each rule's count)."""
    from . import team_flow as TF
    sets = _counts(col, st, first_day, today)
    cids = set()
    for s in sets.values():
        cids |= s
    b = st["basket"]
    gone = _guid_nids(col, b["out"]) | _tag_nids(col, b["out_tags"])
    if gone and cids:
        cids -= set(col.db.list("SELECT id FROM cards WHERE nid IN (%s)" % TF._in(gone)))
    return cids, {k: len(v) for k, v in sets.items()}


def _cards(col, cids):
    """Each card as the forecast reads it."""
    from . import team_flow as TF
    ids = TF._in(cids)
    cutoff, sday = int(col.sched.day_cutoff), int(getattr(col.sched, "today", 0) or 0)
    last = dict(col.db.all(f"SELECT cid, max(id) FROM revlog WHERE cid IN ({ids}) AND ease > 0 GROUP BY cid"))
    out, drs = [], []
    for cid, ctype, queue, due, ivl, data, odue, tags in col.db.all(
            f"SELECT c.id, c.type, c.queue, c.due, c.ivl, c.data, c.odue, n.tags FROM cards c JOIN notes n ON n.id = c.nid WHERE c.id IN ({ids})"):
        if queue < 0 or " leech " in f" {str(tags).lower()} ":
            out.append({"cid": cid, "state": "off"})
            continue
        if ctype == 0 or cid not in last:
            out.append({"cid": cid, "state": "new"})
            continue
        try:
            mem = json.loads(data or "{}")
        except ValueError:
            mem = {}
        if not mem.get("s"):
            out.append({"cid": cid, "state": "none"})
            continue
        if mem.get("dr"):
            drs.append(float(mem["dr"]))
        when = int(odue or due)
        out.append({"cid": cid, "state": "ok", "s": float(mem["s"]), "d": float(mem.get("d") or 5.0), "decay": mem.get("decay"),
                    "ago": max((cutoff - int(last[cid]) // 1000) // 86400, 0),
                    "due": (when - sday) if queue == 2 or ctype == 2 and queue != 1 and queue != 3 else 0})
    return out, (sum(drs) / len(drs) if drs else 0.9)


def _secs(col):
    try:
        ms = col.db.scalar("SELECT avg(time) FROM revlog WHERE id >= ? AND type = 1 AND time > 0", (int(col.sched.day_cutoff) - 14 * 86400) * 1000)
        return min(40.0, max(4.0, float(ms or 0) / 1000.0)) if ms else E.SECS
    except Exception:
        return E.SECS


def work(force=False):
    """{view, plan, counts, st, day, k, first_day, cids} for my exam, or None with none ahead."""
    col = mw.col
    day, k, today = _aim()
    if not col or not day:
        return None
    st = _st()
    key = (day, today, json.dumps(st["basket"], sort_keys=True), st["target"], st["every"], st["ceiling"], st["eve"])
    if not force and _kept["key"] == key and time.time() - _kept["at"] < KEEP_SECS:
        return _kept["out"]
    from . import team_flow as TF
    first_day = _since(day, today)
    fsrs = TF._fsrs(col)
    cids, counts = _basket(col, st, first_day, today)
    f = None
    if fsrs and cids:
        cards, dr = _cards(col, cids)
        f = E.forecast(cards, k, st, _secs(col), dr)
    view = E.line_view(f, st, day, k, "", fsrs, empty=not cids)
    out = {"view": view, "plan": f["plan"] if f else [], "counts": counts, "st": st, "day": day, "k": k, "first_day": first_day, "n": len(cids)}
    _kept.update(key=key, at=time.time(), out=out)
    share(st)  # what rides my week, as it is now (a new session after a restart has none)
    if f and view.get("reach") is not None:
        _say(st, day, first_day, view["reach"])
    return out


def _say(st, day, first_day, reach):
    """What was said for this exam, kept once a day (the record's "said")."""
    today = _pf()._today()
    was = st.get("said") or {}
    if was.get("day") == day and was.get("on") == today:
        return
    st["said"] = {"day": day, "on": today, "pct": int(reach), "since": first_day or ""}
    data = _pf()._pcfg()
    data["exam"] = st
    _pf()._psave(data)


def settle():
    """An exam that has passed: what was said against what happened on its cards in the two days up to it, kept
    (the last few). Called at a day's first draw."""
    col = mw.col
    st = _st()
    was = st.get("said")
    today = _pf()._today() if col else ""
    if not col or not was or not today or str(was.get("day") or "") >= str(today):
        return
    try:
        from . import team_flow as TF
        back = (datetime.date.fromisoformat(str(today)) - datetime.date.fromisoformat(str(was["day"]))).days
        cutoff = int(col.sched.day_cutoff)
        end, start = (cutoff - (back - 1) * 86400) * 1000, (cutoff - (back + 2) * 86400) * 1000
        cids, _n = _basket(col, st, was.get("since") or None, today)
        rows = col.db.all(f"SELECT cid, ease, min(id) FROM revlog WHERE id >= ? AND id < ? AND type = 1 AND ease > 0 AND cid IN ({TF._in(cids)}) GROUP BY cid",
                          start, end) if cids else []
        if len(rows) >= 20:
            st["trust"] = (st.get("trust") or []) + [{"day": was["day"], "said": int(was.get("pct") or 0),
                                                      "got": int(round(100.0 * sum(1 for _c, e, _i in rows if e > 1) / len(rows))), "n": len(rows)}]
    except Exception:
        oops()
    st["said"] = None
    _save(st)


def line(c=None):
    """Today's line (due_flow.view's `exam`), or None."""
    try:
        settle()
        w = work()
        return w["view"] if w and w["view"] else None
    except Exception:
        oops()
        return None


def _when(day, k):
    try:
        d = datetime.date.fromisoformat(day)
        nice = f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"
    except ValueError:
        nice = day
    return t("{day} · in {n} days", day=nice, n=k) if k != 1 else t("{day} · tomorrow", day=nice)


def _rows(w):
    """The basket's rows for the window."""
    col, counts, b = mw.col, w["counts"], w["st"]["basket"]
    rows = []
    if w["first_day"]:
        on = b["since"]
        rows.append({"title": t("Everything since my last exam"), "sub": t("First seen from {day} on. The date is in Settings.", day=w["first_day"]),
                     "n": f'{counts.get("since", 0):,}' if on else t("off"), "cmd": "aimset:since:%d" % (0 if on else 1),
                     "tip": t("Leave these out") if on else t("Count these"), "x": "" if on else t("Count these")})
    for i, did in enumerate(b["decks"]):
        name = str(col.decks.name(did) or "?") if col.decks.get(did, default=False) else t("A deck that's gone")
        rows.append({"title": name.split("::")[-1], "sub": t("Deck"), "n": f'{counts.get(("deck", did), 0):,}', "cmd": f"aimdrop:deck:{i}", "tip": t("Take it off")})
    for i, tag in enumerate(b["tags"]):
        rows.append({"title": tag.split("::")[-1].replace("_", " "), "sub": t("Topic"), "n": f'{counts.get(("tag", tag), 0):,}', "cmd": f"aimdrop:tag:{i}", "tip": t("Take it off")})
    if b["marks"]:
        rows.append({"title": t("Marked while reviewing"), "sub": "", "n": f'{counts.get("marks", 0):,}', "cmd": "aimdrop:marks:0", "tip": t("Clear the marks")})
    for i, tag in enumerate(b["out_tags"]):
        rows.append({"title": tag.split("::")[-1].replace("_", " "), "sub": t("Left out"), "n": None, "cmd": f"aimdrop:out:{i}", "tip": t("Count it again")})
    if b["out"]:
        rows.append({"title": t("Cards you said aren't on it"), "sub": "", "n": f'{len(b["out"]):,}', "cmd": "aimdrop:outs:0", "tip": t("Count them again")})
    if not rows:
        rows.append({"title": t("Nothing yet"), "sub": t("Add a deck or a topic."), "n": None})
    # a crewmate's own set, when they share one: Use it puts their topics and decks (the ones I have) on mine
    for e in app._state.get("entries") or []:
        got = e.get("exam_set") if not e.get("you") else None
        if got and e.get("exam_date"):
            n = len(got["tags"]) + len(got["decks"])
            rows.append({"title": t("{name}'s exam", name=str(e.get("name") or "?")), "sub": t("What they say is on it: {n} topics and decks", n=n),
                         "n": None, "cmd": "aimuse:" + str(e.get("user_id") or ""), "tip": t("Put the ones you have on yours"), "x": t("Use it")})
    rows.append({"title": t("Share mine with my crew"), "sub": t("Its topics and decks, by name. Never a card."), "n": None,
                 "cmd": "aimset:share:%d" % (0 if w["st"].get("share") else 1), "tip": t("Share mine with my crew"),
                 "x": t("Stop sharing") if w["st"].get("share") else t("Share")})
    return rows


def use(uid):
    """A crewmate's set onto mine: their topics that my collection has, their decks I have by name."""
    from aqt.utils import tooltip
    col = mw.col
    e = next((x for x in app._state.get("entries") or [] if str(x.get("user_id")) == str(uid) and not x.get("you")), None)
    got = (e or {}).get("exam_set")
    if not col or not got:
        return
    st = _st()
    b = st["basket"]
    have = {x.lower(): x for x in _tags(col)}
    added = 0
    for tag in got["tags"]:
        mine = have.get(tag.lower())
        if mine and mine not in b["tags"] and len(b["tags"]) < E.RULES_MAX:
            b["tags"].append(mine)
            added += 1
    names = {}
    for d in col.decks.all_names_and_ids():
        if not col.decks.is_filtered(int(d.id)):
            names.setdefault(str(d.name).split("::")[-1].lower(), int(d.id))
    for name in got["decks"]:
        did = names.get(name.lower())
        if did and did not in b["decks"] and len(b["decks"]) < E.RULES_MAX:
            b["decks"].append(did)
            added += 1
    _save(st)
    tooltip(t("{n} of theirs are on yours now.", n=added) if added else t("None of theirs match your collection."))
    _redraw()


def open_window(force=True, tries=8):
    if getattr(mw, "state", "") != "deckBrowser":
        mw.moveToState("deckBrowser")
    if not app.board_up():
        from aqt.qt import QTimer
        if tries > 0:
            QTimer.singleShot(250, lambda: open_window(force, tries - 1))
        return
    w = work(force)
    if not w:
        return
    from . import board
    v = dict(w["view"], name=t("Your exam"))
    app.board_eval(board.POP_JS + E.window_js(E.window_view(v, _rows(w), _when(w["day"], w["k"]))))


def study():
    """Today's cards brought forward, in Due Crew's filtered deck (until the exam's day)."""
    w = work(True)
    cids = (w["plan"][0] if w and w["plan"] else [])
    if not cids:
        return False
    from . import team_flow as TF
    return TF.study_deck(t("Exam"), cids, until=w["day"])


def _redraw():
    from .glue.render import _swap
    _swap(app.cfg())
    open_window()


def _tags(col):
    try:
        return sorted(str(x) for x in col.tags.all() if str(x).lower() not in T.ANKI_TAGS)
    except Exception:
        return []


def add(what):
    """Add a deck…, Add a topic…, Leave a topic out…: one of the collection's own, picked from a list."""
    from . import sheets
    col = mw.col
    if not col:
        return
    st = _st()
    b = st["basket"]
    if what == "deck":
        decks = sorted((str(d.name), int(d.id)) for d in col.decks.all_names_and_ids() if not col.decks.is_filtered(int(d.id)) and int(d.id) not in b["decks"])
        if not decks:
            return

        def took(i):
            b["decks"] = (b["decks"] + [decks[i][1]])[:E.RULES_MAX]
            _save(st)
            _redraw()
        sheets.ask_item(t("Add a deck"), t("Its cards, and its subdecks', are on your exam."), [n.replace("::", " › ") for n, _i in decks], took, yes=t("Add"))
        return
    key = "out_tags" if what == "out" else "tags"
    tags = [x for x in _tags(col) if x not in b[key]]
    if not tags:
        return

    def took_tag(i):
        b[key] = (b[key] + [tags[i]])[:E.RULES_MAX]
        _save(st)
        _redraw()
    sheets.ask_item(t("Leave a topic out") if what == "out" else t("Add a topic"),
                    t("A topic is one of the deck's own tags, with everything under it."), [x.replace("::", " › ").replace("_", " ") for x in tags], took_tag,
                    yes=t("Leave out") if what == "out" else t("Add"))


def on_message(cmd, parts):
    """The board's exam commands (duecrew:aim…)."""
    st = _st()
    b = st["basket"]
    arg = parts[2:] if len(parts) > 2 else []
    if cmd == "aimopen":
        return open_window()
    if cmd == "aimstudy":
        return study()
    if cmd == "aimadd" and arg and arg[0] in ("deck", "tag", "out"):
        return add(arg[0])
    if cmd == "aimuse" and arg:
        return use(arg[0])
    if cmd == "aimset" and len(arg) == 2:
        key, val = arg
        if key == "target" and val.isdigit() and E.TARGET_MIN <= int(val) <= E.TARGET_MAX:
            st["target"] = int(val)
        elif key == "every" and val in ("0", "1"):
            st["every"] = val == "1"
        elif key == "eve" and val in ("0", "1"):
            st["eve"] = val == "1"
        elif key == "ceiling" and val.isdigit() and int(val) in E.CEILINGS:
            st["ceiling"] = int(val)
        elif key == "since" and val in ("0", "1"):
            b["since"] = val == "1"
        elif key == "share" and val in ("0", "1"):
            st["share"] = val == "1"
        else:
            return None
        _save(st)
        return _redraw()
    if cmd == "aimdrop" and len(arg) == 2 and arg[1].isdigit():
        kind, i = arg[0], int(arg[1])
        lists = {"deck": "decks", "tag": "tags", "out": "out_tags"}
        if kind in lists and i < len(b[lists[kind]]):
            del b[lists[kind]][i]
        elif kind == "marks":
            b["marks"] = []
        elif kind == "outs":
            b["out"] = []
        else:
            return None
        _save(st)
        return _redraw()
    return None


def mark(card, on=True):
    """On my exam / Not on my exam, from the review screen: the note's guid, into the marks or the left-out."""
    from aqt.utils import tooltip
    guid = card.note().guid
    st = _st()
    b = st["basket"]
    b["marks"] = [g for g in b["marks"] if g != guid]
    b["out"] = [g for g in b["out"] if g != guid]
    if on:
        if len(b["marks"]) >= E.MARKS_MAX:
            tooltip(t("That's {n} marks, the most there can be.", n=f"{E.MARKS_MAX:,}"))
            return
        b["marks"].append(guid)
    else:
        b["out"] = (b["out"] + [guid])[-E.MARKS_MAX:]
    _save(st)
    tooltip(t("On your exam.") if on else t("Not on your exam."))


def reviewer_menu(reviewer, menu):
    """The review screen's More menu and a right-click: On my exam, with an exam ahead."""
    try:
        card = getattr(reviewer, "card", None)
        if card is None or not _aim()[0]:
            return
        marked = card.note().guid in _st()["basket"]["marks"]
        a = menu.addAction(t("Due Crew: not on my exam") if marked else t("Due Crew: on my exam"))
        a.triggered.connect(lambda: mark(card, not marked))
    except Exception:
        oops()
