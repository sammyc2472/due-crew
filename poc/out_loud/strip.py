"""The strip under the card: Pip, what is happening, what was heard."""
from aqt.qt import QByteArray, QFrame, QHBoxLayout, QLabel, QPainter, QPixmap, QPushButton, QSizePolicy, Qt, QVBoxLayout
from aqt.theme import theme_manager

from . import pip_art

try:
    from PyQt6.QtSvg import QSvgRenderer
except ImportError:
    QSvgRenderer = None



class Strip(QFrame):
    def __init__(self, parent, on_pause, on_stop, on_hide):
        super().__init__(parent)
        self.setObjectName("outLoud")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.pose = None
        self.pip = QLabel()
        self.pip.setFixedSize(44, 48)
        self.title, self.said = QLabel(), QLabel()
        self.title.setObjectName("title")
        for label in (self.title, self.said):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addWidget(self.title)
        words.addWidget(self.said)
        self.pause, stop = QPushButton("Pause"), QPushButton("Stop")
        self.hide = QPushButton()
        for b, act in ((self.hide, on_hide), (self.pause, on_pause), (stop, on_stop)):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)      # space and 1 to 4 stay Anki's
            b.clicked.connect(lambda _=False, act=act: act())
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 6, 14, 6)
        row.setSpacing(12)
        row.addWidget(self.pip)
        row.addLayout(words, 1)
        row.addWidget(self.hide)
        row.addWidget(self.pause)
        row.addWidget(stop)
        self.dress()

    def hiding(self, on):
        self.hide.setText("Show cards" if on else "Hide cards")
        self.hide.setToolTip("Read along again: each word lights up as Pip says it." if on else
                             "Just listen: the card stays covered till you answer.")

    def dress(self):
        self.pose = None        # drawn again in the new theme, and in whatever Pip has put on since
        night = theme_manager.night_mode
        back, line, ink, soft = ("#1d2b22", "#34493b", "#e8f2e4", "#a9c4b0") if night else ("#eef4e2", "#cddcc4", "#17261e", "#46584d")
        button = "#2a3d31" if night else "#ffffff"
        self.setStyleSheet(
            f"#outLoud {{ background: {back}; border-top: 1px solid {line}; border-bottom: 1px solid {line}; }}"
            f"#outLoud QLabel {{ color: {soft}; background: transparent; font-size: 13px; }}"
            f"#outLoud #title {{ color: {ink}; font-weight: 600; font-size: 14px; }}"
            f"#outLoud QPushButton {{ background: {button}; color: {ink}; border: 1px solid {line}; border-radius: 7px; padding: 5px 13px; }}")

    def show_state(self, pose, title, said=None):
        self.title.setText(title)
        if said is not None:
            self.said.setText(said)
            self.said.setVisible(bool(said))
            self.said.setToolTip(said if len(said) > 60 else "")
        if pose != self.pose and QSvgRenderer:
            self.pose = pose
            art = QSvgRenderer(QByteArray(pip_art.art(pose, theme_manager.night_mode).encode()))
            ratio = self.devicePixelRatioF()
            pix = QPixmap(int(40 * ratio), int(48 * ratio))
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            art.render(p)
            p.end()
            pix.setDevicePixelRatio(ratio)
            self.pip.setPixmap(pix)
