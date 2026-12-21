"""Platform behaviour of plugin.py, checked on any host OS without OrcaSlicer or a display.

Run: python tests/verify_platforms.py
"""
from __future__ import annotations

import base64
import ctypes
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / 'src/laserca/plugin.py'
RUNNER = Path(__file__).with_name('platform_runner.js')


class _Base:
    def __init__(self):
        self.posted = []
        self.config = '{}'

    def post_message(self, message):
        self.posted.append(message)

    def get_config(self):
        return self.config

    def save_config(self, text):
        self.config = text
        return True


stub = types.ModuleType('orca')
stub.pages = types.SimpleNamespace(PagesPluginCapabilityBase=_Base)
stub.base = type('Base', (object,), {})
stub.plugin = lambda cls: cls
stub.register_capability = lambda cls: None
stub.host = types.SimpleNamespace(app_language=lambda: 'en')
sys.modules['orca'] = stub
spec = importlib.util.spec_from_file_location('laserca_plugin_under_test', str(MODULE))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)

PARTS = [('DXF (*.dxf)', '*.dxf'), ('All files', '*.*')]


def completed(code=0, out='', err=''):
    return subprocess.CompletedProcess([], code, out, err)


def posix_os():
    shim = types.ModuleType('os')
    shim.__dict__.update(os.__dict__)
    shim.name = 'posix'
    return shim


def page_call(**job):
    cp = subprocess.run(['node', str(RUNNER)], input=json.dumps(job), encoding='utf-8', capture_output=True, timeout=15)
    if cp.returncode:
        raise AssertionError(cp.stderr)
    return json.loads(cp.stdout)


def which_only(*names):
    return lambda program: f'/usr/bin/{program}' if program in names else None


class FileDialogTests(unittest.TestCase):
    def test_linux_and_macos_start_no_program_for_file_dialogs(self):
        for system in ('linux', 'darwin'):
            with self.subTest(system=system), patch.object(plugin.sys, 'platform', system), \
                    patch.object(plugin, 'os', posix_os()), \
                    patch('subprocess.run') as run, patch('subprocess.Popen') as popen:
                with self.assertRaises(plugin.NativeDialogUnavailable):
                    plugin._open_file('t', PARTS)
                with self.assertRaises(plugin.NativeDialogUnavailable):
                    plugin._save_file('t', PARTS, 'dxf', 'a.dxf')
                run.assert_not_called()
                popen.assert_not_called()

    def test_plugin_source_does_not_import_subprocess(self):
        self.assertNotIn('subprocess', MODULE.read_text(encoding='utf-8'))

    def test_native_picker_detection(self):
        for system in ('linux', 'darwin'):
            with patch.object(plugin, 'os', posix_os()), patch.object(plugin.sys, 'platform', system):
                self.assertFalse(plugin._native_picker_available())

    @unittest.skipUnless(os.name == 'nt', 'Win32 dialog structures exist only on Windows')
    def test_windows_common_dialog_structure_and_cancel(self):
        expected = 152 if ctypes.sizeof(ctypes.c_void_p) == 8 else 88
        self.assertEqual(ctypes.sizeof(plugin.OPENFILENAMEW), expected)
        seen = {}

        def fake_open(ptr):
            seen['size'] = ptr._obj.lStructSize
            seen['flags'] = ptr._obj.Flags
            return 0

        fake = types.SimpleNamespace(GetOpenFileNameW=fake_open, GetSaveFileNameW=fake_open)
        with patch.object(plugin.ctypes, 'windll', types.SimpleNamespace(comdlg32=fake), create=True):
            self.assertIsNone(plugin._open_file('Import DXF', PARTS, 'dxf'))
            self.assertEqual(seen['size'], expected)
            self.assertTrue(seen['flags'] & plugin.OFN_FILEMUSTEXIST)
            self.assertIsNone(plugin._save_file('Save', PARTS, 'dxf', 'a.dxf'))
            self.assertTrue(seen['flags'] & plugin.OFN_OVERWRITEPROMPT)


class ConfigPathTests(unittest.TestCase):
    def test_orca_data_directory_per_platform(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with patch.object(plugin.Path, 'home', return_value=home):
                with patch.object(plugin.sys, 'platform', 'darwin'), patch.object(plugin, 'os', posix_os()):
                    self.assertEqual(plugin._default_orca_machine_base(),
                                     home / 'Library/Application Support/OrcaSlicer/user/default/machine/base')
                with patch.object(plugin.sys, 'platform', 'linux'), patch.object(plugin, 'os', posix_os()):
                    plugin.os.environ = {}
                    self.assertEqual(plugin._default_orca_machine_base(),
                                     home / '.config/OrcaSlicer/user/default/machine/base')
                    flatpak = home / '.var/app/io.github.softfever.OrcaSlicer/config/OrcaSlicer/user/default'
                    flatpak.mkdir(parents=True)
                    self.assertEqual(plugin._default_orca_machine_base(), flatpak / 'machine/base')
                    plugin.os.environ = {'XDG_CONFIG_HOME': str(home / 'xdg')}
                    (home / 'xdg/OrcaSlicer/user/default').mkdir(parents=True)
                    self.assertEqual(plugin._default_orca_machine_base(),
                                     home / 'xdg/OrcaSlicer/user/default/machine/base')

    def test_machine_profile_is_saved_on_non_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with patch.object(plugin.Path, 'home', return_value=home), \
                    patch.object(plugin.sys, 'platform', 'linux'), patch.object(plugin, 'os', posix_os()):
                plugin.os.environ = {}
                saved = plugin._save_laser_libraries({'a': {'name': 'A', 'techPresets': []}})
                self.assertTrue(Path(saved).is_file())
                self.assertIn('.config', saved)
                profile = plugin._save_laserca_profile({'name': 'My Printer'}, {'bedWidth': 300})
                self.assertEqual(plugin._load_laserca_profile({'name': 'My Printer'}), {'bedWidth': 300})
                self.assertTrue(Path(profile).is_file())


class PageHandlerTests(unittest.TestCase):
    def setUp(self):
        self.page = plugin.LaserPage()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def wait_for(self, command):
        deadline = time.time() + 5
        while time.time() < deadline:
            hits = [m for m in self.page.posted if m['command'] == command]
            if hits:
                return hits[-1]
            time.sleep(0.01)
        self.fail(f'{command} was not posted: {self.page.posted}')

    def test_text_preview_answers_with_its_number(self):
        segs = [[0.0, 0.0, 5.0, 0.0], [5.0, 0.0, 5.0, 10.0]]
        with patch.object(plugin, '_windows_text_outline', return_value=segs) as outline:
            self.page.on_message({'command': 'text_preview', 'seq': 7, 'text': 'Ab', 'font': 'DejaVu Sans', 'heightMm': 12, 'sample': False})
            msg = self.wait_for('text_preview_result')
        outline.assert_called_once_with('Ab', 'DejaVu Sans', 12)
        self.assertEqual((msg['ok'], msg['seq'], msg['sample'], msg['segments']), (True, 7, False, segs))
        failure = RuntimeError('The selected text produced no outline geometry.')
        with patch.object(plugin, '_windows_text_outline', side_effect=failure):
            self.page.on_message({'command': 'text_preview', 'seq': 8, 'text': '?', 'font': 'X', 'sample': True})
            deadline = time.time() + 5
            while time.time() < deadline and self.wait_for('text_preview_result')['seq'] != 8:
                time.sleep(0.01)
        msg = self.wait_for('text_preview_result')
        self.assertEqual((msg['ok'], msg['seq'], msg['sample'], msg['segments']), (False, 8, True, []))
        self.assertEqual(msg['message'], str(failure))

    def test_open_dxf_delivers_file_without_blocking_caller(self):
        dxf = self.dir / 'part.dxf'
        dxf.write_bytes(b'0\nEOF\n')
        entered, release = threading.Event(), threading.Event()

        def slow_dialog(title, parts, ext=''):
            entered.set()
            release.wait(5)
            return str(dxf)

        with patch.object(plugin, 'os', posix_os()), patch.object(plugin, '_open_file', slow_dialog):
            started = time.time()
            self.page.on_message({'command': 'open_dxf'})
            self.assertLess(time.time() - started, 1.0)
            self.assertTrue(entered.wait(2))
            self.page.on_message({'command': 'open_dxf'})
            release.set()
            message = self.wait_for('file_dxf')
        self.assertEqual(message['name'], 'part.dxf')
        self.assertEqual(message['text'], '0\nEOF\n')
        self.assertEqual(len([m for m in self.page.posted if m['command'] == 'file_dxf']), 1)

    def test_linux_open_and_save_request_path_dialog_without_message(self):
        with patch.object(plugin.sys, 'platform', 'linux'), patch.object(plugin, 'os', posix_os()), \
                patch.object(plugin, '_user_dialog_dir', return_value=self.dir):
            self.page.on_message({'command': 'open_gcode'})
            message = self.wait_for('open_path_needed')
            self.assertEqual((message['kind'], message['message']), ('gcode', ''))
            self.page.on_message({'command': 'save_gcode', 'text': 'M5\n', 'suggested': 'laser_job.gcode'})
            message = self.wait_for('save_path_needed')
        self.assertEqual((message['message'], message['suggested']), ('', str(self.dir / 'laser_job.gcode')))

    def test_save_gcode_through_dialog_and_fallback(self):
        target = self.dir / 'job'
        with patch.object(plugin, 'os', posix_os()), patch.object(plugin, '_save_file', lambda *a: str(target)):
            self.page.on_message({'command': 'save_gcode', 'text': 'G1 X1\n', 'suggested': 'laser_job.gcode'})
            message = self.wait_for('file_saved')
        self.assertEqual(Path(message['path']).read_text(encoding='utf-8'), 'G1 X1\n')
        self.assertTrue(message['path'].endswith('.gcode'))

        def unavailable(*args):
            raise RuntimeError('dialog failed')

        self.page.posted.clear()
        with patch.object(plugin, 'os', posix_os()), patch.object(plugin, '_save_file', unavailable), \
                patch.object(plugin, '_user_dialog_dir', return_value=self.dir):
            self.page.on_message({'command': 'save_project', 'text': '{}', 'suggested': 'p.laserca.json'})
            message = self.wait_for('save_path_needed')
        self.assertEqual(message['suggested'], str(self.dir / 'p.laserca.json'))

    def test_path_commands_resolve_relative_paths_into_user_folder(self):
        (self.dir / 'rel.dxf').write_text('0\nEOF\n', encoding='utf-8')
        with patch.object(plugin, '_user_dialog_dir', return_value=self.dir):
            self.page.on_message({'command': 'open_dxf_path', 'path': 'rel.dxf'})
            self.assertEqual(self.page.posted[-1]['name'], 'rel.dxf')
            self.page.on_message({'command': 'save_gcode_to_path', 'path': 'out', 'text': 'M5\n'})
        self.assertEqual((self.dir / 'out.gcode').read_text(encoding='utf-8'), 'M5\n')

    def test_import_recognises_dxf_svg_and_gerber(self):
        files = {
            'part.dxf': ('0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n', 'file_dxf'),
            'top.GTL': ('%FSLAX46Y46*%\n%MOMM*%\nM02*\n', 'file_gerber'),
            'drawing.txt': ('  0\nSECTION\n  2\nHEADER\n0\nEOF\n', 'file_dxf'),
            'logo.svg': ('<svg xmlns="http://www.w3.org/2000/svg"/>', 'file_svg'),
            'export.xml': ('<?xml version="1.0"?>\n<svg width="1mm"></svg>', 'file_svg'),
            'mask.out': ('G04 mask*\n%FSLAX46Y46*%\n%ADD10C,1*%\nD10*\nX0Y0D03*\nM02*\n', 'file_gerber'),
        }
        for name, (text, command) in files.items():
            (self.dir / name).write_text(text, encoding='utf-8')
            self.page.on_message({'command': 'open_import_path', 'path': str(self.dir / name)})
            self.assertEqual((self.page.posted[-1]['command'], self.page.posted[-1]['name']), (command, name))
        (self.dir / 'notes.txt').write_text('hello\n', encoding='utf-8')
        self.page.on_message({'command': 'open_import_path', 'path': str(self.dir / 'notes.txt')})
        self.assertEqual(self.page.posted[-1]['command'], 'error')
        self.assertIn('not a DXF or SVG drawing, a Gerber file, a Ruida job (.rd) or a picture', self.page.posted[-1]['message'])

    def test_import_delivers_pictures(self):
        png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgAB4iG8MwAAAABJRU5ErkJggg==')
        for name, mime in (('photo.PNG', 'image/png'), ('scan.jpeg', 'image/jpeg'), ('logo.webp', 'image/webp')):
            (self.dir / name).write_bytes(png)
            self.page.on_message({'command': 'open_import_path', 'path': str(self.dir / name)})
            posted = self.page.posted[-1]
            self.assertEqual((posted['command'], posted['name'], posted['path'], posted['mime']),
                             ('file_image', name, str(self.dir / name), mime))
            self.assertEqual(base64.b64decode(posted['data']), png)

    def test_import_dialog_offers_all_supported_files_first(self):
        seen = []
        with patch.object(plugin, 'os', posix_os()), \
                patch.object(plugin, '_open_file', lambda title, parts, ext='': seen.append(parts)):
            self.page.on_message({'command': 'open_import'})
            deadline = time.time() + 5
            while not seen and time.time() < deadline:
                time.sleep(0.01)
        label, patterns = seen[0][0]
        self.assertEqual(label, 'All supported files')
        self.assertIn('*.dxf', patterns.split(';'))
        self.assertIn('*.gbr', patterns.split(';'))
        self.assertIn('*.rd', patterns.split(';'))
        self.assertIn(('Ruida job (*.rd)', '*.rd'), seen[0])
        self.assertIn('*.png', patterns.split(';'))
        self.assertIn(('Picture (*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp)', '*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp'), seen[0])
        self.assertEqual(seen[0][-1], ('All files', '*.*'))

    def test_cp1250_dxf_is_decoded(self):
        dxf = self.dir / 'cz.dxf'
        dxf.write_bytes('0\nSECTION\n8\nŘezání\n'.encode('cp1250'))
        self.page.on_message({'command': 'open_dxf_path', 'path': str(dxf)})
        self.assertIn('Řezání', self.page.posted[-1]['text'])

    def test_version_matches_version_txt(self):
        version = (MODULE.parents[2] / 'VERSION.txt').read_text(encoding='utf-8').strip()
        self.assertEqual(plugin.LASERCA_VERSION, version)
        self.page.on_message({'command': 'init'})
        init = [m for m in self.page.posted if m['command'] == 'init'][-1]
        self.assertEqual(init['version'], version)

    def test_init_reports_picker_capability(self):
        with patch.object(plugin, '_native_picker_available', return_value=False):
            self.page.on_message({'command': 'init'})
        init = [m for m in self.page.posted if m['command'] == 'init'][-1]
        self.assertIs(init['nativePicker'], False)


    def test_existing_file_is_replaced_only_after_a_question(self):
        target = self.dir / 'job.gcode'
        target.write_text('old', encoding='utf-8')
        for kind, command, name in (('gcode', 'save_gcode_to_path', 'job.gcode'),
                                    ('project', 'save_project_to_path', 'job.gcode'),
                                    ('rd', 'save_rd_to_path', 'job.gcode')):
            with self.subTest(kind=kind), patch.object(plugin, '_ruida_file_bytes', return_value=b'new'):
                message = {'command': command, 'path': str(self.dir / name), 'text': 'new'}
                self.page.on_message(message)
                self.assertEqual(self.page.posted[-1], {'command': 'save_exists', 'kind': kind, 'path': str(target)})
                self.assertEqual(target.read_text(encoding='utf-8'), 'old')
                self.page.on_message({**message, 'overwrite': True})
                self.assertEqual(self.page.posted[-1]['command'], 'file_saved')
                self.assertEqual(target.read_text(encoding='utf-8'), 'new')
                target.write_text('old', encoding='utf-8')

    def test_binary_dxf_from_the_web_view_is_decoded(self):
        data = plugin.BINARY_DXF_SENTINEL + b'\x00SECTION\x00\x02ENTITIES\x00\x00EOF\x00'
        self.page.on_message({'command': 'open_binary_dxf', 'name': 'b.dxf', 'data': base64.b64encode(data).decode()})
        self.assertEqual(self.page.posted[-1], {'command': 'file_dxf', 'name': 'b.dxf', 'path': '',
                                                'text': '0\nSECTION\n2\nENTITIES\n0\nEOF\n'})

    def test_failed_automatic_save_is_reported_once(self):
        message = {'command': 'save_machine_settings', 'machineSettings': {}, 'laserModuleLibraries': {}}
        with patch.object(plugin, '_save_laser_libraries', side_effect=PermissionError('denied')):
            for explicit in (False, False, True):
                self.page.on_message({**message, 'explicit': explicit})
        self.assertEqual([(m['command'], m['ok']) for m in self.page.posted], [('machine_settings_saved', False)] * 2)

    def test_linux_download_folder_can_have_a_translated_name(self):
        (self.dir / 'Stažené').mkdir()
        (self.dir / '.config').mkdir()
        (self.dir / '.config' / 'user-dirs.dirs').write_text('# x\nXDG_DESKTOP_DIR="$HOME/Plocha"\n'
                                                             'XDG_DOWNLOAD_DIR="$HOME/Stažené"\n', encoding='utf-8')
        with patch.object(plugin, 'os', posix_os()), patch.object(plugin.sys, 'platform', 'linux'), \
                patch.object(plugin.Path, 'home', return_value=self.dir):
            self.assertEqual(plugin._user_dialog_dir(), self.dir / 'Stažené')


def printer(name='CO2', start='zero', **orca):
    return {'name': name, 'label': name, 'bedWidth': 300, **orca, 'lasercaFile': name + '.json',
            'lasercaSettings': {'activeLaserModuleId': 'laser 1', 'laserModules': [
                {'id': 'laser 1', 'name': 'Laser 1', 'libraryKey': 'laser 1', 'settings': {'startFrom': start}}]}}


class PrinterRefreshTests(unittest.TestCase):
    """Linux sends a focus event after every drop-down, and the page then asks for the printers again."""

    def refresh(self, *refreshes, connected=False):
        state = {'printers': [printer(), printer('Other')], 'activePrinterName': 'CO2', 'connected': connected,
                 'laserModuleLibraries': {'laser 1': {'key': 'laser 1', 'name': 'Laser 1', 'techPresets': []}},
                 'machineSettings': {'CO2': printer(start='current')['lasercaSettings'],
                                     'Other': printer('Other')['lasercaSettings']}}
        out = page_call(call='refresh', state=state, refreshes=refreshes)
        return out['log'], out['state']

    def start_from(self, state, name='CO2'):
        return state['machineSettings'][name]['laserModules'][0]['settings']['startFrom']

    def test_refresh_keeps_unsaved_settings_and_the_job(self):
        log, state = self.refresh([[printer(), printer('Other')], 'CO2'])
        self.assertEqual(log, [])
        self.assertEqual(self.start_from(state), 'current')

    def test_changed_bed_is_applied_and_settings_stay(self):
        log, state = self.refresh([[printer(bedWidth=320), printer('Other')], 'CO2'])
        self.assertEqual(log, ['snapshot', 'apply'])
        self.assertEqual(self.start_from(state), 'current')

    def test_other_printer_is_selected(self):
        log, state = self.refresh([[printer(), printer('Other')], 'Other'], connected=True)
        self.assertEqual(log, ['snapshot', 'post disconnect', 'apply', 'save true'])
        self.assertEqual(state['activePrinterName'], 'Other')
        self.assertEqual(self.start_from(state), 'current')

    def test_new_printer_takes_its_saved_settings(self):
        _log, state = self.refresh([[printer(), printer('New', start='current')], 'CO2'])
        self.assertEqual(self.start_from(state, 'New'), 'current')

    def test_empty_list_changes_nothing(self):
        log, state = self.refresh([[], ''], [None, 'CO2'])
        self.assertEqual((log, len(state['printers'])), ([], 2))

    def test_unknown_printer_is_looked_up_once(self):
        state = {'printers': [printer()], 'activePrinterName': 'CO2', 'machineSettings': {}}
        out = page_call(call='select', state=state, names=['Unknown', 'Unknown', 'CO2', 'Unknown'])
        self.assertEqual(out['log'], ['post printers', 'post printers'])


class WebViewTests(unittest.TestCase):
    def test_binary_dxf_is_recognised(self):
        data = plugin.BINARY_DXF_SENTINEL + bytes(range(256)) * 300
        out = page_call(call='binary', data=base64.b64encode(data).decode())
        self.assertEqual(out, {'binary': True, 'base64': base64.b64encode(data).decode()})
        self.assertFalse(page_call(call='binary', data=base64.b64encode(b'0\nSECTION\n' * 9).decode())['binary'])

    def test_wheel_zoom(self):
        notch_in, notch_out, line, touchpad, sideways = page_call(call='wheel', events=[
            {'deltaY': -100, 'deltaMode': 0}, {'deltaY': 120, 'deltaMode': 0}, {'deltaY': -3, 'deltaMode': 1},
            {'deltaY': -4, 'deltaMode': 0}, {'deltaY': 0, 'deltaMode': 0}])
        self.assertAlmostEqual(notch_in, 1.12)
        self.assertAlmostEqual(notch_out, 1 / 1.12)
        self.assertAlmostEqual(line, 1.12)
        self.assertTrue(1 < touchpad < 1.02)
        self.assertEqual(sideways, 1)


class FontOutlineTests(unittest.TestCase):
    CANDIDATES = (
        r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\cambria.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/TTF/DejaVuSans.ttf',
        '/System/Library/Fonts/Supplemental/Arial.ttf', '/System/Library/Fonts/Helvetica.ttc',
    )

    def test_fonttools_outline_is_flattened_and_scaled(self):
        try:
            import fontTools  # noqa: F401
        except ImportError:
            self.skipTest('fonttools is not installed')
        fonts = [p for p in self.CANDIDATES if Path(p).is_file()]
        if not fonts:
            self.skipTest('no system font found')
        for path in fonts:
            with self.subTest(font=path), patch.object(plugin, 'os', posix_os()), \
                    patch.object(plugin, '_find_font_path', return_value=(path, 0)):
                plugin._open_font.cache_clear()
                segments = plugin._windows_text_outline('Og8\nLaserca', 'any', 12.0)
                self.assertGreater(len(segments), 80)
                ys = [v for s in segments for v in (s[1], s[3])]
                self.assertAlmostEqual(min(ys), 0.0, places=4)
                self.assertAlmostEqual(max(ys), 12.0, places=4)
                joined = sum(1 for a, b in zip(segments, segments[1:])
                             if abs(a[2] - b[0]) < 1e-5 and abs(a[3] - b[1]) < 1e-5)
                self.assertGreater(joined, len(segments) * 0.8)

    def test_font_lookup_prefers_the_regular_style(self):
        names = ('NotoSans-Bold', 'NotoSans-Regular', 'NotoSans-Thin', 'NotoSansMono-Regular', 'Ubuntu-B', 'Ubuntu-R',
                 'Inter-Italic[wght]', 'Inter[opsz,wght]', 'Roboto-Bold', 'Roboto-VariableFont_wdth,wght', 'Arial Bold', 'Arial')
        files = tuple(f'/fonts/{name}.ttf' for name in names)
        for family, expected in (('Noto Sans', 'NotoSans-Regular'), ('Ubuntu', 'Ubuntu-R'), ('Inter', 'Inter[opsz,wght]'),
                                 ('Roboto', 'Roboto-VariableFont_wdth,wght'), ('Arial', 'Arial')):
            plugin._find_font_path.cache_clear()
            with self.subTest(family=family), patch.object(plugin, '_font_files', return_value=files):
                self.assertEqual(Path(plugin._find_font_path(family)[0]).stem, expected)
        plugin._find_font_path.cache_clear()

    def test_font_lookup_uses_files_only(self):
        plugin._font_files.cache_clear()
        plugin._find_font_path.cache_clear()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'sub').mkdir()
            regular = Path(tmp) / 'sub' / 'DejaVuSans.ttf'
            bold = Path(tmp) / 'DejaVuSans-Bold.ttf'
            other = Path(tmp) / 'Other Font.otf'
            for font in (regular, bold, other):
                font.write_bytes(b'x')
            with patch('subprocess.run') as run, \
                    patch.object(plugin, '_font_directories', return_value=[Path(tmp)]):
                families = {plugin._font_family_name(Path(p).stem) for p in plugin._font_files()}
                self.assertEqual({f.replace(' ', '') for f in families}, {'DejaVuSans', 'OtherFont'})
                self.assertEqual(Path(plugin._find_font_path('DejaVu Sans')[0]), regular)
                self.assertEqual(Path(plugin._find_font_path('missing family')[0]).name, 'DejaVuSans.ttf')
                run.assert_not_called()
        plugin._font_files.cache_clear()
        plugin._find_font_path.cache_clear()


class PermissionTests(unittest.TestCase):
    def test_single_request_covers_files_threads_and_devices(self):
        calls = []

        def request_permissions(*, fs_read=None, fs_readwrite=None, network=None, process=None, threading=None):
            calls.append({'fs_read': fs_read, 'fs_readwrite': fs_readwrite, 'threading': threading})

        request_permissions.__doc__ = ('request_permissions(*, fs_read: list[str] = None, fs_readwrite: list[str] = None, '
                                       'network: list[str] = None, process: list[str] = None, threading: bool = False) -> None\n\nText')
        with tempfile.TemporaryDirectory() as tmp, patch.object(plugin.Path, 'home', return_value=Path(tmp)), \
                patch.object(plugin.orca, 'request_permissions', request_permissions, create=True):
            plugin._request_permissions()
            home_tree = str(Path(tmp)) + os.sep + '*'
        self.assertEqual(len(calls), 1)
        self.assertIn(home_tree, calls[0]['fs_read'])
        self.assertIn(home_tree, calls[0]['fs_readwrite'])
        self.assertIs(calls[0]['threading'], True)

    def test_unknown_keywords_are_not_passed_and_missing_api_is_ignored(self):
        calls = []

        def request_permissions(*, fs_read=None):
            calls.append(fs_read)

        request_permissions.__doc__ = 'request_permissions(*, fs_read: list[str] = None) -> None'
        with patch.object(plugin.orca, 'request_permissions', request_permissions, create=True):
            plugin._request_permissions()
        self.assertEqual(len(calls), 1)
        with patch.object(plugin.orca, 'request_permissions', None, create=True):
            plugin._request_permissions()

    def test_linux_request_lists_existing_serial_devices_and_font_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            fonts = Path(tmp) / 'fonts'
            fonts.mkdir()
            shim = posix_os()
            shim.path = types.SimpleNamespace(**vars(os.path))
            shim.path.exists = lambda p: p == '/dev/ttyACM0'
            with patch.object(plugin.Path, 'home', return_value=Path(tmp) / 'home'), \
                    patch.object(plugin, 'os', shim), patch.object(plugin, '_font_directories', return_value=[fonts]):
                wanted = plugin._permission_request()
        self.assertIn(str(fonts) + os.sep + '*', wanted['fs_read'])
        self.assertIn('/dev/ttyACM0', wanted['fs_readwrite'])
        self.assertNotIn('/dev/ttyUSB0', wanted['fs_readwrite'])


    def test_macos_request_covers_the_port_listing(self):
        with patch.object(plugin, 'os', posix_os()), patch.object(plugin.sys, 'platform', 'darwin'):
            wanted = plugin._permission_request()
        self.assertIn(str(Path('/dev')) + os.sep + '*', wanted['fs_read'])
        self.assertNotIn(str(Path('/dev')) + os.sep + '*', wanted['fs_readwrite'])


class FileWriteTests(unittest.TestCase):
    def test_json_is_written_in_place_without_temporary_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'Laserca' / 'machine.json'
            with patch.object(plugin.os, 'replace', side_effect=AssertionError('rename is denied by the host')), \
                    patch.object(plugin.os, 'remove', side_effect=AssertionError('delete asks every time')):
                plugin._write_json_file(target, {'a': 1})
                plugin._write_json_file(target, {'a': 2})
            self.assertEqual(plugin.json.loads(target.read_text(encoding='utf-8')), {'a': 2})
            self.assertEqual([p.name for p in target.parent.iterdir()], ['machine.json'])

    def test_codecs_are_resolved_at_load(self):
        for name in ('utf_8_sig', 'cp1250', 'cp1252', 'idna'):
            self.assertIn('encodings.' + name, sys.modules)
        if plugin.TTFont is not None:
            for table in ('_c_m_a_p', '_g_l_y_f', '_h_m_t_x', '_p_o_s_t', 'C_F_F_'):
                self.assertIn('fontTools.ttLib.tables.' + table, sys.modules)


class SerialTests(unittest.TestCase):
    @unittest.skipIf(os.name == 'nt', 'POSIX pseudo-terminals are not available on Windows')
    def test_posix_serial_round_trip(self):
        import pty
        master, slave = pty.openpty()
        port = plugin.PosixSerial(os.ttyname(slave), 115200)
        port.open()
        try:
            port.write_line('M115')
            time.sleep(0.1)
            self.assertEqual(os.read(master, 64).replace(b'\r\n', b'\n'), b'M115\n')
            os.write(master, b'ok\n')
            data = b''
            for _ in range(20):
                data += port.read()
                if b'ok' in data:
                    break
            self.assertIn(b'ok', data)
        finally:
            port.close()
            os.close(master)
            os.close(slave)

    def fake_posix(self, **os_calls):
        shim = posix_os()
        shim.__dict__.update(O_RDWR=2, O_NOCTTY=0, O_NONBLOCK=0, open=lambda *a: 7, close=lambda fd: None)
        shim.__dict__.update(os_calls)
        names = dict.fromkeys(('IGNPAR', 'PARENB', 'CSTOPB', 'CSIZE', 'CS8', 'CLOCAL', 'CREAD', 'VMIN', 'VTIME', 'TCSANOW', 'TCIOFLUSH'), 0)
        termios = types.SimpleNamespace(**names, B115200=4098, B38400=15, CBAUD=0o10017, calls=[],
                                        tcgetattr=lambda fd: [0, 0, 0, 0, 0, 0, [0] * 32], tcflush=lambda fd, q: None)
        termios.tcsetattr = lambda fd, when, attr: termios.calls.append(attr[4])
        fcntl = types.SimpleNamespace(calls=[])
        fcntl.ioctl = lambda fd, request, buf: fcntl.calls.append((request, bytes(buf)))
        return termios, fcntl, (patch.object(plugin, 'os', shim), patch.object(plugin, 'termios', termios),
                                patch.object(plugin, 'fcntl', fcntl), patch.object(plugin.select, 'select', lambda r, w, x, t: (r, w, x)))

    def open_fake(self, baud, system, **os_calls):
        termios, fcntl, patches = self.fake_posix(**os_calls)
        for item in (*patches, patch.object(plugin.sys, 'platform', system)):
            item.start()
            self.addCleanup(item.stop)
        port = plugin.PosixSerial('/dev/ttyUSB0', baud)
        port.open()
        return port, termios, fcntl

    def test_posix_baud_rates(self):
        _port, termios, fcntl = self.open_fake(115200, 'linux')
        self.assertEqual((termios.calls, fcntl.calls), ([4098], []))
        _port, termios, fcntl = self.open_fake(250000, 'linux')
        self.assertEqual([request for request, _ in fcntl.calls], [0x802C542A, 0x402C542B])
        values = plugin.struct.unpack('11i', fcntl.calls[1][1][:44])
        self.assertEqual((values[2], values[9], values[10]), (0o10000, 250000, 250000))
        _port, _termios, fcntl = self.open_fake(250000, 'darwin')
        self.assertEqual(fcntl.calls, [(0x80045402, plugin.struct.pack('i', 250000))])

    def test_unplugged_posix_port_raises_instead_of_spinning(self):
        port, _termios, _fcntl = self.open_fake(115200, 'linux', read=lambda fd, size: b'')
        with self.assertRaisesRegex(OSError, 'disconnected'):
            port.read()

    def test_lost_connection_is_shown_as_disconnected(self):
        def read(_size):
            raise OSError('/dev/ttyUSB0 was disconnected')
        page = plugin.LaserPage()
        page._serial = types.SimpleNamespace(is_open=True, read=read, close=lambda: None)
        page._start_reader()
        page._reader_thread.join(5)
        self.assertIsNone(page._serial)
        self.assertEqual([(m['command'], m.get('connected')) for m in page.posted],
                         [('serial_rx', None), ('serial_status', False)])

    def test_port_listing_does_not_fail(self):
        self.assertIsInstance(plugin._list_ports(), list)


if __name__ == '__main__':
    unittest.main(verbosity=2)
