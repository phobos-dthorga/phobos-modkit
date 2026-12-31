"""Who goes next in a line of waiting runs: only the order, with no file, clock or process in it (1.365.0; phobos-companion's
docs/session-coordination.md, SC28 to SC38). claims_run.py keeps the line and asks here.

An entry is a dict: `id` (else `who`), `who`, `joined` (its number, lower is earlier), `after` (what it waits for), `lands` (the versions it
brings), and optionally `more` (another run of its session is coming), `passedBy`, `marked` (the owner put it next) and `alive`
(False: its place is kept, but nobody is there to take a turn), and `lets` (1.384.0, slice sc-s13: what it lets go first out of courtesy).

**A courtesy is no wait.** It gives way to what it names only while that one stands in the line and could go now. Once that one fails, leaves or
is not running, or waits for something itself, the courtesy is over by itself. The owner's mark goes before it.

What an entry waits for is a version ("rimworld-framework 0.1015.0"), met once the world holds that version or a newer one, or another's
name, met once that one's run has passed. The world is {"passed": [names], "landed": {product: version}}.

The order, each rule deciding only what the one before left open: a stated wait is never overtaken; the owner's mark; one passed three
times by later joiners; the lower version of one product; the one most others wait for; the longest wait.

The rules were first run in the design's mock-up. fixtures/claims-line/rules.js holds them as it had them, and
tests/test_claims_line.py checks that both give the same answers over the same random lines.
"""
from __future__ import annotations

PASSED_LIMIT = 3
PUT_NEXT, PATIENT, WAITED_FOR, LOWER_VERSION, LONGEST = "put-next", "patient", "waited-for", "lower-version", "longest"
AWAY, WAITS = "away", "waits"


def number(version):
    """A version as numbers to compare, or None when it is not one."""
    parts = str(version).split(".")
    return tuple(int(p) for p in parts) if len(parts) > 1 and all(p.isdecimal() for p in parts) else None


def split(wait):
    """(product, version) of what is waited for or brought; the version is None for a name."""
    product, _, last = str(wait).rpartition(" ")
    return (product, last) if product and number(last) else (str(wait), None)


def older(a, b):
    """Whether version a comes before b."""
    x, y = number(a), number(b)
    size = max(len(x), len(y))
    return x + (0,) * (size - len(x)) < y + (0,) * (size - len(y))


def identity(entry):
    return entry.get("id") or entry["who"]


def is_met(wait, world):
    if wait in world["passed"]:
        return True
    product, version = split(wait)
    held = world["landed"].get(product) if version else None
    return bool(held) and not older(held, version)


def unmet(entry, world):
    """What an entry still waits for."""
    return [w for w in entry.get("after") or () if not is_met(w, world)]


def bringer(wait, line):
    """The entry that will bring what is waited for, or None: the one named (its last run, when it has several), or the one that lands
    that version or the lowest newer one."""
    named = [e for e in line if e["who"] == wait]
    if named:
        return next((e for e in named if not e.get("more")), named[0])
    product, version = split(wait)
    if version is None:
        return None
    best = None
    for entry in line:
        for lands in entry.get("lands") or ():
            brought, at = split(lands)
            if brought == product and at and not older(at, version) and (best is None or older(at, best[1])):
                best = (entry, at)
    return best[0] if best else None


def waiters_on(entry, line, world):
    """How many runs of other sessions wait for this one, straight or through others. A session's own next run counts for nothing, or
    queueing it would put the session ahead of everybody (30 Dec 2026)."""
    seen, looking = {}, [entry]
    while looking:
        one = looking.pop()
        for other in line:
            if other is one or identity(other) in seen:
                continue
            if any(bringer(w, line) is one for w in unmet(other, world)):
                seen[identity(other)] = other
                looking.append(other)
    return sum(other["who"] != entry["who"] for other in seen.values())


def ring(entry, line, world):
    """The circle this entry would close, as names from it back to it, or None. One that lands a newer version of what it waits for does not
    bring that itself (31 Dec 2026: 0.240.0 waited for 0.239.0, and was in a circle with itself once 0.239.0 had its turn)."""
    everyone = [e for e in line if identity(e) != identity(entry)] + [entry]

    def walk(one, path):
        for wait in unmet(one, world):
            following = bringer(wait, [e for e in everyone if e is not one or e["who"] == wait])
            if following is None:
                continue
            if following is entry:
                return [e["who"] for e in path] + [entry["who"]]
            if any(following is e for e in path):
                continue
            found = walk(following, path + [following])
            if found:
                return found
        return None

    return walk(entry, [entry])


def let_past(entry, line, world):
    """What an entry gives way to right now: those it named that stand in the line and could go this moment."""
    found = []
    for wait in entry.get("lets") or ():
        other = bringer(wait, [e for e in line if identity(e) != identity(entry)])
        if other and other.get("alive") is not False and not unmet(other, world) and all(other is not f for f in found):
            found.append(other)
    return found


def pick(line, world):
    """(the entry that goes next, (why, a count or None)), or None when nobody can go."""
    free = [e for e in line if e.get("alive") is not False and not unmet(e, world)]
    if not free:
        return None

    def first(entries):
        return min(entries, key=lambda e: e["joined"])

    marked = [e for e in free if e.get("marked")]
    if marked:
        return first(marked), (PUT_NEXT, None)
    # Two that each let the other go first would hold each other for ever: the courtesy is then left out.
    free = [e for e in free if not let_past(e, line, world)] or free
    patient = [e for e in free if (e.get("passedBy") or 0) >= PASSED_LIMIT]
    if patient:
        return first(patient), (PATIENT, PASSED_LIMIT)

    def waits_for_lower(entry):
        """Whether another that can go brings a lower version of a product this one brings."""
        for product, version in map(split, entry.get("lands") or ()):
            for other in free:
                if other is not entry and any(p == product and older(v, version) for p, v in map(split, other.get("lands") or ())):
                    return True
        return False

    # Two products numbered crosswise could hold everybody: the rule is then left out.
    left = [e for e in free if not waits_for_lower(e)] or free
    counts = {identity(e): waiters_on(e, line, world) for e in left}
    most = max(counts.values())
    best, longest = first([e for e in left if counts[identity(e)] == most]), first(free)
    if best is longest and most == 0:
        why = (LONGEST, None)
    elif most > 0 and len(left) > 1:
        why = (WAITED_FOR, most)
    elif longest is not best and waits_for_lower(longest):
        why = (LOWER_VERSION, None)
    else:
        why = (LONGEST, None)
    return best, why


def passed_over(chosen, line, world):
    """The entries a turn goes past: able to go, and joined before the one that got it. One that let it go first was not passed."""
    return [e for e in line if e is not chosen and e["joined"] < chosen["joined"] and not unmet(e, world)
            and all(other is not chosen for other in let_past(e, line, world))]


def after_pass(entry, world):
    """The world once an entry's run has passed and landed what it brings."""
    landed = dict(world["landed"])
    for product, version in map(split, entry.get("lands") or ()):
        if version and (product not in landed or older(landed[product], version)):
            landed[product] = version
    return {"passed": [*world["passed"], *([] if entry.get("more") else [entry["who"]])], "landed": landed}


def forecast(line, world, running=None):
    """The whole line in the order it will go if every run passes, then those that cannot go yet: [(entry, why, stuck)]."""
    world = after_pass(running, world) if running else world
    copies = [({**e}, e) for e in line]
    rest, own = [c for c, _ in copies], {id(c): e for c, e in copies}
    found = []
    while True:
        chosen = pick(rest, world)
        if chosen is None:
            break
        entry, why = chosen
        for other in passed_over(entry, rest, world):
            other["passedBy"] = (other.get("passedBy") or 0) + 1
        rest = [e for e in rest if e is not entry]
        found.append((own[id(entry)], why, False))
        world = after_pass(entry, world)
    # One that others wait for stands above them, so what holds everybody up is read first.
    # (Not list.sort: Python empties a list while it sorts it, and the count looks at the whole of it.)
    for entry in sorted(rest, key=lambda e: (-waiters_on(e, rest, world), e["joined"])):
        why = (AWAY, None) if entry.get("alive") is False else (WAITS, unmet(entry, world)[0])
        found.append((own[id(entry)], why, True))
    return found


def words(why):
    """A reason as the board says it."""
    kind, detail = why
    return {PUT_NEXT: "the owner put it next", PATIENT: f"passed {detail} times, so it goes first",
            WAITED_FOR: f"{detail} {'other waits' if detail == 1 else 'others wait'} for it",
            LOWER_VERSION: "its version number comes first", LONGEST: "the longest wait of those left",
            AWAY: "its place is kept", WAITS: f"waits for {detail}"}[kind]
