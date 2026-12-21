# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.1] - 2026-12-19

### Added
- **SVG import**. Filled shapes go to fill engraving layers and strokes to line layers, one layer per colour. Transparency lowers the power of the layer in proportion. Paths, basic shapes, groups, transforms, `<use>`, symbols, CSS rules and the fill rule are read; text and embedded pictures are reported and left out.
- **Settings → Import → Placement of imported files**: **Center imported file on bed** (the default) or **Respect imported file origin**, for DXF, SVG, Gerber, Ruida `.rd` files and pictures. DXF, Gerber and `.rd` files used to keep the coordinates of the file; choose **Respect imported file origin** for that, for example for several Gerber layers of one board.
- Layer list: an eye button at the left of each row shows or hides the layer on the work area, and the layers of the selected shapes are marked with a tint, a teal bar and the number of selected objects. With nothing selected, the active layer is marked. The **Speed**, **Power** and **Passes** columns are narrower, so layer names have more room.
- Line numbers in the **G-code** and **Ruida job** views of the G-code preview. The line of the current step gets a teal bar and stays in view; in the Ruida view it is the command made from that G-code line.
- The Text maker shows a live preview of the text in the chosen font, with its size in millimetres. It uses the same outlines as **Add text**; before you type, it shows the font name in that font.

### Changed
- Generated G-code no longer repeats `M5` (laser off) between paths and leaves out travel moves to where the head already is. A fill engraving job has one line less per scan line, about 20% fewer lines; the moves and the laser power are the same as before.
- Every new layer starts at 100 % power (it was 20 %), whether it is drawn or added by an import; a Ruida layer keeps the power stored in the file. SVG transparency scales from that, so 50 % opacity gives 50 % power, and a picture burns from 0 % for white to 100 % for black.
- The help texts are no longer printed in boxes. In Settings, the Layers panel and the DXF units, Gerber and network dialogs they open as a tooltip when the pointer rests 1.3 seconds on the label, heading or button they belong to, like the tooltips of OrcaSlicer. Button tooltips use the same box and delay.

### Fixed
- Rotation turned the opposite way to the arrows. A positive angle now turns the selection to the right (clockwise) and a negative angle to the left, Enter in the angle field rotates the selection, and the two large buttons show **90°** with a left-turn and a right-turn arrow that match the way they turn.
- With **Current head position**, unticking **Out** for a layer moved the start point of the job, because the origin was measured from the output layers only. It is now measured from all shapes, so the remaining layers burn in the same place.
- The aspect-ratio lock did not apply to the corner handles on the drawing. With the lock on, dragging a corner keeps the proportions; the side handles still stretch one axis.
- With a Ruida controller, importing a file, **New** and **Open project** stopped with "Cannot create property 'fitted' on string 'gcode'" after the **G-code** or **Ruida job** tab of the preview was clicked.

## [1.2.0] - 2026-12-13

### Added
- **Gerber (RS-274X) import** for any Gerber image: copper, solder mask, paste stencil, legend, board outline, or artwork for photoresist exposure and screen printing.
  - **Fill the dark areas** fills the image as drawn. **Fill the clear areas** fills everything inside a frame except the image, for positive resist or negative film. **Lines only** draws centre lines and outlines without fill.
  - Overlapping shapes are filled once, clear-polarity (`%LPC%`) shapes cut holes, and negative images (`%IPNEG%`) are inverted.
  - Standard apertures, aperture macros (KiCad rounded pads included), regions, arcs, step and repeat, millimetre and inch files. Unsupported commands are reported as warnings.
  - Each import goes onto its own layer, keeps the coordinates of the file and can be mirrored. It is one group; **Ungroup** splits it into single pads, traces and regions.
- **Ruida `.rd` import.** **Import** reads the job files that RDWorks (**Save to UFile**), LightBurn (**Save RD File**) and Laserca (**Save .rd**) write, on Windows, Linux and macOS. The scramble key (0x88, 0x11 or 0x38) is found from the file.
  - Cuts come back as paths, curves as short lines and engraving as scan lines. Each layer of the file becomes a layer with its speed, minimum and maximum power and air assist.
  - A job that fits on the work area keeps its position for the home corner set in Settings. A job made to start from the head is put in the bottom-left corner.
  - RDWorks project files (`.rld`) cannot be read; their format is not published.
- **Picture import and engraving.** **Import** reads PNG, JPG, BMP, GIF and WebP pictures. A picture is an object like any other: move, scale, rotate, mirror and copy it.
  - The **Picture** bar sets the mode (grayscale, threshold, or an ordered, Floyd-Steinberg, Atkinson, Jarvis or Stucki dither), brightness, contrast, gamma, threshold and invert. The editor shows the result.
  - New layer mode **Image engraving** with speed, min and max power, line interval (with its DPI), scan direction, bidirectional and overscan. In grayscale the power of each dot follows its shade.
  - Pictures are saved in the project file.
- **Ruida controllers (experimental)**. Tested on an RDLC320 over USB. LAN, saved `.rd` files and other controllers have not been tested on real hardware, so start with low power on a scrap piece and stay at the machine.
  - **Settings → Controller → Controller type: Ruida (experimental)** converts the generated G-code into a Ruida RD job and sends it over USB or LAN. **Save .rd** writes the job for the USB stick of the controller.
  - **Start from: Machine 0,0** runs the job where the editor shows it, and **Current head position** puts the chosen **Object origin** at the head. Ruida controllers run every job from the head, so Laserca reads the head position before sending and measures the job from it. A job that would reach outside the bed is not sent.
  - Jog in X and Y, **Home X/Y**, reading the head position (**◆**), Pause, Resume and Stop.
  - Quick commands and console lines such as `G28`, `G0 X Y`, `G4` and `M114` are translated into Ruida commands. If a line has no Ruida equivalent, nothing is sent and the message names the line.
  - The G-code preview has a **Ruida job** view that lists the commands that are sent.
  - The protocol follows the open-source [MeerK40t](https://github.com/meerk40t/meerk40t) project and the [kkaempf/ruida](https://github.com/kkaempf/ruida) documentation.
- **Edit nodes** tool, made for closing shapes so they can be fill engraved:
  - Open ends are orange circles, and the bar counts them; **All paths closed** means the selection can be filled.
  - Drag a point; drop it on another point to join the two. Double-click a line to add a point. Delete removes the selected points or line.
  - **Break here** makes the selected point separate points on the same spot, drawn a few pixels apart, so each line end can be moved on its own.
  - Select several points with Shift+click or by dragging a box around them. **Join** puts them on one point, and **Close path** connects two of them with a line.
  - With no points selected, **Close path** links the open lines of the selection into closed shapes with straight lines, nearest ends first, and makes each shape one object. Separate shapes are not linked to each other, and a single straight line is not closed onto itself.
  - With more than two points selected, **Join** joins only the ones that are closer than **Gap** (0.1 mm by default) to another selected point. The others stay where they are, and the open ends among them are circled in red. Points inside closed shapes are not joined, so small circles and letters keep their shape. With no points selected, **Join** changes nothing and says so.
  - Lines left doubled between the same two points are removed, because they would cancel out in a fill.
- **Trim** tool: click a piece of a line, circle or curve to cut it back to the nearest crossings.
- **Close path** and **Break apart** in the edit bar and the right-click menu, next to **Join**. **Break apart** splits the selected objects into single lines, each an object of its own, so the Select tool picks one line.
- **Undo and redo** with Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z (Cmd on macOS), or in the right-click menu of the work area. Up to 100 steps of changes to objects, layers and layer settings.
- **Copy pattern** (tool bar, below Text) repeats the selection in a grid, along a line or around a point, with a preview before the copies are made. Spacing can be given as gap, pitch or total length. The centre of a circular pattern is picked on an anchor point of the drawing: a corner, end point, midpoint, centre or quadrant point.
- **Groups.** **Group** and **Ungroup** in Object tools and in the right-click menu. Objects in a group are selected, moved and transformed together, and groups are saved in the project file.
- **New layer settings.** Fill engraving: scan direction (X, Y or any angle), bidirectional or one-direction fill, overscan and crosshatch. Cut and line engraving: overcut of closed shapes. All modes: air assist, with the on and off commands set in Settings (`M8`/`M9` by default). They are saved in projects and material presets; with the defaults the G-code is the same as before.
- **DXF import reads much more.**
  - Blocks (`INSERT`): nested, scaled, rotated, mirrored, in arrays and drawn in other units. Before, a drawing made of blocks imported nothing. Each block becomes a group.
  - `ELLIPSE`, `HATCH` boundaries, `SOLID` and `TRACE` outlines. A hatch boundary that repeats an outline already in the drawing is not added twice.
  - Drawing units (`$INSUNITS`). A file without a unit opens a **DXF units** dialog that shows the resulting size for each unit and remembers the choice.
  - Binary DXF, R12 files, mirrored arcs and circles, and files with doubled carriage returns. Paper space and layers that are off or frozen are left out, and the console lists what was skipped.
- **Machine 0,0 on G-code controllers:** before the job starts, Laserca reads the work offset from GRBL and Klipper over USB and from Duet over the network and shifts the job by it. An origin set with `G92` or `G10 L20` no longer moves the job away from where the editor shows it.
- Serial connections at 250000 baud on Linux and macOS without `pyserial`.
- Tests for Gerber, Ruida (against a simulated controller), the `.rd` import, pictures, the edit tools, DXF, work offsets, layer settings and copy patterns.

### Changed
- **One Import button** for DXF, Gerber, Ruida `.rd` files and pictures replaces Import DXF. The file type is recognised by its extension or, if that is unusual, by its content. The file dialog has a filter for each type.
- **New icons in the left toolbar**, so every tool looks different: the two spline tools, Edit nodes, Copy pattern and Test pattern were easy to mix up. The toolbar scrolls when the window is too low to show all tools.
- A click without dragging on an object inside a larger selection selects that object, or its group, alone.
- The **Test pattern** button moved to the bottom of the tool bar, above Fit view.
- All top bar buttons have the same size, which follows the longest translated label.
- **Settings → Information** shows the real plugin version; it said 1.0.
- Project files store groups, Gerber fill groups and the new layer settings, which older versions ignore. A project that holds a picture is saved as project version 5, which Laserca 1.1.0 and older cannot open; projects without pictures stay version 4.
- macOS: **Delete** removes the selected objects, **Cmd**+click adds to the selection, **Cmd+D** duplicates, and **Ctrl**+click works as a right click.
- Touchpads zoom smoothly, and swiping sideways no longer zooms.
- Linux and macOS: Laserca asks before it overwrites an existing file. If it cannot save the settings, it says so.

### Fixed
- **Linux: start position and other drop-downs jumped back** to their old value, for example **Current head position** to **Machine 0,0**. Every drop-down or file dialog also deleted the generated or loaded G-code. Laserca reloaded the saved settings each time the window got the focus. On any system, this could also happen on returning to the OrcaSlicer window.
- Linux and macOS: Text Maker could take a bold or thin font instead of the regular one.
- Linux and macOS: unplugging the serial cable could keep one processor core busy. The console now reports it.
- After a lost serial connection the status still said **Connected**.
- The job progress in the status bar could cover the text next to it.
- Linux: the save dialog suggested the home folder when the Downloads folder has a translated name.
- Importing a DXF file deleted everything already in the editor. An import now adds to the current job and selects the new objects, and every file keeps its coordinates. Objects on a DXF layer with the name of an existing layer take over that layer's settings. Only **New** and **Open project** start a different job.
- The editor lagged with large drawings: one redraw of 150 000 edges took 5 to 20 seconds and now takes a fraction of a second. The G-code preview reads the G-code once instead of on every redraw.
- Back on the **Editor** tab after the G-code preview, the bed could be off the screen. The editor now shows the whole bed.
- The **Delete** icon was hard to see in the dark theme.
- The COM port box could be too narrow to show the port name, and a saved port that was no longer connected left it at "COM…". The box is wider, it picks the first port found when the saved one is gone, and it shows only "COM" when there is no port.

## [1.1.0] - 2026-11-17

Changes since 1.0.0. On Windows the Win32 file dialogs, Win32 serial port and GDI text outlines work as in 1.0.0.

### Added
- **Editable splines.**
  - **Spline through points:** the points lie on the curve. Click to add points, drag while clicking to pull out a handle, double-click or Enter to finish, click the first point to close the curve.
  - **Control-point spline:** control vertices with a weight each and a degree from 1 to 5.
  - Select a spline to edit it: drag points and handles, set weight, degree and Closed, double-click the curve to add a point, Delete removes the selected point, Auto handle restores the automatic tangent.
  - Moving, rotating, scaling, mirroring, duplicating, saving and loading keep a spline editable. G-code is generated from the flattened curve (0.05 mm chord deviation).
- **DXF `SPLINE` import** (degree, knots, control points, weights). The imported spline is editable. A spline with only fit points is approximated and a warning is shown; an invalid spline is skipped with a warning instead of producing a partial path.
- **One permission dialog.** Laserca declares what it needs (user folder and mounted drives, system fonts and serial devices on Linux/macOS, threads) in a single request when it loads, instead of asking again and again while you work.
- **Linux and macOS support.** 1.0.0 worked on Windows only.
  - File dialogs: on macOS and Linux Laserca opens the file chooser of the OrcaSlicer web view for import and a prefilled path dialog for saving. It starts no helper program (`osascript`, `zenity`, `kdialog`), so no permission to run programs is needed. If a dialog cannot be shown, a path dialog with a **Browse…** button opens. Shift+click on an import button opens the path dialog, Alt+click the web view chooser.
  - Text Maker with system fonts through the `fonttools` package (declared as a dependency of the wheel on these systems); TrueType and OpenType curves are flattened and `.ttc` collections work. The font list is read when Text Maker or the Test Pattern opens.
  - Serial port: POSIX serial without extra packages, optional `pyserial`, detection of `/dev/ttyUSB*`, `/dev/ttyACM*`, `/dev/ttyAMA*` and `/dev/cu.*`, and a hint to join the `dialout` group when access is denied.
- PNG tab icon for macOS and Linux (Windows keeps the SVG icon).
- `tests/` with spline, platform and browser checks.

### Changed
- **Redesigned interface in the style of OrcaSlicer.** The colours still come from the active OrcaSlicer theme (light or dark), so Laserca follows it automatically.
  - Flat, rounded controls with a clear hover and focus state; focused fields get an accent ring.
  - Underlined tabs instead of filled blocks, a flat tool column with a highlighted active tool, and cards with an accent section marker in the side panel.
  - Floating information (cursor position, spline bar, G-code timeline, notifications) uses translucent rounded panels; notifications carry a colour edge for information, warning and error.
  - Softer viewport and bed colours, thin scrollbars, rounder dialogs, a Laserca mark in the title bar.
  - The "G-code is current" indicator follows the theme and stays readable in light mode.
- Fonts are listed on demand on Linux and macOS, and no helper program runs at start-up (the Linux serial list is probed without listing directories).
- The generated G-code header and the HTTP `User-Agent` report the plugin version.
- `build_wheel.py` runs on any operating system; `BUILD_LASERCA.bat` remains as the Windows launcher.
- Documentation covers Linux and macOS, permissions, splines and troubleshooting.

### Fixed
- **Repeated permission prompts.** Settings were saved through a temporary file and a rename, which OrcaSlicer audits as file creation and deletion (creation outside granted folders is denied, every deletion needs approval). Files are now written in place. Modules and text codecs (`termios`, `select`, `fontTools`, UTF-8 BOM, Windows-1250/1252) are loaded when the plugin starts, because OrcaSlicer blocks reading Python library files later.
- **Machine settings and the laser-module/material library are saved on Linux and macOS.** 1.0.0 located the OrcaSlicer user directory through `%APPDATA%` only. It is now found on Windows, macOS, Linux (including `XDG_CONFIG_HOME`) and Flatpak.
- Importing an empty or invalid DXF no longer clears the current drawing; empty G-code and invalid project files are rejected with a message.
- Canvas colours are resolved for older WebKit builds that do not support `color-mix()`.
- The plugin no longer imports Windows-only modules on Linux and macOS.

## [1.0.0] - 2026-01-08

### Added
- Initial release of Laserca OrcaSlicer plugin
- Laser cutting/engraving workflow integration
- DXF import and vector editing
- G-code generation with multiple flavor support
- Machine profile integration with OrcaSlicer
- Network printing support (Duet, OctoPrint, Moonraker)
- Camera monitoring
- Material library with technology presets
