"""Verify the rotation direction, the aspect lock of the resize handles, the selected-layer marks, the layer eye, the job origin, the text preview, the hover help, the line numbers of the G-code and Ruida views and the clean-up of repeated G-code commands in page.html.

Run: python tests/verify_transform.py
"""
from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / 'src/laserca/page.html').read_text(encoding='utf-8').replace('\r\n', '\n')


def function_source(name):
    start = PAGE.index(f'function {name}(')
    return PAGE[start:PAGE.index('\n', start)]


def node(script):
    cp = subprocess.run(['node', '-e', script], encoding='utf-8', capture_output=True, timeout=60)
    if cp.returncode:
        raise AssertionError(cp.stderr)
    return json.loads(cp.stdout)


def rotate(deg):
    return node(function_source('rotateSelected') + f'''
let moved;const boundsOf=()=>({{cx:0,cy:0}}),transformSelected=f=>{{moved=f({{x:1,y:0}});}},state={{selected:new Set(['a'])}};
rotateSelected({deg});process.stdout.write(JSON.stringify(moved));''')


def resize(handle, locked, wp):
    return node(function_source('applyResizeDrag') + f'''
const state={{view:{{scale:1}}}},aspectLocked=()=>{json.dumps(locked)},applySplineMap=()=>{{}};
const ref={{}},d={{bounds:{{minX:0,minY:0,maxX:20,maxY:10,w:20,h:10}},handle:{json.dumps(handle)},geometry:[{{x1:0,y1:0,x2:20,y2:10,ref}}],splines:[]}};
applyResizeDrag(d,{json.dumps(wp)});process.stdout.write(JSON.stringify(ref));''')


class RotationTests(unittest.TestCase):
    def test_positive_angle_turns_clockwise(self):
        p = rotate(90)
        self.assertAlmostEqual(p['x'], 0, places=9)
        self.assertAlmostEqual(p['y'], -1, places=9)
        p = rotate(-90)
        self.assertAlmostEqual(p['y'], 1, places=9)

    def test_buttons_and_enter_use_the_same_direction(self):
        self.assertIn("$('objRotL').onclick=()=>rotateSelected(-90);", PAGE)
        self.assertIn("$('objRotR').onclick=()=>rotateSelected(90);", PAGE)
        self.assertRegex(PAGE, r"\$\('objRotateAngle'\)\.addEventListener\('keydown',e=>\{if\(e\.key==='Enter'\)")
        self.assertEqual(len(re.findall(r'<span>90°</span>', PAGE)), 2)


class ResizeHandleTests(unittest.TestCase):
    def test_locked_corner_keeps_aspect_ratio(self):
        self.assertEqual(resize('ne', True, {'x': 40, 'y': 12}), {'x1': 0, 'y1': 0, 'x2': 40, 'y2': 20})
        self.assertEqual(resize('sw', True, {'x': -20, 'y': 5}), {'x1': -20, 'y1': -10, 'x2': 20, 'y2': 10})

    def test_edges_stretch_one_axis_even_when_locked(self):
        self.assertEqual(resize('e', True, {'x': 40, 'y': 50}), {'x1': 0, 'y1': 0, 'x2': 40, 'y2': 10})
        self.assertEqual(resize('n', True, {'x': 99, 'y': 30}), {'x1': 0, 'y1': 0, 'x2': 20, 'y2': 30})

    def test_unlocked_corner_is_free(self):
        self.assertEqual(resize('ne', False, {'x': 40, 'y': 12}), {'x1': 0, 'y1': 0, 'x2': 40, 'y2': 12})


class SelectedLayerTests(unittest.TestCase):
    def mark(self, selected):
        start = PAGE.index('function markSelectedLayers(')
        source = PAGE[start:PAGE.index('\nfunction updateSelectionUI(', start)]
        return node(source + f'''
const mk=name=>{{const tag={{textContent:'x'}},cls=new Set();return{{dataset:{{layer:name}},cls,tag,classList:{{toggle:(c,on)=>on?cls.add(c):cls.delete(c)}},querySelector:()=>tag}};}};
const rows=[mk('Cut'),mk('Fill'),mk('Empty')],$=()=>({{querySelectorAll:()=>rows}}),currentLayer=()=>({{name:'Empty'}});
let ringed;const markPaletteColors=n=>{{ringed=n;}};
const state={{selected:new Set({json.dumps(selected)}),segments:[{{objectId:'a',layerName:'Cut'}},{{objectId:'a',layerName:'Cut'}},
  {{objectId:'b',layerName:'Fill'}},{{objectId:'c',layerName:'Fill'}},{{objectId:'d',layerName:'Empty'}}]}};
markSelectedLayers();process.stdout.write(JSON.stringify([rows.map(r=>[r.cls.has('selected-layer'),r.cls.has('active-layer'),r.tag.textContent]),ringed]));''')

    def test_layers_of_selected_objects_are_marked_with_a_count(self):
        # With a selection only the selected layers are marked, the active layer is not, and the palette rings their colors.
        self.assertEqual(self.mark(['a', 'b', 'c']), [[[True, False, '1 selected'], [True, False, '2 selected'], [False, False, '']], ['Cut', 'Fill']])
        # With nothing selected the active layer is marked again.
        self.assertEqual(self.mark([]), [[[False, False, ''], [False, False, ''], [False, True, '']], ['Empty']])

    def test_marks_follow_selection_and_layer_list_changes(self):
        self.assertIn('function updateSelectionUI(){markSelectedLayers();', PAGE)
        self.assertIn('  renderCutColorPaletteState();\n  markSelectedLayers();', PAGE)
        self.assertIn('.cut-row.selected-layer{background:color-mix(in srgb,var(--accent) 12%,var(--panel));box-shadow:inset 3px 0 0 var(--accent)}', PAGE)
        self.assertIn('row.dataset.layer=l.name;', PAGE)


class LayerVisibilityAndJobOriginTests(unittest.TestCase):
    """Each layer row has an eye button, and hiding a layer or unticking Out does not move the job origin."""

    def anchor(self, origin, layers):
        return node(function_source('boundsOf') + function_source('outputBounds') + function_source('jobAnchor') + f'''
const state={{settings:{{jobOrigin:'{origin}'}},layers:{json.dumps(layers)},segments:[
  {{objectId:'a',layerName:'Cut',x1:10,y1:20,x2:30,y2:20}},{{objectId:'b',layerName:'Engrave',x1:50,y1:5,x2:80,y2:60}}]}};
const layerByName=n=>state.layers.find(l=>l.name===n);
process.stdout.write(JSON.stringify(jobAnchor()));''')

    def test_origin_stays_when_a_layer_is_off_or_hidden(self):
        on = [{'name': 'Cut', 'output': True, 'visible': True}, {'name': 'Engrave', 'output': True, 'visible': True}]
        off = [{'name': 'Cut', 'output': True, 'visible': True}, {'name': 'Engrave', 'output': False, 'visible': False}]
        for origin, expected in (('bottom-left', {'x': 10, 'y': 5}), ('top-right', {'x': 80, 'y': 60}), ('center', {'x': 45, 'y': 32.5})):
            with self.subTest(origin=origin):
                self.assertEqual(self.anchor(origin, on), expected)
                self.assertEqual(self.anchor(origin, off), expected)

    def test_rows_have_an_eye_button_left_of_the_colour(self):
        self.assertIn('row.innerHTML=`<div class="cut-visible"><button type="button" data-act="visible"', PAGE)
        self.assertLess(PAGE.index('data-act="visible"'), PAGE.index('<button class="cut-swatch" data-act="edit"'))
        self.assertIn("row.querySelector('[data-act=\"visible\"]').onclick=()=>{l.visible=!l.visible;", PAGE)
        self.assertIn("if(e.target.closest('[data-act=\"output\"],[data-act=\"visible\"]'))return;", PAGE)
        self.assertIn("(l.visible?'':' layer-hidden')", PAGE)
        self.assertEqual(PAGE.count('grid-template-columns:22px 28px minmax(0,1fr) 40px 40px 34px 24px;gap:4px'), 2)
        # The header has no eye and no Color heading; Layer starts above the colour square.
        self.assertIn('<div class="cuts-head"><span></span><span class="cuts-layer">Layer</span><span class="num">Speed</span>'
                      '<span class="num">Power</span><span class="num">Passes</span><span class="num">Out</span></div>', PAGE)
        self.assertIn('.cuts-head .cuts-layer{grid-column:span 2}', PAGE)
        self.assertNotIn('cuts-eye', PAGE)
        self.assertIn('A hidden layer is still burned while Out is ticked.">${l.visible?EYE_ICON:EYE_OFF_ICON}', PAGE)
        # Buttons in OrcaSlicer get white text from the host styles, so the eye sets its own colour.
        self.assertIn('.cut-visible button{width:22px;height:22px;min-height:22px;padding:0;border:0;border-radius:4px;background:transparent;color:var(--fg);', PAGE)


class TextPreviewTests(unittest.TestCase):
    """The Text maker shows the outline the plugin makes for the typed text and the chosen font."""

    def test_segments_become_one_path_with_y_up(self):
        d = node(function_source('textPreviewPath') + '''
process.stdout.write(JSON.stringify(textPreviewPath([[0,0,1,0],[1,0,1,1],[5,5,6,5]])));''')
        self.assertEqual(d, 'M0 0L1 0L1 -1M5 -5L6 -5')

    def test_preview_follows_text_font_and_height(self):
        self.assertIn('<svg id="textMakerPreview" role="img" aria-label="Text preview"><path></path></svg>', PAGE)
        self.assertIn("for(const [id,ev] of [['textMakerValue','input'],['textMakerFont','change'],['textMakerHeight','input']])$(id).addEventListener(ev,scheduleTextPreview);", PAGE)
        self.assertIn("setTimeout(()=>$('textMakerValue').focus(),0);scheduleTextPreview();}", PAGE)
        self.assertIn("if($('textMakerShade').classList.contains('show'))scheduleTextPreview();}", PAGE)
        self.assertIn("else if(msg.command==='text_preview_result')showTextPreview(msg);", PAGE)
        self.assertIn("function showTextPreview(msg){if(msg.seq!==textPreviewSeq)return;", PAGE)
        # Background and text colour are set together, so the host styles cannot leave light text on a light box.
        self.assertIn('background:var(--panel-alt);color:var(--fg);overflow:hidden}', PAGE)


class HoverHelpTests(unittest.TestCase):
    """The info notes became tooltips that open after the pointer rests 1.3 s on their label, heading or button."""

    def test_no_note_boxes_are_left(self):
        for gone in ('profile-note', 'custom-gcode-note', 'cuts-help'):
            self.assertNotIn(gone, PAGE)

    def test_notes_moved_to_their_labels(self):
        expected = {
            'Machine profile from OrcaSlicer': 'Machines are loaded from OrcaSlicer profiles.',
            'Placement of imported files': 'Keep the file origin when several files must line up',
            'Controller type': 'Ruida is experimental. Tested on an RDLC320 over USB',
            'Machine home corner': 'if Jog X moves the head the wrong way',
            'Laser offset X from nozzle [mm]': 'Laser offset is measured from the 3D-printing nozzle',
            'Start G-code': 'stored separately for each printer and laser module',
            'Air assist on': 'Sent before and after every layer',
            'Camera 1 stream address': 'Camera stream addresses are stored separately',
            'Cuts / Layers': 'Select an object on the work area, then click a color.',
        }
        for label, note in expected.items():
            with self.subTest(label=label):
                self.assertRegex(PAGE, r'data-tip="[^"]*' + re.escape(note) + r'[^"]*"[^>]*>' + re.escape(label) + '<')

    def test_live_texts_come_from_hidden_elements(self):
        sources = set(re.findall(r'data-tip-src="([^"]+)"', PAGE))
        self.assertEqual(sources, {'motionSourceHint', 'flavorHint', 'laserReachHint', 'dxfUnitsInfo', 'gerberInfo', 'remoteHostHint'})
        for sid in sources:
            with self.subTest(source=sid):
                self.assertRegex(PAGE, r'<div id="' + sid + r'"[^>]* hidden>')

    def test_tooltip_waits_1_3_s_and_covers_titles(self):
        self.assertIn("const DELAY=1300,SEL='[title],[data-tip],[data-tip-src]';", PAGE)
        self.assertIn("el.removeAttribute('title');el.dataset.tipTitle=t;", PAGE)
        self.assertIn('.lc-tip{position:fixed;z-index:10000;', PAGE)
        self.assertEqual(PAGE.count("for(const a of ['title','aria-label','placeholder','data-tip'])"), 2)


class CodeViewTests(unittest.TestCase):
    """The G-code and Ruida views number their lines and mark the line of the preview step."""

    HELPERS = PAGE[PAGE.index('const num = '):PAGE.index('\n', PAGE.index('const num = '))] + '\n' + \
        PAGE[PAGE.index('const CODE_LH='):PAGE.index('\n', PAGE.index('const CODE_LH='))] + '\n' + \
        function_source('ruidaLineFor') + '\n' + function_source('codeLineOf') + '\n' + function_source('refreshCodeView') + '\n'

    def test_ruida_line_follows_the_gcode_line(self):
        found = node(self.HELPERS + '''const state={ruidaSources:[0,0,5,6,7,0,0,8,0]};
process.stdout.write(JSON.stringify([0,4,5,6,7,8,9,100].map(ruidaLineFor)));''')
        self.assertEqual(found, [0, 0, 3, 4, 5, 8, 8, 8])

    def test_gutter_numbers_the_visible_lines_and_marks_the_current_one(self):
        found = node(self.HELPERS + '''const state={currentGcodeLine:12};
const el=()=>({style:{},hidden:true,innerHTML:''}),parts={'.code-gutter':el(),'.code-gutter-lines':el(),'.code-hl':el()};
const view={hidden:false,querySelector:s=>parts[s]};
const ta={id:'gcodeText',scrollTop:160,clientHeight:64,clientWidth:300,dataset:{lines:'1000'},closest:()=>view};
refreshCodeView(ta);const box=parts['.code-gutter-lines'],hl=parts['.code-hl'];
process.stdout.write(JSON.stringify([parts['.code-gutter'].style.width,box.innerHTML,box.style.top,hl.hidden,hl.style]));''')
        # 16 px lines, 9 px padding: at scrollTop 160 the first visible line is 10, and line 12 sits 25 px down.
        self.assertEqual(found, ['calc(4ch + 18px)', '10\n11\n<b>12</b>\n13\n14\n15\n', '-7px', False,
                                 {'top': '25px', 'height': '16px', 'width': '300px'}])

    def test_ruida_listing_shows_line_numbers_instead_of_command_numbers(self):
        start = PAGE.index("else if(msg.command==='ruida_preview'){")
        branch = PAGE[start + len("else if(msg.command==='ruida_preview')"):PAGE.index('\n', start)]
        found = node(self.HELPERS + 'let shown;const setRuidaListing=(l,s)=>{shown=[l,s];};\n'
                     "const msg={lines:['; note','     1  Reference: current position     [D8 12]','    12  Cut to: X 1.000  Y 2.000 mm  [A8 00]'],"
                     'sources:[0,0,0,0,0,0,0,0,0,0,0,7]};\n' + branch + 'process.stdout.write(JSON.stringify(shown));')
        self.assertEqual(found, [['; note', 'Reference: current position     [D8 12]', 'Cut to: X 1.000  Y 2.000 mm  [A8 00]'], [0, 0, 7]])

    def test_views_have_a_gutter_and_never_wrap(self):
        self.assertIn('<div id="gcodeCode" class="code-view"><div class="code-gutter" aria-hidden="true"><div class="code-gutter-lines"></div></div>'
                      '<div class="code-body"><textarea id="gcodeText" data-no-i18n="1" wrap="off"', PAGE)
        self.assertIn('<div id="ruidaCode" class="code-view" hidden>', PAGE)
        self.assertIn('#gcodeText,#ruidaJobText{position:absolute;inset:0;', PAGE)
        self.assertIn('font:12px/16px Consolas,ui-monospace,monospace;padding:9px;', PAGE)
        # A long Ruida line in the bar above the text must not make the panel wider.
        self.assertIn('#gcodeLineIndicator .cmd{min-width:0;', PAGE)
        self.assertIn('grid-template-rows:auto 1fr;grid-template-columns:minmax(0,1fr);', PAGE)
        self.assertIn("$('gcodeCode').hidden=ruida;$('ruidaCode').hidden=!ruida;", PAGE)
        self.assertIn("for(const id of ['gcodeText','ruidaJobText'])$(id).addEventListener('scroll',()=>refreshCodeView($(id)));", PAGE)


class GcodeCleanupTests(unittest.TestCase):
    """Generated G-code has no repeated M5 (laser off) or M3 and no travel to where the head already is."""

    GEN = PAGE[PAGE.index('function generateGcode('):PAGE.index('\n  state.gcode=g.join', PAGE.index('function generateGcode('))]

    def line(self, start):
        i = self.GEN.index(start)
        return self.GEN[i:self.GEN.index('\n', i)]

    def test_m5_only_when_the_laser_is_on_and_m3_only_when_the_power_changes(self):
        found = node(self.line('let laserOn=false') + '\n' + self.line('const m3=') + '\n' + self.line('const m5=') + '''
const g=[];m5();m3(51);m3(51);m3(60);m5();m5();m3(0);m5();process.stdout.write(JSON.stringify(g));''')
        self.assertEqual(found, ['M3 S51', 'M3 S60', 'M5', 'M3 S0', 'M5'])

    def test_every_laser_command_goes_through_the_state(self):
        # The only direct M3/M5 writes left are the helpers and the 'M5 ; laser off' at the start of the job.
        self.assertEqual(self.GEN.count("g.push('M5')"), 1)
        self.assertEqual(self.GEN.count('g.push(`M3 S'), 1)
        self.assertIn("g.push('G21 ; millimetres','M5 ; laser off');", self.GEN)
        self.assertNotIn("g.push('M3 S0')", self.GEN)

    def test_travel_to_the_same_spot_is_left_out(self):
        script = (self.line('let toolKnown=') + '\n' + self.line('const emit=') + '''
const g=[],fmt=v=>Number(v).toFixed(3).replace(/\\.?0+$/,'');let toolOut={x:0,y:0};
emit('G0',{x:0,y:0});emit('G0',{x:5,y:0.0001});emit('G0',{x:5,y:0});emit('G1',{x:5,y:0},' F600');emit('G0',{x:2,y:3});
process.stdout.write(JSON.stringify(g));''')
        # Current head position: the head is at 0,0 when the job starts, so the first travel goes nowhere.
        self.assertEqual(node("const startMode='current';\n" + script), ['G0 X5 Y0', 'G1 X0 Y0 F600', 'G0 X-3 Y3'])
        # Machine 0,0: the head position is unknown until the first move, so that one is always written.
        self.assertEqual(node("const startMode='zero';\n" + script), ['G0 X0 Y0', 'G0 X5 Y0', 'G1 X5 Y0 F600', 'G0 X2 Y3'])


class NewLayerPowerTests(unittest.TestCase):
    """Every new layer, drawn or imported, starts at 100 % power."""

    def test_new_layer_starts_at_full_power(self):
        start = PAGE.index('const NEW_LAYER_POWER=')
        code = PAGE[start:PAGE.index('\n', PAGE.index('function defaultLayer(', start))]
        found = node('const state={layers:[]};\n' + code + '''
const a=defaultLayer('CUTS','#ff0000');
process.stdout.write(JSON.stringify([a.power,a.minPower,a.minPowerMode,a.name,a.color]));''')
        self.assertEqual(found, [100, 100, 'absolute', 'CUTS', '#ff0000'])

    def test_imports_use_the_same_default(self):
        self.assertIn('const NEW_LAYER_POWER=100;', PAGE)
        self.assertNotIn('importLayer', PAGE)
        self.assertIn('basePower=NEW_LAYER_POWER', PAGE)
        self.assertIn('power:NEW_LAYER_POWER,minPower:0,', PAGE)


class VersionTests(unittest.TestCase):
    def test_version_is_1_2_1(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual((root / 'VERSION.txt').read_text(encoding='utf-8').strip(), '1.2.1')
        self.assertIn('LASERCA_VERSION = "1.2.1"', (root / 'src/laserca/plugin.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
