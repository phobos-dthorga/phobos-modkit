"""Game adapters: public file-format knowledge for one game each, in our own words."""
from ..game_packages import module_folders

# A game's tools that came apart from this kit (1.169.0).
__path__.extend(module_folders())


def publish_adapters():
    """{Steam app ID: Adapter} for every game whose mods the Workshop publishing tools can read: one per
    games/<game>/workshop.json, a game file of data (steam/publish/game_data.py, 1.97.0)."""
    from pathlib import Path
    from ..steam.publish.game_data import load_folder
    return load_folder(Path(__file__).parent, __name__)


# The games whose lists of active mods the mod-list check reads (1.72.0): (id, name, Steam app ID, module with adapter()).
MOD_LIST_GAMES = (
    ("rimworld", "RimWorld", 294100, ".rimworld.mod_list"),
    ("project-zomboid", "Project Zomboid", 108600, ".zomboid.mod_list"),
)


# What runs while a game does, for work that waits until none is (safe_copies_packing, 1.336.0): games whose adapter names no
# processes. Both are the programs' usual names, unconfirmed here. A game with an adapter names its own (PROCESSES).
OTHER_PROCESSES = ("kenshi_x64.exe", "Ostranauts.exe")


def processes():
    """The programs of every game this kit knows, RimWorld's and Project Zomboid's from their own adapters."""
    from importlib import import_module
    found = list(OTHER_PROCESSES)
    for row in MOD_LIST_GAMES:
        found += getattr(import_module(row[3], __name__), "PROCESSES", ())
    return found


def _plain(text):
    return "".join(ch for ch in str(text or "").lower() if ch.isalnum())


def mod_list_game(name=None, app_id=None):
    """(id, name, app ID, module) of the game named or numbered, or None when the check cannot read its list yet."""
    for row in MOD_LIST_GAMES:
        if (app_id and int(app_id) == row[2]) or (name and _plain(name) in (_plain(row[0]), _plain(row[1]))):
            return row
    return None


def mod_list_adapter(row, environ=None, settings=None, data=None, steam=None):
    from importlib import import_module
    return import_module(row[3], __name__).adapter(environ, settings, data, steam)


# The games whose own sources Search reads (1.214.0, `search_cli`): (id, module with sources(options)). A next game adds a row; a game
# with none still has the sources no game owns (its log, read by the signs most logs share; its mods' settings).
SEARCH_GAMES = (
    ("rimworld", ".rimworld.search"),
)


def search_adapter(game):
    """The game's Search sources module, or None when it has none or its own tools are not in this kit."""
    from importlib import import_module
    for row in SEARCH_GAMES:
        if game and _plain(game) == _plain(row[0]):
            try:
                return import_module(row[1], __name__)
            except ImportError:
                return None
    return None


# The games whose own log a tool can find by itself (1.297.0, `timing read --game-log`): (id, module with log_file(environ=)). A next
# game adds a row.
LOG_GAMES = (
    ("rimworld", ".rimworld.paths"),
)


def log_file(game, environ=None):
    """The game's own log on this computer (it may not exist), or None when the kit does not know where the game keeps it, or the
    game's own tools are not in this kit."""
    from importlib import import_module
    for row in LOG_GAMES:
        if game and _plain(game) == _plain(row[0]):
            try:
                return import_module(row[1], __name__).log_file(environ=environ)
            except ImportError:
                return None
    return None


# The games whose own records `known` can join (1.394.0, docs/known.md): (id, module). The module's functions may each be missing, and
# what a missing one would have said is told in words. A next game adds a row.
KNOWN_GAMES = (
    ("rimworld", ".rimworld.known"),
)


def known_adapter(game):
    """The game's side of `known`, or None when it has none or its own tools are not in this kit."""
    from importlib import import_module
    for row in KNOWN_GAMES:
        if game and _plain(game) == _plain(row[0]):
            try:
                return import_module(row[1], __name__)
            except ImportError:
                return None
    return None


# The games whose own .NET assemblies a code tool may read for the method bodies a reference package leaves empty (1.116.0,
# `connections calls`' rings through the game's code): (id, module with real_assemblies(environ)). A next game adds a row.
REAL_ASSEMBLY_GAMES = (
    ("rimworld", ".rimworld.code_bodies"),
)


def real_assemblies(game, environ=None):
    """The game's own .NET assemblies on this computer, for their method bodies; empty when no game is named, the game has no
    reader of them yet, or it is not installed here."""
    from importlib import import_module
    for row in REAL_ASSEMBLY_GAMES:
        if game and _plain(game) == _plain(row[0]):
            try:
                return list(import_module(row[1], __name__).real_assemblies(environ))
            except (ImportError, OSError, ValueError):     # ImportError: that game's own tools are not in this kit
                return []
    return []
