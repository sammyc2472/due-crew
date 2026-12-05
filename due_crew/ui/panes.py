"""3.11.1, a panel inside Anki's own window: the ask about a card.

A window of its own takes a full-screen Anki out of its screen (macOS gives it a space, the review goes),
and a native menu isn't ours to draw. A pane is a child of Anki's window, in the board's look, and nothing
leaves the screen. One at a time (`swap`); Esc or × closes it and the keys go back to the card. Typing in
one never reaches Anki's shortcuts (`Line`).

3.11.3: it moves. Its top bar is a handle: drag it anywhere inside Anki's window, and it opens there next
time (`pos`, `moved`: whoever opens it keeps the place). It never leaves the window: a place is fitted
to the window as it is now, and again when the window is resized."""

from aqt.qt import (QEvent, QFrame, QHBoxLayout, QLabel, QLineEdit, QPoint, QPushButton, QScrollArea, Qt,
                    QVBoxLayout, QWidget, pyqtSignal)

from . import _svg_pixmap, note, styled, title, tone
from ..words import t as _t, tn as _tn

WIDTH = 320
FIND_FROM = 7   # people before the list gets its Find box: a small crew is read at a glance
LIST_TALL = 232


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


class _Grip(QWidget):
    """A pane's top bar: what it is, × at its end, and the handle it's dragged by."""

    def __init__(self, pane):
        super().__init__(pane)
        self._pane, self._from = pane, None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._from = ev.globalPosition().toPoint() - self._pane.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        ev.accept()

    def mouseMoveEvent(self, ev):
        if self._from is not None:
            self._pane.drag_to(ev.globalPosition().toPoint() - self._from)
        ev.accept()

    def mouseReleaseEvent(self, ev):
        if self._from is not None:
            self._from = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self._pane.dropped()
        ev.accept()


class Pane(QFrame):
    """A card of ours inside `host` (Anki's window; None: on its own, for the render check). pos: where
    I left it, (x, y) inside the window, or None for under the top bar at `side`; moved(x, y): it was
    dragged somewhere."""

    finished = pyqtSignal()

    def __init__(self, host=None, side="right", tall=0, pos=None, moved=None):
        super().__init__(host)
        self._host, self._side, self._tall, self._done = host, side, tall, False
        self._pos, self._moved = self._point(pos), moved
        self.setObjectName("dcPane")
        styled(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(self.styleSheet() + f" QFrame#dcPane {{ background: {tone('bg')}; "
                           f"border: 1px solid {tone('line')}; border-radius: 12px; }}")
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.root = QVBoxLayout(self)
        self.grip = _Grip(self)
        self.root.addWidget(self.grip)
        if host is not None:
            host.installEventFilter(self)

    @staticmethod
    def _point(pos):
        try:
            return QPoint(int(pos[0]), int(pos[1])) if pos is not None else None
        except Exception:
            return None

    def head(self, *widgets):
        """The top row: a grip, what the pane is, and × at its end."""
        dots = note(QLabel("⠿"))
        dots.setToolTip(_t("Drag to move"))
        self.grip.row.addWidget(dots)
        for w in widgets:
            if w is not None:
                self.grip.row.addWidget(w)
        self.grip.row.addStretch(1)
        x = QPushButton("×")
        x.setFlat(True)
        x.setCursor(Qt.CursorShape.ArrowCursor)
        x.setAccessibleName(_t("Close"))
        x.setToolTip(_t("Close"))
        x.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        x.clicked.connect(self.close)
        self.grip.row.addWidget(x)
        self.close_btn = x

    def _top(self):
        try:
            bar = self._host.toolbar.web
            if bar.isVisible():
                return bar.mapTo(self._host, QPoint(0, bar.height())).y() + 6
        except Exception:
            pass
        return 8

    def _fit(self, point, w, h):
        """A place inside the window: all of the pane stays on it."""
        host = self._host
        return QPoint(max(4, min(point.x(), host.width() - w - 4)), max(4, min(point.y(), host.height() - h - 4)))

    def place(self):
        """Where I left it, or under the top bar at the chip's end; as tall as its words, inside the window."""
        lay = self.layout()
        want = max(self._tall, self.sizeHint().height(), lay.totalHeightForWidth(WIDTH) if lay.hasHeightForWidth() else 0)
        host = self._host
        if host is None:
            self.resize(WIDTH, want)
            return
        w = min(WIDTH, host.width() - 8)
        h = max(80, min(want, host.height() - 8))
        at = self._pos if self._pos is not None else QPoint(12 if self._side == "left" else host.width() - w - 12, self._top())
        at = self._fit(at, w, h)
        self.setGeometry(at.x(), at.y(), w, h)

    def drag_to(self, point):
        if self._host is not None:
            point = self._fit(point, self.width(), self.height())
        self.move(point)

    def dropped(self):
        self._pos = QPoint(self.pos())
        if self._moved is not None:
            try:
                self._moved(self._pos.x(), self._pos.y())
            except Exception:
                pass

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


class _Row(QPushButton):
    """One choice in the ask's list: a Pip (or a mark), a name, and a word at its end. All of it is one
    button; its parts let the click through."""

    def __init__(self, name, svg=None, mark="", end=""):
        super().__init__()
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setFlat(True)
        self.setMinimumHeight(38)
        self.setStyleSheet(f"QPushButton:checked {{ border: 2px solid {tone('accent')}; background: {tone('you-bg')}; }}")
        self.setAccessibleName(str(name) + (", " + end if end else ""))
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 2, 10, 2)
        pix = _svg_pixmap(svg, 28, 28) if svg else None
        face = QLabel(mark if pix is None else "")
        face.setFixedSize(28, 28)
        face.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if pix is not None:
            face.setPixmap(pix)
        elif mark:
            face.setStyleSheet(f"background: {tone('well')}; color: {tone('muted')}; border-radius: 14px;")
        self.label = QLabel(str(name))
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setStyleSheet(f"color: {tone('ink')}; font-weight: 600;")
        tail = QLabel(end)
        tail.setStyleSheet(f"color: {tone('accent')};")
        for part in (face, self.label, tail):
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(face)
        row.addWidget(self.label, 1)
        row.addWidget(tail)


class AskPane(Pane):
    """An ask about the card up now: to everyone with it, or to one person. people: [(uid, name, knows it)],
    those with the card, as the list shows them: who knows it first, then the rest. pip(uid): their Pip's
    SVG or None; then(my line, uid or "") on Ask. More than a few, and a box at the top finds one by name."""

    def __init__(self, host, people, to="", q="", lead="", then=None, pip=None, side="right", pos=None, moved=None,
                 squads=()):
        super().__init__(host, side, pos=pos, moved=moved)
        # 3.11.3: squads: [(id, name, how many it reaches)]; one is picked as "sq:<id>" (a uid never has a colon)
        self._squads = {"sq:" + str(i): (str(n), int(k)) for i, n, k in squads}
        self._then, self._lead, self.to = then, lead, str(to or "")
        people = [(str(u), str(n), bool(k)) for u, n, k in people]
        self._names = {u: n for u, n, _k in people}
        self.head(title(_t("Ask about this card")))
        self.find = Line()
        self.find.setPlaceholderText(_t("Find someone"))
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self._filter)
        self.find.returnPressed.connect(lambda: self.text.setFocus())
        self.find.setVisible(len(people) >= FIND_FROM)
        self.root.addWidget(self.find)
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        self.rows, self.heads = {}, []   # uid -> row; (label, [uids under it])
        everyone = _Row(_t("Everyone with this card"), mark=_t("All"))
        everyone.clicked.connect(lambda _=False: self._pick(""))
        col.addWidget(everyone)
        self.rows[""] = everyone
        if self._squads:
            label = note(QLabel(_t("Squads")))
            col.addWidget(label)
            self.heads.append((label, list(self._squads)))
            for key, (name, n) in self._squads.items():
                row = _Row(name, mark=str(n))
                row.clicked.connect(lambda _=False, u=key: self._pick(u))
                col.addWidget(row)
                self.rows[key] = row
        for words, group in ((_t("Knows this card"), [p for p in people if p[2]]), (_t("Has the card"), [p for p in people if not p[2]])):
            if not group:
                continue
            label = note(QLabel(words))
            col.addWidget(label)
            self.heads.append((label, [u for u, _n, _k in group]))
            for uid, name, _knows in group:
                row = _Row(name, pip(uid) if pip else None, mark=name[:1].upper())  # its heading says who knows it
                row.clicked.connect(lambda _=False, u=uid: self._pick(u))
                col.addWidget(row)
                self.rows[uid] = row
        col.addStretch(1)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.area.setWidget(page)
        self.area.setFixedHeight(min(LIST_TALL, 44 * len(self.rows) + 26 * len(self.heads) + 6))
        self.find.setVisible(len(people) + len(self._squads) >= FIND_FROM)
        self.root.addWidget(self.area)
        self.text = Line()
        self.text.setMaxLength(80)
        self.text.setText(str(q or ""))
        self.text.setPlaceholderText(_t("One line, optional."))
        self.text.returnPressed.connect(self._go)
        self.root.addWidget(self.text)
        foot = QHBoxLayout()
        self.why = note(QLabel(""))
        self.why.setTextFormat(Qt.TextFormat.PlainText)
        foot.addWidget(self.why, 1)
        self.ask_btn = QPushButton(_t("Ask"))
        self.ask_btn.setProperty("dc", "go")
        self.ask_btn.clicked.connect(self._go)
        foot.addWidget(self.ask_btn)
        self.root.addLayout(foot)
        self._pick(self.to if self.to in self.rows else "")

    def _pick(self, uid):
        """uid: someone, "" for everyone, None for no one (a name typed that nobody has)."""
        self.to = uid
        if uid is not None:
            self.rows[uid].setChecked(True)
        self.ask_btn.setEnabled(uid is not None)
        self.why.setText(_t("No one by that name.") if uid is None
                         else _tn("Goes to {n} person in {squad}.", "Goes to {n} people in {squad}.", self._squads[uid][1],
                                  squad=self._squads[uid][0]) if uid in self._squads
                         else _t("Only {name} sees this.", name=self._names[uid]) if uid
                         else (_t("Goes to everyone in your crew who has this card.") + self._lead).strip())

    def _filter(self, typed):
        """The list as I type: those whose name has it. Typing a name is picking them: the first left is
        picked, and with nothing typed the list is whole again."""
        want = str(typed or "").strip().lower()
        shown = [u for u in self.rows if u in self._names and want in self._names[u].lower()]
        seen = lambda u: (u in shown) if u in self._names else not want  # noqa: E731  (Everyone and squads: only the whole list)
        for uid, row in self.rows.items():
            row.setVisible(seen(uid))
        for label, under in self.heads:
            label.setVisible(any(seen(u) for u in under))
        if want and self.to not in shown:
            for row in self.rows.values():
                row.setAutoExclusive(False)
                row.setChecked(False)
                row.setAutoExclusive(True)
            self._pick(shown[0] if shown else None)
        elif not want and self.to is None:
            self._pick("")

    def open(self):
        super().open()
        (self.find if not self.find.isHidden() else self.text).setFocus()

    def _go(self):
        if self.to is None:
            return
        q, to, then = self.text.text().strip(), self.to, self._then
        self.close()
        if then is not None:
            then(q, to)
