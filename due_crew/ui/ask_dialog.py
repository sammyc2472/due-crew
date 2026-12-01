"""3.11.0, an ask (cards.ask): about the card up now, to everyone in my crew who has it or to one person.
Opened from the review screen's chip or More menu, where there's no board for a sheet. Nothing is sent from
here: the caller keeps the ask and the sync sends it."""

from aqt.qt import QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from . import attach_alive, heading, note
from ..backend.shapes import NOTE_MAX
from ..words import t as _t


class AskDialog(QDialog):
    """people: [(uid, first name, knows it)], those who know it first; to: the uid it opens on ("" for
    everyone); q: my line so far; lead: who has it down, said under the box. A crewmate's name is plain text
    in the box. After exec(): .result_q (None when cancelled) and .result_to ("" for everyone)."""

    def __init__(self, parent, people=(), to="", q="", lead=""):
        super().__init__(parent)
        attach_alive(self)
        self.result_q, self.result_to = None, ""
        self.setWindowTitle(_t("Ask about this card"))
        self.setMinimumWidth(460)
        root = QVBoxLayout(self)
        heading(self, root)
        row = QHBoxLayout()
        row.addWidget(QLabel(_t("To")))
        self.to = QComboBox()
        self.to.addItem(_t("Everyone with this card"), "")
        for uid, name, knows in people:
            self.to.addItem(_t("{name} (knows it)", name=str(name)) if knows else str(name), str(uid))
        at = self.to.findData(str(to or ""))
        self.to.setCurrentIndex(at if at >= 0 else 0)
        self.to.setVisible(bool(people))
        row.addWidget(self.to, 1)
        if people:
            root.addLayout(row)
        self.text = QLineEdit(q)
        self.text.setMaxLength(NOTE_MAX)
        self.text.setPlaceholderText(_t("One line, optional."))
        root.addWidget(self.text)
        self.why = QLabel("")
        self.why.setWordWrap(True)
        root.addWidget(note(self.why))
        self._lead = str(lead or "")
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.ask_btn = QPushButton(_t("Ask"))
        self.ask_btn.setDefault(True)
        self.ask_btn.clicked.connect(self._done)
        self.buttons.addButton(self.ask_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.rejected.connect(self.reject)
        root.addWidget(self.buttons)
        self.to.currentIndexChanged.connect(lambda *_: self._say())
        self._say()

    def _say(self):
        uid = self.to.currentData() or ""
        if uid:
            name = self.to.currentText().split(" (")[0]
            self.why.setText(_t("Only {name} sees that you asked, and your line. The card's text stays on this computer.", name=name))
        else:
            self.why.setText((_t("Goes to everyone in your crew who has this card.") + self._lead).strip())

    def _done(self):
        self.result_q, self.result_to = self.text.text(), str(self.to.currentData() or "")
        self.accept()
