"""Windows: what a camera lets software change, straight from DirectShow.

OpenCV can set a camera control but cannot say whether the camera has it, its
range, its default or whether it has an automatic mode. This module asks the
two DirectShow interfaces that UVC webcams use:

  IAMVideoProcAmp   brightness, contrast, hue, saturation, sharpness, gamma,
                    white balance, backlight compensation, gain
  IAMCameraControl  exposure, focus, zoom, iris, pan, tilt, roll

Everything that does not need Windows (the table, snapping a value to the
camera's step, formatting the report) works anywhere so it can be tested on any
machine. The COM calls are isolated in `open_device`.

Nothing here writes to the camera's firmware. Control values go to the driver
the same way the Windows camera settings page sends them.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

# Flag bits from DirectShow (strmif.h).
FLAG_AUTO = 0x1
FLAG_MANUAL = 0x2

PROCAMP = "procamp"
CAMERA = "camera"

# key: (interface, DirectShow property id, label, group)
CONTROLS: Dict[str, Tuple[str, int, str, str]] = {
    "brightness": (PROCAMP, 0, "Brightness", "Colour"),
    "contrast": (PROCAMP, 1, "Contrast", "Colour"),
    "hue": (PROCAMP, 2, "Hue", "Colour"),
    "saturation": (PROCAMP, 3, "Saturation", "Colour"),
    "sharpness": (PROCAMP, 4, "Sharpness", "Colour"),
    "gamma": (PROCAMP, 5, "Gamma", "Colour"),
    "wb": (PROCAMP, 7, "White balance", "Colour"),
    "backlight": (PROCAMP, 8, "Backlight", "Light"),
    "gain": (PROCAMP, 9, "Gain", "Light"),
    "exposure": (CAMERA, 4, "Exposure", "Light"),
    "iris": (CAMERA, 5, "Iris", "Light"),
    "focus": (CAMERA, 6, "Focus", "Focus"),
    "zoom": (CAMERA, 3, "Zoom", "Framing"),
    "pan": (CAMERA, 0, "Pan", "Framing"),
    "tilt": (CAMERA, 1, "Tilt", "Framing"),
    "roll": (CAMERA, 2, "Roll", "Framing"),
}

# Controls the camera uses as a log2 of seconds rather than a plain number.
LOG2_SECONDS = {"exposure"}


class ControlError(Exception):
    """The camera or Windows refused a control."""


@dataclass
class ControlInfo:
    key: str
    label: str
    group: str
    minimum: int
    maximum: int
    step: int
    default: int
    current: Optional[int] = None
    can_auto: bool = False
    can_manual: bool = True
    is_auto: Optional[bool] = None

    @property
    def settable(self) -> bool:
        return self.maximum > self.minimum or self.can_auto

    def snap(self, value: float) -> int:
        """Nearest value the camera will accept: inside the range, on its step."""
        step = self.step if self.step > 0 else 1
        v = min(max(int(round(value)), self.minimum), self.maximum)
        return self.minimum + int(round((v - self.minimum) / step)) * step

    def describe_value(self, value: Optional[int]) -> str:
        if value is None:
            return "?"
        if self.key in LOG2_SECONDS:
            return exposure_text(value)
        return str(value)


def exposure_seconds(value: int) -> float:
    """DirectShow exposure is log2(seconds): -6 is 1/64 s."""
    return 2.0 ** value


def exposure_text(value: int) -> str:
    s = exposure_seconds(value)
    if s >= 1:
        return f"{s:g} s"
    return f"1/{round(1 / s):d} s"


def exposure_from_seconds(seconds: float) -> int:
    return int(round(math.log2(max(seconds, 1e-6))))


class ControlDevice:
    """The controls of one camera. `procamp` and `camera` are the two COM
    interface objects (or fakes with the same GetRange/Get/Set methods); either
    may be None when the camera does not offer that interface."""

    def __init__(self, procamp=None, camera=None) -> None:
        self._ifaces = {PROCAMP: procamp, CAMERA: camera}

    def _iface(self, key: str):
        kind, prop, _label, _group = CONTROLS[key]
        return self._ifaces.get(kind), prop

    def probe(self) -> List[ControlInfo]:
        found: List[ControlInfo] = []
        for key, (_kind, _prop, label, group) in CONTROLS.items():
            iface, prop = self._iface(key)
            if iface is None:
                continue
            try:
                lo, hi, step, default, caps = iface.GetRange(prop)
            except Exception:
                continue  # this camera does not have the control
            info = ControlInfo(
                key=key, label=label, group=group,
                minimum=int(lo), maximum=int(hi), step=int(step), default=int(default),
                can_auto=bool(caps & FLAG_AUTO), can_manual=bool(caps & FLAG_MANUAL) or not caps,
            )
            try:
                value, flags = iface.Get(prop)
                info.current = int(value)
                info.is_auto = bool(flags & FLAG_AUTO)
            except Exception:
                pass
            found.append(info)
        return found

    def get(self, key: str) -> Tuple[int, bool]:
        iface, prop = self._iface(key)
        if iface is None:
            raise ControlError(f"{key}: this camera does not offer it")
        try:
            value, flags = iface.Get(prop)
        except Exception as e:
            raise ControlError(f"{key}: {e}") from e
        return int(value), bool(flags & FLAG_AUTO)

    def set(self, key: str, value: Optional[int] = None, auto: bool = False) -> None:
        """Set a control to a value, or hand it back to the camera (auto=True)."""
        iface, prop = self._iface(key)
        if iface is None:
            raise ControlError(f"{key}: this camera does not offer it")
        try:
            if auto:
                # The value is ignored in auto mode, but the call needs one.
                try:
                    current, _ = iface.Get(prop)
                except Exception:
                    current = 0
                iface.Set(prop, int(current), FLAG_AUTO)
            else:
                if value is None:
                    raise ControlError(f"{key}: no value given")
                iface.Set(prop, int(value), FLAG_MANUAL)
        except ControlError:
            raise
        except Exception as e:
            raise ControlError(f"{key}: the camera refused ({e})") from e


# ---- reports --------------------------------------------------------------


@dataclass
class ProbeReport:
    camera: str
    formats: List[dict] = field(default_factory=list)
    controls: List[ControlInfo] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "camera": self.camera,
            "formats": self.formats,
            "controls": [asdict(c) for c in self.controls],
            "notes": self.notes,
        }

    def as_json(self) -> str:
        return json.dumps(self.as_dict(), indent=2)

    def as_text(self) -> str:
        lines = [f"Camera: {self.camera}", ""]
        if self.formats:
            lines.append("Formats the driver offers (what Windows apps can ask for):")
            seen = set()
            for f in self.formats:
                row = (f["media_type_str"], f["width"], f["height"])
                if row in seen:
                    continue
                seen.add(row)
                lines.append(
                    f"  {f['width']}x{f['height']}  {f['media_type_str']:<8} "
                    f"{f['min_framerate']:.0f}-{f['max_framerate']:.0f} fps"
                )
            lines.append("")
        if self.controls:
            lines.append("Controls (min..max, step, default, current):")
            for c in self.controls:
                rng = f"{c.describe_value(c.minimum)}..{c.describe_value(c.maximum)}"
                auto = ""
                if c.can_auto:
                    auto = "  auto-capable" + (" (now auto)" if c.is_auto else "")
                if not c.settable:
                    auto += "  (fixed)"
                lines.append(
                    f"  {c.label:<24} {rng:<22} step {c.step:<4} "
                    f"default {c.describe_value(c.default):<10} "
                    f"now {c.describe_value(c.current)}{auto}"
                )
        else:
            lines.append("No adjustable controls were reported.")
        for n in self.notes:
            lines += ["", n]
        return "\n".join(lines)


# ---- Windows-only part ----------------------------------------------------

_IIDS = {
    PROCAMP: "{C6E13360-30AC-11D0-A18C-00A0C9118956}",
    CAMERA: "{C6E13370-30AC-11D0-A18C-00A0C9118956}",
}
_interfaces: Dict[str, type] = {}


def com_interfaces() -> Dict[str, type]:
    """The two COM interface classes, built on first use (needs comtypes)."""
    if _interfaces:
        return _interfaces
    from ctypes import HRESULT, POINTER, c_long

    from comtypes import COMMETHOD, GUID, IUnknown

    def build(name: str, iid: str) -> type:
        return type(
            name,
            (IUnknown,),
            {
                "_case_insensitive_": True,
                "_iid_": GUID(iid),
                "_idlflags_": [],
                "_methods_": [
                    COMMETHOD(
                        [], HRESULT, "GetRange",
                        (["in"], c_long, "Property"),
                        (["out"], POINTER(c_long), "pMin"),
                        (["out"], POINTER(c_long), "pMax"),
                        (["out"], POINTER(c_long), "pSteppingDelta"),
                        (["out"], POINTER(c_long), "pDefault"),
                        (["out"], POINTER(c_long), "pCapsFlags"),
                    ),
                    COMMETHOD(
                        [], HRESULT, "Set",
                        (["in"], c_long, "Property"),
                        (["in"], c_long, "lValue"),
                        (["in"], c_long, "Flags"),
                    ),
                    COMMETHOD(
                        [], HRESULT, "Get",
                        (["in"], c_long, "Property"),
                        (["out"], POINTER(c_long), "lValue"),
                        (["out"], POINTER(c_long), "Flags"),
                    ),
                ],
            },
        )

    _interfaces[PROCAMP] = build("IAMVideoProcAmp", _IIDS[PROCAMP])
    _interfaces[CAMERA] = build("IAMCameraControl", _IIDS[CAMERA])
    return _interfaces


class OpenDevice:
    """A camera opened for control. Keep it alive while you use `.controls`."""

    def __init__(self, graph, name: str, controls: ControlDevice, formats: List[dict]):
        self._graph = graph
        self.name = name
        self.controls = controls
        self.formats = formats

    def close(self) -> None:
        self._graph = None


def open_device(index: int) -> OpenDevice:
    """Open the DirectShow camera at `index` (see devices.list_devices)."""
    import comtypes

    try:
        comtypes.CoInitialize()
    except OSError:
        pass
    from pygrabber.dshow_graph import FilterGraph

    graph = FilterGraph()
    names = graph.get_input_devices()
    if not 0 <= index < len(names):
        raise ControlError("no camera at that position")
    graph.add_video_input_device(index)
    source = graph.get_input_device()
    ifaces = com_interfaces()
    handles = {}
    for kind, cls in ifaces.items():
        try:
            handles[kind] = source.instance.QueryInterface(cls)
        except Exception:
            handles[kind] = None
    try:
        formats = source.get_formats()
    except Exception:
        formats = []
    return OpenDevice(
        graph, names[index],
        ControlDevice(handles.get(PROCAMP), handles.get(CAMERA)), formats,
    )


def probe_camera(index: int) -> ProbeReport:
    dev = open_device(index)
    try:
        report = ProbeReport(camera=dev.name, formats=dev.formats, controls=dev.controls.probe())
    finally:
        dev.close()
    if not report.controls:
        report.notes.append(
            "Windows reported no adjustable controls for this camera. Either it "
            "has none, or its driver hides them. The Windows camera settings page "
            "(Settings > Bluetooth & devices > Cameras) shows the same list."
        )
    return report
