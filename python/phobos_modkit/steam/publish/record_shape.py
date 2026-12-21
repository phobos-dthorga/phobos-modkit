"""Whether a change to a Workshop catalogue holds upload records and nothing else (1.301.0).

An upload writes its record (the version sent, its visibility, its date, a new item's number) after the repository's gate last
ran, so a commit guard that lets through only what a full passing gate run saw refused every one of them: phobos-rimworld's
uploads from 15 to 22 Dec 2026 were all left uncommitted, half of them refused by the guard and the rest because the refused
record was still there at the next upload. The owner chose, 22 Dec 2026, that the guard recognise a record: a commit whose one
file is the catalogue, changed only as an upload changes it, passes without a full run.

So the test is narrow, and anything it cannot prove is a record is not one:

- the catalogue's layout sets "commitRecords" in the committed version, and the layout is unchanged;
- the new text is exactly what the uploader writes (json.dumps, two-space indent, a newline at the end), so nothing can hide in
  a duplicate key or in its spacing;
- no mod is added or removed, and in each mod only the record fields change: "itemId" from none to a new number no other mod
  has, "uploadedVersion", "uploadedVisibility", and "uploads", whose old entries stay as they were, with new ones only added
  at its end, each a version, a date and a visibility;
- everything else in the catalogue is as it was.

Standard library only, and no catalogue loading, so a commit guard can run it in a moment.
"""
from __future__ import annotations

from datetime import date
import json
import re

from ..vdf import VISIBILITY

CATALOGUE = "config/workshop-publishing.json"
FIELDS = ("itemId", "uploadedVersion", "uploadedVisibility", "uploads")
ENTRY_KEYS = {"version", "date", "visibility"}
ITEM_ID = re.compile(r"[1-9][0-9]*")
VERSION = re.compile(r"\d+(?:\.\d+){1,3}")


def written(config):
    """The catalogue's text as the uploader writes it (Project.save)."""
    return json.dumps(config, indent=2, ensure_ascii=False) + "\n"


def _entry(entry):
    """(version, visibility, date) of a well-formed upload entry, else None."""
    if not isinstance(entry, dict) or not set(entry) <= ENTRY_KEYS or "version" not in entry or "date" not in entry:
        return None
    version, visibility, day = entry["version"], entry.get("visibility"), entry["date"]
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        return None
    if visibility is not None and visibility not in VISIBILITY:
        return None
    try:
        date.fromisoformat(day)
    except (TypeError, ValueError):
        return None
    return version, visibility, day


def _without(item, keys):
    return {k: v for k, v in item.items() if k not in keys}


def _mod(name, old, new, taken):
    """The records one mod's change adds, or None when it changes more than its record."""
    if not isinstance(old, dict) or not isinstance(new, dict) or _without(old, FIELDS) != _without(new, FIELDS):
        return None
    if old.get("itemId") != new.get("itemId"):
        item = new.get("itemId")
        if old.get("itemId") is not None or not isinstance(item, str) or not ITEM_ID.fullmatch(item) or item in taken:
            return None
        taken.add(item)
    before, after = old.get("uploads", []), new.get("uploads", [])
    if not isinstance(before, list) or not isinstance(after, list) or after[:len(before)] != before:
        return None
    fresh = [_entry(e) for e in after[len(before):]]
    if None in fresh:
        return None
    version, visibility = new.get("uploadedVersion"), new.get("uploadedVisibility")
    if (version, visibility) != (old.get("uploadedVersion"), old.get("uploadedVisibility")):
        if not new.get("itemId") or not isinstance(version, str) or not VERSION.fullmatch(version):
            return None
        if visibility is not None and visibility not in VISIBILITY:
            return None
    if (fresh or version != old.get("uploadedVersion")) and not (fresh and after[-1]["version"] == version):
        return None     # the uploader adds a new version to the history as it records it (welcome_files.record)
    if fresh:
        return [(name, v, vis, day) for v, vis, day in fresh]
    if (version, visibility) != (old.get("uploadedVersion"), old.get("uploadedVisibility")):
        return [(name, version, visibility, None)]
    return []


def records_only(old_text, new_text):
    """The upload records new_text adds to old_text, as [(mod, version, visibility, date)] in catalogue order, when they are
    all it changes; None when it changes anything else, or the catalogue does not commit its records. [] when nothing changed."""
    try:
        old, new = json.loads(old_text), json.loads(new_text)
    except (TypeError, ValueError):
        return None
    if not isinstance(old, dict) or not isinstance(new, dict) or new_text != written(new):
        return None
    if not isinstance(old.get("layout"), dict) or old["layout"].get("commitRecords") is not True:
        return None
    if _without(old, {"mods"}) != _without(new, {"mods"}):
        return None
    old_mods, new_mods = old.get("mods"), new.get("mods")
    if not isinstance(old_mods, dict) or not isinstance(new_mods, dict) or list(old_mods) != list(new_mods):
        return None
    taken = {m.get("itemId") for m in old_mods.values() if isinstance(m, dict) and m.get("itemId")}
    found = []
    for name in new_mods:
        records = _mod(name, old_mods[name], new_mods[name], taken)
        if records is None:
            return None
        found.extend(records)
    return found


def words(records):
    """"Base 0.3.0 (private), ..." for a commit message or a report."""
    return ", ".join(f"{mod} {version}" + (f" ({visibility})" if visibility else "") for mod, version, visibility, _ in records)
