"""Where games and the programs beside them keep the player's own files: saves, settings, logs (1.71.0). Game-free.

One row per folder, each a setting with a default where the game puts it on Windows, so a game's list of safe copies, or any later
tool, can name the folder by its key and work on a new PC with nothing set. Adding a game is one row here. RimWorld's own folders
are its game module's (games/rimworld/paths.py), which the kit had already.
"""
from __future__ import annotations

from pathlib import Path


def _home(environ):
    return Path(environ.get("USERPROFILE") or Path.home())


def _local(environ):
    return Path(environ["LOCALAPPDATA"]) if environ.get("LOCALAPPDATA") else _home(environ) / "AppData" / "Local"


def steam_workshop(app_id, environ):
    """A game's Steam Workshop folder (steamapps/workshop/content/<app id>), in the Steam library that holds the game, else in
    Steam's own folder (1.267.0: so the safe copies can keep other authors' mods, after a power cut on 15 Dec 2026 left Steam
    deleting all of RimWorld's)."""
    from . import game_files
    steam = Path(game_files.steam_root(environ))
    for library in game_files.libraries(steam):
        if (library / "steamapps" / f"appmanifest_{app_id}.acf").is_file():
            return library / "steamapps" / "workshop" / "content" / str(app_id)
    return steam / "steamapps" / "workshop" / "content" / str(app_id)


# (game, Steam app ID, the setting that names its Workshop folder): one row per game whose Workshop the kit looks after (1.268.0:
# the look after a power cut notices one that has gone, and the safe copies keep its mods). RimWorld's setting is its game module's.
STEAM_WORKSHOPS = (
    ("rimworld", 294100, "workshopPath"),
    ("project-zomboid", 108600, "zomboidWorkshopPath"),
    ("kenshi", 233860, "kenshiWorkshopPath"),
    ("ostranauts", 1022980, "ostranautsWorkshopPath"),
)


def steam_app(game):
    """A game's Steam app ID from STEAM_WORKSHOPS, or None."""
    return next((app for name, app, _ in STEAM_WORKSHOPS if name == game), None)


# (key, environment variable, game, what it is, the default as a function of the environment)
FOLDERS = (
    ("rimsortPath", "PHOBOS_RIMSORT", "rimworld", "RimSort's own folder: its settings, your rules and each instance's mod notes",
     lambda environ: _local(environ) / "RimSort"),
    ("ostranautsDataPath", "PHOBOS_OSTRANAUTS_DATA", "ostranauts", "Where Ostranauts keeps its saves, settings and Player.log",
     lambda environ: _home(environ) / "AppData" / "LocalLow" / "Blue Bottle Games" / "Ostranauts"),
    ("kenshiDataPath", "PHOBOS_KENSHI_DATA", "kenshi", "Where Kenshi keeps its saves", lambda environ: _local(environ) / "kenshi"),
    ("zomboidDataPath", "PHOBOS_ZOMBOID_DATA", "project-zomboid",
     "Where Project Zomboid keeps its saves, settings, logs and local mods", lambda environ: _home(environ) / "Zomboid"),
    # 1.267.0: each game's Workshop folder, found by its Steam app ID. RimWorld's is its game module's (workshopPath).
    ("zomboidWorkshopPath", "PHOBOS_ZOMBOID_WORKSHOP", "project-zomboid", "Project Zomboid's Steam Workshop folder",
     lambda environ: steam_workshop(steam_app("project-zomboid"), environ)),
    ("kenshiWorkshopPath", "PHOBOS_KENSHI_WORKSHOP", "kenshi", "Kenshi's Steam Workshop folder",
     lambda environ: steam_workshop(steam_app("kenshi"), environ)),
    ("ostranautsWorkshopPath", "PHOBOS_OSTRANAUTS_WORKSHOP", "ostranauts", "Ostranauts' Steam Workshop folder",
     lambda environ: steam_workshop(steam_app("ostranauts"), environ)),
)
