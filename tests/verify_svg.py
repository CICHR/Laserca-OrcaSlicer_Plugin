"""Verify the Laserca SVG import embedded in page.html (with Node.js) and the import placement setting.

Run: python tests/verify_svg.py
"""
from __future__ import annotations

import importlib.util
import json
import math
import re
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER = Path(__file__).with_name('svg_runner.js')
PAGE = (ROOT / 'src/laserca/page.html').read_text(encoding='utf-8')

stub = types.ModuleType('orca')
stub.pages = types.SimpleNamespace(PagesPluginCapabilityBase=object)
stub.base = type('Base', (object,), {})
stub.plugin = lambda cls: cls
stub.register_capability = lambda cls: None
stub.host = types.SimpleNamespace(app_language=lambda: 'en')
sys.modules.setdefault('orca', stub)
spec = importlib.util.spec_from_file_location('laserca_plugin_svg_test', str(ROOT / 'src/laserca/plugin.py'))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)

PAGE_MM = 'width="100mm" height="50mm" viewBox="0 0 100 50"'


def svg(body, attrs=PAGE_MM):
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" {attrs}>{body}</svg>'


def run(text, hatch=None, **options):
    job = {'svg': text, 'options': options}
    if hatch:
        job['hatch'] = hatch
    cp = subprocess.run(['node', str(RUNNER)], input=json.dumps(job), encoding='utf-8', capture_output=True, timeout=60)
    if cp.returncode:
        raise AssertionError(f'Node runner failed: {cp.stdout} {cp.stderr}')
    out = json.loads(cp.stdout)
    if 'error' in out:
        raise AssertionError(out['error'])
    return out


def items(text, **options):
    return run(text, **options)['result']['items']


def bounds(item):
    pts = [q for p in item['paths'] for q in p['pts']]
    return (round(min(q['x'] for q in pts), 3), round(min(q['y'] for q in pts), 3),
            round(max(q['x'] for q in pts), 3), round(max(q['y'] for q in pts), 3))


def function_source(name):
    start = PAGE.index(f'function {name}(')
    end = PAGE.find('\nfunction ', start + 1)
    return PAGE[start:end]


class SvgImportTests(unittest.TestCase):
    def test_rect_on_a_mm_page_has_y_up_from_the_bottom_left(self):
        r = run(svg('<rect x="10" y="5" width="30" height="20"/>'))['result']
        self.assertEqual(len(r['items']), 1)
        item = r['items'][0]
        self.assertEqual((item['kind'], item['color'], item['rule']), ('fill', '#000000', 'nonzero'))
        self.assertEqual(bounds(item), (10, 25, 40, 45))
        self.assertTrue(r['physical'])
        self.assertAlmostEqual(r['height'], 50)

    def test_sizes_without_physical_units(self):
        r = run(svg('<rect width="96" height="48"/>', 'viewBox="0 0 96 96"'))['result']
        self.assertFalse(r['physical'])
        self.assertEqual(bounds(r['items'][0]), (0, 12.7, 25.4, 25.4))
        r = run(svg('<rect width="72" height="72"/>', 'width="72pt" height="72pt" viewBox="0 0 72 72"'))['result']
        self.assertTrue(r['physical'])
        self.assertEqual(bounds(r['items'][0]), (0, 0, 25.4, 25.4))
        r = run(svg('<rect width="96" height="96"/>', ''))['result']
        self.assertEqual(bounds(r['items'][0]), (0, 0, 25.4, 25.4))

    def test_circle_stays_within_tolerance(self):
        item = items(svg('<circle cx="50" cy="25" r="20"/>'))[0]
        pts = item['paths'][0]['pts']
        self.assertGreater(len(pts), 32)
        for q in pts:
            self.assertAlmostEqual(math.hypot(q['x'] - 50, q['y'] - 25), 20, delta=0.03)

    def test_path_commands_relative_shorthand_and_compact_arc_flags(self):
        box = items(svg('<path d="M10 10h20v10H10z"/>'))[0]
        self.assertEqual(bounds(box), (10, 30, 30, 40))
        arc = items(svg('<path d="M10,40a5,5 0 1010,0" fill="none" stroke="red"/>'))[0]
        for q in arc['paths'][0]['pts']:
            self.assertAlmostEqual(math.hypot(q['x'] - 15, q['y'] - 10), 5, delta=0.03)
        curve = items(svg('<path d="M0 0c10 0 10 10 20 10s10 10 20 10q5 5 10 0t10 0" fill="none" stroke="#000"/>'))[0]
        end = curve['paths'][0]['pts'][-1]
        self.assertAlmostEqual(end['x'], 60, places=6)
        self.assertAlmostEqual(end['y'], 30, places=6)

    def test_bad_path_data_keeps_what_was_read(self):
        item = items(svg('<path d="M0 0 L10 0 L10 x L0 10" fill="none" stroke="#000"/>'))[0]
        self.assertEqual(len(item['paths'][0]['pts']), 2)

    def test_nested_transforms(self):
        item = items(svg('<g transform="translate(10 5)"><rect width="10" height="2" transform="rotate(90)"/></g>'))[0]
        self.assertEqual(bounds(item), (8, 35, 10, 45))
        item = items(svg('<g transform="matrix(2 0 0 2 1 1)"><rect width="5" height="5" transform="scale(2,1)"/></g>'))[0]
        self.assertEqual(bounds(item), (1, 39, 21, 49))

    def test_css_rules_and_style_priority(self):
        text = svg('<style>.a{fill:#ff0000}#b{fill:#00ff00}rect.c{fill:#123456}</style>'
                   '<rect class="a" width="1" height="1"/><rect class="a" id="b" width="1" height="1"/>'
                   '<rect class="a" style="fill:#0000ff" width="1" height="1"/><rect class="a" fill="#ffff00" width="1" height="1"/>'
                   '<rect class="c" width="1" height="1"/>')
        self.assertEqual([i['color'] for i in items(text)], ['#ff0000', '#00ff00', '#0000ff', '#ff0000', '#123456'])

    def test_fills_become_fill_items_and_strokes_line_items(self):
        got = items(svg('<rect width="5" height="5" fill="none" stroke="red"/>'
                        '<rect width="5" height="5" fill="#000" stroke="#f00"/>'
                        '<rect width="5" height="5" fill="#000" stroke="#000"/>'
                        '<line x1="0" y1="0" x2="5" y2="5" stroke="blue"/>'
                        '<line x1="0" y1="0" x2="5" y2="5"/>'
                        '<polyline points="0,0 5,0 5,5" fill="none" stroke="#000"/>'))
        self.assertEqual([(i['kind'], i['color']) for i in got],
                         [('line', '#ff0000'), ('fill', '#000000'), ('line', '#ff0000'), ('fill', '#000000'),
                          ('line', '#0000ff'), ('line', '#000000')])
        self.assertTrue(got[0]['paths'][0]['closed'])
        self.assertFalse(got[4]['paths'][0]['closed'])
        self.assertFalse(got[5]['paths'][0]['closed'])

    def test_opacity_multiplies_down_the_tree(self):
        got = items(svg('<g opacity="0.5"><rect width="5" height="5" fill-opacity="0.5"/></g>'
                        '<rect width="5" height="5" fill="rgba(0,0,0,0.5)"/><rect width="5" height="5" fill="#00000080"/>'
                        '<rect width="5" height="5" style="opacity:0"/>'))
        self.assertEqual([round(i['alpha'], 3) for i in got], [0.25, 0.5, 0.502])

    def test_colour_forms(self):
        got = items(svg('<rect width="1" height="1" fill="hsl(0,100%,50%)"/><rect width="1" height="1" fill="orange"/>'
                        '<g color="blue"><rect width="1" height="1" fill="currentColor"/></g>'
                        '<rect width="1" height="1" fill="#abc"/><rect width="1" height="1" fill="rgb(100%,0%,50%)"/>'))
        self.assertEqual([i['color'] for i in got], ['#ff0000', '#ffa500', '#0000ff', '#aabbcc', '#ff0080'])

    def test_hidden_elements_defs_use_and_warnings(self):
        r = run(svg('<defs><rect id="r" width="4" height="4"/></defs>'
                    '<rect width="9" height="9" display="none"/><rect width="9" height="9" visibility="hidden"/>'
                    '<use href="#r" x="20" y="10"/><use xlink:href="#r" x="30" y="10"/>'
                    '<text x="1" y="1">Hello</text><image href="data:image/png;base64,AA==" width="5" height="5"/>'))['result']
        self.assertEqual([bounds(i) for i in r['items']], [(20, 36, 24, 40), (30, 36, 34, 40)])
        self.assertEqual(len(r['warnings']), 2)
        self.assertIn('text element', r['warnings'][0])
        self.assertIn('embedded picture', r['warnings'][1])

    def test_use_of_symbol_with_viewbox(self):
        item = items(svg('<symbol id="s" viewBox="0 0 10 10"><rect width="10" height="10"/></symbol>'
                         '<use href="#s" x="5" y="5" width="20" height="20"/>'))[0]
        self.assertEqual(bounds(item), (5, 25, 25, 45))

    def test_nested_svg_viewport(self):
        item = items(svg('<svg x="10" y="10" width="20" height="20" viewBox="0 0 2 2"><rect width="1" height="1"/></svg>'))[0]
        self.assertEqual(bounds(item), (10, 30, 20, 40))

    def test_fill_rule_decides_whether_a_ring_has_a_hole(self):
        ring = ('M10 25a15 15 0 1 0 30 0a15 15 0 1 0 -30 0z'
                'M20 25a5 5 0 1 0 10 0a5 5 0 1 0 -10 0z')
        for rule, spans in (('nonzero', 1), ('evenodd', 2)):
            out = run(svg(f'<path d="{ring}" fill-rule="{rule}"/>'), hatch=0.5)
            nearest = min({row[0]['y'] for row in out['rows']}, key=lambda y: abs(y - 25))
            middle = [row for row in out['rows'] if abs(row[0]['y'] - nearest) < 1e-9]
            self.assertTrue(middle, rule)
            self.assertEqual(len(middle), spans, rule)

    def test_overlapping_shapes_fill_once(self):
        out = run(svg('<rect x="0" y="0" width="20" height="10"/><rect x="10" y="0" width="20" height="10"/>'), hatch=1)
        for row in out['rows']:
            self.assertAlmostEqual(abs(row[1]['x'] - row[0]['x']), 30, places=6)

    def test_gradient_reads_as_average_colour(self):
        r = run(svg('<defs><linearGradient id="g"><stop offset="0" stop-color="#000"/>'
                    '<stop offset="1" style="stop-color:#ffffff"/></linearGradient></defs>'
                    '<rect width="5" height="5" fill="url(#g)"/>'))['result']
        self.assertEqual(r['items'][0]['color'], '#808080')
        self.assertIn('gradient', r['warnings'][0])

    def test_comments_cdata_doctype_and_entities(self):
        text = ('<?xml version="1.0"?>\n<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
                '"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd" [<!ENTITY ns "http://www.w3.org/2000/svg">]>\n'
                '<!-- made by hand --><svg:svg xmlns:svg="http://www.w3.org/2000/svg" width="10mm" height="10mm" viewBox="0 0 10 10">'
                '<svg:style><![CDATA[ .k { fill: #ff0000 } ]]></svg:style>'
                '<svg:rect class="k" width="2" height="2"/><svg:path d="M0 0 L5 &#x30;" stroke="#00f"/></svg:svg>')
        got = items(text)
        self.assertEqual([(i['kind'], i['color']) for i in got], [('fill', '#ff0000'), ('line', '#0000ff')])

    def test_not_an_svg(self):
        with self.assertRaisesRegex(AssertionError, 'no <svg> element'):
            run('<html><body></body></html>')

    def test_large_file_speed(self):
        body = ''.join(f'<circle cx="{i % 50 * 2 + 1}" cy="{i // 50 * 2 + 1}" r="0.9"/>' for i in range(2500))
        out = run(svg(body, 'width="100mm" height="100mm" viewBox="0 0 100 100"'), hatch=0.2)
        self.assertEqual(len(out['result']['items']), 2500)
        self.assertLess(out['ms'], 3000)


class ImportTypeAndPlacementTests(unittest.TestCase):
    def test_plugin_and_page_recognise_svg(self):
        self.assertEqual(plugin._import_kind(Path('logo.SVG'), ''), 'svg')
        self.assertEqual(plugin._import_kind(Path('drawing.txt'), '<?xml version="1.0"?>\n<svg width="1mm">'), 'svg')
        self.assertIn('*.svg', plugin.IMPORT_PATTERNS.split(';'))
        accept = re.search(r"import:\{accept:'([^']*)'", PAGE).group(1)
        self.assertIn('.svg', accept.split(','))
        self.assertIn("if(ext==='.svg')return 'svg';", PAGE)
        self.assertIn("msg.command==='file_svg'", PAGE)

    def test_setting_offers_both_placements(self):
        select = re.search(r'<select id="importPlacement"[^>]*>(.*?)</select>', PAGE).group(1)
        self.assertEqual(re.findall(r'<option value="(\w+)">([^<]+)</option>', select),
                         [('center', 'Center imported file on bed'), ('origin', 'Respect imported file origin')])
        self.assertIn("importPlacement:'center'", PAGE)

    def test_every_import_uses_the_placement_setting(self):
        for name in ('loadDxfResult', 'addGerberImport', 'openRdImport', 'addImageObject', 'openSvgImport'):
            self.assertRegex(function_source(name), r'import(Offset|Centered)\(', name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
