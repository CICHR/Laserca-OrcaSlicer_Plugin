from __future__ import annotations

# Copyright (C) 2026 CICHR
# SPDX-License-Identifier: AGPL-3.0-only

import base64
import csv
import hashlib
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src" / "laserca"
VERSION = (ROOT / "VERSION.txt").read_text(encoding="utf-8").strip() or "1.2.0"
DIST = ROOT / "dist"
BUILD = ROOT / "build"

if BUILD.exists():
    shutil.rmtree(BUILD)
BUILD.mkdir(parents=True)
DIST.mkdir(exist_ok=True)

pkg = BUILD / "laserca"
(pkg / "icons").mkdir(parents=True)

plugin = (SRC / "plugin.py").read_text(encoding="utf-8")
page = (SRC / "page.html").read_text(encoding="utf-8")
i18n = json.loads((SRC / "i18n.json").read_text(encoding="utf-8"))["translations"]
plugin, count = re.subn(r'^LASERCA_VERSION = ".*"$', f'LASERCA_VERSION = "{VERSION}"', plugin, count=1, flags=re.M)
if count != 1:
    raise SystemExit("plugin.py has no LASERCA_VERSION line")
plugin = plugin.replace('PAGE = ""', "PAGE = " + repr(page), 1)
plugin = plugin.replace("I18N = {}", "I18N = " + repr(i18n), 1)

(pkg / "__init__.py").write_bytes(plugin.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8"))
shutil.copy2(SRC / "icons" / "laser.svg", pkg / "icons" / "laser.svg")
shutil.copy2(SRC / "icons" / "laser.png", pkg / "icons" / "laser.png")

dinfo = BUILD / f"laserca-{VERSION}.dist-info"
dinfo.mkdir()
metadata = (
    "Metadata-Version: 2.3\n"
    "Name: Laserca\n"
    f"Version: {VERSION}\n"
    "Summary: Multi-machine laser editor and G-code workflow embedded in OrcaSlicer\n"
    "Author: CICHR\n"
    "License: GNU Affero General Public License v3.0\n"
    "Classifier: License :: OSI Approved :: GNU Affero General Public License v3\n"
    "License-File: LICENSE.txt\n"
    "Requires-Python: >=3.12\n"
    "Import-Name: laserca\n"
    "Requires-Dist: pyserial; extra == 'serial'\n"
    "Requires-Dist: fonttools>=4.0; sys_platform != 'win32'\n"
    "Provides-Extra: serial\n"
    "\n"
    "Laserca adds an embedded multi-machine laser workspace to OrcaSlicer.\n"
    "Optional dependencies:\n"
    "  [serial] - pyserial for cross-platform serial communication (Linux/macOS)\n"
    "  fonttools is required on Linux/macOS for accurate text outlines.\n"
)
(dinfo / "METADATA").write_bytes(metadata.encode("utf-8"))
(dinfo / "WHEEL").write_bytes((
    "Wheel-Version: 1.0\n"
    "Generator: Laserca build_wheel.py\n"
    "Root-Is-Purelib: true\n"
    "Tag: py3-none-any\n"
).encode("utf-8"))
(dinfo / "top_level.txt").write_bytes(b"laserca\n")
shutil.copy2(ROOT / "LICENSE.txt", dinfo / "LICENSE.txt")

record = dinfo / "RECORD"
rows = []
for path in sorted(p for p in BUILD.rglob("*") if p.is_file() and p != record):
    rel = path.relative_to(BUILD).as_posix()
    data = path.read_bytes()
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
    rows.append((rel, f"sha256={digest}", str(len(data))))
rows.append((record.relative_to(BUILD).as_posix(), "", ""))

buf = io.StringIO(newline="")
csv.writer(buf, lineterminator="\n").writerows(rows)
record.write_bytes(buf.getvalue().encode("utf-8"))

wheel = DIST / f"Laserca-{VERSION}-py3-none-any.whl"
with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for path in sorted(p for p in BUILD.rglob("*") if p.is_file()):
        zf.write(path, path.relative_to(BUILD).as_posix())

print(wheel)
