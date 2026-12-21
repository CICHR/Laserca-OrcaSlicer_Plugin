"""Ruida RD job encoding and UDP transfer of plugin.py, checked against a fake controller on localhost.

Run: python tests/verify_ruida.py
No laser hardware is needed; this does not prove compatibility with a real Ruida controller.
"""
from __future__ import annotations

import base64
import importlib.util
import math
import re
import socket
import struct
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
spec = importlib.util.spec_from_file_location('laserca_plugin_ruida_test', str(MODULE))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)

BED = {'minX': 0, 'minY': 0, 'maxX': 600, 'maxY': 400}
GCODE = '''; Laserca test job
G21
G90
M3 S0
G0 X10 Y10
G1 X20 Y10 S127.5 F600 ; half power, 10 mm/s
G1 X20 Y20
G1 X10 Y20 S255 F1200
M5
G0 X0 Y0
'''


def reference_swizzle(b, magic):
    """Byte scrambling as documented by MeerK40t and kkaempf/ruida."""
    b ^= (b >> 7) & 0xFF
    b ^= (b << 7) & 0xFF
    b ^= (b >> 7) & 0xFF
    b ^= magic
    return (b + 1) & 0xFF


def decode32(data):
    return sum((byte & 0x7F) << (7 * (4 - i)) for i, byte in enumerate(data[:5]))


def free_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class FakeController:
    """Answers like a Ruida controller: checks the packet checksum and replies with a scrambled ACK."""

    def __init__(self, magic=0x88, nak_first_data=False, silent=False):
        self.magic = magic
        self.nak_first_data = nak_first_data
        self.silent = silent
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.settimeout(0.1)
        self.port = self.sock.getsockname()[1]
        self.payloads, self.sizes, self.bad_checksums = [], [], 0
        self.memory = {}
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def reply(self, value, address):
        self.sock.sendto(bytes([reference_swizzle(value, self.magic)]), address)

    def run(self):
        nak_pending = self.nak_first_data
        while not self.stop.is_set():
            try:
                packet, address = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            body = packet[2:]
            if struct.unpack('>H', packet[:2])[0] != sum(body) & 0xFFFF:
                self.bad_checksums += 1
                self.reply(plugin.RUIDA_NAK, address)
                continue
            payload = plugin._ruida_unswizzle(body, self.magic)
            if self.silent:
                continue
            if payload != bytes([plugin.RUIDA_ENQ]) and nak_pending:
                nak_pending = False
                self.reply(plugin.RUIDA_NAK, address)
                continue
            self.payloads.append(payload)
            self.sizes.append(len(body))
            self.reply(plugin.RUIDA_ACK, address)
            if payload[:2] == b'\xDA\x00' and len(payload) == 4:
                value = self.memory.get(payload[2:4], 0)
                self.sock.sendto(plugin._ruida_swizzle(b'\xDA\x01' + payload[2:4] + plugin._rd32(value), self.magic),
                                 address)

    def close(self):
        self.stop.set()
        self.thread.join(2)
        self.sock.close()


class EncodingTests(unittest.TestCase):
    def test_swizzle_matches_reference_and_round_trips(self):
        self.assertEqual(plugin._ruida_swizzle_byte(0x00, 0x88), 0x89)
        data = bytes(range(256))
        for magic in plugin.RUIDA_MAGICS:
            scrambled = plugin._ruida_swizzle(data, magic)
            self.assertEqual(scrambled, bytes(reference_swizzle(b, magic) for b in data))
            self.assertEqual(len(set(scrambled)), 256)
            self.assertEqual(plugin._ruida_unswizzle(scrambled, magic), data)

    def test_value_encodings(self):
        self.assertEqual(plugin._rd32(123456), bytes.fromhex('0000074440'))
        self.assertEqual(decode32(plugin._rd32(590000)), 590000)
        self.assertEqual(plugin._rd_power(50), bytes.fromhex('4000'))
        self.assertEqual(plugin._rd_power(100), bytes.fromhex('7f7f'))
        self.assertEqual(plugin._rd_power(150), bytes.fromhex('7f7f'))
        self.assertEqual(plugin._rd_speed(100), bytes.fromhex('0000060d20'))
        self.assertTrue(all(b < 0x80 for b in plugin._rd14(-3328) + plugin._rd32(-1)))

    def test_scramble_key_validation(self):
        self.assertEqual(plugin._ruida_magic(None), 0x88)
        self.assertEqual(plugin._ruida_magic('0x11'), 0x11)
        self.assertEqual(plugin._ruida_magic(56), 0x38)
        with self.assertRaises(plugin.RuidaError):
            plugin._ruida_magic(0x42)


class GcodeConversionTests(unittest.TestCase):
    def test_moves_speed_and_power(self):
        moves = plugin._gcode_moves(GCODE, 255)
        self.assertEqual(moves[0][:3], (False, 10.0, 10.0))
        cut, x, y, speed, power = moves[1]
        self.assertEqual((cut, x, y), (True, 20.0, 10.0))
        self.assertAlmostEqual(speed, 10.0)
        self.assertAlmostEqual(power, 50.0)
        self.assertEqual(moves[3][1:], (10.0, 20.0, 20.0, 100.0))
        self.assertEqual(moves[-1][:3], (False, 0.0, 0.0))

    def test_parameter_lines_are_not_moves(self):
        text = 'M201 X1000 Y1000\nG28 X Y\nG92 X0 Y0\nM203 X100 Y100\nG0 X5 Y6\n'
        self.assertEqual([m[1:3] for m in plugin._gcode_moves(text, 255)], [(5.0, 6.0)])

    def test_inches_and_comments(self):
        moves = plugin._gcode_moves('G20 (inch)\nG0 X1 Y2 ; move\n', 255)
        self.assertEqual(moves, [(False, 25.4, 50.8, 1000 / 60, 0.0)])

    def test_relative_coordinates_are_rejected(self):
        with self.assertRaisesRegex(plugin.RuidaError, 'Start from'):
            plugin._gcode_moves('G91\nG1 X5 Y5\n', 255)

    def test_arcs_are_flattened(self):
        moves = plugin._gcode_moves('G0 X10 Y0\nM3 S255\nG3 X0 Y10 I-10 J0 F600\n', 255)
        arc = moves[1:]
        self.assertGreater(len(arc), 10)
        self.assertTrue(all(m[0] for m in arc))
        self.assertLess(max(abs(math.hypot(m[1], m[2]) - 10) for m in arc), 1e-9)
        self.assertEqual(arc[-1][1:3], (0.0, 10.0))
        with self.assertRaisesRegex(plugin.RuidaError, 'I/J'):
            plugin._gcode_moves('G0 X10 Y0\nG2 X0 Y10 R10\n', 255)


class JobTests(unittest.TestCase):
    def job(self, corner='top-right', text=GCODE):
        return plugin._ruida_job_from_gcode(text, {'bounds': BED, 'sMax': 255, 'homeCorner': corner})

    def motion(self, job):
        """Controller positions of the moves for a head at the home corner (the default of _ruida_job_from_gcode)."""
        return [(c[0], plugin._rd_value(c[1:6]), plugin._rd_value(c[6:11])) for c in job.commands if c[0] in (0x88, 0xA8)]

    def test_structure_and_file_sum(self):
        job = self.job()
        commands = job.commands
        # A current-position job with no motion in front of it: job 0,0 is the head.
        self.assertEqual(commands[:2], [b'\xD8\x12', b'\xF0'])
        self.assertFalse([c for c in commands if c[:1] == b'\xD9'])
        self.assertNotIn(b'\xD8\x10', commands)
        self.assertIn(b'\xD8\x00', commands[:6])
        self.assertEqual((job.low, job.high, job.relative), ((580000, 380000), (590000, 390000), False))
        self.assertIn(b'\xE7\x52\x00' + plugin._rd32(580000) + plugin._rd32(380000), commands)
        self.assertIn(b'\xE7\x03' + plugin._rd32(590000) + plugin._rd32(380000), commands)
        self.assertEqual(commands[-1], b'\xD7')
        self.assertEqual(commands[-2][:2], b'\xE5\x05')
        self.assertEqual(decode32(commands[-2][2:]), sum(sum(c) for c in commands[:-2]) + 0xD7)
        self.assertTrue(all(b < 0x80 for c in commands for b in c[2:] if c[:1] in (b'\x88', b'\xA8')))

    def test_trailing_travel_is_dropped_and_axes_follow_home_corner(self):
        top_right = self.motion(self.job('top-right'))
        self.assertEqual(top_right[0], (0x88, 590000, 390000))
        self.assertEqual(top_right[1], (0xA8, 580000, 390000))
        self.assertEqual(top_right[-1], (0xA8, 590000, 380000))
        self.assertEqual(self.motion(self.job('bottom-left'))[1], (0xA8, 20000, 10000))
        self.assertEqual(self.motion(self.job('top-left'))[1], (0xA8, 20000, 390000))

    def test_travel_before_the_first_cut_is_left_out(self):
        job = self.job(text='G90\nG0 X300 Y300\nG0 X10 Y10\nM3 S255\nG1 X20 Y10 F600\nM5\nG0 X0 Y0\n')
        self.assertEqual((job.low, job.high), ((580000, 390000), (590000, 390000)))
        self.assertEqual(self.motion(job), [(0x88, 590000, 390000), (0xA8, 580000, 390000)])

    def test_positions_are_measured_from_the_head(self):
        job = plugin._ruida_job_from_gcode(GCODE, {'bounds': BED, 'sMax': 255, 'homeCorner': 'top-right'}, (600000, 0))
        self.assertEqual(self.motion(job)[:2], [(0x88, -10000, 390000), (0xA8, -20000, 390000)])

    def test_speed_and_power_changes(self):
        job = self.job().commands
        speeds = [decode32(c[2:]) for c in job if c[:2] == b'\xC9\x02']
        self.assertEqual(speeds, [10000, 20000])
        body = job[job.index(b'\xCA\x03\x01'):]
        self.assertIn(b'\xC6\x02' + plugin._rd_power(100), body)
        self.assertIn(b'\xC6\x01' + plugin._rd_power(100), body)

    def test_invalid_jobs(self):
        with self.assertRaisesRegex(plugin.RuidaError, 'no laser-on'):
            self.job(text='G0 X10 Y10\nM3 S0\nG1 X20 Y20\n')
        with self.assertRaisesRegex(plugin.RuidaError, 'bed size'):
            plugin._ruida_job_from_gcode(GCODE, {'bounds': {}, 'sMax': 255})

    def test_rd_file_is_scrambled_job(self):
        data = plugin._ruida_file_bytes(GCODE, {'bounds': BED, 'sMax': 255, 'magic': 0x38})
        self.assertEqual(plugin._ruida_unswizzle(data, 0x38), b''.join(self.job().commands))

    def test_packets_split_on_command_boundaries(self):
        job = [bytes([0xA8]) + bytes(10)] * 300
        packets = plugin._ruida_packets(job)
        self.assertTrue(all(len(p) <= plugin.RUIDA_PACKET_BYTES for p in packets))
        self.assertTrue(all(len(p) % 11 == 0 for p in packets))
        self.assertEqual(b''.join(packets), b''.join(job))


class UdpTests(unittest.TestCase):
    def setUp(self):
        self.listen = free_udp_port()

    def link(self, fake, magic=0x88):
        return plugin.RuidaLink('127.0.0.1', magic, port=fake.port, listen_port=self.listen)

    def test_job_transfer_with_acknowledgements(self):
        fake = FakeController()
        self.addCleanup(fake.close)
        job = plugin._ruida_job_from_gcode(GCODE * 40, {'bounds': BED, 'sMax': 255}).commands
        progress = []
        with self.link(fake) as link:
            link.send_job(job, lambda i, n: progress.append((i, n)))
        self.assertEqual(fake.payloads[0], bytes([plugin.RUIDA_ENQ]))
        self.assertEqual(b''.join(fake.payloads[1:]), b''.join(job))
        self.assertGreater(len(progress), 1)
        self.assertEqual(progress[-1][0], progress[-1][1])
        self.assertEqual(fake.bad_checksums, 0)
        self.assertTrue(all(size <= plugin.RUIDA_PACKET_BYTES for size in fake.sizes))

    def test_nak_resends_packet(self):
        fake = FakeController(nak_first_data=True)
        self.addCleanup(fake.close)
        with self.link(fake) as link:
            link.handshake()
            link.exchange(b'\xD8\x02')
        self.assertEqual(fake.payloads, [bytes([plugin.RUIDA_ENQ]), b'\xD8\x02'])

    def test_wrong_scramble_key_or_silence_fails(self):
        fake = FakeController(silent=True)
        self.addCleanup(fake.close)
        with patch.object(plugin, 'RUIDA_ACK_WAIT_S', 0.2), self.link(fake) as link:
            started = time.monotonic()
            with self.assertRaisesRegex(plugin.RuidaError, 'No answer'):
                link.handshake()
            self.assertLess(time.monotonic() - started, 3)

    def test_busy_listen_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
            other.bind(('', self.listen))
            with self.assertRaisesRegex(plugin.RuidaError, 'busy'):
                plugin.RuidaLink('127.0.0.1', 0x88, port=50200, listen_port=self.listen)

    def test_host_validation(self):
        self.assertEqual(plugin._ruida_host(' 192.168.1.100 '), '192.168.1.100')
        self.assertEqual(plugin._ruida_host('udp://10.0.0.5:50200'), '10.0.0.5')
        with self.assertRaisesRegex(plugin.RuidaError, 'IP address'):
            plugin._ruida_host('')


class PageCommandTests(unittest.TestCase):
    def setUp(self):
        self.page = plugin.LaserPage()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.ruida = {'bounds': BED, 'sMax': 255, 'homeCorner': 'top-right', 'magic': 136}

    def wait_for(self, command, test=lambda m: True):
        deadline = time.time() + 10
        while time.time() < deadline:
            hits = [m for m in self.page.posted if m['command'] == command and test(m)]
            if hits:
                return hits[-1]
            time.sleep(0.01)
        self.fail(f'{command} was not posted: {self.page.posted}')

    def test_save_rd_to_path(self):
        self.page.on_message({'command': 'save_rd_to_path', 'path': str(self.dir / 'job'), 'gcode': GCODE,
                              'ruida': self.ruida})
        saved = self.wait_for('file_saved')
        self.assertEqual(saved['kind'], 'rd')
        self.assertTrue(saved['path'].endswith('job.rd'))
        data = Path(saved['path']).read_bytes()
        self.assertEqual(plugin._ruida_unswizzle(data, 0x88),
                         b''.join(plugin._ruida_job_from_gcode(GCODE, self.ruida).commands))

    def test_upload_only_and_gcode_commands_are_refused(self):
        base = {'hostType': 'ruida', 'host': '127.0.0.1', 'ruida': self.ruida}
        self.page.on_message({**base, 'command': 'remote_upload_start', 'action': 'upload', 'gcode': GCODE})
        self.assertIn('USB stick', self.page.posted[-1]['message'])
        self.page.on_message({**base, 'command': 'remote_gcode', 'line': 'G28', 'jobControl': ''})
        self.assertIn('do not run G-code', self.page.posted[-1]['message'])
        self.page.on_message({**base, 'command': 'remote_upload_start', 'action': 'upload_start',
                              'gcode': 'G91\nM3 S100\nG1 X5 Y5\n'})
        self.assertIn('Start from', self.page.posted[-1]['message'])

    def test_jog_over_lan(self):
        fake = FakeController()
        fake.memory = {plugin.RUIDA_MEM_X: 590000, plugin.RUIDA_MEM_Y: 390000}
        self.addCleanup(fake.close)
        listen = free_udp_port()
        real = plugin.RuidaLink
        with patch.object(plugin, 'RuidaLink', lambda host, magic: real(host, magic, port=fake.port, listen_port=listen)):
            self.page.on_message({'command': 'ruida_jog', 'connection': 'lan', 'host': '127.0.0.1', 'dx': 0, 'dy': 10,
                                  'speed': 40, 'ruida': self.ruida})
            self.assertIn('Jog to X10.000 Y20.000', self.wait_for('serial_tx')['text'])
        self.assertEqual(fake.payloads[-1], b'\xC9\x02' + plugin._rd_speed(40) + b'\xD9\x10\x00'
                         + plugin._rd32(590000) + plugin._rd32(380000))

    def test_quick_command_over_lan(self):
        fake = FakeController()
        fake.memory = {plugin.RUIDA_MEM_X: 590000, plugin.RUIDA_MEM_Y: 390000}
        self.addCleanup(fake.close)
        listen = free_udp_port()
        real = plugin.RuidaLink
        with patch.object(plugin, 'RuidaLink', lambda host, magic: real(host, magic, port=fake.port, listen_port=listen)), \
                patch.object(plugin, 'RUIDA_SETTLE_S', 0):
            self.page.on_message({'command': 'ruida_gcode', 'connection': 'lan', 'host': '127.0.0.1',
                                  'lines': ['M25', 'G0 X100 Y50 F1200'], 'ruida': {**self.ruida, 'travelSpeed': 40}})
            self.wait_for('serial_tx', lambda m: 'move to X100.000 Y50.000 at 20 mm/s' in m['text'])
        self.assertEqual(self.wait_for('remote_job')['state'], 'paused')
        self.assertIn(b'\xD8\x02', fake.payloads)
        self.assertEqual(fake.payloads[-1], b'\xC9\x02' + plugin._rd_speed(20) + b'\xD9\x10\x00'
                         + plugin._rd32(500000) + plugin._rd32(350000))

    def test_upload_start_and_pause_reach_the_controller(self):
        fake = FakeController()  # reports the head at controller 0,0: the home corner
        self.addCleanup(fake.close)
        listen = free_udp_port()
        real = plugin.RuidaLink
        with patch.object(plugin, 'RuidaLink', lambda host, magic: real(host, magic, port=fake.port, listen_port=listen)):
            base = {'hostType': 'ruida', 'host': '127.0.0.1', 'ruida': self.ruida}
            self.page.on_message({**base, 'command': 'remote_upload_start', 'action': 'upload_start', 'gcode': GCODE})
            self.assertEqual(self.wait_for('remote_job', lambda m: m.get('state') in ('running', 'error'))['state'],
                             'running')
            self.page.on_message({**base, 'command': 'remote_gcode', 'line': 'M25', 'jobControl': 'pause'})
            self.wait_for('remote_job', lambda m: m.get('state') == 'paused')
        # Start from machine 0,0: the head position is read, then the job goes out measured from the head.
        enq = bytes([plugin.RUIDA_ENQ])
        reads = [plugin.RUIDA_STATUS_REQUEST, plugin.RUIDA_GET + plugin.RUIDA_MEM_X, plugin.RUIDA_GET + plugin.RUIDA_MEM_Y]
        self.assertEqual([m for m in self.page.posted if m['command'] == 'error'], [])
        self.assertEqual(fake.payloads[:5], [enq, *reads, enq])
        job = plugin._ruida_job_from_gcode(GCODE, self.ruida, (0, 0)).commands
        self.assertEqual(b''.join(fake.payloads[5:-1]), b''.join(job))
        self.assertEqual(fake.payloads[-1], b'\xD8\x02')
        self.wait_for('serial_tx', lambda m: m['text'] == '[RUIDA] Head at X600.000 Y400.000; the job is measured '
                                                         'from the head, so it lands where the editor shows it')


class FakeSerialPort:
    """Stands in for SerialPort: a Ruida controller on USB that answers the status request only."""
    reply = True
    instances = []
    memory = {}

    def __init__(self, port, baud):
        self.port, self.baud = port, baud
        self.is_open = False
        self.writes, self.pending = [], b''
        self.lock = threading.Lock()
        FakeSerialPort.instances.append(self)

    def open(self):
        self.is_open = True

    def close(self):
        self.is_open = False

    def write_line(self, text):
        self.write_bytes((text + '\n').encode())

    def write_bytes(self, data):
        with self.lock:
            self.writes.append(bytes(data))
            payload = plugin._ruida_unswizzle(data, 0x88)
            if FakeSerialPort.reply and payload[:2] == b'\xDA\x00' and len(payload) == 4:
                value = FakeSerialPort.memory.get(payload[2:4], 0)
                self.pending += plugin._ruida_swizzle(b'\xDA\x01' + payload[2:4] + plugin._rd32(value), 0x88)

    def read(self, size=4096):
        with self.lock:
            data, self.pending = self.pending[:size], self.pending[size:]
        if not data:
            time.sleep(0.01)
        return data

    def payloads(self):
        return [plugin._ruida_unswizzle(w, 0x88) for w in self.writes]


class UsbTests(unittest.TestCase):
    def setUp(self):
        FakeSerialPort.reply = True
        FakeSerialPort.instances.clear()
        FakeSerialPort.memory = {plugin.RUIDA_MEM_STATUS: 0, plugin.RUIDA_MEM_X: 590000, plugin.RUIDA_MEM_Y: 390000}
        self.page = plugin.LaserPage()
        self.ruida = {'bounds': BED, 'sMax': 255, 'homeCorner': 'top-right', 'magic': 136}
        patcher = patch.object(plugin, 'SerialPort', FakeSerialPort)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.page._disconnect, False)

    def wait_for(self, command, test=lambda m: True):
        deadline = time.time() + 10
        while time.time() < deadline:
            hits = [m for m in list(self.page.posted) if m['command'] == command and test(m)]
            if hits:
                return hits[-1]
            time.sleep(0.01)
        self.fail(f'{command} was not posted: {self.page.posted}')

    def connect(self, protocol='ruida'):
        self.page.on_message({'command': 'connect', 'port': 'COM7', 'baud': 115200, 'protocol': protocol,
                              'ruida': self.ruida})
        return FakeSerialPort.instances[-1]

    def test_job_and_controls_over_usb(self):
        port = self.connect()
        self.assertEqual(self.wait_for('serial_status')['message'], 'Ruida: COM7 @ 115200')
        self.wait_for('serial_rx', lambda m: 'answered' in m['text'])
        self.assertEqual(port.payloads()[0], plugin.RUIDA_STATUS_REQUEST)

        self.page.on_message({'command': 'stream_start', 'gcode': GCODE * 30, 'protocol': 'ruida', 'ruida': self.ruida})
        done = self.wait_for('stream_state', lambda m: m['state'] in ('running', 'error'))
        self.assertEqual(done['state'], 'running', done)
        # The head position (controller 590,390 mm) is read first; nothing moves the head before the job.
        self.assertEqual(port.payloads()[1:4], [plugin.RUIDA_STATUS_REQUEST, plugin.RUIDA_GET + plugin.RUIDA_MEM_X,
                                                plugin.RUIDA_GET + plugin.RUIDA_MEM_Y])
        sent = port.payloads()[4:]
        self.assertGreater(len(sent), 1)
        self.assertTrue(all(len(p) <= plugin.RUIDA_PACKET_BYTES for p in sent))
        self.assertEqual(sent[0][:2], b'\xD8\x12')  # no checksum header on USB
        self.assertEqual(b''.join(sent),
                         b''.join(plugin._ruida_job_from_gcode(GCODE * 30, self.ruida, (590000, 390000)).commands))

        for command in ('stream_pause', 'stream_pause', 'stream_stop', 'emergency_stop'):
            self.page.on_message({'command': command})
        self.assertEqual(port.payloads()[-4:], [b'\xD8\x02', b'\xD8\x03', b'\xD8\x01', b'\xD8\x01'])
        self.assertEqual([m['state'] for m in self.page.posted if m['command'] == 'stream_state'][-4:],
                         ['paused', 'running', 'stopped', 'emergency'])

        self.page.on_message({'command': 'serial_send', 'line': 'G28'})
        self.assertIn('do not run G-code', self.page.posted[-1]['message'])

    def test_missing_status_reply_is_reported(self):
        FakeSerialPort.reply = False
        self.connect()
        self.wait_for('serial_rx', lambda m: m.get('error') and 'No status reply' in m['text'])

    def test_controller_type_must_match_the_connection(self):
        self.connect('gcode')
        self.page.on_message({'command': 'stream_start', 'gcode': GCODE, 'protocol': 'ruida', 'ruida': self.ruida})
        self.assertIn('controller type changed', self.page.posted[-1]['message'])

    def manual(self, command, **extra):
        self.page.posted.clear()
        self.page.on_message({'command': command, 'connection': 'usb', 'ruida': self.ruida, **extra})

    def test_jog_position_and_home_over_usb(self):
        port = self.connect()
        self.wait_for('serial_rx')
        # Bed 600 x 400, home top right: controller (590, 390) mm is Laserca X10 Y10.
        self.manual('ruida_position')
        self.assertIn('X10.000 Y10.000', self.wait_for('serial_rx')['text'])

        self.manual('ruida_jog', dx=10, dy=-5, speed=30)
        self.assertIn('Jog to X20.000 Y5.000', self.wait_for('serial_tx')['text'])
        move = port.payloads()[-1]
        self.assertEqual(move, b'\xC9\x02' + plugin._rd_speed(30) + b'\xD9\x10\x00'
                         + plugin._rd32(580000) + plugin._rd32(395000))

        self.manual('ruida_jog', dx=-1000, dy=0, speed=30)  # kept inside the bed
        self.wait_for('serial_tx')
        self.assertEqual(port.payloads()[-1][-10:], plugin._rd32(600000) + plugin._rd32(390000))

        self.manual('ruida_home')
        self.wait_for('serial_tx')
        self.assertEqual(port.payloads()[-1], b'\xD8\x2A')

    def test_jog_is_refused_while_the_machine_is_busy(self):
        port = self.connect()
        self.wait_for('serial_rx')
        FakeSerialPort.memory[plugin.RUIDA_MEM_STATUS] = 0x01000000
        writes = len(port.writes)
        self.manual('ruida_jog', dx=1, dy=0, speed=30)
        self.assertIn('still moving', self.wait_for('error')['message'])
        self.assertTrue(all(p[:2] == b'\xDA\x00' for p in port.payloads()[writes:]))

    def test_jog_needs_a_usb_connection(self):
        self.page.on_message({'command': 'ruida_jog', 'connection': 'usb', 'dx': 1, 'ruida': self.ruida})
        self.assertIn('Connect the Ruida controller first', self.page.posted[-1]['message'])

    def test_preview_lists_the_job_that_is_sent(self):
        self.page.on_message({'command': 'ruida_preview', 'gcode': GCODE, 'ruida': self.ruida})
        lines = self.wait_for('ruida_preview')['lines']
        job = plugin._ruida_job_from_gcode(GCODE, self.ruida).commands
        listed = [bytes.fromhex(line[line.rindex('[') + 1:-1]) for line in lines if line[:6].strip().isdigit()]
        self.assertEqual(listed, job)
        self.assertTrue(any('this listing assumes the head at the home corner' in line for line in lines))
        self.assertTrue(any(line[8:].startswith('Cut to: X') for line in lines))
        self.assertTrue(any('End of file' in line and line.endswith('[D7]') for line in lines))

        self.page.on_message({'command': 'ruida_preview', 'gcode': 'G91\nM3 S10\nG1 X5\n', 'ruida': self.ruida})
        self.assertTrue(self.page.posted[-1]['lines'][0].startswith('; '))

    def test_preview_gives_the_gcode_line_of_each_command(self):
        # The page marks the Ruida line of the preview step, so every move command carries its G-code line.
        self.page.on_message({'command': 'ruida_preview', 'gcode': GCODE, 'ruida': self.ruida})
        sources = self.wait_for('ruida_preview')['sources']
        job = plugin._ruida_job_from_gcode(GCODE, self.ruida).commands
        self.assertEqual(len(sources), len(job))
        moves = [line for command, line in zip(job, sources) if command[0] in (0x88, 0xA8)]
        self.assertEqual(moves, [5, 6, 7, 8])  # the travel to the first cut, then the three cuts
        self.assertTrue(all(line == 0 for command, line in zip(job, sources) if command[0] not in (0x88, 0xA8)))

        arc: list[int] = []
        plugin._ruida_job_from_gcode('G0 X10 Y0\nM3 S255\nG3 X0 Y10 I-10 J0 F600\n', self.ruida, sources=arc)
        self.assertEqual(sorted(set(arc) - {0}), [1, 3])
        self.assertGreater(arc.count(3), 1)  # an arc is sent as many short moves, all from line 3

    def test_job_from_the_current_head_position(self):
        # Laserca G-code for Start from: Current head position, object origin at the head.
        relative = 'G91 ; relative\nG0 X5 Y5\nM4 S128\nG1 X10 F600\nG1 Y10\nM5\nG0 X-15 Y-15\nG90\n'
        options = {**self.ruida, 'startFrom': 'current'}
        job = plugin._ruida_job_from_gcode(relative, options)
        # Home top right: Laserca +X is controller -X and Laserca +Y is controller -Y, so the moves from the head
        # are (-5,-5), (-15,-5), (-15,-15) mm. Job 0,0 is the head; where the head goes after the job is up to
        # the controller (it usually returns to the start).
        self.assertEqual((job.low, job.high, job.relative), ((-15000, -15000), (-5000, -5000), True))
        self.assertEqual(job.commands[:2], [b'\xD8\x12', b'\xF0'])
        self.assertNotIn(b'\xE6\x01', job.commands)
        moves = [(c[0], plugin._rd_value(c[1:6]), plugin._rd_value(c[6:11])) for c in job.commands if c[0] in (0x88, 0xA8)]
        self.assertEqual(moves, [(0x88, -5000, -5000), (0xA8, -15000, -5000), (0xA8, -15000, -15000)])

        port = self.connect()
        self.wait_for('serial_rx')
        self.page.on_message({'command': 'stream_start', 'gcode': relative, 'protocol': 'ruida', 'ruida': options})
        self.assertEqual(self.wait_for('stream_state', lambda m: m['state'] in ('running', 'error'))['state'], 'running')
        self.assertEqual(port.payloads()[1:4], [plugin.RUIDA_STATUS_REQUEST, plugin.RUIDA_GET + plugin.RUIDA_MEM_X,
                                                plugin.RUIDA_GET + plugin.RUIDA_MEM_Y])
        self.assertEqual(b''.join(port.payloads()[4:]), b''.join(job.commands))
        self.assertEqual(self.wait_for('serial_tx')['text'],
                         '[RUIDA] Head at X10.000 Y10.000; the selected job origin is at the head')

    def landed(self, gcode, options, head):
        """Laserca positions the job's moves are cut at, run from a head at controller position head."""
        job = plugin._ruida_job_from_gcode(gcode, options, head)
        plugin._ruida_check_bed(job, options, head)
        return [(c[0], *(round(v, 3) for v in plugin._ruida_laserca_xy(head[0] + plugin._rd_value(c[1:6]),
                                                                       head[1] + plugin._rd_value(c[6:11]), options)))
                for c in job.commands if c[0] in (0x88, 0xA8)]

    def test_selected_job_origin_is_at_the_head(self):
        # A 20 x 10 mm rectangle; the head is at Laserca X300 Y200 on the 600 x 400 bed.
        for corner in plugin.RUIDA_HOME_CORNERS:
            options = {**self.ruida, 'startFrom': 'current', 'homeCorner': corner}
            head = plugin._ruida_move_target(0, 0, 300.0, 200.0, False, options)
            for origin, (ox, oy) in {'center': (10, 5), 'bottom-left': (0, 0), 'top-right': (20, 10),
                                     'bottom-right': (20, 0), 'top-left': (0, 10)}.items():
                with self.subTest(corner=corner, origin=origin):
                    gcode = (f'G91\nG0 X{-ox} Y{-oy}\nM3 S255\nG1 X20 F600\nG1 Y10\nG1 X-20\nG1 Y-10\nM5\n'
                             f'G0 X{ox} Y{oy}\nG90\n')
                    x0, y0 = 300 - ox, 200 - oy
                    wanted = [(0x88, x0, y0), (0xA8, x0 + 20, y0), (0xA8, x0 + 20, y0 + 10), (0xA8, x0, y0 + 10),
                              (0xA8, x0, y0)]
                    self.assertEqual(self.landed(gcode, options, head), [(c, float(x), float(y)) for c, x, y in wanted])

    def test_machine_zero_job_lands_at_its_bed_position_wherever_the_head_is(self):
        wanted = [(0xA8 if cut else 0x88, round(x, 3), round(y, 3)) for cut, x, y, _s, _p in plugin._gcode_moves(GCODE, 255)]
        for corner in plugin.RUIDA_HOME_CORNERS:
            options = {**self.ruida, 'homeCorner': corner}
            for head in ((0, 0), (100000, 50000), (590000, 390000)):
                with self.subTest(corner=corner, head=head):
                    self.assertEqual(self.landed(GCODE, options, head), wanted[:-1])  # trailing travel is left out

    def test_job_outside_the_bed_is_refused(self):
        job = plugin._ruida_job_from_gcode('G90\nG0 X650 Y10\nM3 S100\nG1 X700 Y10 F600\nM5\n', self.ruida)
        with self.assertRaisesRegex(plugin.RuidaError, r'outside the machine bed \(X650.0..700.0 Y10.0..10.0\)'):
            plugin._ruida_check_bed(job, self.ruida, (0, 0))
        options = {**self.ruida, 'startFrom': 'current'}
        job = plugin._ruida_job_from_gcode('G91\nM3 S100\nG1 X20 F600\nM5\nG90\n', options)
        plugin._ruida_check_bed(job, options, (100000, 0))
        with self.assertRaisesRegex(plugin.RuidaError, 'From the current head position.*another job origin'):
            plugin._ruida_check_bed(job, options, (10000, 0))  # the head is 10 mm from the right edge

    def test_job_for_the_head_reads_the_controller_first(self):
        memory = {plugin.RUIDA_MEM_X: 100000, plugin.RUIDA_MEM_Y: 50000}
        asked = []

        def ask(payload):
            asked.append(payload)
            return b'\xDA\x01' + payload[2:4] + plugin._rd32(memory.get(payload[2:4], 0))
        job, head = plugin._ruida_job_for_head(GCODE, self.ruida, ask)
        self.assertEqual(head, (500.0, 350.0))
        self.assertEqual(job, plugin._ruida_job_from_gcode(GCODE, self.ruida, (100000, 50000)))
        self.assertEqual(asked, [plugin.RUIDA_STATUS_REQUEST, plugin.RUIDA_GET + plugin.RUIDA_MEM_X,
                                 plugin.RUIDA_GET + plugin.RUIDA_MEM_Y])
        with self.assertRaisesRegex(plugin.RuidaError, 'outside the machine bed'):
            plugin._ruida_job_for_head('G90\nM3 S100\nG1 X700 Y10 F600\nM5\n', self.ruida, ask)

    def test_reading_the_head_while_busy_or_without_reply_is_refused(self):
        busy = plugin._rd32(plugin.RUIDA_STATUS_BUSY)
        with self.assertRaisesRegex(plugin.RuidaError, 'still moving'):
            plugin._ruida_read_head(lambda payload: b'\xDA\x01' + payload[2:4] + busy)
        with self.assertRaisesRegex(plugin.RuidaError, 'did not report the head position'):
            plugin._ruida_read_head(lambda payload: b'')

    def test_start_mode_must_match_the_gcode(self):
        with self.assertRaisesRegex(plugin.RuidaError, 'G90'):
            plugin._ruida_job_from_gcode(GCODE, {**self.ruida, 'startFrom': 'current'})
        with self.assertRaisesRegex(plugin.RuidaError, 'G91'):
            plugin._ruida_job_from_gcode('G91\nM3 S100\nG1 X5 Y5\n', {**self.ruida, 'startFrom': 'zero'})

    def test_job_errors_are_raised_before_sending(self):
        port = self.connect()
        self.wait_for('serial_rx')
        self.page.on_message({'command': 'stream_start', 'gcode': 'G91\nM3 S100\nG1 X5 Y5\n', 'protocol': 'ruida',
                              'ruida': self.ruida})
        self.assertIn('Start from', self.page.posted[-1]['message'])
        self.assertEqual(len(port.writes), 1)

    def test_quick_command_over_usb(self):
        port = self.connect()
        self.wait_for('serial_rx')
        start = len(port.writes)
        with patch.object(plugin, 'RUIDA_SETTLE_S', 0):
            self.manual('ruida_gcode', lines=['G28', 'G0 X100 Y50 F1200', 'M114'])
            self.assertIn('X10.000 Y10.000', self.wait_for('serial_rx', lambda m: 'Ruida position' in m['text'])['text'])
        status, read_x, read_y = (plugin.RUIDA_STATUS_REQUEST, plugin.RUIDA_GET + plugin.RUIDA_MEM_X,
                                  plugin.RUIDA_GET + plugin.RUIDA_MEM_Y)
        move = b'\xC9\x02' + plugin._rd_speed(20) + b'\xD9\x10\x00' + plugin._rd32(500000) + plugin._rd32(350000)
        self.assertEqual(port.payloads()[start:], [status, b'\xD8\x2A', status, read_x, read_y, move,
                                                   status, read_x, read_y])
        texts = [m['text'] for m in self.page.posted if m['command'] == 'serial_tx']
        self.assertEqual(texts, ['[RUIDA] G28: home X and Y',
                                 '[RUIDA] G0 X100 Y50 F1200: move to X100.000 Y50.000 at 20 mm/s'])

    def test_untranslatable_quick_command_sends_nothing(self):
        port = self.connect()
        self.wait_for('serial_rx')
        start = len(port.writes)
        self.manual('ruida_gcode', lines=['G28', 'G0 Z5'])
        message = self.page.posted[-1]['message']
        self.assertIn('G0 Z5 (Z axis)', message)
        self.assertIn('nothing was sent', message)
        self.assertEqual(len(port.writes), start)

    def test_quick_command_waits_for_a_busy_machine_only_after_its_own_moves(self):
        port = self.connect()
        self.wait_for('serial_rx')
        FakeSerialPort.memory[plugin.RUIDA_MEM_STATUS] = 0x01000000
        start = len(port.writes)
        self.manual('ruida_gcode', lines=['G0 X100'])
        self.assertIn('still moving', self.wait_for('error')['message'])
        self.assertTrue(all(p[:2] == b'\xDA\x00' for p in port.payloads()[start:]))
        self.manual('ruida_gcode', lines=['M25'])  # pausing a running job is allowed
        self.assertEqual(self.wait_for('stream_state')['state'], 'paused')
        self.assertEqual(port.payloads()[-1], b'\xD8\x02')

    def test_relative_quick_move_outside_the_bed_is_stopped(self):
        port = self.connect()
        self.wait_for('serial_rx')
        start = len(port.writes)
        self.manual('ruida_gcode', lines=['G91', 'G0 X-20'])  # the head is at X10
        self.assertIn('outside the machine bed', self.wait_for('error')['message'])
        self.assertTrue(all(p[:2] == b'\xDA\x00' for p in port.payloads()[start:]))


class QuickCommandTranslationTests(unittest.TestCase):
    ruida = {'bounds': BED, 'homeCorner': 'top-right', 'magic': 136, 'travelSpeed': 40}

    def steps(self, text):
        return plugin._ruida_gcode_steps(text.split('\n'), self.ruida)

    def test_typical_commands(self):
        self.assertEqual(self.steps('G28 ; home\nG90\nG0 X100 Y50 F3000\nG4 P500\nM400\nM114'),
                         [('home', 'G28 ; home'), ('move', 'G0 X100 Y50 F3000', 100.0, 50.0, 50.0, False),
                          ('wait', 'G4 P500', 0.5), ('idle', 'M400'), ('position', 'M114')])
        self.assertEqual(self.steps('$H\nG28 X Y\nG0 Y10'),
                         [('home', '$H'), ('home', 'G28 X Y'), ('move', 'G0 Y10', None, 10.0, 40.0, False)])
        self.assertEqual(self.steps('G20\nG91\nG1 X1 F60\nG4 S2'),
                         [('move', 'G1 X1 F60', 25.4, None, 25.4, True), ('wait', 'G4 S2', 2.0)])
        self.assertEqual(self.steps('M5\nM3 S0\nG21\n(comment)\n; note\nM25\nM24\nM112'),
                         [('control', 'M25', 'pause'), ('control', 'M24', 'resume'), ('control', 'M112', 'stop')])

    def test_lines_without_a_ruida_equivalent_are_refused(self):
        for line, reason in (('G0 Z5', 'Z axis'), ('G28 Z', 'Z axis'), ('M3 S100', 'fires the laser'),
                             ('M3', 'fires the laser'), ('G1 X10 S50', 'fires the laser'),
                             ('$X', 'not a G-code command'), ('M106 S255', 'no Ruida equivalent'),
                             ('G92 X0 Y0', 'no Ruida equivalent'), ('G0 X700 Y10', 'outside the machine bed'),
                             ('G4 P700000', 'wait longer')):
            with self.subTest(line=line), self.assertRaisesRegex(plugin.RuidaError, 'nothing was sent') as caught:
                self.steps(f'G28\n{line}')
            self.assertIn(f'{line} ({reason}', str(caught.exception))
        with self.assertRaisesRegex(plugin.RuidaError, 'nothing a Ruida controller can do'):
            self.steps('M5\nG90')

    def test_move_target_in_controller_coordinates(self):
        # Bed 600 x 400, home top right: controller (590, 390) mm is Laserca X10 Y10.
        self.assertEqual(plugin._ruida_move_target(590000, 390000, 100.0, None, False, self.ruida), (500000, 390000))
        self.assertEqual(plugin._ruida_move_target(590000, 390000, 5.0, -5.0, True, self.ruida), (585000, 395000))
        with self.assertRaisesRegex(plugin.RuidaError, 'outside the machine bed'):
            plugin._ruida_move_target(590000, 390000, -20.0, None, True, self.ruida)



def rdworks32(value):
    """A 5-byte coordinate the way RDWorks writes it: 32-bit two's complement, top bits empty."""
    value &= 0xFFFFFFFF
    return bytes(((value >> 28) & 0x7F, (value >> 21) & 0x7F, (value >> 14) & 0x7F, (value >> 7) & 0x7F, value & 0x7F))


def rdworks_job():
    """Two layers written like RDWorks: layer settings in the header, relative moves and cuts (at most 8.191 mm),
    a negative X."""
    rd14, rd32, power, speed = plugin._rd14, plugin._rd32, plugin._rd_power, plugin._rd_speed
    return [
        b'\xD8\x10', b'\xE7\x01' + b'job.rd' + b'\x00',
        b'\xC9\x04\x00' + speed(30), b'\xC6\x31\x00' + power(15), b'\xC6\x32\x00' + power(60),
        b'\xCA\x06\x00' + rd32(0x0000FF),
        b'\xC9\x04\x01' + speed(200), b'\xC6\x31\x01' + power(10), b'\xC6\x32\x01' + power(20),
        b'\xCA\x06\x01' + rd32(0xFF0000),
        b'\xCA\x02\x00', b'\xCA\x01\x13',
        b'\x88' + rd32(10000) + rd32(20000),
        b'\xAA' + rd14(8000), b'\xAB' + rd14(8000), b'\xAA' + rd14(-8000), b'\xAB' + rd14(-8000),
        b'\x89' + rd14(8000) + rd14(0), b'\xA9' + rd14(5000) + rd14(5000),
        b'\x88' + rdworks32(-1000) + rdworks32(5000), b'\xA8' + rdworks32(-1000) + rdworks32(8000),
        b'\xCA\x01\x00',
        b'\xCA\x02\x01', b'\xCA\x01\x12',
        b'\x88' + rd32(100000) + rd32(100000), b'\xAB' + rd14(8000), b'\xAA' + rd14(-8000),
        b'\xC6\x02' + power(25), b'\xA9' + rd14(1000) + rd14(1000),
        b'\xCA\x01\x00', b'\xE7\x00', b'\xD7',
    ]


class RdImportTests(unittest.TestCase):
    def test_laserca_files_read_back(self):
        for magic in plugin.RUIDA_MAGICS:
            with self.subTest(magic=hex(magic)):
                result = plugin._rd_import(plugin._ruida_file_bytes(GCODE, {'bounds': BED, 'sMax': 255, 'magic': magic}))
                self.assertEqual((result['magic'], result['reference'], result['segments'], result['warnings']),
                                 (magic, 'current position', 3, []))
                layers = [(l['part'], l['speed'], l['power'], l['minPower'], l['color'], l['paths'])
                          for l in result['layers']]
                self.assertEqual(layers, [
                    (0, 10.0, 50.0, 50.0, '#000000', [[590000, 390000, 580000, 390000, 580000, 380000]]),
                    (0, 20.0, 100.0, 100.0, '#000000', [[580000, 380000, 590000, 380000]])])

    def test_rdworks_style_file(self):
        result = plugin._rd_import(plugin._ruida_swizzle(b''.join(rdworks_job()), 0x11))
        self.assertEqual((result['magic'], result['reference'], result['segments'], result['warnings']),
                         (0x11, 'machine zero', 9, []))
        layers = [(l['part'], l['speed'], l['power'], l['minPower'], l['air'], l['color']) for l in result['layers']]
        self.assertEqual(layers, [(0, 30.0, 60.0, 15.0, True, '#ff0000'), (1, 200.0, 20.0, 10.0, False, '#0000ff'),
                                  (1, 200.0, 25.0, 10.0, False, '#0000ff')])
        self.assertEqual([l['paths'] for l in result['layers']], [
            [[10000, 20000, 18000, 20000, 18000, 28000, 10000, 28000, 10000, 20000], [18000, 20000, 23000, 25000],
             [-1000, 5000, -1000, 8000]],
            [[100000, 100000, 100000, 108000, 92000, 108000]],
            [[92000, 108000, 93000, 109000]]])

    def test_scramble_key_from_histogram(self):
        self.assertEqual(plugin._rd_import(plugin._ruida_swizzle(b''.join(rdworks_job()), 0x42))['magic'], 0x42)

    def test_damaged_files(self):
        job = rdworks_job()
        cut_short = plugin._rd_import(plugin._ruida_swizzle(b''.join(job[:-3]), 0x88))
        self.assertIn('end-of-file', cut_short['warnings'][0])
        self.assertEqual(cut_short['segments'], 9)
        broken = job[:14] + [job[14][:2]] + job[15:]
        self.assertIn('1 damaged', plugin._rd_import(plugin._ruida_swizzle(b''.join(broken), 0x88))['warnings'][0])
        with self.assertRaisesRegex(ValueError, 'not a Ruida job'):
            plugin._rd_import(b'G21\nG90\nG0 X10 Y10\n' * 20)
        with self.assertRaisesRegex(ValueError, 'no laser cuts'):
            plugin._rd_import(plugin._ruida_swizzle(b''.join(c for c in job if c[0] not in (0xA8, 0xA9, 0xAA, 0xAB)), 0x88))
        with patch.object(plugin, 'RD_IMPORT_MAX_SEGMENTS', 5), self.assertRaisesRegex(ValueError, 'more than 5'):
            plugin._rd_import(plugin._ruida_swizzle(b''.join(job), 0x88))

    def test_import_command_and_file_path(self):
        page = plugin.LaserPage()
        data = plugin._ruida_swizzle(b''.join(rdworks_job()), 0x88)
        page.on_message({'command': 'open_rd', 'name': 'job.rd', 'data': base64.b64encode(data).decode()})
        posted = page.posted[-1]
        self.assertEqual((posted['command'], posted['name'], posted['path'], len(posted['rd']['layers'])),
                         ('file_rd', 'job.rd', '', 3))
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'Job.RD'
            file.write_bytes(data)
            page.on_message({'command': 'open_import_path', 'path': str(file)})
        posted = page.posted[-1]
        self.assertEqual((posted['command'], posted['path'], posted['rd']['segments']), ('file_rd', str(file), 9))
        page.on_message({'command': 'open_rd', 'name': 'notes.rd', 'data': base64.b64encode(b'plain text' * 9).decode()})
        self.assertIn('not a Ruida job', page.posted[-1]['message'])
        self.assertIn('*.rd', plugin.IMPORT_PATTERNS)


class EditorStateTests(unittest.TestCase):
    def test_no_state_object_is_replaced_by_text_or_a_number(self):
        # In 1.2.0 the preview tabs stored 'gcode' or 'ruida' in state.gcodeView, which holds the zoom of the preview.
        # After that every import stopped with "Cannot create property 'fitted' on string 'gcode'".
        page = MODULE.with_name('page.html').read_text(encoding='utf-8')
        plain = set(re.findall(r'''state\.(\w+)=(?!=)['"`\d]''', page))
        objects = set(re.findall(r'state\.(\w+)\.\w+[-+*]?=(?!=)', page))
        self.assertIn('gcodeView', objects)
        self.assertIn('previewTab', plain)
        self.assertEqual(plain & objects, set())


if __name__ == '__main__':
    unittest.main(verbosity=2)
