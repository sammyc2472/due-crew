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
_kept = {}  # the days kept ({"path", "counts", "secs", "through", "back", "win"}: see _counts), a deck's ("decks"), the days ahead ("due_key", "due")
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


CHUNK = 30       # days read in one go: a few tens of milliseconds on a million reviews, never the whole log on a draw
WINDOW = 32      # days back that a sync can still add to (a phone's reviews): counted at a draw, read again when they change
DECK_BACK = 160  # a deck's own map shows four months behind: what's read for it


def _ms_day(q, ms):
    """How many day-ends ago a moment kept in the file is, by today's clock (the file's moments are day-ends)."""
    return max(0, int(round((q._cutoff_s() * 1000 - int(ms)) / 86400000.0)))


def _load(path):
    f, _text = store.read_json(path, {})  # (what it holds, its text): read as one value, the file was never found again
    ok = (isinstance(f, dict) and isinstance(f.get("counts"), dict) and isinstance(f.get("secs"), dict)
          and isinstance(f.get("through"), int) and isinstance(f.get("back"), int))
    if not ok:
        return None
    return {"counts": {str(k): int(v) for k, v in f["counts"].items()}, "secs": {str(k): int(v) for k, v in f["secs"].items()},
            "through": int(f["through"]), "back": int(f["back"]), "win": f.get("win")}


def _save():
    store.write_json(_kept["path"], {k: _kept[k] for k in ("counts", "secs", "through", "back", "win")})


def _put(got):
    _kept["counts"].update(got[0])
    _kept["secs"].update(got[1])


def _counts(q, col):
    """({iso day: my answers}, {iso day: seconds}) for every day read so far. Nothing here reads the whole log:
    3.11.5's first version did at the day's first draw (0.8 s on a million reviews, a beach ball at launch) and
    counted the whole log at every draw (74 ms). Now the days kept (heat_days.json) are only added to: the days
    that settled since, read once; the last month counted (a few ms) and read again only when a sync changed it;
    yesterday and today read each time (a millisecond). A log never read is read a month at a time between
    frames, newest first (_fill), the panel drawn as it comes."""
    path = os.path.join(app._profile_files(), FILE)
    settled = q._day_end_s(2) * 1000  # where yesterday starts
    if _kept.get("path") != path:
        have = _load(path) or {"counts": {}, "secs": {}, "through": settled, "back": settled, "win": None}
        _kept.update(have)
        _kept["path"] = path
    dirty = False
    if _kept["through"] < settled:  # the days that settled since: once
        _put(_read(col, q, _kept["through"], settled))
        _kept["through"] = settled
        dirty = True
    lo = max(_kept["back"], q._day_end_s(WINDOW) * 1000)
    if lo < settled:
        n = int(col.db.scalar("SELECT COUNT(*) FROM revlog WHERE id >= ? AND id < ?", lo, settled) or 0)
        win = [lo, settled, n]
        if _kept.get("win") != win:
            if _kept.get("win") and _kept["win"][:2] == win[:2]:
                _put(_read(col, q, lo, settled))  # a sync brought older reviews: that month again, no more
            _kept["win"] = win
            dirty = True
    if _kept["back"] > 0 and not _kept.get("filling"):
        _fill_step(q, col)  # one month now, so the panel has something; the rest between frames
        dirty = False
        _fill_later()
    if dirty:
        _save()
    counts, secs = dict(_kept["counts"]), dict(_kept["secs"])
    now = _read(col, q, settled, q._cutoff_s() * 1000)
    counts.update(now[0])
    secs.update(now[1])
    return counts, secs


SAVE_EVERY = 6  # a fill writes its file every so many steps and at the end, not at each


def _fill_step(q, col, save=True):
    """One more month back into what's kept; True when the log's first day is in."""
    k = _ms_day(q, _kept["back"])
    lo = q._day_end_s(k + CHUNK) * 1000
    _put(_read(col, q, lo, _kept["back"]))
    first = col.db.scalar("SELECT min(id) FROM revlog") or 0
    _kept["back"] = 0 if lo <= int(first) else lo
    if save or not _kept["back"]:
        _save()
    return _kept["back"] == 0


def _fill_later():
    """The rest of a log never read, a month a turn of Anki's own loop (so it never holds the window), the panel
    drawn again every few and at the end."""
    from aqt.qt import QTimer
    _kept["filling"] = True
    path, steps = _kept.get("path"), [0]

    def turn():
        try:
            if mw.col is None or _kept.get("path") != path or not on():
                _kept["filling"] = False
                return
            from .stats import StatsQueries
            steps[0] += 1
            done = _fill_step(StatsQueries(mw.col), mw.col, save=steps[0] % SAVE_EVERY == 0)
            if done or steps[0] % 6 == 0:
                _again()
            if done:
                _kept["filling"] = False
            else:
                QTimer.singleShot(15, turn)
        except Exception:
            _kept["filling"] = False
            oops()
    QTimer.singleShot(15, turn)


def _deck_ids(col, did):
    return [int(did)] + [int(x[1]) for x in col.decks.children(int(did))]


def _deck_counts(q, col, did):
    """A deck's own days (it and the decks under it), for what its map shows: four months behind. Read once a
    day for a deck, a month now and the rest between frames (its Overview isn't held up: the read joins the log
    to the cards, 0.35 s whole on a million reviews); after that only yesterday and today."""
    today = q.day_label(0)
    settled = q._day_end_s(2) * 1000
    dids = _deck_ids(col, did)
    key = (today, int(did), tuple(dids))
    decks = _kept.setdefault("decks", {})
    d = decks.get(int(did))
    if not d or d.get("key") != key:
        if len(decks) > 40:
            decks.clear()
        d = decks[int(did)] = {"key": key, "counts": {}, "secs": {}, "k": 2}
        _deck_step(q, col, d, dids)
        _deck_later(int(did), key, dids)
    counts, secs = dict(d["counts"]), dict(d["secs"])
    now = _read(col, q, settled, q._cutoff_s() * 1000, dids)
    counts.update(now[0])
    secs.update(now[1])
    return counts, secs


def _deck_step(q, col, d, dids):
    k = d["k"]
    got = _read(col, q, q._day_end_s(k + CHUNK) * 1000, q._day_end_s(k) * 1000, dids)
    d["counts"].update(got[0])
    d["secs"].update(got[1])
    d["k"] = k + CHUNK
    return d["k"] >= DECK_BACK


def _deck_later(did, key, dids):
    from aqt.qt import QTimer

    def turn():
        try:
            d = (_kept.get("decks") or {}).get(did)
            if mw.col is None or not d or d.get("key") != key or d["k"] >= DECK_BACK:
                return
            from .stats import StatsQueries
            if _deck_step(StatsQueries(mw.col), mw.col, d, dids):
                if mw.state == "overview" and int(mw.col.decks.get_current_id()) == did:
                    _again()
            else:
                QTimer.singleShot(15, turn)
        except Exception:
            oops()
    QTimer.singleShot(15, turn)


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
    return H.view(today, counts, _due(mw.col), None, crew, names, c.get("heat_crew"), _at["back"],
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
    return H.view(q.day_label(0), counts, _due(mw.col, dids), None, times=secs, by=c.get("heat_by"),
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
