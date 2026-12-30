"""game-runs: the game started by the tools to check itself, and what its log said (1.194.0; GR1, the owner's cards of 6 Dec 2026).

    game-runs list --root REPO [--gate]                     each run's last result: fresh or due, and what it found
    game-runs take --root REPO --kind startup [--mods ours|all] [--apply]   starts the game for one run and reads its log
    game-runs take --root REPO --kind startup --stale [--apply]             only the runs that are due (the night queue's step)
    game-runs standard --root REPO [--save NAME] [--apply]                 copies the player's newest save (or NAME) as the standard
    game-runs screens --root REPO [--kind screens]                         each screen's picture against the accepted one
    game-runs accept --root REPO [--kind screens] (--screen KEY ... | --all)   makes the last run's pictures the accepted ones
    game-runs flag --root REPO [--kind screens] --screen KEY [--words W]   notes that something is wrong with a screen
    game-runs publish --root REPO [--kind screens] [--apply]               accepted pictures to the docs, and to the Picks page
    game-runs pictures --root REPO [--kind pictures]                       the largest picture the game took, and what each size held

A repository lists its runs in `config/game-runs.json`: the game, the argument its own code answers (`{kind}` and `{folder}` in it),
the marks that make a log message ours, and each kind of run. The first kind is `startup` (GR1): the game loads, waits at its main
menu, writes `run.json` into the folder and closes itself; then the tools read its log for what went wrong on the way.

**Our mods alone each time, the full list weekly** (the owner's card): a run of `ours` loads the game and its expansions, the
repository's mods (`config/products.json`), what they need and the config's `always` (a loader such as Harmony), in the player's own
order; a run of `all` loads the player's whole active list. `ours` is due when the game's build or an installed mod of ours changed
since its last run (each install's record), `all` when its last run is older than `fullEveryDays` or the game's build changed.

**A run never writes the player's saves, settings, mod list or log.** It starts the game on a data folder of its own in the kit's
cache (the player's mod list and settings copied in, the sound off), and RimWorld's Player.log, which the game writes in the player's
folder whatever it is started with, is kept safe by the log guard (`log_guard`): copied aside before, put back exactly after, the
run's own copy kept with its result.

**A finding never fails a gate** (the owner's card: "a note and a refused release"): `list --gate` exits 1 for an advisory gate step's
note, and a Workshop upload of a mod is refused while the last run that loaded that version of it has findings that name it, or
name no mod at all (`release_blockers`). A finding is an error, or a warning, with one of our marks, in either run (1.195.0); its
mod is the one whose folder it names or whose assembly failed. A run that never reached the main menu, or did not close itself,
is a finding of its own.

**Screens** (1.197.0, GR3 and GR4): a kind with `"save": true` loads a copy of the player's save and opens each screen it lists,
saving a picture of each; `screens`, `accept`, `flag` and `publish` compare them with the accepted set and put accepted ones where
they are shown. How is in `game_screens`. A kind may name the mod lists it runs with (`"mods": ["all"]`: a save made with the whole
list loads only with it); a kind with a save is due like a run of ours, when an install of ours or the game's build changed.

**Round trips** (1.274.0, rooms that close RL8 and SB6 in phobos-rimworld): a kind with a save may list `trips`, places the game
puts away and brings back many times on the copy, printing each before and after; `place_trips` compares the prints, and a trip
that came back changed is a finding of the run. How is in `game_trips`; the result keeps each place's tally under `trips`.

**Test pictures** (1.362.0, phobos-rimworld's huge pictures, HM78 to HM81): a kind may list `pictures`, sizes the tools draw and the
game holds one at a time, while Windows' own counter is read from outside; `pictures` shows what each came to. How is in
`game_pictures` and `graphics_memory`. Such a kind measures the game and checks nothing of ours: it is due only when it has never run
to its end or the game's build changed, and what it finds holds no commit and no upload.

**A finding holds commits to its mod** (1.236.0, the owner's choice of 13 Dec 2026, "Block commits to that mod only"): the commit
guard (`gate --verify-staged`) refuses a commit that changes a mod's files (its folder, and the `paths` of config/products.json) while
the last run that loaded the version the mod's changelog still names found a problem naming it. Raising the mod's version in the
commit, as its fix does, lets it through; the upload stays held until a run of the new version is clean. A finding that names no mod
holds no commit. **A finding that is right anyway is accepted** in config/game-runs.json's `accepted`, with its `id`, the `mod` and
`why`: it then holds neither commits nor uploads (`commit_holds`, `release_blockers`).

`take` exits 0 once its runs are done, whatever they found (a night queue reads a non-zero exit as a step that failed); the
findings are in its report and in `list`. `take` with --apply starts the game: it uses the graphics card, so only from the night queue or on the owner's word, never while
they play; it is refused while the game runs.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re
import subprocess
import sys

from . import game_pictures
from . import game_screens
from . import game_trips
from .game_pictures import PicturesError
from .game_screens import ScreensError
from .graphics_memory import Watch
from .log_guard import LogGuard, LogGuardError
from .manifest import READS, RUNS, WRITES
from .paths import cache_root
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FINDINGS, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
CONFIG = Path("config") / "game-runs.json"
RUN_FILE = "run.json"
RESULT_FILE = "result.json"
HISTORY_FILE = "history.jsonl"
OURS, ALL = "ours", "all"
TIMEOUT = 1800                    # seconds a run may take to load, do its work and close itself
FULL_EVERY_DAYS = 7
FINDING_LEVELS = ("FATAL", "ERROR", "WARN")
ERROR_LEVELS = ("FATAL", "ERROR")
MARK_KINDS = ("source", "file", "assembly", "namespace", "caller")   # never "patch" or "finalizer": involved, rarely the cause
FRESH, DUE, NEVER = "fresh", "due", "never run"


class GameRunsError(ValueError):
    """A request this command refuses, with the reason in words."""


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _time(text):
    try:
        when = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _read_json(path):
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def load(root):
    """config/game-runs.json, with its defaults filled in."""
    config = _read_json(Path(root) / CONFIG)
    if config is None:
        raise GameRunsError(f"{CONFIG.as_posix()} is missing or not a JSON object")
    if not isinstance(config.get("game"), str) or "{kind}" not in str(config.get("argument")) or "{folder}" not in str(config.get("argument")):
        raise GameRunsError(f"{CONFIG.as_posix()} needs a game, and an argument with {{kind}} and {{folder}} in it")
    kinds = [k for k in config.get("kinds") or [] if isinstance(k, dict) and isinstance(k.get("name"), str)]
    if not kinds:
        raise GameRunsError(f"{CONFIG.as_posix()} lists no kinds of run")
    marks = config.get("marks") if isinstance(config.get("marks"), dict) else {}
    accepted = config.get("accepted") or []
    for one in accepted:
        if not (isinstance(one, dict) and isinstance(one.get("id"), str) and isinstance(one.get("mod"), str)
                and isinstance(one.get("why"), str) and one["why"].strip()):
            raise GameRunsError(f"{CONFIG.as_posix()}: an accepted finding needs its id, the mod and why: {one!r}")
    return {"game": config["game"], "argument": config["argument"], "kinds": kinds,
            "accepted": {(one["id"], one["mod"]): one["why"] for one in accepted},
            "marks": {k: [v for v in marks.get(k) or [] if isinstance(v, str)] for k in (*MARK_KINDS, "headline", "category")},
            "always": [a for a in config.get("always") or [] if isinstance(a, str)],
            "fullEveryDays": float(config.get("fullEveryDays") or FULL_EVERY_DAYS)}


def mods_of(run_kind):
    """The mod lists a kind runs with: its own `mods`, or ours and all."""
    found = [m for m in run_kind.get("mods") or [] if m in (OURS, ALL)]
    return found or [OURS, ALL]


def kind_of(config, name):
    found = next((k for k in config["kinds"] if k["name"] == name), None)
    if found is None:
        raise GameRunsError(f"no kind of run is named {name}; {CONFIG.as_posix()} lists " + ", ".join(k["name"] for k in config["kinds"]))
    return found


def folder_of(root, kind, mods, environ=None):
    """A run's own folder in the kit's cache: data (the game's data folder), run (what the game writes), logs (its log), result.json."""
    return Path(cache_root(environ=environ)) / "game-runs" / Path(root).resolve().name / f"{kind}-{mods}"


def _products(root):
    from . import products
    return [p for p in (products.load_or_none(root) or []) if p.folder and p.package_ids and not p.merged_into]


def installed_now(root, environ=None):
    """{mod folder: "VERSION installed TIME"} for each of the repository's mods installed in its game, from each install's record."""
    from . import installs
    try:
        place = installs.place(root, None, environ)
    except (installs.InstallsError, OSError, ValueError):
        return {}
    found = {}
    for product in _products(root):
        copy = place.installed(product.folder)
        if copy.is_dir():
            record = installs.read_record(copy) or {}
            found[product.folder] = f"{record.get('version') or place.game.identity(copy)[1]} installed {record.get('installed') or '?'}"
    return found


def last(root, kind, mods, environ=None):
    return _read_json(folder_of(root, kind, mods, environ) / RESULT_FILE)


def state(root, config, kind, mods, adapter, environ=None, now=None):
    """(FRESH, DUE or NEVER, why) for one run."""
    result = last(root, kind, mods, environ)
    run_kind = next((k for k in config["kinds"] if k["name"] == kind), {})
    by_installs = mods == OURS or bool(run_kind.get("save"))
    if result is None:
        return NEVER, "it has never run"
    build = adapter.game_build() if hasattr(adapter, "game_build") else ""
    if build and result.get("gameBuild") != build:
        return DUE, f"the game is now {build}, not {result.get('gameBuild') or 'unknown'}"
    if run_kind.get("pictures") is not None:
        if not (result.get("pictures") or {}).get("finished"):
            return DUE, "its last run did not come to the end of its list"
        return FRESH, "the game has not changed since"
    if by_installs:
        changed = sorted(f for f, v in installed_now(root, environ).items() if (result.get("installed") or {}).get(f) != v)
        if changed:
            return DUE, "installed since its last run: " + ", ".join(changed)
        return FRESH, "nothing of ours was installed since"
    finished = _time(result.get("finished"))
    if finished is None or (now or _now()) - finished > timedelta(days=config["fullEveryDays"]):
        return DUE, f"its last run is more than {config['fullEveryDays']:g} days old"
    return FRESH, f"it ran within {config['fullEveryDays']:g} days"


def _matches(value, patterns):
    return any(fnmatchcase(value.lower(), p.lower()) for p in patterns)


def ours_in(evidence, marks, folders, items):
    """The clues among `evidence` that make a message ours."""
    found = []
    for clue in evidence:
        if clue.kind == "file":
            name = clue.value.split(":", 1)[-1]
            if (clue.value.startswith("mods:") and name in folders) or (clue.value.startswith("workshop:") and name in items):
                found.append(clue)
        elif clue.kind in MARK_KINDS and _matches(clue.value, marks.get(clue.kind) or []):
            found.append(clue)
    return found


def assemblies_of(root, environ=None):
    """{assembly name without .dll, lower case: mod folder} for each of the repository's installed mods (1.195.0), so a finding
    that names only the code that failed (PhobosRadio.dll) is put on the mod that ships it."""
    from . import installs
    try:
        place = installs.place(root, None, environ)
    except (installs.InstallsError, OSError, ValueError):
        return {}
    found = {}
    for product in _products(root):
        copy = place.installed(product.folder)
        if copy.is_dir():
            for dll in sorted(copy.rglob("*.dll")):
                found.setdefault(dll.stem.lower(), product.folder)
    return found


def _assembly_stem(value):
    name = value.replace("\\", "/").rsplit("/", 1)[-1]
    return (name[:-4] if name.lower().endswith(".dll") else name).lower()


def named_in(text, names):
    """The mod folders whose names (a product's names, old ones included) stand in `text` as whole words (1.233.1). The longest
    names are matched first and taken out, so a short name never claims words inside a longer one."""
    left, found = text.lower(), set()
    for name in sorted(names, key=len, reverse=True):
        pattern = r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)"   # "Equipment's" still names Equipment
        if re.search(pattern, left):
            found.add(names[name])
            left = re.sub(pattern, " ", left)
    return found


def findings(log, marks, folders, items, assemblies=None, package_ids=None, names=None):
    """(findings, other errors): each finding a dict of level, headline, count, first line, the mods it names (by a file in a mod's
    folder, by an assembly a mod ships, or by a package ID or a name of the mod in the message) and the marks that made it ours;
    other errors are the error groups that were not findings. Only a message with one of our marks is a finding, in a run of ours
    too (the owner, 6 Dec 2026: with "all the errors from the enormous mod list", counting any error would fail every time).

    A mod named only by its name counts (1.233.1): a mod's own note about an error it saw ("passed through D'thorga code:
    Method (D'thorga Radio Framework)") named no mod before, so it refused the upload of every mod the run loaded, and held
    PhobosVehicles for a Radio Framework fault (the owner's report of 13 Dec 2026)."""
    from .logs.triage import group
    assemblies = assemblies or {}
    package_ids = {k.lower(): v for k, v in (package_ids or {}).items()}
    names = {k: v for k, v in (names or {}).items() if k.strip()}
    found, others = [], 0
    for g in group(log.entries):
        if g.level not in FINDING_LEVELS:
            continue
        clues = ours_in(list(g.evidence), marks, folders, items)
        headline = g.example.headline if g.example is not None else g.signature
        marked = bool(clues) or _matches(headline, marks.get("headline") or []) or _matches(g.category, marks.get("category") or [])
        if not marked:
            others += g.level in ERROR_LEVELS
            continue
        named = {c.value.split(":", 1)[1] for c in clues if c.kind == "file" and c.value.startswith("mods:")}
        named |= {assemblies[_assembly_stem(c.value)] for c in g.evidence
                  if c.kind == "assembly" and _assembly_stem(c.value) in assemblies}
        named |= {folder for package, folder in package_ids.items() if package in headline.lower()}   # "Mod PhobosDthorga.X has..."
        named |= named_in(headline, names)   # "... passed through D'thorga code: Method (D'thorga Radio Framework)"
        found.append({"level": g.level, "headline": headline[:300], "count": g.count, "line": g.first_line, "id": g.id,
                      "mods": sorted(named), "marks": [f"{c.kind} {c.value}" for c in clues[:3]], "why": "ours"})
    return found, others


def _adapter(game, environ=None):
    from .games import mod_list_adapter, mod_list_game
    row = mod_list_game(game)
    if row is None:
        raise GameRunsError(f"the tools cannot start {game} yet")
    adapter = mod_list_adapter(row, environ)
    needed = ("program", "log_folder", "run_mods", "prepare_run", "run_arguments", "run_logs", "parse_log")
    missing = [n for n in needed if not hasattr(adapter, n)]
    if missing:
        raise GameRunsError(f"the tools cannot run {adapter.name} yet: its adapter has no {', '.join(missing)}")
    program = adapter.program()
    if program is None:
        raise GameRunsError(f"{adapter.name}'s own program was not found in its folder: check the game's folder in the settings")
    return adapter, Path(program)


def guard_folder(game, environ=None):
    """Where the log guard keeps the player's logs during a run, one folder per game."""
    return Path(cache_root(environ=environ)) / "game-runs" / "log-guard" / game


def take(root, kind, mods=None, apply=False, environ=None, runner=subprocess.run, running=None, adapter=None, now=None,
         watch=None):
    """Starts the game for one run and reads its log. Without apply, says what it would do. Returns the run's result (or plan).
    `mods` None is the kind's first mod list; `watch` runs a kind with test pictures in `runner`'s place and reads its graphics memory."""
    from .installs import game_running
    config = load(root)
    run_kind = kind_of(config, kind)
    mods = mods or mods_of(run_kind)[0]
    if mods not in mods_of(run_kind):
        raise GameRunsError(f"{kind} runs with " + " or ".join(mods_of(run_kind)) + f", not {mods}")
    if adapter is None:
        adapter, program = _adapter(config["game"], environ)
    else:
        program = Path(adapter.program())
    def refuse_while_running():
        busy = (running or game_running)(list(getattr(adapter, "processes", ())))
        if busy:
            raise GameRunsError(f"{adapter.name} is running ({', '.join(sorted(busy))}): close it first")
    refuse_while_running()
    place = folder_of(root, kind, mods, environ)
    data, written, kept = place / "data", place / "run", place / "logs"
    products = _products(root)
    left_out = []
    ids = None
    if mods == OURS:
        ids, left_out = adapter.run_mods([p.package_ids[0] for p in products], config["always"])
    arguments = [*adapter.run_arguments(data),
                 "-" + config["argument"].lstrip("-").replace("{kind}", kind).replace("{folder}", str(written))]
    plan = {"kind": kind, "mods": mods, "program": str(program), "arguments": arguments, "folder": str(place),
            "loads": len(ids) if ids is not None else None, "leftOut": left_out, "applied": bool(apply)}
    screens = bool(run_kind.get("save") or run_kind.get("screens"))
    try:
        trips = game_trips.trips_of(run_kind)
    except game_trips.TripsConfigError as refused:
        raise GameRunsError(str(refused)) from None
    if trips and not run_kind.get("save"):
        raise GameRunsError(f"{kind} lists trips, which need a save: give it \"save\": true")
    try:
        pictures = game_pictures.pictures_of(run_kind, adapter)
    except PicturesError as refused:
        raise GameRunsError(str(refused)) from None
    if pictures and screens:
        raise GameRunsError(f"{kind} lists pictures beside a save or screens: give the pictures a kind of their own")
    if pictures:
        plan["pictures"] = [p["key"] for p in pictures["pictures"]]
    if screens:
        try:
            game_screens.screens_of(run_kind)
            standard = game_screens.standard(root, environ)
        except ScreensError as refused:
            raise GameRunsError(str(refused)) from None
        if run_kind.get("save") and standard is None:
            raise GameRunsError("there is no standard save yet: game-runs standard --root REPO --apply copies the newest")
        plan["save"] = (standard or {}).get("source")
    if not apply:
        return plan
    adapter.prepare_run(data, ids)
    written.mkdir(parents=True, exist_ok=True)
    (written / RUN_FILE).unlink(missing_ok=True)
    if screens:
        try:
            game_screens.prepare(root, run_kind, adapter, data, written, environ)
        except ScreensError as refused:
            raise GameRunsError(str(refused)) from None
    if pictures:
        try:
            lines = game_pictures.prepare(pictures, adapter, place, written)
        except PicturesError as refused:
            raise GameRunsError(str(refused)) from None
        (written / game_screens.REQUEST_FILE).write_text(game_screens.request_text("", (), lines), encoding="utf-8", newline="\n")
        watch = watch or Watch()
        runner = watch.run
        refuse_while_running()       # drawing and packing them takes minutes, and the player may have started the game meanwhile
    for old in kept.glob("*") if kept.is_dir() else []:
        if old.is_file():
            old.unlink()
    timeout = int(run_kind.get("timeout") or TIMEOUT)
    closed, started = True, _now()
    try:
        with LogGuard(adapter.log_folder(), guard_folder(config["game"], environ), kept) as guard:
            try:
                runner([str(program), *arguments], cwd=str(program.parent), timeout=timeout, check=False,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                closed = False
    except LogGuardError as refused:
        raise GameRunsError(str(refused)) from None
    run = _read_json(written / RUN_FILE)
    log_path = adapter.run_logs(kept, data)
    found, others = [], 0
    if log_path is not None:
        log = adapter.parse_log(log_path.read_text(encoding="utf-8", errors="replace"))
        found, others = findings(log, config["marks"], {p.folder for p in products},
                                 {p.workshop_item for p in products if p.workshop_item}, assemblies_of(root, environ),
                                 {i: p.folder for p in products for i in p.package_ids},
                                 {n: p.folder for p in products for n in p.names})
    if run is None:
        found.insert(0, {"level": "FATAL", "headline": f"The game never reached its main menu, or closed before writing {RUN_FILE}",
                         "count": 1, "line": 0, "id": "no-run-file", "mods": [], "marks": [], "why": "the run did not finish"})
    if not closed:
        found.insert(0, {"level": "FATAL", "headline": f"The game had not closed itself after {timeout} s, so the tools closed it",
                         "count": 1, "line": 0, "id": "did-not-close", "mods": [], "marks": [], "why": "the run did not finish"})
    result = {"kind": kind, "mods": mods, "started": started.isoformat(), "finished": _now().isoformat(),
              "gameBuild": adapter.game_build() if hasattr(adapter, "game_build") else "",
              "installed": installed_now(root, environ), "reachedMainMenu": run is not None, "closedItself": closed,
              "loaded": len((run or {}).get("mods") or []) or plan["loads"], "leftOut": left_out,
              "log": str(log_path) if log_path else "", "restored": guard.recovered, "findings": found, "otherErrors": others}
    if screens:
        result["screens"] = game_screens.collect(place, written)
        if run_kind.get("save") and not result["screens"]["loaded"] and run is not None:
            found.insert(0, {"level": "FATAL", "headline": "The game did not load the standard save, so no screens were opened",
                             "count": 1, "line": 0, "id": "save-not-loaded", "mods": [], "marks": [], "why": "the run did not finish"})
    if pictures:
        result["measures"] = True
        result["pictures"] = game_pictures.collect(place, written, pictures, watch, closed)
    if trips:
        result["trips"], trip_findings = game_trips.collect(written, trips)
        found.extend(trip_findings)
    place.mkdir(parents=True, exist_ok=True)
    (place / RESULT_FILE).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    with open(place.parent / HISTORY_FILE, "a", encoding="utf-8") as history:
        history.write(json.dumps({k: v for k, v in result.items() if k != "findings"} | {"findingCount": len(found)}) + "\n")
    return result


def due_runs(root, config, adapter, environ=None, now=None):
    """[(kind, mods, why)] for every run that is due: each kind with ours, and with all."""
    found = []
    for run_kind in config["kinds"]:
        for mods in mods_of(run_kind):
            current, why = state(root, config, run_kind["name"], mods, adapter, environ, now)
            if current != FRESH:
                found.append((run_kind["name"], mods, why))
    return found


def listing(root, environ=None, adapter=None, now=None):
    config = load(root)
    if adapter is None:
        adapter = _adapter(config["game"], environ)[0]
    rows = []
    for run_kind in config["kinds"]:
        for mods in mods_of(run_kind):
            current, why = state(root, config, run_kind["name"], mods, adapter, environ, now)
            result = last(root, run_kind["name"], mods, environ) or {}
            row = {"kind": run_kind["name"], "mods": mods, "state": current, "why": why, "what": run_kind.get("what", ""),
                   "finished": result.get("finished"), "findings": result.get("findings") or [],
                   "otherErrors": result.get("otherErrors", 0), "loaded": result.get("loaded")}
            if result.get("screens"):
                row["screens"] = {"taken": len(result["screens"].get("taken") or []),
                                  "passed": len(result["screens"].get("passed") or [])}
            rows.append(row)
    return rows


def screen_rows(root, kind, environ=None):
    """(the kind, its result, each screen's state against the accepted set) for the kind's first mod list."""
    config = load(root)
    run_kind = kind_of(config, kind)
    mods = mods_of(run_kind)[0]
    place = folder_of(root, kind, mods, environ)
    result = last(root, kind, mods, environ)
    try:
        return run_kind, result, game_screens.compare(root, run_kind, place, result, environ), place
    except ScreensError as refused:
        raise GameRunsError(str(refused)) from None


def pictures_report(root, kind, environ=None):
    """(the report, the last result) of a kind that holds test pictures."""
    config = load(root)
    run_kind = kind_of(config, kind)
    if run_kind.get("pictures") is None:
        raise GameRunsError(f"{kind} holds no test pictures")
    result = last(root, kind, mods_of(run_kind)[0], environ)
    out = Report(f"Test pictures of {kind}")
    if not (result or {}).get("pictures"):
        out.section("The run", Bullets([f"It has never run: game-runs take --root REPO --kind {kind} --apply, in the night queue"]))
        return out, result
    for heading, part in game_pictures.sections(result["pictures"], result.get("finished")):
        out.section(heading, part)
    return out, result


def screens_report(run_kind, result, rows):
    states = [r["state"] for r in rows]
    out = Report(f"Screens of {run_kind['name']}: {states.count(game_screens.UNEXPLAINED)} changed with no change to their code, "
                 f"{states.count(game_screens.EXPECTED)} changed with it, {states.count(game_screens.NEW)} new")
    if result is None:
        out.section("Last run", Bullets([f"It has never run: game-runs take --root REPO --kind {run_kind['name']} --apply"]))
    else:
        told = result.get("screens") or {}
        out.section("Last run", Bullets([f"Finished {result.get('finished')}; save {told.get('save') or 'none'}, "
                                         + ("loaded" if told.get("loaded") else "NOT loaded")
                                         + f"; {len(told.get('taken') or [])} taken, {len(told.get('passed') or [])} passed over."]))
    out.section("Screens", Table(["Screen", "State", "Differs", "Alike", "Why", "Flag", "Picture"],
                                 [[r["key"], r["state"], "" if r["difference"] is None else f"{r['difference']:.2%}",
                                   "" if r.get("likeness") is None else f"{r['likeness']:.3f}", r["why"],
                                   (r["flag"] or {}).get("words", "flagged") if r["flag"] else "", r["picture"]] for r in rows]))
    out.section("What this means", Bullets([
        "A screen that changed while its code did not is the one to look at; one whose code changed is expected.",
        "accept makes the last run's pictures the ones compared against; publish puts accepted pictures in the docs and on Picks."]))
    return out


def gate_lines(rows):
    lines = []
    for r in rows:
        for f in r["findings"]:
            lines.append(f"Game run {r['kind']} ({r['mods']}, {r['finished']}): {f['level']} x{f['count']} {f['headline']}"
                         + (f" [{', '.join(f['mods'])}]" if f["mods"] else ""))
    return lines


def _results(root, environ=None):
    """Each kind and mod list's last result, as written: [(its file, the result)]."""
    base = Path(cache_root(environ=environ)) / "game-runs" / Path(root).resolve().name
    return [(path, _read_json(path) or {}) for path in sorted(base.glob(f"*/{RESULT_FILE}"))] if base.is_dir() else []


def _checking_results(root, environ=None):
    """The results that may hold a commit or an upload: none of a run that only measures the game (1.362.0)."""
    return [(path, result) for path, result in _results(root, environ) if not result.get("measures")]


def _accepted(root):
    try:
        return load(root)["accepted"]
    except GameRunsError:
        return {}


VERSION_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+[^\]]*)\]", re.M)


def newest_version(changelog_text):
    """The first version a changelog's headings name (an Unreleased heading has none), or None."""
    found = VERSION_HEADING.search(changelog_text or "")
    return found.group(1) if found else None


def commit_holds(root, paths, read=None, environ=None):
    """
    Why a commit of these repository paths is refused (1.236.0, the owner's choice of 13 Dec 2026): for each mod whose files it
    changes, the last runs that loaded the version its changelog names in the commit and found a problem naming that mod, unless
    the problem is accepted. `read(path)` gives a file as the commit holds it (the staged tree), or None; by default the disk.
    """
    from . import products as products_module
    read = read or (lambda name: (Path(root) / name).read_text(encoding="utf-8-sig") if (Path(root) / name).is_file() else None)
    accepted = _accepted(root)
    owned = {}
    for product in products_module.load_or_none(root) or []:
        if product.folder and not product.merged_into:
            touched = [p for p in paths if products_module.owns(product, p)]
            if touched:
                owned[product.folder] = (product, touched)
    holds = []
    for _, result in _checking_results(root, environ) if owned else []:
        for folder, (product, touched) in owned.items():
            ran = str((result.get("installed") or {}).get(folder, "")).split(" ")[0]
            mine = [f for f in result.get("findings") or [] if folder in (f.get("mods") or [])
                    and (f.get("id"), folder) not in accepted]
            if not ran or not mine:
                continue
            try:
                now = newest_version(read(product.changelog))
            except (OSError, UnicodeDecodeError):
                now = None
            if now != ran:
                continue
            holds.append({"mod": folder, "version": ran, "kind": result.get("kind"), "mods": result.get("mods"),
                          "finished": result.get("finished"), "findings": [{"id": f.get("id"), "headline": f.get("headline", "")}
                                                                           for f in mine], "files": touched[:5]})
    return holds


def release_blockers(root, folder, version, environ=None):
    """Why a Workshop upload of the mod in `folder` at `version` is refused: the findings of each last run that loaded that version
    of it (the owner's card, "a refused release"). A finding that names other mods only does not refuse this one; one that names
    no mod at all, by its files or its assemblies, refuses every mod that run loaded (the owner's choice of 6 Dec 2026)."""
    accepted = _accepted(root)
    blockers = []
    for _, result in _checking_results(root, environ):
        if not str((result.get("installed") or {}).get(folder, "")).startswith(f"{version} "):
            continue
        mine = [f for f in result.get("findings") or [] if (not f.get("mods") or folder in f["mods"])
                and (f.get("id"), folder) not in accepted]
        if mine:
            blockers.append(f"the game run {result.get('kind')} ({result.get('mods')}) of {result.get('finished')} found "
                            f"{len(mine)} problem(s) with {folder} {version} loaded, first: {mine[0]['headline'][:160]}; "
                            "see game-runs list")
    return blockers


def report_rows(rows):
    with_findings = [r for r in rows if r["findings"]]
    out = Report(f"Game runs: {len(with_findings)} with findings, {sum(r['state'] != FRESH for r in rows)} due")
    out.section("Runs", Table(["Run", "Mods", "State", "Last run", "Loaded", "Findings", "Others' errors"],
                              [[r["kind"], r["mods"], f"{r['state']} ({r['why']})", r["finished"] or "", str(r["loaded"] or ""),
                                str(len(r["findings"])), str(r["otherErrors"])] for r in rows]))
    for r in with_findings:
        out.section(f"{r['kind']} with {r['mods']}: findings",
                    Table(["Level", "Times", "Line", "Message", "Mods", "Why"],
                          [[f["level"], str(f["count"]), str(f["line"]), f["headline"], ", ".join(f["mods"]),
                            "; ".join(f["marks"]) or f["why"]] for f in r["findings"]]))
    out.section("What this means", Bullets([
        "A finding never fails a gate; it refuses a Workshop upload of a mod whose installed version the run loaded.",
        "A run due is taken by the night queue (game-runs take --stale --apply), never while the owner plays."]))
    return out


def _parser():
    p = argparse.ArgumentParser(prog="game-runs", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="each run's last result: fresh or due, and what it found")
    s.add_argument("--root", required=True, help="the repository whose config/game-runs.json lists the runs")
    s.add_argument("--gate", action="store_true", help="for an advisory gate step: one line per finding, and exit 1 when there is one")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    t = sub.add_parser("take", help="starts the game for a run and reads its log")
    t.add_argument("--root", required=True, help="the repository whose config/game-runs.json lists the runs")
    t.add_argument("--kind", default="startup", help="the kind of run")
    t.add_argument("--mods", choices=(OURS, ALL), help="our mods alone, or the player's whole list (default: the kind's first)")
    t.add_argument("--stale", action="store_true", help="only the runs of this kind that are due, with ours and with all")
    t.add_argument("--apply", action="store_true", help="start the game; without it, what it would do")
    t.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    t.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    s = sub.add_parser("standard", help="copies one of the player's saves, the newest by default, as the standard the screens run loads")
    s.add_argument("--root", required=True, help="the repository whose config/game-runs.json lists the runs")
    s.add_argument("--save", help="the save's name without its extension (default: the newest)")
    s.add_argument("--apply", action="store_true", help="copy it; without it, which it would copy")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    for name, words in (("screens", "each screen's last picture against the accepted one"),
                        ("accept", "makes the last run's pictures of these screens the accepted ones"),
                        ("flag", "notes that something is wrong with a screen, until it is accepted again"),
                        ("publish", "accepted pictures to their docs paths, and offered on the Picks page for the Workshop")):
        s = sub.add_parser(name, help=words)
        s.add_argument("--root", required=True, help="the repository whose config/game-runs.json lists the runs")
        s.add_argument("--kind", default="screens", help="the kind of run")
        if name in ("accept", "flag"):
            s.add_argument("--screen", action="append", help="a screen's key (accept: may be given more than once)")
        if name == "accept":
            s.add_argument("--all", action="store_true", help="every screen the last run took")
        if name == "flag":
            s.add_argument("--words", default="", help="what is wrong with it")
        if name == "publish":
            s.add_argument("--apply", action="store_true", help="copy and offer; without it, what it would do")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    s = sub.add_parser("pictures", help="the largest picture the game took at the last run, and what each size held in graphics memory")
    s.add_argument("--root", required=True, help="the repository whose config/game-runs.json lists the runs")
    s.add_argument("--kind", default="pictures", help="the kind of run")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _screens_main(args, out, redact, environ):
    def write(report, data):
        out.write((envelope_text("game-runs", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        return EXIT_OK
    try:
        if args.report == "standard":
            config = load(args.root)
            adapter = _adapter(config["game"], environ)[0]
            record = game_screens.choose_standard(args.root, adapter, args.save, args.apply, environ)
            shown = Report("Standard save: " + ("copied" if args.apply else "would be copied"))
            shown.section("Save", Bullets([f"{record['source']}, saved {record['sourceModified']}, {record['size'] / 1e6:.0f} MB."]
                                          + ([] if args.apply else ["**Add --apply to copy it.** The player's save is only read."])))
            return write(shown, {"standard": record})
        run_kind, result, rows, place = screen_rows(args.root, args.kind, environ)
        if args.report == "screens":
            return write(screens_report(run_kind, result, rows), {"kind": args.kind, "result": result, "screens": rows})
        if args.report == "accept":
            if not args.all and not args.screen:
                raise GameRunsError("name the screens with --screen, or give --all")
            done = game_screens.accept(args.root, run_kind, place, None if args.all else args.screen, environ)
            shown = Report(f"Accepted: {len(done)} screen(s)")
            shown.section("Screens", Bullets(done or ["None: the last run took no pictures."]))
            return write(shown, {"accepted": done})
        if args.report == "flag":
            if not args.screen or len(args.screen) != 1:
                raise GameRunsError("name one screen with --screen")
            kept = game_screens.flag(args.root, run_kind, args.screen[0], args.words, environ)
            return write(Report(f"Flagged: {args.screen[0]}"), {"flagged": args.screen[0], "flag": kept})
        done = game_screens.publish(args.root, run_kind, args.apply, environ)
        shown = Report("Published: " + (f"{len(done)} picture(s)" if args.apply else f"{len(done)} would be"))
        shown.section("Pictures", Bullets([f"{key}: {'copied to' if what == 'docs' else 'offered on Picks for'} {path}"
                                           for key, what, path in done] or ["Every accepted picture is already in place."]))
        return write(shown, {"published": [{"key": k, "to": w, "path": p} for k, w, p in done], "applied": bool(args.apply)})
    except ScreensError as refused:
        return _refused(out, args, redact, refused)


def _refused(out, args, redact, refused):
    out.write((envelope_text("game-runs", Report("Refused"), redact, {"ok": False, "refusal": str(refused)})
               if args.json else f"Refused: {refused}") + "\n")
    return EXIT_REFUSED


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        if args.report == "list":
            rows = listing(args.root, environ)
            if args.gate:
                lines = gate_lines(rows)
                out.write("".join(redact(line) + "\n" for line in lines))
                return EXIT_FINDINGS if lines else EXIT_OK
            shown = report_rows(rows)
            out.write((envelope_text("game-runs", shown, redact, {"runs": rows}) if args.json else render_markdown(shown, redact)) + "\n")
            return EXIT_OK
        if args.report in ("standard", "screens", "accept", "flag", "publish"):
            return _screens_main(args, out, redact, environ)
        if args.report == "pictures":
            shown, result = pictures_report(args.root, args.kind, environ)
            data = {"kind": args.kind, "result": result}
            out.write((envelope_text("game-runs", shown, redact, data) if args.json else render_markdown(shown, redact)) + "\n")
            return EXIT_OK
        config = load(args.root)
        kind_of(config, args.kind)
        if args.stale:
            adapter = _adapter(config["game"], environ)[0]
            wanted = [(k, m, why) for k, m, why in due_runs(args.root, config, adapter, environ) if k == args.kind]
        else:
            wanted = [(args.kind, args.mods, "asked for")]
        done = [(why, take(args.root, kind, mods, args.apply, environ)) for kind, mods, why in wanted]
    except GameRunsError as refused:
        return _refused(out, args, redact, refused)
    shown = Report("Game runs: " + ("none due" if not done else ("taken" if args.apply else "would be taken")))
    lines = []
    for why, r in done:
        if args.apply:
            lines.append(f"{r['kind']} with {r['mods']} ({why}): " + ("reached the main menu" if r["reachedMainMenu"] else "did NOT reach the main menu")
                         + f", {len(r['findings'])} finding(s), {r['otherErrors']} other error(s); {r['loaded']} mods loaded."
                         + (f" Screens: {len(r['screens']['taken'])} taken, {len(r['screens']['passed'])} passed over"
                            " (game-runs screens compares them)." if r.get("screens") else "")
                         + (" " + game_pictures.summary(r["pictures"]) if r.get("pictures") else ""))
        else:
            lines.append(f"{r['kind']} with {r['mods']} ({why}): runs {r['program']} " + " ".join(r["arguments"])
                         + (f", loading {r['loads']} mods" if r["loads"] else ", loading the player's whole list")
                         + (", holding " + ", ".join(r["pictures"]) if r.get("pictures") else "") + ".")
        if r.get("leftOut"):
            lines.append("Left out, as they are not in the player's active list: " + ", ".join(r["leftOut"]) + ".")
    if not args.apply and done:
        lines.append("**Add --apply to start the game.** It uses the graphics card: the night queue, or the owner's word.")
    shown.section("Runs", Bullets(lines or ["Every run of this kind is fresh."]))
    data = {"runs": [r for _, r in done]}
    out.write((envelope_text("game-runs", shown, redact, data) if args.json else render_markdown(shown, redact)) + "\n")
    return EXIT_OK      # a finding is in the report and in list --gate; a night step that ran is never "failed" for one


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Did the game start cleanly with our mods, and which runs are due?"},
                        "take": {"effect": RUNS, "when": "--apply",
                                 "note": "starts the game on a data folder of its own in the kit's cache; the player's logs are put back"},
                        "standard": {"effect": WRITES, "when": "--apply", "note": "copies a save into the kit's cache; the save is only read"},
                        "screens": {"question": "Which of our screens look different from the accepted pictures?"},
                        "accept": {"effect": WRITES, "note": "writes the kit's cache only"},
                        "flag": {"effect": WRITES, "note": "writes the kit's cache only"},
                        "pictures": {"question": "What is the largest picture the game takes, and what does each size hold in graphics memory?"},
                        "publish": {"effect": WRITES, "when": "--apply", "note": "copies pictures into the repository's docs and its Picks list"}}}
