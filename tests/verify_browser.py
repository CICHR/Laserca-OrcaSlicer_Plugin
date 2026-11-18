"""UI checks in Chromium; the OrcaSlicer bridge (window.orca) is simulated.

Requires: pip install playwright && playwright install chromium
Run: python tests/verify_browser.py   (set CHROMIUM_PATH to use an installed browser)
"""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from verify_spline import dxf_entity, spline

PAGE = Path(__file__).resolve().parents[1] / 'src/laserca/page.html'
BRIDGE = "window.orca={onMessage:cb=>window._handler=cb,postMessage:msg=>(window._msgs||=[]).push(msg)}"


def run():
    errors = []
    with sync_playwright() as p:
        executable = os.environ.get('CHROMIUM_PATH') or None
        browser = p.chromium.launch(executable_path=executable, headless=True, args=['--no-sandbox'])
        for theme in ('light', 'dark'):
            page = browser.new_page(viewport={'width': 1440, 'height': 900}, color_scheme=theme)
            page.goto('about:blank')
            page.evaluate(BRIDGE)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(PAGE.read_text(encoding='utf-8'), wait_until='domcontentloaded', timeout=30000)
            page.evaluate("window._handler({command:'init',ports:[],printers:[],fonts:[],settings:{}})")

            dxf = dxf_entity([spline([(0, 20), (20, 60), (40, 0), (60, 20)], knots=[0, 0, 0, 0, 1, 1, 1, 1])])
            page.evaluate("text=>window._handler({command:'file_dxf',name:'spline.dxf',text})", dxf)
            result = page.evaluate("({segments:state.segments.length,objects:objectIds().length,warnings:state.warnings,filename:state.fileName})")
            assert result['segments'] > 15, result
            assert result['objects'] == 1, result
            assert result['warnings'] == [], result

            page.evaluate('generateGcode(false)')
            gcode = page.evaluate("$('gcodeText').value")
            assert 'G1' in gcode and ('M3' in gcode or 'M4' in gcode), gcode[:400]

            invalid = dxf_entity([spline([(0, 0), (5, 5)], degree=3, knots=[0, 0, 0, 0, 1, 1])])
            page.evaluate("text=>window._handler({command:'file_dxf',name:'bad.dxf',text})", invalid)
            after = page.evaluate("({segments:state.segments.length,filename:state.fileName,toast:$('toast').textContent})")
            assert after['segments'] == result['segments'] and after['filename'] == 'spline.dxf', after
            assert 'original drawing preserved' in after['toast'], after

            fit = dxf_entity([spline(fit=[(0, 0), (10, 15), (30, -5), (40, 0)])])
            page.evaluate("text=>window._handler({command:'file_dxf',name:'fit.dxf',text})", fit)
            fit_result = page.evaluate("({segments:state.segments.length,toast:$('toast').textContent,console:$('console').textContent})")
            assert fit_result['segments'] > 10 and 'fit-point-only' in fit_result['toast'], fit_result

            # Native chooser available: the button asks the Python backend.
            page.evaluate("window._msgs=[]")
            page.click('#importDxfBtn')
            assert page.evaluate("window._msgs.map(m=>m.command)") == ['open_dxf']

            # No native chooser: the button opens the webview file input and imports through it.
            page.evaluate("window._handler({command:'init',ports:[],printers:[],fonts:[],settings:{},nativePicker:false})")
            page.evaluate("window._msgs=[]")
            with page.expect_file_chooser() as chooser:
                page.click('#importDxfBtn')
            assert page.evaluate("window._msgs.length") == 0
            chooser.value.set_files(files=[{'name': 'part.dxf', 'mimeType': 'application/octet-stream',
                                            'buffer': dxf_entity([('LINE', [(10, 0), (20, 0), (11, 10), (21, 10)])]).encode()}])
            page.wait_for_function("state.fileName==='part.dxf'")

            # A failing chooser falls back to a path dialog that offers Browse.
            page.evaluate("window._handler({command:'open_path_needed',kind:'gcode',message:'no chooser'})")
            labels = page.evaluate("[...document.querySelectorAll('[data-laserca-path-dialog] button')].map(b=>b.textContent)")
            assert labels == ['Browse…', 'Cancel', 'Open'], labels
            # Editable splines: draw, edit a handle, insert and delete a point, transform, save and load.
            page.evaluate("newProject()")
            page.evaluate("""()=>{setTool('splinefit');for(const [x,y] of [[50,50],[100,120],[160,60],[220,130]]){splineToolDown({x,y});state.drag=null;}finishSplineDraft();}""")
            drawn = page.evaluate("(()=>{const id=[...state.selected][0],d=splineDef(id);return {kind:d.kind,pts:d.pts.length,tool:state.tool}})()")
            assert drawn == {'kind': 'fit', 'pts': 4, 'tool': 'select'}, drawn
            edited = page.evaluate("""()=>{const id=[...state.selected][0],d=splineDef(id);
                state.splineSel={id,index:1};splineDragPoint({id,index:1,part:'out',dx:0,dy:0},{x:130,y:180});
                const seg=state.segments.filter(s=>s.objectId===id)[40];const inserted=splineInsertAt({x:seg.x1,y:seg.y1});
                const grown=d.pts.length;splineDeleteSelectedPoint();rotateSelected(33);scaleSelection(1.4,.7);
                const poly=splinePolyline(d),segs=state.segments.filter(s=>s.objectId===id);
                return {handle:d.pts[1].hx!==undefined,inserted,grown,pts:d.pts.length,
                  inSync:segs.length===poly.length-1&&segs.every((s,i)=>Math.hypot(s.x1-poly[i].x,s.y1-poly[i].y)<1e-6)};}""")
            assert edited == {'handle': True, 'inserted': True, 'grown': 5, 'pts': 4, 'inSync': True}, edited
            reloaded = page.evaluate("(()=>{loadProjectText(JSON.stringify(projectObject()),'p.json');return objectIds().filter(i=>splineDef(i)).length})()")
            assert reloaded == 1, reloaded
            page.evaluate("newProject()")
            page.evaluate("""()=>{setTool('splinecv');for(const [x,y] of [[100,50],[160,50],[160,150]]){splineToolDown({x,y});state.drag=null;}finishSplineDraft();
                const id=[...state.selected][0],d=splineDef(id);d.degree=2;d.pts[1].w=Math.SQRT1_2;d.pts[0].x=160;d.pts[0].y=50;d.pts[2].x=60;d.pts[2].y=50;rebuildSpline(id);}""")
            assert page.evaluate("state.segments.length") > 8
            assert not errors, errors
            print(f'{theme}: spline import, preservation, native and browser file selection PASS')
            page.close()
        browser.close()
    print('JavaScript exceptions:', len(errors))


if __name__ == '__main__':
    run()
