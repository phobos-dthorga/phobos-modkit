"""A file system's own compression: a file kept small where it lies, read by every program as before (1.341.0; cg-s8.1 of
phobos-rimworld, CG21, CG38 and CG39). Game-free, and one place: what uses it is safe_copies_small.py.

Never a stand-in for packing (packed.py), which shrinks a save five times further: this is for files that must stay readable in place.

- **Windows, on NTFS**: `shrink` has Windows keep one file in its own packed form, as `compact /c /exe:xpress16k` does, through the
  same system call. It is held against writers while it is done, so a file a program has open for writing is refused, not raced.
  Its time stays as it was. Any later write makes it plain again, and a copy to another disk is full size.
- **Linux**: a folder is marked, by the file system's own program, and the file system does the rest. Which program, and what to say
  where there is none, is a table of data (small-files.json).
"""
from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys

TABLE = Path(__file__).with_name("small-files.json")
#: Below this a file is not looked at: the many small ones take minutes for little (the owner's card of 27 Dec 2026, "only the big files").
LARGE = 1024 * 1024
OPEN_ELSEWHERE, NOT_WORTH_IT = "a program has it open", "it would not shrink"
_XPRESS16K = 3
_SET_BACKING, _DELETE_BACKING = 0x9030C, 0x90314          # FSCTL_SET_EXTERNAL_BACKING, FSCTL_DELETE_EXTERNAL_BACKING
_READ, _SHARE_READ, _OPEN_EXISTING = 0x80000000, 1, 3
_SHARING_VIOLATION, _NOT_BENEFICIAL = 32, 344


class CompressionError(OSError):
    """One file the file system would not make small, with the reason in words."""


def table():
    """The rows of small-files.json: which places, and how each file system does it."""
    return json.loads(TABLE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- Windows

def _kernel():
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p)
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    kernel.DeviceIoControl.argtypes = (ctypes.c_void_p, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, w.DWORD,
                                       ctypes.POINTER(w.DWORD), ctypes.c_void_p)
    kernel.GetCompressedFileSizeW.argtypes = (w.LPCWSTR, ctypes.POINTER(w.DWORD))
    kernel.GetCompressedFileSizeW.restype = w.DWORD
    return kernel


def _control(path, code, given=None):
    """One request about a file that no program may be writing meanwhile."""
    kernel = _kernel()
    handle = kernel.CreateFileW(str(path), _READ, _SHARE_READ, None, _OPEN_EXISTING, 0, None)
    if handle in (None, ctypes.c_void_p(-1).value):
        error = ctypes.get_last_error()
        raise CompressionError(OPEN_ELSEWHERE if error == _SHARING_VIOLATION else ctypes.FormatError(error))
    try:
        returned = ctypes.c_ulong()
        done = kernel.DeviceIoControl(handle, code, given, ctypes.sizeof(given) if given is not None else 0, None, 0,
                                      ctypes.byref(returned), None)
        error = ctypes.get_last_error()
    finally:
        kernel.CloseHandle(handle)
    if not done:
        raise CompressionError(NOT_WORTH_IT if error == _NOT_BENEFICIAL else ctypes.FormatError(error))


def shrink(path):
    """Has Windows keep this file small; returns the bytes it takes now. CompressionError says why when it would not."""
    if sys.platform != "win32":
        raise CompressionError("only Windows does this file by file")
    # WOF_EXTERNAL_INFO (version 1, provider 2: a file), then FILE_PROVIDER_EXTERNAL_INFO_V1 (version 1, algorithm, flags).
    _control(path, _SET_BACKING, (ctypes.c_ulong * 5)(1, 2, 1, _XPRESS16K, 0))
    return disk_size(path)


def make_plain(path):
    """The file at its full size again."""
    if sys.platform == "win32":
        _control(path, _DELETE_BACKING)


def disk_size(path, length=None):
    """The bytes a file takes on the disk; its length where the system does not say otherwise. Never more than its length."""
    length = Path(path).lstat().st_size if length is None else length
    if sys.platform != "win32" or length < LARGE:
        return length
    high = ctypes.c_ulong(0)
    ctypes.set_last_error(0)
    low = _kernel().GetCompressedFileSizeW(str(path), ctypes.byref(high))
    if low == 0xFFFFFFFF and ctypes.get_last_error():
        return length
    return min(length, (high.value << 32) | low)


# ---------------------------------------------------------------- which file system, and what it can do

def _windows_file_system(path):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    top, name = ctypes.create_unicode_buffer(1024), ctypes.create_unicode_buffer(64)
    if not kernel.GetVolumePathNameW(ctypes.c_wchar_p(str(path)), top, len(top)):
        return None
    if not kernel.GetVolumeInformationW(top, None, 0, None, None, None, name, len(name)):
        return None
    return name.value


def file_system(path, run=subprocess.run):
    """The name of the file system a folder is on, or None when nothing says."""
    if sys.platform == "win32":
        return _windows_file_system(Path(path).resolve())
    try:
        found = run(["findmnt", "-no", "FSTYPE", "-T", str(path)], capture_output=True, text=True, check=False)
    except OSError:
        return None
    return (found.stdout or "").strip() or None


def way_of(name, platform=None, rows=None):
    """The table's row for a file system on this system: {name, way, says, ...}; a `way` of None says in words why nothing is done."""
    platform = platform or sys.platform
    rows = rows or table()
    for row in rows["fileSystems"]:
        if name and name.casefold() in row["is"] and platform in row["on"]:
            return row
    others = rows["others"]
    return {"name": name or "", "way": None, "says": others.get(platform, others["other"])}


def _said(command, folder, run):
    try:
        done = run([part.replace("{folder}", str(folder)) for part in command], capture_output=True, text=True, check=False)
    except OSError as error:
        raise CompressionError(f"{command[0]}: {error.strerror or error}") from None
    if done.returncode:
        raise CompressionError((done.stderr or done.stdout or f"{command[0]} failed").strip())
    return done.stdout or ""


def is_marked(row, folder, run=subprocess.run):
    """Whether the file system says this folder is marked; None when it has no way to say."""
    if not row.get("read"):
        return None
    try:
        return row["marked"] in _said(row["read"], folder, run)
    except CompressionError:
        return False


def mark(row, folder, run=subprocess.run):
    """Marks one folder, so what is written there from now on is kept small. Nothing already there is rewritten by it."""
    _said(row["mark"], folder, run)


def folders_to_mark(base, files):
    """The folder and every folder down to each file: a mark passes to what is made later, not to folders already there."""
    base = Path(base)
    found = {base}
    for path in files:
        for folder in Path(path).parents:
            if folder == base or not folder.is_relative_to(base):
                break
            found.add(folder)
    return sorted(found)
