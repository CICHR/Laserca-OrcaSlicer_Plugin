"""Verify Laserca's DXF import: blocks, OCS, ellipses, hatches, units, R12 polylines and binary DXF.

Runs the parser embedded in page.html with Node.js and the binary converter from plugin.py.
Run: python tests/verify_dxf.py
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import struct
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = Path(__file__).with_name('spline_parser_runner.js')

stub = types.ModuleType('orca')
stub.pages = types.SimpleNamespace(PagesPluginCapabilityBase=object)
stub.base = type('Base', (object,), {})
stub.plugin = lambda cls: cls
stub.register_capability = lambda cls: None
stub.host = types.SimpleNamespace(app_language=lambda: 'en')
sys.modules.setdefault('orca', stub)
spec = importlib.util.spec_from_file_location('laserca_plugin_dxf_test', str(ROOT / 'src/laserca/plugin.py'))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


def dxf(entities=(), blocks=(), header=(), layers=(), block_records=()):
    """ASCII DXF from (code, value) lists. blocks: (name, (bx, by), entity pairs)."""
    pairs = []
    if header:
        pairs += [(0, 'SECTION'), (2, 'HEADER')]
        for name, code, value in header:
            pairs += [(9, name), (code, value)]
        pairs += [(0, 'ENDSEC')]
    if layers or block_records:
        pairs += [(0, 'SECTION'), (2, 'TABLES')]
        if layers:
            pairs += [(0, 'TABLE'), (2, 'LAYER')]
            for name, color, flags in layers:
                pairs += [(0, 'LAYER'), (2, name), (70, flags), (62, color)]
            pairs += [(0, 'ENDTAB')]
        if block_records:
            pairs += [(0, 'TABLE'), (2, 'BLOCK_RECORD')]
            for name, units in block_records:
                pairs += [(0, 'BLOCK_RECORD'), (2, name), (70, units)]
            pairs += [(0, 'ENDTAB')]
        pairs += [(0, 'ENDSEC')]
    if blocks:
        pairs += [(0, 'SECTION'), (2, 'BLOCKS')]
        for name, (bx, by), body in blocks:
            pairs += [(0, 'BLOCK'), (8, '0'), (2, name), (70, 0), (10, bx), (20, by), (30, 0), (3, name)]
            pairs += list(body)
            pairs += [(0, 'ENDBLK'), (8, '0')]
        pairs += [(0, 'ENDSEC')]
    pairs += [(0, 'SECTION'), (2, 'ENTITIES'), *entities, (0, 'ENDSEC'), (0, 'EOF')]
    return pairs


def text_of(pairs):
    return ''.join(f'{code}\n{value}\n' for code, value in pairs)


def parse(data, **opts):
    if not isinstance(data, str):
        data = text_of(data)
    env = dict(os.environ, LASERCA_DXF_OPTS=json.dumps(opts))
    cp = subprocess.run(['node', str(RUNNER)], input=data, encoding='utf-8', capture_output=True, timeout=30, env=env)
    if cp.returncode:
        raise AssertionError(f'Node parser failed: {cp.stdout} {cp.stderr}')
    return json.loads(cp.stdout)


def bbox(segments):
    xs = [v for s in segments for v in (s['x1'], s['x2'])]
    ys = [v for s in segments for v in (s['y1'], s['y2'])]
    return min(xs), min(ys), max(xs), max(ys)


def points(segments):
    return [(s['x1'], s['y1']) for s in segments] + [(s['x2'], s['y2']) for s in segments]


def line(x1, y1, x2, y2, layer='0'):
    return [(0, 'LINE'), (8, layer), (10, x1), (20, y1), (30, 0), (11, x2), (21, y2), (31, 0)]


def circle(cx, cy, r, layer='0', extra=()):
    return [(0, 'CIRCLE'), (8, layer), (10, cx), (20, cy), (30, 0), (40, r), *extra]


def insert(name, x, y, layer='0', sx=1, sy=1, rot=0, extra=()):
    return [(0, 'INSERT'), (8, layer), (2, name), (10, x), (20, y), (30, 0), (41, sx), (42, sy), (50, rot), *extra]


class Blocks(unittest.TestCase):
    def test_insert_moves_scales_and_rotates_around_the_base_point(self):
        res = parse(dxf(entities=insert('B', 100, 50, sx=2, sy=2, rot=90), blocks=[('B', (5, 5), line(5, 5, 15, 5))]))
        self.assertEqual(len(res['segments']), 1)
        s = res['segments'][0]
        self.assertAlmostEqual(s['x1'], 100, places=9)
        self.assertAlmostEqual(s['y1'], 50, places=9)
        self.assertAlmostEqual(s['x2'], 100, places=9)
        self.assertAlmostEqual(s['y2'], 70, places=9)
        self.assertFalse(res['warnings'])

    def test_nested_blocks_inherit_layer_zero_and_form_one_group(self):
        inner = circle(0, 0, 5)
        outer = insert('INNER', 20, 0) + line(0, 0, 10, 0, layer='Engrave')
        res = parse(dxf(entities=insert('OUTER', 100, 100, layer='Cut') + line(0, 0, 1, 0, layer='Other'),
                        blocks=[('INNER', (0, 0), inner), ('OUTER', (0, 0), outer)]))
        circle_segs = [s for s in res['segments'] if abs(math.hypot(s['x1'] - 120, s['y1'] - 100) - 5) < 1e-6]
        self.assertTrue(circle_segs)
        self.assertEqual({s['layerName'] for s in circle_segs}, {'Cut'})
        self.assertIn('Engrave', {s['layerName'] for s in res['segments']})
        self.assertEqual(len(res['groups']), 1)
        self.assertEqual(len(res['groups'][0]), 2)
        loose = {s['objectId'] for s in res['segments'] if s['layerName'] == 'Other'}
        self.assertFalse(loose & set(res['groups'][0]))

    def test_minsert_array(self):
        res = parse(dxf(entities=insert('P', 0, 0, extra=[(70, 3), (71, 2), (44, 20), (45, 30)]),
                        blocks=[('P', (0, 0), line(0, 0, 1, 0))]))
        starts = sorted((round(s['x1'], 6), round(s['y1'], 6)) for s in res['segments'])
        self.assertEqual(starts, [(0, 0), (0, 30), (20, 0), (20, 30), (40, 0), (40, 30)])

    def test_block_insertion_units_convert(self):
        res = parse(dxf(header=[('$INSUNITS', 70, 4)], entities=insert('INCH', 0, 0),
                        blocks=[('INCH', (0, 0), line(0, 0, 1, 0))], block_records=[('INCH', 1)]))
        self.assertAlmostEqual(res['segments'][0]['x2'], 25.4, places=9)

    def test_missing_and_recursive_blocks_are_reported(self):
        res = parse(dxf(entities=insert('NOPE', 0, 0) + insert('SELF', 0, 0) + line(0, 0, 1, 0),
                        blocks=[('SELF', (0, 0), insert('SELF', 1, 1))]))
        self.assertEqual(len(res['segments']), 1)
        text = ' '.join(res['warnings'])
        self.assertIn('not in the file', text)
        self.assertIn('refer to themselves', text)

    def test_spline_in_scaled_block_keeps_editable_definition_in_mm(self):
        cv = [(0, 0), (1, 2), (3, 2), (4, 0)]
        spline = [(0, 'SPLINE'), (8, '0'), (70, 8), (71, 3), (72, 8), (73, 4), (74, 0)]
        spline += [(40, k) for k in (0, 0, 0, 0, 1, 1, 1, 1)]
        for x, y in cv:
            spline += [(10, x), (20, y), (30, 0)]
        res = parse(dxf(entities=insert('S', 10, 0, sx=10, sy=10), blocks=[('S', (0, 0), spline)]))
        definition = next(iter(res['splines'].values()))
        self.assertEqual([(round(p['x'], 9), round(p['y'], 9)) for p in definition['pts']], [(10, 0), (20, 20), (40, 20), (50, 0)])
        x0, y0, x1, y1 = bbox(res['segments'])
        self.assertAlmostEqual(x0, 10, places=6)
        self.assertAlmostEqual(x1, 50, places=6)


class Geometry(unittest.TestCase):
    def test_mirrored_extrusion(self):
        res = parse(dxf(entities=circle(10, 0, 2, extra=[(210, 0), (220, 0), (230, -1)])
                        + [(0, 'ARC'), (8, '0'), (10, 0), (20, 50), (30, 0), (40, 10), (50, 0), (51, 90), (210, 0), (220, 0), (230, -1)]))
        c = [s for s in res['segments'] if s['y1'] < 25]
        x0, _, x1, _ = bbox(c)
        self.assertAlmostEqual((x0 + x1) / 2, -10, places=3)
        arc = [s for s in res['segments'] if s['y1'] >= 25]
        pts = points(arc)
        self.assertTrue(any(abs(x + 10) < 1e-6 and abs(y - 50) < 1e-6 for x, y in pts))
        self.assertTrue(any(abs(x) < 1e-6 and abs(y - 60) < 1e-6 for x, y in pts))
        self.assertTrue(all(x <= 1e-6 for x, _ in pts))

    def test_ellipse_full_and_partial(self):
        full = [(0, 'ELLIPSE'), (8, '0'), (10, 0), (20, 0), (30, 0), (11, 20), (21, 0), (31, 0), (40, 0.5), (41, 0), (42, 2 * math.pi)]
        res = parse(dxf(entities=full))
        x0, y0, x1, y1 = bbox(res['segments'])
        self.assertAlmostEqual(x0, -20, places=3)
        self.assertAlmostEqual(x1, 20, places=3)
        self.assertAlmostEqual(y0, -10, places=2)
        self.assertAlmostEqual(y1, 10, places=2)
        for x, y in points(res['segments']):
            self.assertAlmostEqual((x / 20) ** 2 + (y / 10) ** 2, 1, places=9)
        part = [(0, 'ELLIPSE'), (8, '0'), (10, 0), (20, 0), (30, 0), (11, 20), (21, 0), (31, 0), (40, 0.5), (41, 0), (42, math.pi / 2)]
        seg = parse(dxf(entities=part))['segments']
        self.assertAlmostEqual(seg[0]['x1'], 20, places=9)
        self.assertAlmostEqual(seg[-1]['y2'], 10, places=9)

    def test_arc_chord_error_stays_under_tolerance(self):
        res = parse(dxf(entities=circle(0, 0, 300)))
        worst = max(300 - math.hypot((s['x1'] + s['x2']) / 2, (s['y1'] + s['y2']) / 2) for s in res['segments'])
        self.assertLessEqual(worst, 0.05 + 1e-9)

    def test_r12_polyline_with_bulge_and_no_handles(self):
        pairs = [(0, 'POLYLINE'), (8, 'R12'), (66, 1), (70, 0),
                 (0, 'VERTEX'), (8, 'R12'), (10, 0), (20, 0), (42, 1),
                 (0, 'VERTEX'), (8, 'R12'), (10, 20), (20, 0),
                 (0, 'SEQEND'), (8, 'R12')]
        res = parse(dxf(header=[('$ACADVER', 1, 'AC1009')], entities=pairs))
        x0, y0, x1, y1 = bbox(res['segments'])
        self.assertAlmostEqual(x0, 0, places=6)
        self.assertAlmostEqual(x1, 20, places=6)
        self.assertAlmostEqual(min(abs(y0), abs(y1)), 0, places=6)
        self.assertAlmostEqual(max(abs(y0), abs(y1)), 10, places=2)
        self.assertEqual(res['units']['version'], 'AC1009')

    def test_solid_outline_order(self):
        res = parse(dxf(entities=[(0, 'SOLID'), (8, '0'), (10, 0), (20, 0), (11, 10), (21, 0), (12, 0), (22, 10), (13, 10), (23, 10)]))
        self.assertEqual(len(res['segments']), 4)
        x0, y0, x1, y1 = bbox(res['segments'])
        self.assertEqual((x0, y0, x1, y1), (0, 0, 10, 10))
        crossing = [s for s in res['segments'] if abs(s['x1'] - s['x2']) > 1e-9 and abs(s['y1'] - s['y2']) > 1e-9]
        self.assertFalse(crossing)

    def test_paper_space_and_hidden_layers_are_skipped(self):
        res = parse(dxf(layers=[('Off', -7, 0), ('Frozen', 3, 1), ('On', 1, 0)],
                        entities=line(0, 0, 1, 0, 'Off') + line(0, 0, 1, 0, 'Frozen') + line(0, 0, 1, 0, 'On')
                        + line(5, 5, 6, 6, 'On') + [(67, 1)]))
        self.assertEqual(len(res['segments']), 1)
        text = ' '.join(res['warnings'])
        self.assertIn('off or frozen', text)
        self.assertIn('paper-space', text)


class Hatches(unittest.TestCase):
    @staticmethod
    def hatch(paths):
        pairs = [(0, 'HATCH'), (8, '0'), (10, 0), (20, 0), (30, 0), (210, 0), (220, 0), (230, 1), (2, 'SOLID'), (70, 1), (71, 0), (91, len(paths))]
        for p in paths:
            pairs += p
        return pairs + [(75, 1), (76, 1), (98, 0)]

    def test_polyline_and_edge_boundaries_with_clockwise_arc(self):
        square = [(92, 3), (72, 0), (73, 1), (93, 4), (10, 50), (20, 0), (10, 60), (20, 0), (10, 60), (20, 10), (10, 50), (20, 10), (97, 0)]
        # Pie slice drawn clockwise: up the Y axis, clockwise arc to (10, 0), back to the origin.
        pie = [(92, 1), (93, 3),
               (72, 1), (10, 0), (20, 0), (11, 0), (21, 10),
               (72, 2), (10, 0), (20, 0), (40, 10), (50, 270), (51, 360), (73, 0),
               (72, 1), (10, 10), (20, 0), (11, 0), (21, 0),
               (97, 0)]
        res = parse(dxf(entities=self.hatch([square, pie])))
        self.assertEqual(len({s['objectId'] for s in res['segments']}), 1)
        pts = points(res['segments'])
        self.assertTrue(all(x >= -1e-6 and y >= -1e-6 for x, y in pts))
        self.assertTrue(any(abs(x - 10 / math.sqrt(2)) < 0.3 and abs(y - 10 / math.sqrt(2)) < 0.3 for x, y in pts))
        sq = [s for s in res['segments'] if s['x1'] >= 50 - 1e-9 and s['x2'] >= 50 - 1e-9]
        self.assertEqual(len(sq), 4)

    def test_hatch_repeating_a_spline_is_not_added_twice(self):
        cv = [(0, 0), (10, 20), (30, 20), (40, 0), (0, 0)]
        knots = [0, 0, 0, 0, 0.5, 1, 1, 1, 1]
        spline = [(0, 'SPLINE'), (8, '0'), (70, 8), (71, 3), (72, len(knots)), (73, len(cv)), (74, 0)]
        spline += [(40, k) for k in knots]
        for x, y in cv:
            spline += [(10, x), (20, y), (30, 0)]
        edge = [(92, 1), (93, 1), (72, 4), (94, 3), (73, 0), (74, 0), (95, len(knots)), (96, len(cv))]
        edge += [(40, k) for k in knots]
        for x, y in cv:
            edge += [(10, x), (20, y)]
        edge += [(97, 0), (97, 0)]  # R2010+: fit data count, then the source boundary count
        res = parse(dxf(entities=spline + self.hatch([edge])))
        self.assertEqual(len({s['objectId'] for s in res['segments']}), 1)
        self.assertTrue(any('not added twice' in n for n in res['info']))
        self.assertFalse(res['warnings'])


class Units(unittest.TestCase):
    def test_insunits_inches(self):
        res = parse(dxf(header=[('$INSUNITS', 70, 1)], entities=line(0, 0, 1, 2)))
        s = res['segments'][0]
        self.assertAlmostEqual(s['x2'], 25.4, places=9)
        self.assertAlmostEqual(s['y2'], 50.8, places=9)
        self.assertTrue(res['units']['known'])
        self.assertEqual(res['units']['name'], 'inches')

    def test_unitless_uses_the_chosen_unit(self):
        res = parse(dxf(header=[('$INSUNITS', 70, 0)], entities=line(0, 0, 96, 0)), unitMm=25.4 / 96)
        self.assertAlmostEqual(res['segments'][0]['x2'], 25.4, places=9)
        self.assertFalse(res['units']['known'])

    def test_doubled_carriage_returns(self):
        res = parse(text_of(dxf(entities=line(0, 0, 5, 0))).replace('\n', '\r\r\n'))
        self.assertEqual(len(res['segments']), 1)
        self.assertEqual(res['segments'][0]['x2'], 5)


STRINGS = {0, 1, 2, 3, 8, 9, 100}
DOUBLES = {10, 11, 20, 21, 30, 31, 40}
INT16 = {62, 70}


def binary(pairs, r12=False):
    out = bytearray(b'AutoCAD Binary DXF\r\n\x1a\x00')
    for code, value in pairs:
        out += bytes([code]) if r12 else code.to_bytes(2, 'little')
        if code in DOUBLES:
            out += struct.pack('<d', float(value))
        elif code in INT16:
            out += struct.pack('<h', int(value))
        else:
            assert code in STRINGS, code
            out += str(value).encode('cp1250') + b'\x00'
    return bytes(out)


class BinaryDxf(unittest.TestCase):
    def check(self, version, r12):
        pairs = dxf(header=[('$ACADVER', 1, version), ('$DWGCODEPAGE', 3, 'ANSI_1250')],
                    layers=[('Řez', 1, 0)], entities=line(1.25, 2.5, 30.125, 4, 'Řez') + circle(50, 50, 10))
        text = plugin._binary_dxf_to_text(binary(pairs, r12))
        self.assertEqual(parse(text)['segments'], parse(pairs)['segments'])
        self.assertIn('Řez', {l['name'] for l in parse(text)['layers']})

    def test_r2000_binary(self):
        self.check('AC1015', r12=False)

    def test_r12_binary(self):
        self.check('AC1009', r12=True)

    def test_damaged_binary_is_reported(self):
        data = binary(dxf(header=[('$ACADVER', 1, 'AC1015')], entities=line(0, 0, 1, 1)))[:-9]
        with self.assertRaises(ValueError):
            plugin._binary_dxf_to_text(data)


if __name__ == '__main__':
    unittest.main(verbosity=1)
