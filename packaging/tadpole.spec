# PyInstaller recipe. From the repository root:
#   pyinstaller --noconfirm packaging/tadpole.spec
# It makes dist/tadpole-controls/ with tadpole-controls.exe.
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

a = Analysis(
    [os.path.join(HERE, "run_tadpole.py")], pathex=[os.path.join(ROOT, "src")],
    datas=datas, binaries=binaries, hiddenimports=hiddenimports,
    excludes=["tkinter"],
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True,
          name="tadpole-controls", console=False)
COLLECT(exe, a.binaries, a.datas, name="tadpole-controls")
