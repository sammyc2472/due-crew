"""Tools › Out loud."""
from aqt import gui_hooks, mw
from aqt.qt import QAction, QActionGroup, QKeySequence, QMenu
from aqt.utils import askUser, tooltip

from . import teach, voice_setup

VOICES = (("af_heart", "Heart"), ("af_bella", "Bella"), ("am_michael", "Michael"))
SPEEDS = ((0.85, "Slower"), (1.0, "Normal speed"), (1.2, "Faster"), (1.4, "Fastest"))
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
    conf = _conf()
    _now["session"] = Session(conf.get("voice") or VOICES[0][0], conf.get("speed") or 1.0, bool(conf.get("you_grade")), bool(conf.get("hide")),
                              conf.get("pace") or 8, _ended,
                              lambda on: _keep(hide=on), lambda pace: _keep(pace=pace))
    _now["start"].setText("Stop")


def _ended():
    _now["session"] = None
    _now["start"].setText("Start")


def _voice(**new):
    _keep(**new)
    if _now["session"]:
        _now["session"].sound(**new)


def _teach():
    s, r = _now["session"], mw.reviewer
    word = r.web.selectedText().strip() if mw.state == "review" and r and r.web else ""
    if s:
        s.hold()
    teach.Teach(mw, word if len(word.split()) == 1 else "", s.try_word if s and s.up else None,
                lambda words: s and s.teach(words)).exec()
    if s:
        s.let_go()


def _you_grade(on):
    _keep(you_grade=on)
    if _now["session"]:
        _now["session"].you_grade = on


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
    group = QActionGroup(m)
    for key, name in VOICES:
        a = QAction(name, m, checkable=True)
        a.setChecked((_conf().get("voice") or VOICES[0][0]) == key)
        a.triggered.connect(lambda _=False, key=key: _voice(voice=key))
        group.addAction(a)
        m.addAction(a)
    m.addSeparator()
    paces = QActionGroup(m)
    for speed, name in SPEEDS:
        a = QAction(name, m, checkable=True)
        a.setChecked((_conf().get("speed") or 1.0) == speed)
        a.triggered.connect(lambda _=False, speed=speed: _voice(speed=speed))
        paces.addAction(a)
        m.addAction(a)
    m.addSeparator()
    word = QAction("Teach Pip a word…", m)
    word.triggered.connect(lambda _=False: _teach())
    m.addAction(word)
    grade = QAction("I’ll grade", m, checkable=True)
    grade.setChecked(bool(_conf().get("you_grade")))
    grade.triggered.connect(_you_grade)
    m.addAction(grade)
    m.addSeparator()
    gone = QAction("Remove Pip’s voice", m)
    gone.triggered.connect(lambda _=False: _remove())
    m.addAction(gone)
    mw.form.menuTools.addMenu(m)
    gui_hooks.profile_will_close.append(lambda: _now["session"] and _now["session"].end())
