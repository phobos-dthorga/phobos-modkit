"""RimWorld's part of mod-review (1.216.0): the Harmony patches of each mod under review, switched on or off, and the methods it
patches that a mod of the person's own patches too.

Each mod's assemblies are the ones the game would load with the active list plus that mod (its LoadFolders.xml read so), and they are
read through their metadata by the kit's .NET reader, never loaded. A reviewed mod's prefix that may skip the original is the one to
read first: on a method ours patches, it may stop our patch from running.
"""
from __future__ import annotations

from pathlib import Path
import subprocess

from . import patches

MAX_SHARED = 200     # methods listed for one mod (agent default)


def _target(patch):
    return (patch.get("targetType") or "", patch.get("targetMember") or "")


def harmony(adapter, reviewed, active_ids, ours, environ=None, run=subprocess.run):
    """({mod key: {"assemblies", "patches", "skipping", "shared": [...], "error"}}, notes). `reviewed` and `ours` are mod-list
    Mods; `active_ids` the active list's ids. Raises patches.PatchesError when the reader cannot be built."""
    active = {adapter.key(i) for i in active_ids}
    owner = {}
    for mod in list(reviewed) + list(ours):
        for key, files in adapter.assemblies_of([mod], active | {adapter.key(mod.id)}).items():
            for path in files:
                if Path(path).stem.lower() in patches.SHARED_ASSEMBLIES:
                    continue
                owner.setdefault(path, key)
    if not owner:
        return {}, []
    tool = patches.ensure_reader(environ, run)
    records = patches.read_assemblies(tool, sorted(owner), run)
    our_keys = {adapter.key(m.id) for m in ours}
    names = {adapter.key(m.id): m.name for m in list(reviewed) + list(ours)}
    by_target = {}
    errors = {}
    found = {}
    for record in records:
        key = owner.get(record.get("path"))
        if key is None:
            continue
        if record.get("error"):
            errors.setdefault(key, record["error"])
        for patch in record.get("patches", []):
            patch["mod"] = key
            if key in our_keys and all(_target(patch)):
                by_target.setdefault(_target(patch), []).append(patch)
            found.setdefault(key, []).append(patch)
    result = {}
    for mod in reviewed:
        key = adapter.key(mod.id)
        own = found.get(key, [])
        shared = []
        for patch in own:
            theirs = by_target.get(_target(patch))
            if not theirs or not all(_target(patch)):
                continue
            shared.append({"target": ".".join(_target(patch)), "kind": patch["kind"], "canSkip": bool(patch["canSkip"]),
                           "patch": f"{patch['patchClass']}.{patch['patchMethod']}".strip("."),
                           "ours": sorted({names.get(p["mod"], p["mod"]) for p in theirs})})
        shared.sort(key=lambda s: (not s["canSkip"], s["target"]))
        result[key] = {"assemblies": sum(1 for k in owner.values() if k == key), "patches": len(own),
                       "skipping": sum(1 for p in own if p["kind"] == "prefix" and p["canSkip"]),
                       "shared": shared[:MAX_SHARED], "error": errors.get(key, "")}
    return result, []
