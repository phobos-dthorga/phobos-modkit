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

The folders are walked once for every guard, and what the guards found in a file is kept until the file, or the words of a guard
that reads it, changes (1.314.0). Exceptions are judged afresh every time.

Matching is by text, never by meaning. It only reads.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
import fnmatch
import json
from pathlib import Path
import re

from .. import filepieces
from ..remembered import digest
from . import languages

CONFIG = Path("config") / "code-guards.json"
SKIPPED_PARTS = {"obj", "bin", ".git", ".vs", "node_modules", "external", ".local"}
# What a file's matches depend on besides the file and the guards' words: raised when the blanking or the matching changes.
WAY = 1
PIECES = "code-guards"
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
    return sorted({name for names in filepieces.matching(root, globs, SKIPPED_PARTS).values() for name in names})


def _matched(files, wanted):
    """{relative: [[guard's place in the file's list, line, the line as written]]} for each file."""
    read = {}
    for relative, path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        language = languages.for_path(relative)
        views, starts, lines, seen, hits = {}, None, None, set(), []
        for place, guard in enumerate(wanted[relative]):
            view = "strings" if guard.strings else "code"
            if view not in views:
                views[view] = text if language is None else (language.uncommented if guard.strings else language.blank)(text)
            for found in guard.pattern.finditer(views[view]):
                if starts is None:
                    starts = [0] + [at + 1 for at, char in enumerate(text) if char == "\n"]
                    lines = text.split("\n")
                number = bisect_right(starts, found.start())
                if (place, number) in seen:                 # one line, one finding, however often it matches
                    continue
                seen.add((place, number))
                hits.append([place, number, lines[number - 1].strip()])
        read[relative] = hits
    return read


def check(root: Path, guards, pieces=None) -> Result:
    """Every place a guard's pattern matches outside its exceptions. Each file is read and blanked once, whatever guards read it.
    `pieces`, a filepieces.Pieces, keeps what was found in each file until it or its guards' words change."""
    root = Path(root)
    result = Result(guards)
    under = filepieces.matching(root, [pattern for guard in guards for pattern in guard.files], SKIPPED_PARTS)
    wanted = {}
    for guard in guards:
        for relative in {name for pattern in guard.files for name in under[pattern]}:
            wanted.setdefault(relative, []).append(guard)
    result.files = len(wanted)
    files = [(relative, root / relative) for relative in sorted(wanted)]
    if pieces is None:
        read = _matched(files, wanted)
    else:
        words = {}                                       # most files are read by one of a few sets of guards
        def also(relative):
            key = tuple(guard.id for guard in wanted[relative])
            if key not in words:
                words[key] = digest([[g.pattern.pattern, g.strings] for g in wanted[relative]])
            return words[key]
        read = pieces.read(files, lambda changed: _matched(changed, wanted), also)
    used = set()                                         # (guard id, exception path) that excused a hit
    for relative, _ in files:
        if languages.for_path(relative) is None:
            result.unread.append(relative)
        for place, number, text in read[relative]:
            guard = wanted[relative][place]
            hit = Hit(guard.id, relative, number, text)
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
