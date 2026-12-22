"""3.11.6 (Labs), Your AI app, wider (planner/mcp_tools.py has the tools; the
server is planner/mcp.py, its switch planner/mcp_host.py): what each tool
does in Anki, the changes that wait for my yes, and You › AI.

Three switches ride this computer's "mcp" config beside the server's own:
numbers (on with the server), cards and changes (off till I turn them on).
A change an app proposes is kept in this profile's ai.json and listed in
You › AI; nothing happens till I press Yes there, and a change to my
collection is one undo step.

Never here: an answer to a review, a note deleted, anything of my crew's,
anything sent. 3.11.7: a card I have changes only through propose_edit, one
card and its own yes at a time, its words only when I asked (ai_media.py has
how a picture or a sound gets onto a card). Card text goes only to the
app that asked this computer for it (the cards switch); Due Crew's server
never sees it. Main thread (the server's threads come through
mcp_host.Host._main)."""

import datetime
import html
import os
import re
import time

from aqt import mw
from aqt.utils import tooltip

from . import app
from .app import _state, cfg
from .errs import oops
from . import ai_media as AM
from .planner import mcp, mcp_tools as M

LOG_MAX = 30
MARKS = "#^$!"      # a shared deck's own tags start with one: never taken off
NEW_TAG = "from-ai"

_SAID = {"start_here": "Asked what Due Crew does", "today": "Looked at today", "week_ahead": "Looked at the weeks ahead",
         "finish_line": "Worked out your finish line", "simulate": "Tried a calendar for your finish line", "decks": "Looked at your decks", "blocks": "Looked at your blocks", "insights": "Looked at Insights", "readiness": "Checked how ready you are for your exam",
         "stuck_cards": "Listed the cards you miss most", "find_topics": "Looked for a topic", "show_in_anki": "Opened cards in Browse",
         "find_cards": "Searched your cards", "read_cards": "Read cards", "card_history": "Read a card's reviews",
         "note_types": "Looked at your note types", "on_track": "Checked if you're on track", "plan_brief": "Read how to plan on your deck", "study_history": "Looked at your studying over time", "plan_progress": "Looked at your plans, set by set", "scheduled": "Looked at what's scheduled"}


def labs():
    """Out of Labs since 3.11.6's second round (the maintainer's call, 14 Dec 2026): for everyone. Kept as the one
    place that says so (the suite turns it off to see the server as it was)."""
    return True


_SOUND = re.compile(r"\[sound:[^\]]*\]")


def _tip(text, **k):
    """A tooltip, its words escaped: a lecture's name, a tag or a deck's name in it may be an AI app's (Qt draws
    a tooltip as rich text)."""
    tooltip(html.escape(str(text), quote=False), **k)


_UNSAFE_BLOCK = re.compile(r"<\s*(script|style|iframe|object|embed|form|svg|math)\b.*?<\s*/\s*\1\s*>", re.I | re.S)
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_TAG = re.compile(r"""<(/?)([a-zA-Z][a-zA-Z0-9-]*)((?:[\s/](?:[^>"']|"[^"]*"|'[^']*')*)?)>""")
_ATTR = re.compile(r"""([a-zA-Z][a-zA-Z0-9_-]*)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s"'>]+))?""")
FIELD_TAGS = frozenset("a abbr anki-mathjax b bdi bdo big blockquote br caption center cite code col colgroup dd del dfn div dl dt em "
                       "figcaption figure font h1 h2 h3 h4 h5 h6 hr i img ins kbd li mark ol p pre q rp rt ruby s samp small span strike "
                       "strong sub sup table tbody td tfoot th thead tr tt u ul var wbr".split())
FIELD_ATTRS = frozenset("align alt block border cellpadding cellspacing class color colspan dir face height lang rowspan size start title "
                        "type valign value width".split())


def _safe_tag(m):
    """One tag, written again from its name and the attributes a card's words need; "" for any other tag."""
    name = m.group(2).lower()
    if name not in FIELD_TAGS:
        return ""
    if m.group(1):
        return f"</{name}>"
    out = ""
    for k, v in _ATTR.findall(m.group(3) or ""):
        if k.lower() in FIELD_ATTRS:
            v = v[1:-1] if v[:1] in "\"'" else v
            out += f' {k.lower()}="' + v.replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;") + '"'
    return f"<{name}{out}>"


def safe_field(text):
    """A new note's field as an AI app wrote it, with nothing that runs or reaches out: no script, frame, form or
    style, no on-handler, no link or picture address, no [sound:] (a card's own script runs on the review screen, and
    a remote picture tells its server when the card is studied). Bold, italics, lists, tables and a cloze's braces stay.

    Dec 2026 (the review of 3.11.6 to 3.11.8): what's kept is written again from a list of tags and attributes, and
    any other "<" that could begin a tag becomes &lt;. Taking the bad parts out by pattern let four spellings
    through (a ">" inside an attribute, "/" for a space, no space after a quote, a tag never closed)."""
    t = _SOUND.sub("", _COMMENT.sub("", _UNSAFE_BLOCK.sub("", str(text or ""))))
    out, at = [], 0

    def words(x):
        # "p < 0.05" is words; a "<" before anything else may begin a tag once its neighbours are gone
        return re.sub(r"<(?![\s\d=])", "&lt;", x)
    for m in _TAG.finditer(t):
        out += [words(t[at:m.start()]), _safe_tag(m)]
        at = m.end()
    return "".join(out + [words(t[at:])])


def _pf():
    from . import plan_flow
    return plan_flow


# ---- the switches (this computer's config) ----

def switches(c=None):
    m = (c or cfg()).get("mcp")
    m = m if isinstance(m, dict) else {}
    return {"numbers": m.get("numbers") is not False, "cards": m.get("cards") is True, "changes": m.get("changes") is True}


def set_switch(name, on):
    if name not in ("numbers", "cards", "changes"):
        return
    c = cfg()
    c["mcp"] = dict(c.get("mcp") if isinstance(c.get("mcp"), dict) else {}, **{name: bool(on)})
    app.save_cfg(c)
    app.swap(cfg())


# ---- what's waiting (this profile's ai.json) ----

def _path():
    return os.path.join(app._profile_files(), "ai.json")


def _data():
    from . import store
    have = _state.get("ai_store")
    if not isinstance(have, dict) or have.get("path") != _path() or store.held(_path()):
        got = store.read_mine(_path())[0]
        if got is None and isinstance(have, dict) and have.get("path") == _path():
            return have["data"]  # held still: what I have here stays
        got = got or {}
        got["waiting"] = [w for w in got.get("waiting") or [] if isinstance(w, dict) and w.get("id") and w.get("kind")]
        have = _state["ai_store"] = {"path": _path(), "data": got}
    return have["data"]


def _save():
    from . import errs, store
    if not store.write_json(_path(), _data()):
        errs.count("file:ai")


def waiting():
    return list(_data()["waiting"])


def _log(what):
    log = _state.get("ai_log")
    if not isinstance(log, list):
        log = _state["ai_log"] = []
    log.insert(0, {"at": time.time(), "what": str(what)})
    del log[LOG_MAX:]


def _propose(kind, title, why="", lines=(), **data):
    d = _data()
    if len(d["waiting"]) >= M.WAITING_MAX:
        raise mcp.ToolError(f"{M.WAITING_MAX} changes are waiting in Anki already. They answer those first (You › AI).")
    d["n"] = int(d.get("n") or 0) + 1
    item = {"id": str(d["n"]), "kind": kind, "title": str(title)[:160], "why": " ".join(str(why or "").split())[:200],
            "lines": [str(x)[:160] for x in lines][:3], "at": int(time.time()), "data": data}
    d["waiting"].append(item)
    _save()
    _log("Waiting: " + item["title"])
    app.swap(cfg())
    return {"waiting": item["id"], "what": item["title"], "next": M.WAITS}


# ---- reading ----

_TAGS = re.compile(r"<[^>]*>")
_BREAK = re.compile(r"<\s*(br|/div|/p|/li|/tr)\b[^>]*>", re.I)
_DROP = re.compile(r"<(script|style)\b.*?</\1\s*>", re.S | re.I)


def plain(text, most=M.TEXT_MAX):
    """A field as plain text: markup out, a cloze's braces kept (they say what's asked), at most `most`."""
    t = _DROP.sub(" ", str(text or ""))
    t = _TAGS.sub(" ", _BREAK.sub("\n", t))
    t = _SOUND.sub(" ", html.unescape(t))
    t = "\n".join(" ".join(line.split()) for line in t.split("\n"))
    t = re.sub(r"\n{2,}", "\n", t).strip()
    return t if len(t) <= most else t[:most - 1].rstrip() + "…"


def _col():
    if not mw.col:
        raise mcp.Unavailable("Anki has no collection open. Try again once it's on the Decks screen.")
    return mw.col


def _deck(args):
    """(deck id, its name) for a tool's `deck`: an id, a name, or the one Insights shows."""
    col = _col()
    ref = str(args.get("deck") or "").strip()
    names = {int(d.id): str(d.name) for d in col.decks.all_names_and_ids()}
    if ref.isdigit() and int(ref) in names:
        return int(ref), names[int(ref)]
    if ref:
        low = " ".join(ref.lower().split())
        hit = [d for d, n in names.items() if n.lower() == low] or [d for d, n in names.items() if n.split("::")[-1].lower() == low]
        if len(hit) == 1:
            return hit[0], names[hit[0]]
        tops = sorted(n for n in names.values() if "::" not in n)[:15]
        raise mcp.ToolError(f"No deck here is called {ref}. The top ones: {', '.join(tops)}.")
    from . import team_flow
    decks = team_flow.you_decks()
    picked = int(cfg().get("ins_deck") or 0)
    did = picked if picked in names else (int(decks[0]["did"]) if decks else 0)
    if not did:
        raise mcp.ToolError("Which deck? Name one.")
    return did, names.get(did, "")


def _sql(did):
    from .team_flow import _deck_sql
    return _deck_sql(_col(), int(did))


def _exam():
    return str(cfg().get("exam_date") or "")


def _today():
    return _pf()._today()


def _ids(v, most=M.IDS_MAX):
    if not isinstance(v, list) or not v:
        raise mcp.ToolError("cards is a list of card ids (find_cards and stuck_cards give them).")
    out = []
    for x in v[:most]:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            raise mcp.ToolError("cards is a list of card ids: whole numbers.") from None
    return out


def _real(cids, where=""):
    """The ones of these that are cards here (and pass `where`), in order."""
    if not cids:
        return []
    have = set(_col().db.list(f"SELECT id FROM cards WHERE id IN ({','.join(map(str, cids))}) {where}"))
    return [c for c in dict.fromkeys(cids) if c in have]


def _t_start_here(args):
    return M.start_here(switches(), mcp.version())


def _t_today(args):
    col = _col()
    cutoff = int(col.sched.day_cutoff)
    start = (cutoff - 86400) * 1000
    rows = []
    for node in list(col.sched.deck_due_tree().children)[:40]:
        did = int(node.deck_id)
        n, ms = col.db.first(f"SELECT count(), total(time) FROM revlog WHERE id >= ? AND ease > 0 AND cid IN ({_sql(did)})", start) or (0, 0)
        if not (node.new_count or node.learn_count or node.review_count or n):
            continue
        rows.append({"deck": str(getattr(node, "name", "") or col.decks.name(did)), "deck_id": did, "due": int(node.review_count) + int(node.learn_count),
                     "new": int(node.new_count), "answered": int(n or 0), "minutes": round(float(ms or 0) / 60000.0, 1)})
    out = {"day": _today(), "decks": rows[:15]}
    if _exam():
        from . import ahead_flow
        out["exam"] = {"date": _exam(), "in_days": ahead_flow._days_to(_exam(), _today())}
    return out


DECKS_MAX = 200


def _t_decks(args):
    """Every deck with where its cards really are: today's rows are a top deck with all below it, and a filtered
    deck's cards are counted under it while they're there."""
    col = _col()
    names = {int(d.id): str(d.name) for d in col.decks.all_names_and_ids(include_filtered=True)}
    here = {int(d): [int(x or 0) for x in r] for d, *r in col.db.all(
        "SELECT did, count(), sum(type = 0 AND queue != -1), sum(queue IN (1, 3)), sum(queue = 2), sum(queue = -1) "
        "FROM cards GROUP BY did")}
    under = " ".join(str(args.get("under") or "").lower().split())
    find = [w for w in str(args.get("find") or "").lower().split() if w]
    if under.isdigit() and int(under) in names:
        under = names[int(under)].lower()
    rows = []
    for did, name in sorted(names.items(), key=lambda x: x[1].lower()):
        low = name.lower()
        if under and not (low == under or low.startswith(under + "::")):
            continue
        if find and not all(w in low for w in find):
            continue
        n = here.get(did, [0] * 5)
        below = sum(v[0] for d, v in here.items() if d in names and names[d].lower().startswith(low + "::"))
        row = {"deck": name, "deck_id": did, "filtered": False, "cards_in_it": n[0], "cards_with_subdecks": n[0] + below,
               "new": n[1], "learning": n[2], "review": n[3], "suspended": n[4]}
        if not row["cards_with_subdecks"] and not under and not find:
            continue
        d = col.decks.get(did) or {}
        if d.get("dyn"):
            row["filtered"] = True
            row["searches"] = [str(t[0]) for t in d.get("terms") or [] if t][:2]
            row["reschedules"] = bool(d.get("resched", True))
            homes = col.db.all("SELECT odid, count() FROM cards WHERE did = ? AND odid != 0 GROUP BY odid", did)
            row["cards_came_from"] = [{"deck": names.get(int(o), "?"), "cards": int(c)} for o, c in homes][:20]
        rows.append(row)
    return {"decks": rows[:DECKS_MAX], "more": max(0, len(rows) - DECKS_MAX),
            "note": "cards_in_it: in that deck and none below it. A card in a filtered deck counts there, not in the deck it came from, until it goes back."}


SETS_MAX = 150
RIGHT_MIN = 10  # a right % from fewer review answers than this isn't said


def _recent(days=30):
    """{cid: [review answers, right]} over the last `days`, from the log (reviews only: a learning step isn't recall)."""
    col = _col()
    since = (int(col.sched.day_cutoff) - 86400 * int(days)) * 1000
    return {int(c): [int(n), int(r or 0)] for c, n, r in col.db.all(
        "SELECT cid, count(), sum(ease > 1) FROM revlog WHERE id >= ? AND ease > 0 AND type = 1 GROUP BY cid", since)}


def _set_stats(p):
    """{unit id: {young, mature, due_now, right_pct_30d, review_answers_30d, missed_30d}} for a plan's sets here;
    {} when the plan's deck isn't set up (the counts stand without them)."""
    col, F = _col(), _pf()
    try:
        from . import plans as P
        st = F._state_cfg().get(p["id"])
        if not st or not F._deck_ok(col, st.get("deck_id")):
            return {}
        by = P.unit_matches(F._index(col, st, None), p["doc"], F._swap(st))
    except Exception:
        oops()
        return {}
    every = set().union(*by.values()) if by else set()
    if not every:
        return {}
    today = int(getattr(col.sched, "today", 0) or 0)
    state = {int(c): (int(t), int(q), int(iv or 0), int(due or 0)) for c, t, q, iv, due in col.db.all(
        f"SELECT id, type, queue, ivl, due FROM cards WHERE id IN ({_sql(st['deck_id'])})")}
    recent = _recent()
    out = {}
    first = {}  # a set's cards on no earlier set (by day, then the plan's order)
    before = set()
    days = {u["id"]: str(u.get("opens") or "") for u in (p.get("doc") or {}).get("units") or [] if isinstance(u, dict) and u.get("id")}
    for uid in sorted(by, key=lambda x: days.get(x, "")):
        first[uid] = len(by[uid] - before)
        before |= by[uid]
    for uid, cids in by.items():
        young = mature = due = n = right = missed = 0
        for c in cids:
            t, q, iv, d = state.get(int(c), (0, 0, 0, 0))
            if t == 2:
                mature += iv >= 21
                young += iv < 21
            due += (q == 2 and d <= today) or q in (1, 3)
            a = recent.get(int(c))
            if a:
                n += a[0]
                right += a[1]
                missed += a[1] < a[0]
        out[uid] = {"new_to_plan": first.get(uid, 0), "young": young, "mature": mature, "due_now": due, "review_answers_30d": n,
                    "right_pct_30d": round(100.0 * right / n) if n >= RIGHT_MIN else None, "missed_30d": missed}
    return out


def _once(p):
    """[opened, seen, total] for a plan's cards here, each counted once; None when its deck isn't set up."""
    col, F = _col(), _pf()
    try:
        from . import plans as P
        st = F._state_cfg().get(p["id"])
        if not st or not F._deck_ok(col, st.get("deck_id")):
            return None
        idx = F._index(col, st, None)
        by = P.unit_matches(idx, p["doc"], F._swap(st))
        return [int(x) for x in idx.counts(set().union(*by.values()) if by else set())]
    except Exception:
        oops()
        return None


def _t_study_history(args):
    col = _col()
    days = args.get("days") if isinstance(args.get("days"), int) and 1 <= args["days"] <= 730 else 30
    where, name = "", ""
    if str(args.get("search") or "").strip():
        try:
            cids = [int(c) for c in col.find_cards(str(args["search"]).strip())]
        except Exception:
            raise mcp.ToolError("Anki couldn't read that search. Its search words: deck:, tag:, is:suspended, prop:lapses>3.") from None
        if not cids:
            raise mcp.ToolError("That search finds no cards here.")
        where, name = f" AND cid IN ({','.join(map(str, cids[:200000]))})", str(args["search"]).strip()
    elif str(args.get("deck") or "").strip():
        did, name = _deck(args)
        where = f" AND cid IN ({_sql(did)})"
    cut = int(col.sched.day_cutoff)
    since = (cut - 86400 * days) * 1000
    step = 1 if days <= 60 else 7
    rows = col.db.all(
        "SELECT CAST((? - id / 1000) / 86400 AS INTEGER) AS ago, count(), count(DISTINCT cid), sum(type = 0 AND lastIvl = 0), total(time), "
        f"sum(type = 1), sum(type = 1 AND ease > 1) FROM revlog WHERE id >= ? AND id < ? AND ease > 0{where} GROUP BY ago", cut, since, cut * 1000)
    first = datetime.date.fromisoformat(_today())
    got = {}
    for ago, n, cards, new, ms, rev, right in rows:
        k = int(ago) // step
        g = got.setdefault(k, [0, 0, 0, 0.0, 0, 0])
        for i, x in enumerate((n, cards, new or 0, ms or 0, rev or 0, right or 0)):
            g[i] += x
    out = []
    for k in sorted(got, reverse=True):
        n, cards, new, ms, rev, right = got[k]
        day = first - datetime.timedelta(days=k * step + (step - 1 if step > 1 else 0))
        out.append({("day" if step == 1 else "week_from"): day.isoformat(), "answers": int(n), "cards": int(cards), "new_started": int(new),
                    "minutes": round(ms / 60000.0), "right_pct": round(100.0 * right / rev) if rev >= RIGHT_MIN else None})
    studied = len(got) if step == 1 else None
    res = {"of": name or "everything", "days": days, "by": "day" if step == 1 else "week", "rows": out,
           "means": {"cards": "different cards answered" + (" (a week's is its days added up)" if step > 1 else ""),
                     "new_started": "cards answered for the first time", "right_pct": "of review answers, not learning steps; left out under 10"}}
    if studied is not None:
        res["days_studied"] = studied
    return res


def _t_plan_progress(args):
    """My plans set by set, as the plan cards count them here (plan_flow's own numbers: opened, seen, total)."""
    F = _pf()
    prog = F.refresh_progress() or {}
    want = " ".join(str(args.get("plan") or "").lower().split())
    today, out = _today(), []
    for p in F.followed():
        name = str(p.get("name") or p.get("title") or "")
        if want and want not in (str(p["id"]).lower(), name.lower()) and want not in name.lower():
            continue
        mine = prog.get(p["id"])
        if mine is None:
            out.append({"plan": name, "id": str(p["id"]), "not_here": "Its deck isn't set up in this Anki."})
            continue
        sets, tot = [], [0, 0, 0]
        more = _set_stats(p)
        for u in (p.get("doc") or {}).get("units") or []:
            if not isinstance(u, dict) or u.get("id") not in mine:
                continue
            opened, seen, total = (int(x) for x in mine[u["id"]])
            tot = [tot[0] + opened, tot[1] + seen, tot[2] + total]
            day = str(u.get("opens") or "")
            sets.append(dict({"set": str(u.get("name") or ""), "day": day, "cards": total, "open": opened, "seen": seen,
                              "seen_pct": round(100.0 * seen / total) if total else 0,
                              "when": "ahead" if day > today else "today" if day == today else "past"}, **more.get(u["id"], {})))
        behind = sum(1 for s in sets if s["when"] == "past" and s["cards"] and s["seen"] < s["cards"])
        row = {"plan": name, "id": str(p["id"]), "cards": tot[2], "open": tot[0], "seen": tot[1]}
        if more:
            # each card once: a card on two sets is in both sets' numbers above, and once here
            once = _once(p)
            if once:
                row.update(cards=once[2], open=once[0], seen=once[1], cards_summed_over_sets=tot[2],
                           on_more_than_one_set=tot[2] - once[2])
                tot = [once[0], once[1], once[2]]
        out.append({**row,
                    "seen_pct": round(100.0 * tot[1] / tot[2]) if tot[2] else 0, "past_sets_not_all_seen": behind,
                    "sets": sets[:SETS_MAX], "more_sets": max(0, len(sets) - SETS_MAX)})
    if want and not out:
        raise mcp.ToolError(f"No plan they follow is called {args.get('plan')}.")
    return {"day": today, "plans": out, "seen_means": "answered at least once (no longer new); open means in their reviews, not suspended"}


def _drain(steps):
    """A tool that works in steps, done in one go: what it returns."""
    while True:
        try:
            next(steps)
        except StopIteration as e:
            return e.value


def _t_on_track(args):
    return _drain(_on_track_steps(args))


def _on_track_steps(args):
    """Am I on track, in one call: each part as its own tool gives it; one that can't be worked out says so.
    Anki gets a turn between the parts (steps)."""
    did, name = _deck(args)
    a = {"deck": str(did)}
    out = {"deck": name}
    for key, fn, more in (("today", _t_today, {}), ("week_ahead", _t_week_ahead, a), ("finish_line", _t_finish_line, a),
                          ("blocks", _t_blocks, a), ("stuck_cards", _t_stuck_cards, dict(a, limit=10)),
                          ("plans", _t_plan_progress, {})):
        try:
            out[key] = fn(dict(more))
        except mcp.ToolError as e:
            out[key] = {"not_here": str(e)}
        yield
    return out


_SMALL = frozenset("a an and are as at by for from in is its of on or the to with what which why how does do".split())
_CLOZE = re.compile(r"\{\{c(\d+)::(.*?)(?:::.*?)?\}\}", re.S)
MATCH_READ = 30  # notes an idea reads to rank them


def _idea_words(idea):
    ws = [w.lower() for w in re.findall(r"[^\W_]+", idea) if len(w) > 1]
    return list(dict.fromkeys([w for w in ws if w not in _SMALL] or ws))[:6]


def _has(text, w):
    """The word, or a word it starts (stenosis in "stenotic" is no match; "murmur" in "murmurs" is)."""
    return re.search(r"(?<![^\W_])" + re.escape(w), text) is not None


def rank_note(words, fields, ords):
    """(score 0-100, the card of `ords` that tests it): how well a note's words answer an idea. Every word there
    counts; a word in what a cloze hides counts again for that cloze's card (a note that only mentions the idea
    beside its own point ranks under one that asks it); two of the idea's words side by side count a little."""
    raw = " ".join(str(v or "") for v in fields)
    text = plain(raw, 20000).lower()
    hit = [w for w in words if _has(text, w)]
    if not words or not hit:
        return 0, (ords[0] if ords else 0)
    by = {}
    for n, inner in _CLOZE.findall(raw):
        by.setdefault(int(n) - 1, []).append(plain(inner, 2000).lower())
    best, asked = (ords[0] if ords else 0), 0.0
    for o in ords:
        got = sum(1 for w in words if any(_has(x, w) for x in by.get(o, ()))) / len(words)
        if got > asked:
            best, asked = o, got
    if not by:  # no cloze: the first field is the question
        asked = sum(1 for w in words if _has(plain(str(fields[0] if fields else ""), 2000).lower(), w)) / len(words)
    near = sum(1 for x, y in zip(words, words[1:]) if re.search(re.escape(x) + r"\w*\W+" + re.escape(y), text))
    score = 60.0 * len(hit) / len(words) + 30.0 * asked + (10.0 * near / (len(words) - 1) if len(words) > 1 else 10.0 * (len(hit) == 1))
    return int(round(min(100.0, score))), best


STEP = 0.03       # seconds of a tool's work at a time, before Anki's loop gets a turn
NOTES_STEP = 250  # notes read at a time


def _t_match_cards(args):
    return _drain(_match_steps(args))


def _match_steps(args):
    """Every idea against the deck. The deck's notes are gone through once, for every idea's words together (an
    Anki search a word, and again with a word left out, held a big deck's window for 40 seconds: Dec 2026's review),
    then each idea's notes are read and ranked; STEP at a time, Anki live between."""
    col = _col()
    did, name = _deck(args)
    ideas = [" ".join(str(x).split())[:120] for x in (args.get("ideas") if isinstance(args.get("ideas"), list) else []) if str(x).strip()][:M.IDEAS_MAX]
    if not ideas:
        raise mcp.ToolError("ideas is a list, each two to four key words.")
    each = args.get("each") if isinstance(args.get("each"), int) and 1 <= args["each"] <= 10 else 5
    words_of = [_idea_words(idea) for idea in ideas]
    held = {w: set() for ws in words_of for w in ws}  # a word: the notes that have it
    cards = {}  # a note: its cards in the deck
    for nid, cid in col.db.all(f"SELECT nid, id FROM cards WHERE id IN ({_sql(did)}) ORDER BY id"):
        cards.setdefault(int(nid), []).append(int(cid))
    nids, t = sorted(cards), time.perf_counter()
    for i in range(0, len(nids), NOTES_STEP):
        for nid, flds in col.db.all(f"SELECT id, flds FROM notes WHERE id IN ({','.join(map(str, nids[i:i + NOTES_STEP]))})"):
            low = str(flds or "").lower()
            for w, have in held.items():
                if w in low:
                    have.add(int(nid))
        if time.perf_counter() - t >= STEP:
            yield
            t = time.perf_counter()

    def find(use):
        return sorted(set.intersection(*(held[w] for w in use))) if use else []
    out, read = [], 0
    for idea, words in zip(ideas, words_of):
        found = find(words)
        if len(found) < 2 and len(words) > 2:  # every word, then the idea less one word at a time, then its two longest
            for i in range(len(words)):
                found += [n for n in find(words[:i] + words[i + 1:]) if n not in found]
                if len(found) >= MATCH_READ:
                    break
        if not found:
            found = find(sorted(words, key=len, reverse=True)[:2])
        rows = []
        for nid in found[:MATCH_READ]:  # a note once: its cards are siblings, and five of one note's clozes aren't five matches
            try:
                mine = [col.get_card(c) for c in cards[nid]]
                fields = [v for _k, v in mine[0].note().items()]
            except Exception:
                continue  # it went between two steps
            by_ord = {int(getattr(c, "ord", 0) or 0): c for c in mine}
            score, o = rank_note(words, fields, sorted(by_ord))
            card = by_ord.get(o) or mine[0]
            row = {"card": int(card.id), "text": next((plain(v, 200) for v in fields if str(v or "").strip()), ""),
                   "suspended": int(card.queue) == -1, "seen": int(card.type) != 0, "score": score,
                   "match": "direct" if score >= 75 else "partial" if score >= 40 else "mentions"}
            if len(mine) > 1:
                row["same_note"] = [int(c.id) for c in mine if c is not card][:10]
            rows.append(row)
            if time.perf_counter() - t >= STEP:
                yield
                t = time.perf_counter()
        rows.sort(key=lambda r: -r["score"])
        read += len(rows)
        out.append({"idea": idea, "matches": len(rows), "direct": sum(1 for r in rows if r["match"] == "direct"), "cards": rows[:each]})
    _log(f"Matched {len(ideas)} idea{'s' if len(ideas) != 1 else ''} to your cards, read {read}")
    best = {x["idea"]: x["cards"][0]["match"] if x["cards"] else "" for x in out}
    return {"deck": name, "ideas": out, "none_for": [i for i, m in best.items() if m in ("", "mentions")],
            "look_at": [i for i, m in best.items() if m == "partial"],
            "match_means": "direct: the note asks it. partial: most of its words are there. mentions: the words appear beside another point. "
                           "none_for: the ideas this deck has no card for. look_at: read the card, it usually tests the idea. "
                           "A row is a note; card is the one of its cards that tests the idea, same_note its other cards: pass them too when the whole note fits."}


def _t_week_ahead(args):
    from . import ahead_flow
    did, name = _deck(args)
    v = ahead_flow.deck_view(_col(), did, _sql(did), _exam())
    if not v:
        raise mcp.ToolError(f"{name} has too few reviews yet for a forecast.")
    way = next((w for w in v["ways"] if w["key"] == v["on"]), v["ways"][0])
    secs = float(v.get("secs") or 10.0)
    days = (v.get("days") or [])[7:21]
    return {"deck": name, "new_cards_paused": bool(v.get("off")),
            "days": [{"day": d, "cards": int(round(way["cards"][i])), "answers": int(round(way["answers"][i])),
                      "minutes": int(round(way["answers"][i] * secs / 60.0))} for i, d in enumerate(days)],
            "new_cards_a_day": round(float(v.get("rate") or 0) / 7.0, 1), "seconds_an_answer": round(secs, 1),
            "new_left": int(v.get("left") or 0), "counted_from": "their own reviews" if v.get("own") else "usual figures, till they have more reviews"}


def _finish(args):
    from . import finish_flow
    did, name = _deck(args)
    over = {}
    if args.get("goal") in ("seen", "mature"):
        over["goal"] = args["goal"]
    if isinstance(args.get("limit_minutes"), int) and args["limit_minutes"] in (90, 120, 150, 180):
        over.update(cap=args["limit_minutes"], way="cap")
    if isinstance(args.get("pace"), int) and not isinstance(args.get("pace"), bool) and 1 <= args["pace"] <= 300:
        over.update(pace=args["pace"], way="own")
    if isinstance(args.get("high_yield_only"), bool):
        over["hy"] = args["high_yield_only"]
    if isinstance(args.get("whole_deck"), bool):
        over["scope"] = "all" if args["whole_deck"] else "open"
    v = finish_flow.view(_col(), did, _sql(did), _exam(), over)
    if v.get("few"):
        raise mcp.ToolError(f"{name} has too few reviews yet for a finish line.")
    return name, v


_WD = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
SIM_ROWS = 60


def _t_simulate(args):
    """finish_line on a calendar of the person's own: days off, breaks, a pace that changes, a block's cards on its dates."""
    import datetime
    from . import finish as FN, finish_flow
    did, name = _deck(args)
    over = {}
    if args.get("goal") in ("seen", "mature"):
        over["goal"] = args["goal"]
    if isinstance(args.get("high_yield_only"), bool):
        over["hy"] = args["high_yield_only"]
    if isinstance(args.get("whole_deck"), bool):
        over["scope"] = "all" if args["whole_deck"] else "open"
    raw = {}
    v = finish_flow.view(_col(), did, _sql(did), _exam(), over, raw=raw)
    if v.get("few") or not raw:
        raise mcp.ToolError(f"{name} has too few reviews yet to work this out.")
    today = datetime.date.fromisoformat(raw["today"])

    def day(x, what):
        try:
            k = (datetime.date.fromisoformat(str(x or "").strip()) - today).days
        except ValueError:
            raise mcp.ToolError(f"{what} is a day, YYYY-MM-DD.") from None
        return max(0, min(FN.SIM_H, k))

    def rows(key):
        got = args.get(key)
        return [x for x in got if isinstance(x, dict)][:40] if isinstance(got, list) else []

    def num(x, top):
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= top else None
    pace = num(args.get("new_a_day"), FN.PACE_MAX)
    pace = float(v["pace"]) if pace is None else float(pace)
    off = sorted({_WD[str(x).lower()[:3]] for x in (args.get("days_off") if isinstance(args.get("days_off"), list) else []) if str(x).lower()[:3] in _WD})
    if len(off) == 7:
        raise mcp.ToolError("days_off leaves no day to study.")
    breaks = [(day(b.get("from"), "A break's from"), day(b.get("to"), "A break's to")) for b in rows("breaks")]
    paces = []
    for x in rows("pace_changes"):
        n = num(x.get("new_a_day"), FN.PACE_MAX)
        if n is None:
            raise mcp.ToolError(f"A pace change's new_a_day is a number from 0 to {FN.PACE_MAX}.")
        paces.append((day(x.get("from"), "A pace change's from"), float(n)))
    extra, said = [], []
    for x in rows("blocks"):
        n = num(x.get("cards"), 50000)
        if not n:
            raise mcp.ToolError("A block's cards is how many it has.")
        a, b = day(x.get("from"), "A block's from"), day(x.get("to") or x.get("from"), "A block's to")
        inside = bool(x.get("in_this_deck"))
        extra.append((a, max(a, b), n, inside))
        said.append({"name": " ".join(str(x.get("name") or "").split())[:60], "cards": int(n), "counted_toward_finishing": inside})
    on_share = (7 - len(off)) / 7.0  # "10 a day" with Sunday off is 60 a week: finish.py's pace is the week's average
    pace_said, pace = pace, pace * on_share
    paces = [(d, n * on_share) for d, n in paces]
    sim = FN.simulate(raw["left"], raw["togo"], raw["goal"], raw["ex_a"], raw["ka"], raw["secs"], raw["rate"], raw["wd0"],
                      raw["lag"], pace, off=off, breaks=breaks, paces=paces, extra=extra)
    iso = lambda k: (today + datetime.timedelta(days=int(k))).isoformat()  # noqa: E731
    wk = sim["weeks"]
    step = 1 if len(wk) <= SIM_ROWS else 4 if len(wk) <= SIM_ROWS * 4 else 13
    table = [{"week_from": iso(i * 7), "weeks": len(wk[i:i + step]), "new_cards": int(round(sum(n for n, _m in wk[i:i + step]))),
              "minutes_a_day": int(round(sum(m for _n, m in wk[i:i + step]) / len(wk[i:i + step])))} for i in range(0, len(wk), step)]
    busiest = max(range(len(wk)), key=lambda i: wk[i][1]) if wk else 0
    out = {"deck": name, "done_means": "seen once" if raw["goal"] == "seen" else "mature (21 days between reviews)",
           "new_left": int(raw["left"]), "finish": iso(sim["end"]) if sim["end"] is not None else None, "in_days": sim["end"],
           "last_new_card": iso(sim["done"]) if sim["done"] else None,
           "busiest_week": {"week_from": iso(busiest * 7), "minutes_a_day": int(round(sim["peak"]))},
           "minutes_a_day_now": int(round(raw.get("usual") or 0)), "by_week": table[:SIM_ROWS],
           "assumed": {"new_a_day_on_days_they_study": pace_said, "days_off": [k for k, i in _WD.items() if i in off], "breaks": len(breaks),
                       "pace_changes": len(paces), "blocks": said,
                       "how": "Their own log: how often they're right, where their misses land, their seconds an answer, and the weekdays "
                              "they start new cards. Reviews go on through a break; only new cards stop. Past three years it's a steady-state estimate."}}
    if sim["done"] is None:
        out["not_within_10_years"] = {"new_left_then": sim["left_after"]}
    if raw.get("exam_in"):
        out["exam"] = {"date": _exam(), "finished_before_it": sim["end"] is not None and sim["end"] <= raw["exam_in"]}
    return out


def _t_finish_line(args):
    name, v = _finish(args)
    words = {"pace4": "their last 4 weeks", "pace12": "their last 12 weeks", "exam": "a week before their exam",
             "cap": f"under {int(v['cap'])} minutes a day", "own": "the pace asked"}
    why = {"noexam": "no exam date set", "nopace": "no pace gets there in time", "over": "their reviews alone already pass it"}
    f = v["facts"]
    return {"deck": name, "done_means": "seen once" if v["goal"] == "seen" else "mature (21 days between reviews)",
            "cards": {"counted": v["total"], "seen": v["seen"], "mature": v["mature"], "new_left": v["left"],
                      "whole_deck": v["scope"] == "all", "high_yield_only": bool(v["hy"])},
            "pace": {"new_a_day": v["pace"], "is": words.get(v["way"], "")},
            "finish": v["day"] or None, "in_days": v["end"], "more_than_3_years": v["kind"] == "none",
            "busiest_week_minutes_a_day": int(round(v["peak"])), "minutes_a_day_now": int(round(v["usual"] or 0)),
            "tomorrow": {"new": v["next"]["new"], "reviews": v["next"]["reviews"], "minutes": int(round(v["next"]["mins"]))},
            "other_paces": [dict({"is": words[w["key"]]}, **({"new_a_day": w["pace"], "finish": w.get("day"),
                                                               "busiest_week_minutes_a_day": int(round(w["peak"]))}
                                                              if w.get("pace") is not None else {"cannot": why.get(w.get("why"), "")}))
                            for w in v["ways"]],
            "exam": v["exam"] or None,
            "counted_from": {"new_a_day_last_4_weeks": round(f["p4"], 1), "new_a_day_last_12_weeks": round(f["p12"], 1),
                             "seconds_an_answer": round(f["secs"], 1), "days_studied_of_28": f["studied"],
                             "new_by_weekday_mon_first": [round(x, 1) for x in f["week"]]}}


def _t_blocks(args):
    name, v = _finish(args)
    said = {"now": "in it now", "ahead": "ahead", "done": "been through"}
    return {"deck": name, "blocks": [{"name": b["name"], "cards": b["total"], "seen": b["seen"], "left": b["left"],
                                      "hours_left": round(b["hours"], 1), "where": said[b["state"]]} for b in v["blocks"]]}


def _row_search(row):
    """A not-sticking topic as an Anki search, so an app can line its cards up (propose_study's search)."""
    find = row.get("find") if isinstance(row.get("find"), dict) else {}
    parts = [f'"{k}:{str(x)}"' for key, k in (("tags", "tag"), ("decks", "deck")) for x in (find.get(key) or [])[:8]]
    return {"search": " or ".join(parts)} if parts else {}


def _t_insights(args):
    from . import team_flow
    did, name = _deck(args)
    v = team_flow.insights(did, None, _exam())
    r = v.get("right") or {}
    pct = (lambda p: round(100.0 * p[0] / p[1]) if p and p[1] else None)
    out = {"deck": name, "right_pct_2_weeks": pct(r.get("now")), "right_pct_2_weeks_before": pct(r.get("before")),
           "anki_aims_for_pct": int(v.get("target") or 90),
           "not_sticking": [{"topic": str(x.get("name") or ""), "cards": int(x.get("of") or 0), "not_right_yet": int(x.get("stuck") or 0),
                             "forgot": int(x.get("forgot") or 0), **_row_search(x)} for x in (v.get("rows") or [])[:12]],
           "leeches_suspended": int(v.get("leeches") or 0), "one_miss_from_a_leech": int(v.get("near") or 0)}
    if v.get("hero"):
        out["at_risk_before_exam"] = len(v["hero"])
    return out


def _not_counted(did, day):
    """What readiness leaves out: the deck's suspended cards, and how many of them a lecture or a plan of theirs opens
    by the exam's day. A big shared deck is mostly suspended, and "134 not seen" beside 400 nobody mentioned read as
    nearly ready. {} with none suspended."""
    out = {int(c) for c in _col().db.list(f"SELECT id FROM cards WHERE id IN ({_sql(did)}) AND queue = -1")}
    if not out:
        return {}
    coming = {int(c) for lec in lectures() if str(lec["day"]) <= day for c in lec.get("cids") or []}
    try:
        from . import plans as P
        F = _pf()
        for p in F.followed():
            st = F._state_cfg().get(p["id"])
            if p.get("paused") or not st or not F._deck_ok(_col(), st.get("deck_id")):
                continue
            by = P.unit_matches(F._index(_col(), st, None), p["doc"], F._swap(st))
            days = {u["id"]: str(u.get("opens") or "") for u in p["doc"].get("units") or [] if isinstance(u, dict) and u.get("id")}
            coming.update(int(c) for uid, cids in by.items() if "" < days.get(uid, "") <= day for c in cids)
    except Exception:
        oops()
    n = len(out & coming)
    return {"suspended_not_counted": len(out), "suspended_opening_before_the_exam": n,
            "suspended_means": "The counts above are only the cards in their reviews. These are suspended: say so, and ask whether the exam "
                               "covers them before calling anyone ready (find_topics shows a topic's cards and how many are seen)."}


def _t_readiness(args):
    """3.11.8: Insights' exam box, as counts (ready.py): the same view the board draws, a plan on the deck or not."""
    from . import team_flow
    did, name = _deck(args)
    p = None
    try:
        d = next((x for x in team_flow.you_decks() if int(x.get("did") or 0) == int(did)), None)
        p = d.get("pid") if d else None
    except Exception:
        oops()
    v = team_flow.insights(did, p, _exam())
    aim, r = v.get("aim") or {}, v.get("ready") if isinstance(v.get("ready"), dict) else None
    if not (aim.get("name") and r):
        return {"deck": name, "no_exam_soon": "No exam date of theirs, or event of a plan on this deck, in the next three weeks. "
                                              "They set their exam on You › Insights (Add exam date); propose_exam can ask for it."}
    out = {"deck": name, "exam": {"day": str(aim.get("day") or ""), "in_days": int(aim.get("in") or 0),
                                  "is": "their own exam date" if aim.get("kind") == "exam" else str(aim.get("name") or "")[:60]},
           "cards": int(r.get("of") or 0), "not_seen": int(r.get("unseen") or 0)}
    if r.get("checked"):
        out.update(solid=int(r.get("solid") or 0), slipping=int(r.get("slip") or 0), anki_aims_for_pct=int(v.get("target") or 90))
        if r.get("mins"):
            out["slipping_minutes"] = int(r["mins"])
    else:
        out.update(seen=int(r.get("solid") or 0), fsrs_off="FSRS is off in this Anki: nothing says which cards will slip by then.")
    if aim.get("kind") == "exam":
        out.update(_not_counted(did, str(aim.get("day") or "")))
    else:
        out["covers"] = "only the plan's sets that lead up to it, the ones not opened yet too (they count as not seen)"
    by = r.get("by") if isinstance(r.get("by"), dict) else {}
    if by.get("by"):
        out["not_seen_at_their_pace"] = {"new_a_day_last_4_weeks": by.get("pace"), "all_seen_by": by["by"],
                                         "still_not_seen_on_the_day": int(by.get("late") or 0)}
    if aim.get("since"):
        out["covers"] = f"cards started since {aim['since']}, and the deck's new cards waiting"
    out["means"] = "Counts of cards, not a predicted score. Their Anki has Study on the slipping ones: You › Insights."
    return out


def _t_stuck_cards(args):
    from .leech_flow import topic
    did, name = _deck(args)
    lim = args.get("limit") if isinstance(args.get("limit"), int) and 1 <= args["limit"] <= 200 else 30
    col = _col()
    scope = f"c.id IN ({_sql(did)})"
    if str(args.get("search") or "").strip():
        try:
            found = [int(c) for c in col.find_cards(str(args["search"]).strip())]
        except Exception:
            raise mcp.ToolError("Anki couldn't read that search. Its search words: deck:, tag:, is:suspended, prop:lapses>3.") from None
        scope += f" AND c.id IN ({','.join(map(str, found[:200000])) or '0'})"
    since = (int(col.sched.day_cutoff) - 86400 * 30) * 1000
    # these 30 days, a card at a time: misses while learning, misses of a mature card, and how long a right answer takes
    late = {int(c): (int(a or 0), int(b or 0), float(s or 0)) for c, a, b, s in col.db.all(
        f"SELECT r.cid, sum(r.ease = 1 AND r.type IN (0, 2)), sum(r.ease = 1 AND r.type = 1 AND r.lastIvl >= 21), "
        f"avg(CASE WHEN r.ease > 1 AND r.type = 1 THEN r.time END) FROM revlog r JOIN cards c ON c.id = r.cid "
        f"WHERE r.id >= ? AND r.ease > 0 AND {scope} GROUP BY r.cid", since)}
    rows = col.db.all(f"SELECT c.id, c.lapses, c.ivl, c.queue, n.tags FROM cards c JOIN notes n ON n.id = c.nid WHERE {scope} "
                      f"AND (c.lapses >= 2 OR c.id IN ({','.join(str(c) for c, v in late.items() if v[0] >= 3 or v[1] or v[2] >= SLOW_MS) or '0'})) "
                      "ORDER BY c.lapses DESC, c.id")

    def kind(cid, lap):
        learn, forgot, ms = late.get(int(cid), (0, 0, 0.0))
        return ("forgotten" if forgot else "keeps lapsing" if int(lap) >= 4 else "never stuck" if learn >= 3 else
                "slow" if ms >= SLOW_MS and int(lap) < 2 else "keeps lapsing" if int(lap) >= 2 else "never stuck")
    cards = [{"card": int(c), "lapses": int(lap), "interval_days": int(iv or 0), "suspended": int(q) == -1, "topic": topic(tg),
              "kind": kind(c, lap)} for c, lap, iv, q, tg in rows]
    by, kinds = {}, {}
    for x in cards:
        t = by.setdefault(x["topic"] or "", {"topic": x["topic"] or "", "cards": 0, "lapses": 0, "ids": []})
        t["cards"] += 1
        t["lapses"] += x["lapses"]
        if len(t["ids"]) < 12:
            t["ids"].append(x["card"])
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    topics = sorted((t for t in by.values() if t["topic"] and t["cards"] >= 2), key=lambda t: (-t["cards"], -t["lapses"], t["topic"]))[:20]
    return {"deck": name, "stuck": len(cards), "by_kind": kinds, "topics": topics, "cards": cards[:lim],
            "kinds": {"never stuck": "missed 3 or more times while learning, these 30 days", "forgotten": "was mature, missed these 30 days",
                      "keeps lapsing": "2 or more lapses in all", "slow": "right, but 20 seconds or more a time"}}


SLOW_MS = 20000


def _t_find_topics(args):
    did, name = _deck(args)
    words = [w for w in str(args.get("words") or "").lower().replace("_", " ").split() if w][:6]
    if not words:
        raise mcp.ToolError("Which words? A topic's name, a lecture's.")
    count, seen, read = {}, {}, {}
    for tags, ctype in _col().db.all(f"SELECT n.tags, c.type FROM cards c JOIN notes n ON n.id = c.nid WHERE c.id IN ({_sql(did)})"):
        if tags not in read:
            read[tags] = [t for t in str(tags or "").split() if all(w in t.lower().replace("_", " ") for w in words)]
        for t in read[tags]:
            count[t] = count.get(t, 0) + 1
            seen[t] = seen.get(t, 0) + (1 if int(ctype) != 0 else 0)
    top = sorted(count, key=lambda t: (-count[t], t))[:60]
    return {"deck": name, "tags": [{"tag": t, "cards": count[t], "seen": seen[t], "search": f'tag:"{t}"'} for t in top],
            "more": max(0, len(count) - len(top))}


def _t_show_in_anki(args):
    import aqt
    search = str(args.get("search") or "").strip()
    if not search:
        cids = _real(_ids(args.get("cards")))
        if not cids:
            raise mcp.ToolError("None of those cards are in this Anki.")
        search = "cid:" + ",".join(map(str, cids))
    aqt.dialogs.open("Browser", mw).search_for(search)
    return {"shown": True}


def _t_find_cards(args):
    search = str(args.get("search") or "").strip()
    if not search:
        raise mcp.ToolError("What should it search for? Anki's own search words work.")
    lim = args.get("limit") if isinstance(args.get("limit"), int) and 1 <= args["limit"] <= M.FIND_MAX else 100
    try:
        cids = [int(c) for c in _col().find_cards(search)]
    except Exception:
        raise mcp.ToolError("Anki couldn't read that search. Its search words: deck:, tag:, is:suspended, prop:lapses>3.") from None
    return {"matches": len(cids), "cards": cids[:lim]}


def _state_of(card, today):
    q, t = int(card.queue), int(card.type)
    if q == -1:
        return "suspended, never seen" if t == 0 else "suspended"
    if t == 0:
        return "new"
    return "learning" if t in (1, 3) else "review"


def _t_read_cards(args):
    col = _col()
    cids = _real(_ids(args.get("cards"), M.READ_MAX))
    if not cids:
        raise mcp.ToolError("None of those cards are in this Anki.")
    today = int(getattr(col.sched, "today", 0) or 0)
    out = []
    for cid in cids:
        card = col.get_card(cid)
        note = card.note()
        row = {"card": cid, "note_id": int(note.id), "note_guid": str(note.guid), "card_number": int(card.ord),
               "plan_pick": [str(note.guid), int(card.ord)], "note_type": str(note.note_type()["name"]), "deck": str(col.decks.name(card.odid or card.did)),
               "fields": {str(k): plain(v) for k, v in note.items() if str(v or "").strip()},
               "tags": list(note.tags)[:60], "state": _state_of(card, today), "interval_days": int(card.ivl or 0),
               "lapses": int(card.lapses or 0), "reviews": int(card.reps or 0)}
        if int(card.type) == 2 and int(card.queue) != -1:
            row["due_in_days"] = int(card.odue or card.due) - today
        out.append(row)
    _log(f"Read {len(out)} card{'s' if len(out) != 1 else ''}")
    return {"cards": out}


_IMG = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']?([^\"'>\s]+)", re.I)
_SND = re.compile(r"\[sound:([^\]]+)\]")
_KINDS = {".png": ("image", "image/png"), ".jpg": ("image", "image/jpeg"), ".jpeg": ("image", "image/jpeg"),
          ".gif": ("image", "image/gif"), ".webp": ("image", "image/webp"),
          ".mp3": ("audio", "audio/mpeg"), ".wav": ("audio", "audio/wav"), ".ogg": ("audio", "audio/ogg"), ".m4a": ("audio", "audio/mp4")}
MEDIA_FILES = 4          # a call's pictures and sounds
MEDIA_BYTES = 1500000    # one file; a bigger one is named, not sent
_SHAPE = re.compile(r"image-occlusion:(\w+)((?::[\w-]+=[^:}]*)*)")


def _t_card_media(args):
    """One card's pictures and sound from this computer's media folder, and where an image occlusion's masks are.
    Only files the card's own note names, by their bare names, of kinds a picture or a sound is."""
    import base64
    import os
    import urllib.parse
    col = _col()
    cids = _real(_ids([args.get("card")], 1))
    if not cids:
        raise mcp.ToolError("That card isn't in this Anki.")
    card = col.get_card(cids[0])
    note = card.note()
    raw = " ".join(str(v or "") for _k, v in note.items())
    names = list(dict.fromkeys([urllib.parse.unquote(html.unescape(x)) for x in _IMG.findall(raw)] + _SND.findall(raw)))
    folder = os.path.realpath(col.media.dir())
    files, blocks, left = [], [], MEDIA_FILES
    for name in names[:20]:
        kind = _KINDS.get(os.path.splitext(name)[1].lower())
        path = os.path.realpath(os.path.join(folder, name))
        row = {"file": name[:120]}
        if not kind or os.path.basename(name) != name or os.path.dirname(path) != folder or not os.path.isfile(path):
            row["sent"] = False
            row["why"] = "not a picture or sound in this Anki's media"
        elif os.path.getsize(path) > MEDIA_BYTES:
            row.update(sent=False, why="too big to send", kind=kind[0])
        elif left <= 0:
            row.update(sent=False, why=f"{MEDIA_FILES} a call", kind=kind[0])
        else:
            with open(path, "rb") as f:
                blocks.append({"type": kind[0], "data": base64.b64encode(f.read()).decode("ascii"), "mimeType": kind[1]})
            left -= 1
            row.update(sent=True, kind=kind[0])
        files.append(row)
    masks = []
    for n, inner in _CLOZE.findall(raw):
        m = _SHAPE.search(inner)
        if m:
            masks.append(dict({"cloze": int(n), "shape": m.group(1), "this_card": int(n) - 1 == int(card.ord)},
                              **{k: v for k, v in (kv.split("=", 1) for kv in m.group(2).split(":") if "=" in kv)
                                 if k in ("left", "top", "width", "height", "rx", "ry", "points")}))
    _log(f"Looked at a card's pictures and sound ({len(blocks)})")
    return {"card": cids[0], "files": files, "masks": masks[:60],
            "masks_mean": "an image occlusion's hidden areas, as fractions of the picture; this_card: the one this card asks" if masks else "",
            "_media": blocks}


def _t_card_history(args):
    from .leech_flow import anki_day
    col = _col()
    try:
        cid = int(args.get("card"))
    except (TypeError, ValueError):
        raise mcp.ToolError("card is one card's id.") from None
    if not _real([cid]):
        raise mcp.ToolError("That card isn't in this Anki.")
    cut = int(col.sched.day_cutoff)
    ease = {1: "again", 2: "hard", 3: "good", 4: "easy"}
    rows = col.db.all("SELECT id, ease, ivl, time FROM revlog WHERE cid = ? AND ease > 0 ORDER BY id DESC LIMIT 80", cid)
    return {"card": cid, "reviews": [{"day": anki_day(t, cut), "answer": ease.get(int(e), ""),
                                      "interval_after_days": int(iv) if int(iv) > 0 else 0, "seconds": round(int(ms) / 1000.0, 1)}
                                     for t, e, iv, ms in reversed(rows)]}


def _t_note_types(args):
    col = _col()
    used = {int(m): int(n) for m, n in col.db.all("SELECT mid, count() FROM notes GROUP BY mid")}
    out = []
    for x in col.models.all_names_and_ids():
        m = col.models.get(x.id) or {}
        out.append({"name": str(x.name), "fields": [str(f["name"]) for f in m.get("flds") or []],
                    "cloze": int(m.get("type") or 0) == 1, "notes": used.get(int(x.id), 0)})
    out.sort(key=lambda r: -r["notes"])
    return {"note_types": out[:40]}


# ---- proposing ----

def _n(n, one, many=None):
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _tag_list(v, most=10):
    out = []
    for t in (v if isinstance(v, list) else [])[:most]:
        t = "".join(str(t).split())[:100]
        if t and t not in out:
            out.append(t)
    return out


def _t_propose_open(args):
    cids = _real(_ids(args.get("cards")), "AND queue = -1")
    if not cids:
        raise mcp.ToolError("None of those are suspended here: nothing to unsuspend.")
    return _propose("open", f"Unsuspend {_n(len(cids), 'card')}", args.get("why"), cids=cids)


def _t_propose_tags(args):
    cids = _real(_ids(args.get("cards")))
    add, remove = _tag_list(args.get("add")), _tag_list(args.get("remove"))
    if not cids:
        raise mcp.ToolError("None of those cards are in this Anki.")
    if not add and not remove:
        raise mcp.ToolError("Which tags? add or remove, a list of each.")
    bad = [t for t in remove if t[:1] in MARKS or any(seg[:1] in MARKS for seg in t.split("::"))]
    if bad:
        raise mcp.ToolError(f"{bad[0]} is a shared deck's own tag: it stays. Only tags of the person's own come off.")
    said = " · ".join(x for x in (("add " + ", ".join(add)) if add else "", ("take off " + ", ".join(remove)) if remove else "") if x)
    return _propose("tags", f"Tag {_n(len(cids), 'card')}: {said}", args.get("why"), cids=cids, add=add, remove=remove)


STUDY_MAX = 500


def _t_propose_study(args):
    col = _col()
    rule = []
    if args.get("cards"):
        cids = _real(_ids(args.get("cards")), "AND queue != -1")
    else:
        days = args.get("missed_days") if isinstance(args.get("missed_days"), int) and 1 <= args["missed_days"] <= 30 else 0
        search = str(args.get("search") or "").strip()
        if not days and not search:
            raise mcp.ToolError("Which cards? cards, or a rule: missed_days and/or search.")
        parts = ["-is:suspended"]
        if str(args.get("deck") or "").strip():
            parts.append('"deck:' + _deck(args)[1].replace('"', '\\"') + '"')
        if days:
            parts.append(f"rated:{days}:1")
            rule.append(f"missed in the last {_n(days, 'day')}")
        if search:
            parts.append(f"({search})")
            rule.append(search[:80])
        try:
            found = [int(c) for c in col.find_cards(" ".join(parts))]
        except Exception:
            raise mcp.ToolError("Anki couldn't read that search. Its search words: deck:, tag:, rated:7:1, prop:lapses>3.") from None
        if len(found) > STUDY_MAX:  # the most missed first
            order = {int(c): i for i, c in enumerate(col.db.list(
                f"SELECT id FROM cards WHERE id IN ({','.join(map(str, found))}) ORDER BY lapses DESC, id LIMIT {STUDY_MAX}"))}
            found = sorted(order, key=order.get)
        cids = found
    title = " ".join(str(args.get("title") or "").replace("::", ": ").split())[:60]
    if not cids:
        raise mcp.ToolError("No card of those is in their reviews." if rule else
                            "None of those are in their reviews (suspended cards can't be studied: propose_open first).")
    if not title:
        raise mcp.ToolError("A title for the deck, a few words.")
    return _propose("study", f"Study deck “{title}”: {_n(len(cids), 'card')}", args.get("why"), lines=rule, cids=cids, name=title)


FILTER_LIMIT = 1000


def _filtered(ref, what="deck"):
    """(deck id, name, its dict) for a filtered deck named by id or name."""
    did, name = _deck({"deck": ref})
    d = _col().decks.get(did) or {}
    if not d.get("dyn"):
        raise mcp.ToolError(f"{name} isn't a filtered deck ({what}). decks lists them; propose_study makes one.")
    return did, name, d


def _t_propose_filtered_deck(args):
    col = _col()
    if not str(args.get("deck") or "").strip():
        raise mcp.ToolError("Which filtered deck? decks lists them.")
    did, name, d = _filtered(args.get("deck"))
    do = str(args.get("do") or "")
    short = name.split("::")[-1]
    n_in = int(col.db.scalar("SELECT count() FROM cards WHERE did = ?", did) or 0)
    if do == "rebuild":
        return _propose("fdeck", f"Rebuild “{short}”", args.get("why"), lines=[f"{_n(n_in, 'card')} in it now, filled again from its search"], do=do, fdid=did)
    if do == "empty":
        if not n_in:
            raise mcp.ToolError(f"{name} is empty already.")
        return _propose("fdeck", f"Empty “{short}”: {_n(n_in, 'card')} back to their decks", args.get("why"),
                        lines=["The deck stays, empty. No card or review is lost."], do=do, fdid=did)
    if do == "change":
        search = " ".join(str(args.get("search") or "").split())[:500]
        limit = args.get("limit") if isinstance(args.get("limit"), int) and not isinstance(args.get("limit"), bool) and 1 <= args["limit"] <= FILTER_LIMIT else None
        resched = args.get("reschedule") if isinstance(args.get("reschedule"), bool) else None
        if not search and limit is None and resched is None:
            raise mcp.ToolError("What changes? search, limit or reschedule.")
        lines = []
        if search:
            try:
                found = len(col.find_cards(search))
            except Exception:
                raise mcp.ToolError("Anki couldn't read that search. Its search words: deck:, tag:, is:due, rated:7:1, prop:lapses>3.") from None
            if not found:
                raise mcp.ToolError("That search finds no card here.")
            lines.append(f"Search: {search[:110]} ({_n(found, 'card')})")
        if limit is not None:
            lines.append(f"Up to {_n(limit, 'card')}")
        if resched is not None:
            lines.append("Answers reschedule the cards" if resched else "Answers don't reschedule the cards (a cram)")
        return _propose("fdeck", f"Change “{short}” and rebuild it", args.get("why"), lines=lines, do=do, fdid=did,
                        search=search, limit=limit, resched=resched)
    if do == "merge":
        if not str(args.get("from") or "").strip():
            raise mcp.ToolError("from: the filtered deck whose cards join this one.")
        oid, oname, od = _filtered(args.get("from"), "from")
        if oid == did:
            raise mcp.ToolError("Those are the same deck.")
        if len(d.get("terms") or []) > 1:
            raise mcp.ToolError(f"{name} has two searches already, Anki's most. Change its search to cover both.")
        term = (od.get("terms") or [[""]])[0]
        if not str(term[0] or "").strip():
            raise mcp.ToolError(f"{oname} has no search to bring over.")
        return _propose("fdeck", f"Merge “{oname.split('::')[-1]}” into “{short}”", args.get("why"),
                        lines=[f"“{short}” also takes: {str(term[0])[:100]}", f"“{oname.split('::')[-1]}” is emptied and stays, empty"],
                        do=do, fdid=did, other=oid, search=str(term[0]), limit=int(term[1] or 100))
    raise mcp.ToolError("do is rebuild, empty, change or merge.")


def _fdeck_yes(col, d):
    """A filtered deck's change, one undo step. Nothing here deletes a deck, a card or a review."""
    did, do = int(d.get("fdid") or 0), d.get("do")
    if not (col.decks.get(did) or {}).get("dyn"):
        raise RuntimeError("deck gone")
    pos = _undo(col, "Due Crew: a filtered deck, from your AI app")
    if do == "empty":
        col.sched.empty_filtered_deck(did)
    elif do == "rebuild":
        col.sched.rebuild_filtered_deck(did)
    else:
        deck = col.sched.get_or_create_filtered_deck(did)
        terms = deck.config.search_terms
        if do == "merge":
            other = int(d.get("other") or 0)
            if not (col.decks.get(other) or {}).get("dyn"):
                raise RuntimeError("deck gone")
            col.sched.empty_filtered_deck(other)
            t = terms.add()
            t.search, t.limit, t.order = str(d.get("search") or ""), int(d.get("limit") or 100), terms[0].order
        else:
            if d.get("search"):
                terms[0].search = str(d["search"])
            if d.get("limit"):
                terms[0].limit = int(d["limit"])
            if d.get("resched") is not None:
                deck.config.reschedule = bool(d["resched"])
        col.sched.add_or_update_filtered_deck(deck)  # saves and rebuilds
    _merge(col, pos)
    _pf()._after_change()
    n = int(col.db.scalar("SELECT count() FROM cards WHERE did = ?", did) or 0)
    return f"Done: {_n(n, 'card')} in it now. Edit › Undo takes it back."


def _t_propose_tips(args):
    from . import hooks
    tips = []
    for x in (args.get("tips") if isinstance(args.get("tips"), list) else [])[:M.TIP_COUNT]:
        if not isinstance(x, dict):
            continue
        try:
            cid = int(x.get("card"))
        except (TypeError, ValueError):
            continue
        text = hooks.clean_note(x.get("text"), hooks.TIP_MAX)
        if text and _real([cid]):
            tips.append({"cid": cid, "text": text})
    if not tips:
        raise mcp.ToolError("tips is a list of {card, text}: a card here, and a line or two.")
    return _propose("tips", f"{_n(len(tips), 'tip')} on cards you keep missing", args.get("why"),
                    lines=[t["text"] for t in tips], tips=tips)


def _media_dir():
    try:
        return str(_col().media.dir())
    except Exception:
        return ""


def _media_of(v, names, left, field=None):
    """The files a note names ([{file, field}]), each checked for what it is (ai_media.check): [{src, name, kind,
    bytes, sha, have, field}]. left: [how many more this change may carry]. field: the one they all go in."""
    out = []
    for m in (v if isinstance(v, list) else []):
        if not isinstance(m, dict):
            continue
        f = field or str(m.get("field") or "").strip()
        if f not in names:
            raise mcp.ToolError(f"Each media item says which field it goes at the end of. The fields: {', '.join(names)}.")
        if left[0] <= 0:
            raise mcp.ToolError(f"{AM.FILES_MAX} files a change at most. Propose the rest as another.")
        try:
            got = AM.check(m.get("file"), _media_dir())
        except AM.Refused as e:
            raise mcp.ToolError(str(e)) from None
        left[0] -= 1
        out.append(dict(got, field=f))
    return out


def _deck_arg(deck):
    col = _col()
    did = col.decks.id_for_name(deck) if deck else None
    if not did or col.decks.is_filtered(did):
        tops = sorted(str(d.name) for d in col.decks.all_names_and_ids() if "::" not in str(d.name))[:15]
        raise mcp.ToolError(f"No deck here is called {deck}. The top ones: {', '.join(tops)}.")
    return did


def _notes_arg(args):
    """(deck, note type, its first field, notes) of a tool's new notes, each checked against the note type."""
    col = _col()
    deck, nt = str(args.get("deck") or "").strip(), str(args.get("note_type") or "").strip()
    _deck_arg(deck)
    model = col.models.by_name(nt) if nt else None
    if not model:
        raise mcp.ToolError(f"No note type here is called {nt}. note_types lists them.")
    names = [str(f["name"]) for f in model["flds"]]
    notes, left = [], [AM.FILES_MAX]
    for x in (args.get("notes") if isinstance(args.get("notes"), list) else [])[:M.NOTES_MAX]:
        fields = x.get("fields") if isinstance(x, dict) and isinstance(x.get("fields"), dict) else {}
        odd = [k for k in fields if k not in names]
        if odd:
            raise mcp.ToolError(f"{nt} has no field called {odd[0]}. Its fields: {', '.join(names)}.")
        got = {k: safe_field(str(fields[k])[:M.FIELD_MAX]) for k in names if str(fields.get(k) or "").strip()}
        media = _media_of(x.get("media") if isinstance(x, dict) else None, names, left)
        if not got.get(names[0]) and not any(m["field"] == names[0] for m in media):
            raise mcp.ToolError(f"Each note needs its first field, {names[0]}.")
        if int(model.get("type") or 0) == 1 and not re.search(r"\{\{c\d+::", got.get(names[0]) or ""):
            raise mcp.ToolError(f"{nt} is a cloze type: its {names[0]} needs a {{{{c1::…}}}}.")
        note = {"fields": got, "tags": [t for t in _tag_list(x.get("tags")) if t != NEW_TAG]}
        if media:
            note["media"] = media
        notes.append(note)
    if not notes:
        raise mcp.ToolError("notes is a list of {fields: {name: text}}.")
    return deck, nt, names[0], notes


def _files_said(files):
    """5 pictures, 2 sounds."""
    p, a = sum(1 for m in files if m["kind"] == "image"), sum(1 for m in files if m["kind"] == "audio")
    return ", ".join(x for x in (_n(p, "picture") if p else "", _n(a, "sound") if a else "") if x)


def _note_line(n, first, most=140):
    return plain(n["fields"].get(first) or next(iter(n["fields"].values()), ""), most) or "(a picture)"


def _note_rest(n, first):
    """A new card's other fields, each on its line: the answer is what the yes is about, not the question alone."""
    said = first if n["fields"].get(first) else next(iter(n["fields"]), "")
    return "\n".join(x for x in (plain(v, 600) for k, v in n["fields"].items() if k != said) if x)


def _cards_title(deck, notes):
    said = _files_said([m for n in notes for m in n.get("media") or []])
    return f"{_n(len(notes), 'new card')} in {deck.split('::')[-1]}" + (f" · {said}" if said else "")


def _t_propose_cards(args):
    deck, nt, first, notes = _notes_arg(args)
    return _propose("cards", _cards_title(deck, notes), args.get("why"),
                    lines=[_note_line(n, first) for n in notes], deck=deck, note_type=nt, first=first, notes=notes)


def _sha(text):
    import hashlib
    return hashlib.sha256(str(text).encode("utf-8", "replace")).hexdigest()


ASKED_MIN = 8  # their words asking for a reword: at least a few
_WHOLE = re.compile(r"<[^>]*>|\[sound:[^\]]*\]|&#?\w+;")  # what a reword can't change the inside of
_CLOZE_N = re.compile(r"\{\{c(\d+)::")


def _splits(text, a, b):
    """Whether text[a:b] begins or ends inside a tag, a sound's name or an &entity; (words put there would be
    markup, and pass safe_field as words)."""
    return any(m.start() < b and a < m.end() and not (a <= m.start() and m.end() <= b) for m in _WHOLE.finditer(text))


def _before_after(before, after, most=400):
    """A reword as the person sees it: both sides whole when they're short, else the part that changes with a little
    around it, however long that part is. A change to the markup alone is shown as markup."""
    p, q = plain(before, 10 ** 6), plain(after, 10 ** 6)
    if p == q and before != after:
        p, q = before, after
    if max(len(p), len(q)) <= most:
        return p, q
    a = next((i for i, (x, y) in enumerate(zip(p, q)) if x != y), min(len(p), len(q)))
    z = next((i for i, (x, y) in enumerate(zip(p[a:][::-1], q[a:][::-1])) if x != y), min(len(p), len(q)) - a)
    lo = max(0, a - 120)

    def cut(x):
        hi = len(x) - z + 120
        return ("…" if lo else "") + x[lo:hi] + ("…" if hi < len(x) else "")
    return cut(p), cut(q)


def _t_propose_edit(args):
    """A change to one card the person has: a stretch of a field reworded (only when they asked: they_asked), or
    pictures and sound put at a field's end. Waits by itself, with before and after; never in Yes to all."""
    col = _col()
    cids = _real(_ids([args.get("card")], 1))
    if not cids:
        raise mcp.ToolError("That card isn't in this Anki.")
    note = col.get_card(cids[0]).note()
    names = [str(k) for k, _v in note.items()]
    field = str(args.get("field") or "").strip()
    if field not in names:
        raise mcp.ToolError(f"field is the one that changes. This card's fields: {', '.join(names)}.")
    before = str(dict(note.items()).get(field) or "")
    after, hit, rep, asked = before, "", "", ""
    if args.get("find") is not None or args.get("replace") is not None:
        asked = " ".join(str(args.get("they_asked") or "").split())[:200]
        if len(asked) < ASKED_MIN:
            raise mcp.ToolError("A card's words change only when the person asked for that change. they_asked is their own words "
                                "asking for it; they see it beside the change. If they didn't ask, ask them first, or propose_tips instead.")
        find = str(args.get("find") or "")
        rep = safe_field(str(args.get("replace") or "")[:M.FIELD_MAX])
        if not find.strip():
            raise mcp.ToolError("find is the words on the card now that change, as read_cards shows them. replace is what goes there.")
        hits = [f for f in dict.fromkeys((find, html.escape(find, quote=False))) if f in before]
        if not hits:
            raise mcp.ToolError(f"Those words aren't in {field} as written. A stretch with bold, a picture or a line break inside "
                                "can't be matched: find a shorter stretch.")
        hit = hits[0]
        if before.count(hit) > 1:
            raise mcp.ToolError(f"Those words are in {field} more than once. find a longer stretch, so it's the one.")
        at = before.index(hit)
        if _splits(before, at, at + len(hit)):
            raise mcp.ToolError(f"Those words begin or end inside {field}'s formatting, a picture or a sound. find words the person reads on the card.")
        after = before.replace(hit, rep, 1)
        if after == before:
            raise mcp.ToolError("replace is the same as find: nothing would change.")
        if names[0] == field and "{{c" in before and not re.search(r"\{\{c\d+::", after):
            raise mcp.ToolError("That would take the card's last cloze out: its cards would go. Keep a {{c1::…}}.")
        lost = sorted(set(_CLOZE_N.findall(before)) - set(_CLOZE_N.findall(after)), key=int)
        if lost:
            raise mcp.ToolError(f"That would take cloze c{lost[0]} out: its card would go blank, and its reviews with it. Keep a {{{{c{lost[0]}::…}}}}.")
        if names[0] == field and not plain(after) and not _IMG.search(after):
            raise mcp.ToolError(f"A card needs its first field, {field}.")
    media = _media_of(args.get("media"), names, [AM.FILES_MAX], field=field)
    if after == before and not media:
        raise mcp.ToolError("What changes? media (files put at the field's end), or find and replace with they_asked.")
    added = _files_said(media).replace("1 picture", "a picture").replace("1 sound", "a sound")
    title = (f"Reword {field} on a card you have" + (f", and add {added}" if added else "")) if hit else f"Add {added} to a card you have"
    shared = any(seg[:1] in MARKS for t in getattr(note, "tags", []) or [] for seg in str(t).split("::"))
    old, new = _before_after(before, after) if hit else (plain(before, 400),) * 2
    return _propose("edit", title, args.get("why"), cid=cids[0], nid=int(getattr(note, "id", 0) or 0), field=field, was=_sha(before),
                    find=hit, replace=rep, media=media, asked=asked, shared=shared,
                    before=old, after=new)


def _t_propose_occlusion(args):
    """An image occlusion note of Anki's own kind: one picture, a card a box."""
    deck = str(args.get("deck") or "").strip()
    _deck_arg(deck)
    try:
        m = AM.check(args.get("file"), _media_dir())
    except AM.Refused as e:
        raise mcp.ToolError(str(e)) from None
    if m["kind"] != "image":
        raise mcp.ToolError("An image occlusion's file is a picture.")
    raw = args.get("boxes") if isinstance(args.get("boxes"), list) else []
    boxes = [AM.box(b) for b in raw[:AM.BOXES_MAX]]
    if not boxes or None in boxes:
        raise mcp.ToolError("boxes is a list of {left, top, width, height, label}: each a fraction of the picture from 0 to 1 "
                            "(left and top are the box's top left corner), inside the picture. left 0.25 is a quarter of the way across.")
    header = " ".join(str(args.get("header") or "").split())[:120]
    extra = safe_field(str(args.get("extra") or "")[:M.FIELD_MAX])
    tags = [t for t in _tag_list(args.get("tags")) if t != NEW_TAG]
    return _propose("occlusion", _io_title(header or m["name"], boxes), args.get("why"), lines=[b["label"] for b in boxes if b["label"]],
                    deck=deck, media=[m], boxes=boxes, header=header, extra=extra, tags=tags, name=header or m["name"])


def _io_title(name, boxes):
    return f"{name} · {_n(len(boxes), 'box', 'boxes')}, {_n(len(boxes), 'card')} in image occlusion"


def lecture_tag(name):
    """Lecture::<its name>, as one tag."""
    return "Lecture::" + "_".join(str(name).replace("::", " ").split())[:80]


def _t_propose_lecture(args):
    name = " ".join(str(args.get("name") or "").split())[:60]
    if not name:
        raise mcp.ToolError("The lecture's name, a few words.")
    today = datetime.date.fromisoformat(_today())
    raw = str(args.get("date") or "").strip()
    try:
        day = datetime.date.fromisoformat(raw) if raw else today
    except ValueError:
        raise mcp.ToolError("date is the lecture's day as YYYY-MM-DD.") from None
    if not today <= day <= today + datetime.timedelta(days=365):
        raise mcp.ToolError("The lecture's day is today or later, within a year.")
    cids = _real(_ids(args.get("cards"))) if args.get("cards") else []
    deck = nt = first = ""
    notes = []
    if args.get("notes"):
        deck, nt, first, notes = _notes_arg(args)
    if not cids and not notes and not any(isinstance(x, dict) and x.get("cards") for x in args.get("ideas") or []):
        raise mcp.ToolError("A lecture needs cards the deck has (cards) or new notes (deck, note_type, notes).")
    if any(lec.get("name", "").lower() == name.lower() for lec in lectures()):
        raise mcp.ToolError(f"{name} is scheduled already (scheduled lists it). They cancel it in Anki first, or give this one another name.")
    if len(lectures()) >= LECTURES_MAX:
        raise mcp.ToolError(f"{LECTURES_MAX} lectures are scheduled already. The next can wait till some have opened.")
    ideas = _ideas_arg(args.get("ideas"), cids, len(notes))
    cids += [c for x in ideas for c in x["cids"] if c not in cids]  # an idea's cards are the lecture's, listed twice or not
    cids = list(dict.fromkeys(cids))
    cov = args.get("covers") if isinstance(args.get("covers"), dict) else {}
    said = ""
    if not ideas and isinstance(cov.get("have"), int) and isinstance(cov.get("of"), int) and 0 <= cov["have"] <= cov["of"] and cov["of"] > 0:
        said = f"Your deck already covered {cov['have']} of its {cov['of']} ideas"
    d = {"name": name, "day": day.isoformat(), "cids": cids, "deck": deck, "note_type": nt, "notes": notes, "first": first,
         "ideas": ideas, "covered": said}
    out = _propose("lecture", _lecture_title(d), args.get("why"), lines=_lecture_lines(d), **d)
    cov = coverage(d)
    if cov:
        bare = [x["idea"] for x in ideas if not x["cids"] and x["note"] is None]
        out["coverage"] = {"ideas": cov["of"], "their_deck_has": cov["have"], "gaps": cov["gaps"]}
        if bare:
            out["gaps_with_no_card"] = bare
    else:
        out["no_ideas"] = ("ideas was left out, so they can't see what their deck covers of this lecture. To add it: take_back this one, "
                           "then propose_lecture again with ideas.")
    return out


IDEAS_MAX = 60  # a lecture's ideas an app may list (3.11.8)
IDEA_MAX = 80


def _new_cards(notes):
    """How many cards these new notes make: a cloze note, one a number; any other, one."""
    return sum(max(1, len({n for v in (x.get("fields") or {}).values() for n in re.findall(r"\{\{c(\d+)::", str(v))})) for x in notes)


def _ideas_arg(raw, cids, n_notes):
    """3.11.8, lecture coverage: the lecture's ideas as its AI app read them, each a few words with the cards of the
    lecture that test it (cards the deck has) or the new note written for it (its place in notes). Kept with the
    change on this computer till it's answered; an app's words, escaped where drawn."""
    listed = [c for x in (raw if isinstance(raw, list) else [])[:IDEAS_MAX] if isinstance(x, dict) and x.get("cards") for c in _ids(x["cards"])]
    have = {int(c) for c in cids} | (set(_real(listed)) if listed else set())
    out = []
    for x in (raw if isinstance(raw, list) else [])[:IDEAS_MAX]:
        if not isinstance(x, dict):
            continue
        idea = " ".join(str(x.get("idea") or "").split())[:IDEA_MAX]
        if not idea:
            continue
        mine = [c for c in _ids(x.get("cards")) if c in have] if x.get("cards") else []
        note = x.get("note")
        note = int(note) if isinstance(note, int) and not isinstance(note, bool) and 0 <= note < n_notes else None
        out.append({"idea": idea, "cids": mine[:200], "note": note})
    return out


def coverage(d):
    """A waiting lecture's ideas, counted: {of, have, gaps} (have: an idea with cards of the deck's and no new note;
    a gap: one a new note was written for, or one with neither); None when its app listed none."""
    ideas = d.get("ideas") or []
    if not ideas:
        return None
    have = sum(1 for x in ideas if x.get("cids") and x.get("note") is None)
    return {"of": len(ideas), "have": have, "gaps": len(ideas) - have}


def _lecture_title(d):
    cids, notes = d.get("cids") or [], d.get("notes") or []
    said = " and ".join(x for x in (f"{_n(len(cids), 'card')} you have" if cids else "", f"{_new_cards(notes):,} new" if notes else "") if x)
    day = datetime.date.fromisoformat(str(d["day"]))
    when = "today" if day.isoformat() == _today() else _day_words(day)
    return f"{d['name']} · {when}: {said}"


def _lecture_lines(d):
    cov = coverage(d)
    first = [f"Your deck has {cov['have']} of this lecture's {cov['of']} ideas"] if cov else [d["covered"]] if d.get("covered") else []
    return first + [_note_line(n, str(d.get("first") or "")) for n in d.get("notes") or []]


def _t_scheduled(args):
    return {"lectures": [{"name": lec["name"], "day": lec["day"], "cards": len(lec.get("cids") or []), "new": int(lec.get("new") or 0),
                          "tag": lec.get("tag") or ""} for lec in lectures()],
            "changes_waiting_for_a_yes": [{"id": w["id"], "what": w["title"]} for w in waiting()],
            "answered": list(_data().get("answered") or [])}


def _date(v):
    try:
        d = datetime.date.fromisoformat(str(v or "").strip())
        today = datetime.date.fromisoformat(_today())
    except ValueError:
        raise mcp.ToolError("A date as YYYY-MM-DD.") from None
    if not today < d <= today + datetime.timedelta(days=730):
        raise mcp.ToolError("A date after today, within two years.")
    return d


def _day_words(d):
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b %Y')}"


def _t_propose_exam(args):
    d = _date(args.get("date"))
    return _propose("exam", f"Exam date: {_day_words(d)}", args.get("why"), day=d.isoformat())


PLAN_DOC_MAX = 400_000


def _t_plan_brief(args):
    """The plan's prompt (planner/prompts.py, the one Your plans copies for any AI chat) for a new plan on this deck."""
    from . import plans as P
    from .planner import build as B, edits as E, prompts as PR
    did, deck = _deck(args)
    name = " ".join(str(args.get("name") or "").split())[:60] or deck.split("::")[-1]
    exam, exam_day = _exam_arg(args)
    end = _date(args.get("finish_by")).isoformat() if args.get("finish_by") else None
    start = str(args.get("start") or "").strip()
    try:
        start = datetime.date.fromisoformat(start).isoformat()
    except ValueError:
        start = B.next_monday(_today())
    doc, _uids = E.new_plan_doc(deck, [], "", end)
    tree = B.Tree(*P.DeckIndex(_col(), did).tree())
    # a deck with few tags gives them all; a big one, its top levels, and here an app has a tool for the rest
    every = tree.kids("root:tag") + tree.kids("root:deck") if len(tree.order) <= BRIEF_TAGS else None
    brief = PR.for_plan(doc, tree, name, start, cover=every)
    brief = brief.replace("The deck's tags for what the plan covers", "The deck's tags").replace(
        "aren't listed, ask me for a branch", "aren't listed: find_topics with a tag's name or path lists the ones under it")
    then = "Write the lines the brief asks for, then propose_plan with name, deck and text. It waits in Anki for their yes."
    if exam or exam_day:
        then += f" Put the exam on its own line in text: {exam_day or end or 'YYYY-MM-DD'} | exam | {exam or 'Exam'}"
    return {"deck": deck, "brief": brief, "then": then}


BRIEF_TAGS = 300  # a deck with this many tags or fewer has them all in the brief


def _exam_arg(args):
    """(the exam's name, its day): exam is a name; an app that gives a date there means the day."""
    raw = " ".join(str(args.get("exam") or "").split())[:60]
    try:
        return "", datetime.date.fromisoformat(raw).isoformat()
    except ValueError:
        return raw, ""


def _t_propose_plan(args):
    exam, exam_day = _exam_arg(args)
    text = str(args.get("text") or "").strip()
    if not text:
        d = _date(args.get("finish_by"))
        return _propose("plan", f"New plan ending {_day_words(d)}", args.get("why"), day=d.isoformat(), exam=exam)
    import json
    from . import plans as P
    from .planner import build as B, edits as E, text as T
    name = " ".join(str(args.get("name") or "").split())[:60]
    if not name:
        raise mcp.ToolError("The plan's name, a few words.")
    did, deck = _deck(args)
    end = _date(args.get("finish_by")).isoformat() if args.get("finish_by") else None
    try:
        doc, _uids = E.new_plan_doc(deck, [], exam, end)
        tree = B.Tree(*P.DeckIndex(_col(), did).tree())
        r = T.from_text(doc, tree, text, whole=True, start=B.plan_start(doc, B.next_monday(_today())), plan_name=name)
        if r["errors"]:
            raise mcp.ToolError("The plan's text didn't read: " + " ".join(str(e) for e in r["errors"][:4]))
        doc = T.apply(doc, r, True, name)
        if exam_day and not any(x.get("kind") == "exam" for x in doc.get("events") or []):
            doc, _eid = E.add_event(doc, exam_day, "Exam", exam=True)
    except E.Refused as e:
        raise mcp.ToolError(str(e)) from None
    sets = sorted(P.units(doc), key=lambda u: str(u.get("opens") or ""))
    if not sets:
        raise mcp.ToolError("No set in that text. A line a set: 2026-10-05 | Heart failure | tag:Cardio::Heart_Failure")
    if len(json.dumps(doc)) > PLAN_DOC_MAX:
        raise mcp.ToolError("That plan is too big to keep waiting. Fewer sets, or tags in place of single cards.")
    days = [datetime.date.fromisoformat(str(u["opens"])) for u in sets]
    lines = [f"{_day_words(d)}: {str(u.get('name') or 'A set')}" for d, u in zip(days, sets)][:2]
    if len(sets) > 2:
        lines.append(f"and {_n(len(sets) - 2, 'more set')}, to {_day_words(days[-1])}")
    lines[-1] += ". Each opens on its morning."
    warn = [str(x) for x in (r.get("warns") or []) + (r.get("missing") or [])][:6]
    out = _propose("plan", f"New plan “{name}”: {_n(len(sets), 'set')} on {deck.split('::')[-1]}", args.get("why"), lines=lines,
                   name=name, did=did, doc=doc)
    if warn:
        out["check"] = warn
        out["check_means"] = ("These match no card in this deck, so their sets would open nothing for them. find_topics has the deck's own tags. "
                              "To fix it: take_back this one, then propose_plan again.")
    return out


def _t_take_back(args):
    """An app's own way back: one change still waiting, off the list before it's answered. Nothing was done, so
    nothing is undone; it isn't kept as an answer of theirs."""
    w = _find(str(args.get("id") or "").strip())
    if not w:
        raise mcp.ToolError("Nothing waiting has that id. scheduled lists what waits; one they said yes to is done, and they undo it in Anki.")
    if w["id"] in (_state.get("ai_making") or ()) or (w.get("data") or {}).get("pid"):  # being made, or made with its sets not saved yet
        raise mcp.ToolError("They said yes to that one already, and it's being made. If it still waits, their next yes finishes it.")
    _drop(w["id"])
    for k in ("ai_open", "ai_ideas"):
        if _state.get(k) == w["id"]:
            _state[k] = None
    _log("Taken back by your AI app: " + w["title"])
    app.swap(cfg())
    return {"taken_back": w["title"], "still_waiting": len(waiting())}


def _start_plan(raw, did, name):
    """A plan just made, started here as New plan's Start it does (followed, its sets opening on their mornings in the
    deck it was written for), then opened. Made and not started, a yes to dates opened nothing."""
    import types
    from .planner import flow
    pid = raw.get("id")

    def started(ok=None):
        if ok:
            _tip(f"{name} is started. Its sets open on their mornings.")
        flow.StartOps().open_plan(pid)
    if not did or not raw.get("code"):
        started()
        return
    flow.Ops().start_own(types.SimpleNamespace(_alive=True), raw, did, "", False, started)


def _make_plan(w):
    """Yes to a whole new plan: made on duecrew.com with its sets (one request on the click, then its save), then
    opened. It keeps waiting till it's made, so a dropped connection loses nothing; never a second plan for one yes."""
    import types
    from .planner import flow
    d = w.get("data") or {}
    if not _pf()._signed_in():
        _tip("Sign in to Due Crew to make a plan. It's still waiting.")
        return
    # in this session's mind, never on the change: kept in ai.json, an Anki closed meanwhile left it unanswerable
    making = _state.get("ai_making")
    if not isinstance(making, set):
        making = _state["ai_making"] = set()
    wid, name = w["id"], str(d.get("name") or "Plan")
    if wid in making:
        return
    making.add(wid)

    def done(got):
        making.discard(wid)
        if got and got[0] == "saved":
            _answered(w, "yes")
            _drop(wid)
            _log("Done: " + w["title"])
            app.swap(cfg())
            _start_plan(got[1], int(d.get("did") or 0), name)
            return
        if got and got[0] == "made":
            w.setdefault("data", {})["pid"] = got[1]  # made, its sets not saved: the next yes tries them on it
            _save()
        _tip("That didn't make it: " + (str(got[1]) if got and got[0] == "refused" else "check your connection") + ". It's still waiting.")
        app.swap(cfg())
    _tip(f"Making {name}…")
    flow.StartOps().make(types.SimpleNamespace(_alive=True), name, d["doc"], done, pid=d.get("pid"))


def in_all():
    """What Yes to all is: every change waiting, but one to a card I have, and whole plans when there are two or more
    (an app offers options that way: each takes its own yes)."""
    ws = [w for w in waiting() if w["kind"] not in OWN_YES]
    plans = [w["id"] for w in ws if w["kind"] == "plan"]
    return [w["id"] for w in ws if len(plans) < 2 or w["id"] not in plans]


def yes_all(ids):
    """These, said yes to, oldest first: the ones that waited when it was asked, never one that came since."""
    for wid in ids:
        yes(wid)


_TOOLS = {n: globals()["_t_" + n] for n in M.NAMES}


def tools():
    """The wider tools, [] off Labs (the server then offers plans alone, as before)."""
    return list(M.TOOLS) if labs() else []


def tool(name, args, who=""):
    """One tool, done in one go (steps)."""
    return _drain(steps(name, args, who))


# the tools that work in steps: mcp_host.Host.more gives Anki's loop a turn between them
_STEPS = {"on_track": _on_track_steps, "match_cards": _match_steps}


def steps(name, args, who=""):
    """One tool, a step at a time; what it returns is the answer. Its switch off: said, in words the app passes
    on (turned off halfway: it stops there). who: the app that asked, when its address says (mcp.asker)."""
    if not labs() or name not in _TOOLS:
        raise mcp.ToolError(f"There's no tool called {name}.")
    level = M.LEVEL[name]
    if level and not switches()[level]:
        raise mcp.ToolError(M.OFF[level])
    args = args if isinstance(args, dict) else {}
    if name in _STEPS:
        work = _STEPS[name](args)
        while True:
            try:
                next(work)
            except StopIteration as e:
                out = e.value
                break
            yield
            if level and not switches()[level]:
                raise mcp.ToolError(M.OFF[level])
    else:
        out = _TOOLS[name](args)
    d = _data()
    now = int(time.time())
    by = d.get("heard_by") if isinstance(d.get("heard_by"), dict) else {}
    last = int(by.get(who) or 0) if who else int(d.get("heard_plain") or 0)
    if now - int(d.get("heard") or 0) >= 60 or now - last >= 60:
        # when an app last asked, kept to the minute: You \u203a AI says if it's connected. 3.11.6: and which app,
        # by the address Due Crew gave it (one time for all of them said "last asked" on every app's row)
        d["heard"] = now
        if who:
            d["heard_by"] = dict(by, **{who: now})
        else:
            d["heard_plain"] = now
        _save()
    if not _state.get("ai_met"):  # the first answer an app got here: Pip's Antenna (once a session is enough to ask)
        _state["ai_met"] = True
        try:
            from . import closet_flow
            closet_flow.note_ai_app()
        except Exception:
            oops()
    if name in _SAID and name not in ("read_cards", "match_cards"):
        _log(_SAID[name])
    return out


# ---- my yes ----

def _undo(col, label):
    try:
        return col.add_custom_undo_entry(label)
    except Exception:
        return None


def _merge(col, pos):
    if pos is not None:
        try:
            col.merge_undo_entries(pos)
        except Exception:
            oops(quiet=True)


def _apply(w):
    """Do one waiting change; what to say after. Raises when it couldn't."""
    col, d, kind = _col(), w.get("data") or {}, w["kind"]
    if kind == "open":
        cids = _real([int(c) for c in d.get("cids") or []], "AND queue = -1")
        pos = _undo(col, "Due Crew: unsuspended from your AI app")
        col.sched.unsuspend_cards(cids)
        _merge(col, pos)
        _pf()._after_change()
        return f"{_n(len(cids), 'card')} unsuspended. Edit › Undo takes it back."
    if kind == "tags":
        cids = _real([int(c) for c in d.get("cids") or []])
        nids = [int(n) for n in col.db.list(f"SELECT DISTINCT nid FROM cards WHERE id IN ({','.join(map(str, cids)) or 0})")]
        pos = _undo(col, "Due Crew: tags from your AI app")
        if d.get("add"):
            col.tags.bulk_add(nids, " ".join(d["add"]))
        if d.get("remove"):
            col.tags.bulk_remove(nids, " ".join(d["remove"]))
        _merge(col, pos)
        return f"{_n(len(nids), 'note')} tagged. Edit › Undo takes it back."
    if kind == "study":
        from . import team_flow
        cids = _real([int(c) for c in d.get("cids") or []], "AND queue != -1")
        if not team_flow.study_deck(str(d.get("name") or "Cards"), cids):
            raise RuntimeError("no deck")
        return ""
    if kind == "tips":
        from . import hooks
        from .cards import log_today
        n = 0
        for t in d.get("tips") or []:
            guid = col.db.scalar("SELECT n.guid FROM cards c JOIN notes n ON n.id = c.nid WHERE c.id = ?", int(t["cid"]))
            if guid and hooks.put(str(guid), t["text"], log_today(col), share=False):
                n += 1
        return f"{_n(n, 'tip')} saved. Each shows on its card; Take it off is there."
    if kind == "cards":
        did = col.decks.id_for_name(str(d.get("deck") or ""))
        model = col.models.by_name(str(d.get("note_type") or ""))
        if not did or not model:
            raise RuntimeError("deck or note type gone")
        names = _put_all(col, [m for x in d.get("notes") or [] for m in x.get("media") or []])
        pos = _undo(col, "Due Crew: cards from your AI app")
        n = len(_new_notes(col, model, did, d.get("notes") or [], names))
        _merge(col, pos)
        _pf()._after_change()
        return f"{_n(n, 'card')} added, tagged {NEW_TAG}. Edit › Undo takes them back."
    if kind == "lecture":
        return _lecture_yes(col, d)
    if kind == "edit":
        return _edit_yes(col, d)
    if kind == "occlusion":
        return _occlusion_yes(col, d)
    if kind == "fdeck":
        return _fdeck_yes(col, d)
    if kind == "exam":
        from . import _apply_settings
        from .settings_model import change
        changed = change(["setexam", str(d.get("day"))], cfg(), today=datetime.date.fromisoformat(_today()))
        if changed:
            _apply_settings(changed)
        return "Exam date set. Insights has it, with × to take it off."
    if kind == "plan":
        from .planner import flow
        flow.open_new(finish_by=str(d.get("day")), exam=str(d.get("exam") or "") or None)
        return ""
    raise RuntimeError("unknown")


class Gone(Exception):
    """A change that can't be done any more (its file or its card changed since): said, and dropped."""


def _image(data):
    """A picture's bytes as Qt has it, the right way up: a phone's photo says how it's turned beside its pixels, and
    a copy made from the pixels alone lay on its side."""
    from aqt.qt import QBuffer, QByteArray, QImageReader, QIODevice
    arr = QByteArray(data)
    buf = QBuffer(arr)
    buf.open(QIODevice.OpenModeFlag.ReadOnly)
    r = QImageReader(buf)
    r.setAutoTransform(True)
    img = r.read()
    buf.close()
    return img


def _smaller(data, name):
    """A picture wider than ai_media.WIDE, made that wide (PNG and JPEG; any other, or without Qt, as it is)."""
    ext = name.rsplit(".", 1)[-1].lower()
    if ext not in ("png", "jpg"):
        return data
    try:
        from aqt.qt import QBuffer, QByteArray, QIODevice, Qt
        img = _image(data)
        if img.isNull() or img.width() <= AM.WIDE:
            return data
        img = img.scaledToWidth(AM.WIDE, Qt.TransformationMode.SmoothTransformation)
        arr = QByteArray()
        buf = QBuffer(arr)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        ok = img.save(buf, "PNG" if ext == "png" else "JPEG", -1 if ext == "png" else 88)
        buf.close()
        out = bytes(arr.data())
        return out if ok and out and len(out) < len(data) else data
    except Exception:
        oops(quiet=True)
        return data


def _put_all(col, files):
    """A change's files into Anki's media, each the one that was looked at or none of them: {sha: its name there}.
    One Anki has already is named as it is. Raises Gone before anything is copied."""
    ready = []
    for m in files:
        if m.get("have"):
            if not os.path.isfile(str(m.get("src") or "")):
                raise Gone(f"{m.get('name')} isn't in your Anki's media any more. Ask your AI app again.")
            continue
        data = AM.same(m)
        if data is None:
            raise Gone(f"{os.path.basename(str(m.get('src') or 'A file'))} changed or went since this was proposed. Ask your AI app again.")
        ready.append((m, data))
    names = {m["sha"]: m["name"] for m in files if m.get("have")}
    for m, data in ready:
        if m["sha"] not in names:
            names[m["sha"]] = str(col.media.write_data(m["name"], _smaller(data, m["name"])))
    return names


def _bits(media, names, field=None):
    return [AM.markup(names[m["sha"]], m["kind"]) for m in media or [] if field is None or m.get("field") == field]


def _new_notes(col, model, did, notes, names):
    """A change's new notes added (inside the caller's undo step), each field with its pictures and sound at its end."""
    made = []
    for x in notes:
        note = col.new_note(model)
        fields = dict(x.get("fields") or {})
        for m in x.get("media") or []:
            fields.setdefault(m["field"], "")
        for k, v in fields.items():
            if k in note:
                note[k] = AM.add_to(v, _bits(x.get("media"), names, k))
        note.tags = list(x.get("tags") or []) + [NEW_TAG]
        col.add_note(note, did)
        made.append(note)
    return made


def _edit_yes(col, d):
    """Yes to a change to a card I have: only if the field is still as it was when the change was shown."""
    try:
        note = col.get_note(int(d.get("nid") or 0))
        field = str(d.get("field") or "")
        cur = str(note[field])
    except Exception:
        raise Gone("That card isn't here any more.") from None
    if _sha(cur) != d.get("was"):
        raise Gone("That card changed since this was proposed, so it's left as it is. Ask your AI app again.")
    names = _put_all(col, d.get("media") or [])
    new = cur.replace(str(d["find"]), str(d.get("replace") or ""), 1) if d.get("find") else cur
    pos = _undo(col, "Due Crew: a card changed from your AI app")
    note[field] = AM.add_to(new, _bits(d.get("media"), names))
    col.update_note(note)
    _merge(col, pos)
    return "Card changed. Edit › Undo puts it back."


IO_KIND = 6  # Anki's own image occlusion note type (its stock kind)


def _io_model(col):
    def find():
        return next((m for m in col.models.all() if int(m.get("originalStockKind") or 0) == IO_KIND and len(m.get("flds") or []) >= 4), None)
    got = find()
    if not got:
        col.add_image_occlusion_notetype()
        got = find()
    return got


def _occlusion_yes(col, d):
    did = col.decks.id_for_name(str(d.get("deck") or ""))
    boxes = [b for b in d.get("boxes") or [] if isinstance(b, dict)]
    model = _io_model(col) if did and boxes else None
    if not model:
        raise RuntimeError("deck, boxes or note type gone")
    names = _put_all(col, d.get("media") or [])
    f = [str(x["name"]) for x in model["flds"]]  # Occlusion, Image, Header, Back Extra (by place: their names follow Anki's language)
    labels = [f"{i}. {html.escape(b['label'], quote=False)}" for i, b in enumerate(boxes, 1) if b.get("label")]
    pos = _undo(col, "Due Crew: image occlusion from your AI app")
    note = col.new_note(model)
    note[f[0]] = AM.occlusion(boxes)
    note[f[1]] = "".join(_bits(d.get("media"), names))
    note[f[2]] = html.escape(str(d.get("header") or ""), quote=False)
    note[f[3]] = "<br>".join(x for x in (str(d.get("extra") or ""), "<br>".join(labels)) if x)
    note.tags = list(d.get("tags") or []) + [NEW_TAG]
    col.add_note(note, did)
    _merge(col, pos)
    _pf()._after_change()
    return f"{_n(len(boxes), 'card')} added, tagged {NEW_TAG}. A box in the wrong place: Browse, then the note's own editor. Edit › Undo takes them back."


# ---- a change's pictures and sound, before the yes ----

OWN_YES = ("edit",)                              # a change to a card I have: its own yes, never Yes to all's
OPENS = ("cards", "lecture", "occlusion")        # Look opens these in place: every card as it will be


def _files(w):
    d = w.get("data") or {}
    return [m for n in d.get("notes") or [] for m in n.get("media") or []] + list(d.get("media") or [])


def _thumb(m, px):
    """A picture as a small data: address for the board (kept a session; '' without Qt or when it can't be read)."""
    keep = _state.get("ai_thumbs")
    if not isinstance(keep, dict):
        keep = _state["ai_thumbs"] = {}
    key = (m.get("sha"), px)
    if key in keep:
        return keep[key]
    out = ""
    try:
        import base64
        from aqt.qt import QBuffer, QByteArray, QImage, QIODevice, Qt
        data = AM.same(m)
        img = _image(data) if data else QImage()
        if not img.isNull():
            if img.width() > px:
                img = img.scaledToWidth(px, Qt.TransformationMode.SmoothTransformation)
            alpha = img.hasAlphaChannel()
            arr = QByteArray()
            buf = QBuffer(arr)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            if img.save(buf, "PNG" if alpha else "JPEG", -1 if alpha else 80):
                out = f"data:image/{'png' if alpha else 'jpeg'};base64," + base64.b64encode(bytes(arr.data())).decode("ascii")
            buf.close()
    except Exception:
        oops(quiet=True)
    if len(keep) > 200:
        keep.clear()
    keep[key] = out
    return out


def _file_rows(w, media, px):
    """A change's files as the board draws them: [{k (its place among the change's files, what Play names), kind,
    name, size, pic}]."""
    every = _files(w)
    out = []
    for m in media or []:
        k = next((i for i, x in enumerate(every) if x is m), -1)
        out.append({"k": k, "kind": m["kind"], "name": str(m["name"]), "size": AM.size_said(m.get("bytes")),
                    "pic": _thumb(m, px) if m["kind"] == "image" else ""})
    return out


def _detail(w):
    """What an opened change shows: every new card with its files, a card's before and after, or a picture's boxes."""
    d, kind = w.get("data") or {}, w["kind"]
    if kind == "edit":
        return {"kind": "edit", "field": str(d.get("field") or ""), "before": str(d.get("before") or ""), "after": str(d.get("after") or ""),
                "files": _file_rows(w, d.get("media"), 240), "asked": str(d.get("asked") or ""), "shared": bool(d.get("shared"))}
    if kind == "occlusion":
        return {"kind": "occlusion", "files": _file_rows(w, d.get("media"), 720),
                "boxes": [dict(b, i=i) for i, b in enumerate(d.get("boxes") or [])]}
    first = str(d.get("first") or "")
    out = {"kind": "cards", "note_type": str(d.get("note_type") or ""), "x": kind in ("cards", "lecture"),
           "items": [{"i": i, "text": _note_line(n, first, 600), "rest": _note_rest(n, first), "files": _file_rows(w, n.get("media"), 264)} for i, n in enumerate(d.get("notes") or [])]}
    cov = coverage(d) if kind == "lecture" else None
    if cov:
        # 3.11.8, lecture coverage: the gaps first, each with the new card written for it; what the deck has, folded
        ideas = d.get("ideas") or []
        for x in ideas:
            if x.get("note") is not None and 0 <= int(x["note"]) < len(out["items"]):
                it = out["items"][int(x["note"])]
                it["idea"] = (it["idea"] + " · " if it.get("idea") else "") + x["idea"]  # one card may be written for two
        seen = _state.get("ai_ideas") == w["id"]
        out["cover"] = dict(cov, cards=len(d.get("cids") or []), new=len(out["items"]), made=_new_cards(d.get("notes") or []), when=_when(d.get("day")) if str(d.get("day")) > _today() else "",
                            open=[x["idea"] for x in ideas if x.get("note") is None and not x.get("cids")], seen=seen,
                            ideas=[{"k": k, "idea": x["idea"], "n": len(x["cids"])} for k, x in enumerate(ideas)
                                   if x.get("cids") and x.get("note") is None] if seen else [])
    return out


def drop(wid, i, what="note"):
    """× on one new card (or one box) of a change that's waiting: it goes, the rest stays. The last one is a No."""
    w = _find(wid)
    d = (w or {}).get("data") or {}
    if w and w["kind"] == "lecture" and what == "note":
        _lecture_less(w, [i])  # 3.11.8: a lecture's new card, left out: the lecture stays
        return
    key = {"note": ("cards", "notes"), "box": ("occlusion", "boxes")}.get(what)
    if not w or not key or w["kind"] != key[0] or not 0 <= i < len(d.get(key[1]) or []):
        return
    if len(d[key[1]]) == 1:
        no(wid)
        return
    del d[key[1]][i]
    if what == "note":
        w["title"] = _cards_title(str(d.get("deck") or ""), d["notes"])[:160]
        w["lines"] = [_note_line(n, str(d.get("first") or "")) for n in d["notes"]][:3]
    else:
        w["title"] = _io_title(str(d.get("name") or "Picture"), d["boxes"])[:160]
        w["lines"] = [b["label"] for b in d["boxes"] if b.get("label")][:3]
    _save()
    app.swap(cfg())


def _lecture_less(w, gone):
    """A waiting lecture without these new cards (their places in its notes): its ideas keep pointing at the right
    ones, an idea whose card went is a gap with no card. With no card left at all, it's a No."""
    d = w.get("data") or {}
    notes = d.get("notes") or []
    gone = {int(i) for i in gone if 0 <= int(i) < len(notes)}
    if not gone:
        return
    keep = [i for i in range(len(notes)) if i not in gone]
    if not keep and not d.get("cids"):
        no(w["id"])
        return
    at = {old: new for new, old in enumerate(keep)}
    d["notes"] = [notes[i] for i in keep]
    for x in d.get("ideas") or []:
        if x.get("note") is not None:
            x["note"] = at.get(int(x["note"]))
    w["title"] = _lecture_title(d)[:160]
    w["lines"] = _lecture_lines(d)[:3]
    if not d["notes"] and not coverage(d) and _state.get("ai_open") == w["id"]:
        _state["ai_open"] = None
    _save()
    app.swap(cfg())


def no_new(wid):
    """3.11.8, Leave out new cards: a waiting lecture with only the cards the deck has."""
    w = _find(wid)
    if w and w["kind"] == "lecture":
        _lecture_less(w, range(len((w.get("data") or {}).get("notes") or [])))


def see_ideas(wid):
    """The ideas the deck has, listed under an open lecture, or folded again."""
    w = _find(wid)
    if w and w["kind"] == "lecture":
        _state["ai_ideas"] = None if _state.get("ai_ideas") == w["id"] else w["id"]
        app.swap(cfg())


def browse_idea(wid, k):
    """One idea's cards, in Browse."""
    w = _find(wid)
    ideas = ((w or {}).get("data") or {}).get("ideas") or []
    if w and w["kind"] == "lecture" and 0 <= k < len(ideas) and ideas[k].get("cids"):
        _pf()._browse(_real([int(c) for c in ideas[k]["cids"]]), empty="Those cards aren't here any more.")


def play(wid, k):
    """A waiting change's sound, played: the file that was looked at, or nothing."""
    w = _find(wid)
    files = _files(w) if w else []
    if not 0 <= k < len(files) or files[k]["kind"] != "audio":
        return
    if AM.same(files[k]) is None:
        _tip("That file changed or went since this was proposed.")
        return
    try:
        from aqt.sound import av_player
        av_player.play_file(files[k]["src"])
    except Exception:
        oops()


# ---- a lecture, scheduled ahead ----

LECTURES_MAX = 300  # scheduled at once: a year of them. One more is refused, never one dropped (its cards would stay shut)


def lectures():
    """The lectures scheduled and not opened yet, soonest first: [{id, name, day, tag, cids, new}]."""
    got = [x for x in _data().get("lectures") or [] if isinstance(x, dict) and x.get("id") and x.get("day")]
    return sorted(got, key=lambda x: (str(x["day"]), str(x["id"])))


def _lecture_yes(col, d):
    """Yes to a lecture: its new notes added, every note tagged Lecture::<name>; today's opens now, a later one's
    cards that aren't in my reviews stay out till its morning (the new ones suspended meanwhile). One undo step."""
    name, day = str(d.get("name") or "Lecture"), str(d.get("day") or "")
    tag = lecture_tag(name)
    cids = _real([int(c) for c in d.get("cids") or []])
    did = model = None
    if d.get("notes"):
        did = col.decks.id_for_name(str(d.get("deck") or ""))
        model = col.models.by_name(str(d.get("note_type") or ""))
        if not did or not model:
            raise RuntimeError("deck or note type gone")
    names = _put_all(col, [m for x in d.get("notes") or [] for m in x.get("media") or []])
    pos = _undo(col, "Due Crew: a lecture from your AI app")
    made = []
    if d.get("notes"):
        for note in _new_notes(col, model, did, d["notes"], names):
            made += [int(c) for c in col.db.list("SELECT id FROM cards WHERE nid = ?", int(getattr(note, "id", 0) or 0))]
    every = cids + made
    if every:
        nids = [int(n) for n in col.db.list(f"SELECT DISTINCT nid FROM cards WHERE id IN ({','.join(map(str, every))})")]
        col.tags.bulk_add(nids, tag)
    now = day <= _today()
    if now:
        held = _real(every, "AND queue = -1")
        if held:
            col.sched.unsuspend_cards(held)
    elif made:
        col.sched.suspend_cards(made)
    _merge(col, pos)
    _pf()._after_change()
    if now:
        return f"{name}: {_n(len(every), 'card')} ready, tagged {tag}. Edit › Undo takes it back."
    data = _data()
    data["n"] = int(data.get("n") or 0) + 1
    data["lectures"] = (lectures() + [{"id": str(data["n"]), "name": name, "day": day, "tag": tag, "cids": every, "new": len(made)}])
    return f"{name} is set for {_day_words(datetime.date.fromisoformat(day))}. Its cards open that morning."


def _when(day):
    try:
        return _day_words(datetime.date.fromisoformat(str(day)))
    except ValueError:
        return str(day)


def _lecture(lid):
    return next((x for x in lectures() if x["id"] == str(lid)), None)


def _lecture_drop(lid):
    d = _data()
    d["lectures"] = [x for x in lectures() if x["id"] != str(lid)]
    _save()


def open_lecture(lid, quiet=False):
    """Its day (or Open now): the cards of it still suspended go into my reviews, in one undo step."""
    lec = _lecture(lid)
    col = mw.col
    if not lec or not col:
        return 0
    held = _real([int(c) for c in lec.get("cids") or []], "AND queue = -1")
    if held:
        pos = _undo(col, f"Due Crew: {lec['name']} opened")
        col.sched.unsuspend_cards(held)
        _merge(col, pos)
        _pf()._after_change()
    _lecture_drop(lid)
    _log(f"Opened {lec['name']}: {_n(len(held), 'card')}")
    if not quiet:
        _tip(f"{lec['name']}: {_n(len(held), 'card')} opened. Edit › Undo takes it back.")
    return len(held)


SYNC_WAIT = 180  # seconds from a profile's open that a lecture waits for AnkiWeb's sync (the plans' morning waits as long)


def _sync_first():
    """AnkiWeb's sync is still to come: what opens before it is lost if the sync brings the whole collection down,
    and the lecture is off the list by then. Asked again when it ends (joined), or after SYNC_WAIT without one."""
    from .glue.profile import _awaiting_phone
    if not _awaiting_phone():
        return False
    w = _state.get("ai_sync")
    if not isinstance(w, dict) or w.get("gen") != app.generation:
        from .team_flow import _later
        gen = app.generation
        w = _state["ai_sync"] = {"gen": gen, "till": time.time() + SYNC_WAIT}
        _later(lambda: gen == app.generation and open_due(), SYNC_WAIT * 1000 + 500)
    return time.time() < w["till"]


def on_sync(*_args):
    """AnkiWeb's sync ended (not the one Anki closes on: the day's lectures opened long before)."""
    from .glue.refresh import _run
    if not _run.closing:
        open_due()


def open_due():
    """The lectures whose day has come, opened (each morning's first look at Anki). What it opened, in words."""
    if not labs() or not mw.col:
        return ""
    try:
        if not any(str(x["day"]) <= _today() for x in lectures()) or _sync_first():
            return ""
        today = _today()
        due = [x for x in lectures() if str(x["day"]) <= today]
        said = [f"{x['name']}: {_n(open_lecture(x['id'], quiet=True), 'card')} opened" for x in due]
    except Exception:
        oops()
        return ""
    if said:
        _tip(" · ".join(said) + ". Edit › Undo takes it back.")
        app.swap(cfg())
    return " · ".join(said)


def on_state(new_state, *_args):
    if new_state in ("deckBrowser", "overview", "review"):
        open_due()


def _find(wid):
    return next((w for w in _data()["waiting"] if w["id"] == str(wid)), None)


def _drop(wid):
    d = _data()
    d["waiting"] = [w for w in d["waiting"] if w["id"] != str(wid)]
    _save()


def _answered(w, said):
    """What I said to a change, kept for the app that proposed it (the last 20: its title, yes or no, the day)."""
    d = _data()
    d["answered"] = ([{"id": w["id"], "what": w["title"], "answer": said, "day": _today()}] + list(d.get("answered") or []))[:20]


def yes(wid):
    w = _find(wid)
    if not w:
        return
    if w["kind"] == "plan" and isinstance((w.get("data") or {}).get("doc"), dict):
        _make_plan(w)
        return
    try:
        said = _apply(w)
    except Gone as e:
        _answered(w, "couldn't be done: it changed since")
        _drop(wid)
        _log("Couldn't do: " + w["title"])
        _tip(str(e))
        app.swap(cfg())
        return
    except Exception:
        oops()
        _tip("That didn't work. It's still waiting.")
        return
    _answered(w, "yes")
    _drop(wid)
    _log("Done: " + w["title"])
    if said:
        _tip(said)
    app.swap(cfg())


def no(wid):
    w = _find(wid)
    if w:
        _answered(w, "no")
        _drop(wid)
        _log("Not done: " + w["title"])
        app.swap(cfg())


def look(wid):
    w = _find(wid)
    d = (w or {}).get("data") or {}
    if w and w["kind"] in OPENS and (d.get("notes") or d.get("boxes") or d.get("ideas")):  # new cards (3.11.8: or a lecture's ideas): opened in place
        _state["ai_open"] = None if _state.get("ai_open") == w["id"] else w["id"]
        app.swap(cfg())
        return
    cids = [int(c) for c in d.get("cids") or []] or [int(t["cid"]) for t in d.get("tips") or []]
    if d.get("fdid"):  # a filtered deck's change: what's in it now (and in the one merging in)
        cids = [int(c) for c in _col().db.list("SELECT id FROM cards WHERE did IN (?, ?)", int(d["fdid"]), int(d.get("other") or 0))]
    if cids or d.get("fdid"):
        _pf()._browse(_real(cids), empty="That deck is empty now." if d.get("fdid") else "Those cards aren't here any more.")


# ---- You › AI ----

def shown():
    return labs()


def open_tab():
    """3.11.8, Tools › Due Crew › Your AI app…: the You bubble open on AI, on the Decks screen, Anki in front
    (as Pip Party's item does: gamenight_flow.open_tab)."""
    if not mw.col or not shown():
        return
    from . import team_flow
    from .app import save_cfg
    c = cfg()
    c["due_tab"] = "ai"
    c["due_fold"] = {"day": team_flow._today(), "folded": False}
    save_cfg(c)
    try:
        if mw.state != "deckBrowser":
            mw.moveToState("deckBrowser")
        mw.activateWindow()
        mw.raise_()
    except Exception:
        oops()
    app.swap(c)


def _ago(t):
    """How long ago, for "last asked": just now, 5 min ago, 3 h ago, 2 days ago."""
    m = int((time.time() - t) // 60)
    return "just now" if m < 1 else f"{m} min ago" if m < 60 else f"{m // 60} h ago" if m < 2880 else f"{m // 1440} days ago"


def tab_view():
    """What You › AI draws (board.ai_html)."""
    from .planner import mcp_host
    s = mcp_host.state()
    return {"on": bool(s["on"]), "running": bool(s["running"]), "said": str(s.get("said") or ""), "switches": switches(),
            "waiting": [_wait_row(w) for w in waiting()],
            "apps": apps_view(), "guide": guide(), "heard": (_ago(_data()["heard"]) if _data().get("heard") else ""),
            "lectures": [{"id": x["id"], "name": x["name"], "day": x["day"], "when": _when(x["day"]), "n": len(x.get("cids") or []), "new": int(x.get("new") or 0)}
                         for x in lectures()],
            "log": [{"when": _ago(x["at"]).replace("just now", "now"), "what": x["what"]} for x in (_state.get("ai_log") or [])[:6]]}


def _wait_row(w):
    d = w.get("data") or {}
    opens = w["kind"] in OPENS and bool(d.get("notes") or d.get("boxes") or d.get("ideas"))
    row = {"id": w["id"], "kind": w["kind"], "title": w["title"], "why": w.get("why") or "", "lines": list(w.get("lines") or []),
           "look": bool(d.get("cids") or d.get("tips") or d.get("fdid") or opens), "own": w["kind"] in OWN_YES,
           "all": w["id"] in in_all()}
    files = _files(w)
    if w["kind"] in OWN_YES or (opens and _state.get("ai_open") == w["id"]):
        row["open"] = _detail(w)
    elif files:
        pics = [m for m in files if m["kind"] == "image"]
        row["strip"] = _file_rows(w, pics[:4] + [m for m in files if m["kind"] == "audio"][:3], 96)
        row["more"] = max(0, len(pics) - 4)
    return row


def n_waiting():
    try:
        return len(waiting()) if labs() else 0
    except Exception:
        return 0


def _copy(text):
    try:
        mw.app.clipboard().setText(text)
        return True
    except Exception:
        oops()
        return False


def copy_setup():
    from .planner import mcp_host
    if _copy(mcp_host.DialogOps().setup()):
        _tip("Copied. Paste it into your AI app's MCP settings.")


APPS = ("claude", "gemini", "codex", "chatgpt", "other")
APP_NAMES = {"claude": "Claude", "gemini": "Gemini", "codex": "Codex", "chatgpt": "ChatGPT"}
FILE_APPS = ("gemini", "codex")  # the ones that read a settings file Due Crew can write (ai_connect.py)


def _url_auth(kind=""):
    """The server's address and its key's header. kind: the app it's handed to, named in the address so its
    questions say whose they are (mcp.app_of)."""
    from .planner import mcp_host
    s = mcp_host.state()
    return (f"http://127.0.0.1:{int(s['port'] or 0)}/mcp" + (f"?app={kind}" if kind in mcp.ASK_APPS else ""),
            f"Bearer {s['token']}")


def apps_view():
    """You › AI's Connect rows: the AI apps this computer has first (the rest behind More apps), each with where
    it stands: none, added (our entry is in its settings, or its file went to Claude) or on (it has asked). 3.11.6:
    the address Due Crew gives an app names it, so a row says when that app last asked; an ask from an address
    that doesn't (one set up by hand, or before this) counts for the rows added before it, with no time said."""
    from . import ai_connect
    try:
        found = ai_connect.found()
    except Exception:
        oops()
        found = {}
    d = _data()
    added = d.get("added") if isinstance(d.get("added"), dict) else {}
    by = d.get("heard_by") if isinstance(d.get("heard_by"), dict) else {}
    old = "heard_plain" not in d and not by  # nothing asked since addresses named their app: the one time kept before
    heard = int((d.get("heard") if old else d.get("heard_plain")) or 0)  # asks that didn't say whose
    rows, hidden = [], 0
    for kind in ("claude", "gemini", "codex", "chatgpt"):
        inn = ai_connect.connected(kind, mcp.NAME) if kind in FILE_APPS else kind in added
        # Codex is the same maker's coding app: to most people ChatGPT is the one row, so Codex shows once it's
        # connected or under More apps, never just for being found
        if not ((found.get(kind) and kind != "codex") or inn or _state.get("ai_more")):
            hidden += 1
            continue
        asked = int(by.get(kind) or 0)  # 3.11.6: this app's own asks, by the address it was given
        # an ask that didn't say whose can't be from an app whose settings Due Crew wrote (name_files): Claude's, or one by hand
        plain = heard and heard >= int(added.get(kind) or 0) and (old or kind not in FILE_APPS)
        state = "none" if not inn else "on" if asked or plain else "added"
        rows.append({"key": kind, "name": APP_NAMES[kind], "state": state, "file": kind in FILE_APPS, "found": bool(found.get(kind)),
                     "asked": _ago(asked) if asked else ""})
    one = [k for k in ("claude", "gemini") if found.get(k)]
    return {"rows": rows, "more": hidden, "first": one[0] if len(one) == 1 else ""}


def _added(kind, on=True):
    d = _data()
    added = d.get("added") if isinstance(d.get("added"), dict) else {}
    if on:
        added[kind] = int(time.time())
    else:
        added.pop(kind, None)
    d["added"] = added
    _save()


def file_connect(kind):
    """Our entry into that app's settings file (my yes was the sheet's). The server on first: the entry is its address."""
    from . import ai_connect
    from .planner import mcp_host
    if not mcp_host.state()["on"]:
        mcp_host.set_on(True)
    url, auth = _url_auth(kind)
    try:
        ai_connect.connect(kind, mcp.NAME, url, auth)
    except ai_connect.Refused as e:
        _tip(str(e), period=7000)
        app.swap(cfg())
        return False
    except Exception:
        oops()
        _tip("That didn't work. Another app lists what to copy instead.", period=7000)
        return False
    _added(kind)
    _tip(f"Added. Open {APP_NAMES[kind]} and ask it about your Anki.", period=7000)
    app.swap(cfg())
    return True


def file_disconnect(kind):
    from . import ai_connect
    try:
        gone = ai_connect.disconnect(kind, mcp.NAME)
    except ai_connect.Refused as e:
        _tip(str(e), period=7000)
        return
    _added(kind, False)
    _tip(f"Taken out of {APP_NAMES[kind]}'s settings." if gone else f"It wasn't in {APP_NAMES[kind]}'s settings.")
    app.swap(cfg())


def resync_files():
    """A new key or a new port: the settings files Due Crew wrote get it, so those apps go on working. Names of the
    apps it reached."""
    from . import ai_connect
    done = []
    for kind in FILE_APPS:
        try:
            if ai_connect.connected(kind, mcp.NAME):
                ai_connect.connect(kind, mcp.NAME, *_url_auth(kind))
                done.append(APP_NAMES[kind])
        except ai_connect.Refused:
            pass
        except Exception:
            oops()
    return done


def name_files():
    """As the server starts: an entry Due Crew wrote in an app's settings before its address named the app
    (3.11.6's first builds) is written again with one that does, so that app's row says when it last asked."""
    from . import ai_connect
    for kind in FILE_APPS:
        try:
            text = ai_connect._read(ai_connect.path_of(kind))
            if text and ai_connect._HAS[kind](text, mcp.NAME) and f"/mcp?app={kind}" not in text:
                ai_connect.connect(kind, mcp.NAME, *_url_auth(kind))
        except ai_connect.Refused:
            pass
        except Exception:
            oops()


def _new_key():
    from .planner import mcp_host
    mcp_host.new_token()
    done = resync_files()
    _tip(("New key. " + " and ".join(done) + (" has it" if len(done) == 1 else " have it") + "; add any other app again.") if done
         else "New key. Add your apps again.", period=7000)
    app.swap(cfg())



def setup_for(kind):
    """The setup in that app's own form, as text: ChatGPT's desktop app reads Codex's config.toml, Gemini's CLI its
    settings.json; anything else takes mcpServers. The address is this computer's, the key in its header."""
    import json
    from .planner import mcp_host
    s = mcp_host.state()
    url, auth = f"http://127.0.0.1:{int(s['port'] or 0)}/mcp", f"Bearer {s['token']}"
    if kind in ("chatgpt", "gemini"):
        url += f"?app={kind}"
    if kind == "chatgpt":
        return f'[mcp_servers.{mcp.NAME}]\nurl = "{url}"\nhttp_headers = {{ Authorization = "{auth}" }}\n'
    if kind == "gemini":
        return json.dumps({"mcpServers": {mcp.NAME: {"httpUrl": url, "headers": {"Authorization": auth}}}}, indent=2)
    return mcp_host.DialogOps().setup()


_PASTE = {"chatgpt": "Copied. Paste it at the end of ~/.codex/config.toml, then reopen ChatGPT.",
          "gemini": "Copied. Paste it into ~/.gemini/settings.json (Gemini's command line app).",
          "other": "Copied. Paste it into your AI app's MCP settings."}


def _fields():
    """What an app's Add-a-server form asks for, by name: {url, name, value, key}."""
    from .planner import mcp_host
    s = mcp_host.state()
    return {"url": f"http://127.0.0.1:{int(s['port'] or 0)}/mcp?app=chatgpt", "name": "Authorization", "value": f"Bearer {s['token']}", "key": str(s["token"])}


def guide():
    """The form's fields for the app whose pill is open (ChatGPT's is a form, not a file): what to pick and each
    value with its own Copy. The key is never drawn, only copied."""
    if _state.get("ai_guide") != "chatgpt":
        return None
    f = _fields()
    return {"app": "chatgpt", "says": "In ChatGPT: Settings, MCP servers, Add",
            "rows": [{"label": "Type", "shows": "Streamable HTTP"}, {"label": "URL", "shows": f["url"], "copy": "url"},
                     {"label": "Header name", "shows": f["name"], "copy": "name"},
                     {"label": "Header value", "shows": "Bearer and your key", "copy": "value"}]}


def connect(kind):
    from . import sheets
    if kind == "claude":
        add_to_claude()
        _added("claude")
        app.swap(cfg())
    elif kind in FILE_APPS:
        name = APP_NAMES[kind]
        sheets.confirm(f"Add Due Crew to {name}?", f"Due Crew adds itself to {name}'s settings file and keeps a copy of the file as it was. "
                       "Disconnect takes it out again.", "Add", lambda: file_connect(kind), no_label="Not now")
    elif kind == "chatgpt":
        _state["ai_guide"] = "" if _state.get("ai_guide") == "chatgpt" else "chatgpt"
        app.swap(cfg())
    elif kind in _PASTE and _copy(setup_for(kind)):
        _tip(_PASTE[kind], period=7000)


def bundle(folder=None):
    """A one-click file for Claude's desktop app (.mcpb: a manifest and a small stdio bridge to this
    computer's server). Its key is inside it: it stays on this computer."""
    import json
    import tempfile
    import zipfile
    from .planner import mcp_host
    s = mcp_host.state()
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "planner", "mcp_bridge.js"), encoding="utf-8") as f:
        bridge = f.read()
    manifest = {"manifest_version": "0.3", "name": "due-crew", "display_name": "Due Crew", "version": mcp.version() or "0.0.0",
                "description": "Your Anki, through Due Crew: your numbers, your cards if you allow it, and changes that wait for your yes.",
                "author": {"name": "Due Crew"},
                "server": {"type": "node", "entry_point": "server/index.js",
                           "mcp_config": {"command": "node", "args": ["${__dirname}/server/index.js", str(int(s["port"] or 0))],
                                          "env": {"DUE_CREW_MCP_TOKEN": str(s["token"])}}},
                "tools_generated": True, "prompts_generated": True, "license": "MIT",
                "compatibility": {"platforms": ["darwin", "win32", "linux"]}}
    path = os.path.join(folder or tempfile.mkdtemp(prefix="due-crew-"), "due-crew.mcpb")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
        z.writestr("server/index.js", bridge)
    return path


def add_to_claude():
    try:
        path = bundle()
        from aqt.qt import QDesktopServices, QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        _tip("Opening it in Claude. No Claude app here? Use Copy setup.")
    except Exception:
        oops()
        _tip("Couldn't make the file. Use Copy setup.")


def on_message(parts):
    """You › AI's clicks (aiapp:<act>:<arg>). Main thread. Off Labs, nothing."""
    if not labs():
        return
    from . import sheets
    from .planner import mcp_host
    act = parts[2] if len(parts) > 2 else ""
    arg = parts[3] if len(parts) > 3 else ""
    x = parts[4] if len(parts) > 4 else ""
    if act == "on":
        mcp_host.set_on(True)
        app.swap(cfg())
    elif act == "off":
        mcp_host.set_on(False)
        app.swap(cfg())
    elif act == "sw" and arg in ("numbers", "cards", "changes") and x in ("0", "1"):
        if arg == "cards" and x == "1":
            sheets.confirm("Let your AI app read your cards?",
                           "It reads cards from this Anki when you ask it to, their pictures and sound too. Due Crew sends them nowhere; what your AI "
                           "app does with them is up to its maker.", "Turn on", lambda: set_switch("cards", True))
        else:
            set_switch(arg, x == "1")
    elif act == "yes" and arg.isdigit():
        yes(arg)
    elif act == "no" and arg.isdigit():
        no(arg)
    elif act == "look" and arg.isdigit():
        look(arg)
    elif act in ("nonew", "ideas") and arg.isdigit():  # 3.11.8, an open lecture: leave out its new cards; the ideas the deck has
        (no_new if act == "nonew" else see_ideas)(arg)
    elif act == "idea" and arg.isdigit() and x.isdigit():
        browse_idea(arg, int(x))
    elif act in ("drop", "dropbox", "play") and arg.isdigit() and x.isdigit():
        if act == "play":
            play(arg, int(x))
        else:
            drop(arg, int(x), "note" if act == "drop" else "box")
    elif act == "lec" and arg in ("open", "look", "x") and x.isdigit() and _lecture(x):
        lec = _lecture(x)
        if arg == "open":
            open_lecture(x)
            app.swap(cfg())
        elif arg == "look":
            _pf()._browse(_real([int(c) for c in lec.get("cids") or []]), empty="Those cards aren't here any more.")
        else:
            sheets.confirm(f"Cancel {lec['name']}?", f"Its cards stay in your deck as they are, tagged {lec.get('tag') or ''}. "
                           "They won't open by themselves.", "Cancel it", lambda: (_lecture_drop(x), app.swap(cfg())),
                           no_label="Keep it")
    elif act == "copy":
        copy_setup()
    elif act == "claude":
        add_to_claude()
    elif act == "app" and arg in APPS:
        connect(arg)
    elif act == "go" and arg in ("claude",) + FILE_APPS:  # off: turn on and connect the one app found, one press
        mcp_host.set_on(True)
        app.swap(cfg())
        connect(arg)
    elif act == "dis" and arg in FILE_APPS:
        file_disconnect(arg)
    elif act == "more":
        _state["ai_more"] = not _state.get("ai_more")
        app.swap(cfg())
    elif act == "yesall":
        ids = in_all()
        n = len(ids)
        own = any(w["kind"] in OWN_YES for w in waiting())
        plans = any(w["kind"] == "plan" and w["id"] not in ids for w in waiting())
        if n > 1:
            sheets.confirm(f"Yes to all {n}?", "Each is done as if you'd said yes to it. Edit \u203a Undo takes back the last."
                           + (" A change to a card you have waits for its own yes." if own else "")
                           + (" Each plan waits for its own yes." if plans else ""),
                           "Yes to all", lambda: yes_all(ids))
    elif act == "first":
        if _copy(M.FIRST_MESSAGE):
            _tip("Copied. Paste it as your first message to your AI app.")
    elif act == "cp" and arg in ("url", "name", "value", "key"):
        if _copy(_fields()[arg]):
            _tip("Copied.")
    elif act == "key":
        sheets.confirm("Make a new key?", "The old one stops working at once. Due Crew puts the new one into the settings files it wrote; "
                       "an app added another way (Claude, ChatGPT) needs adding again.", "New key", _new_key)
