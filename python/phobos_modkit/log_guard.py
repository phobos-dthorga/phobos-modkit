"""log_guard: keeps the player's own game logs safe while the tools start the game themselves (1.194.0).

A game started by the tools (a start-up check, a picture run) writes the log its player reads: RimWorld always writes Player.log
in its own folder and moves the one before to Player-prev.log, so a run would replace both of the player's. Before such a run the
guard copies every file in the log folder aside, into the kit's cache; after it, it keeps what the run wrote (in the run's own
folder) and puts the player's files back exactly as they were, times included. A file the run made that was not there before is
moved out to the run's folder too.

When the tools stop half-way (the PC lost power, the window was closed), the aside copies stay with a note saying whose they are,
and the next guard puts them back before anything else: `recover` says what it restored.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil

NOTE = "guard.json"
MAX_GUARDED = 2 * 1024 ** 3   # bytes: a log folder bigger than this is refused rather than copied


class LogGuardError(RuntimeError):
    """The guard could not keep the logs safe, so the run must not start."""


def _files(folder):
    folder = Path(folder)
    return sorted(p for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []


def recover(aside):
    """Puts back the logs a guard left aside when the tools stopped half-way. Returns the files restored ([] when none were)."""
    aside = Path(aside)
    note = aside / NOTE
    if not note.is_file():
        return []
    try:
        record = json.loads(note.read_text(encoding="utf-8"))
    except (OSError, ValueError) as broken:
        raise LogGuardError(f"the log guard's note {note} cannot be read ({broken}); its copies are in {aside}") from None
    folder = Path(record["folder"])
    restored = []
    for name in record.get("kept") or []:
        copy = aside / name
        if copy.is_file():
            shutil.copy2(copy, folder / name)
            restored.append(str(folder / name))
    note.unlink()
    return restored


class LogGuard:
    """with LogGuard(folder, aside, keep_in) as guard: ... runs the game ...; afterwards guard.taken lists the run's own logs,
    copied into keep_in, and the folder holds the player's files as they were."""

    def __init__(self, folder, aside, keep_in):
        self.folder, self.aside, self.keep_in = Path(folder), Path(aside), Path(keep_in)
        self.kept, self.taken, self.recovered = [], [], []

    def __enter__(self):
        self.recovered = recover(self.aside)
        files = _files(self.folder)
        size = sum(p.stat().st_size for p in files)
        if size > MAX_GUARDED:
            raise LogGuardError(f"{self.folder} holds {size:,} bytes of logs, too many to copy aside; nothing was started")
        self.aside.mkdir(parents=True, exist_ok=True)
        for old in _files(self.aside):
            old.unlink()
        for path in files:
            shutil.copy2(path, self.aside / path.name)
            self.kept.append(path.name)
        (self.aside / NOTE).write_text(json.dumps({"folder": str(self.folder), "kept": self.kept}, indent=2) + "\n", encoding="utf-8")
        self._before = {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in files}
        return self

    def __exit__(self, *problem):
        self.keep_in.mkdir(parents=True, exist_ok=True)
        for path in _files(self.folder):
            now = (path.stat().st_size, path.stat().st_mtime_ns)
            if self._before.get(path.name) == now:
                continue
            target = self.keep_in / path.name
            if path.name in self._before:
                shutil.copy2(path, target)
            else:
                target.unlink(missing_ok=True)
                shutil.move(str(path), str(target))
            self.taken.append(str(target))
        recover(self.aside)
        return False
