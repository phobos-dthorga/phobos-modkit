"""Saved histories as seen-in-play notes (1.121.0): lists a mod keeps in its saves, read as evidence for a test list.

A mod's saved lists of what happened (phobos-rimworld's vehicle event logs and logbooks) say every time a stage was entered, a part
failed or a service was done, with the tick it happened at. Read from saves, each item becomes a note in the seen-in-play format, so
test-pass judges it beside the game's own notes, by the same evidence map: expectations, parts and order rules.

**Which version wrote it.** A save does not record mods' versions, and a note older than the row it stands for must count as stale.
The mod's own version ledger answers it: a saved list of lines "tick|mod name|version", one each time a version began running. An
item's tick then names its version exactly. **An item older than the ledger's first line has no known version and is given "0"**, so
it is stale for any row naming a version.

**The same item in several saves is one note**, kept from the oldest save holding it (its time is that save's), with its tick, so
order rules sort by tick within one save's time. The mapping lives in the repository's evidence map, under `saved`
(`docs/test-pass.md`). This module reads each save by itself; testpass_saved.py puts them together, and with what saves that have been
replaced since had shown (1.355.0).

**Figures from save checks** (1.129.0): a save check with a `note` (`checks.py`) gives one note per thing it applies to, in each save
read, with the save's time and the version its ledger says was running when it was saved. Unlike a history's items, each save's
figures are their own note: a figure is a state at a moment, so the same thing in two saves is two readings.

**Each save's answer is kept** (1.147.1): what one save gave is kept beside its index in the kit's cache, with the save's size and
time, the evidence map's saved section, the figure checks' file and the kit's version, and used again while all of them are as they
were. Reading four saves took about ten seconds every time the test list was read, though a save changes only when the game saves.

**A save that cannot be read leaves out only its own notes, and is named** (1.354.1): test-pass must know that something is missing, or
it takes back what those notes had shown.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import sqlite3

from ... import __version__
from ... import cache as derived, file_lock, testpass_saved
from ...checks import findings_of, notes_of
from . import paths
from . import save as saves
from . import save_checks
from . import save_thing

DEFAULT_SAVES = 4
FORMAT = 1
_TEMPLATE = re.compile(r"\{(\w+)\}")
ANSWER_SUFFIX = ".notes.sqlite"     # one save's notes and figures, beside its index (1.147.1)


class SavedError(ValueError):
    """The evidence map's saved section cannot be used; the message says why."""


def _fill(template, fields):
    text = _TEMPLATE.sub(lambda m: str(fields.get(m.group(1), "")), template)
    return re.sub(r"\.{2,}", ".", text).strip(". ")


def check_config(saved):
    """The saved section, checked: (sources, ledger key, how many saves). SavedError says what is wrong."""
    if not isinstance(saved, dict):
        raise SavedError("\"saved\" is an object, with its \"sources\"")
    sources = saved.get("sources")
    if not isinstance(sources, list) or not sources:
        raise SavedError("\"saved\" needs \"sources\", a list of the saved lists to read")
    for n, source in enumerate(sources, 1):
        where = f"saved source {n}"
        if not isinstance(source, dict):
            raise SavedError(f"{where} is an object")
        for name in ("name", "mod", "list", "tick"):
            if not isinstance(source.get(name), str) or not source[name]:
                raise SavedError(f"{where} needs \"{name}\"")
        if not isinstance(source.get("select"), dict) or not source["select"]:
            raise SavedError(f"{where} needs \"select\", saying which things keep the list")
        if not (isinstance(source.get("key"), str) or isinstance(source.get("keys"), dict)):
            raise SavedError(f"{where} needs \"key\", or \"keyBy\" and \"keys\"")
        if isinstance(source.get("keys"), dict) and not isinstance(source.get("keyBy"), str):
            raise SavedError(f"{where}: \"keys\" needs \"keyBy\", the field that chooses among them")
    names = [source["name"] for source in sources]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise SavedError(f"two saved sources are both named {twice[0]}; what each showed is remembered by its name")
    count = saved.get("saves", DEFAULT_SAVES)
    if not isinstance(count, int) or count < 1:
        raise SavedError("\"saves\" is how many of the newest saves to read, at least 1")
    ledger = saved.get("ledger", "")
    if not isinstance(ledger, str):
        raise SavedError("\"ledger\" is the saved list's name, as the save writes it")
    return sources, ledger, count


def items_of(rows, list_name):
    """Each item of a saved list as {field: value}, in save order: rows under list_name/li[N]/field."""
    pattern = re.compile(re.escape(list_name) + r"/li\[(\d+)\]/(.+)", re.IGNORECASE)
    items = {}
    for path, value in rows:
        found = pattern.fullmatch(path)
        if found:
            items.setdefault(int(found.group(1)), {})[found.group(2)] = value
    return [items[n] for n in sorted(items)]


def read_ledger(conn, key):
    """{mod name: [(tick, version), ...]} from the version ledger's saved lines, oldest first; empty without one."""
    if not key:
        return {}
    ledger = {}
    rows = conn.execute("SELECT value FROM component_view WHERE path = ? ORDER BY position", (f"{key}/li",)).fetchall()
    for (line,) in rows:
        parts = str(line).split("|")
        if len(parts) == 3 and parts[0].strip().lstrip("-").isdigit():
            ledger.setdefault(parts[1].strip(), []).append((int(parts[0]), parts[2].strip()))
    for entries in ledger.values():
        entries.sort()
    return ledger


def version_at(ledger, mod, tick):
    """The version of the mod that ran at the tick, by the ledger; "0" when the ledger does not reach back that far."""
    found = "0"
    for start, version in ledger.get(mod, []):
        if start <= tick:
            found = version
        else:
            break
    return found


def _iso(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def notes_from_save(conn, save, meta, sources, ledger_key):
    """Every note the sources' lists give in one save, each a dict in the seen-in-play format, with its tick."""
    ledger = read_ledger(conn, ledger_key)
    reader = save_checks.SaveReader(conn, save, meta)
    time = _iso(save)
    found = []
    for source in sources:
        defaults = {str(k): str(v) for k, v in (source.get("defaults") or {}).items()}
        for thing in save_checks.select_things(conn, source["select"]):
            for item in items_of(reader.values(thing), source["list"]):
                fields = dict(defaults)
                fields.update(item)
                fields.setdefault("thing", thing[1])
                fields.setdefault("thingDef", thing[2])
                tick_text = str(fields.get(source["tick"], "")).strip()
                if not tick_text.lstrip("-").isdigit():
                    continue
                tick = int(tick_text)
                if source.get("keys"):
                    template = source["keys"].get(fields.get(source["keyBy"], ""))
                    if not template:
                        continue
                else:
                    template = source["key"]
                note = {"format": FORMAT, "time": time, "tick": tick, "key": _fill(template, fields), "mod": source["mod"],
                        "version": version_at(ledger, source["mod"], tick), "on": thing[1], "kind": thing[2],
                        "source": "save", "save": save.name, "list": source["name"]}
                said = (_fill(source["detail"], fields) if source.get("detail")
                        else ", ".join(f"{k} {v}" for k, v in item.items() if k != source["tick"] and v))
                note["detail"] = f"{thing[2]}: {said}"
                if source.get("variant"):
                    note["variant"] = _fill(source["variant"], fields)
                values = {}
                for name, field in (source.get("values") or {}).items():
                    try:
                        values[name] = float(fields.get(field, ""))
                    except ValueError:
                        pass
                if values:
                    note["values"] = values
                found.append(note)
    return found, bool(ledger)


LATEST = 2 ** 62    # a tick after every line of a ledger: the version running when the save was written


def figures_from_save(conn, save, meta, figure_checks, ledger_key):
    """Every note the figure checks give in one save (1.129.0): one per thing each applies to, at the save's time and the version
    its ledger says was running then. A check that cannot run here gives nothing. A check with no note that names a test row gives what
    it found, as faults against that row (1.315.0)."""
    if not figure_checks:
        return []
    ledger = read_ledger(conn, ledger_key)
    time = _iso(save)
    found = []
    for result in save_checks.run(conn, save, meta, figure_checks):
        if result.check.note:
            found.extend(notes_of(result, time, version_at(ledger, result.check.note["mod"], LATEST), "check", {"save": save.name}))
        else:
            found.extend(findings_of(result, time, "check", {"save": save.name}))
    return found


def _read_one(conn, save, meta, sources, ledger_key, figure_checks):
    found, has_ledger = notes_from_save(conn, save, meta, sources, ledger_key)
    return found, figures_from_save(conn, save, meta, figure_checks, ledger_key), has_ledger


def answer_for(cache, save):
    """Where one save's kept answer lives: beside its index, so the kit's cleanup judges it as it judges the index."""
    return saves.index_for(cache, save).with_name(f"{save.stem}{ANSWER_SUFFIX}")


def rules_digest(saved, checks_sha=""):
    """A short hash of what decides a save's answer besides the save and the kit: the saved section and the figure checks' file."""
    text = json.dumps(saved, sort_keys=True, default=str) + "\n" + (checks_sha or "")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _answer_key(save, rules):
    """The provenance a kept answer must carry to be used: the save as it is now (the index's own keys, so the cleanup's stale
    check reads it unchanged), the rules and the kit."""
    return {**saves.provenance(save), "source": save.name, "rules_sha": rules, "kit_version": __version__,
            "notes_format": FORMAT}


def _kept(cache, save, key):
    """(found, figures, has_ledger) as kept for the save, or None when there is none or it no longer matches."""
    path = answer_for(cache, save)
    try:
        if not derived.is_current(path, key):
            return None
        with closing(derived.open_read_only(path)) as conn:
            (text,) = conn.execute("SELECT answer FROM answer").fetchone()
        found, figures, has_ledger = json.loads(text)
        return found, figures, bool(has_ledger)
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return None


def _keep(cache, save, key, answer):
    """Keeps a save's answer, written whole beside its index and moved into place; a failure only means it is read again."""
    path = answer_for(cache, save)
    temporary = file_lock.own_name(path)
    try:
        derived.remove(temporary)
        with closing(sqlite3.connect(temporary)) as conn:
            conn.execute("CREATE TABLE answer (answer TEXT)")
            conn.execute("INSERT INTO answer VALUES (?)", (json.dumps(answer),))
            derived.write_meta(conn, key)
            conn.commit()
        os.replace(temporary, path)
    except (OSError, sqlite3.Error):
        derived.remove(temporary)


def _read_save(save, cache, indexer, environ, sources, ledger_key, figure_checks):
    try:
        return _read_indexed(save, cache, indexer, environ, sources, ledger_key, figure_checks)
    except (save_thing.ThingError, sqlite3.Error):
        # Saved again while it was being read, or its index replaced by a kit from before 1.354.1, which deletes it first: once more.
        return _read_indexed(save, cache, indexer, environ, sources, ledger_key, figure_checks, True)


def _read_indexed(save, cache, indexer, environ, sources, ledger_key, figure_checks, rebuild=False):
    index, _ = saves.ensure(save, cache, indexer, environ, rebuild)
    with closing(saves.open_read_only(index)) as conn:
        return _read_one(conn, save, saves.read_meta(index), sources, ledger_key, figure_checks)


def gather(saved, folder, cache, indexer=None, environ=None, progress=None, figure_checks=(), checks_sha=None, count=None):
    """What the newest saves the saved section names hold, oldest first, a testpass_saved.Answers: each save's list items and its
    figures from the figure checks (1.129.0), and a reason in words for each save left out, or for finding none at all (1.354.1).
    `checks_sha`, the figure checks' file's digest, lets each save's answer be kept (1.147.1); without it, figure checks are read afresh
    every time. `count` reads that many saves instead of the section's number (1.355.0)."""
    sources, ledger_key, named = check_config(saved)
    count = count or named
    chosen = list(reversed(saves.saves_in(folder)[:count]))     # oldest first, so an item keeps its first save
    rules = rules_digest(saved, checks_sha) if checks_sha is not None or not figure_checks else None
    answers = testpass_saved.Answers(str(folder), missing=[] if chosen else [f"there are no saves in {folder}"])
    for n, save in enumerate(chosen, 1):
        if progress:
            progress(f"Reading {save.name} for its saved histories", n, len(chosen))
        try:
            answers.saves.append(testpass_saved.Answer(
                save.name, *_answer(save, cache, indexer, environ, sources, ledger_key, figure_checks, rules)))
        except Exception as error:  # noqa: BLE001 - one save that cannot be read must not lose the others, nor stop the report
            answers.missing.append(f"{save.name}: {error}")
    return answers


def _answer(save, cache, indexer, environ, sources, ledger_key, figure_checks, rules):
    """(found, figures, has_ledger) for one save: the answer kept of it, or read now and kept."""
    key = _answer_key(save, rules) if rules else None
    kept = _kept(cache, save, key) if key else None
    if kept:
        return kept
    answer = _read_save(save, cache, indexer, environ, sources, ledger_key, figure_checks)
    if key and _answer_key(save, rules) == key:      # kept only when the save did not change while it was read
        _keep(cache, save, key, answer)
    return answer


def for_test_pass(saved, environ=None, settings_file=None, progress=None, figure_checks=(), checks_sha=None, count=None):
    """What test-pass calls (testpass_cli): what `gather` gives from the player's own Saves folder and the kit's index cache, found as
    every save tool finds them, with the figure checks' notes (1.129.0). Raises SavedError for a section that cannot be used."""
    folder = paths.saves_path(None, environ, settings_file)
    cache = derived.folder(saves.CACHE_FOLDER, None, environ, settings_file)
    return gather(saved, folder, cache, None, environ, progress, figure_checks, checks_sha, count)
