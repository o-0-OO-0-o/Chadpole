"""Where the app keeps its settings (per user, never shared)."""

import os
from pathlib import Path

APP = "Chadpole"


def config_home() -> Path:
    """The folder that holds the app's settings folder: %APPDATA% on Windows."""
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


OLD_APP = "TadpoleControls"  # the folder used before the app was called Chadpole


def settings_dir() -> Path:
    d = config_home() / APP
    old = config_home() / OLD_APP
    if not d.exists() and old.is_dir():  # keep the settings and profiles from before the rename
        try:
            import shutil

            shutil.copytree(old, d)
        except OSError:
            pass
    d.mkdir(parents=True, exist_ok=True)
    return d
