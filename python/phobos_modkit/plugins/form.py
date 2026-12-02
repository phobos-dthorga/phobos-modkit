"""What a plugin may hold and say: plugin format 1, for its author to check before anyone looks at the file.

D'thorga Companion is the authority (phobos-companion, `src-tauri/core/src/plugin_file.rs`): it reads a file
strictly and refuses it in words. These are the same rules in the author's hands, and `fixtures/plugins/manifests.json` holds both
to the same verdicts: the Companion's own tests read that file too, so a rule changed on one side alone fails there.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re

FORMAT = 1
MANIFEST, SIGNATURE = "plugin.json", "signature"
# An author House D'thorga vouches for: who they are and their key, signed with ours, and the plugin signed with theirs.
AUTHOR, AUTHOR_SIGNATURE = "author.json", "author.signature"
EXTENSION = ".dthorgaplugin"
FOLDERS = ("themes", "guide", "tools", "pages")
READ_BY_PEOPLE = ("README.md", "LICENSE", "CHANGELOG.md")
PAGE_KINDS = {"html", "js", "mjs", "css", "json", "txt", "svg", "png", "jpg", "jpeg", "webp", "gif", "woff2", "ogg", "mp3", "wav",
              "md", "csv"}
DOOR_FILES = ("companion.js", "companion.css")      # the Companion serves these to every page itself

MAX_ARCHIVE, MAX_EXPANDED, MAX_FILE = 32 * 1024 * 1024, 64 * 1024 * 1024, 16 * 1024 * 1024
MAX_MANIFEST, MAX_GUIDE = 256 * 1024, 64 * 1024
MAX_FILES, MAX_PATH, MAX_PARTS = 512, 240, 8
MAX_ID, MAX_NAME, MAX_LINE, MAX_TITLE = 80, 64, 200, 32
MAX_COMMANDS = MAX_REPORTS = 32
MAX_ASKED, MAX_PAGES = 16, 8

FIELDS = {"format", "id", "name", "author", "version", "summary", "companion", "asks", "commands", "pages", "files"}
NEEDED = ("format", "id", "name", "author", "version", "summary", "companion")
REPORT_FIELDS = {"name", "effect", "question", "surface", "waits", "scope", "top"}
DEVICES = {"con", "prn", "aux", "nul", *(f"{port}{n}" for port in ("com", "lpt") for n in range(1, 10))}
PART = re.compile(r"(?!\.)[A-Za-z0-9._-]{1,80}(?<!\.)")
WORD = re.compile(r"[a-z][a-z0-9-]{0,47}")
GAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
COUNT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,119}")
NUMBER = re.compile(r"(?:0|[1-9][0-9]{0,5})")
HASH = re.compile(r"[0-9a-f]{64}")
ADDRESS = re.compile(r"(?=.{1,100}$)[a-z0-9-]+(?:\.[a-z0-9-]+)+")
HIDDEN = re.compile("[\x00-\x1f\x7f-\x9f​-‏ -‮⁠-⁩﻿]")


class Refused(Exception):
    """What is wrong, in words that finish "it can't be used: ..."."""


def digest(content):
    return hashlib.sha256(content).hexdigest()


# ---- Small checks ----

def _device(part):
    return part.split(".", 1)[0].lower() in DEVICES


def plain_path(path):
    parts = path.split("/") if isinstance(path, str) else [""]
    return len(path or "") <= MAX_PATH and len(parts) <= MAX_PARTS and \
        all(PART.fullmatch(part) and not _device(part) for part in parts)


def line(text, longest=MAX_LINE):
    """One line a person reads: no breaks, and nothing that hides or turns the text round."""
    return isinstance(text, str) and bool(text.strip()) and len(text) <= longest and not HIDDEN.search(text)


def word(text):
    return isinstance(text, str) and bool(WORD.fullmatch(text))


def valid_id(text):
    parts = text.split(".") if isinstance(text, str) else []
    return 3 <= len(parts) <= 6 and len(text) <= MAX_ID and all(map(word, parts)) and not _device(text)


def version(text):
    """A version as three numbers to compare, or None."""
    parts = text.split(".") if isinstance(text, str) else []
    return tuple(int(part) for part in parts) if len(parts) == 3 and all(map(NUMBER.fullmatch, parts)) else None


def _only(value, fields, what):
    if not isinstance(value, dict):
        raise Refused(f"{what} is not an object")
    unknown = sorted(set(value) - set(fields))
    if unknown:
        raise Refused(f"{what} has {', '.join(unknown)}, which this version of the format does not know")
    return value


def _list(value, what, longest):
    if not isinstance(value, list) or len(value) > longest:
        raise Refused(f"{what} must be a list of at most {longest}")
    return value


# ---- plugin.json ----

def check(manifest):
    """Raises Refused with the first thing wrong in a whole plugin.json, its list of files included."""
    _only(manifest, FIELDS, MANIFEST)
    missing = [field for field in (*NEEDED, "files") if field not in manifest]
    if missing:
        raise Refused(f"its {MANIFEST} doesn't say its {', '.join(missing)}")
    if manifest["format"] != FORMAT or isinstance(manifest["format"], bool):
        raise Refused(f"it is made for plugin format {manifest['format']}, and this reads format {FORMAT}")
    if not valid_id(manifest["id"]):
        raise Refused(f"its id {manifest['id']!r} is not one a plugin may have, such as org.example.name")
    if not version(manifest["version"]):
        raise Refused(f"its version {manifest['version']!r} is not three numbers, such as 1.0.0")
    fits = _only(manifest["companion"], {"from", "before"}, "companion")
    if not version(fits.get("from")) or (fits.get("before") is not None and not version(fits["before"])):
        raise Refused("the Companion versions it fits are not three numbers each")
    for field, longest in (("name", MAX_NAME), ("author", MAX_NAME), ("summary", MAX_LINE)):
        if not line(manifest[field], longest):
            raise Refused(f"its {field} must be one plain line of up to {longest} characters")
    _check_files(manifest["files"])
    paths = {file["path"] for file in manifest["files"]}
    asks = manifest.get("asks", {})
    _check_asks(asks)
    _check_pages(manifest.get("pages", []), paths)
    _check_commands(manifest.get("commands", []), paths, bool(asks.get("online")))


def placed(path):
    """Whether a file has a place in a plugin."""
    folder, _, own = path.partition("/")
    alone = "/" not in own
    return (path in READ_BY_PEOPLE or (folder == "themes" and alone and own.endswith(".json"))
            or (folder == "guide" and alone and own.endswith(".md")) or (folder == "tools" and bool(own))
            or (folder == "pages" and "." in own and own.rsplit(".", 1)[1] in PAGE_KINDS and own not in DOOR_FILES))


def _check_files(files):
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise Refused(f"it lists no files, or more than {MAX_FILES}")
    seen = set()
    for file in files:
        _only(file, {"path", "size", "sha256"}, "a listed file")
        path = file.get("path")
        if not plain_path(path):
            raise Refused(f"it holds a file named {path!r}: names are plain letters, digits, dots, dashes and underscores")
        if path.lower() in seen:
            raise Refused(f"it lists {path} twice")
        seen.add(path.lower())
        if not placed(path):
            raise Refused(f"it lists {path}, which has no place in a plugin")
        if not isinstance(file.get("size"), int) or isinstance(file["size"], bool) or file["size"] < 0 or \
                not isinstance(file.get("sha256"), str) or not HASH.fullmatch(file["sha256"]):
            raise Refused(f"its size or check number for {path} is not one")


def _check_asks(asks):
    _only(asks, {"games", "repositories", "folder", "online", "programs"}, "asks")
    for field in ("games", "repositories", "folder"):
        if not isinstance(asks.get(field, False), bool):
            raise Refused(f"asks.{field} is true or left out")
    for field, valid, what in (("online", lambda name: bool(ADDRESS.fullmatch(name)), "an address to go online to, such as api.example.org"),
                               ("programs", lambda name: plain_path(name) and "/" not in name, "a program to run")):
        seen = set()
        for asked in _list(asks.get(field, []), f"asks.{field}", MAX_ASKED):
            _only(asked, {"name", "why"}, f"one of asks.{field}")
            name = asked.get("name")
            if not isinstance(name, str) or not valid(name) or name in seen:
                raise Refused(f"{name!r} is not {what}, or is asked for twice")
            seen.add(name)
            if not line(asked.get("why")):
                raise Refused(f"it doesn't say why it asks for {name}")


def _check_pages(pages, paths):
    _list(pages, "pages", MAX_PAGES)
    if not pages and any(path.startswith("pages/") for path in paths):
        raise Refused("it holds files for pages, and names no page")
    seen = set()
    for page in pages:
        _only(page, {"name", "title", "file", "game"}, "a page")
        name = page.get("name")
        if not word(name) or name in seen:
            raise Refused(f"its page {name!r} has a name it may not, or one used twice")
        seen.add(name)
        if not line(page.get("title"), MAX_TITLE):
            raise Refused(f"its page {name} needs a title of one plain line, up to {MAX_TITLE} characters")
        file = page.get("file")
        if not isinstance(file, str) or not file.startswith("pages/") or not file.endswith(".html") or file not in paths:
            raise Refused(f"its page {name} names no HTML file of its own in pages/")
        _check_game(page.get("game"), f"its page {name}")


def _check_game(game, what):
    if game is not None and not (isinstance(game, str) and GAME.fullmatch(game)):
        raise Refused(f"{what} is for a game with no id there can be")


def _check_commands(commands, paths, online):
    seen = set()
    for command in _list(commands, "commands", MAX_COMMANDS):
        _only(command, {"name", "summary", "program", "game", "reports"}, "a command")
        name = command.get("name")
        if not word(name) or name in seen:
            raise Refused(f"its command {name!r} has a name it may not, or one used twice")
        seen.add(name)
        if not line(command.get("summary")):
            raise Refused(f"its command {name} doesn't say what it does")
        program = command.get("program")
        if not isinstance(program, str) or not program.startswith("tools/") or not program.endswith(".py") or program not in paths:
            raise Refused(f"its command {name} names no Python file of its own in tools/")
        _check_game(command.get("game"), f"its command {name}")
        reports = command.get("reports")
        if not isinstance(reports, list) or not 1 <= len(reports) <= MAX_REPORTS:
            raise Refused(f"its command {name} has no reports, or more than {MAX_REPORTS}")
        named = set()
        for report in reports:
            _check_report(name, command.get("game"), _only(report, REPORT_FIELDS, f"a report of {name}"), online)
            if report.get("name") in named:
                raise Refused(f"its command {name} names a report twice")
            named.add(report.get("name"))


def _check_report(command, game, report, online):
    name = f"{command} {report.get('name') or ''}".strip()
    if any(report.get(field) is not None and not word(report[field]) for field in ("name", "surface")):
        raise Refused(f"its report {name} has a name or a surface it may not")
    waits = report.get("waits")
    if waits is not None and not (isinstance(waits, str) and COUNT.fullmatch(waits)):
        raise Refused(f"its report {name} names a count it may not")
    effect = report.get("effect")
    if effect not in ("reads", "reads-online"):
        raise Refused(f"its report {name} is {effect!r}; a plugin's tools may only read (reads, or reads-online)")
    if effect == "reads-online" and not online:
        raise Refused(f"its report {name} goes online, and it asks for no address")
    if report.get("question") is not None and not line(report["question"]):
        raise Refused(f"its report {name} asks no plain question")
    if not isinstance(report.get("top", False), bool):
        raise Refused(f"its report {name}: top is true or left out")
    if game is None and report.get("scope") != "machine":
        raise Refused(f"its report {name} is for no game, so it must read this PC as a whole (\"scope\": \"machine\")")
    if game is not None and report.get("scope") is not None:
        raise Refused(f"its report {name} is for one game and for the whole PC, and can't be both")


# ---- What a check can only advise ----

INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc\s*=)", re.IGNORECASE)
INLINE_HANDLER = re.compile(r"<[a-z][^>]*\son[a-z]+\s*=", re.IGNORECASE)
ELSEWHERE = re.compile(r"""(?:src|href)\s*=\s*["'](?:https?:)?//|@import\s+url\(\s*["']?https?:|fetch\(\s*["']https?:""", re.IGNORECASE)


def advice(manifest, files):
    """What will not stop the plugin, but will not work or not be nice: {path: content} as packed."""
    found = []
    for path, content in sorted(files.items()):
        kind = path.rsplit(".", 1)[-1]
        if not path.startswith("pages/") or kind not in ("html", "js", "mjs", "css"):
            continue
        text = content.decode("utf-8", errors="replace")
        if kind == "html" and (INLINE_SCRIPT.search(text) or INLINE_HANDLER.search(text)):
            found.append(f"{path} has a script written in it. A page's scripts must be in files of their own, or they don't run.")
        if ELSEWHERE.search(text):
            found.append(f"{path} loads something from the internet. A page can't; ask a tool with a reads-online report.")
        if kind == "html" and "companion.js" not in text:
            found.append(f"{path} doesn't load companion.js, so it can't ask the Companion for anything or follow the theme.")
    for path, content in sorted(files.items()):
        if path.startswith("guide/"):
            found.extend(_guide_advice(path, content))
    if "LICENSE" not in files:
        found.append("There is no LICENSE file, so nobody may copy or change it.")
    if not manifest.get("commands") and not manifest.get("pages") and manifest.get("asks"):
        found.append("It asks for things and has nothing that could use them.")
    return found


def _guide_advice(path, content):
    text = content.decode("utf-8", errors="replace").replace("\r\n", "\n")
    head = text.split("\n---", 1)[0] if text.startswith("---\n") else ""
    fields = dict(part.split(":", 1) for part in head.splitlines()[1:] if ":" in part)
    if not fields.get("title", "").strip() or fields.get("kind", "").strip() not in ("task", "term"):
        yield f"{path} needs a head of its own with a title and a kind (task or term), between lines of ---, or it isn't shown."


# ---- The cases both sides must agree on ----

def cases(file):
    """(name, plugin.json, whether it may be used) for each shared case in fixtures/plugins/manifests.json."""
    held = json.loads(Path(file).read_text(encoding="utf-8"))
    for case in held["cases"]:
        manifest = copy.deepcopy(held["base"])
        for pointer, value in case.get("set", {}).items():
            place, last = _place(manifest, pointer)
            place[last] = value
        for pointer in case.get("remove", []):
            place, last = _place(manifest, pointer)
            del place[last]
        yield case["name"], manifest, case["ok"]


def _place(value, pointer):
    *parts, last = pointer.lstrip("/").split("/")
    for part in parts:
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value, int(last) if isinstance(value, list) else last
