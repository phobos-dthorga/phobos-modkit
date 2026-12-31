"""The language server's wiring: the Language Server Protocol through pygls, over what `knowledge` works out (`docs/editors.md`).

Imported only by `lsp serve`, so the kit's other commands never need pygls. Everything slow runs on pygls' thread pool or on the
one background thread that reads the graph and the findings; nothing blocks the messages.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

from lsprotocol import types as t
from pygls.lsp.server import LanguageServer

from .. import __version__, design_queue, screen_notes
from . import companion
from .knowledge import Workspace, from_utf16, to_utf16

NAME = "dthorga-editor-link"
OPEN_COMMAND = "dthorga.openInCompanion"
FOLLOWING = "dthorga/following"
HERE = "dthorga/here"           # request: what the side panel shows for a place
HANDOFFS = "dthorga/handoffs"               # request: the handoff queue, newest first
TAKE_HANDOFF = "dthorga/takeHandoff"        # request: marks one taken
HANDOFF_RECORD = "dthorga/handoffRecord"    # request: where a handoff's rows are in its design record
NOTES = "dthorga/notes"                      # request: the open screen notes, newest first
STATE = "dthorga/state"         # notification to the editor: a folder is being read, is ready, or could not be read
LOOK_EVERY = 1.0            # seconds between the background thread's looks for saves to act on

SYMBOL_KINDS = {"class": t.SymbolKind.Class, "struct": t.SymbolKind.Struct, "interface": t.SymbolKind.Interface,
                "enum": t.SymbolKind.Enum, "method": t.SymbolKind.Method, "function": t.SymbolKind.Function,
                "module": t.SymbolKind.Module, "field": t.SymbolKind.Field, "property": t.SymbolKind.Property,
                "string": t.SymbolKind.String, "constant": t.SymbolKind.Constant}
OUTLINE = {"def": "struct", "abstract def": "struct", "parent def": "struct", "translation key": "string"}
SEVERITY = {"hint": t.DiagnosticSeverity.Hint, "information": t.DiagnosticSeverity.Information,
            "warning": t.DiagnosticSeverity.Warning}


def path_of(uri):
    """A file URI's path, or None for anything else (an unsaved buffer, a diff view)."""
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        return None
    path = unquote(parsed.path)
    if len(path) > 2 and path[0] == "/" and path[2] == ":":     # /C:/... on Windows
        path = path[1:]
    if parsed.netloc:
        path = f"//{parsed.netloc}{path}"
    return Path(path)


def _get(params, key, default=None):
    """A field of a custom message's params, whether pygls hands them over as a dict or as an object."""
    if isinstance(params, dict):
        return params.get(key, default)
    return getattr(params, key, default)


class Link(LanguageServer):
    """The server, with the workspaces it has open."""

    def __init__(self, workspace_factory=Workspace, environ=None):
        super().__init__(NAME, __version__)
        self.workspace_factory = workspace_factory
        self.environ = environ
        self.workspaces = {}
        self.editor = "editor"
        self.game = None
        self.follow = True
        self.published = set()
        self._stop = threading.Event()
        self._looker = None

    # ------------------------------------------------ workspaces

    def open_workspaces(self, folders):
        for folder in folders:
            root = Path(folder).resolve()
            if root not in self.workspaces:
                workspace = self.workspace_factory(root, game=self.game, environ=self.environ, editor=self.editor)
                self.workspaces[root] = workspace
                threading.Thread(target=self._first_read, args=(workspace,), daemon=True, name=f"read {root.name}").start()
        if self._looker is None:
            self._looker = threading.Thread(target=self._look, daemon=True, name="look after saves")
            self._looker.start()

    def workspace_for(self, uri):
        """(workspace, relative path) of the folder that holds a file: the deepest, when folders sit inside each other."""
        path = path_of(uri)
        if path is None:
            return None, None
        best = None
        for root, workspace in self.workspaces.items():
            relative = workspace.relative(path)
            if relative is not None and (best is None or len(str(root)) > len(str(best[0].root))):
                best = (workspace, relative)
        return best or (None, None)

    def _first_read(self, workspace):
        self.window_log_message(t.LogMessageParams(t.MessageType.Info, f"Reading how {workspace.repository} fits together…"))
        self.tell_state(workspace, "reading", f"Reading how {workspace.repository} fits together…")
        started = time.monotonic()
        workspace.read_graph()
        if workspace.failed:
            self.window_log_message(t.LogMessageParams(t.MessageType.Warning, workspace.failed))
            self.tell_state(workspace, "failed", workspace.failed)
        else:
            said = f"Ready: {workspace.repository} read in {time.monotonic() - started:.0f} s."
            self.window_log_message(t.LogMessageParams(t.MessageType.Info, said))
            self.tell_state(workspace, "ready", said)
        for limit in [*workspace.limits, *workspace.graph_limits]:
            self.window_log_message(t.LogMessageParams(t.MessageType.Info, limit))
        self._refresh(workspace)

    def tell_state(self, workspace, state, words):
        """`dthorga/state` to the editor, for a status it can show; an editor that does not know the message ignores it."""
        if self._stop.is_set():
            return
        try:
            self.protocol.notify(STATE, {"folder": str(workspace.root), "repository": workspace.repository, "state": state,
                                         "words": words})
        except Exception:               # noqa: BLE001 - the editor may be gone: the log has said it already
            pass

    def _look(self):
        while not self._stop.wait(LOOK_EVERY):
            for workspace in list(self.workspaces.values()):
                if workspace.due():
                    workspace.rebuilt()
                    workspace.read_graph()
                    self._refresh(workspace)

    def _refresh(self, workspace):
        """After the graph was read: lenses asked again, and the findings worked out and sent."""
        if self._stop.is_set():
            return
        try:
            self.workspace_code_lens_refresh(None)
        except Exception:               # noqa: BLE001 - a client that cannot refresh lenses asks again by itself
            pass
        self.publish_findings(workspace)

    def publish_findings(self, workspace):
        try:
            found = workspace.findings()
        except Exception as error:      # noqa: BLE001
            self.window_log_message(t.LogMessageParams(t.MessageType.Warning, f"The kit's findings were not read: {error}"))
            return
        if self._stop.is_set():
            return
        for limit in getattr(workspace, "finding_limits", []):
            self.window_log_message(t.LogMessageParams(t.MessageType.Info, limit))
        now = set()
        for relative, items in found.items():
            uri = (workspace.root / relative).as_uri()
            now.add(uri)
            lines = _lines(workspace.root / relative)
            self.text_document_publish_diagnostics(t.PublishDiagnosticsParams(uri=uri, diagnostics=[
                _diagnostic(item, lines) for item in items]))
        for uri in self.published - now:
            owner, _relative = self.workspace_for(uri)
            if owner is workspace:
                self.text_document_publish_diagnostics(t.PublishDiagnosticsParams(uri=uri, diagnostics=[]))
        self.published = (self.published - {u for u in self.published if self.workspace_for(u)[0] is workspace}) | now

    # ------------------------------------------------ text

    def text(self, uri):
        try:
            return self.workspace.get_text_document(uri).source
        except Exception:               # noqa: BLE001 - a file the editor has not opened: read from disk
            path = path_of(uri)
            try:
                return path.read_text(encoding="utf-8", errors="replace") if path else ""
            except OSError:
                return ""

    def place(self, uri, position):
        """(workspace, relative, text, line from 1, column in characters from 0) of an LSP position."""
        workspace, relative = self.workspace_for(uri)
        if workspace is None:
            return None
        text = self.text(uri)
        lines = text.split("\n")
        line_text = lines[position.line] if position.line < len(lines) else ""
        return workspace, relative, text, position.line + 1, from_utf16(line_text, position.character)


def _lines(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        return []


def _range(lines, line, column=0, length=0):
    """An LSP range from a line from 1 and a column in characters; a length of 0 takes the rest of the line."""
    index = max(0, line - 1)
    text = lines[index] if index < len(lines) else ""
    start = to_utf16(text, column)
    end = to_utf16(text, column + length) if length else len(text.encode("utf-16-le")) // 2
    return t.Range(t.Position(index, start), t.Position(index, max(start, end)))


def _diagnostic(item, lines):
    return t.Diagnostic(range=_range(lines, item["line"], item.get("column", 0), item.get("length", 0)),
                        message=item["message"], severity=SEVERITY.get(item["severity"], t.DiagnosticSeverity.Information),
                        source=item["source"], code=item.get("code"))


def _location(workspace, place, cache):
    file = place["file"]
    if file not in cache:
        cache[file] = _lines(workspace.root / file)
    return t.Location(uri=(workspace.root / file).as_uri(),
                      range=_range(cache[file], place["line"], place.get("column", 0), place.get("length", 0) or 0))


def _spot(workspace, place, cache):
    """A place as plain editor positions, for a custom message: {uri, file, line, character, endCharacter, text}, line from 0;
    `text` is the line itself, trimmed, so a list of places can show what each says."""
    location = _location(workspace, place, cache)
    lines = cache[place["file"]]
    index = location.range.start.line
    return {"uri": location.uri, "file": place["file"], "line": index, "character": location.range.start.character,
            "endCharacter": location.range.end.character,
            "text": (lines[index].strip() if index < len(lines) else "")[:160]}


def handoffs(environ=None):
    """The answer to `dthorga/handoffs`: the queue as `queue-list --all --json` gives it, each with `give`, the prompt as an editor
    hands it over (`design_queue.to_give`)."""
    where = design_queue.folder(environ)
    said = design_queue.listed(where, *design_queue.read_all(where))
    return {**said, "handoffs": [{**h, "slice": h["slice"] or "In your own words", "give": design_queue.to_give(h)} for h in said["handoffs"]]}


def take_handoff(wanted, by, environ=None):
    """The answer to `dthorga/takeHandoff`: `queue-take`'s, {"ok", "handoff"} or {"ok": False, "refusal"}."""
    try:
        return {"ok": True, "handoff": design_queue.take(design_queue.folder(environ), wanted, by)}
    except (design_queue.QueueError, OSError) as refused:
        return {"ok": False, "refusal": str(refused)}


def handoff_record(wanted, environ=None):
    """The answer to `dthorga/handoffRecord`: `design_queue.record_places`, each record as {file, uri} and each place as an editor's
    position ({row, uri, file, line, character, endCharacter, text}, from 0), or {"ok": False, "refusal"}."""
    try:
        said = design_queue.record_places(design_queue.folder(environ), wanted, environ)
    except (design_queue.QueueError, OSError) as refused:
        return {"ok": False, "refusal": str(refused)}
    root, cache = Path(said["root"]).resolve(), {}
    places = []
    for place in said["places"]:
        file = place["record"]
        if file not in cache:
            cache[file] = _lines(root / file)
        spot = _range(cache[file], place["line"] + 1, place["column"], len(place["row"]))
        places.append({"row": place["row"], "file": file, "uri": (root / file).as_uri(), "line": spot.start.line,
                       "character": spot.start.character, "endCharacter": spot.end.character, "text": place["text"]})
    return {"ok": True, "repository": said["repository"], "slice": said["slice"], "places": places, "missing": said["missing"],
            "records": [{"file": r, "uri": (root / r).as_uri()} for r in said["records"]]}


def notes(environ=None):
    """The answer to `dthorga/notes` (1.340.0): the open screen notes as `screen-notes list --json` gives them, each with `give`, the
    words an editor hands to a session (`screen_notes.to_give`)."""
    where = screen_notes.folder(environ)
    found = screen_notes.notes(where)
    return {"folder": str(where), "open": len(found), "notes": [{**n, "give": screen_notes.to_give(n)} for n in found]}


def build(workspace_factory=Workspace, environ=None):
    """The server, every feature registered."""
    server = Link(workspace_factory, environ)

    @server.feature(t.INITIALIZE)
    def initialize(ls, params):
        options = params.initialization_options or {}
        ls.editor = str(_get(options, "editor", "editor") or "editor")[:40]
        ls.game = _get(options, "game") or None
        ls.follow = bool(_get(options, "followAlong", True))
        folders = [path_of(f.uri) for f in (params.workspace_folders or [])]
        if not folders and params.root_uri:
            folders = [path_of(params.root_uri)]
        ls._folders = [f for f in folders if f]

    @server.feature(t.INITIALIZED)
    def initialized(ls, _params):
        ls.open_workspaces(getattr(ls, "_folders", []))

    @server.feature(t.WORKSPACE_DID_CHANGE_WORKSPACE_FOLDERS)
    def folders_changed(ls, params):
        ls.open_workspaces([path_of(f.uri) for f in params.event.added if path_of(f.uri)])

    @server.feature(t.TEXT_DOCUMENT_DID_SAVE)
    def saved(ls, params):
        workspace, _relative = ls.workspace_for(params.text_document.uri)
        if workspace:
            workspace.saved()

    @server.feature(t.TEXT_DOCUMENT_DOCUMENT_SYMBOL)
    @server.thread()
    def outline(ls, params):
        uri = params.text_document.uri
        workspace, relative = ls.workspace_for(uri)
        if workspace is None:
            return []
        text = ls.text(uri)
        lines = text.split("\n")
        symbols = []
        for item in workspace.outline(relative, text):
            kind = SYMBOL_KINDS.get(OUTLINE.get(item["kind"], item["kind"]), t.SymbolKind.Object)
            whole = t.Range(_range(lines, item["line"]).start, _range(lines, item["end"]).end)
            pick = _range(lines, item["line"], item["column"], len(item["name"]))
            symbols.append(t.DocumentSymbol(name=item["name"], kind=kind, range=whole, selection_range=pick,
                                            detail=item["kind"]))
        return symbols

    @server.feature(t.TEXT_DOCUMENT_DEFINITION)
    @server.thread()
    def definition(ls, params):
        found = ls.place(params.text_document.uri, params.position)
        if not found:
            return None
        workspace, relative, text, line, column = found
        cache = {}
        return [_location(workspace, place, cache) for place in workspace.definition(relative, text, line, column)] or None

    @server.feature(t.TEXT_DOCUMENT_REFERENCES)
    @server.thread()
    def references(ls, params):
        found = ls.place(params.text_document.uri, params.position)
        if not found:
            return None
        workspace, relative, text, line, column = found
        cache = {}
        return [_location(workspace, place, cache) for place in
                workspace.references(relative, text, line, column, params.context.include_declaration)] or None

    @server.feature(t.TEXT_DOCUMENT_HOVER)
    @server.thread()
    def hover(ls, params):
        found = ls.place(params.text_document.uri, params.position)
        if not found:
            return None
        workspace, relative, text, line, column = found
        card = workspace.hover(relative, text, line, column)
        if not card:
            return None
        return t.Hover(contents=t.MarkupContent(kind=t.MarkupKind.Markdown, value=card))

    @server.feature(t.TEXT_DOCUMENT_CODE_LENS, t.CodeLensOptions(resolve_provider=True))
    @server.thread()
    def lenses(ls, params):
        uri = params.text_document.uri
        workspace, relative = ls.workspace_for(uri)
        if workspace is None:
            return []
        lines = ls.text(uri).split("\n")
        return [t.CodeLens(range=_range(lines, item["line"], 0, 1),
                           data={"root": str(workspace.root), "node": item["id"]}) for item in workspace.lenses(relative)]

    @server.feature(t.CODE_LENS_RESOLVE)
    @server.thread()
    def lens(ls, item):
        data = item.data if isinstance(item.data, dict) else {}
        workspace = ls.workspaces.get(Path(data.get("root", "")).resolve()) if data.get("root") else None
        if workspace is None or not data.get("node"):
            item.command = t.Command(title="D'thorga: this folder is not open now", command="")
            return item
        said = workspace.lens(data["node"])
        item.command = t.Command(title=said["title"], command=OPEN_COMMAND if said["address"] else "",
                                 arguments=[{"root": data["root"], "node": data["node"]}] if said["address"] else None)
        return item

    @server.feature(HERE)
    @server.thread()
    def here(ls, params):
        """What the editor's side panel shows for a place: `knowledge.Workspace.here`, its places as editor positions
        ({uri, line, character, endCharacter}, from 0), or {"outside": true} for a file in no open folder."""
        uri = _get(params, "uri")
        workspace, _relative = ls.workspace_for(uri) if uri else (None, None)
        if workspace is None:
            return {"outside": True}
        position = t.Position(int(_get(params, "line", 0) or 0), int(_get(params, "character", 0) or 0))
        _workspace, relative, text, line, column = ls.place(uri, position)
        said = workspace.here(relative, text, line, column)
        cache = {}
        for key in ("declared", "named"):
            said[key] = [_spot(workspace, place, cache) for place in said[key]]
        if said["thing"] and said["thing"].get("file"):
            said["thing"]["at"] = _spot(workspace, {"file": said["thing"]["file"], "line": said["thing"]["line"]}, cache)
        return said

    @server.feature(HANDOFFS)
    @server.thread()
    def queued(ls, _params):
        return handoffs(ls.environ)

    @server.feature(NOTES)
    @server.thread()
    def noted(ls, _params):
        return notes(ls.environ)

    @server.feature(TAKE_HANDOFF)
    @server.thread()
    def taken(ls, params):
        return take_handoff(str(_get(params, "id", "") or ""), str(_get(params, "by", "") or ""), ls.environ)

    @server.feature(HANDOFF_RECORD)
    @server.thread()
    def recorded(ls, params):
        return handoff_record(str(_get(params, "id", "") or ""), ls.environ)

    @server.feature(t.WORKSPACE_SYMBOL)
    @server.thread()
    def symbols(ls, params):
        found = []
        for workspace in list(ls.workspaces.values()):
            cache = {}
            for item in workspace.symbols(params.query):
                found.append(t.SymbolInformation(
                    name=item["name"], kind=SYMBOL_KINDS.get(OUTLINE.get(item["kind"], item["kind"]), t.SymbolKind.Object),
                    location=_location(workspace, {"file": item["file"], "line": item["line"]}, cache),
                    container_name=workspace.repository))
        return found

    @server.command(OPEN_COMMAND)
    @server.thread()
    def open_in_companion(ls, *arguments):
        """Writes `open.json` for the place named: a thing (from a lens) or a place in a file (from the editor's command)."""
        argument = arguments[0] if arguments else {}
        node, workspace = _get(argument, "node"), None
        if node:
            workspace = ls.workspaces.get(Path(_get(argument, "root", "")).resolve())
        elif _get(argument, "uri"):
            workspace, relative = ls.workspace_for(_get(argument, "uri"))
            if workspace:
                thing = workspace.thing_at(relative, int(_get(argument, "line", 0) or 0) + 1)
                node = thing["id"] if thing else None
        if workspace is None:
            return _said(ls, "This file is not in a folder the D'thorga Editor Link has open.")
        target = workspace.address(node)
        if not target:
            return _said(ls, f"{workspace.repository} is not on D'thorga Companion's games list, so Companion has no page for it.")
        companion.open_request(ls.editor, target, ls.environ)
        if not companion.folder(ls.environ).parent.is_dir():
            return _said(ls, "D'thorga Companion has never run on this computer, so nothing will open it.")
        return {"written": True, "address": target}

    @server.feature(FOLLOWING)
    def following(ls, params):
        if not ls.follow:
            return
        uri = _get(params, "uri")
        workspace, relative = ls.workspace_for(uri) if uri else (None, None)
        if workspace is None:
            return
        line = int(_get(params, "line", 0) or 0) + 1
        column = int(_get(params, "character", 0) or 0) + 1
        threading.Thread(target=_follow, args=(ls, workspace, relative, line, column), daemon=True).start()

    @server.feature(t.SHUTDOWN)
    def shutdown(ls, _params):
        ls._stop.set()

    return server


_FOLLOW_LOCK = threading.Lock()
_LAST = {"key": None, "at": 0.0}


def _follow(ls, workspace, relative, line, column):
    """Writes `following.json`; the same place twice within a second is written once."""
    thing = workspace.thing_at(relative, line)
    key = (str(workspace.root), relative, line, (thing or {}).get("id"))
    with _FOLLOW_LOCK:
        if key == _LAST["key"] and time.monotonic() - _LAST["at"] < 1.0:
            return
        _LAST.update(key=key, at=time.monotonic())
    try:
        companion.following(ls.editor, workspace.repository, workspace.game, relative, line, column, thing, ls.environ)
    except OSError as error:
        ls.window_log_message(t.LogMessageParams(t.MessageType.Warning, f"Could not tell D'thorga Companion the place: {error}"))


def _said(ls, words):
    ls.window_show_message(t.ShowMessageParams(t.MessageType.Info, words))
    return {"written": False, "message": words}


def keep_protocol_streams():
    """The editor's two pipes, kept for the server alone; standard input and output then point at nothing, so a program the server
    starts (git, the names reader) can neither read the editor's messages nor write into the protocol. Found on Windows, 5 Dec
    2026: a git that inherited the input pipe waited on it for as long as pygls was reading from it, so a lens never came back."""
    in_fd, out_fd = os.dup(0), os.dup(1)            # duplicates are never inherited (PEP 446)
    null = os.open(os.devnull, os.O_RDWR)
    os.dup2(null, 0)
    os.dup2(null, 1)
    os.close(null)
    if sys.platform == "win32":                     # what a child inherits on Windows is the process's standard handles
        import ctypes
        import msvcrt
        kernel = ctypes.windll.kernel32
        kernel.SetStdHandle(-10, msvcrt.get_osfhandle(0))
        kernel.SetStdHandle(-11, msvcrt.get_osfhandle(1))
    sys.stdout = sys.stderr                         # a stray print goes to the editor's log, never into the protocol
    return os.fdopen(in_fd, "rb"), os.fdopen(out_fd, "wb")


def serve(stdin=None, stdout=None, workspace_factory=Workspace, environ=None):
    if stdin is None and stdout is None:
        stdin, stdout = keep_protocol_streams()
    build(workspace_factory, environ).start_io(stdin, stdout)
