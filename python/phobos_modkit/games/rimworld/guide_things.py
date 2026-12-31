"""RimWorld's adapter for guide coverage: the Defs of a repository's mods that a player meets and may want a guide page for.

Met by players: every ThingDef that is a building, an item or a plant and has a label; every VehicleDef (Vehicle Framework's); every
research project; every work type; and every floor a player can build (a TerrainDef with a designationCategory). A frame, a blueprint
and a packed-up form are the game's own making and are never written in a mod's files. Inheritance is followed as the game follows it,
through the game's own Defs where it is installed; without it, a ThingDef under a parent the game defines cannot be told an item from
a mote, so it is left out and a note says so. Patches are not read.
"""
from __future__ import annotations

from pathlib import Path

from ...guide.coverage import Reading, Thing
from . import paths
from .def_check_cli import OurMod, installed_mods
from .mod_xml import ModXml, resolve_defs, text

THINGS = {"Building": "building", "Item": "item", "Plant": "plant"}
KINDS = {"ResearchProjectDef": "research", "WorkTypeDef": "work type"}


def game_folder(explicit=None, environ=None, settings_file=None):
    """The RimWorld folder: an argument, RIMWORLD_PATH, the settings file, Steam's default."""
    return paths.game_path(explicit, environ, settings_file)


def _kind(node):
    """What a player would call this Def, or None for one they never meet as a thing of its own."""
    name = node.tag.rsplit(".", 1)[-1]
    if name == "VehicleDef":
        return "vehicle"
    if name == "ThingDef":
        return THINGS.get(text(node, "category"))
    if name == "TerrainDef":
        return "floor" if text(node, "designationCategory") else None
    return KINDS.get(name)


def read(root, asked, game=None) -> Reading:
    """The things of the repository's mods that a player meets, and every name of ours."""
    root = Path(root)
    mods = [OurMod(folder, asked.get("version")) for folder in sorted(root.glob(asked.get("mods", "mods/*")))
            if (folder / "About" / "About.xml").is_file()]
    mods = [m for m in mods if m.xml is not None]
    game_read = game is not None and Path(game, "Data").is_dir()
    others = [ModXml(folder, package, [folder], lines=False) for package, (folder, source) in
              sorted(installed_mods(game, None).items()) if source == "Ludeon"] if game_read else []
    nodes, owner_of, ours, folder_of = [], {}, set(), {m.label: m.folder for m in mods}
    for files in others + [m.xml for m in mods]:
        for node, source in files.defs:
            nodes.append((node, source))
            owner_of[id(node)] = files.label
    for m in mods:
        ours.update(id(node) for node, _ in m.xml.defs)
    resolved, _, _ = resolve_defs(nodes, owner_of, wanted=lambda n: id(n) in ours)
    things = []
    for found in resolved.values():
        for node, source in found:
            name, label, kind = text(node, "defName"), text(node, "label"), _kind(node)
            if name and label and kind:
                mod, _, inside = source.partition("/")
                things.append(Thing(name, label, kind, mod, (folder_of[mod] / inside).relative_to(root).as_posix()))
    known = {text(node, "defName") for m in mods for node, _ in m.xml.defs if text(node, "defName")}
    notes = [] if game_read else ["The game is not installed here, so things whose parents the game defines were not found."]
    return Reading(things, known, notes, partial=not game_read)
