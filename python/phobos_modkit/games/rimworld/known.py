"""RimWorld's side of `known` (1.394.0): what only this game's own files say, in the shapes the game-free joins read.

- `last_log`: the newest log's messages, grouped, each with its clues and the methods of its stack; kept while the log is the same.
- `arrived`: the Workshop items whose version on disk was published in a stretch of time, from Steam's own record.
- `recordings`: each performance recording's shares and the versions it was made on, from the summaries already kept.
- `mods_by_id`: each installed mod's name and its assemblies, by package ID.
- `patched` and `touched`: which mod's assembly holds each method the repositories patch, and which of them its last update changed.
- `ties`: what each of a repository's mods needs or ties in with, by package ID.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from ... import cache as derived
from ...remembered import Answers, digest

LOG_WAY, UPDATES_WAY = 1, 1           # raised when an answer is worked out differently
NAMESPACE = "known-rimworld"
UPDATE_DAYS = 30                      # an update older than this has been looked at, as rimworld-patches' own default has it
METHODS_KEPT = 16
NOTHING = {"mods": {}, "compared": []}


def _iso(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds") if moment else ""


def _index(environ, settings, assemblies=True):
    from .mods import ModIndex, default_roots
    from .paths import game_path, workshop_path
    game = game_path(None, environ, settings)
    return ModIndex.scan(default_roots(game, workshop_path(game, None, environ, settings)), assemblies)


def last_log(environ=None, settings=None):
    """{"read", "started", "save", "versions", "groups": [{id, level, error, message, count, mods, clues, methods}], "new": [id],
    "previousEnded"} of the newest log, or None when there is none. "new" are the errors the log before it has not, when both loaded a save
    or neither did."""
    from ...logs.triage import compare, group
    from ...textfile import read_text_shared
    from . import log as reader
    from .paths import log_file
    from .mod_list import PREVIOUS_LOG_NAME, STARTED, _save_loaded
    path = Path(log_file(None, environ, settings))
    earlier = path.with_name(PREVIOUS_LOG_NAME)
    try:
        stamps = [derived.file_stamp(path), derived.file_stamp(earlier) if earlier.is_file() else None]
    except OSError:
        return None
    answers, depends = Answers(NAMESPACE, path.parent, environ, settings), digest("last-log", LOG_WAY, stamps)
    kept = answers.get("last-log", depends)
    if kept is not None:
        return kept
    text = read_text_shared(path)
    parsed = reader.parse(text, path.name)
    _index(environ, settings).annotate(parsed.entries)
    grouped, groups = group(parsed.entries), []
    for found in grouped:
        if found.level not in ("FATAL", "ERROR", "WARN"):
            continue
        clues = found.top_evidence()
        methods = [] if found.level == "WARN" else [frame["method"] for frame in reader.frames(found.example)][:METHODS_KEPT]
        groups.append({"id": found.id, "level": found.level, "error": found.level != "WARN", "message": found.signature, "count": found.count,
                       "mods": list(dict.fromkeys(c.mod for c in clues if c.mod)),
                       "clues": [{"kind": c.kind, "value": c.value, "mod": c.mod} for c in clues], "methods": methods})
    begun = STARTED.search(text[:4096])
    started = datetime.fromisoformat(begun.group(1) + (begun.group(2) or "")) if begun else None
    answer = {"read": _iso(datetime.now(timezone.utc)), "started": _iso(started.astimezone(timezone.utc)) if started else "",
              "save": _save_loaded(text), "versions": dict(parsed.versions), "groups": groups, "new": [], "previousEnded": ""}
    if earlier.is_file():
        # Only like with like is compared, as mod_runs judges a run: loading a save brings errors of its own.
        before = read_text_shared(earlier)
        answer["previousEnded"] = _iso(datetime.fromtimestamp(earlier.stat().st_mtime, timezone.utc))
        if bool(_save_loaded(before)) == bool(answer["save"]):
            changes = compare(grouped, group(reader.parse(before, earlier.name).entries)).new
            answer["new"] = [c.group.id for c in changes if c.group.level in ("ERROR", "FATAL")]
    answers.put("last-log", depends, answer)
    return answer


# The clues that name a mod by something only it has; a namespace or a caller is matched by its words alone.
EXACT_CLUES = frozenset({"source", "file", "assembly", "patch", "finalizer"})


def arrived(start, end, environ=None, settings=None):
    """[{id, name, time}] of the Workshop items whose version on disk was published between two times (datetimes), or None without Steam's
    record. Steam keeps only each item's newest time, and not when it was downloaded."""
    from .mod_list import adapter
    record = adapter(environ, settings).workshop_record()
    if record is None:
        return None
    items = record.get("WorkshopItemsInstalled") if isinstance(record.get("WorkshopItemsInstalled"), dict) else {}
    within = {}
    for item, detail in items.items():
        try:
            when = datetime.fromtimestamp(int(detail.get("timeupdated") or 0), timezone.utc)
        except (AttributeError, ValueError, OSError, OverflowError):
            continue
        if start < when <= end:
            within[str(item)] = when
    if not within:
        return []
    names = {m.workshop_id: m for m in _index(environ, settings, assemblies=False).mods if m.workshop_id in within}
    return [{"id": names[i].package_id if i in names else "", "name": names[i].name if i in names else i, "time": _iso(when)}
            for i, when in sorted(within.items(), key=lambda pair: pair[1])]


def recordings(environ=None, settings=None):
    """[{id, at, save, share of each mod in per cent, versions}] of the recordings whose summary is kept, oldest first. Nothing is worked
    out for one that has none."""
    from . import perf_cli
    found = []
    for folder in perf_cli.recordings(derived.folder(perf_cli.CACHE_FOLDER, None, environ, settings)):
        try:
            summary = json.loads((folder / perf_cli.SUMMARY_NAME).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(summary, dict) or summary.get("format") != perf_cli.SUMMARY_FORMAT \
                or (summary.get("ticking_share") or 0) < perf_cli.PAUSED_SHARE:
            continue
        found.append({"id": folder.name, "at": summary.get("recorded_at", ""), "save": summary.get("context", {}).get("save", ""),
                      "shares": {name: 100 * share for name, share in summary.get("mods", {}).items()},
                      "versions": summary.get("versions", {})})
    return sorted(found, key=lambda r: r["at"])


def mods_by_id(environ=None, settings=None):
    """{package ID: {name, folder}} of every installed mod; the copy the game would load first when there are two."""
    found = {}
    for mod in _index(environ, settings, assemblies=False).mods:
        found.setdefault(mod.package_id, {"name": mod.name, "folder": str(mod.folder)})
    return found


def key(package_id):
    return str(package_id or "").lower()


def _holds(types, owner):
    """Whether an assembly declares a type, or the type it is nested in."""
    parts = owner.lstrip(".").split(".")
    return any(".".join(parts[:n]) in types for n in range(len(parts), 0, -1))


def patched(folder, targets):
    """The targets (Type.Member, with its namespace) that an assembly under a mod's folder declares."""
    from ...dotnet_metadata import read_assembly_types
    found = []
    for path in sorted(Path(folder).rglob("*.dll")):
        if "assemblies" not in {part.lower() for part in path.parts}:
            continue
        try:
            types = read_assembly_types(path)
        except OSError:
            continue
        found += [target for target in targets if _holds(types, target.rpartition(".")[0])]
    return sorted(set(found))


def touched(targets, environ=None, settings=None, now=None):
    """({"mods": {package ID: {"name", "changed": [{target, change, file, versions, when}]}}, "compared": [package ID]}, why it could not be
    worked out or ""): the methods we patch that each mod's last update changed, by the assembly archive's newest two copies. rimworld-upstream names a type without its
    namespace, and mods copy each other's classes, so a change counts only for the mod whose assembly declares the very type. Kept until
    the archive or what we patch changes."""
    from ...assembly_archive import Archive, ArchiveError, archive_root
    from ...dotnet_metadata import read_assembly_types
    now = now or datetime.now(timezone.utc)
    archive = Archive(archive_root(None, environ, settings))
    try:
        versions = archive.versions()
    except (ArchiveError, OSError) as error:
        return dict(NOTHING), str(error)
    if not versions:
        return dict(NOTHING), "no mod's earlier build is kept in the assembly archive"
    chains = {}
    for version in versions:
        chains.setdefault((version.owner, version.file), []).append(version)
    cutoff = (now - timedelta(days=UPDATE_DAYS)).strftime("%Y-%m-%d %H:%M")
    pairs = {name: chain[-2:] for name, chain in chains.items() if len(chain) > 1 and (chain[-1].seen_at or "") >= cutoff}
    answers = Answers(NAMESPACE, archive.root, environ, settings)
    depends = digest("touched", UPDATES_WAY, sorted([*name, *(v.sha256 for v in pair)] for name, pair in pairs.items()), sorted(targets))
    kept = answers.get("touched", depends)
    if kept is not None:
        return kept, ""
    rows, why = _update_rows(archive, targets, environ, settings, now)
    if why:
        return dict(NOTHING), why
    by_member, types_of, found = {}, {}, {}
    for target in targets:
        owner, _, member = target.rpartition(".")
        by_member.setdefault(f"{owner.rpartition('.')[2]}.{member}", []).append(target)
    for owner_name, file, when, member, change, _ in rows:
        for (owner, name), pair in pairs.items():
            if name != file or (pair[-1].owner_name or owner) != owner_name:
                continue
            if (owner, name) not in types_of:
                types_of[owner, name] = set().union(*(read_assembly_types(archive.extract(v)) for v in pair))
            for target in by_member.get(member, []):
                if _holds(types_of[owner, name], target.rpartition(".")[0]):
                    found.setdefault(key(owner), {"name": owner_name, "changed": []})["changed"].append(
                        {"target": target, "change": change.replace("**", ""), "file": file, "versions": when,
                         "when": _archive_time(pair[-1].seen_at)})
    answer = {"mods": found, "compared": sorted({key(owner) for owner, _ in pairs})}
    answers.put("touched", depends, answer)
    return answer, ""


def _archive_time(text):
    from .patch_targets import kept_at
    return kept_at(text)


def _update_rows(archive, targets, environ, settings, now):
    from ...assembly_archive import ArchiveError
    from ...code import compare as code_compare, index as code_index
    from .upstream_cli import Wanted, update_rows
    wanted = {}
    for target in targets:
        owner, _, member = target.rpartition(".")
        bare = owner.rpartition(".")[2]
        wanted.setdefault((bare, member), Wanted(bare, member, ""))
    try:
        rows, _, _ = update_rows(archive, wanted, UPDATE_DAYS, now, derived.folder(code_compare.CACHE_FOLDER, None, environ, settings),
                                 derived.folder(code_index.CACHE_FOLDER, None, environ, settings),
                                 lambda: code_compare._find_decompiler(None, environ, settings))
    except (ArchiveError, code_index.CodeError, OSError) as error:
        return [], str(error)
    return rows, ""


def ties(root, folders=("mods",)):
    """{package ID: [(our mod's name, "needs" or "optional")]}: what each of a repository's own mods needs, or ties in with when present."""
    from ...doc_tables import read_mods
    from .mod_list import mod_requirements
    found = {}
    for _, mod, tie_ins in read_mods(root, folders, mod_requirements):
        for need in mod.needs:
            for package in need.ids:
                found.setdefault(key(package), {})[mod.name] = "needs"
        for tie in tie_ins:
            for rule, packages in tie.conditions:
                for package in packages if rule != "none" else ():
                    found.setdefault(key(package), {}).setdefault(mod.name, "optional")
    return {package: sorted(mods.items()) for package, mods in found.items()}


def temporary_patches(root):
    """[{row, patch, mod, file, members}]: the patches a repository keeps only until another mod's fault is mended, or [] with none."""
    from .update_check_cli import UpdateCheckError, read_config, read_temporary
    try:
        return read_temporary(root, read_config(root))
    except UpdateCheckError:
        return []
