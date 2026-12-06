"""3.11.1, panels inside Anki's own window: the ask about a card; 3.11.3: my tip on it, and the tips on it.

A window of its own takes a full-screen Anki out of its screen (macOS gives it a space, the review goes),
and a native menu isn't ours to draw. A pane is a child of Anki's window, in the board's look, and nothing
leaves the screen. One at a time (`swap`); Esc or × closes it and the keys go back to the card. Typing in
one never reaches Anki's shortcuts (`Line`).

3.11.3: it moves. Its top bar is a handle: drag it anywhere inside Anki's window, and it opens there next
time (`pos`, `moved`: whoever opens it keeps the place). It never leaves the window: a place is fitted
to the window as it is now, and again when the window is resized."""

from aqt.qt import (QCheckBox, QEvent, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPoint, QPushButton,
                    QScrollArea, Qt, QVBoxLayout, QWidget, pyqtSignal)

from . import _svg_pixmap, note, styled, title, tone
from ..words import later as _later, t as _t, tn as _tn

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
        # Nothing in a pane is shown before it's the pane's own: a widget with no parent that is told to
        # show is a window for a moment, and on a full-screen Mac a window takes Anki off its screen and
        # back (3.11.3: the ask's Find box did, with seven or more to ask; tools/dialogs.py's `stray` checks)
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
        self.root.addWidget(self.find)  # (shown or not below, once it's the pane's: see Pane.open)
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
        self.area.setFixedHeight(min(LIST_TALL, page.sizeHint().height() + 4))  # as tall as its rows, then it scrolls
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


SHARE_WORDS = _later("Share with my crew")  # said with _t where shown
SHARE_NOTE = _later("Friends who have this card see your tip when they miss it. Only the tip is sent.")


class Box(QPlainTextEdit):
    """A few lines to type in, its keys its own (as Line's). Enter is go(): a tip is one run of words, so a
    line break in it would only be a space. It never holds more than `most` characters."""

    def __init__(self, text="", most=400, go=None):
        super().__init__()
        self._most, self._go = int(most), go
        self.setPlainText(str(text or "")[:self._most])
        self.setTabChangesFocus(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setFixedHeight(92)
        self.textChanged.connect(self._trim)

    def words(self):
        return " ".join(self.toPlainText().split())

    def _trim(self):
        text = self.toPlainText()
        if len(text) > self._most:
            cur = self.textCursor()
            at = min(cur.position(), self._most)
            self.blockSignals(True)
            self.setPlainText(text[:self._most])
            self.blockSignals(False)
            cur.setPosition(at)
            self.setTextCursor(cur)

    def event(self, ev):
        if ev.type() == QEvent.Type.ShortcutOverride and ev.key() != Qt.Key.Key_Escape:
            ev.accept()
            return True
        return super().event(ev)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._go is not None:
                self._go()
            ev.accept()
            return
        if ev.key() == Qt.Key.Key_Escape:
            ev.ignore()  # the pane's: it closes
            return
        super().keyPressEvent(ev)


class TipPane(Pane):
    """My tip on the card up now: a few lines, and whether my crew reads it. words: the tip the card has
    ("" for none); then(words, shared) on Save, then("", shared) on Take it off; nothing on × or Esc."""

    def __init__(self, host, words="", shared=True, signed_in=True, then=None, most=400, side="right", pos=None, moved=None,
                 heading=None, about=None, yes=None):
        """heading, about, yes: a tip for someone who asked (together.send_tip): the pane's name, a line
        above the box (who asked what), the button's word; then there's nothing to share or take off."""
        super().__init__(host, side, pos=pos, moved=moved)
        self._then, answer = then, heading is not None
        self.head(title(heading if answer else _t("Your tip") if words else _t("Add a tip")))
        if about:
            said = note(QLabel(str(about)))
            said.setTextFormat(Qt.TextFormat.PlainText)
            self.root.addWidget(said)
        self.text = Box(words, most, self._save)
        self.text.setPlaceholderText(_t("What makes this card stick?"))
        self.root.addWidget(self.text)
        self.share = QCheckBox(_t(SHARE_WORDS))
        self.share.setChecked(bool(shared) and bool(signed_in))
        self.share.setEnabled(bool(signed_in))
        self.root.addWidget(self.share)
        why = note(QLabel(_t(SHARE_NOTE) if signed_in else _t("Kept on this computer. Sign in to share tips with your crew.")))
        self.root.addWidget(why)
        self.share.setVisible(not answer)
        why.setVisible(not answer)
        row = QHBoxLayout()
        self.remove_btn = QPushButton(_t("Take it off"), self)
        self.remove_btn.clicked.connect(lambda: self._finish(""))
        row.addWidget(self.remove_btn)
        self.remove_btn.setVisible(bool(words) and not answer)
        row.addStretch(1)
        self.save_btn = QPushButton(yes or _t("Save"))
        self.save_btn.setProperty("dc", "go")
        self.save_btn.clicked.connect(self._save)
        row.addWidget(self.save_btn)
        self.root.addLayout(row)
        self.text.textChanged.connect(self._ready)
        self._ready()

    def _ready(self):
        self.save_btn.setEnabled(bool(self.text.words()))

    def _save(self):
        if self.text.words():
            self._finish(self.text.words())

    def _finish(self, words):
        shared, then = self.share.isChecked(), self._then
        self.close()
        if then is not None:
            then(str(words), shared)

    def open(self):
        super().open()
        self.text.setFocus()
        cur = self.text.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        self.text.setTextCursor(cur)


class TipsPane(Pane):
    """The tips on the card up now. tips: [{from, name, text, helped, svg}] (svg: their Pip, or None);
    helped(uid, on) and hide(uid) as they're pressed; mine: whether I have a tip here; add(): mine, opened.
    A tip's words are plain text, and a long one wraps."""

    def __init__(self, host, tips, helped=None, hide=None, mine=False, add=None, side="right", pos=None, moved=None):
        super().__init__(host, side, pos=pos, moved=moved)
        self._helped, self._hide, self._add = helped, hide, add
        self.head(title(_t("Tips on this card")))
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        self.rows = {}
        for t in tips:
            uid = str(t.get("from") or "")
            row = QHBoxLayout()
            row.setAlignment(Qt.AlignmentFlag.AlignTop)
            pix = _svg_pixmap(t.get("svg"), 30, 30) if t.get("svg") else None
            if pix is not None:
                fig = QLabel()
                fig.setFixedSize(30, 30)
                fig.setPixmap(pix)
                row.addWidget(fig, 0, Qt.AlignmentFlag.AlignTop)
            said = QVBoxLayout()
            said.setSpacing(2)
            who = QLabel(str(t.get("name") or "?").split(" ")[0])
            who.setTextFormat(Qt.TextFormat.PlainText)
            who.setStyleSheet(f"color: {tone('ink')}; font-weight: 600;")
            words = QLabel(str(t.get("text") or ""))
            words.setTextFormat(Qt.TextFormat.PlainText)
            words.setWordWrap(True)
            words.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            said.addWidget(who)
            said.addWidget(words)
            acts = QHBoxLayout()
            acts.setSpacing(6)
            yes, gone = None, None
            if uid:  # a crewmate's: mine has nothing to thank or hide
                yes = QPushButton()
                yes.setCheckable(True)
                yes.setChecked(bool(t.get("helped")))
                yes.setStyleSheet(f"QPushButton:checked {{ border: 1px solid {tone('accent')}; color: {tone('accent')}; }}")
                yes.clicked.connect(lambda on=False, u=uid, b=yes: self._thank(u, on, b))
                gone = QPushButton(_t("Hide"))
                gone.setFlat(True)
                gone.setToolTip(_t("Hide this tip"))
                gone.clicked.connect(lambda _=False, u=uid: self._gone(u))
                acts.addWidget(yes)
                acts.addWidget(gone)
                acts.addStretch(1)
                said.addLayout(acts)
                self._word(yes)
            row.addLayout(said, 1)
            col.addLayout(row)
            self.rows[uid] = {"words": words, "who": who, "helped": yes, "hide": gone}
        col.addStretch(1)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.area.setWidget(page)
        # as tall as its tips at the width they wrap at (a size hint doesn't know a long tip wraps: one tip
        # got a scrollbar and its buttons cut off); past 300, it scrolls
        inner = WIDTH - 44
        page.setFixedWidth(inner)
        tall = col.totalHeightForWidth(inner) if col.hasHeightForWidth() else page.sizeHint().height()
        self.area.setFixedHeight(max(60, min(300, max(tall, page.sizeHint().height()) + 8)))
        self.root.addWidget(self.area)
        foot = QHBoxLayout()
        foot.addStretch(1)
        self.add_btn = QPushButton(_t("Your tip") if mine else _t("Add yours"), self)
        self.add_btn.clicked.connect(self._mine)
        foot.addWidget(self.add_btn)
        self.add_btn.setVisible(add is not None)
        self.root.addLayout(foot)

    @staticmethod
    def _word(button):
        button.setText(("✓ " if button.isChecked() else "") + _t("Helped"))

    def _thank(self, uid, on, button):
        self._word(button)
        if self._helped is not None:
            self._helped(uid, bool(on))

    def _gone(self, uid):
        hide = self._hide
        self.close()
        if hide is not None:
            hide(uid)

    def _mine(self):
        add = self._add
        self.close()
        if add is not None:
            add()
