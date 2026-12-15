"""After a power cut: a game's Steam Workshop folder that has gone, or lost most of its mods, and Steam's record of it gone (1.268.0).
Game-free: each game is a row of game_folders.STEAM_WORKSHOPS (its Steam app ID and the setting that names its Workshop folder).

On 15 Dec 2026 a breaker cut at 20:26 led Steam, when it started again at 20:35, to delete all of RimWorld's Workshop folder
(steamapps/workshop/content/294100, 105,940 files) and its record of it (steamapps/workshop/appworkshop_294100.acf). The
subscriptions, which Steam keeps for the account, survived. The look for damaged files said "nothing damaged", because it only opens
files that are there. This look counts instead, for each game Steam has installed (its appmanifest_<app id>.acf is in a library):

- **the folder gone**: no content/<app id> folder, where something shows the game had Workshop mods;
- **far fewer mods**: the folder holds at most half (FAR_BELOW, an agent default) of what Steam's record or the last safe copy
  lists, and at least MIN_GAP fewer;
- **Steam's record gone**: no appworkshop_<app id>.acf, where something shows the game had Workshop mods.

What shows the game had Workshop mods: Steam's record listing any, the safe copies on the plain-folder destination (K:) holding any
of the game's Workshop set (the set in the game's safe-copies list whose root is that setting), or Steam's own Workshop log
(logs/workshop_log.txt and the one before) naming a subscription for the app. A game with none of these is passed over, so a game
nobody added mods to is never reported.

The look reads only: Steam's libraries, its two logs, the folder's listing (never the files in it) and the safe copies' record.

**One writer, on the owner's press** (1.269.0; the owner's answer on D'thorga Companion's Decisions page, 16 Dec 2026, "Yes: restore
straight into the Workshop folder, on my press and yes"): `safe-copies restore-workshop --game G --apply` copies the game's Workshop
mods from the safe copies' plain folder back into its Workshop folder, making the folder when it has gone. Only while Steam is
closed; never over a file that differs from the copy (it stays as it is, and is counted); it never deletes anything. Without
--apply it only says what it would copy. Steam's own record (appworkshop_<app id>.acf) is not among the copies, so Steam may still
download or remove mods it has no record of.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re

FAR_BELOW = 0.5     # the folder holds at most this share of what a record lists (agent default)
MIN_GAP = 5         # and at least this many fewer, so a few mods unsubscribed since never count (agent default)
LOGS = ("workshop_log.txt", "workshop_log.previous.txt")


def _subscribed_pattern(app_id):
    return re.compile(rf"\[AppID {int(app_id)}\] (Subscribed to item|Detected workshop change : added subscribed item)")


def logged_subscriptions(steam, app_id):
    """Whether Steam's Workshop log, or the one before it, names a subscription for the app."""
    pattern = _subscribed_pattern(app_id)
    for name in LOGS:
        try:
            with open(Path(steam) / "logs" / name, encoding="utf-8", errors="replace") as f:
                if any(pattern.search(line) for line in f):
                    return True
        except OSError:
            continue
    return False


def _items_in(folder):
    """How many Workshop items a content folder holds (its folders named by item number), or None when it is not there."""
    try:
        return sum(1 for entry in Path(folder).iterdir() if entry.is_dir() and entry.name.isdigit())
    except OSError:
        return None


def _steam_record(manifest):
    """How many items Steam's appworkshop record lists as installed, or None when it is not there."""
    from .game_files import _read_vdf
    if not Path(manifest).is_file():
        return None
    installed = _read_vdf(manifest).get("AppWorkshop", {}).get("WorkshopItemsInstalled", {})
    return len(installed) if isinstance(installed, dict) else 0


def _iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds") if seconds else None


def copied_units(environ=None, games=None, since=None):
    """{game: {set, units, copiedAt, restorable}} for each game's Workshop set in the safe copies' plain-folder destination: the
    mods copied (a unit is one Workshop item), counting one Steam took away at or after `since` (seconds since 1970) as still
    there, since the next daily run after a cut marks them gone. `restorable` says the destination is ready to restore from."""
    from . import safe_copies as sc
    from .game_folders import STEAM_WORKSHOPS
    from .games_list import games_file
    from .safe_copies_daily import lists_in, repositories
    keys = {game: setting for game, _, setting in STEAM_WORKSHOPS}
    since_iso = _iso(since)
    found, states = {}, {}
    try:
        listed = repositories(games_file(games, environ))
    except (OSError, ValueError):
        listed = []
    for repository in listed:
        for root, game in lists_in(repository):
            if game not in keys or game in found:
                continue
            try:
                spec = next((s for s in sc.load_config(root, game).sets if s.root == keys[game]), None)
            except sc.SafeCopiesError:
                continue
            if spec is None:
                continue
            local = next((d for d in sc.destinations(environ, sc._settings_file(root)) if d.name == "local"), None)
            if local is None or local.problem:
                found[game] = {"set": spec.name, "units": 0, "copiedAt": None, "restorable": False, "root": str(root)}
                continue
            if local.path not in states:
                states[local.path] = sc.read_state(local.path)
            units, newest = set(), None
            prefix = f"{game}/{spec.name}/"
            for key, record in states[local.path].items():
                if not key.startswith(prefix) or not record.get("unit"):
                    continue
                gone = record.get("gone")
                if gone and not (since_iso and gone >= since_iso):
                    continue
                units.add(record["unit"])
                newest = max(newest or "", record.get("copied") or "") or newest
            found[game] = {"set": spec.name, "units": len(units), "copiedAt": newest, "restorable": bool(units),
                           "root": str(root)}
    return found


def look(environ=None, games=None, since=None, steam=None):
    """Each installed game's Workshop that has gone or lost most of its mods, or whose Steam record is gone: a list of findings,
    each with what is wrong and how it comes back. Only games on the games list when there is one; every row's game otherwise."""
    from . import game_files
    from .game_folders import STEAM_WORKSHOPS
    from .games_list import GamesListError, entries, games_file
    try:
        on_list = {e.game for e in entries(games_file(games, environ)) if e.game}
    except GamesListError:
        on_list = None
    steam = Path(steam) if steam else Path(game_files.steam_root(environ))
    copies = copied_units(environ, games, since)
    found = []
    for game, app_id, _ in STEAM_WORKSHOPS:
        if on_list is not None and game not in on_list:
            continue
        library = next((lib for lib in game_files.libraries(steam)
                        if (lib / "steamapps" / f"appmanifest_{app_id}.acf").is_file()), None)
        if library is None:
            continue                      # not installed: nothing of its Workshop to keep
        workshop = library / "steamapps" / "workshop"
        folder, manifest = workshop / "content" / str(app_id), workshop / f"appworkshop_{app_id}.acf"
        items, record = _items_in(folder), _steam_record(manifest)
        copy = copies.get(game, {"set": None, "units": 0, "copiedAt": None, "restorable": False})
        had_mods = bool(record) or bool(copy["units"]) or bool(items) or logged_subscriptions(steam, app_id)
        if not had_mods:
            continue
        problems = []
        if items is None:
            problems.append(f"Its Workshop folder is gone ({folder}).")
        else:
            for listed, whose in ((record, "Steam's own record"), (copy["units"], "the last safe copy")):
                if listed and items <= listed * FAR_BELOW and listed - items >= MIN_GAP:
                    problems.append(f"Its Workshop folder holds {items:,} mods, where {whose} lists {listed:,}.")
                    break
        if record is None:
            problems.append(f"Steam's record of its Workshop mods is gone ({manifest.name}).")
        if not problems:
            continue
        found.append({"game": game, "appId": app_id, "folder": str(folder), "manifest": str(manifest),
                      "items": items, "steamRecord": record, "copied": copy["units"], "copiedAt": copy["copiedAt"],
                      "copySet": copy["set"], "restorable": copy["restorable"], "problems": problems,
                      "recover": recovery(game, copy, record is None),
                      "restore": f"safe-copies restore-workshop --game {game} --apply" if copy["restorable"] else None})
    return found


STEAM_PROGRAMS = ("steam.exe", "steam", "steamwebhelper.exe")


class RestoreRefused(ValueError):
    pass


def workshop_folder(game, environ=None, steam=None):
    """The game's Workshop folder in the Steam library that has it installed, or None when Steam has not installed it."""
    from . import game_files
    from .game_folders import steam_app
    app_id = steam_app(game)
    if app_id is None:
        raise RestoreRefused(f"{game!r} has no row in game_folders.STEAM_WORKSHOPS, so its Workshop folder is not known")
    steam = Path(steam) if steam else Path(game_files.steam_root(environ))
    library = next((lib for lib in game_files.libraries(steam)
                    if (lib / "steamapps" / f"appmanifest_{app_id}.acf").is_file()), None)
    return None if library is None else library / "steamapps" / "workshop" / "content" / str(app_id)


def restore_into_workshop(game, environ=None, games=None, apply=False, steam=None, running=None):
    """Copies the game's Workshop mods from the safe copies back into its Workshop folder (the owner's answer of 16 Dec 2026):
    only while Steam is closed, never over a file that differs, never deleting; a preview without `apply`. Returns what was (or
    would be) done; raises RestoreRefused with the reason in words."""
    from . import safe_copies as sc
    from .installs import game_running
    folder = workshop_folder(game, environ, steam)
    if folder is None:
        raise RestoreRefused(f"Steam has not installed {game} here, so there is no Workshop folder to restore into")
    copy = copied_units(environ, games).get(game)
    if not copy or not copy["restorable"]:
        raise RestoreRefused(f"the safe copies hold none of {game}'s Workshop mods")
    steam_running = game_running(STEAM_PROGRAMS) if running is None else running
    if apply and steam_running:
        raise RestoreRefused("Steam is running: close Steam first (Steam, then Exit), so it cannot remove or replace mods "
                             "while they are copied back")
    if apply:
        folder.mkdir(parents=True, exist_ok=True)
    done = sc.restore(game, copy["set"], folder, environ=environ, settings_file=sc._settings_file(copy["root"]),
                      keep_different=True, apply=apply)
    return dict(done, game=game, mods=copy["units"], copiedAt=copy["copiedAt"], folder=str(folder),
                steamRunning=bool(steam_running))


def title(found):
    """The look's words for a title, or empty."""
    if not found:
        return ""
    return (f"the Workshop folder of {found[0]['game']} is gone or emptied" if len(found) == 1 else
            f"the Workshop folders of {len(found)} games are gone or emptied")


def add_to(report, found):
    """Adds the findings to a report: what is wrong for each game, and how its mods come back."""
    from .report import Bullets
    for each in found:
        report.section(f"Workshop mods gone: {each['game']} (Steam app {each['appId']})",
                       Bullets(each["problems"] + each["recover"]))


def recovery(game, copy, record_gone):
    """How a gone Workshop comes back, in words: Steam first, then the safe copies when they hold it."""
    steps = ["Steam downloads it again: your subscriptions are kept by Steam for your account, not in this folder. Start Steam, "
             "then start the game from Steam once and leave it at its menu until Steam's Downloads page is done (seen on 15 Dec "
             "2026, after the folder went)."]
    if copy["restorable"]:
        when = f", last copied {copy['copiedAt'][:10]}" if copy.get("copiedAt") else ""
        step = (f"Or from the safe copies ({copy['units']:,} mods{when}), for a mod since taken off the Workshop or a broken "
                f"update: close Steam, then `safe-copies restore-workshop --game {game} --apply` (D'thorga Companion's Home has "
                "a button for it). It never replaces a file that differs from the copy, and deletes nothing.")
        if record_gone:
            step += (" Steam's record of them is gone too, so Steam may download again or remove mods it has no record of when "
                     "it starts.")
        steps.append(step)
    else:
        steps.append("The safe copies hold none of this game's Workshop mods yet, so Steam's download is the way back.")
    return steps
