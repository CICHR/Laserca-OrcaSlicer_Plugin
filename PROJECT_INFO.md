<!-- Copyright (C) 2026 CICHR | SPDX-License-Identifier: AGPL-3.0-only -->

# Project information

- Name: Laserca
- Version: 1.1.0
- Author: CICHR
- License: GNU Affero General Public License v3.0 (AGPL-3.0-only)
- Type: OrcaSlicer laser workflow plugin
- Platforms: Windows, Linux, macOS
- Controller model: Multi-machine / selectable G-code flavor
- Serial transport: UART / USB (Win32 serial on Windows, POSIX serial or pyserial on Linux and macOS)
- Network transports: Duet / RepRapFirmware, OctoPrint, Moonraker
- Layer model: only layers containing geometry are kept in the Cuts / Layers list
- Laser modules: multiple named laser heads per OrcaSlicer printer profile
- Settings scope: machine-dependent configuration per printer + laser-module combination
- Material library scope: shared by laser-module identity across printer profiles
- Machine synchronization: follows the active OrcaSlicer Prepare printer preset; selection is read-only in Laserca
- Connection synchronization: OrcaSlicer host data is preselected when present; printer/module-specific Laserca connection settings remain the fallback
- Laser offset: per-module XY offset from the 3D-printing nozzle, compensated in absolute G-code
- Motion output: calculations-only or supported flavor-specific G-code emission
- G-code preview: acceleration-aware Actual Speed view with OrcaSlicer-style 11-color legend, travel toggle and estimated time
- Motion model: per-module XY acceleration, jerk and maximum speed with OrcaSlicer profile fallback
- Machine controls: nine per-module Quick commands and configurable Jog distance/speed
- Cameras: two streaming addresses per printer + laser-module combination

This repository contains the Laserca plugin and its build tools. It does not contain OrcaSlicer source code.
