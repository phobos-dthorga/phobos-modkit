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
FOLDERS = ("themes", "guide", "tools", "pages", "charts", "words", "games")
READ_BY_PEOPLE = ("README.md", "LICENSE", "CHANGELOG.md")
PAGE_KINDS = {"html", "js", "mjs", "css", "json", "txt", "svg", "png", "jpg", "jpeg", "webp", "gif", "woff2", "ogg", "mp3", "wav",
              "md", "csv"}
DOOR_FILES = ("companion.js", "companion.css")      # the Companion serves these to every page itself

MAX_ARCHIVE, MAX_EXPANDED, MAX_FILE = 32 * 1024 * 1024, 64 * 1024 * 1024, 16 * 1024 * 1024
MAX_MANIFEST, MAX_GUIDE = 256 * 1024, 64 * 1024
MAX_FILES, MAX_PATH, MAX_PARTS = 512, 240, 16
MAX_ID, MAX_NAME, MAX_LINE, MAX_TITLE = 80, 64, 200, 32
MAX_COMMANDS = MAX_REPORTS = 32
MAX_ASKED, MAX_PAGES, MAX_JOBS = 16, 8, 16
# What a job's plan may hold (1.170.0): all of it is shown to the person before anything is done.
MAX_DOES, MAX_PLAN_FILES, MAX_PLAN_PICKS, MAX_PLAN_OWN = 40, 1000, 200, 256 * 1024
MAX_MINUTES = 24 * 60
# What a plan may ask AI services for (1.175.0): the Companion shows all of it with a price of its own, and asks after the yes.
MAX_REQUESTS, MAX_TRIES, MAX_ANSWERS, MAX_GO_BY = 50, 8, 100, 16
MAX_PROMPT, MAX_INSTRUCTION, MAX_ASKED_TEXT = 32 * 1024, 8 * 1024, 128 * 1024       # bytes
MAX_TOKENS, MIN_SIDE, MAX_SIDE = 16_000, 64, 4096
MIN_SECONDS, MAX_SECONDS = 0.5, 30
# Settings the Companion draws and keeps for a plugin (1.172.0).
MAX_SETTINGS, MAX_CHOICES, MAX_UNIT, MAX_NUMBER = 24, 12, 16, 1_000_000_000

FIELDS = {"format", "id", "name", "author", "version", "summary", "companion", "asks", "commands", "pages", "settings",
          "files"}
NEEDED = ("format", "id", "name", "author", "version", "summary", "companion")
REPORT_FIELDS = {"name", "effect", "question", "surface", "waits", "scope", "top", "itself"}
# The pages of the Companion a report may join, by the facts beside its answer (`facts.py`).
HOME, ATLAS = "home", "atlas"
# What each kind of setting says besides its name, title, help and kind.
SETTING_KINDS = {"switch": {"default"}, "choice": {"default", "choices"}, "number": {"default", "least", "most", "unit"},
                 "text": {"default"}, "folder": set()}
# The first Companion that reads a newer part of the format.
SINCE = {"jobs": "0.139.0", "settings": "0.140.0", "reports that run by themselves": "0.140.0", "charts": "0.141.0",
         "translations": "0.141.0", "details of games": "0.141.0", "requests to AI services": "0.142.0"}
PLAN_FIELDS = {"does", "minutes", "files", "picks", "cost", "own", "requests"}
REQUEST_FIELDS = {"words": {"id", "makes", "instruction", "prompt", "most_tokens", "tries"},
                  "picture": {"id", "makes", "with", "prompt", "width", "height", "quality", "go_by", "tries"},
                  "sound": {"id", "makes", "with", "prompt", "seconds", "loop", "tries"}}
QUALITIES = ("low", "medium", "high")
PICTURE_KINDS = ("png", "jpg", "jpeg", "webp")
DEVICES = {"con", "prn", "aux", "nul", *(f"{port}{n}" for port in ("com", "lpt") for n in range(1, 10))}
PART = re.compile(r"(?!\.)[A-Za-z0-9._-]{1,80}(?<!\.)")
WORD = re.compile(r"[a-z][a-z0-9-]{0,47}")
GAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
COUNT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,119}")
NUMBER = re.compile(r"(?:0|[1-9][0-9]{0,5})")
HASH = re.compile(r"[0-9a-f]{64}")
PICK = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")
REPOSITORY = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,119}")
MONEY = re.compile(r"[0-9]{1,6}\.[0-9]{2}")
CURRENCY = re.compile(r"[A-Z]{3}")
MAKER = re.compile(r"[a-z0-9][a-z0-9-]{0,39}/[a-z0-9][a-z0-9.-]{0,79}")
ADDRESS = re.compile(r"(?=.{1,100}$)[a-z0-9-]+(?:\.[a-z0-9-]+)+")
HIDDEN = re.compile("[\x00-\x1f\x7f-\x9f​-‏ -‮⁠-⁩﻿]")

# A question to an AI service may have lines and tabs. Nothing in it may be unseen, so what the person reads is what is asked.
UNSEEN = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u2028-\u202e\u2060-\u206f"
                    "\u3164\ufeff\uffa0\ufff9-\ufffb\U000e0000-\U000e0fff]")


class Refused(Exception):
    """What is wrong, in words that finish "it can't be used: ..."."""


def digest(content):
    return hashlib.sha256(content).hexdigest()


# ---- Small checks ----

def device(part):
    return part.split(".", 1)[0].lower() in DEVICES


def plain_path(path):
    parts = path.split("/") if isinstance(path, str) else [""]
    return len(path or "") <= MAX_PATH and len(parts) <= MAX_PARTS and \
        all(PART.fullmatch(part) and not device(part) for part in parts)


def line(text, longest=MAX_LINE):
    """One line a person reads: no breaks, and nothing that hides or turns the text round."""
    return isinstance(text, str) and bool(text.strip()) and len(text) <= longest and not HIDDEN.search(text)


def word(text):
    return isinstance(text, str) and bool(WORD.fullmatch(text))


def valid_id(text):
    parts = text.split(".") if isinstance(text, str) else []
    return 3 <= len(parts) <= 6 and len(text) <= MAX_ID and all(map(word, parts)) and not device(text)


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
    _check_settings(manifest.get("settings", []))
    jobs = any(command.get("jobs") for command in manifest.get("commands", []))
    for field in ("changes", "money", "ai"):
        if asks.get(field) is not None and not jobs:
            raise Refused(f"it asks for {field}, and only a job may have it")
    if asks.get("changes") is not None and not asks.get("repositories"):
        raise Refused("it asks to put files in repositories, and not to know where they are")


def placed(path):
    """Whether a file has a place in a plugin."""
    folder, _, own = path.partition("/")
    alone = "/" not in own
    return (path in READ_BY_PEOPLE or (folder == "themes" and alone and own.endswith(".json"))
            or (folder == "guide" and alone and own.endswith(".md")) or (folder == "tools" and bool(own))
            or (folder in ("charts", "words", "games") and alone and own.endswith(".json"))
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
    _only(asks, {"games", "repositories", "folder", "online", "programs", "changes", "money", "ai"}, "asks")
    for field in ("changes", "money", "ai"):
        if asks.get(field) is not None and not line(asks[field]):
            raise Refused(f"asks.{field} is one plain line saying why")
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
        _only(command, {"name", "summary", "program", "game", "reports", "jobs"}, "a command")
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
        reports = _list(command.get("reports", []), f"the reports of {name}", MAX_REPORTS)
        jobs = _list(command.get("jobs", []), f"the jobs of {name}", MAX_JOBS)
        if not reports and not jobs:
            raise Refused(f"its command {name} has no reports and no jobs")
        named = set()
        for report in reports:
            _check_report(name, command.get("game"), _only(report, REPORT_FIELDS, f"a report of {name}"), online)
            if report.get("name") in named:
                raise Refused(f"its command {name} names a report twice")
            named.add(report.get("name"))
        for job in jobs:
            _check_job(name, _only(job, {"name", "title", "online"}, f"a job of {name}"), online)
            if job["name"] in named:
                raise Refused(f"its command {name} has two things called {job['name']}")
            named.add(job["name"])


def _check_settings(settings):
    """What the person may set, in order (1.172.0): the Companion draws and keeps each, and tells the plugin's tools and pages."""
    seen = set()
    for setting in _list(settings, "settings", MAX_SETTINGS):
        kind = setting.get("kind") if isinstance(setting, dict) else None
        if not isinstance(kind, str) or kind not in SETTING_KINDS:
            raise Refused(f"a setting is of kind {kind!r}; it is one of {', '.join(SETTING_KINDS)}")
        _only(setting, {"name", "title", "help", "kind"} | SETTING_KINDS[kind], f"a setting of kind {kind}")
        name = setting.get("name")
        if not word(name) or name in seen:
            raise Refused(f"its setting {name!r} has a name it may not, or one used twice")
        seen.add(name)
        if not line(setting.get("title"), MAX_NAME):
            raise Refused(f"its setting {name} needs a title of one plain line, up to {MAX_NAME} characters")
        if setting.get("help") is not None and not line(setting["help"]):
            raise Refused(f"the help of its setting {name} is not one plain line")
        if kind == "choice":
            _check_choices(name, setting.get("choices"))
        if kind == "number":
            _check_limits(name, setting)
        if kind != "folder" and not fits_setting(setting, setting.get("default")):
            raise Refused(f"its setting {name} needs a default that it may be")


def _check_choices(name, choices):
    if not isinstance(choices, list) or not 2 <= len(choices) <= MAX_CHOICES:
        raise Refused(f"its setting {name} needs from 2 to {MAX_CHOICES} choices")
    seen = set()
    for choice in choices:
        _only(choice, {"name", "title"}, f"a choice of {name}")
        if not word(choice.get("name")) or choice["name"] in seen or not line(choice.get("title"), MAX_NAME):
            raise Refused(f"a choice of its setting {name} has no title, or a name it may not or one used twice")
        seen.add(choice["name"])


def _check_limits(name, setting):
    least, most = setting.get("least"), setting.get("most")
    if not (_whole(least) and _whole(most) and least < most):
        raise Refused(f"its setting {name} needs its least and its most, whole numbers up to {MAX_NUMBER:,}")
    if setting.get("unit") is not None and not line(setting["unit"], MAX_UNIT):
        raise Refused(f"the unit of its setting {name} is not a plain word of up to {MAX_UNIT} characters")


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool) and abs(value) <= MAX_NUMBER


def fits_setting(setting, value):
    """Whether a setting may be this value. A folder is any text here: the person picks it in the Companion."""
    if setting["kind"] == "switch":
        return isinstance(value, bool)
    if setting["kind"] == "number":
        return _whole(value) and setting["least"] <= value <= setting["most"]
    if setting["kind"] == "choice":
        return any(choice["name"] == value for choice in setting["choices"])
    return value == "" or line(value)


def _check_job(command, job, online):
    """One job (1.170.0): something it does only after the person said yes to its whole plan."""
    if not word(job.get("name")):
        raise Refused(f"its command {command} has a job with a name it may not")
    if not line(job.get("title"), MAX_NAME):
        raise Refused(f"its job {command} {job['name']} needs a title of one plain line, up to {MAX_NAME} characters")
    if not isinstance(job.get("online", False), bool):
        raise Refused(f"its job {command} {job['name']}: online is true or left out")
    if job.get("online") and not online:
        raise Refused(f"its job {command} {job['name']} goes online, and it asks for no address")


# ---- A job's plan ----

def check_plan(plan, asks):
    """Raises Refused with the first thing wrong in a job's plan: what the person would be asked to say yes to."""
    _only(plan, PLAN_FIELDS, "its plan")
    does = plan.get("does")
    if not isinstance(does, list) or not 1 <= len(does) <= MAX_DOES or not all(map(line, does)):
        raise Refused(f"its plan's does must be from 1 to {MAX_DOES} plain lines")
    minutes = plan.get("minutes")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= MAX_MINUTES:
        raise Refused(f"its plan's minutes, the longest it may take, must be a number from 1 to {MAX_MINUTES}")
    files = _list(plan.get("files", []), "its plan's files", MAX_PLAN_FILES)
    picks = _list(plan.get("picks", []), "its plan's picks", MAX_PLAN_PICKS)
    if (files or picks) and asks.get("changes") is None:
        raise Refused("its plan would change a repository, and the plugin doesn't ask for changes")
    seen = set()
    for file in files:
        _only(file, {"repository", "path"}, "a file of its plan")
        place = _repository(file), file.get("path")
        if not plain_path(place[1]):
            raise Refused(f"its plan names a file {place[1]!r}, which a plugin may not write")
        _once(seen, (place[0], place[1].lower()), place[1])
    seen = set()
    for pick in picks:
        _only(pick, {"repository", "id", "title"}, "a pick of its plan")
        place = _repository(pick), pick.get("id")
        if not isinstance(place[1], str) or not PICK.fullmatch(place[1]) or not line(pick.get("title")):
            raise Refused("a pick of its plan has no id or no title it may")
        _once(seen, place, place[1])
    cost = plan.get("cost")
    if cost is not None:
        if asks.get("money") is None:
            raise Refused("its plan would spend money, and the plugin doesn't ask for money")
        _only(cost, {"most", "currency"}, "its plan's cost")
        if not money(cost.get("most")) or not isinstance(cost.get("currency"), str) or not CURRENCY.fullmatch(cost["currency"]):
            raise Refused('its plan\'s cost is the most it may be and its currency, such as "1.50" and "USD"')
    _check_requests(_list(plan.get("requests", []), "its plan's requests", MAX_REQUESTS), asks)
    if len(json.dumps(plan.get("own"), ensure_ascii=False).encode("utf-8")) > MAX_PLAN_OWN:
        raise Refused(f"its plan keeps more than {MAX_PLAN_OWN // 1024} KB for itself")


def _check_requests(requests, asks):
    """What a plan asks AI services for: every word of it, so that nothing is asked that the person was not shown."""
    if requests and asks.get("ai") is None:
        raise Refused("its plan would ask an AI service, and the plugin doesn't ask for ai")
    seen, answers, text = set(), 0, 0
    for request in requests:
        makes = request.get("makes") if isinstance(request, dict) else None
        if not isinstance(makes, str) or makes not in REQUEST_FIELDS:
            raise Refused(f"a request of its plan makes {makes!r}, and not {', '.join(REQUEST_FIELDS)}")
        _only(request, REQUEST_FIELDS[makes], f"a request of its plan for {makes}")
        name = request.get("id")
        if not isinstance(name, str) or not PICK.fullmatch(name):
            raise Refused("a request of its plan has no id it may")
        _once(seen, name, name)
        if not asked_text(request.get("prompt"), MAX_PROMPT):
            raise Refused(f"its request {name} asks nothing, asks more than {MAX_PROMPT // 1024} KB, or holds something that can't be seen")
        tries = request.get("tries", 1)
        if not _between(tries, 1, MAX_TRIES):
            raise Refused(f"its request {name} may be asked from 1 to {MAX_TRIES} times (tries)")
        answers += tries
        text += len((request["prompt"] + (request.get("instruction") or "")).encode("utf-8"))
        REQUEST_CHECKS[makes](name, request, asks)
        if makes != "words" and not (isinstance(request.get("with"), str) and MAKER.fullmatch(request["with"])):
            raise Refused(f"its request {name} names no service and model to make it with, such as openai/gpt-image-2.6-flare")
    if answers > MAX_ANSWERS or text > MAX_ASKED_TEXT:
        raise Refused(f"its plan asks for more than {MAX_ANSWERS} answers, or with more than {MAX_ASKED_TEXT // 1024} KB of words, "
                      "which is more than anyone could look over")


def _check_words(name, request, _asks):
    if request.get("instruction") is not None and not asked_text(request["instruction"], MAX_INSTRUCTION):
        raise Refused(f"its request {name} has an instruction that is empty, longer than {MAX_INSTRUCTION // 1024} KB, or holds something "
                      "that can't be seen")
    if not _between(request.get("most_tokens"), 1, MAX_TOKENS):
        raise Refused(f"its request {name} says no longest answer: most_tokens, from 1 to {MAX_TOKENS}")


def _check_picture(name, request, asks):
    if not _between(request.get("width"), MIN_SIDE, MAX_SIDE) or not _between(request.get("height"), MIN_SIDE, MAX_SIDE):
        raise Refused(f"its request {name} needs a width and a height, from {MIN_SIDE} to {MAX_SIDE}")
    if request.get("quality") is not None and request["quality"] not in QUALITIES:
        raise Refused(f"its request {name} has a quality that is not {', '.join(QUALITIES)}")
    seen = set()
    for picture in _list(request.get("go_by", []), f"the pictures its request {name} goes by", MAX_GO_BY):
        own = isinstance(picture, dict) and "own" in picture
        _only(picture, {"own"} if own else {"repository", "path"}, f"a picture its request {name} goes by")
        place = ("", picture["own"]) if own else (_repository(picture), picture.get("path"))
        if not plain_path(place[1]) or place[1].rpartition(".")[2] not in PICTURE_KINDS:
            raise Refused(f"its request {name} goes by {place[1]!r}, which is not a picture it may name")
        if asks.get("folder" if own else "repositories") is not True:
            raise Refused(f"its request {name} goes by a picture in {'its own folder' if own else 'a repository'}, and it doesn't ask for that")
        _once(seen, (place[0], place[1].lower()), place[1])


def _check_sound(name, request, _asks):
    seconds = request.get("seconds")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not MIN_SECONDS <= seconds <= MAX_SECONDS:
        raise Refused(f"its request {name} needs seconds, from {MIN_SECONDS} to {MAX_SECONDS}")
    if not isinstance(request.get("loop", False), bool):
        raise Refused(f"its request {name}: loop is true or left out")


REQUEST_CHECKS = {"words": _check_words, "picture": _check_picture, "sound": _check_sound}


def asked_text(text, longest):
    return isinstance(text, str) and bool(text.strip()) and len(text.encode("utf-8", "surrogatepass")) <= longest and \
        not UNSEEN.search(text)


def _between(value, least, most):
    return _whole(value) and least <= value <= most


def money(text):
    return isinstance(text, str) and bool(MONEY.fullmatch(text))


def _repository(entry):
    name = entry.get("repository")
    if not isinstance(name, str) or not REPOSITORY.fullmatch(name):
        raise Refused(f"its plan names a repository {name!r}, which there can't be")
    return name


def _once(seen, place, words):
    if place in seen:
        raise Refused(f"its plan names {words} twice")
    seen.add(place)


def _check_report(command, game, report, online):
    name = f"{command} {report.get('name') or ''}".strip()
    if any(report.get(field) is not None and not word(report[field]) for field in ("name", "surface")):
        raise Refused(f"its report {name} has a name or a surface it may not")
    waits = report.get("waits")
    if waits is not None and not (isinstance(waits, str) and COUNT.fullmatch(waits)):
        raise Refused(f"its report {name} names a count it may not")
    effect = report.get("effect")
    if effect not in ("reads", "reads-online"):
        raise Refused(f"its report {name} is {effect!r}; a report may only read (reads, or reads-online). What changes something is a job")
    if effect == "reads-online" and not online:
        raise Refused(f"its report {name} goes online, and it asks for no address")
    if report.get("question") is not None and not line(report["question"]):
        raise Refused(f"its report {name} asks no plain question")
    for field in ("top", "itself"):
        if not isinstance(report.get(field, False), bool):
            raise Refused(f"its report {name}: {field} is true or left out")
    if report.get("surface") == ATLAS and (game is None or report.get("question") is None):
        raise Refused(f"its report {name} is for the Atlas, so its command names the game and it has a question")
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
    commands = manifest.get("commands", [])
    used = {"jobs": any(command.get("jobs") for command in commands), "settings": manifest.get("settings"),
            "requests to AI services": manifest.get("asks", {}).get("ai"),
            "reports that run by themselves": any(one.get("itself") for command in commands for one in command.get("reports", [])),
            **{what: any(path.startswith(f"{folder}/") for path in files)
               for what, folder in (("charts", "charts"), ("translations", "words"), ("details of games", "games"))}}
    since = {what: first for what, first in SINCE.items() if used[what] and version(manifest["companion"]["from"]) < version(first)}
    for what, first in since.items():
        found.append(f"It has {what}, which Companions before {first} refuse: say {first} or later under companion, from.")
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

def _changed(base, case):
    """A copy of the base with one case's changes made to it."""
    made = copy.deepcopy(base)
    for pointer, value in case.get("set", {}).items():
        place, last = _place(made, pointer)
        place[last] = value
    for pointer in case.get("remove", []):
        place, last = _place(made, pointer)
        del place[last]
    return made


def cases(file):
    """(name, plugin.json, whether it may be used) for each shared case in fixtures/plugins/manifests.json."""
    held = json.loads(Path(file).read_text(encoding="utf-8"))
    for case in held["cases"]:
        yield case["name"], _changed(held["base"], case), case["ok"]


def plan_cases(file):
    """(name, what the plugin asks for, the plan, whether it may be shown) for each case in fixtures/plugins/plans.json."""
    held = json.loads(Path(file).read_text(encoding="utf-8"))
    for case in held["cases"]:
        both = _changed({"asks": held["asks"], "plan": held["plan"]}, case)
        yield case["name"], both["asks"], both["plan"], case["ok"]


def part_cases(file):
    """(name, charts, words or games, what such a file says, whether it may be used) for each case in fixtures/plugins/parts.json."""
    held = json.loads(Path(file).read_text(encoding="utf-8"))
    for case in held["cases"]:
        yield case["name"], case["for"], _changed(held["base"][case["for"]], case), case["ok"]


def fact_cases(file):
    """(name, home or atlas, the facts, whether the Companion may draw them) for each case in fixtures/plugins/facts.json."""
    held = json.loads(Path(file).read_text(encoding="utf-8"))
    for case in held["cases"]:
        yield case["name"], case["for"], case["facts"], case["ok"]


def _place(value, pointer):
    *parts, last = pointer.lstrip("/").split("/")
    for part in parts:
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value, int(last) if isinstance(value, list) else last
