"""The settings the tools read: each one's name, what it is for, its value and where that value comes from.

Every path a tool reads goes through phobos_modkit.paths.resolve, by one precedence: an argument, an environment variable, the
repository's settings file, the central settings file, a default. This module lists the settings the kit knows, adds those a
repository declares for its own scripts (config/settings.json), says which layer sets each one now, and writes the central file:
the one place for settings that hold for every repository and every game (owner, 19 Nov 2026).

A repository's config/settings.json:

    {"schemaVersion": 1, "settings": [
      {"key": "artWorkPath", "env": "PHOBOS_ART_WORK", "kind": "folder",
       "description": "Where the art tools keep their masks, parts and staging"}]}
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path

from . import paths

KINDS = ("folder", "file")
CHOICE = "choice"                     # one of a few named values, shown as buttons (1.365.0); only the kit's own settings may be one
REPOSITORY_SETTINGS = Path("config") / "settings.json"
LOCAL_SETTINGS = Path(".local") / "install-settings.json"
MAX_VALUE = 500


class SettingsError(ValueError):
    """A request this module refuses, with the reason in words."""


@dataclass
class Setting:
    key: str
    env: str
    description: str
    kind: str = "folder"
    game: str = None                  # None for a setting of every game
    default: object = None            # a function of environ giving the default path, or None when there is none
    declared_by: str = "phobos-modkit"
    name: str = ""                    # a few words for one line of a list (1.95.0); "" when there is none
    choices: tuple = ()               # for a choice: (value, its words) for each, the first the default


# The few words each of the kit's settings is listed by on one line (1.95.0; D'thorga Companion 0.66.0's one-line rows, the
# owner's choice of 23 Nov 2026). Agent-written; the description stays the full sentence.
NAMES = {
    "historyPath": "Record of what happened on this PC",
    "recordsBackupPath": "Copies of the Companion's records",
    "safeCopiesPath": "Safe copies, as plain files",
    "safeCopiesRepositoryPath": "Safe copies repository",
    "claudeHomePath": "Claude Code's own folder",
    "modListPath": "Mod-list memory and list backups",
    "claimsPath": "Agent sessions' claims board",
    "claimsAfterFailure": "When an agent's check fails",
    "awayAfter": "When I count as away",
    "handoffOpensIn": "Which window a handoff opens in",
    "messagesAtTurnEnd": "A message at the end of a session's turn",
    "messagesKept": "How long a message's words are kept",
    "cleanCopiesPath": "Clean copies for installing",
    "companionDecisionsPath": "Your answers to decisions",
    "steamPath": "Steam's own folder",
    "modkitCachePath": "What the tools work out (cache)",
    "ffmpegPath": "FFmpeg for gallery pictures",
    "companionTestVerdictsPath": "Your test verdicts",
    "companionSavedNotesPath": "What your saves showed the test list",
    "companionTestKeyDecisionsPath": "Your word on notes no test names",
    "assemblyArchivePath": "Kept versions of assemblies",
    "ilspycmdPath": "The decompiler (ilspycmd)",
    "rimworldPath": "The RimWorld folder",
    "workshopPath": "RimWorld's Workshop folder",
    "rimworldLogsPath": "Where Player.log is written",
    "rimworldSavesPath": "RimWorld's saves",
    "rimworldConfigPath": "RimWorld's config and mod settings",
    "rimworldHugsLibPath": "HugsLib's folder of mod settings",
    "rimworldPatchedDefsPath": "Patched-Defs file",
    "rimworldColonyMoodPath": "Colony mood file",
    "rimworldSeenInPlayPath": "Seen-in-play notes",
    "toddsPath": "Texture encoder (todds.exe)",
    "rimsortPath": "RimSort's own folder",
    "ostranautsDataPath": "Ostranauts' data folder",
    "kenshiDataPath": "Kenshi's saves",
    "zomboidDataPath": "Project Zomboid's data folder",
    "zomboidWorkshopPath": "Project Zomboid's Workshop folder",
    "kenshiWorkshopPath": "Kenshi's Workshop folder",
    "ostranautsWorkshopPath": "Ostranauts' Workshop folder",
    "companionGamesPath": "Your games list",
    "companionSpeedPath": "Timings of the Companion's own pages",
}


def _known():
    """The settings the kit itself reads, each with its few words from NAMES."""
    found = _declared_by_kit()
    for setting in found:
        setting.name = NAMES.get(setting.key, "")
    return found


def _declared_by_kit():
    """The settings the kit itself reads, each from the module that owns it."""
    from . import assembly_archive, away, cache, claims, claims_run, companion_speed, decisions, design_queue, game_files, game_folders, history
    from . import installs_committed, messages, mod_list
    from . import records, safe_copies, testpass_saved
    from . import safe_copies_daily
    from .code import compare
    from .games.rimworld import paths as rimworld
    from .games.rimworld import textures
    from .testpass_cli import DECISIONS, VERDICTS
    from .steam.publish.gallery_images import FFMPEG

    def default_of(function):
        return lambda environ: function()

    return [
        Setting(*FFMPEG, "FFmpeg makes smaller JPEG copies for Workshop galleries; originals are kept", "file"),
        Setting(*history.LOG, "Where the record of what happened on this PC is kept: installs, go-backs, backups, builds, encoded "
                "textures", "folder", default=lambda environ: paths.companion_data(environ) / "history"),
        Setting(*records.BACKUP, "Where copies of the Companion's own records go: choose a folder your NAS or other backup keeps",
                "folder", default=records.default_backup_folder),
        Setting(*safe_copies.LOCAL, "Where safe copies of training sets and models go as plain files: a local disk that is not "
                "synced, so files made from a game's own may go there too", "folder"),
        Setting(*safe_copies.REPOSITORY, "A clone of the private repository that keeps safe copies of our own files (never anything "
                "made from a game's files)", "folder"),
        Setting(*safe_copies.CLAUDE_HOME, "Claude Code's own folder, whose notes about you the safe copies keep (on a private, "
                "local folder only)", "folder", default=lambda environ: Path(environ.get("USERPROFILE") or Path.home()) / ".claude"),
        Setting(*mod_list.FOLDER, "Where the mod-list check keeps its memory of every mod it has seen and the backups of your "
                "lists of active mods", "folder", default=lambda environ: paths.companion_data(environ) / "mod-list"),
        Setting(*claims.BOARD, "The board where agent sessions say what they are working on", "file",
                default=lambda environ: paths.companion_data(environ) / "claims.json"),
        Setting(*claims_run.FAILED, "What a session's heavy run does when its check fails, while others wait in line for the PC", CHOICE,
                default=lambda environ: claims_run.LET_GO, choices=claims_run.AFTER_FAILURE),
        Setting(*away.AFTER, "When agents' questions are turned back and their requests for permission answered no, because you are not at this "
                "PC. Where the system cannot tell when a key was last pressed, only the button I'm off to sleep works", CHOICE,
                default=lambda environ: away.CHOICES[0][0], choices=away.CHOICES),
        Setting(*design_queue.OPENS_IN, "Which Visual Studio Code window D'thorga Companion opens a waiting handoff in. A session works in the folder of "
                "the window its tab is in, and reads the rules of that folder", CHOICE,
                default=lambda environ: design_queue.PROJECT, choices=design_queue.OPENS_IN_CHOICES),
        Setting(*messages.AT_END, "What a session does as it finishes its turn while a message is kept for it that it has not heard of", CHOICE,
                default=lambda environ: messages.MINE, choices=messages.AT_END_CHOICES),
        Setting(*messages.KEEP, "How long the words of a message are kept once its session has read them, or you took it back. One that was never read "
                "stays", CHOICE, default=lambda environ: messages.WEEK, choices=messages.KEEP_CHOICES),
        Setting(*installs_committed.CLEAN, "Where clean copies of your repositories are kept, to build and install only what is "
                "committed and on GitHub: a local disk with room for one copy of each repository's files", "folder",
                default=lambda environ: cache.folder(installs_committed.CLEAN_FOLDER, environ=environ)),
        Setting(*decisions.ANSWERS, "Where your answers to waiting decisions are kept (one file for each repository)", "folder",
                default=lambda environ: paths.companion_data(environ) / "decisions"),
        Setting(*game_files.STEAM, "Steam's own folder, where it records every installed game and Workshop item", "folder",
                default=lambda environ: game_files.steam_root({k: v for k, v in environ.items() if k != game_files.STEAM[1]})),
        Setting(*paths.CACHE, "Where the tools keep what they work out from your files: save indexes, cached pages, the "
                "changelogs' history", "folder", default=lambda environ: paths.DEFAULT_CACHE),
        Setting(*companion_speed.SETTING, "Where D'thorga Companion keeps the timings of its own pages, in a folder named "
                "companion-speed: a local disk that is not synced", "folder",
                default=lambda environ: paths.cache_root(environ=environ)),
        Setting(*VERDICTS, "Where your test verdicts are kept (one file for each repository)", "folder",
                default=lambda environ: paths.companion_data(environ) / "test-verdicts"),
        Setting(*DECISIONS, "Where your word on notes no test row names is kept", "folder",
                default=lambda environ: paths.companion_data(environ) / "test-key-decisions"),
        Setting(*testpass_saved.FOLDER, "Where what your saves showed the test list is remembered once newer saves have replaced them",
                "folder", default=lambda environ: paths.companion_data(environ) / "test-saved-notes"),
        Setting(*assembly_archive.ARCHIVE, "Where every kept version of the game's and tied mods' assemblies is stored", "folder"),
        Setting(*compare.DECOMPILER, "The decompiler used to compare two builds (ilspycmd)", "file"),
        Setting(*rimworld.GAME, "The RimWorld folder", "folder", "rimworld", default_of(rimworld.default_game)),
        Setting(*rimworld.WORKSHOP, "RimWorld's Steam Workshop folder", "folder", "rimworld",
                lambda environ: game_folders.steam_workshop(294100, environ)),
        Setting(*rimworld.LOGS, "Where RimWorld writes Player.log", "folder", "rimworld", default_of(rimworld.default_logs)),
        Setting(*rimworld.SAVES, "Where RimWorld keeps its saves", "folder", "rimworld",
                lambda environ: rimworld.default_user_data() / "Saves"),
        Setting(*rimworld.CONFIG, "Where RimWorld keeps ModsConfig.xml and mod settings", "folder", "rimworld",
                lambda environ: rimworld.default_user_data() / "Config"),
        Setting(*rimworld.HUGSLIB, "Where HugsLib keeps the settings of the mods built on it", "folder", "rimworld",
                lambda environ: rimworld.hugslib_path(None, environ)),
        Setting(*rimworld.PATCHED_DEFS, "The patched-Defs file D'thorga Framework writes on request", "file", "rimworld"),
        Setting(*rimworld.COLONY_MOOD, "The colony mood file D'thorga Framework writes at each save", "folder", "rimworld"),
        Setting(*rimworld.SEEN_IN_PLAY, "The seen-in-play notes D'thorga Framework writes", "file", "rimworld"),
        Setting(*textures.TODDS, "The texture encoder (todds.exe)", "file", "rimworld",
                lambda environ: textures.default_todds(environ)),
        *[Setting(key, env, description, "folder", game, default) for key, env, game, description, default in game_folders.FOLDERS],
        Setting(*safe_copies_daily.GAMES, "Your games list, as D'thorga Companion keeps it: the daily safe "
                "copies run every list of every repository on it", "file",
                default=lambda environ: paths.companion_data(environ) / "games.json"),
    ]


def declared(root):
    """The settings a repository declares for its own scripts; [] without config/settings.json. Raises on a malformed one."""
    path = Path(root) / REPOSITORY_SETTINGS
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SettingsError(f"{path} could not be read: {error}") from None
    found = []
    for item in data.get("settings", []):
        if not item.get("key") or item.get("kind", "folder") not in KINDS:
            raise SettingsError(f"{path} has a setting with no key or an unknown kind: {item}")
        found.append(Setting(item["key"], item.get("env", ""), item.get("description", ""), item.get("kind", "folder"),
                             item.get("game"), declared_by=Path(root).resolve().name, name=item.get("name", "")))
    return found


def registry(roots=()):
    """Every setting: the kit's, then each repository's own, each key once (the first to declare it)."""
    found, seen = [], set()
    for setting in _known() + [s for root in roots for s in declared(root)]:
        if setting.key not in seen:
            seen.add(setting.key)
            found.append(setting)
    return found


def repository_settings_file(root):
    """The settings file a repository keeps for itself: the one its installs.json names, else .local/install-settings.json."""
    root = Path(root)
    try:
        named = json.loads((root / "config" / "installs.json").read_text(encoding="utf-8")).get("settings")
    except (OSError, ValueError):
        named = None
    return root / (named or LOCAL_SETTINGS)


@dataclass
class Reading:
    setting: Setting
    value: str = None                 # the value in force; None when nothing names one
    layer: str = "default"            # "environment", "repository", "central" or "default"
    repository: str = None            # which repository's file set it, when the layer is "repository"
    central: str = None               # the central file's value, whether or not it is in force
    default: str = None
    exists: bool = None               # whether the value names something on this PC
    overridden: list = field(default_factory=list)   # repositories whose own file sets it otherwise


def read(roots=(), environ=None):
    """How every setting stands now. With repositories named, a repository's own file is shown as the layer in force for the
    first repository that sets it, and every other repository that sets it differently is listed."""
    import os
    environ = os.environ if environ is None else environ
    central = paths.read_settings_file(paths.central_settings_file(environ))
    readings = []
    for setting in registry(roots):
        default = setting.default(environ) if setting.default else None
        reading = Reading(setting, central=central.get(setting.key) or None, default=str(default) if default else None)
        found = paths.where(setting.key, setting.env, None, environ, None)
        for root in roots:
            own = paths.read_settings_file(repository_settings_file(root)).get(setting.key)
            if own:
                reading.overridden.append({"repository": Path(root).resolve().name, "value": str(own)})
        if found and found[0] == "environment":
            reading.value, reading.layer = found[1], "environment"
        elif reading.overridden:
            reading.value, reading.layer = reading.overridden[0]["value"], "repository"
            reading.repository = reading.overridden[0]["repository"]
        elif found:
            reading.value, reading.layer = found[1], found[0]
        elif default:
            reading.value = str(default)
        if setting.kind == CHOICE:
            if reading.value not in dict(setting.choices):
                reading.value, reading.layer = reading.default, "default"      # a word this kit does not know: as the tools read it
        elif reading.value:
            reading.exists = Path(reading.value).exists()
        readings.append(reading)
    return readings


def set_central(key, value, roots=(), environ=None):
    """Sets (or, with value None, clears) one setting in the central file. Only a known setting, and only a full path, or for a choice
    one of its values."""
    known = {s.key: s for s in registry(roots)}
    if key not in known:
        raise SettingsError(f"{key!r} is not a setting the tools read.")
    path = paths.central_settings_file(environ)
    current = paths.read_settings_file(path)
    if value is None:
        current.pop(key, None)
    else:
        value = str(value).strip()
        choices = [v for v, _ in known[key].choices]
        if choices:
            if value not in choices:
                raise SettingsError(f"{key} is one of: {', '.join(choices)}.")
        elif not value or len(value) > MAX_VALUE or "\n" in value or not Path(value).is_absolute():
            raise SettingsError("A setting's value is a full path, such as K:\\phobos-modkit\\history.")
        current[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(dict(sorted(current.items())), indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path
