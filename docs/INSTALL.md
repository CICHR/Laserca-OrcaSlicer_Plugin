<!-- Copyright (C) 2026 CICHR | SPDX-License-Identifier: AGPL-3.0-only -->

# Installation

## Install the plugin

1. Start OrcaSlicer.
2. Open **File → Plugins → Install local plugin**.
3. Select `dist/Laserca-1.0.0-py3-none-any.whl`.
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
