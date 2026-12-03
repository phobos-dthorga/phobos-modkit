"""A game's own tools, when they came apart from the kit (1.169.0): where they are, so the kit finds them as if they had never left.

D'thorga Companion's installer carries a plain kit, without the tools only one game's modders use; those come as a package of their own
(`game-tools`, docs/game-tools.md), unpacked into a folder laid out as the kit is:

    games/<game>/    the modules left out of the plain kit
    tools/           the compiled tools only they use

Which folders are in use: PHOBOS_MODKIT_GAMES (a list, as PATH is; empty for none), else `game-tools/in-use.json` in the Companion's own
folder, which is how an AI program's server, started by itself, finds them. **A kit that has a game's tools never looks at a package
of them**, so a repository's own kit is never changed by what the Companion put in.

`games/packages.json` says which games come apart, which modules stay in the plain kit, and which compiled tools go with each.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ENV = "PHOBOS_MODKIT_GAMES"
FOLDER = "game-tools"
IN_USE = "in-use.json"
GAMES = Path(__file__).resolve().parent / "games"
APART = "packages.json"
COMMANDS = "commands.py"        # a game's own commands: what a kit without its tools lacks


def apart(games=GAMES):
    """{game: {"name", "stays", "tools"}}: the games whose own tools may come apart from the kit."""
    return json.loads((Path(games) / APART).read_text(encoding="utf-8"))["games"]


def missing(games=GAMES):
    """The games whose own tools this kit came without."""
    return [game for game in apart(games) if not (Path(games) / game / COMMANDS).is_file()]


def _named(environ):
    """The folders named as in use, whether or not they are any good."""
    named = environ.get(ENV)
    if named is not None:
        return [Path(one) for one in named.split(os.pathsep) if one]
    from .paths import companion_data
    try:
        held = json.loads((companion_data(environ) / FOLDER / IN_USE).read_text(encoding="utf-8"))
        return [Path(one) for one in held["folders"] if isinstance(one, str)]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def folders(environ=None, games=GAMES):
    """The package folders in use that hold a game's tools this kit came without."""
    lacking = missing(games)
    if not lacking:
        return []
    named = _named(os.environ if environ is None else environ)
    return [one for one in named if any((one / "games" / game / COMMANDS).is_file() for game in lacking)]


def module_folders(*parts, environ=None):
    """Where else modules of `games` (or of one game, when named) are, as a package's `__path__` takes them."""
    found = (one.joinpath("games", *parts) for one in folders(environ))
    return [str(place) for place in found if place.is_dir()]


def tool_folders(environ=None):
    """Where the packages in use keep their compiled tools."""
    return [one / "tools" for one in folders(environ)]


def tool_apart(folder, environ=None):
    """The game a compiled tool went with, when this kit came without it and no package in use brings it; else None."""
    lacking = missing()
    if not lacking:
        return None
    listed = apart()
    game = next((game for game in lacking if folder in listed[game]["tools"]), None)
    brought = any((place / folder).is_dir() or any(place.glob(f"{folder}*")) for place in tool_folders(environ))
    return None if brought else game
