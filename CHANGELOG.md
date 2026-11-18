# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
