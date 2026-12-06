"""3.11.3, the window that shows while Ctrl (Command) is held on the review screen: a card's actions as
tiles, each with its name and Anki's own key for it. A child of Anki's window, in its middle, in the
board's look; it takes no keys of its own (the keys shown are Anki's, and work as ever)."""

from aqt.qt import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, Qt, QVBoxLayout

from . import styled, title, tone
from ..words import t as _t

COLS = 3


class _Tile(QPushButton):
    def __init__(self, name, key):
        super().__init__()
        self.setMinimumHeight(40)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the card keeps the keys
        self.setAccessibleName(str(name) + (", " + key if key else ""))
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 4, 10, 4)
        self.key = QLabel(key)
        self.key.setStyleSheet(f"color: {tone('ink')}; font-weight: 700; background: {tone('well')}; border: 1px solid {tone('line')}; "
                               "border-radius: 5px; padding: 1px 6px;")
        self.key.setVisible(bool(key))
        self.label = QLabel(str(name))
        self.label.setStyleSheet(f"color: {tone('ink')};")
        for part in (self.key, self.label):
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.key)
        row.addWidget(self.label, 1)
        self._row = row

    def fit(self):
        """As wide as its words, in the type it's really drawn in (known once it's styled and shown): a
        button doesn't know what the labels inside it need."""
        for part in (self.key, self.label):
            part.ensurePolished()
        key = self.key.sizeHint().width() + self._row.spacing() if not self.key.isHidden() else 0
        self.setMinimumWidth(self.label.sizeHint().width() + key + 26)


class HoldPane(QFrame):
    """host: Anki's window (None: on its own, for the render check). tiles: hold_keys.tiles();
    run(tile): a tile was pressed."""

    def __init__(self, host, tiles, run=None):
        super().__init__(host)
        self._host, self._run = host, run
        self.setObjectName("dcHold")
        styled(self)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(self.styleSheet() + f" QFrame#dcHold {{ background: {tone('bg')}; border: 1px solid {tone('line')}; border-radius: 14px; }}")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        root = QVBoxLayout(self)
        root.addWidget(title(_t("This card")))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.tiles = {}
        for i, tile in enumerate(tiles):
            b = _Tile(_t(tile["name"]), tile["key"])
            b.clicked.connect(lambda _=False, t=tile: self._press(t))
            grid.addWidget(b, i // COLS, i % COLS)
            self.tiles[tile["id"]] = b
        root.addLayout(grid)

    def _press(self, tile):
        run = self._run
        self.hide()
        if run is not None:
            run(tile)

    def place(self):
        for tile in self.tiles.values():
            tile.fit()
        self.layout().activate()
        self.adjustSize()
        w = max(self.sizeHint().width(), self.layout().minimumSize().width(), 460)
        h = self.sizeHint().height()
        host = self._host
        if host is None:
            self.resize(w, h)
            return
        w = min(w, host.width() - 16)
        self.setGeometry((host.width() - w) // 2, max(8, (host.height() - h) // 2), w, h)

    def open(self):
        self.place()
        self.show()
        self.raise_()
        self.place()  # again, in the type it's shown in
