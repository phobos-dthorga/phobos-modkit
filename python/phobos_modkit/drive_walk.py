"""Every folder and file of one drive with the room it takes, read as fast as the system lists them (1.385.0). Game-free.

It only reads, and only what a folder's own listing says: no file is opened, so nothing kept in the cloud is fetched and no last-opened
time changes. drive_space.py keeps the answer and shows it.

- **The room a file takes on the disk**, not its length: a packed or partly empty file counts for what it uses.
- **A file with several names (hard links) counts once**, at the name that comes first in order.
- **A link to elsewhere is never followed**, nor a folder where another drive is mounted: what is behind it belongs to that place.
- **A file kept in the cloud counts for what of it is here**; the rest is told apart. A folder whose listing is itself partly in the cloud is
  asked only for what is on the disk, and one that would be fetched by opening it is not opened, so a look never downloads anything.
- **What could not be read is listed with the reason.**

Windows gives a file's room, its number and its marks in the folder's listing, in one system call for hundreds of files. Two things it does
not say there are asked for by name: a file kept small by Windows' own packing (`compact /exe`), which lists as taking nothing; and which of
two differing sizes is right for a file with several names, where the larger is taken, since a name Windows has not caught up with keeps an
older, smaller one. Linux says everything in one look at each file.

Several folders are listed at once, since the time goes on waiting for the system. The answer never depends on which came back first.
"""
from __future__ import annotations

from array import array
import ctypes
from dataclasses import dataclass, field
import os
import queue
import stat
import sys
import threading
import time

READERS = min(8, os.cpu_count() or 2)
AHEAD = 4 * READERS                 # folders handed out at a time; the rest wait here, so memory stays small
SAY_EVERY_S = 0.4
#: A folder or file below this is kept only inside its folder's total, so an answer stays a few megabytes however large the drive.
KEEP = 10 * 1024 * 1024
LINK, MOUNT, CLOUD = "link", "mount", "cloud"
#: Ends the path of a folder to be asked only for what is on this disk. No Windows name can hold it.
PARTLY = "|partly"


@dataclass
class Listing:
    """One folder's own content: what is in it directly, never deeper."""
    folders: list = field(default_factory=list)     # names
    names: list = field(default_factory=list)       # every name in it, for recognising what the folder is
    files: list = field(default_factory=list)       # (name, room, number or 0, last changed)
    online: int = 0                                 # bytes of its files that are only in the cloud
    online_files: int = 0
    passed: list = field(default_factory=list)      # (name, LINK, MOUNT or CLOUD)
    partly: set = field(default_factory=set)        # its folders whose own listing is partly in the cloud
    error: str = ""


@dataclass
class Tree:
    """What a walk found. A folder is a number: its parent's, its name and so on are at that place in each list; 0 is the drive."""
    root: str
    parent: array = field(default_factory=lambda: array("q", [-1]))
    name: list = field(default_factory=lambda: [""])
    room: list = field(default_factory=lambda: [0])          # bytes of the files directly in it; of all beneath it after `add_up`
    files: list = field(default_factory=lambda: [0])
    folders: list = field(default_factory=lambda: [0])
    newest: list = field(default_factory=lambda: [0])        # the last change to any file, in seconds
    online: list = field(default_factory=lambda: [0])
    kind: list = field(default_factory=lambda: [None])       # what the folder was recognised as, by drive_kinds
    near: list = field(default_factory=lambda: [None])       # that, or the kind of the nearest folder above that has one
    large: list = field(default_factory=list)                # [folder, name, room, last changed], for files of KEEP or more
    unread: list = field(default_factory=list)               # (path, reason)
    links: int = 0
    mounts: list = field(default_factory=list)
    away: int = 0                                            # folders whose listing is in the cloud, wholly or partly
    online_files: int = 0
    shared: int = 0                                          # names beyond the first of files with several
    shared_room: int = 0                                     # what they would have added
    seconds: float = 0.0
    now: float = field(default_factory=time.time)           # a file dated later than this says nothing about when it changed

    def path(self, folder):
        parts = []
        while folder > 0:
            parts.append(self.name[folder])
            folder = self.parent[folder]
        return os.path.join(self.root, *reversed(parts))

    def path_of(self, folder, name):
        return os.path.join(self.path(folder), name)


# ---------------------------------------------------------------- one folder on Windows

_ARE_FOLDERS, _REPARSE, _OFFLINE, _ON_OPEN, _ON_ACCESS = 0x10, 0x400, 0x1000, 0x40000, 0x400000
_POINTS_ELSEWHERE = 0x20000000          # a reparse tag's "name surrogate" bit: a symbolic link, a junction or a mounted drive
_MOUNT_POINT = 0xA0000003
_WITH_NUMBERS, _WITH_NUMBERS_NT = 10, 37   # FileIdBothDirectoryInfo, and the same by the system's lower door
_ON_DISK_ONLY, _NT_NO_MORE = 0x08, (0x80000006, 0xC000000F)      # SL_RETURN_ON_DISK_ENTRIES_ONLY; no more files, no such file
_NO_MORE, _VANISHED, _NOT_SUPPORTED = 18, (2, 3, 303), (1, 50, 87, 124)
_BUFFER = 256 * 1024
_EPOCH = 116444736000000000
_REASONS = {5: "Windows does not let this account open it", 32: "another program holds it", 21: "the drive is not ready",
            1392: "it is damaged: Windows says it cannot be read", 1920: "Windows cannot reach it"}


class _Windows:
    def __init__(self):
        import struct
        from ctypes import wintypes as w
        self.kernel = kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p)
        kernel.GetFileInformationByHandleEx.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, w.DWORD)
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel.GetCompressedFileSizeW.argtypes = (w.LPCWSTR, ctypes.POINTER(w.DWORD))
        kernel.GetCompressedFileSizeW.restype = w.DWORD
        # FILE_ID_BOTH_DIR_INFO: next, index, made, opened, written, changed, length, room, marks, name's length, tag; the number at 96.
        self.entry = struct.Struct("<II6q3I")
        self.number = struct.Struct("<Q")
        self.own = threading.local()
        self.below = ctypes.WinDLL("ntdll")
        self.below.NtQueryDirectoryFileEx.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                      ctypes.c_void_p, w.ULONG, ctypes.c_int, w.ULONG, ctypes.c_void_p)
        self.below.NtQueryDirectoryFileEx.restype = w.ULONG

    def _more(self, handle, buffer, on_disk_only):
        """The next part of a folder's listing into the buffer; False at its end."""
        if on_disk_only:
            answer = (ctypes.c_void_p * 2)()
            said = self.below.NtQueryDirectoryFileEx(handle, None, None, None, answer, buffer, _BUFFER, _WITH_NUMBERS_NT, _ON_DISK_ONLY, None)
            if said in _NT_NO_MORE:
                return False
            if said:
                raise ctypes.WinError(self.below.RtlNtStatusToDosError(said))
            return True
        if self.kernel.GetFileInformationByHandleEx(handle, _WITH_NUMBERS, buffer, _BUFFER):
            return True
        error = ctypes.get_last_error()
        if error != _NO_MORE:
            raise ctypes.WinError(error)
        return False

    def packed_size(self, path):
        high = ctypes.c_ulong(0)
        ctypes.set_last_error(0)
        low = self.kernel.GetCompressedFileSizeW(path, ctypes.byref(high))
        return 0 if low == 0xFFFFFFFF and ctypes.get_last_error() else (high.value << 32) | low

    def entries(self, path, on_disk_only=False):
        """(name, last changed, length, room, marks, tag, number) of everything in a folder, or only of what is on this disk. Raises OSError."""
        buffer = getattr(self.own, "buffer", None)
        if buffer is None:
            buffer = self.own.buffer = ctypes.create_string_buffer(_BUFFER)
        # FILE_LIST_DIRECTORY; shared with everyone; must exist; a folder (BACKUP_SEMANTICS), itself and never what it points to.
        handle = self.kernel.CreateFileW(path, 1, 7, None, 3, 0x02000000 | 0x00200000, None)      # the lower door needs a handle that waits; CreateFile adds SYNCHRONIZE itself
        if handle in (None, ctypes.c_void_p(-1).value):
            raise ctypes.WinError(ctypes.get_last_error())
        found, start, unpack, number = [], ctypes.addressof(buffer), self.entry.unpack_from, self.number.unpack_from
        try:
            while self._more(handle, buffer, on_disk_only):
                at = 0
                while True:
                    step, _, _, _, written, _, length, room, marks, letters, tag = unpack(buffer, at)
                    name = ctypes.wstring_at(start + at + 104, letters // 2)
                    if name != "." and name != "..":
                        found.append((name, written, length, room, marks, tag if marks & _REPARSE else 0, number(buffer, at + 96)[0]))
                    if not step:
                        break
                    at += step
        finally:
            self.kernel.CloseHandle(handle)
        return found

    def listing(self, path):
        found, on_disk_only = Listing(), path.endswith(PARTLY)
        path = path.removesuffix(PARTLY)
        try:
            entries = self.entries(path, on_disk_only)
        except OSError as error:
            if error.winerror in _VANISHED:
                return found
            if error.winerror in _NOT_SUPPORTED:        # a file system that cannot list this way: by name, with lengths alone
                return plain_listing(path)
            found.error = _REASONS.get(error.winerror) or (error.strerror or str(error)).strip().rstrip(".")
            return found
        for name, written, length, room, marks, tag, number in entries:
            found.names.append(name)
            if marks & _ARE_FOLDERS:
                if tag & _POINTS_ELSEWHERE:
                    found.passed.append((name, LINK))
                elif marks & _ON_OPEN:
                    found.passed.append((name, CLOUD))
                else:
                    found.folders.append(name)
                    if marks & _ON_ACCESS:
                        found.partly.add(name)
                continue
            if length and marks & (_ON_ACCESS | _ON_OPEN | _OFFLINE):
                found.online += max(0, length - room)
                found.online_files += room < length
            elif length and not room:
                room = self.packed_size(path.rstrip("\\") + "\\" + name)
            found.files.append((name, room, number, max(0, (written - _EPOCH) // 10_000_000)))
        return found


# ---------------------------------------------------------------- one folder elsewhere

def plain_listing(path, device=None):
    """A folder's listing through Python alone: Linux, and a Windows file system that cannot say more."""
    found = Listing()
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                found.names.append(entry.name)
                try:
                    info = entry.stat(follow_symlinks=False)
                    if entry.is_dir(follow_symlinks=False):
                        if entry.is_junction():
                            found.passed.append((entry.name, LINK))
                        elif device is not None and info.st_dev != device:
                            found.passed.append((entry.name, MOUNT))
                        else:
                            found.folders.append(entry.name)
                        continue
                except FileNotFoundError:
                    continue
                except OSError as error:
                    found.error = found.error or f"{entry.name}: {error.strerror or error}"
                    continue
                if stat.S_ISLNK(info.st_mode):
                    found.passed.append((entry.name, LINK))
                room = info.st_blocks * 512 if hasattr(info, "st_blocks") else info.st_size
                found.files.append((entry.name, room, info.st_ino if info.st_nlink > 1 else 0, int(max(0, info.st_mtime))))
    except FileNotFoundError:
        pass
    except OSError as error:
        found.error = "this account may not open it" if isinstance(error, PermissionError) else error.strerror or str(error)
    return found


def lister(root):
    """(the function that lists one folder, the root as it wants it)."""
    if sys.platform == "win32":
        full = os.path.abspath(root)
        return _Windows().listing, full if full.startswith("\\\\") else "\\\\?\\" + full
    device = os.stat(root).st_dev
    return lambda path: plain_listing(path, device), root


# ---------------------------------------------------------------- the whole drive

def walk(root, kinds=None, progress=None, used=0, one_name=False, keep=KEEP, readers=READERS, listing=None):
    """The Tree of everything under root. `kinds` recognises folders (drive_kinds.Kinds); `used` is what the drive says is taken, for the
    bar; `one_name` says this file system has no hard links, so its files' numbers mean nothing."""
    began = time.monotonic()
    one, start = (listing, str(root)) if listing else lister(root)
    tree = Tree(str(root))
    jobs, answers = queue.SimpleQueue(), queue.SimpleQueue()

    def reader():
        while (job := jobs.get()) is not None:
            try:
                answers.put((job[0], one(job[1])))
            except Exception as error:  # noqa: BLE001 - one folder that cannot be read must not leave the walk waiting for ever
                answers.put((job[0], Listing(error=str(error) or type(error).__name__)))

    crew = [threading.Thread(target=reader, daemon=True) for _ in range(readers)]
    for thread in crew:
        thread.start()
    waiting, out, said, total = [(0, start)], 0, began, 0
    paths = {0: start}
    numbers, rooms, places = array("Q"), array("Q"), array("q")      # every file with a number: which it is, its room and its folder
    try:
        while waiting or out:
            while waiting and out < AHEAD:
                jobs.put(waiting.pop())
                out += 1
            folder, found = answers.get()
            out -= 1
            total += _take(tree, folder, found, paths, waiting, (numbers, rooms, places), kinds, one_name, keep)
            now = time.monotonic()
            if progress and now - said > SAY_EVERY_S:
                said = now
                known = {"step": min(total, used) >> 20, "of": used >> 20} if used >> 20 else {}
                progress(f"Reading {root}", **known, detail=f"{sum(tree.files):,} files in {len(tree.name):,} folders so far")
    finally:
        for _ in crew:
            jobs.put(None)
    if progress:
        progress("Adding up")
    _count_once(tree, numbers, rooms, places)
    tree.large.sort(key=lambda f: (-f[2], tree.path(f[0]), f[1]))
    tree.unread.sort(key=lambda u: (u[0].count(os.sep), u[0]))      # the ones nearest the top first: they can hold the most
    tree.mounts.sort()
    tree.seconds = time.monotonic() - began
    return tree


def _take(tree, folder, found, paths, waiting, seen, kinds, one_name, keep):
    """One folder's listing into the tree; returns the bytes it added."""
    here = paths.pop(folder)
    if found.error:
        tree.unread.append((tree.path(folder), found.error))
    if kinds:
        kinds.settle(tree, folder, found)
    numbers, rooms, places = seen
    room = newest = 0
    for name, size, number, changed in found.files:
        room += size
        if newest < changed <= tree.now:
            newest = changed
        if number and not one_name:
            numbers.append(number)
            rooms.append(size)
            places.append(folder)
        if size >= keep:
            tree.large.append([folder, name, size, changed, number])
    tree.room[folder], tree.files[folder], tree.newest[folder] = room, len(found.files), newest
    tree.online[folder] = found.online
    tree.online_files += found.online_files
    for name, why in found.passed:
        if why == LINK:
            tree.links += 1
        elif why == MOUNT:
            tree.mounts.append(os.path.join(tree.path(folder), name))
        else:
            tree.away += 1
    tree.away += len(found.partly)
    tree.folders[folder] = len(found.folders)
    for name in found.folders:
        child = len(tree.name)
        tree.parent.append(folder)
        tree.name.append(name)
        for column in (tree.room, tree.files, tree.folders, tree.newest, tree.online):
            column.append(0)
        tree.kind.append(kinds.by_name(tree, folder, name, found.names) if kinds else None)
        tree.near.append(tree.kind[child] or tree.near[folder])
        paths[child] = os.path.join(here, name)
        waiting.append((child, paths[child] + PARTLY if name in found.partly else paths[child]))
    return room


def _count_once(tree, numbers, rooms, places):
    """Takes every name of a file but one out of its folder's room, and gives that one the largest size any of its names showed."""
    ordered = sorted(numbers)
    several = {a for a, b in zip(ordered, ordered[1:]) if a == b}
    del ordered
    if not several:
        for one in tree.large:
            del one[4]
        return
    names = {}
    for at, number in enumerate(numbers):
        if number in several:
            names.setdefault(number, []).append(at)
    large = {}
    for one in tree.large:
        large.setdefault(one[4], []).append(one)
    dropped = set()
    for number, found in names.items():
        true = max(rooms[at] for at in found)
        for at in found:
            tree.room[places[at]] -= rooms[at]
        tree.shared += len(found) - 1
        tree.shared_room += true * (len(found) - 1)
        if number in large:
            mine = sorted(large[number], key=lambda f: (tree.path(f[0]), f[1]))
            home, mine[0][2] = mine[0][0], true
            dropped.update(id(f) for f in mine[1:])
        else:
            home = min({places[at] for at in found}, key=tree.path)
        tree.room[home] += true
    tree.large = [f for f in tree.large if id(f) not in dropped]
    for one in tree.large:
        del one[4]


def add_up(tree):
    """Each folder's figures with everything beneath it. A folder always comes after the one it is in, so one pass from the end does it."""
    for folder in range(len(tree.name) - 1, 0, -1):
        above = tree.parent[folder]
        tree.room[above] += tree.room[folder]
        tree.files[above] += tree.files[folder]
        tree.folders[above] += tree.folders[folder]
        tree.online[above] += tree.online[folder]
        if tree.newest[folder] > tree.newest[above]:
            tree.newest[above] = tree.newest[folder]
    return tree
