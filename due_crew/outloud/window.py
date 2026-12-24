"""Pip's little window: whose turn it is, what the person said, and every option.

Over Anki it is part of Anki's own window, so a full-screen Anki stays in its screen, and it never repeats the card behind it.
When another app is in front it floats over that one, and then it does show the question and the grades, since the card can't be
seen. It is dragged by its top, and opens where it was left.
"""
from aqt import mw
from aqt.qt import (QApplication, QButtonGroup, QByteArray, QColor, QEvent, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QIcon, QLabel, QPainter,
                    QPixmap, QPoint, QPushButton, Qt, QTimer, QVBoxLayout, QWidget)
from aqt.theme import theme_manager

from . import pip_art

try:
    from PyQt6.QtSvg import QSvgRenderer
except ImportError:
    QSvgRenderer = None

PICK = 26      # how tall a choice is
WIDTH, SHADE = 318, 14       # and the room around it for its shadow
VOICES = (("af_heart", "Heart"), ("af_bella", "Bella"), ("am_michael", "Michael"))
SPEEDS = ((0.85, "Slow"), (1.0, "Normal"), (1.2, "Fast"), (1.4, "Faster"))
WAYS = (("both", "Both"), ("hear", "Just hear"), ("see", "Just see"))
WAYS_SAY = ("Pip reads the card, and it’s on the screen.", "Pip reads the card. It’s covered till you answer.",
            "You read the card and say the answer. Pip speaks up only when you miss it.")
GRADES = ("Again", "Hard", "Good", "Easy")
LIGHT = dict(back="#ffffff", line="#d5dcd2", ink="#17261e", soft="#55635a", sel="#e3edd4", well="#f4f6f1", hot="#c2461f", ok="#2e7d32")
DARK = dict(back="#2a322d", line="#47524b", ink="#f1f6ee", soft="#b2beb5", sel="#43584b", well="#232a26", hot="#ffab8d", ok="#5fae63")
_ICONS = {"pause": '<rect x="5" y="4" width="3.6" height="12" rx="1.2"/><rect x="11.4" y="4" width="3.6" height="12" rx="1.2"/>',
          "go": '<path d="M6 4.300v11.4a1 1 0 0 0 1.5.8l9-5.700a1 1 0 0 0 0-1.600l-9-5.700A1 1 0 0 0 6 4.300z"/>',
          "more": '<circle cx="4" cy="10" r="1.900"/><circle cx="10" cy="10" r="1.900"/><circle cx="16" cy="10" r="1.900"/>'}
# On Anki's own bottom bar: the grade being given, pressed.
_PRESS = """(() => { let s = document.getElementById("out-loud-grade"); if (!s) { s = document.createElement("style"); s.id = "out-loud-grade";
document.head.append(s); } const g = %d; s.textContent = g ? `#middle button[data-ease="${g}"] { background: var(--fg, #111) !important;
color: var(--canvas, #fff) !important; border-color: var(--fg, #111) !important; }` : ""; })()"""


def _drawn(svg, w, h, ratio):
    pix = QPixmap(int(w * ratio), int(h * ratio))
    pix.fill(Qt.GlobalColor.transparent)
    if QSvgRenderer:
        p = QPainter(pix)
        QSvgRenderer(QByteArray(svg.encode())).render(p)
        p.end()
    pix.setDevicePixelRatio(ratio)
    return pix


class Wave(QWidget):
    """Five bars that move while it waits to hear something."""
    HIGH = ((6, 20, 12, 22, 9), (14, 9, 21, 7, 17), (21, 14, 7, 16, 6), (10, 22, 16, 9, 20))

    def __init__(self):
        super().__init__()
        self.setFixedSize(30, 24)
        self.at, self.color = 0, QColor("#c2461f")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._move)

    def _move(self):
        self.at += 1
        self.update()

    def showEvent(self, _e):
        self.timer.start(110)

    def hideEvent(self, _e):
        self.timer.stop()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.color)
        for i, h in enumerate(self.HIGH[self.at % len(self.HIGH)]):
            p.drawRoundedRect(i * 6, (24 - h) // 2, 4, h, 2, 2)
        p.end()


class Pick(QFrame):
    """A few choices in a row, one of them on."""

    def __init__(self, choices, now, act, say=()):
        super().__init__()
        self.setObjectName("pick")
        self.setFixedHeight(PICK + 8)       # its line, and 3 round the one that's on: a layout leaves the line out
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(0)
        self.group = QButtonGroup(self)
        self.keys = [k for k, _ in choices]
        for i, (key, name) in enumerate(choices):
            b = _button(name, "choice")
            b.setFixedHeight(PICK)
            if say:
                b.setToolTip(say[i])
            b.setCheckable(True)
            b.setChecked(key == now)
            self.group.addButton(b, i)
            row.addWidget(b, 1)
        self.group.idClicked.connect(lambda i: act(self.keys[i]))

    def set(self, key):
        self.group.button(self.keys.index(key)).setChecked(True)


def _button(words, name):
    b = QPushButton(words)
    b.setObjectName(name)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)        # space and 1 to 4 stay Anki's
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)      # a Mac's own button has a margin that ours doesn't draw
    return b


class Window(QWidget):
    def __init__(self, conf, acts):
        """`conf`: way (session.way), voice, speed, you_grade, at (how far its corner is from Anki's). `acts`: what each option does:
        pause(), stop(), way(name), voice(name), speed(x), you_grade(on), log(on), save_log(), forget_log(), teach(), reply(words), grade(n), at(place)."""
        super().__init__(mw)
        self.acts, self.place = acts, conf.get("at") or [22, 78]
        self.out = None              # where it was dragged to over other apps
        self.pose, self.title, self.said, self.line, self.asked = "ask", "", "", "", ""
        self.on_card = self.paused = self.floating = self.dark = False
        self.grade, self.grip, self.pressed = 0, None, 0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        if hasattr(Qt.WidgetAttribute, "WA_MacAlwaysShowToolWindow"):
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.box = QFrame()
        self.box.setObjectName("box")
        self.box.setFixedWidth(WIDTH)
        shade = QGraphicsDropShadowEffect(self)
        shade.setBlurRadius(26)
        shade.setOffset(0, 5)
        shade.setColor(QColor(0, 0, 0, 90))
        self.box.setGraphicsEffect(shade)
        around = QVBoxLayout(self)
        around.setContentsMargins(SHADE, SHADE, SHADE, SHADE)
        around.addWidget(self.box)
        page = QVBoxLayout(self.box)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self._top())
        page.addWidget(self._row())
        page.addWidget(self._options(conf))
        mw.installEventFilter(self)
        self.timer = QTimer(self)          # a glance at another app shouldn't make it jump
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._follow)
        QApplication.instance().applicationStateChanged.connect(self._moved_on)
        self.dress()
        self._settle()
        self.show()
        self.raise_()

    def end(self):
        QApplication.instance().applicationStateChanged.disconnect(self._moved_on)
        mw.removeEventFilter(self)
        self.timer.stop()
        self._press(0)
        self.hide()
        self.deleteLater()

    # ---- its parts

    def _top(self):
        top = self.top = QWidget()
        top.setCursor(Qt.CursorShape.OpenHandCursor)
        row = QHBoxLayout(top)
        row.setContentsMargins(14, 10, 10, 10)
        row.setSpacing(11)
        self.pip, self.wave, self.main, self.small = QLabel(), Wave(), QLabel(), QLabel()
        self.pip.setFixedSize(48, 57)
        self.main.setObjectName("main")
        self.small.setObjectName("small")
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addStretch(1)
        for label in (self.main, self.small):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            words.addWidget(label)
        words.addStretch(1)
        self.pause, self.more = _button("", "icon"), _button("", "icon")
        self.more.setCheckable(True)
        self.more.setToolTip("Options")
        self.pause.clicked.connect(lambda _=False: self.acts["pause"]())
        self.more.toggled.connect(self._open)
        row.addWidget(self.pip)
        row.addWidget(self.wave)
        row.addLayout(words, 1)
        row.addWidget(self.pause)
        row.addSpacing(-7)
        row.addWidget(self.more)
        return top

    def _row(self):
        """Yes and No to what Pip asked, or the grades when the card can't be seen."""
        self.answers = QWidget()
        row = QHBoxLayout(self.answers)
        row.setContentsMargins(14, 0, 14, 13)
        row.setSpacing(6)
        self.yes = [_button(w, "answer") for w in ("Yes", "No")]
        self.grades = [_button(w, "answer") for w in GRADES]
        for b, words in zip(self.yes, ("yes", "no")):
            b.clicked.connect(lambda _=False, words=words: self.acts["reply"](words))
        for i, b in enumerate(self.grades):
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, g=i + 1: self.acts["grade"](g))
        for b in self.yes + self.grades:
            row.addWidget(b, 1)
        return self.answers

    def _options(self, conf):
        self.options = QFrame()
        self.options.setObjectName("options")
        page = QVBoxLayout(self.options)
        page.setContentsMargins(14, 13, 14, 12)       # the line above is one of the 13
        page.setSpacing(10)
        self.card = Pick(WAYS, conf.get("way") or "both", self.acts["way"], WAYS_SAY)
        for name, pick in (("Card", self.card), ("Voice", Pick(VOICES, conf.get("voice") or VOICES[0][0], self.acts["voice"])),
                           ("Speed", Pick(SPEEDS, conf.get("speed") or 1.0, self.acts["speed"]))):
            row, label = QHBoxLayout(), QLabel(name)
            label.setObjectName("small")
            label.setFixedSize(48, PICK + 8)
            row.setSpacing(6)
            row.addWidget(label)
            row.addWidget(pick, 1)
            page.addLayout(row)
        self.mine = Switch("I’ll grade myself", bool(conf.get("you_grade")), self.acts["you_grade"])
        page.addWidget(self.mine)
        self.logs = Switch("Keep a log, to fix Pip", bool(conf.get("log")), self._log)
        self.logs.setToolTip("Each card, a recording of what you say, what Pip hears and how it goes. It stays on this computer. "
                             "Say “flag that” when Pip gets something wrong.")
        page.addWidget(self.logs)
        self.log_row = QWidget()
        row, save, empty = QHBoxLayout(self.log_row), _button("Save the log…", "link"), _button("Empty it", "link")
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(18)
        save.setToolTip("Makes one file in Downloads, with your cards and your voice in it. Send it to whoever you like.")
        save.clicked.connect(lambda _=False: self.acts["save_log"]())
        empty.clicked.connect(lambda _=False: self.acts["forget_log"]())
        row.addWidget(save)
        row.addWidget(empty)
        row.addStretch(1)
        self.log_row.setVisible(bool(conf.get("log")))
        page.addWidget(self.log_row)
        line = QFrame()
        line.setObjectName("line")
        line.setFixedHeight(1)
        page.addWidget(line)
        foot, teach, stop = QHBoxLayout(), _button("Teach Pip a word…", "link"), _button("Stop", "stop")
        teach.clicked.connect(lambda _=False: self.acts["teach"]())
        stop.clicked.connect(lambda _=False: self.acts["stop"]())
        foot.addWidget(teach)
        foot.addStretch(1)
        foot.addWidget(stop)
        page.addLayout(foot)
        self.options.hide()
        return self.options

    def _log(self, on):
        self.log_row.setVisible(on)
        self.acts["log"](on)
        self._fit()

    def _open(self, on):
        self.options.setVisible(on)
        self._fit()

    # ---- what it shows

    def say(self, pose, title, said=None, grade=0, line="", asked=""):
        """`pose`: talk, listen, ask or cheer. `said`: the person's words. `grade`: the one being given. `line`: what Pip is
        saying, when it isn't on the card, or how a word goes. `asked`: a yes or no it wants."""
        self.pose, self.title, self.grade, self.line, self.asked = pose, title, grade, line, asked
        if said is not None:
            self.said = said
        self.draw()

    def draw(self):
        up = mw.state == "review" and mw.reviewer.card is not None
        shown = up and mw.reviewer.state == "answer"
        small = ""
        big = self.dark and not self.floating        # the words are on the covered card already
        if self.paused:
            main, small = "Paused", "Say go, or press play" if self.pose == "listen" else "Press play to carry on"
        elif self.pose == "talk":
            main = not big and self.line or (self.floating and up and self.on_card) or "Listen…"
        elif self.pose == "listen":
            main, small = (self.asked, self.said) if self.asked else (self.line or ("Listening" if big and self.said else self.said or "Your turn"), "")
        elif self.grade:
            left = sum(mw.col.sched.counts()) if mw.col else 0
            main, small = (self.title, f"{left} left") if big or not self.said else (self.said, f"{self.title}. {left} left")
        else:
            main, small = self.title, self.said
        self.main.setText(_short(main))
        self.small.setText(_short(small))
        self.small.setVisible(bool(small))
        self.wave.setVisible(self.pose == "listen" and not self.paused and not self.said)       # their words sit still
        for b in self.yes:
            b.setVisible(bool(self.asked) and self.pose == "listen")
        rate = self.floating and shown and not self.asked
        for i, b in enumerate(self.grades):
            b.setVisible(bool(rate))
            b.setChecked(self.grade == i + 1)
        self.answers.setVisible(bool(rate or self.asked and self.pose == "listen"))
        self.pause.setVisible(up or self.paused)        # paused, there is always a way on, a card up or not
        self.pause.setIcon(QIcon(self._icon("go" if self.paused else "pause")))
        self.pause.setToolTip("Carry on" if self.paused else "Pause")
        key = (self.pose, theme_manager.night_mode)
        if key != self.drawn:
            self.drawn = key
            self.pip.setPixmap(_drawn(pip_art.art(self.pose, theme_manager.night_mode), 48, 57, self.devicePixelRatioF()))
        self._press(self.grade if shown else 0)
        self._fit()

    drawn = None

    def _press(self, grade):
        if grade != self.pressed and mw.reviewer and mw.reviewer.bottom and mw.state == "review":
            self.pressed = grade
            mw.reviewer.bottom.web.eval(_PRESS % grade)

    def _icon(self, name):
        ink = (DARK if theme_manager.night_mode else LIGHT)["ink"]
        return _drawn(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="{ink}">{_ICONS[name]}</svg>', 18, 18, self.devicePixelRatioF())

    def dress(self):
        """In the theme that is on, and in whatever Pip is wearing now."""
        c = DARK if theme_manager.night_mode else LIGHT
        self.wave.color = QColor(c["hot"])
        self.mine.dress(c)
        self.logs.dress(c)
        self.setStyleSheet(
            "QWidget { background: transparent; } #box { background: %(back)s; border: 1px solid %(line)s; border-radius: 18px; }"
            "QLabel { color: %(ink)s; background: transparent; }"
            "#main { font-size: 15px; font-weight: 600; } #small { font-size: 13px; color: %(soft)s; }"
            "QPushButton { color: %(ink)s; font-size: 13px; margin: 0; }"
            "#icon { background: transparent; border: none; border-radius: 17px; min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px; padding: 0; }"
            "#icon:hover, #icon:checked { background: %(sel)s; }"
            "#answer { background: %(well)s; border: 1px solid %(line)s; border-radius: 9px; min-height: 30px; padding: 0 4px; }"
            "#answer:hover { border-color: %(soft)s; } #answer:checked { background: %(ink)s; color: %(back)s; font-weight: 600; }"
            "#options { background: transparent; border: none; border-top: 1px solid %(line)s; } #line { background: %(line)s; border: none; }"
            "#pick { background: %(well)s; border: 1px solid %(line)s; border-radius: 9px; }"
            "#choice { background: transparent; border: none; border-radius: 6px; padding: 0 2px; }"
            "#choice:checked { background: %(sel)s; font-weight: 600; }"
            "#switch { background: transparent; border: none; } #link, #stop { background: transparent; border: none; min-height: 24px; padding: 0; } #stop { color: %(hot)s; font-weight: 600; }"
            "#link:hover, #stop:hover { text-decoration: underline; }" % c)
        self.more.setIcon(QIcon(self._icon("more")))
        self.drawn = None
        self.draw()

    # ---- where it is

    def _fit(self):
        # The words get what the rest leaves: Qt guesses too tall for a label that wraps.
        room = WIDTH - 24 - 48 - 11 - 41 * self.wave.isVisibleTo(self) - 34 * self.pause.isVisibleTo(self) - 34 - 15
        words = 0
        for label in (self.main, self.small):
            label.ensurePolished()
            size = label.fontMetrics().boundingRect(0, 0, room, 2000, int(Qt.TextFlag.TextWordWrap), label.text() or " ")
            label.setFixedSize(room, size.height() + 1)
            words += (size.height() + 2) * label.isVisibleTo(self)
        self.top.setFixedHeight(20 + max(57, words))
        tall = self.top.height()
        for part in (self.answers, self.options):
            if part.isVisibleTo(self):
                part.ensurePolished()
                part.layout().invalidate()
                edge = part.contentsMargins()       # its line on top, which the layout leaves out
                part.setFixedHeight(part.layout().sizeHint().height() + edge.top() + edge.bottom())
                tall += part.height()
        self.box.setFixedSize(WIDTH, tall)
        self.setFixedSize(WIDTH + 2 * SHADE, tall + 2 * SHADE)
        self._settle()

    def _settle(self):
        """In Anki's window: kept by its distance from the bottom right corner, and always whole."""
        if self.floating:
            return
        x, y = mw.width() - self.width() + SHADE - self.place[0], mw.height() - self.height() + SHADE - self.place[1]
        self.move(max(-SHADE + 6, min(x, mw.width() - self.width() + SHADE - 6)), max(-SHADE + 6, min(y, mw.height() - self.height() + SHADE - 6)))

    def eventFilter(self, thing, event):
        if thing is mw and event.type() == QEvent.Type.Resize:
            self._settle()
        return False

    def _moved_on(self, state):
        self.timer.start(30 if state == Qt.ApplicationState.ApplicationActive else 350)

    def _follow(self):
        self.float(QApplication.applicationState() != Qt.ApplicationState.ApplicationActive)

    def float(self, out):
        """Over whatever app is in front, or back in Anki's window."""
        if out == self.floating:
            return
        here = self.mapToGlobal(QPoint(0, 0))
        self.floating = out
        if out:
            F = Qt.WindowType
            self.setParent(None, F.Tool | F.FramelessWindowHint | F.WindowStaysOnTopHint | F.WindowDoesNotAcceptFocus | F.NoDropShadowWindowHint)
            self.move(self.out or here)
        else:
            self.setParent(mw)
        self.dress()
        self.show()                 # over another app it's on top by its flags, and shows without taking over
        if not out:                 # never raise_() it there: on a Mac that brings all of Anki to the front (Qt's cocoa raise)
            self.raise_()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.top.geometry().translated(SHADE, SHADE).contains(e.position().toPoint()):
            self.grip = e.globalPosition().toPoint() - self.pos()
            self.top.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.grip is None:
            return
        at = e.globalPosition().toPoint() - self.grip
        if self.floating:
            self.out = at
            self.move(at)
            return
        self.place = [mw.width() - at.x() - self.width() + SHADE, mw.height() - at.y() - self.height() + SHADE]
        self._settle()

    def mouseReleaseEvent(self, _e):
        if self.grip is not None and not self.floating:
            self.acts["at"](self.place)
        self.grip = None
        self.top.setCursor(Qt.CursorShape.OpenHandCursor)


class Switch(QPushButton):
    def __init__(self, words, on, act):
        super().__init__(words)
        self.setObjectName("switch")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedHeight(26)
        self.setAttribute(Qt.WidgetAttribute.WA_LayoutUsesWidgetRect)
        self.colors = LIGHT
        self.toggled.connect(act)

    def dress(self, colors):
        self.colors = colors
        self.update()

    def paintEvent(self, _e):
        p, c = QPainter(self), self.colors
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(c["ink"]))
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self.text())
        x, y = self.width() - 36, (self.height() - 22) // 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["ok"] if self.isChecked() else c["line"]))
        p.drawRoundedRect(x, y, 36, 22, 11, 11)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(x + (16 if self.isChecked() else 2), y + 2, 18, 18)
        p.end()


def _short(text, most=130):
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + "…"
