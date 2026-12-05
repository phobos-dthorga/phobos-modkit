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
"""
from __future__ import annotations

from collections import defaultdict
import sqlite3

from ...report import Fact, Ref, Report, Section, Table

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


def footprint(conn, defs, assemblies=None):
    """({mod name: {"package", kind key: count, "defs": {(kind key, def name): count}}}, gone rows [(words, def, count)],
    the game's own counts {kind key: count}). Kinds no installed mod defines are gone; with no Def index every kind is unknown and
    nothing is put down to a mod."""
    types = sorted({t for _, _, t, _ in KINDS})
    owners = owners_of(defs, types)
    by_name = owners_by_name(defs)
    mods = defaultdict(lambda: {"package": "", "defs": defaultdict(int)})
    gone = []
    for key, words, def_type, sql in KINDS:
        for name, count in conn.execute(sql):
            owner = owners.get((def_type, name))
            if owner is None and base_of(name):
                owner = owners.get((def_type, base_of(name))) or by_name.get(base_of(name))
            if owner is None:
                owner = by_name.get(name)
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
    return dict(mods), gone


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


def mods_report(conn, defs, assemblies=None, mod=None, top=60, active=None):
    """The report: each mod with what it has in the save, the kinds no installed mod defines, or one mod's kinds in full."""
    found, gone = footprint(conn, defs, assemblies)
    report = Report("What each mod has in this save" if not mod else f"What {mod} has in this save")
    if defs is None:
        report.lines.append("The installed mods' Defs could not be read, so nothing is put down to a mod; run it again with the "
                            "game's folders named.")
    ordered = sorted(found.items(), key=lambda kv: (-sum(kv[1].get(k, 0) for k in COLUMNS[:7]), kv[0]))
    report.facts = [Fact("Mods with something here", f"{len(found):,}"),
                    Fact("Kinds not in your mods now", f"{len(gone):,}")]
    if active is not None:
        report.facts.append(Fact("Active mods with nothing here", f"{max(active - len(found), 0):,}"))
    data_mods = []
    for name, entry in ordered:
        role, words = verdict(entry, name)
        data_mods.append({"name": name, "package": entry["package"], "role": role, "verdict": words,
                          **{k: entry.get(k, 0) for k in COLUMNS}})
    if mod:
        entry = found.get(mod)
        if entry is None:
            report.lines.append(f"{mod} has nothing in this save, as far as the save shows: removing it loses the save nothing, "
                                "though it may still change how the game plays.")
        else:
            role, words = verdict(entry, mod)
            report.lines.append(f"**{words}**")
            labels = labels_of(defs, sorted({t for _, _, t, _ in KINDS}))
            types = {key: t for key, _, t, _ in KINDS}
            rows = sorted(entry["defs"].items(), key=lambda kv: (-kv[1], kv[0]))
            report.sections.append(Section("Its kinds in this save", [Table(
                ["What", "Kind", "Saved as", "How many"],
                [(KIND_WORDS[key], labels.get((types[key], name)) or name, name, f"{count:,}")
                 for (key, name), count in rows[:TOP_DEFS]], len(rows),
                refs=[{2: Ref("def", name)} for (key, name), _ in rows[:TOP_DEFS]])]))
    else:
        report.lines.append("Each mod with what it has in this save, most first, and what removing it would lose, as far as the "
                            "save shows. A kind counts for the mod that first defines it, in a Def file or through a patch "
                            "that adds it whole; kept state is matched to a mod by name. A mod with nothing here loses the "
                            "save nothing.")
        if gone:
            report.sections.append(Section(f"Not in your mods now: what a removed mod left behind", [Table(
                ["What", "Saved as", "How many"], [(w, n, f"{c:,}") for w, n, c in sorted(gone, key=lambda g: (-g[2], g[1]))[:top]],
                len(gone), refs=[{1: Ref("def", n)} for w, n, c in sorted(gone, key=lambda g: (-g[2], g[1]))[:top]])]))
        rows = [(m["name"], *(f"{m[k]:,}" if m[k] else "-" for k in COLUMNS), m["verdict"]) for m in data_mods[:top]]
        report.sections.append(Section("Each mod in this save", [Table(
            HEADERS, rows, len(data_mods),
            refs=[{0: Ref("mod", m["name"], package=m["package"])} for m in data_mods[:top]])]))
    report.extra_data = {"mods": data_mods, "gone": [{"what": w, "def": n, "count": c} for w, n, c in gone], "mod": mod or ""}
    return report
