from __future__ import annotations

# Copyright (C) 2026 CICHR
# SPDX-License-Identifier: AGPL-3.0-only

import base64
import codecs
import ctypes
import errno
import functools
import glob
import json
import math
import os
import re
import select
import socket
import struct
import sys
import ipaddress
from pathlib import Path
from typing import NamedTuple
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
import ssl
if os.name == "nt":
    from ctypes import wintypes
    import winreg
else:
    wintypes = None
    winreg = None

try:
    import serial
    import serial.tools.list_ports
    _HAS_PYSERIAL = True
except ImportError:
    serial = None
    _HAS_PYSERIAL = False

try:
    import fcntl
    import termios
except ImportError:
    fcntl = termios = None
# The host blocks imports made after the plugin has loaded. Codecs, and the modules fontTools imports when it reads a
# font, are therefore loaded here; "idna" is used by every network connection.
try:
    from fontTools.pens.basePen import BasePen
    from fontTools.ttLib import TTFont
    from fontTools.ttLib.ttFont import getTableModule
    import fontTools.agl
    import fontTools.misc.arrayTools
    import fontTools.misc.bezierTools
    import fontTools.misc.filenames
    import fontTools.unicode
    for _table in ("cmap", "glyf", "loca", "head", "hhea", "hmtx", "maxp", "post", "fvar", "gvar", "CFF ", "CFF2"):
        getTableModule(_table)
except ImportError:
    BasePen = TTFont = None

for _encoding in ("utf_8_sig", "idna", *(f"cp{page}" for page in range(1250, 1259))):
    codecs.lookup(_encoding)

import orca


LASERCA_VERSION = "1.2.1"
PAGE = ""
I18N = {}


def _current_lang() -> str:
    try:
        raw = str(orca.host.app_language() or "en")
    except Exception:
        raw = "en"
    norm = raw.replace("-", "_")
    low = norm.lower()
    if low.startswith("zh_tw") or low.startswith("zh_hk"):
        lang = "zh_TW"
    elif low.startswith("zh"):
        lang = "zh_CN"
    elif low.startswith("pt_br"):
        lang = "pt_BR"
    else:
        lang = norm.split("_")[0].lower()
    if lang == "sk":
        lang = "cs"
    return lang if lang in I18N else "en"


def _tr(text: str) -> str:
    return I18N.get(_current_lang(), I18N.get("en", {})).get("exact", {}).get(text, text)



if os.name == "nt":
    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD),
            ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR),
            ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR),
            ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM),
            ("lpfnHook", ctypes.c_void_p),
            ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", ctypes.c_void_p),
            ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]


OFN_EXPLORER = 0x00080000
OFN_FILEMUSTEXIST = 0x00001000
OFN_PATHMUSTEXIST = 0x00000800
OFN_HIDEREADONLY = 0x00000004
OFN_OVERWRITEPROMPT = 0x00000002


def _dialog_filter(parts: list[tuple[str, str]]) -> str:
    return "\0".join(x for pair in parts for x in pair) + "\0\0"


def _user_dialog_dir() -> Path:
    home = Path.home()
    names = ["Downloads", "Documents"]
    if os.name != "nt" and sys.platform != "darwin":
        try:
            dirs = (home / ".config" / "user-dirs.dirs").read_text(encoding="utf-8")
        except OSError:
            dirs = ""
        translated = re.search(r'^XDG_DOWNLOAD_DIR="\$HOME/(.+?)/?"', dirs, re.M)  # the folder name is translated
        if translated:
            names.insert(0, translated.group(1))
    for name in names:
        folder = home / name
        if folder.is_dir():
            return folder
    return home


class NativeDialogUnavailable(RuntimeError):
    pass


def _native_picker_available() -> bool:
    return os.name == "nt"


def _open_file(title: str, parts: list[tuple[str, str]], default_ext: str = "") -> str | None:
    if os.name != "nt":
        raise NativeDialogUnavailable("This system has no native file dialog.")
    buf = ctypes.create_unicode_buffer(32768)
    filt = ctypes.create_unicode_buffer(_dialog_filter(parts))
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.lpstrFilter = ctypes.cast(filt, wintypes.LPCWSTR)
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = len(buf)
    ofn.lpstrTitle = title
    ofn.lpstrDefExt = default_ext or None
    ofn.Flags = OFN_EXPLORER | OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_HIDEREADONLY
    return buf.value if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn)) else None


def _save_file(title: str, parts: list[tuple[str, str]], default_ext: str, suggested: str) -> str | None:
    if os.name != "nt":
        raise NativeDialogUnavailable("This system has no native file dialog.")
    buf = ctypes.create_unicode_buffer(32768)
    buf.value = suggested
    filt = ctypes.create_unicode_buffer(_dialog_filter(parts))
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.lpstrFilter = ctypes.cast(filt, wintypes.LPCWSTR)
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = len(buf)
    ofn.lpstrTitle = title
    ofn.lpstrDefExt = default_ext
    ofn.Flags = OFN_EXPLORER | OFN_PATHMUSTEXIST | OFN_HIDEREADONLY | OFN_OVERWRITEPROMPT
    return buf.value if ctypes.windll.comdlg32.GetSaveFileNameW(ctypes.byref(ofn)) else None


def _resolve_user_path(path: str) -> Path:
    file = Path(path).expanduser()
    return file if file.is_absolute() else _user_dialog_dir() / file


BINARY_DXF_SENTINEL = b"AutoCAD Binary DXF\r\n\x1a\x00"
# Value types of binary DXF group codes (same tables as ezdxf); every other code is a zero-terminated string.
_BDXF_CHUNK = set(range(310, 320)) | {1004}
_BDXF_BYTE = set(range(290, 300))
_BDXF_INT16 = set(range(60, 80)) | set(range(170, 180)) | set(range(270, 290)) | set(range(370, 390)) \
    | set(range(400, 410)) | set(range(1060, 1071))
_BDXF_INT32 = set(range(90, 100)) | set(range(420, 430)) | set(range(440, 460)) | {1071}
_BDXF_INT64 = set(range(160, 170))
_BDXF_DOUBLE = set(range(10, 60)) | set(range(110, 150)) | set(range(210, 240)) | set(range(460, 470)) \
    | set(range(1010, 1060))


def _binary_dxf_to_text(data: bytes) -> str:
    """ASCII DXF text with the same group codes and values as a binary DXF, so the page reads both formats.

    R12 and older use 1-byte group codes (255 escapes a 2-byte code); later versions use 2-byte codes.
    Strings are UTF-8 from AutoCAD 2007 (AC1021) on, else in the $DWGCODEPAGE code page.
    """
    def header_value(name: bytes) -> str | None:
        at = data.find(name, 22, 2048)
        if at < 0:
            return None
        start = at + len(name) + 2  # zero terminator and a 1-byte group code
        if start < len(data) and data[start] != 0x41:  # value does not start with "A": 2-byte group code
            start += 1
        end = data.find(b"\x00", start)
        return data[start:end].decode("latin1") if end > start else None

    version = header_value(b"$ACADVER") or "AC1009"
    encoding = "utf-8"
    if version < "AC1021":
        page = header_value(b"$DWGCODEPAGE") or ""
        encoding = "cp" + page[5:] if page.upper().startswith("ANSI_") and page[5:].isdigit() else "cp1252"
        try:
            codecs.lookup(encoding)
        except LookupError:
            encoding = "cp1252"
    r12 = version <= "AC1009"
    out: list[str] = []
    index, size = 22, len(data)
    try:
        while index < size:
            code = data[index]
            if r12:
                if code == 255:
                    code = data[index + 1] | (data[index + 2] << 8)
                    index += 3
                else:
                    index += 1
            else:
                code |= data[index + 1] << 8
                index += 2
            if code in _BDXF_CHUNK:
                length = data[index]
                value = data[index + 1:index + 1 + length].hex().upper()
                index += 1 + length
            elif code in _BDXF_BYTE:
                value = str(data[index])
                index += 1
            elif code in _BDXF_INT16:
                value = str(struct.unpack_from("<h", data, index)[0])
                index += 2
            elif code in _BDXF_INT32:
                value = str(struct.unpack_from("<i", data, index)[0])
                index += 4
            elif code in _BDXF_INT64:
                value = str(struct.unpack_from("<q", data, index)[0])
                index += 8
            elif code in _BDXF_DOUBLE:
                value = repr(struct.unpack_from("<d", data, index)[0])
                index += 8
            else:
                end = data.index(b"\x00", index)
                value = data[index:end].decode(encoding, errors="replace")
                index = end + 1
            out.append(f"{code}\n{value}\n")
            if code == 0 and value == "EOF":
                break
    except (IndexError, ValueError, struct.error) as exc:
        raise ValueError("The binary DXF file is damaged or cut short.") from exc
    return "".join(out)


def _read_text(path: str) -> str:
    data = Path(path).read_bytes()
    if data.startswith(BINARY_DXF_SENTINEL):
        return _binary_dxf_to_text(data)
    for enc in ("utf-8-sig", "utf-8", "cp1250", "cp1252", "latin1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", errors="replace")


def _write_text(path: str, text: str) -> None:
    Path(path).write_text(text, encoding="utf-8", newline="\n")


if os.name == "nt":
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class DCB(ctypes.Structure):
        _fields_ = [
            ("DCBlength", wintypes.DWORD),
            ("BaudRate", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("wReserved", wintypes.WORD),
            ("XonLim", wintypes.WORD),
            ("XoffLim", wintypes.WORD),
            ("ByteSize", wintypes.BYTE),
            ("Parity", wintypes.BYTE),
            ("StopBits", wintypes.BYTE),
            ("XonChar", ctypes.c_char),
            ("XoffChar", ctypes.c_char),
            ("ErrorChar", ctypes.c_char),
            ("EofChar", ctypes.c_char),
            ("EvtChar", ctypes.c_char),
            ("wReserved1", wintypes.WORD),
        ]

    class COMMTIMEOUTS(ctypes.Structure):
        _fields_ = [
            ("ReadIntervalTimeout", wintypes.DWORD),
            ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
            ("ReadTotalTimeoutConstant", wintypes.DWORD),
            ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
            ("WriteTotalTimeoutConstant", wintypes.DWORD),
        ]

    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                     ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.GetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(DCB)]
    kernel32.GetCommState.restype = wintypes.BOOL
    kernel32.SetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(DCB)]
    kernel32.SetCommState.restype = wintypes.BOOL
    kernel32.SetCommTimeouts.argtypes = [wintypes.HANDLE, ctypes.POINTER(COMMTIMEOUTS)]
    kernel32.SetCommTimeouts.restype = wintypes.BOOL
    kernel32.SetupComm.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
    kernel32.SetupComm.restype = wintypes.BOOL
    kernel32.PurgeComm.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.PurgeComm.restype = wintypes.BOOL
    kernel32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                  ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel32.ReadFile.restype = wintypes.BOOL
    kernel32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                   ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel32.WriteFile.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL


class NativeSerial:
    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    OPEN_EXISTING = 3
    PURGE_TXABORT = 0x0001
    PURGE_RXABORT = 0x0002
    PURGE_TXCLEAR = 0x0004
    PURGE_RXCLEAR = 0x0008

    def __init__(self, port: str, baud: int):
        if os.name != "nt":
            raise RuntimeError("COM connection is supported on Windows.")
        self.port = port.upper()
        self.baud = int(baud)
        self.handle = None
        self._write_lock = threading.Lock()

    @property
    def is_open(self) -> bool:
        return self.handle not in (None, 0, ctypes.c_void_p(-1).value)

    def open(self) -> None:
        if self.is_open:
            return
        path = self.port if self.port.startswith("\\\\.\\") else "\\\\.\\" + self.port
        h = kernel32.CreateFileW(path, self.GENERIC_READ | self.GENERIC_WRITE, 0, None,
                                 self.OPEN_EXISTING, 0, None)
        invalid = ctypes.c_void_p(-1).value
        if h == invalid or h is None:
            err = ctypes.get_last_error()
            raise OSError(err, f"Cannot open {self.port}: {ctypes.FormatError(err)}")
        self.handle = h
        try:
            kernel32.SetupComm(h, 65536, 65536)
            dcb = DCB()
            dcb.DCBlength = ctypes.sizeof(DCB)
            if not kernel32.GetCommState(h, ctypes.byref(dcb)):
                err = ctypes.get_last_error()
                raise OSError(err, ctypes.FormatError(err))
            dcb.BaudRate = self.baud
            dcb.flags = 0x00000001 | 0x00000010 | 0x00001000
            dcb.ByteSize = 8
            dcb.Parity = 0
            dcb.StopBits = 0
            if not kernel32.SetCommState(h, ctypes.byref(dcb)):
                err = ctypes.get_last_error()
                raise OSError(err, ctypes.FormatError(err))
            timeouts = COMMTIMEOUTS(20, 0, 50, 0, 1000)
            if not kernel32.SetCommTimeouts(h, ctypes.byref(timeouts)):
                err = ctypes.get_last_error()
                raise OSError(err, ctypes.FormatError(err))
            kernel32.PurgeComm(h, self.PURGE_RXABORT | self.PURGE_RXCLEAR | self.PURGE_TXABORT | self.PURGE_TXCLEAR)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        h, self.handle = self.handle, None
        if h not in (None, 0, ctypes.c_void_p(-1).value):
            try:
                kernel32.CloseHandle(h)
            except Exception:
                pass

    def write_line(self, text: str) -> None:
        self.write_bytes((text.rstrip("\r\n") + "\n").encode("ascii", errors="replace"))

    def write_bytes(self, data: bytes) -> None:
        if not self.is_open:
            raise RuntimeError("Machine is not connected to a COM port.")
        with self._write_lock:
            # Slices stay well inside the 1 s write timeout even at 9600 baud.
            for start in range(0, len(data), 512):
                piece = bytes(data[start:start + 512])
                written = wintypes.DWORD(0)
                buf = ctypes.create_string_buffer(piece, len(piece))
                ok = kernel32.WriteFile(self.handle, buf, len(piece), ctypes.byref(written), None)
                if not ok or written.value != len(piece):
                    err = ctypes.get_last_error()
                    raise OSError(err, f"Write error on {self.port}: {ctypes.FormatError(err)}")

    def read(self, max_bytes: int = 4096) -> bytes:
        if not self.is_open:
            return b""
        buf = ctypes.create_string_buffer(max_bytes)
        got = wintypes.DWORD(0)
        ok = kernel32.ReadFile(self.handle, buf, max_bytes, ctypes.byref(got), None)
        if not ok:
            err = ctypes.get_last_error()
            if err in (995, 6):
                return b""
            raise OSError(err, ctypes.FormatError(err))
        return bytes(buf.raw[:got.value])


class PosixSerial:
    """Standard-library POSIX serial I/O for installations without pyserial."""

    def __init__(self, port: str, baud: int):
        self.port, self.baud, self.fd = port, int(baud), None
        self._original = None

    @property
    def is_open(self) -> bool:
        return self.fd is not None

    def open(self) -> None:
        if self.is_open:
            return
        if termios is None:
            raise RuntimeError("POSIX serial ports are not available on this system.")
        standard = getattr(termios, "B" + str(self.baud), None)
        speed = termios.B38400 if standard is None else standard
        fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            self._original = termios.tcgetattr(fd)
            attr = termios.tcgetattr(fd)
            attr[0] = termios.IGNPAR
            attr[1] = 0
            attr[2] = (attr[2] & ~(termios.PARENB | termios.CSTOPB | termios.CSIZE)) | termios.CS8 | termios.CLOCAL | termios.CREAD
            attr[3] = 0
            attr[4] = attr[5] = speed
            attr[6][termios.VMIN] = 0
            attr[6][termios.VTIME] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attr)
            if standard is None:
                self._set_custom_baud(fd)
            termios.tcflush(fd, termios.TCIOFLUSH)
            self.fd = fd
        except Exception:
            os.close(fd)
            raise

    def _set_custom_baud(self, fd: int) -> None:
        """Rates without a termios constant, such as 250000 (the same ioctl calls as pyserial)."""
        try:
            if sys.platform == "darwin":
                fcntl.ioctl(fd, 0x80045402, struct.pack("i", self.baud))  # IOSSIOSPEED
                return
            buf = bytearray(256)
            fcntl.ioctl(fd, 0x802C542A, buf)  # TCGETS2
            flags = struct.unpack_from("i", buf, 8)[0] & ~termios.CBAUD | 0o010000  # BOTHER
            struct.pack_into("i", buf, 8, flags)
            struct.pack_into("ii", buf, 36, self.baud, self.baud)
            fcntl.ioctl(fd, 0x402C542B, buf)  # TCSETS2
        except OSError as exc:
            raise RuntimeError(f"The serial port does not support {self.baud} baud.") from exc

    def close(self) -> None:
        if self.fd is None:
            return
        fd, self.fd = self.fd, None
        try:
            if self._original is not None:
                termios.tcsetattr(fd, termios.TCSANOW, self._original)
        except Exception:
            pass
        os.close(fd)

    def read(self, max_bytes: int = 4096) -> bytes:
        if not self.is_open:
            return b""
        if not select.select([self.fd], [], [], 0.05)[0]:
            return b""
        try:
            data = os.read(self.fd, max_bytes)
        except BlockingIOError:
            return b""
        if not data:
            raise OSError(errno.EIO, f"{self.port} was disconnected")
        return data

    def write_line(self, text: str) -> None:
        self.write_bytes((text.rstrip("\r\n") + "\n").encode("ascii", errors="replace"))

    def write_bytes(self, data: bytes) -> None:
        if not self.is_open:
            raise RuntimeError("Serial port is not connected.")
        pos = 0
        deadline = time.monotonic() + 3.0 + len(data) / 1000.0
        while pos < len(data):
            if time.monotonic() > deadline:
                raise TimeoutError("Serial write timed out.")
            if select.select([], [self.fd], [], 0.2)[1]:
                try:
                    pos += os.write(self.fd, data[pos:])
                except BlockingIOError:
                    continue


class SerialPort:
    """Windows uses NativeSerial; Linux and macOS use pyserial when installed, otherwise PosixSerial."""

    def __init__(self, port: str, baud: int):
        self.port = port
        self.baud = int(baud)
        self._serial = None
        self._write_lock = threading.Lock()

    @property
    def is_open(self) -> bool:
        if self._serial is None:
            return False
        if hasattr(self._serial, 'is_open'):
            return self._serial.is_open
        return False

    def open(self) -> None:
        if self.is_open:
            return

        if os.name == "nt":
            native = NativeSerial(self.port, self.baud)
            native.open()
            self._serial = native
        elif _HAS_PYSERIAL and serial is not None:
            self._serial = serial.Serial(
                port=self.port,
                baudrate=self.baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.05,
                write_timeout=1.0,
                rtscts=False,
                dsrdtr=False,
                xonxoff=False,
            )
            self._serial.reset_input_buffer()
            self._serial.reset_output_buffer()
        else:
            port = PosixSerial(self.port, self.baud)
            port.open()
            self._serial = port

    def close(self) -> None:
        if self._serial is not None:
            try:
                if hasattr(self._serial, 'close'):
                    self._serial.close()
            except Exception:
                pass
            self._serial = None

    def write_line(self, text: str) -> None:
        if not self.is_open:
            raise RuntimeError("Machine is not connected to a serial port.")
        data = (text.rstrip("\r\n") + "\n").encode("ascii", errors="replace")
        with self._write_lock:
            if hasattr(self._serial, 'write'):
                written = self._serial.write(data)
                if written != len(data):
                    raise OSError(f"Write error on {self.port}: incomplete write")
                self._serial.flush()
            else:
                self._serial.write_line(text)

    def write_bytes(self, data: bytes) -> None:
        if not self.is_open:
            raise RuntimeError("Machine is not connected to a serial port.")
        with self._write_lock:
            if hasattr(self._serial, 'write'):
                if self._serial.write(data) != len(data):
                    raise OSError(f"Write error on {self.port}: incomplete write")
                self._serial.flush()
            else:
                self._serial.write_bytes(data)

    def read(self, max_bytes: int = 4096) -> bytes:
        if not self.is_open:
            return b""
        return self._serial.read(max_bytes)


def _list_ports() -> list[str]:
    result: set[str] = set()

    if os.name == "nt" and winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
                i = 0
                while True:
                    try:
                        _, value, _ = winreg.EnumValue(key, i)
                        if value:
                            result.add(str(value).upper())
                        i += 1
                    except OSError:
                        break
        except OSError:
            pass

    if _HAS_PYSERIAL and serial is not None:
        try:
            for port in serial.tools.list_ports.comports():
                result.add(port.device)
        except Exception:
            pass

    if sys.platform == "darwin":
        for pattern in ("/dev/cu.usb*", "/dev/cu.SLAB*", "/dev/cu.wchusbserial*"):
            result.update(glob.glob(pattern))
    elif os.name != "nt":
        result.update(device for kind in ("ttyUSB", "ttyACM", "ttyAMA") for number in range(16)
                      if os.path.exists(device := f"/dev/{kind}{number}"))

    def key(p: str):
        try:
            return (0, int(p[3:])) if p.upper().startswith("COM") else (1, p)
        except ValueError:
            return (1, p)
    return sorted(result, key=key)


def _clean_gcode_line(raw: str) -> str:
    line = raw.strip()
    if not line or line.startswith(";"):
        return ""
    if ";" in line:
        line = line.split(";", 1)[0]
    while "(" in line:
        a = line.find("(")
        b = line.find(")", a + 1)
        if b < 0:
            line = line[:a]
            break
        line = line[:a] + line[b + 1:]
    return line.strip()


def _bed_bounds_from_serialized(value: object) -> tuple[float, float, float, float]:
    """Return min/max XY bounds from Orca's serialized printable_area polygon."""
    text = str(value or "")
    pts = []
    for x, y in re.findall(r"(-?\d+(?:\.\d+)?)\s*x\s*(-?\d+(?:\.\d+)?)", text, flags=re.I):
        try:
            pts.append((float(x), float(y)))
        except ValueError:
            pass
    if not pts:
        for x, y in re.findall(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text):
            try:
                pts.append((float(x), float(y)))
            except ValueError:
                pass
    if len(pts) < 2:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _bed_size_from_serialized(value: object) -> tuple[float, float]:
    min_x, min_y, max_x, max_y = _bed_bounds_from_serialized(value)
    return (max_x - min_x, max_y - min_y)


LASERCA_MACHINE_DIR = "Laserca"


def _safe_profile_filename(name: str) -> str:
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name or "Machine")).strip().rstrip(". ")
    return text[:180] or "Machine"


def _orca_config_roots() -> list[Path]:
    home = Path.home()
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "").strip()
        return [Path(appdata)] if appdata else []
    if sys.platform == "darwin":
        return [home / "Library" / "Application Support"]
    roots = []
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        roots.append(Path(xdg))
    roots.append(home / ".config")
    roots.append(home / ".var" / "app" / "io.github.softfever.OrcaSlicer" / "config")
    return roots


def _default_orca_machine_base() -> Path | None:
    roots = _orca_config_roots()
    if not roots:
        return None
    for root in roots:
        if (root / "OrcaSlicer" / "user" / "default").is_dir():
            return root / "OrcaSlicer" / "user" / "default" / "machine" / "base"
    for root in roots:
        if (root / "OrcaSlicer").is_dir():
            return root / "OrcaSlicer" / "user" / "default" / "machine" / "base"
    return roots[0] / "OrcaSlicer" / "user" / "default" / "machine" / "base"


def _laser_library_key(name: str) -> str:
    text = re.sub(r"\s+", " ", str(name or "Laser").strip()).casefold()
    return text[:160] or "laser"


def _laserca_libraries_path() -> Path:
    base = _default_orca_machine_base()
    if base is None:
        raise RuntimeError("OrcaSlicer user machine directory is not available.")
    return base / LASERCA_MACHINE_DIR / "_laser_modules.json"


def _clean_laser_libraries(value: object) -> dict:
    raw = value if isinstance(value, dict) else {}
    cleaned = {}
    for key, entry in list(raw.items())[:200]:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or key or "Laser").strip()[:80] or "Laser"
        lib_key = _laser_library_key(entry.get("key") or key or name)
        presets = _clean_tech_presets(entry.get("techPresets", []))
        cleaned[lib_key] = {"key": lib_key, "name": name, "techPresets": presets}
    return cleaned


def _load_laser_libraries() -> dict:
    try:
        path = _laserca_libraries_path()
        if not path.is_file():
            return {}
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        data = raw.get("laserModuleLibraries", raw) if isinstance(raw, dict) else {}
        return _clean_laser_libraries(data)
    except Exception:
        return {}


def _write_json_file(path: Path, payload: dict) -> str:
    if not path.parent.is_dir():
        path.parent.mkdir(parents=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def _save_laser_libraries(libraries: dict) -> str:
    return _write_json_file(_laserca_libraries_path(), {"laserModuleLibraries": _clean_laser_libraries(libraries)})


def _laserca_profile_path(profile: dict) -> Path:
    profile_file = str(profile.get("file") or "").strip()
    if profile_file:
        try:
            pf = Path(profile_file)
            parent = pf.parent
            # User printer presets commonly live in .../machine/base/<profile>.json.
            # Keep Laserca data in a child directory so OrcaSlicer never parses it as a printer preset.
            if parent.name.lower() == "base" and parent.parent.name.lower() == "machine":
                return parent / LASERCA_MACHINE_DIR / f"{_safe_profile_filename(profile.get('name') or pf.stem)}.json"
        except Exception:
            pass
    base = _default_orca_machine_base()
    if base is None:
        raise RuntimeError("OrcaSlicer user machine directory is not available.")
    return base / LASERCA_MACHINE_DIR / f"{_safe_profile_filename(profile.get('name'))}.json"


def _load_laserca_profile(profile: dict) -> dict:
    try:
        path = _laserca_profile_path(profile)
        if not path.is_file():
            return {}
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            return {}
        data = raw.get("laserca", {})
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_laserca_profile(profile: dict, settings: dict) -> str:
    return _write_json_file(_laserca_profile_path(profile), {
        "machine": str(profile.get("name") or ""),
        "orca_profile": str(profile.get("file") or ""),
        "laserca": settings,
    })


def _active_laser_module_settings(value: object) -> dict:
    if not isinstance(value, dict):
        return {}
    modules = value.get("laserModules")
    if isinstance(modules, list):
        if not modules:
            return {}
        active_id = str(value.get("activeLaserModuleId") or "")
        module = next((m for m in modules if isinstance(m, dict) and str(m.get("id") or "") == active_id), None)
        if module is None:
            module = next((m for m in modules if isinstance(m, dict)), None)
        settings = module.get("settings") if isinstance(module, dict) else None
        return dict(settings) if isinstance(settings, dict) else {}
    return dict(value)


def _clean_machine_bundle(value: object, defaults: dict) -> dict:
    raw = value if isinstance(value, dict) else {}
    modules = raw.get("laserModules")
    if not isinstance(modules, list):
        settings = defaults.copy()
        settings.update(raw)
        settings.pop("techPresets", None)
        key = _laser_library_key("Laser 1")
        return {
            "activeLaserModuleId": key,
            "laserModules": [{"id": key, "name": "Laser 1", "libraryKey": key, "settings": settings}],
        }
    cleaned_modules = []
    key_by_old_id = {}
    used_keys = set()
    for index, module in enumerate(modules[:50]):
        if not isinstance(module, dict):
            continue
        name = str(module.get("name") or f"Laser {index + 1}").strip()[:80] or f"Laser {index + 1}"
        library_key = _laser_library_key(module.get("libraryKey") or name)
        old_id = str(module.get("id") or "")[:120]
        key_by_old_id[old_id] = library_key
        key_by_old_id[library_key] = library_key
        if library_key in used_keys:
            continue
        used_keys.add(library_key)
        settings = defaults.copy()
        if isinstance(module.get("settings"), dict):
            settings.update(module["settings"])
        settings.pop("techPresets", None)
        cleaned_modules.append({"id": library_key, "name": name, "libraryKey": library_key, "settings": settings})
    active_raw = str(raw.get("activeLaserModuleId") or "")[:120]
    active_id = key_by_old_id.get(active_raw, _laser_library_key(active_raw) if active_raw else "")
    if not any(module["id"] == active_id for module in cleaned_modules):
        active_id = cleaned_modules[0]["id"] if cleaned_modules else ""
    return {"activeLaserModuleId": active_id, "laserModules": cleaned_modules}


def _serialized_numbers(value: object) -> list[float]:
    if value is None:
        return []
    nums = []
    for token in re.findall(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?", str(value)):
        try:
            n = float(token)
        except Exception:
            continue
        if n > 0:
            nums.append(n)
    return nums


def _preset_first_positive(preset, key: str) -> float:
    try:
        values = _serialized_numbers(preset.config_value(key))
        return values[0] if values else 0.0
    except Exception:
        return 0.0


def _preset_xy_limit(preset, key_x: str, key_y: str) -> float:
    values = [v for v in (_preset_first_positive(preset, key_x), _preset_first_positive(preset, key_y)) if v > 0]
    return min(values) if values else 0.0



def _orca_current_printer_name() -> str:
    try:
        bundle = orca.host.preset_bundle()
        try:
            current = str(bundle.current_printer_preset().name or "")
        except Exception:
            current = ""
        if not current:
            try:
                current = str(bundle.printers.edited_preset().name or "")
            except Exception:
                pass
        if not current:
            try:
                current = str(bundle.printers.selected_preset_name() or "")
            except Exception:
                pass
        return current.strip()
    except Exception:
        return ""


def _host_name(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlsplit(raw if "://" in raw else "//" + raw)
        return (parsed.hostname or "").strip().lower()
    except Exception:
        return ""


def _orca_connection_mode(host_type: str, print_host: str, serial_port: str = "") -> str:
    if str(serial_port or "").strip():
        return "uart"
    host = _host_name(print_host)
    if not host:
        return ""
    kind = str(host_type or "").strip().lower()
    if kind in {"prusaconnect", "simplyprint", "obico", "astrobox", "repetierserver"}:
        return "internet"
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local") or "." not in host:
        return "lan"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            return "lan"
        return "internet"
    except ValueError:
        pass
    local_suffixes = (".lan", ".home", ".internal", ".localdomain")
    if host.endswith(local_suffixes):
        return "lan"
    return "internet"


def _orca_printer_presets() -> tuple[list[dict], str, str]:
    """Read printer presets through Orca's host API, including user profiles."""
    try:
        bundle = orca.host.preset_bundle()
        coll = bundle.printers
        try:
            current_preset = bundle.current_printer_preset()
            current = str(current_preset.name or "").strip()
        except Exception:
            current_preset = None
            current = ""
        if not current:
            try:
                current = str(coll.edited_preset().name or "").strip()
            except Exception:
                pass
        if not current:
            try:
                current = str(coll.selected_preset_name() or "").strip()
            except Exception:
                pass
        result = []
        for name in coll.preset_names():
            try:
                preset = coll.find_preset(name)
                if preset is None or (not preset.is_visible and str(preset.name) != current):
                    continue
                area = preset.config_value("printable_area")
                min_x, min_y, max_x, max_y = _bed_bounds_from_serialized(area)
                bw, bh = max_x - min_x, max_y - min_y
                def cv(key: str) -> str:
                    try:
                        value = preset.config_value(key)
                        return "" if value is None else str(value)
                    except Exception:
                        return ""
                result.append({
                    "name": str(preset.name),
                    "label": str(preset.label() or preset.name),
                    "file": str(preset.file or ""),
                    "isUser": bool(preset.is_user()),
                    "isSystem": bool(preset.is_system),
                    "bedWidth": round(bw, 4) if bw > 0 else 0,
                    "bedHeight": round(bh, 4) if bh > 0 else 0,
                    "machineMinX": round(min_x, 4),
                    "machineMinY": round(min_y, 4),
                    "machineMaxX": round(max_x, 4) if bw > 0 else 0,
                    "machineMaxY": round(max_y, 4) if bh > 0 else 0,
                    "hostType": cv("host_type"),
                    "printHost": cv("print_host"),
                    "apiKey": cv("printhost_apikey"),
                    "webUi": cv("print_host_webui"),
                    "caFile": cv("printhost_cafile"),
                    "authorizationType": cv("printhost_authorization_type"),
                    "serialPort": cv("serial_port"),
                    "serialBaud": cv("serial_baudrate") or cv("baudrate"),
                    "gcodeFlavor": cv("gcode_flavor"),
                    "orcaMotionMaxSpeed": round(_preset_xy_limit(preset, "machine_max_speed_x", "machine_max_speed_y"), 4),
                    "orcaMotionAcceleration": round(_preset_xy_limit(preset, "machine_max_acceleration_x", "machine_max_acceleration_y"), 4),
                    "orcaMotionJerk": round(_preset_xy_limit(preset, "machine_max_jerk_x", "machine_max_jerk_y"), 4),
                })
                result[-1]["orcaConnectionMode"] = _orca_connection_mode(
                    result[-1].get("hostType", ""), result[-1].get("printHost", ""), result[-1].get("serialPort", "")
                )
                result[-1]["lasercaSettings"] = _load_laserca_profile(result[-1])
                try:
                    result[-1]["lasercaFile"] = str(_laserca_profile_path(result[-1]))
                except Exception:
                    result[-1]["lasercaFile"] = ""
            except Exception:
                continue
        if current_preset is not None and current and not any(x["name"] == current for x in result):
            try:
                area = current_preset.config_value("printable_area")
                min_x, min_y, max_x, max_y = _bed_bounds_from_serialized(area)
                bw, bh = max_x - min_x, max_y - min_y
                def ccv(key: str) -> str:
                    try:
                        value = current_preset.config_value(key)
                        return "" if value is None else str(value)
                    except Exception:
                        return ""
                item = {
                    "name": str(current_preset.name),
                    "label": str(current_preset.label() or current_preset.name),
                    "file": str(current_preset.file or ""),
                    "isUser": bool(current_preset.is_user()),
                    "isSystem": bool(current_preset.is_system),
                    "bedWidth": round(bw, 4) if bw > 0 else 0,
                    "bedHeight": round(bh, 4) if bh > 0 else 0,
                    "machineMinX": round(min_x, 4),
                    "machineMinY": round(min_y, 4),
                    "machineMaxX": round(max_x, 4) if bw > 0 else 0,
                    "machineMaxY": round(max_y, 4) if bh > 0 else 0,
                    "hostType": ccv("host_type"),
                    "printHost": ccv("print_host"),
                    "apiKey": ccv("printhost_apikey"),
                    "webUi": ccv("print_host_webui"),
                    "caFile": ccv("printhost_cafile"),
                    "authorizationType": ccv("printhost_authorization_type"),
                    "serialPort": ccv("serial_port"),
                    "serialBaud": ccv("serial_baudrate") or ccv("baudrate"),
                    "gcodeFlavor": ccv("gcode_flavor"),
                    "orcaMotionMaxSpeed": round(_preset_xy_limit(current_preset, "machine_max_speed_x", "machine_max_speed_y"), 4),
                    "orcaMotionAcceleration": round(_preset_xy_limit(current_preset, "machine_max_acceleration_x", "machine_max_acceleration_y"), 4),
                    "orcaMotionJerk": round(_preset_xy_limit(current_preset, "machine_max_jerk_x", "machine_max_jerk_y"), 4),
                }
                item["orcaConnectionMode"] = _orca_connection_mode(item["hostType"], item["printHost"], item["serialPort"])
                item["lasercaSettings"] = _load_laserca_profile(item)
                try:
                    item["lasercaFile"] = str(_laserca_profile_path(item))
                except Exception:
                    item["lasercaFile"] = ""
                result.append(item)
            except Exception:
                pass
        result.sort(key=lambda x: (not x["isUser"], x["label"].casefold(), x["name"].casefold()))
        if result and not any(x["name"] == current for x in result):
            current = result[0]["name"]
        return result, current, ""
    except Exception as exc:
        return [], "", f"{type(exc).__name__}: {exc}"


def _clean_tech_presets(raw: object) -> list[dict]:
    cleaned = []
    if not isinstance(raw, list):
        return cleaned
    for i, p in enumerate(raw[:200]):
        if not isinstance(p, dict):
            continue
        try:
            cleaned.append({
                "id": str(p.get("id") or f"tech-{i+1}"),
                "name": str(p.get("name") or f"Preset {i+1}")[:80],
                "mode": max(0, min(2, int(float(p.get("mode", 0))))),
                "speed": max(1.0, min(200000.0, float(p.get("speed", 1000)))),
                "power": max(0.0, min(100.0, float(p.get("power", 20)))),
                "passes": max(1, min(100, int(float(p.get("passes", 1))))),
                "spacing": max(0.02, min(20.0, float(p.get("spacing", 0.2)))),
            })
        except (TypeError, ValueError):
            continue
    return cleaned


def _duet_base_url(host: str) -> str:
    host = str(host or "").strip()
    if not host:
        raise RuntimeError("Enter the Duet hostname, IP or URL.")
    if not host.lower().startswith(("http://", "https://")):
        host = "http://" + host
    return host.rstrip("/") + "/"


def _duet_timestamp() -> str:
    return time.strftime("time=%Y-%m-%dT%H:%M:%S", time.localtime())


def _windows_fonts() -> list[str]:
    names: set[str] = set()

    if os.name == "nt":
        try:
            class LOGFONTW(ctypes.Structure):
                _fields_ = [("lfHeight", wintypes.LONG), ("lfWidth", wintypes.LONG), ("lfEscapement", wintypes.LONG), ("lfOrientation", wintypes.LONG), ("lfWeight", wintypes.LONG), ("lfItalic", wintypes.BYTE), ("lfUnderline", wintypes.BYTE), ("lfStrikeOut", wintypes.BYTE), ("lfCharSet", wintypes.BYTE), ("lfOutPrecision", wintypes.BYTE), ("lfClipPrecision", wintypes.BYTE), ("lfQuality", wintypes.BYTE), ("lfPitchAndFamily", wintypes.BYTE), ("lfFaceName", wintypes.WCHAR * 32)]
            callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.POINTER(LOGFONTW), ctypes.c_void_p, wintypes.DWORD, wintypes.LPARAM)
            def collect(logfont, _metric, _font_type, _lparam):
                face = str(logfont.contents.lfFaceName or "").strip()
                if face and not face.startswith("@"): names.add(face)
                return 1
            callback = callback_type(collect)
            hdc = ctypes.windll.user32.GetDC(None)
            if hdc:
                try:
                    query = LOGFONTW()
                    query.lfCharSet = 1
                    ctypes.windll.gdi32.EnumFontFamiliesExW(hdc, ctypes.byref(query), callback, 0, 0)
                finally:
                    ctypes.windll.user32.ReleaseDC(None, hdc)
        except Exception:
            pass
        if winreg is not None:
            roots = [winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER]
            key_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
            for root in roots:
                try:
                    with winreg.OpenKey(root, key_path) as key:
                        i = 0
                        while True:
                            try:
                                value_name, _value, _kind = winreg.EnumValue(key, i)
                            except OSError:
                                break
                            i += 1
                            name = re.sub(r"\s*\([^)]*(?:TrueType|OpenType|All res)\)\s*$", "", str(value_name), flags=re.I).strip()
                            if name:
                                for part in re.split(r"\s*&\s*", name):
                                    part = part.strip()
                                    if part:
                                        names.add(part)
                except OSError:
                    pass

    else:
        names.update(_font_family_name(Path(path).stem) for path in _font_files())

    if os.name == "nt":
        names.update({"Arial", "Calibri", "Cambria", "Consolas", "Courier New", "Georgia", "Segoe UI",
                      "Tahoma", "Times New Roman", "Trebuchet MS", "Verdana"})
    elif not names:
        names.update({"DejaVu Sans", "Liberation Sans", "Noto Sans", "Arial", "Helvetica"})
    return sorted(names, key=str.casefold)


def _windows_text_outline(text: str, font: str, height_mm: float) -> list[list[float]]:
    text = str(text or "").replace("\r", "")
    if not text.strip():
        raise RuntimeError("Enter text first.")
    try:
        height_mm = max(1.0, min(1000.0, float(height_mm)))
    except (TypeError, ValueError):
        height_mm = 30.0

    def midpoint(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
        return ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5)

    def quad(a, b, c):
        length = ((a[0]-b[0])**2 + (a[1]-b[1])**2) ** 0.5 + ((b[0]-c[0])**2 + (b[1]-c[1])**2) ** 0.5
        steps = max(4, min(28, int(length / 55.0) + 1))
        out = []
        for i in range(1, steps + 1):
            t = i / steps
            u = 1.0 - t
            out.append((u*u*a[0] + 2*u*t*b[0] + t*t*c[0], u*u*a[1] + 2*u*t*b[1] + t*t*c[1]))
        return out

    def cubic(a, b, c, d):
        length = sum((((u[0]-v[0])**2 + (u[1]-v[1])**2) ** 0.5) for u, v in ((a,b),(b,c),(c,d)))
        steps = max(5, min(32, int(length / 50.0) + 1))
        out = []
        for i in range(1, steps + 1):
            t = i / steps
            u = 1.0 - t
            out.append((u**3*a[0] + 3*u*u*t*b[0] + 3*u*t*t*c[0] + t**3*d[0], u**3*a[1] + 3*u*u*t*b[1] + 3*u*t*t*c[1] + t**3*d[1]))
        return out

    contours: list[list[tuple[float, float]]] = []

    if os.name == "nt":
        class FIXED(ctypes.Structure):
            _fields_ = [("fract", wintypes.WORD), ("value", ctypes.c_short)]

        class POINTFX(ctypes.Structure):
            _fields_ = [("x", FIXED), ("y", FIXED)]

        class MAT2(ctypes.Structure):
            _fields_ = [("eM11", FIXED), ("eM12", FIXED), ("eM21", FIXED), ("eM22", FIXED)]

        class GLYPHMETRICS(ctypes.Structure):
            _fields_ = [
                ("gmBlackBoxX", wintypes.UINT),
                ("gmBlackBoxY", wintypes.UINT),
                ("gmptGlyphOrigin", wintypes.POINT),
                ("gmCellIncX", ctypes.c_short),
                ("gmCellIncY", ctypes.c_short),
            ]

        class TTPOLYGONHEADER(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("dwType", wintypes.DWORD), ("pfxStart", POINTFX)]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

        def fixed(value: int = 0) -> FIXED:
            v = FIXED()
            v.value = value
            v.fract = 0
            return v

        def fnum(v: FIXED) -> float:
            return float(v.value) + float(v.fract) / 65536.0

        def point(v: POINTFX, ox: float, oy: float) -> tuple[float, float]:
            return (ox + fnum(v.x), oy + fnum(v.y))

        gdi = ctypes.windll.gdi32
        gdi.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi.CreateCompatibleDC.restype = wintypes.HDC
        gdi.CreateFontW.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR]
        gdi.CreateFontW.restype = wintypes.HFONT
        gdi.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        gdi.SelectObject.restype = wintypes.HGDIOBJ
        gdi.GetGlyphOutlineW.argtypes = [wintypes.HDC, wintypes.UINT, wintypes.UINT, ctypes.POINTER(GLYPHMETRICS), wintypes.DWORD, wintypes.LPVOID, ctypes.POINTER(MAT2)]
        gdi.GetGlyphOutlineW.restype = wintypes.DWORD
        gdi.GetTextExtentPoint32W.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(SIZE)]
        gdi.GetTextExtentPoint32W.restype = wintypes.BOOL
        gdi.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        gdi.DeleteObject.restype = wintypes.BOOL
        gdi.DeleteDC.argtypes = [wintypes.HDC]
        gdi.DeleteDC.restype = wintypes.BOOL

        hdc = gdi.CreateCompatibleDC(None)
        if not hdc:
            raise RuntimeError("Could not create a Windows font drawing context.")
        hfont = None
        old = None
        try:
            face = str(font or "Segoe UI")[:31]
            hfont = gdi.CreateFontW(-1000, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0, face)
            if not hfont:
                raise RuntimeError(f"Could not open Windows font: {face}")
            old = gdi.SelectObject(hdc, hfont)
            mat = MAT2(fixed(1), fixed(0), fixed(0), fixed(1))
            line_advance = 1200.0
            for line_index, line in enumerate(text.split("\n")):
                pen_x = 0.0
                baseline_y = -line_index * line_advance
                for ch in line:
                    if ch == "\t":
                        ch = " "
                        repeats = 4
                    else:
                        repeats = 1
                    for _ in range(repeats):
                        gm = GLYPHMETRICS()
                        needed = gdi.GetGlyphOutlineW(hdc, ord(ch), 2, ctypes.byref(gm), 0, None, ctypes.byref(mat))
                        if needed != 0xFFFFFFFF and needed > 0:
                            buf = (ctypes.c_ubyte * int(needed))()
                            got = gdi.GetGlyphOutlineW(hdc, ord(ch), 2, ctypes.byref(gm), int(needed), ctypes.byref(buf), ctypes.byref(mat))
                            if got != 0xFFFFFFFF:
                                raw = bytes(buf[:int(got)])
                                pos = 0
                                header_size = ctypes.sizeof(TTPOLYGONHEADER)
                                point_size = ctypes.sizeof(POINTFX)
                                while pos + header_size <= len(raw):
                                    header = TTPOLYGONHEADER.from_buffer_copy(raw, pos)
                                    end = pos + int(header.cb)
                                    if header.cb < header_size or end > len(raw):
                                        break
                                    start = point(header.pfxStart, pen_x, baseline_y)
                                    contour = [start]
                                    current = start
                                    cur = pos + header_size
                                    while cur + 4 <= end:
                                        kind = int.from_bytes(raw[cur:cur+2], "little")
                                        count = int.from_bytes(raw[cur+2:cur+4], "little")
                                        cur += 4
                                        if count <= 0 or cur + count * point_size > end:
                                            break
                                        pts = []
                                        for j in range(count):
                                            pf = POINTFX.from_buffer_copy(raw, cur + j * point_size)
                                            pts.append(point(pf, pen_x, baseline_y))
                                        cur += count * point_size
                                        if kind == 1:
                                            contour.extend(pts)
                                            current = pts[-1]
                                        elif kind == 2 and len(pts) >= 2:
                                            for j in range(len(pts) - 1):
                                                control = pts[j]
                                                finish = midpoint(pts[j], pts[j+1]) if j < len(pts) - 2 else pts[j+1]
                                                contour.extend(quad(current, control, finish))
                                                current = finish
                                        elif kind == 3 and len(pts) >= 3:
                                            j = 0
                                            while j + 2 < len(pts):
                                                finish = pts[j+2]
                                                contour.extend(cubic(current, pts[j], pts[j+1], finish))
                                                current = finish
                                                j += 3
                                    if len(contour) >= 3:
                                        if abs(contour[-1][0] - contour[0][0]) > 1e-6 or abs(contour[-1][1] - contour[0][1]) > 1e-6:
                                            contour.append(contour[0])
                                        contours.append(contour)
                                    pos = end
                        extent = SIZE()
                        if gdi.GetTextExtentPoint32W(hdc, ch, 1, ctypes.byref(extent)):
                            pen_x += float(extent.cx)
                        elif needed != 0xFFFFFFFF:
                            pen_x += float(gm.gmCellIncX)
                        else:
                            pen_x += 350.0
        finally:
            if old:
                gdi.SelectObject(hdc, old)
            if hfont:
                gdi.DeleteObject(hfont)
            gdi.DeleteDC(hdc)

    else:
        if BasePen is None:
            raise RuntimeError("Text outlines on Linux/macOS need the fonttools package (pip install fonttools).")

        ft =_open_font(*_find_font_path(font))
        glyph_set = ft.getGlyphSet()
        cmap = ft.getBestCmap() or {}
        font_scale = 1000.0 / float(ft["head"].unitsPerEm)
        advance_map = ft["hmtx"].metrics
        line_step = 1200.0

        class FlatPen(BasePen):
            def __init__(self, glyphs, xoffset, yoffset):
                super().__init__(glyphs)
                self.xoffset, self.yoffset = xoffset, yoffset
                self.path = []

            def point(self, v):
                return (v[0] * font_scale + self.xoffset, v[1] * font_scale + self.yoffset)

            def _moveTo(self, p):
                self._finish()
                self.path = [self.point(p)]

            def _lineTo(self, p):
                self.path.append(self.point(p))

            def _qCurveToOne(self, p1, p2):
                if self.path:
                    self.path.extend(quad(self.path[-1], self.point(p1), self.point(p2)))

            def _curveToOne(self, p1, p2, p3):
                if self.path:
                    self.path.extend(cubic(self.path[-1], self.point(p1), self.point(p2), self.point(p3)))

            def _closePath(self):
                self._finish(True)

            def _endPath(self):
                self._finish(False)

            def _finish(self, close=True):
                if len(self.path) >= 2:
                    if close and self.path[-1] != self.path[0]:
                        self.path.append(self.path[0])
                    contours.append(self.path)
                self.path = []

        for line_no, line in enumerate(text.split("\n")):
            x = 0.0
            y = -line_no * line_step
            for ch in line.replace("\t", "    "):
                glyph_name = cmap.get(ord(ch), ".notdef")
                if glyph_name not in glyph_set:
                    glyph_name = ".notdef"
                pen = FlatPen(glyph_set, x, y)
                glyph_set[glyph_name].draw(pen)
                pen._finish()
                x += advance_map.get(glyph_name, (500, 0))[0] * font_scale

    if not contours:
        raise RuntimeError("The selected text produced no outline geometry.")

    xs = [pt[0] for contour in contours for pt in contour]
    ys = [pt[1] for contour in contours for pt in contour]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    glyph_height = max_y - min_y
    if glyph_height <= 1e-9:
        raise RuntimeError("The selected text produced zero-height geometry.")
    scale = height_mm / glyph_height

    segments: list[list[float]] = []
    for contour in contours:
        for a, b in zip(contour, contour[1:]):
            if abs(a[0]-b[0]) + abs(a[1]-b[1]) <= 1e-7:
                continue
            segments.append([
                round((a[0] - min_x) * scale, 6),
                round((a[1] - min_y) * scale, 6),
                round((b[0] - min_x) * scale, 6),
                round((b[1] - min_y) * scale, 6),
            ])
    if not segments:
        raise RuntimeError("The selected text produced no laser paths.")
    return segments


FONT_EXTENSIONS = (".ttf", ".otf", ".ttc")
FONT_REGULAR_SUFFIX = re.compile(r"[-_]?(regular|book|roman|normal|r|variable.*|\[.*\])?", re.I)
FONT_STYLE_WORDS = re.compile(r"[-_ ]?(regular|bold|italic|oblique|light|medium|thin|black|book|roman|condensed|semibold|extrabold|extralight|demi|heavy)+.*$", re.I)


def _font_directories() -> list[Path]:
    home = Path.home()
    folders = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".fonts",
               home / ".local" / "share" / "fonts", Path("/Library/Fonts"),
               Path("/System/Library/Fonts"), home / "Library" / "Fonts"]
    return [folder for folder in folders if folder.is_dir()]


@functools.lru_cache(maxsize=1)
def _font_files() -> tuple[str, ...]:
    return tuple(sorted(os.path.join(root, name) for folder in _font_directories()
                        for root, _dirs, files in os.walk(folder) for name in files
                        if name.lower().endswith(FONT_EXTENSIONS)))


def _font_family_name(stem: str) -> str:
    family = FONT_STYLE_WORDS.sub("", stem) or stem
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", family).strip()


@functools.lru_cache(maxsize=32)
def _find_font_path(font_name: str) -> tuple[str, int]:
    """Return the font file and collection index that best match a font family name."""
    key = re.sub(r"\s+", "", font_name or "").lower()
    files = _font_files()
    stems = {path: re.sub(r"\s+", "", Path(path).stem).lower() for path in files}
    matches = [path for path in files if key and key in stems[path]]
    if matches:
        def rank(path: str) -> tuple[bool, int]:
            return not FONT_REGULAR_SUFFIX.fullmatch(stems[path].replace(key, "", 1)), len(stems[path])
        return min(matches, key=rank), 0
    for fallback in ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "NotoSans-Regular.ttf", "Arial.ttf", "Helvetica.ttc"):
        for path in files:
            if Path(path).name == fallback:
                return path, 0
    if files:
        return files[0], 0
    raise RuntimeError("No installed TrueType/OpenType font file was found.")


@functools.lru_cache(maxsize=8)
def _open_font(path: str, index: int):
    return TTFont(path, fontNumber=index, lazy=True)


def _http_bytes(method: str, url: str, data: bytes | None = None,
                content_type: str | None = None, timeout: float = 12.0,
                extra_headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    headers = {"User-Agent": f"Laserca/{LASERCA_VERSION}"}
    if content_type:
        headers["Content-Type"] = content_type
    if extra_headers:
        headers.update({str(k): str(v) for k, v in extra_headers.items() if v is not None})
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(getattr(resp, "status", 200) or 200), resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read() if hasattr(exc, "read") else b""
        raise RuntimeError(f"HTTP {exc.code}: {body.decode('utf-8', errors='replace')[:500]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {getattr(exc, 'reason', exc)}") from exc


def _rrf_error_code(body: bytes) -> int:
    try:
        obj = json.loads(body.decode("utf-8", errors="replace") or "{}")
        return int(obj.get("err", 0)) if isinstance(obj, dict) else 0
    except Exception:
        return 0


def _duet_connect(host: str, password: str) -> tuple[str, str]:
    """Return (connection_type, base_url), where type is rrf or dsf."""
    base = _duet_base_url(host)
    pw = password if password else "reprap"
    rrf_url = base + "rr_connect?password=" + urllib.parse.quote(pw, safe="") + "&" + urllib.parse.quote(_duet_timestamp(), safe="=:-T")
    try:
        _, body = _http_bytes("GET", rrf_url)
    except RuntimeError as rrf_transport_error:
        try:
            _http_bytes("GET", base + "machine/status")
            return "dsf", base
        except Exception:
            raise rrf_transport_error
    err = _rrf_error_code(body)
    if err == 0:
        return "rrf", base
    if err == 1:
        raise RuntimeError("Duet rejected the password / API key.")
    if err == 2:
        raise RuntimeError("Duet has no resources for a new RRF connection.")
    raise RuntimeError(f"Duet rr_connect returned error {err}.")


def _duet_disconnect(kind: str, base: str) -> None:
    if kind != "rrf":
        return
    try:
        _http_bytes("GET", base + "rr_disconnect", timeout=4.0)
    except Exception:
        pass


def _duet_homing_status(host: str, password: str) -> dict:
    kind, base = _duet_connect(host, password)
    try:
        axes = []
        if kind == "dsf":
            try:
                _, body = _http_bytes("GET", base + "machine/model", timeout=8.0)
            except Exception:
                _, body = _http_bytes("GET", base + "machine/status", timeout=8.0)
            obj = json.loads(body.decode("utf-8", errors="replace") or "{}")
            axes = ((obj.get("move") or {}).get("axes") or []) if isinstance(obj, dict) else []
        else:
            try:
                url = base + "rr_model?key=" + urllib.parse.quote("move.axes", safe="") + "&flags=v"
                _, body = _http_bytes("GET", url, timeout=8.0)
                obj = json.loads(body.decode("utf-8", errors="replace") or "{}")
                axes = obj.get("result", []) if isinstance(obj, dict) else []
            except Exception:
                _, body = _http_bytes("GET", base + "rr_status?type=2", timeout=8.0)
                obj = json.loads(body.decode("utf-8", errors="replace") or "{}")
                homed = (((obj.get("coords") or {}).get("axesHomed")) or []) if isinstance(obj, dict) else []
                axes = [{"letter": chr(88 + i), "homed": bool(v)} for i, v in enumerate(homed[:3])]
        if not isinstance(axes, list):
            axes = []
        status = {}
        limits = {}
        for i, axis in enumerate(axes):
            if not isinstance(axis, dict):
                continue
            letter = str(axis.get("letter") or (chr(88 + i) if i < 3 else "")).upper()
            if letter:
                status[letter] = bool(axis.get("homed", False))
                try:
                    axis_min = float(axis.get("min"))
                    axis_max = float(axis.get("max"))
                    if axis_max > axis_min:
                        limits[letter] = {"min": axis_min, "max": axis_max}
                except (TypeError, ValueError):
                    pass
        # Origin of the active workplace (G10 L2 / G10 L20) in machine coordinates. G90 moves run relative to it.
        offsets = {}
        if any(isinstance(axis, dict) and "workplaceOffsets" in axis for axis in axes):
            if kind == "dsf":
                workplace = (obj.get("move") or {}).get("workplaceNumber", 0)
            else:
                url = base + "rr_model?key=" + urllib.parse.quote("move.workplaceNumber", safe="") + "&flags=v"
                _, body = _http_bytes("GET", url, timeout=8.0)
                workplace = (json.loads(body.decode("utf-8", errors="replace") or "{}") or {}).get("result", 0)
            workplace = int(workplace or 0)
            for i, axis in enumerate(axes):
                letter = str(axis.get("letter") or (chr(88 + i) if i < 3 else "")).upper() if isinstance(axis, dict) else ""
                values = axis.get("workplaceOffsets") if letter in ("X", "Y") else None
                if isinstance(values, list) and 0 <= workplace < len(values):
                    offsets[letter] = float(values[workplace])
        xy_known = "X" in status and "Y" in status
        xy_homed = bool(status.get("X") and status.get("Y")) if xy_known else False
        return {"homed": xy_homed, "axes": status, "limits": limits, "known": xy_known, "kind": kind, "offsets": offsets}
    finally:
        _duet_disconnect(kind, base)


def _duet_send_code(host: str, password: str, code: str) -> str:
    kind, base = _duet_connect(host, password)
    try:
        if kind == "dsf":
            _http_bytes("POST", base + "machine/code", code.encode("utf-8"), "text/plain; charset=utf-8")
        else:
            url = base + "rr_gcode?gcode=" + urllib.parse.quote(code, safe="")
            _, body = _http_bytes("GET", url)
            err = _rrf_error_code(body)
            if err:
                raise RuntimeError(f"Duet rr_gcode returned error {err}.")
        return kind
    finally:
        _duet_disconnect(kind, base)


def _duet_upload(host: str, password: str, filename: str, gcode: str, start: bool) -> str:
    filename = Path(str(filename or "laser_job.gcode")).name
    if not filename.lower().endswith((".gcode", ".g", ".nc")):
        filename += ".gcode"
    kind, base = _duet_connect(host, password)
    try:
        payload = gcode.encode("utf-8")
        if kind == "dsf":
            url = base + "machine/file/gcodes/" + urllib.parse.quote(filename, safe="")
            status, _ = _http_bytes("PUT", url, payload, "application/octet-stream", timeout=60.0)
            if status not in (200, 201, 204):
                raise RuntimeError(f"DSF upload returned HTTP {status}.")
        else:
            url = (base + "rr_upload?name=0:/gcodes/" + urllib.parse.quote(filename, safe="") +
                   "&" + urllib.parse.quote(_duet_timestamp(), safe="=:-T"))
            _, body = _http_bytes("POST", url, payload, "application/octet-stream", timeout=60.0)
            err = _rrf_error_code(body)
            if err:
                raise RuntimeError(f"Duet rr_upload returned error {err}.")
        if start:
            cmd = f'M32 "0:/gcodes/{filename}"'
            if kind == "dsf":
                _http_bytes("POST", base + "machine/code", cmd.encode("utf-8"), "text/plain; charset=utf-8")
            else:
                _, body = _http_bytes("GET", base + "rr_gcode?gcode=" + urllib.parse.quote(cmd, safe=""))
                err = _rrf_error_code(body)
                if err:
                    raise RuntimeError(f"Duet rejected file start (err={err}).")
        return filename
    finally:
        _duet_disconnect(kind, base)


def _base_url(host: str) -> str:
    host = str(host or "").strip()
    if not host:
        raise RuntimeError("Enter the machine hostname, IP or URL.")
    if not host.lower().startswith(("http://", "https://")):
        host = "http://" + host
    return host.rstrip("/") + "/"


def _api_headers(api_key: str) -> dict[str, str]:
    key = str(api_key or "").strip()
    if not key:
        return {}
    return {"X-Api-Key": key, "Authorization": "Bearer " + key}


def _multipart(fields: dict[str, str], file_field: str, filename: str, payload: bytes) -> tuple[bytes, str]:
    boundary = "----LasercaBoundary" + str(int(time.time() * 1000))
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode("utf-8"))
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode("utf-8"))
    parts.append(payload)
    parts.append(f"\r\n--{boundary}--\r\n".encode("ascii"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _octoprint_test(host: str, api_key: str) -> str:
    base = _base_url(host)
    _http_bytes("GET", base + "api/version", timeout=8.0, extra_headers=_api_headers(api_key))
    return base


def _octoprint_send(host: str, api_key: str, code: str) -> None:
    base = _base_url(host)
    body = json.dumps({"command": code}).encode("utf-8")
    _http_bytes("POST", base + "api/printer/command", body, "application/json", extra_headers=_api_headers(api_key))


def _octoprint_upload(host: str, api_key: str, filename: str, gcode: str, start: bool) -> str:
    base = _base_url(host)
    filename = Path(str(filename or "laser_job.gcode")).name
    if not filename.lower().endswith((".gcode", ".g", ".nc", ".tap")):
        filename += ".gcode"
    fields = {"select": "true" if start else "false", "print": "true" if start else "false"}
    body, ctype = _multipart(fields, "file", filename, gcode.encode("utf-8"))
    _http_bytes("POST", base + "api/files/local", body, ctype, timeout=60.0, extra_headers=_api_headers(api_key))
    return filename


def _octoprint_job(host: str, api_key: str, action: str) -> None:
    base = _base_url(host)
    if action == "pause":
        payload = {"command": "pause", "action": "pause"}
    elif action == "resume":
        payload = {"command": "pause", "action": "resume"}
    elif action in ("stop", "cancel"):
        payload = {"command": "cancel"}
    else:
        return
    _http_bytes("POST", base + "api/job", json.dumps(payload).encode("utf-8"), "application/json", extra_headers=_api_headers(api_key))


def _moonraker_test(host: str, api_key: str) -> str:
    base = _base_url(host)
    _http_bytes("GET", base + "server/info", timeout=8.0, extra_headers=_api_headers(api_key))
    return base


def _moonraker_send(host: str, api_key: str, code: str) -> None:
    base = _base_url(host)
    url = base + "printer/gcode/script?script=" + urllib.parse.quote(code, safe="")
    _http_bytes("POST", url, b"", "application/octet-stream", extra_headers=_api_headers(api_key))


def _moonraker_upload(host: str, api_key: str, filename: str, gcode: str, start: bool) -> str:
    base = _base_url(host)
    filename = Path(str(filename or "laser_job.gcode")).name
    if not filename.lower().endswith((".gcode", ".g", ".nc", ".tap")):
        filename += ".gcode"
    body, ctype = _multipart({"root": "gcodes", "path": ""}, "file", filename, gcode.encode("utf-8"))
    _http_bytes("POST", base + "server/files/upload", body, ctype, timeout=60.0, extra_headers=_api_headers(api_key))
    if start:
        url = base + "printer/print/start?filename=" + urllib.parse.quote(filename, safe="")
        _http_bytes("POST", url, b"", "application/octet-stream", extra_headers=_api_headers(api_key))
    return filename


def _moonraker_job(host: str, api_key: str, action: str) -> None:
    base = _base_url(host)
    ep = {"pause": "printer/print/pause", "resume": "printer/print/resume", "stop": "printer/print/cancel", "cancel": "printer/print/cancel"}.get(action)
    if ep:
        _http_bytes("POST", base + ep, b"", "application/octet-stream", extra_headers=_api_headers(api_key))


def _remote_test_host(host_type: str, host: str, api_key: str) -> tuple[str, str]:
    kind = str(host_type or "duet").lower()
    if kind == "octoprint":
        return kind, _octoprint_test(host, api_key)
    if kind == "moonraker":
        return kind, _moonraker_test(host, api_key)
    connection_kind, base = _duet_connect(host, api_key)
    _duet_disconnect(connection_kind, base)
    return "duet", base


def _remote_upload(host_type: str, host: str, api_key: str, filename: str, gcode: str, start: bool) -> str:
    kind = str(host_type or "duet").lower()
    if kind == "octoprint":
        return _octoprint_upload(host, api_key, filename, gcode, start)
    if kind == "moonraker":
        return _moonraker_upload(host, api_key, filename, gcode, start)
    return _duet_upload(host, api_key, filename, gcode, start)


def _remote_send(host_type: str, host: str, api_key: str, code: str, job_control: str = "") -> str:
    kind = str(host_type or "duet").lower()
    if kind == "octoprint":
        if job_control in ("pause", "resume", "stop", "cancel"):
            _octoprint_job(host, api_key, job_control)
        else:
            _octoprint_send(host, api_key, code)
        return kind
    if kind == "moonraker":
        if job_control in ("pause", "resume", "stop", "cancel"):
            _moonraker_job(host, api_key, job_control)
        else:
            _moonraker_send(host, api_key, code)
        return kind
    return _duet_send_code(host, api_key, code)


# Ruida DSP controllers (RDC644x and compatible) run a binary job instead of G-code.
# The command set, value encodings, byte scrambling and UDP handshake follow the
# published reverse-engineering work (MeerK40t ruida module, MIT licence; kkaempf/ruida).
# Coordinates are micrometres from the machine home, power is a 14-bit fraction of
# 100 %, speed is micrometres per second.
GERBER_PATTERNS = ("*.gbr;*.ger;*.gbx;*.gtl;*.gbl;*.gts;*.gbs;*.gto;*.gbo;*.gtp;*.gbp;*.gko;*.gml;*.gm1;*.gm2;*.gm3;"
                   "*.g1;*.g2;*.g3;*.g4;*.art;*.pho;*.cmp;*.sol;*.stc;*.sts;*.plc;*.pls;*.crc;*.crs")
GERBER_SUFFIXES = frozenset(pattern[1:] for pattern in GERBER_PATTERNS.split(";"))
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp", ".gif": "image/gif",
              ".webp": "image/webp"}
IMAGE_PATTERNS = ";".join("*" + suffix for suffix in IMAGE_MIME)
IMPORT_PATTERNS = "*.dxf;*.svg;*.rd;" + IMAGE_PATTERNS + ";" + GERBER_PATTERNS


def _import_kind(file: Path, text: str) -> str:
    """'dxf', 'svg' or 'gerber' for a file chosen with Import, by extension first and content second."""
    suffix = file.suffix.lower()
    if suffix == ".dxf":
        return "dxf"
    if suffix == ".svg":
        return "svg"
    if suffix in GERBER_SUFFIXES:
        return "gerber"
    head = text[:8000]
    if re.search(r"<svg[\s>]", head, re.IGNORECASE):
        return "svg"
    if re.search(r"%(?:FS|MO|AD|LP)|\bD0?[123]\*", head):
        return "gerber"
    if re.match(r"\s*0\s*\r?\n\s*(?:SECTION|\$)", head) or re.search(r"\n\s*ENTITIES\s*\r?\n", head):
        return "dxf"
    raise ValueError(f"{file.name} is not a DXF or SVG drawing, a Gerber file, a Ruida job (.rd) or a picture.")


RUIDA_PORT = 50200
RUIDA_LISTEN_PORT = 40200
RUIDA_MAGICS = (0x88, 0x11, 0x38)
RUIDA_HOME_CORNERS = ("top-right", "top-left", "bottom-left", "bottom-right")
RUIDA_ACK = 0xCC
RUIDA_NAK = 0xCF
RUIDA_ENQ = 0xCE
RUIDA_PACKET_BYTES = 1000
RUIDA_ACK_WAIT_S = 3.0
RUIDA_CONTROL = {"stop": b"\xD8\x01", "emergency": b"\xD8\x01", "cancel": b"\xD8\x01",
                 "pause": b"\xD8\x02", "resume": b"\xD8\x03"}
_GCODE_WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
_GCODE_COMMENT = re.compile(r"\([^)]*\)|;.*")


class RuidaError(RuntimeError):
    pass


def _ruida_swizzle_byte(b: int, magic: int) -> int:
    b ^= (b >> 7) & 0xFF
    b ^= (b << 7) & 0xFF
    b ^= (b >> 7) & 0xFF
    b ^= magic
    return (b + 1) & 0xFF


def _ruida_unswizzle_byte(b: int, magic: int) -> int:
    b = (b - 1) & 0xFF
    b ^= magic
    b ^= (b >> 7) & 0xFF
    b ^= (b << 7) & 0xFF
    b ^= (b >> 7) & 0xFF
    return b


@functools.lru_cache(maxsize=8)
def _ruida_tables(magic: int) -> tuple[bytes, bytes]:
    return (bytes(_ruida_swizzle_byte(b, magic) for b in range(256)),
            bytes(_ruida_unswizzle_byte(b, magic) for b in range(256)))


def _ruida_swizzle(data: bytes, magic: int) -> bytes:
    return bytes(data).translate(_ruida_tables(magic)[0])


def _ruida_unswizzle(data: bytes, magic: int) -> bytes:
    return bytes(data).translate(_ruida_tables(magic)[1])


def _rd14(value: float) -> bytes:
    v = int(round(value))
    return bytes(((v >> 7) & 0x7F, v & 0x7F))


def _rd32(value: float) -> bytes:
    v = int(round(value))
    return bytes(((v >> 28) & 0x7F, (v >> 21) & 0x7F, (v >> 14) & 0x7F, (v >> 7) & 0x7F, v & 0x7F))


def _rd_power(percent: float) -> bytes:
    return _rd14(max(0.0, min(100.0, percent)) * 16383 / 100.0)


def _rd_speed(mm_per_s: float) -> bytes:
    return _rd32(mm_per_s * 1000.0)


def _ruida_magic(value: object) -> int:
    try:
        magic = int(str(value), 0) if isinstance(value, str) else int(value)
    except (TypeError, ValueError):
        magic = RUIDA_MAGICS[0]
    if magic not in RUIDA_MAGICS:
        raise RuidaError(f"Unsupported Ruida scramble key 0x{magic:02X}; use 0x88, 0x11 or 0x38.")
    return magic


def _gcode_moves(text: str, s_max: float, relative: bool = False,
                 lines: list[int] | None = None) -> list[tuple[bool, float, float, float, float]]:
    """XY moves of a G-code program as (cut, x, y, speed mm/s, power %), in millimetres. With relative=True the
    program must use G91 and the positions are measured from where it starts (the head position).
    When lines is given, the G-code line number of every move is appended to it."""
    s_max = float(s_max) if float(s_max or 0) > 0 else 255.0
    absolute, scale, motion = True, 1.0, 0
    x = y = 0.0
    feed, spindle, laser_on = 1000.0, 0.0, False
    moves: list[tuple[bool, float, float, float, float]] = []
    for number, raw in enumerate(str(text).splitlines(), 1):
        line = _GCODE_COMMENT.sub("", raw).strip().upper()
        if not line or not re.match(r"[A-Z]\s*[-+]?[\d.]", line):
            continue
        words: dict[str, list[float]] = {}
        for letter, value in _GCODE_WORD.findall(line):
            words.setdefault(letter, []).append(float(value))
        for g in words.get("G", []):
            code = round(g, 1)
            if code in (0, 1, 2, 3):
                motion = int(code)
            elif code == 20:
                scale = 25.4
            elif code == 21:
                scale = 1.0
            elif code == 90:
                absolute = True
            elif code == 91:
                absolute = False
        for m in words.get("M", []):
            if m in (3, 4):
                laser_on = True
            elif m in (5, 2, 30):
                laser_on = False
        if "S" in words:
            spindle = words["S"][-1]
        if "F" in words:
            feed = words["F"][-1] * scale
        if "X" not in words and "Y" not in words:
            continue
        # X/Y words of M201, G28, G92 and similar lines are parameters, not a target position.
        if any(round(g, 1) not in (0, 1, 2, 3, 20, 21, 90, 91) for g in words.get("G", [])) or \
                any(m not in (3, 4, 5) for m in words.get("M", [])):
            continue
        if absolute == relative:
            raise RuidaError(f"Line {number}: absolute coordinates (G90) do not match Start from: Current head position. "
                             "Generate the G-code again." if relative else
                             f"Line {number}: relative coordinates (G91) need Start from: Current head position. "
                             "Generate the G-code again.")
        if relative:
            tx = x + (words["X"][-1] * scale if "X" in words else 0.0)
            ty = y + (words["Y"][-1] * scale if "Y" in words else 0.0)
        else:
            tx = words["X"][-1] * scale if "X" in words else x
            ty = words["Y"][-1] * scale if "Y" in words else y
        cut = motion != 0 and laser_on and spindle > 0
        speed = max(feed, 0.001) / 60.0
        power = max(0.0, min(100.0, spindle / s_max * 100.0))
        if motion in (2, 3):
            if "R" in words or ("I" not in words and "J" not in words):
                raise RuidaError(f"Line {number}: arcs are supported with I/J centre offsets only.")
            cx = x + (words["I"][-1] * scale if "I" in words else 0.0)
            cy = y + (words["J"][-1] * scale if "J" in words else 0.0)
            radius = math.hypot(x - cx, y - cy)
            a0 = math.atan2(y - cy, x - cx)
            a1 = math.atan2(ty - cy, tx - cx)
            sweep = a1 - a0
            if motion == 2 and sweep >= -1e-12:
                sweep -= 2 * math.pi
            elif motion == 3 and sweep <= 1e-12:
                sweep += 2 * math.pi
            step = 2 * math.acos(max(-1.0, 1 - 0.01 / radius)) if radius > 0.01 else math.pi / 2
            count = max(1, min(720, math.ceil(abs(sweep) / max(step, 1e-3))))
            for i in range(1, count):
                a = a0 + sweep * i / count
                moves.append((cut, cx + radius * math.cos(a), cy + radius * math.sin(a), speed, power))
        moves.append((cut, tx, ty, speed, power))
        if lines is not None:
            lines.extend([number] * (len(moves) - len(lines)))
        x, y = tx, ty
    return moves


class RuidaJob(NamedTuple):
    """A Ruida job measured from the head position.

    Ruida controllers such as the RDLC320 run a job with the current-position reference point (D8 12): job
    coordinate 0,0 is wherever the head is when the job starts, and after the job the controller usually takes
    the head back there. Moves sent in front of a job are ignored. So every position is written as an offset from
    the head: from the selected job origin (Start from: Current head position), or from the head position that
    Laserca reads from the controller just before sending (Start from: Machine 0,0)."""
    commands: list[bytes]
    low: tuple[int, int]  # smallest job coordinates along the controller axes, um from the head
    high: tuple[int, int]  # largest job coordinates
    relative: bool  # Start from: Current head position


def _ruida_job(moves: list[tuple[bool, float, float, float, float]], bounds: dict, home_corner: str,
               relative: bool = False, head: tuple[int, int] = (0, 0)) -> RuidaJob:
    """Ruida job for the moves; machine bounds in millimetres map Laserca X/Y to the controller axes.
    relative=False: the moves are machine positions and head is the head position in controller coordinates
    (um from the home corner). relative=True: the moves are already measured from the head."""
    cuts = [i for i, move in enumerate(moves) if move[0]]
    if not cuts:
        raise RuidaError("The G-code contains no laser-on moves to send.")
    first_cut, last_cut = cuts[0], cuts[-1]
    # Travel before the first cut only says where that cut starts; travel after the last cut is left out,
    # because the controller takes the head back to the start of the job itself.
    moves = moves[max(first_cut - 1, 0):last_cut + 1]
    corner = home_corner if home_corner in RUIDA_HOME_CORNERS else RUIDA_HOME_CORNERS[0]
    min_x, max_x = float(bounds.get("minX", 0)), float(bounds.get("maxX", 0))
    min_y, max_y = float(bounds.get("minY", 0)), float(bounds.get("maxY", 0))
    if not relative and (max_x <= min_x or max_y <= min_y):
        raise RuidaError("The machine bed size is unknown, so Ruida coordinates cannot be calculated.")

    def native(x: float, y: float) -> tuple[int, int]:
        if relative:  # offsets from the head; the controller axes point away from the home corner
            nx = -x if corner.endswith("right") else x
            ny = -y if corner.startswith("top") else y
        else:
            nx = (max_x - x) if corner.endswith("right") else (x - min_x)
            ny = (max_y - y) if corner.startswith("top") else (y - min_y)
        return int(round(nx * 1000)), int(round(ny * 1000))

    hx, hy = (0, 0) if relative else head
    points = [(cut, nx - hx, ny - hy, speed, power) for cut, (nx, ny), speed, power in
              ((cut, native(x, y), speed, power) for cut, x, y, speed, power in moves)]
    xs = [p[1] for p in points]
    ys = [p[2] for p in points]
    lo_x, hi_x, lo_y, hi_y = min(xs), max(xs), min(ys), max(ys)
    first = next(p for p in points if p[0])
    speed, power = first[3], first[4]

    def xy(code: bytes, x: int, y: int) -> bytes:
        return code + _rd32(x) + _rd32(y)

    job = [
        b"\xD8\x12", b"\xF0", b"\xF1\x02\x00", b"\xD8\x00",
        b"\xE7\x06" + _rd32(0) + _rd32(0), b"\xE7\x38\x00",
        xy(b"\xE7\x03", hi_x, lo_y), xy(b"\xE7\x07", lo_x, hi_y),
        xy(b"\xE7\x50", hi_x, lo_y), xy(b"\xE7\x51", lo_x, hi_y),
        b"\xE7\x04" + b"".join(_rd14(v) for v in (1, 1, 0, 0, 0, 0, 0)), b"\xE7\x05\x00",
        b"\xC9\x04\x00" + _rd_speed(speed),
        b"\xC6\x31\x00" + _rd_power(power), b"\xC6\x32\x00" + _rd_power(power),
        b"\xC6\x41\x00" + _rd_power(power), b"\xC6\x42\x00" + _rd_power(power),
        b"\xCA\x06\x00" + _rd32(0), b"\xCA\x41\x00\x00",
        xy(b"\xE7\x52\x00", lo_x, lo_y), xy(b"\xE7\x53\x00", hi_x, hi_y),
        xy(b"\xE7\x61\x00", lo_x, lo_y), xy(b"\xE7\x62\x00", hi_x, hi_y),
        b"\xCA\x22\x00",
        b"\xE7\x54\x00" + _rd32(0), b"\xE7\x54\x01" + _rd32(0),
        b"\xE7\x55\x00" + _rd32(0), b"\xE7\x55\x01" + _rd32(0),
        xy(b"\xF1\x03", 0, 0), b"\xE7\x0A" + _rd32(0),
        b"\xEA\x00", b"\xE7\x60\x00", b"\xE7\x0B\x00",
        xy(b"\xE7\x13", lo_x, lo_y), xy(b"\xE7\x17", hi_x, hi_y), xy(b"\xE7\x23", 0, 0), b"\xE7\x24\x00",
        b"\xE7\x08" + b"".join(_rd14(v) for v in (1, 1, 0, 1123, -3328, 4, 3480)),
        b"\xCA\x02\x00", b"\xCA\x01\x10", b"\xC9\x02" + _rd_speed(speed),
        b"\xC6\x12" + _rd32(0), b"\xC6\x13" + _rd32(0),
        b"\xC6\x01" + _rd_power(power), b"\xC6\x02" + _rd_power(power),
        b"\xC6\x21" + _rd_power(power), b"\xC6\x22" + _rd_power(power),
        b"\xCA\x03\x01",
    ]
    for cut, x, y, move_speed, move_power in points:
        if cut:
            if abs(move_speed - speed) > 1e-6:
                job.append(b"\xC9\x02" + _rd_speed(move_speed))
                speed = move_speed
            if abs(move_power - power) > 1e-6:
                job += [b"\xC6\x02" + _rd_power(move_power), b"\xC6\x01" + _rd_power(move_power)]
                power = move_power
        job.append(xy(b"\xA8" if cut else b"\x88", x, y))
    job += [b"\xE7\x00", b"\xCA\x01\x00", b"\xCA\x01\x30"]
    total = sum(sum(command) for command in job)
    job += [b"\xE5\x05" + _rd32(total + 0xD7), b"\xD7"]
    return RuidaJob(job, (lo_x, lo_y), (hi_x, hi_y), relative)


def _ruida_job_from_gcode(gcode: str, options: dict, head: tuple[int, int] = (0, 0),
                          sources: list[int] | None = None) -> RuidaJob:
    """Ruida job for the G-code. For Start from: Machine 0,0, head is the head position in controller
    coordinates; the default, the home corner, is what a saved .rd file and the preview assume.
    When sources is given, it gets one entry per job command: the G-code line of a move, 0 for other commands."""
    bounds = options.get("bounds") if isinstance(options.get("bounds"), dict) else {}
    relative = options.get("startFrom") == "current"
    lines: list[int] = []
    moves = _gcode_moves(gcode, options.get("sMax", 255), relative, lines)
    job = _ruida_job(moves, bounds, str(options.get("homeCorner", RUIDA_HOME_CORNERS[0])), relative, head)
    if sources is not None:
        # The move commands follow the moves in order, from the travel before the first cut (see _ruida_job).
        start = max(next(i for i, move in enumerate(moves) if move[0]) - 1, 0)
        move_lines = iter(lines[start:])
        sources.extend(next(move_lines) if command[0] in (0x88, 0xA8) else 0 for command in job.commands)
    return job


def _ruida_read_head(ask) -> tuple[int, int]:
    """Head position in controller coordinates (um from the home corner); ask sends a memory read and returns the reply."""
    status = _ruida_reply_value(ask(RUIDA_STATUS_REQUEST), RUIDA_MEM_STATUS)
    if status is not None and status & RUIDA_STATUS_BUSY:
        raise RuidaError("The machine is still moving or running a job. Start again when it has stopped.")
    nx = _ruida_reply_value(ask(RUIDA_GET + RUIDA_MEM_X), RUIDA_MEM_X)
    ny = _ruida_reply_value(ask(RUIDA_GET + RUIDA_MEM_Y), RUIDA_MEM_Y)
    if nx is None or ny is None:
        raise RuidaError("The controller did not report the head position, so the job cannot be placed. "
                         "Check the connection and the scramble key.")
    return nx, ny


def _ruida_check_bed(job: RuidaJob, options: dict, head: tuple[int, int]) -> None:
    """Raise RuidaError when the job, run from a head at head (controller coordinates), reaches outside the bed."""
    _corner, min_x, max_x, min_y, max_y = _ruida_frame(options)
    limit_x, limit_y = int(round((max_x - min_x) * 1000)), int(round((max_y - min_y) * 1000))
    x0, y0 = head[0] + job.low[0], head[1] + job.low[1]
    x1, y1 = head[0] + job.high[0], head[1] + job.high[1]
    slack = 10  # um
    if x0 < -slack or y0 < -slack or x1 > limit_x + slack or y1 > limit_y + slack:
        (ax, ay), (bx, by) = _ruida_laserca_xy(x0, y0, options), _ruida_laserca_xy(x1, y1, options)
        where = f"X{min(ax, bx):.1f}..{max(ax, bx):.1f} Y{min(ay, by):.1f}..{max(ay, by):.1f}"
        if job.relative:
            raise RuidaError(f"From the current head position the job reaches outside the machine bed ({where}). "
                             "Move the head or choose another job origin.")
        raise RuidaError(f"The job reaches outside the machine bed ({where}). Move it onto the bed.")


def _ruida_job_for_head(gcode: str, options: dict, ask) -> tuple[RuidaJob, tuple[float, float]]:
    """Read the head position and build the job that is sent from it (see RuidaJob). ask sends a memory read.
    Returns the job and the head position in Laserca mm; refuses a busy machine and a job outside the bed."""
    head = _ruida_read_head(ask)
    job = _ruida_job_from_gcode(gcode, options, head)
    _ruida_check_bed(job, options, head)
    return job, _ruida_laserca_xy(head[0], head[1], options)


def _ruida_start_note(job: RuidaJob, head: tuple[float, float]) -> str:
    """Console line about where the job starts (head position in Laserca mm)."""
    where = ("the selected job origin is at the head" if job.relative
             else "the job is measured from the head, so it lands where the editor shows it")
    return f"[RUIDA] Head at X{head[0]:.3f} Y{head[1]:.3f}; {where}"


def _ruida_file_bytes(gcode: str, options: dict) -> bytes:
    return _ruida_swizzle(b"".join(_ruida_job_from_gcode(gcode, options).commands), _ruida_magic(options.get("magic")))


def _ruida_packets(job: list[bytes], limit: int = RUIDA_PACKET_BYTES) -> list[bytes]:
    packets, current = [], b""
    for command in job:
        if current and len(current) + len(command) > limit:
            packets.append(current)
            current = b""
        current += command
    if current:
        packets.append(current)
    return packets


def _ruida_host(host: str) -> str:
    text = str(host or "").strip()
    if not text:
        raise RuidaError("Enter the IP address of the Ruida controller.")
    name = urllib.parse.urlsplit(text if "://" in text else "udp://" + text).hostname
    if not name:
        raise RuidaError(f"Invalid Ruida controller address: {text}")
    return name


RUIDA_GET = b"\xDA\x00"  # read memory: address(2); the reply is DA 01, address(2), value(5)
RUIDA_MEM_STATUS = b"\x04\x00"
RUIDA_MEM_X = b"\x04\x21"
RUIDA_MEM_Y = b"\x04\x31"
RUIDA_STATUS_REQUEST = RUIDA_GET + RUIDA_MEM_STATUS
RUIDA_STATUS_BUSY = 0x01000001  # status bits: moving (0x01000000) and job running (0x01)
RUIDA_HOME_XY = b"\xD8\x2A"
RUIDA_RAPID_XY = b"\xD9\x10\x00"  # option 00 = coordinates from the origin, then X(5), Y(5) in um


def _rd_value(data: bytes) -> int:
    """Decode a 7-bit packed Ruida number (2 or 5 bytes) including its sign."""
    bits = 7 * len(data)
    value = 0
    for byte in data:
        value = (value << 7) | (byte & 0x7F)
    return value - (1 << bits) if value >= 1 << (bits - 1) else value


def _ruida_reply_value(reply: bytes, address: bytes) -> int | None:
    if len(reply) >= 9 and reply[:4] == b"\xDA\x01" + address:
        return _rd_value(reply[4:9])
    return None


def _ruida_usb_request(port, magic: int, payload: bytes, timeout: float = 1.5) -> bytes:
    """Send a memory read to a USB-connected Ruida controller and return the unscrambled reply (9 bytes when
    the controller answers). Over USB the controller sends no ACKs, so replies are the only feedback."""
    for _ in range(20):
        if not port.read(4096):
            break
    port.write_bytes(_ruida_swizzle(payload, magic))
    reply, deadline = b"", time.monotonic() + timeout
    while len(reply) < 9 and time.monotonic() < deadline:
        reply += port.read(9 - len(reply))
    return _ruida_unswizzle(reply, magic)


def _ruida_usb_status(port, magic: int, timeout: float = 1.5) -> bool:
    return _ruida_usb_request(port, magic, RUIDA_STATUS_REQUEST, timeout)[:2] == b"\xDA\x01"


def _ruida_frame(options: dict) -> tuple[str, float, float, float, float]:
    bounds = options.get("bounds") if isinstance(options.get("bounds"), dict) else {}
    min_x, max_x = float(bounds.get("minX", 0)), float(bounds.get("maxX", 0))
    min_y, max_y = float(bounds.get("minY", 0)), float(bounds.get("maxY", 0))
    if max_x <= min_x or max_y <= min_y:
        raise RuidaError("The machine bed size is unknown, so Ruida coordinates cannot be calculated.")
    corner = str(options.get("homeCorner", RUIDA_HOME_CORNERS[0]))
    return (corner if corner in RUIDA_HOME_CORNERS else RUIDA_HOME_CORNERS[0]), min_x, max_x, min_y, max_y


def _ruida_laserca_xy(native_x: int, native_y: int, options: dict) -> tuple[float, float]:
    """Laserca coordinates (mm, Y up) of a position the controller reports in um from its home corner."""
    corner, min_x, max_x, min_y, max_y = _ruida_frame(options)
    x = max_x - native_x / 1000 if corner.endswith("right") else min_x + native_x / 1000
    y = max_y - native_y / 1000 if corner.startswith("top") else min_y + native_y / 1000
    return x, y


def _ruida_jog_target(native_x: int, native_y: int, dx: float, dy: float, options: dict) -> tuple[int, int]:
    """Controller coordinates after a jog of dx/dy mm in Laserca directions, kept inside the bed."""
    corner, min_x, max_x, min_y, max_y = _ruida_frame(options)
    nx = native_x + (-dx if corner.endswith("right") else dx) * 1000
    ny = native_y + (-dy if corner.startswith("top") else dy) * 1000
    return (int(round(min(max(nx, 0), (max_x - min_x) * 1000))),
            int(round(min(max(ny, 0), (max_y - min_y) * 1000))))


RUIDA_SETTLE_S = 0.3  # the controller reports that it is moving only a moment after it was told to move
RUIDA_IDLE_WAIT_S = 180.0
RUIDA_DWELL_MAX_S = 600.0
RUIDA_GCODE_HELP = ("Laserca translates G28 or $H (home X and Y), G0/G1 X Y moves with the laser off, G90/G91, "
                    "G20/G21, G4 (P in milliseconds or S in seconds), M400, M114, M24 (resume), M25 (pause) and "
                    "M112 (stop).")
_RUIDA_G_CODES = (0, 1, 4, 17, 20, 21, 28, 90, 91, 94)
_RUIDA_M_CODES = (3, 4, 5, 24, 25, 112, 114, 400)
_RUIDA_M_CONTROL = {24: "resume", 25: "pause", 112: "stop"}


def _ruida_gcode_steps(lines: list[str], options: dict) -> list[tuple]:
    """Ruida actions for G-code from a quick command or the console. Every line is checked before anything is sent:
    a line without a Ruida equivalent raises RuidaError, so a sequence runs completely or not at all.

    Steps: ("home", line), ("move", line, x, y, speed mm/s, relative) with x or y None when the line leaves that
    axis alone, ("wait", line, seconds), ("idle", line), ("position", line), ("control", line, action)."""
    corner, min_x, max_x, min_y, max_y = _ruida_frame(options)
    travel = max(1.0, min(float(options.get("travelSpeed", 50) or 50), 1000.0))
    absolute, scale, feed = True, 1.0, None
    steps: list[tuple] = []
    problems: list[str] = []
    for raw in lines:
        text = str(raw).strip()
        line = _GCODE_COMMENT.sub("", text).strip().upper()
        if not line:
            continue
        if line == "$H":
            steps.append(("home", text))
            continue
        if re.match(r"G0*28(?!\d)", line):  # G28 X Y: axis letters without a value select the axes to home
            line = re.sub(r"([XYZ])(?=\s*(?:[A-Z]|$))", r"\g<1>0", line)
        words: dict[str, list[float]] = {}
        for letter, value in _GCODE_WORD.findall(line):
            words.setdefault(letter, []).append(float(value))
        gs = [round(g, 1) for g in words.get("G", [])]
        ms = [round(m, 1) for m in words.get("M", [])]
        dwell = 4 in gs
        laser = any(m in (3, 4) for m in ms) and words.get("S", [None])[-1] != 0
        reason = None
        if _GCODE_WORD.sub("", line).strip() or not words:
            reason = "not a G-code command"
        elif any(g not in _RUIDA_G_CODES for g in gs) or any(m not in _RUIDA_M_CODES for m in ms):
            reason = "no Ruida equivalent"
        elif "Z" in words:
            reason = "Z axis"
        elif laser or (not dwell and any(s > 0 for s in words.get("S", []))):
            reason = "fires the laser"
        elif set(words) - set("GMXYFSP") or ("P" in words and not dwell):
            reason = "no Ruida equivalent"
        if reason:
            problems.append(f"{text} ({reason})")
            continue
        for g in gs:
            if g == 20:
                scale = 25.4
            elif g == 21:
                scale = 1.0
            elif g == 90:
                absolute = True
            elif g == 91:
                absolute = False
        if "F" in words and words["F"][-1] > 0:
            feed = words["F"][-1] * scale / 60.0
        if 28 in gs:
            steps.append(("home", text))
            continue
        if dwell:
            seconds = words["P"][-1] / 1000.0 if "P" in words else words.get("S", [0.0])[-1]
            if not 0 <= seconds <= RUIDA_DWELL_MAX_S:
                problems.append(f"{text} (wait longer than {RUIDA_DWELL_MAX_S:g} s)")
            else:
                steps.append(("wait", text, seconds))
            continue
        for m in ms:
            if m in _RUIDA_M_CONTROL:
                steps.append(("control", text, _RUIDA_M_CONTROL[m]))
            elif m == 114:
                steps.append(("position", text))
            elif m == 400:
                steps.append(("idle", text))
        if "X" in words or "Y" in words:
            x = words["X"][-1] * scale if "X" in words else None
            y = words["Y"][-1] * scale if "Y" in words else None
            if absolute and ((x is not None and not min_x <= x <= max_x) or (y is not None and not min_y <= y <= max_y)):
                problems.append(f"{text} (outside the machine bed X{min_x:g}..{max_x:g} Y{min_y:g}..{max_y:g})")
                continue
            steps.append(("move", text, x, y, max(1.0, min(feed or travel, 1000.0)), not absolute))
    if problems:
        shown = "; ".join(problems[:6]) + (f"; and {len(problems) - 6} more" if len(problems) > 6 else "")
        raise RuidaError(f"Ruida controllers do not run G-code and these lines cannot be translated, so nothing was "
                         f"sent: {shown}. {RUIDA_GCODE_HELP}")
    if not steps:
        raise RuidaError(f"The command has nothing a Ruida controller can do. {RUIDA_GCODE_HELP}")
    return steps


def _ruida_move_target(native_x: int, native_y: int, x: float | None, y: float | None, relative: bool,
                       options: dict) -> tuple[int, int]:
    """Controller coordinates (um from the home corner) for a G-code move in Laserca coordinates. An axis that is
    None stays where it is. A target outside the bed raises RuidaError."""
    corner, min_x, max_x, min_y, max_y = _ruida_frame(options)
    right, top = corner.endswith("right"), corner.startswith("top")
    if relative:
        nx = native_x + (-(x or 0.0) if right else (x or 0.0)) * 1000
        ny = native_y + (-(y or 0.0) if top else (y or 0.0)) * 1000
    else:
        nx = native_x if x is None else ((max_x - x) if right else (x - min_x)) * 1000
        ny = native_y if y is None else ((max_y - y) if top else (y - min_y)) * 1000
    nx, ny = int(round(nx)), int(round(ny))
    if not (0 <= nx <= round((max_x - min_x) * 1000) and 0 <= ny <= round((max_y - min_y) * 1000)):
        raise RuidaError("The move would end outside the machine bed; the rest of the command was not sent.")
    return nx, ny


RUIDA_COMMAND_NAMES = {
    b"\xCA\x01\x00": "Layer end", b"\xCA\x01\x10": "Laser device 0", b"\xCA\x01\x30": "Laser 2 offset off",
    b"\xD9\x10\x00": "Rapid move to machine position",
    b"\xD8\x00": "Start process", b"\xD8\x01": "Stop", b"\xD8\x02": "Pause", b"\xD8\x03": "Resume",
    b"\xD8\x10": "Reference point: machine zero", b"\xD8\x12": "Reference point: current head position", b"\xD8\x2A": "Home X and Y", b"\xDA\x00": "Read memory",
    b"\xE6\x01": "Absolute coordinates", b"\xF1\x02": "Enable block cutting", b"\xF1\x03": "Display offset",
    b"\xE7\x00": "Block end", b"\xE7\x03": "Process top left", b"\xE7\x04": "Process repeat",
    b"\xE7\x05": "Array direction", b"\xE7\x06": "Feed repeat", b"\xE7\x07": "Process bottom right",
    b"\xE7\x08": "Array repeat", b"\xE7\x0A": "Feed info", b"\xE7\x0B": "Array mirror cut",
    b"\xE7\x13": "Array min point", b"\xE7\x17": "Array max point", b"\xE7\x23": "Array add",
    b"\xE7\x24": "Array mirror", b"\xE7\x38": "Feed auto pause", b"\xE7\x50": "Document min point",
    b"\xE7\x51": "Document max point", b"\xE7\x52": "Part min point", b"\xE7\x53": "Part max point",
    b"\xE7\x54": "Pen offset", b"\xE7\x55": "Layer offset", b"\xE7\x60": "Current element index",
    b"\xE7\x61": "Part min point (extended)", b"\xE7\x62": "Part max point (extended)",
    b"\xC9\x02": "Speed", b"\xC9\x04": "Layer speed", b"\xC6\x01": "Min power 1", b"\xC6\x02": "Max power 1",
    b"\xC6\x21": "Min power 2", b"\xC6\x22": "Max power 2", b"\xC6\x12": "Laser on delay",
    b"\xC6\x13": "Laser off delay", b"\xC6\x31": "Layer min power 1", b"\xC6\x32": "Layer max power 1",
    b"\xC6\x41": "Layer min power 2", b"\xC6\x42": "Layer max power 2", b"\xCA\x02": "Layer number",
    b"\xCA\x03": "Enable laser tube", b"\xCA\x06": "Layer color", b"\xCA\x22": "Last layer number",
    b"\xCA\x41": "Layer work mode", b"\xE5\x05": "File checksum",
    b"\x88": "Move to", b"\xA8": "Cut to", b"\xD7": "End of file", b"\xEA": "Array start", b"\xF0": "Reference point set",
}
RUIDA_LISTING_LIMIT = 20000


def _ruida_describe(plan: RuidaJob, options: dict) -> list[str]:
    """A readable listing of a Ruida job: bytes as sent (before scrambling) and what each command means."""
    corner = _ruida_frame(options)[0]
    job = plan.commands
    total = sum(len(command) for command in job)
    if plan.relative:
        start = ["; Start from the current head position: job coordinate 0,0 is the head, which is the selected job "
                 "origin. A saved .rd file runs the same way from wherever the head is"]
    else:
        start = ["; Start from machine 0,0: the coordinates are measured from the head. When the job is sent, Laserca "
                 "reads the head position and measures from there; this listing assumes the head at the home corner",
                 "; A saved .rd file measures from the home corner too: home the machine before starting it on the "
                 "controller"]
    lines = ["; Ruida support is experimental: start with low power and stay at the machine",
             f"; Ruida job: {len(job)} commands, {total} bytes, scramble key 0x{_ruida_magic(options.get('magic')):02X}",
             f"; Sent in {len(_ruida_packets(job))} block(s) of up to {RUIDA_PACKET_BYTES} bytes; every byte is scrambled, "
             "and over LAN each block also gets a 2-byte checksum", *start,
             f"; Millimetres from the head, in the directions of the controller axes ({corner} home corner). After "
             "the job the controller usually takes the head back to where it started", ""]
    for index, command in enumerate(job[:RUIDA_LISTING_LIMIT], 1):
        name = next((RUIDA_COMMAND_NAMES[command[:n]] for n in (3, 2, 1) if command[:n] in RUIDA_COMMAND_NAMES), "Command")
        head, detail = command[:2], ""
        if command[0] in (0x88, 0xA8):
            detail = f"X {_rd_value(command[1:6]) / 1000:.3f}  Y {_rd_value(command[6:11]) / 1000:.3f} mm"
        elif command[:3] == b"\xD9\x10\x00":
            detail = f"X {_rd_value(command[3:8]) / 1000:.3f}  Y {_rd_value(command[8:13]) / 1000:.3f} mm"
        elif head == b"\xC9\x02":
            detail = f"{_rd_value(command[2:7]) / 1000:g} mm/s"
        elif head == b"\xC9\x04":
            detail = f"{_rd_value(command[3:8]) / 1000:g} mm/s"
        elif head in (b"\xC6\x01", b"\xC6\x02", b"\xC6\x21", b"\xC6\x22"):
            detail = f"{_rd_value(bytes(1) + command[2:4]) * 100 / 16383:.1f} %"
        elif head in (b"\xC6\x31", b"\xC6\x32", b"\xC6\x41", b"\xC6\x42"):
            detail = f"{_rd_value(bytes(1) + command[3:5]) * 100 / 16383:.1f} %"
        elif head == b"\xE5\x05":
            detail = str(_rd_value(command[2:7]))
        text = name + (f": {detail}" if detail else "")
        lines.append(f"{index:6d}  {text:<40} [{command.hex(' ').upper()}]")
    if len(job) > RUIDA_LISTING_LIMIT:
        lines.append(f"; ... {len(job) - RUIDA_LISTING_LIMIT} more commands are not listed")
    return lines


RD_IMPORT_MAX_SEGMENTS = 300000
_RD_COMMAND = re.compile(rb"[\x80-\xff][\x00-\x7f]*")  # a command byte is 0x80 or above, its arguments are below
_RD_MOTION_LENGTHS = {0x88: 11, 0x89: 5, 0x8A: 3, 0x8B: 3, 0xA8: 11, 0xA9: 5, 0xAA: 3, 0xAB: 3}
_RD_REFERENCES = {0x10: "machine zero", 0x11: "anchor point", 0x12: "current position"}


def _rd_unsigned(data: bytes) -> int:
    value = 0
    for byte in data:
        value = (value << 7) | (byte & 0x7F)
    return value


def _rd_coordinate(data: bytes) -> int:
    """A 5-byte absolute coordinate in um. RDWorks writes a 32-bit two's complement number in the 35 bits;
    Laserca repeats the sign in the top bits. Both read the same as 32 bits."""
    value = _rd_unsigned(data) & 0xFFFFFFFF
    return value - (1 << 32) if value >= 1 << 31 else value


def _rd_percent(data: bytes) -> float:
    return round(_rd_unsigned(data) * 100 / 16383, 2)


def _rd_commands(data: bytes) -> tuple[int, list[bytes]]:
    """Scramble key and unscrambled commands of a Ruida file. The known keys are tried, and the key that the byte
    histogram suggests (plain 0 is by far the most common byte and scrambles to key + 1); the key whose commands
    have the right length for moves and cuts wins."""
    sample = data[:65536]
    guess = (max(range(256), key=sample.count) - 1) & 0xFF
    best = (0, RUIDA_MAGICS[0], [])
    for magic in dict.fromkeys((guess, *RUIDA_MAGICS)):
        commands = _RD_COMMAND.findall(_ruida_unswizzle(data, magic))
        score = 2 * sum(_RD_MOTION_LENGTHS.get(c[0]) == len(c) for c in commands)
        score += 10 if score and commands[-1] == b"\xD7" else 0
        if score > best[0]:
            best = (score, magic, commands)
    if not best[0]:
        raise ValueError("This is not a Ruida job (.rd) file, or it uses a scramble key Laserca does not know.")
    return best[1], best[2]


def _rd_import(data: bytes) -> dict:
    """Laser paths of a Ruida job file (.rd from RDWorks, LightBurn or Laserca), one entry per layer.

    Positions stay in controller coordinates (um, axes pointing away from the home corner); the page places them
    on the bed. Moves with the laser off only move the head, and every cut move becomes part of a path. A file
    layer whose speed or power changes inside it is split, so each returned layer has one speed and power.
    Engraving comes back as its scan lines, and curves as the short lines the controller runs."""
    magic, commands = _rd_commands(data)
    layer_speed: dict[int, float] = {}
    layer_power: dict[int, list[float]] = {}
    layer_color: dict[int, int] = {}
    layers: dict[tuple, dict] = {}
    reference, part, speed, power, air = "", 0, None, [None, None], False
    x = y = segments = damaged = 0
    path: list[int] | None = None
    path_key: tuple | None = None
    ended = False
    for c in commands:
        op = c[0]
        length = _RD_MOTION_LENGTHS.get(op)
        if length is not None:
            if len(c) != length:
                damaged += 1
                path = None
                continue
            if op in (0x88, 0xA8):
                tx, ty = _rd_coordinate(c[1:6]), _rd_coordinate(c[6:11])
            elif op in (0x89, 0xA9):
                tx, ty = x + _rd_value(c[1:3]), y + _rd_value(c[3:5])
            elif op in (0x8A, 0xAA):
                tx, ty = x + _rd_value(c[1:3]), y
            else:
                tx, ty = x, y + _rd_value(c[1:3])
            if op < 0xA8:
                path = None
            elif (tx, ty) != (x, y):
                key = (part, speed, power[1], power[0])
                if path is None or key != path_key:
                    layer = layers.get(key)
                    if layer is None:
                        layer = layers[key] = {"part": part, "speed": speed, "power": power[1], "minPower": power[0],
                                               "air": air, "paths": []}
                    layer["air"] = layer["air"] or air
                    path, path_key = [x, y], key
                    layer["paths"].append(path)
                path += (tx, ty)
                segments += 1
                if segments > RD_IMPORT_MAX_SEGMENTS:
                    raise ValueError(f"The .rd file has more than {RD_IMPORT_MAX_SEGMENTS} laser moves, too many to "
                                     "edit. Large engravings cannot be imported.")
            x, y = tx, ty
            continue
        head = c[:2]
        if op == 0xD7:
            ended = True
            break
        if head == b"\xCA\x02" and len(c) >= 3:
            part = c[2]
            speed = layer_speed.get(part, speed)
            power = list(layer_power.get(part, power))
        elif head == b"\xC9\x02" and len(c) >= 7:
            speed = round(_rd_unsigned(c[2:7]) / 1000, 3)
        elif head == b"\xC9\x04" and len(c) >= 8:
            layer_speed[c[2]] = round(_rd_unsigned(c[3:8]) / 1000, 3)
        elif head in (b"\xC6\x01", b"\xC6\x02") and len(c) >= 4:
            power[c[1] - 1] = _rd_percent(c[2:4])  # C6 01 minimum, C6 02 maximum
        elif head in (b"\xC6\x31", b"\xC6\x32") and len(c) >= 5:
            layer_power.setdefault(c[2], [None, None])[c[1] - 0x31] = _rd_percent(c[3:5])
        elif head == b"\xCA\x06" and len(c) >= 8:
            layer_color[c[2]] = _rd_unsigned(c[3:8])
        elif head == b"\xCA\x05" and len(c) >= 7:
            layer_color[part] = _rd_unsigned(c[2:7])
        elif head == b"\xCA\x01" and len(c) >= 3 and c[2] in (0x12, 0x13):
            air = c[2] == 0x13
        elif op == 0xD8 and len(c) >= 2 and c[1] in _RD_REFERENCES:
            reference = _RD_REFERENCES[c[1]]
        elif op == 0xD9 and len(c) >= 8 and c[1] in (0x00, 0x01, 0x10):
            if c[1] == 0x10 and len(c) >= 13:
                x, y = _rd_coordinate(c[3:8]), _rd_coordinate(c[8:13])
            elif c[1] == 0x00:
                x = _rd_coordinate(c[3:8])
            elif c[1] == 0x01:
                y = _rd_coordinate(c[3:8])
            path = None
        elif head in (b"\x80\x00", b"\xA0\x00") and len(c) >= 7:
            if op == 0x80:
                x = _rd_coordinate(c[2:7])
            else:
                y = _rd_coordinate(c[2:7])
            path = None
    if not layers:
        raise ValueError("The .rd file has no laser cuts to import.")
    warnings = []
    if damaged:
        warnings.append(f"{damaged} damaged move command(s) were skipped.")
    if not ended:
        warnings.append("The file has no end-of-file command, so it may be cut short; everything up to the end "
                        "was imported.")

    def color(part: int) -> str:
        value = layer_color.get(part)
        if value is None:
            return ""
        return f"#{value & 0xFF:02x}{(value >> 8) & 0xFF:02x}{(value >> 16) & 0xFF:02x}"

    return {"magic": magic, "reference": reference, "commands": len(commands), "segments": segments,
            "layers": [{**layer, "color": color(layer["part"])} for layer in layers.values()], "warnings": warnings}


class RuidaLink:
    """One UDP conversation with a Ruida controller: every packet must be acknowledged."""

    def __init__(self, host: str, magic: int, port: int = RUIDA_PORT, listen_port: int = RUIDA_LISTEN_PORT,
                 timeout: float = 0.25):
        self.address = (_ruida_host(host), port)
        self.magic = magic
        self.pending = b""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(timeout)
        try:
            self.sock.bind(("", listen_port))
        except OSError as exc:
            self.sock.close()
            raise RuidaError(f"UDP port {listen_port} is busy. Close RDWorks or LightBurn and try again.") from exc

    def close(self) -> None:
        self.sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def exchange(self, payload: bytes, accept: tuple[int, ...] = (RUIDA_ACK,)) -> None:
        body = _ruida_swizzle(payload, self.magic)
        packet = struct.pack(">H", sum(body) & 0xFFFF) + body
        for _attempt in range(3):
            self.sock.sendto(packet, self.address)
            deadline = time.monotonic() + RUIDA_ACK_WAIT_S
            while time.monotonic() < deadline:
                try:
                    data, _sender = self.sock.recvfrom(1024)
                except socket.timeout:
                    continue
                reply = _ruida_unswizzle(data, self.magic)
                if reply[:1] and reply[0] in accept:
                    self.pending = reply[1:]
                    return
                if reply[:1] == bytes([RUIDA_NAK]):
                    break
            else:
                raise RuidaError(f"No answer from the Ruida controller at {self.address[0]} (UDP {self.address[1]}). "
                                 "Check the IP address, the network cable and the scramble key.")
        raise RuidaError("The Ruida controller rejected the data (NAK). Check the scramble key.")

    def handshake(self) -> None:
        self.exchange(bytes([RUIDA_ENQ]), accept=(RUIDA_ACK, RUIDA_ENQ))

    def request(self, payload: bytes) -> bytes:
        """Send a memory read and return the unscrambled reply (DA 01 ...)."""
        self.exchange(payload)
        if self.pending[:2] == b"\xDA\x01":
            return self.pending
        deadline = time.monotonic() + RUIDA_ACK_WAIT_S
        while time.monotonic() < deadline:
            try:
                data, _sender = self.sock.recvfrom(1024)
            except socket.timeout:
                continue
            reply = _ruida_unswizzle(data, self.magic)
            if reply[:2] == b"\xDA\x01":
                return reply
        return b""

    def send_job(self, job: list[bytes], progress=None) -> None:
        self.handshake()
        packets = _ruida_packets(job)
        for index, packet in enumerate(packets, 1):
            self.exchange(packet)
            if progress:
                progress(index, len(packets))


class LaserPage(orca.pages.PagesPluginCapabilityBase):
    def __init__(self):
        super().__init__()
        self._serial: SerialPort | None = None
        self._serial_stop = threading.Event()
        self._reader_thread: threading.Thread | None = None
        self._rx_fragment = ""
        self._stream_thread: threading.Thread | None = None
        self._stream_cancel = threading.Event()
        self._stream_pause = threading.Event()
        self._stream_running = False
        self._serial_protocol = "gcode"
        self._ruida_usb_magic = RUIDA_MAGICS[0]
        self._ruida_paused = False
        self._ruida_io_lock = threading.Lock()
        self._last_project = ""
        self._last_gcode = ""
        self._dialog_lock = threading.Lock()
        self._save_failed = False

    def get_name(self):
        return "Laser"

    def get_icon(self):
        icons = Path(__file__).resolve().parent / "icons"
        png = icons / "laser.png"
        if sys.platform != "win32" and png.is_file():
            return str(png)
        return str(icons / "laser.svg")

    def get_ui(self):
        lang = _current_lang()
        pack = I18N[lang]
        boot = "window.__LASERCA_LANG=" + json.dumps(lang, ensure_ascii=False) + ";" + \
               "window.__LASERCA_I18N_EXACT=" + json.dumps(pack.get("exact", {}), ensure_ascii=False) + ";" + \
               "window.__LASERCA_I18N_TERMS=" + json.dumps(pack.get("terms", {}), ensure_ascii=False) + ";"
        html = PAGE.replace("/*__LASERCA_I18N_BOOT__*/", boot)
        return html.replace('<html lang="cs">', '<html lang="' + lang + '">')

    def get_default_config(self):
        settings = {
            "bedWidth": 600,
            "bedHeight": 400,
            "laserSMax": 255,
            "streamDelayMs": 2,
            "offsetX": 0,
            "offsetY": 0,
            "laserOffsetX": 0,
            "laserOffsetY": 0,
            "startGcode": "",
            "endGcode": "",
            "gcodeFlavor": "reprapfirmware",
            "joinTolerance": 0.05,
            "motionAcceleration": "",
            "motionJerk": "",
            "motionMaxSpeed": "",
            "motionLimitMode": "calculate",
            "baud": "115200",
            "port": "",
            "connectionMode": "uart",
            "remoteHost": "",
            "remoteApiKey": "",
            "remoteWebUi": "",
            "remoteHostType": "duet",
            "remoteFilename": "laser_job.gcode",
            "remoteAction": "upload_start",
            "ruidaHomeCorner": "top-right",
            "ruidaMagic": 0x88,
            "jogDistance": 10,
            "jogSpeed": 50,
            "quickCommands": [{"name": "", "gcode": ""} for _ in range(9)],
            "camera1Url": "",
            "camera2Url": "",
            "camera1Visible": True,
            "camera2Visible": True,
            "cameraSplit": 0.5,
            "camBgUrl": "",
            "camBgK": 0.0,
            "camBgInterval": 5.0,
            "camBgCrop": [0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0],
            "startFrom": "zero",
            "jobOrigin": "bottom-left",
            "gcodeGenerationMode": "manual",
        }
        return {
            "settings": settings,
            "machineSettings": {},
            "laserModuleLibraries": {},
            "activePrinterName": "",
        }

    def _config_dict(self) -> dict:
        try:
            cfg = json.loads(self.get_config())
            return cfg if isinstance(cfg, dict) else {}
        except Exception:
            return {}

    def _save_cfg(self, cfg: dict) -> None:
        if not self.save_config(json.dumps(cfg, ensure_ascii=False, separators=(",", ":"))):
            raise RuntimeError("OrcaSlicer could not save the plugin configuration.")

    def _post(self, command: str, **data) -> None:
        self.post_message({"command": command, **data})

    def _error(self, exc: Exception | str) -> None:
        msg = str(exc) if isinstance(exc, str) else f"{type(exc).__name__}: {exc}"
        self._post("error", message=msg)

    def _file_dialog(self, work) -> None:
        if os.name == "nt":
            work()
            return
        if not self._dialog_lock.acquire(blocking=False):
            return

        def runner():
            try:
                work()
            except Exception as exc:
                self._error(exc)
            finally:
                self._dialog_lock.release()

        threading.Thread(target=runner, name="LasercaFileDialog", daemon=True).start()

    def _deliver_file(self, kind: str, file: Path) -> None:
        if kind == "import" and file.suffix.lower() == ".rd":
            self._post("file_rd", name=file.name, path=str(file), rd=_rd_import(file.read_bytes()))
            return
        if kind == "import" and file.suffix.lower() in IMAGE_MIME:
            self._post("file_image", name=file.name, path=str(file), mime=IMAGE_MIME[file.suffix.lower()],
                       data=base64.b64encode(file.read_bytes()).decode("ascii"))
            return
        text = _read_text(str(file))
        if kind == "import":
            kind = _import_kind(file, text)
        if kind == "project":
            self._last_project = str(file)
        elif kind == "gcode":
            self._last_gcode = str(file)
        self._post({"dxf": "file_dxf", "svg": "file_svg", "project": "file_project", "gcode": "file_gcode",
                    "gerber": "file_gerber"}[kind],
                   name=file.name, path=str(file), text=text)

    def _open_with_dialog(self, kind: str) -> None:
        title, parts, extension = {
            "import": (_tr("Import"),
                       [(_tr("All supported files"), IMPORT_PATTERNS), (_tr("DXF drawing (*.dxf)"), "*.dxf"),
                        (_tr("SVG drawing (*.svg)"), "*.svg"),
                        ("Gerber (RS-274X)", GERBER_PATTERNS), (_tr("Ruida job (*.rd)"), "*.rd"),
                        (_tr("Picture") + f" ({IMAGE_PATTERNS})", IMAGE_PATTERNS),
                        (_tr("All files"), "*.*")], ""),
            "dxf": (_tr("Import DXF"), [("DXF (*.dxf)", "*.dxf"), (_tr("All files"), "*.*")], "dxf"),
            "project": (_tr("Open laser project"),
                        [(_tr("Laserca project (*.laserca.json;*.lcrrf.json)"), "*.laserca.json;*.lcrrf.json"),
                         ("JSON (*.json)", "*.json"), (_tr("All files"), "*.*")], "json"),
            "gcode": (_tr("Load G-code"),
                      [("G-code", "*.gcode;*.g;*.nc;*.tap;*.cnc"), (_tr("All files"), "*.*")], "gcode"),
            "gerber": (_tr("Import Gerber"),
                       [("Gerber (RS-274X)", GERBER_PATTERNS), (_tr("All files"), "*.*")], "gbr"),
        }[kind]
        try:
            path = _open_file(title, parts, extension)
        except NativeDialogUnavailable:
            self._post("open_path_needed", kind=kind, message="")
            return
        except (RuntimeError, OSError) as exc:
            self._post("open_path_needed", kind=kind, message=str(exc))
            return
        if path:
            self._deliver_file(kind, Path(path))

    def _save_with_dialog(self, kind: str, text: str, suggested: str) -> None:
        title, parts, extension = {
            "project": (_tr("Save laser project"),
                        [(_tr("Laserca project (*.laserca.json)"), "*.laserca.json"), ("JSON (*.json)", "*.json")], "json"),
            "gcode": (_tr("Save G-code"), [("G-code (*.gcode)", "*.gcode"), (_tr("All files"), "*.*")], "gcode"),
        }[kind]
        fallback = str(_user_dialog_dir() / Path(suggested).name)
        try:
            path = _save_file(title, parts, extension, suggested)
        except NativeDialogUnavailable:
            self._post("save_path_needed", kind=kind, message="", suggested=fallback)
            return
        except (RuntimeError, OSError) as exc:
            self._post("save_path_needed", kind=kind, message=str(exc), suggested=fallback)
            return
        if not path:
            return
        if kind == "project" and not path.lower().endswith(".json"):
            path += ".laserca.json"
        elif kind == "gcode" and "." not in Path(path).name:
            path += ".gcode"
        _write_text(path, text)
        if kind == "project":
            self._last_project = path
        else:
            self._last_gcode = path
        self._post("file_saved", kind=kind, path=path, name=Path(path).name)

    def _disconnect(self, notify: bool = True) -> None:
        self._stream_cancel.set()
        self._stream_pause.clear()
        self._serial_stop.set()
        ser, self._serial = self._serial, None
        self._serial_protocol = "gcode"
        self._ruida_paused = False
        if ser:
            ser.close()
        if notify:
            self._post("serial_status", connected=False, message="Disconnected")

    def _start_reader(self) -> None:
        self._serial_stop.clear()

        def worker():
            while not self._serial_stop.is_set():
                ser = self._serial
                if ser is None or not ser.is_open:
                    break
                try:
                    data = ser.read(4096)
                    if not data:
                        continue
                    text = data.decode("utf-8", errors="replace").replace("\r", "\n")
                    combined = self._rx_fragment + text
                    pieces = combined.split("\n")
                    self._rx_fragment = pieces.pop() if pieces else ""
                    for line in pieces:
                        line = line.strip()
                        if line:
                            self._post("serial_rx", text=line)
                            if "reprapfirmware" in line.lower():
                                self._post("serial_status", connected=True, message="Machine connected")
                except Exception as exc:
                    if not self._serial_stop.is_set():
                        self._post("serial_rx", text="RX error: " + str(exc), error=True)
                        self._disconnect()
                    break

        self._reader_thread = threading.Thread(target=worker, name="OrcaLaserSerialRx", daemon=True)
        self._reader_thread.start()

    def _connect(self, port: str, baud: int, protocol: str = "gcode", ruida: dict | None = None) -> None:
        magic = _ruida_magic((ruida or {}).get("magic")) if protocol == "ruida" else RUIDA_MAGICS[0]
        self._disconnect(notify=False)
        ser = SerialPort(port, baud)
        try:
            ser.open()
        except OSError as exc:
            if os.name != "nt" and exc.errno == errno.EACCES:
                raise RuntimeError(f"No permission to open {port}. On Linux add your user to the 'dialout' "
                                   "group (or 'uucp' on Arch) and sign in again.") from exc
            raise
        self._serial = ser
        if protocol == "ruida":
            self._serial_protocol, self._ruida_usb_magic = "ruida", magic
            self._post("serial_status", connected=True, message=f"Ruida: {port} @ {baud}")

            def status():
                try:
                    if _ruida_usb_status(ser, magic):
                        self._post("serial_rx", text="Ruida controller answered on " + port)
                    else:
                        self._post("serial_rx", error=True,
                                   text=f"! No status reply from a Ruida controller on {port}. Check the port, "
                                        "the baud rate (usually 115200) and the scramble key.")
                except Exception as exc:
                    self._post("serial_rx", text="! " + str(exc), error=True)
            threading.Thread(target=status, name="LasercaRuidaUsbStatus", daemon=True).start()
            return
        self._post("serial_status", connected=True, message=f"Connected: {port} @ {baud}")
        self._start_reader()
        def query():
            time.sleep(0.15)
            try:
                if self._serial is ser and ser.is_open:
                    ser.write_line("M115")
            except Exception as exc:
                self._post("serial_rx", text="! " + str(exc), error=True)
        threading.Thread(target=query, daemon=True).start()

    def _send_line(self, line: str, echo: bool = True) -> None:
        ser = self._serial
        if ser is None or not ser.is_open:
            raise RuntimeError("Machine is not connected to a serial port.")
        line = line.strip()
        if not line:
            return
        if echo:
            self._post("serial_tx", text=line)
        ser.write_line(line)

    def _ruida_usb_send(self, payload: bytes) -> None:
        ser = self._serial
        if ser is None or not ser.is_open or self._serial_protocol != "ruida":
            raise RuntimeError("Connect the Ruida controller to a serial port first.")
        ser.write_bytes(_ruida_swizzle(payload, self._ruida_usb_magic))

    def _ruida_manual(self, command: str, msg: dict) -> None:
        """Jog, Home XY and position read for a Ruida controller on USB or LAN."""
        options = msg.get("ruida") if isinstance(msg.get("ruida"), dict) else {}
        usb = msg.get("connection") != "lan"
        if usb and (self._serial is None or not self._serial.is_open or self._serial_protocol != "ruida"):
            raise RuidaError("Connect the Ruida controller first (UART / USB, Connect).")
        if self._stream_running:
            raise RuidaError("Wait until the job has been sent to the controller.")
        if command != "ruida_home":
            _ruida_frame(options)
        magic = self._ruida_usb_magic if usb else _ruida_magic(options.get("magic"))
        dx, dy = float(msg.get("dx", 0) or 0), float(msg.get("dy", 0) or 0)
        speed = max(1.0, min(float(msg.get("speed", 50) or 50), 1000.0))

        def worker():
            link = None
            try:
                with self._ruida_io_lock:
                    if usb:
                        send = self._ruida_usb_send
                        ask = lambda payload: _ruida_usb_request(self._serial, magic, payload)
                    else:
                        link = RuidaLink(str(msg.get("host", "")), magic)
                        send, ask = link.exchange, link.request
                    if command == "ruida_home":
                        send(RUIDA_HOME_XY)
                        self._post("serial_tx", text="[RUIDA] Home X and Y")
                        return
                    if command == "ruida_jog":
                        status = _ruida_reply_value(ask(RUIDA_STATUS_REQUEST), RUIDA_MEM_STATUS)
                        if status is not None and status & RUIDA_STATUS_BUSY:
                            raise RuidaError("The machine is still moving or running a job. Try again when it has "
                                             "stopped.")
                    nx = _ruida_reply_value(ask(RUIDA_GET + RUIDA_MEM_X), RUIDA_MEM_X)
                    ny = _ruida_reply_value(ask(RUIDA_GET + RUIDA_MEM_Y), RUIDA_MEM_Y)
                    if nx is None or ny is None:
                        raise RuidaError("The controller did not report its position. Check the connection and the "
                                         "scramble key.")
                    if command == "ruida_position":
                        x, y = _ruida_laserca_xy(nx, ny, options)
                        self._post("serial_rx", text=f"Ruida position: X{x:.3f} Y{y:.3f} "
                                                     f"(controller X{nx / 1000:.3f} Y{ny / 1000:.3f})")
                        return
                    tx, ty = _ruida_jog_target(nx, ny, dx, dy, options)
                    send(b"\xC9\x02" + _rd_speed(speed) + RUIDA_RAPID_XY + _rd32(tx) + _rd32(ty))
                    x, y = _ruida_laserca_xy(tx, ty, options)
                    self._post("serial_tx", text=f"[RUIDA] Jog to X{x:.3f} Y{y:.3f} at {speed:g} mm/s")
            except Exception as exc:
                self._post("error", message=f"Ruida command failed: {exc}")
            finally:
                if link is not None:
                    link.close()

        threading.Thread(target=worker, name="LasercaRuidaManual", daemon=True).start()

    def _ruida_gcode(self, msg: dict) -> None:
        """G-code from a quick command or the console, translated into Ruida commands (see _ruida_gcode_steps)."""
        options = msg.get("ruida") if isinstance(msg.get("ruida"), dict) else {}
        raw = msg.get("lines", [])
        lines = [str(line) for line in raw] if isinstance(raw, list) else str(raw).splitlines()
        usb = msg.get("connection") != "lan"
        if usb and (self._serial is None or not self._serial.is_open or self._serial_protocol != "ruida"):
            raise RuidaError("Connect the Ruida controller first (UART / USB, Connect).")
        if self._stream_running:
            raise RuidaError("Wait until the job has been sent to the controller.")
        steps = _ruida_gcode_steps(lines, options)
        magic = self._ruida_usb_magic if usb else _ruida_magic(options.get("magic"))

        def worker():
            link = None
            try:
                with self._ruida_io_lock:
                    if usb:
                        send = self._ruida_usb_send
                        ask = lambda payload: _ruida_usb_request(self._serial, magic, payload)
                    else:
                        link = RuidaLink(str(msg.get("host", "")), magic)
                        send, ask = link.exchange, link.request
                    moved = False

                    def busy() -> bool:
                        status = _ruida_reply_value(ask(RUIDA_STATUS_REQUEST), RUIDA_MEM_STATUS)
                        return status is not None and bool(status & RUIDA_STATUS_BUSY)

                    def wait_until_stopped() -> None:
                        time.sleep(RUIDA_SETTLE_S)
                        deadline = time.monotonic() + RUIDA_IDLE_WAIT_S
                        while busy():
                            if time.monotonic() > deadline:
                                raise RuidaError(f"The machine was still moving after {RUIDA_IDLE_WAIT_S:g} s; the "
                                                 "rest of the command was not sent.")
                            time.sleep(0.2)

                    def ready_to_move() -> None:
                        if moved:
                            wait_until_stopped()
                        elif busy():
                            raise RuidaError("The machine is still moving or running a job. Try again when it has "
                                             "stopped.")

                    for step in steps:
                        kind, text = step[0], step[1]
                        if kind == "control":
                            action = step[2]
                            send(RUIDA_CONTROL[action])
                            self._post("serial_tx", text=f"[RUIDA] {text}: {action}")
                            if usb:
                                self._ruida_paused = action == "pause"
                                self._post("stream_state", state={"pause": "paused", "resume": "running"}
                                           .get(action, "stopped"), progress=None, message=f"Ruida: {action}")
                            else:
                                self._post("remote_job", state={"pause": "paused", "resume": "running"}
                                           .get(action, "idle"), progress=None, message=f"Ruida: {action}")
                        elif kind == "wait":
                            self._post("serial_tx", text=f"[RUIDA] {text}: wait {step[2]:g} s")
                            time.sleep(step[2])
                        elif kind == "idle":
                            if moved:
                                wait_until_stopped()
                        elif kind == "home":
                            ready_to_move()
                            send(RUIDA_HOME_XY)
                            moved = True
                            self._post("serial_tx", text=f"[RUIDA] {text}: home X and Y")
                        else:
                            if kind == "move":
                                ready_to_move()
                            elif moved:
                                wait_until_stopped()
                            nx = _ruida_reply_value(ask(RUIDA_GET + RUIDA_MEM_X), RUIDA_MEM_X)
                            ny = _ruida_reply_value(ask(RUIDA_GET + RUIDA_MEM_Y), RUIDA_MEM_Y)
                            if nx is None or ny is None:
                                raise RuidaError("The controller did not report its position. Check the connection "
                                                 "and the scramble key.")
                            if kind == "position":
                                x, y = _ruida_laserca_xy(nx, ny, options)
                                self._post("serial_rx", text=f"Ruida position: X{x:.3f} Y{y:.3f} "
                                                             f"(controller X{nx / 1000:.3f} Y{ny / 1000:.3f})")
                                continue
                            _, _, x, y, speed, relative = step
                            tx, ty = _ruida_move_target(nx, ny, x, y, relative, options)
                            send(b"\xC9\x02" + _rd_speed(speed) + RUIDA_RAPID_XY + _rd32(tx) + _rd32(ty))
                            moved = True
                            x, y = _ruida_laserca_xy(tx, ty, options)
                            self._post("serial_tx", text=f"[RUIDA] {text}: move to X{x:.3f} Y{y:.3f} at "
                                                         f"{speed:g} mm/s")
            except Exception as exc:
                self._post("error", message=f"Ruida command failed: {exc}")
            finally:
                if link is not None:
                    link.close()

        threading.Thread(target=worker, name="LasercaRuidaGcode", daemon=True).start()

    def _start_ruida_usb(self, gcode: str, options: dict) -> None:
        if self._stream_running:
            raise RuntimeError("A job is already being sent.")
        _ruida_job_from_gcode(gcode, options)  # checks the G-code before anything is sent
        self._stream_cancel.clear()
        self._stream_running = True
        self._ruida_paused = False

        def ask(payload: bytes) -> bytes:
            with self._ruida_io_lock:
                return _ruida_usb_request(self._serial, self._ruida_usb_magic, payload)

        def worker():
            try:
                job, head = _ruida_job_for_head(gcode, options, ask)
                packets = _ruida_packets(job.commands)
                self._post("serial_tx", text=_ruida_start_note(job, head))
                self._post("stream_state", state="sending", progress=0, message="Sending the Ruida job over USB")
                for index, packet in enumerate(packets, 1):
                    if self._stream_cancel.is_set():
                        raise InterruptedError("Sending stopped")
                    with self._ruida_io_lock:
                        self._ruida_usb_send(packet)
                    self._post("stream_state", state="sending", progress=round(index * 100.0 / len(packets), 1))
                self._post("stream_state", state="running", progress=100,
                           message="Ruida job sent; the controller runs it")
            except InterruptedError as exc:
                self._post("stream_state", state="stopped", progress=None, message=str(exc))
            except Exception as exc:
                self._post("stream_state", state="error", progress=None, message=f"Ruida job failed: {exc}")
            finally:
                self._stream_running = False
                self._stream_cancel.clear()

        self._stream_thread = threading.Thread(target=worker, name="LasercaRuidaUsb", daemon=True)
        self._stream_thread.start()

    def _start_stream(self, gcode: str, delay_ms: float) -> None:
        if self._stream_running:
            raise RuntimeError("A job is already running.")
        if self._serial is None or not self._serial.is_open:
            raise RuntimeError("Connect the machine to a serial port first.")
        commands = []
        for line_no, raw in enumerate(gcode.splitlines(), 1):
            cmd = _clean_gcode_line(raw)
            if cmd:
                commands.append((cmd, line_no, raw.strip()))
        if not commands:
            raise RuntimeError("G-code contains no sendable commands.")
        delay_s = max(0.0, min(float(delay_ms), 10000.0)) / 1000.0
        self._stream_cancel.clear()
        self._stream_pause.clear()
        self._stream_running = True

        def worker():
            try:
                self._post("stream_state", state="running", progress=0, total=len(commands), lineNumber=commands[0][1], gcodeLine=commands[0][2])
                last_ui = 0.0
                for i, (cmd, line_no, raw_line) in enumerate(commands):
                    if self._stream_cancel.is_set():
                        raise InterruptedError("Streaming stopped")
                    while self._stream_pause.is_set() and not self._stream_cancel.is_set():
                        time.sleep(0.03)
                    if self._stream_cancel.is_set():
                        raise InterruptedError("Streaming stopped")
                    self._send_line(cmd, echo=False)
                    if delay_s:
                        time.sleep(delay_s)
                    elif i % 25 == 0:
                        time.sleep(0)
                    now = time.monotonic()
                    if i == len(commands) - 1 or now - last_ui >= 0.03:
                        pct = round((i + 1) * 100.0 / len(commands), 1)
                        self._post("stream_state", state="running", progress=pct, index=i + 1, total=len(commands), lineNumber=line_no, gcodeLine=raw_line)
                        last_ui = now
                self._post("stream_state", state="done", progress=100, total=len(commands), lineNumber=commands[-1][1], gcodeLine=commands[-1][2])
            except InterruptedError as exc:
                self._post("stream_state", state="stopped", progress=None, message=str(exc))
            except Exception as exc:
                self._post("stream_state", state="error", progress=None, message=str(exc))
            finally:
                self._stream_running = False
                self._stream_pause.clear()
                self._stream_cancel.clear()

        self._stream_thread = threading.Thread(target=worker, name="OrcaLaserStream", daemon=True)
        self._stream_thread.start()

    def _remote_test(self, host_type: str, host: str, api_key: str) -> None:
        def worker():
            try:
                kind, base = _remote_test_host(host_type, host, api_key)
                self._post("remote_status", connected=True, message=f"{kind} available: {base}")
            except Exception as exc:
                self._post("remote_status", connected=False, message=f"{type(exc).__name__}: {exc}")
        threading.Thread(target=worker, name="LasercaRemoteTest", daemon=True).start()

    def _remote_homing_status(self, host_type: str, host: str, api_key: str, purpose: str = "status") -> None:
        def worker():
            try:
                if str(host_type or "duet").lower() != "duet":
                    self._post("remote_homing_status", ok=False, homed=False, known=False, purpose=purpose)
                    return
                result = _duet_homing_status(host, api_key)
                self._post("remote_homing_status", ok=True, homed=bool(result.get("homed")), known=bool(result.get("known")), axes=result.get("axes", {}), limits=result.get("limits", {}), offsets=result.get("offsets", {}), purpose=purpose)
            except Exception as exc:
                self._post("remote_homing_status", ok=False, homed=False, known=False, purpose=purpose, message=f"{type(exc).__name__}: {exc}")
        threading.Thread(target=worker, name="LasercaRemoteHoming", daemon=True).start()

    def _remote_upload_start(self, host_type: str, host: str, api_key: str, filename: str, gcode: str, start: bool) -> None:
        def worker():
            try:
                self._post("remote_job", state="uploading", progress=8, message="Connecting to machine…")
                self._post("remote_job", state="uploading", progress=25, message="Uploading G-code…")
                remote_name = _remote_upload(host_type, host, api_key, filename, gcode, start)
                self._post("remote_status", connected=True, message=f"Machine available: {_base_url(host)}")
                self._post("remote_job", state=("running" if start else "done"), progress=100, message=(f"Uploaded and started: {remote_name}" if start else f"Uploaded: {remote_name}"))
            except Exception as exc:
                self._post("remote_status", connected=False, message=f"{type(exc).__name__}: {exc}")
                self._post("remote_job", state="error", progress=0, message=f"Upload failed: {exc}")
        threading.Thread(target=worker, name="LasercaRemoteUpload", daemon=True).start()

    def _remote_send_code(self, host_type: str, host: str, api_key: str, line: str, job_control: str = "") -> None:
        def worker():
            try:
                kind = _remote_send(host_type, host, api_key, line, job_control)
                self._post("serial_tx", text=f"[{kind.upper()}] {line}")
                state = None
                if job_control == "pause":
                    state = "paused"
                elif job_control == "resume":
                    state = "running"
                elif job_control in ("stop", "emergency"):
                    state = "idle" if job_control == "stop" else "emergency"
                if state:
                    self._post("remote_job", state=state, progress=None, message=f"Network command: {line}")
                self._post("remote_status", connected=True, message=f"Machine available via {kind.upper()}")
            except Exception as exc:
                self._post("remote_status", connected=False, message=f"{type(exc).__name__}: {exc}")
                self._post("error", message=f"Network command failed: {exc}")
        threading.Thread(target=worker, name="LasercaRemoteCommand", daemon=True).start()

    def _remote_send_sequence(self, host_type: str, host: str, api_key: str, lines: list[str]) -> None:
        commands = [str(line).strip() for line in lines if str(line).strip()]
        if not commands:
            return

        def worker():
            try:
                kind = ""
                for line in commands:
                    kind = _remote_send(host_type, host, api_key, line)
                    self._post("serial_tx", text=f"[{kind.upper()}] {line}")
                self._post("remote_status", connected=True, message=f"Machine available via {kind.upper() if kind else 'NETWORK'}")
            except Exception as exc:
                if commands and commands[0].upper().startswith("G91") and commands[-1].upper().startswith("G90"):
                    try:
                        _remote_send(host_type, host, api_key, "G90")
                    except Exception:
                        pass
                self._post("remote_status", connected=False, message=f"{type(exc).__name__}: {exc}")
                self._post("error", message=f"Network command failed: {exc}")

        threading.Thread(target=worker, name="LasercaRemoteSequence", daemon=True).start()

    def _ruida_test(self, host: str, options: dict) -> None:
        def worker():
            try:
                with RuidaLink(host, _ruida_magic(options.get("magic"))) as link:
                    link.handshake()
                self._post("remote_status", connected=True, message=f"Ruida controller available: {link.address[0]}")
            except Exception as exc:
                self._post("remote_status", connected=False, message=f"{type(exc).__name__}: {exc}")
        threading.Thread(target=worker, name="LasercaRuidaTest", daemon=True).start()

    def _ruida_upload_start(self, host: str, gcode: str, options: dict) -> None:
        _ruida_job_from_gcode(gcode, options)  # checks the G-code before connecting
        magic = _ruida_magic(options.get("magic"))

        def progress(index: int, total: int) -> None:
            self._post("remote_job", state="uploading", progress=5 + int(90 * index / total),
                       message=f"Sending Ruida job {index}/{total}")

        def worker():
            try:
                self._post("remote_job", state="uploading", progress=5, message="Connecting to the Ruida controller…")
                with RuidaLink(host, magic) as link:
                    link.handshake()
                    sent, head = _ruida_job_for_head(gcode, options, link.request)
                    self._post("serial_tx", text=_ruida_start_note(sent, head))
                    link.send_job(sent.commands, progress)
                self._post("remote_status", connected=True, message=f"Ruida controller available: {link.address[0]}")
                self._post("remote_job", state="running", progress=100, message="Ruida job sent; the controller starts it.")
            except Exception as exc:
                self._post("remote_status", connected=False, message=f"{type(exc).__name__}: {exc}")
                self._post("remote_job", state="error", progress=0, message=f"Ruida job failed: {exc}")
        threading.Thread(target=worker, name="LasercaRuidaUpload", daemon=True).start()

    def _ruida_control(self, host: str, options: dict, action: str) -> None:
        command = RUIDA_CONTROL.get(action)
        if command is None:
            raise RuidaError(f"Ruida controllers do not run G-code. {RUIDA_GCODE_HELP}")
        magic = _ruida_magic(options.get("magic"))

        def worker():
            try:
                with RuidaLink(host, magic) as link:
                    link.exchange(command)
                self._post("serial_tx", text=f"[RUIDA] {action}")
                state = {"pause": "paused", "resume": "running", "emergency": "emergency"}.get(action, "idle")
                self._post("remote_job", state=state, progress=None, message=f"Ruida: {action}")
                self._post("remote_status", connected=True, message=f"Ruida controller available: {link.address[0]}")
            except Exception as exc:
                self._post("remote_status", connected=False, message=f"{type(exc).__name__}: {exc}")
                self._post("error", message=f"Ruida command failed: {exc}")
        threading.Thread(target=worker, name="LasercaRuidaCommand", daemon=True).start()

    def _save_rd_with_dialog(self, data: bytes, suggested: str) -> None:
        fallback = str(_user_dialog_dir() / Path(suggested).name)
        try:
            path = _save_file(_tr("Save Ruida job"), [(_tr("Ruida job (*.rd)"), "*.rd"), (_tr("All files"), "*.*")],
                              "rd", suggested)
        except NativeDialogUnavailable:
            self._post("save_path_needed", kind="rd", message="", suggested=fallback)
            return
        except (RuntimeError, OSError) as exc:
            self._post("save_path_needed", kind="rd", message=str(exc), suggested=fallback)
            return
        if path:
            self._write_rd(Path(path), data)

    def _may_write(self, file: Path, kind: str, msg: dict) -> bool:
        """The path dialog has no overwrite prompt of its own, so an existing file is confirmed in the page first."""
        if not file.exists() or msg.get("overwrite"):
            return True
        self._post("save_exists", kind=kind, path=str(file))
        return False

    def _write_rd(self, file: Path, data: bytes) -> None:
        if not file.suffix:
            file = file.with_suffix(".rd")
        file.write_bytes(data)
        self._post("file_saved", kind="rd", path=str(file), name=file.name)

    def _settings_not_saved(self, exc: Exception, explicit: bool) -> None:
        """Report every failed Save click, but only the first of a row of failed automatic saves."""
        if explicit or not self._save_failed:
            self._post("machine_settings_saved", ok=False, path="", message=f"Settings were not saved: {exc}")
        self._save_failed = True

    def on_message(self, msg):
        msg = msg or {}
        command = msg.get("command", "") if isinstance(msg, dict) else ""
        try:
            if command == "init":
                cfg = self._config_dict()
                defaults = self.get_default_config()
                base_settings = defaults["settings"].copy()
                printers, current_printer, printer_error = _orca_printer_presets()
                laser_libraries = _load_laser_libraries()
                if not laser_libraries and isinstance(cfg.get("laserModuleLibraries"), dict):
                    laser_libraries = _clean_laser_libraries(cfg.get("laserModuleLibraries"))

                machine_settings = cfg.get("machineSettings", {}) if isinstance(cfg.get("machineSettings"), dict) else {}
                if not machine_settings and isinstance(cfg.get("machines"), list) and cfg.get("machines"):
                    old_active = str(cfg.get("activeMachineId") or "")
                    old = next((m for m in cfg["machines"] if isinstance(m, dict) and str(m.get("id")) == old_active), None)
                    if old is None:
                        old = next((m for m in cfg["machines"] if isinstance(m, dict)), None)
                    if old and isinstance(old.get("settings"), dict) and current_printer:
                        machine_settings[current_printer] = dict(old["settings"])

                for printer in printers:
                    external = printer.get("lasercaSettings")
                    if isinstance(external, dict) and external:
                        machine_settings[printer["name"]] = external

                names = {p["name"] for p in printers}
                active_name = current_printer if current_printer in names else str(cfg.get("activePrinterName") or "")
                if active_name not in names:
                    active_name = printers[0]["name"] if printers else _tr("Default laser")
                if not printers:
                    printers = [{"name": _tr("Default laser"), "label": _tr("Default laser"), "file": "", "isUser": True, "isSystem": False, "bedWidth": 600, "bedHeight": 400}]
                    active_name = _tr("Default laser")

                active_printer = next((p for p in printers if p["name"] == active_name), printers[0])
                settings = base_settings.copy()
                if active_printer.get("bedWidth"):
                    settings["bedWidth"] = active_printer["bedWidth"]
                if active_printer.get("bedHeight"):
                    settings["bedHeight"] = active_printer["bedHeight"]
                saved = machine_settings.get(active_name)
                active_saved = _active_laser_module_settings(saved)
                if active_saved:
                    settings.update(active_saved)
                elif isinstance(cfg.get("settings"), dict):
                    settings.update(cfg["settings"])

                self._post("init", version=LASERCA_VERSION, settings=settings, printers=printers,
                           currentPrinterName=current_printer, serialProtocol=self._serial_protocol,
                           activePrinterName=active_name, machineSettings=machine_settings,
                           laserModuleLibraries=laser_libraries,
                           printerError=printer_error, ports=_list_ports(), nativePicker=_native_picker_available(),
                           connected=bool(self._serial and self._serial.is_open),
                           port=(self._serial.port if self._serial else ""), fonts=_windows_fonts() if os.name == "nt" else [])
                return

            if command == "printers":
                printers, current_printer, printer_error = _orca_printer_presets()
                self._post("printers", printers=printers, currentPrinterName=current_printer, printerError=printer_error)
                return

            if command == "current_printer":
                self._post("current_printer", currentPrinterName=_orca_current_printer_name())
                return

            if command == "save_machine_settings":
                raw = msg.get("machineSettings", {})
                raw_libraries = msg.get("laserModuleLibraries", {})
                active_name = str(msg.get("activePrinterName", ""))[:300]
                explicit = bool(msg.get("explicit", False))
                if not isinstance(raw, dict):
                    raise ValueError("Invalid machine profile configuration.")
                defaults = self.get_default_config()["settings"]
                cleaned = {}
                for name, values in list(raw.items())[:200]:
                    if not isinstance(values, dict):
                        continue
                    cleaned[str(name)[:300]] = _clean_machine_bundle(values, defaults)

                libraries = _clean_laser_libraries(raw_libraries)
                cfg = self._config_dict()
                cfg["machineSettings"] = cleaned
                cfg["laserModuleLibraries"] = libraries
                cfg["activePrinterName"] = active_name
                if active_name in cleaned:
                    cfg["settings"] = _active_laser_module_settings(cleaned[active_name])
                self._save_cfg(cfg)
                try:
                    _save_laser_libraries(libraries)
                except Exception as exc:
                    self._settings_not_saved(exc, explicit)
                    return

                saved_path = ""
                if active_name in cleaned:
                    printers, _current, _printer_error = _orca_printer_presets()
                    profile = next((p for p in printers if p.get("name") == active_name), None)
                    if profile is None:
                        profile = {"name": active_name, "file": "", "isUser": True}
                    try:
                        saved_path = _save_laserca_profile(profile, cleaned[active_name])
                    except Exception as exc:
                        self._settings_not_saved(exc, explicit)
                        return
                self._save_failed = False
                if explicit:
                    self._post("machine_settings_saved", ok=True, message="Settings saved.", path=saved_path)
                return


            if command == "save_settings":
                settings = msg.get("settings", {})
                if not isinstance(settings, dict):
                    raise ValueError("Invalid configuration.")
                cfg = self._config_dict()
                cfg["settings"] = settings
                self._save_cfg(cfg)
                return

            if command == "text_outline":
                try:
                    segments = _windows_text_outline(str(msg.get("text", "")), str(msg.get("font", "Segoe UI")), msg.get("heightMm", 30))
                    self._post("text_outline_result", ok=True, segments=segments)
                except Exception as exc:
                    self._post("text_outline_result", ok=False, message=str(exc), segments=[])
                return

            if command == "text_preview":
                # Same outline as text_outline, for the live preview in the Text maker; seq lets the page drop old answers.
                seq = msg.get("seq", 0)
                sample = bool(msg.get("sample", False))
                try:
                    segments = _windows_text_outline(str(msg.get("text", "")), str(msg.get("font", "Segoe UI")), msg.get("heightMm", 30))
                    self._post("text_preview_result", ok=True, seq=seq, sample=sample, segments=segments)
                except Exception as exc:
                    self._post("text_preview_result", ok=False, seq=seq, sample=sample, message=str(exc), segments=[])
                return

            if command == "test_pattern_text":
                try:
                    font = str(msg.get("font", "Segoe UI"))
                    height = msg.get("heightMm", 4)
                    texts = msg.get("texts", [])
                    if not isinstance(texts, list):
                        raise ValueError("Invalid test pattern labels.")
                    items = [_windows_text_outline(str(text), font, height) for text in texts[:80]]
                    self._post("test_pattern_text_result", ok=True, items=items)
                except Exception as exc:
                    self._post("test_pattern_text_result", ok=False, message=str(exc), items=[])
                return

            if command == "ports":
                self._post("ports", ports=_list_ports())
                return

            if command == "fonts":
                self._post("fonts", fonts=_windows_fonts())
                return

            ruida = msg.get("ruida") if isinstance(msg.get("ruida"), dict) else {}
            is_ruida = str(msg.get("hostType", "")).lower() == "ruida"

            if command in ("save_rd", "save_rd_to_path"):
                data = _ruida_file_bytes(str(msg.get("gcode", "")), ruida)
                if command == "save_rd_to_path":
                    path = str(msg.get("path", "")).strip()
                    if not path:
                        raise ValueError("Select a save path.")
                    file = _resolve_user_path(path)
                    if not file.suffix:
                        file = file.with_suffix(".rd")
                    if self._may_write(file, "rd", msg):
                        self._write_rd(file, data)
                else:
                    suggested = str(msg.get("suggested", "laser_job.rd"))
                    self._file_dialog(lambda: self._save_rd_with_dialog(data, suggested))
                return

            if is_ruida and command == "remote_test":
                self._ruida_test(str(msg.get("host", "")), ruida)
                return

            if is_ruida and command == "remote_upload_start":
                if str(msg.get("action", "upload_start")) == "upload":
                    raise RuidaError("A Ruida controller starts a job as soon as it receives it. "
                                     "Use Save .rd to keep a job for the USB stick.")
                gcode = str(msg.get("gcode", ""))
                if not gcode.strip():
                    raise RuntimeError("G-code is empty.")
                self._ruida_upload_start(str(msg.get("host", "")), gcode, ruida)
                return

            if is_ruida and command in ("remote_gcode", "remote_gcode_sequence"):
                self._ruida_control(str(msg.get("host", "")), ruida, str(msg.get("jobControl", "")))
                return

            if command in ("open_import_path", "open_dxf_path", "open_project_path", "open_gcode_path", "open_gerber_path"):
                path = str(msg.get("path", "")).strip()
                if not path:
                    raise ValueError("Select a file path.")
                self._deliver_file(command.removeprefix("open_").removesuffix("_path"), _resolve_user_path(path))
                return

            if command == "open_binary_dxf":
                data = base64.b64decode(str(msg.get("data", "")))
                self._post("file_dxf", name=str(msg.get("name", "")), path="", text=_binary_dxf_to_text(data))
                return

            if command == "open_rd":
                data = base64.b64decode(str(msg.get("data", "")))
                self._post("file_rd", name=str(msg.get("name", "")), path="", rd=_rd_import(data))
                return

            if command in ("save_project_to_path", "save_gcode_to_path"):
                kind = "project" if command == "save_project_to_path" else "gcode"
                path = str(msg.get("path", "")).strip()
                if not path:
                    raise ValueError("Select a save path.")
                file = _resolve_user_path(path)
                if not file.suffix:
                    file = file.with_suffix(".laserca.json" if kind == "project" else ".gcode")
                if not self._may_write(file, kind, msg):
                    return
                _write_text(str(file), str(msg.get("text", "")))
                if kind == "project":
                    self._last_project = str(file)
                else:
                    self._last_gcode = str(file)
                self._post("file_saved", kind=kind, path=str(file), name=file.name)
                return

            if command in ("open_import", "open_dxf", "open_project", "open_gcode", "open_gerber"):
                kind = command.removeprefix("open_")
                self._file_dialog(lambda: self._open_with_dialog(kind))
                return

            if command in ("save_project", "save_gcode"):
                kind = command.removeprefix("save_")
                text = str(msg.get("text", ""))
                suggested = str(msg.get("suggested", "laser_project.laserca.json" if kind == "project" else "laser_job.gcode"))
                self._file_dialog(lambda: self._save_with_dialog(kind, text, suggested))
                return

            if command == "remote_test":
                host_type = str(msg.get("hostType", "duet"))
                host = str(msg.get("host", "")).strip()
                password = str(msg.get("password", ""))
                self._remote_test(host_type, host, password)
                return

            if command == "remote_upload_start":
                host = str(msg.get("host", "")).strip()
                password = str(msg.get("password", ""))
                filename = str(msg.get("filename", "laser_job.gcode"))
                gcode = str(msg.get("gcode", ""))
                if not gcode.strip():
                    raise RuntimeError("G-code is empty.")
                start = str(msg.get("action", "upload_start")) != "upload"
                self._remote_upload_start(str(msg.get("hostType", "duet")), host, password, filename, gcode, start)
                return

            if command == "remote_homing_status":
                host = str(msg.get("host", "")).strip()
                password = str(msg.get("password", ""))
                self._remote_homing_status(str(msg.get("hostType", "duet")), host, password, str(msg.get("purpose", "status")))
                return

            if command == "remote_gcode_sequence":
                host = str(msg.get("host", "")).strip()
                password = str(msg.get("password", ""))
                raw_lines = msg.get("lines", [])
                lines = raw_lines if isinstance(raw_lines, list) else str(raw_lines).splitlines()
                self._remote_send_sequence(str(msg.get("hostType", "duet")), host, password, [str(x) for x in lines])
                return

            if command == "remote_gcode":
                host = str(msg.get("host", "")).strip()
                password = str(msg.get("password", ""))
                line = str(msg.get("line", "")).strip()
                if not line:
                    return
                self._remote_send_code(str(msg.get("hostType", "duet")), host, password, line, str(msg.get("jobControl", "")))
                return

            if command == "connect":
                port = str(msg.get("port", "")).strip()
                baud = int(msg.get("baud", 115200))
                if not port:
                    raise RuntimeError("Select a serial port.")
                ruida = msg.get("ruida") if isinstance(msg.get("ruida"), dict) else {}
                self._connect(port, baud, "ruida" if msg.get("protocol") == "ruida" else "gcode", ruida)
                return

            if command == "disconnect":
                self._disconnect()
                return

            if command in ("ruida_jog", "ruida_home", "ruida_position"):
                self._ruida_manual(command, msg)
                return

            if command == "ruida_gcode":
                self._ruida_gcode(msg)
                return

            if command == "ruida_preview":
                ruida = msg.get("ruida") if isinstance(msg.get("ruida"), dict) else {}
                sources: list[int] = []
                try:
                    lines = _ruida_describe(_ruida_job_from_gcode(str(msg.get("gcode", "")), ruida, sources=sources), ruida)
                except RuidaError as exc:
                    lines = [f"; {exc}"]
                # sources: the G-code line of each listed command, so the page can mark the current one
                self._post("ruida_preview", lines=lines, sources=sources[:RUIDA_LISTING_LIMIT])
                return

            if self._serial_protocol == "ruida" and command in ("serial_send", "serial_sequence"):
                raise RuidaError(f"Ruida controllers do not run G-code. {RUIDA_GCODE_HELP}")

            if command == "stream_start" and self._serial is not None and \
                    self._serial_protocol != ("ruida" if msg.get("protocol") == "ruida" else "gcode"):
                raise RuntimeError("The controller type changed after connecting. Disconnect and connect again.")

            if self._serial_protocol == "ruida" and command == "stream_start":
                ruida = msg.get("ruida") if isinstance(msg.get("ruida"), dict) else {}
                self._start_ruida_usb(str(msg.get("gcode", "")), ruida)
                return

            if self._serial_protocol == "ruida" and command in ("stream_pause", "stream_stop", "emergency_stop"):
                if command == "stream_pause":
                    action = "resume" if self._ruida_paused else "pause"
                    self._ruida_usb_send(RUIDA_CONTROL[action])
                    self._ruida_paused = action == "pause"
                    self._post("stream_state", state="paused" if self._ruida_paused else "running", progress=None,
                               message=f"Ruida: {action}")
                else:
                    self._stream_cancel.set()
                    self._ruida_usb_send(RUIDA_CONTROL["stop"])
                    self._ruida_paused = False
                    self._post("stream_state", state="stopped" if command == "stream_stop" else "emergency",
                               progress=None, message="Ruida: stop" if command == "stream_stop"
                               else "Ruida stop sent (this is not a hardware emergency stop)")
                return

            if command == "serial_sequence":
                raw_lines = msg.get("lines", [])
                lines = raw_lines if isinstance(raw_lines, list) else str(raw_lines).splitlines()
                for line in lines:
                    line = str(line).strip()
                    if line:
                        self._send_line(line)
                return

            if command == "serial_send":
                self._send_line(str(msg.get("line", "")))
                return

            if command == "stream_start":
                self._start_stream(str(msg.get("gcode", "")), float(msg.get("delayMs", 2)))
                return

            if command == "stream_pause":
                if not self._stream_running:
                    return
                paused = not self._stream_pause.is_set()
                if paused:
                    self._stream_pause.set()
                    try:
                        self._send_line("M400")
                        self._send_line("M5")
                    except Exception:
                        pass
                else:
                    try:
                        self._send_line("M3 S0")
                    finally:
                        self._stream_pause.clear()
                self._post("stream_state", state="paused" if paused else "running", progress=None)
                return

            if command == "stream_stop":
                self._stream_cancel.set()
                self._stream_pause.clear()
                try:
                    self._send_line("M5")
                except Exception:
                    pass
                return

            if command == "emergency_stop":
                self._stream_cancel.set()
                self._stream_pause.clear()
                self._send_line("M112")
                self._post("stream_state", state="emergency", progress=None, message="M112 sent")
                return

            self._error(f"Unknown plugin command: {command}")
        except Exception as exc:
            self._error(exc)

    def __del__(self):
        try:
            self._disconnect(notify=False)
        except Exception:
            pass


def _permission_request() -> dict:
    """Everything this plugin needs from the host, so it can be approved once when the plugin loads."""
    home = Path.home()

    def tree(path) -> str:
        return str(path) + os.sep + "*"

    shared = [tree(home)]
    if os.name != "nt":
        shared += [tree(Path(mount)) for mount in ("/media", "/mnt", "/run/media", "/Volumes") if Path(mount).is_dir()]
    read, readwrite = list(shared), list(shared)
    if os.name != "nt":
        read += [tree(folder) for folder in _font_directories()]
        if sys.platform == "darwin":
            read.append(tree(Path("/dev")))  # macOS port names are only known from a directory listing
        readwrite += [device for kind in ("ttyUSB", "ttyACM", "ttyAMA") for number in range(16)
                      if os.path.exists(device := f"/dev/{kind}{number}")]
    return {"fs_read": read, "fs_readwrite": readwrite, "threading": True}


def _request_permissions() -> None:
    request = getattr(orca, "request_permissions", None)
    if request is None:
        return
    wanted = _permission_request()
    signature = (request.__doc__ or "").split("\n", 1)[0]
    accepted = set(re.findall(r"(\w+)\s*:", signature)) or set(wanted)
    kwargs = {name: value for name, value in wanted.items() if name in accepted}
    if kwargs:
        request(**kwargs)


@orca.plugin
class LasercaPlugin(orca.base):
    def register_capabilities(self):
        _request_permissions()
        orca.register_capability(LaserPage)
