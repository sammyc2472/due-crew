"""3.12, Finish line (Labs): when I finish the cards I choose in a deck, as
a view in Insights' place (finish.py is its counting; ahead_flow's habits
and curve are what it counts with).

What I choose is kept per profile (plans.json's `finish`, by deck): which
cards (the ones in my reviews or the whole deck, high yield only, some
blocks only), what done means (seen once, or mature), and the pace (one of
mine, the one my exam needs, the one a daily limit allows, or my own).
The date is worked out, never set.

Mine alone: worked out here, never sent. Nothing here changes a card:
Make it a plan opens New plan with the date, Study builds Due Crew's
filtered deck, Browse opens Anki's browser. Main thread."""

import datetime
import re

from aqt import mw
from aqt.utils import tooltip

from . import ahead as A
from . import app
from . import finish as F
from . import team as T
from .app import _state, cfg
from .errs import oops

BROWSE_MAX = 2000   # the cards Browse opens, the next ones first
BLOCKS_MAX = 40     # the blocks listed
HY_MIN, HY_MAX = 0.05, 0.95  # "high yield" is a choice only when it tells cards apart
SECS = 10.0         # seconds an answer, till my own are known
WAYS = ("pace4", "pace12", "exam", "cap", "own")
_HY = re.compile(r"high[\s_\-]*yield", re.I)
_NOT_HY = re.compile(r"(low|not)[\s_\-]*(high[\s_\-]*)?yield", re.I)


def _mine(key):
    if not isinstance(_state.get(key), dict):
        _state[key] = {}
    return _state[key]


def _pf():
    from . import plan_flow
    return plan_flow


def labs():
    from . import planner
    return planner.enabled()


# ---- what I chose ----

def high_yield(tag):
    """Whether a tag says high yield (a level of it does; "low yield" doesn't)."""
    t = str(tag or "")
    return bool(_HY.search(t)) and not _NOT_HY.search(t)


def choice(raw):
    """A deck's kept choice, cleaned: {scope, hy, goal, way, pace, cap, blocks}."""
    raw = raw if isinstance(raw, dict) else {}
    try:
        pace = max(1, min(F.PACE_MAX, int(raw.get("pace") or 0)))
    except (TypeError, ValueError):
        pace = 0
    way = raw.get("way") if raw.get("way") in WAYS else "pace4"
    if way == "own" and not pace:
        way = "pace4"
    return {"scope": "open" if raw.get("scope") == "open" else "all", "hy": bool(raw.get("hy")),
            "goal": "mature" if raw.get("goal") == "mature" else "seen", "way": way, "pace": pace,
            "cap": int(raw.get("cap")) if raw.get("cap") in F.CAPS else F.CAP,
            "blocks": [str(b) for b in raw.get("blocks") or [] if isinstance(b, str)][:BLOCKS_MAX]}


def _kept(did):
    pc = _pf()._pcfg()
    all_ = pc.get("finish") if isinstance(pc.get("finish"), dict) else {}
    return all_.get(str(int(did))) if isinstance(all_.get(str(int(did))), dict) else {}


def _keep(did, **change):
    pc = _pf()._pcfg()
    all_ = dict(pc.get("finish")) if isinstance(pc.get("finish"), dict) else {}
    all_[str(int(did))] = dict(_kept(did), **change)
    pc["finish"] = all_
    _pf()._psave(pc)
    _mine("finish_view")[int(did)] = None


# ---- the deck, read once a change ----

def _cards(col, did, deck):
    """The deck's cards as they are: {mod, type, queue, ivl, pos, tags, hy,
    tiles}, read again when the collection changed."""
    try:
        mod = int(col.mod)
    except Exception:
        mod = None
    have = _mine("finish_cards").get(int(did))
    if have and have["mod"] == mod and mod is not None:
        return have
    split, kind, queue, ivl, pos, tags = {}, {}, {}, {}, {}, {}
    hy, dids = set(), {}
    for cid, ctype, q, iv, due, tg, d in col.db.all(
            f"SELECT c.id, c.type, c.queue, c.ivl, c.due, n.tags, CASE WHEN c.odid THEN c.odid ELSE c.did END "
            f"FROM cards c JOIN notes n ON n.id = c.nid WHERE c.id IN ({deck})"):
        cid = int(cid)
        kind[cid], queue[cid], ivl[cid], dids[cid] = int(ctype), int(q), int(iv or 0), int(d)
        if int(ctype) == 0:
            pos[cid] = int(due or 0)
        tg = str(tg or "")
        if tg not in split:
            parts = tg.split()
            split[tg] = (parts, any(high_yield(t) for t in parts))
        tags[cid] = split[tg][0]
        if split[tg][1]:
            hy.add(cid)
    seen = {c for c, k in kind.items() if k != 0}
    know = {c: 1.0 for c in seen}
    tiles = []
    try:
        pick = str((cfg().get("ins_map_by") or {}).get(str(did)) or "")
        tiles, ways = T.subjects_by(tags, know, set(kind), by=pick if pick and not pick.startswith("~") else None)
        if len(tiles) < 2:
            root, names, paths = str(col.decks.name(did) or ""), {}, {}
            for cid, d in dids.items():
                if d not in names:
                    names[d] = str(col.decks.name(d) or "")
                if names[d].startswith(root + "::"):
                    paths[cid] = [names[d][len(root) + 2:]]
            tiles = T.subjects_by(paths, know, set(kind), decks=True)[0] if paths else tiles
    except Exception:
        oops()
        tiles = []
    blocks = [{"key": str(t.get("key") or t.get("name") or ""), "name": str(t.get("name") or ""),
               "cids": set(int(c) for c in T.tile_cards(t))} for t in tiles[:BLOCKS_MAX]]
    blocks = [b for b in blocks if b["key"] and b["cids"]] if len(tiles) >= 2 else []
    have = {"mod": mod, "type": kind, "queue": queue, "ivl": ivl, "pos": pos, "hy": hy, "blocks": blocks}
    _mine("finish_cards")[int(did)] = have
    return have


def _day(col, did, deck, today):
    """What my log says, once an Anki day: ahead_flow's part (habits, curve,
    seconds an answer) and, for this far ahead: each card's first day, my
    pace by weekday over 4 and 12 weeks, the interval a card has six weeks
    in, how long one takes to mature, my usual minutes, the days I studied."""
    have = _mine("finish_day").get(int(did))
    if have and have.get("day") == today:
        return have
    from . import ahead_flow
    from .stats.queries import first_answers
    part = ahead_flow._day_part(col, did, deck, today)
    cutoff = int(col.sched.day_cutoff)
    wd = ahead_flow._wd(today)
    first = {c: -int((cutoff - 1 - t // 1000) // 86400) for c, t in first_answers(col.db, deck).items()}
    past = {c: d for c, d in first.items() if d < 0}
    r4, r12 = A.pace(past, wd, days=28), A.pace(past, wd, days=84)
    # a card's interval six weeks in: the ones I started five to eight weeks ago, as they stand
    six = sorted(int(i) for c, i in col.db.all(
        f"SELECT id, ivl FROM cards WHERE id IN ({deck}) AND type = 2 AND queue != -1") if -56 <= first.get(int(c), 0) <= -35)
    ivl_at = six[len(six) // 2] if len(six) >= 30 else F.IVL_AT
    # days from a card's first answer to mature, the ones that got there this year
    lags = sorted(int((int(m) - int(first_ms)) // 86400000) for _c, m, first_ms in col.db.all(
        f"SELECT cid, min(CASE WHEN ivl >= {F.MATURE_IVL} THEN id END), min(id) FROM revlog WHERE ease > 0 "
        f"AND id >= ? AND cid IN ({deck}) GROUP BY cid", (cutoff - 366 * 86400) * 1000) if m)
    lag = lags[len(lags) // 2] if len(lags) >= 30 else F.MATURE_LAG
    start, since = (cutoff - 86400) * 1000, (cutoff - 29 * 86400) * 1000
    days, ms = col.db.first(
        f"SELECT count(DISTINCT CAST((? - id / 1000) / 86400 AS INTEGER)), total(time) FROM revlog "
        f"WHERE id >= ? AND id < ? AND ease > 0 AND cid IN ({deck})", cutoff - 1, since, start) or (0, 0)
    secs = float(part.get("secs") or SECS)
    h = F.H_MAX
    _kc, ka = F.unit(part["cv"], part["hab"], part["extra"], h, ivl_at)
    have = {"day": today, "part": part, "first": first, "r4": r4, "r12": r12, "p4": sum(r4) / 7.0, "p12": sum(r12) / 7.0,
            "ivl_at": int(ivl_at), "lag": max(F.MATURE_IVL, int(lag)), "usual": float(ms or 0) / 60000.0 / 28.0,
            "studied": int(days or 0), "secs": secs, "own_secs": bool(part.get("secs")), "ka": ka, "wd": wd}
    _mine("finish_day")[int(did)] = have
    return have


def _started(col, did, deck, day, mod):
    """A day's answers from the cards I've started, to the horizon; again when the collection changed."""
    have = _mine("finish_ex").get(int(did))
    if have and have[0] == (day["day"], mod) and mod is not None:
        return have[1], have[2]
    from . import ahead_flow
    sday = int(getattr(col.sched, "today", 0) or 0)
    start = (int(col.sched.day_cutoff) - 86400) * 1000
    answered = set(col.db.list(f"SELECT DISTINCT cid FROM revlog WHERE id >= ? AND ease > 0 AND cid IN ({deck})", start))
    part = day["part"]
    ec, ea = A.existing(ahead_flow._state_now(col, deck, sday, answered), part["hab"], part["extra"], F.H_MAX)
    _mine("finish_ex")[int(did)] = ((day["day"], mod), ec, ea)
    return ec, ea


def _iso(today, k):
    try:
        return (datetime.date.fromisoformat(today) + datetime.timedelta(days=int(k))).isoformat()
    except (TypeError, ValueError):
        return ""


def _chosen(cards, ch):
    """(base, chosen): the cards the scope and high yield leave, and the ones in the blocks picked too."""
    base = set(cards["type"]) if ch["scope"] == "all" else {c for c, q in cards["queue"].items() if q != -1}
    if ch["hy"] and cards["hy"]:
        base &= cards["hy"]
    on = set(ch["blocks"])
    picked = [b for b in cards["blocks"] if b["key"] in on]
    if not picked:
        return base, base
    inb = set()
    for b in picked:
        inb |= b["cids"]
    return base, base & inb


def view(col, did, deck, exam="", over=None, raw=None):
    """What the board draws (views.FINISH), or {"few": True} for a deck with too little log.
    over: a choice to try in place of the kept one's parts (the AI app's finish_line)."""
    from . import ahead_flow
    today = ahead_flow._today()
    if not today or not int(getattr(col.sched, "today", 0) or 0):
        return {"few": True}
    day = _day(col, did, deck, today)
    if day["part"]["n"] < ahead_flow.MIN_STARTED:
        return {"few": True}
    cards = _cards(col, did, deck)
    ch = choice(dict(_kept(did), **(over or {})))
    kinds, queue, ivl = cards["type"], cards["queue"], cards["ivl"]
    n_all = len(kinds)
    has_susp = any(q == -1 and kinds[c] == 0 for c, q in queue.items())
    has_hy = bool(n_all) and HY_MIN <= len(cards["hy"]) / float(n_all) <= HY_MAX
    if not has_susp:
        ch["scope"] = "all"
    if not has_hy:
        ch["hy"] = False
    ch["blocks"] = [k for k in ch["blocks"] if any(b["key"] == k for b in cards["blocks"])]
    base, chosen = _chosen(cards, ch)
    total = len(chosen)
    left_ids = [c for c in chosen if kinds[c] == 0]
    left = len(left_ids)
    mature = sum(1 for c in chosen if kinds[c] == 2 and ivl[c] >= F.MATURE_IVL)
    togo = left if ch["goal"] == "seen" else total - mature
    exam_in = ahead_flow._days_to(exam, today) if exam else None
    exam_in = exam_in if exam_in is not None and exam_in >= 1 else None
    _ec, ea = _started(col, did, deck, day, cards["mod"])
    paces = {"4": day["p4"], "12": day["p12"]}
    rate = day["r4"] if sum(day["r4"]) > 0 else day["r12"]
    args = dict(left=left, togo=togo, total=total, seen=total - left, mature=mature, goal=ch["goal"], rate=rate,
                on=None, wd0=day["wd"], ex_a=ea, ka=day["ka"], secs=day["secs"], exam_in=exam_in, cap=ch["cap"],
                usual=day["usual"], lag=day["lag"], paces=paces, due_next=int(round(_ec[1])) if len(_ec) > 1 else 0)
    if raw is not None:  # what it was counted from, for finish.simulate (the AI app's what-if)
        raw.update(args, today=today)
    first = F.view(pace=max(1, int(round(day["p4"] or day["p12"] or 20))), **args)
    by = {w["key"]: w for w in first["ways"]}
    way = ch["way"]
    if way != "own" and not (by.get(way) or {}).get("pace"):
        way = next((k for k in ("pace4", "pace12") if (by.get(k) or {}).get("pace")), "own")
    pace = int(by[way]["pace"]) if way != "own" else (ch["pace"] or first["pace"])
    v = first if pace == first["pace"] else F.view(pace=pace, **args)
    for w in v["ways"]:
        w["on"] = w["key"] == way
        w["day"] = _iso(today, w["end"]) if w.get("end") is not None else ""
    # the blocks: what's left of each under the same scope, and whether I'm in it
    firsts, per = day["first"], F.card_secs(day["ka"], day["secs"])
    on = set(ch["blocks"])
    blocks = []
    for i, b in enumerate(cards["blocks"]):
        mine = b["cids"] & base
        if not mine:
            continue
        seen = [c for c in mine if kinds[c] != 0]
        weeks = [0] * F.WEEKS
        for c in seen:
            wk = (-firsts.get(c, -9999) - 1) // 7
            if 0 <= wk < F.WEEKS:
                weeks[F.WEEKS - 1 - wk] += 1
        n_left = len(mine) - len(seen)
        blocks.append({"i": i, "name": b["name"], "total": len(mine), "seen": len(seen), "left": n_left,
                       "state": F.block_state(weeks, len(seen), len(mine)) if n_left else "done",
                       "weeks": weeks, "hours": n_left * per / 3600.0, "on": b["key"] in on})
    order = {"now": 0, "ahead": 1, "done": 2}
    blocks.sort(key=lambda b: (order[b["state"]], -b["left"], b["name"].lower()))
    ready = sum(1 for c in left_ids if queue[c] != -1)
    v.update(did=int(did), today=today, day=_iso(today, v["end"]) if v.get("end") is not None else "",
             exam=str(exam or "") if exam_in else "", way=way, goal=ch["goal"], scope=ch["scope"], hy=ch["hy"],
             has_hy=has_hy, has_susp=has_susp, n_blocks=len(on), blocks=blocks, ready=ready,
             study=min(ready, max(1, v["next"]["new"] or int(round(pace)))) if ready else 0,
             facts={"p4": day["p4"], "p12": day["p12"], "secs": day["secs"], "own_secs": day["own_secs"],
                    "usual": day["usual"], "studied": day["studied"], "week": [float(x) for x in rate],
                    "ivl_at": day["ivl_at"], "lag": day["lag"], "wd": day["wd"]})
    return v


def _next_ids(col, did, n, ready_only=False):
    """The next n cards not seen yet among the chosen, in the deck's own order."""
    from .team_flow import _deck_sql
    cards = _cards(col, did, _deck_sql(col, int(did)))
    ch = choice(_kept(did))
    _base, chosen = _chosen(cards, ch)
    ids = [c for c in chosen if cards["type"][c] == 0 and (not ready_only or cards["queue"][c] != -1)]
    ids.sort(key=lambda c: (cards["queue"][c] == -1, cards["pos"].get(c, 0), c))
    return ids[:n]


# ---- the view's place ----

def open_view(did, on=True):
    _mine("finish_open")[int(did)] = bool(on)
    _mine("finish_view")[int(did)] = None
    app.swap(cfg())


def is_open(did):
    return labs() and bool((_state.get("finish_open") or {}).get(int(did)))


def current(col, did, deck, exam=""):
    """The open view, worked out again when the collection, the day, my choice or my exam changed."""
    have = (_state.get("finish_view") or {}).get(int(did))
    try:
        mod = int(col.mod)
    except Exception:
        mod = None
    if have is None or have.get("_mod") != mod or have.get("_exam") != exam:
        try:
            have = view(col, did, deck, exam)
        except Exception:
            oops()
            have = {"few": True}
        have.update(_mod=mod, _exam=exam)
        _mine("finish_view")[int(did)] = have
        _remember(did, have)
    return have


def _remember(did, v):
    """Insights' line says the last answer without working it out again."""
    last = {"day": v.get("day") or "", "kind": v.get("kind") or "", "pace": int(v.get("pace") or 0)} if not v.get("few") else {}
    if _kept(did).get("last") != last:
        pc = _pf()._pcfg()
        all_ = dict(pc.get("finish")) if isinstance(pc.get("finish"), dict) else {}
        all_[str(int(did))] = dict(_kept(did), last=last)
        pc["finish"] = all_
        _pf()._psave(pc)


def line(did):
    """Insights' line: {day, kind, pace} of the last answer, {} before the first look; None off Labs."""
    if not labs():
        return None
    last = _kept(did).get("last")
    return dict(last) if isinstance(last, dict) else {}


# ---- the commands ----

def _view_now(did):
    from .team_flow import _deck_sql
    if not mw.col or not mw.col.decks.get(int(did), default=False):
        return {}
    return current(mw.col, did, _deck_sql(mw.col, int(did)), str(cfg().get("exam_date") or ""))


def _set(did, **change):
    _keep(did, **change)
    app.swap(cfg())


def plan(did):
    """Make it a plan: New plan, finishing on the day worked out (the exam's name when it's my exam's pace)."""
    v = _view_now(did)
    if not v.get("day"):
        tooltip("Pick a pace first.")
        return
    from .planner import flow
    flow.open_new(finish_by=v["day"])


def study(did):
    """Today's new cards of the ones I chose, as Due Crew's filtered deck (in the deck's order)."""
    col = mw.col
    v = _view_now(did)
    n = int(v.get("study") or 0)
    if not col or not n:
        tooltip("None of these are in your reviews yet. Make it a plan, or unsuspend them in Browse.")
        return
    cids = _next_ids(col, did, n, ready_only=True)
    pf = _pf()
    name = pf._deck_name("Finish line")
    if not cids or not pf._filtered(col, name, cids, order=6):
        return
    pf._after_change()
    fid = col.decks.id_for_name(name)
    if fid:
        col.decks.select(fid)
        mw.moveToState("overview")


def browse(did):
    if not mw.col:
        return
    _pf()._browse(_next_ids(mw.col, did, BROWSE_MAX), empty="Nothing left here.")


def on_message(did, act, arg):
    """insfinish:<deck>:<act>:<arg>. True when handled. Off Labs, nothing."""
    if not labs():
        return True
    if act == "open":
        open_view(did)
    elif act == "shut":
        open_view(did, False)
    elif act == "scope" and arg in ("open", "all"):
        _set(did, scope=arg)
    elif act == "hy" and arg in ("0", "1"):
        _set(did, hy=arg == "1")
    elif act == "goal" and arg in ("seen", "mature"):
        _set(did, goal=arg)
    elif act == "way" and arg in ("pace4", "pace12", "exam", "cap"):
        _set(did, way=arg)
    elif act == "pace" and arg.isdigit() and 1 <= int(arg) <= F.PACE_MAX:
        _set(did, way="own", pace=int(arg))
    elif act == "cap" and arg.isdigit() and int(arg) in F.CAPS:
        _set(did, cap=int(arg), way="cap")
    elif act == "block" and arg.isdigit():
        from .team_flow import _deck_sql
        if not mw.col or not mw.col.decks.get(int(did), default=False):
            return True
        all_ = _cards(mw.col, did, _deck_sql(mw.col, int(did)))["blocks"]
        if int(arg) < len(all_):
            key, on = all_[int(arg)]["key"], list(choice(_kept(did))["blocks"])
            on = [k for k in on if k != key] if key in on else on + [key]
            _set(did, blocks=on)
    elif act == "blocks" and arg == "all":
        _set(did, blocks=[])
    elif act == "plan":
        plan(did)
    elif act == "study":
        study(did)
    elif act == "browse":
        browse(did)
    else:
        return False
    return True
