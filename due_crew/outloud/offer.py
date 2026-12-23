"""The way in to Out loud: what it is, the download when it's asked for, start and stop. Main thread but for the download.

The window is board/outloud.py's; its presses come back as duecrew:outloud:<what>. Before the download is asked for, all
there is of Out loud is a line on the board (once), a row in Settings › Study and an entry in Tools › Due Crew."""
import sys
import threading
import time

from aqt import mw
from aqt.qt import QTimer
from aqt.utils import tooltip

from .. import app, board, errs, sheets
from ..errs import oops
from ..words import t as _t
from . import voice_setup

KEY = "Meta+Alt+A" if sys.platform == "darwin" else "Ctrl+Alt+A"       # Control-Option-A on a Mac
KEYS = "⌃⌥A" if sys.platform == "darwin" else "Ctrl+Alt+A"
CONF = "outloud"           # this computer's: voice, speed, you_grade, hide, pace, at, told
_now = {"session": None, "install": None, "done": 0, "mb": 0, "last": False, "error": "", "began": None, "news": False}


def conf():
    return dict(app.cfg().get(CONF) or {})


def keep(**new):
    c = app.cfg()
    c[CONF] = {**(c.get(CONF) or {}), **new}
    app.save_cfg(c)


# ---- what to draw

def state():
    return "working" if _now["install"] else "failed" if _now["error"] else "ready" if voice_setup.ready() else "offer"


def row_view():
    """For Settings' row and the board's line."""
    s = state()
    return {"state": s, "done": _now["done"], "mb": _now["mb"] or voice_setup.size(), "keys": KEYS,
            "tell": s == "offer" and not conf().get("told")}


def _left():
    """Minutes to go at the pace so far, or None till that's worth saying."""
    if not _now["began"]:
        return None
    at, had = _now["began"]
    since, got = time.monotonic() - at, _now["done"] - had
    return None if since < 4 or got < 5 else max(1, round((_now["mb"] - _now["done"]) * since / got / 60 + 0.4))


def view():
    from . import pip_art
    free = voice_setup.free()
    need = voice_setup.DISK_MB / 1000
    return {**row_view(), "disk": f"{need:.1f}", "free": "" if free is None else f"{free:.1f}", "tight": free is not None and free < need,
            "left": _left(), "last": _now["last"], "error": _now["error"], "pip": pip_art.art("listen"), "parts": voice_setup.parts(),
            "sample": f"/_addons/{__name__.split('.')[0]}/outloud/sample.ogg"}


def see():
    """The window, over the Decks screen."""
    if app.board_up():
        _now["news"] = False
        app.board_eval(board.outloud_js(view()))
    elif mw.state != "deckBrowser":
        mw.moveToState("deckBrowser")
        QTimer.singleShot(700, lambda: see() if app.board_up() else None)


def _redraw():
    """The window and Settings' row as they are now, where they're open."""
    r = row_view()
    app.board_eval(board.outloud_set_js(view()))
    app.board_eval(board.outloud_row_js(r))


# ---- the board's presses, and the menu's

def on_message(parts):
    what = parts[2] if len(parts) > 2 else ""
    if what in ("see", "told", "later"):
        if not conf().get("told"):
            keep(told=True)       # met once: the line doesn't come back, Settings and Tools have it
            _swap()
        if what == "see":
            see()
    elif what == "get":
        get()
    elif what == "stop":
        if _now["install"]:
            _now["install"].stop()
            tooltip(_t("Stopped. What came down is kept for next time."))
    elif what == "start":
        toggle()
    elif what == "remove":
        ask_remove()


def _swap():
    sys.modules[__package__.rsplit(".", 1)[0]]._swap(app.cfg())


def get():
    """The download, when it's been asked for: nothing else ever starts it."""
    if _now["install"] or voice_setup.ready():
        _redraw()
        return
    said = [0.0]

    def tell(done, mb, last):
        if time.monotonic() - said[0] < 0.5 and not last:
            return
        said[0] = time.monotonic()
        mw.taskman.run_on_main(lambda: _moved(job, done, mb, last))

    job = voice_setup.Install(tell)
    _now.update(install=job, done=0, mb=job.mb, last=False, error="", began=None)
    _redraw()

    def run():
        why = ""
        try:
            job.run()
        except voice_setup.Stopped:
            why = None
        except Exception as e:   # noqa: BLE001 - said in the window
            if not isinstance(e, RuntimeError):
                oops()
            why = str(e) or type(e).__name__
        mw.taskman.run_on_main(lambda: _over(job, why))
    threading.Thread(target=run, daemon=True).start()


def _moved(job, done, mb, last):
    if _now["install"] is not job:
        return
    # The clock starts once it's really coming down: what was here already isn't its pace.
    if _now["began"] is None or done - _now["done"] > 60:
        _now["began"] = (time.monotonic(), done)
    _now.update(done=done, mb=mb, last=last)
    _redraw()


def _over(job, why):
    if _now["install"] is not job:
        return
    _now.update(install=None, last=False, error=why or "")
    if why is None:
        _redraw()
        return
    if why:
        errs.count("req:outloud")
    if app.board_up():
        see()
    else:
        _now["news"] = True       # studying: said in a line, and the window waits for the Decks screen
        tooltip(_t("Out loud didn’t finish downloading. The Decks screen has more.") if why else
                _t("Pip’s ready. {keys} starts Out loud.", keys=KEYS), period=6000)


def on_state(new, _old):
    """state_did_change: news that came while studying is there on the Decks screen."""
    if new == "deckBrowser" and _now["news"]:
        QTimer.singleShot(900, lambda: see() if _now["news"] and app.board_up() else None)


def ask_remove():
    sheets.confirm(_t("Remove Out loud?"), _t("This frees about {disk} GB. What you taught Pip stays. You can download it again any time.",
                                             disk=f"{voice_setup.DISK_MB / 1000:.1f}"), _t("Remove"), _remove)


def _remove():
    end()

    def done():
        _now.update(error="", done=0)
        _swap()
        tooltip(_t("Out loud is gone from this computer."))

    def run():
        time.sleep(1.2)         # the helper lets go of its files
        voice_setup.remove()
        mw.taskman.run_on_main(done)
    threading.Thread(target=run, daemon=True).start()


# ---- a session

def toggle():
    """The key, Tools › Due Crew › Out loud, and Start: starts or stops it; the window when it isn't here yet."""
    if _now["session"]:
        end()
        return
    if not mw.col:
        return
    if not voice_setup.ready() or _now["install"]:
        see()
        return
    from .session import Session
    _now["session"] = Session(conf(), keep, _ended, teach)
    errs.used("outloud")


def end(*_args):
    if _now["session"]:
        _now["session"].end()


def on():
    return _now["session"] is not None


def _ended():
    _now["session"] = None


def teach():
    from . import teach as T
    s, r = _now["session"], mw.reviewer
    word = r.web.selectedText().strip() if mw.state == "review" and r and r.web else ""
    if s:
        s.hold()
    T.Teach(mw, word if len(word.split()) == 1 else "", s.try_word if s and s.up else None, lambda words: s and s.teach(words)).exec()
    if s:
        s.let_go()

