"""What each mod has in a save, and what removing it would lose (1.158.0; the owner's card of 29 Nov 2026, "Save explorer: each
mod in a save", for D'thorga Companion; its `docs/save-explorer.md`, "What each mod has in this save").

A save holds kinds by the name the game saved them as (a Def's name). Each is put down to the mod that first defines it, from the
installed mods' Def index: the original definition, not a later mod that changes it, since removing the changer leaves the kind.
A kind no Def file defines counts for the first mod whose patch adds it whole (1.185.0: before, such kinds were wrongly
listed as left behind). What no installed mod defines either way is "not in your mods now": what a removed mod left behind.
The game's and the world's saved state
(components) is put down to a mod by its class's namespace against the mods' assemblies, a match by name, said as such.

Whether removing a mod is safe is read from what it has in the save, as far as the save shows: a mod that only adds code or
changes others' Defs has nothing here and loses the save nothing, though removing it may still change how the game plays.

How much room each mod takes (1.225.0, save sizes; the owner's choice of 6 Dec 2026): the bytes of each thing nothing holds,
for the mod behind its kind, so a pawn's gear counts once, in the pawn; the bytes of each mod's kept state and places on the
world map, less any thing inside them. A building's storage filter counts in the building's size, and is also said apart,
since it is the game's way of saving a list of allowed items rather than anything the mod chose to keep.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
import fnmatch
import json
from pathlib import Path
import sqlite3

from ... import sizes
from ... import xml_parts
from ...report import Fact, Ref, Report, Section, Table

MADE_IN_CODE = Path(__file__).with_name("made-in-code.json")

# What the save holds, each read by the kind of Def it names: (key, words, Def type, query giving each def and how many).
KINDS = (
    ("things", "Things", "ThingDef",
     "SELECT def, COUNT(*) FROM thing WHERE def IS NOT NULL AND id NOT IN (SELECT id FROM pawn) GROUP BY def"),
    ("people", "People, animals and vehicles", "ThingDef",
     "SELECT t.def, COUNT(*) FROM pawn p JOIN thing t ON t.id = p.id WHERE t.def IS NOT NULL GROUP BY t.def"),
    ("conditions", "Health conditions", "HediffDef", "SELECT def, COUNT(*) FROM hediff WHERE def IS NOT NULL GROUP BY def"),
    ("traits", "Traits", "TraitDef", "SELECT def, COUNT(*) FROM trait WHERE def IS NOT NULL GROUP BY def"),
    ("memories", "Memories", "ThoughtDef", "SELECT def, COUNT(*) FROM memory WHERE def IS NOT NULL GROUP BY def"),
    ("places", "Places on the world map", "WorldObjectDef",
     "SELECT def, COUNT(*) FROM world_object WHERE def IS NOT NULL GROUP BY def"),
    ("factions", "Factions", "FactionDef", "SELECT def, COUNT(*) FROM faction WHERE def IS NOT NULL GROUP BY def"),
)
KIND_WORDS = {key: words for key, words, _, _ in KINDS}
KIND_WORDS["state"] = "Kept state"
ONE = {"things": "thing", "people": "person, animal or vehicle", "conditions": "health condition", "traits": "trait",
       "memories": "memory", "places": "place on the world map"}


def _counted(key, count):
    """"1 thing", "3 things": a count with its words, one or many."""
    return f"{count:,} {ONE[key] if count == 1 else KIND_WORDS[key].lower()}"
GONE = "not in your mods now"
STATE = "state"                                 # the game's and the world's components: a mod's saved state
# Kinds the game makes itself from another as it loads (a corpse, a blueprint, a frame): each counts for its base kind's mod.
# Techprints are made from research projects, psytrainers from psycasts and neurotrainers from skills (1.185.0: the game's
# own Def generators, read November 2026; before, they were listed as left behind).
IMPLIED_PREFIXES = ("Corpse_", "Blueprint_Install_", "Blueprint_", "Frame_", "Meat_", "Techprint_", "Psytrainer_",
                    "Neurotrainer_")
# The game and its expansions, which the Def index knows by package ID only.
GAME_NAMES = {"ludeon.rimworld": "RimWorld", "ludeon.rimworld.royalty": "Royalty", "ludeon.rimworld.ideology": "Ideology",
              "ludeon.rimworld.biotech": "Biotech", "ludeon.rimworld.anomaly": "Anomaly", "ludeon.rimworld.odyssey": "Odyssey"}


def base_of(name):
    """The kind an implied one is made from (Corpse_Human: Human), or None when it is not implied."""
    for prefix in IMPLIED_PREFIXES:
        if name.startswith(prefix) and len(name) > len(prefix):
            return name[len(prefix):]
    return None
TOP_DEFS = 40                                   # kinds listed for one mod


def patch_added_rows(defs, sql, params=()):
    """Rows of the Def index's patch_def (Defs a patch adds whole, 1.185.0), or none from an index without it."""
    try:
        return defs.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        return []


def _mod_named(mod, package):
    return GAME_NAMES.get((package or "").lower()) or mod or package, package or ""


def owners_of(defs, def_types):
    """{(Def type, def name): (mod name, package ID)}: the mod that first defines each, its original definition. A Def no
    file defines counts for the first mod whose patch adds it whole (our bombs' cases, added only under Combat Extended)."""
    if defs is None:
        return {}
    marks = ",".join("?" * len(def_types))
    found = {}
    for def_type, name, mod, package in defs.execute(
            f"""SELECT d.def_type, d.def_name, m.name, m.package_id FROM def d JOIN mod m ON m.position = d.mod_position
                WHERE d.def_type IN ({marks}) AND d.def_name IS NOT NULL AND d.abstract = 0
                ORDER BY d.mod_position""", tuple(def_types)):
        found.setdefault((def_type, name), _mod_named(mod, package))
    for def_type, name, mod, package in patch_added_rows(defs, f"""
            SELECT p.def_type, p.def_name, m.name, m.package_id FROM patch_def p JOIN mod m ON m.position = p.mod_position
            WHERE p.def_type IN ({marks}) ORDER BY p.mod_position, p.id""", tuple(def_types)):
        found.setdefault((def_type, name), _mod_named(mod, package))
    return found


def owners_by_name(defs):
    """{def name: (mod name, package ID)} over every kind of Def, the first to define each: for kinds a mod saves as its own
    kind of Def (Vehicle Framework's VehicleDef for a vehicle a ThingDef would name), a match by name."""
    if defs is None:
        return {}
    found = {}
    for name, mod, package in defs.execute(
            """SELECT d.def_name, m.name, m.package_id FROM def d JOIN mod m ON m.position = d.mod_position
               WHERE d.def_name IS NOT NULL AND d.abstract = 0 ORDER BY d.mod_position"""):
        found.setdefault(name, _mod_named(mod, package))
    for name, mod, package in patch_added_rows(defs, """
            SELECT p.def_name, m.name, m.package_id FROM patch_def p JOIN mod m ON m.position = p.mod_position
            ORDER BY p.mod_position, p.id"""):
        found.setdefault(name, _mod_named(mod, package))
    return found


def labels_of(defs, def_types):
    """{(Def type, def name): its label as the winning definition gives it, or as a patch that adds it gives it}."""
    if defs is None:
        return {}
    marks = ",".join("?" * len(def_types))
    labels = {(t, n): label for t, n, label in patch_added_rows(defs, f"""
        SELECT def_type, def_name, label FROM patch_def WHERE def_type IN ({marks}) AND label IS NOT NULL
        ORDER BY mod_position DESC, id DESC""", tuple(def_types))}
    labels.update({(t, n): label for t, n, label in defs.execute(
        f"SELECT def_type, def_name, label FROM def WHERE def_type IN ({marks}) AND wins = 1 AND label IS NOT NULL",
        tuple(def_types))})
    return labels


def labels_by_name(defs, names):
    """{def name: label} over every kind of Def, the winning definition's: for a kind a mod saves as its own kind of Def (a
    vehicle's VehicleDef), whose label labels_of does not look in."""
    if defs is None or not names:
        return {}
    names = sorted(names)
    found = {}
    for i in range(0, len(names), 500):
        chunk = names[i:i + 500]
        found.update(defs.execute(f"""SELECT def_name, label FROM def WHERE wins = 1 AND label IS NOT NULL
                                       AND def_name IN ({",".join("?" * len(chunk))})""", chunk).fetchall())
    return found


def state_owner(cls, assemblies):
    """The mod a component's class belongs to, by its namespace against the mods' assembly names, or None. `assemblies` is
    {lower-case assembly stem: mod name}. A match by name, not a certainty."""
    if not cls:
        return None
    first = cls.split(".", 1)[0].lower()
    if first in ("verse", "rimworld"):
        return None
    if first in assemblies:
        return assemblies[first]
    hits = [mod for stem, mod in assemblies.items() if stem.startswith(first) or first.startswith(stem)]
    return hits[0] if len(set(hits)) == 1 else None


def made_in_code(defs, path=MADE_IN_CODE):
    """[(pattern, (mod name, package ID))] for kinds an active mod makes in code (made-in-code.json), loose end A."""
    if defs is None:
        return []
    rules = json.loads(Path(path).read_text(encoding="utf-8")).get("kinds", [])
    active = {}
    for name, package in defs.execute("SELECT name, package_id FROM mod ORDER BY position"):
        active.setdefault((package or "").lower(), _mod_named(name, package))
    return [(r["savedAs"], active[r["madeBy"].lower()]) for r in rules if r["madeBy"].lower() in active]


def owner_finder(defs, def_types):
    """A function (Def type, def name) -> (mod name, package ID) or None: the mod that first defines a kind, its base kind's for
    an implied one, a match by name over every kind of Def, then a kind an active mod makes in code."""
    owners = owners_of(defs, def_types)
    by_name = owners_by_name(defs)
    coded = made_in_code(defs)

    def find(def_type, name):
        owner = owners.get((def_type, name))
        if owner is None and base_of(name):
            owner = owners.get((def_type, base_of(name))) or by_name.get(base_of(name))
        if owner is None:
            owner = by_name.get(name)
        if owner is None:
            owner = next((mod for pattern, mod in coded if fnmatch.fnmatchcase(name, pattern)), None)
        return owner
    return find


def _rows_or_none(conn, sql):
    """The rows, or None from an index made before 1.225.0, whose tables have no offsets for this."""
    try:
        return conn.execute(sql).fetchall()
    except sqlite3.OperationalError:
        return None


def _add_sizes(conn, mods, find, assemblies):
    """Adds each mod's bytes to its entry: "bytes" (all it holds), "filters" (of them, storage filters), and per kind "sizes"
    {(kind key, def): bytes of the ones nothing holds}, "all" {(kind key, def): bytes of every one} and "held" {(kind key,
    def): how many sit inside another}; kept state by class in "state_kinds" {class: [count, bytes]}. False when the index has
    no offsets (made before 1.225.0)."""
    things = _rows_or_none(conn, """SELECT t.def, t.start, t."end",
                                           t.holder IS NULL OR t.holder NOT IN (SELECT id FROM thing),
                                           t.id IN (SELECT id FROM pawn)
                                    FROM thing t WHERE t.def IS NOT NULL AND t.start IS NOT NULL""")
    states = _rows_or_none(conn, 'SELECT class, start, "end" FROM component WHERE start IS NOT NULL')
    places = _rows_or_none(conn, 'SELECT def, start, "end" FROM world_object WHERE start IS NOT NULL')
    filters = _rows_or_none(conn, 'SELECT start, "end" FROM storage_filter')
    if None in (things, states, places, filters):
        return False
    outer = []                                      # (start, end, owner, key, def) of each thing nothing holds
    for name, start, end, top, person in things:
        key = "people" if person else "things"
        owner = find("ThingDef", name)
        if owner is None:
            continue
        entry = mods[owner[0]]
        entry["package"] = owner[1]
        entry["all"][(key, name)] += end - start
        if top:
            entry["bytes"] += end - start
            entry["sizes"][(key, name)] += end - start
            outer.append((start, end, owner[0]))
        else:
            entry["held"][(key, name)] += 1
    outer.sort()
    starts = [o[0] for o in outer]
    running = [0]
    for start, end, _ in outer:
        running.append(running[-1] + end - start)

    def inside(start, end):
        """Bytes of the things nothing holds that lie inside start..end, already counted for their own mods."""
        return running[bisect_left(starts, end)] - running[bisect_left(starts, start)]

    for cls, start, end in states:
        mod = "RimWorld" if (cls or "").split(".", 1)[0].lower() in ("verse", "rimworld") else state_owner(cls, assemblies)
        if mod is None or mod not in mods:
            continue
        size = end - start - inside(start, end)
        mods[mod]["bytes"] += size
        mods[mod]["state_kinds"].setdefault(cls, [0, 0])
        mods[mod]["state_kinds"][cls][0] += 1
        mods[mod]["state_kinds"][cls][1] += size
    for name, start, end in places:
        owner = find("WorldObjectDef", name)
        if owner is None:
            continue
        size = end - start - inside(start, end)
        mods[owner[0]]["bytes"] += size
        mods[owner[0]]["sizes"][("places", name)] += size
        mods[owner[0]]["all"][("places", name)] += size
    for start, end in filters:
        i = bisect_right(starts, start) - 1
        if i >= 0 and outer[i][1] >= end:
            mods[outer[i][2]]["filters"] += end - start
    return True


def _entry():
    return {"package": "", "defs": defaultdict(int), "bytes": 0, "filters": 0, "sizes": defaultdict(int),
            "all": defaultdict(int), "held": defaultdict(int), "state_kinds": {}}


def footprint(conn, defs, assemblies=None):
    """({mod name: {"package", kind key: count, "defs": {(kind key, def name): count}, and its sizes (_add_sizes)}}, gone
    rows [(words, def, count)], whether sizes were read). Kinds no installed mod defines are gone; with no Def index every kind
    is unknown and nothing is put down to a mod."""
    find = owner_finder(defs, sorted({t for _, _, t, _ in KINDS}))
    mods = defaultdict(_entry)
    gone = []
    for key, words, def_type, sql in KINDS:
        for name, count in conn.execute(sql):
            owner = find(def_type, name)
            if owner is None:
                if defs is not None:
                    gone.append((words, name, count))
                continue
            entry = mods[owner[0]]
            entry["package"] = owner[1]
            entry[key] = entry.get(key, 0) + count
            entry["defs"][(key, name)] += count
    for cls, count in conn.execute("SELECT class, COUNT(*) FROM component GROUP BY class"):
        mod = state_owner(cls, assemblies or {})
        if mod:
            mods[mod][STATE] = mods[mod].get(STATE, 0) + count
    sized = defs is not None and _add_sizes(conn, mods, find, assemblies or {})
    return dict(mods), gone, sized


def verdict(entry, name=""):
    """(role, what removing the mod would lose, in words): the agent's reading of a mod's footprint, owner to revise."""
    count = lambda key: entry.get(key, 0)
    if name == "RimWorld":
        return "neutral", "The game itself."
    if count("factions"):
        return "risk", (f"It adds {count('factions')} faction{'s' if count('factions') != 1 else ''} to this world: removing it "
                        "can break the save.")
    lost = [_counted(k, count(k)) for k in ("things", "people", "places") if count(k)]
    if lost:
        role = "risk" if count("people") or count("places") else "observed"
        return role, f"Removing it loses {', '.join(lost)}; the game drops them with errors as the save loads."
    small = [_counted(k, count(k)) for k in ("conditions", "traits", "memories") if count(k)]
    if small:
        return "observed", f"Removing it drops {', '.join(small)}; usually safe, with errors as the save loads."
    if count(STATE):
        return "success", "Removing it leaves its saved state unread; usually safe."
    return "success", "Nothing of it in this save."


COLUMNS = ("things", "people", "conditions", "traits", "memories", "places", "factions", STATE)
HEADERS = ["Mod", "Things", "People, animals and vehicles", "Health conditions", "Traits", "Memories", "Places on the world map", "Factions",
           "Kept state", "What removing it would lose"]
SIZE_HEADERS = ["Size", "Share of the save", "Of it, storage filters"]


def _kinds_table(entry, defs):
    """One mod's kinds, biggest first: its things, places and kept state with their size and the size of one, and the kinds
    that live inside people (conditions, traits, memories), which have no size of their own."""
    labels = labels_of(defs, sorted({t for _, _, t, _ in KINDS}))
    types = {key: t for key, _, t, _ in KINDS}
    rows = [(KIND_WORDS[key], labels.get((types[key], name)) or name, name, count, entry["sizes"].get((key, name)),
             entry["all"].get((key, name)))
            for (key, name), count in entry["defs"].items()]
    rows += [(KIND_WORDS[STATE], cls, cls, count, size, size) for cls, (count, size) in entry["state_kinds"].items()]
    rows.sort(key=lambda r: (-(r[4] or 0), -r[3], r[2]))
    shown = rows[:TOP_DEFS]
    named = labels_by_name(defs, {r[2] for r in shown if r[1] == r[2] and r[0] != KIND_WORDS[STATE]})
    shown = [(r[0], named.get(r[2], r[1]), *r[2:]) for r in shown]
    held_size = sizes.column([r[4] for r in shown])
    one_size = sizes.column([None if r[5] is None else r[5] / r[3] for r in shown], middle=True)
    return Table(["What", "Kind", "Saved as", "How many", "Size", "Size of one"],
                 [(what, label, name, f"{count:,}", held_size[i], one_size[i])
                  for i, (what, label, name, count, _, _) in enumerate(shown)], len(rows),
                 refs=[{2: Ref("type" if r[0] == KIND_WORDS[STATE] else "def", r[2])} for r in shown])


def _size_lines(entry, whole):
    """What one mod's size is made of, in words."""
    lines = [f"It takes {sizes.size(entry['bytes'])}, {sizes.share(entry['bytes'], whole)} of the save."]
    if entry["filters"]:
        lines.append(f"Of that, {sizes.size(entry['filters'])} is its buildings' storage filters: each building saves its "
                     "full list of allowed items, as the game saves every storage filter.")
    held = sum(entry["held"].values())
    if held:
        lines.append(f"{held:,} of its things sit inside something else (a person's gear, a container's contents) and count in "
                     "the size of what holds them.")
    return lines


def mods_report(conn, defs, assemblies=None, mod=None, top=60, active=None):
    """The report: each mod with what it has in the save and the room it takes, the kinds no installed mod defines, or one
    mod's kinds in full."""
    found, gone, sized = footprint(conn, defs, assemblies)
    whole = xml_parts.total(conn) if sized and xml_parts.has_bytes(conn) else 0
    report = Report("What each mod has in this save" if not mod else f"What {mod} has in this save")
    if defs is None:
        report.lines.append("The installed mods' Defs could not be read, so nothing is put down to a mod; run it again with the "
                            "game's folders named.")
    elif not sized:
        report.lines.append("This index has no sizes: it was made by an older tool kit. Index the save again (--rebuild) to see "
                            "how much room each mod takes.")
    if whole:
        ordered = sorted(found.items(), key=lambda kv: (-kv[1]["bytes"], kv[0]))
    else:
        ordered = sorted(found.items(), key=lambda kv: (-sum(kv[1].get(k, 0) for k in COLUMNS[:7]), kv[0]))
    report.facts = [Fact("Mods with something here", f"{len(found):,}"),
                    Fact("Kinds not in your mods now", f"{len(gone):,}")]
    if whole:
        report.facts.insert(0, Fact("Size of the save", sizes.size(whole)))
    if active is not None:
        report.facts.append(Fact("Active mods with nothing here", f"{max(active - len(found), 0):,}"))
    data_mods = []
    for name, entry in ordered:
        role, words = verdict(entry, name)
        data_mods.append({"name": name, "package": entry["package"], "role": role, "verdict": words,
                          **{k: entry.get(k, 0) for k in COLUMNS},
                          **({"bytes": entry["bytes"], "share": round(100 * entry["bytes"] / whole, 3),
                              "filterBytes": entry["filters"]} if whole else {})})
    if mod:
        entry = found.get(mod)
        if entry is None:
            report.lines.append(f"{mod} has nothing in this save, as far as the save shows: removing it loses the save nothing, "
                                "though it may still change how the game plays.")
        else:
            role, words = verdict(entry, mod)
            report.lines.append(f"**{words}**")
            if whole:
                report.lines += _size_lines(entry, whole)
            report.sections.append(Section("Its kinds in this save", [_kinds_table(entry, defs)]))
    else:
        report.lines.append("Each mod with what it has in this save, most first, and what removing it would lose, as far as the "
                            "save shows. A kind counts for the mod that first defines it, in a Def file or through a patch "
                            "that adds it whole; kept state is matched to a mod by name. A mod with nothing here loses the "
                            "save nothing.")
        if whole:
            report.lines.append("A mod's size is the room its things, places and kept state take, each counted once: a "
                                "person's gear counts in the person. A building's storage filter counts in the building's size "
                                "and is also shown apart, since it is the game's way of saving a list of allowed items.")
        if gone:
            report.sections.append(Section(f"Not in your mods now: what a removed mod left behind", [Table(
                ["What", "Saved as", "How many"], [(w, n, f"{c:,}") for w, n, c in sorted(gone, key=lambda g: (-g[2], g[1]))[:top]],
                len(gone), refs=[{1: Ref("def", n)} for w, n, c in sorted(gone, key=lambda g: (-g[2], g[1]))[:top]])]))
        shown = data_mods[:top]
        counts = [[f"{m[k]:,}" if m[k] else "-" for k in COLUMNS] for m in shown]
        if whole:
            size_cells = sizes.column([m["bytes"] for m in shown])
            filter_cells = sizes.column([m["filterBytes"] or None for m in shown])
            rows = [(m["name"], size_cells[i], sizes.share(m["bytes"], whole), filter_cells[i], *counts[i], m["verdict"])
                    for i, m in enumerate(shown)]
            headers = [HEADERS[0], *SIZE_HEADERS, *HEADERS[1:]]
        else:
            rows = [(m["name"], *counts[i], m["verdict"]) for i, m in enumerate(shown)]
            headers = HEADERS
        report.sections.append(Section("Each mod in this save", [Table(
            headers, rows, len(data_mods), refs=[{0: Ref("mod", m["name"], package=m["package"])} for m in shown])]))
    report.extra_data = {"mods": data_mods, "gone": [{"what": w, "def": n, "count": c} for w, n, c in gone], "mod": mod or "",
                         **({"total": whole} if whole else {})}
    return report
