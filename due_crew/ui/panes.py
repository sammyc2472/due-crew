"""3.11.1, panels inside Anki's own window: who is studying, an ask, a conversation.

A window of its own takes a full-screen Anki out of its screen (macOS gives it a space, the review goes),
and a native menu isn't ours to draw. A pane is a child of Anki's window: it sits under the top bar at the
chip's end, in the board's look, and nothing leaves the screen. One at a time (`swap`); Esc or × closes it
and the keys go back to the card. Typing in one never reaches Anki's shortcuts (`Line`)."""

from aqt.qt import (QEvent, QFrame, QGridLayout, QHBoxLayout, QIcon, QLabel, QLineEdit, QPoint, QPushButton,
                    QScrollArea, QSize, Qt, QVBoxLayout, QWidget, pyqtSignal)

from . import _svg_pixmap, note, role, styled, title, tone
from ..words import t as _t, tn as _tn

WIDTH = 340


class _Now:
    """The pane that's open, if any."""
    pane = None


def swap(pane):
    """Open this pane in the place of whichever is open."""
    close()
    _Now.pane = pane
    pane.finished.connect(lambda p=pane: _gone(p))
    pane.open()
    return pane


def _gone(pane):
    if _Now.pane is pane:
        _Now.pane = None


def close():
    pane, _Now.pane = _Now.pane, None
    if pane is not None:
        try:
            pane.close()
        except Exception:
            pass


def current():
    return _Now.pane


class Line(QLineEdit):
    """A box whose every key is its own: Anki's review shortcuts (1-4, Space, Enter) never fire while
    I'm typing in it."""

    def event(self, ev):
        if ev.type() == QEvent.Type.ShortcutOverride and ev.key() != Qt.Key.Key_Escape:
            ev.accept()
            return True
        return super().event(ev)


def face(svg, size):
    """A Pip (an SVG of ours) as a label, or None where there's none to draw."""
    pix = _svg_pixmap(svg, size, size) if svg else None
    if pix is None:
        return None
    label = QLabel()
    label.setFixedSize(size, size)
    label.setPixmap(pix)
    return label


class Pane(QFrame):
    """A card of ours inside `host` (Anki's window; None: on its own, for the render check)."""

    finished = pyqtSignal()

    def __init__(self, host=None, side="right", tall=0):
        super().__init__(host)
        self._host, self._side, self._tall, self._done = host, side, tall, False
        self.setObjectName("dcPane")
        styled(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(self.styleSheet() + f" QFrame#dcPane {{ background: {tone('bg')}; "
                           f"border: 1px solid {tone('line')}; border-radius: 12px; }}")
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.root = QVBoxLayout(self)
        self.top = QHBoxLayout()
        self.root.addLayout(self.top)
        if host is not None:
            host.installEventFilter(self)

    def head(self, *widgets):
        """The top row: what the pane is, and × at its end."""
        for w in widgets:
            if w is None:
                continue
            self.top.addWidget(w)
        self.top.addStretch(1)
        x = QPushButton("×")
        x.setFlat(True)
        x.setAccessibleName(_t("Close"))
        x.setToolTip(_t("Close"))
        x.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        x.clicked.connect(self.close)
        self.top.addWidget(x)
        self.x = x

    def place(self):
        """Under the top bar, at the chip's end, as tall as its words (or `tall`), inside the window."""
        want = max(self._tall, self.sizeHint().height(), self.layout().totalHeightForWidth(WIDTH) if self.layout().hasHeightForWidth() else 0)
        host = self._host
        if host is None:
            self.resize(WIDTH, want)
            return
        top = 8
        try:
            bar = host.toolbar.web
            if bar.isVisible():
                top = bar.mapTo(host, QPoint(0, bar.height())).y() + 6
        except Exception:
            pass
        w = min(WIDTH, host.width() - 24)
        h = max(80, min(want, host.height() - top - 70))
        self.setGeometry(12 if self._side == "left" else host.width() - w - 12, top, w, h)

    def open(self):
        self.place()
        self.show()
        self.raise_()
        self.place()

    def eventFilter(self, obj, ev):
        if obj is self._host and ev.type() == QEvent.Type.Resize and not self._done:
            self.place()
        return False

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close()
        ev.accept()  # a pane's keys are its own: nothing falls through to the card

    def closeEvent(self, ev):
        if not self._done:
            self._done = True
            if self._host is not None:
                try:
                    self._host.removeEventFilter(self)
                    self._host.web.setFocus()  # the keys go back to the card
                except Exception:
                    pass
            self.finished.emit()
            if self._host is not None:
                self.deleteLater()
        super().closeEvent(ev)


class WhoPane(Pane):
    """Who is studying now. people: [(uid, name, how many new, their Pip's SVG or None)]; pick(uid)."""

    def __init__(self, host, people, pick, side="right"):
        super().__init__(host, side)
        self.head(role(QLabel(_tn("{n} studying", "{n} studying", len(people))), "head"))
        self.rows = []
        for uid, name, new, svg in people:
            row = QPushButton(str(name) + ("   " + _tn("{n} new", "{n} new", new) if new else ""))
            row.setFlat(True)
            row.setStyleSheet(f"text-align: left; color: {tone('ink')};")
            pix = _svg_pixmap(svg, 30, 30) if svg else None
            if pix is not None:
                row.setIcon(QIcon(pix))
                row.setIconSize(QSize(30, 30))
            row.clicked.connect(lambda _=False, u=uid: (self.close(), pick(u)))
            self.root.addWidget(row)
            self.rows.append(row)


class AskPane(Pane):
    """An ask about the card up now: to everyone with it, or to one person. people: [(uid, name, knows it)];
    pip(uid): their Pip's SVG or None; then(my line, uid or "") on Ask."""

    def __init__(self, host, people, to="", q="", lead="", then=None, pip=None, side="right"):
        super().__init__(host, side)
        self._then, self._lead, self.to = then, lead, str(to or "")
        self._names = {str(u): str(n) for u, n, _k in people}
        self.head(title(_t("Ask about this card")))
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        self.chips = {}
        cells = [("", _t("Everyone"), None)] + [(str(u), str(n), pip(u) if pip else None) for u, n, _k in people]
        for i, (uid, name, svg) in enumerate(cells):
            chip = QPushButton(name)
            chip.setCheckable(True)
            chip.setAutoExclusive(True)
            pix = _svg_pixmap(svg, 22, 22) if svg else None
            if pix is not None:
                chip.setIcon(QIcon(pix))
                chip.setIconSize(QSize(22, 22))
            chip.setStyleSheet(f"QPushButton:checked {{ border: 2px solid {tone('accent')}; background: {tone('you-bg')}; }}")
            chip.clicked.connect(lambda _=False, u=uid: self._pick(u))
            grid.addWidget(chip, i // 3, i % 3)
            self.chips[uid] = chip
        if len(cells) > 9:  # a big crew: the names scroll, the pane stays small
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
            area.setWidget(grid_host)
            area.setFixedHeight(126)
            self.root.addWidget(area)
        else:
            self.root.addWidget(grid_host)
        self.text = Line()
        self.text.setMaxLength(80)
        self.text.setText(str(q or ""))
        self.text.setPlaceholderText(_t("One line, optional."))
        self.text.returnPressed.connect(self._go)
        self.root.addWidget(self.text)
        self.why = note(QLabel(""))
        self.why.setTextFormat(Qt.TextFormat.PlainText)
        self.root.addWidget(self.why)
        row = QHBoxLayout()
        row.addStretch(1)
        self.ask_btn = QPushButton(_t("Ask"))
        self.ask_btn.setProperty("dc", "go")
        self.ask_btn.clicked.connect(self._go)
        row.addWidget(self.ask_btn)
        self.root.addLayout(row)
        self._pick(self.to if self.to in self.chips else "")

    def _pick(self, uid):
        self.to = uid
        self.chips[uid].setChecked(True)
        self.why.setText(_t("Only {name} sees this.", name=self._names[uid]) if uid
                         else (_t("Goes to everyone in your crew who has this card.") + self._lead).strip())

    def open(self):
        super().open()
        self.text.setFocus()

    def _go(self):
        q, to, then = self.text.text().strip(), self.to, self._then
        self.close()
        if then is not None:
            then(q, to)
