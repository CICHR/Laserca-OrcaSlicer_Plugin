"""Verify the work-offset handling for Start from: Machine 0,0 on G-code controllers (page.html helpers).

Run: python tests/verify_work_offset.py
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

RUNNER = Path(__file__).with_name('work_offset_runner.js')

stub = types.ModuleType('orca')
stub.pages = types.SimpleNamespace(PagesPluginCapabilityBase=object)
stub.base = type('Base', (object,), {})
stub.plugin = lambda cls: cls
stub.register_capability = lambda cls: None
stub.host = types.SimpleNamespace(app_language=lambda: 'en')
sys.modules.setdefault('orca', stub)
spec = importlib.util.spec_from_file_location('laserca_plugin_offset_test',
                                              str(Path(__file__).resolve().parents[1] / 'src/laserca/plugin.py'))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


def run(**job):
    cp = subprocess.run(['node', str(RUNNER)], input=json.dumps(job), encoding='utf-8', capture_output=True, timeout=15)
    if cp.returncode:
        raise AssertionError(cp.stderr)
    return json.loads(cp.stdout)


GRBL_REPLY = '''[G54:10.000,5.000,0.000]
[G55:-3.000,40.000,0.000]
[G56:0.000,0.000,0.000]
[G57:0.000,0.000,0.000]
[G58:0.000,0.000,0.000]
[G59:0.000,0.000,0.000]
[G28:0.000,0.000,0.000]
[G30:0.000,0.000,0.000]
[G92:1.000,2.000,0.000]
[TLO:0.000]
[PRB:0.000,0.000,0.000:0]
ok
[GC:G0 G54 G17 G21 G90 G94 M5 M9 T0 F0 S0]
ok
'''


class Shift(unittest.TestCase):
    def test_only_absolute_moves_change(self):
        text = ('G21\nG90\nG0 X10 Y20\nM4 S100\nG1 X15.5 F600 ; cut\nG2 X20 Y20 I2.5 J0\nG92 X0 Y0\n'
                'G28 X0\nG91\nG0 X5\nG90\nG1 Y.5\nX3 (modal move)\nM5\n')
        out = run(call='shift', text=text, dx=-3, dy=4).split('\n')
        self.assertEqual(out, ['G21', 'G90', 'G0 X7 Y24', 'M4 S100', 'G1 X12.5 F600 ; cut', 'G2 X17 Y24 I2.5 J0',
                               'G92 X0 Y0', 'G28 X0', 'G91', 'G0 X5', 'G90', 'G1 Y4.5', 'X0 (modal move)', 'M5', ''])

    def test_inch_programs_are_not_shifted(self):
        res = run(call='place', text='G20\nG90\nG0 X1 Y1\n', off={'dx': 5, 'dy': 5, 'what': 'test'}, asked=True)
        self.assertEqual(res['gcode'], 'G20\nG90\nG0 X1 Y1\n')
        self.assertIn('inches', res['lines'][0])

    def test_zero_or_missing_offset_leaves_the_job(self):
        res = run(call='place', text='G90\nG0 X1\n', off={'dx': 0, 'dy': 0, 'what': 'test'}, asked=True)
        self.assertEqual(res['gcode'], 'G90\nG0 X1\n')
        self.assertIn('zero', res['lines'][0])
        res = run(call='place', text='G90\nG0 X1\n', off=None, asked=True)
        self.assertIn('did not report', res['lines'][0])
        self.assertEqual(run(call='place', text='G90\nG0 X1\n', off=None, asked=False)['lines'], [])


class Queries(unittest.TestCase):
    def test_grbl_g54_plus_g92(self):
        res = run(call='parse', grbl=True, text=GRBL_REPLY)
        self.assertEqual(res['lines'], ['$#', '$G'])
        self.assertTrue(res['done'])
        self.assertEqual((res['offset']['dx'], res['offset']['dy']), (-11, -7))

    def test_grbl_active_g55(self):
        res = run(call='parse', grbl=True, text=GRBL_REPLY.replace('[GC:G0 G54', '[GC:G0 G55'))
        self.assertEqual((res['offset']['dx'], res['offset']['dy']), (2, -42))

    def test_grbl_waits_for_both_replies(self):
        self.assertFalse(run(call='parse', grbl=True, text=GRBL_REPLY.split('[GC:')[0])['done'])

    def test_klipper_gcode_base(self):
        text = ('// mcu: stepper_x:1000 stepper_y:2000\n// gcode: X:15.000000 Y:3.000000 Z:0.000000 E:0.000000\n'
                '// gcode base: X:5.000000 Y:-2.500000 Z:0.000000 E:0.000000\n// gcode homing: X:0.000000 Y:0.000000 Z:0.000000\nok\n')
        res = run(call='parse', flavor='klipper', text=text)
        self.assertEqual(res['lines'], ['GET_POSITION'])
        self.assertEqual((res['offset']['dx'], res['offset']['dy']), (-5, 2.5))

    def test_other_firmware_is_not_asked(self):
        self.assertIsNone(run(call='parse', flavor='marlin2', text=''))


class DuetWorkplace(unittest.TestCase):
    def status(self, axes, workplace):
        replies = {'move.axes': {'result': axes}, 'move.workplaceNumber': {'result': workplace}}

        def http(method, url, *args, **kwargs):
            key = next(k for k in replies if k in url.replace('%2E', '.'))
            return 200, json.dumps(replies[key]).encode()
        with patch.object(plugin, '_duet_connect', return_value=('standalone', 'http://duet/')), \
                patch.object(plugin, '_duet_disconnect'), patch.object(plugin, '_http_bytes', side_effect=http):
            return plugin._duet_homing_status('duet', '')

    def test_active_workplace_offsets_are_reported(self):
        axes = [{'letter': 'X', 'homed': True, 'min': 0, 'max': 300, 'workplaceOffsets': [0, 12.5, 0]},
                {'letter': 'Y', 'homed': True, 'min': 0, 'max': 200, 'workplaceOffsets': [0, -4, 0]},
                {'letter': 'Z', 'homed': True, 'workplaceOffsets': [0, 7, 0]}]
        self.assertEqual(self.status(axes, 1)['offsets'], {'X': 12.5, 'Y': -4.0})
        self.assertEqual(self.status(axes, 0)['offsets'], {'X': 0.0, 'Y': 0.0})

    def test_firmware_without_workplaces_reports_none(self):
        self.assertEqual(self.status([{'letter': 'X', 'homed': True}, {'letter': 'Y', 'homed': True}], 0)['offsets'], {})


if __name__ == '__main__':
    unittest.main(verbosity=1)
