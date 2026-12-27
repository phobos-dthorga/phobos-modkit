"""C# connections: exact from the assemblies the repository builds, placed in its source; by name from the source where none is built.

The assemblies are found by the projects in the repository: each .csproj's AssemblyName (or its file name), and the newest .dll of
that name anywhere in the repository outside obj folders. The kit's assembly reader (`calls`, `patches`) reads them without
loading or running them. A method's place in the source comes from the kit's C# scanner, matched by full name.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .. import assemblies, filepieces
from ..code import scan
from . import BY_NAME, Node, source_files, walked

LANGUAGE = "csharp"
# What each file gave is kept until it changes (1.314.0, filepieces.py). Each number is raised when that reading changes: what the
# scanner finds in a source file, and what the assembly reader says of an assembly.
SOURCE_WAY = 1
BUILT_WAY = 2        # 2 (1.342.3): an assembly that could not be read is never kept as one with nothing in it
SOURCE_PIECES = "connections-csharp"
BUILT_PIECES = "connections-assemblies"
SKIPPED_BASES = {"System.Object", "System.ValueType", "System.Enum", "System.MulticastDelegate", ""}
_ASSEMBLY_NAME = re.compile(r"<AssemblyName>\s*([^<$]+?)\s*</AssemblyName>")
_CALL = re.compile(r"\b([A-Za-z_]\w*)\s*(?:<[^<>()]*>)?\s*\(")
_ACCESSORS = {"get_": "property", "set_": "property", "add_": "event", "remove_": "event"}
# .NET's own library: strings, lists, maths. Calls into it are most of any program's calls and say nothing about how its parts fit
# together, so they are left out (the game's engine and other mods stay).
_PLATFORM_ASSEMBLIES = ("System", "mscorlib", "netstandard", "Microsoft.")
# Unreadable assemblies named in a limit, and the most of a reason it gives.
NAMED_UNREAD = 3
REASON_LENGTH = 300


def platform(type_name, assembly):
    return (type_name or "").startswith("System.") or (assembly or "").startswith(_PLATFORM_ASSEMBLIES)


def _projects(root):
    return [path for _, path in source_files(root, (".csproj",))]


def assembly_names(root):
    found = []
    for project in _projects(root):
        text = project.read_text(encoding="utf-8", errors="replace")
        named = _ASSEMBLY_NAME.search(text)
        found.append(named.group(1) if named else project.stem)
    return sorted(set(found))


def built_assemblies(root):
    """The newest built .dll of each of the repository's projects, outside obj folders."""
    return walked(("built", str(root)), lambda: _built_assemblies(root))


def _built_assemblies(root):
    wanted = {name.lower(): name for name in assembly_names(root)}
    newest = {}
    for folder, folders, files in os.walk(root):
        folders[:] = [f for f in folders if f not in {".git", "obj", "node_modules", ".local", "external"} and not f.startswith(".")]
        for name in files:
            stem = name[:-4].lower() if name.lower().endswith(".dll") else None
            if stem in wanted:
                path = Path(folder) / name
                if stem not in newest or path.stat().st_mtime > newest[stem].stat().st_mtime:
                    newest[stem] = path
    return sorted(newest.values())


def inputs(root):
    return [p for _, p in source_files(root, (".cs",))] + built_assemblies(root)


def node_id(type_name, member=None):
    return f"cs:{type_name}" + (f".{member}" if member else "")


def member_of(type_name, il_name):
    """The source's name for a compiled member, and its kind: get_Label is the property Label, .ctor the constructor."""
    if il_name == ".ctor":
        return type_name.rsplit(".", 1)[-1], "constructor"
    if il_name == ".cctor":
        return "static constructor", "constructor"
    for prefix, kind in _ACCESSORS.items():
        if il_name.startswith(prefix) and len(il_name) > len(prefix):
            return il_name[len(prefix):], kind
    return il_name, "method"


def _run(tool, command, paths):
    handle, listing = tempfile.mkstemp(prefix="phobos-connections-", suffix=".txt")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write("\n".join(str(p) for p in paths))
        result = subprocess.run([str(tool), command, "@" + listing], capture_output=True, check=False)
    finally:
        os.remove(listing)
    if result.returncode != 0:
        raise RuntimeError(f"The assembly reader failed: {(result.stderr or b'').decode('utf-8', 'replace')[-500:]}")
    return [json.loads(line) for line in result.stdout.decode("utf-8").splitlines() if line.strip()]


def _scanned(files):
    """{relative: [[full name, first line, last line, kind]]} of each file's declarations."""
    read = {}
    for relative, path in files:
        try:
            found = scan.declarations(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        except Exception:  # noqa: BLE001 (a file the scanner cannot read still leaves the rest)
            found = []
        read[relative] = [[d.full, d.start, d.end, d.kind] for d in found if d.kind != "namespace"]
    return read


def _source_map(root, environ=None, settings=None):
    """Every declaration in the repository's C# source by full name: (file, first line, last line, kind)."""
    places, files = {}, source_files(root, (".cs",))
    read = filepieces.Pieces(SOURCE_PIECES, root, SOURCE_WAY, environ, settings).read(files, _scanned)
    for relative, _ in files:
        for full, start, end, kind in read.get(relative, ()):
            places.setdefault(full, (relative, start, end, kind))
    return places


def _read_assemblies(root, tool, dlls, environ=None, settings=None):
    """What the assembly reader says of each assembly: ([calls record], [patches record], {assembly: why it could not be read}), the
    records in the assemblies' order. An assembly is read without looking at the others, so each one's records are its own. One that
    could not be read (still being written by a build, held by another program) has no records, and is asked about again next time."""
    unread = {}

    def work(files):
        paths = [path for _, path in files]
        records = zip(_run(tool, "calls", paths), _run(tool, "patches", paths), strict=True)
        given = {}
        for (name, _), pair in zip(files, records, strict=True):
            error = next((record["error"] for record in pair if record.get("error")), None)
            if error:
                unread[name] = error
            else:
                given[name] = list(pair)
        return given
    files = [(path.relative_to(root).as_posix(), path) for path in dlls]
    read = filepieces.Pieces(BUILT_PIECES, root, BUILT_WAY, environ, settings).read(files, work)
    names = [name for name, _ in files if name in read]
    return [read[name][0] for name in names], [read[name][1] for name in names], unread


def _place(node, places):
    found = places.get(node.id[3:])
    if found:
        node.file, node.line, node.end = found[0], found[1], found[2]
    return node


def read(root, graph, environ=None, settings=None):
    root = Path(root)
    if not source_files(root, (".cs",)) and not _projects(root):
        return None
    places = _source_map(root, environ, settings)
    dlls = built_assemblies(root)
    if not dlls:
        read_source(root, graph, places)
        return f"{BY_NAME} (nothing built was found)"
    try:
        tool = assemblies.ensure_reader(environ)
        calls, patches, unread = _read_assemblies(root, tool, dlls, environ, settings)
        why = None if calls else _unread_words(unread)
    except (assemblies.ReaderError, RuntimeError, OSError, ValueError) as error:
        why = _reason(error)
    if why is None:
        read_built(graph, calls, patches, places)
        how = f"exact, from {_assemblies(len(calls))}"
        if unread:
            how += f"; {len(unread)} could not be read"
            graph.limits.append(f"{len(unread)} of the {_assemblies(len(dlls))} could not be read, so what its code calls, uses and "
                                f"patches is missing here: {_unread_words(unread)}.")
        return how
    # The source still gives the shape, by name, but never as if that were all there is (1.342.3).
    read_source(root, graph, places)
    graph.limits.append(f"The C# here was read by name from the source, because the {_assemblies(len(dlls))} could not be read: "
                        f"{why}. Calls to properties, to the game and to other mods, fields used, overrides and patches are missing.")
    return f"{BY_NAME} (the {_assemblies(len(dlls))} could not be read)"


def _assemblies(count):
    return f"{count} built assembl{'y' if count == 1 else 'ies'}"


def _unread_words(unread):
    named = [f"{name} ({_reason(error)})" for name, error in list(unread.items())[:NAMED_UNREAD]]
    more = len(unread) - len(named)
    return ", ".join(named) + (f" and {more} more" if more else "")


def _reason(error):
    """A failure in one line: a build's first error where it names one, else its first words."""
    text = str(error).strip()
    named = re.search(r"\berror\b[^:\n]*:[^\n]*", text)
    said = named.group() if named else (text.splitlines() or [type(error).__name__])[0]
    return said[:REASON_LENGTH].rstrip(" .:")


def read_built(graph, call_records, patch_records, places):
    ours = {t["name"] for record in call_records for t in record.get("types", [])}
    # Read once for every virtual method (1.147.1): made afresh for each, they took ten seconds on a large repository.
    bases = {t["name"]: t["base"] for record in call_records for t in record.get("types", [])}
    declared = {(m["type"], m["name"]) for record in call_records for m in record.get("methods", [])}

    def member_node(type_name, il_name, assembly=None):
        name, kind = member_of(type_name, il_name)
        member_id = node_id(type_name, name)
        if type_name in ours:
            node = graph.nodes.get(member_id) or graph.add(_place(Node(member_id, f"{_short(type_name)}.{name}", kind, LANGUAGE,
                                                                       owner=node_id(type_name)), places))
            graph.link(node_id(type_name), member_id, "holds")
            return node
        graph.ensure(node_id(type_name), _short(type_name), "type", LANGUAGE, assembly=assembly or None)
        node = graph.ensure(member_id, f"{_short(type_name)}.{name}", kind, LANGUAGE, owner=node_id(type_name), assembly=assembly or None)
        graph.link(node_id(type_name), member_id, "holds")
        return node

    for record in call_records:
        assembly = record.get("assembly")
        for t in record.get("types", []):
            type_node = graph.add(_place(Node(node_id(t["name"]), _short(t["name"]), t["kind"], LANGUAGE, assembly=assembly,
                                              owner=_outer(t["name"], ours)), places))
            if type_node.owner:
                graph.link(type_node.owner, type_node.id, "holds")
            for base in [t["base"], *t["interfaces"]]:
                if base not in SKIPPED_BASES and not platform(base, None):
                    if base not in ours:
                        graph.ensure(node_id(base), _short(base), "type", LANGUAGE)
                    graph.link(type_node.id, node_id(base), "builds-on")
        for m in record.get("methods", []):
            if m["type"] not in ours:
                continue
            caller = member_node(m["type"], m["name"])
            for call in m.get("calls", []):
                if platform(call["type"], call.get("assembly")) and call["type"] not in ours:
                    continue
                if call["type"] in ours:
                    graph.link(caller.id, member_node(call["type"], call["name"]).id, "calls")
                elif call["type"]:
                    graph.link(caller.id, member_node(call["type"], call["name"], call.get("assembly")).id, "calls")
            for used in m.get("fields", []):
                if platform(used["type"], used.get("assembly")) and used["type"] not in ours:
                    continue
                field_id = node_id(used["type"], used["name"])
                if used["type"] in ours:
                    graph.add(_place(Node(field_id, f"{_short(used['type'])}.{used['name']}", "field", LANGUAGE,
                                          owner=node_id(used["type"])), places))
                    graph.link(node_id(used["type"]), field_id, "holds")
                else:
                    graph.ensure(field_id, f"{_short(used['type'])}.{used['name']}", "field", LANGUAGE, assembly=used.get("assembly"))
                graph.link(caller.id, field_id, "uses")
            if m.get("virtual"):
                _link_override(graph, bases, declared, m, caller, ours, member_node)
    for record in patch_records:
        for patch in record.get("patches", []):
            if not patch.get("targetType") or not patch.get("targetMember") or not patch.get("patchClass"):
                continue
            target_name = patch["targetMember"]
            if patch.get("methodType") == "Getter":
                target_name = f"get_{target_name}"
            elif patch.get("methodType") == "Setter":
                target_name = f"set_{target_name}"
            patch_node = member_node(patch["patchClass"], patch["patchMethod"])
            target = member_node(patch["targetType"], target_name)
            graph.link(patch_node.id, target.id, "patches")


def _link_override(graph, bases, declared, method, caller, ours, member_node):
    """A virtual method overrides its base type's method of the same name: exact within the repository, by name outside it.
    `bases` maps each of our types to its base; `declared` holds every (type, method) our code declares.

    A type is known here by its name without its type parameters, so `Net<T> : Net` reads as a type that is its own base: each name is
    looked at once (1.308.1; the walk never ended, and held the lock every other reading waited for)."""
    base = bases.get(method["type"])
    seen = {method["type"]}
    while base and base not in SKIPPED_BASES and base not in seen:
        seen.add(base)
        if base in ours:
            if (base, method["name"]) in declared:
                graph.link(caller.id, member_node(base, method["name"]).id, "overrides")
                return
            base = bases.get(base)
        else:
            graph.link(caller.id, member_node(base, method["name"]).id, "overrides", exact=False)
            return


def read_source(root, graph, places):
    """By name: types and members from the source, and a call wherever a member's body names a method only one or two types declare."""
    by_name = {}
    for full, (file, start, end, kind) in places.items():
        owner, _, name = full.rpartition(".")
        node = graph.add(Node(node_id(full), f"{_short(owner)}.{name}" if owner else name, kind, LANGUAGE, file, start, end,
                              owner=node_id(owner) if owner in places else None))
        if node.owner:
            graph.link(node.owner, node.id, "holds", exact=True)
        if kind in ("method", "constructor"):
            by_name.setdefault(name, []).append(node.id)
    texts = {}
    for full, (file, start, end, kind) in places.items():
        if kind not in ("method", "constructor", "property"):
            continue
        if file not in texts:
            texts[file] = scan.blank((Path(root) / file).read_text(encoding="utf-8", errors="replace")).splitlines()
        body = "\n".join(texts[file][start - 1:end])
        for called in set(_CALL.findall(body)):
            targets = by_name.get(called, [])
            if 0 < len(targets) <= 2:
                for target in targets:
                    graph.link(node_id(full), target, "calls", exact=False)


def _short(type_name):
    return type_name.rsplit(".", 1)[-1]


def _outer(type_name, ours):
    outer = type_name.rsplit(".", 1)[0] if "." in type_name else None
    return node_id(outer) if outer in ours else None


def declared_in(text, relative):
    """Every declaration in a C# file's text, as (id, first line, last line): for what a commit's changed lines changed."""
    return [(node_id(d.full), d.start, d.end) for d in scan.declarations(text) if d.kind != "namespace"]
