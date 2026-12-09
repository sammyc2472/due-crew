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


def _read(col, q, start_ms, end_ms):
    """{iso day: answers} between two moments: each answer on its own Anki day, by that day's clock
    (as stats.studied_days_ago counts them)."""
    import datetime
    cut = datetime.datetime.fromtimestamp(q._cutoff_s())
    rows = col.db.all("SELECT date(id / 1000 - ?, 'unixepoch', 'localtime'), COUNT(*) FROM revlog "
                      "WHERE ease > 0 AND id >= ? AND id < ? GROUP BY 1",
                      cut.hour * 3600 + cut.minute * 60 + cut.second, start_ms, end_ms)
    return {str(d): int(n) for d, n in rows if d}


def _counts(q, col):
    """{iso day: my answers}, every day I have. The days before yesterday are kept (in memory, and in
    heat_days.json for the next launch) for as long as the log before yesterday has as many rows as it had: a
    sync that brings a phone's older reviews reads it again. Yesterday and today are always counted."""
    path = os.path.join(app._profile_files(), FILE)
    today = q.day_label(0)
    settled_ms = q._day_end_s(2) * 1000  # where yesterday starts
    n = int(col.db.scalar("SELECT COUNT(*) FROM revlog WHERE id < ?", settled_ms) or 0)
    have = _kept if (_kept.get("path"), _kept.get("day"), _kept.get("n")) == (path, today, n) else None
    if have is None:
        f = store.read_json(path, {})
        if isinstance(f, dict) and f.get("day") == today and f.get("n") == n and isinstance(f.get("counts"), dict):
            have = {"counts": {str(k): int(v) for k, v in f["counts"].items()}}
        else:
            have = {"counts": _read(col, q, 0, settled_ms)}
            store.write_json(path, {"day": today, "n": n, "counts": have["counts"]})
        _kept.update({"path": path, "day": today, "n": n, "counts": have["counts"]})
    counts = dict(_kept["counts"])
    counts.update(_read(col, q, settled_ms, q._cutoff_s() * 1000))
    return counts


def _due(col):
    """{days ahead: cards due} for the next 400 days: review and day-learning cards, as Anki's own forecast."""
    key = (col.db.scalar("SELECT mod FROM col"), int(col.sched.today))
    if _kept.get("due_key") != key:
        today = int(col.sched.today)
        rows = col.db.all("SELECT due - ?, COUNT(*) FROM cards WHERE queue IN (2, 3) AND due > ? AND due <= ? GROUP BY 1",
                          today, today, today + 400)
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
    return H.view(q.day_label(0), _counts(q, mw.col), _due(mw.col), c.get("heat_mode"), crew, names, c.get("heat_crew"), _at["back"])


def panel(c=None):
    """The panel's markup for the Decks page; "" when it's off. Whatever goes wrong, no panel."""
    try:
        from . import board
        c = c if c is not None else cfg()
        return board.heat_panel(view(c), c)
    except Exception:
        oops()
        return ""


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
    _at["back"] = max(0, _at["back"] + (1 if val == "older" else -1))  # heat.view holds it to my first day
    if mw.state == "deckBrowser":
        mw.deckBrowser.refresh()
