<!-- Copyright (C) 2026 CICHR | SPDX-License-Identifier: AGPL-3.0-only -->

# Installation

## Install the plugin

1. Start OrcaSlicer.
2. Open **File → Plugins → Install local plugin**.
3. Select `dist/Laserca-1.2.1-py3-none-any.whl`.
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

- read and write access to your user folder (DXF, Gerber, project, G-code and .rd files, OrcaSlicer machine settings) and to mounted drives (`/media`, `/mnt`, `/run/media`, `/Volumes`),
- on Linux and macOS: read access to the system font folders and read/write access to the serial devices that exist at start (`/dev/ttyUSB*`, `/dev/ttyACM*`, `/dev/ttyAMA*`),
- on macOS: read access to `/dev`, to list the serial ports,
- permission to start threads (serial reader, job streaming, network upload).

The approval is stored by OrcaSlicer and can be reviewed in **Plugins → Laserca → Permissions**. Things that cannot be known in advance are still asked once when first used: a network address (Duet, OctoPrint, Moonraker, Ruida, camera), a serial device plugged in later and a file outside the folders above.

Laserca writes its JSON files in place. It never renames or deletes files, because OrcaSlicer refuses file creation by rename and asks before every deletion.

## File dialogs

| System | Open | Save |
| --- | --- | --- |
| Windows | Win32 dialog | Win32 dialog |
| macOS and Linux | file chooser of the OrcaSlicer web view | path dialog, prefilled with your Downloads folder; asks before it replaces a file |

Laserca starts no helper program on macOS and Linux (no `osascript`, `zenity` or `kdialog`) and therefore needs no permission to run programs. If a dialog cannot be shown, Laserca opens a path dialog with a **Browse…** button and a field for the complete file path. **Shift+click** on **Import**, **Open project** or **Load G-code** opens the path dialog directly; **Alt+click** opens the web view file chooser. Relative paths are resolved against the Downloads folder.

## Linux and macOS requirements

- Text Maker needs the `fonttools` Python package (declared as a dependency of the wheel on these systems). Windows uses GDI and needs no extra package. The font list is read when Text Maker or the Test Pattern is opened.
- Serial connections work without extra packages, at every baud rate in the list. `pyserial` is used if it is installed.
- Linux: add your user to the `dialout` group (`uucp` on Arch) to open `/dev/ttyUSB*` and `/dev/ttyACM*`.
- Settings are stored under the OrcaSlicer user directory of the system (see README, *Settings storage*).

## Splines

Two tools draw editable splines:

- **Spline through points**: the points lie on the curve. Click to add points, drag while clicking to pull out a handle, **Enter** or double-click to finish, click the first point to close the curve, **Backspace** removes the last point, **Esc** cancels.
- **Control-point spline**: the points are control vertices with a **weight** and a **degree** (1–5). The dashed control polygon shows how the curve is shaped; a heavier weight pulls the curve towards its point.

Select a spline to edit it: drag points, drag the two handles of the selected point (point splines), set the weight, degree and **Closed** in the bar above the editor, double-click the curve to add a point, press **Delete** to remove the selected point. **Auto handle** returns a handle to its automatic tangent. Moving, rotating, scaling, mirroring and duplicating a spline keep it editable, and projects save it. Splines imported from DXF are editable as well.

G-code is always generated from the flattened curve (0.05 mm chord deviation), so any controller that understands `G1` can run it.

## Import placement

**Settings → Import → Placement of imported files** decides where an import lands: **Center imported file on bed** (the default) or **Respect imported file origin**, which keeps the coordinates of the file. It applies to DXF, SVG, Gerber, Ruida `.rd` files and pictures. Keep the file origin when several files must line up, for example the Gerber layers of one board.

## DXF import

Text and binary DXF files from AutoCAD R12 up to 2018 are read. Lines, polylines, arcs, circles, ellipses, `SPLINE` curves, blocks (`INSERT`, nested, scaled, rotated, mirrored or in arrays) and hatch boundaries are imported; each block becomes a group. A file without a unit in its header (`$INSUNITS`) opens the **DXF units** dialog, which shows the size for millimetres, centimetres, inches, pixels and points. Splines are converted to XY segments with a 0.05 mm chord-deviation limit; a spline that contains only fit points is approximated and a warning is shown. Invalid splines are skipped with a warning. Each import adds the drawing to the current job, so several DXF and Gerber files can be cut in one job; only **New** and **Open project** start a different job. A DXF without usable geometry changes nothing. Always check the imported geometry and the generated G-code before running a laser.

## SVG import

**Import** reads SVG drawings. Filled shapes go to **Fill engraving** layers and strokes to **Cut / vector** layers, one layer per colour; transparency lowers the layer power in proportion. Paths, rectangles, circles, ellipses, lines, polylines and polygons are read with groups, transforms, `<use>`, symbols, nested `<svg>`, CSS rules (tag, class, id), `style` attributes and the fill rule. Curves are flattened with a 0.02 mm deviation limit. A file without a physical size is read at 96 px per inch. Text and embedded pictures are skipped with a warning, and gradients are read as one average colour. Each import is one group.

## Gerber import

**Import** accepts DXF drawings and any Gerber RS-274X image: copper layers, solder mask, paste stencils, legend, outlines or artwork. Choose **Fill the dark areas** to fill what the file draws, **Fill the clear areas** to fill everything around it inside a frame, or **Lines only** for centre lines and outlines without fill. **Mirror horizontally** flips the image for exposure through a film or from the back side. Each import creates its own layer and is one group; **Ungroup** (in Object tools or on a right click) splits it into single pads, traces and regions. Overlapping shapes are filled once and clear-polarity shapes cut holes, as in a Gerber viewer. Arcs are flattened with a 0.005 mm deviation limit.

## Ruida .rd import

**Import** also reads Ruida job files (`.rd`) from RDWorks (**Save to UFile**), LightBurn (**Save RD File**) and Laserca (**Save .rd**). The scramble key is found from the file. Cuts become paths on layers with the speed, power and air assist of the file; curves come back as short lines and engraving as scan lines on a **Cut / vector** layer. Positions are read for the **Machine home corner** in **Settings → Controller**. With **Respect imported file origin**, a job that does not fit on the work area at its file position, for example one made to start from the head, is put in the bottom-left corner. RDWorks projects (`.rld`) cannot be read.

## Picture engraving

**Import** reads PNG, JPG, BMP, GIF and WebP pictures. A picture goes on a new **Image engraving** layer at 0.1 mm per pixel. Select it to set the mode (grayscale or a dither), brightness, contrast, gamma, threshold and invert in the **Picture** bar above the editor. Speed, power, line interval and overscan are in the layer editor. The project file keeps the pictures and is then saved as version 5.

## Edit nodes and Trim

**Edit nodes** shows the points of the selected objects, with open ends as orange circles. Drag a point, or drop it on another point to join them; Shift+click or drag a box to select several points; double-click a line to add one; press Delete to remove points or a line. **Join** puts two selected points on one point; of more selected points, it joins the ones closer than **Gap** to each other and circles in red the open ends it leaves. **Close path** connects two selected points, or links the open lines of the selection into closed shapes with straight lines. When the bar says **All paths closed**, the shapes can be fill engraved. **Break here** makes the selected point separate points on the same spot, each movable on its own, and **Break apart** splits the selection into single lines. **Trim** removes the clicked piece of a line or circle back to the nearest crossings.

## Ruida controllers (experimental)

In **Settings → Controller** set **Controller type** to **Ruida (experimental)**, and choose the home corner and the scramble key. **Start from: Current head position** runs the job from where the head is, with the chosen **Object origin** (a corner or the centre of the object) at the head; **Machine 0,0** places the job where the editor shows it. Ruida controllers run every job from the head, so Laserca reads the head position just before sending and measures the job from it. Set the home corner to where the machine homes; if Jog X moves the head the wrong way, it is wrong. Over USB, choose **UART / USB**, select the COM port of the controller at 115200 baud and press **Connect**; over the network, choose **LAN** and enter the controller IP address. **Start** sends the job and the controller starts it at once; **Save .rd** writes the job for the USB stick. Jog (X and Y) and **Home X/Y** work over both connections, and the G-code preview shows the Ruida job that is sent. Quick commands and console lines are translated into Ruida commands (`G28`, `G0`/`G1` X Y with the laser off, `G4`, `M114`, `M25`/`M24`/`M112` and a few more, listed in the README); a command with a line that cannot be translated is not sent at all. Close RDWorks and LightBurn first, because only one program can talk to the controller. Jobs and jog over USB were tested on an RDLC320. LAN, saved `.rd` files and other controllers are untested, so start with low power on a scrap piece and stay at the machine.
