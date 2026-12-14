"""Verify the layer settings (scan direction, bidirectional, crosshatch, overscan, overcut) and the Copy pattern
transforms in page.html, and that the Ruida conversion reads overscan moves as travel.

Run: python tests/verify_layer_pattern.py
"""
from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
import types
import unittest
from pathlib import Path

RUNNER = Path(__file__).with_name('layer_pattern_runner.js')

stub = types.ModuleType('orca')
stub.pages = types.SimpleNamespace(PagesPluginCapabilityBase=object)
stub.base = type('Base', (object,), {})
stub.plugin = lambda cls: cls
stub.register_capability = lambda cls: None
stub.host = types.SimpleNamespace(app_language=lambda: 'en')
sys.modules.setdefault('orca', stub)
spec = importlib.util.spec_from_file_location('laserca_plugin_layer_test',
                                              str(Path(__file__).resolve().parents[1] / 'src/laserca/plugin.py'))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


def run(call, *args, **extra):
    cp = subprocess.run(['node', str(RUNNER)], input=json.dumps({'call': call, 'args': list(args), **extra}),
                        encoding='utf-8', capture_output=True, timeout=15)
    if cp.returncode:
        raise AssertionError(cp.stderr)
    return json.loads(cp.stdout)


def square(x=0, y=0, size=10):
    pts = [(x, y), (x + size, y), (x + size, y + size), (x, y + size), (x, y)]
    return [{'x1': a[0], 'y1': a[1], 'x2': b[0], 'y2': b[1]} for a, b in zip(pts, pts[1:])]


OPT = {'scanAngle': 0, 'bidirectional': True, 'crosshatch': False}


class ScanTests(unittest.TestCase):
    def test_horizontal_fill_alternates_unless_one_direction(self):
        both = run('buildScanPaths', square(), 1, OPT)
        self.assertEqual(len(both), 10)
        self.assertTrue(all(p[0]['y'] == p[1]['y'] for p in both))
        self.assertEqual([p[0]['x'] < p[1]['x'] for p in both[:4]], [True, False, True, False])
        one = run('buildScanPaths', square(), 1, {**OPT, 'bidirectional': False})
        self.assertTrue(all(p[0]['x'] < p[1]['x'] for p in one))
        self.assertEqual(sorted(p[0]['y'] for p in one), sorted(p[0]['y'] for p in both))

    def test_vertical_and_angled_fill(self):
        vertical = run('buildScanPaths', square(), 1, {**OPT, 'scanAngle': 90})
        self.assertEqual(len(vertical), 10)
        for p in vertical:
            self.assertAlmostEqual(p[0]['x'], p[1]['x'], places=9)
            self.assertAlmostEqual(abs(p[1]['y'] - p[0]['y']), 10, places=9)
        angled = run('buildScanPaths', square(), 1, {**OPT, 'scanAngle': 30})
        self.assertGreater(len(angled), 10)
        for p in angled:
            dx, dy = p[1]['x'] - p[0]['x'], p[1]['y'] - p[0]['y']
            self.assertAlmostEqual(math.degrees(math.atan2(dy, dx)) % 180, 30, places=6)
            for q in p:
                self.assertTrue(-1e-9 <= q['x'] <= 10 + 1e-9 and -1e-9 <= q['y'] <= 10 + 1e-9)

    def test_crosshatch_adds_a_fill_at_ninety_degrees(self):
        cross = run('buildScanPaths', square(), 1, {**OPT, 'crosshatch': True})
        self.assertEqual(len(cross), 20)
        self.assertEqual(sum(1 for p in cross if abs(p[0]['y'] - p[1]['y']) < 1e-9), 10)
        self.assertEqual(sum(1 for p in cross if abs(p[0]['x'] - p[1]['x']) < 1e-9), 10)

    def test_overscan_runs_past_both_ends_and_stays_on_the_bed(self):
        line = [{'x': 5, 'y': 5}, {'x': 8, 'y': 5}]
        self.assertEqual(run('overscanRun', line, 2, None), {'a': {'x': 3, 'y': 5}, 'b': {'x': 10, 'y': 5}})
        self.assertEqual(run('overscanRun', line, 7, {'w': 9, 'h': 9}), {'a': {'x': 0, 'y': 5}, 'b': {'x': 9, 'y': 5}})

    def test_overcut_continues_closed_paths_only(self):
        closed = [{'x': 0, 'y': 0}, {'x': 10, 'y': 0}, {'x': 10, 'y': 10}, {'x': 0, 'y': 10}, {'x': 0, 'y': 0}]
        self.assertEqual(run('overcutPath', closed, 13, .05)[5:], [{'x': 10, 'y': 0}, {'x': 10, 'y': 3}])
        self.assertEqual(len(run('overcutPath', closed, 1000, .05)), 9)  # at most one more round
        open_path = closed[:4]
        self.assertEqual(run('overcutPath', open_path, 5, .05), open_path)

    def test_layer_settings_defaults_and_project_keys(self):
        self.assertEqual(run('layerOptions', {}), {'scanAngle': 0, 'scanDir': 'x', 'overscan': 0, 'bidirectional': True,
                                                   'crosshatch': False, 'overcut': 0, 'airAssist': False})
        self.assertEqual(run('layerOptions', {'scanAngle': -90, 'overscan': 99})['scanDir'], 'y')
        self.assertEqual(run('layerOptions', {'scanAngle': -90, 'overscan': 99})['overscan'], 50)
        self.assertEqual(run('layerSettingsFrom', {'ScanAngle': 45, 'Bidirectional': False, 'Overscan': 2,
                                                   'Crosshatch': True, 'Overcut': 1.5, 'AirAssist': True}),
                         {'scanAngle': 45, 'bidirectional': False, 'overscan': 2, 'crosshatch': True, 'overcut': 1.5,
                          'airAssist': True})


BOX = {'minX': 10, 'minY': 20, 'maxX': 30, 'maxY': 30, 'w': 20, 'h': 10, 'cx': 20, 'cy': 25}
CENTRE = [{'x': 20, 'y': 25}]


def pattern(cfg, points=CENTRE):
    return run('patternTransforms', cfg, BOX, points=points)


class PatternTests(unittest.TestCase):
    def test_grid_with_gap_pitch_and_total_length(self):
        grid = pattern({'type': 'grid', 'cols': 3, 'rows': 2, 'xMode': 'gap', 'x': 5, 'xDir': 1,
                        'yMode': 'pitch', 'y': 12, 'yDir': -1})
        self.assertIsNone(grid['error'])
        self.assertEqual([c[0] for c in grid['copies']], [[45, 25], [70, 25], [20, 13], [45, 13], [70, 13]])
        total = pattern({'type': 'grid', 'cols': 5, 'rows': 1, 'xMode': 'total', 'x': 100, 'xDir': -1,
                         'yMode': 'gap', 'y': 0, 'yDir': 1})
        self.assertEqual([c[0][0] for c in total['copies']], [-5, -30, -55, -80])

    def test_line_along_an_angle(self):
        line = pattern({'type': 'line', 'count': 3, 'dir': 'angle', 'angle': 90, 'mode': 'gap', 'value': 2})
        self.assertEqual([c[0] for c in line['copies']], [[20, 37], [20, 49]])
        diagonal = pattern({'type': 'line', 'count': 4, 'dir': 'angle', 'angle': 45, 'mode': 'total', 'value': 30})
        step = 10 / math.sqrt(2)
        for k, c in enumerate(diagonal['copies'], 1):
            self.assertAlmostEqual(c[0][0], 20 + k * step, places=5)
            self.assertAlmostEqual(c[0][1], 25 + k * step, places=5)

    def test_circle_spreads_rotates_or_keeps_orientation(self):
        full = pattern({'type': 'circle', 'count': 4, 'cx': 20, 'cy': 0, 'angleMode': 'total', 'angle': 360,
                        'rotate': True}, points=[{'x': 20, 'y': 25}, {'x': 30, 'y': 25}])
        self.assertEqual(full['copies'][0], [[-5, 0], [-5, 10]])  # 90 deg counterclockwise, turned with it
        self.assertEqual(len(full['copies']), 3)
        half = pattern({'type': 'circle', 'count': 3, 'cx': 20, 'cy': 0, 'angleMode': 'total', 'angle': 180,
                        'rotate': False}, points=[{'x': 20, 'y': 25}, {'x': 30, 'y': 25}])
        self.assertEqual(half['copies'], [[[-5, 0], [5, 0]], [[20, -25], [30, -25]]])  # 0, 90, 180 deg; not turned
        steps = pattern({'type': 'circle', 'count': 3, 'cx': 20, 'cy': 0, 'angleMode': 'step', 'angle': -90,
                         'rotate': True})
        self.assertEqual([c[0] for c in steps['copies']], [[45, 0], [20, -25]])

    def test_invalid_counts_are_reported(self):
        self.assertIn('1 to 1000', pattern({'type': 'grid', 'cols': 0, 'rows': 1})['error'])
        self.assertIn('no copies', pattern({'type': 'grid', 'cols': 1, 'rows': 1, 'xMode': 'gap', 'yMode': 'gap'})['error'])
        self.assertIn('2 to 10000', pattern({'type': 'line', 'count': 1})['error'])


def seg(x1, y1, x2, y2, obj, layer='0'):
    return {'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'layerName': layer, 'objectId': obj}


def polygon(points, obj, closed=True, layer='0'):
    pairs = list(zip(points, points[1:] + points[:1] if closed else points[1:]))
    return [seg(a[0], a[1], b[0], b[1], obj, layer) for a, b in pairs]


def arc_points(cx, cy, r, a0, a1, n):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def anchors(segments, hidden=(), meta=None, extra=()):
    found = run('anchorPoints', segments, list(hidden), meta or {}, list(extra))
    return sorted((p['kind'], round(p['x'], 3), round(p['y'], 3)) for p in found)


class AnchorTests(unittest.TestCase):
    def test_rectangle_has_corners_midpoints_and_centre(self):
        self.assertEqual(anchors(polygon([(0, 0), (20, 0), (20, 10), (0, 10)], 'r')), sorted([
            ('corner', 0, 0), ('corner', 20, 0), ('corner', 20, 10), ('corner', 0, 10),
            ('mid', 10, 0), ('mid', 20, 5), ('mid', 10, 10), ('mid', 0, 5), ('centre', 10, 5)]))

    def test_circle_has_centre_and_four_quadrant_points_only(self):
        pts = arc_points(50, 20, 5, 0, 360, 72)[:-1]  # as the Ellipse tool draws it
        self.assertEqual(anchors(polygon(pts, 'c')), sorted([
            ('centre', 50, 20), ('quadrant', 55, 20), ('quadrant', 50, 25), ('quadrant', 45, 20), ('quadrant', 50, 15)]))

    def test_ellipse_has_centre_and_the_ends_of_its_axes(self):
        pts = [(10 + 8 * math.cos(2 * math.pi * i / 72), 4 * math.sin(2 * math.pi * i / 72)) for i in range(72)]
        self.assertEqual(anchors(polygon(pts, 'e')), sorted([
            ('centre', 10, 0), ('quadrant', 18, 0), ('quadrant', 2, 0), ('quadrant', 10, 4), ('quadrant', 10, -4)]))

    def test_open_line_and_quarter_arc(self):
        line = [seg(0, 0, 10, 0, 'l')]
        arc = polygon(arc_points(0, 0, 10, 30, 120, 30), 'a', closed=False)
        got = anchors(line + arc)
        self.assertEqual([p for p in got if p[1:] in ((0, 0), (5, 0), (10, 0))], [('end', 0, 0), ('end', 10, 0), ('mid', 5, 0)])  # where points coincide, end and mid win over centre
        mid = (round(10 * math.cos(math.radians(75)), 3), round(10 * math.sin(math.radians(75)), 3))
        ends = [(round(10 * math.cos(math.radians(a)), 3), round(10 * math.sin(math.radians(a)), 3)) for a in (30, 120)]
        self.assertIn(('mid',) + mid, got)
        self.assertIn(('quadrant', 0, 10), got)  # 90 degrees lies on the arc, 0 and 180 do not
        self.assertNotIn(('quadrant', 10, 0), got)
        for e in ends:
            self.assertIn(('end',) + e, got)

    def test_rounded_rectangle_lines_and_corner_arcs(self):
        pts = []
        for cx, cy, a in ((18, 8, 0), (2, 8, 90), (2, 2, 180), (18, 2, 270)):
            pts += arc_points(cx, cy, 2, a, a + 90, 9)  # the lines join the end of one arc to the start of the next
        got = anchors(polygon(pts, 'rr'))
        self.assertIn(('mid', 10, 10), got)
        self.assertIn(('mid', 20, 5), got)
        self.assertIn(('centre', 18, 8), got)  # centre of a corner arc
        self.assertIn(('centre', 10, 5), got)  # centre of the object
        self.assertFalse(any(k == 'corner' for k, x, y in got))

    def test_hidden_layers_left_out_and_group_and_selection_centres_added(self):
        segs = [seg(0, 0, 10, 0, 'a'), seg(30, 0, 40, 0, 'b'), seg(0, 50, 10, 50, 'h', layer='hidden')]
        got = anchors(segs, hidden=['hidden'], meta={'a': {'group': 'g'}, 'b': {'group': 'g'}}, extra=[{'x': 1, 'y': 2}])
        self.assertIn(('centre', 20, 0), got)
        self.assertIn(('centre', 1, 2), got)
        self.assertFalse(any(y == 50 for k, x, y in got))

    def test_nearest_anchor_within_the_tolerance_wins(self):
        points = [{'x': 0, 'y': 0, 'kind': 'corner'}, {'x': 5, 'y': 5, 'kind': 'centre'}]
        self.assertEqual(run('patternSnap', points, {'x': 4.2, 'y': 4.6}, 2, 10)['best'], points[1])
        self.assertIsNone(run('patternSnap', points, {'x': 20, 'y': 20}, 2, 10)['best'])
        self.assertEqual(len(run('patternSnap', points, {'x': 1, 'y': 1}, 2, 10)['near']), 2)


class RuidaOverscanTests(unittest.TestCase):
    def test_overscan_moves_are_travel_and_only_the_line_burns(self):
        gcode = ('G90\nM8 ; air assist on\nM5\nG0 X3 Y5\nM3 S0\nG1 X5 Y5 F1000 S0\nG1 X8 Y5 F1000 S128\n'
                 'G1 X10 Y5 F1000 S0\nM5\nM9 ; air assist off\n')
        moves = plugin._gcode_moves(gcode, 255)
        self.assertEqual([(m[0], m[1], m[2]) for m in moves],
                         [(False, 3, 5), (False, 5, 5), (True, 8, 5), (False, 10, 5)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
