"""3.11.3, the session rail (Quiet review's, behind its own switch): a slim strip at the side of the review
screen with the three things a sitting is about: the Fifteen's clock, which crewmates are studying, and
at its foot the cards left as Anki counts them: new in blue, learning in red, reviews in green, the one
the card up now belongs to underlined. A child of Anki's window, beside the card (the window's margin makes its room: the card is
narrower by the rail, and otherwise as it was). Its clock is a press: the Fifteen's card, or a new Fifteen."""

from aqt.qt import QColor, QFrame, QLabel, QPainter, QPen, QRectF, Qt, QTimer, QVBoxLayout, QWidget

from . import _night, _svg_pixmap, styled, tone
from ..words import later as _later, t as _t, tn as _tn

WIDTH = 58
# Anki's own colours for what's left (new, learning, to review), light and dark
COUNT_INK = (("#2563eb", "#93c5fd"), ("#dc2626", "#f87171"), ("#16a34a", "#4ade80"))
COUNT_NAMES = (_later("New"), _later("Learning"), _later("To review"))  # said with _t where shown


class Ring(QWidget):
    """The Fifteen's clock: minutes left in a ring that empties; none running, a start mark."""

    def __init__(self, press=None):
        super().__init__()
        self._press, self._frac, self._say, self._brk = press, None, "", False
        self.setFixedSize(44, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def set(self, clock):
        """clock: {left, total, state} in seconds, or None."""
        if clock:
            total = float(clock.get("total") or 0)
            self._frac = max(0.0, min(1.0, 1 - float(clock["left"]) / total)) if total else 0.0
            self._say = str(max(0, int(-(-float(clock["left"]) // 60))))
            self._brk = clock.get("state") == "break"
            self.setToolTip(_t("Break") if self._brk else _t("Your fifteen"))
            self.setAccessibleName((_t("Break") if self._brk else _t("Your fifteen")) + ", " + _tn("{n} min left", "{n} min left", int(self._say)))
        else:
            self._frac, self._say, self._brk = None, "▶", False
            self.setToolTip(_t("Fifteen?"))
            self.setAccessibleName(_t("Fifteen?"))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(3, 3, self.width() - 6, self.height() - 6)
        p.setPen(QPen(QColor(tone("line")), 3))
        p.drawEllipse(box)
        if self._frac is not None:
            pen = QPen(QColor(tone("hours" if self._brk else "accent")), 3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(box, 90 * 16, -int(round((1 - self._frac) * 360 * 16)))
        p.setPen(QColor(tone("accent" if self._frac is None else "ink")))
        font = p.font()
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), self._say)
        if self.hasFocus():
            p.setPen(QPen(QColor(tone("accent")), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 8, 8)
        p.end()

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self.rect().contains(ev.position().toPoint()) and self._press:
            self._press()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self._press:
            self._press()
            ev.accept()
            return
        super().keyPressEvent(ev)


class Rail(QFrame):
    """host: the widget it stands in (Anki's central one); side: "left" or "right"; press(): the clock's."""

    def __init__(self, host=None, side="left", press=None):
        super().__init__(host)
        self._host, self._side = host, side
        self.setObjectName("dcRail")
        styled(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        edge = "border-right" if side == "left" else "border-left"
        self.setStyleSheet(self.styleSheet() + f" QFrame#dcRail {{ background: {tone('well')}; {edge}: 1px solid {tone('line')}; }}")
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 12, 0, 12)
        col.setSpacing(12)
        self.ring = Ring(press)
        col.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignHCenter)
        self.crew = QVBoxLayout()
        self.crew.setSpacing(4)
        col.addLayout(self.crew)
        col.addStretch(1)
        # what's left, at the foot: new, learning, reviews, top to bottom
        night = 1 if _night() else 0
        self.counts = []
        box = QVBoxLayout()
        box.setSpacing(2)
        for ink, name in zip(COUNT_INK, COUNT_NAMES):
            label = QLabel("")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(f"color: {ink[night]}; font-weight: 700;")
            label.setToolTip(_t(name))
            box.addWidget(label)
            self.counts.append(label)
        col.addLayout(box)
        self.faces = []
        self._clock = None
        self._tick = QTimer(self)
        self._tick.setInterval(15000)
        self._tick.timeout.connect(self._second)
        if host is not None:
            host.installEventFilter(self)

    def place(self):
        host = self._host
        if host is None:
            self.resize(WIDTH, 420)
            return
        self.setGeometry(0 if self._side == "left" else host.width() - WIDTH, 0, WIDTH, host.height())

    def open(self):
        self.place()
        self.show()
        self.raise_()

    def eventFilter(self, obj, ev):
        if obj is self._host and ev.type() == ev.Type.Resize:
            self.place()
        return False

    def show_state(self, clock=None, counts=None, at=None, crew=()):
        """clock: {left, total, state} (seconds) or None; counts: (new, learning, reviews) left, or None
        (Anki isn't showing them); at: which of the three the card up now is; crew: [(name, svg or None)]."""
        import time
        self._clock = dict(clock, at=time.monotonic()) if clock else None
        self.ring.set(clock)
        if clock:
            if not self._tick.isActive():
                self._tick.start()
        else:
            self._tick.stop()
        for i, label in enumerate(self.counts):
            label.setVisible(counts is not None)
            if counts is not None:
                label.setText(str(int(counts[i])))
                font = label.font()
                font.setUnderline(at == i)  # as Anki underlines it
                label.setFont(font)
                label.setAccessibleName(f"{_t(COUNT_NAMES[i])}: {int(counts[i])}")
        for face in self.faces:
            face.setParent(None)
            face.deleteLater()
        self.faces = []
        for name, svg in list(crew)[:3]:
            pix = _svg_pixmap(svg, 26, 26) if svg else None
            face = QLabel(str(name)[:1].upper() if pix is None else "")
            face.setFixedSize(26, 26)
            face.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if pix is not None:
                face.setPixmap(pix)
            else:
                face.setStyleSheet(f"background: {tone('bg')}; color: {tone('muted')}; border-radius: 13px;")
            face.setToolTip(_t("{name} is studying", name=str(name)))
            self.crew.addWidget(face, 0, Qt.AlignmentFlag.AlignHCenter)
            self.faces.append(face)

    def _second(self):
        """The clock moves on by itself between cards (a quarter of a minute at a time; no request, no page)."""
        import time
        c = self._clock
        if not c:
            self._tick.stop()
            return
        gone = time.monotonic() - c["at"]
        left = max(0.0, float(c["left"]) - gone)
        self.ring.set({"left": left, "total": c.get("total") or 0, "state": c.get("state")})
        if left <= 0:
            self._tick.stop()
