"""Files kept compressed with zstd, checked before anything is let go (1.149.0).

Two forms, both game-free:

- **One file packed in place**: `pack` writes `<file>.zst` beside it, reads it back to check its bytes give the same SHA-256, and
  only then removes the plain file; `unpack` gives the plain file back. For what cannot be made again but is seldom opened: a
  recording of a running game, a heap snapshot.
- **A store keeping each file once** (`Store`): files named by their SHA-256 under `objects/`, each compressed. For copies taken
  again and again whose files mostly repeat, such as the Companion's records copies every six hours.

Python 3.14's own `compression.zstd` (the owner's choice of 28 Nov 2026, "Raise the floor to 3.14"), at level 3: measured the same
day on the owner's files, a .NET trace came out 11 times smaller at about 350 MB a second; level 19 gained about a quarter more at a
twentieth of the speed. Already-compressed files (pictures) pass through nearly unchanged, at little cost.

Every write goes to a `.partial` beside its place, is flushed to the disk, and is renamed when whole, so a stopped run or a power cut
leaves no half file under the real name (1.336.0). A `.partial` a stopped run left is swept after a day.

**This is the one codec for files kept for good** (docs/safe-copies.md, "Packing: the rules"). Its window is never over 2^27 bytes, the
most the plain `zstd` program opens without being told, so a packed file can always be opened without the kit.
"""
from __future__ import annotations

from compression import zstd
import hashlib
import os
from pathlib import Path
import re
import shutil
import time

SUFFIX = ".zst"
PARTIAL = ".partial"
LEVEL = 3
STRONGEST = 19                  # beyond it the gain is small and a window over 2^27 becomes likely
LONG_WINDOW = 27                # as a power of two: 128 MB, so a save's repeats far apart are seen
CHUNK = 1 << 20
ROOM_LEFT = 1 << 30             # what packing leaves free on the disk (as install backups do)
LEFT_OVER = re.compile(r"\.\d+\.partial$")
LEFT_OVER_S = 24 * 3600         # a partial this old belongs to no running pack
OBJECTS = "objects"


class PackError(ValueError):
    """A file this module will not pack or unpack, with the reason in words."""


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def packed_sum(path):
    """(SHA-256, bytes) of what a packed file holds, read without writing it out."""
    digest, size = hashlib.sha256(), 0
    with zstd.open(path, "rb") as source:
        for block in iter(lambda: source.read(CHUNK), b""):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def packed_sha256(path):
    return packed_sum(path)[0]


def _partial(path):
    return Path(f"{path}.{os.getpid()}{PARTIAL}")


def to_disk(handle):
    """Has the system write a file out, not only take it: until then a power cut leaves it empty or half there."""
    handle.flush()
    os.fsync(handle.fileno())


def options(level, long):
    """How to compress: the level and, for `long`, repeats far apart. Never a window the plain zstd program would refuse."""
    found = {zstd.CompressionParameter.compression_level: level}
    if long:
        found[zstd.CompressionParameter.enable_long_distance_matching] = 1
    if long or level > STRONGEST:
        found[zstd.CompressionParameter.window_log] = LONG_WINDOW
    return found


def _compressed(blocks, partial, level, long):
    """Writes blocks compressed into a partial file, out to the disk; returns their (SHA-256, bytes)."""
    digest, size = hashlib.sha256(), 0
    with open(partial, "wb") as raw:
        with zstd.open(raw, "wb", options=options(level, long)) as out:
            for block in blocks:
                digest.update(block)
                size += len(block)
                out.write(block)
        to_disk(raw)
    return digest.hexdigest(), size


def _blocks(handle):
    return iter(lambda: handle.read(CHUNK), b"")


def _decompress(source, target):
    partial = _partial(target)
    try:
        with zstd.open(source, "rb") as packed, open(partial, "wb") as out:
            shutil.copyfileobj(packed, out, CHUNK)
            to_disk(out)
        os.replace(partial, target)
    finally:
        if partial.exists():
            partial.unlink()


def check_room(folder, bytes_, left=ROOM_LEFT):
    """Refuses, in words, when the folder's disk is not there, or writing bytes_ would leave less than `left` free on it."""
    at = Path(folder).absolute()
    while not at.exists():
        if at.parent == at:
            raise PackError(f"the disk {at} is not there: connect it, then try again")
        at = at.parent
    free = shutil.disk_usage(at).free
    if free - bytes_ < left:
        raise PackError(f"the disk of {folder} has {free / (1 << 30):.1f} GB free, too little to pack {bytes_ / (1 << 20):.0f} MB "
                        f"and leave {left / (1 << 30):.0f} GB; nothing was written")


def sweep(folder, now=None, deep=True):
    """Removes the partial files a stopped pack left more than a day ago, under a folder; returns [(name, bytes)]."""
    folder, gone = Path(folder), []
    cutoff = (time.time() if now is None else now) - LEFT_OVER_S
    for path in (folder.rglob if deep else folder.glob)(f"*{PARTIAL}") if folder.is_dir() else ():
        try:
            found = path.stat()
            if not LEFT_OVER.search(path.name) or not path.is_file() or found.st_mtime > cutoff:
                continue
            path.unlink()
        except OSError:
            continue
        gone.append((path.name, found.st_size))
    return gone


def packed_of(path):
    """Where a file lives once packed."""
    return Path(f"{path}{SUFFIX}")


def is_packed(path):
    return Path(path).name.endswith(SUFFIX)


def present(path):
    """The plain file if it is there, else its packed form if that is, else None."""
    path = Path(path)
    if path.is_file():
        return path
    packed = packed_of(path)
    return packed if packed.is_file() else None


def pack(path, level=LEVEL, long=False, left=ROOM_LEFT):
    """Packs a file in place: writes `<file>.zst` out to the disk, reads it back to check it holds the same bytes, then removes the
    plain file. Returns the packed path. A file already packed is left as it is (`repack` makes one smaller). `long` sees repeats far
    apart, for large files such as saves. Refuses when the disk has too little room, or the file changed meanwhile."""
    path = Path(path)
    target = packed_of(path)
    if not path.is_file():
        if target.is_file():
            return target
        raise PackError(f"{path} is not there to pack")
    original = path.stat()
    check_room(path.parent, original.st_size, left)
    partial = _partial(target)
    try:
        with open(path, "rb") as plain:
            expected, _ = _compressed(_blocks(plain), partial, level, long)
        if packed_sha256(partial) != expected or sha256_of(path) != expected:
            raise PackError(f"{target} did not read back the same as {path}; the plain file is kept")
        os.utime(partial, ns=(original.st_atime_ns, original.st_mtime_ns))
        os.replace(partial, target)
    finally:
        if partial.exists():
            partial.unlink()
    now = path.stat()
    if (now.st_size, now.st_mtime_ns) != (original.st_size, original.st_mtime_ns):
        raise PackError(f"{path} changed while it was packed; the plain file is kept")
    path.unlink()
    return target


def repack(packed, level=STRONGEST, long=True, left=ROOM_LEFT):
    """Packs an already packed file again, harder: the new one is written out, read back and only then takes the old one's place, with
    its times. The old one stays when the new one is no smaller. Returns the bytes saved."""
    packed = Path(packed)
    if not is_packed(packed) or not packed.is_file():
        raise PackError(f"{packed} is not a packed file ({SUFFIX})")
    original = packed.stat()
    check_room(packed.parent, original.st_size, left)
    partial = _partial(packed)
    try:
        with zstd.open(packed, "rb") as source:
            expected, _ = _compressed(_blocks(source), partial, level, long)
        saved = original.st_size - partial.stat().st_size
        if saved <= 0:
            return 0
        if packed_sha256(partial) != expected:
            raise PackError(f"{packed} packed again did not read back the same; the first one is kept")
        os.utime(partial, ns=(original.st_atime_ns, original.st_mtime_ns))
        os.replace(partial, packed)
        return saved
    finally:
        if partial.exists():
            partial.unlink()


def unpack(packed, target=None, keep=True):
    """Writes a packed file out plain: beside it with `.zst` taken off, or to target. Refuses to write over a file already there.
    With keep=False the packed file is removed once the plain one is whole. Returns the plain path."""
    packed = Path(packed)
    if not is_packed(packed) or not packed.is_file():
        raise PackError(f"{packed} is not a packed file ({SUFFIX})")
    target = Path(target) if target is not None else packed.with_name(packed.name[: -len(SUFFIX)])
    if target.exists():
        raise PackError(f"{target} is already there; nothing was written over it")
    target.parent.mkdir(parents=True, exist_ok=True)
    _decompress(packed, target)
    stamp = packed.stat()
    os.utime(target, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    if not keep:
        packed.unlink()
    return target


def read_bytes(path):
    """A file's bytes, plain or packed: the name given, or its packed form when only that is there."""
    found = present(path) or (Path(path) if is_packed(path) and Path(path).is_file() else None)
    if found is None:
        raise FileNotFoundError(str(path))
    if is_packed(found):
        with zstd.open(found, "rb") as source:
            return source.read()
    return found.read_bytes()


class Store:
    """Files kept once each, by SHA-256, compressed, under `<folder>/objects/<first two>/<sha256>.zst`."""

    def __init__(self, folder, level=LEVEL):
        self.folder = Path(folder)
        self.objects = self.folder / OBJECTS
        self.level = level

    def path_of(self, sha):
        return self.objects / sha[:2] / f"{sha}{SUFFIX}"

    def has(self, sha):
        return self.path_of(sha).is_file()

    def put(self, source):
        """Keeps a file; returns (sha256, bytes). It is read once, hashed and compressed together, so a file another program is
        still appending to is kept as it was read, under the name of what was read. A file already kept is not written again; a
        new one is read back and checked before it counts."""
        with open(source, "rb") as plain:
            return self.put_from(plain, source)

    def put_from(self, plain, source):
        """`put` for something open already, such as a file inside a zip; `source` is its name, for a refusal (1.336.0)."""
        self.objects.mkdir(parents=True, exist_ok=True)
        partial = _partial(self.objects / "incoming")
        try:
            sha, size = _compressed(_blocks(plain), partial, self.level, False)
            target = self.path_of(sha)
            if target.is_file():
                return sha, size
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(partial, target)
        finally:
            if partial.exists():
                partial.unlink()
        if packed_sha256(target) != sha:
            target.unlink()
            raise PackError(f"the kept copy of {source} did not read back the same")
        return sha, size

    def get(self, sha, target):
        """Writes a kept file out to target, which must not exist yet, and checks it."""
        source = self.path_of(sha)
        if not source.is_file():
            raise PackError(f"the store has no file {sha}")
        target = Path(target)
        if target.exists():
            raise PackError(f"{target} is already there; nothing was written over it")
        target.parent.mkdir(parents=True, exist_ok=True)
        _decompress(source, target)
        if sha256_of(target) != sha:
            target.unlink()
            raise PackError(f"{target} did not come out the same as the file kept")
        return target

    def check(self, sha):
        """Whether a kept file is there and still reads back to its name."""
        path = self.path_of(sha)
        try:
            return path.is_file() and packed_sha256(path) == sha
        except (OSError, EOFError, zstd.ZstdError):
            return False

    def kept(self):
        """{sha256: bytes on disk} of every file kept."""
        found = {}
        if not self.objects.is_dir():
            return found
        for path in self.objects.glob(f"*/*{SUFFIX}"):
            found[path.name[: -len(SUFFIX)]] = path.stat().st_size
        return found

    def let_go(self, shas):
        """Removes the kept files named; returns (count, bytes) removed."""
        count = size = 0
        for sha in shas:
            path = self.path_of(sha)
            try:
                bytes_ = path.stat().st_size
                path.unlink()
            except OSError:
                continue
            count += 1
            size += bytes_
            try:
                path.parent.rmdir()
            except OSError:
                pass
        return count, size
