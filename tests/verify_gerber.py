"""Verify the Laserca Gerber (RS-274X) import embedded in page.html using Node.js.

Run: python tests/verify_gerber.py
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import unittest
from pathlib import Path

RUNNER = Path(__file__).with_name('gerber_runner.js')
HEADER = '%FSLAX46Y46*%\n%MOMM*%\n'
ROUND_RECT = '''%AMRoundRect*
0 Rectangle with rounded corners*
4,1,4,$2,$3,$4,$5,$6,$7,$8,$9,$2,$3,0*
1,1,$1+$1,$2,$3*
1,1,$1+$1,$4,$5*
1,1,$1+$1,$6,$7*
1,1,$1+$1,$8,$9*
20,1,$1+$1,$2,$3,$4,$5,0*
20,1,$1+$1,$4,$5,$6,$7,0*
20,1,$1+$1,$6,$7,$8,$9,0*
20,1,$1+$1,$8,$9,$2,$3,0*%
%ADD10RoundRect,0.25X-0.45X-0.35X0.45X-0.35X0.45X0.35X-0.45X0.35X0*%
D10*
X0Y0D03*
'''


def run(body=None, header=HEADER, segments=None, spacing=0.1, **options):
    job = {'options': options, 'spacing': spacing}
    if body is not None:
        job['gerber'] = header + body + 'M02*\n'
    if segments is not None:
        job['segments'] = segments
    cp = subprocess.run(['node', str(RUNNER)], input=json.dumps(job), encoding='utf-8',
                        capture_output=True, timeout=60)
    if cp.returncode:
        raise AssertionError(f'Node runner failed: {cp.stdout} {cp.stderr}')
    return json.loads(cp.stdout)


def row(result, y):
    """Sorted [x0, x1] intervals of the scanline nearest to y."""
    rows = result['rows']
    best = min({r[0]['y'] for r in rows}, key=lambda v: abs(v - y))
    return sorted([min(r[0]['x'], r[1]['x']), max(r[0]['x'], r[1]['x'])] for r in rows if r[0]['y'] == best)


class GerberImportTests(unittest.TestCase):
    def assertIntervals(self, actual, expected, delta=0.01):
        self.assertEqual(len(actual), len(expected), f'{actual} != {expected}')
        for (a0, a1), (e0, e1) in zip(actual, expected):
            self.assertAlmostEqual(a0, e0, delta=delta, msg=f'{actual} != {expected}')
            self.assertAlmostEqual(a1, e1, delta=delta, msg=f'{actual} != {expected}')

    def test_overlapping_pads_fill_once(self):
        r = run('%ADD10R,2X2*%\nD10*\nX0Y0D03*\nX1000000Y0D03*\n')
        self.assertIntervals(row(r, 0.05), [[-1, 2]])
        self.assertEqual(r['parsed']['stats']['flashes'], 2)
        self.assertEqual(r['parsed']['warnings'], [])

    def test_clear_polarity_cuts_a_hole(self):
        r = run('%ADD10R,4X4*%\n%ADD11R,2X2*%\nD10*\nX0Y0D03*\n%LPC*%\nD11*\nX0Y0D03*\n')
        self.assertIntervals(row(r, 0.05), [[-2, -1], [1, 2]])
        self.assertEqual([g['clear'] for g in r['parsed']['groups']], [False, True])

    def test_aperture_hole(self):
        r = run('%ADD10C,2X1*%\nD10*\nX0Y0D03*\n')
        self.assertIntervals(row(r, 0.0), [[-1, -0.5], [0.5, 1]])

    def test_dark_clear_dark_order(self):
        r = run('%ADD10C,1*%\nD10*\nX0Y0D03*\n%ADD12C,0.5*%\n%LPC*%\nD12*\nX0Y0D03*\n'
                '%LPD*%\n%ADD13R,0.2X0.2*%\nD13*\nX0Y0D03*\n')
        self.assertIntervals(row(r, 0.0), [[-0.5, -0.25], [-0.1, 0.1], [0.25, 0.5]])

    def test_round_trace(self):
        r = run('%ADD10C,0.5*%\nD10*\nX0Y0D02*\nX10000000Y0D01*\n')
        self.assertIntervals(row(r, 0.0), [[-0.25, 10.25]])
        self.assertEqual(r['parsed']['stats']['draws'], 1)

    def test_kicad_roundrect_macro(self):
        r = run(ROUND_RECT)
        self.assertEqual(r['parsed']['warnings'], [])
        b = r['parsed']['bounds']
        self.assertAlmostEqual(b['minX'], -0.7, delta=0.002)
        self.assertAlmostEqual(b['maxX'], 0.7, delta=0.002)
        self.assertAlmostEqual(b['minY'], -0.6, delta=0.002)
        self.assertAlmostEqual(b['maxY'], 0.6, delta=0.002)
        self.assertIntervals(row(r, 0.0), [[-0.7, 0.7]])

    def test_region_merges_with_pad(self):
        r = run('G36*\nX0Y0D02*\nX4000000Y0D01*\nX4000000Y4000000D01*\nX0Y4000000D01*\nX0Y0D01*\nG37*\n'
                '%ADD10C,1*%\nD10*\nX2000000Y2000000D03*\n')
        self.assertIntervals(row(r, 2.0), [[0, 4]])
        self.assertEqual(r['parsed']['stats']['regions'], 1)

    def test_inverted_image_in_frame(self):
        r = run('%ADD10R,2X2*%\nD10*\nX0Y0D03*\n', mode='invert', margin=1)
        self.assertIntervals(row(r, 0.0), [[-2, -1], [1, 2]])
        self.assertIntervals(row(r, 1.55), [[-2, 2]])

    def test_negative_image_file(self):
        r = run('%IPNEG*%\n%ADD10R,2X2*%\nD10*\nX0Y0D03*\n', margin=1)
        self.assertTrue(r['parsed']['negative'])
        self.assertIntervals(row(r, 0.0), [[-2, -1], [1, 2]])

    def test_lines_mode_keeps_zero_width_outlines(self):
        body = '%ADD11C,0*%\nD11*\nX0Y0D02*\nX10000000Y0D01*\nX10000000Y5000000D01*\nX0Y5000000D01*\nX0Y0D01*\n'
        lines = run(body, mode='lines')
        self.assertEqual(len(lines['segments']), 4)
        self.assertTrue(all('fillGroup' not in s for s in lines['segments']))
        self.assertEqual(lines['parsed']['lineBounds'], {'minX': 0, 'minY': 0, 'maxX': 10, 'maxY': 5})
        self.assertIsNone(run(body)['parsed']['bounds'])

    def test_arc_is_flattened_within_tolerance(self):
        r = run('%ADD10C,0.2*%\nD10*\nG75*\nX10000000Y0D02*\nG03*\nX0Y10000000I-10000000J0D01*\nG01*\n', mode='lines')
        radii = [math.hypot(s['x2'], s['y2']) for s in r['segments']]
        self.assertGreater(len(radii), 10)
        self.assertLess(max(abs(v - 10) for v in radii), 0.006)
        self.assertAlmostEqual(r['segments'][-1]['x2'], 0, places=6)
        self.assertAlmostEqual(r['segments'][-1]['y2'], 10, places=6)

    def test_step_and_repeat(self):
        r = run('%SRX3Y2I5J4*%\n%ADD10R,1X1*%\nD10*\nX0Y0D03*\n%SR*%\n')
        self.assertEqual(r['parsed']['groups'][0]['contours'], 6)
        self.assertEqual(r['parsed']['bounds'], {'minX': -0.5, 'minY': -0.5, 'maxX': 10.5, 'maxY': 4.5})

    def test_pieces_for_ungroup(self):
        """Each flash, each connected run of draws and each region is one piece (one object after Ungroup)."""
        body = ('%ADD10C,1*%\n%ADD11C,0.2*%\nD10*\nX0Y0D03*\nX5000000Y0D03*\n'
                'D11*\nX0Y5000000D02*\nX5000000Y5000000D01*\nX5000000Y8000000D01*\n'
                'X0Y9000000D02*\nX5000000Y9000000D01*\n'
                'G36*\nX10000000Y0D02*\nX14000000Y0D01*\nX14000000Y4000000D01*\nX10000000Y0D01*\nG37*\n')
        for mode in ('fill', 'lines'):
            pieces = {s['piece'] for s in run(body, mode=mode)['segments']}
            self.assertEqual(len(pieces), 5, mode)  # 2 pads, 2 traces, 1 region
        copies = run('%SRX3Y2I5J4*%\n%ADD10R,1X1*%\nD10*\nX0Y0D03*\n%SR*%\n')
        self.assertEqual(len({s['piece'] for s in copies['segments']}), 6)
        framed = run('%ADD10R,1X1*%\nD10*\nX0Y0D03*\n', mode='invert')
        self.assertEqual({s['piece'] for s in framed['segments']}, {-1, 1})

    def test_inch_trailing_zero_format(self):
        r = run('%ADD10R,0.1X0.1*%\nD10*\nX01Y01D03*\n', header='%FSTAX24Y24*%\n%MOIN*%\n')
        b = r['parsed']['bounds']
        self.assertAlmostEqual(b['minX'], 24.13, places=6)
        self.assertAlmostEqual(b['maxX'], 26.67, places=6)

    def test_mirror_and_group_numbering(self):
        body = '%ADD10R,1X1*%\n%ADD11R,3X1*%\nD10*\nX0Y0D03*\nD11*\nX5000000Y0D03*\n'
        plain, mirrored = run(body), run(body, mirror=True, groupBase=7)
        self.assertIntervals(row(plain, 0.0), [[-0.5, 0.5], [3.5, 6.5]])
        self.assertIntervals(row(mirrored, 0.0), [[-0.5, 2.5], [5.5, 6.5]])
        self.assertEqual({s['fillGroup'] for s in mirrored['segments']}, {7})

    def test_plain_shapes_keep_even_odd_fill(self):
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        inner = [(3, 3), (7, 3), (7, 7), (3, 7)]
        segs = [{'x1': a[0], 'y1': a[1], 'x2': b[0], 'y2': b[1]}
                for loop in (square, inner) for a, b in zip(loop, loop[1:] + loop[:1])]
        self.assertIntervals(row(run(segments=segs), 5.0), [[0, 3], [7, 10]])

    def test_errors_and_warnings(self):
        self.assertIn('Unterminated', run('%ADD10C,1*\nD10*\n')['error'])
        r = run('%ADD10C,1*%\nD10*\nX0Y0D03*\n', header='%MOMM*%\n')
        self.assertTrue(any('%FS%' in w for w in r['parsed']['warnings']))
        r = run('%ADD10XYZ,1*%\nD10*\nX0Y0D03*\n')
        self.assertTrue(any('unknown template' in w for w in r['parsed']['warnings']))

    def test_page_and_plugin_accept_the_same_extensions(self):
        root = RUNNER.parents[1] / 'src/laserca'
        page = (root / 'page.html').read_text(encoding='utf-8')
        plugin = (root / 'plugin.py').read_text(encoding='utf-8')
        js = re.search(r"const GERBER_EXTENSIONS='([^']+)'", page).group(1).split(',')
        block = re.search(r'GERBER_PATTERNS = \((.*?)\)\n', plugin, re.S).group(1)
        py = ''.join(re.findall(r'"([^"]*)"', block)).split(';')
        self.assertEqual(js, [p[1:] for p in py])

    def test_large_file_speed(self):
        body = '%ADD10C,0.25*%\n%ADD11R,1.5X1*%\n'
        for i in range(400):
            body += f'D10*\nX{i * 250000}Y0D02*\nX{i * 250000}Y50000000D01*\nD11*\nX{i * 250000}Y{(i % 50) * 1000000}D03*\n'
        r = run(body, spacing=0.05)
        self.assertGreater(len(r['rows']), 1000)
        self.assertLess(r['ms'], 5000)


if __name__ == '__main__':
    unittest.main(verbosity=2)
