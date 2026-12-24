"""Older upload copies, each file kept once (1.336.0; the owner's choice of 23 Dec 2026, "Store each file once").

Steam must be handed a real folder, so a mod's newest candidate stays one. Each older one becomes a list beside a store of files
(backup_archive.py), in a folder of its own outside the staging folder: nothing there is ever taken for a candidate. Naming an older
one to `upload --candidate` or `verify` rebuilds its folder where it was, with its old time, so it is never taken for the newest.
A folder goes only once its list has been read back whole and matched, file for file.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil

from ... import backup_archive as archives
from ... import packed
from ...files import is_link, sha256
from .project import PublishError


def folder(project, mod):
    """Where a mod's older candidates are kept: beside the staging folder, never inside it."""
    staging = project.staging()
    if project.layout["staging"]:
        return staging.with_name(f"{staging.name}-older") / mod
    return project.cache("older") / mod


def _files(source):
    """{relative path: SHA-256} of a candidate's folder, or of the list it became, read whole."""
    found = {}
    with archives.opened(source) as files:
        for relative, _, open_it in files:
            with open_it() as reading:
                found[relative] = sha256(reading.read())
    return found


def _put_away(candidate, kept):
    listed, wanted, size = archives.list_of(kept, candidate.name), _files(candidate), 0
    if listed.is_file() and _files(listed) != wanted:
        raise PublishError(f"{candidate.name} differs from the copy kept of it")
    if not listed.is_file():
        size = sum(path.stat().st_size for _, path in archives.files_of(candidate))
        kept.mkdir(parents=True, exist_ok=True)
        packed.check_room(kept, size)
        archives.write_list(candidate, kept, candidate.name)
        if _files(listed) != wanted:
            listed.unlink()
            raise PublishError(f"what was kept of {candidate.name} did not read back the same")
    then = candidate.stat()
    os.utime(listed, ns=(then.st_atime_ns, then.st_mtime_ns))
    shutil.rmtree(candidate)


def put_away(project, mod, say=None):
    """Keeps every candidate of a mod but its newest in the store; returns their names. Never raises for one it cannot keep, which
    stays a plain folder, and does nothing while the mod is being sent. A folder with no manifest is not a candidate, so it stays."""
    from . import gallery, upload      # here, not at the top: both reach stage, which calls this
    say = say or (lambda _: None)
    done = []
    try:
        newest = upload.newest_candidate(project, mod)
        waiting = [p for p in sorted(newest.parent.iterdir()) if p != newest and p.is_dir() and not is_link(p)
                   and (p / "manifest.json").is_file()]
        if not waiting:
            return done
        with gallery.locked(project, mod):
            for candidate in waiting:
                try:
                    _put_away(candidate, folder(project, mod))
                    done.append(candidate.name)
                except (PublishError, *archives.DAMAGED) as error:
                    say(f"Warning: the older upload copy {candidate.name} stays as it is: {error}")
    except (PublishError, OSError) as error:
        say(f"Older upload copies of {mod} stay as they are for now: {error}")
    if done:
        say(f"{len(done)} older upload cop{'y' if len(done) == 1 else 'ies'} of {mod} kept in less room.")
    return done


def _receipt_sums(project, mod, name):
    """The manifest hashes that receipts hold for a candidate of this name."""
    from . import upload
    receipts = project.path("receipts") / mod
    if not receipts.is_dir():
        return set()
    held = [upload.read_receipt(d) for d in receipts.iterdir() if (d / "receipt.json").is_file()]
    return {r["manifestSha256"] for r in held
            if r.get("manifestSha256") and Path(str(r.get("candidate", "")).replace("\\", "/")).name == name}


def rebuilt(project, candidate):
    """The candidate's folder, built again from the store when it was put away. Refuses one that no longer matches a receipt that
    names it. A path that is there, or was never kept, comes back as it is."""
    candidate = Path(candidate).resolve()
    if candidate.exists() or candidate.parent.parent != project.staging().resolve():
        return candidate
    mod = candidate.parent.name
    listed = archives.list_of(folder(project, mod), candidate.name)
    if not listed.is_file():
        return candidate
    partial = folder(project, mod) / f"{candidate.name}.{os.getpid()}{archives.PARTIAL}"
    try:
        packed.check_room(folder(project, mod), archives.unpacked_size(listed))
        archives.unpack(listed, partial)
        sums = _receipt_sums(project, mod, candidate.name)
        if sums and sha256((partial / "manifest.json").read_bytes()) not in sums:
            raise PublishError("it no longer matches the receipt of its upload")
        then = listed.stat()
        os.utime(partial, ns=(then.st_atime_ns, then.st_mtime_ns))
        candidate.parent.mkdir(parents=True, exist_ok=True)
        os.replace(partial, candidate)
    except (PublishError, *archives.DAMAGED) as error:
        shutil.rmtree(partial, ignore_errors=True)
        raise PublishError(f"{candidate.name} could not be built again: {error}. Prepare a fresh candidate.") from None
    return candidate
