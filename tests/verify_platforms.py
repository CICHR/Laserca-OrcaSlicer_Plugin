"""Platform behaviour of plugin.py, checked on any host OS without OrcaSlicer or a display.

Run: python tests/verify_platforms.py
"""
from __future__ import annotations

import ctypes
import importlib.util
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

    def test_cp1250_dxf_is_decoded(self):
        dxf = self.dir / 'cz.dxf'
        dxf.write_bytes('0\nSECTION\n8\nŘezání\n'.encode('cp1250'))
        self.page.on_message({'command': 'open_dxf_path', 'path': str(dxf)})
        self.assertIn('Řezání', self.page.posted[-1]['text'])

    def test_init_reports_picker_capability(self):
        with patch.object(plugin, '_native_picker_available', return_value=False):
            self.page.on_message({'command': 'init'})
        init = [m for m in self.page.posted if m['command'] == 'init'][-1]
        self.assertIs(init['nativePicker'], False)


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
        for name in ('utf_8_sig', 'cp1250', 'cp1252'):
            self.assertTrue(plugin.codecs.lookup(name))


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

    def test_port_listing_does_not_fail(self):
        self.assertIsInstance(plugin._list_ports(), list)


if __name__ == '__main__':
    unittest.main(verbosity=2)
