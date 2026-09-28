<!-- Copyright (C) 2026 CICHR | SPDX-License-Identifier: AGPL-3.0-only -->

# G-code flavors

Laserca keeps the **connection backend** and the **G-code flavor** separate. For example, a machine may be reached through OctoPrint while the generated file uses Marlin 2 syntax, or through Moonraker while the generated file uses Klipper-compatible laser macros.

The selected flavor is saved for the active OrcaSlicer printer + laser-module combination.

| Flavor | Laser control emitted by Laserca | End wait | Notes |
|---|---|---|---|
| Marlin (legacy) | `M3 S...`, `M5`, power also repeated on `G1` | `M400` | Intended for Marlin-style laser/spindle control. |
| Marlin 2 | `M3 S...`, `M5`, power also repeated on `G1` | `M400` | Verify Marlin laser/spindle feature configuration and S range. |
| Klipper | `M3 S...`, `M5` | `M400` | Klipper has no universal laser command set; configure compatible `M3`/`M5` macros or equivalent. |
| RepRapFirmware | `M3 S...`, `M5`, power repeated on `G1` | `M400` | RepRapFirmware laser output using `M3`/`M5` and inline power. Put any controller-specific initialization required by the machine in Start G-code. |
| Repetier | `M3 S...`, `M5`, power repeated on `G1` | `M400` | Verify controller laser/spindle configuration. |
| RepRap / Sprinter | `M3 S...`, `M5`, power repeated on `G1` | `M400` | Generic RepRap-style laser mapping. |
| Smoothieware | `M3 S...`, `M5`, power repeated on `G1` | `M400` | Generic Smoothieware spindle/laser mapping. |
| Mach3 / LinuxCNC | Modal `M3 S...`, `M5` | — | CNC-style modal spindle/laser power. |
| Machinekit | Modal `M3 S...`, `M5` | — | Machinekit/LinuxCNC-style mapping. |
| Generic CNC / no extrusion | Modal `M3 S...`, `M5` | — | Generic XY laser/CNC output. |
| Teacup | Generic `M3 S...`, `M5` | — | Experimental; inspect generated G-code before use. |
| MakerWare | Generic `M3 S...`, `M5` | — | Experimental laser mapping; not a native MakerBot laser protocol. |
| Sailfish | Generic `M3 S...`, `M5` | — | Experimental laser mapping; verify every command before use. |

## Motion limits

Acceleration, jerk and maximum speed are stored per printer + laser-module combination in Laserca. When a Laserca value is blank, the corresponding XY limit is read from the selected OrcaSlicer machine profile. These limits always drive preview calculations.

When **Emit to G-code** is selected, Laserca uses these mappings where the firmware has a clear portable command set:

| Flavor | Acceleration | Maximum speed | Jerk / corner speed |
|---|---|---|---|
| Marlin / Marlin 2 | `M201 X… Y…` | `M203 X… Y…` in mm/s | `M205 X… Y…` in mm/s |
| RepRapFirmware | `M201 X… Y…` | `M203 X… Y…` in mm/min | `M566 X… Y…` in mm/min |
| Klipper | `SET_VELOCITY_LIMIT ACCEL=…` | `VELOCITY=…` | `SQUARE_CORNER_VELOCITY=…` |

For flavors without a portable runtime limit mapping, Laserca keeps the values for preview calculations and does not emit an uncertain controller command.

## Printer + laser-module G-code blocks

Each printer + laser-module combination has two editable custom G-code areas:

- **Start G-code** — inserted near the beginning of the file before Laserca's generated motion. Use it for any initialization required by the selected machine.
- **End G-code** — inserted after Laserca's generated motion and final laser-off/wait commands.

These fields are intentionally editable because different laser heads on the same printer can require different initialization and shutdown commands.

Examples:

- Machine-specific initialization belongs in **Start G-code** when required by the controller configuration.

## Power range

**Max. S** controls how a layer power percentage is converted to the numeric `S` value. For example, with `Max. S = 255`, 50% power is emitted approximately as `S128`.

Always match this value to the machine firmware configuration before enabling the laser.

---
Laserca is licensed under the GNU Affero General Public License v3.0. See [`../LICENSE.txt`](../LICENSE.txt).
