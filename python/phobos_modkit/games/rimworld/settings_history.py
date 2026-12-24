"""What each mod's saved settings held before now, rebuilt from the safe copies (1.336.0): one content after another, each with the
time a newer one took its place.

The safe copies set a file aside only when a run finds it changed, so:

- **a time is when a copy was replaced**, at the end of that day's run or the owner's own press, not when the player pressed OK. The
  copy's own date, when the game wrote it, is given beside it;
- **a change made and undone between two runs is never seen**;
- before the first copy of a file there is nothing to say.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
from pathlib import Path

from ... import packed, safe_copies
from . import settings as core

GAME = "rimworld"
CONFIG_SET, HUGSLIB_SET = "game-settings", "hugslib"
STAMP = "%Y%m%d-%H%M%S"


class HistoryError(ValueError):
    """Why there is no history to show, in words."""


@dataclass
class Version:
    """One content of a settings file. `until` is when a newer content took its place (local time, as the copies name it), None for
    the content there now."""
    until: str = None
    written: datetime = None      # when the game wrote this content
    path: Path = None             # what holds it: the game's file, or a copy
    data: bytes = None

    @property
    def from_copy(self):
        return self.until is not None


def _written(path):
    return datetime.fromtimestamp(path.stat().st_mtime)


def _is_settings(relative):
    return "/" not in relative and core.FILE_NAME.match(relative) is not None


class History:
    """The contents of every settings file, now and before. Reads the copies only when asked about a file."""

    def __init__(self, config, hugslib, environ=None, settings_file=None):
        self.live = {CONFIG_SET: Path(config), HUGSLIB_SET: Path(hugslib)}
        try:
            self.folder = safe_copies.ready_local(environ, settings_file).path
        except safe_copies.SafeCopiesError as error:
            raise HistoryError(f"Earlier settings come from the safe copies, and {error}.") from None
        self.state = safe_copies.read_state(self.folder)
        self.moments = {}
        for name in self.live:
            self.moments.update(safe_copies.moments_of(self.folder, f"{GAME}/{name}/", self.state))

    def names(self):
        """Every settings file known, now or before, as (set, file name)."""
        found = set()
        for key in [*self.moments, *self.state]:
            parts = key.split("/", 2)
            if len(parts) == 3 and parts[0] == GAME and parts[1] in self.live:
                found.add((parts[1], parts[2]))
        folder = self.live[CONFIG_SET]
        if folder.is_dir():
            found |= {(CONFIG_SET, path.name) for path in folder.iterdir() if path.is_file()}
        if (self.live[HUGSLIB_SET] / core.HUGSLIB_FILE).is_file():
            found.add((HUGSLIB_SET, core.HUGSLIB_FILE))
        return sorted((s, n) for s, n in found if (n == core.HUGSLIB_FILE if s == HUGSLIB_SET else _is_settings(n)))

    def changed(self, of_set, name):
        """Whether anything but today's content is known of a file, without reading its contents."""
        key = f"{GAME}/{of_set}/{name}"
        if self.moments.get(key):
            return True
        record, live = self.state.get(key), self.live[of_set] / name
        if record is None:
            return False
        return not live.is_file() or live.stat().st_mtime_ns != record.get("mtime_ns") or live.stat().st_size != record.get("size")

    def versions(self, of_set, name):
        """A file's contents, oldest first; the last is what is there now, with no path when the file is gone."""
        key, found = f"{GAME}/{of_set}/{name}", []
        for moment in self.moments.get(key, []):
            held = safe_copies.earlier_file(self.folder, key, moment, self.state)
            try:
                found.append(Version(moment, _written(held), held, packed.read_bytes(held)))
            except (OSError, EOFError, packed.zstd.ZstdError):
                continue                       # a damaged copy tells nothing; `safe-copies verify` names it
        live, copy, record = self.live[of_set] / name, self.folder / key, self.state.get(key)
        now = Version(None, _written(live), live, live.read_bytes()) if live.is_file() else Version()
        if record is not None and copy.is_file():
            data = copy.read_bytes()
            if data != now.data:
                gone = record.get("gone")
                ended = datetime.fromisoformat(gone).astimezone() if gone and now.data is None else now.written or datetime.now()
                found.append(Version(ended.strftime(STAMP), _written(copy), copy, data))
        found.append(now)
        # The same content twice running is one content: a file saved again unchanged, or set aside by a put-back and then a run.
        kept = []
        for version in found:
            if kept and kept[-1].data == version.data:
                version.written, kept = kept[-1].written, kept[:-1]
            kept.append(version)
        return kept


def content_at(versions, moment):
    """The content a file held at a time (local, as the copies name it), or None when no copy reaches back that far."""
    for version in versions:
        if version.until is None or version.until > moment:
            if version.data is not None and version.written and version.written.strftime(STAMP) > moment:
                return None
            return version
    return None


def values_of(of_set, name, version, known_folders):
    """{settings key: SettingsFile} of one content: the file itself, or each mod inside HugsLib's."""
    if version is None or version.data is None:
        return {}
    if of_set == HUGSLIB_SET:
        try:
            held = core.hugslib_values(version.data)
        except core.SettingsError:
            return {}
        found = [core.SettingsFile(Path(name), identifier, core.HUGSLIB, values=values) for identifier, values in held.items()]
    else:
        split = core.split_name(name, known_folders)
        found = [core.read_file(name, *split, data=version.data)] if split else []
    return {one.key: one for one in found if not one.problem}


def differences(of_set, name, before, after, known_folders):
    """[(settings key, SettingsFile, [(value's key, before, after)])] between two contents, each mod's changed values in file order; None
    for a value that was at its default, since the game writes only what differs."""
    old, new = values_of(of_set, name, before, known_folders), values_of(of_set, name, after, known_folders)
    found = []
    for key in dict.fromkeys([*old, *new]):
        a, b = old[key].values if key in old else {}, new[key].values if key in new else {}
        rows = [(k, a.get(k), b.get(k)) for k in dict.fromkeys([*a, *b]) if a.get(k) != b.get(k)]
        if rows:
            found.append((key, new.get(key) or old[key], rows))
    return found


def sha256(data):
    return hashlib.sha256(data).hexdigest() if data is not None else "none"
