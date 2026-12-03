"""The public list: one `list.json` in a repository, naming the plugins anyone may add, their newest versions and what was withdrawn.

People write it beside a `files/` folder with the plugins themselves; D'thorga Companion reads it from GitHub's raw files, keyless.
Reading here only fetches: the Companion checks every word of the list, and every signature, itself (phobos-companion
`src-tauri/core/src/plugin_list.rs`).
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import time

from .. import github
from . import form, packing
from .form import Refused

NAME = "list.json"
FILES = "files"
FORMAT = 1
MAX_LIST = 1024 * 1024
FRESH_HOURS = 20            # about once a day, however often it is asked for; a press asks again
KEPT = "plugin-files"       # fetched plugins, in the kit's cache, each named by its hash
SOURCE = re.compile(r"(?P<repo>[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100})(?::(?P<path>[A-Za-z0-9_-]{1,60}))?")
FILE = re.compile(r"files/[A-Za-z0-9._-]{1,160}\.dthorgaplugin")


# ---- Reading it ----

def source(text):
    """(owner/repo, folder) from OWNER/REPO[:FOLDER]; the folder is `plugins` unless said."""
    found = SOURCE.fullmatch(text or "")
    if not found:
        raise Refused(f"{text!r} is not where a list is kept: OWNER/REPO, then :FOLDER if it isn't plugins")
    return found["repo"], found["path"] or "plugins"


def client(cache, get=None, clock=time.time, refresh=False):
    return github.Client(cache, get=get or github.http_get, clock=clock, max_age_hours=FRESH_HOURS, refresh=refresh, keep_last=True)


def read(reader, where):
    """(the list as it stands, when the last good copy is used instead: since when). Raises Refused when there is none."""
    repo, path = source(where)
    try:
        text = reader.raw(repo, "HEAD", f"{path}/{NAME}")
    except github.GitHubError as problem:
        raise Refused(str(problem)) from None
    if text is None:
        raise Refused(f"{repo} has no {path}/{NAME}")
    try:
        held = json.loads(text) if len(text) <= MAX_LIST else None
    except ValueError:
        held = None
    if not isinstance(held, dict) or held.get("format") != FORMAT or not isinstance(held.get("plugins"), list):
        raise Refused("the list can't be read; it may be for a newer Companion")
    return held, min(reader.stale, default=None)


def fetch(reader, where, plugin_id, version, cache):
    """Fetches one plugin the list names into the kit's cache, held to the size and hash the list gives; its path."""
    held, _ = read(reader, where)
    entry = next((one for one in held["plugins"] if isinstance(one, dict) and one.get("id") == plugin_id
                  and one.get("version") == version), None)
    if not entry:
        raise Refused(f"the list doesn't name {plugin_id} {version}")
    file, size, digest = entry.get("file"), entry.get("bytes"), entry.get("sha256")
    sound = isinstance(file, str) and FILE.fullmatch(file) and isinstance(size, int) and 0 < size <= form.MAX_ARCHIVE \
        and isinstance(digest, str) and form.HASH.fullmatch(digest)
    if not sound:
        raise Refused(f"the list's line for {plugin_id} can't be used")
    repo, path = source(where)
    return brought(reader, f"{github.RAW}/{repo}/HEAD/{path}/{file}", size, digest, Path(cache) / f"{digest}{form.EXTENSION}",
                   f"{file} is not the file the list names (the list may be changing just now; try again in a few minutes)")


def brought(reader, address, size, digest, target, otherwise):
    """A file from GitHub, kept at `target`, held to this size and hash; `otherwise` is said when it is another."""
    if target.is_file() and form.digest(target.read_bytes()) == digest:
        return target
    try:
        reader.pacers["raw"].wait()
        status, content, _ = reader.get(address)
    except github.GitHubError as problem:
        raise Refused(str(problem)) from None
    if status != 200:
        raise Refused(f"GitHub answered {status} for {address.rsplit('/', 1)[-1]}")
    if len(content) != size or form.digest(content) != digest:
        raise Refused(otherwise)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return target


# ---- Keeping it ----

GAME_TOOLS = "gameTools"          # game packages, beside the plugins (`game_tools`)
GAME_TOOLS_ID = "org.phobosdthorga.tools."
EMPTY = {"format": FORMAT, "description": "Plugins anyone may add to D'thorga Companion, and what was withdrawn (docs/plugins.md). "
         "Written with the tool kit's `plugins publish` and `plugins withdraw`.", "plugins": [], "withdrawn": []}


def _kept(folder):
    place = Path(folder) / NAME
    if not place.is_file():
        return json.loads(json.dumps(EMPTY))
    try:
        held = json.loads(place.read_text(encoding="utf-8"))
        if held["format"] != FORMAT or not isinstance(held["plugins"], list) or not isinstance(held["withdrawn"], list):
            raise ValueError("not a list of format 1")
    except (ValueError, KeyError, TypeError) as problem:
        raise Refused(f"{place} can't be read: {problem}") from None
    return held


def _write(folder, held):
    place = Path(folder) / NAME
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(json.dumps(held, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return place


def publish(file, folder):
    """Puts a signed plugin on the list of a repository's folder, in place of its older version. Nothing is sent anywhere."""
    manifest, _, signed = packing.unpacked(file)
    if not signed:
        raise Refused("it is not signed, and the public list holds only signed plugins")
    content = Path(file).read_bytes()
    held = _kept(folder)
    before = next((one for one in held["plugins"] if one.get("id") == manifest["id"]), None)
    if before and form.version(before["version"]) >= form.version(manifest["version"]) and before["sha256"] != form.digest(content):
        raise Refused(f"the list has {before['version']} already; a changed plugin needs a newer version")
    name = f"{FILES}/{manifest['id']}-{manifest['version']}{form.EXTENSION}"
    entry = {key: manifest[key] for key in ("id", "name", "author", "summary", "version", "companion")}
    entry |= {"file": name, "bytes": len(content), "sha256": form.digest(content)}
    held["plugins"] = sorted([one for one in held["plugins"] if one.get("id") != manifest["id"]] + [entry], key=lambda one: one["id"])
    (Path(folder) / FILES).mkdir(parents=True, exist_ok=True)
    (Path(folder) / name).write_bytes(content)
    if before and before["file"] != name:
        (Path(folder) / before["file"]).unlink(missing_ok=True)
    return entry, _write(folder, held)


def withdraw(folder, why, plugin_id=None, versions=(), public_file=None, day=None):
    """Says on the list that a plugin, some versions of it, or everything an author's key signed must no longer run."""
    if bool(plugin_id) == bool(public_file):
        raise Refused("name a plugin with --plugin, or an author's public key file with --key")
    if not form.line(why):
        raise Refused(f"--why must be one plain line of up to {form.MAX_LINE} characters: it is shown to people who use it")
    if plugin_id and not form.valid_id(plugin_id):
        raise Refused(f"{plugin_id!r} is not a plugin's id")
    if any(not form.version(one) for one in versions) or (versions and not plugin_id):
        raise Refused("--version is a plugin's version, such as 1.0.0")
    held = _kept(folder)
    entry = {"plugin": plugin_id, "versions": sorted(versions, key=form.version)} if plugin_id else {"key": packing._public(public_file)}
    entry |= {"why": why, "since": day or time.strftime("%Y-%m-%d")}
    held["withdrawn"].append(entry)
    gone = [one for one in held["plugins"] if plugin_id and one.get("id") == plugin_id and (not versions or one["version"] in versions)]
    held["plugins"] = [one for one in held["plugins"] if one not in gone]
    # A game's own tools (1.169.0) are withdrawn as a plugin is, by their id.
    tools = [one for one in held.get(GAME_TOOLS, []) if plugin_id == GAME_TOOLS_ID + one["game"] and (not versions or one["version"] in versions)]
    if tools:
        held[GAME_TOOLS] = [one for one in held[GAME_TOOLS] if one not in tools]
    gone += tools
    for one in gone:
        (Path(folder) / one["file"]).unlink(missing_ok=True)
    return entry, _write(folder, held)
