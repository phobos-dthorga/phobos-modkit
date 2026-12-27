"""Whether a repository's Workshop items are still on Steam, and starting over when they are not (1.213.0). Game-free.

The owner, 7 Dec 2026: "I deleted all of my mods from Steam for Rimworld so I could start over with the CHANGELOGs ... But
Companion seems to have no ability to detect when things are no longer there on Steam! Please rectify this."

Two ways to ask, one record:

| | As the owner (`client`) | Anonymously (`public`) |
| --- | --- | --- |
| How | The Steam client already running and signed in, through the game's own steam_api library (`steam/client.py`) | Valve's keyless GetPublishedFileDetails (`steam/workshop.py`) |
| Sees | The owner's own items, private ones too | Public and unlisted items only |
| A deleted item | Gone from Steam (Steam's k_EResultFileNotFound, 9) | Not visible publicly: deleted, or private |
| Runs | Only on the owner's press: Steam shows them playing the game while it asks | Any time; it only reads public pages |

When the client cannot be asked (Steam not running, the game's library not found), the reading says so in words and asks
anonymously instead. Each way's latest answer is kept in the kit's cache, one file per repository, so the Publish page can show
it later without asking again.

**Start over** is the one way past the uploader's rule never to create an item twice: only an item the owner's own Steam client
named as gone, in a reading of the last day, for the item number the catalogue still holds. It keeps a copy of what it replaces
(the catalogue entry, the game's ID file and the upload receipts) under the layout's `startOver` folder, then forgets the item
number (catalogue and ID file) and the uploaded version and visibility, so the next upload makes a new private item. It leaves
changelogs' Released marks as they are.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import shutil

from ...files import atomic_write, inside
from .. import client, workshop
from . import senders
from .project import PublishError

CLIENT, PUBLIC = "client", "public"
LIVE, GONE, HIDDEN, UNKNOWN = "live", "gone", "hidden", "unknown"
WORDS = {LIVE: "On Steam", GONE: "Gone from Steam", HIDDEN: "Not visible publicly: deleted, or private",
         UNKNOWN: "Steam did not say"}
FOUND = client.RESULT_OK
START_OVER_HOURS = 24        # how old a client reading Start over still trusts (agent default)
RECORD = "on-steam.json"
RECORD_SCHEMA = 1


# ---- the record ----

def record_path(project):
    return project.cache("on-steam") / RECORD


def kept(project):
    """{"client": reading, "public": reading}, each the latest of its way; {} when nothing was asked yet."""
    path = record_path(project)
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if found.get("schema") == RECORD_SCHEMA else {}


def keep(project, reading):
    record = {"schema": RECORD_SCHEMA, **{k: v for k, v in kept(project).items() if k in (CLIENT, PUBLIC)}}
    record[reading["via"]] = reading
    path = record_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, (json.dumps(record, indent=2) + "\n").encode("utf-8"))


def latest(project, mod, now=datetime.now):
    """The kept word on a mod's current item: the client's answer when it was about this item number, else the public one.
    None when the mod has no item or nothing was asked about it."""
    item = project.mods[mod].get("itemId")
    if not item:
        return None
    record = kept(project)
    for via in (CLIENT, PUBLIC):
        row = (record.get(via) or {}).get("items", {}).get(mod)
        if row and row.get("itemId") == item:
            return {"state": row["state"], "words": WORDS[row["state"]], "via": via, "at": record[via]["at"],
                    "result": row.get("result")}
    return None


# ---- asking ----

def state_of(via, result):
    if result is None:
        return UNKNOWN
    if result == FOUND:
        return LIVE
    if via == CLIENT:
        return GONE if result == client.FILE_NOT_FOUND else UNKNOWN
    return HIDDEN


def ask_client(project, ids, named_library, saved, environ, library=None, find_install=None):
    """{item: EResult} from the owner's own Steam client. Raises client.SteamError, in words, when it cannot be asked."""
    path, _ = senders.library_for(project, named_library, saved, environ, find_install)
    if library is None and (path is None or not path.is_file()):
        raise client.SteamError("The game's own Steam library (steam_api64.dll) was not found: is the game installed through "
                                "Steam?")
    steam_library = (library or client.Library)(path)
    if hasattr(steam_library, "bind_query"):
        steam_library.bind_query()
    with client.Session(steam_library, project.config["appId"], environ) as steam:
        return steam.details(ids)


def ask_public(ids, post=workshop.http_post):
    return {i.id: i.result for i in workshop.fetch_details(ids, post)} if ids else {}


def read(project, mods=None, use_client=False, say=print, post=workshop.http_post, environ=None, named_library=None,
         saved=None, library=None, find_install=None, now=datetime.now):
    """Ask Steam about the mods' items and keep the answer. Returns the reading: via, why (when the client could not be asked),
    at, and items {mod: {itemId, result, state, words}}. A mod with no item number is listed with state None."""
    environ = {} if environ is None else environ
    selected = project.select(mods, default=project.order())
    ids = {m: project.mods[m]["itemId"] for m in selected if project.mods[m].get("itemId")}
    via, why, answers = PUBLIC, None, None
    if use_client and ids:
        say("Asking the Steam client, signed in on this PC, as you; Steam shows you playing the game while it asks.")
        try:
            answers = ask_client(project, list(ids.values()), named_library, saved or {}, environ, library, find_install)
            via = CLIENT
        except client.SteamError as error:
            why = f"The Steam client could not be asked, so Steam's public pages were read instead. {error}"
            say(why)
    if answers is None:
        answers = ask_public(list(ids.values()), post)
    items = {}
    for mod in selected:
        item = ids.get(mod)
        result = answers.get(item) if item else None
        state = state_of(via, result) if item else None
        items[mod] = {"itemId": item, "result": result, "state": state, "words": WORDS[state] if state else
                      "Not on the Workshop yet"}
    reading = {"via": via, "why": why, "at": now().astimezone().isoformat(timespec="seconds"),
               "appId": str(project.config["appId"]), "items": items}
    if ids:
        keep(project, reading)
    return reading


# ---- starting over ----

def candidates(project, mods=None, all_gone=False, now=datetime.now):
    """[(mod, reason or None)]: which mods Start over may take, and why any other cannot."""
    reading = kept(project).get(CLIENT)
    fresh = False
    if reading:
        at = datetime.fromisoformat(reading["at"])
        fresh = now().astimezone() - at <= timedelta(hours=START_OVER_HOURS)
    names = project.select(mods) if mods else project.order()
    found = []
    for mod in names:
        item = project.mods[mod].get("itemId")
        row = (reading or {}).get("items", {}).get(mod)
        if not item:
            why = "it has no item on the Workshop to start over from"
        elif not reading:
            why = "your own Steam client has not been asked yet: check Steam as you first"
        elif not fresh:
            why = f"your Steam client was last asked over {START_OVER_HOURS} hours ago: check Steam as you again"
        elif not row or row.get("itemId") != item:
            why = f"your Steam client was not asked about item {item}: check Steam as you again"
        elif row["state"] != GONE:
            why = f"your Steam client says item {item} is {WORDS[row['state']].lower()}, not gone"
        else:
            why = None
        if why is None or not all_gone or mods:
            found.append((mod, why))
    return found


def other_mentions(project, mod, item):
    """The other mods whose own metadata still names item as a Required item."""
    reader = getattr(project.adapter, "required_items", None)
    if reader is None:
        return []
    named = []
    for other in project.order():
        if other == mod:
            continue
        try:
            numbers = [n for n, _ in reader(project.path("mod", other), project.mods[other], other)]
        except (PublishError, OSError):
            continue
        if item in numbers:
            named.append(other)
    return named


def start_over(project, mods=None, all_gone=False, apply=False, now=datetime.now):
    """Plan, or with apply do, Start over for the named mods (or every one the client named gone). Returns rows: mod, itemId,
    ready, why, kept (the copy's folder), files (repository files changed) and notes."""
    rows = []
    stamp = now().strftime("%Y%m%d-%H%M%S")
    reading = kept(project).get(CLIENT) or {}
    for mod, why in candidates(project, mods, all_gone, now):
        item = project.mods[mod].get("itemId")
        row = {"mod": mod, "itemId": item, "ready": why is None, "why": why, "kept": None, "files": [], "notes": []}
        rows.append(row)
        if why is not None:
            continue
        mentions = other_mentions(project, mod, item)
        if mentions:
            row["notes"].append(f"{', '.join(mentions)} still name item {item} as a Required item in their own files: point "
                                "them at the new item once it exists.")
        row["notes"].append("Changelogs keep their Released marks.")
        if not apply:
            continue
        copy = inside(project.root, project.path("startOver") / mod / f"{stamp}-{item}")
        copy.mkdir(parents=True, exist_ok=False)
        entry = dict(project.mods[mod])
        changed = project.adapter.item_forgotten(project, mod)
        for name, data in changed.items():
            target = copy / "files" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        receipts = inside(project.root, project.path("receipts") / mod)
        if receipts.is_dir():
            shutil.move(str(receipts), str(copy / "receipts"))
        atomic_write(copy / "start-over.json", (json.dumps({
            "mod": mod, "itemId": item, "at": now().astimezone().isoformat(timespec="seconds"),
            "catalogueEntry": entry, "files": sorted(changed), "receiptsKept": (copy / "receipts").is_dir(),
            "clientReading": {"at": reading.get("at"), **reading.get("items", {}).get(mod, {})}}, indent=2) + "\n").encode("utf-8"))
        for key in ("uploadedVersion", "uploadedVisibility", "uploadedPage", "pageUploads"):
            project.mods[mod].pop(key, None)
        project.mods[mod]["itemId"] = None
        row.update(kept=project.rel(copy), files=sorted(changed))
    if apply and any(r["kept"] for r in rows):
        project.save()
        for row in rows:
            if row["kept"]:
                row["files"].append(project.rel(project.catalogue_path))
    return rows


def copies(project, mod):
    """The folders Start over kept for mod, newest first."""
    folder = project.path("startOver") / mod
    return sorted((p for p in folder.iterdir() if p.is_dir()), reverse=True) if folder.is_dir() else []

