"""Verify actual Laserca DXF JavaScript SPLINE parsing using Node.js.

Run: python tests/verify_spline.py
Optional ezdxf improves independent reference comparisons (not required at runtime).
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = Path(__file__).with_name('spline_parser_runner.js')


def dxf_entity(entities, layer='LaserCut'):
    pairs = [(0, 'SECTION'), (2, 'ENTITIES')]
    for name, groups in entities:
        pairs.extend([(0, name), (8, layer), *groups])
    pairs.extend([(0, 'ENDSEC'), (0, 'EOF')])
    return ''.join(f'{code}\n{value}\n' for code, value in pairs)


def spline(controls=(), degree=3, knots=(), weights=(), fit=(), flags=0):
    attrs = [(70, flags), (71, degree), (72, len(knots)), (73, len(controls)), (74, len(fit))]
    attrs += [(40, k) for k in knots] + [(41, w) for w in weights]
    for x, y in controls:
        attrs.extend([(10, x), (20, y), (30, 0)])
    for x, y in fit:
        attrs.extend([(11, x), (21, y), (31, 0)])
    return ('SPLINE', attrs)


def parse(data):
    cp = subprocess.run(['node', str(RUNNER)], input=data, encoding='utf-8',
                        capture_output=True, timeout=15)
    if cp.returncode:
        raise AssertionError(f'Node parser failed: {cp.stdout} {cp.stderr}')
    return json.loads(cp.stdout)


def point_segment_distance(p, s):
    x0, y0 = s['x1'], s['y1']
    dx, dy = s['x2']-x0, s['y2']-y0
    t = max(0, min(1, ((p[0]-x0)*dx+(p[1]-y0)*dy)/max(1e-20, dx*dx+dy*dy)))
    return math.hypot(p[0]-x0-t*dx, p[1]-y0-t*dy)


class DxfSplineTests(unittest.TestCase):
    def test_cubic_control_frame(self):
        cv = [(0, 0), (20, 40), (40, -20), (60, 0)]
        result = parse(dxf_entity([spline(cv, knots=[0,0,0,0,1,1,1,1])]))
        ss = result['segments']
        self.assertGreater(len(ss), 10)
        self.assertEqual(result['warnings'], [])
        self.assertAlmostEqual(ss[0]['x1'], 0)
        self.assertAlmostEqual(ss[-1]['x2'], 60)
        self.assertEqual(len({s['objectId'] for s in ss}), 1)
        self.assertEqual({s['layerName'] for s in ss}, {'LaserCut'})
        for a,b in zip(ss,ss[1:]):
            self.assertAlmostEqual(a['x2'], b['x1'])
            self.assertAlmostEqual(a['y2'], b['y1'])
        try:
            from ezdxf.math import BSpline
        except ImportError:
            return
        ref = BSpline(control_points=[(x,y,0) for x,y in cv], order=4, knots=[0,0,0,0,1,1,1,1])
        for j in range(501):
            pt=ref.point(j/500)
            deviation=min(point_segment_distance(pt,s) for s in ss)
            self.assertLessEqual(deviation, .055, f'point {j} deviation {deviation:.5f} mm')

    def test_weighted_quarter_circle(self):
        cv = [(10, 0), (10, 10), (0, 10)]
        result = parse(dxf_entity([spline(cv, degree=2, knots=[0,0,0,1,1,1],
                                          weights=[1,math.sqrt(.5),1],flags=4)]))
        ss=result['segments']
        self.assertGreaterEqual(len(ss), 8)
        self.assertEqual(result['warnings'], [])
        for s in ss:
            self.assertLess(abs(math.hypot(s['x2'],s['y2'])-10),1e-7)

    def test_fit_only(self):
        pts=[(0,0),(10,15),(30,-5),(40,0)]
        res=parse(dxf_entity([spline(fit=pts)]))
        ss=res['segments']
        self.assertGreater(len(ss), 10)
        self.assertIn('fit-point-only', ' '.join(res['warnings']))
        for p in pts:
            self.assertLess(min(math.hypot(x-p[0],y-p[1]) for s in ss for x,y in ((s['x1'],s['y1']),(s['x2'],s['y2']))),1e-8)
        self.assertAlmostEqual(ss[-1]['x2'],pts[-1][0])

    def test_periodic_closed(self):
        # Uniform degree-2 closed curve; first and last evaluated coordinates match.
        cv=[(0,0),(10,0),(10,10),(0,10),(0,0),(10,0)]
        result=parse(dxf_entity([spline(cv,degree=2,knots=list(range(9)),flags=3)]))
        ss=result['segments']
        self.assertGreater(len(ss),10)
        self.assertLess(math.hypot(ss[0]['x1']-ss[-1]['x2'],ss[0]['y1']-ss[-1]['y2']),1e-7)
        self.assertEqual(result['warnings'],[])

    def test_linear_spline_and_missing_knots(self):
        cv=[(0,0),(5,0),(5,5)]
        res=parse(dxf_entity([spline(cv,degree=1)]))
        self.assertTrue(res['segments'])
        self.assertTrue(any('uniform knots' in w for w in res['warnings']))

    def test_invalid_knot_does_not_produce_unsafe_path(self):
        cv=[(0,0),(2,10),(8,10),(10,0)]
        res=parse(dxf_entity([('LINE',[(10,0),(20,0),(11,10),(21,0)]),
                              spline(cv,knots=[0,0,1,0,1,1,1,1])]))
        self.assertEqual(len(res['segments']),1)
        self.assertTrue(any('skipped' in w for w in res['warnings']))
        self.assertEqual(res['segments'][0]['x2'],10)

    def test_discontinuous_knot_rejected(self):
        # Fourfold interior knot at cubic degree can form two disconnected parts.
        cv=[(0,0),(1,1),(2,2),(3,0),(7,0),(8,2),(9,1),(10,0)]
        knots=[0,0,0,0,0.5,0.5,0.5,0.5,1,1,1,1]
        res=parse(dxf_entity([spline(cv,knots=knots)]))
        self.assertEqual(res['segments'],[])
        self.assertTrue(any('discontinuous' in w for w in res['warnings']))

    def test_real_ezdxf_export(self):
        try:
            import ezdxf
        except ImportError:
            self.skipTest('ezdxf is an optional test-only dependency')
        import io
        doc=ezdxf.new('R2010');m=doc.modelspace()
        m.add_open_spline([(10,20),(20,60),(50,50),(80,20),(100,30)],degree=3,dxfattribs={'layer':'B-Spline'})
        m.add_rational_spline([(100,100),(110,115),(130,115),(140,100)],weights=[1,.5,2,1],degree=3,dxfattribs={'layer':'Rational'})
        m.add_spline([(10,10),(20,30),(30,10),(60,35)],degree=3,dxfattribs={'layer':'Fit'})
        buffer=io.StringIO();doc.write(buffer)
        res=parse(buffer.getvalue())
        self.assertEqual(len({s['objectId'] for s in res['segments']}),3)
        self.assertEqual({l['name'] for l in res['layers']},{'B-Spline','Rational','Fit'})
        self.assertTrue(any('fit-point-only' in w for w in res['warnings']))

    def test_spline_only(self):
        res=parse(dxf_entity([spline([(0,0),(1,1),(2,1),(3,0)],knots=[0,0,0,0,1,1,1,1])]))
        self.assertTrue(res['segments'])
        self.assertFalse(any('not supported' in w for w in res['warnings']))

    def test_nonplanar_warn(self):
        groups = spline([(0,0),(10,10)],degree=1,knots=[0,0,1,1])[1]
        groups.append((30,2))  # last control point Z
        res=parse(dxf_entity([('SPLINE',groups)]))
        self.assertTrue(res['segments'])
        self.assertTrue(any('projected onto XY' in w for w in res['warnings']))


EDITOR_RUNNER = Path(__file__).with_name('spline_editor_runner.js')


def evaluate(definition):
    cp = subprocess.run(['node', str(EDITOR_RUNNER)], input=json.dumps(definition), encoding='utf-8',
                        capture_output=True, timeout=15)
    result = json.loads(cp.stdout)
    if cp.returncode:
        raise AssertionError(result.get('error'))
    return result


class EditableSplineTests(unittest.TestCase):
    def test_fit_spline_passes_through_every_point_and_is_smooth(self):
        pts = [(0, 0), (30, 40), (70, 10), (100, 50), (130, 0)]
        samples = evaluate({'kind': 'fit', 'closed': False, 'pts': [{'x': x, 'y': y} for x, y in pts]})['samples']
        for x, y in pts:
            self.assertLess(min(math.hypot(s['x'] - x, s['y'] - y) for s in samples), 1e-9)
        self.assertGreater(len(samples), 20)

    def test_custom_handle_changes_the_curve_and_is_returned(self):
        base = [{'x': 0, 'y': 0}, {'x': 50, 'y': 0}, {'x': 100, 'y': 0}]
        flat = evaluate({'kind': 'fit', 'pts': base})['samples']
        self.assertTrue(all(abs(s['y']) < 1e-9 for s in flat))
        bent = [dict(q) for q in base]
        bent[1].update(hx=10, hy=40)
        result = evaluate({'kind': 'fit', 'pts': bent})
        self.assertGreater(max(abs(s['y']) for s in result['samples']), 5)
        self.assertEqual(result['handles'][1]['out'], {'x': 10, 'y': 40})
        self.assertEqual(result['handles'][1]['inn'], {'x': -10, 'y': -40})

    def test_closed_fit_spline_is_closed(self):
        pts = [{'x': 0, 'y': 0}, {'x': 40, 'y': 0}, {'x': 40, 'y': 40}, {'x': 0, 'y': 40}]
        samples = evaluate({'kind': 'fit', 'closed': True, 'pts': pts})['samples']
        self.assertLess(math.hypot(samples[0]['x'] - samples[-1]['x'], samples[0]['y'] - samples[-1]['y']), 1e-9)

    def test_weights_pull_the_curve_and_make_exact_circles(self):
        pts = [{'x': 10, 'y': 0, 'w': 1}, {'x': 10, 'y': 10, 'w': math.sqrt(.5)}, {'x': 0, 'y': 10, 'w': 1}]
        samples = evaluate({'kind': 'cv', 'degree': 2, 'knots': None, 'pts': pts})['samples']
        for s in samples:
            self.assertLess(abs(math.hypot(s['x'], s['y']) - 10), 1e-9)
        plain = [dict(q, w=1) for q in pts]
        heavy = [dict(q) for q in pts]
        heavy[1]['w'] = 5
        mid = lambda d: min(evaluate({'kind': 'cv', 'degree': 2, 'pts': d})['samples'], key=lambda s: abs(s['x'] - s['y']))
        self.assertLess(math.hypot(10 - mid(heavy)['x'], 10 - mid(heavy)['y']), math.hypot(10 - mid(plain)['x'], 10 - mid(plain)['y']))

    def test_editor_matches_dxf_import_for_the_same_cubic(self):
        cv = [(0, 0), (20, 40), (40, -20), (60, 0)]
        imported = parse(dxf_entity([spline(cv, knots=[0, 0, 0, 0, 1, 1, 1, 1])]))
        pts = [{'x': x, 'y': y, 'w': 1} for x, y in cv]
        samples = evaluate({'kind': 'cv', 'degree': 3, 'knots': None, 'pts': pts})['samples']
        for s in samples:
            deviation = min(point_segment_distance((s['x'], s['y']), seg) for seg in imported['segments'])
            self.assertLess(deviation, .06)

    def test_dxf_import_returns_an_editable_definition(self):
        cv = [(0, 0), (20, 40), (40, -20), (60, 0)]
        result = parse(dxf_entity([spline(cv, knots=[0, 0, 0, 0, 1, 1, 1, 1], weights=[1, 2, 1, 1])]))
        (definition,) = result['splines'].values()
        self.assertEqual((definition['kind'], definition['degree'], len(definition['pts'])), ('cv', 3, 4))
        self.assertEqual([q['w'] for q in definition['pts']], [1, 2, 1, 1])
        self.assertEqual(len(definition['knots']), 8)
        fit = parse(dxf_entity([spline(fit=[(0, 0), (10, 15), (30, -5)])]))
        (definition,) = fit['splines'].values()
        self.assertEqual(definition['kind'], 'fit')

    def test_invalid_definitions_are_rejected(self):
        with self.assertRaises(AssertionError):
            evaluate({'kind': 'fit', 'pts': [{'x': 0, 'y': 0}]})
        with self.assertRaises(AssertionError):
            evaluate({'kind': 'cv', 'degree': 3, 'pts': [{'x': 0, 'y': 0}, {'x': None, 'y': 1}]})


if __name__=='__main__':
    unittest.main(verbosity=2)
