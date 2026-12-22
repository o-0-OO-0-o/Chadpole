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
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True,
          name="chadpole", console=False, icon=ICON)
COLLECT(exe, a.binaries, a.datas, name="chadpole")
