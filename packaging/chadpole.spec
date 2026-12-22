# PyInstaller recipe. From the repository root:
#   pyinstaller --noconfirm packaging/chadpole.spec
# It makes dist/chadpole/ with chadpole.exe.
import os
from PyInstaller.utils.hooks import collect_all

HERE = os.path.abspath(SPECPATH)
ROOT = os.path.abspath(os.path.join(HERE, ".."))

datas, binaries, hiddenimports = [], [], []
for pkg in ("pygrabber", "comtypes", "cv2"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# The window icon is loaded from a file at run time.
datas += [(os.path.join(ROOT, "src", "chadpole", "assets"), "chadpole/assets")]
ICON = os.path.join(HERE, "chadpole.ico")

a = Analysis(
    [os.path.join(HERE, "run_chadpole.py")], pathex=[os.path.join(ROOT, "src")],
    datas=datas, binaries=binaries, hiddenimports=hiddenimports,
    excludes=["tkinter"],
)
# The app uses only Qt Widgets and reads the camera through DirectShow, so
# these parts of the packages are never needed. Leaving them out takes about
# 85 MB off the package. tools/check_dlls.py checks, after the build, that no
# remaining file depends on something removed here.
DROP = (
    "opengl32sw",                 # Qt's software OpenGL renderer (widgets do not use it)
    "opencv_videoio_ffmpeg",      # OpenCV's video file and stream support; camera capture uses DirectShow
    "qt6quick", "qt6qml", "qt6pdf", "qt6virtualkeyboard", "qt6network", "qt6opengl",
    "qtquick", "qtqml", "qtpdf", "qtvirtualkeyboard", "qtnetwork", "qtopengl",
    # plugins that only work together with the parts above, and Qt's own OpenSSL
    "qtuiotouchplugin", "qpdf", "qnetworklistmanager",
    "qcertonlybackend", "qopensslbackend", "qschannelbackend",
    "libcrypto-3-x64", "libssl-3-x64",
)


def keep(entry):
    name = entry[0].replace("\\", "/").lower()
    if "pyside6/translations" in name or "comtypes/test" in name:
        return False
    base = name.rsplit("/", 1)[-1]
    return not any(base.startswith(d) for d in DROP)


a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d)]

exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True,
          name="chadpole", console=False, icon=ICON)
COLLECT(exe, a.binaries, a.datas, name="chadpole")
