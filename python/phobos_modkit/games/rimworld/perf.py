"""RimWorld's side of rimworld-perf: the process, who owns each module in a trace, and the named parts of the main loop.

RimWorld 1.7 runs on Microsoft's CoreCLR runtime (its install holds coreclr.dll and hostfxr.dll, seen November 2026) and opens the
standard .NET diagnostics pipe, which is what lets dotnet-trace record it. Owners are worked out from what is installed: the game's
own assemblies (Assembly-CSharp and RimWorld), the engine and libraries Ludeon ships beside them, .NET's, Harmony's, and each active
mod's assemblies for the game's version, in load order.
"""
from __future__ import annotations

import fnmatch
import json
from pathlib import Path

from ...sampling import DOTNET_THREADS, ENGINE, GAME, LIBRARY, MOD, RUNTIME, UNKNOWN, Owner
from . import loading, paths
from .mods import ModIndex, default_roots
from .patches import mod_assemblies

PROCESS_NAME = "RimWorld"
GAME_NAME = "RimWorld"
GAME_ASSEMBLIES = frozenset({"assembly-csharp", "rimworld"})
RUNTIME_NAMES = frozenset({"mscorlib", "netstandard", "windowsbase", "system"})
RUNTIME_PREFIXES = ("system.", "microsoft.")
LIBRARIES = {"0harmony": "Harmony", "harmony": "Harmony", "prepatcher": "Prepatcher"}
LIBRARY_PREFIXES = {"monomod": "Harmony"}
ENGINE_NAME = "the engine and Ludeon's libraries"
PHASES_FILE = Path(__file__).with_name("perf-phases.json")
# D'thorga Framework 0.380.0's meter: the game's ticks, frames, worst frame, speed, pawns and maps (src/PhobosFramework/Debug/GameMeter.cs
# in phobos-rimworld). dotnet-counters reads it beside the runtime's own counters when named.
GAME_METER = "DThorga.RimWorld"
COUNTER_SETS = ("System.Runtime", GAME_METER)
SPEEDS = {0: "paused", 1: "normal", 2: "fast", 3: "superfast", 4: "ultrafast"}
OWN_MODS = "D'thorga*"               # trend's default: the brand's mods, by their display names (the shared brand rule)
THREADS_FILE = Path(__file__).with_name("perf-threads.json")
# D'thorga Framework 0.725.0's rimworld.map.ms, each map's own milliseconds: what the kit's per-place report (place_costs.py, 1.273.0)
# needs to read it, as data.
MAPS_FILE = Path(__file__).with_name("perf-maps.json")
# D'thorga Framework 0.898.0's timed sections (section_costs.py, 1.327.0), as data.
SECTIONS_FILE = Path(__file__).with_name("perf-sections.json")


def phases():
    """([(label, [patterns])], the ticking phase's label) from the data file."""
    data = json.loads(PHASES_FILE.read_text(encoding="utf-8"))
    return [(label, list(patterns)) for label, patterns in data["phases"]], data["ticking"]


def thread_roles():
    """[(name, [patterns])]: RimWorld's and its engine's threads from the data file, then .NET's own (sampling.DOTNET_THREADS)."""
    data = json.loads(THREADS_FILE.read_text(encoding="utf-8"))
    return [(name, list(patterns)) for name, patterns in data["threads"]] + DOTNET_THREADS


def main_thread(rec):
    """The thread running the game's main loop, known by its methods (the data file's first name); the busiest when none is.
    The busiest alone is not enough: the engine's sound mixer was, by a hair, in the owner's recording of 5 December 2026 (1.176.1)."""
    roles = thread_roles()
    loop = roles[0][0]
    for thread in sorted(rec.threads, key=lambda t: (-rec.threads[t][3], t)):
        if rec.threads[thread][3] > 0 and rec.thread_role(thread, roles) == loop:
            return thread
    return rec.main_thread()


def context(logs_file, mods_config, before=None):
    """What a recording was of, for a fair comparison: {"game_version", "save", "mods_loaded"} from Player.log's header and the
    last save loaded before `before` (a "YYYY-MM-DD HH:MM:SS" text), and {"mods_active"} from ModsConfig.xml. Best effort: what
    cannot be read is left out."""
    found = {}
    try:
        from . import log as rimworld_log
        parsed = rimworld_log.parse(Path(logs_file).read_text(encoding="utf-8", errors="replace"))
        if parsed.header.get("version"):
            found["game_version"] = parsed.header["version"]
        loads = [n for n in parsed.notices if n.kind == "save-loaded" and (before is None or (n.data.get("time") or "") <= before)]
        if loads:
            found["save"] = loads[-1].data.get("save") or ""
            found["mods_loaded"] = str(loads[-1].data.get("mods") or "")
    except (OSError, TypeError, ValueError):
        pass
    try:
        _, _, ids = loading.read_mods_config(Path(mods_config))
        found["mods_active"] = str(len(ids))
    except Exception:  # noqa: BLE001 - a recording without its context beats none
        pass
    return found


def install_assemblies(game):
    """Lower-case stems of the DLLs in the game's install folder (not its Mods folder)."""
    game = Path(game) if game else None
    if game is None or not game.is_dir():
        return set()
    return {p.stem.lower() for p in game.glob("*.dll")}


def active_mod_assemblies(game, workshop, config):
    """{lower-case assembly stem: mod name} for the active mods, the first in load order winning; and the stems more than one ships."""
    mods_config = Path(config) / "ModsConfig.xml"
    if not mods_config.is_file():
        return {}, set()
    version, _, ids = loading.read_mods_config(mods_config)
    index = ModIndex.scan(default_roots(game, workshop))
    active = loading.resolve_active(index.mods, ids)
    owners, shared = {}, set()
    for entry, dll in mod_assemblies(active, version):
        stem = dll.stem.lower()
        if stem in owners and owners[stem] != entry.mod.name:
            shared.add(stem)
            continue
        owners.setdefault(stem, entry.mod.name)
    return owners, shared


def active_mod_packages(game, workshop, config):
    """{mod name: package ID} for the active mods, so a report can name a mod by the ID a program links it by (1.152.0)."""
    mods_config = Path(config) / "ModsConfig.xml"
    if not mods_config.is_file():
        return {}
    _, _, ids = loading.read_mods_config(mods_config)
    index = ModIndex.scan(default_roots(game, workshop))
    found = {}
    for entry in loading.resolve_active(index.mods, ids):
        if entry.mod is not None:
            found.setdefault(entry.mod.name, entry.mod.package_id)
    return found


def mod_packages(game=None, workshop=None, config=None, environ=None, settings_file=None):
    """active_mod_packages from the settings' paths; {} when the mod list cannot be read (best effort, as module_owners)."""
    try:
        game_folder = paths.game_path(game, environ, settings_file)
        return active_mod_packages(game_folder, paths.workshop_path(game_folder, workshop, environ, settings_file),
                                   paths.config_path(config, environ, settings_file))
    except Exception:  # noqa: BLE001 - links without package IDs beat no report
        return {}


def mod_versions(pattern, game=None, workshop=None, config=None, environ=None, settings_file=None):
    """{mod name: its About.xml's modVersion} for the active mods whose name matches pattern (1.153.0), so two recordings can say
    which of our versions each ran; {} when the mod list cannot be read."""
    try:
        game_folder = paths.game_path(game, environ, settings_file)
        mods_config = Path(paths.config_path(config, environ, settings_file)) / "ModsConfig.xml"
        if not mods_config.is_file():
            return {}
        _, _, ids = loading.read_mods_config(mods_config)
        index = ModIndex.scan(default_roots(game_folder, paths.workshop_path(game_folder, workshop, environ, settings_file)))
        found = {}
        for entry in loading.resolve_active(index.mods, ids):
            mod = entry.mod
            if mod is None or not fnmatch.fnmatchcase(mod.name.lower(), pattern.lower()):
                continue
            version = _about_version(Path(mod.folder) / "About" / "About.xml")
            if version:
                found[mod.name] = version
        return found
    except Exception:  # noqa: BLE001 - a recording without versions beats none
        return {}


def _about_version(about):
    """modVersion from an About.xml, or ""."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(about).getroot()
    except (OSError, ET.ParseError):
        return ""
    found = next((c for c in root if isinstance(c.tag, str) and c.tag.lower() == "modversion"), None)
    return (found.text or "").strip() if found is not None else ""


def settings_prints(config):
    """{a mod's settings file: a short print of its contents} from the game's Config folder (1.153.0): two recordings whose prints
    differ were made with different mod settings. Best effort: {} when the folder cannot be read."""
    import hashlib
    try:
        files = sorted(Path(config).glob("Mod_*.xml"))
    except OSError:
        return {}
    found = {}
    for path in files:
        try:
            found[path.stem] = hashlib.sha1(path.read_bytes()).hexdigest()[:12]
        except OSError:
            continue
    return found


def log_during(logs_file, start, end):
    """The log's messages from start to end ("YYYY-MM-DD HH:MM:SS" texts), grouped as the log reader groups them: [{id, level,
    signature, count}], most severe first (1.153.0). [] when the log cannot be read or has no times."""
    try:
        from ...logs.triage import group
        from . import log as rimworld_log
        parsed = rimworld_log.parse(Path(logs_file).read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return []
    entries = [e for e in parsed.entries if e.time and start <= e.time[:19] <= end]
    return [{"id": g.id, "level": g.level, "signature": g.signature, "count": g.count} for g in group(entries)]


def classify(modules, install, mod_owners):
    """{module: Owner} for every module in a trace."""
    result = {}
    for module in modules:
        key = module.lower()
        if key in mod_owners:
            result[module] = Owner(MOD, mod_owners[key])
        elif key in GAME_ASSEMBLIES:
            result[module] = Owner(GAME, GAME_NAME)
        elif key in LIBRARIES:
            result[module] = Owner(LIBRARY, LIBRARIES[key])
        elif any(key.startswith(p) for p in LIBRARY_PREFIXES):
            result[module] = Owner(LIBRARY, next(v for p, v in LIBRARY_PREFIXES.items() if key.startswith(p)))
        elif key in RUNTIME_NAMES or key.startswith(RUNTIME_PREFIXES):
            result[module] = Owner(RUNTIME, ".NET")
        elif key in install:
            result[module] = Owner(ENGINE, ENGINE_NAME)
        else:
            result[module] = Owner(UNKNOWN, module or "?")
    return result


def module_owners(modules, game=None, workshop=None, config=None, environ=None, settings_file=None):
    """({module: Owner}, notes): who owns each module, against the game's install and the mod list as they are now.

    Best effort: when the mod list cannot be read, no module is put down to a mod and a note says why.
    """
    notes, install, mod_owners = [], set(), {}
    try:
        game_folder = paths.game_path(game, environ, settings_file)
        install = install_assemblies(game_folder)
        workshop_folder = paths.workshop_path(game_folder, workshop, environ, settings_file)
        config_folder = paths.config_path(config, environ, settings_file)
        mod_owners, shared = active_mod_assemblies(game_folder, workshop_folder, config_folder)
        if shared:
            notes.append(f"{len(shared)} assembly names are shipped by more than one active mod; each counts for the first in load order.")
    except Exception as error:  # noqa: BLE001 - a report without mod names beats no report
        notes.append(f"The mod list could not be read ({error}), so nothing is put down to a mod.")
    return classify(modules, install, mod_owners), notes


# The game's own loop, for finding the main thread in a snapshot: the named parts, and the root that calls them each frame.
MAIN_LOOP_ROOTS = ("Verse.Root*",)


def loop_patterns():
    return [p for _, patterns in phases()[0] for p in patterns] + list(MAIN_LOOP_ROOTS)


def is_main_loop(stack):
    """True when a thread's stack runs the game's loop: one of its frames matches a named part or the loop's root."""
    patterns = loop_patterns()
    return any(fnmatch.fnmatchcase(f.method, p) for f in stack.frames for p in patterns)


def phase_of_frames(frames):
    """The named part of the loop a stack (innermost first) is in: the first whose pattern matches, from the root; None if none."""
    named, _ = phases()
    for item in reversed(frames):
        for label, patterns in named:
            if any(fnmatch.fnmatchcase(item.method, p) for p in patterns):
                return label
    return None
