"""Tools › Out loud › Teach Pip a word: how a word is said, kept on this computer."""
import json
import os

from aqt.qt import QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout

KEPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "user_files", "said.json")


def load():
    try:
        with open(KEPT, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(words):
    os.makedirs(os.path.dirname(KEPT), exist_ok=True)
    with open(KEPT + ".tmp", "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(KEPT + ".tmp", KEPT)


class Teach(QDialog):
    def __init__(self, parent, word, hear, changed):
        """`hear(words, word)`: say `word` with these corrections, or None when Pip isn't running. `changed(words)`: they were saved."""
        super().__init__(parent)
        self.setWindowTitle("Teach Pip a word")
        self.words, self.hear_it, self.changed = load(), hear, changed
        self.word, self.like = QLineEdit(word), QLineEdit()
        self.word.setPlaceholderText("urease")
        self.like.setPlaceholderText("YUR-ee-ace")
        form = QFormLayout()
        form.addRow("The word", self.word)
        form.addRow("Sounds like", self.like)
        how = QLabel("Write it the way it sounds, with dashes between the parts and the loud part in capitals.")
        how.setWordWrap(True)
        self.play = QPushButton("Hear it")
        self.play.setToolTip("" if hear else "Start Out loud first, and Pip can say it.")
        self.play.setAutoDefault(False)
        self.play.clicked.connect(lambda _=False: self.hear_it(self._with(), self.word.text().strip()))
        self.keep = QPushButton("Save")
        self.keep.setDefault(True)
        self.keep.clicked.connect(lambda _=False: self._save())
        row = QHBoxLayout()
        row.addWidget(self.play)
        row.addStretch(1)
        row.addWidget(self.keep)
        self.list = QListWidget()
        self.list.itemClicked.connect(lambda item: self._show(item.text().split("  ")[0]))
        self.gone = QPushButton("Forget this word")
        self.gone.setAutoDefault(False)
        self.gone.clicked.connect(lambda _=False: self._forget())
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        close.button(QDialogButtonBox.StandardButton.Close).setAutoDefault(False)
        foot = QHBoxLayout()
        foot.addWidget(self.gone)
        foot.addStretch(1)
        foot.addWidget(close)
        page = QVBoxLayout(self)
        page.addWidget(how)
        page.addLayout(form)
        page.addLayout(row)
        page.addWidget(self.list)
        page.addLayout(foot)
        for box in (self.word, self.like):
            box.textChanged.connect(lambda _t: self._ready())
        self.setMinimumWidth(430)
        self._fill()
        self._ready()
        (self.like if word else self.word).setFocus()

    def _with(self):
        return {**self.words, self.word.text().strip().lower(): self.like.text().strip()}

    def _ready(self):
        full = self.word.text().strip().replace("-", "").isalnum() and any(c.isalpha() for c in self.like.text())
        self.keep.setEnabled(full)
        self.play.setEnabled(bool(full and self.hear_it))
        self.gone.setEnabled(self.word.text().strip().lower() in self.words)

    def _fill(self):
        self.list.clear()
        self.list.addItems([f"{w}  {s}" for w, s in sorted(self.words.items())])
        self.list.setVisible(bool(self.words))
        self.gone.setVisible(bool(self.words))
        self.adjustSize()

    def _show(self, word):
        self.word.setText(word)
        self.like.setText(self.words[word])

    def _save(self):
        self.words = self._with()
        self._kept()

    def _forget(self):
        self.words.pop(self.word.text().strip().lower(), None)
        self._kept()

    def _kept(self):
        save(self.words)
        self.changed(self.words)
        self.word.clear()
        self.like.clear()
        self._fill()
        self._ready()
