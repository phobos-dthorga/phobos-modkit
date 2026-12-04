"""Where some mods' own code could be made to cost less, from one sampled recording (1.174.0; the owner's yes, 4 Dec 2026).

A recording's busiest methods list one cost many times over: a method, its caller and that caller's caller, each with the same time.
Here every sample with a frame of the mods' code on it is counted once, at the innermost such frame, and methods that are one piece
of work are folded into one cost. So the costs never overlap, and they add up to the mods' whole.

Each cost says what it waits on (a lock, a method of the game's, or its own sums), where its code is in the repository now, whether
that code changed after the version recorded, and the repository's own note about it. Game-free: a game's adapter gives the
recording, its ticking samples and how long a tick took, and each repository gives its notes.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
import fnmatch
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from . import changes
from .code import index as code_index
from .report import Ref, Report, Table
from .sampling import LIBRARY, MOD, RUNTIME, method_matcher

FOLD_SHARE = 0.5                    # a callee holding half its caller's time or more is the same piece of work as its caller
SOLE_SHARE = 0.8                    # and only when four fifths of the callee's own time arrives through that caller
SMALL_SHARE = 0.03                  # a callee under 3 % of everything listed is folded into its caller, however little of it it is
OUTSIDE_SHARE = 0.01                # a method waited in is listed when it holds 1 % of the mods' time or more
MOSTLY_IN, PART_SHARE = 3, 0.1      # a piece of work names its three busiest methods, of a tenth of its time each or more
NOTES_FILE = Path("config") / "performance-notes.json"
OWN_WORK = "its own work"
ALLOCATING = "making objects"
NOT_FOUND = "not found"

# .NET's own ways of waiting for a lock and of making objects: game-free, as sampling's DOTNET_THREADS. ReaderWriterLockSlim and
# friends wait in these too.
_LOCKS = [method_matcher(p) for p in ("System.Threading.Monitor.Enter*", "System.Threading.Monitor.TryEnter*",
                                      "System.Threading.Monitor.Exit*", "System.Threading.Lock.*", "System.Threading.SpinWait.*",
                                      "System.Threading.SpinLock.*", "System.Threading.ReaderWriterLockSlim.*")]
_MAKERS = [method_matcher(p) for p in ("System.Runtime.CompilerServices.CastHelpers.*New*", "System.GC.AllocateNew*",
                                       "System.Runtime.CompilerServices.RuntimeHelpers.*Alloc*", "System.RuntimeType.CreateInstance*",
                                       "System.Runtime.CompilerServices.InitHelpers.*New*", "*.RhpNew*", "*.JIT_New*")]
_PASSED = (RUNTIME, LIBRARY)


class SavingsError(RuntimeError):
    pass


@dataclass
class Cost:
    """One piece of work of the mods': the method it starts at, and the methods folded into it."""
    method: str                                             # where it starts: the outermost method folded in
    owner: object
    ticking: float = 0.0                                    # ms on the thread while ticking
    other: float = 0.0                                      # ms on it outside ticking (drawing, windows)
    methods: dict = field(default_factory=dict)             # method -> ms of its own, what it waits in included
    waits: dict = field(default_factory=dict)               # what it waits on -> ms
    callers: dict = field(default_factory=dict)             # the mods' methods that call it -> ms, "" for none of theirs
    places: dict = field(default_factory=dict)              # method -> Place or None, for `method` and the busiest ones
    changed: str = ""                                       # what changed after the version recorded, in words
    note: str = ""                                          # the repository's own words about it

    @property
    def total(self):
        return self.ticking + self.other

    @property
    def busiest(self):
        """[(method, ms)] holding a tenth of it each, the busiest first, MOSTLY_IN at most; always the busiest one."""
        ordered = sorted(self.methods.items(), key=lambda kv: (-kv[1], kv[0]))
        return ordered[:1] + [kv for kv in ordered[1:MOSTLY_IN] if kv[1] >= PART_SHARE * self.total]


@dataclass(frozen=True)
class Place:
    root: Path
    path: str
    start: int
    end: int
    others: int = 0                                         # more declarations of the name (overloads, partial parts)

    @property
    def text(self):
        return f"{self.path}:{self.start}" + (f" (+{self.others})" if self.others else "")


# ---- Names ----

_LOCAL = re.compile(r"<(?P<method>[^<>]+)>(?:b|g)__")
_STATE = re.compile(r"<(?P<method>[^<>]+)>d__\d+$")
# An interface's member written out in full: Type.System.Collections.Generic.ICollection<T>.CopyTo is Type's CopyTo.
_EXPLICIT = re.compile(r"^(.+?)\.System\.(?:\w+\.)*I[A-Z]\w*(?:<[^<>]*>)?\.(\w+)$")
_ARITY = re.compile(r"`\d+")
_BRACKETS = re.compile(r"\[[^\[\]]*\]")


def source_name(method):
    """A method's name as its source has it: a lambda, a local function or an iterator's step is the method it is written in, a
    property's getter is the property, a constructor is its type's name twice, and a generic's arity is gone."""
    name, before = method, None
    while name != before:                   # what a generic was made with can hold brackets of its own: innermost first
        name, before = _BRACKETS.sub("", name), name
    name = _EXPLICIT.sub(r"\1.\2", _ARITY.sub("", name))
    static = re.sub(r"\.<\.cctor>b__.*$", "..cctor", name)
    if static != name:
        name = static
    type_name, _, member = _split(name)
    parts = type_name.split("+")
    while parts and parts[-1].startswith("<"):
        state = _STATE.match(parts[-1])
        if state:
            member = state.group("method")
        parts.pop()
    local = _LOCAL.match(member)
    if local:
        member = local.group("method")
    owner = ".".join(p for p in parts if p)
    if member in (".ctor", ".cctor"):
        return f"{owner}.{owner.rsplit('.', 1)[-1]}"
    for prefix in ("get_", "set_", "add_", "remove_"):
        if member.startswith(prefix):
            member = member[len(prefix):]
    return f"{owner}.{member}" if owner else member


def _split(name):
    for tail in (".ctor", ".cctor"):
        if name.endswith("." + tail):
            return name[:-len(tail) - 1], ".", tail
    cut = name.find(".<")
    if cut > 0 and "+" not in name[cut:]:
        return name[:cut], ".", name[cut + 1:]
    return name.rpartition(".")


def short(method):
    """Type.Method of a full name, for a table's cell."""
    return ".".join(source_name(method).split(".")[-2:])


# ---- Finding the costs ----

def ours_matcher(pattern):
    wanted = pattern.lower()
    return lambda owner: owner.kind == MOD and fnmatch.fnmatchcase(owner.name.lower(), wanted)


def _is_lock(method):
    return any(m(method) for m in _LOCKS)


def _wait_of(rec, below):
    """(what a sample waits on, the method outside the mods it is in or "", whether at a lock) for the nodes below the mods'
    innermost frame, innermost first. What it waits on is the game's or another mod's method the mods' code called; a lock, or the
    making of an object, is said with the method it happens in."""
    methods = [rec.frames[rec.frame_of[n]][2] for n in below]
    foreign = [i for i, n in enumerate(below) if rec.owner_of_frame(rec.frame_of[n]).kind not in _PASSED]
    where = methods[foreign[0]] if foreign else ""
    called = short(methods[foreign[-1]]) if foreign else ""
    inside = methods[:foreign[0]] if foreign else methods
    locked = any(_is_lock(m) for m in inside)
    if locked or any(m(name) for name in inside for m in _MAKERS):
        what = "a lock" if locked else ALLOCATING
        if not where:
            return ("a lock of its own" if locked else ALLOCATING), "", locked
        return (f"{called} ({what} in {short(where)})" if called != short(where) else f"{what} in {called}"), where, locked
    return called or OWN_WORK, where, False


def _site(rec, node, ours, memo):
    """(the mods' methods on a stack, innermost first and each once; their owners; what it waits on; the method waited in; whether at a
    lock), or None."""
    if node in memo:
        return memo[node]
    ups = rec.nodes_up(node)
    at = next((i for i, n in enumerate(ups) if ours(rec.owner_of_frame(rec.frame_of[n]))), None)
    if at is None:
        memo[node] = None
        return None
    chain, owners = [], {}
    for n in ups[at:]:
        method, owner = rec.method_at(n)
        if ours(owner):
            name = source_name(method)
            if name not in owners:
                chain.append(name)
                owners[name] = owner
    memo[node] = (tuple(chain), owners, *_wait_of(rec, ups[:at]))
    return memo[node]


def find(rec, samples, ticking_nodes, ours):
    """(costs, waited in): every cost of the mods' in samples, largest first, and the methods outside them that they wait in, as
    {method: (Owner, ms, {one of the mods' methods: ms}, ms of it at a lock)}. ticking_nodes are the nodes sampled while ticking."""
    memo, owners = {}, {}
    own = defaultdict(lambda: [0.0, 0.0])                   # method -> [ticking ms, other ms] innermost
    whole = defaultdict(float)                              # method -> ms anywhere on the stack
    edges = defaultdict(lambda: defaultdict(float))         # callee -> {caller of the mods': ms}
    waits = defaultdict(lambda: defaultdict(float))
    outside = {}
    for node, _, ms in samples:
        site = _site(rec, node, ours, memo)
        if site is None:
            continue
        chain, chain_owners, wait, where, locked = site
        owners.update(chain_owners)
        own[chain[0]][0 if node in ticking_nodes else 1] += ms
        waits[chain[0]][wait] += ms
        for i, method in enumerate(chain):
            whole[method] += ms
            edges[method][chain[i + 1] if i + 1 < len(chain) else ""] += ms
        if where:
            row = outside.setdefault(where, [0.0, defaultdict(float), 0.0])
            row[0] += ms
            row[1][chain[0]] += ms
            row[2] += ms if locked else 0.0
    everything = sum(a + b for a, b in own.values())
    head = _fold(whole, edges, everything)
    costs = {}
    for method in sorted(whole):
        top = head[method]
        cost = costs.setdefault(top, Cost(top, owners[top]))
        cost.ticking += own[method][0]
        cost.other += own[method][1]
        spent = sum(own[method])
        if spent:
            cost.methods[method] = spent
            for wait, ms in waits[method].items():
                cost.waits[wait] = cost.waits.get(wait, 0.0) + ms
    for top, cost in costs.items():
        cost.callers = dict(edges[top])
    found = sorted((c for c in costs.values() if c.total > 0), key=lambda c: (-c.total, c.method))
    return found, {m: (_owner_of(rec, m), row[0], dict(row[1]), row[2]) for m, row in outside.items()}


def _owner_of(rec, method):
    if not hasattr(rec, "_savings_owners"):
        rec._savings_owners = {}
        for frame, (_, _, name, _) in rec.frames.items():
            rec._savings_owners.setdefault(name, rec.owner_of_frame(frame))
    return rec._savings_owners.get(method)


def _fold(whole, edges, everything):
    """{method: the outermost method it is folded into}: up through the one caller nearly all its time comes from, while the two are
    one piece of work or the callee is too small to be worth a row of its own."""
    up = {}
    for method, callers in edges.items():
        caller = max(callers, key=lambda c: (callers[c], c))
        if not caller or callers[caller] < SOLE_SHARE * whole[method]:
            continue
        if whole[method] >= FOLD_SHARE * whole[caller] or whole[method] < SMALL_SHARE * everything:
            up[method] = caller
    heads = {}
    for method in whole:
        seen, at = [method], method
        while at in up and up[at] not in seen:
            at = up[at]
            seen.append(at)
        # Methods that call each other round in a ring all stop at the same one: the ring's first by name.
        heads[method] = min(seen[seen.index(up[at]):]) if at in up else at
    return heads


# ---- The code as it is now ----

class Sources:
    """The repositories' own code: where a method is, what changed in it after a version, and their notes."""

    def __init__(self, roots, cache):
        self.roots = [Path(r) for r in roots]
        self.notes = [note for root in self.roots for note in load_notes(root)]
        self._indexes = [(root, code_index.ensure(code_index.Corpus(root.name, root / "src" if (root / "src").is_dir() else root),
                                                  cache)[0]) for root in self.roots]
        self._abouts, self._versions, self._dirty, self._heads = {}, {}, {}, {}

    def place(self, method):
        """Where a method (as source_name gives it) is declared now, or None."""
        for root, index in self._indexes:
            base = "src/" if (root / "src").is_dir() else ""
            hits = [h for h in code_index.resolve(index, root.name, method) if h.kind != "namespace"]
            if hits:
                hit = hits[0]
                return Place(root, base + hit.path, hit.start, hit.end, len(hits) - 1)
        return None

    def note(self, methods):
        """The first note whose pattern matches one of the methods, or ""."""
        for pattern, text in self.notes:
            matches = method_matcher(pattern)
            if any(matches(m) for m in methods):
                return text
        return ""

    def changed(self, place, mod, version):
        """What happened to a declaration after the version recorded, in words; "" when there is no telling."""
        if place is None or not version:
            return ""
        since = self.version_commit(place.root, mod, version)
        if not since:
            return ""
        dirty = self._edited(place)
        if since == self._head(place.root):                    # git cannot follow lines through no commits
            return "file edited, not committed" if dirty else "no"
        try:
            text = changes.git(place.root, "log", "--no-patch", "--format=%h", f"-L{place.start},{place.end}:{place.path}",
                               f"{since}..HEAD")
        except changes.ChangesError:
            return "file edited, not committed" if dirty else ""    # its lines are not HEAD's while it is edited
        commits = [line for line in text.split() if line]
        if commits:
            return f"changed since ({len(commits)}, last {commits[0]})"
        return "file edited, not committed" if dirty else "no"

    def _head(self, root):
        if root not in self._heads:
            self._heads[root] = changes.git(root, "rev-parse", "HEAD", check=False).strip()
        return self._heads[root]

    def _edited(self, place):
        key = (place.root, place.path)
        if key not in self._dirty:
            self._dirty[key] = bool(changes.git(place.root, "status", "--porcelain", "--", place.path, check=False).strip())
        return self._dirty[key]

    def version_commit(self, root, mod, version):
        """The commit that gave a mod the version recorded: the first to write it into the mod's About.xml. None when not found."""
        key = (root, mod, version)
        if key not in self._versions:
            about = self._about(root, mod)
            found = changes.git(root, "log", "--format=%H", f"-S<modVersion>{version}</modVersion>", "--", about,
                                check=False).split() if about else []
            self._versions[key] = found[-1] if found else None
        return self._versions[key]

    def _about(self, root, mod):
        if root not in self._abouts:
            found = {}
            listed = changes.git(root, "ls-files", "--", "*About/About.xml", check=False).splitlines()
            for path in listed:
                try:
                    name = ET.parse(root / path).getroot().findtext("name")
                except (OSError, ET.ParseError):
                    continue
                if name:
                    found.setdefault(name.strip(), path)
            self._abouts[root] = found
        return self._abouts[root].get(mod)


def load_notes(root):
    """[(method pattern, text)] from a repository's config/performance-notes.json; [] without one."""
    path = Path(root) / NOTES_FILE
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [(_text(n, "method"), _text(n, "note")) for n in data["notes"]]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SavingsError(f'{path.name} of {Path(root).name} could not be read: it holds {{"notes": [{{"method": "Type.Method", '
                           f'"note": "words"}}]}} ({error}).') from None


def _text(note, key):
    value = note[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be words")
    return value.strip()


def locate(costs, sources, versions):
    """Adds to each cost where its code is, whether it changed after the version recorded, and the repository's note."""
    for cost in costs:
        cost.places = {name: sources.place(name) for name in [cost.method, *(m for m, _ in cost.busiest)]}
        version = versions.get(cost.owner.name, "")
        told = {name: sources.changed(place, cost.owner.name, version) for name, place in cost.places.items()}
        news = [(name, text) for name, text in told.items() if text not in ("no", "")]
        if news:
            cost.changed = "; ".join(f"{short(name)}: {text}" if len(told) > 1 else text for name, text in news)
        else:
            cost.changed = "no" if all(text == "no" for text in told.values()) else ""
        cost.note = sources.note(list(cost.methods) + [cost.method])
    return costs


# ---- The report ----

HOW_COUNTED = ("Each sample counts once, at the innermost method of these mods on the stack, so the rows never overlap and add up to the "
               "whole. A method and its callers that are one piece of work are one row: **starts at** the outermost, **mostly in** "
               "those with the most time of their own. Time their code spends in the game's or another mod's method counts here, where "
               "**Caused by** may give it to the other mod, so this share can be the larger.")
LOCK_NOTE = ("A lock's share is an upper limit: a sample lands where the runtime can stop the thread, and a lock is such a place.")
CHANGED_NOTE = ("**Changed since** compares with the commit that first gave the mod its recorded version, so a change made under that "
                "version but after it was built shows too. The methods named are looked at, not everything they call.")


def _pct(part, whole):
    return f"{100 * part / whole:.1f}%" if whole else "0.0%"


def _waits_text(cost, shown=2):
    ordered = sorted(cost.waits.items(), key=lambda kv: (-kv[1], kv[0]))
    return ", ".join(f"{name} {100 * ms / cost.total:.0f}%" for name, ms in ordered[:shown])


def _mostly_text(cost):
    """The busiest methods with their share and where each is in the source: 'RadioNet.Recompute 40% (src/Net.cs:517)'."""
    parts = []
    for method, ms in cost.busiest:
        place = cost.places.get(method)
        where = f" ({place.text})" if place else f" ({NOT_FOUND})" if cost.places else ""
        name = "itself" if method == cost.method else short(method)
        parts.append(f"{name} {100 * ms / cost.total:.0f}%{where}")
    return ", ".join(parts)


def build_report(title, costs, waited, top, whole_ms, ticking_ms, per_tick, caveat, notes=(), packages=None):
    """(report, data). ticking_ms is all the ticking recorded, the game's included; per_tick turns ms of ticking into ms a tick, or
    is None when the recording does not know its ticks."""
    everything, ticking = sum(c.total for c in costs), sum(c.ticking for c in costs)
    report = Report(title, [
        f"**{_pct(ticking, ticking_ms)} of ticking**" + (f", {per_tick(ticking):.2f} ms a tick" if per_tick else "")
        + f", and {_pct(everything - ticking, whole_ms)} of the main thread outside ticking (drawing and open windows), in "
        f"{len(costs):,} pieces of work. {HOW_COUNTED}", caveat, *notes])
    packages = packages or {}
    rows, refs = [], []
    for cost in costs[:top]:
        rows.append((short(cost.method), f"{per_tick(cost.ticking):.3f}" if per_tick else "-", _pct(cost.ticking, ticking_ms),
                     _pct(cost.other, whole_ms), _mostly_text(cost), _waits_text(cost), cost.changed or "-"))
        refs.append({0: Ref("method", cost.method, of=cost.owner.name, of_kind=cost.owner.kind),
                     4: Ref("method", cost.busiest[0][0], of=cost.owner.name, of_kind=cost.owner.kind)})
    table = Table(["Starts at", "ms a tick", "Of ticking", "Outside ticking", "Mostly in", "Waits on", "Changed since"],
                  rows, len(costs), widths={4: 400, 5: 250, 6: 200}, refs=refs)
    report.section("What could cost less, largest first", LOCK_NOTE, CHANGED_NOTE, table)
    noted = [c for c in costs[:top] if c.note]
    if noted:
        report.section("Notes the repository keeps on these", Table(["Starts at", "Note"], [(short(c.method), c.note) for c in noted],
                                                                   widths={1: 300}))
    shared = sorted(((m, row) for m, row in waited.items() if row[1] >= OUTSIDE_SHARE * everything and len(row[2]) > 1),
                    key=lambda kv: (-kv[1][1], kv[0]))
    rows = []
    for method, (owner, ms, by, lock) in shared[:top]:
        leading = sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))
        rows.append((short(method), owner.name if owner else "-", _pct(ms, everything), _pct(lock, ms), f"{len(by):,}",
                     ", ".join(f"{short(m)} {_pct(v, ms)}" for m, v in leading[:3])))
    report.section("Waited in from several places (already counted in the rows above)",
                   "One answer, such as asking once and keeping it, may serve every method listed beside it.",
                   Table(["Method", "Whose", "Of these mods' time", "At a lock", "Methods of ours", "The busiest of them"], rows,
                         len(shared), widths={5: 200}))
    return report, {
        "ticking_share": round(ticking / ticking_ms, 5) if ticking_ms else 0.0,
        "ms_a_tick": round(per_tick(ticking), 4) if per_tick else None, "pieces": len(costs),
        "costs": [{"method": c.method, "mod": c.owner.name, "package": packages.get(c.owner.name, ""), "code": _place_json(c.places.get(c.method)),
                   "busiest": [{"method": m, "share": round(ms / c.total, 3), "code": _place_json(c.places.get(m))} for m, ms in c.busiest],
                   "ms_a_tick": round(per_tick(c.ticking), 4) if per_tick else None,
                   "ticking_share": round(c.ticking / ticking_ms, 5) if ticking_ms else 0.0,
                   "outside_share": round(c.other / whole_ms, 5) if whole_ms else 0.0,
                   "waits": {k: round(v / c.total, 3) for k, v in sorted(c.waits.items(), key=lambda kv: (-kv[1], kv[0]))[:5]},
                   "changed": c.changed, "note": c.note}
                  for c in costs[:top]]}


def _place_json(place):
    return None if place is None else {"repository": place.root.name, "path": place.path, "line": place.start, "end": place.end}
