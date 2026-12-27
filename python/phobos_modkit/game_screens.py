"""game-runs' screens (1.197.0; GR3 and GR4, the owner's go of 6 Dec 2026): the game opens each screen on a copy of the player's save
and saves a picture of it; the tools compare each with the last one the owner accepted, and put accepted pictures where they are shown.

A kind of run with `"save": true` loads the **standard save**, a copy of one of the player's saves kept in the kit's cache beside the
runs (the owner's card: "a copy of one of my saves, ... until it becomes too outdated"; `game-runs standard` makes it, by default from
the newest save). Before the run it is copied into the run's own data folder under the adapter's name for it, so the player's saves
are never opened by the game, and an autosave lands in the run's folder. Its `screens` list what to open, one line each:

    {"key": "radio-mail", "select": "PhobosRadio_Station*", "open": "Phobos.Radio.UI.Window_RadioMail:Open",
     "code": ["src/PhobosRadio/UI/Window_RadioMail*.cs"], "docs": "docs/player-guide/images/screens/radio-mail.png",
     "workshop": "assets/workshop/radio-mail.png"}

`select`, `tab`, `mainTab`, `open`, and (1.347.0) `thing` with its `stage` are passed to the game in the run's `request.txt` (what each means is the game's own: in
phobos-rimworld, D'thorga Framework's `GameRunRule.ReadRequest`); the rest are the tools'. **Compared with the accepted set at a small
tolerance** (the owner's card 5): `tolerance` is the share of pixels that may differ (default 0.5%), each by more than `threshold` in
a colour (default 24 of 255), so font smoothing and a blinking caret pass. **Where scikit-image is installed, its SSIM decides instead**
(1.207.0; the owner's card of 6 Dec 2026, "SSIM for screen checks", and their go of 7 Dec): a screen is the same while `png.likeness`
is at least `likeness` (default 0.99). It forgives smoothing and brightness that the pixel count calls 9% changed, and catches a
panel gone that the pixel count passes at 0.35% (`png.likeness` gives the measurements). The share of pixels is still shown. A screen that changed while its `code` changed since it
was accepted is **expected**; one whose code did not change is **unexplained**, the one to look at. Accept and Flag are the owner's
(the Companion's Game runs page, or `accept` and `flag` here).

**Accepted pictures go where they are shown** (the owner's card 7): `publish` copies each accepted picture to its `docs` path in the
repository when it differs (committed by the caller, through the gate), and offers it on the Picks page for its `workshop` path,
never replacing a Workshop picture by itself.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess

from . import game_trips
from .paths import cache_root
from .png import PngError, files_differ, likeness

REQUEST_FILE = "request.txt"
SCREENS_FILE = "screens.json"
STANDARD_FILE = "standard.json"
ACCEPTED_FILE = "accepted.json"
PICTURES = "pictures"
TOLERANCE = 0.005
THRESHOLD = 24
LIKENESS = 0.99
KEY = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
GAME_FIELDS = ("select", "tab", "mainTab", "open", "thing", "stage")
NEW, SAME, EXPECTED, UNEXPLAINED, PASSED, NOT_TAKEN = "new", "same", "changed, code changed", "changed, code did not", "passed over", "not taken"


class ScreensError(ValueError):
    """A request this refuses, with the reason in words."""


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _read_json(path):
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def base(root, environ=None):
    return Path(cache_root(environ=environ)) / "game-runs" / Path(root).resolve().name


def _field(screen, name):
    """What the game is passed for a field: "" for one the screen does not give; a stage of 0 is given."""
    value = screen.get(name)
    return "" if value is None else str(value)


def screens_of(run_kind):
    """A kind's screens, checked: each a dict with a unique key of small letters, digits and dashes, and something to open."""
    found, seen = [], set()
    for screen in run_kind.get("screens") or []:
        key = screen.get("key") if isinstance(screen, dict) else None
        if not isinstance(key, str) or not KEY.match(key) or key in seen:
            raise ScreensError(f"each screen of {run_kind.get('name')} needs a unique key of small letters, digits and dashes: {screen}")
        if not any(isinstance(screen.get(f), str) and screen[f] for f in ("tab", "mainTab", "open", "thing")):
            raise ScreensError(f"the screen {key} names no tab, mainTab, open or thing")
        if "stage" in screen and (type(screen["stage"]) is not int or screen["stage"] < 0 or not screen.get("thing")):
            raise ScreensError(f"the screen {key}'s stage is a whole number of finished stages of its thing")
        for field in GAME_FIELDS:
            if any(c in _field(screen, field) for c in "\t\r\n"):
                raise ScreensError(f"the screen {key}'s {field} holds a tab or a line break")
        seen.add(key)
        found.append(screen)
    return found


# -------------------------------------------------- the standard save

def standard_folder(root, environ=None):
    return base(root, environ) / "standard"


def standard(root, environ=None):
    """The standard save's record ({source, sourceModified, copied, size, file}), or None when none was made."""
    found = _read_json(standard_folder(root, environ) / STANDARD_FILE)
    if found and Path(found.get("file") or "").is_file():
        return found
    return None


def choose_standard(root, adapter, save=None, apply=False, environ=None, now=None):
    """Makes a copy of the player's save `save` (its name without the extension; the newest when None) the standard. Without apply,
    says which it would copy. The player's save is only read."""
    if not hasattr(adapter, "saves"):
        raise ScreensError(f"the tools cannot read {adapter.name}'s saves yet: its adapter has no saves")
    saves = list(adapter.saves())
    if not saves:
        raise ScreensError(f"{adapter.name} has no saves to copy")
    if save is None:
        source = saves[0]
    else:
        source = next((s for s in saves if s.stem.lower() == str(save).lower()), None)
        if source is None:
            raise ScreensError(f"no save is named {save}; the newest are " + ", ".join(s.stem for s in saves[:5]))
    stat = source.stat()
    record = {"source": source.stem, "sourceModified": datetime.fromtimestamp(stat.st_mtime, timezone.utc).replace(microsecond=0).isoformat(),
              "size": stat.st_size, "gameBuild": adapter.game_build() if hasattr(adapter, "game_build") else "", "applied": bool(apply)}
    if not apply:
        return record
    folder = standard_folder(root, environ)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("standard" + source.suffix)
    partial = target.with_name(target.name + ".partial")
    shutil.copyfile(source, partial)
    partial.replace(target)
    record |= {"copied": (now or _now()).isoformat(), "file": str(target)}
    _write_json(folder / STANDARD_FILE, record)
    return record


# -------------------------------------------------- before and after a run

def request_text(save_name, screens, trips=()):
    """The run's request: its save, its screens, and (1.274.0) its round trips' lines (game_trips.request_lines)."""
    lines = ["# What the tools ask of this run (phobos-modkit's game-runs screens); the game reads it, fields apart by tabs."]
    if save_name:
        lines.append(f"save\t{save_name}")
    for screen in screens:
        fields = [f"{f}={_field(screen, f)}" for f in GAME_FIELDS if _field(screen, f)]
        lines.append("\t".join(["screen", screen["key"], *fields]))
    lines.extend(trips)
    return "\n".join(lines) + "\n"


def prepare(root, run_kind, adapter, data, written, environ=None):
    """Puts the standard save in the run's data folder and writes the run's request; clears the last run's pictures. Returns what
    the run will load."""
    save_name = ""
    if run_kind.get("save"):
        found = standard(root, environ)
        if found is None:
            raise ScreensError("there is no standard save yet: game-runs standard --root REPO --apply copies the newest")
        if not hasattr(adapter, "place_run_save"):
            raise ScreensError(f"the tools cannot load a save in {adapter.name} yet: its adapter has no place_run_save")
        save_name = adapter.place_run_save(data, Path(found["file"]))
    written = Path(written)
    written.mkdir(parents=True, exist_ok=True)
    for old in [*written.glob("*.png"), written / SCREENS_FILE]:
        old.unlink(missing_ok=True)
    try:
        trips = game_trips.request_lines(game_trips.trips_of(run_kind))
    except game_trips.TripsConfigError as refused:
        raise ScreensError(str(refused)) from None
    game_trips.clear(written)
    (written / REQUEST_FILE).write_text(request_text(save_name, screens_of(run_kind), trips), encoding="utf-8", newline="\n")
    return save_name


def collect(place, written):
    """What the game took and passed over, with its pictures moved to the run's pictures folder."""
    told = _read_json(Path(written) / SCREENS_FILE)
    pictures = Path(place) / PICTURES
    if pictures.is_dir():
        shutil.rmtree(pictures)
    pictures.mkdir(parents=True, exist_ok=True)
    if told is None:
        return {"told": False, "loaded": False, "taken": [], "passed": []}
    taken = []
    for key in told.get("taken") or []:
        source = Path(written) / f"{key}.png"
        if KEY.match(str(key)) and source.is_file():
            shutil.copyfile(source, pictures / source.name)
            taken.append(key)
    passed = [{"key": str(p.get("key")), "why": str(p.get("why"))} for p in told.get("passed") or [] if isinstance(p, dict)]
    return {"told": True, "save": told.get("save"), "loaded": bool(told.get("loaded")), "taken": taken, "passed": passed}


# -------------------------------------------------- the accepted set, and how each screen compares

def accepted_folder(root, kind, environ=None):
    return base(root, environ) / "accepted" / kind


def accepted(root, kind, environ=None):
    found = _read_json(accepted_folder(root, kind, environ) / ACCEPTED_FILE) or {}
    return {"screens": found.get("screens") if isinstance(found.get("screens"), dict) else {},
            "flags": found.get("flags") if isinstance(found.get("flags"), dict) else {}}


def _head(root):
    try:
        done = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    except OSError:
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def code_changed(root, commit, patterns):
    """Whether any file matching `patterns` changed since `commit`, committed or not; None when it cannot be told."""
    if not commit or not patterns:
        return None
    try:
        done = subprocess.run(["git", "-C", str(root), "diff", "--name-only", commit, "--", *[f":(glob){p}" for p in patterns]],
                              capture_output=True, text=True, check=False)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    return bool(done.stdout.strip())


def compare(root, run_kind, place, result=None, environ=None):
    """Each screen's state against the accepted set: NEW, SAME, EXPECTED, UNEXPLAINED, PASSED or NOT_TAKEN, with the share of
    pixels that differ, both pictures and any flag."""
    kind = run_kind["name"]
    tolerance = float(run_kind.get("tolerance") or TOLERANCE)
    threshold = int(run_kind.get("threshold") or THRESHOLD)
    bar = float(run_kind.get("likeness") or LIKENESS)
    kept = accepted(root, kind, environ)
    screens = (result or {}).get("screens") or {}
    passed = {p["key"]: p["why"] for p in screens.get("passed") or []}
    rows = []
    for screen in screens_of(run_kind):
        key = screen["key"]
        picture = Path(place) / PICTURES / f"{key}.png"
        before = accepted_folder(root, kind, environ) / f"{key}.png"
        record = kept["screens"].get(key) or {}
        row = {"key": key, "picture": str(picture) if picture.is_file() else "", "accepted": str(before) if before.is_file() else "",
               "acceptedAt": record.get("accepted"), "difference": None, "likeness": None, "codeChanged": None, "why": "",
               "flag": kept["flags"].get(key), "docs": screen.get("docs") or "", "workshop": screen.get("workshop") or ""}
        if not picture.is_file():
            row["state"] = PASSED if key in passed else NOT_TAKEN
            row["why"] = passed.get(key, "the last run took no picture of it")
        elif not before.is_file():
            row["state"] = NEW
        else:
            try:
                row["difference"] = round(files_differ(before, picture, threshold), 5)
                alike = likeness(before, picture)
                row["likeness"] = None if alike is None else round(alike, 4)
            except PngError as refused:
                row["difference"], row["why"] = 1.0, str(refused)
            if row["likeness"] is not None:
                same = row["likeness"] >= bar
                if same and row["difference"] > tolerance:
                    row["why"] = (f"{row['difference']:.1%} of its pixels differ, but its shapes are alike (SSIM {row['likeness']:.3f}): "
                                  "smoothing or brightness")
                elif not same and row["difference"] <= tolerance:
                    row["why"] = (f"only {row['difference']:.2%} of its pixels differ, but its shapes do not match "
                                  f"(SSIM {row['likeness']:.3f}, under {bar}): something small was added, moved or taken away")
            else:
                same = row["difference"] <= tolerance
            if same:
                row["state"] = SAME
            else:
                row["codeChanged"] = code_changed(root, record.get("commit"), screen.get("code") or [])
                row["state"] = EXPECTED if row["codeChanged"] else UNEXPLAINED
        rows.append(row)
    return rows


def accept(root, run_kind, place, keys=None, environ=None, now=None):
    """Makes the run's pictures of `keys` (every one taken when None) the accepted ones, at the repository's commit now, and clears
    their flags. Returns the keys accepted."""
    kind = run_kind["name"]
    known = {s["key"] for s in screens_of(run_kind)}
    wanted = sorted(known) if keys is None else list(keys)
    unknown = [k for k in wanted if k not in known]
    if unknown:
        raise ScreensError(f"{kind} has no screen named {', '.join(unknown)}")
    folder = accepted_folder(root, kind, environ)
    folder.mkdir(parents=True, exist_ok=True)
    kept = accepted(root, kind, environ)
    commit, done = _head(root), []
    for key in wanted:
        picture = Path(place) / PICTURES / f"{key}.png"
        if not picture.is_file():
            if keys is not None:
                raise ScreensError(f"the last {kind} run took no picture of {key}")
            continue
        shutil.copyfile(picture, folder / picture.name)
        kept["screens"][key] = {"accepted": (now or _now()).isoformat(), "commit": commit}
        kept["flags"].pop(key, None)
        done.append(key)
    _write_json(folder / ACCEPTED_FILE, kept)
    return done


def flag(root, run_kind, key, words="", environ=None, now=None):
    """Notes that the owner looked at `key` and something is wrong with it: kept until it is accepted again."""
    kind = run_kind["name"]
    if key not in {s["key"] for s in screens_of(run_kind)}:
        raise ScreensError(f"{kind} has no screen named {key}")
    kept = accepted(root, kind, environ)
    kept["flags"][key] = {"flagged": (now or _now()).isoformat(), "words": str(words or "")[:400]}
    _write_json(accepted_folder(root, kind, environ) / ACCEPTED_FILE, kept)
    return kept["flags"][key]


# -------------------------------------------------- GR4: accepted pictures where they are shown

def publish(root, run_kind, apply=False, environ=None, now=None):
    """[(key, what, path)]: each accepted picture copied to its `docs` path when it differs, and offered on the Picks page for its
    `workshop` path when it differs. Without apply, what it would do. Flagged screens are left alone."""
    from . import picks
    kind = run_kind["name"]
    kept = accepted(root, kind, environ)
    done = []
    for screen in screens_of(run_kind):
        key = screen["key"]
        picture = accepted_folder(root, kind, environ) / f"{key}.png"
        if not picture.is_file() or key in kept["flags"]:
            continue
        if screen.get("docs"):
            target = Path(root) / screen["docs"]
            if not target.is_file() or target.read_bytes() != picture.read_bytes():
                done.append((key, "docs", screen["docs"]))
                if apply:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(picture, target)
        if screen.get("workshop"):
            target = Path(root) / screen["workshop"]
            if not target.is_file() or target.read_bytes() != picture.read_bytes():
                done.append((key, "picks", screen["workshop"]))
                if apply:
                    picks.offer(root, {"id": f"screen-{key}", "title": f"Workshop picture: {screen.get('title') or key}",
                                       "kind": "picture", "slot": screen["workshop"], "inUse": screen["workshop"],
                                       "tries": [{"id": "accepted", "label": "As the game drew it",
                                                  "path": str(picture), "note": "Accepted on the Game runs page"}],
                                       "context": "The game's own picture of this screen, from the screens run.",
                                       "from": "config/game-runs.json"}, now=now)
    return done
