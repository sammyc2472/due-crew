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
    scene = None  # what's drawn now (Follow the day moves on with the clock)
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


def _url(name):
    return "/_addons/%s/user_files/backdrop/%s" % (mw.addonManager.addonFromModule(__name__), name)


def _photo_url(cfg):
    name = backdrop.photo_name(cfg)
    return _url(name) if name and os.path.exists(os.path.join(_dir(), name)) else ""


def _hour():
    return time.localtime().tm_hour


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
    return backdrop.view(cfg, _night(), kind, _photo_url(cfg), _Run.wide, _hour())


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
        if kind == "card":
            scale, font = backdrop.text_look(app.cfg())
            if scale != 1 or font:
                web_content.body += "<script>%s</script>" % backdrop.text_js(scale, font)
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
    _Run.scene = backdrop.chosen(cfg, _hour())[0]
    for web, kind in _webs():
        try:
            if kind == "card":
                web.eval(backdrop.text_js(*backdrop.text_look(cfg)))
            web.eval(backdrop.set_js(_view(cfg, kind), _box(web), played, left))
        except Exception:
            oops()
    _hear()
    live()


def live():
    """A card or a screen just came: a moving scene moves for a while, every page from the same moment."""
    what = backdrop.chosen(app.cfg(), _hour())[0]
    if _Run.scene is not None and what != _Run.scene:
        return apply()  # Follow the day: the hour moved on to another scene
    _Run.scene = what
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
    if not backdrop.picked(app.cfg()):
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
    if backdrop.picked(cfg) and backdrop.vary(cfg):
        _Run.wide = backdrop.next_width(_Run.wide, random.choice)
        mw.web.eval(backdrop.wide_js(_Run.wide))
    _hush()
    live()


def _hush():
    if backdrop.picked(app.cfg()):
        mw.web.eval(backdrop.HUSH_JS)


def on_answer(*_a):
    _hush()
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
    shade = "light"  # as Settings shows them
    names = {"green": t("Green"), "blue": t("Blue"), "purple": t("Purple"), "teal": t("Teal"), "amber": t("Amber"), "rose": t("Rose")}
    accents = [(k, board.ACCENTS[k][shade][0], names.get(k, k)) for k in board.ACCENTS]
    urls = {n: _url(n) for n in backdrop.photos(cfg) if os.path.exists(os.path.join(_dir(), n))}
    app.board_eval(board.POP_JS + backdrop.look_js(backdrop.look_view(cfg, _night(), urls, _hour(), accents)))


_SETTINGS = {"theme": ("auto", "light", "dark"), "answers": ("colour", "plain", "hidden")}


def look_ok(parts):
    what, val = parts[2], parts[3] if len(parts) > 3 else ""
    from . import board
    return ((what == "bg" and (val in ("none", "day") or val in backdrop.PICKS)) or (what == "card" and val in backdrop.CARD)
            or (what in ("vary", "photo", "quiet") and val in ("0", "1")) or (what == "dim" and val.isdigit() and int(val) <= backdrop.DIM_MAX)
            or (what in ("use", "drop") and backdrop._photo_ok_name(val)) or (what == "text" and val in backdrop.TEXT)
            or (what == "font" and val in backdrop.FONTS) or (what in _SETTINGS and val in _SETTINGS[what]) or (what == "accent" and val in board.ACCENTS))


def _settings(changed):
    """One of Settings' own (Theme, Accent, Quiet review, its answers): saved as Settings saves it."""
    import sys
    sys.modules[__package__]._apply_settings(changed)


def on_look(parts):
    """One click in the Look window."""
    what, val = parts[2], parts[3]
    if what == "photo":
        return pick_photo()
    if what in ("theme", "accent", "quiet", "answers"):
        _settings({"theme": {"theme": val}, "accent": {"accent": val}, "quiet": {"quiet": val == "1"}, "answers": {"quiet_answers": val}}[what])
        if what != "answers":
            open_look()  # its own colours, or what it holds, changed
        return
    c = app.cfg()
    again = False
    if what == "bg":
        c["backdrop"] = "" if val == "none" else val
    elif what == "use":
        if val in backdrop.photos(c):
            c["backdrop_photos"], c["backdrop_photo"], c["backdrop"] = backdrop.photos(c), val, "photo"
    elif what == "drop":
        names = [n for n in backdrop.photos(c) if n != val]
        try:
            os.remove(os.path.join(_dir(), val))
        except OSError:
            pass
        c["backdrop_photos"] = names
        if c.get("backdrop_photo") == val:
            c["backdrop_photo"] = names[-1] if names else ""
            if not names and c.get("backdrop") == "photo":
                c["backdrop"] = ""
        again = True
    elif what == "card":
        c["backdrop_card"] = val
    elif what == "dim":
        c["backdrop_dim"] = int(val)
    elif what == "text":
        c["card_text"] = val
    elif what == "font":
        c["card_font"] = val
    else:
        c["backdrop_vary"] = val == "1"
        if val == "0":
            _Run.wide = 0
    app.save_cfg(c)
    apply()
    if again:
        open_look()


def pick_photo():
    from aqt.utils import getFile, tooltip
    if len(backdrop.photos(app.cfg())) >= backdrop.PHOTOS_MAX:
        tooltip(t("Eight photos at most. Remove one first."))
        return
    path = getFile(mw, t("Add a photo…"), None, filter="*.jpg *.jpeg *.png *.webp", key="duecrew_backdrop")
    if not path:
        return
    path = path if isinstance(path, str) else list(path)[0]
    try:
        if not backdrop.photo_ok(path, os.path.getsize(path)):
            tooltip(t("That file can't be used as a background."))
            return
        os.makedirs(_dir(), exist_ok=True)
        name = "photo-%d.%s" % (int(time.time() * 1000), path.rpartition(".")[2].lower())
        if not store.copy_in(path, os.path.join(_dir(), name)):
            tooltip(t("That file can't be used as a background."))
            return
    except OSError:
        oops()
        tooltip(t("That file can't be used as a background."))
        return
    c = app.cfg()
    c["backdrop_photos"] = backdrop.photos(c) + [name]
    c["backdrop_photo"], c["backdrop"] = name, "photo"
    app.save_cfg(c)
    apply()
    open_look()
