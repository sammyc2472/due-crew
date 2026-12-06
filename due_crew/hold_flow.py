"""3.11.3, Hold for a card's actions: the glue (hold_keys.py says what it is).

One watcher on the application's events, there only while the switch is on (`hold_keys`, off by default).
It does nothing but on the review screen, with Anki's window in front and no box being typed in: Ctrl
(Command) pressed alone and held HOLD_MS shows the window; anything else at all (another key, a click
elsewhere, the key let go, Anki losing the front) takes it away. A shortcut's quick press never shows it.
The key is known two ways: by its press and release as Qt hands them on, and, since a Mac doesn't always
hand a modifier pressed alone to a page that has the keys, by asking the keyboard itself a few times a
second while a card is up (`_look`: nothing but that one question, and only on the review screen).
Main thread; no requests."""

from aqt import mw

from . import hold_keys
from .app import cfg, client
from .errs import oops


class _Run:
    watch = None      # the event filter, while the switch is on
    pane = None       # ui.hold_pane.HoldPane, while it shows
    timer = None
    look = None       # the timer that asks the keyboard, while a card is up
    since = None      # when the keyboard first said "the key alone", by that asking
    spoiled = False   # another key went down while it was held: a shortcut, never the window


def wanted():
    return bool(cfg().get("hold_keys", False))


def _typing():
    from aqt.qt import QApplication, QLineEdit, QPlainTextEdit, QTextEdit
    w = QApplication.focusWidget()
    return isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit))


def _may():
    try:
        return wanted() and mw.state == "review" and mw.isActiveWindow() and getattr(mw.reviewer, "card", None) is not None and not _typing()
    except Exception:
        return False


def hide():
    if _Run.timer is not None:
        _Run.timer.stop()
    pane, _Run.pane = _Run.pane, None
    if pane is not None:
        try:
            pane.hide()
            pane.deleteLater()
        except Exception:
            pass


def show():
    """The window, now (the key was held long enough, and nothing else happened since)."""
    if not _may() or _Run.pane is not None:
        return
    try:
        from anki.utils import is_mac
    except Exception:
        is_mac = False
    try:
        from .ui.hold_pane import HoldPane
        fifteen = None
        if client().signed_in and cfg().get("fifteen", True):
            from . import rooms
            fifteen = "on" if rooms.my_room() else "start"
        _Run.pane = HoldPane(mw, hold_keys.tiles(mac=is_mac, crew=bool(client().signed_in), fifteen=fifteen), run)
        _Run.pane.open()
    except Exception:
        oops()


def run(tile):
    """A tile, pressed: the action itself, as Anki (or Due Crew) does it. One that this Anki doesn't have is nothing."""
    hide()
    _Run.spoiled = True  # the key is still down: not again till it's let go
    what = str(tile.get("run") or "")
    try:
        if what.startswith("mw."):
            fn = getattr(mw, what[3:], None)
        elif what.startswith("reviewer."):
            fn = getattr(mw.reviewer, what[9:], None)
        elif what.startswith("flag:"):
            fn = mw.reviewer.set_flag_func(int(what[5:])) if hasattr(mw.reviewer, "set_flag_func") else None
        elif what == "dc.ask":
            from . import cards
            fn = cards.ask
        elif what == "dc.fifteen":
            from . import rooms
            fn = lambda: rooms.on_message("roomcard" if rooms.my_room() else "room15", ["duecrew", "room"])  # noqa: E731
        elif what == "dc.tip":
            from . import cards
            fn = cards.hook_edit
        else:
            fn = None
        if callable(fn) and mw.state == "review":
            fn()
    except Exception:
        oops()


LOOK_MS = 120


def _look():
    """The keyboard itself: Ctrl (Command) down and nothing else, long enough, shows the window; let go,
    it goes (only if this asking is what showed it: a press Qt handed on is ended by its own release)."""
    try:
        import time
        from aqt.qt import QApplication, Qt
        mods = QApplication.queryKeyboardModifiers()
        alone = mods == Qt.KeyboardModifier.ControlModifier
        if alone and not _Run.spoiled and _may():
            now = time.monotonic()
            if _Run.since is None:
                _Run.since = now
            elif (now - _Run.since) * 1000 >= hold_keys.HOLD_MS and _Run.pane is None:
                show()
        else:
            if _Run.since is not None:
                _Run.since = None
                hide()
            if not (mods & Qt.KeyboardModifier.ControlModifier):
                _Run.spoiled = False
    except Exception:
        oops()


def _looking(on):
    from aqt.qt import QTimer
    if on and _Run.look is None:
        _Run.look = QTimer(mw)
        _Run.look.setInterval(LOOK_MS)
        _Run.look.timeout.connect(_look)
    if _Run.look is not None:
        if on and not _Run.look.isActive():
            _Run.look.start()
        elif not on and _Run.look.isActive():
            _Run.look.stop()
            _Run.since, _Run.spoiled = None, False


def _watcher():
    from aqt.qt import QEvent, QObject, Qt, QTimer

    class Watch(QObject):
        def eventFilter(self, obj, ev):
            kind = ev.type()
            if kind == QEvent.Type.KeyPress:
                alone = ev.key() == Qt.Key.Key_Control and not (ev.modifiers() & ~Qt.KeyboardModifier.ControlModifier)
                if alone and not ev.isAutoRepeat():
                    if _Run.pane is None and _may():
                        if _Run.timer is None:
                            _Run.timer = QTimer(mw)
                            _Run.timer.setSingleShot(True)
                            _Run.timer.timeout.connect(show)
                        _Run.timer.start(hold_keys.HOLD_MS)
                elif not alone:
                    _Run.spoiled = True
                    hide()  # a shortcut, or typing: never the window
            elif kind == QEvent.Type.KeyRelease:
                if ev.key() == Qt.Key.Key_Control and not ev.isAutoRepeat():
                    hide()
            elif kind in (QEvent.Type.ApplicationDeactivate, QEvent.Type.WindowDeactivate):
                hide()
            elif kind == QEvent.Type.MouseButtonPress and _Run.pane is not None:
                try:
                    inside = obj is _Run.pane or _Run.pane.isAncestorOf(obj)
                except Exception:
                    inside = False
                if not inside:
                    _Run.spoiled = True
                    hide()
            return False

    return Watch(mw)


def apply(*_args):
    """The switch as it stands: the watcher is there only while it's on."""
    try:
        from aqt.qt import QApplication
        if wanted() and _Run.watch is None:
            _Run.watch = _watcher()
            QApplication.instance().installEventFilter(_Run.watch)
            _looking(mw.state == "review")
        elif not wanted() and _Run.watch is not None:
            QApplication.instance().removeEventFilter(_Run.watch)
            _Run.watch = None
            _looking(False)
            hide()
    except Exception:
        oops()


def on_state(new, old):
    if _Run.watch is not None:
        _looking(new == "review")
    if new != "review":
        hide()
