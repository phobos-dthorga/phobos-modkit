"""How RimWorld chooses what to load: the active mods in order, each mod's load folders, and which files in them.

Summarised in our own words from the 1.7 game code (Verse.ModContentPack, Verse.DirectXmlLoader and
Verse.LoadedModManager, read November 2026) and from phobos-rimworld's checks, which were run against a real
install:

- ModsConfig.xml lists the active mods' package IDs in load order. A Workshop copy of a mod that is also installed
  locally is listed with the suffix "_steam".
- A mod's LoadFolders.xml has a block per game version (<v1.7>); the game uses its own version's block, or the
  newest lower one. Each <li> names a folder; IfModActive (any of the listed mods), IfModActiveAll (all of them) and
  IfModNotActive (none of them) make it conditional. Without LoadFolders.xml the game loads the mod's root, Common
  and the newest version folder not above its own.
- Defs and Patches files are keyed by their path inside a load folder; when two load folders hold the same path,
  the later-listed folder's file loads and the other is skipped without a message. A file whose name starts with a dot
  ("._x.xml") is never read. The rest are read in an order that changed in 1.7.5041 (file_order; read in the game's
  code, 17 Dec 2026): it decides which patch runs first, and which copy of a Def a mod holds twice keeps.
- A top-level Def with MayRequire loads only when every listed mod is active; with MayRequireAnyOf, when at least one
  is. Package IDs are compared without case and without the "_steam" suffix. Abstract="true" Defs never load.
- ParentName: a node with a Name registers as a parent when its MayRequire is met; a second node with that Name in
  the same mod is refused. A child takes the parent from the latest mod at or before its own in load order.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET

STEAM_SUFFIX = "_steam"
VERSION_FOLDER = re.compile(r"^\d+\.\d+$")


@dataclass(frozen=True)
class ActiveMod:
    position: int        # load order, from 0
    listed_id: str       # as ModsConfig.xml lists it, lower case
    mod: object          # the InstalledMod, or None when it is not installed


def _version_key(text):
    return tuple(int(p) for p in text.split("."))


def bare_id(package_id):
    """A package ID without case or the Workshop suffix, as the game compares them for MayRequire and IfModActive."""
    package_id = package_id.strip().lower()
    return package_id[:-len(STEAM_SUFFIX)] if package_id.endswith(STEAM_SUFFIX) else package_id


def names_workshop_copy(listed):
    """Whether a list names the Workshop's copy of a mod: with the suffix, written only where another copy is on this PC."""
    return listed.strip().lower().endswith(STEAM_SUFFIX)


def workshop_copy_id(package_id):
    """How a list names the Workshop's copy of a mod that has another copy too."""
    return bare_id(package_id) + STEAM_SUFFIX


def copy_loaded(listed, copies, from_workshop):
    """Which of a mod's copies on this PC a list's entry loads, or None (1.335.0: the one place for this rule). "x_steam" is the
    Workshop's copy of x; plain "x" is the game's own or a local copy before a Workshop one. `from_workshop` tells a copy's kind."""
    if names_workshop_copy(listed):
        return next((c for c in copies if from_workshop(c)), None)
    return next((c for c in copies if not from_workshop(c)), copies[0] if copies else None)


def read_mods_config(path):
    """(game version like "1.7", the full version text, active package IDs in load order, lower case)."""
    root = ET.parse(path).getroot()
    full = (root.findtext("version") or "").strip()
    match = re.match(r"(\d+\.\d+)", full)
    active_list = root.find("activeMods")
    active = [li.text.strip().lower() for li in (active_list if active_list is not None else []) if li.text]
    return (match.group(1) if match else ""), full, active


def resolve_active(installed, active_ids):
    """ActiveMod for each listed ID, in load order, each with the copy the game loads (`copy_loaded`)."""
    by_id = {}
    for mod in installed:
        by_id.setdefault(mod.package_id, []).append(mod)
    return [ActiveMod(position, listed, copy_loaded(listed, by_id.get(bare_id(listed), []), lambda m: m.source == "Workshop"))
            for position, listed in enumerate(active_ids)]


def _child_file(folder, name):
    try:
        return next((p for p in Path(folder).iterdir() if p.is_file() and p.name.lower() == name), None)
    except OSError:
        return None


def _condition_met(li, active):
    any_of = li.get("IfModActive")
    if any_of and not any(bare_id(pid) in active for pid in any_of.split(",")):
        return False
    all_of = li.get("IfModActiveAll")
    if all_of and not all(bare_id(pid) in active for pid in all_of.split(",")):
        return False
    none_of = li.get("IfModNotActive")
    if none_of and any(bare_id(pid) in active for pid in none_of.split(",")):
        return False
    return True


def load_folders(mod_folder, version, active):
    """The folders the game loads from a mod, in LoadFolders order. active: bare package IDs of every active mod."""
    mod_folder = Path(mod_folder)
    load_file = _child_file(mod_folder, "loadfolders.xml")
    if load_file is None:
        folders = [mod_folder, mod_folder / "Common"]
        try:
            versions = sorted((p for p in mod_folder.iterdir() if p.is_dir() and VERSION_FOLDER.match(p.name)
                               and (not version or _version_key(p.name) <= _version_key(version))),
                              key=lambda p: _version_key(p.name))
        except OSError:
            versions = []
        if versions:
            folders.append(versions[-1])
        return [f for f in folders if f.is_dir()]
    try:
        root = ET.parse(load_file).getroot()
    except ET.ParseError:
        return [mod_folder]
    blocks = {child.tag[1:]: child for child in root
              if isinstance(child.tag, str) and child.tag.startswith("v") and VERSION_FOLDER.match(child.tag[1:])}
    usable = sorted((v for v in blocks if not version or _version_key(v) <= _version_key(version)), key=_version_key)
    if not usable:
        return [mod_folder]
    folders = []
    for li in blocks[usable[-1]].findall("li"):
        if not _condition_met(li, active):
            continue
        relative = (li.text or "").strip().strip("/").replace("\\", "/")
        folder = mod_folder / relative if relative else mod_folder
        if folder.is_dir() and folder not in folders:
            folders.append(folder)
    return folders


def version_key(text):
    """A game version's numbers, for sorting ("1.10" after "1.9"); () for text with none, such as the "" of a mod without versions."""
    return tuple(int(part) for part in re.findall(r"\d+", text))


def load_folders_by_version(mod_folder):
    """{game version: [load folders]} for every game version a mod provides for, as a check of the mod's own files needs it
    rather than as one game loads it (load_folders): every block of its LoadFolders.xml with every folder listed, whatever mods
    it waits for and whether or not the folder exists; without a readable one, the mod's root, Common if present and each version
    folder, or {"": [root, Common]} when it has no version folders."""
    mod_folder, sets = Path(mod_folder), {}
    load_file = _child_file(mod_folder, "loadfolders.xml")
    if load_file is not None:
        try:
            for block in ET.parse(load_file).getroot():
                paths = [(li.text or "").strip().strip("/\\") for li in block.findall("li")]
                sets[block.tag.lstrip("vV")] = [mod_folder / path if path else mod_folder for path in paths]
        except ET.ParseError:
            sets = {}
    if not sets:
        base = [mod_folder] + ([mod_folder / "Common"] if (mod_folder / "Common").is_dir() else [])
        versions = sorted((d.name for d in mod_folder.iterdir() if d.is_dir() and VERSION_FOLDER.match(d.name)), key=version_key)
        sets = {version: base + [mod_folder / version] for version in versions} or {"": base}
    return sets


CONDITIONS = (("IfModActive", "any"), ("IfModActiveAll", "all"), ("IfModNotActive", "none"))


def conditional_folders(mod_folder, version=None):
    """(the version block read, [(folder, ((rule, (package IDs as written)), ...))]) for each folder in a mod's LoadFolders.xml
    that loads only while other mods are (rule "any" or "all") or are not ("none") active. The block is the game's choice for
    version (the newest not above it), or the newest of all without one. (None, []) without a readable LoadFolders.xml."""
    load_file = _child_file(Path(mod_folder), "loadfolders.xml")
    if load_file is None:
        return None, []
    try:
        root = ET.parse(load_file).getroot()
    except ET.ParseError:
        return None, []
    blocks = {child.tag[1:]: child for child in root
              if isinstance(child.tag, str) and child.tag.startswith("v") and VERSION_FOLDER.match(child.tag[1:])}
    usable = sorted((v for v in blocks if not version or _version_key(v) <= _version_key(version)), key=_version_key)
    if not usable:
        return None, []
    found = []
    for li in blocks[usable[-1]].findall("li"):
        conditions = tuple((rule, tuple(i.strip() for i in li.get(attribute).split(",") if i.strip()))
                           for attribute, rule in CONDITIONS if li.get(attribute))
        if conditions:
            found.append(((li.text or "").strip().strip("/").replace("\\", "/"), conditions))
    return usable[-1], found


def files_the_game_loads(folder_files):
    """Which files load when several load folders hold the same relative path.

    folder_files is [(folder, [paths inside it])] in LoadFolders order. The game walks the folders from the last to
    the first and the first to claim a path wins. Returns ({path: folder that loads it}, [(skipped folder, path,
    winning folder)])."""
    loaded, skipped = {}, []
    for folder, paths in reversed(folder_files):
        for path in paths:
            if path in loaded:
                skipped.append((folder, path, loaded[path]))
            else:
                loaded[path] = folder
    return loaded, skipped


DEPTH_FIRST_FROM = (1, 7, 5041)


def file_order(full_version):
    """Which order this game build reads a mod's XML files in: "path" before 1.7.5041, "depth" from it (and for a version
    text with no build number, the newest way).

    Summarised from the game's code (Verse.DirectXmlLoader.XmlAssetsInModFolder, builds 1.7.5028 and 1.7.5041, read 17 Dec
    2026). Up to 1.7.5028 every file the mod loads was read in the order of its path inside its load folder, with case ignored
    and no regard to which load folder held it. From 1.7.5041 the load folders are read from the last listed to the first,
    and inside each folder a file fewer folders deep comes first, then by name, folder by folder, case ignored and then
    exact."""
    numbers = re.match(r"(\d+)\.(\d+)\.(\d+)", full_version or "")
    if numbers and tuple(int(n) for n in numbers.groups()) < DEPTH_FIRST_FROM:
        return "path"
    return "depth"


def _ignore_case(text):
    """Text as .NET's OrdinalIgnoreCase compares it: upper case, then code unit by code unit."""
    return text.upper()


def _depth_key(path):
    """1.7.5041's order inside one load folder, for a path inside its Defs or Patches folder written with "/"."""
    parts = path.split("/")
    return len(parts), tuple((_ignore_case(part), part) for part in parts)


def _path_key(path, separator=os.sep):
    """1.7.5028's order: the whole path, with the separator the game saw on this machine, case ignored. A backslash ranks
    after the digits and before "_", where a slash ranks before both, so the separator changes the order."""
    return _ignore_case(path.replace("/", separator))


def xml_files(folders, kind, full_version="", separator=os.sep):
    """[(load folder, path inside it)] of the XML files under each folder's Defs or Patches that the game loads, in
    the order this game build reads them (file_order), and the skipped ones as [(file, file loaded instead)].
    `separator` is the one the game's paths use (the machine's own)."""
    folder_files = []
    for folder in folders:
        try:
            sub = next((p for p in folder.iterdir() if p.is_dir() and p.name.lower() == kind.lower()), None)
        except OSError:
            sub = None
        paths = sorted(p.relative_to(folder).as_posix() for p in sub.rglob("*")
                       if p.is_file() and p.suffix.lower() == ".xml"
                       and not p.name.startswith(".")) if sub is not None else []
        folder_files.append((folder, paths))
    loaded, skipped = files_the_game_loads(folder_files)
    if file_order(full_version) == "path":
        files = sorted(((folder, path) for path, folder in loaded.items()), key=lambda fp: _path_key(fp[1], separator))
    else:
        files = []
        for folder, paths in reversed(folder_files):
            files += sorted(((folder, p) for p in paths if loaded[p] == folder), key=lambda fp: _depth_key(fp[1].split("/", 1)[-1]))
    return files, [(folder / path, winner / path) for folder, path, winner in skipped]


def may_register_parent(element, active):
    """Whether a Def element with a Name can serve as a ParentName: its MayRequire mods must all be active (the
    game's XmlInheritance checks MayRequire only, not MayRequireAnyOf)."""
    every = element.get("MayRequire")
    return not every or all(bare_id(pid) in active for pid in every.split(","))


def may_load(element, active):
    """Whether the game loads a top-level Def element, by its MayRequire and MayRequireAnyOf attributes."""
    every = element.get("MayRequire")
    if every and not all(bare_id(pid) in active for pid in every.split(",")):
        return False
    any_of = element.get("MayRequireAnyOf")
    if any_of and not any(bare_id(pid) in active for pid in any_of.split(",")):
        return False
    return True
