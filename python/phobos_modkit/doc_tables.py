"""doc-tables: tables in a repository's own docs, filled from its own files, so they cannot drift from them (1.107.0; 1.108.0; 1.181.0; 1.183.0; 1.189.0; 1.305.0; 1.343.0).

    doc-tables --root REPO              check: name each table that is missing or out of date (fails when one is, unless advisory)
    doc-tables --root REPO --write      write every table that is missing or out of date
    doc-tables --root REPO --advisory   only the advisory tables: one line each that is out of date, exit 1 when one is

The repository's config/doc-tables.json lists each table: the doc it sits in, its kind and its options. A table sits between
`<!-- generated: table NAME -->` and `<!-- end generated -->` (NAME is the entry's "name", else its kind); everything else in
the doc is its own and never touched, as with command-docs. Kinds:

  dotnet-projects    every .csproj under the folders named: what it builds into, its references, Harmony, its test projects
  harmony-patches    per project, the methods its C# source patches with Harmony attributes, read from the text
  mod-requirements   per mod folder, through the game's adapter: needs, load order, game versions, optional tie-ins
  mod-settings       one mod's settings, through the game's adapter: label, what it does, default, page and section; with
                     listedIn, the hand-written pages that must name every setting the window shows (fails when one does not)
  fact-cells         chosen columns of a hand-written table, each row matched to the things it describes: facts from the
                     game's data files through its adapter, or settings' defaults (1.183.0; fact_cells.py)
  catalogue          every thing of the types named, as rows of picture, name and one line picked from its own description, in
                     groups (1.343.0; catalogue_table.py); fails for a thing in no group
  third-party-sources  the other authors' mods ours tie into, the most used first: where each one's source, licence and fault
                     reports are, from the repository's source register (1.305.0; third_party_table.py); fails for one not in it
  game-version       the version of the game installed on this PC and its own content (its expansions), through the game's
                     mod-list adapter (1.189.0); where the game is not found, the table is kept as written

A table marked `"advisory": true` never fails the check: it changes when something outside the repository does (a game update),
so the check lists it as a note, and `--advisory` reports only those tables, for a gate step marked advisory (1.189.0).

It reads only the repository's files; it writes only the docs' generated blocks and the pictures cut for a catalogue, and only with
--write.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from importlib import import_module
import json
from pathlib import Path, PurePosixPath
import re
import sys

from . import catalogue_pictures
from . import catalogue_table
from . import dotnet_projects as projects_module
from . import fact_cells
from . import third_party_table
from . import generated_blocks as blocks
from .code import harmony
from .manifest import READS, WRITES
from .markdown import table
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
CONFIG = "config/doc-tables.json"
CONFIG_FORMAT = 1
CELL = 10_000  # a doc's cells are never cut
DEFAULT_RUN = "python -m phobos_modkit doc-tables --write"
KINDS = ("dotnet-projects", "harmony-patches", "mod-requirements", "mod-settings", "fact-cells", "catalogue",
         "third-party-sources", "game-version")
HEADINGS = {"dotnet-projects": "## Projects", "harmony-patches": "## Harmony patches",
            "mod-requirements": "## What each mod needs", "mod-settings": "## Settings",
            "third-party-sources": "## Other authors' mods and their sources", "game-version": "## The game installed",
            "catalogue": "## Catalogue"}
RULES = {"any": " or ", "all": " and "}


def key_of(entry):
    return f"table {entry.get('name') or entry['kind']}"


def _note(config, source):
    return (f"Generated from {source} by `{config.get('run') or DEFAULT_RUN}`: change those files, not this table.")


def _code(text):
    return f"`{text}`"


def _listed(items, empty="none"):
    return ", ".join(items) if items else empty


# ---- dotnet-projects ----

def projects_table(root, options, config):
    """(lines, data) of the projects table."""
    folders = options.get("folders") or ["."]
    test_folders = options.get("testFolders") or []
    tests = projects_module.read_projects(root, test_folders) if test_folders else []
    test_paths = {t.path for t in tests}
    found = [p for p in projects_module.read_projects(root, folders) if p.path not in test_paths]
    names = {p.path: p.name for p in found + tests}
    output = options.get("output")
    headers = ["Project", options.get("outputLabel") or "Builds into", "Projects it references", "Other assemblies", "Harmony",
               "Test projects"]
    if not output:
        headers.pop(1)
    rows, data = [], []
    for project in found:
        refs = [names.get(r, PurePosixPath(r).stem) for r in project.project_refs]
        testers = projects_module.tests_of(project, tests)
        into = projects_module.fill(output, project.properties) if output else None
        row = [_code(project.name), _code(into) if into else "not set",
               _listed([_code(r) for r in refs], "none"), _listed([_code(r) for r in project.references], "none"),
               "yes" if project.harmony else "no", _listed([_code(t) for t in testers], "none")]
        if not output:
            row.pop(1)
        rows.append(row)
        data.append({"project": project.name, "path": project.path, "buildsInto": into, "projectReferences": refs,
                     "references": project.references, "harmony": project.harmony, "tests": testers,
                     "error": project.error or None})
    lines = [_note(config, "the project files"), ""]
    lines += table(headers, rows, CELL) if rows else ["No project files were found in " + ", ".join(folders) + "."]
    harmony_count = sum(1 for d in data if d["harmony"])
    lines += ["", f"{len(rows)} project{'' if len(rows) == 1 else 's'} ({harmony_count} using Harmony) and {len(tests)} test "
              f"project{'' if len(tests) == 1 else 's'}. Read from each project file as written: MSBuild is not run, so a value "
              "set only in `Directory.Build.props` or `Directory.Build.targets` is not shown. Harmony: its own C# files have "
              "`using HarmonyLib` or a `[HarmonyPatch]`. Test projects: those that reference the project or compile its files."]
    errors = [f"`{d['path']}`: {d['error']}" for d in data if d["error"]]
    if errors:
        lines += ["", "Could not read: " + "; ".join(errors) + "."]
    return lines, {"projects": data, "tests": [t.name for t in tests]}


# ---- harmony-patches ----

def _patch_rows(found):
    """Rows of (target, kinds, files) for one project: a named target once, with every file that patches it."""
    grouped = {}
    for patch in found.patches:
        by_name = patch.target.startswith("by name in ")
        key = (patch.target, patch.file) if by_name else (patch.target, None)
        entry = grouped.setdefault(key, {"kinds": set(), "files": set(), "classes": set()})
        entry["kinds"].update(patch.kinds)
        entry["files"].add(patch.file)
        entry["classes"].add((patch.file, patch.line))
    rows = []
    for (target, _), entry in sorted(grouped.items(), key=lambda kv: (kv[0][0].startswith("by name in "), kv[0][0].lower(),
                                                                       kv[0][1] or "")):
        shown = target if not target.startswith("by name in ") or len(entry["classes"]) == 1 \
            else f"{target} ({len(entry['classes'])} classes)"
        kinds = [k for k in harmony.KINDS if k in entry["kinds"]]
        rows.append((shown, kinds, sorted(entry["files"])))
    return rows


def patches_table(root, options, config):
    root = Path(root)
    folders = options.get("folders") or ["."]
    found_projects = projects_module.read_projects(root, folders)
    summary, sections, unread, data = [], [], [], []
    for project in found_projects:
        folder = root / project.folder
        found = harmony.read_folder(folder)
        rows = _patch_rows(found)
        named = sum(1 for r in rows if not r[0].startswith("by name in "))
        by_name = sum(1 for p in found.patches if p.target.startswith("by name in "))
        unread += [(f"{project.folder}/{u.file}", u.line, u.text) for u in found.unread]
        data.append({"project": project.name, "patched": named, "byName": by_name, "manual": len(found.manual),
                     "unread": len(found.unread),
                     "patches": [{"target": t, "kinds": k, "files": f} for t, k, f in rows]})
        if not rows and not found.manual and not found.unread:
            continue
        summary.append([_code(project.name), named, by_name, len(found.manual), len(found.unread)])
        if rows:
            sections += ["", f"<details><summary><code>{project.name}</code>: {named} patched method"
                         f"{'' if named == 1 else 's'}{f', {by_name} by name' if by_name else ''}</summary>", ""]
            sections += table(["Patched method", "Kinds", f"Where (in `{project.folder}/`)"],
                              [[_code(t) if not t.startswith("by name in ") else t, ", ".join(k) or "none found",
                                ", ".join(_code(f) for f in fs)] for t, k, fs in rows], CELL)
            sections += ["", "</details>"]
    lines = [_note(config, "the projects' C# source"), ""]
    if summary:
        lines += table(["Project", "Patched methods", "Found by name at run time", "Manual `.Patch(` calls", "Not read"],
                       summary, CELL)
    else:
        lines += ["No project patches anything with Harmony."]
    total = sum(d["patched"] for d in data)
    lines += ["", f"{total} patched method{'' if total == 1 else 's'} named in attributes, "
              f"{sum(d['byName'] for d in data)} patch classes that find their target by name (`TargetMethod`), and "
              f"{sum(d['manual'] for d in data)} manual `.Patch(` calls, whose targets are found at run time and are not "
              "listed. Read from the source text, never from a build: a method a patch names but the game or the mod no longer "
              "has still shows here."]
    if unread:
        lines += ["", "Not read (an attribute form the reader does not know; check these by hand):", ""]
        lines += [f"- `{file}:{line}`: `{text}`" for file, line, text in sorted(unread)]
    else:
        lines += ["", "Every HarmonyPatch attribute was read."]
    lines += sections
    return lines, {"projects": data, "unread": [{"file": f, "line": n, "text": t} for f, n, t in sorted(unread)]}


# ---- mod-requirements ----

def requirement_reader(game):
    """The game adapter's mod_requirements(folder), or None when no adapter reads them."""
    from .games import mod_list_game
    row = mod_list_game(game) if game else None
    if row is None:
        return None
    return getattr(import_module(row[3], "phobos_modkit.games"), "mod_requirements", None)


def _name(package_id, names):
    return names.get(package_id.lower()) or _code(package_id)


def _condition(conditions, names):
    parts = []
    for rule, ids in conditions:
        shown = [_name(i, names) for i in ids]
        parts.append(("not " + " or ".join(shown)) if rule == "none" else RULES.get(rule, ", ").join(shown))
    return "; ".join(parts)


def read_mods(root, folders, reader):
    """[(folder, mod, tie-ins)] for each mod folder under the folders named, by name."""
    read = []
    for folder in folders:
        base = Path(root) / folder
        for sub in sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: p.name.lower()) if base.is_dir() else []:
            found = reader(sub)
            if found is not None:
                read.append((sub, *found))
    return read


def requirements_table(root, options, config):
    root = Path(root)
    game = options.get("game")
    folders = options.get("folders") or ["mods"]
    lines = [_note(config, "each mod's own files"), ""]
    reader = requirement_reader(game)
    if reader is None:
        lines += [f"No game adapter reads {game or 'this game'}'s mod requirements yet, so this table cannot be made. A next game "
                  "needs a `mod_requirements(folder)` in its adapter (phobos-modkit's `games/<game>/mod_list.py`) that returns "
                  "the mod and its optional tie-ins from the mod's own files (`docs/doc-tables.md`)."]
        return lines, {"game": game, "adapter": False, "mods": []}
    read = read_mods(root, folders, reader)
    names = {k.lower(): v for k, v in (options.get("names") or {}).items()}
    for _, mod, _ in read:
        names.setdefault(mod.id.lower(), mod.name)
        for need in mod.needs:
            if need.name:
                for i in need.ids:
                    names.setdefault(i.lower(), need.name)
    rows, data = [], []
    for folder, mod, tie_ins in read:
        needs = [need.name or _code(need.ids[0]) for need in mod.needs]
        after = [_name(i, names) for i in mod.load_after]
        before = [_name(i, names) for i in mod.load_before]
        optional = sorted({_condition(t.conditions, names) for t in tie_ins}, key=lambda s: s.replace("`", "").lower())
        rows.append([mod.name, _code(mod.id), _listed(needs), _listed(after), _listed(before), _listed(mod.versions, "not said"),
                     _listed(optional)])
        data.append({"folder": folder.relative_to(root).as_posix(), "name": mod.name, "packageId": mod.id,
                     "needs": [{"ids": list(n.ids), "name": n.name} for n in mod.needs], "loadAfter": mod.load_after,
                     "loadBefore": mod.load_before, "versions": mod.versions,
                     "tieIns": [{"folders": list(t.folders), "conditions": [[r, list(i)] for r, i in t.conditions]}
                                for t in tie_ins]})
    headers = ["Mod", "Package ID", "Needs", "Loads after", "Loads before", "Game versions", "Works with (optional)"]
    lines += table(headers, rows, CELL) if rows else [f"No mod folders were found in {', '.join(folders)}."]
    lines += ["", "**Needs** must be switched on too. **Loads after** and **Loads before** only set the order when those mods are "
              "on; they are not needed. **Works with** lists the mods that switch on extra content of this mod when they are on "
              "(\"or\": any one of them; \"and\": all of them)."]
    return lines, {"game": game, "adapter": True, "mods": data}


# ---- third-party-sources ----

def sources_table(root, options, config):
    """The other authors' mods ours tie into, and where each one's source is (third_party_table)."""
    game, path = options.get("game"), options.get("register") or third_party_table.REGISTER
    reader = requirement_reader(game)
    if reader is None:
        return ([_note(config, "each mod's own files"), "",
                 f"No game adapter reads {game or 'this game'}'s mod requirements yet, so this table cannot be made. A next game needs "
                 f"a `mod_requirements(folder)` in its adapter and a source register at `{path}` (`docs/doc-tables.md`)."],
                {"game": game, "adapter": False, "mods": [], "problems": []})
    found = third_party_table.uses(read_mods(root, options.get("folders") or ["mods"], reader), options.get("exclude") or ())
    mods, day = third_party_table.read_register(root, path)
    rows, data, unrecorded = third_party_table.rows_of(found, mods, options.get("names"))
    lines = [_note(config, f"each mod's own files and `{path}`"), "", third_party_table.summary(data, day), ""]
    lines += table(third_party_table.HEADERS, rows, CELL) if rows else ["Our mods tie into no other author's mod."]
    how = options.get("howToRecord") or "look it up and record it"
    return lines, {"game": game, "adapter": True, "mods": data,
                   "problems": [f"`{i}` is tied into but not in {path}: {how}" for i in unrecorded]}


# ---- mod-settings ----

def settings_reader(game):
    """The game adapter's mod_settings(root, options) (games/<game>/mod_settings.py), or None when no adapter reads them."""
    from .games import mod_list_game
    row = mod_list_game(game) if game else None
    if row is None:
        return None
    name = f".{row[3].split('.')[1]}.mod_settings"
    try:
        module = import_module(name, "phobos_modkit.games")
    except ModuleNotFoundError as missing:
        if missing.name != f"phobos_modkit.games{name}":
            raise
        return None
    return getattr(module, "mod_settings", None)


def read_settings(root, options, cache=None):
    """The game adapter's settings read for one mod, or None when no adapter reads them. With a cache (a dict kept for one run), each
    mod's settings are read once however many tables show them: reading them parses the mod's whole C# source (1.226.0)."""
    reader = settings_reader(options.get("game"))
    if reader is None:
        return None
    if cache is None:
        return reader(Path(root), options)
    key = json.dumps(options, sort_keys=True, default=str)
    if key not in cache:
        cache[key] = reader(Path(root), options)
    return cache[key]


def settings_table(root, options, config, cache=None):
    """One mod's settings, as its game's adapter reads them from the mod's own files."""
    game = options.get("game")
    lines = [_note(config, "the mod's source code and language files"), ""]
    read = read_settings(root, options, cache)
    if read is None:
        lines += [f"No game adapter reads {game or 'this game'}'s mod settings yet, so this table cannot be made. A next game needs "
                  "a `mod_settings(root, options)` in its adapter (phobos-modkit's `games/<game>/mod_settings.py`) that returns "
                  "each setting's label, description, default, page and section from the mod's own files (`docs/doc-tables.md`)."]
        return lines, {"game": game, "adapter": False, "settings": [], "unresolved": []}
    shown = [s for s in read.settings if s.shown]
    hidden = [s for s in read.settings if not s.shown]
    pages = {s.page for s in shown}
    with_page = len(pages) > 1
    with_section = any(s.section for s in shown)
    headers = ["Setting", "What it does", "Default"] + (["Page"] if with_page else []) + (["Section"] if with_section else [])
    rows = []
    for s in shown:
        default = f"{s.default} ({s.note})" if s.note else s.default
        row = [s.label or _code(s.label_key or s.key), s.description or "", default]
        row += [s.page] if with_page else []
        row += [s.section] if with_section else []
        rows.append(row)
    if rows:
        lines += table(headers, rows, CELL)
    else:
        lines += ["No setting was found drawn in the mod's settings window."]
    count = len(rows)
    lines += ["", f"{count} setting{'' if count == 1 else 's'}, in the order the settings window draws them. **Default** is what the "
              "game uses until the setting is changed. A setting the window shows only in some games (another mod active, another "
              "setting on) is listed all the same."]
    if hidden:
        lines += ["", "Saved, but not found drawn in the window by the reader (kept by the window itself, or drawn by code it cannot "
                  "follow): " + ", ".join(_code(s.key) for s in hidden) + "."]
    return lines, {"game": game, "adapter": True, "settings": [asdict(s) for s in read.settings], "unresolved": read.unresolved,
                   "unlisted": unlisted_settings(root, options, shown)}


def _words(text):
    """A label's or a page's words in lower case, Markdown marks and punctuation dropped, so a label is found however it is set."""
    return " ".join(re.sub(r"[^\w%]+", " ", re.sub(r"[*_`\\]", "", text.lower())).split())


def _page_words(text):
    """A page's words, and each grouped cell spelt out: a cell "Tox gas: injures the eyes / burns the skin" names "Tox gas: injures
    the eyes" and "Tox gas: burns the skin", as a short page lists several settings of one kind in one row."""
    forms = [_words(text)]
    for line in text.split("\n"):
        for cell in line.split("|"):
            head, colon, rest = cell.partition(":")
            if colon and " / " in rest:
                forms += [_words(f"{head} {part}") for part in rest.split(" / ")]
    return "\n".join(forms)


def names_setting(label, page_words):
    """Whether a page names a setting: its whole label, word for word. A label with a number's place (`...`, a slider's) is named
    by any part of three words or more, as a page words the number its own way ("Take up to 40 ms a moment" for "Take up to ... ms
    a moment"); a label with no such part needs its longest part."""
    def found(words):
        return re.search(r"(?<![\w%])" + re.escape(words) + r"(?![\w%])", page_words) is not None
    parts = [w for w in (_words(p) for p in label.split("...")) if w]
    if not parts:
        return True
    long = [p for p in parts if len(p.split()) >= 3]
    return any(found(p) for p in long) if long else found(max(parts, key=len))


def unlisted_settings(root, options, shown):
    """[{page, setting}] for each setting the window shows with a label that a page in `listedIn` does not name; a page that is
    not there is one entry, its setting None."""
    pages = options.get("listedIn") or []
    pages = [pages] if isinstance(pages, str) else pages
    missing = []
    for page in pages:
        path = Path(root) / page
        if not path.is_file():
            missing.append({"page": page, "setting": None})
            continue
        words = _page_words(path.read_text(encoding="utf-8").replace("\r\n", "\n"))
        missing += [{"page": page, "setting": s.label} for s in shown if s.label and not names_setting(s.label, words)]
    return missing


# ---- fact-cells ----

def facts_reader(game):
    """The game adapter's def_facts(root, options) (games/<game>/def_facts.py), or None when no adapter reads its data files."""
    from .games import mod_list_game
    row = mod_list_game(game) if game else None
    if row is None:
        return None
    name = f".{row[3].split('.')[1]}.def_facts"
    try:
        module = import_module(name, "phobos_modkit.games")
    except ModuleNotFoundError as missing:
        if missing.name != f"phobos_modkit.games{name}":
            raise
        return None
    return getattr(module, "def_facts", None)


def cells_table(root, options, config, body, cache=None, settings_cache=None):
    """A hand-written table's bound cells, filled from the game's data files or from the mods' settings (fact_cells)."""
    if options.get("source") == "settings":
        settings, mods = [], options.get("mods")
        for entry in config.get("tables", []):
            given = entry.get("options") or {}
            if entry.get("kind") != "mod-settings" or (mods and given.get("mod") not in mods):
                continue
            read = read_settings(root, given, settings_cache)
            if read is not None:
                settings += read.settings
        source = fact_cells.settings_source(settings)
    else:
        reader = facts_reader(options.get("game"))
        source = reader(Path(root), dict(options, _cache=cache if cache is not None else {})) if reader else None
    names = options.get("names", config.get("factNames"))
    return fact_cells.fill(root, dict(options, names=names), config, body, source, config.get("run") or DEFAULT_RUN)


# ---- catalogue ----

def catalogue(root, options, config, doc, cache=None):
    """Every thing of the types named, with its picture, its name and a line of its own description (catalogue_table)."""
    reader = facts_reader(options.get("game"))
    source = reader(Path(root), dict(options, _cache=cache if cache is not None else {})) if reader else None
    return catalogue_table.build(options, doc, source, config.get("run") or DEFAULT_RUN, root)


# ---- game-version ----

def game_reader(game, environ=None):
    """The game's mod-list adapter, or None when the kit cannot read that game's list yet."""
    from .games import mod_list_adapter, mod_list_game
    row = mod_list_game(game) if game else None
    return mod_list_adapter(row, environ) if row else None


def content_name(mod):
    """A piece of the game's own content by its name, or by its folder where its name is only its ID (RimWorld's Data folders)."""
    if mod.name and mod.name.lower() != (mod.id or "").lower():
        return mod.name
    return Path(mod.folder).name if mod.folder else mod.id


def version_table(root, options, config, adapter=None):
    """The game installed on this PC: its version and its own content. None as the body when the game is not found here, so the
    table already written is kept (a contributor without the game, or a machine in the cloud)."""
    game = options.get("game")
    try:
        adapter = adapter or game_reader(game)
        build = getattr(adapter, "game_build", None)    # the whole build where the adapter knows it (1.189.1)
        version = ((build() if build else "") or adapter.game_version()) if adapter else ""
        own = sorted(content_name(m) for m in adapter.installed() if m.source == "game") if version else []
    except (OSError, ValueError):
        adapter, version, own = None, "", []
    found = {"game": game, "adapter": adapter is not None, "version": version, "content": own}
    if not version:
        return None, found
    lines = [_note(config, "the game installed on the PC that last wrote it (its version and its own content)"), ""]
    lines += table(["Game", "Version", "Its own content"], [[adapter.name, version, _listed(own)]], CELL)
    return lines, found


BUILDERS = {"dotnet-projects": projects_table, "harmony-patches": patches_table, "mod-requirements": requirements_table,
            "mod-settings": settings_table, "fact-cells": cells_table, "catalogue": catalogue,
            "third-party-sources": sources_table,
            "game-version": version_table}


# ---- Planning and writing ----

@dataclass
class DocFile:
    path: str
    tables: list = field(default_factory=list)    # config entries
    before: str = None
    after: str = None
    crlf: bool = False
    missing: list = field(default_factory=list)   # table keys whose block was not there
    stale: list = field(default_factory=list)     # whose block was there but out of date
    advisory: list = field(default_factory=list)  # keys of the tables marked advisory (1.189.0)

    @property
    def state(self):
        if self.before is None:
            return "no such file"
        if self.missing:
            return "block missing"
        if self.stale and set(self.stale) <= set(self.advisory):
            return "out of date (advisory)"
        return "out of date" if self.stale else "current"

    @property
    def failing(self):
        """Out of date in a table that is not advisory, or with a block missing."""
        return self.before is not None and bool(self.missing or set(self.stale) - set(self.advisory))


def load_config(root):
    config = json.loads((Path(root) / CONFIG).read_text(encoding="utf-8"))
    if config.get("schemaVersion") != CONFIG_FORMAT:
        raise ValueError(f"{CONFIG}: schemaVersion {config.get('schemaVersion')} is not {CONFIG_FORMAT}")
    return config


def plan(root, config=None):
    """(docs, problems, data): each doc with its text now and as it should be; what cannot be made; what each table found."""
    root = Path(root)
    config = load_config(root) if config is None else config
    problems, docs, data = [], {}, []
    seen, cache, settings_cache = set(), {}, {}
    for entry in config.get("tables", []):
        kind, doc = entry.get("kind"), entry.get("doc")
        if kind not in BUILDERS:
            problems.append(f"{CONFIG}: unknown kind `{kind}` (known: {', '.join(KINDS)})")
            continue
        if not doc:
            problems.append(f"{CONFIG}: a `{kind}` table names no doc")
            continue
        if (doc, key_of(entry)) in seen:
            problems.append(f"{CONFIG}: {doc} has two tables called `{key_of(entry)}`; give one a \"name\"")
            continue
        seen.add((doc, key_of(entry)))
        docs.setdefault(doc, DocFile(doc)).tables.append(entry)
    for doc in docs.values():
        path = root / doc.path
        if not path.is_file():
            problems.append(f"{doc.path} does not exist")
            continue
        doc.before, doc.crlf = blocks.read(path)
        text, added = doc.before, []
        doc.advisory = [key_of(e) for e in doc.tables if e.get("advisory")]
        for entry in doc.tables:
            was = text
            if entry["kind"] == "fact-cells":
                options = entry.get("options") or {}
                if key_of(entry) not in blocks.keys(text):
                    text, there = fact_cells.wrap(text, key_of(entry), options.get("find"))
                    if not there:
                        problems.append(f"{doc.path}: no table whose heading row starts `{options.get('find')}` for "
                                        f"`{key_of(entry)}`; wrap it in the marks or give `find`")
                        continue
                body, found = cells_table(root, options, config, fact_cells.current_body(text, key_of(entry)), cache,
                                          settings_cache)
                data.append({"doc": doc.path, "table": key_of(entry)[len("table "):], "kind": entry["kind"], "found": found})
                problems += [f"{doc.path}, {key_of(entry)[len('table '):]}: {p}" for p in found["problems"]]
                if body is not None:
                    text, _ = blocks.replace_block(text, key_of(entry), body)
                if text != was:
                    doc.stale.append(key_of(entry))
                continue
            if entry["kind"] == "catalogue":
                body, found = catalogue(root, entry.get("options") or {}, config, doc.path, cache)
                problems += [f"{doc.path}, {key_of(entry)[len('table '):]}: {p}" for p in found["problems"]]
                if body is None:    # something is wrong, and said: the table stays as written
                    continue
            elif entry["kind"] == "mod-settings":
                body, found = settings_table(root, entry.get("options") or {}, config, settings_cache)
            else:
                body, found = BUILDERS[entry["kind"]](root, entry.get("options") or {}, config)
            data.append({"doc": doc.path, "table": key_of(entry)[len("table "):], "kind": entry["kind"], "found": found})
            if entry["kind"] == "third-party-sources":
                problems += [f"{doc.path}: {p}" for p in found["problems"]]
            if body is None:    # a game-version table where the game is not found: kept as written
                if key_of(entry) not in blocks.keys(text):
                    problems.append(f"{doc.path}: `{key_of(entry)}` is not written yet, and {found.get('game') or 'its game'} "
                                    "is not found on this PC to write it")
                continue
            text, there = blocks.replace_block(text, key_of(entry), body)
            if not there:
                doc.missing.append(key_of(entry))
                added.append((key_of(entry), body, entry["kind"]))
            elif text != was:
                doc.stale.append(key_of(entry))
        for key, body, kind in added:
            text = blocks.append_section(text, HEADINGS[kind], [(key, None, body)])
        doc.after = text
    return list(docs.values()), problems, data


# ---- The command ----

def _parser():
    p = argparse.ArgumentParser(prog="doc-tables", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    p.add_argument("--root", help="the repository (default: the current folder)")
    p.add_argument("--write", action="store_true", help="write the tables that are missing or out of date; without it, only check")
    p.add_argument("--advisory", action="store_true",
                   help="only the tables marked advisory: one line each that is out of date, and exit 1 when one is (1.189.0)")
    p.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    p.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def advisory_lines(docs, config=None):
    """One line per advisory table out of date, for an advisory gate step."""
    run = (config or {}).get("run") or DEFAULT_RUN
    return [f"{d.path}: {key[len('table '):]} is out of date (it follows something outside the repository); `{run}` brings it "
            "up to date" for d in docs if d.before is not None for key in d.stale if key in d.advisory]


def report_of(docs, problems, data, written, wrote):
    out_of_date = [d for d in docs if d.failing]
    noted = advisory_lines(docs)
    count = sum(len(d.tables) for d in docs)
    unlisted = [(t["doc"], u) for t in data if t["kind"] == "mod-settings" for u in t["found"].get("unlisted", [])]
    if wrote:
        title = f"Doc tables: wrote {len(written)} file{'' if len(written) == 1 else 's'}" if written else "Doc tables: all current"
    else:
        title = ("Doc tables: all current" if not out_of_date
                 else f"Doc tables: {len(out_of_date)} file{'' if len(out_of_date) == 1 else 's'} out of date")
    if unlisted:
        title += f"; {len(unlisted)} setting{'' if len(unlisted) == 1 else 's'} a page does not list"
    report = Report(title)
    report.lines.append(f"{count} table{'' if count == 1 else 's'} in {len(docs)} doc{'' if len(docs) == 1 else 's'}.")
    if out_of_date and not wrote:
        report.lines.append("Run doc-tables with `--write` to bring them up to date.")
    if noted and not wrote:
        report.section("Advisory tables out of date (never a failure)", Bullets(noted))
    rows = [[d.path, ", ".join(key_of(e)[len("table "):] for e in d.tables),
             ("written" if d.path in written else d.state) if wrote else d.state] for d in docs]
    if rows:
        report.section("Docs", Table(["Doc", "Tables", "State"], rows))
    unread = [f"{u['file']}:{u['line']}: {u['text']}" for t in data if t["kind"] == "harmony-patches" for u in t["found"]["unread"]]
    if unread:
        report.section("Harmony attributes not read", Bullets(unread))
    no_adapter = [f"{t['doc']}: no adapter reads {t['found']['game']}'s mod "
                  f"{'settings' if t['kind'] == 'mod-settings' else 'requirements'} yet" for t in data
                  if t["kind"] in ("mod-requirements", "mod-settings", "third-party-sources") and not t["found"]["adapter"]]
    if no_adapter:
        report.section("Tables that say they cannot be made", Bullets(no_adapter))
    partly = [f"{t['doc']}: {u}" for t in data if t["kind"] == "mod-settings" for u in t["found"]["unresolved"]]
    if partly:
        report.section("Settings not read in full", Bullets(partly))
    if unlisted:
        report.section("Settings a page does not list", Bullets(
            [f"{u['page']}: no such page (listedIn of a table in {doc})" if u["setting"] is None else f"{u['page']}: {u['setting']}"
             for doc, u in unlisted]))
        report.lines.append("A page in a settings table's `listedIn` must name every setting the window shows, by its label: add a "
                            "row for each one listed, worded as the window words it.")
    plain = [f"{t['doc']}: " + ", ".join(t["found"]["noPicture"]) for t in data
             if t["kind"] == "catalogue" and t["found"].get("noPicture")]
    if plain:
        report.section("In a catalogue with no picture of their own", Bullets(plain))
    cuts = [f"{c['file']}, cut from {c['source']}" for t in data if t["kind"] == "catalogue" for c in t["found"].get("cuts", [])]
    if cuts:
        report.section("Pictures cut for a catalogue" if wrote else "Pictures a catalogue needs cut (`--write` cuts them)", Bullets(cuts))
    if problems:
        report.section("Cannot generate", Bullets(problems))
    failed = bool(problems) or bool(unlisted) or (bool(out_of_date or cuts) and not wrote)
    return report, {"written": written, "problems": problems, "tables": data,
                    "docs": [{"path": d.path, "state": d.state, "missing": d.missing, "stale": d.stale} for d in docs]}, failed


def main(argv=None, out=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root).resolve() if args.root else Path.cwd()
    try:
        config = load_config(root)
        if args.advisory and not args.write:    # only the advisory tables, so the gate's note costs nothing (1.189.1)
            config = dict(config, tables=[t for t in config.get("tables", []) if t.get("advisory")])
        docs, problems, data = plan(root, config)
    except (OSError, ValueError) as failed:
        if args.advisory:
            out.write(f"Doc tables: cannot read the config: {failed}\n")
            return EXIT_FAILED
        out.write((envelope_text("doc-tables", Report("Doc tables: cannot read the config"), redact,
                                 {"problems": [str(failed)]}) if args.json else f"Doc tables: cannot read the config: {failed}")
                  + "\n")
        return EXIT_FAILED
    if args.advisory and not args.write:
        lines = advisory_lines(docs, config)
        out.write("".join(redact(line) + "\n" for line in lines))
        return EXIT_FAILED if lines else EXIT_OK
    written = blocks.write_changed(root, docs) if args.write else []
    for cut in [c for t in data if args.write and t["kind"] == "catalogue" for c in t["found"].get("cuts", [])]:
        catalogue_pictures.write_cut(root / cut["source"], root / cut["file"])
    report, extra, failed = report_of(docs, problems, data, written, args.write)
    out.write((envelope_text("doc-tables", report, redact, extra) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_FAILED if failed else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {None: {"effect": WRITES, "when": "--write"}},
            "question": "Do the tables in my docs, and the filled columns of hand-written ones, still match the repository's files?",
            "note": "fails when a table or a filled cell is missing or out of date (a table marked advisory only noted), a filled table's row names nothing in the files, a catalogue's thing is in no group, a tied mod is not in the source register, "
                    "or a page a settings table lists in listedIn misses a setting; "
                    "with --write, writes only the generated tables in the docs config/doc-tables.json names, and the pictures a catalogue there asks to have cut"}


if __name__ == "__main__":
    sys.exit(main())
