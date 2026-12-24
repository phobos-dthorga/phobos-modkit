"""A game's own tools as one file apart from the kit, and the plain kit without them (1.169.0, docs/game-tools.md).

A package is a ZIP: `pack.json` says which game, its version (the kit it was cut from), **the kits it was checked with**, and every file
with its size and SHA-256; `signature` signs `pack.json`, for one that updates by itself. It holds the game's modules under `games/`, as
the kit lays them out, and the compiled tools only they use under `tools/`.

A package and the kit it joins may be of different versions, so nothing is taken on trust: `check` puts them together in a folder of
its own, loads every module, compares what the commands offer with what that kit's own tools offered, and runs the kit's tests of the
game on the pair. Only a kit it passed with is named in `pack.json`, and D'thorga Companion joins it to no other.
"""
from __future__ import annotations

from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from . import game_packages, licence_texts
from .plugins import form, packing, public_list
from .plugins.form import Refused

FORMAT = 1
PACK, SIGNATURE = "pack.json", "signature"
ID, LIST = public_list.GAME_TOOLS_ID, public_list.GAME_TOOLS
BESIDE = ("LICENSE", "THIRD_PARTY_NOTICES.md")      # from the kit's repository: what the package carries of others'
PACKAGE = "phobos_modkit"
NAME = re.compile(r"Dthorga[A-Za-z0-9]{1,40}Tools-\d+\.\d+\.\d+\.zip")
REPO = re.compile(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}")
TAG = re.compile(r"v\d+\.\d+\.\d+")
SECONDS = 20 * 60
LEFT_OUT = "__pycache__"
WHOLE = ("test_bundle", "test_game_tools")      # about the whole kit's own folder, so never run on a pair


@dataclass(frozen=True)
class Made:
    """A package just made, or read back: what its list says, its files, and whether it is signed."""
    pack: dict
    files: dict
    signed: bool = False


def file_name(pack):
    """What its file is called: plain letters, as GitHub keeps them."""
    return f"Dthorga{re.sub('[^A-Za-z0-9]', '', pack['name'])}Tools-{pack['version']}.zip"


def version_of(package):
    """The version of the kit in this package folder."""
    found = re.search(r'^__version__ = "([\d.]+)"', (Path(package) / "__init__.py").read_text(encoding="utf-8"), re.M)
    if not found:
        raise Refused(f"{package} is not the kit's package folder")
    return found[1]


# ---- Cutting the kit in two ----

def _walk(folder):
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file() and LEFT_OUT not in path.parts:
            yield path.relative_to(folder).as_posix(), path


def _goes(package, game):
    """The files of a game's folder that go into its package, by their path in it."""
    stays = set(game_packages.apart(Path(package) / "games")[game]["stays"])
    return {f"games/{game}/{name}": path for name, path in _walk(Path(package) / "games" / game) if name not in stays}


def plain(package, out):
    """The kit's package folder without the tools that come apart, written as `out`; which files were left out."""
    package, out = Path(package), Path(out)
    games = game_packages.apart(package / "games")
    gone = {path for game in games for path in _goes(package, game)}
    for name, path in _walk(package):
        if name not in gone:
            target = out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    return sorted(gone)


def make(package, bundle, game, kits):
    """One game's package from a whole kit and its ready-built tools (`programs bundle`), for the kits named."""
    package, bundle = Path(package), Path(bundle)
    listed = game_packages.apart(package / "games")
    if game not in listed:
        raise Refused(f"{game!r} is not a game whose tools come apart ({', '.join(sorted(listed))})")
    files = {name: path.read_bytes() for name, path in _goes(package, game).items()}
    if f"games/{game}/{game_packages.COMMANDS}" not in files:
        raise Refused(f"this kit came without {listed[game]['name']}'s tools, so no package can be made from it")
    carried = []
    for tool in listed[game]["tools"]:
        held = {f"tools/{name}": path.read_bytes() for name, path in _walk(bundle) if name.split("/")[0].split(".")[0] == tool}
        if not held:
            raise Refused(f"{bundle} has no {tool}; `programs bundle` makes it")
        files |= held
        carried += licence_texts.kept(bundle, tool)
        if not (bundle / licence_texts.KEPT / f"{tool}.json").is_file():
            raise Refused(f"{bundle} has no licence texts for {tool}; `programs bundle` makes them")
    for name in BESIDE:
        source = package.parents[1] / name
        if source.is_file():
            files[name] = source.read_bytes()
    # In the notices, not a file of their own: every Companion since 0.137.0 takes this name, and refuses one it doesn't know.
    texts = licence_texts.as_text(f"What {listed[game]['name']}'s compiled tools carry", licence_texts.once(carried))
    files[BESIDE[1]] = files.get(BESIDE[1], b"") + f"\n## Licence texts\n\n```text\n{texts}```\n".encode("utf-8")
    version = version_of(package)
    pack = {"format": FORMAT, "id": ID + game, "game": game, "name": listed[game]["name"], "version": version,
            "kits": sorted({version, *kits}, key=form.version),
            "files": [{"path": path, "size": len(content), "sha256": form.digest(content)} for path, content in sorted(files.items())]}
    return Made(pack, files)


def written(made, folder, signature=None):
    """Writes a package as its one file; the same content always gives the same bytes."""
    members = [(PACK, (json.dumps(made.pack, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))]
    if signature:
        members.append((SIGNATURE, signature))
    content = packing.archived(members + sorted(made.files.items()))
    if len(content) > form.MAX_ARCHIVE:
        raise Refused(f"it is larger than a package may be ({form.MAX_ARCHIVE // 1024 // 1024} MB)")
    target = Path(folder) / file_name(made.pack)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return target


def read(file):
    """A package's file, held to its own list."""
    content = Path(file).read_bytes()
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            held = {entry.filename: archive.read(entry) for entry in archive.infolist()}
        pack = json.loads(held.pop(PACK))
        signed = held.pop(SIGNATURE, None) is not None
        sound = pack["format"] == FORMAT and pack["id"] == ID + pack["game"] and form.version(pack["version"]) and \
            pack["kits"] and all(map(form.version, pack["kits"]))
        named = {one["path"]: one for one in pack["files"]}
    except (zipfile.BadZipFile, KeyError, ValueError, TypeError) as problem:
        raise Refused(f"{file} is not a game's tools ({problem})") from None
    if not sound:
        raise Refused(f"{file} is not a package of format {FORMAT}")
    if set(named) != set(held) or any(len(held[path]) != one["size"] or form.digest(held[path]) != one["sha256"]
                                      for path, one in named.items()):
        raise Refused(f"{file} does not hold the files its list names")
    return Made(pack, held, signed)


def unpack(made, folder):
    for path, content in made.files.items():
        target = Path(folder) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return Path(folder)


# ---- Whether a package and a kit work together ----

LOAD = """
import importlib, sys
for name in sys.argv[1:]:
    importlib.import_module(name)
"""


def _environ(folders, python):
    return {**os.environ, game_packages.ENV: os.pathsep.join(map(str, folders)), "PYTHONPATH": str(python),
            "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}


def _ran(arguments, place, environ, run):
    return run([sys.executable, *arguments], cwd=str(place), env=environ, capture_output=True, encoding="utf-8",
               errors="replace", timeout=SECONDS)


def offered(place, folders=(), run=subprocess.run):
    """What the kit in `place` says it offers, with these packages in: {command: {report: what it is}}."""
    ran = _ran(["-m", PACKAGE, "manifest", "--json"], place, _environ(folders, place), run)
    if ran.returncode:
        raise Refused("the kit could not say what it offers: " + (ran.stderr or "").strip()[-400:])
    commands = json.loads(ran.stdout)["data"]["commands"]
    return {one["name"]: {"game": one["game"], "reports": {report["name"]: report for report in one["reports"]}} for one in commands}


def missed(before, now, game):
    """What a game's commands offered before and don't now, or no longer the same way, in words: a program that asks would fail."""
    said = []
    for name, command in before.items():
        if command["game"] != game:
            continue
        for label, report in command["reports"].items():
            shown = f"{name} {label or ''}".strip()
            new = now.get(name, {"reports": {}})["reports"].get(label)
            if new is None:
                said.append(f"{shown} is gone")
                continue
            said += [f"{shown} is now {new[key]!r} where it was {report[key]!r} ({key})"
                     for key in ("effect", "surface", "scope", "waits") if new.get(key) != report.get(key)]
            had, has = ({one["name"]: one for one in of["options"]} for of in (report, new))
            said += [f"{shown} no longer takes {option}" for option in had if option not in has]
            said += [f"{shown} now needs {option}" for option, one in has.items()
                     if one["required"] and not had.get(option, {}).get("required")]
    return said


def tests_of(root, game):
    """The kit's test files that a game's tools can fail: those named for it, and those that load its modules."""
    loads = re.compile(rf"games\.{game}\b|games import {game}\b")
    return [path.stem for path in sorted((Path(root) / "tests").glob("test_*.py")) if path.stem not in WHOLE
            and (path.name.startswith(f"test_{game}_") or loads.search(path.read_text(encoding="utf-8")))]


def check(made, package, root=None, run=subprocess.run):
    """Whether a package works with the whole kit at `package`, which is cut first as an installer would carry it. (that kit's version,
    what is wrong, how many test files ran). `root`, the repository the package was made from, gives the tests."""
    package, game = Path(package), made.pack["game"]
    version = version_of(package)
    if game not in game_packages.apart(package / "games"):
        return version, [f"kit {version} does not come apart from {made.pack['name']}'s tools"], 0
    with tempfile.TemporaryDirectory(prefix="game-tools-") as held:
        place = Path(held)
        kit, whole = place / "kit", place / "whole"
        plain(package, kit / PACKAGE)
        shutil.copytree(package, whole / PACKAGE, ignore=shutil.ignore_patterns(LEFT_OUT))
        folder = unpack(made, place / "pack")
        if any(command["game"] == game for command in offered(kit, run=run).values()):
            return version, [f"kit {version} keeps commands of {made.pack['name']}'s when it is cut"], 0
        modules = [f"{PACKAGE}." + path[:-3].replace("/", ".") for path in made.files if path.startswith("games/") and path.endswith(".py")]
        loaded = _ran(["-c", LOAD, *modules], kit, _environ([folder], kit), run)
        if loaded.returncode:
            return version, ["a module can't be loaded: " + (loaded.stderr or "").strip().splitlines()[-1]], 0
        wrong = missed(offered(whole, run=run), offered(kit, [folder], run), game)
        if wrong or root is None:
            return version, wrong, 0
        named = tests_of(root, game)
        beside = place / "repository"
        for part in ("tests", "fixtures", "config", "dotnet", "docs"):
            shutil.copytree(Path(root) / part, beside / part, ignore=shutil.ignore_patterns(LEFT_OUT))
        shutil.copytree(kit, beside / "python")
        tried = _ran(["-m", "unittest", "discover", "-s", "tests", *(one for name in named for one in ("-k", f"{name}."))], beside,
                     _environ([folder], beside / "python"), run)
        if tried.returncode:
            failed = [line for line in (tried.stderr or "").splitlines() if line.startswith(("ERROR:", "FAIL:"))]
            return version, [f"its tests fail: {line}" for line in failed[:20]] or ["its tests did not run"], len(named)
        return version, [], len(named)


# ---- Signing, and the public list ----

def sign(file, key, signer=None, run=subprocess.run):
    """The package's file, signed, in place of itself. Tauri's own signer asks for the key's password."""
    made = read(file)
    content = (json.dumps(made.pack, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return written(made, Path(file).parent, packing.signed(content, key, signer, run))


def publish(file, folder):
    """Puts a signed package on a public list's folder. An older one goes when the new one serves every kit it did."""
    made = read(file)
    if not made.signed:
        raise Refused("it is not signed, and the public list holds only what is signed")
    content, held = Path(file).read_bytes(), public_list._kept(folder)
    entry = {key: made.pack[key] for key in ("game", "name", "version", "kits")}
    entry |= {"file": f"{public_list.FILES}/{file_name(made.pack)}", "bytes": len(content), "sha256": form.digest(content)}
    keeps = []
    for one in held.get(LIST, []):
        same = one["game"] == entry["game"]
        if same and form.version(one["version"]) >= form.version(entry["version"]) and one["sha256"] != entry["sha256"]:
            raise Refused(f"the list has {one['version']} already; changed tools need a newer version")
        if not same or not set(one["kits"]) <= set(entry["kits"]):
            keeps.append(one)
        elif one["file"] != entry["file"]:
            (Path(folder) / one["file"]).unlink(missing_ok=True)
    held[LIST] = sorted([*keeps, entry], key=lambda one: (one["game"], form.version(one["version"])))
    (Path(folder) / public_list.FILES).mkdir(parents=True, exist_ok=True)
    (Path(folder) / entry["file"]).write_bytes(content)
    return entry, public_list._write(folder, held)


# ---- Fetching one ----

def _sound(file, size, digest):
    return isinstance(file, str) and NAME.fullmatch(file) and isinstance(size, int) and 0 < size <= form.MAX_ARCHIVE \
        and isinstance(digest, str) and form.HASH.fullmatch(digest)


def from_release(reader, repo, tag, file, size, digest, cache):
    """The package a release of the Companion came with, held to the size and hash that Companion knows."""
    if not (REPO.fullmatch(repo or "") and TAG.fullmatch(tag or "") and _sound(file, size, digest)):
        raise Refused("that is not a release's file of a game's tools")
    return public_list.brought(reader, f"https://github.com/{repo}/releases/download/{tag}/{file}", size, digest,
                               Path(cache) / f"{digest}.zip", f"{file} is not the file this Companion was made with")


def from_list(reader, where, game, version, cache):
    """A newer package the public list names, held to the size and hash it gives."""
    held, _ = public_list.read(reader, where)
    lines = held.get(LIST) if isinstance(held.get(LIST), list) else []
    entry = next((one for one in lines if isinstance(one, dict) and one.get("game") == game and one.get("version") == version), None)
    if not entry:
        raise Refused(f"the list doesn't name {game}'s tools {version}")
    file = str(entry.get("file") or "")
    size, digest = entry.get("bytes"), entry.get("sha256")
    if not file.startswith(f"{public_list.FILES}/") or not _sound(file[len(public_list.FILES) + 1:], size, digest):
        raise Refused(f"the list's line for {game}'s tools can't be used")
    repo, path = public_list.source(where)
    return public_list.brought(reader, f"https://raw.githubusercontent.com/{repo}/HEAD/{path}/{file}", size, digest,
                               Path(cache) / f"{digest}.zip",
                               f"{file} is not the file the list names (the list may be changing just now; try again in a few minutes)")


def installer(out, bundle=None, package=None, run=subprocess.run):
    """Everything D'thorga Companion's installer carries of the kit, and what it leaves for people to fetch: `kit/`, `tools/`,
    and `packages/` with each game's file and `game-tools.json`, which says what each must be."""
    package = Path(package) if package else game_packages.GAMES.parent
    out = Path(out)
    if game_packages.missing(package / "games"):
        raise Refused("this kit came without some game's tools, so it can't be cut")
    bundle = Path(bundle) if bundle else None
    if bundle is None:
        from . import programs
        bundle = out / "tools"
        programs.bundle(bundle)
    version, games = version_of(package), game_packages.apart(package / "games")
    packages = []
    for game in games:
        made = make(package, bundle, game, [])
        _, wrong, _ = check(made, package, run=run)
        if wrong:
            raise Refused(f"{made.pack['name']}'s tools don't work apart from the kit: {wrong[0]}")
        file = written(made, out / "packages")
        content = file.read_bytes()
        packages.append({key: made.pack[key] for key in ("game", "name", "version")}
                        | {"file": file.name, "bytes": len(content), "sha256": form.digest(content)})
    gone = plain(package, out / "kit" / PACKAGE)
    apart = {tool for one in games.values() for tool in one["tools"]}
    for name, path in _walk(bundle) if bundle != out / "tools" else []:
        (out / "tools" / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, out / "tools" / name)
    for place in list((out / "tools").iterdir()):
        if place.name.split(".")[0] in apart:
            shutil.rmtree(place) if place.is_dir() else place.unlink()
        elif place.name == "bundle.json":
            place.unlink()      # it lists the tools just taken out as well
    for tool in apart:
        (out / "tools" / licence_texts.KEPT / f"{tool}.json").unlink(missing_ok=True)
    said = {"version": 1, "kit": version, "packages": packages}
    (out / "packages" / "game-tools.json").write_text(json.dumps(said, indent=2) + "\n", encoding="utf-8", newline="\n")
    return said, gone

