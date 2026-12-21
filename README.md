<p align="center">
  <img src="docs/images/laserca-logo.png" width="240" alt="Laserca logo">
</p>

<h1 align="center">Laserca</h1>

<p align="center">
  <strong>Laser editor, CAM workflow and machine control inside OrcaSlicer</strong><br>
  Import or create vector geometry, prepare cut/engrave layers, generate laser G-code, preview speed and power, and run the job without leaving OrcaSlicer.
</p>

<p align="center">
  <strong>Version 1.2.1</strong> · Windows · Linux · macOS · Author: <strong>CICHR</strong> · AGPL-3.0-only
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
4. Import DXF, SVG, Gerber or Ruida `.rd` geometry or a picture, draw shapes, create text, or create a speed/power test pattern.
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
- DXF import: AutoCAD R12 to 2018, text and binary files, with blocks, ellipses, splines and hatch boundaries.
- Built-in line, rectangle and ellipse tools.
- Editable **splines**: through points with handles, or control points with weights and degree.
- DXF `SPLINE` import (degree, knots, control points, weights); imported splines stay editable.
- **SVG import**: filled shapes go to fill engraving layers and strokes to line layers, one layer per colour; transparency lowers the layer power.
- Imports are centered on the bed or keep the coordinates of the file (**Settings → Import**).
- **Gerber (RS-274X) import** for any Gerber image (copper, solder mask, paste stencil, legend, outline or artwork), filled as drawn, inverted inside a frame, or as lines; for example to expose photoresist.
- **Ruida `.rd` import**: the cuts of a job file from RDWorks, LightBurn or Laserca come back as paths, with the speed and power of each layer.
- **Picture engraving**: PNG, JPG, BMP, GIF and WebP pictures burned in grayscale, with the power following the shade, or as a dither (threshold, ordered, Floyd-Steinberg, Atkinson, Jarvis, Stucki), with brightness, contrast, gamma and invert.
- **Edit nodes and Trim**: close shapes for fill engraving (open ends are marked, and Join connects selected points closer than a gap), move, add and delete points, cut lines and circles back to where they cross, and break paths apart.
- **Linux and macOS support** in addition to Windows: file dialogs, settings folders, serial ports and system fonts.
- **One permission dialog** when the plugin loads, instead of repeated prompts.
- Interface in the style of OrcaSlicer that follows the light or dark theme of OrcaSlicer.
- **Text Maker** that converts installed system fonts to vector outlines.
- Speed/Power **Test Pattern** generator.
- **Copy pattern**: repeat the selection in a grid, along a line or around a point.
- Direct object dragging, resizing and rotation handles.
- **Undo and redo** with Ctrl+Z and Ctrl+Y.
- Color-based Cuts / Layers workflow; the layers of the selected shapes are marked in the layer list.
- Cut/vector, line engraving and fill engraving modes.
- Fill direction (X, Y or any angle), one-direction or bidirectional fill, overscan and crosshatch; overcut for closed cuts; air assist per layer.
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
- **Ruida controllers (experimental)**: the job is sent as a Ruida RD job over USB (COM port) or LAN, or saved as an `.rd` file.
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

---

## Installation

Download the wheel from `dist` or from the release assets:

```text
Laserca-1.2.1-py3-none-any.whl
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

Explanations appear as tooltips, as in OrcaSlicer: rest the pointer on a button, a setting or a heading for 1.3 seconds and a box with its help opens next to the pointer. Some tooltips show live values, for example the reachable laser area on **Laser offset X/Y from nozzle**, the effective limits on **Machine motion** and the size of the file in the **DXF units** and **Import Gerber** dialogs.

### Undo and redo

**Ctrl+Z** undoes the last change of the drawing and **Ctrl+Y** (or **Ctrl+Shift+Z**) redoes it; on macOS use Cmd. **Undo** and **Redo** are also in the menu that opens on a right click on the work area. Every change of objects, layers and layer settings is one step: drawing, moving, resizing, rotating, deleting, imports, copy patterns, groups. Up to 100 steps are kept; in very large jobs fewer. Opening a project or **New** starts a new history. While a text field has the focus, Ctrl+Z undoes typing in that field instead.

### Selection and direct manipulation

Click an object to select it. The selected geometry is surrounded by a dashed transform rectangle.

The transform box has handles at the corners and at the middle of each side:

- drag the selected geometry itself to move it,
- drag a side handle to resize on one axis,
- drag a corner handle to resize on both axes; with the aspect-ratio lock on, the proportions stay the same,
- double-click a handle to switch the transform handles between resize and rotation mode,
- drag a rotation-mode handle to rotate the selection.

### Groups

Objects in a group are selected, moved and transformed together. Ctrl+click adds objects to the selection; **Group** in **Object tools** (or in the menu that opens on a right click) joins the selected objects into one group, and **Ungroup** splits the selected groups into single objects again. After Ungroup the whole former group stays selected; click one object to select it alone. Groups are saved in the project file. Dragging with the right mouse button still pans the view; a right click without dragging opens the menu.

A Gerber import is one group: every pad, every trace and every region is an object of its own inside it, so Ungroup lets you select, move or delete single traces and pads.

### Copy pattern

Select the objects to repeat and click **Copy pattern** in the tool bar on the left (the icon with four squares, below **Text**). The dialog has three kinds of pattern:

| Pattern | Settings |
| --- | --- |
| **Grid X × Y** | count of columns and rows; for each axis the spacing and the direction (right or left, up or down) |
| **Along a line** | count, direction (+X, −X, +Y, −Y or any angle) and spacing |
| **Circular** | centre of rotation, count, total angle or angle between copies, and whether the copies turn with the circle |

**Centre of rotation.** Click **Pick centre on the drawing**. The dialog hides and the anchor points of the visible drawing are marked; only these points can be picked:

| Anchor | Mark | Where |
| --- | --- | --- |
| Corner | square | where an outline turns by more than 15° |
| End point | square | ends of lines, open curves and arcs |
| Midpoint | triangle | middle of every straight line, open curve and arc |
| Centre | circle with a cross | centre of every object and group, of the selection when it has more than one object, of every circle, arc and closed curve |
| Quadrant point | diamond | the four points of a circle or ellipse on its horizontal and vertical axes, and those of them that lie on an arc |

The anchor under the cursor is filled and named, and the dashed preview already turns around it; click to take it. A click away from the anchors does nothing. **Esc** cancels and keeps the previous centre. In a large drawing only the anchors near the cursor are marked. You can also type the centre, or use **Selection centre** or **Bed centre**.

The spacing can be entered three ways: **Gap** is the space between neighbouring objects, **Pitch** is the distance from a point of one object to the same point of the next, and **Total length** is the distance from the first object to the last, divided evenly. Counts include the original. Positive angles go counterclockwise; a total angle of 360° spreads the copies evenly around the circle.

While the dialog is open, the copies are drawn as dashed outlines on the work area, and the dialog shows the size of the whole pattern and warns when part of it lies outside the work area. Drag the dialog by its title to see what it covers. **Create copies** adds the copies on the layers of the originals and selects them, so **Delete** removes them again. Each copy of a group is a group of its own; **Group the original and all copies** makes one group of the whole pattern instead.


The object inspector also provides numerical controls for:

- X position,
- Y position,
- width and height in mm,
- X/Y scale,
- aspect-ratio lock, for the size fields and for the corner handles (the side handles always stretch one axis),
- exact rotation: a positive angle turns the selection to the right (clockwise), a negative angle to the left; press Enter or the small rotate button,
- 90° rotation to the left or to the right,
- horizontal and vertical mirror,
- duplicate,
- center on bed,
- move to machine zero,
- group and ungroup,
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

### Edit nodes and Trim

Two tools in the left toolbar change the lines of a drawing.

**Edit nodes** is made mainly for closing shapes, so they can be fill engraved. Select the objects (or click one with the tool) to show their points:

- Open ends are orange circles, other points are squares. The bar counts the open ends; when it says **All paths closed**, the selection can be filled.
- Drag a point to move it. Drop it on another point (it snaps when it gets close) and the two become one point.
- Shift+click points, or drag a box around them, to select several. **Esc** clears the selected points.
- Double-click a line to add a point on it.
- **Delete** removes the selected points or the selected line. A point between two lines joins them into one straight line, and a point at the end of a path takes its line with it.
- **Break here** turns the selected point into separate points on the same spot, one for each line that meets there, and the path is open there. The points are drawn a few pixels apart along their own lines, so you can grab either one and move it without the other. An open path that falls into two pieces becomes two objects.

The bar above the editor and the right-click menu have:

| Button | Points selected | No points selected |
| --- | --- | --- |
| **Join** | two points: puts them on one point, at their middle. More points: joins the ones that are closer than **Gap** (0.1 mm by default) to another selected point; the others stay where they are, and the open ends among them are circled in red | nothing: a message asks you to select the points |
| **Close path** | two points: connects them with a straight line | links the open lines of the selection into closed shapes with straight lines: each open end is connected to the nearest open end of another line, and a path with only its own two ends left is closed. Points that lie on each other are joined first. Lines that form one shape become one object |
| **Break apart** | splits the selected objects into single lines: each line is an object of its own, out of any group, with its own end points | the same |

To close a drawing made of loose lines, such as a DXF: select it, choose **Edit nodes**, drag a box around all its points and press **Join**. If ends are left, they are circled in red and the message gives the distance between the two closest ones: raise **Gap**, select the points again and press **Join**, or use **Close path**. **Join** moves points that are closer than **Gap** onto each other; **Close path** leaves the points where they are and adds straight lines between them, at any distance. **Join** never joins two points inside closed paths, so small circles and letters keep their shape, and it removes lines that end up doubled between the same two points, because a doubled edge would cancel out in a fill. Points on different layers are not joined.

**Trim**: click the piece of a line, circle or curve you want to cut away. It is removed back to the nearest place on each side where it crosses another visible line, or itself. A line that crosses nothing is removed up to its ends, and a closed shape that crosses nothing is removed. The piece under the pointer turns red before you click.

After **Break here** or **Break apart** the paths are open, so they cannot be filled until they are joined again; select their points and press **Join** with the default **Gap** to put the separated points back together, or press **Close path**. Editing the points of a spline turns it into its straight lines. Ctrl+Z undoes every change. These tools leave pictures alone.

### Import: DXF, SVG, Gerber, Ruida .rd and pictures

One **Import** button opens all five kinds of file. The file dialog shows all supported files at first (DXF, SVG, Gerber, `.rd` and pictures); the filter list also has DXF only, SVG only, Gerber only, Ruida job only, Picture only and All files. Laserca recognises a DXF, SVG or Gerber file by its extension, or by its content when the extension is unusual. A Ruida job needs the `.rd` extension, and a picture one of `.png`, `.jpg`, `.jpeg`, `.bmp`, `.gif` and `.webp`.

### DXF import

Use **Import** with a `.dxf` file to bring vector geometry into the editor. Laserca reads text (ASCII) and binary DXF files from AutoCAD R12 up to 2018 and from other CAD and drawing programs. DXF layers and colours become Laserca layers.

- Lines, polylines (with arc segments), arcs, circles, ellipses, splines and the outlines of `SOLID` and `TRACE` entities.
- Blocks (`INSERT`), nested blocks too, with their scale, rotation, mirroring and arrays. Each block placed in the drawing becomes one group; **Ungroup** splits it into its parts. Entities on layer 0 inside a block take the layer of the block, as in CAD.
- Hatches: the boundary of each hatch is imported as an outline. Many programs save a filled shape twice, as an outline and as the hatch that fills it; such a boundary is added only once.
- Text, dimensions, images, paper-space layouts and entities on layers that are off or frozen are not imported. The console lists what was skipped.

**Units.** The header of a DXF file (`$INSUNITS`) says which unit it was drawn in. Inches, centimetres, metres and the other units are converted to millimetres. Many files leave the unit empty, and for those Laserca asks: the **DXF units** dialog shows the size the drawing gets in millimetres, centimetres, inches, pixels (96 per inch) or points (72 per inch), and whether it fits on the bed. Pick the unit of the program that made the file. Laserca remembers the choice for the next file without a unit.

Curves are converted to line segments with a 0.05 mm limit for the deviation. A DXF without usable geometry changes nothing.

**Several files in one job.** An import adds the drawing to the current job; nothing already in the editor is removed. Objects on a DXF layer whose name is already in the job go to that layer and use its settings; other DXF layers are added as new layers. Every new layer starts at 100 % power, whether you draw it or an import adds it (a Ruida layer keeps the power stored in the file); set the power of each layer for your material before you burn. Where an import lands is set in **Settings → Import → Placement of imported files**: **Center imported file on bed** (the default) puts each import in the middle of the bed, and **Respect imported file origin** keeps the coordinates of the file, so curves from several files that belong on top of each other line up exactly. The setting applies to DXF, SVG, Gerber, Ruida `.rd` files and pictures. The imported objects are selected afterwards, in case you want to move them. Only **New** and **Open project** start over with a different job.

### SVG import

**Import** reads SVG drawings (`.svg`).

- Filled shapes go to **Fill engraving** layers and strokes to **Cut / vector** layers. A shape with a fill and an outline in another colour gives both; an outline in the colour of the fill is left out.
- Each colour gets its own layer, named after the file, the kind and the colour, for example `logo fill #231F20`. Transparency (`opacity`, `fill-opacity`, `stroke-opacity` or a colour with alpha) lowers the power of the layer in proportion: an opaque fill gets 100 % power, a fill at 50 % opacity gets 50 %.
- Paths, rectangles (also with rounded corners), circles, ellipses, lines, polylines and polygons are read, with groups, transforms, `<use>`, symbols, nested `<svg>` elements, CSS rules for tags, classes and ids, `style` attributes and inherited colours. The fill rule (`nonzero` or `evenodd`) decides where a shape has holes. Overlapping shapes on one layer are filled once.
- Curves and arcs become short lines with a 0.02 mm limit for the deviation.
- Sizes in mm, cm, in, pt or pc are used as they are. A file without a physical size is read at 96 px per inch, the CSS standard; scale it afterwards if your program uses another value.
- Text and embedded pictures are not imported; convert text to paths in the drawing program first. Clipping paths and masks are ignored, so clipped shapes come in whole. A gradient fill is read as the average colour of its stops. The console lists what was left out.

The import is one group; **Ungroup** splits it into single shapes (see [Groups](#groups)).

### Gerber import

**Import** reads Gerber RS-274X files (`.gbr`, `.gtl`, `.gbl`, `.gts`, `.gbs`, `.gto`, `.gbo`, `.gtp`, `.gbp`, `.gko`, `.gm1`, `.art`, `.pho` and more). Any Gerber image works, not only copper: solder mask, paste stencil, legend, board outline, or artwork prepared for photoresist exposure or screen printing.

A dialog shows the size and content of the file and asks what the laser should do with it:

| Laser output | Use it for |
| --- | --- |
| Fill the dark areas | the image as drawn, for example the copper you want to keep |
| Fill the clear areas | the inverted image: everything inside a frame (the Gerber area plus a margin) except what the file draws |
| Lines only | centre lines of draws and outlines of pads and regions, without fill, for example a board outline or a stencil to cut |

Which fill mode you need depends on the process. Negative-working resist and film harden where the light hits, so fill the areas you want to keep. Positive-working resist washes out where the light hits, so fill the areas you want to remove.

**Mirror horizontally** flips the image for exposure through a film or from the back side. The fill line interval is the distance between scan lines (0.1 mm by default). Overlapping pads, traces and regions are filled once, and clear-polarity shapes cut holes in what was drawn before them, the same way a Gerber viewer shows the file. Negative images (`%IPNEG%`) are inverted automatically.

The image goes onto a new layer of its own as one group; **Ungroup** splits it into single pads, traces and regions (see [Groups](#groups)). Set speed and power for your material and resist before you start. With **Respect imported file origin** in **Settings → Import**, the image keeps the coordinates of the file, so several layers of one board (copper, mask, outline) line up exactly. If they lie outside the work area, a warning says so; select the layers of the board together and move them onto the bed. With **Center imported file on bed**, each file is centered on its own, so layers of different sizes do not line up. Aperture blocks (`AB`) and deprecated image commands such as `IR` and `OF` are not supported; the dialog lists a warning when a file uses them. Check the result in the G-code preview before running the laser.

### Ruida .rd import

**Import** also reads Ruida job files (`.rd`): the files that **Save to UFile** in RDWorks, **Save RD File** in LightBurn and **Save .rd** in Laserca write for the USB stick of a Ruida controller. The RDWorks version does not matter, because an `.rd` file holds the job in the controller's own format. Laserca finds the scramble key of the file by itself (0x88 on most controllers, 0x11 on the 634XG).

A job file holds laser moves, not the drawing they were made from:

- Every cut becomes a path. Curves and text come back as the short straight lines the controller runs.
- Engraving comes back as its scan lines, on a **Cut / vector** layer. Running it again burns the same lines, but more slowly than a fill layer and without overscan.
- Each layer of the file becomes a Laserca layer with the speed, maximum and minimum power and air assist of the file. A file layer whose speed or power changes along the way is split into several layers (`layer 1.1`, `layer 1.2`). A layer keeps its colour from the file unless another layer already uses it.
- Positions are read for the **Machine home corner** in **Settings → Controller** (top right unless you changed it). With **Respect imported file origin** (**Settings → Import**), a job that fits on the work area there stays in place, and a job made to start from the head position has no fixed place on the bed, so it goes to the bottom-left corner of the work area; move it where you need it. With **Center imported file on bed**, the job is centered on the bed.
- All paths of one file form a group; **Ungroup** splits them. The import adds to the current job, like a DXF import.

RDWorks project files (`.rld`) cannot be read, because their format is not published. Open the project in RDWorks and use **Save to UFile**, or export a DXF. A file with more than 300 000 laser moves, such as a large photo engraving, is refused because the editor would become too slow. The console shows the scramble key, the number of commands and moves, and any damage found in the file.

### Picture import and engraving

**Import** reads pictures: PNG, JPG, BMP, GIF and WebP. A picture is placed in the middle of the work area (in the bottom-left corner with **Respect imported file origin**) at 0.1 mm per pixel (254 DPI), made smaller if it would not fit, on a new layer in the **Image engraving** mode named after the file (for example **Picture logo** for `logo.png`), with power from 0 % for white to 100 % for black. Transparent parts count as white. A picture larger than 2500 pixels on its longest side is scaled down to 2500 pixels when it is imported.

Move, scale, rotate, mirror, duplicate and copy-pattern a picture like any other object. When one picture is selected, the **Picture** bar above the editor sets how it is burned:

| Setting | What it does |
| --- | --- |
| **Mode** | **Grayscale**: every dot is burned with a power between the min and max power of the layer, more for darker shades. **Threshold**: shades darker than the threshold are burned at max power, the rest not at all. **Ordered**, **Floyd-Steinberg**, **Atkinson**, **Jarvis** and **Stucki** are dithers: they turn shades into a pattern of dots burned at max power. A dither suits materials that do not darken evenly with power, such as anodised aluminium or slate. |
| **Brightness** | -100 to +100; positive values lighten the picture |
| **Contrast** | -100 to +100; positive values make dark parts darker and light parts lighter |
| **Gamma** | above 1 lightens the middle tones, below 1 darkens them |
| **Threshold** | 1 to 255, used by the Threshold mode |
| **Invert** | burns the light parts instead of the dark ones, for example on a dark material that turns light |
| **Reset** | back to the picture as imported |

The editor shows the picture as it will be burned, at the line interval of its layer. The bar also shows the DPI of the picture at its current size and the DPI the laser burns.

The laser settings are in the layer editor. **Image engraving** uses:

- **Speed** for every scan line.
- **Max power** for the darkest shade and **Min power** for the lightest shade that is still burned. Shades that come out white are not burned.
- **Line interval**: the distance between the scan lines and between the dots along a line. 0.1 mm is 254 DPI, and the layer editor shows the DPI next to it. Set it to about the size of the laser spot.
- **Scan direction**, **Bidirectional** and **Overscan**, as for fill engraving. Overscan matters most here: without it the edges of the picture come out darker.

Every change of power along a line is a separate move, so a 100 × 100 mm grayscale picture at 0.1 mm can give several hundred thousand lines of G-code; above 4 million moves Laserca stops and says so. Firmware that takes the power in the move lines (`G1 … S`) burns a picture without stopping between dots. On `M3`/`M5` firmware every change of power is an extra command. Ruida controllers get the power of each move in the job. Vectors on an **Image engraving** layer are filled as on a fill layer, and a picture on another layer is burned with the speed, power and line interval of that layer.

The project file keeps the pictures as gray pixels (about one byte per pixel) and is then saved as project version 5, which Laserca 1.1.0 and older cannot open.

---

## Text Maker

The Text Maker converts text into vector outline geometry.

It reads the fonts installed on your system and lets you choose:

- text,
- font family,
- text height in millimetres.

The preview under the fields shows your text in the chosen font while you type, with its size in millimetres. It is drawn from the same outlines that **Add text** puts on the work area, so what you see is what is cut. Before you type, the preview shows the name of the font in that font.

---

## Test Pattern generator

The Test Pattern tool creates a configurable matrix of speed/power test rectangles. Its button is at the bottom of the tool bar on the left, above **Fit view**.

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

The layer list marks every layer that holds part of the selection: the row is tinted with a teal bar on the left, and a line under the mode says how many selected objects are on it, for example **2 selected**. So you can see the color of a shape by clicking it. While shapes are selected only their layers are marked, and the palette rings their colors; with nothing selected the mark shows the active layer, which new drawings go to.

The eye button at the left of each row, next to the color, shows or hides the layer on the work area. A hidden layer is dimmed in the list, its shapes cannot be picked, and it is still burned while **Out** is ticked.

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
- fill spacing, scan direction, bidirectional fill, overscan and crosshatch (fill engraving),
- overcut (cut and line engraving),
- air assist.

### Operation modes

**Cut / vector**  
Follows vector geometry.

**Line engraving**  
Follows vector geometry as an engraving operation.

**Fill engraving**  
Builds scan/hatch lines inside closed geometry.

**Image engraving**  
Burns pictures line by line, with the power following the shade or as a dither. See *Picture import and engraving*.

### Fill, cut and air settings

These settings are in the layer editor (click a layer). Their defaults give the same G-code as before.

| Setting | Mode | What it does |
| --- | --- | --- |
| **Fill spacing** / **Line interval** | fill, image | distance between the fill lines; for pictures also the dot size along a line |
| **Scan direction** | fill, image | fill lines along X (horizontal), along Y (vertical) or at any angle |
| **Bidirectional** | fill, image | on: the head burns in both directions; off: every line runs in the same direction, which gives more even edges but takes longer |
| **Overscan** | fill, image | the head runs this far past both ends of every fill line with the laser off, so it is at full speed when the laser fires and the edges do not burn darker. The run is shortened where it would leave the work area. |
| **Crosshatch** | fill | a second fill at 90° to the first |
| **Overcut closed shapes** | cut, line engraving | a closed shape is cut this far past its start point, so the cut closes cleanly |
| **Air assist** | all | sends the **Air assist on** command before the layer and **Air assist off** after it |

Set the air assist commands in **Settings**, below Start and End G-code: `M8` and `M9` by default (coolant on and off, which most GRBL and Marlin laser machines use for the air pump). Use the command your firmware needs, for example a fan or output pin command.

Overscan works best on firmware that takes the laser power in the move lines (`G1 … S`): Marlin, RepRapFirmware, Repetier, RepRap and Smoothieware. Laserca then keeps the laser armed at `S0` during the run-in and run-out, so the motion does not stop. On Klipper and the CNC flavors, which switch the laser with `M3`/`M5`, the run-in and run-out are still added. On Ruida the run-in and run-out are sent as moves with the laser off. Ruida ignores the air assist commands; use the air setting of the controller.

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
- fill spacing,
- scan direction, bidirectional fill, overscan and crosshatch,
- overcut,
- air assist.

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

Before the job starts, Laserca checks that it will run where the editor shows it:

- **Ruida:** Ruida controllers such as the RDLC320 run every job from the head position, whatever the job says. Laserca reads the head position just before sending and measures the whole job from it, so the job lands where the editor shows it, wherever the head was when you pressed **Start**.
- **GRBL over USB** (recognised by its start-up message) reports its work offsets with `$#` and `$G`: G54 to G59 and G92. **Klipper over USB** reports the G-code base offset with `GET_POSITION`. **Duet over the network** reports the offset of the active workplace in its object model. If an origin was set somewhere else, for example with `G92 X0 Y0` or `G10 L20`, Laserca shifts the job coordinates by that offset. The console shows what was found.
- Marlin and the other firmware types do not report such an offset. For them the job runs in the controller's G90 coordinates unchanged, so do not set a G92 origin before a Machine 0,0 job.

### Current head position

The current laser/head position is used as the selected object origin and the job is generated using relative positioning for the job body.

The 3×3 origin selector can use:

- top-left / top-center / top-right,
- middle-left / center / middle-right,
- bottom-left / bottom-center / bottom-right.

The origin point is measured from all shapes in the drawing, including those on hidden layers and on layers with **Out** unticked. Switching a layer off therefore does not move the rest of the job against the head.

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

The G-code page can be panned and zoomed independently from the editor. When you switch back to the **Editor** tab, the editor shows the whole bed again.

It provides:

- full toolpath preview,
- travel-path visibility toggle,
- progressive timeline slider,
- highlighted current movement,
- line numbers and a marked current line in the G-code text,
- estimated time,
- motion information,
- Orca-style legend selector.

The text beside the preview has line numbers. As the slider moves, the line of the current move gets a teal bar and a bold number, and the text scrolls to keep it in view. The bar above the text repeats the line number and the command.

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

With a Ruida controller, Laserca translates the G-code of a tile, or a line typed in the console, into Ruida commands (see [Ruida controllers](#ruida-controllers-experimental)).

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
- Moonraker / Klipper,
- Ruida controllers (experimental, see below).

Depending on the backend, Laserca stores host/IP/URL and API credentials separately for the selected printer + laser module.

Network actions support upload and upload + start.

### Ruida controllers (experimental)

> **Experimental.** Jobs and jog over USB have been tested on an RDLC320 controller. LAN, saved `.rd` files and other controllers have not been tested on real hardware yet. Start with low power on a scrap piece, stay at the machine with the emergency stop in reach, and report what works and what does not in the GitHub issues.

Ruida controllers, used in many CO2 laser cutters, do not run G-code. Laserca converts the generated G-code into a Ruida RD job and sends that instead, over the USB cable or over the network.

1. In **Settings → Controller** set **Controller type** to **Ruida (experimental)**.
2. Set **Machine home corner** to the corner where the machine homes after power-on (top right on many Ruida machines, top left on others). It sets the directions of the controller axes: if **Jog** X+ moves the head to the left, or the job comes out mirrored, the corner is wrong. Keep the scramble key at 0x88 unless your controller uses 0x11 or 0x38.
3. Choose **Start from**:
   - **Current head position**: the job is placed around the head. The **Object origin** grid decides which point of the object is where the head is: a corner, the middle of an edge or the centre. Jog the head there first.
   - **Machine 0,0**: the job lands where the editor shows it on the bed, wherever the head is when you press **Start**.

   Ruida controllers such as the RDLC320 run every job from the head position: job coordinate 0,0 is wherever the head stands when the job starts. So just before sending, Laserca reads the head position from the controller (the console shows it) and measures the whole job from there. With **Current head position** the object origin is at the head; with **Machine 0,0** every position is the bed position minus the head position. A job that would reach outside the bed is not sent. When the job has finished, the controller usually takes the head back to where it started.
4. Connect the controller:
   - **USB:** choose **UART / USB**, select the COM port of the controller (`/dev/ttyUSB0` on Linux) at 115200 baud and press **Connect**. The console shows whether the controller answered.
   - **LAN:** choose **LAN** and enter the IP address of the controller, shown in the network settings on the controller panel.
5. Generate the G-code and press **Start** (**Upload + Start** on LAN). The controller starts the job as soon as it has received it.

The USB port of a Ruida controller is an FTDI USB-serial chip. Windows needs the FTDI driver, which RDWorks installs; Linux and macOS have it built in. On Linux, add your user to the `dialout` group.

**Save .rd** (in **Settings → Controller**) writes the job as an `.rd` file for the USB stick of the controller. A file is also measured from the head: with **Current head position** it runs around wherever the head is, and with **Machine 0,0** it is measured from the home corner, so home the machine before starting it on the controller. **Import** reads a saved file back into the editor (see [Ruida .rd import](#ruida-rd-import)). Pause, Resume and Stop send the matching Ruida commands. **E-STOP sends the same stop command; it is not a hardware emergency stop.** **Jog** moves X and Y: Laserca reads the head position from the controller and sends a move to the new position, kept inside the work area. Z jog is not available. **Home X/Y** in the Jog panel homes the machine, and **◆** shows the head position.

**Quick commands and the console.** A Ruida controller does not run G-code, so Laserca translates these commands into Ruida commands:

| G-code | Ruida |
| --- | --- |
| `G28`, `G28 X Y`, `$H` | home X and Y (the controller always homes both) |
| `G0` / `G1` with X and/or Y | move there with the laser off; the speed is `F` (mm/min) or else the Jog speed |
| `G90` / `G91`, `G20` / `G21` | absolute or relative moves, inches or millimetres |
| `G4 P…` / `G4 S…` | wait (P in milliseconds, S in seconds) |
| `M400` | wait until the machine has stopped |
| `M114` | show the head position in the console |
| `M25` / `M24` / `M112` | pause, resume and stop the job |

`M5`, `M3 S0`, `G17`, `G94`, comments and empty lines are skipped. Coordinates are bed coordinates, the same as in the editor and in the generated G-code. Each move waits until the previous move or homing has finished. Before anything is sent, Laserca checks every line: if one cannot be translated (a Z move, a line that switches the laser on, `G92`, `M106` or any other command) or an absolute move lies outside the bed, nothing is sent and the message names the line. A relative move that would leave the bed stops the command at that line.

In the **G-code preview**, the **Ruida job** view lists the commands Laserca sends to the controller: what each one does and its bytes before scrambling, one numbered line per command. The line made from the current G-code move is marked, so you can see which Ruida command a G-code line becomes. The **G-code** view shows the G-code the job is made from.

Only one program can talk to the controller at a time, so close RDWorks and LightBurn first.

The protocol details come from the open-source [MeerK40t](https://github.com/meerk40t/meerk40t) project and the [kkaempf/ruida](https://github.com/kkaempf/ruida) documentation.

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
- fill spacing and the fill, overcut and air assist settings,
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
python3 -m unittest tests.verify_platforms tests.verify_spline tests.verify_dxf tests.verify_gerber tests.verify_layer_pattern tests.verify_work_offset tests.verify_ruida
```

(On Windows use `py -3` instead of `python3`.) The tests need no extra packages, but the checks of the editor code (splines, DXF, Gerber, layers and patterns, work offsets) run it in Node.js; a few are skipped depending on the system and on optional packages such as `ezdxf`. `tests/verify_browser.py` additionally needs Playwright.

On Linux and macOS the installed plugin needs the `fonttools` package for Text Maker (declared in the wheel metadata); see *Text Maker reports a missing package* under *Troubleshooting* if it is missing.

### Changing the version

Edit:

```text
VERSION.txt
```

For example:

```text
1.1.2
```

Then build again. The wheel metadata and output filename use the value from `VERSION.txt`.

`py3-none-any` is the standard Python wheel compatibility tag: Python 3, no compiled Python ABI dependency, platform-independent wheel content.

---

## Repository layout

```text
README.md
CHANGELOG.md
PROJECT_INFO.md
AUTHORS.md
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
  verify_dxf.py
  verify_gerber.py
  verify_layer_pattern.py
  verify_work_offset.py
  verify_ruida.py
  verify_browser.py
  *_runner.js            (run the editor code in Node.js)

dist/
  Laserca-1.2.1-py3-none-any.whl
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

### Import / Open / Save does not show a file dialog

Windows uses the system dialogs. On macOS and Linux the import buttons open the file chooser of the OrcaSlicer web view and saving opens a path dialog prefilled with your Downloads folder. If a dialog cannot be shown, a path dialog appears with a **Browse…** button and a field for the complete file path. **Shift+click** on an import button always opens the path dialog.

### Linux: cannot open the serial port

Add your user to the `dialout` group (`uucp` on Arch), then sign in again.

### Text Maker reports a missing package on Linux or macOS

Install `fonttools` for the Python used by OrcaSlicer (`pip install fonttools`). Windows does not need it.

### Ruida: no answer from the controller

USB: check the COM port, the baud rate (115200) and the scramble key, and that the FTDI driver is installed. LAN: check the IP address on the controller panel, that the computer and the controller are in the same network, and the scramble key. Close RDWorks and LightBurn. A firewall must let UDP replies in on port 40200.

### Ruida: the job is mirrored or in the wrong place

Set **Machine home corner** to the corner where the machine homes, check **Start from** and the **Object origin**, and generate the G-code again. With **Current head position** the object is placed around the head, not where the editor shows it on the bed. Before each job the console shows the head position Laserca read; press **◆** and compare it with the position on the controller panel.

### DXF drawing has the wrong size

The file has no unit in its header and the wrong unit was picked in the **DXF units** dialog. Import it again and pick another unit; the dialog shows the size each unit gives.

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
