"""Where the app keeps its settings (per user, never shared)."""

import os
from pathlib import Path

APP = "TadpoleControls"


def config_home() -> Path:
    """The folder that holds the app's settings folder: %APPDATA% on Windows."""
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def settings_dir() -> Path:
    d = config_home() / APP
    d.mkdir(parents=True, exist_ok=True)
    return d
