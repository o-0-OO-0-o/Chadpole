"""The vector trace is exact, and the splash fades out and closes within 3 seconds."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
import pytest

from tadpole_controls import drop_shapes, splash as splash_mod

MASTER = Path(__file__).resolve().parent.parent / "tools" / "icon-master.png"


def test_vector_trace_matches_the_master_pixel_for_pixel():
    master = cv2.cvtColor(cv2.imread(str(MASTER)), cv2.COLOR_BGR2RGB)
    w, h = drop_shapes.SIZE
    out = np.zeros((h, w, 3), np.uint8)
    for colour, rects in ((drop_shapes.CYAN, drop_shapes.CYAN_RECTS), (drop_shapes.WHITE, drop_shapes.WHITE_RECTS)):
        for x, y, rw, rh in rects:
            out[y:y + rh, x:x + rw] = colour
    assert master.shape == out.shape
    assert (master == out).all()


def test_total_time_is_under_three_seconds():
    assert splash_mod.HOLD_MS + splash_mod.FADE_MS < 3000


def test_splash_fades_and_closes(qtbot=None):
    from PySide6.QtCore import QEventLoop, QRect, QTimer
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    s = splash_mod.Splash(QRect(0, 0, 400, 300), hold_ms=30, fade_ms=60)
    s.show()
    loop = QEventLoop()
    QTimer.singleShot(1500, loop.quit)
    s._anim.finished.connect(loop.quit)
    loop.exec()
    assert not s.isVisible()


def test_click_skips_the_hold():
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    s = splash_mod.Splash(QRect(0, 0, 400, 300), hold_ms=60000, fade_ms=50)
    s.show()
    s.mousePressEvent(None)
    assert s._fading


def test_render_drop_has_the_right_size():
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    img = splash_mod.render_drop(2)
    assert (img.width(), img.height()) == (drop_shapes.SIZE[0] * 2, drop_shapes.SIZE[1] * 2)
