"""RimWorld's own commands, each with the module that runs it (from the kit's package) and one line on what it does."""
from __future__ import annotations

COMMANDS = {
    "rimworld-log": (".games.rimworld.cli", "summarise a RimWorld Player.log and name the mods involved"),
    "rimworld-save": (".games.rimworld.save_cli", "answer questions about a RimWorld save from a fast index"),
    "rimworld-defs": (".games.rimworld.defs_cli", "which active mods define and patch each RimWorld Def"),
    "rimworld-settings": (".games.rimworld.settings_cli",
                          "the player's RimWorld mod settings, files left behind, changes since a snapshot"),
    "rimworld-def-check": (".games.rimworld.def_check_cli",
                           "our own Defs against the classes they fill: real fields, values, classes and the Defs they name"),
    "rimworld-patches": (".games.rimworld.patches_cli", "which active mods patch which methods with Harmony, from their metadata"),
    "rimworld-targets": (".games.rimworld.targets_cli", "whether every member our C# names by string still exists in the game and the mods"),
    "rimworld-perf": (".games.rimworld.perf_cli", "where a running RimWorld spends its time, by mod, method and part of the game loop"),
    "rimworld-startup": (".games.rimworld.startup_cli", "how long RimWorld takes to start, the costliest mods, what changed between launches"),
    "rimworld-readiness": (".games.rimworld.readiness_cli", "which active mods are ready for a game version, and which are likeliest to break"),
    "rimworld-archive": (".games.rimworld.archive_cli",
                         "keep every version of the game's assembly and of tied mods, and compare two of them"),
    "rimworld-upstream": (".games.rimworld.upstream_cli",
                          "whether an update or another author's source changed a method our code patches or names"),
    "rimworld-update-check": (".games.rimworld.update_check_cli",
                              "the game or mods updated: our patches' targets, temporary patches, update sizes, our XML patches"),
    "rimworld-code": (".games.rimworld.code_cli", "another author's code: its source from a public clone or a decompile, and which assembly holds it"),
    "rimworld-sources": (".games.rimworld.sources_cli",
                         "where each tied mod's public source lives, checked against its package ID"),
    "rimworld-textures": (".games.rimworld.textures_cli", "whether active mods' encoded textures match their pictures, and encoding those that don't"),
    "rimworld-workshop": (".games.rimworld.workshop_cli", "what players report about RimWorld mods on the Workshop lately"),
}
