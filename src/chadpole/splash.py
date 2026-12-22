"""A short splash screen: the drop on black, then a fade into the app window."""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget

from . import drop_shapes

HOLD_MS = 1700   # drop fully visible
FADE_MS = 700    # fade out, revealing the app (total 2.4 s, never more than 3 s)


def render_drop(scale: int) -> QImage:
    """The drop as an image, scale pixels per master pixel, crisp edges, transparent background."""
    w, h = drop_shapes.SIZE
    img = QImage(w * scale, h * scale, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setPen(Qt.NoPen)
    for colour, rects in ((drop_shapes.CYAN, drop_shapes.CYAN_RECTS), (drop_shapes.WHITE, drop_shapes.WHITE_RECTS)):
        p.setBrush(QColor(*colour))
        for x, y, rw, rh in rects:
            p.drawRect(x * scale, y * scale, rw * scale, rh * scale)
    p.end()
    return img


class Splash(QWidget):
    """Black, frameless, on top of the app window. Click or press a key to skip."""

    def __init__(self, geometry, hold_ms=HOLD_MS, fade_ms=FADE_MS):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        self.setGeometry(geometry)
        self._image = render_drop(4)
        self._fade_ms = fade_ms
        self._fading = False
        self._hold = QTimer(self)
        self._hold.setSingleShot(True)
        self._hold.timeout.connect(self.start_fade)
        self._hold_ms = hold_ms
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(fade_ms)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.InOutQuad)
        self._anim.finished.connect(self.close)

    def show(self):  # noqa: D102
        super().show()
        self.raise_()
        self._hold.start(self._hold_ms)

    def start_fade(self):
        if not self._fading:
            self._fading = True
            self._hold.stop()
            self._anim.start()

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        side = int(min(self.width(), self.height()) * 0.42)
        scaled = self._image.scaled(side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawImage((self.width() - scaled.width()) // 2, (self.height() - scaled.height()) // 2, scaled)

    def mousePressEvent(self, _event):  # noqa: N802
        self.start_fade()

    def keyPressEvent(self, _event):  # noqa: N802
        self.start_fade()
