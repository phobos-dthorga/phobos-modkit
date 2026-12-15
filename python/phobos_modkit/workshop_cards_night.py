"""workshop-cards gaps, request and fill (1.253.0): the grid tiles with no picture, sent to a night run, and their picks taken back.

The owner's cards of 14 Dec 2026 (D'thorga Companion's Pictures tab, step 4: "Send gaps to the night queue writes a night request,
whose picks come back into their tiles"; shipped textures first, only the rest to a night run). Each tile with no picture is in one
of four states, read from the repository alone:

- gap: no night request names it;
- waiting: a request names it and its run has made no tries yet;
- tried: the run made tries, for the owner to pick on the Picks page;
- declined: the owner answered "none of these" on the Picks page (1.262.0), so the tile may be asked for again, in new words, on a
  later night; the latest night's entry for a tile is the one read;
- arrived: the pick is shipped where the request says it ships, so `fill` can name it as the tile's icon.

What makes a request in one game's art style is that game's data, `config/workshop-night.json` in its repository: where requests
and tries live, the entry's engine and seeds, the prompt around each tile's subject, and where a pick ships. The kit knows no game.
Writing a request never starts a run: a run waits for the owner's go, and its tries reach the Picks page through the game's own
tools. A request entry a person wrote is never changed; a tile already named in one is never asked twice, unless every try of it
was declined.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .files import atomic_write

NIGHT_FILE = "config/workshop-night.json"
STATES = ("gap", "waiting", "tried", "declined", "arrived")
ASKABLE = ("gap", "declined")   # the states a request may name a tile in
MAX_SUBJECT = 300
MIN_SUBJECT = 8
MAX_TILES = 100
# A request written by hand names its tile in words, as night 31's do: `workshop/Mod/cards.json, the tile "Coast station"`.
FOR_LINE = re.compile(r'^(?P<list>\S+\.json), the tile "(?P<label>.+)"$')
SHIPPED_IN_WORDS = re.compile(r"(?<![\w/.-])([\w./-]+\.png)\b")
NIGHT_IN_NAME = re.compile(r"^night-(\d+)-")
MAX_TRIES_LISTED = 12           # try files `gaps` lists per tile (1.256.0): far more than a night run makes of one
PICK_ID = re.compile(r"[^a-z0-9._-]+")
DECLINED = "none"               # the Picks page's answer when no try was right (picks.NONE)


class NightError(ValueError):
    """A request this command refuses, with the reason in words."""


def slug(text: str) -> str:
    """A tile's label as a file name: lower case, anything but letters and digits made one hyphen."""
    tidy = re.sub(r"[^a-z0-9]+", "-", text.lower().replace("’", "").replace("'", "")).strip("-")
    return tidy[:60] or "tile"


def settings(root) -> dict | None:
    """The game's night settings, or None when the repository has none."""
    path = Path(root) / NIGHT_FILE
    if not path.is_file():
        return None
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise NightError(f"{NIGHT_FILE} is not JSON: {error}") from None
    missing = [key for key in ("requests", "file", "name", "prompt", "shipsAs", "entry") if not found.get(key)]
    if missing:
        raise NightError(f"{NIGHT_FILE} needs {', '.join(missing)}")
    if "{subject}" not in found["prompt"] and "{Subject}" not in found["prompt"]:
        raise NightError(f"{NIGHT_FILE}: the prompt has no {{subject}} to put each tile's subject in")
    return found


def _inside(root: Path, relative: str, what: str) -> Path:
    path = (root / relative).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        raise NightError(f"{NIGHT_FILE}: {what} {relative} is outside the repository") from None
    return path


def requests_of(root: Path, night: dict):
    """Every request file in the game's requests folder, as (relative path, entries), in night order (files not named for a night
    first, by name): files that are not a list are left out."""
    folder = _inside(root, night["requests"], "the requests folder")
    found = []
    if folder.is_dir():
        def order(path):
            numbered = NIGHT_IN_NAME.match(path.name)
            return (int(numbered[1]) if numbered else 0, path.name)

        for path in sorted(folder.glob("*.json"), key=order):
            try:
                entries = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(entries, list):
                found.append((path.relative_to(root).as_posix(), entries))
    return found


def _named_tile(entry):
    """The (list, card or None, label) an entry is for: its `art_plan.tile`, else its `for` line in words."""
    plan = entry.get("art_plan") if isinstance(entry, dict) else None
    if not isinstance(plan, dict):
        return None
    tile = plan.get("tile")
    if isinstance(tile, dict) and tile.get("list") and tile.get("label"):
        return tile["list"], tile.get("card"), tile["label"]
    said = FOR_LINE.match(str(plan.get("for", "")))
    return (said["list"], None, said["label"]) if said else None


def _ships_as(entry, night, listing, label):
    """Where an entry's pick ships: its `art_plan.ships_as`, else the first picture its `how_it_ships` names, else the game's
    pattern for the tile."""
    plan = entry.get("art_plan") or {}
    if plan.get("ships_as"):
        return plan["ships_as"]
    named = SHIPPED_IN_WORDS.findall(str(plan.get("how_it_ships", "")))
    if named:
        return named[0]
    return night["shipsAs"].format(folder=Path(listing).parent.as_posix(), slug=slug(label))


def try_files(root: Path, night: dict, name: str) -> list:
    """Every try a run made of a request entry, as paths in the repository, in name order."""
    pattern = night.get("tries")
    if not pattern or not name:
        return []
    return sorted(path.relative_to(root).as_posix() for path in root.glob(pattern.format(name=name)) if path.is_file())


def tries_of(root: Path, night: dict, name: str) -> int:
    return len(try_files(root, night, name))


def pick_id(name: str) -> str:
    """An entry's name as the Picks page's id for its tries: lower case, anything but letters, digits, dots and hyphens made
    hyphens, as a game's art tools name them when they offer the tries (phobos-rimworld's art_picks.pick_id)."""
    return (PICK_ID.sub("-", name.lower()).strip("-._") or "pick")[:80]


def _offered(root: Path) -> dict:
    """The picks the repository offers on the Picks page now, by id, each with the owner's answer to it or None; none when its picks
    file cannot be read. An answer that cannot be read counts as none given."""
    from . import picks
    try:
        offered = picks.read_file(root)[1]
    except (picks.PickError, OSError, ValueError):
        return {}
    try:
        given = picks.answers_for(root, offered)
    except (picks.PickError, OSError, ValueError):
        given = {}
    return {pick["id"]: given.get(pick["id"]) for pick in offered}


def _references(cards, card, night):
    """Style references for a tile: icons of the same card's other tiles first, then of the list's other cards, then the game's own
    fallback list; as many as the game asks (two by default). The window may be shown them before anything is written."""
    wanted = int(night.get("references", 2))
    found = []

    def take(tiles):
        for tile in tiles:
            icon = tile.get("icon")
            if icon and icon.lower().endswith(".png") and icon not in found and len(found) < wanted:
                found.append(icon)

    take(card.get("tiles", []))
    for other in cards.spec["cards"]:
        if other is not card and other.get("layout") == "grid":
            take(other.get("tiles", []))
    for icon in night.get("fallbackReferences", []):
        if icon not in found and len(found) < wanted:
            found.append(icon)
    return found


def read(root, listing):
    """The list's tiles with no picture, each with its state, and what a request for the list would be written into."""
    from .workshop_cards import Cards

    cards = Cards(root, listing, strict=False)
    night = settings(cards.root)
    named = {}
    if night:
        for request, entries in requests_of(cards.root, night):
            for entry in entries:
                tile = _named_tile(entry)
                if tile and tile[0] == cards.name:   # a later night's entry for a tile replaces an earlier night's (1.262.0)
                    named[(tile[1], tile[2])] = (request, entry)
                    named[(None, tile[2])] = (request, entry)
    tiles, offered = [], None
    for card in cards.spec["cards"]:
        if card.get("layout") != "grid":
            continue
        for index, tile in enumerate(card.get("tiles", [])):
            if tile.get("icon") or tile.get("paint"):
                continue
            label = tile.get("label") or f"tile {index + 1}"
            entry = {"card": card["name"], "index": index, "label": label, "line": tile.get("line", ""), "state": "gap",
                     "request": None, "entry": None, "subject": None, "shipsAs": None, "tries": 0, "tryFiles": [],
                     "pick": None, "declinedWords": None,
                     "references": _references(cards, card, night) if night else []}
            found = named.get((card["name"], label)) or named.get((None, label))
            if found:
                request, asked = found
                ships = _ships_as(asked, night, cards.name, label)
                files = try_files(cards.root, night, str(asked.get("name", "")))
                state = "arrived" if (cards.root / ships).is_file() else "tried" if files else "waiting"
                if offered is None:
                    offered = _offered(cards.root)
                wanted = pick_id(str(asked.get("name", "")))
                answer = offered.get(wanted)
                if state == "tried" and answer and answer.get("pick") == DECLINED:
                    state = "declined"
                    entry["declinedWords"] = answer.get("words") or None
                entry.update(state=state, request=request, entry=asked.get("name"), subject=asked.get("subject"),
                             shipsAs=ships, tries=len(files), tryFiles=files[:MAX_TRIES_LISTED],
                             pick=wanted if wanted in offered else None, references=asked.get("references") or [])
            tiles.append(entry)
    counts = {state: sum(1 for tile in tiles if tile["state"] == state) for state in STATES}
    next_night = _next_night(cards.root, night) if night else None
    return {"list": cards.name, "settings": NIGHT_FILE if night else None, "nextNight": next_night,
            "nextFile": f"{night['requests']}/{night['file'].format(night=next_night)}" if night else None,
            "tiles": tiles, "counts": counts}


def _next_night(root: Path, night: dict) -> int:
    """The next night no request file is named for: one past the highest `night-N-` in the requests folder."""
    folder = _inside(root, night["requests"], "the requests folder")
    numbers = [int(m[1]) for path in (folder.glob("*.json") if folder.is_dir() else []) if (m := NIGHT_IN_NAME.match(path.name))]
    return max(numbers, default=0) + 1


def _seeds(seeds, night_number):
    made = []
    for seed in seeds:
        made.append(int(str(seed).format(night=night_number)) if isinstance(seed, str) else int(seed))
    return made


def request(root, listing, asked: dict):
    """Writes a night request for the tiles named in `asked` ({"night": N or null, "tiles": [{"card", "label", "subject"}]}),
    adding to that night's file and never changing an entry in it. Every tile must be a gap now, with a subject in plain words.
    Raises NightError, writing nothing, when any is not."""
    from .workshop_cards import Cards

    cards = Cards(root, listing, strict=False)
    night = settings(cards.root)
    if night is None:
        raise NightError(f"this repository has no {NIGHT_FILE}, so the kit does not know how its game's night requests are made")
    if not isinstance(asked, dict) or not isinstance(asked.get("tiles"), list) or not asked["tiles"]:
        raise NightError("name at least one tile, each with its card, label and subject")
    if len(asked["tiles"]) > MAX_TILES:
        raise NightError(f"at most {MAX_TILES} tiles in one request")
    reading = read(root, listing)
    by_key = {(tile["card"], tile["label"]): tile for tile in reading["tiles"]}
    number = asked.get("night")
    if number is None:
        number = reading["nextNight"]
    if not isinstance(number, int) or isinstance(number, bool) or not 1 <= number <= 99999:
        raise NightError("a night is a whole number from 1")
    relative = f"{night['requests']}/{night['file'].format(night=number)}"
    target = _inside(cards.root, relative, "the request file")
    existing = []
    if target.is_file():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
        except ValueError as error:
            raise NightError(f"{relative} is not JSON: {error}") from None
        if not isinstance(existing, list):
            raise NightError(f"{relative} is not a list of requests")
        ran = [str(entry.get("name")) for entry in existing if isinstance(entry, dict)
               and tries_of(cards.root, night, str(entry.get("name", "")))]
        if ran:
            raise NightError(f"night {number} has already run (tries of {ran[0]} are made): write into night "
                             f"{reading['nextNight']} instead")
    names = {str(entry.get("name")) for entry in existing if isinstance(entry, dict)}
    folder = Path(cards.name).parent.as_posix()
    added, seen = [], set()
    for wanted in asked["tiles"]:
        if not isinstance(wanted, dict):
            raise NightError("each tile is an object with its card, label and subject")
        key = (wanted.get("card"), wanted.get("label"))
        tile = by_key.get(key)
        if tile is None:
            raise NightError(f"{key[0]}: no tile {key[1]!r} without a picture in {cards.name}")
        if key in seen:
            raise NightError(f"{key[1]} is named twice")
        seen.add(key)
        if tile["state"] not in ASKABLE:
            raise NightError(f"{tile['label']} is already asked for in {tile['request']} ({tile['state']}), so it is not asked "
                             "twice: only a tile whose every try was declined on the Picks page is asked again")
        if tile["state"] == "declined" and " ".join(str(tile.get("subject") or "").split()).lower() == \
                " ".join(str(wanted.get("subject") or "").split()).lower():
            raise NightError(f"{tile['label']}: its tries in these words were declined; say what is seen in new words")
        subject = " ".join(str(wanted.get("subject") or "").split())
        if not MIN_SUBJECT <= len(subject) <= MAX_SUBJECT:
            raise NightError(f"{tile['label']}: say what is seen in {MIN_SUBJECT} to {MAX_SUBJECT} characters (its shapes, "
                             "materials and colours), not its name")
        if subject.lower().strip(" .") == tile["label"].lower():
            raise NightError(f"{tile['label']}: the subject is the tile's name; say what is seen instead (its plain shapes)")
        if not tile["references"]:
            raise NightError(f"{tile['label']}: no picture in the list to take its style from, and {NIGHT_FILE} names no "
                             "fallbackReferences")
        name = night["name"].format(night=number, slug=slug(tile["label"]))
        if name in names:
            raise NightError(f"{relative} already has an entry named {name}; it is left as it is")
        names.add(name)
        ships = night["shipsAs"].format(folder=folder, slug=slug(tile["label"]))
        size = night.get("size", 128)
        entry = {"name": name, **{k: v for k, v in night["entry"].items() if k != "seeds"},
                 "prompt": night["prompt"].format(subject=subject, Subject=subject[:1].upper() + subject[1:]),
                 "subject": subject, "references": tile["references"]}
        if "seeds" in night["entry"]:
            entry["seeds"] = _seeds(night["entry"]["seeds"], number)
        entry["art_plan"] = {
            "for": f'{cards.name}, the tile "{tile["label"]}"',
            "tile": {"list": cards.name, "card": tile["card"], "label": tile["label"]},
            "ships_as": ships,
            "how_it_ships": f"the owner picks one on the Picks page; exported at {size} px to {ships}, then `workshop-cards fill` "
                            "names it as the tile's icon and the page is redrawn",
            "why": night.get("why") or "the tile has no shipped picture that reads at tile size",
        }
        added.append(entry)
    atomic_write(target, (json.dumps(existing + added, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    return {"list": cards.name, "night": number, "file": relative, "added": [entry["name"] for entry in added],
            "kept": len(existing), "settings": NIGHT_FILE}


def fill(root, listing):
    """Names each arrived pick as its tile's icon, through `save` (the whole list read first). Returns the tiles filled."""
    from .workshop_cards import Cards, save

    reading = read(root, listing)
    arrived = [tile for tile in reading["tiles"] if tile["state"] == "arrived"]
    if not arrived:
        return {"list": reading["list"], "filled": [], "changed": False}
    cards = Cards(root, listing, strict=False)
    spec = cards.spec
    by_name = {card["name"]: card for card in spec["cards"]}
    for tile in arrived:
        by_name[tile["card"]]["tiles"][tile["index"]]["icon"] = tile["shipsAs"]
    saved = save(root, listing, spec)
    return {"list": reading["list"], "filled": [{"card": t["card"], "label": t["label"], "icon": t["shipsAs"]} for t in arrived],
            "changed": saved["changed"]}
