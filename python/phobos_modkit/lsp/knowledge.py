"""Every answer the language server gives, worked out with the standard library only (`docs/editors.md`).

A `Workspace` is one folder an editor has open. It reads the repository's connections graph (`connections.open_graph`, kept in
the kit's cache), the game's tables, and the kit's findings, and answers in plain dicts with lines counted from 1 and columns from
0, as the kit's readers count them; `server` turns them into the protocol's shapes. Game-free: a game enters through its tables.

What it adds to an editor, and what it leaves to the editor's own language support (agent's choice, in the record): definitions by
name only in XML and Lua, where an editor knows nothing of the game; the names a game's rules read in every file they read (a Def
named in C#, a translation key, a class named in a Def); the outline only in files whose things the graph or a table declares.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time

from .. import connections, data_names, games_list
from ..code_names import read_by_name, snippet, BY_NAME
from ..connections import lineage
from . import companion

#: Suffixes whose names are matched by name here: an editor's own language support has no idea of the game's things in them.
BY_NAME_HERE = (".xml", ".lua")
#: The kinds of thing that get a CodeLens.
LENS_KINDS = {"class", "struct", "interface", "enum", "record", "method", "constructor", "function", "def", "abstract def",
              "translation key"}
MAX_LENSES = 200
HISTORY_LIMIT = 5
SNIPPET_LINES = 12
HERE_PLACES = 100          # the most places the side panel lists for a name; it says how many more
GRAPH_WAIT = 2.0            # seconds a request waits for the first reading of the graph before answering what it can
REBUILD_DELAY = 3.0         # seconds after the last save before the graph is looked at again
WORDS_INFORMATION_FROM = 3  # a words finding this heavy (words.FINDINGS) or heavier is information; lighter ones are hints
GAMES = Path(__file__).resolve().parent.parent / "games"
LANGUAGES = {".cs": "csharp", ".xml": "xml", ".lua": "lua", ".py": "python", ".ts": "typescript", ".svelte": "svelte",
             ".rs": "rust", ".json": "json"}
#: The graph's things, read as the outline's kinds (the server maps them to the protocol's numbers).
OUTLINE_KINDS = {"def": "struct", "abstract def": "struct", "parent def": "struct", "translation key": "string",
                 "class": "class", "struct": "struct", "interface": "interface", "enum": "enum", "method": "method",
                 "function": "function", "module": "module", "field": "field", "property": "property"}


class KnowledgeError(ValueError):
    """A request the workspace cannot answer; the words say why."""


# ---------------------------------------------------------------- positions

def to_utf16(line_text, column):
    """A column counted in characters, as the protocol counts it by default: in UTF-16 code units."""
    return len(line_text[:column].encode("utf-16-le")) // 2


def from_utf16(line_text, units):
    """A column the protocol gave in UTF-16 code units, in characters."""
    counted = 0
    for index, char in enumerate(line_text):
        if counted >= units:
            return index
        counted += 2 if ord(char) > 0xFFFF else 1
    return len(line_text)


# ---------------------------------------------------------------- a game's table for the editor

class Pictures:
    """Where a game's data names a picture, and where the picture is (`games/<game>/editor.json`)."""

    def __init__(self, raw):
        self.rules = []
        for rule in raw.get("pictures", []):
            self.rules.append({"id": rule["id"], "words": rule.get("words", ""), "in": tuple(rule.get("in", (".xml",))),
                               "match": re.compile(rule["match"]), "folder": rule.get("folder", "Textures"),
                               "endings": tuple(rule.get("endings", ("",))),
                               "extensions": tuple(rule.get("extensions", (".png",)))})

    def at(self, relative, line_text, column):
        """(rule, name) of a picture named where the column is, or None."""
        for rule in self.rules:
            if not relative.lower().endswith(rule["in"]):
                continue
            for match in rule["match"].finditer(line_text):
                if match.start("name") <= column <= match.end("name"):
                    return rule, match.group("name").strip()
        return None

    def find(self, root, rule, name, index):
        """The picture files a name stands for, from an index of the repository's picture folders."""
        found = []
        held = index.get(rule["folder"], {})
        for ending in rule["endings"]:
            for extension in rule["extensions"]:
                found += held.get(f"{name}{ending}{extension}".lower(), [])
        return found


def editor_table(game, folder=None):
    """A game's table for the editor, or None when no game is named or it has none."""
    if not game:
        return None
    plain = re.sub(r"[^a-z0-9]", "", game.lower())
    for path in sorted(Path(folder or GAMES).glob("*/editor.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if plain in {re.sub(r"[^a-z0-9]", "", i.lower()) for i in raw.get("ids", [])} | {path.parent.name}:
            return raw
    return None


# ---------------------------------------------------------------- the workspace

class Workspace:
    """One folder an editor has open, and what the kit knows of it."""

    def __init__(self, root, game=None, environ=None, games_file=None, editor="editor", graph_opener=None, history=None,
                 findings_reader=None):
        self.root = Path(root).resolve()
        self.environ = os.environ if environ is None else environ
        self.editor = editor
        self.limits, self.graph_limits = [], []
        listed = self._listed(games_file)
        self.listed = listed is not None
        self.repository = listed.name if listed else self.root.name
        self.game = game or (listed.game if listed else None)
        try:
            self.table = data_names.table_for(self.game)
        except data_names.DataNamesError as error:
            self.table = None
            self.limits.append(f"The game's names between data and code were not read: {error}")
        raw = editor_table(self.game)
        self.pictures = Pictures(raw) if raw else None
        self._open_graph = graph_opener or (lambda progress: connections.open_graph(self.root, self.environ, None, progress,
                                                                                    False, self.game))
        self._history = history or lineage.history
        self._findings_reader = findings_reader or read_findings
        self._ready = threading.Event()
        self._lock = threading.RLock()
        self._graph_path = None
        self._version = 0
        self._names = {}
        self._held = None
        self._references = None
        self._picture_index = None
        self._failed = None
        self._rebuild_after = None

    def _listed(self, games_file):
        try:
            path = games_file or games_list.games_file(environ=self.environ)
            for entry in games_list.entries(path):
                if Path(entry.folder).resolve() == self.root:
                    return entry
        except (games_list.GamesListError, OSError, ValueError, KeyError):
            pass
        return None

    # ------------------------------------------------ the graph

    def read_graph(self, progress=None):
        """Reads the repository's graph into the cache, or finds it current there. Runs in the background; every request
        waits for the first reading at most `GRAPH_WAIT` seconds."""
        try:
            conn = self._open_graph(progress)
            try:
                path = conn.execute("PRAGMA database_list").fetchone()[2]
                self.graph_limits = connections.limits(conn)
            finally:
                conn.close()
        except Exception as error:      # noqa: BLE001 - every failure is said in words, never a stopped server
            self._failed = f"The repository's connections could not be read: {error}"
            self._ready.set()
            return False
        with self._lock:
            self._graph_path = path
            self._failed = None
            self._version += 1
            self._names.clear()
            self._held = None
            self._references = None
            self._picture_index = None
        self._ready.set()
        return True

    def saved(self):
        """A file was saved: the graph is looked at again once saves stop for `REBUILD_DELAY` seconds."""
        self._rebuild_after = time.monotonic() + REBUILD_DELAY

    def due(self, now=None):
        """Whether a look at the graph is due after saves."""
        return self._rebuild_after is not None and (now or time.monotonic()) >= self._rebuild_after

    def rebuilt(self):
        self._rebuild_after = None

    @property
    def version(self):
        return self._version

    @property
    def failed(self):
        return self._failed

    @contextmanager
    def graph(self, wait=GRAPH_WAIT):
        """An open connection to the graph for one request, or None while it is first being read. Closed straight after: an
        open file would stop another tool putting a rebuilt graph in its place on Windows."""
        if not self._ready.wait(wait) or not self._graph_path:
            yield None
            return
        try:
            conn = sqlite3.connect(f"file:{Path(self._graph_path).as_posix()}?mode=ro", uri=True)
            conn.execute("SELECT 1 FROM nodes LIMIT 1")
        except sqlite3.Error:           # another tool is putting a rebuilt graph in its place this moment
            yield None
            return
        try:
            yield conn
        finally:
            conn.close()

    # ------------------------------------------------ files

    def relative(self, path):
        """A file's path in the repository with forward slashes, or None when it lies outside."""
        try:
            return Path(path).resolve().relative_to(self.root).as_posix()
        except (ValueError, OSError):
            return None

    def path(self, relative):
        return self.root / relative

    def _held_index(self, conn):
        if self._held is None and self.table:
            self._held = data_names.index(self.table, self.root, data_names.store_nodes(conn))
        return self._held

    def _ruled(self, relative):
        table = self.table
        return bool(table) and (any(rule.reads(relative) for rule in table.rules)
                                or any(thing.holds(relative) for thing in table.things.values() if not thing.alias_of))

    # ------------------------------------------------ names

    def names(self, relative, text):
        """Every name in the file's text that stands for a thing: by name in XML and Lua, and every name the game's rules read.
        Each is the kit's shape: line from 1, column from 0, length, text, kind, candidates [{id, name, kind, file, line, end}],
        and, for a rule's, `rule` and `ruleWords`."""
        key = (relative, hashlib.sha1(text.encode("utf-8", "replace")).hexdigest(), self._version)
        cached = self._names.get(key)
        if cached is not None:
            return cached
        suffix = Path(relative).suffix.lower()
        found = []
        with self.graph() as conn:
            if conn is None:
                return []
            prose = bool(self.table) and self.table.is_prose(relative)
            if suffix in BY_NAME_HERE and suffix in BY_NAME and not prose:
                found = read_by_name(conn, self.root, relative, text)["names"]
                if suffix == ".xml":
                    found = whole_values(found, text)
            if self._ruled(relative):
                held = self._held_index(conn)
                ruled = (data_names.as_names(data_names.read(self.table, held, relative, text), relative)
                         + data_names.declarations(self.table, relative, text))
                spans = {}
                for name in ruled:
                    spans.setdefault(name["line"], []).append(name)

                def overlapped(name):
                    return any(r["column"] < name["column"] + name["length"] and name["column"] < r["column"] + r["length"]
                               for r in spans.get(name["line"], ()))
                found = [n for n in found if not overlapped(n)] + ruled
        found.sort(key=lambda n: (n["line"], n["column"]))
        with self._lock:
            if len(self._names) > 64:
                self._names.clear()
            self._names[key] = found
        return found

    def name_at(self, relative, text, line, column):
        """The name at a place (line from 1, column from 0), or None."""
        for name in self.names(relative, text):
            if name["line"] == line and name["column"] <= column <= name["column"] + name["length"]:
                return name
        return None

    def definition(self, relative, text, line, column):
        """Where the name at a place is declared: [{file, line, end}], one for each thing it may stand for."""
        name = self.name_at(relative, text, line, column)
        if not name:
            return []
        return [{"file": c["file"], "line": c["line"], "end": c.get("end") or c["line"]}
                for c in name.get("candidates", []) if c.get("file") and c.get("line")]

    def references(self, relative, text, line, column, include_declaration=True):
        """Every place that names the thing at a place: where a game's rule reads its name (exactly, to the column), and the
        things the graph connects to it (each at its own first line)."""
        name = self.name_at(relative, text, line, column)
        targets = {c["id"] for c in (name or {}).get("candidates", [])}
        if not targets:
            return []
        places = []
        with self.graph() as conn:
            if conn is None:
                return []
            marks = ",".join("?" * len(targets))
            for file, at in conn.execute(f"SELECT DISTINCT n.file, n.line FROM edges e JOIN nodes n ON n.id = e.source "
                                         f"WHERE e.target IN ({marks}) AND n.file IS NOT NULL AND n.external = 0",
                                         tuple(targets)).fetchall():
                places.append({"file": file, "line": at, "column": 0, "length": 0})
            if self.table:
                index = self._reference_index(conn)
                for target in targets:
                    places += index.get(target, [])
            if include_declaration:
                for c in name["candidates"]:
                    if c.get("file") and c.get("line"):
                        places.append({"file": c["file"], "line": c["line"], "column": 0, "length": 0})
        unique = {}
        for place in places:
            unique.setdefault((place["file"], place["line"], place["column"]), place)
        return sorted(unique.values(), key=lambda p: (p["file"], p["line"], p["column"]))

    def _reference_index(self, conn):
        """{thing id: [places]} of every name the game's rules read in the repository; read once for each graph version."""
        if self._references is None:
            held = self._held_index(conn)
            index = {}
            for relative, item in data_names.references(self.table, held, self.root):
                for thing in item["things"]:
                    index.setdefault(thing["id"], []).append({"file": relative, "line": item["line"], "column": item["column"],
                                                              "length": item["length"]})
            self._references = index
        return self._references

    # ------------------------------------------------ hover

    def hover(self, relative, text, line, column):
        """A hover card in Markdown for the place, or None."""
        parts = []
        lines = text.split("\n")
        line_text = lines[line - 1] if 0 < line <= len(lines) else ""
        picture = self.pictures.at(relative, line_text, column) if self.pictures else None
        if picture:
            parts.append(self._picture_card(*picture))
        name = self.name_at(relative, text, line, column)
        if name:
            parts.append(self._name_card(relative, name))
        return "\n\n---\n\n".join(p for p in parts if p) or None

    def _picture_card(self, rule, name):
        files = self.pictures.find(self.root, rule, name, self._pictures())
        if not files:
            return f"**{name}**: {rule['words']}. No picture of that name is in this repository (the game's own, or another mod's)."
        shown = files[0]
        uri = (self.root / shown).as_uri()
        more = f" and {len(files) - 1} more" if len(files) > 1 else ""
        return f"**{name}**: {rule['words']}\n\n![{Path(shown).name}]({uri})\n\n`{shown}`{more}"

    def _pictures(self):
        if self._picture_index is None:
            index = {}
            folders = {rule["folder"] for rule in self.pictures.rules}
            extensions = tuple({e for rule in self.pictures.rules for e in rule["extensions"]})
            for relative, _path in connections.source_files(self.root, extensions):
                parts = relative.split("/")
                for at, part in enumerate(parts[:-1]):
                    if part in folders:
                        index.setdefault(part, {}).setdefault("/".join(parts[at + 1:]).lower(), []).append(relative)
                        break
            self._picture_index = index
        return self._picture_index

    def _name_card(self, relative, name):
        candidates = name.get("candidates") or []
        if not candidates:
            if name.get("rule"):
                return (f"**{name['text']}**: {name.get('ruleWords') or name['kind']}. Nothing of this repository has that name "
                        "(the game's own, another mod's, or a mistake).")
            return None
        first = candidates[0]
        heading = f"**{first['name']}** · {first['kind']}"
        if name.get("ruleWords"):
            heading += f"  \nRead as {name['ruleWords']}."
        elif not name.get("exact") and not name.get("here"):
            heading += "  \nMatched by name."
        if len(candidates) > 1 or name.get("more"):
            many = len(candidates) + (name.get("more") or 0)
            heading += f" It may stand for any of {many} things; the first is shown."
        body = [heading]
        if first.get("file") and first.get("line"):
            where = "here" if first["file"] == relative and first["line"] == name["line"] else f"`{first['file']}`"
            body.append(f"Declared {where}, line {first['line']}.")
            lines = snippet(self.root, {**first, "end": min(first.get("end") or first["line"],
                                                            first["line"] + SNIPPET_LINES - 1)}, {})
            if lines and not (first["file"] == relative and first["line"] == name["line"]):
                language = LANGUAGES.get(Path(first["file"]).suffix.lower(), "")
                body.append(f"```{language}\n" + "\n".join(lines["lines"]) + ("\n…" if lines["cut"] or
                            (first.get("end") or 0) > first["line"] + SNIPPET_LINES - 1 else "") + "\n```")
        counted = self.connections_counted(first["id"])
        if counted:
            body.append(counted)
        return "\n\n".join(body)

    def connections_counted(self, node_id):
        """'Called by 3 · calls 7 · patches 1': the thing's connections, counted, in words."""
        with self.graph(wait=0) as conn:
            if conn is None or not node_id:
                return ""
            words = []
            for kind, (outward, inward) in connections.RELATIONS.items():
                out = conn.execute("SELECT COUNT(*) FROM edges WHERE source = ? AND kind = ?", (node_id, kind)).fetchone()[0]
                into = conn.execute("SELECT COUNT(*) FROM edges WHERE target = ? AND kind = ?", (node_id, kind)).fetchone()[0]
                if into:
                    words.append(f"{connections_cli_words(inward)} {into}")
                if out:
                    words.append(f"{connections_cli_words(outward)} {out}")
            return " · ".join(words)

    # ------------------------------------------------ outline, lenses, symbols, places

    def outline(self, relative, text):
        """The things the file declares, for the editor's outline: [{name, kind, line, end, column}]. Only in files whose
        things no editor knows: XML, and data files a game's table reads."""
        suffix = Path(relative).suffix.lower()
        held = bool(self.table) and any(thing.holds(relative) for thing in self.table.things.values() if thing.files)
        if suffix != ".xml" and not held:
            return []
        found = []
        with self.graph() as conn:
            if conn is not None:
                rows = conn.execute('SELECT id, name, kind, line, "end" FROM nodes WHERE file = ? AND external = 0 '
                                    "AND line IS NOT NULL ORDER BY line", (relative,)).fetchall()
                found = [{"id": i, "name": n, "kind": k, "line": l, "end": e or l, "column": 0} for i, n, k, l, e in rows]
        if self.table:
            seen = {(f["name"], f["line"]) for f in found}
            for item in data_names.declared_in(self.table, text, relative):
                if (item["name"], item["line"]) not in seen:
                    found.append({"id": item["id"], "name": item["name"], "kind": item["kind"], "line": item["line"],
                                  "end": item["end"], "column": item["column"]})
        lines = text.count("\n") + 1
        for item in found:
            item["line"], item["end"] = min(item["line"], lines), min(max(item["end"], item["line"]), lines)
        return sorted(found, key=lambda f: (f["line"], f["column"]))

    def lenses(self, relative):
        """The things in a file that get a CodeLens: [{id, name, kind, line}], at most `MAX_LENSES`. Only their place: what a
        lens says is worked out when the editor shows it (`lens`)."""
        with self.graph() as conn:
            if conn is None:
                return []
            marks = ",".join("?" * len(LENS_KINDS))
            rows = conn.execute(f'SELECT id, name, kind, line FROM nodes WHERE file = ? AND external = 0 AND line IS NOT NULL '
                                f"AND kind IN ({marks}) ORDER BY line LIMIT ?", (relative, *sorted(LENS_KINDS), MAX_LENSES)
                                ).fetchall()
        return [{"id": i, "name": n, "kind": k, "line": l} for i, n, k, l in rows]

    def lens(self, node_id):
        """What a thing's lens says: its history (the commits that changed its lines, and the newest changelog entry they wrote)
        and its connections, counted. {title, address}."""
        with self.graph() as conn:
            found = connections.node(conn, node_id) if conn is not None else None
        if not found or not found.get("file") or not found.get("line"):
            return {"title": "Not in this repository's connections now", "address": None}
        parts = []
        commits, more = self._changes(found)
        if commits:
            count = f"{len(commits)}{'+' if more else ''}"
            newest = commits[0]
            why = _short(next((c["why"] for c in commits if c["entry"]), newest["why"]), 70)
            parts.append(f"Changed in {count} commit{'s' if count != '1' else ''}, last {newest['date']}: {why}")
        else:
            parts.append("No commit has changed it yet")
        counted = self.connections_counted(node_id)
        if counted:
            parts.append(counted)
        return {"title": " · ".join(parts), "address": self.address(node_id)}

    def _changes(self, found):
        """([{hash, date, why, entry}], more) of the commits that changed a thing's lines, newest first; `why` is the opening of
        the changelog entry the commit wrote, else its subject. Empty when git is missing or the file is new."""
        try:
            history = self._history(self.root, found, HISTORY_LIMIT)
        except Exception:               # noqa: BLE001 - git may be missing or the file new: say what can be said
            return [], False
        commits = []
        for commit in history.get("commits", []):
            entry = next((e["text"] for e in commit.get("entries", [])), None)
            commits.append({"hash": commit.get("hash", "")[:10], "date": commit.get("time", "")[:10],
                            "why": _short(_opening(entry) if entry else commit.get("subject", ""), 120),
                            "entry": bool(entry)})
        return commits, bool(history.get("more"))

    def here(self, relative, text, line, column):
        """What the editor's side panel shows for a place (line from 1, column from 0): the thing that holds the line, the name
        under the cursor with where it is declared and every other place that names it (at most `HERE_PLACES`), the thing's
        history and connections, and Companion's address for it. Places are {file, line, column, length}."""
        thing = self.thing_at(relative, line)
        if thing:
            with self.graph(wait=0) as conn:
                found = connections.node(conn, thing["id"]) if conn is not None else None
            if found and found.get("file") and found.get("line"):
                thing = {**thing, "file": found["file"], "line": found["line"]}
        name = self.name_at(relative, text, line, column)
        declared, named, more = [], [], 0
        if name:
            declared = [{**place, "column": 0, "length": 0} for place in self.definition(relative, text, line, column)]
            shown = {(p["file"], p["line"]) for p in declared} | {(relative, line)}     # listed already, or the cursor's own
            others = [p for p in self.references(relative, text, line, column, include_declaration=False)
                      if (p["file"], p["line"]) not in shown]
            named, more = others[:HERE_PLACES], max(0, len(others) - HERE_PLACES)
        commits, more_commits = self._changes(thing) if thing and thing.get("file") else ([], False)
        candidates = (name or {}).get("candidates") or []
        return {"repository": self.repository, "ready": self._ready.is_set(),
                "thing": thing,
                "name": ({"text": name["text"], "kind": candidates[0]["kind"] if candidates else name.get("kind"),
                          "words": name.get("ruleWords")} if name else None),
                "declared": declared, "named": named, "namedMore": more,
                "history": commits, "historyMore": more_commits,
                "counted": self.connections_counted(thing["id"]) if thing else "",
                "address": self.address(thing["id"] if thing else None)}

    def address(self, node_id=None):
        """Companion's address for a thing here, or the repository's changes; None for a folder the games list does not have, since
        Companion would not know it."""
        return companion.address(self.game, self.repository, node_id) if self.listed else None

    def symbols(self, query, top=100):
        """Things whose name matches, for the editor's Go to Symbol in Workspace."""
        if not query.strip():
            return []
        with self.graph() as conn:
            if conn is None:
                return []
            return [n for n in connections.find(conn, query.strip(), top=top) if n.get("file") and n.get("line")]

    def thing_at(self, relative, line):
        """The innermost thing of the graph declared over a line, as {id, name, kind}, or None."""
        with self.graph(wait=0) as conn:
            if conn is None:
                return None
            found = connections.in_lines(conn, relative, [line])
        if not found:
            return None
        return {"id": found[0]["id"], "name": found[0]["name"], "kind": found[0]["kind"]}

    # ------------------------------------------------ findings

    def findings(self):
        """{file: [finding]} of what the kit's checks see in the repository; each {line, column, length, severity, source,
        code, message}, with `severity` hint, information or warning, never error: they report and never block."""
        found, limits = self._findings_reader(self.root, self.game, self.environ)
        self.finding_limits = limits
        return found


_XML_WHOLE = re.compile(r">\s*([^<>\s]+)\s*<|=\s*\"\s*([^\"\s]+)\s*\"")


def whole_values(names, text):
    """The XML names that are an element's or an attribute's whole value: a class or a Def named, never a word of a sentence
    that happens to be some field's name."""
    lines = text.split("\n")
    kept = []
    for name in names:
        line = lines[name["line"] - 1] if 0 < name["line"] <= len(lines) else ""
        for match in _XML_WHOLE.finditer(line):
            group = 1 if match.group(1) is not None else 2
            if match.start(group) <= name["column"] and name["column"] + name["length"] <= match.end(group):
                kept.append(name)
                break
    return kept


def connections_cli_words(relation):
    from ..connections_cli import RELATION_WORDS
    return RELATION_WORDS.get(relation, relation)


def _opening(entry):
    """An entry's opening: its bold words where it has them, else its first sentence."""
    text = re.sub(r"^\s*[-*+]\s+", "", entry).strip()
    bold = re.match(r"\*\*(.+?)\*\*", text)
    if bold:
        return bold.group(1).rstrip(".:")
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]


def _short(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


# ---------------------------------------------------------------- the kit's findings, by file

def read_findings(root, game, environ=None):
    """({file: [finding]}, limits) from the words checker, the declared effects and the code guards, each only where the
    repository has what it reads. A source that fails is said in `limits`; the others still give theirs."""
    root = Path(root)
    found, limits = {}, []

    def add(file, line, message, source, code, severity="information", column=0, length=0):
        found.setdefault(file, []).append({"line": max(1, int(line or 1)), "column": column, "length": length,
                                           "severity": severity, "source": source, "code": code, "message": message})

    try:
        from .. import words
        if game or words.own_notes(root).get("game"):
            texts, _unread, _notes = words.read(root, game)
            kept = words.read_kept(words.kept_file(root, environ))
            for text in texts.values():
                state, _why = words.state_of(text, kept)
                if state == "settled" or not text.findings:
                    continue
                for kind, said in text.findings:
                    # A light finding (a promise word, a long text, the same words twice) is a hint, out of the problems list:
                    # thousands of them would hide the rest (2,514 in phobos-rimworld on 5 Dec 2026).
                    weight = words.FINDINGS.get(kind, (0, ""))[0]
                    add(text.file, text.line, f"{said} ({text.id})", "D'thorga words", kind,
                        "information" if weight >= WORDS_INFORMATION_FROM else "hint")
    except Exception as error:          # noqa: BLE001
        limits.append(f"The words checker did not run: {error}")

    try:
        from .. import effects
        if (root / effects.CONFIG).is_file():
            audit = effects.audit(root, effects.load_config(root))
            texts = {}
            for finding in audit.findings:
                if finding.file not in texts:
                    try:
                        texts[finding.file] = (root / finding.file).read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        texts[finding.file] = ""
                text = texts[finding.file]
                at = text.find(finding.entry)
                line = text.count("\n", 0, at) + 1 if at >= 0 else 1
                add(finding.file, line, f"{finding.kind} {finding.entry}: {finding.what} \"{finding.value}\" is "
                                        f"{finding.problem}", "D'thorga effects", finding.what, "warning")
    except Exception as error:          # noqa: BLE001
        limits.append(f"The declared effects were not checked: {error}")

    try:
        from ..code import guards
        if (root / guards.CONFIG).is_file():
            _config, kept_guards = guards.load(root)
            by_id = {g.id: g for g in kept_guards}
            for hit in guards.check(root, kept_guards).hits:
                guard = by_id.get(hit.guard)
                said = f"{guard.rule}: use {guard.use}" if guard else hit.guard
                add(hit.path, hit.line, f"A new copy of what is kept in one place. {said}", "D'thorga code guards", hit.guard,
                    "warning")
    except Exception as error:          # noqa: BLE001
        limits.append(f"The code guards were not checked: {error}")
    return found, limits


__all__ = ["KnowledgeError", "Pictures", "Workspace", "editor_table", "from_utf16", "read_findings", "to_utf16"]
