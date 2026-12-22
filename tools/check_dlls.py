"""Fails if any program file in the package needs a DLL that is not in the package
or in Windows itself. Run after building:  python tools/check_dlls.py dist/chadpole
"""
import os
import sys

import pefile

root = os.path.abspath(sys.argv[1])
have = set()
for d, _dirs, files in os.walk(root):
    for f in files:
        have.add(f.lower())
system = set(f.lower() for f in os.listdir(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")))
bad = []
for d, _dirs, files in os.walk(root):
    for f in files:
        if not f.lower().endswith((".dll", ".pyd", ".exe")):
            continue
        path = os.path.join(d, f)
        try:
            pe = pefile.PE(path, fast_load=True)
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        except Exception:
            continue
        for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
            name = entry.dll.decode().lower()
            if name in have or name in system or name.startswith(("api-ms-", "ext-ms-")):
                continue
            bad.append((os.path.relpath(path, root), name))
for path, name in sorted(set(bad)):
    print(f"MISSING: {path} needs {name}")
print(f"checked {len(have)} files, {len(set(bad))} missing dependencies")
sys.exit(1 if bad else 0)
