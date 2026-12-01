"""3.11.0, a conversation while two people study (chat.py): what was said, a box to answer in, and Keep
as a tip when it's about a card. It stays beside Anki's window (not modal), and says it won't last."""

import html

from aqt.qt import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser, QVBoxLayout

from . import attach_alive, heading, note
from ..chat import TEXT_MAX
from ..words import t as _t


class ChatDialog(QDialog):
    """name: their first name; send(text): my message goes; keep(text): their last message becomes my
    tip on the card the conversation is about (shown only when it's about one)."""

    def __init__(self, parent, name, send, keep=None):
        super().__init__(parent)
        attach_alive(self)
        self.name, self._send, self._keep = str(name), send, keep
        self.setWindowTitle(self.name)
        self.setMinimumWidth(380)
        self.resize(400, 440)
        root = QVBoxLayout(self)
        heading(self, root)
        self.fade = note(QLabel(_t("Your copy clears when you stop studying.")))
        root.addWidget(self.fade)
        self.log = QTextBrowser()
        self.log.setOpenLinks(False)
        root.addWidget(self.log, 1)
        self.keep_btn = QPushButton(_t("Keep their last message as a tip"))
        self.keep_btn.clicked.connect(self._keep_last)
        self.keep_btn.setVisible(False)
        root.addWidget(self.keep_btn)
        row = QHBoxLayout()
        self.box = QLineEdit()
        self.box.setMaxLength(TEXT_MAX)
        self.box.setPlaceholderText(_t("Say something"))
        self.box.returnPressed.connect(self._go)
        row.addWidget(self.box, 1)
        self.send_btn = QPushButton(_t("Send"))
        self.send_btn.setDefault(True)
        self.send_btn.clicked.connect(self._go)
        row.addWidget(self.send_btn)
        root.addLayout(row)
        self._last = ""

    def show_rows(self, rows, card=False):
        """rows: chat.Threads.of(uid). Their words and mine are text: escaped."""
        out = []
        for r in rows:
            words = html.escape(str(r.get("text") or ""))
            if r.get("note"):
                out.append(f'<p style="margin:6px 0" align="center"><i>{words}</i></p>')
            else:
                who = html.escape(_t("You") if r.get("me") else self.name)
                about = " &middot; " + html.escape(_t("about a card")) if r.get("guid") else ""
                out.append(f'<p style="margin:6px 0" align="{"right" if r.get("me") else "left"}"><b>{who}</b>{about}<br>{words}</p>')
        self.log.setHtml("".join(out))
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())
        theirs = [r for r in rows if not r.get("me") and not r.get("note")]
        self._last = str(theirs[-1]["text"]) if theirs else ""
        self.keep_btn.setVisible(bool(card and self._last and self._keep))

    def away(self):
        """They stopped studying: nothing more can be sent; what's here stays till I stop."""
        self.box.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.box.setPlaceholderText(_t("{name} stopped studying", name=self.name))

    def _go(self):
        text = self.box.text().strip()
        if text and self.box.isEnabled():
            self.box.clear()
            self._send(text)

    def _keep_last(self):
        if self._last and self._keep:
            self._keep(self._last)
