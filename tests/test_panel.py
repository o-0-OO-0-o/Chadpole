"""The Chadpole window, driven headlessly with a fake camera."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from chadpole import dshow_controls as dc  # noqa: E402
from dshow_fakes import FakeIface  # noqa: E402


class FakeOpen:
    def __init__(self, controls, formats):
        self.name = "Fake Tadpole"
        self.controls = controls
        self.formats = formats
        self.closed = False

    def close(self):
        self.closed = True


class FakeBackend:
    def __init__(self, names=("Fake Tadpole",)):
        self._names = list(names)
        self.procamp = FakeIface(
            {0: (-64, 64, 1, 0, 2), 7: (2800, 6500, 10, 4600, 3)},
            {0: (10, 2), 7: (4600, 1)},
        )
        self.camera = FakeIface(
            {4: (-13, -1, 1, -6, 3), 6: (0, 255, 5, 0, 3)},
            {4: (-6, 1), 6: (40, 2)},
        )
        self.opened = []

    def names(self):
        return self._names

    def open(self, index):
        self.opened.append(index)
        formats = [
            {"index": 0, "media_type_str": "MJPG", "width": 3840, "height": 2160,
             "min_framerate": 5.0, "max_framerate": 30.0},
            {"index": 1, "media_type_str": "MJPG", "width": 1920, "height": 1080,
             "min_framerate": 5.0, "max_framerate": 30.0},
            {"index": 2, "media_type_str": "YUY2", "width": 1920, "height": 1080,
             "min_framerate": 5.0, "max_framerate": 10.0},
        ]
        return FakeOpen(dc.ControlDevice(self.procamp, self.camera), formats)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    return tmp_path


@pytest.fixture
def make_window(settings):
    from chadpole import panel as tadpole_panel

    app = QApplication.instance() or QApplication([])
    made = []

    def build(backend=None):
        w = tadpole_panel.ChadpoleWindow(backend or FakeBackend(), preview=False)
        made.append(w)
        return w

    yield build
    for w in made:
        w.close()


def test_rows_are_built_from_what_the_camera_reports(make_window):
    w = make_window()
    assert set(w.rows) == {"brightness", "wb", "exposure", "focus"}
    assert w.rows["wb"].auto is not None  # white balance can be automatic
    assert w.rows["brightness"].auto is None


def test_largest_size_up_to_1080p_is_preselected(make_window):
    w = make_window()
    assert w.formatBox.count() == 2  # 3840x2160 and 1920x1080, YUY2 duplicate hidden
    assert w.formatBox.currentData() == (1920, 1080)


def test_moving_a_slider_sets_the_camera_once_it_settles(make_window):
    w = make_window()
    backend = w.backend
    w.rows["brightness"].slider.setValue(100)  # position 100 -> -64 + 100 = 36
    w._apply_pending()
    assert backend.procamp.sets[-1] == (0, 36, dc.FLAG_MANUAL)


def test_auto_switch_hands_control_back_to_the_camera(make_window):
    w = make_window()
    row = w.rows["focus"]
    row.auto.setChecked(False)
    w._apply_pending()
    row.auto.setChecked(True)
    w._apply_pending()
    assert w.backend.camera.sets[-1][2] == dc.FLAG_AUTO
    assert not row.slider.isEnabled()


def test_reset_goes_to_the_camera_default(make_window):
    w = make_window()
    w.rows["wb"].slider.setValue(5)
    w.rows["wb"].reset_to_default()
    w._apply_pending()
    assert w.backend.procamp.sets[-1][:2] == (7, 4600)


def test_a_refused_control_is_disabled_and_reported(make_window):
    w = make_window()
    w.backend.procamp.refuse.add(0)
    w.rows["brightness"].slider.setValue(10)
    w._apply_pending()
    assert not w.rows["brightness"].isEnabled()
    assert "refused" in w.statusLabel.text()


def test_profiles_round_trip_and_snap_to_the_camera(make_window, settings):
    from chadpole import panel as tp

    w = make_window()
    w.rows["focus"].auto.setChecked(False)
    w.rows["focus"].slider.setValue(8)  # 8 * 5 = 40
    w._apply_pending()
    tp.save_profile("desk", w.current_values())
    assert tp.list_profiles() == ["desk", "last used"]
    # a hand-edited profile with an off-step value is snapped, not rejected
    tp.save_profile("edited", {"focus": {"value": 43, "auto": False}, "nonsense": {"value": 1}})
    assert "nonsense" not in tp.load_profile("edited")
    w.apply_values(tp.load_profile("edited"))
    assert w.backend.camera.sets[-1][:2] == (6, 45)


def test_last_settings_are_restored_on_the_next_start(make_window):
    first = make_window()
    first.rows["brightness"].slider.setValue(74)  # -64 + 74 = 10
    first.rows["brightness"].slider.setValue(84)  # 20
    first._apply_pending()
    second = make_window()  # a fresh window reads "last used"
    assert (0, 20, dc.FLAG_MANUAL) in second.backend.procamp.sets


def test_no_camera_shows_a_helpful_message(make_window):
    w = make_window(FakeBackend(names=()))
    assert "No camera found" in w.previewLabel.text()
    assert w.rows == {}


def test_several_cameras_and_no_tadpole_asks_the_user(make_window):
    w = make_window(FakeBackend(names=("Integrated Webcam", "Other Cam")))
    assert w.index is None
    assert "Pick your camera" in w.previewLabel.text()


def test_choose_camera_prefers_saved_then_tadpole_then_opal():
    from chadpole.panel import choose_camera

    names = ["Integrated Webcam", "Opal C1", "Opal Tadpole"]
    assert choose_camera(names) == 2
    assert choose_camera(names, saved="integrated") == 0
    assert choose_camera(["Cam A", "Opal C1"]) == 1
    assert choose_camera(["Only One"]) == 0
    assert choose_camera(["A", "B"]) is None


def test_profile_names_are_cleaned():
    from chadpole.panel import clean_profile_name

    assert clean_profile_name("../../evil?*") == "evil"
    assert clean_profile_name("  Stage light 2 ") == "Stage light 2"
    with pytest.raises(ValueError):
        from chadpole.panel import profile_path

        profile_path("???")


def test_copy_report_puts_the_camera_report_on_the_clipboard(make_window):
    w = make_window()
    w.copy_report()
    text = QApplication.clipboard().text()
    assert "Fake Tadpole" in text and "Exposure" in text


def test_the_window_has_the_shipped_icon(make_window):
    from chadpole.panel import ASSETS, app_icon

    assert (ASSETS / "icon-256.png").is_file() and (ASSETS / "icon.ico").is_file()
    assert not app_icon().isNull()
    assert not make_window().windowIcon().isNull()


def test_the_divider_moves_and_is_remembered(make_window, settings):
    from chadpole import panel as tp

    w = make_window()
    w.show()
    w.splitter.setSizes([600, 560])
    tp.save_splitter(w.splitter.sizes())
    assert tp.saved_splitter() == w.splitter.sizes()
    assert w.splitter.widget(1).minimumWidth() > 0 and not w.splitter.childrenCollapsible()
    (settings / "Chadpole" / "layout.json").write_text("{bad", encoding="utf-8")
    assert tp.saved_splitter() is None


def test_settings_from_the_old_app_name_are_carried_over(tmp_path, monkeypatch):
    from chadpole import paths

    monkeypatch.setenv("APPDATA", str(tmp_path))
    (tmp_path / "TadpoleControls" / "profiles").mkdir(parents=True)
    (tmp_path / "TadpoleControls" / "profiles" / "Desk.json").write_text("{}", encoding="utf-8")
    d = paths.settings_dir()
    assert d.name == "Chadpole"
    assert (d / "profiles" / "Desk.json").is_file()
    assert (tmp_path / "TadpoleControls").exists()  # the old folder is left alone
