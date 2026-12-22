"""Writes THIRD-PARTY-NOTICES.txt from the packages actually installed.

  python tools/gen_notices.py OUTFILE [--strict]

Walks the dependencies of tadpole-controls (and theirs), and copies each
package's own licence and notice files. --strict fails if a package has no
licence file at all, so a release can never ship without one.
"""
import re
import sys
from importlib import metadata
from pathlib import Path

LICENSES = Path(__file__).resolve().parent.parent / "packaging" / "licenses"

ROOT = "tadpole-controls"
WANT = re.compile(r"(^|/)(licen[cs]e|copying|notice|authors)[^/]*$", re.I)


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def closure():
    seen, todo = {}, [ROOT]
    while todo:
        name = norm(todo.pop())
        if name in seen:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            seen[name] = None
            continue
        seen[name] = dist
        for req in dist.requires or []:
            if "extra ==" in req:
                continue
            if ";" in req:  # an environment marker, e.g. only for old Pythons
                try:
                    from packaging.markers import Marker

                    if not Marker(req.split(";", 1)[1].strip()).evaluate():
                        continue
                except Exception:  # noqa: BLE001 - keep the package if unsure
                    pass
            todo.append(re.split(r"[ ;<>=!~\[(]", req.strip(), maxsplit=1)[0])
    return seen


def licence_files(dist):
    out = []
    for f in dist.files or []:
        if WANT.search(str(f).replace("\\", "/")):
            try:
                out.append((str(f).replace("\\", "/"), dist.locate_file(f).read_text(encoding="utf-8", errors="replace")))
            except OSError:
                pass
    return out


PYTHON_NOTE = """Python (bundled by PyInstaller)
Licence: Python Software Foundation License, https://docs.python.org/3/license.html
"""

QT_NOTE = """Qt for Python (PySide6, shiboken6) and the Qt libraries
These are licensed under the GNU LGPL v3 (and other licences, see the files below).
This program uses them as separate library files in the program folder (the .dll
files and the PySide6 folder), unchanged. You may replace them with your own
build of the same version of Qt for Python. Source code for Qt for Python and
Qt is available from https://www.qt.io/download-open-source and
https://code.qt.io/.
"""


def main(outfile, strict):
    deps = closure()
    lines = ["THIRD-PARTY NOTICES", "", "Tadpole Controls itself is MIT licensed (see LICENSE). The program folder also",
             "contains the following software, each under its own licence.", "", "=" * 78, "", PYTHON_NOTE, QT_NOTE]
    missing = []
    for name in sorted(deps):
        dist = deps[name]
        if name == norm(ROOT):
            continue
        if dist is None:
            missing.append(f"{name} (not installed)")
            continue
        meta = dist.metadata
        files = licence_files(dist)
        lic = meta.get("License-Expression") or (meta.get("License") or "").split("\n")[0][:80]
        lines += ["=" * 78, f"{meta['Name']} {dist.version}", f"Licence: {lic or 'see below'}", f"Home: {meta.get('Home-page') or ''}", ""]
        if not files and name.startswith(("pyside6", "shiboken6")):
            lines += ["(Qt for Python ships no licence file; the LGPL v3 and GPL v3 texts are at the end of this file.)", ""]
        elif not files:
            missing.append(f"{meta['Name']} (no licence file)")
        for path, text in files:
            lines += [f"--- {path} ---", text.strip(), ""]
    for fname, title in (("LGPL-3.0.txt", "GNU Lesser General Public License v3.0 (applies to Qt for Python and Qt)"),
                         ("GPL-3.0.txt", "GNU General Public License v3.0 (incorporated by the LGPL v3)")):
        lines += ["=" * 78, title, "", (LICENSES / fname).read_text(encoding="utf-8").strip(), ""]
    with open(outfile, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"{len(deps) - 1} packages -> {outfile}")
    for m in missing:
        print("WARNING:", m)
    return 1 if (strict and missing) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--strict" in sys.argv))
