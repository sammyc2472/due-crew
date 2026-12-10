"""3.11.5 The Test tab's glue (`examday.py` is the pure part): the basket read from the collection, the forecast
(kept for a minute: a board draw doesn't read thirty thousand cards), the tab's view, Study (one filtered deck,
rescheduled by my answers), Later, a mark from the review screen, and the record of what was said against what
happened. Main thread throughout: the collection is never read from another."""

import datetime
import json
import time

from aqt import mw

from . import app, examday as E, team as T
from .errs import oops
from .words import t

AHEAD_MAX = E.SOON  # days: a test further off than this has no tab yet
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
    if not E.shown(st, day, k):
        return None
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
    out = {"plan": f["plan"] if f else [], "late": f["late"] if f else [], "counts": counts, "st": st, "day": day, "k": k,
           "first_day": first_day, "n": len(cids)}
    out["view"] = E.tab_view(f, st, day, k, _when(day), fsrs, _rows(out))
    _kept.update(key=key, at=time.time(), out=out)
    if f and out["view"].get("reach") is not None:
        _say(st, day, first_day, out["view"]["reach"])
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


def tab():
    """The Test tab's view (the You box's `test`), or None when there's no tab now."""
    if not app.cfg().get("exam_date") or getattr(mw.col, "sched", None) is None:
        return None  # no exam set (most people, most days): nothing is read
    try:
        settle()
        w = work()
        return w["view"] if w else None
    except Exception:
        oops()
        return None


def _when(day):
    try:
        d = datetime.date.fromisoformat(day)
        return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"
    except ValueError:
        return str(day)


def _rows(w):
    """What's on it, a row a rule: {title, kind, n, cmd}."""
    col, counts, b = mw.col, w["counts"], w["st"]["basket"]
    rows = []
    if w["first_day"] and b["since"]:
        rows.append({"title": t("Since last exam"), "kind": _when(w["first_day"]), "n": counts.get("since", 0), "cmd": "aimset:since:0"})
    for i, did in enumerate(b["decks"]):
        name = str(col.decks.name(did) or "?") if col.decks.get(did, default=False) else "?"
        rows.append({"title": name.split("::")[-1], "kind": t("deck"), "n": counts.get(("deck", did), 0), "cmd": f"aimdrop:deck:{i}"})
    for i, tag in enumerate(b["tags"]):
        rows.append({"title": tag.split("::")[-1].replace("_", " "), "kind": t("topic"), "n": counts.get(("tag", tag), 0), "cmd": f"aimdrop:tag:{i}"})
    if b["marks"]:
        rows.append({"title": t("Marked"), "kind": "", "n": counts.get("marks", 0), "cmd": "aimdrop:marks:0"})
    for i, tag in enumerate(b["out_tags"]):
        rows.append({"title": tag.split("::")[-1].replace("_", " "), "kind": t("left out"), "n": None, "cmd": f"aimdrop:out:{i}"})
    if b["out"]:
        rows.append({"title": t("Cards left out"), "kind": "", "n": len(b["out"]), "cmd": "aimdrop:outs:0"})
    if w["first_day"] and not b["since"]:
        rows.append({"title": t("Since last exam"), "kind": t("left out"), "n": None, "cmd": "aimset:since:1"})
    return rows


def study():
    """The cards I'd forget by the day, today's part: the overdue and today's early ones, in Due Crew's filtered
    deck (until the test's day), rescheduled by my answers."""
    w = work(True)
    cids = (list(w["late"]) + list(w["plan"][0] if w["plan"] else [])) if w else []
    if not cids:
        return False
    from . import team_flow as TF
    return TF.study_deck(t("Test"), cids, until=w["day"])


def _redraw():
    from .glue.render import _swap
    _swap(app.cfg())


def _tags(col):
    try:
        return sorted(str(x) for x in col.tags.all() if str(x).lower() not in T.ANKI_TAGS)
    except Exception:
        return []


def add(what):
    """+ Deck, + Topic, Leave out: one of the collection's own, picked from a list."""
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
        sheets.ask_item(t("Add a deck"), "", [n.replace("::", " › ") for n, _i in decks], took, yes=t("Add"))
        return
    key = "out_tags" if what == "out" else "tags"
    tags = [x for x in _tags(col) if x not in b[key]]
    if not tags:
        return

    def took_tag(i):
        b[key] = (b[key] + [tags[i]])[:E.RULES_MAX]
        _save(st)
        _redraw()
    sheets.ask_item(t("Leave a topic out") if what == "out" else t("Add a topic"), "", [x.replace("::", " › ").replace("_", " ") for x in tags], took_tag,
                    yes=t("Leave out") if what == "out" else t("Add"))


def later():
    """Later: the tab goes till closer to the day, or for this test."""
    from . import sheets
    day, k, _today = _aim()
    if not day:
        return
    picks = [(n, t("Hide until {n} days before", n=n)) for n in E.LATERS if n and n < k] + [(0, t("Not this test"))]

    def took(i):
        st = _st()
        st["later"] = {"day": day, "until": picks[i][0]}
        _save(st)
        if app.cfg().get("due_tab") == "test":
            c = app.cfg()
            c["due_tab"] = "today"
            app.save_cfg(c)
        _redraw()
    sheets.ask_item(t("Hide the Test tab"), t("It comes back by itself. A new exam date brings it back too."), [x[1] for x in picks], took, yes=t("Hide"))


def on_message(cmd, parts):
    """The board's Test commands (duecrew:aim…)."""
    st = _st()
    b = st["basket"]
    arg = parts[2:] if len(parts) > 2 else []
    if cmd == "aimstudy":
        return study()
    if cmd == "aimlater":
        return later()
    if cmd == "aimadd" and arg and arg[0] in ("deck", "tag", "out"):
        return add(arg[0])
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
    """The review screen's More menu and a right-click: On my exam, with a test near enough for its tab."""
    try:
        card = getattr(reviewer, "card", None)
        if card is None or not _aim()[0]:
            return
        marked = card.note().guid in _st()["basket"]["marks"]
        a = menu.addAction(t("Due Crew: not on my exam") if marked else t("Due Crew: on my exam"))
        a.triggered.connect(lambda: mark(card, not marked))
    except Exception:
        oops()
