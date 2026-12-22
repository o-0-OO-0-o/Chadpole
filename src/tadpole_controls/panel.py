"""Tadpole Controls: a camera-only settings app for Windows.

It talks to the camera through the same DirectShow controls the Windows camera
settings page uses, and nothing else. There is no engine, no virtual camera, no
OBS and no network. Whatever it changes is changed in the camera's driver, so
other apps see the result.

The sliders are built from what the camera reports (see the camera report), so
a control the Tadpole does not offer simply does not appear.

Run it with `tadpole-controls` (or `python -m tadpole_controls.panel`).
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
    QInputDialog, QLabel, QMainWindow, QPushButton, QScrollArea, QSlider,
    QSplitter, QVBoxLayout, QWidget,
)

from tadpole_controls import paths
from tadpole_controls.dshow_controls import (
    CONTROLS, ControlDevice, ControlError, ControlInfo, ProbeReport,
)

TITLE = "Tadpole Controls"
ASSETS = Path(__file__).resolve().parent / "assets"


def app_icon() -> QIcon:
    """The window and taskbar icon (a pixel-art drop). Empty if the file is missing."""
    path = ASSETS / "icon-256.png"
    return QIcon(str(path)) if path.is_file() else QIcon()


GROUP_ORDER = ["Light", "Colour", "Focus", "Framing"]
APPLY_DELAY_MS = 40
AUTO_POLL_MS = 1000

# An original dark theme. It is not Opal's.
STYLE = """
QWidget { background:#15171c; color:#e4e1da; font-size:13px; }
QMainWindow, QScrollArea { background:#15171c; }
QGroupBox { border:1px solid #2a2e37; border-radius:8px; margin-top:14px; padding:12px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left:12px; padding:0 6px; color:#e9a84a; font-weight:600; }
QLabel#preview { background:#0b0c0f; border-radius:8px; color:#6d7380; }
QLabel#hint { color:#8b909c; }
QPushButton { background:#232731; border:1px solid #333845; border-radius:6px; padding:6px 12px; }
QPushButton:hover { background:#2c313d; }
QPushButton:disabled { color:#5d626d; }
QComboBox { background:#232731; border:1px solid #333845; border-radius:6px; padding:4px 8px; }
QComboBox QAbstractItemView { background:#232731; selection-background-color:#3a3320; }
QCheckBox::indicator { width:14px; height:14px; border:1px solid #4a4f5b; border-radius:3px; background:#232731; }
QCheckBox::indicator:checked { background:#e9a84a; border-color:#e9a84a; }
QSlider::groove:horizontal { height:4px; background:#2a2e37; border-radius:2px; }
QSlider::sub-page:horizontal { background:#e9a84a; border-radius:2px; }
QSlider::handle:horizontal { background:#f4efe6; width:14px; margin:-6px 0; border-radius:7px; }
QSlider:disabled::sub-page:horizontal { background:#4a4f5b; }
"""


# ---- settings and profiles (no Qt, easy to test) -----------------------------


def settings_dir() -> Path:
    return paths.settings_dir()


_NAME_OK = re.compile(r"[^\w .-]", re.UNICODE)


def clean_profile_name(name: str) -> str:
    return _NAME_OK.sub("", name).strip().strip(".")[:60]


def profile_path(name: str) -> Path:
    clean = clean_profile_name(name)
    if not clean:
        raise ValueError("a profile needs a name")
    return settings_dir() / "profiles" / f"{clean}.json"


def list_profiles() -> List[str]:
    d = settings_dir() / "profiles"
    return sorted(p.stem for p in d.glob("*.json")) if d.is_dir() else []


def save_profile(name: str, values: Dict[str, dict]) -> Path:
    path = profile_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(values, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return path


def load_profile(name: str) -> Dict[str, dict]:
    try:
        data = json.loads(profile_path(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return clean_values(data)


def clean_values(data) -> Dict[str, dict]:
    """Keep only entries that look like {"value": int|None, "auto": bool} for
    controls we know; anything else in a hand-edited file is ignored."""
    out: Dict[str, dict] = {}
    if not isinstance(data, dict):
        return out
    for key, entry in data.items():
        if key not in CONTROLS or not isinstance(entry, dict):
            continue
        value = entry.get("value")
        out[key] = {
            "value": int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None,
            "auto": bool(entry.get("auto", False)),
        }
    return out


def choose_camera(names: List[str], saved: Optional[str] = None) -> Optional[int]:
    """Which camera to open first: the one saved last time, then anything named
    Tadpole, then anything named Opal, else the only camera there is."""
    lower = [n.lower() for n in names]
    for wanted in (saved, "tadpole", "opal"):
        if wanted:
            for i, n in enumerate(lower):
                if wanted.lower() in n:
                    return i
    return 0 if len(names) == 1 else None


def saved_splitter() -> Optional[List[int]]:
    try:
        sizes = json.loads((settings_dir() / "layout.json").read_text(encoding="utf-8"))["splitter"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    ok = isinstance(sizes, list) and len(sizes) == 2 and all(isinstance(v, int) and v > 0 for v in sizes)
    return sizes if ok else None


def save_splitter(sizes: List[int]) -> None:
    try:
        (settings_dir() / "layout.json").write_text(json.dumps({"splitter": list(sizes)}), encoding="utf-8")
    except OSError:
        pass


def saved_camera() -> Optional[str]:
    try:
        text = (settings_dir() / "camera.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def save_camera(name: str) -> None:
    (settings_dir() / "camera.txt").write_text(name.strip() + "\n", encoding="utf-8")


# ---- the camera side ---------------------------------------------------------


class WindowsBackend:
    """Real cameras: DirectShow for the controls, OpenCV for the preview."""

    def names(self) -> List[str]:
        from tadpole_controls.devices import list_devices

        return list_devices()

    def open(self, index: int):
        from tadpole_controls.dshow_controls import open_device

        return open_device(index)


class Bridge(QObject):
    frame = Signal(object)  # QImage
    delivered = Signal(int, int)  # width, height actually received
    failed = Signal(str)


class PreviewThread(threading.Thread):
    """Shows what the camera delivers. Separate from the controls: it only
    reads frames."""

    def __init__(self, bridge: Bridge, index: int, width: int, height: int):
        super().__init__(daemon=True)
        self.bridge, self.index, self.width, self.height = bridge, index, width, height
        self.stop_event = threading.Event()
        self.last_bgr = None
        self._lock = threading.Lock()

    def latest(self):
        with self._lock:
            return None if self.last_bgr is None else self.last_bgr.copy()

    def run(self) -> None:
        import cv2

        cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            self.bridge.failed.emit("Windows would not open the camera for the preview. Is another app using it?")
            return
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        reported = None
        try:
            while not self.stop_event.is_set():
                ok, bgr = cap.read()
                if not ok or bgr is None:
                    self.stop_event.wait(0.05)
                    continue
                h, w = bgr.shape[:2]
                if (w, h) != reported:
                    reported = (w, h)
                    self.bridge.delivered.emit(w, h)
                with self._lock:
                    self.last_bgr = bgr
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                image = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888).copy()
                self.bridge.frame.emit(image)
        finally:
            cap.release()


# ---- widgets -----------------------------------------------------------------


class ControlRow(QWidget):
    """One control: slider, value, optional auto switch and a reset button."""

    changed = Signal(str, object, bool)  # key, value (None in auto), auto

    def __init__(self, info: ControlInfo):
        super().__init__()
        self.info = info
        self._busy = False
        self._steps = max((info.maximum - info.minimum) // max(info.step, 1), 0)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self._steps)
        self.slider.setMinimumWidth(110)
        self.slider.setEnabled(info.settable and info.maximum > info.minimum)
        self.slider.valueChanged.connect(self._moved)
        self.valueLabel = QLabel("")
        self.valueLabel.setFixedWidth(64)
        self.valueLabel.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.valueLabel)
        self.auto: Optional[QCheckBox] = None
        if info.can_auto:
            self.auto = QCheckBox("Auto")
            self.auto.setFixedWidth(56)
            self.auto.toggled.connect(self._auto_toggled)
            lay.addWidget(self.auto)
        else:
            lay.addSpacing(56 + lay.spacing())  # keep the sliders lined up
        self.reset = QPushButton("Reset")
        self.reset.setFixedWidth(64)
        self.reset.setToolTip("Back to the camera's default")
        self.reset.clicked.connect(self.reset_to_default)
        lay.addWidget(self.reset)
        self.show_state(info.current if info.current is not None else info.default, bool(info.is_auto))

    # slider position <-> camera value
    def _to_value(self, pos: int) -> int:
        return self.info.minimum + pos * max(self.info.step, 1)

    def _to_pos(self, value: int) -> int:
        step = max(self.info.step, 1)
        return min(max(round((value - self.info.minimum) / step), 0), self._steps)

    def show_state(self, value: Optional[int], auto: bool) -> None:
        """Update what is shown without telling anyone it changed."""
        self._busy = True
        try:
            if value is not None:
                self.slider.setValue(self._to_pos(value))
                self.valueLabel.setText(self.info.describe_value(self.info.snap(value)))
            if self.auto is not None:
                self.auto.setChecked(auto)
            if self.info.maximum > self.info.minimum:
                self.slider.setEnabled(not auto)
        finally:
            self._busy = False

    def value(self) -> int:
        return self._to_value(self.slider.value())

    def is_auto(self) -> bool:
        return bool(self.auto is not None and self.auto.isChecked())

    def _moved(self, pos: int) -> None:
        value = self._to_value(pos)
        self.valueLabel.setText(self.info.describe_value(value))
        if not self._busy:
            self.changed.emit(self.info.key, value, False)

    def _auto_toggled(self, on: bool) -> None:
        self.slider.setEnabled(not on and self.info.maximum > self.info.minimum)
        if not self._busy:
            self.changed.emit(self.info.key, None if on else self.value(), on)

    def reset_to_default(self) -> None:
        self.show_state(self.info.default, False)
        self.changed.emit(self.info.key, self.info.default, False)

    def mark_unavailable(self, why: str) -> None:
        self.setEnabled(False)
        self.setToolTip(why)


class TadpoleWindow(QMainWindow):
    def __init__(self, backend=None, preview: bool = True) -> None:
        super().__init__()
        self.setWindowTitle(TITLE)
        self.setWindowIcon(app_icon())
        self.resize(1180, 740)
        self.setStyleSheet(STYLE)
        self.backend = backend or WindowsBackend()
        self.preview_enabled = preview
        self.bridge = Bridge()
        self.bridge.frame.connect(self._show_frame)
        self.bridge.delivered.connect(self._delivered)
        self.bridge.failed.connect(self._preview_failed)
        self.device = None
        self.rows: Dict[str, ControlRow] = {}
        self.names: List[str] = []
        self.index: Optional[int] = None
        self.preview_thread: Optional[PreviewThread] = None
        self._pending: Dict[str, tuple] = {}
        self._flush = QTimer(self, singleShot=True, interval=APPLY_DELAY_MS)
        self._flush.timeout.connect(self._apply_pending)
        self._poll = QTimer(self, interval=AUTO_POLL_MS)
        self._poll.timeout.connect(self._refresh_auto_rows)
        self._loading = False

        # left: preview and actions
        self.previewLabel = QLabel("Looking for the camera...")
        self.previewLabel.setObjectName("preview")
        self.previewLabel.setAlignment(Qt.AlignCenter)
        self.previewLabel.setMinimumSize(480, 270)
        self.cameraBox = QComboBox()
        self.cameraBox.activated.connect(self._camera_picked)
        self.formatBox = QComboBox()
        self.formatBox.activated.connect(self._format_picked)
        self.deliveredLabel = QLabel("")
        self.deliveredLabel.setObjectName("hint")
        self.previewButton = QPushButton("Preview on")
        self.previewButton.setCheckable(True)
        self.previewButton.setChecked(preview)
        self.previewButton.toggled.connect(self._preview_toggled)
        self.photoButton = QPushButton("Take photo")
        self.photoButton.clicked.connect(self.take_photo)
        self.reportButton = QPushButton("Copy camera report")
        self.reportButton.setToolTip("Copies what the camera reports, to paste into a message")
        self.reportButton.clicked.connect(self.copy_report)
        self.refreshButton = QPushButton("Refresh")
        self.refreshButton.clicked.connect(self.reload_cameras)
        self.statusLabel = QLabel("")
        self.statusLabel.setObjectName("hint")
        self.statusLabel.setWordWrap(True)

        left = QVBoxLayout()
        left.addWidget(self.previewLabel, 1)
        left.addWidget(self.deliveredLabel)
        row = QHBoxLayout()
        for w in (self.previewButton, self.photoButton, self.reportButton):
            row.addWidget(w)
        left.addLayout(row)
        left.addWidget(self.statusLabel)

        # right: camera choice, profiles, controls
        self.profileBox = QComboBox()
        self.profileBox.activated.connect(self._profile_picked)
        self.saveButton = QPushButton("Save as...")
        self.saveButton.clicked.connect(self.save_current_profile)
        self.resetAll = QPushButton("Reset all")
        self.resetAll.clicked.connect(self.reset_all)
        self.restoreBox = QCheckBox("Restore my last settings when this app starts")
        self.restoreBox.setChecked(True)

        self.controlsHost = QWidget()
        self.controlsLayout = QVBoxLayout(self.controlsHost)
        self.controlsLayout.setAlignment(Qt.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.controlsHost)

        right = QVBoxLayout()
        top = QHBoxLayout()
        top.addWidget(self.cameraBox, 1)
        top.addWidget(self.refreshButton)
        right.addLayout(top)
        right.addWidget(self.formatBox)
        prof = QHBoxLayout()
        prof.addWidget(QLabel("Profile"))
        prof.addWidget(self.profileBox, 1)
        prof.addWidget(self.saveButton)
        prof.addWidget(self.resetAll)
        right.addLayout(prof)
        right.addWidget(self.restoreBox)
        right.addWidget(scroll, 1)

        # A draggable divider: the controls panel can be made wider or narrower,
        # and the position is remembered between runs.
        leftBox, rightBox = QWidget(), QWidget()
        leftBox.setLayout(left)
        rightBox.setLayout(right)
        leftBox.setMinimumWidth(320)
        rightBox.setMinimumWidth(380)
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(8)
        self.splitter.addWidget(leftBox)
        self.splitter.addWidget(rightBox)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes(saved_splitter() or [700, 480])
        self.splitter.splitterMoved.connect(lambda *_: save_splitter(self.splitter.sizes()))
        self.setCentralWidget(self.splitter)
        self.reload_cameras()

    # -- cameras ---------------------------------------------------------------

    def reload_cameras(self) -> None:
        self._close_device()
        try:
            self.names = self.backend.names()
        except Exception as e:  # noqa: BLE001 - a missing driver must not crash the window
            self.names = []
            self._say(f"Could not list cameras: {e}")
        self.cameraBox.clear()
        self.cameraBox.addItems(self.names or ["(no camera found)"])
        self.refresh_profiles()
        index = choose_camera(self.names, saved_camera())
        if index is None:
            self.index = None
            if self.names:
                self.previewLabel.setText("Pick your camera in the list above.")
            else:
                self.previewLabel.setText("No camera found.\nPlug it in and press Refresh.")
            return
        self.cameraBox.setCurrentIndex(index)
        self.open_camera(index)

    def _camera_picked(self, index: int) -> None:
        if 0 <= index < len(self.names):
            save_camera(self.names[index])
            self.open_camera(index)

    def open_camera(self, index: int) -> None:
        self._close_device()
        self.index = index
        try:
            self.device = self.backend.open(index)
        except Exception as e:  # noqa: BLE001
            self.device = None
            self._say(f"Could not read the camera's controls: {e}")
            self.previewLabel.setText("The camera's controls could not be read.")
            return
        self._fill_formats(self.device.formats)
        self._build_rows(self.device.controls.probe())
        if self.restoreBox.isChecked():
            self._restore_last()
        self._poll.start()
        if self.preview_enabled and self.previewButton.isChecked():
            self.start_preview()
        else:
            self.previewLabel.setText("Preview is off. The controls still work.")

    def _close_device(self) -> None:
        self._poll.stop()
        self.stop_preview()
        if self.device is not None:
            try:
                self.device.close()
            except Exception:  # noqa: BLE001
                pass
        self.device = None
        self._clear_rows()
        self.formatBox.clear()

    # -- controls --------------------------------------------------------------

    def _clear_rows(self) -> None:
        self.rows.clear()
        while self.controlsLayout.count():
            item = self.controlsLayout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _build_rows(self, infos: List[ControlInfo]) -> None:
        self._clear_rows()
        if not infos:
            note = QLabel(
                "Windows reported no adjustable controls for this camera.\n"
                "Use Copy camera report and send it along so we can see why."
            )
            note.setObjectName("hint")
            note.setWordWrap(True)
            self.controlsLayout.addWidget(note)
            return
        groups: Dict[str, List[ControlInfo]] = {}
        for info in infos:
            groups.setdefault(info.group, []).append(info)
        for name in GROUP_ORDER + [g for g in groups if g not in GROUP_ORDER]:
            if name not in groups:
                continue
            box = QGroupBox(name)
            form = QFormLayout(box)
            for info in groups[name]:
                row = ControlRow(info)
                row.changed.connect(self._row_changed)
                self.rows[info.key] = row
                label = QLabel(info.label)
                label.setMinimumWidth(110)
                form.addRow(label, row)
            self.controlsLayout.addWidget(box)

    def _row_changed(self, key: str, value, auto: bool) -> None:
        self._pending[key] = (value, auto)
        self._flush.start()

    def _apply_pending(self) -> None:
        if self.device is None:
            self._pending.clear()
            return
        pending, self._pending = self._pending, {}
        for key, (value, auto) in pending.items():
            try:
                self.device.controls.set(key, value, auto=auto)
            except ControlError as e:
                self._say(str(e))
                row = self.rows.get(key)
                if row is not None:
                    row.mark_unavailable(str(e))
        self._remember()

    def _refresh_auto_rows(self) -> None:
        """Show what the camera picked for controls that are on auto."""
        if self.device is None:
            return
        for key, row in self.rows.items():
            if row.is_auto() and row.isEnabled():
                try:
                    value, auto = self.device.controls.get(key)
                except ControlError:
                    continue
                row.show_state(value, auto)

    def current_values(self) -> Dict[str, dict]:
        return {
            key: {"value": None if row.is_auto() else row.value(), "auto": row.is_auto()}
            for key, row in self.rows.items()
            if row.isEnabled()
        }

    def apply_values(self, values: Dict[str, dict]) -> None:
        for key, entry in values.items():
            row = self.rows.get(key)
            if row is None or not row.isEnabled():
                continue
            value = row.info.snap(entry["value"]) if entry.get("value") is not None else None
            auto = bool(entry.get("auto")) and row.info.can_auto
            row.show_state(value if value is not None else row.info.current, auto)
            try:
                self.device.controls.set(key, value, auto=auto)
            except ControlError as e:
                self._say(str(e))
                row.mark_unavailable(str(e))

    def reset_all(self) -> None:
        for row in self.rows.values():
            if row.isEnabled():
                row.reset_to_default()

    # -- profiles --------------------------------------------------------------

    def refresh_profiles(self) -> None:
        self.profileBox.clear()
        self.profileBox.addItem("(choose)")
        self.profileBox.addItems(list_profiles())

    def _profile_picked(self, index: int) -> None:
        if index <= 0 or self.device is None:
            return
        self.apply_values(load_profile(self.profileBox.itemText(index)))
        self._remember()

    def save_current_profile(self) -> None:
        name, ok = QInputDialog.getText(self, TITLE, "Name for this profile:")
        if not ok or not clean_profile_name(name):
            return
        save_profile(name, self.current_values())
        self.refresh_profiles()
        self.profileBox.setCurrentText(clean_profile_name(name))
        self._say(f"Saved profile {clean_profile_name(name)!r}.")

    def _remember(self) -> None:
        if self.rows:
            try:
                save_profile("last used", self.current_values())
            except OSError:
                pass

    def _restore_last(self) -> None:
        last = load_profile("last used")
        if last:
            self.apply_values(last)

    # -- preview ---------------------------------------------------------------

    def _fill_formats(self, formats: List[dict]) -> None:
        seen, items = set(), []
        for f in formats:
            key = (f["width"], f["height"])
            if key not in seen:
                seen.add(key)
                items.append(key)
        items.sort(key=lambda s: s[0] * s[1], reverse=True)
        self.formatBox.clear()
        for w, h in items:
            self.formatBox.addItem(f"{w} x {h}", (w, h))
        # Start at the largest size up to 1080p: a safe, quick preview.
        for i, (w, h) in enumerate(items):
            if w <= 1920 and h <= 1080:
                self.formatBox.setCurrentIndex(i)
                break

    def _format_picked(self, _index: int) -> None:
        if self.preview_enabled and self.previewButton.isChecked():
            self.start_preview()

    def _wanted_size(self):
        data = self.formatBox.currentData()
        return data if data else (1280, 720)

    def start_preview(self) -> None:
        self.stop_preview()
        if self.index is None:
            return
        w, h = self._wanted_size()
        self.preview_thread = PreviewThread(self.bridge, self.index, w, h)
        self.preview_thread.start()

    def stop_preview(self) -> None:
        if self.preview_thread is not None:
            self.preview_thread.stop_event.set()
            self.preview_thread.join(timeout=2.0)
            self.preview_thread = None

    def _preview_toggled(self, on: bool) -> None:
        self.previewButton.setText("Preview on" if on else "Preview off")
        if on and self.device is not None:
            self.start_preview()
        else:
            self.stop_preview()
            self.previewLabel.setText("Preview is off. The controls still work.")

    def _show_frame(self, image: QImage) -> None:
        from PySide6.QtGui import QPixmap

        pix = QPixmap.fromImage(image).scaled(
            self.previewLabel.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.previewLabel.setPixmap(pix)

    def _delivered(self, w: int, h: int) -> None:
        self.deliveredLabel.setText(f"The camera is delivering {w} x {h}.")

    def _preview_failed(self, message: str) -> None:
        self._say(message)
        self.previewLabel.setText(message)

    def take_photo(self) -> None:
        import cv2

        frame = self.preview_thread.latest() if self.preview_thread else None
        if frame is None:
            self._say("Turn the preview on first; a photo is saved from it.")
            return
        folder = Path.home() / "Pictures" / "Tadpole"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / time.strftime("tadpole-%Y%m%d-%H%M%S.png")
        ok, data = cv2.imencode(".png", frame)
        if not ok:
            self._say("Could not encode the photo.")
            return
        path.write_bytes(data.tobytes())  # not cv2.imwrite: it fails on non-ASCII paths
        self._say(f"Saved {path}")

    def copy_report(self) -> None:
        if self.device is None:
            self._say("No camera is open.")
            return
        report = ProbeReport(
            camera=self.device.name, formats=self.device.formats,
            controls=self.device.controls.probe(),
        )
        QApplication.clipboard().setText(report.as_text())
        self._say("Camera report copied. Paste it into a message.")

    def _say(self, text: str) -> None:
        self.statusLabel.setText(text)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt name
        self._remember()
        self._close_device()
        super().closeEvent(event)


def write_report(path: str, wanted: Optional[str] = None) -> int:
    """Write the camera report to a file without opening a window."""
    from tadpole_controls.devices import list_devices
    from tadpole_controls.dshow_controls import probe_camera

    names = list_devices()
    index = choose_camera(names, wanted or saved_camera())
    if index is None:
        text = "No camera chosen. The cameras Windows sees:\n" + "\n".join(
            f"  {i}: {n}" for i, n in enumerate(names)
        )
    else:
        text = probe_camera(index).as_text()
    Path(path).write_text(text + "\n", encoding="utf-8")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv[1:])
    args_for_qt = [a for a in args if a != "--no-splash"]
    if args[:1] == ["--report-file"] and len(args) >= 2:
        return write_report(args[1], args[2] if len(args) > 2 else None)
    if sys.platform == "win32":
        try:  # own taskbar identity, so the taskbar shows our icon and groups our windows
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TadpoleControls.App")
        except Exception:  # noqa: BLE001 - cosmetic only
            pass
    app = QApplication([TITLE] + args_for_qt)
    app.setApplicationName(TITLE)
    app.setWindowIcon(app_icon())
    window = TadpoleWindow()
    selftest = bool(os.environ.get("TADPOLE_PANEL_SELFTEST"))
    splash = None
    if not selftest and "--no-splash" not in args and not os.environ.get("TADPOLE_NO_SPLASH"):
        # Open the window invisible, cover it with the splash, then fade the splash away.
        from .splash import Splash

        window.setWindowOpacity(0.0)
        window.show()
        app.processEvents()
        splash = Splash(window.frameGeometry())
        splash.show()
        app.processEvents()
        window.setWindowOpacity(1.0)
    else:
        window.show()
    if selftest:
        QTimer.singleShot(2500, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
