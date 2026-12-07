"""3.11.4 Backgrounds' glue (`backdrop.py` is the pure part): the picture into Anki's three pages as each is
built, moved as the window or a page in it moves, a moving scene's clock, the Look window and the photo."""

import os
import random
import time

from aqt import mw

from . import app, backdrop, store
from .errs import oops
from .words import t


class _Run:
    played = 0  # a moving scene's clock: ms played before `since`
    since = None
    until = None
    wide = 0  # the sheet's width for the card up now (0: as it comes)
    watch = None
    placing = False


def _night():
    try:
        from aqt.theme import theme_manager
        return bool(theme_manager.night_mode)
    except Exception:
        return False


def _dir():
    return os.path.join(os.path.dirname(__file__), "user_files", "backdrop")


def _photo_url(cfg):
    name = backdrop.photo_name(cfg)
    if not name or not os.path.exists(os.path.join(_dir(), name)):
        return ""
    return "/_addons/%s/user_files/backdrop/%s" % (mw.addonManager.addonFromModule(__name__), name)


def _webs():
    """(the page's view, its kind) for the top bar, the screen and the bottom bar."""
    kind = {"deckBrowser": "deck", "overview": "over", "review": "card"}.get(getattr(mw, "state", ""), "")
    out = []
    for web, k in ((getattr(getattr(mw, "toolbar", None), "web", None), "bar"), (getattr(mw, "web", None), kind),
                   (getattr(mw, "bottomWeb", None), "bar")):
        if web is not None and k:
            out.append((web, k))
    return out


def _box(web):
    """Where this page sits in the window, and the window's size, in the page's own pixels."""
    try:
        from aqt.qt import QPoint
        z = float(web.zoomFactor()) or 1.0
        p = web.mapTo(mw, QPoint(0, 0))
        return [p.x() / z, p.y() / z, mw.width() / z, mw.height() / z]
    except Exception:
        return [0, 0, 0, 0]


def _now():
    return time.monotonic()


def _clock():
    """(ms played, ms still to play)."""
    now = _now()
    played = backdrop.clock(_Run.played, _Run.since, _Run.until, now)
    left = int(max(0.0, (_Run.until or 0) - now) * 1000) if _Run.since is not None else 0
    return played, left


def _view(cfg, kind):
    return backdrop.view(cfg, _night(), kind, _photo_url(cfg), _Run.wide)


def _kind(context):
    name = type(context).__name__
    if name in ("TopToolbar", "Toolbar") or name.endswith("BottomBar"):
        return "bar"
    return {"DeckBrowser": "deck", "Overview": "over", "Reviewer": "card"}.get(name, "")


def _web_of(context):
    name = type(context).__name__
    if name in ("TopToolbar", "Toolbar"):
        return getattr(getattr(mw, "toolbar", None), "web", None)
    return getattr(mw, "bottomWeb" if name.endswith("BottomBar") else "web", None)


def on_set_content(web_content, context):
    """A page of Anki's is being built: the Look button in the Decks and Overview bars, and the picture."""
    try:
        name = type(context).__name__
        if name in ("DeckBrowserBottomBar", "OverviewBottomBar"):
            from . import board
            c = app.cfg()
            shade = "dark" if _night() else "light"
            ink = board.ACCENTS.get(c.get("accent"), board.ACCENTS[board.DEFAULT_ACCENT])[shade][0]
            web_content.body += backdrop.button_html(ink, _night())
        kind = _kind(context)
        v = _view(app.cfg(), kind) if kind else None
        web = _web_of(context)
        if v is None or web is None:
            return
        played, left = _clock()
        web_content.body += "<script>%s</script>" % backdrop.set_js(v, _box(web), played, left)
        _hear()
        _later_place()
    except Exception:
        oops()


def apply():
    """The setting changed: every page up now draws it (or clears)."""
    cfg = app.cfg()
    played, left = _clock()
    for web, kind in _webs():
        try:
            web.eval(backdrop.set_js(_view(cfg, kind), _box(web), played, left))
        except Exception:
            oops()
    _hear()
    live()


def live():
    """A card or a screen just came: a moving scene moves for a while, every page from the same moment."""
    what = backdrop.chosen(app.cfg())[0]
    if not backdrop.moving(what):
        return
    now = _now()
    _Run.played = backdrop.clock(_Run.played, _Run.since, _Run.until, now)
    _Run.since, _Run.until = now, now + backdrop.LIVE_MS / 1000.0
    js = backdrop.go_js(_Run.played, backdrop.LIVE_MS)
    for web, _kind_ in _webs():
        try:
            web.eval(js)
        except Exception:
            oops()


def place():
    _Run.placing = False
    if not backdrop.chosen(app.cfg())[0]:
        return
    for web, _kind_ in _webs():
        try:
            web.eval(backdrop.at_js(_box(web)))
        except Exception:
            oops()


def _later_place():
    if not _Run.placing:
        from aqt.qt import QTimer
        _Run.placing = True
        QTimer.singleShot(0, place)


def _hear():
    """The window and its three pages say when they move or change size (once)."""
    if _Run.watch is not None:
        return
    from aqt.qt import QEvent, QObject

    class Watch(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Show):
                _later_place()
            return False
    _Run.watch = Watch(mw)
    for w in [mw] + [web for web, _k in ((getattr(getattr(mw, "toolbar", None), "web", None), 0), (getattr(mw, "web", None), 0),
                                         (getattr(mw, "bottomWeb", None), 0)) if web is not None]:
        w.installEventFilter(_Run.watch)


def on_state(*_a):
    from aqt.qt import QTimer
    QTimer.singleShot(0, lambda: (place(), live()))


def on_question(*_a):
    cfg = app.cfg()
    what = backdrop.chosen(cfg)[0]
    if what and backdrop.vary(cfg):
        _Run.wide = backdrop.next_width(_Run.wide, random.choice)
        mw.web.eval(backdrop.wide_js(_Run.wide))
    live()


def on_answer(*_a):
    live()


def open_look(tries=8):
    """The Look window, on the Decks screen (from Overview: there first)."""
    if getattr(mw, "state", "") != "deckBrowser":
        mw.moveToState("deckBrowser")
    if not app.board_up():
        from aqt.qt import QTimer
        if tries > 0:
            QTimer.singleShot(250, lambda: open_look(tries - 1))
        return
    from . import board
    cfg = app.cfg()
    app.board_eval(board.POP_JS + backdrop.look_js(backdrop.look_view(cfg, _night(), _photo_url(cfg))))


def look_ok(parts):
    what, val = parts[2], parts[3] if len(parts) > 3 else ""
    return ((what == "bg" and (val in ("none", "photo") or val in backdrop.SCENES)) or (what == "card" and val in backdrop.CARD)
            or (what in ("soft", "vary", "photo") and val in ("0", "1")))


def on_look(parts):
    """One click in the Look window."""
    what, val = parts[2], parts[3]
    if what == "photo":
        return pick_photo()
    c = app.cfg()
    if what == "bg":
        c["backdrop"] = "" if val == "none" else val
    elif what == "card":
        c["backdrop_card"] = val
    else:
        c["backdrop_" + what] = val == "1"
        if what == "vary" and val == "0":
            _Run.wide = 0
    app.save_cfg(c)
    apply()


def pick_photo():
    from aqt.utils import getFile, tooltip
    path = getFile(mw, t("Choose a photo…"), None, filter="*.jpg *.jpeg *.png *.webp", key="duecrew_backdrop")
    if not path:
        return
    path = path if isinstance(path, str) else list(path)[0]
    try:
        if not backdrop.photo_ok(path, os.path.getsize(path)):
            tooltip(t("That file can't be used as a background."))
            return
        os.makedirs(_dir(), exist_ok=True)
        name = "photo-%d.%s" % (int(time.time()), path.rpartition(".")[2].lower())
        if not store.copy_in(path, os.path.join(_dir(), name)):
            tooltip(t("That file can't be used as a background."))
            return
        for old in os.listdir(_dir()):
            if old != name:
                try:
                    os.remove(os.path.join(_dir(), old))
                except OSError:
                    pass
    except OSError:
        oops()
        tooltip(t("That file can't be used as a background."))
        return
    c = app.cfg()
    c["backdrop_photo"], c["backdrop"] = name, "photo"
    app.save_cfg(c)
    apply()
    import json
    app.board_eval("if(window.dcLookPhoto){dcLookPhoto(%s);}" % json.dumps(backdrop.ground("photo", _night(), _photo_url(c))))
