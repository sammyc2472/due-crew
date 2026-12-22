"""Tools › Out loud."""
from aqt import gui_hooks, mw
from aqt.qt import QAction, QKeySequence, QMenu
from aqt.utils import askUser, tooltip

from . import teach, voice_setup

_now = {"session": None, "start": None}


def _conf():
    return mw.addonManager.getConfig(__name__) or {}


def _keep(**new):
    mw.addonManager.writeConfig(__name__, {**_conf(), **new})


def toggle():
    from .session import Session
    if _now["session"]:
        _now["session"].end()
        return
    if not mw.col:
        return
    if not voice_setup.ready() and not askUser(
            "Pip needs a voice and ears first: about 850 MB to download, once. After that everything stays on this computer and "
            "works offline.\n\nIt goes in a folder of its own, and Tools › Out loud › Remove Pip’s voice takes it away. "
            "Download it now?", title="Out loud"):
        return
    _now["session"] = Session(_conf(), _keep, _ended, _teach)
    _now["start"].setText("Stop")


def _ended():
    _now["session"] = None
    _now["start"].setText("Start")


def _teach():
    s, r = _now["session"], mw.reviewer
    word = r.web.selectedText().strip() if mw.state == "review" and r and r.web else ""
    if s:
        s.hold()
    teach.Teach(mw, word if len(word.split()) == 1 else "", s.try_word if s and s.up else None,
                lambda words: s and s.teach(words)).exec()
    if s:
        s.let_go()


def _remove():
    if _now["session"]:
        _now["session"].end()
    voice_setup.remove()
    tooltip("Pip’s voice is gone from this computer.")


def set_up():
    m = QMenu("Out loud", mw)
    start = _now["start"] = QAction("Start", mw)
    start.setShortcut(QKeySequence("Meta+Alt+A"))      # Control-Option-A on a Mac
    start.triggered.connect(lambda _=False: toggle())
    m.addAction(start)
    m.addSeparator()
    word = QAction("Teach Pip a word…", m)
    word.triggered.connect(lambda _=False: _teach())
    m.addAction(word)
    gone = QAction("Remove Pip’s voice", m)
    gone.triggered.connect(lambda _=False: _remove())
    m.addAction(gone)
    mw.form.menuTools.addMenu(m)
    gui_hooks.profile_will_close.append(lambda: _now["session"] and _now["session"].end())
