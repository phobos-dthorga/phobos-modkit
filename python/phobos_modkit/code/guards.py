"""Code guards: a repository's "one place" rules, each a pattern its code must not hold outside the shared place. Game-free.

After a rule has been gathered into one shared place (a helper, a service, a constant), a new copy of it written elsewhere is the
same fault coming back (the owner's question of 1 Dec 2026, after a day of merging repeated rules in phobos-rimworld's mods: "Any
way we can automate the findings within our toolkit?"; and their card: a guard finding a new copy fails the gate). The rules are
the repository's own file, `config/code-guards.json`, never this module:

- `guards`: each an `id`, the `rule` in one plain sentence, the shared place to `use` instead, a regular expression (`pattern`),
  the file globs it applies to (`files`), and an `except` list of paths (globs), each with its required `why`.
- A pattern is matched over the whole file with comments and literals blanked, so a word in a comment or a string never trips it,
  and a pattern may span lines. `"strings": true` keeps string and character literals (comments are still blanked), for a guard
  that must see one, such as a refusal shaped `return "Key"`.

Matching is by text, never by meaning. It only reads.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
import fnmatch
import json
from pathlib import Path
import re

from . import languages

CONFIG = Path("config") / "code-guards.json"
SKIPPED_PARTS = {"obj", "bin", ".git", ".vs", "node_modules", "external", ".local"}
KEYS = ("id", "rule", "use", "pattern", "files")


class GuardsError(ValueError):
    """A guard file that cannot be used; the words say why."""


@dataclass
class Guard:
    id: str
    rule: str
    use: str
    pattern: re.Pattern
    files: list
    strings: bool = False
    exceptions: list = field(default_factory=list)      # each {"path": glob, "why": text}


@dataclass
class Hit:
    guard: str
    path: str         # relative to the root, forward slashes
    line: int
    text: str         # the line as written, trimmed


@dataclass
class Result:
    guards: list
    files: int = 0
    hits: list = field(default_factory=list)            # new copies: these fail
    excused: list = field(default_factory=list)         # (Hit, why) inside an exception
    stale: list = field(default_factory=list)           # {"guard", "path", "why"}: an exception that excuses nothing now
    unread: list = field(default_factory=list)          # files no language row reads, matched as written


def load(root: Path, path: Path | None = None) -> tuple[dict, list]:
    """(the file as read, its guards); GuardsError when it is missing or malformed."""
    path = Path(path) if path else root / CONFIG
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GuardsError(f"{_shown(root, path)} does not exist: a repository opts in by writing it "
                          "(docs/code-guards.md)") from None
    except json.JSONDecodeError as fault:
        raise GuardsError(f"{_shown(root, path)} is not JSON: {fault}") from None
    entries = config.get("guards")
    if not isinstance(entries, list):
        raise GuardsError(f"{_shown(root, path)} has no \"guards\" list")
    guards, seen = [], set()
    for number, entry in enumerate(entries, 1):
        missing = [key for key in KEYS if not entry.get(key)]
        if missing:
            raise GuardsError(f"guard {entry.get('id') or number} lacks {', '.join(missing)}")
        if entry["id"] in seen:
            raise GuardsError(f"two guards are called {entry['id']}")
        seen.add(entry["id"])
        try:
            pattern = re.compile(entry["pattern"], re.MULTILINE)
        except re.error as fault:
            raise GuardsError(f"guard {entry['id']}: its pattern is not a regular expression: {fault}") from None
        files = entry["files"] if isinstance(entry["files"], list) else [entry["files"]]
        exceptions = []
        for exception in entry.get("except", []):
            if not isinstance(exception, dict) or not exception.get("path") or not str(exception.get("why", "")).strip():
                raise GuardsError(f"guard {entry['id']}: every exception needs a \"path\" and a \"why\"")
            exceptions.append({"path": exception["path"], "why": exception["why"]})
        guards.append(Guard(entry["id"], entry["rule"], entry["use"], pattern, files, bool(entry.get("strings")), exceptions))
    return config, guards


def _shown(root, path):
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return str(path)


def _matches(relative, pattern):
    """Whether a relative path matches a glob: `**/` crosses folders, a bare folder name or path takes everything under it."""
    pattern = pattern.replace("\\", "/").strip("/")
    if relative == pattern or relative.startswith(pattern + "/"):
        return True
    if fnmatch.fnmatchcase(relative, pattern):
        return True
    return "**/" in pattern and fnmatch.fnmatchcase(relative, pattern.replace("**/", ""))


def files_under(root: Path, globs) -> list[str]:
    """Every file under root matching one of the globs, as sorted relative paths; build and private folders are skipped."""
    root = Path(root)
    found = set()
    for pattern in globs:
        for path in root.glob(pattern):
            if path.is_file():
                relative = path.relative_to(root).as_posix()
                if SKIPPED_PARTS.isdisjoint(relative.split("/")[:-1]):
                    found.add(relative)
    return sorted(found)


def check(root: Path, guards) -> Result:
    """Every place a guard's pattern matches outside its exceptions. Each file is read and blanked once, whatever guards read it."""
    root = Path(root)
    result = Result(guards)
    wanted = {}
    for guard in guards:
        for relative in files_under(root, guard.files):
            wanted.setdefault(relative, []).append(guard)
    result.files = len(wanted)
    used = set()                                         # (guard id, exception path) that excused a hit
    for relative in sorted(wanted):
        text = (root / relative).read_text(encoding="utf-8", errors="replace")
        language = languages.for_path(relative)
        if language is None:
            result.unread.append(relative)
        views, starts, lines, seen = {}, None, None, set()
        for guard in wanted[relative]:
            view = "strings" if guard.strings else "code"
            if view not in views:
                views[view] = text if language is None else (language.uncommented if guard.strings else language.blank)(text)
            for found in guard.pattern.finditer(views[view]):
                if starts is None:
                    starts = [0] + [at + 1 for at, char in enumerate(text) if char == "\n"]
                    lines = text.split("\n")
                number = bisect_right(starts, found.start())
                if (guard.id, number) in seen:              # one line, one finding, however often it matches
                    continue
                seen.add((guard.id, number))
                hit = Hit(guard.id, relative, number, lines[number - 1].strip())
                excuse = next((e for e in guard.exceptions if _matches(relative, e["path"])), None)
                if excuse is None:
                    result.hits.append(hit)
                else:
                    result.excused.append((hit, excuse["why"]))
                    used.add((guard.id, excuse["path"]))
    for guard in guards:
        for exception in guard.exceptions:
            if (guard.id, exception["path"]) not in used:
                result.stale.append({"guard": guard.id, "path": exception["path"], "why": exception["why"]})
    return result
