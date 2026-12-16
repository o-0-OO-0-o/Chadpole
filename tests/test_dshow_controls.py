"""The camera-control table and report, tested against a fake camera so they
run on any machine. The real COM calls are only checked for construction on
Windows."""

import json
import sys

import pytest

from dshow_fakes import FakeIface
from tadpole_controls import dshow_controls as dc


def make_device():
    procamp = FakeIface(
        {0: (-64, 64, 1, 0, 2), 1: (0, 95, 1, 32, 2), 7: (2800, 6500, 10, 4600, 3)},
        {0: (10, 2), 1: (32, 2), 7: (4600, 1)},
    )
    camera = FakeIface(
        {4: (-13, -1, 1, -6, 3), 6: (0, 255, 5, 0, 3), 3: (100, 400, 10, 100, 2)},
        {4: (-6, 1), 6: (40, 2), 3: (100, 2)},
    )
    return dc.ControlDevice(procamp, camera), procamp, camera


def test_probe_lists_only_supported_controls():
    dev, _, _ = make_device()
    keys = [c.key for c in dev.probe()]
    assert keys == ["brightness", "contrast", "wb", "exposure", "focus", "zoom"]


def test_probe_reads_range_default_current_and_auto():
    dev, _, _ = make_device()
    by = {c.key: c for c in dev.probe()}
    wb = by["wb"]
    assert (wb.minimum, wb.maximum, wb.step, wb.default, wb.current) == (2800, 6500, 10, 4600, 4600)
    assert wb.can_auto and wb.can_manual and wb.is_auto is True
    assert by["brightness"].can_auto is False
    assert by["focus"].is_auto is False and by["focus"].can_auto is True


def test_probe_with_no_interfaces_is_empty():
    assert dc.ControlDevice().probe() == []


def test_probe_survives_a_camera_that_cannot_report_its_value():
    procamp = FakeIface({0: (0, 10, 1, 5, 2)})  # GetRange works, Get raises
    (info,) = dc.ControlDevice(procamp, None).probe()
    assert info.current is None and info.is_auto is None


def test_set_manual_value_uses_manual_flag():
    dev, procamp, _ = make_device()
    dev.set("brightness", 20)
    assert procamp.sets[-1] == (0, 20, dc.FLAG_MANUAL)


def test_set_auto_keeps_the_value_and_uses_auto_flag():
    dev, _, camera = make_device()
    dev.set("focus", auto=True)
    assert camera.sets[-1] == (6, 40, dc.FLAG_AUTO)


def test_set_unknown_or_refused_control_raises_control_error():
    dev, procamp, _ = make_device()
    with pytest.raises(dc.ControlError):
        dc.ControlDevice(None, None).set("brightness", 1)
    procamp.refuse.add(0)
    with pytest.raises(dc.ControlError):
        dev.set("brightness", 1)
    with pytest.raises(dc.ControlError):
        dev.set("contrast")  # no value and not auto


def test_snap_stays_in_range_and_on_step():
    info = dc.ControlInfo("focus", "Focus", "Focus", 0, 255, 5, 0)
    assert info.snap(-10) == 0
    assert info.snap(1000) == 255
    assert info.snap(42) == 40
    assert info.snap(43) == 45
    odd = dc.ControlInfo("wb", "WB", "Colour", 2800, 6500, 10, 4600)
    assert odd.snap(4604) == 4600 and odd.snap(4606) == 4610


def test_fixed_control_is_not_settable():
    fixed = dc.ControlInfo("gamma", "Gamma", "Colour", 100, 100, 1, 100)
    assert not fixed.settable
    assert dc.ControlInfo("gamma", "Gamma", "Colour", 100, 100, 1, 100, can_auto=True).settable


def test_exposure_is_log2_seconds():
    assert dc.exposure_text(-6) == "1/64 s"
    assert dc.exposure_text(0) == "1 s"
    assert dc.exposure_from_seconds(1 / 64) == -6
    assert dc.exposure_from_seconds(0) == dc.exposure_from_seconds(1e-6)


def test_report_text_and_json():
    dev, _, _ = make_device()
    rep = dc.ProbeReport(
        camera="Test Cam",
        formats=[
            {"index": 0, "media_type_str": "MJPG", "width": 1920, "height": 1080,
             "min_framerate": 5.0, "max_framerate": 30.0},
            {"index": 1, "media_type_str": "MJPG", "width": 1920, "height": 1080,
             "min_framerate": 5.0, "max_framerate": 30.0},
        ],
        controls=dev.probe(),
    )
    text = rep.as_text()
    assert "Test Cam" in text and "1920x1080" in text
    assert text.count("1920x1080") == 1  # duplicate formats are listed once
    assert "Exposure" in text and "1/8192 s..1/2 s" in text
    assert "auto-capable" in text
    data = json.loads(rep.as_json())
    assert data["camera"] == "Test Cam" and len(data["controls"]) == 6


def test_empty_report_says_so():
    assert "No adjustable controls" in dc.ProbeReport(camera="x").as_text()


@pytest.mark.skipif(sys.platform != "win32", reason="COM interfaces need Windows")
def test_com_interfaces_construct_on_windows():
    ifaces = dc.com_interfaces()
    assert set(ifaces) == {dc.PROCAMP, dc.CAMERA}
    assert str(ifaces[dc.PROCAMP]._iid_).upper() == dc._IIDS[dc.PROCAMP]
    assert str(ifaces[dc.CAMERA]._iid_).upper() == dc._IIDS[dc.CAMERA]
