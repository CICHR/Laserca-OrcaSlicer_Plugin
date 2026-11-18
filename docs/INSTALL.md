<!-- Copyright (C) 2026 CICHR | SPDX-License-Identifier: AGPL-3.0-only -->

# Installation

## Install the plugin

1. Start OrcaSlicer.
2. Open **File → Plugins → Install local plugin**.
3. Select `dist/Laserca-1.1.0-py3-none-any.whl`.
4. Restart OrcaSlicer.
5. Open the **Laser** tab.
6. Select the printer you want in OrcaSlicer **Prepare**. Laserca automatically uses the same machine and its connection data.
7. Select or create the required laser module and configure its nozzle-to-laser X/Y offset.
8. Verify **Settings → Laser / G-code → G-code flavor** before generating a job.
9. If the machine requires custom initialization or shutdown commands, configure **Start G-code** and **End G-code** for the selected laser module.
10. Configure optional Quick commands, Jog presets and Camera stream addresses for the selected printer + laser-module combination.

## If the Plugins menu is missing

Use an OrcaSlicer build that supports local Python plugins.

## Before the first real job

Generate a short test job and inspect the G-code preview. Run a motion test with the laser disabled and verify that laser enable/disable commands and power scaling match the target controller configuration.

---
Laserca is licensed under the GNU Affero General Public License v3.0. See [`../LICENSE.txt`](../LICENSE.txt).


## Laser modules and settings permission

The printer is selected in OrcaSlicer Prepare. Laserca then lets you select one of the laser modules configured for that printer. Machine-dependent settings are stored per printer + laser-module combination in Laserca's separate JSON under the OrcaSlicer user machine tree. Material/process presets are stored separately by laser-module identity in `Laserca/_laser_modules.json`, so the same laser head can share one material library across different printers. OrcaSlicer may ask for file/JSON access permission the first time these files are created or opened.

## Permissions: one approval

OrcaSlicer runs plugins with a permission audit. Laserca declares everything it needs in a single request when it loads, so OrcaSlicer shows **one** permission dialog on the first start:

- read and write access to your user folder (DXF, project and G-code files, OrcaSlicer machine settings) and to mounted drives (`/media`, `/mnt`, `/run/media`, `/Volumes`),
- on Linux and macOS: read access to the system font folders and read/write access to the serial devices that exist at start (`/dev/ttyUSB*`, `/dev/ttyACM*`, `/dev/ttyAMA*`),
- permission to start threads (serial reader, job streaming, network upload).

The approval is stored by OrcaSlicer and can be reviewed in **Plugins → Laserca → Permissions**. Things that cannot be known in advance are still asked once when first used: a network address (Duet, OctoPrint, Moonraker, camera), a serial device plugged in later and a file outside the folders above.

Laserca writes its JSON files in place. It never renames or deletes files, because OrcaSlicer refuses file creation by rename and asks before every deletion.

## File dialogs

| System | Open | Save |
| --- | --- | --- |
| Windows | Win32 dialog | Win32 dialog |
| macOS and Linux | file chooser of the OrcaSlicer web view | path dialog, prefilled with your Downloads folder |

Laserca starts no helper program on macOS and Linux (no `osascript`, `zenity` or `kdialog`) and therefore needs no permission to run programs. If a dialog cannot be shown, Laserca opens a path dialog with a **Browse…** button and a field for the complete file path. **Shift+click** on **Import DXF**, **Open project** or **Load G-code** opens the path dialog directly; **Alt+click** opens the web view file chooser. Relative paths are resolved against the Downloads folder.

## Linux and macOS requirements

- Text Maker needs the `fonttools` Python package (declared as a dependency of the wheel on these systems). Windows uses GDI and needs no extra package. The font list is read when Text Maker or the Test Pattern is opened.
- Serial connections work without extra packages (POSIX serial, common baud rates). `pyserial` is optional and adds custom baud rates and port descriptions.
- Linux: add your user to the `dialout` group (`uucp` on Arch) to open `/dev/ttyUSB*` and `/dev/ttyACM*`.
- Settings are stored under the OrcaSlicer user directory of the system (see README, *Settings storage*).

## Splines

Two tools draw editable splines:

- **Spline through points**: the points lie on the curve. Click to add points, drag while clicking to pull out a handle, **Enter** or double-click to finish, click the first point to close the curve, **Backspace** removes the last point, **Esc** cancels.
- **Control-point spline**: the points are control vertices with a **weight** and a **degree** (1–5). The dashed control polygon shows how the curve is shaped; a heavier weight pulls the curve towards its point.

Select a spline to edit it: drag points, drag the two handles of the selected point (point splines), set the weight, degree and **Closed** in the bar above the editor, double-click the curve to add a point, press **Delete** to remove the selected point. **Auto handle** returns a handle to its automatic tangent. Moving, rotating, scaling, mirroring and duplicating a spline keep it editable, and projects save it. Splines imported from DXF are editable as well.

G-code is always generated from the flattened curve (0.05 mm chord deviation), so any controller that understands `G1` can run it.

## DXF import

Lines, polylines, arcs, circles and `SPLINE` curves are imported. Splines are converted to XY segments with a 0.05 mm chord-deviation limit; a spline that contains only fit points is approximated and a warning is shown. Invalid splines are skipped with a warning. A DXF without usable geometry never replaces the current drawing. Always check the imported geometry and the generated G-code before running a laser.
