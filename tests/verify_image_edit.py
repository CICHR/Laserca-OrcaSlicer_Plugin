"""Verify the picture engraving and vector edit code embedded in page.html using Node.js.

Run: python tests/verify_image_edit.py
"""
from __future__ import annotations

import json
import math
import subprocess
import unittest
from pathlib import Path

RUNNER = Path(__file__).with_name('image_edit_runner.js')


def call(*jobs):
    """Run [fn, *args] jobs in one Node process and return their results."""
    payload = [{'fn': job[0], 'args': list(job[1:])} for job in jobs]
    cp = subprocess.run(['node', str(RUNNER)], input=json.dumps(payload), encoding='utf-8', capture_output=True, timeout=60)
    if cp.returncode:
        raise AssertionError(f'Node runner failed: {cp.stdout} {cp.stderr}')
    out = json.loads(cp.stdout)
    for job, result in zip(jobs, out):
        if 'error' in result:
            raise AssertionError(f'{job[0]}: {result["error"]}')
    return [r['result'] for r in out]


def one(*job):
    return call(job)[0]


def picture(w, h, shade):
    """Gray picture; shade(x, y) gives 0 (black) .. 255 (white), y = 0 is the top row."""
    return {'w': w, 'h': h, 'gray': [shade(x, y) for y in range(h) for x in range(w)]}


def seg(x1, y1, x2, y2, obj='A'):
    return {'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'layerName': 'Cut', 'objectId': obj}


def circle(cx, cy, r, n=72, obj='C'):
    pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    return [seg(*pts[i], *pts[i + 1], obj) for i in range(n)]


def length(segs):
    return sum(math.hypot(s['x2'] - s['x1'], s['y2'] - s['y1']) for s in segs)


SQUARE = picture(20, 20, lambda x, y: 0 if 5 <= x < 15 and 5 <= y < 15 else 255)


def frame(c0, c1, c3):
    return one('imageFrame', c0, c1, c3)


class PictureTests(unittest.TestCase):
    def test_black_square_becomes_runs_at_the_right_place(self):
        f = frame({'x': 10, 'y': 10}, {'x': 30, 'y': 10}, {'x': 10, 'y': 30})
        rows = one('imageRasterRows', SQUARE, {'mode': 'grayscale'}, f, {'spacing': 1, 'levels': 255})
        burned = [r for r in rows if r['runs']]
        self.assertEqual(len(burned), 10)
        first = burned[0]['runs'][0]
        self.assertEqual((first['a'], first['b'], first['level']), ({'x': 15, 'y': 15.5}, {'x': 25, 'y': 15.5}, 1))
        # Bidirectional: the next line runs back.
        second = burned[1]['runs'][0]
        self.assertGreater(second['a']['x'], second['b']['x'])

    def test_one_direction_and_vertical_scan(self):
        f = frame({'x': 10, 'y': 10}, {'x': 30, 'y': 10}, {'x': 10, 'y': 30})
        rows = one('imageRasterRows', SQUARE, {'mode': 'threshold'}, f, {'spacing': 1, 'bidirectional': False})
        runs = [r['runs'][0] for r in rows if r['runs']]
        self.assertTrue(all(run['a']['x'] < run['b']['x'] for run in runs))
        rows = one('imageRasterRows', SQUARE, {'mode': 'grayscale'}, f, {'spacing': 1, 'scanAngle': 90})
        run = [r for r in rows if r['runs']][0]['runs'][0]
        self.assertAlmostEqual(run['a']['x'], run['b']['x'])
        self.assertEqual(sorted([round(run['a']['y'], 9), round(run['b']['y'], 9)]), [15, 25])

    def test_top_of_the_picture_is_at_the_top_of_the_frame(self):
        top_dark = picture(10, 10, lambda x, y: 0 if y < 5 else 255)
        f = frame({'x': 0, 'y': 0}, {'x': 10, 'y': 0}, {'x': 0, 'y': 10})
        rows = one('imageRasterRows', top_dark, {'mode': 'threshold'}, f, {'spacing': 1})
        ys = [r['runs'][0]['a']['y'] for r in rows if r['runs']]
        self.assertEqual(ys, [5.5, 6.5, 7.5, 8.5, 9.5])

    def test_rotated_frame_follows_the_picture(self):
        # The square picture turned 90 degrees: its x axis points up.
        f = frame({'x': 20, 'y': 0}, {'x': 20, 'y': 20}, {'x': 0, 'y': 0})
        rows = one('imageRasterRows', SQUARE, {'mode': 'threshold'}, f, {'spacing': 1})
        xs = [x for r in rows for run in r['runs'] for x in (run['a']['x'], run['b']['x'])]
        ys = [r['runs'][0]['a']['y'] for r in rows if r['runs']]
        self.assertEqual((min(xs), max(xs), min(ys), max(ys)), (5, 15, 5.5, 14.5))

    def test_dithers_keep_the_average_shade(self):
        ramp = picture(100, 50, lambda x, y: round(x / 99 * 255))
        f = frame({'x': 0, 'y': 0}, {'x': 100, 'y': 0}, {'x': 0, 'y': 50})
        for mode in ('ordered', 'floyd', 'atkinson', 'jarvis', 'stucki'):
            rows = one('imageRasterRows', ramp, {'mode': mode}, f, {'spacing': 1})
            burned = sum(abs(run['b']['x'] - run['a']['x']) for r in rows for run in r['runs'])
            self.assertAlmostEqual(burned / 5000, 0.5, delta=0.02, msg=mode)
            self.assertEqual({run['level'] for r in rows for run in r['runs']}, {1}, mode)

    def test_tone_settings(self):
        plain, inverted, bright, contrast, gamma = call(
            ('imageToneTable', {}), ('imageToneTable', {'invert': True}), ('imageToneTable', {'brightness': 50}),
            ('imageToneTable', {'contrast': 100}), ('imageToneTable', {'gamma': 2}))
        self.assertEqual((plain[0], plain[255]), (1, 0))
        self.assertAlmostEqual(plain[128], 0.498, delta=0.002)
        self.assertEqual((inverted[0], inverted[255]), (0, 1))
        self.assertLess(bright[128], plain[128])
        self.assertGreater(contrast[100], plain[100])
        self.assertLess(contrast[160], plain[160])
        self.assertLess(gamma[128], plain[128])

    def test_settings_are_clamped(self):
        s = one('normalizeImageSettings', {'mode': 'nonsense', 'brightness': 500, 'contrast': -500, 'gamma': 0, 'threshold': 999})
        self.assertEqual((s['mode'], s['brightness'], s['contrast'], s['gamma'], s['threshold']), ('grayscale', 100, -100, 0.2, 255))

    def test_transparent_pixels_are_white_and_gray_survives_base64(self):
        gray = one('rgbaToGray', [0, 0, 0, 255, 0, 0, 0, 0, 255, 255, 255, 255], 3, 1)
        self.assertEqual(gray, [0, 255, 255])
        data = list(range(256)) * 3
        encoded = one('grayToBase64', data)
        self.assertEqual(one('base64ToGray', encoded, 256, 3), data)

    def test_too_many_dots_is_refused(self):
        f = frame({'x': 0, 'y': 0}, {'x': 10000, 'y': 0}, {'x': 0, 'y': 10000})
        payload = [{'fn': 'imageRasterRows', 'args': [SQUARE, {}, f, {'spacing': 0.02}]}]
        cp = subprocess.run(['node', str(RUNNER)], input=json.dumps(payload), encoding='utf-8', capture_output=True, timeout=60)
        self.assertIn('error', json.loads(cp.stdout)[0])


class VectorEditTests(unittest.TestCase):
    SQUARE = [seg(0, 0, 10, 0, 'S'), seg(10, 0, 10, 10, 'S'), seg(10, 10, 0, 10, 'S'), seg(0, 10, 0, 0, 'S')]

    def test_trim_a_line_inside_a_circle(self):
        out = one('editTrim', [seg(-20, 0, 20, 0, 'L')], 0, {'x': 1, 'y': 0}, circle(0, 0, 10))
        self.assertEqual(sorted((round(s['x1'], 6), round(s['x2'], 6)) for s in out), [(-20, -10), (10, 20)])
        out = one('editTrim', [seg(-20, 0, 20, 0, 'L')], 0, {'x': -15, 'y': 0}, circle(0, 0, 10))
        self.assertAlmostEqual(length(out), 30)

    def test_trim_half_of_a_circle(self):
        ring = circle(0, 0, 10)
        out = one('editTrim', ring, 0, {'x': 10, 'y': 0.5}, [seg(-20, 0, 20, 0, 'L')])
        self.assertAlmostEqual(length(out), length(ring) / 2, delta=1e-6)
        self.assertTrue(all(s['y1'] <= 1e-9 and s['y2'] <= 1e-9 for s in out))
        self.assertEqual(one('editTrim', ring, 5, {'x': 8, 'y': 6}, []), [])

    def test_trim_at_a_self_crossing(self):
        bow = [seg(0, 0, 10, 10, 'B'), seg(10, 10, 10, 0, 'B'), seg(10, 0, 0, 10, 'B'), seg(0, 10, 0, 0, 'B')]
        out = one('editTrim', bow, 1, {'x': 10, 'y': 5}, [])
        self.assertAlmostEqual(length(out), 10 + 2 * math.hypot(5, 5), delta=1e-6)

    def test_add_and_delete_points(self):
        added = one('editInsertNode', self.SQUARE, 0, 0.5)
        self.assertEqual(len(added), 5)
        key = one('nodeKey', 5, 0)
        back, corner, end = call(('editDeleteNode', added, key), ('editDeleteNode', self.SQUARE, one('nodeKey', 10, 10)),
                                 ('editDeleteNode', [seg(0, 0, 5, 0), seg(5, 0, 5, 5)], one('nodeKey', 5, 5)))
        self.assertEqual(len(back), 4)
        self.assertAlmostEqual(length(back), 40)
        self.assertAlmostEqual(length(corner), 20 + math.hypot(10, 10))
        self.assertEqual(len(end), 1)

    def test_components_break_and_chain(self):
        two = self.SQUARE + [seg(20, 0, 30, 0, 'S'), seg(30, 0, 30, 5, 'S')]
        parts, split, chain = call(('editComponents', two),
                                   ('editComponents', self.SQUARE, [one('nodeKey', 0, 0), one('nodeKey', 10, 10)]),
                                   ('editChain', self.SQUARE, 2))
        self.assertEqual(sorted(len(p) for p in parts), [2, 4])
        self.assertEqual(sorted(len(p) for p in split), [2, 2])
        self.assertTrue(chain['closed'])
        self.assertEqual(len(chain['pts']), 5)

    def test_weld_closes_gaps_between_open_ends(self):
        # Four loose lines of a 60 x 40 rectangle with gaps of 0.05 to 0.08 mm, and one gap of 1.5 mm.
        loose = [seg(70, 50, 130, 50), seg(130.05, 50.02, 130, 90), seg(130.05, 90.05, 70.03, 90), seg(70, 88.5, 70.04, 50.06)]
        welded = one('editWeldNodes', loose, 0.1)
        self.assertEqual(welded['merged'], 3)
        self.assertEqual(len(one('editOpenEnds', welded['segs'])), 2)
        closed = one('editWeldNodes', loose, 2)
        self.assertEqual((closed['merged'], len(one('editOpenEnds', closed['segs']))), (4, 0))
        self.assertTrue(one('editChain', closed['segs'], 0)['closed'])
        self.assertEqual(one('editWeldNodes', loose, 0.01)['merged'], 0)

    def test_weld_keeps_small_shapes_and_path_ends(self):
        tiny = circle(0, 0, 0.3)
        kept = one('editWeldNodes', tiny, 0.1)
        self.assertEqual((kept['segs'], kept['merged'], kept['moved']), (tiny, 0, []))
        # An open arc made of 0.05 mm pieces keeps its length: an end does not join the points of its own path.
        arc = [seg(i * 0.05, 0, (i + 1) * 0.05, 0) for i in range(20)]
        self.assertEqual(one('editWeldNodes', arc, 0.1)['merged'], 0)
        # An end of one path joins the nearest point of another path, also a point in its middle.
        t = [seg(0, 0, 10, 0, 'A'), seg(10, 0, 20, 0, 'A'), seg(10.05, 0.06, 10, 8, 'B')]
        out = one('editWeldNodes', t, 0.1)
        self.assertEqual(out['merged'], 1)
        self.assertEqual(len(one('editOpenEnds', out['segs'])), 3)

    def test_weld_only_the_selected_points(self):
        # A square broken apart into four lines, with the top line 5 mm higher, and all eight points selected: only the
        # points closer than the gap are joined; the lines all stay.
        apart = one('editSeparateEnds', self.SQUARE)
        apart[2]['y1'] += 5
        apart[2]['y2'] += 5
        keys = sorted(set(call(*[('nodeKey', s[f'x{e}'], s[f'y{e}']) for s in apart for e in (1, 2)])))
        self.assertEqual(len(keys), 8)
        out = one('editWeldNodes', apart, 0.1, keys)
        self.assertEqual(out['merged'], 2)
        self.assertEqual(len(out['moved']), 4)
        self.assertEqual(len(out['segs']), 4)
        self.assertEqual(len(one('editOpenEnds', out['segs'])), 4)
        # Points that are not selected are not joined, even when they are close.
        corner = call(('nodeKey', 0, 0), ('nodeKey', 0, 1e-4))
        self.assertEqual(one('editWeldNodes', apart, 0.1, corner)['merged'], 1)
        self.assertEqual(one('editWeldNodes', apart, 0.1, [keys[0]])['merged'], 0)

    def test_merge_picked_points_and_clean(self):
        two = [seg(0, 0, 10, 0, 'A'), seg(12, 1, 20, 1, 'B')]
        out = one('editMergeNodes', two, [one('nodeKey', 10, 0), one('nodeKey', 12, 1)])
        self.assertEqual((out['x'], out['y']), (11, 0.5))
        self.assertEqual(len(one('editOpenEnds', out['segs'])), 2)
        self.assertIsNone(one('editMergeNodes', two, [one('nodeKey', 10, 0)]))
        # Lines of zero length and lines doubled between the same two points are removed.
        clean = one('editCleanSegs', [seg(0, 0, 5, 0), seg(5, 0, 0, 0), seg(3, 3, 3, 3), seg(5, 0, 5, 5)])
        self.assertEqual(len(clean), 2)

    def test_separate_ends_at_one_point_and_everywhere(self):
        # Break here: the corner becomes two points 0.1 um apart, each on its own line, and the square is open there.
        corner = one('nodeKey', 10, 10)
        here = one('editSeparateEnds', self.SQUARE, [corner])
        ends = one('editOpenEnds', here)
        self.assertEqual(len(ends), 2)
        self.assertTrue(all(math.hypot(n['x'] - 10, n['y'] - 10) <= 1.0001e-4 for n in ends))
        self.assertAlmostEqual(length(here), 40, places=3)
        self.assertEqual(len(one('editComponents', here)), 1)
        self.assertFalse(one('editChain', here, 0)['closed'])
        # Join with the default gap puts the two points together again.
        self.assertEqual(len(one('editOpenEnds', one('editWeldNodes', here, 0.1)['segs'])), 0)
        # Break apart: no line shares a point with another one any more; an end of a path stays as it is.
        apart = one('editSeparateEnds', self.SQUARE + [seg(20, 0, 30, 0, 'S'), seg(30, 0, 30, 5, 'S')])
        self.assertEqual(len(one('editComponents', apart)), 6)
        self.assertEqual(len(one('editOpenEnds', apart)), 12)
        self.assertEqual((apart[4]['x1'], apart[5]['y2']), (20, 5))

    def test_close(self):
        open_u = [seg(0, 0, 10, 0), seg(10, 0, 10, 10), seg(10, 10, 0, 10)]
        closed = one('editClosePaths', open_u)
        self.assertEqual(closed['closed'], 1)
        self.assertTrue(one('editChain', closed['segs'], 0)['closed'])

    def test_close_links_separate_lines_into_one_shape(self):
        # A square broken apart into four lines, with the top line moved 5 mm up: the bottom corners still lie on
        # each other and are joined, and two new lines bridge the gaps at the top.
        apart = one('editSeparateEnds', self.SQUARE)
        apart[2]['y1'] += 5
        apart[2]['y2'] += 5
        out = one('editClosePaths', apart)
        self.assertEqual((out['closed'], out['joined']), (2, 2))
        self.assertEqual(len(one('editOpenEnds', out['segs'])), 0)
        self.assertEqual(len(one('editComponents', out['segs'])), 1)
        self.assertTrue(one('editChain', out['segs'], 0)['closed'])
        # Two open shapes far apart are each closed on their own, not linked to each other.
        u = lambda x, o: [seg(x, 0, x + 10, 0, o), seg(x + 10, 0, x + 10, 10, o), seg(x + 10, 10, x, 10, o)]
        two = one('editClosePaths', u(0, 'A') + u(100, 'B'))
        self.assertEqual(two['closed'], 2)
        self.assertEqual(len(one('editComponents', two['segs'])), 2)
        # A single straight line is not closed onto itself.
        self.assertEqual(one('editClosePaths', [seg(0, 0, 10, 0)])['closed'], 0)

    def test_nearest_segment(self):
        hit = one('editNearestSegment', self.SQUARE, {'x': 5, 'y': 0.3}, 1)
        self.assertEqual((hit['index'], hit['t']), (0, 0.5))
        self.assertIsNone(one('editNearestSegment', self.SQUARE, {'x': 5, 'y': 5}, 1))


if __name__ == '__main__':
    unittest.main(verbosity=2)
