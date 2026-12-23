"""3.11.4 Backgrounds' glue (`backdrop.py` is the pure part): the picture into Anki's three pages as each is
built, moved as the window or a page in it moves, a moving scene's clock, the Look window and the photo."""

import os
import random
import time

from aqt import mw

from . import app, backdrop, looks, store
from .errs import oops
from .words import t


class _Run:
    played = 0  # a moving scene's clock: ms played before `since`
    since = None
    until = None
    look = {}  # this session's look (backdrop.draw_look), drawn as a review begins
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
    from . import board
    mine = board.ACCENTS.get(cfg.get("accent"), board.ACCENTS[board.DEFAULT_ACCENT])["dark" if _night() else "light"]
    return backdrop.view(cfg, _night(), kind, _photo_url(cfg), _Run.look, _hour(), mine[:2],
                         "/_addons/%s/looks/" % mw.addonManager.addonFromModule(__name__))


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


def _ink():
    from . import board
    return board.ACCENTS.get(app.cfg().get("accent"), board.ACCENTS[board.DEFAULT_ACCENT])["dark" if _night() else "light"][0]


# the floor's state as the page has it (it folds itself on a small window too): [songs, a new one] when folded;
# and a watch on it, so a fold or an opening is said (duecrew:dancebar)
_FLOOR_JS = ("(function(){var f=document.getElementById('dc-dance');if(!f){return null;}"
             "if(!f._dcBar&&typeof MutationObserver!=='undefined'){f._dcBar=1;new MutationObserver(function(){"
             "if(typeof pycmd!=='undefined'){pycmd('duecrew:dancebar|'+window.dcBK);}}).observe(f,{attributes:true,attributeFilter:['class']});}"
             "if(!f.classList.contains('fold')){return null;}var c=f.querySelector('.df-chip');if(!c){return null;}"
             "var t=c.querySelector('span');return [parseInt(((t&&t.textContent)||'').replace(/\\D/g,''),10)||0,!!c.querySelector('.st')];})()")
_CHIP_OFF = ("(function(on){var e=document.getElementById('dc-chip-off');if(e){e.remove();}if(!on){return;}e=document.createElement('style');e.id='dc-chip-off';"
             "e.textContent='#dc-dance.fold .df-chip{display:none !important;}';document.head.appendChild(e);})(%s);")


def bar_sync():
    """The board was drawn, or its dance floor folded or opened: the Decks bar's song chip is as the floor is
    now (folded: there, and the page's own chip gives way to it; open or none: gone)."""
    try:
        bar = getattr(mw, "bottomWeb", None)
        if bar is None or getattr(mw, "state", "") != "deckBrowser":
            return
        if not app.board_up():
            return bar.eval(backdrop.song_js(None))
        mw.web.evalWithCallback(_FLOOR_JS, _bar_set)
    except Exception:
        oops()


def _bar_set(got):
    try:
        from . import board
        ok = isinstance(got, list) and len(got) == 2 and getattr(mw, "state", "") == "deckBrowser"
        chip = backdrop.song_html(board.DANCE_RECORD, int(got[0] or 0), bool(got[1]), _ink(), _night()) if ok else None
        mw.bottomWeb.eval(backdrop.song_js(chip))
        app.board_eval(_CHIP_OFF % ("true" if chip else "false"))
    except Exception:
        oops()


def open_floor():
    """The bar's song chip was pressed: the page's own chip is (it opens the floor)."""
    app.board_eval("(function(){var c=document.querySelector('#dc-dance .df-chip');if(c){c.click();}})();")


def rest(*_a):
    """Anki isn't the app in front: a moving scene stops where it is (and goes on from there)."""
    if _Run.since is None:
        return
    _Run.played = backdrop.clock(_Run.played, _Run.since, _Run.until, _now())
    _Run.since = _Run.until = None
    js = backdrop.go_js(_Run.played, 0)
    for web, _kind_ in _webs():
        try:
            web.eval(js)
        except Exception:
            oops()


def on_app_state(state):
    try:
        from aqt.qt import Qt
        if state == Qt.ApplicationState.ApplicationActive:
            live()
        else:
            rest()
    except Exception:
        oops()


def on_set_content(web_content, context):
    """A page of Anki's is being built: the Look button in the Decks and Overview bars, and the picture."""
    try:
        name = type(context).__name__
        if name in ("DeckBrowserBottomBar", "OverviewBottomBar"):
            web_content.body += backdrop.button_html(_ink(), _night(), int(app.cfg().get("look_seen") or 0) < backdrop.LOOK_NEW)
            web_content.body += "<script>%s</script>" % backdrop.LINE_JS
        kind = _kind(context)
        if kind == "card":
            scale, font = backdrop.text_look(app.cfg())
            if scale != 1 or font:
                web_content.body += "<script>%s</script>" % backdrop.text_js(scale, font)
        v = _view(app.cfg(), kind) if kind else None
        web = _web_of(context)
        if web is not None and kind:
            _own_dark(web, kind)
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
            _own_dark(web, kind)
            _fit(web, kind)
        except Exception:
            oops()
    _hear()
    live()


def _own_dark(web, kind):
    """At night Anki has Chromium repaint light things dark on every page. A look brings its own dark colours, so its
    pages are left as drawn; a card's page keeps Anki's (a note type may count on it), and Quiet review's bar."""
    try:
        from aqt.qt import QWebEngineSettings
        attr = getattr(QWebEngineSettings.WebAttribute, "ForceDarkMode", None)
        if attr is None:
            return  # an older Qt, which has no such thing
        cfg = app.cfg()
        ours = bool(looks.at(cfg)) and kind in ("deck", "over", "bar") and not (kind == "bar" and getattr(mw, "state", "") == "review" and cfg.get("quiet"))
        web.page().settings().setAttribute(attr, _night() and not ours)
    except Exception:
        oops()


def _dark():
    for web, kind in _webs():
        _own_dark(web, kind)
    if getattr(mw, "web", None) is not None and getattr(mw, "state", "") not in ("deckBrowser", "overview", "review"):
        _own_dark(mw.web, "")


def _fit(web, kind):
    """A bar's page may have grown or shrunk (a look's bars are taller than Anki's): the bar as tall as its page,
    as Anki sizes it when it builds one. Not Quiet review's, which sizes its own."""
    if kind == "bar" and not (getattr(mw, "state", "") == "review" and app.cfg().get("quiet")) and hasattr(web, "adjustHeightToFit"):
        web.adjustHeightToFit()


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
    try:
        mw.app.applicationStateChanged.connect(on_app_state)
    except Exception:
        oops()
    for w in [mw] + [web for web, _k in ((getattr(getattr(mw, "toolbar", None), "web", None), 0), (getattr(mw, "web", None), 0),
                                         (getattr(mw, "bottomWeb", None), 0)) if web is not None]:
        w.installEventFilter(_Run.watch)


def new_session():
    """A review begins: its look is drawn once, from the kinds picked."""
    cfg = app.cfg()
    was = getattr(_Run, "look", None) or {}
    look = backdrop.draw_look(backdrop.vary(cfg), random.choice) if backdrop.picked(cfg) else {}
    for _ in range(8):  # a new session, a new look: never the one before by chance
        if not look or look != was:
            break
        look = backdrop.draw_look(backdrop.vary(cfg), random.choice)
    _Run.look = look


def on_state_will(new=None, old=None, *_a):
    """Before a review's page is built (state_will_change): its look is drawn, so its first card wears it. (Drawn
    after, as state_did_change comes, the first card of a session wore the session before's.)"""
    if new == "review" and old != "review":
        new_session()


def on_state(*_a):
    from aqt.qt import QTimer
    QTimer.singleShot(0, lambda: (_dark(), place(), live()))


def on_question(*_a):
    cfg = app.cfg()
    if backdrop.picked(cfg):
        mw.web.eval(backdrop.session_js(_Run.look))  # this session's, as drawn when it began (the same call, card after card)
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
    if int(cfg.get("look_seen") or 0) < backdrop.LOOK_NEW:  # opened: its button's dot has done its work
        cfg["look_seen"] = backdrop.LOOK_NEW
        app.save_cfg(cfg)
        for bar in (getattr(mw, "bottomWeb", None),):
            if bar is not None:
                bar.eval("(function(){var e=document.getElementById('dc-look-new');if(e){e.remove();}})();")
    shade = "light"  # as Settings shows them
    names = {"green": t("Green"), "blue": t("Blue"), "purple": t("Purple"), "teal": t("Teal"), "amber": t("Amber"), "rose": t("Rose")}
    accents = [(k, board.ACCENTS[k][shade][0], names.get(k, k)) for k in board.ACCENTS]
    urls = {n: _url(n) for n in backdrop.photos(cfg) if os.path.exists(os.path.join(_dir(), n))}
    app.board_eval(board.POP_JS + backdrop.look_js(backdrop.look_view(cfg, _night(), urls, _hour(), accents, _anki_theme())))


_SETTINGS = {"theme": ("auto", "light", "dark"), "answers": ("colour", "plain", "hidden")}


def look_ok(parts):
    what, val = parts[2], parts[3] if len(parts) > 3 else ""
    from . import board
    return ((what == "bg" and (val in ("none", "day") or val in backdrop.PICKS or val in looks.IDS)) or (what == "hue" and any(val == c[0] for k in looks.IDS for c in looks.COLOURS[k])) or (what == "card" and val in backdrop.CARD)
            or (what in ("photo", "quiet", "heat", "detail", "counts") and val in ("0", "1")) or (what == "heatby" and val in ("count", "time")) or (what == "varyk" and val in backdrop.VARY) or (what == "dim" and val.isdigit() and int(val) <= backdrop.DIM_MAX)
            or (what in ("use", "drop") and backdrop._photo_ok_name(val)) or (what == "text" and val in backdrop.TEXT)
            or (what == "font" and val in backdrop.FONTS) or (what in _SETTINGS and val in _SETTINGS[what]) or (what == "accent" and val in board.ACCENTS))


def _anki_theme():
    """Anki's own theme as Look's three: "auto" (follow the system), "light", "dark"."""
    try:
        from aqt.theme import Theme
        return {Theme.LIGHT: "light", Theme.DARK: "dark"}.get(mw.pm.theme(), "auto")
    except Exception:
        return "auto"


def set_theme(val):
    """Look's Theme is Anki's own (the whole app, not the board alone): set as Anki's Preferences set it, and the
    board follows Anki. The pages are drawn again by on_theme; the window opens again in its new colours."""
    from aqt.qt import QTimer
    from aqt.theme import Theme
    th = {"auto": Theme.FOLLOW_SYSTEM, "light": Theme.LIGHT, "dark": Theme.DARK}[val]
    if app.cfg().get("theme", "auto") != "auto":
        _settings({"theme": "auto"})
    mw.pm.set_theme(th)
    mw.set_theme(th)
    QTimer.singleShot(500, open_look)


def on_theme(*_a):
    """Anki's theme changed. Anki flips a class on the pages that are up, it doesn't build them again: what was
    drawn for the other theme (the board, a background's picture, the pills, the chips) would stay as it was."""
    from aqt.qt import QTimer

    def go():
        try:
            st = getattr(mw, "state", "")
            if st == "deckBrowser":
                mw.deckBrowser.refresh()
            elif st == "overview":
                mw.overview.refresh()
            apply()
        except Exception:
            oops()
    QTimer.singleShot(60, go)


def _settings(changed):
    """One of Settings' own (Theme, Accent, Quiet review, its answers): saved as Settings saves it."""
    import sys
    sys.modules[__package__]._apply_settings(changed)


def on_look(parts):
    """One click in the Look window."""
    what, val = parts[2], parts[3]
    if what == "photo":
        return pick_photo()
    if what == "theme":
        return set_theme(val)
    if what == "detail":  # 3.11.5: whether the deck list offers Detail at all
        c = app.cfg()
        c["deck_pill"] = val == "1"
        app.save_cfg(c)
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()
        return
    if what == "counts":  # 3.11.5: here from Settings › Study, with the Decks screen's other two
        c = app.cfg()
        c["deck_counts"] = val == "1"
        app.save_cfg(c)
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()
        return
    if what == "heatby":
        from . import heat_flow
        return heat_flow.set_by(val)
    if what == "heat":  # 3.11.5: the heat map's panel, under the deck list
        from . import heat_flow
        heat_flow.set_on(val == "1")
        return open_look()  # what it holds changed: its own choice under it
    if what in ("accent", "quiet", "answers"):
        _settings({"accent": {"accent": val}, "quiet": {"quiet": val == "1"}, "answers": {"quiet_answers": val}}[what])
        if what != "answers":
            open_look()  # its own colours, or what it holds, changed
        return
    c = app.cfg()
    again = False
    if what == "bg":
        c["backdrop"] = "" if val == "none" else val
    elif what == "hue":  # the colour of the look that's on
        worn = looks.at(c)
        if not worn or val not in [x[0] for x in looks.COLOURS[worn]]:
            return
        kept = c.get("backdrop_hue")
        c["backdrop_hue"] = dict(kept if isinstance(kept, dict) else {}, **{worn: val})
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
        kinds = backdrop.vary(c)
        c["backdrop_vary"] = [k for k in backdrop.VARY if (k in kinds) != (k == val)]
        new_session()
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
            tooltip(t("That file can’t be used as a background."))
            return
        os.makedirs(_dir(), exist_ok=True)
        name = "photo-%d.%s" % (int(time.time() * 1000), path.rpartition(".")[2].lower())
        if not store.copy_in(path, os.path.join(_dir(), name)):
            tooltip(t("That file can’t be used as a background."))
            return
    except OSError:
        oops()
        tooltip(t("That file can’t be used as a background."))
        return
    c = app.cfg()
    c["backdrop_photos"] = backdrop.photos(c) + [name]
    c["backdrop_photo"], c["backdrop"] = name, "photo"
    app.save_cfg(c)
    apply()
    open_look()
