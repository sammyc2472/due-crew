"""Due, the glue: what the box above the board shows, from this computer,
and what its clicks do. Main thread: every collection read and the one
leech step happen here; the only requests are the account settings
pushes my own items ride (app.save_cfg), as any setting does.

Account keys (every computer, and the site): `due_items` (my own to-dos),
`due_ticks` (the author's lines I ticked), `due_show` (show it), and
`due_suggest` (suggestions from my own Anki). Per computer, in the config:
`due_tab`, `due_fold` (my Hide/Show for one day; else Due folds
itself once the day is done), and `due_leeches` (recover leeches: it changes this
collection, so it's this computer's to say). Per profile, beside the
plans (plans.json): the day's dismissed suggestions and what recovering
leeches did today.
"""

import datetime
import time
from urllib.parse import unquote

from aqt import mw
from aqt.utils import tooltip

from . import app
from . import due as D
from . import plans as P
from .app import _state, cfg, save_cfg
from .errs import oops
from .words import lang as _lang, later as _later, t as _t


def _tn(one, many, count, **names):
    """words.tn with the count's comma ("1,204 cards"): {n} is the count unless it's given."""
    names.setdefault("n", f"{int(count):,}")
    return _t(one if int(count) == 1 else many, **names)

AGAIN_MIN = 10  # today's misses before the box suggests going over them
LEECH_MIN = 3  # new leeches this week before it suggests a look
RECOVER_MAX = 200  # leeches recovered in a morning, at most
REVIEWS_FRESH = 30.0  # seconds a reviews-due count is good for


def _pf():
    from . import plan_flow
    return plan_flow


def _today():
    return _state["labels"][0] if _state.get("labels") else ""


def on(c):
    return bool(c.get("due_show", True))


def _items(c):
    return D.clean_items(c.get("due_items"))


def _ticks(c):
    return D.clean_ticks(c.get("due_ticks"))


def _save(c, items=None, ticks=None):
    if items is not None:
        c["due_items"] = items
    if ticks is not None:
        c["due_ticks"] = ticks
    save_cfg(c)  # an account key: pushed, newest save wins


# ---- what the box shows ----

def plan_dates(today):
    """(dates, events, review days) from the plans I follow and run here, as
    due.view takes them: each date with my numbers and its parts."""
    pf = _pf()
    prog = _state.get("plan_progress") or {}
    parts = _state.get("plan_parts") or {}
    sibs = _state.get("plan_sibs") or {}
    later = _state.get("plan_later") or {}
    state = pf._state_cfg()
    end = D.iso(D.d(today) + datetime.timedelta(days=D.AHEAD))
    dates, events, reviews = [], [], []
    for p in pf.followed():
        st = state.get(p["id"])
        if p.get("paused") or not st or not mw.col or not pf._deck_ok(mw.col, st.get("deck_id")):
            continue
        doc, title = p["doc"], P.plan_title(p)
        named = {x["id"]: x for x in P.units(P.with_picks(doc, (_state.get("plan_picks") or {}).get(p["id"])))}  # 3.8.1
        evs = {e.get("id"): e for e in doc.get("events") or [] if isinstance(e, dict)}
        applied = st.get("applied") or {}
        crew, followers = p.get("crewDone"), int(p.get("followers") or 0)  # 3.9.5: crewDone only from three counted
        upd = (_state.get("plan_updates") or {}).get(p["id"]) or {}
        own = P.own_pace(p)  # 3.8.0: the dates I opened are today's, till seen; nothing is behind or upcoming
        own_days = st.get("own_opened") or {}
        # round five: what a date's details say and offer, as the Plans tab's week had it
        moved, shut = p.get("moved") or {}, pf._shut_dates(p, st, prog.get(p["id"]))
        lee, miss = st.get("leeches") or {}, st.get("missing") or {}
        for u in P.units(doc):
            opens = str(u.get("opens") or "")
            a = applied.get(u["id"])
            pr = (prog.get(p["id"]) or {}).get(u["id"])
            o, s, t = pr or [0, 0, 0]
            if own:
                if not P.opened_here(applied, u, prog.get(p["id"]) or {}):
                    continue
                if int(t) and int(s) >= int(t) and own_days.get(u["id"]) != today:
                    continue
                opens = today
            if not opens or opens > end:
                continue
            # 3.7.2: an even date (or a 3.2 schedule) opens in slices and is
            # applied only when its window ends: while it runs, what's due is
            # what has opened so far
            running = not a and int(o) > 0 and bool(u.get("even") or p.get("sched"))
            if opens < today and (not (a or running) or str(a).startswith("skip:")):
                continue  # never opened here (followed after it): not mine to be behind on
            if not int(t) and opens < today and not u.get("todo"):
                continue  # nothing of it in my deck: nothing to be behind on
            ev = evs.get(u.get("for"))
            m = miss.get(u["id"]) if isinstance(miss.get(u["id"]), (list, tuple)) else None
            dates.append({"pid": p["id"], "uid": u["id"], "plan": title, "name": str(u.get("name") or "?"),
                          "opens": opens, "seen": int(s),
                          "later": int((later.get(p["id"]) or {}).get(u["id"]) or 0),  # 3.9.3: back later today
                          "total": int(o) if running else int(t) or (P.unit_total(u) if opens > today else 0),
                          # counted here and nothing of it in my deck: done once it's open (3.7.2)
                          "counted": pr is not None and opens <= today,
                          "parts": (parts.get(p["id"]) or {}).get(u["id"]) or [],
                          "sibs": (sibs.get(p["id"]) or {}).get(u["id"]),
                          "todo": [x for x in u.get("todo") or [] if isinstance(x, dict)],
                          "what": P.topics_line([u]), "topics": P.topic_view([named.get(u["id"], u)]),  # 3.8.0: each a link
                          "rm": P.topic_remarks(doc, [named.get(u["id"], u)]),  # 3.8.1: the authors' notes under its topics
                          "crew": [int(crew.get(u["id"]) or 0), followers] if isinstance(crew, dict) and followers > 1 else None,
                          "prep": str(ev.get("name") or "") if ev else None,
                          # 3.8.1: a date after its event reinforces it ("after Heme quiz"); Study
                          # on a date with cards open (a Due Crew deck of them); view() adds both to its row
                          "after": bool(ev) and P.reinforces(doc, u) is not None,
                          "study": opens <= today and int(o) > 0,
                          # 3.7.3: an author's update adds to it, waiting for Open (its count when it's
                          # the only date the update touches; -1: one of several)
                          "upd": (0 if u["id"] not in (upd.get("units") or []) else
                                  int(upd.get("n") or 0) if len(upd["units"]) == 1 else -1),
                          "own": own, "moved": bool(moved.get(u["id"])), "shut": opens <= today and u["id"] in shut,
                          # what it left shut when it opened: its leeches (Browse) and picks this copy hasn't
                          "why": {"lee": int(lee.get(u["id"]) or 0), "miss": int(m[0]) if m else 0} if a else None})
        for e in evs.values():
            if today <= str(e.get("day") or "") <= end:
                events.append({"day": e["day"], "name": str(e.get("name") or "?"), "plan": title})
        for r in doc.get("reviews") or []:
            if isinstance(r, dict) and today <= str(r.get("day") or "") <= end:
                reviews.append({"day": r["day"], "plan": title})
    return dates, events, reviews


def plan_every(today):
    """3.8.0: the weekly lines of the plans I follow and run here, as
    due.view takes them: {pid, plan, first, last, lines}, from my first date
    to my last (or the plan's last event or end date, if later)."""
    pf = _pf()
    state = pf._state_cfg()
    out = []
    for p in pf.followed():
        st = state.get(p["id"])
        doc = p["doc"]
        lines = [x for x in doc.get("every") or [] if isinstance(x, dict)]
        if not lines or p.get("paused") or not st or not mw.col or not pf._deck_ok(mw.col, st.get("deck_id")):
            continue
        days = [str(u.get("opens") or "") for u in P.units(doc) if u.get("opens")]
        if not days:
            continue
        ends = days + [str(e.get("day") or "") for e in doc.get("events") or [] if isinstance(e, dict)]
        ends += [str(doc["end"])] if doc.get("end") else []
        out.append({"pid": p["id"], "plan": P.plan_title(p), "first": min(days), "last": max(ends), "lines": lines})
    return out


def _every_line(key, today, any_day=False):
    """(plan, line) for a weekly line's key, on today (or any day), else (None, None)."""
    pid = key.split(":")[0]
    for p in plan_every(today):
        if p["pid"] == pid:
            keys = D.every_keys(pid, p["lines"])
            if key in keys and (any_day or D.every_on(p, p["lines"][keys.index(key)], today)):
                return p, p["lines"][keys.index(key)]
    return None, None


_TREE = {"key": None, "at": 0.0, "until": 0.0, "tree": None}


def deck_tree(col):
    """3.9.1: Anki's deck tree with its counts, read again only once it can
    have changed: the collection did (every answer and op moves col.mod),
    the day turned, or a learning card came inside Anki's learn-ahead (the
    clock moves that count, not a change). Due's reviews, a plan's due and
    the bingo's week share one read (each had its own: 8 to 17 ms on 35,000
    cards, again after every refresh)."""
    mod, now = getattr(col, "mod", None), time.time()
    key = (app.generation, id(col), mod)
    if mod is not None and _TREE["key"] == key and _TREE["at"] <= now < _TREE["until"]:
        return _TREE["tree"]
    tree = col.sched.deck_due_tree()
    try:
        # a learning card counts once it's due within the learn-ahead (preview cards too)
        ahead = int(col.get_config("collapseTime", 1200) or 0)
        nxt = col.db.scalar("SELECT min(due) FROM cards WHERE queue IN (1, 4) AND due >= ?", int(now) + ahead)
        until = min(float(col.sched.day_cutoff), float(nxt) - ahead if nxt else float("inf"))
    except Exception:
        until = 0.0  # can't say when it changes: read again next time
    _TREE.update(key=key, at=now, until=until, tree=tree)
    return tree


def _reviews():
    """{due, done}: what Anki shows now across my decks (Study today's
    walk), answers today; and 3.9.3's bars
    (bars()): the reviews' whole, through, later, left, back and at, and the
    new cards' (`new`, and `other`: started today outside today's plan
    dates). Cached a little: the board redraws often."""
    hit = _state.get("due_reviews")
    if hit and time.time() - hit[0] < REVIEWS_FRESH:
        return hit[1]
    out = None
    try:
        tree = deck_tree(mw.col)
        due = sum(int(n.review_count) + int(n.learn_count) for n in tree.children)
        start = (mw.col.sched.day_cutoff - 86400) * 1000
        done = int(mw.col.db.scalar("SELECT count() FROM revlog WHERE id >= ? AND ease > 0", start) or 0)
        now = int(time.time())
        ahead = int(mw.col.get_config("collapseTime", 1200) or 0)
        out = {"due": due, "done": done}
        try:
            got = bars(mw.col, tree, now, ahead, set(_state.get("plan_today") or ()))
        except Exception:
            oops()  # the count alone, as before 3.9.3
            got = {}
        when = got.pop("_first", 0)
        if got.pop("first", False):
            _flip_at(int(when) - ahead)
        out.update(got)
    except Exception:
        oops()
    _state["due_reviews"] = (time.time(), out)
    return out


def _misses(col):
    """3.9.5: today's misses: the reviews I answered Again today (a card
    once, first missed first), the reviews I answered today, and where they
    were (_miss_topics). Main thread. Worked out again only when the log
    has a new answer (or lost one, to Undo): a board's redraw reads one row."""
    start = (int(col.sched.day_cutoff) - 86400) * 1000
    key = (start, col.db.scalar("SELECT max(id) FROM revlog"))
    hit = _state.get("due_misses")
    if hit and hit[0] == key:
        return hit[1]
    cids = [int(c) for c, _m in col.db.all("SELECT cid, min(id) FROM revlog WHERE id >= ? AND ease = 1 AND type = 1 "
                                           "GROUP BY cid ORDER BY 2", start)]
    out = {"n": len(cids), "cids": cids[:500],
           "reviews": int(col.db.scalar("SELECT count(DISTINCT cid) FROM revlog WHERE id >= ? AND ease > 0 AND type = 1",
                                        start) or 0)}
    out["topics"], out["elsewhere"] = _miss_topics(col, cids)
    _state["due_misses"] = (key, out)
    return out


def bars(col, tree, now, ahead, plan_cids=()):
    """3.9.3: the Today box's bars, from today's answers and today's learning
    cards. A card is through for today once it's answered and next due
    tomorrow or later; later: answered, back later today.

    Reviews are the cards due from before today: reviews, relearning, and
    learning carried over from an earlier day (whole: those I've answered
    today and the ones still due). New cards are the ones I started today
    (a first answer of a new card), and what Anki's limits still give;
    `other`, the ones I started today that none of today's plan dates holds
    (plan_cids). back/at: reviews back later today, past Anki's learn-ahead,
    and the first one's time. first/_first: any learning card back later
    today, for the box's one timer."""
    cut, day = int(col.sched.day_cutoff), int(col.sched.today)
    start = (cut - 86400) * 1000
    first = {}  # cid -> (its first answer today's type, last interval)
    for cid, kind, last in col.db.all("SELECT cid, type, lastIvl FROM revlog WHERE id >= ? AND ease > 0 ORDER BY id", start):
        first.setdefault(int(cid), (int(kind), int(last or 0)))
    fresh = {c for c, (kind, last) in first.items() if kind == 0 and last == 0}  # a new card's first answer
    tops = {}  # deck id -> its top deck's (id, name), from Anki's tree

    def walk(node, top):
        tops[int(node.deck_id)] = top
        for ch in node.children:
            walk(ch, top)
    for ch in tree.children:
        walk(ch, (int(ch.deck_id), str(getattr(ch, "name", "") or "")))
    rv = {"through": 0, "later": 0}
    nw, ot = {}, {}  # top deck id -> [through, later]
    if first:
        ids = ",".join(str(c) for c in first)
        for cid, queue, due, did in col.db.all(f"SELECT id, queue, due, did FROM cards WHERE id IN ({ids})"):
            queue, due = int(queue), int(due or 0)
            k = "later" if (queue == 1 and due < cut) or (queue in (2, 3) and due <= day) else "through"
            if int(cid) not in fresh:
                rv[k] += 1
                continue
            top = tops.get(int(did), (0, ""))
            for got, on in ((nw, True), (ot, int(cid) not in plan_cids)):
                if on:
                    got.setdefault(top, [0, 0])[k == "later"] += 1
    # what's still due today and not yet answered: reviews by Anki's limits,
    # and (re)learning cards, which no limit holds back
    todo_r = sum(int(n.review_count) for n in tree.children)
    left = todo_r
    back, at, any_at = 0, None, None
    for cid, queue, due in col.db.all("SELECT id, queue, due FROM cards WHERE (queue = 1 AND due < ?) OR (queue = 3 AND due <= ?)",
                                      cut, day):
        cid, queue, due = int(cid), int(queue), int(due or 0)
        if queue == 1 and due > now + ahead:
            any_at = due if any_at is None else min(any_at, due)
        if cid in fresh:
            continue
        if cid not in first:
            todo_r += 1
        if queue == 3 or due <= now + ahead:
            left += 1
        else:
            back += 1
            at = due if at is None else min(at, due)
    answered = rv["through"] + rv["later"]
    t = time.localtime(at) if at else None
    out = {"whole": answered + todo_r, "through": rv["through"], "later": rv["later"], "left": left, "back": back,
           "at": f"{t.tm_hour}:{t.tm_min:02d}" if t else "", "first": any_at is not None, "_first": any_at or 0}
    decks = []
    for ch in tree.children:
        top = (int(ch.deck_id), str(getattr(ch, "name", "") or ""))
        th, lt = nw.get(top, [0, 0])
        more = int(getattr(ch, "new_count", 0) or 0)
        if th + lt + more:
            decks.append([top[1], th, th + lt + more, lt])
    out["new"] = {"through": sum(d[1] for d in decks), "later": sum(d[3] for d in decks),
                  "whole": sum(d[2] for d in decks), "decks": decks}
    od = [[name, th, th + lt, lt] for (_d, name), (th, lt) in ot.items() if name]
    out["other"] = {"through": sum(d[1] for d in od), "later": sum(d[3] for d in od),
                    "whole": sum(d[2] for d in od), "decks": sorted(od, key=lambda d: -d[2])}
    return out


def _flip_at(when):
    """3.8.0: when the first learning card comes back (inside Anki's
    learn-ahead), Reviews says it's due: one timer, the earliest, redraws
    the box while the Decks screen shows it. Gone with the profile."""
    pending = _state.get("back_timer")
    if pending and pending[0] <= when and pending[1] == app.generation:
        return
    gen = app.generation
    _state["back_timer"] = (when, gen)
    delay = max(5, min(when - int(time.time()), 86400)) * 1000 + 2000

    def fire():
        if _state.get("back_timer") != (when, gen) or app.generation != gen:
            return
        _state["back_timer"] = None
        _state["due_reviews"] = None
        if getattr(mw, "state", "") == "deckBrowser":
            _swap(cfg())
    try:
        from aqt.qt import QTimer
        QTimer.singleShot(int(delay), fire)
    except Exception:
        oops()


def _day_state():
    pc = _pf()._pcfg()
    st = pc.get("due") if isinstance(pc.get("due"), dict) else {}
    if st.get("day") != _today():
        st = {"day": _today(), "dismissed": [], "recovered": []}
    return pc, st


def _put_day(pc, st):
    pc["due"] = st
    _pf()._psave(pc)


def suggestions(c, today):
    """At most two, from my own Anki: today's misses, new leeches."""
    if not c.get("due_suggest", True) or not mw.col:
        return []
    _pc, st = _day_state()
    gone = set(st.get("dismissed") or [])
    # every render asks; the answer changes only when the collection does
    key = (getattr(mw.col, "mod", None), _today(), tuple(sorted(gone)), bool(c.get("due_leeches")), _lang())
    hit = _state.get("due_suggest")
    if key[0] is not None and hit and hit[0] == key:
        return list(hit[1])
    out = []
    try:
        # 3.8.0: today's misses are Study today's last step, not a suggestion of their own
        # (3.9.5: they're under the Reviews row once it's done)
        if not c.get("due_leeches"):
            week = (mw.col.sched.day_cutoff - 8 * 86400) * 1000
            lee = int(mw.col.db.scalar(
                "SELECT count(DISTINCT c.nid) FROM cards c JOIN notes n ON n.id = c.nid "
                "WHERE (' ' || lower(n.tags) || ' ') LIKE '% leech %' "
                "AND c.id IN (SELECT cid FROM revlog WHERE id >= ? AND ease = 1)", week) or 0)
            if lee >= LEECH_MIN and "leeches" not in gone:
                out.append({"key": "leeches", "text": _t("{n} new leeches this week", n=f"{lee:,}"), "go": _t("See them")})
    except Exception:
        oops()
    _state["due_suggest"] = (key, out[:2])
    return out[:2]


MISS_TOPICS = 3  # today's misses named by part: the three with the most, the rest "elsewhere"


def _miss_topics(col, cids):
    """3.9.5: today's misses by the map's parts for the deck I reviewed most
    today (team_flow.deck_map, its top level): ([(part, [cid])] the
    MISS_TOPICS with the most, how many fall elsewhere), or ([], 0) when
    they don't split (one part, or no map). Worked out again only when the
    misses change. Main thread."""
    key = (_today(), tuple(cids))
    hit = _state.get("due_miss_topics")
    if hit and hit[0] == key:
        return hit[1]
    out = ([], 0)
    try:
        did = _today_deck(col) if cids else None
        if did:
            from . import team, team_flow
            tiles, _missed = team_flow.deck_map(did)
            left, groups = set(cids), []
            for t in tiles:
                inside = set(team.tile_cards(t))
                got = [c for c in cids if c in left and c in inside]
                if got:
                    groups.append((str(t.get("name") or ""), got))
                    left -= set(got)
            groups.sort(key=lambda g: -len(g[1]))
            if len(groups) > 1:
                top = groups[:MISS_TOPICS]
                out = (top, len(cids) - sum(len(g) for _n, g in top))
    except Exception:
        oops()
    _state["due_miss_topics"] = (key, out)
    return out


def _today_deck(col):
    """The top deck I reviewed most today (a Due Crew deck's cards count for their home deck), or None."""
    start = (int(col.sched.day_cutoff) - 86400) * 1000
    roots = {}
    for did, n in col.db.all("SELECT CASE WHEN c.odid THEN c.odid ELSE c.did END, count() FROM revlog r "
                             "JOIN cards c ON c.id = r.cid WHERE r.id >= ? AND r.ease > 0 GROUP BY 1", start):
        root = str(col.decks.name(int(did)) or "").split("::")[0]
        if root:
            roots[root] = roots.get(root, 0) + int(n)
    for root, _n in sorted(roots.items(), key=lambda x: (-x[1], x[0].lower())):
        rid = col.decks.id_for_name(root)
        if rid:
            return int(rid)
    return None


def notes():
    _pc, st = _day_state()
    n = len(st.get("recovered") or [])
    # 3.9.3: one card is "it": "Recovered 1 leech as a new card · See it"
    text = _t("Recovered {n} leeches as new cards", n=f"{n:,}") if n != 1 else _t("Recovered 1 leech as a new card")
    return [{"key": "recovered", "text": text, "go": _t("See them") if n != 1 else _t("See it")}] \
        if n and "recovered" not in (st.get("dismissed") or []) else []


YOU_TABS = D.TABS + ("plans", "insights", "party")  # 3.8.0: the You bubble's tabs, Due's lists first; 3.9.5: Pip Party


def you_tab(c):
    """The You bubble's tab on this computer (`due_tab`), Today when unknown."""
    tab = c.get("due_tab")
    return tab if tab in YOU_TABS else "today"


def folded(c, v):
    """The bubble folded or open: Due's own rule with its lists on (v), else
    my Hide/Show for today."""
    if v:
        return bool(v.get("folded"))
    choice = c.get("due_fold")
    return isinstance(choice, dict) and choice.get("day") == _today() and bool(choice.get("folded"))


def view(c):
    """due.view for the board, or None when the box is off or there's no day yet."""
    today = _today()
    if not on(c) or not today:
        return None
    try:
        dates, events, revs = plan_dates(today)
        items = D.prune(_items(c), today)
        v = D.view(today, dates, items, _ticks(c), tab=c.get("due_tab", "today"), events=events,
                   review_days=revs, reviews=_reviews() if mw.col else None,
                   suggestions=suggestions(c, today), notes=notes(), every=plan_every(today))
        v["folded"] = D.fold_state(c.get("due_fold"), v, today)
        v["done"] = D.done_for_today(v)
        # 3.8.0: the morning's line, with Not today; 3.8.1: and what it opened, by date
        v["opened"] = _pf().opened_view() if mw.col else None
        more = {(x["pid"], x["uid"]): x for x in dates}
        for r in v.get("rows") or []:
            x = more.get((r.get("pid"), r.get("uid"))) if r.get("kind") == "plan" else None
            if x:  # 3.8.1: what due.view's rows don't carry: "after" its event, Study
                r["after"], r["study"] = bool(x.get("after")), bool(x.get("study"))
        # 3.9.5: today's misses, under a done Reviews row
        rv = next((r for r in v.get("rows") or [] if r.get("kind") == "reviews"), None)
        v["misses"] = _misses(mw.col) if mw.col and rv and rv.get("done") else None
        # 3.11.5: my exam's line (examday): what I'd know on the day, and today's part
        from . import examday_flow
        v["exam"] = examday_flow.line(c) if mw.col else None
        # 3.8.1: "Fifteen?", when the day hasn't started by my usual time
        from . import rooms
        v["nudge"] = rooms.nudge(c, v, _day_state()[1].get("dismissed") or ())
        v["nudge_sev"] = rooms.nudge_sev() if v["nudge"] else None
    except Exception:
        oops()
        return None
    v["toast"] = _toast()
    return v


def _toast():
    t = _state.get("due_toast")
    if t and time.time() - t[0] < 20:
        return t[1]
    _state["due_toast"] = None
    return None


# ---- the morning and the refresh ----

def parts(col, idxs, today):
    """Main thread, with the refresh's deck reads: each date's resources
    (P.parts) for the dates the box shows today and behind."""
    if not today:
        return
    pf = _pf()
    state = pf._state_cfg()
    out, sibs, later = {}, {}, {}  # sibs: {pid: {uid: [counted, buried today]}}; later: {pid: {uid: n}}
    on_today = set()  # 3.9.3: the cards of today's dates, so the box's Other new cards are the rest
    for p in pf.followed():
        st = state.get(p["id"])
        if p.get("paused") or not st or not pf._deck_ok(col, st.get("deck_id")):
            continue
        idx = pf._index(col, st, idxs)
        applied = st.get("applied") or {}
        doc = p["doc"]
        prog = (_state.get("plan_progress") or {}).get(p["id"]) or {}
        for u in P.units(doc):
            opens = str(u.get("opens") or "")
            a = applied.get(u["id"])
            running = (not a and int((prog.get(u["id"]) or [0])[0]) > 0
                       and bool(u.get("even") or p.get("sched")))  # an even date part open (3.7.2)
            if P.own_pace(p):  # 3.8.0: at my own pace, the dates I opened
                opens = today if P.opened_here(applied, u, prog) else "9999"
            if opens == today or (opens < today and (a or running) and not str(a).startswith("skip:")):
                got = P.parts(idx, u, pf._swap(st), doc)
                if got:
                    out.setdefault(p["id"], {})[u["id"]] = got
                cids = idx.match(u, pf._swap(st), doc)
                sib = idx.siblings(cids)
                if sib[0]:
                    sibs.setdefault(p["id"], {})[u["id"]] = list(sib)
                back = len(cids & idx.again)  # 3.9.3: seen, back later today: not through for today
                if back:
                    later.setdefault(p["id"], {})[u["id"]] = back
                if opens == today:
                    on_today |= cids
    _state["plan_parts"] = out
    _state["plan_sibs"] = sibs
    _state["plan_later"] = later
    _state["plan_today"] = sorted(on_today)


def leech_sets(rows, limits, out=()):
    """(deck, eight, extra): the leeches Recover takes, of rows [(card id,
    note id, lapses, queue, its home deck)] of notes tagged leech whose
    card lapsed. A suspended one always; one Anki kept in my reviews (Tag
    Only) at its deck's leech count (limits: {deck id: (leech count,
    action)}, leech_flow._limits; 3.9.3, the maintainer's pick A: one meaning of a
    leech, as Insights' Leeches counts them), or at 8 lapses (Recover's
    line until 3.9.3); extra: the ones only the deck's count takes. None I
    left out (Leeches' Leave it out). Pure."""
    deck, eight = [], []
    for cid, _nid, lapses, queue, did in rows:
        cid, lapses = int(cid), int(lapses or 0)
        if cid in out or lapses <= 0:
            continue
        if int(queue) == -1:
            deck.append(cid)
            eight.append(cid)
            continue
        if lapses >= int((limits.get(int(did)) or (8, 0))[0]):
            deck.append(cid)
        if lapses >= 8:
            eight.append(cid)
    has = set(eight)
    return deck, eight, [c for c in deck if c not in has]


def _leech_rows(col):
    return col.db.all(
        "SELECT c.id, c.nid, c.lapses, c.queue, CASE WHEN c.odid THEN c.odid ELSE c.did END FROM cards c "
        "JOIN notes n ON n.id = c.nid WHERE (' ' || lower(n.tags) || ' ') LIKE '% leech %' AND c.lapses > 0 "
        "ORDER BY c.id LIMIT 20000")


def leech_plan(col, out=()):
    """(deck, eight, extra, counts): leech_sets over this collection, and the
    leech counts of the decks the extra ones are in (for the question)."""
    from . import leech_flow
    rows = _leech_rows(col)
    limits = leech_flow._limits(col, {int(r[4]) for r in rows}, {})
    deck, eight, extra = leech_sets(rows, limits, out)
    of = {int(r[0]): int(r[4]) for r in rows}
    counts = sorted({int(limits[of[c]][0]) for c in extra if of.get(c) in limits})
    return deck, eight, extra, counts


def recover_leeches(col, label=_later("Due Crew: recover leeches"), cap=RECOVER_MAX, cids=None, reach="deck", out=()):
    """Leeches back as new cards: the leech tag off, unsuspended, and reset
    (Anki's own Forget, back to their place among the new cards), as one
    undo step. A leech: leech_sets' (by its deck's leech count; reach
    "eight", Recover's 8 lapses, for one who said Not these), or these
    cids. A note's other cards are left alone. Returns the card ids."""
    if cids is None:
        deck, eight, _extra, _n = leech_plan(col, out)
        cids = eight if reach == "eight" else deck
    cids = [int(c) for c in cids][:int(cap)]
    if not cids:
        return []
    nids = sorted({int(n) for n in col.db.list(f"SELECT nid FROM cards WHERE id IN ({','.join(map(str, cids))})")})
    pos = None
    if hasattr(col, "add_custom_undo_entry"):
        try:
            pos = col.add_custom_undo_entry(_t(label))
        except Exception:
            pos = None
    col.tags.bulk_remove(nids, "leech")
    col.sched.unsuspend_cards(cids)
    col.sched.schedule_cards_as_new(cids, restore_position=True, reset_counts=True)
    if pos is not None and hasattr(col, "merge_undo_entries"):
        try:
            col.merge_undo_entries(pos)
        except Exception:
            pass
    return cids


def _left_out():
    try:
        from . import leech_flow
        return leech_flow._out()
    except Exception:
        return set()


def morning(c):
    """Once per Anki day, at the refresh: recover leeches when asked. Only on
    the Decks screen: mid-review its undo step would sit on my last answer
    (as the plans' morning waits for Decks). 3.9.3: by each
    deck's own leech count. The first morning that would take leeches
    Recover's old line (8 lapses) left in my reviews, it takes what it
    always took and asks once about the rest (this profile's plans.json,
    `leech_reach`: "deck", or "eight" after Not these; switching Recover
    off and on asks again)."""
    if not c.get("due_leeches") or not mw.col or not _today() or getattr(mw, "state", "") != "deckBrowser":
        return
    pc, st = _day_state()
    if st.get("leeches_done"):
        return
    st["leeches_done"] = True
    ask = None
    try:
        reach = pc.get("leech_reach")
        deck, eight, extra, counts = leech_plan(mw.col, _left_out())
        if reach is None and not extra:
            reach = pc["leech_reach"] = "deck"  # nothing the old line left: the deck's count, no question
        if reach is None:
            ask = (len(extra), counts)
        st["recovered"] = recover_leeches(mw.col, cids=eight if reach != "deck" else deck)
    except Exception:
        oops()
        st["recovered"] = []
    _put_day(pc, st)
    if st["recovered"]:
        _pf()._after_change()
    if ask:
        from aqt.qt import QTimer
        QTimer.singleShot(0, lambda: ask_reach(*ask))


def ask_reach(n, counts):
    """The one question: the leeches only the deck's count takes, learned
    fresh too (one undo step), or Not these (Recover keeps to 8 lapses)."""
    from . import sheets
    gen = app.generation
    if len(counts) == 1:
        said = _tn("Anki tagged it at your deck's leech count ({lapses} lapses) and kept it in your reviews. Recover took only "
                   "suspended leeches and ones at 8 lapses. Edit › Undo puts it back.",
                   "Anki tagged them at your deck's leech count ({lapses} lapses) and kept them in your reviews. Recover took only "
                   "suspended leeches and ones at 8 lapses. Edit › Undo puts them back.", n, lapses=counts[0])
    else:
        said = _tn("Anki tagged it at your decks' leech counts and kept it in your reviews. Recover took only "
                   "suspended leeches and ones at 8 lapses. Edit › Undo puts it back.",
                   "Anki tagged them at your decks' leech counts and kept them in your reviews. Recover took only "
                   "suspended leeches and ones at 8 lapses. Edit › Undo puts them back.", n)
    sheets.confirm(_tn("Learn {n} more leech fresh?", "Learn {n} more leeches fresh?", n), said,
                   _t("Learn them fresh") if n != 1 else _t("Learn it fresh"),
                   lambda: gen == app.generation and set_reach(True),
                   no=lambda: gen == app.generation and set_reach(False), no_label=_t("Not these"))


def set_reach(wide):
    """The question's answer, for good (on this profile): the deck's count,
    and today's extra ones now; or Recover's 8 lapses."""
    pc = _pf()._pcfg()
    pc["leech_reach"] = "deck" if wide else "eight"
    _pf()._psave(pc)
    if not wide or not mw.col:
        return
    _deck, _eight, extra, _n = leech_plan(mw.col, _left_out())
    try:
        got = recover_leeches(mw.col, cids=extra)
    except Exception:
        oops()
        return
    pc, st = _day_state()
    st["recovered"] = list(st.get("recovered") or []) + got
    st["dismissed"] = [d for d in st.get("dismissed") or [] if d != "recovered"]
    _put_day(pc, st)
    if got:
        _pf()._after_change()
        tooltip(_t("{n} leeches back as new cards. Edit › Undo puts them back.", n=f"{len(got):,}") if len(got) != 1
                else _t("1 leech back as a new card. Edit › Undo puts it back."))


def recover_now():
    """3.8.0: Recover leeches switched on: today's go now, and it says what
    happened (it waited for the next refresh and said nothing). 3.9.3:
    switched on, its one question can come again."""
    c = cfg()
    if not c.get("due_leeches") or not mw.col or not _today():
        return
    pc, st = _day_state()
    st["leeches_done"] = False
    pc.pop("leech_reach", None)
    _put_day(pc, st)
    morning(c)
    _pc, st = _day_state()
    n = len(st.get("recovered") or [])
    tooltip((_t("{n} leeches back as new cards. Edit › Undo puts them back.", n=f"{n:,}") if n != 1
             else _t("1 leech back as a new card. Edit › Undo puts it back."))
            if n else _t("No leeches to recover now. Each morning looks again."))


def after_refresh():
    """Every refresh: a fresh reviews count, and the morning (once a day)."""
    _state["due_reviews"] = None
    try:
        exam_gone(cfg())
    except Exception:
        oops()  # the morning still runs
    try:
        morning(cfg())
    except Exception:
        oops()


def exam_gone(c):
    """3.9.5: the Anki day
    after my exam, its date comes off as × takes it (settings_model's
    setexam: kept as my last exam, so the next one's scope starts after
    it); the crew stops seeing it with the next sync. True when it went."""
    ex, today = str(c.get("exam_date") or ""), _today()
    if not ex or not today or ex >= today:
        return False
    from .settings_model import change
    try:
        changed = change(["setexam", "off"], c, today=datetime.date.fromisoformat(today))
    except ValueError:
        return False
    if not changed:
        return False
    c.update(changed)
    save_cfg(c)
    try:
        from . import ahead_flow
        ahead_flow.exam_moved()  # a pause to it ends with it
    except Exception:
        oops()
    return True


# ---- clicks ----

def _swap(c):
    if app.swap:
        app.swap(c)


def add(c, when, text, raw=False):
    """dueadd: `when` the add line's day button (today, later, a day), and
    a day said at the end of the text wins unless `raw`."""
    today = _today()
    if not today:
        return
    text = " ".join(unquote(text).split())
    day = today if when == "today" else "" if when == "later" else when
    rule = None
    if not raw:
        text, rule = D.parse_repeat(text)  # 3.8.0: "every mon" first
        if not rule:
            text, said = D.parse(text, today)
            if said is not None:
                day = said
    if not D.day_ok(day, today):
        day = today
    items = D.prune(_items(c), today)
    items, it = D.add(items, text, day, today, rule=rule)
    if not it:
        tooltip(_t("That's 60 open. Tick or delete some first.") if D.open_count(items) >= D.MAX_OPEN else _t("Nothing to add."))
        return
    _save(c, items=items)
    tab = c.get("due_tab", "today")
    if it.get("r"):
        shown = tab == "upcoming" or (tab == "today" and D.on_day(it, today))
        if not shown:
            _state["due_toast"] = (time.time(), {"text": _t("Added, {when}", when=D.repeat_label(it["r"])), "tab": "upcoming"})
    else:
        shown = (tab == "later" and not day) or (tab == "today" and day == today) or (
            tab == "upcoming" and day and day <= D.iso(D.d(today) + datetime.timedelta(days=D.AHEAD)))
    if not shown and not it.get("r"):
        _state["due_toast"] = (time.time(), {"text": _t("Added to {day}", day=D.long_day(day, today)) if day else _t("Added to Later"),
                                             "tab": "later" if not day else "upcoming"})
    _swap(c)


def item_menu(c, ident):
    """⋯ on one of my items: its day, Edit…, Delete."""
    from aqt.qt import QMenu, QCursor
    today = _today()
    items = _items(c)
    it = next((x for x in items if x["id"] == ident), None)
    if not it or not today:
        return
    m = QMenu(mw)
    tomorrow = D.iso(D.d(today) + datetime.timedelta(days=1))
    if it.get("r"):
        # 3.8.0: a repeat has no day to move to; it stops instead
        m.addAction(_t("Edit…")).triggered.connect(lambda: _edit(ident))
        m.addAction(_t("Stop repeating")).triggered.connect(lambda: stop_repeat(cfg(), ident))
        m.addSeparator()
        m.addAction(_t("Delete")).triggered.connect(lambda: delete(cfg(), ident))
        m.exec(QCursor.pos())
        return

    def move(day):
        c2 = cfg()
        _save(c2, items=D.change(_items(c2), ident, today, d=day))
        _swap(c2)
    for label, day in ((_t("Today"), today), (_t("Tomorrow"), tomorrow), (_t("Later"), "")):
        a = m.addAction(label)
        a.setCheckable(True)
        a.setChecked(it["d"] == day)
        a.triggered.connect(lambda _=False, day=day: move(day))
    m.addAction(_t("Pick a day…")).triggered.connect(lambda: _pick_day(ident, it["d"] or tomorrow))
    m.addSeparator()
    m.addAction(_t("Edit…")).triggered.connect(lambda: _edit(ident))
    m.addAction(_t("Delete")).triggered.connect(lambda: delete(cfg(), ident))
    m.exec(QCursor.pos())


def _pick_day(ident, start):
    from aqt.qt import QDialog, QVBoxLayout, QCalendarWidget, QDate, QDialogButtonBox
    from .ui import heading, styled
    today = _today()
    dlg = styled(QDialog(mw))  # 3.9.1: the board's look, as every window
    dlg.setWindowTitle(_t("Pick a day"))
    lay = QVBoxLayout(dlg)
    heading(dlg, lay)
    cal = QCalendarWidget(dlg)
    t, s = D.d(today), D.d(start if start >= today else today)
    cal.setMinimumDate(QDate(t.year, t.month, t.day))
    mx = t + datetime.timedelta(days=D.MAX_AHEAD_DAYS)
    cal.setMaximumDate(QDate(mx.year, mx.month, mx.day))
    cal.setSelectedDate(QDate(s.year, s.month, s.day))
    lay.addWidget(cal)
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if dlg.exec():
        q = cal.selectedDate()
        day = datetime.date(q.year(), q.month(), q.day()).isoformat()
        c = cfg()
        _save(c, items=D.change(_items(c), ident, today, d=day))
        _swap(c)


def _edit(ident):
    from . import sheets
    c = cfg()
    it = next((x for x in _items(c) if x["id"] == ident), None)
    if not it:
        return

    def save(text):
        if " ".join(str(text).split()):
            c = cfg()
            _save(c, items=D.change(_items(c), ident, _today(), t=text))
            _swap(c)
    sheets.ask_text(_t("Edit to-do"), "", save, value=it["t"], most=D.MAX_TEXT)


def delete(c, ident):
    _save(c, items=D.remove(_items(c), ident))
    _swap(c)


def stop_repeat(c, ident):
    """3.8.0: a repeat becomes a one-off today."""
    _save(c, items=D.change(_items(c), ident, _today(), r=""))
    _swap(c)


def tick(c, ident):
    items = _items(c)
    it = next((x for x in items if x["id"] == ident), None)
    if it:
        today = _today()
        _save(c, items=D.change(items, ident, today, done=not D.done_on(it, today)))
        _swap(c)


def todo_tick(c, key):
    """An author's line, ticked by hand (only once its date has opened); a
    weekly one (3.8.0) for today, on its day."""
    today = _today()
    pid, uid, _h = (key.split(":") + ["", "", ""])[:3]
    if uid == "every":
        p, _ln = _every_line(key, today)
        if not p:
            return
        ticks = _ticks(c)
        if ticks.get(key) == today:
            ticks.pop(key, None)
        else:
            ticks[key] = today
        _save(c, ticks=D.clean_ticks(ticks))
        _swap(c)
        return
    dates, _e, _r = plan_dates(today)
    x = next((x for x in dates if x["pid"] == pid and x["uid"] == uid), None)
    keys = D.line_keys(pid, uid, (x or {}).get("todo"))
    if not x or key not in keys or x["opens"] > today:
        return
    n = keys.index(key)
    ticks = _ticks(c)
    if D.line_ticked(x, ticks)[n]:
        ticks.pop(key, None)
        ticks.pop(D.todo_key(pid, uid, n), None)  # one from before 3.7.2
    else:
        ticks[key] = today
    _save(c, ticks=D.clean_ticks(ticks))
    _swap(c)


def open_link(key):
    """An author's line's link, in the browser: only an https one on a date I follow."""
    pid, uid, _h = (key.split(":") + ["", "", ""])[:3]
    if uid == "every":
        _p, ln = _every_line(key, _today(), any_day=True)
        if ln and str(ln.get("url") or "").startswith("https://"):
            from aqt.utils import openLink
            openLink(ln["url"])
        return
    dates, _e, _r = plan_dates(_today())
    x = next((x for x in dates if x["pid"] == pid and x["uid"] == uid), None)
    todo = (x or {}).get("todo") or []
    keys = D.line_keys(pid, uid, todo)
    if key in keys and str(todo[keys.index(key)].get("url") or "").startswith("https://"):
        from aqt.utils import openLink
        openLink(todo[keys.index(key)]["url"])


def go(key):
    """A suggestion's or a note's button."""
    if not mw.col:
        return
    if key[:4] == "miss" and key[4:].isdigit():
        # 3.9.5: a part of today's misses, under a done Reviews row: its cards in Browse (a line, not a deck)
        m = _misses(mw.col)
        got = m["topics"][int(key[4:])] if int(key[4:]) < len(m["topics"]) else None
        _pf()._browse(got[1] if got else [])
    elif key in ("leeches", "recovered"):
        import aqt
        browser = aqt.dialogs.open("Browser", mw)
        if key == "leeches":
            browser.search_for("tag:leech")
        else:
            _pc, st = _day_state()
            cids = st.get("recovered") or []
            if cids:
                browser.search_for("cid:" + ",".join(str(int(x)) for x in cids))


def dismiss(key):
    pc, st = _day_state()
    st["dismissed"] = list(dict.fromkeys(list(st.get("dismissed") or []) + [key]))[-20:]
    _put_day(pc, st)
    _swap(cfg())


def on_message(cmd, parts):
    """The board's Due commands (duetab, dueadd, …). True when handled."""
    c = cfg()
    arg = parts[2] if len(parts) > 2 else ""
    if cmd == "duetab" and arg in YOU_TABS:
        if arg in (c.get("hidden_tabs") or []):
            c["hidden_tabs"] = [k for k in c["hidden_tabs"] if k != arg]  # a link to it shows it again
        from . import calm
        calm.release(c, [arg])  # 3.9.9: and the calm board lets it out
        calm.seen(c, arg)
        c["due_tab"] = arg
        c["due_fold"] = {"day": _today(), "folded": False}
        save_cfg(c)
        _state["due_toast"] = None
        _swap(c)
    elif cmd == "duefold":
        # Hide or Show by hand: it holds for today; tomorrow Due decides again
        c["due_fold"] = {"day": _today(), "folded": not folded(c, view(c))}
        save_cfg(c)
        _swap(c)
    elif cmd == "dueadd" and len(parts) > 4:
        # dueadd:WHEN:RAW:text (the text URI-encoded, so it may hold ":")
        add(c, arg, ":".join(parts[4:]), raw=parts[3] == "1")
    elif cmd == "duetick" and arg:
        tick(c, arg)
    elif cmd == "dueitem" and arg:
        item_menu(c, arg)
    elif cmd == "duedo" and arg:
        _save(c, items=D.change(_items(c), arg, _today(), d=_today()))
        _swap(c)
    elif cmd == "duetodo" and len(parts) > 4:
        todo_tick(c, ":".join(parts[2:5]))
    elif cmd == "duelink" and len(parts) > 4:
        open_link(":".join(parts[2:5]))
    elif cmd == "duego" and arg:
        go(arg)

    elif cmd == "duestudy":
        study_today()  # 3.8.0
    elif cmd == "duex" and arg:
        dismiss(arg)
    elif cmd == "dueshow" and arg in D.TABS:
        c["due_tab"] = arg
        save_cfg(c)
        _state["due_toast"] = None
        _swap(c)
    else:
        return False
    return True


# ---- 3.8.0: Study today, one button through the day ----

def _plan_decks():
    """The decks of the plans I follow (not paused), in plan order."""
    pf = _pf()
    st = pf._state_cfg()
    out = []
    for p in pf.followed():
        did = (st.get(p["id"]) or {}).get("deck_id")
        if p.get("paused") or not did or not pf._deck_ok(mw.col, did) or int(did) in out:
            continue
        out.append(int(did))
    return out


def _due_now(col, dids, tree=None):
    """{deck id: cards Anki would show now} for these decks and every top
    deck, from Anki's deck tree (its limits, its subdecks)."""
    out = {}

    def walk(node, top):
        if top or int(node.deck_id) in dids:
            out[int(node.deck_id)] = int(node.review_count) + int(node.learn_count) + int(node.new_count)
        for ch in node.children:
            walk(ch, False)
    for ch in (tree or deck_tree(col)).children:
        walk(ch, True)
    return out


def study_today():
    """Study today › (the box, its folded line, Ctrl+Shift+S, a Fifteen):
    the walk starts. Plans' decks first, then the deck with the most due,
    each in Anki's own review; it goes on when a deck runs out and ends
    when I leave the review. It never builds a deck (3.8.1)."""
    if not mw.col:
        return
    _state["study_walk"] = {"steps": 0}
    study_step(first=True)


def study_step(first=False):
    w = _state.get("study_walk")
    if not w or not mw.col:
        return
    w["steps"] += 1
    step = None
    if w["steps"] <= D.STUDY_STEPS:
        try:
            plan = _plan_decks()
            step = D.study_next(plan, _due_now(mw.col, set(plan)))
        except Exception:
            oops()
    if step:
        return _study_deck(step[1], first)
    _state["study_walk"] = None
    r = _reviews() or {}
    back = int(r.get("back") or 0)
    tooltip(_tn("Done for now · {n} learning card back at {time}", "Done for now · {n} learning cards back at {time}", back, time=r.get("at"))
            if back and r.get("at") else _t("Nothing due now.") if first else _t("Done for today."))
    if not first and getattr(mw, "state", "") != "deckBrowser":
        mw.moveToState("deckBrowser")


def _study_deck(did, first, label=None):
    try:
        mw.col.decks.select(int(did))
        if not first:
            tooltip(_t("Next: {deck}", deck=label or mw.col.decks.name(int(did))), period=2500)
        _state["study_walk"]["deck"] = int(did)
        mw.moveToState("review")
    except Exception:
        oops()
        _state["study_walk"] = None


def walk_keys(state, shortcuts):
    """Escape while Study today walks the review: the walk stops there, the
    deck stays open (Anki's review has no Escape of its own)."""
    if state == "review" and _state.get("study_walk"):
        shortcuts.append(("Esc", stop_walk))


def stop_walk():
    if _state.get("study_walk"):
        _state["study_walk"] = None
        tooltip(_t("Study today stopped. This deck stays open."))


def on_state(new, old):
    """Anki's screen changed: a walk goes on when its deck runs out (Anki's
    review hands over to the deck's overview with nothing left), and ends
    when I leave it any other way."""
    if not _state.get("study_walk") or new == "review":
        return
    if new == "overview" and old == "review" and mw.col:
        try:
            left = sum(int(x) for x in mw.col.sched.counts())
        except Exception:
            left = 1
        if not left:
            from aqt.qt import QTimer
            QTimer.singleShot(0, study_step)
            return
    _state["study_walk"] = None
