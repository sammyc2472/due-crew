"""3.11.5: the heat map's glue (heat.py its view, board/heatmap.py its panel). My counts are
read from my own review log on the main thread, a year's kept in memory for the day and only
today's and yesterday's counted again at a draw; the cards due ahead from my collection, never
sent. The crew's days ride the day's first refresh (`/board?decks=1&heat=1`, only while the
panel is on) and stay with the session. A day's click opens its cards in Browse."""
import os

from aqt import mw

from . import app
from . import heat as H
from . import store
from .app import _state, cfg, client
from .errs import oops

FILE = "heat_days.json"  # user_files/<profile>/: the settled days, so the log isn't read whole at every launch; never sent
_kept = {}  # the settled days as last read ({"path", "day", "n", "counts"}), the days ahead ({"due_key", "due"})
_at = {"back": 0}  # how many years back the panel is looking, till Anki closes


def on(c=None):
    return bool((c if c is not None else cfg()).get("heat_map"))


def _read(col, q, start_ms, end_ms, dids=None):
    """({iso day: answers}, {iso day: seconds}) between two moments: each answer on its own Anki day, by that
    day's clock (as stats.studied_days_ago counts them). dids: only cards living in these decks."""
    import datetime
    cut = datetime.datetime.fromtimestamp(q._cutoff_s())
    off = cut.hour * 3600 + cut.minute * 60 + cut.second
    if dids:
        ids = ",".join(str(int(d)) for d in dids)
        rows = col.db.all("SELECT date(r.id / 1000 - ?, 'unixepoch', 'localtime'), COUNT(*), SUM(r.time) FROM revlog r "
                          "JOIN cards c ON c.id = r.cid WHERE r.ease > 0 AND r.id >= ? AND r.id < ? "
                          f"AND (c.did IN ({ids}) OR c.odid IN ({ids})) GROUP BY 1", off, start_ms, end_ms)
    else:
        rows = col.db.all("SELECT date(id / 1000 - ?, 'unixepoch', 'localtime'), COUNT(*), SUM(time) FROM revlog "
                          "WHERE ease > 0 AND id >= ? AND id < ? GROUP BY 1", off, start_ms, end_ms)
    return ({str(d): int(n) for d, n, _t in rows if d}, {str(d): int((t or 0) // 1000) for d, _n, t in rows if d})


def _counts(q, col):
    """({iso day: my answers}, {iso day: seconds}), every day I have. The days before yesterday are kept (in
    memory, and in heat_days.json for the next launch) for as long as the log before yesterday has as many rows
    as it had: a sync that brings a phone's older reviews reads it again. Yesterday and today are always counted."""
    path = os.path.join(app._profile_files(), FILE)
    today = q.day_label(0)
    settled_ms = q._day_end_s(2) * 1000  # where yesterday starts
    n = int(col.db.scalar("SELECT COUNT(*) FROM revlog WHERE id < ?", settled_ms) or 0)
    if (_kept.get("path"), _kept.get("day"), _kept.get("n")) != (path, today, n):
        f = store.read_json(path, {})
        if (isinstance(f, dict) and f.get("day") == today and f.get("n") == n and isinstance(f.get("counts"), dict)
                and isinstance(f.get("secs"), dict)):
            have = ({str(k): int(v) for k, v in f["counts"].items()}, {str(k): int(v) for k, v in f["secs"].items()})
        else:
            have = _read(col, q, 0, settled_ms)
            store.write_json(path, {"day": today, "n": n, "counts": have[0], "secs": have[1]})
        _kept.update({"path": path, "day": today, "n": n, "counts": have[0], "secs": have[1]})
    counts, secs = dict(_kept["counts"]), dict(_kept["secs"])
    now = _read(col, q, settled_ms, q._cutoff_s() * 1000)
    counts.update(now[0])
    secs.update(now[1])
    return counts, secs


def _deck_ids(col, did):
    return [int(did)] + [int(x[1]) for x in col.decks.children(int(did))]


def _deck_counts(q, col, did):
    """A deck's own days (it and the decks under it), for what its map shows: the last 372 days, read once a
    day for a deck and after that only yesterday and today."""
    today = q.day_label(0)
    settled_ms = q._day_end_s(2) * 1000
    dids = _deck_ids(col, did)
    key = (today, int(did), tuple(dids), int(col.db.scalar("SELECT COUNT(*) FROM revlog WHERE id < ?", settled_ms) or 0))
    decks = _kept.setdefault("decks", {})
    if (decks.get(int(did)) or {}).get("key") != key:
        if len(decks) > 40:
            decks.clear()
        got = _read(col, q, q._day_end_s(372) * 1000, settled_ms, dids)
        decks[int(did)] = {"key": key, "counts": got[0], "secs": got[1]}
    counts, secs = dict(decks[int(did)]["counts"]), dict(decks[int(did)]["secs"])
    now = _read(col, q, settled_ms, q._cutoff_s() * 1000, dids)
    counts.update(now[0])
    secs.update(now[1])
    return counts, secs


def _due(col, dids=None):
    """{days ahead: cards due} for the next 400 days: review and day-learning cards, as Anki's own forecast."""
    key = (col.db.scalar("SELECT mod FROM col"), int(col.sched.today), tuple(dids or ()))
    if _kept.get("due_key") != key:
        today = int(col.sched.today)
        where = ""
        if dids:
            ids = ",".join(str(int(d)) for d in dids)
            where = f" AND (did IN ({ids}) OR odid IN ({ids}))"
        rows = col.db.all("SELECT due - ?, COUNT(*) FROM cards WHERE queue IN (2, 3) AND due > ? AND due <= ?" + where + " GROUP BY 1",
                          today, today, today + H.AHEAD_DAYS)
        _kept.update({"due_key": key, "due": {int(d): int(n) for d, n in rows}})
    return _kept["due"]


def view(c=None):
    """heat.view for the panel, or None (off, no collection)."""
    c = c if c is not None else cfg()
    if not on(c) or mw.col is None or not hasattr(mw.col, "sched"):
        return None
    from .stats import StatsQueries
    q = StatsQueries(mw.col)
    names = [(str(e.get("user_id") or ""), e.get("name")) for e in (_state.get("entries") or []) if not e.get("you")]
    crew = H.clean_crew((client().session or {}).get("crew_heat")) if client().signed_in else {}
    counts, secs = _counts(q, mw.col)
    today = q.day_label(0)
    with_me = [e.get("name") or "?" for e in (_state.get("entries") or [])
               if not e.get("you") and int(((e.get("days") or {}).get(today) or {}).get("reviews") or 0) > 0]
    return H.view(today, counts, _due(mw.col), c.get("heat_mode"), crew, names, c.get("heat_crew"), _at["back"],
                  times=secs, by=c.get("heat_by"), today_with=with_me)


def deck_view(did, c=None):
    """A deck's own map, for its Overview: what the deck (and the decks under it) did, what it has due ahead."""
    c = c if c is not None else cfg()
    if not on(c) or mw.col is None or not hasattr(mw.col, "sched") or not did:
        return None
    from .stats import StatsQueries
    q = StatsQueries(mw.col)
    dids = _deck_ids(mw.col, did)
    counts, secs = _deck_counts(q, mw.col, did)
    return H.view(q.day_label(0), counts, _due(mw.col, dids), c.get("heat_mode"), times=secs, by=c.get("heat_by"),
                  deck=str(mw.col.decks.name(int(did)) or ""))


def deck_panel(did, c=None):
    try:
        from . import board
        c = c if c is not None else cfg()
        return board.heat_panel(deck_view(did, c), c, keyed=False)
    except Exception:
        oops()
        return ""


def on_overview(overview, content):
    """Anki's Overview, being drawn: the deck's own map under its counts (the panel on)."""
    try:
        if on():
            content.table = (content.table or "") + deck_panel(mw.col.decks.get_current_id())
    except Exception:
        oops()


def set_by(by):
    """Look's choice: a square's shade from how many reviews, or how long."""
    if by in H.BY:
        c = cfg()
        c["heat_by"] = by
        app.save_cfg(c)
        _again()


def panel(c=None):
    """The panel's markup for the Decks page; "" when it's off. Whatever goes wrong, no panel."""
    try:
        from . import board
        c = c if c is not None else cfg()
        return board.heat_panel(view(c), c)
    except Exception:
        oops()
        return ""


# the panel drawn again where it is (a year back or on, Look's choices): the page isn't built again
_SWAP_JS = ("(function(h){var old=document.getElementById('dc-heat');if(!old){return;}var t=document.createElement('template');t.innerHTML=h;"
            "var n=t.content.querySelector('#dc-heat');if(!n){return;}old.parentNode.replaceChild(n,old);"
            "var s=t.content.querySelector('script');if(s){(0,eval)(s.textContent);}})(%s);")


def _again():
    import json
    try:
        if mw.state == "deckBrowser":
            html = panel()
            if html:
                app.board_eval(_SWAP_JS % json.dumps(html))
            else:
                mw.deckBrowser.refresh()
        elif mw.state == "overview":
            html = deck_panel(mw.col.decks.get_current_id())
            if html:
                mw.web.eval(_SWAP_JS % json.dumps(html))
    except Exception:
        oops()


def set_on(yes):
    """Look's switch. On: the crew's days come with a refresh now (one request, on this click)."""
    c = cfg()
    c["heat_map"] = bool(yes)
    app.save_cfg(c)
    if yes and client().signed_in:
        _state["decks_day"] = None  # the day's first again: it carries the crew's days
        try:
            from .glue.refresh import refresh_board
            refresh_board()
        except Exception:
            oops()
    if mw.state == "deckBrowser":
        mw.deckBrowser.refresh()


def set_mode(mode):
    """Look's choice: this year, or the last 365 days."""
    if mode in H.MODES:
        c = cfg()
        c["heat_mode"] = mode
        app.save_cfg(c)
        _at["back"] = 0
        _again()


def ok(cmd, parts):
    val = parts[2] if len(parts) > 2 else ""
    return ((cmd == "hmday" and len(val) == 10) or (cmd == "hmcrew" and val in ("0", "1"))
            or (cmd == "hmback" and val in ("older", "newer")))


def _day_cards(col, q, today, day):
    """The cards answered on a day further back than Anki's own search goes: by the log, that day's bounds."""
    import datetime
    ago = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(day)).days
    lo, hi = q.day_bounds_ms(ago)
    return col.db.list("SELECT DISTINCT cid FROM revlog WHERE ease > 0 AND id >= ? AND id < ?", lo, hi)


def on_message(cmd, parts):
    """The panel's clicks: a day (its cards in Browse: the ones answered that day, or due on it), a year back or on, the crew pulled down."""
    if not ok(cmd, parts):
        return
    val = parts[2]
    if cmd == "hmday":
        if mw.col is None:
            return
        from .stats import StatsQueries
        q = StatsQueries(mw.col)
        search = H.search(q.day_label(0), val)
        if search is None:
            return
        import aqt
        if search and mw.state == "overview":  # a deck's own map: that day's cards of this deck
            search = f'{search} "deck:{mw.col.decks.name(mw.col.decks.get_current_id())}"'
        if search == "":
            cids = _day_cards(mw.col, q, q.day_label(0), val)
            if not cids:
                return
            search = "cid:" + ",".join(str(int(c)) for c in sorted(cids))
        aqt.dialogs.open("Browser", mw).search_for(search)
        return
    c = cfg()
    if cmd == "hmcrew":
        c["heat_crew"] = val == "1"  # drawn already, by the page: only kept
        app.save_cfg(c)
        return
    _at["back"] = max(-1, _at["back"] + (1 if val == "older" else -1))  # heat.view holds it to my first day, and to what's due ahead
    _again()
