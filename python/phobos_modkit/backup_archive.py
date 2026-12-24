"""Install backups, each kept as a list of its files, with every file kept once (1.336.0; the owner's choice of 23 Dec 2026, "Store each
file once", reversing "One zip per backup" of 23 Nov 2026, whose zips are still read). This module names no game.

Most of each backup repeats the one before: 28 zips held 1,041 MB on 23 Dec 2026. A backup is still named `<mod>-<yyyymmdd>-<hhmmss>`,
and is one of three things in the backups folder:

- `<name>.list`: a JSON list of its files, each by path, size and SHA-256. The files are in `store/`, compressed, once each
  (packed.Store), shared by every list in the folder.
- `<name>.zip` (1.96.0): one zip. Stays a zip until `installs pack --zips` turns it into a list, on the owner's press.
- a plain folder, until the tidying after an install or a go-back turns it into a list.

Nothing goes before its new form has been read back whole and compared, file for file (`installs.pack`). `sweep` lets go only of a
kept file no list names, and of nothing at all while any list cannot be read. Writing a list and sweeping take the same lock.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import zipfile

from . import file_lock, packed

SUFFIX = ".zip"
LIST = ".list"
STORE = "store"
FORMAT = 1
PARTIAL = ".partial"
LEVEL = 6                     # a zip's: deflate's usual level; 9 gave next to nothing more on textures (agent's measurement)
STORE_LEVEL = 10              # each file is compressed once however many backups hold it (agent default)
LOCK_WAIT_S, LOCK_STALE_S = 120, 3600
CHUNK = 1024 * 1024
_MARK = ".from"               # in a peek folder: the archive's size and time it was taken from


class ArchiveError(ValueError):
    """An archive this module will not read or write, with the reason in words."""


# What reading a damaged backup can raise: a list or zip that does not read, or a kept file that is not whole.
DAMAGED = (ArchiveError, OSError, EOFError, zipfile.BadZipFile, packed.PackError, packed.zstd.ZstdError)


# ---------------------------------------------------------------- the three forms

def archive_of(backups, name):
    """Where a backup kept as a zip lives."""
    return Path(backups) / f"{name}{SUFFIX}"


def list_of(backups, name):
    """Where a backup kept as a list lives."""
    return Path(backups) / f"{name}{LIST}"


def stored(backups, name):
    """Where a backup is: its list, else its zip, else its folder; None when it is none of them."""
    for archive in (list_of(backups, name), archive_of(backups, name)):
        if archive.is_file():
            return archive
    folder = Path(backups) / name
    return folder if folder.is_dir() else None


def is_list(path):
    return Path(path).suffix.lower() == LIST and Path(path).is_file()


def is_archive(path):
    """Whether a backup is kept as a list or a zip, not as a plain folder."""
    return Path(path).suffix.lower() in (SUFFIX, LIST) and Path(path).is_file()


def names(backups):
    """Every backup's name in a folder: folders, and lists and zips without their suffix. A half-written one (.partial) is left out,
    and the folder of files kept once is no backup."""
    try:
        entries = list(Path(backups).iterdir())
    except OSError:
        return []
    found = set()
    for entry in entries:
        if entry.name.endswith(PARTIAL) or entry.name == STORE:
            continue
        if entry.is_dir():
            found.add(entry.name)
        elif is_archive(entry):
            found.add(entry.stem)
    return sorted(found)


def store(backups):
    return packed.Store(Path(backups) / STORE, STORE_LEVEL)


def store_folder(backups):
    """Where the files the lists name are kept."""
    return Path(backups) / STORE


@contextmanager
def _locked(backups):
    try:
        with file_lock.held(Path(backups) / STORE / "lock", LOCK_WAIT_S, LOCK_STALE_S):
            yield
    except file_lock.LockBusy:
        raise ArchiveError("another program is writing backups there; try again when it ends") from None


def _safe(name):
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or (path.parts and ":" in path.parts[0]):
        raise ArchiveError(f"the archive holds {name!r}, which would land outside its folder; it was not read")
    return path.as_posix()


def files_of(folder):
    """(relative path, full path) for every file under a folder, by path."""
    folder = Path(folder)
    return sorted(((p.relative_to(folder).as_posix(), p) for p in folder.rglob("*") if p.is_file()), key=lambda pair: pair[0])


def read_list(path):
    """{relative path: {"sha256", "bytes"}} of a backup kept as a list; refuses one that is damaged or leads outside its folder."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        found = {_safe(name): {"sha256": entry["sha256"], "bytes": int(entry["bytes"])} for name, entry in data["files"].items()}
    except ArchiveError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise ArchiveError(f"{Path(path).name} could not be read ({error or type(error).__name__})") from None
    if data.get("format") != FORMAT or any(len(e["sha256"]) != 64 or not e["sha256"].isalnum() for e in found.values()):
        raise ArchiveError(f"{Path(path).name} is not a list this version reads")
    return found


@contextmanager
def opened(path):
    """A backup's files, by path, in whichever form it is kept: yields [(relative path, bytes, a function that opens it)]."""
    path = Path(path)
    if is_list(path):
        kept = store(path.parent)
        yield [(relative, entry["bytes"], lambda sha=entry["sha256"]: _open_kept(kept, sha, path))
               for relative, entry in sorted(read_list(path).items())]
    elif is_archive(path):
        with zipfile.ZipFile(path) as held:
            infos = sorted(((_safe(info.filename), info) for info in held.infolist() if not info.is_dir()), key=lambda pair: pair[0])
            yield [(relative, info.file_size, lambda info=info: held.open(info)) for relative, info in infos]
    else:
        yield [(relative, found.stat().st_size, lambda found=found: open(found, "rb")) for relative, found in files_of(path)]


def _open_kept(kept, sha, path):
    file = kept.path_of(sha)
    if not file.is_file():
        raise ArchiveError(f"{Path(path).name} names a file the store no longer holds")
    return packed.zstd.open(file, "rb")


def members(archive):
    """(relative path, bytes) for every file in a backup, by path."""
    with opened(archive) as files:
        return [(relative, size) for relative, size, _ in files]


def unpacked_size(archive):
    return sum(size for _, size in members(archive))


# ---------------------------------------------------------------- writing

def write(source, archive, progress=None):
    """Writes every file of a backup or folder into a new zip at archive, through a .partial file renamed only once the zip is whole
    and reads back with every file's check sum right. Returns the zip's size. Raises ArchiveError, leaving nothing behind, on
    failure. Since 1.336.0 this gives a backup back as one file (`installs export`)."""
    archive = Path(archive)
    if archive.exists():
        raise ArchiveError(f"{archive.name} already exists")
    partial = archive.with_name(archive.name + PARTIAL)
    try:
        with opened(source) as files:
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=LEVEL) as out:
                for position, (relative, _, open_it) in enumerate(files, 1):
                    if progress and position % 200 == 0:
                        progress(position, len(files))
                    if is_archive(source):
                        with open_it() as reading, out.open(relative, "w", force_zip64=True) as writing:
                            shutil.copyfileobj(reading, writing, CHUNK)
                    else:
                        out.write(Path(source) / relative, relative)
            expected = {relative for relative, _, _ in files}
        with zipfile.ZipFile(partial) as check:
            bad = check.testzip()
            written = {_safe(n) for n in check.namelist() if not n.endswith("/")}
        if bad is not None:
            raise ArchiveError(f"{bad} did not read back right")
        if written != expected:
            raise ArchiveError("the zip does not hold every file of the folder")
        partial.replace(archive)
    except DAMAGED as error:
        _gone(partial)
        raise ArchiveError(f"{archive.name} could not be written ({error})") from None
    return archive.stat().st_size


def write_list(source, backups, name, progress=None):
    """Keeps every file of a folder or a zip once, and writes the backup's list; returns the bytes this added to the folder. A file
    kept already is read back first, and kept afresh if it no longer reads right, which mends every backup that names it."""
    backups, target = Path(backups), list_of(backups, name)
    kept, files, added = store(backups), {}, 0
    if target.exists():
        raise ArchiveError(f"{target.name} already exists")
    partial = target.with_name(f"{target.name}.{os.getpid()}{PARTIAL}")
    try:
        with _locked(backups), opened(source) as entries:
            for position, (relative, _, open_it) in enumerate(entries, 1):
                if progress and position % 200 == 0:
                    progress(position, len(entries))
                with open_it() as reading:
                    digest, size = hashlib.sha256(), 0
                    while block := reading.read(CHUNK):
                        digest.update(block)
                        size += len(block)
                sha = digest.hexdigest()
                if not kept.check(sha):
                    kept.let_go([sha])
                    with open_it() as reading:
                        if kept.put_from(reading, relative)[0] != sha:
                            raise ArchiveError(f"{relative} changed while it was read")
                    added += kept.path_of(sha).stat().st_size
                files[relative] = {"sha256": sha, "bytes": size}
            with open(partial, "w", encoding="utf-8", newline="\n") as out:
                json.dump({"format": FORMAT, "name": name, "files": files}, out, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"))
                packed.to_disk(out)
            os.replace(partial, target)
    except DAMAGED as error:
        _gone(partial)
        raise ArchiveError(f"{target.name} could not be written ({error})") from None
    return added + target.stat().st_size


def lists(backups):
    """{backup name: its files} of every backup kept as a list; ArchiveError when one cannot be read."""
    try:
        found = [entry for entry in Path(backups).iterdir() if is_list(entry)]
    except OSError:
        return {}
    return {entry.stem: read_list(entry) for entry in found}


def sweep(backups):
    """Lets go of every kept file no list names any more; returns (count, bytes). Of nothing when a list cannot be read: what it
    named would be lost."""
    if not (Path(backups) / STORE).is_dir():
        return 0, 0
    with _locked(backups):
        try:
            named = {entry["sha256"] for files in lists(backups).values() for entry in files.values()}
        except ArchiveError:
            return 0, 0
        kept = store(backups)
        packed.sweep(kept.folder)
        return kept.let_go(sha for sha in kept.kept() if sha not in named)


# ---------------------------------------------------------------- sizes

_COUNTED = {}


def _users(backups):
    """({sha256: how many lists name it}, {sha256: bytes on disk}), read again only when the lists have changed."""
    folder = Path(backups)
    try:
        sign = tuple(sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for e in folder.iterdir() if is_list(e)))
    except OSError:
        sign = ()
    seen = _COUNTED.get(str(folder))
    if seen is None or seen[0] != sign:
        count = {}
        for name, _, _ in sign:
            try:
                files = read_list(folder / name)
            except ArchiveError:
                continue
            for sha in {entry["sha256"] for entry in files.values()}:
                count[sha] = count.get(sha, 0) + 1
        seen = _COUNTED[str(folder)] = (sign, count, store(folder).kept())
    return seen[1], seen[2]


def size_of(path):
    """What removing this backup alone would free: a zip's size, or a list's own and that of the files no other list names."""
    path = Path(path)
    if not is_list(path):
        return path.stat().st_size
    count, sizes = _users(path.parent)
    try:
        own = {entry["sha256"] for entry in read_list(path).values()}
    except ArchiveError:
        own = set()
    return path.stat().st_size + sum(sizes.get(sha, 0) for sha in own if count.get(sha) == 1)


def shared_size(backups):
    """The bytes of the kept files that more than one backup names, which no single backup's size counts."""
    count, sizes = _users(backups)
    return sum(size for sha, size in sizes.items() if count.get(sha, 0) != 1)


# ---------------------------------------------------------------- reading

def _write_out(open_it, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with open_it() as source, open(target, "wb") as out:
        shutil.copyfileobj(source, out, CHUNK)


def unpack(archive, folder):
    """Unpacks every file of a backup into folder, which must not exist yet. Each file of a list is checked against its SHA-256."""
    folder, wanted = Path(folder), read_list(archive) if is_list(archive) else {}
    try:
        with opened(archive) as files:
            for relative, _, open_it in files:
                _write_out(open_it, folder / relative)
                if relative in wanted and packed.sha256_of(folder / relative) != wanted[relative]["sha256"]:
                    raise ArchiveError(f"{relative} is damaged in the backup")
    except (EOFError, packed.zstd.ZstdError, zipfile.BadZipFile) as error:
        raise ArchiveError(f"{Path(archive).name} is damaged ({error})") from None


def peek(archive, wanted, folder):
    """Unpacks the archive's files that `wanted` (a function of a relative path) asks for into folder, for reading as plain files:
    a mod's name and version, its changelog, its install record, a changed picture. A backup never changes, so what is there and
    still wanted is kept, and a file no longer wanted is removed (1.149.0); a folder taken from another archive of the same name (a
    zip since turned into a list) is emptied first. Returns folder."""
    archive, folder = Path(archive), Path(folder)
    stat = archive.stat()
    mark = f"{archive.suffix} {stat.st_size} {int(stat.st_mtime)}"
    try:
        same = (folder / _MARK).read_text(encoding="utf-8") == mark
    except OSError:
        same = False
    if not same and folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / _MARK).write_text(mark, encoding="utf-8")
    with opened(archive) as files:
        for relative, _, open_it in files:
            target = folder / relative
            if wanted(relative) and not target.is_file():
                _write_out(open_it, target)
    for found in sorted(folder.rglob("*"), reverse=True):
        relative = found.relative_to(folder).as_posix()
        if found.is_file() and relative != _MARK and not wanted(relative):
            _gone(found)
        elif found.is_dir():
            try:
                found.rmdir()
            except OSError:
                pass
    return folder


def _gone(path):
    try:
        os.remove(path)
    except OSError:
        pass
