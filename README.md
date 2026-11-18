<p align="center">
  <img src="docs/images/laserca-logo.png" width="240" alt="Laserca logo">
</p>

<h1 align="center">Laserca</h1>

<p align="center">
  <strong>Laser editor, CAM workflow and machine control inside OrcaSlicer</strong><br>
  Import or create vector geometry, prepare cut/engrave layers, generate laser G-code, preview speed and power, and run the job without leaving OrcaSlicer.
</p>

<p align="center">
  <strong>Version 1.1.0</strong> · Windows · Linux · macOS · Author: <strong>CICHR</strong> · AGPL-3.0-only
</p>

<p align="center">
  <a href="LICENSE.txt"><img alt="License: AGPL v3" src="https://img.shields.io/badge/License-AGPL_v3-blue.svg"></a>
</p>

---

## What is Laserca?

Laserca is a Python plugin that adds a dedicated **Laser** workspace to OrcaSlicer. It is designed for printers or motion platforms that can carry a laser head in addition to the normal 3D-printing nozzle.

Laserca uses the printer selected in **OrcaSlicer → Prepare** as the active machine. Orca remains the source of truth for the printer profile and bed geometry, while Laserca stores laser-specific settings separately so normal 3D-printing presets are not modified.

The complete workflow can be done in one place:

1. Select the printer in OrcaSlicer Prepare.
2. Open the **Laser** tab.
3. Select or create the required laser module/head.
4. Import DXF geometry, draw shapes, create text, or create a speed/power test pattern.
5. Position and transform objects on the bed.
6. Assign objects to color layers.
7. Configure speed, min/max power, passes and cut/engrave mode for each layer.
8. Generate G-code automatically or manually.
9. Inspect the G-code preview by **Actual Speed** or **Power**.
10. Send the job by UART/USB or upload it over the network.

---

## Screenshots

### Editor

![Laserca editor](docs/images/editor-overview.png)

### G-code preview

![Laserca G-code preview](docs/images/gcode-preview.png)

---

## Main features

- Dedicated **Laser** workspace embedded in OrcaSlicer.
- Follows the printer currently selected in OrcaSlicer Prepare.
- Uses OrcaSlicer bed size and printable-area/origin data.
- Multiple laser modules for one printer.
- Independent X/Y laser offset from the normal nozzle.
- DXF import (lines, polylines, arcs, circles and SPLINE curves).
- Built-in line, rectangle and ellipse tools.
- Editable **splines**: through points with handles, or control points with weights and degree.
- DXF `SPLINE` import (degree, knots, control points, weights); imported splines stay editable.
- **Linux and macOS support** in addition to Windows: file dialogs, settings folders, serial ports and system fonts.
- **One permission dialog** when the plugin loads, instead of repeated prompts.
- Interface in the style of OrcaSlicer that follows the light or dark theme of OrcaSlicer.
- **Text Maker** that converts installed system fonts to vector outlines.
- Speed/Power **Test Pattern** generator.
- Direct object dragging, resizing and rotation handles.
- Color-based Cuts / Layers workflow.
- Cut/vector, line engraving and fill engraving modes.
- Min and Max laser power for every laser-on layer mode.
- Acceleration/deceleration-aware power ramping.
- Material/process preset library shared by laser-module identity.
- Automatic or manual G-code generation.
- Stale G-code protection: a changed job cannot send old G-code.
- G-code preview with pan, zoom and timeline.
- Orca-style preview selector for **Actual Speed** and **Power**.
- Estimated motion using acceleration, jerk and maximum speed.
- UART/USB serial streaming.
- Duet / RepRapFirmware network control.
- OctoPrint network upload.
- Moonraker / Klipper network upload.
- Machine 0,0 homing protection.
- Duet X/Y homing-state and axis-limit reading.
- Jog controls and configurable Quick commands.
- Two camera streams with a movable vertical splitter.
- Camera 1 / Camera 2 visibility controls so either stream can fill the complete camera area.
- UI language follows OrcaSlicer, with English fallback.

---

## **LIMITATION OF LIABILITY & SAFETY WARNING**


**Use at Your Own Risk:** This software is provided "as is", without warranty of any kind, express or implied. In no event shall CICHR be held liable for any claim, damages, or other liability, whether in an action of contract, tort, or otherwise, arising from, out of, or in connection with the software or the use or other dealings in the software.

**Laser Safety Notice:** Operating laser equipment involves inherent risks, including but not limited to severe eye injury, skin burns, fire hazards, and toxic fumes. CICHR is not responsible for any personal injury, death, fire damage, or destruction of property caused directly or indirectly by operating laser devices with this software.


By using this software, you acknowledge and agree that you are solely responsible for ensuring a safe operating environment, proper ventilation, correct safety gear, and adherence to local safety regulations.
-

## Installation

Download the wheel from `dist` or from the release assets:

```text
Laserca-1.1.0-py3-none-any.whl
```

In OrcaSlicer open:

```text
File → Plugins → Install local plugin
```

Select the `.whl` and restart OrcaSlicer completely.

After restart, open the new **Laser** tab.

---

## Printer selection and OrcaSlicer synchronization

Laserca does not maintain a separate editable printer selector. The active printer is the printer selected in **OrcaSlicer Prepare**.

To change machines:

1. Go to Prepare.
2. Select the required OrcaSlicer printer preset.
3. Return to Laser.

Laserca reads the selected profile and uses its bed geometry, available motion information and connection information when exposed by OrcaSlicer.

The printer name shown in Laserca is read-only so OrcaSlicer remains the single source of truth.

---

## Bed size, Orca origin and machine coordinates

Laserca uses OrcaSlicer's actual printable-area coordinates instead of rebuilding the bed from a separate Laserca interpretation.

For a rectangular Orca bed, the profile supplies:

- bed width / X size,
- bed height / Y size,
- printable-area minimum and maximum X/Y coordinates,
- the position of machine `0,0` relative to that bed.

The editor is presented as a local bed workspace from `0` to bed width/height, but absolute G-code is transformed back into Orca/machine coordinates when it is generated.

Example:

```text
Orca bed size: X212 × Y202 mm
Orca Origin X: 0 mm  Y: -10 mm
```

This means the printable bed occupies machine/G-code Y coordinates:

```text
Y10 ... Y212
```

Machine Y0 is therefore 10 mm in front of the physical bed edge. Laserca keeps that relationship.

### Laser offset from the nozzle

The configured sign convention is:

```text
laser position = nozzle position + laser offset
```

For an absolute target, Laserca therefore computes:

```text
nozzle position = desired laser position - laser offset
```

The calculation is applied independently to both X and Y.

```text
^
+Y
|
|
|       Laser
|       Offset
|
  0,0   --------- +X >
(nozzle)
```

### Printable area is not treated as machine travel

Laserca does not assume that the Orca printable bed boundary is also the carriage/nozzle travel boundary. The nozzle may legitimately move outside the printable bed so an offset laser can reach the complete bed.

---

## Laser modules / laser heads

One OrcaSlicer printer can have multiple Laserca laser modules, for example:

```text
CoreXY printer
  ├─ 5 W diode
  ├─ 20 W diode
  └─ IR module
```

Use the `+` and `−` controls next to the laser-module selector to add or remove modules.

Each **printer + laser-module** combination stores its own machine-dependent settings, including:

- laser X/Y offset,
- G-code flavor,
- Max S value,
- Start G-code,
- End G-code,
- motion limits,
- UART settings,
- LAN/Internet settings,
- host/API details,
- Quick commands,
- Jog settings,
- camera URLs,
- camera split/visibility,
- G-code generation mode.

### Material library follows the laser module

Material/process presets are associated with the laser-module identity rather than one printer. This allows the same physical laser head to reuse its process library when it is moved between different printers.

---

## Editor

The editor displays the Orca bed, machine-zero marker, laser reach information, geometry and job origin.

### Selection and direct manipulation

Click an object to select it. The selected geometry is surrounded by a dashed transform rectangle.

The transform box has handles at the corners and at the middle of each side:

- drag the selected geometry itself to move it,
- drag a side handle to resize on one axis,
- drag a corner handle to resize on both axes,
- double-click a handle to switch the transform handles between resize and rotation mode,
- drag a rotation-mode handle to rotate the selection.


The object inspector also provides numerical controls for:

- X position,
- Y position,
- width and height in mm,
- X/Y scale,
- aspect-ratio lock,
- exact rotation,
- ±90° rotation,
- horizontal and vertical mirror,
- duplicate,
- center on bed,
- move to machine zero,
- delete.

### Built-in drawing tools

Laserca includes:

- Line,
- Rectangle,
- Ellipse,
- Spline through points (points on the curve, optional handles),
- Control-point spline (weights and degree).

New geometry is assigned to the currently active layer.

### Splines

Two tools draw editable splines:

| Tool | Points | Use it for |
| --- | --- | --- |
| **Spline through points** | The points lie on the curve. Dragging while clicking pulls out a handle. | Smooth curves that must pass through exact positions. |
| **Control-point spline** | Control vertices that shape the curve from outside. Each has a **weight** and the curve has a **degree** (1 to 5). | Curves where a heavier weight pulls the curve towards a point. |

Drawing:

- **Click** adds a point. In the through-points tool, **drag while clicking** pulls out the handle of that point.
- **Enter** or **double-click** finishes the spline. Click the first point to close it.
- **Backspace** removes the last point, **Esc** cancels the spline.

Editing: select a spline, then

- drag its points, and the two handles of the selected point (through-points splines),
- change **Weight**, **Degree** and **Closed** in the bar above the editor,
- **double-click** the curve to insert a point, press **Delete** to remove the selected point,
- press **Auto handle** to return a handle to its automatic tangent.

Moving, rotating, scaling, mirroring, duplicating, saving and reopening a project keep a spline editable. DXF splines are imported as editable splines too; a spline that has only fit points is approximated and a warning is shown. G-code is generated from the flattened curve (0.05 mm chord deviation), so any controller that understands `G1` can run it. More detail: `docs/INSTALL.md`, *Splines*.

### DXF import

Use **Import DXF** to bring vector geometry into the editor. DXF colors/layers are converted into Laserca geometry/layers where possible.

---

## Text Maker

The Text Maker converts text into vector outline geometry.

It reads the fonts installed on your system and lets you choose:

- text,
- font family,
- text height in millimetres.

---

## Test Pattern generator

The Test Pattern tool creates a configurable matrix of speed/power test rectangles .

Available parameters include:

- start speed,
- end speed,
- start power,
- end power,
- number of power columns,
- number of speed rows,
- rectangle width,
- rectangle height,
- gap between rectangles,
- Cut / outline or Filled rectangle mode,
- fill interval,
- label text height,
- label speed,
- label power,
- font for labels.

Columns vary power and rows vary speed. Each cell is created as real Laserca geometry with its own process layer, so it can be edited before G-code generation.

---

## Cuts / Layers

Layers are the process definition for geometry.

Select one or more objects and click a color to assign them to a layer. Empty layers are removed automatically.

Each layer can configure:

- layer name/color,
- visibility,
- whether it is output to G-code,
- operation mode,
- speed in mm/min,
- Max power,
- Min power,
- Min power interpretation,
- passes,
- fill spacing.

### Operation modes

**Cut / vector**  
Follows vector geometry.

**Line engraving**  
Follows vector geometry as an engraving operation.

**Fill engraving**  
Builds scan/hatch lines inside closed geometry.

---

## Min and Max power / corner power compensation

Every laser-on operation can use separate **Min power** and **Max power**.

Max power is the requested power at full programmed speed.

Min power can be entered as either:

- an absolute power percentage, or
- a percentage of Max power.

When Min power is lower than Max power, Laserca uses its motion model to split laser-on moves and vary power according to the expected movement speed:

```text
slow / acceleration / cornering → toward Min power
full speed                  → Max power
deceleration                → toward Min power
```

The ramp is available for:

- Cut / vector paths,
- Line engraving paths,
- Fill engraving scan lines,
- text geometry,
- generated test-pattern geometry.

If Min power equals Max power, the layer uses constant power.

The percentage is converted to the configured controller `S` range using **Max. S**.

---

## Material / process presets

Layer settings can be stored in the material/process library.

A preset stores:

- mode,
- speed,
- Max power,
- Min power,
- Min-power type,
- passes,
- fill spacing.

The library is shared by laser-module identity, so the same laser module can keep the same material presets across several OrcaSlicer printer profiles.

---

## G-code generation: Auto and Manual

The top toolbar contains a G-code generation selector:

```text
Manual G-code
Auto G-code
```

### Manual G-code

When the job changes, the previous G-code is immediately marked as invalid. Press **Generate G-code** to create a new program.

### Auto G-code

When the job changes, new G-code is generated automatically.


### Stale-G-code protection

Laserca tracks the job revision used to create the current G-code.

Any job-affecting edit invalidates the previous G-code, including operations such as:

- moving geometry,
- resizing geometry,
- rotating geometry,
- drawing/importing/deleting objects,
- changing object layer assignment,
- changing layer mode/speed/power/passes/fill spacing/output,
- changing bed/work-area data,
- changing Orca machine/profile data,
- changing laser X/Y offset,
- changing Max S or join tolerance,
- changing acceleration/jerk/max speed,
- changing G-code flavor,
- changing Start/End G-code,
- changing Machine 0,0 vs Current-position start mode,
- changing job origin,
- switching printer or laser module.

The **Start / Upload** control is disabled unless the displayed G-code belongs to the current job revision. A second validity check is performed when the job is actually sent.

If a Duet homing query is still in progress and the job changes before the reply arrives, the pending start is discarded rather than sending the older program.

External G-code loaded with **Load G-code** can be previewed and run, but an editor/job change invalidates and clears it as well.

---

## Start position and job origin

Laserca supports two job-start modes.

### Machine 0,0

The job is generated in absolute machine coordinates.

The editor geometry is transformed through the Orca bed coordinates and laser offset so the laser spot follows the requested position.

### Current head position

The current laser/head position is used as the selected object origin and the job is generated using relative positioning for the job body.

The 3×3 origin selector can use:

- top-left / top-center / top-right,
- middle-left / center / middle-right,
- bottom-left / bottom-center / bottom-right.

At the end of a job, Laserca returns to the start reference after switching the laser off.

---

## Machine 0,0 homing protection

A Machine 0,0 job is not allowed to start unless Laserca knows X and Y are homed or unless the configured Start G-code itself performs an X/Y homing operation.

### Duet / RepRapFirmware

Laserca queries the controller object model and reads the real X/Y homing state before a Machine 0,0 start. It can also read the controller's real X/Y axis minimum and maximum travel values for laser-reach calculations.

If X or Y is not homed, the job is blocked and Laserca asks you to home the machine first.

### UART / USB

For a serial connection, Laserca cannot automatically know the controller's complete state after reconnecting. Homing knowledge is therefore cleared on reconnect. Laserca marks X/Y as homed only after it sends an X/Y-capable `G28` and receives an `ok` response.

`G28 Z` alone does not count as X/Y homing.

---

## Start G-code and End G-code

Each printer + laser-module combination can store custom Start and End G-code.

Typical uses include:

- homing,
- laser mode selection,
- air assist,
- extraction,
- accessory outputs,
- focus operations,
- controller-specific initialization,
- parking/shutdown commands.

The custom blocks are inserted into the generated program so the final G-code remains explicit and inspectable.

---

## G-code flavors

Laserca separates the generated machine-command flavor from the connection method.

Available flavors include:

- Marlin legacy,
- Marlin 2,
- Klipper,
- RepRapFirmware,
- Repetier,
- RepRap / Sprinter,
- Smoothieware,
- Mach3 / LinuxCNC,
- Machinekit,
- Generic CNC / no extrusion,
- Teacup experimental,
- MakerWare experimental,
- Sailfish experimental.

See [docs/GCODE_FLAVORS.md](docs/GCODE_FLAVORS.md) for flavor notes.

Always verify the generated laser-enable, laser-disable and power commands before the first real job on a new controller.

---

## Motion model

Laserca can use:

- XY acceleration in mm/s²,
- jerk/corner speed in mm/s,
- maximum speed in mm/s.

If a Laserca value is left blank, the plugin attempts to inherit the corresponding value from the active OrcaSlicer machine profile. If X and Y expose different values, the lower positive planar value is used for the 2D motion model.

### Motion-limit mode

**Calculations only** uses the limits for speed/power planning and preview without changing controller configuration.

**Emit to G-code** additionally emits mapped limit commands for supported firmware flavors.

---

## G-code viewer

The G-code page can be panned and zoomed independently from the editor.

It provides:

- full toolpath preview,
- travel-path visibility toggle,
- progressive timeline slider,
- highlighted current movement,
- highlighted G-code source line,
- estimated time,
- motion information,
- Orca-style legend selector.

### Actual Speed view

Colors the path using the estimated motion speed after acceleration, deceleration and corner limits are applied.

### Power view

Colors the path by generated laser power. This is useful for checking Min/Max power ramping around corners and short segments.

The preview is an estimate. Final physical behavior still depends on the controller's own planner, firmware settings and machine mechanics.

---

## Machine page

The Machine page is the middle page between Layers and Settings.

It includes direct controls for the active machine.

### Quick commands

Nine configurable quick-command buttons are available for each printer + laser-module combination.

Each button stores:

- a display name,
- G-code to send.

Clicking the tile sends the command. Clicking the **circle** in its top-right corner **opens the editor**.

### Jog control

Jog has separate XY and Z areas, directional chevrons, configurable distance and speed, and custom values.

Jog speed is entered in mm/s and converted to G-code feed rate in mm/min.

A typical jog sequence uses relative mode for the move and then restores absolute mode.

---

## Connections

### UART / USB

Select the serial port (COM port on Windows, `/dev/tty*` or `/dev/cu.*` on Linux and macOS) and baud rate. Laserca can stream the current valid G-code directly to the machine.

### LAN / Internet

Network backends include:

- Duet / RepRapFirmware,
- OctoPrint,
- Moonraker / Klipper.

Depending on the backend, Laserca stores host/IP/URL and API credentials separately for the selected printer + laser module.

Network actions support upload and upload + start.

---

## Camera page

Laserca can display two configured camera streams.

When both are visible, a draggable vertical divider controls how much width each camera receives.

You can hide Camera 1 or Camera 2; the remaining camera then fills the complete camera workspace.

Camera visibility and split position are remembered with the active printer + laser module.

Direct image/MJPEG stream addresses work best. A full camera-control web page may not be embeddable as a direct stream.

---

## Settings storage and OrcaSlicer file permission

OrcaSlicer shows a single permission dialog when Laserca loads (your user folder, mounted drives, serial devices, fonts and threads). Laserca writes its files in place and never renames or deletes files.

Laserca does not add its private keys to normal OrcaSlicer printer preset JSON files.

It stores separate Laserca configuration files under the OrcaSlicer user machine tree, normally beneath a path similar to:

```text
Windows: %APPDATA%\OrcaSlicer\user\default\machine\base\Laserca\
macOS:   ~/Library/Application Support/OrcaSlicer/user/default/machine/base/Laserca/
Linux:   ~/.config/OrcaSlicer/user/default/machine/base/Laserca/
Flatpak: ~/.var/app/io.github.softfever.OrcaSlicer/config/OrcaSlicer/user/default/machine/base/Laserca/
```

Per-printer configuration stores the printer's assigned laser modules and machine-dependent module settings.

The shared laser-module process libraries are stored separately, normally in:

```text
_laser_modules.json
```

OrcaSlicer may ask for permission when the plugin first reads or writes these files. That permission is needed if you want the settings to persist between sessions.

---

## Project files

Laserca can save and reopen its own project JSON containing geometry and layer/process information.

Project data includes items such as:

- segments/objects,
- object IDs,
- layers,
- operation modes,
- speed,
- Min/Max power,
- passes,
- fill spacing,
- start mode,
- job origin.

Machine-dependent module settings remain stored with the printer + laser module rather than being mixed into every project.

---

## Building from source

The wheel is built by `build_wheel.py`. It needs only **Python 3.12 or newer**; it uses no third-party packages, so no virtual environment and no `pip install` are required. The result is a platform-independent wheel (`py3-none-any`): a wheel built on one system installs on all three.

Check your Python version first (it must print 3.12 or higher):

| System | Check | If Python is missing |
| --- | --- | --- |
| Windows | `py -3 --version` | Install Python from python.org and keep the *py launcher* option enabled. |
| Linux | `python3 --version` | Install it with your package manager, for example `sudo apt install python3` (Debian/Ubuntu), `sudo dnf install python3` (Fedora) or `sudo pacman -S python` (Arch). Older distributions may ship a version below 3.12. |
| macOS | `python3 --version` | `brew install python@3.12` (Homebrew) or the installer from python.org. |

#### Windows

Double-click `BUILD_LASERCA.bat`. It builds the wheel and opens the `dist` folder. Or, in PowerShell or Command Prompt, from the project folder:

```text
py -3 build_wheel.py
```

#### Linux

In a terminal, from the project folder:

```bash
python3 build_wheel.py
```

#### macOS

In Terminal, from the project folder:

```bash
python3 build_wheel.py
```

#### Result

The wheel is written to `dist/Laserca-<version>-py3-none-any.whl` and its path is printed. Install it in OrcaSlicer with **File → Plugins → Install local plugin** and restart OrcaSlicer completely. The *Troubleshooting* section below covers a wheel that OrcaSlicer rejects.

#### Optional: run the checks

From the project folder, with the same Python:

```bash
python3 -m unittest tests.verify_platforms tests.verify_spline
```

(On Windows use `py -3` instead of `python3`.) The tests need no extra packages; a few are skipped depending on the system and on optional packages such as `ezdxf`. `tests/verify_browser.py` additionally needs Playwright.

On Linux and macOS the installed plugin needs the `fonttools` package for Text Maker (declared in the wheel metadata); see *Text Maker reports a missing package* under *Troubleshooting* if it is missing.

### Changing the version

Edit:

```text
VERSION.txt
```

For example:

```text
1.1.1
```

Then build again. The wheel metadata and output filename use the value from `VERSION.txt`.

`py3-none-any` is the standard Python wheel compatibility tag: Python 3, no compiled Python ABI dependency, platform-independent wheel content.

---

## Repository layout

```text
README.md
LICENSE.txt
VERSION.txt
BUILD_LASERCA.bat
build_wheel.py

src/
  laserca/
    plugin.py
    page.html
    i18n.json
    icons/
      laser.svg
      laser.png

docs/
  INSTALL.md
  GCODE_FLAVORS.md
  images/

tests/
  verify_platforms.py
  verify_spline.py
  verify_browser.py
  spline_parser_runner.js
  spline_editor_runner.js

dist/
  Laserca-1.1.0-py3-none-any.whl
```

`build/` is temporary output created by the wheel builder and is ignored by Git.

---

## Troubleshooting

### OrcaSlicer asks for permissions several times

Laserca asks once, when it loads. If OrcaSlicer asks again for something Laserca does, check **Plugins → Laserca → Permissions**; items such as a new network address, a serial device plugged in later or a file outside your user folder are approved when first used. See `docs/INSTALL.md`, *Permissions*.

### OrcaSlicer reports plugin status Error after a locally built wheel

Use the included `BUILD_LASERCA.bat` / `build_wheel.py`. The builder writes wheel metadata and generated Python source with consistent LF line endings and creates the required wheel structure/RECORD hashes.

Do not rename the wheel to remove `py3-none-any`; those tags are part of the wheel filename format.

### OrcaSlicer still loads an old version

Remove the existing Laserca plugin, restart OrcaSlicer, install the new wheel, and restart again.

### Import DXF / Open / Save does not show a file dialog

Windows uses the system dialogs. On macOS and Linux the import buttons open the file chooser of the OrcaSlicer web view and saving opens a path dialog prefilled with your Downloads folder. If a dialog cannot be shown, a path dialog appears with a **Browse…** button and a field for the complete file path. **Shift+click** on an import button always opens the path dialog.

### Linux: cannot open the serial port

Add your user to the `dialout` group (`uucp` on Arch), then sign in again.

### Text Maker reports a missing package on Linux or macOS

Install `fonttools` for the Python used by OrcaSlicer (`pip install fonttools`). Windows does not need it.

### Machine 0,0 job will not start

Home X and Y first. On Duet, Laserca checks the real controller homing state. On UART, reconnecting clears remembered homing state, so perform an X/Y-capable `G28` again.

### Red unreachable area looks wrong

Check the active Orca profile, the laser X/Y offset and, on Duet, the configured axis min/max values. Laserca uses Orca printable-area coordinates for the bed and Duet axis limits for physical travel. It does not use the printable-bed boundary as a substitute for physical machine travel.

### G-code disappeared after editing

That is intentional stale-G-code protection. In Manual mode press **Generate G-code** again. In Auto mode Laserca generates a new program automatically from the latest state.

### Camera is blank

Use a direct camera image/MJPEG stream URL. Some web control pages block embedding or are not direct video/image streams.

---

## Safety

Laser systems can cause permanent eye injury, skin burns, fire and hazardous fumes.

Use appropriate hardware and procedures, including:

- a suitable enclosure,
- interlocks where appropriate,
- correct laser eye protection,
- extraction/ventilation,
- fire-resistant work area,
- a hardware emergency stop,
- supervised operation.

Do not rely on software as the only safety system.

Before the first real job on a machine:

1. verify axis directions,
2. verify the Orca bed origin and coordinate range,
3. verify the laser X/Y offset,
4. home the required axes,
5. run Jog tests with the laser disabled,
6. inspect generated G-code,
7. inspect the Speed and Power preview,
8. perform a dry motion test,
9. start with low power.

---

## License

Laserca is free and open-source software licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0-only)**.

See [LICENSE.txt](LICENSE.txt) for the complete license text.

---

## Author

**CICHR**

Laserca is an independent OrcaSlicer plugin project. OrcaSlicer, RepRapFirmware, Marlin, Klipper, OctoPrint, Moonraker and other named projects are independent projects. Their names and trademarks belong to their respective owners.
