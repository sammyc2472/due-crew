"""3.11.0, a conversation while two people study (chat.py): their Pip, what was said as bubbles, a box to
answer in. It stays beside Anki's window (not modal). When they stop, their Pip rests and the box goes."""

from aqt.qt import (QColor, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPainter, QPushButton, QScrollArea, Qt,
                    QVBoxLayout, QWidget)

from . import _svg_pixmap, attach_alive, note, title, tone
from ..chat import TEXT_MAX
from ..words import t as _t

PIP = 40  # the header's Pip, in pixels


class Bubble(QFrame):
    """One message: a rounded patch in the board's colours (mine in my accent's tint), its words plain text."""

    def __init__(self, text, me=False, about="", most=260):
        super().__init__()
        self._fill = QColor(tone("you-bg" if me else "well"))
        box = QVBoxLayout(self)
        box.setContentsMargins(11, 7, 11, 7)
        box.setSpacing(1)
        if about:
            box.addWidget(note(QLabel(about)))
        words = QLabel(str(text))
        words.setTextFormat(Qt.TextFormat.PlainText)
        words.setWordWrap(True)
        words.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        # as wide as its words, up to most: a wrapped label alone asks for a narrow column
        words.setMinimumWidth(min(words.fontMetrics().horizontalAdvance(str(text)) + 4, most - 22))
        box.addWidget(words)
        self.words = words
        self.setMaximumWidth(most)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._fill)
        p.drawRoundedRect(self.rect(), 13, 13)
        p.end()


class ChatDialog(QDialog):
    """name: their first name; send(text): my message goes; pip(pose): their Pip as an SVG (or None)."""

    def __init__(self, parent, name, send, pip=None):
        super().__init__(parent)
        attach_alive(self)
        self.name, self._send, self._pip = str(name), send, pip
        self.setWindowTitle("Due Crew")
        self.setMinimumWidth(360)
        self.resize(380, 440)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.face = QLabel()
        self.face.setFixedSize(PIP, PIP)
        self._pose("focus")
        top.addWidget(self.face)
        top.addWidget(title(self.name))  # the window says who; its frame says Due Crew
        top.addStretch(1)
        top.addWidget(note(QLabel(_t("Chat history unsaved"))))
        root.addLayout(top)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")  # the window's own ground
        root.addWidget(self.area, 1)
        self.gone = note(QLabel(_t("{name} stopped studying", name=self.name)))
        self.gone.setTextFormat(Qt.TextFormat.PlainText)
        self.gone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gone.setVisible(False)
        root.addWidget(self.gone)
        self.entry = QWidget()
        row = QHBoxLayout(self.entry)
        row.setContentsMargins(0, 0, 0, 0)
        self.box = QLineEdit()
        self.box.setMaxLength(TEXT_MAX)
        self.box.setPlaceholderText(_t("Say something"))
        self.box.returnPressed.connect(self._go)
        row.addWidget(self.box, 1)
        self.send_btn = QPushButton(_t("Send"))
        self.send_btn.setDefault(True)
        self.send_btn.clicked.connect(self._go)
        row.addWidget(self.send_btn)
        root.addWidget(self.entry)
        self.bubbles = []
        self.show_rows([])

    def _pose(self, pose):
        try:
            mark = self._pip(pose) if self._pip else None
            pix = _svg_pixmap(mark, PIP, PIP) if mark else None
            if pix is not None:
                self.face.setPixmap(pix)
            self.face.setVisible(pix is not None)
        except Exception:
            self.face.setVisible(False)

    def show_rows(self, rows):
        """rows: chat.Threads.of(uid). Their words and mine are text. A line of ours (note) only ever says
        they stopped: the window says that itself (away)."""
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 4, 0, 4)
        col.setSpacing(6)
        self.bubbles = []
        width = max(200, int(self.width() * 0.72))
        for r in rows:
            if r.get("note"):
                continue
            b = Bubble(r.get("text") or "", bool(r.get("me")), _t("about a card") if r.get("guid") else "", width)
            line = QHBoxLayout()
            if r.get("me"):
                line.addStretch(1)
            line.addWidget(b)
            if not r.get("me"):
                line.addStretch(1)
            col.addLayout(line)
            self.bubbles.append(b)
        col.addStretch(1)
        self.area.setWidget(page)
        bar = self.area.verticalScrollBar()
        bar.setValue(bar.maximum())
        from aqt.qt import QTimer
        QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    def away(self):
        """They stopped studying: their Pip rests, a line says so, and the box goes. What's here stays till I stop."""
        self._pose("rest")
        self.box.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.entry.setVisible(False)
        self.gone.setVisible(True)

    def _go(self):
        text = self.box.text().strip()
        if text and self.box.isEnabled():
            self.box.clear()
            self._send(text)
