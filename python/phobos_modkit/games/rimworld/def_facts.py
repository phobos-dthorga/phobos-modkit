"""Facts about a repository's own RimWorld Defs, for doc-tables' `fact-cells` kind (1.183.0).

Format facts, summarised in our own words from the 1.7 game code (Verse.DefDatabase, Verse.XmlInheritance,
Verse.PatchOperationAdd and its kin, RimWorld.RecipeMakerProperties, read November 2026), and from Vanilla Expanded
Framework's PipeSystem.ProcessDef as its published XML uses it:

- A mod loads `Defs/` and `Patches/` from each folder LoadFolders.xml lists for the game's version. A Def is a child of a
  `<Defs>` root, its element named after its type; a later Def of the same type and name replaces an earlier one.
- `ParentName` names a Def (often abstract) carrying `Name`; the child's elements are merged into a copy of the parent's.
- `MayRequire="a,b"` on a Def or any element in it loads it only while every mod named is active; `MayRequireAnyOf` while
  any is. The reader drops what the active mods given would not load.
- A patch whose xpath is `Defs` adds whole Defs, which then load like any other; a patch whose xpath names one Def
  (`Defs/ThingDef[defName="X"]/costList`) replaces or adds that element in X, which may be another mod's Def.

Read from the repository's own files only, so the facts are those our files state: a value another mod's Def holds and our
patches leave alone is not known, and is said to be missing rather than guessed. Patch operations are read inside sequences
and conditionals alike, whether or not the condition would hold in a game.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import copy
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from ...fact_cells import Amounts, FactsRead, Number, Refs, Text
from .def_lookup import merge
from .loading import bare_id, load_folders, load_folders_by_version, version_key

NAME_TEST = r'defName\s*=\s*["\'][^"\']+["\']'
ONE_DEF = re.compile(rf'^/?Defs/(?P<type>[\w.]+)\[\s*(?P<names>{NAME_TEST}(?:\s+or\s+{NAME_TEST})*)\s*\](?:/(?P<path>[\w/]+))?$')
NAMED = re.compile(r'defName\s*=\s*["\']([^"\']+)')
ADD_OPS = ("PatchOperationAdd", "PatchOperationAddModExtension")
REPLACE_OPS = ("PatchOperationReplace",)
POWER = ("basePowerConsumption",)
ICON_PATHS = ("iconPath", "icon", "graphicData/texPath", "overlay/texPath")
THING, RESEARCH = "ThingDef", "ResearchProjectDef"     # the type a list of names means, where several types share a name

FACTS = {
    "label": "the Def's label",
    "cost": "costList (or a fitting's materials), then costStuffCount of a material",
    "ingredients": "a ProcessDef's or RecipeDef's ingredients (a thing, a thing category or a filter of one thing); a ThingDef's costList",
    "products": "a ProcessDef's results or a RecipeDef's products",
    "count": "how many the products come to, all together",
    "time": "a ProcessDef's ticks, a RecipeDef's workAmount, a ThingDef's WorkToMake or WorkToBuild, an upgrade's work",
    "work": "the same as time, for a crafted thing",
    "research": "researchPrerequisites, researchPrerequisite, and a recipeMaker's",
    "after": "a research project's prerequisites",
    "skill": "a recipeMaker's skillRequirements, constructionSkillPrerequisite, an upgrade's constructionSkill",
    "benches": "a recipeMaker's or RecipeDef's recipeUsers",
    "power": "a power comp's basePowerConsumption, in W",
    "mass": "statBases/Mass, in kg",
    "size": "size, as \"3 x 7\"",
    "icon": "the picture file, in these mods' own Textures, that its iconPath, icon, graphicData or overlay names; for an "
            "upgrade with none, the picture a building shows while it is fitted",
    "field:PATH": "the text at PATH inside the Def (an ElementTree path: `comps/li[fuelCapacity]/fuelCapacity` works)",
    "field:PATH|UNIT": "the number at PATH, in UNIT (\"kg\", \"W\"; \"\" for none; \"km/1000\" divides by 1,000 first)",
    "refs:PATH": "the names at PATH (each `li` under it, or its own text), as their labels",
}
NODE = "UpgradeNode"    # an upgrade tree's node, read as an item of its own: "<tree defName>.<key>" (1.184.0)
TREE = "UpgradeTreeDef"    # the only type whose `nodes` are upgrades: a mod's own Defs may hold keyed `nodes` of other kinds (1.345.0)


@dataclass
class Read:
    """Every Def read, as the game keys them, the parents they may name, and our patches' operations on single Defs."""
    defs: dict = field(default_factory=dict)       # (type, name) -> (element as written, file), as the game keys them
    parents: dict = field(default_factory=dict)    # Name attribute -> element
    ops: dict = field(default_factory=dict)        # name -> [(type, path below the Def, operation, value)], in load order
    unresolved: list = field(default_factory=list)
    textures: list = field(default_factory=list)   # each load folder's Textures folder, relative to the repository (1.343.0)
    root: Path = None
    looks: dict = None                             # what a building shows with each upgrade fitted, read when first asked (1.346.0)
    active: set = None                             # bare package IDs counted as active; None: every MayRequire is met


def _loads(element, active):
    """Whether the game keeps an element whose MayRequire or MayRequireAnyOf names these mods."""
    if active is None:
        return True
    every, any_of = element.get("MayRequire"), element.get("MayRequireAnyOf")
    if every and not all(bare_id(m) in active for m in every.split(",") if m.strip()):
        return False
    return not any_of or any(bare_id(m) in active for m in any_of.split(",") if m.strip())


def _pruned(element, active):
    """A copy of element without the parts the active mods would not load."""
    if active is None:
        return element
    element = copy.deepcopy(element)
    for parent in list(element.iter()):
        for child in list(parent):
            if isinstance(child.tag, str) and not _loads(child, active):
                parent.remove(child)
    return element


def _mod_folders(root, folders):
    """Each mod folder under the folders given (a folder holding About/About.xml), in name order."""
    found = []
    for folder in folders:
        base = (Path(root) / folder)
        if (base / "About" / "About.xml").is_file():
            found.append(base)
            continue
        found += sorted(p for p in base.iterdir() if p.is_dir() and (p / "About" / "About.xml").is_file()) if base.is_dir() else []
    return found


def _package_id(mod_folder):
    try:
        found = ET.parse(mod_folder / "About" / "About.xml").getroot().findtext("packageId")
    except (ET.ParseError, OSError):
        return None
    return bare_id(found) if found else None


def _load_folders(mod_folder, active):
    """The folders the newest game version loads with the active mods given (None: every tie-in folder too)."""
    sets = load_folders_by_version(mod_folder)
    newest = sorted(sets, key=version_key)[-1] if sets else ""
    if active is None:
        return [f for f in sets.get(newest, [mod_folder]) if f.is_dir()]
    return load_folders(mod_folder, newest or None, active)


def _parse(path, read):
    try:
        return ET.parse(path).getroot()
    except (ET.ParseError, OSError) as failed:
        read.unresolved.append(f"{path.name}: not read ({failed})")
        return None


def _take_def(element, file, read):
    if not isinstance(element.tag, str) or not _loads(element, read.active):
        return
    element = _pruned(element, read.active)
    if element.get("Name"):
        read.parents[element.get("Name")] = element
    name = (element.findtext("defName") or "").strip()
    if name and element.get("Abstract", "").lower() != "true":
        read.defs[(element.tag, name)] = (element, file)


def _operations(element):
    """Every patch operation in a Patch root or below a sequence's or conditional's children."""
    for child in element:
        if not isinstance(child.tag, str) or child.tag == "value":
            continue
        if "PatchOperation" in (child.get("Class") or ""):
            yield child
        yield from _operations(child)


def _take_patch(op, file, read):
    kind = (op.get("Class") or "").split(".")[-1]
    xpath = (op.findtext("xpath") or "").strip()
    value = op.find("value")
    if value is None or not xpath:
        return
    if kind in ADD_OPS and xpath.strip("/") == "Defs":
        for element in value:
            _take_def(element, file, read)
        return
    one = ONE_DEF.match(xpath)
    if not one or kind not in ADD_OPS + REPLACE_OPS:
        return
    for name in NAMED.findall(one.group("names")):
        read.ops.setdefault(name, []).append((one.group("type"), one.group("path"), kind, _pruned(value, read.active)))


def _apply(target, path, kind, value):
    """One add or replace at path below a Def, as the game applies it to the element the xpath selects."""
    for step in (path or "").split("/")[:-1] if path else []:
        target = target.find(step) if target.find(step) is not None else ET.SubElement(target, step)
    last = path.split("/")[-1] if path else None
    if last is None:
        for element in value:
            target.append(copy.deepcopy(element))
        return
    existing = target.find(last)
    if kind in REPLACE_OPS:
        if existing is not None:
            target.remove(existing)
        for element in value:
            target.append(copy.deepcopy(element))
    else:
        holder = existing if existing is not None else ET.SubElement(target, last)
        for element in value:
            holder.append(copy.deepcopy(element))


def read_defs(root, folders, with_mods=()):
    """Every Def and patch the mods in folders load in a game where they and the mods named in with_mods are active ("*": every
    tie-in folder, whatever it waits for)."""
    read = Read()
    mods = _mod_folders(root, folders)
    active = None if "*" in with_mods else {bare_id(m) for m in with_mods} | {p for p in map(_package_id, mods) if p}
    read.active = active
    read.root = Path(root)
    for mod in mods:
        for load in _load_folders(mod, active):
            if (load / "Textures").is_dir():
                read.textures.append((load / "Textures").relative_to(Path(root)).as_posix())
            for sub, taker in (("Defs", "defs"), ("Patches", "patches")):
                base = load / sub
                if not base.is_dir():
                    continue
                for path in sorted(base.rglob("*.xml")):
                    top = _parse(path, read)
                    if top is None:
                        continue
                    file = path.relative_to(Path(root)).as_posix()
                    if taker == "defs":
                        for element in top:
                            _take_def(element, file, read)
                    else:
                        for op in _operations(top):
                            _take_patch(op, file, read)
    _take_nodes(read)
    return read


def _take_nodes(read):
    """Each node of an upgrade tree (an UpgradeTreeDef, whose `nodes` hold `li` with a `key`), as the tree stands after its parents and
    our patches, as an item of type NODE named "<tree>.<key>"."""
    for def_type, name in [k for k in read.defs if k[0].split(".")[-1] == TREE]:
        element, file = read.defs[(def_type, name)]
        if element.find("nodes/li/key") is None and not any((path or "").startswith("nodes") for t, path, _, _ in read.ops.get(name, [])
                                                            if t == def_type):
            continue
        _, whole = merged(read, f"{def_type}/{name}")
        for li in whole.findall("nodes/li"):
            key = (li.findtext("key") or "").strip()
            if key:
                read.defs[(NODE, f"{name}.{key}")] = (li, file)


def _key(read, item):
    """(type, name) of an item: "Type/name", or a bare name, which takes the type with a label when two types share it."""
    if "/" in item:
        return tuple(item.split("/", 1))
    found = [k for k in read.defs if k[1] == item]
    found.sort(key=lambda k: (not (read.defs[k][0].findtext("label") or "").strip(), k[0] != "ThingDef"))
    return found[0] if found else (None, item)


def merged(read, item):
    """The Def as the game would hold it after our files: its parents merged in, then our patches' values."""
    def_type, name = _key(read, item)
    element = read.defs.get((def_type, name), (None, None))[0]
    ops = read.ops.get(name, [])
    if element is None:
        if not ops:
            return None, None
        def_type, whole = ops[0][0], ET.Element(ops[0][0])     # another mod's Def: only what our patches set in it
    else:
        chain, at, seen = [element], element, set()
        while at.get("ParentName") and at.get("ParentName") in read.parents and at.get("ParentName") not in seen:
            seen.add(at.get("ParentName"))
            at = read.parents[at.get("ParentName")]
            chain.insert(0, at)
        whole = merge(chain)
    for op_type, path, kind, value in ops:
        if op_type == def_type:
            _apply(whole, path, kind, value)
    return def_type, whole


# ---- Facts ----

def _num(text):
    try:
        return float((text or "").strip())
    except ValueError:
        return None


def _amounts_of(element):
    """<costList><Steel>5</Steel></costList> as [(5, "Steel")]."""
    out = []
    for child in element if element is not None else []:
        if isinstance(child.tag, str) and _num(child.text) is not None:
            out.append((_num(child.text), child.tag))
    return out


def _items(element):
    return [(li.text or "").strip() for li in (element if element is not None else []) if (li.text or "").strip()]


def _cost(d):
    found = _amounts_of(d.find("costList") if d.find("costList") is not None else d.find("materials"))
    stuff = _num(d.findtext("costStuffCount"))
    if stuff:
        found.append((stuff, "@stuff"))
    return Amounts(found, THING)


def _ingredients(d):
    if d.find("ingredients") is None:
        return _cost(d) if d.find("costList") is not None else None
    found = []
    for li in d.find("ingredients"):
        if not isinstance(li.tag, str):
            continue
        count = _num(li.findtext("countNeeded")) if li.find("countNeeded") is not None else _num(li.findtext("count"))
        thing = (li.findtext("thing") or li.findtext("thingCategory") or "").strip()
        if not thing:
            things = _items(li.find("filter/thingDefs"))
            thing = things[0] if len(things) == 1 else ("@" + "|".join(things) if things else "")
        if thing and count is not None:
            found.append((count, thing))
    return Amounts(found, THING)


def _products(d):
    if d.find("results") is not None:
        return Amounts([(_num(li.findtext("count")), (li.findtext("thing") or "").strip()) for li in d.find("results")
                        if isinstance(li.tag, str) and _num(li.findtext("count")) is not None], THING)
    if d.find("products") is not None:
        return Amounts(_amounts_of(d.find("products")), THING)
    return None


def _time(d):
    for path in ("ticks", "workAmount", "recipeMaker/workAmount", "statBases/WorkToMake", "statBases/WorkToBuild", "work"):
        value = _num(d.findtext(path))
        if value is not None:
            return Number(value)
    return None


def _research(d):
    refs = []
    for path in ("researchPrerequisites", "recipeMaker/researchPrerequisites"):
        refs += _items(d.find(path))
    for path in ("researchPrerequisite", "recipeMaker/researchPrerequisite"):
        value = (d.findtext(path) or "").strip()
        if value:
            refs.append(value)
    return Refs(list(dict.fromkeys(refs)), RESEARCH)


def _skill(d):
    parts = []
    for holder in ("recipeMaker/skillRequirements", "skillRequirements"):
        element = d.find(holder)
        for child in element if element is not None else []:
            if isinstance(child.tag, str) and child.tag != "li" and _num(child.text) is not None:
                parts.append(f"{child.tag} {_num(child.text):g}")
            elif child.tag == "li" and child.findtext("skill"):
                parts.append(f"{child.findtext('skill').strip()} {_num(child.findtext('minLevel')) or 0:g}")
    for path in ("constructionSkillPrerequisite", "constructionSkill"):
        value = _num(d.findtext(path))
        if value:
            parts.append(f"Construction {value:g}")
    return Text(", ".join(parts)) if parts else None


def _power(d):
    for li in d.findall("comps/li"):
        for tag in POWER:
            value = _num(li.findtext(tag))
            if value is not None:
                return Number(abs(value), "W")
    return None


def _icon(read, d):
    """The picture file a Def names, as a path in the repository: the last mod loaded wins, as in the game. A building's picture may
    be drawn once for each facing. None when it names none, or one that is another mod's or the game's own."""
    for path in ICON_PATHS:
        file = _texture(read, d.findtext(path))
        if file:
            return Text(file)
    return None


def _texture(read, named):
    named = (named or "").strip().strip("/")
    for folder in reversed(read.textures) if named else ():
        for facing in ("", "_south", "_north"):
            file = f"{folder}/{named}{facing}.png"
            if (read.root / file).is_file():
                return file
    return None


def _looks(read):
    """thing -> [(how many upgrades the picture needs, whether it lies under the building, the building, its file)]. A building's own
    data may give a picture (`texPath`) to show `with` the upgrades it lists: Framework's upgrade looks and the parts of a turning
    head are both written so."""
    found = {}
    for def_type, building in [k for k in read.defs if k[0] == THING]:
        _, d = merged(read, f"{def_type}/{building}")
        for element in d.iter():
            needs = _items(element.find("with")) if element.find("with") is not None else []
            file = _texture(read, element.findtext("texPath")) if needs else None
            for name in needs if file else ():
                found.setdefault(name, []).append((len(needs), (_num(element.findtext("altitude")) or 0) < 0, building, file))
    return found


def _worn(read, name, d):
    """The picture a building shows while an upgrade is fitted: one that needs no other upgrade before one that does, one over the
    building before one under it, and the building the upgrade lists first."""
    if read.looks is None:
        read.looks = _looks(read)
    fits = _items(d.find("buildings"))
    found = sorted(read.looks.get(name.split("/")[-1], []), key=lambda f: (f[0], f[1], fits.index(f[2]) if f[2] in fits else len(fits)))
    return Text(found[0][3]) if found else None


def fact(read, name, wanted):
    """One fact of one Def, or None when its files do not say it."""
    def_type, d = merged(read, name)
    if d is None:
        return None
    if wanted == "label":
        label = (d.findtext("label") or "").strip()
        return Text(label) if label else None
    if wanted == "cost":
        held = [d.find(tag) for tag in ("costList", "materials", "costStuffCount")]
        return _cost(d) if any(h is not None for h in held) else None
    if wanted == "ingredients":
        return _ingredients(d)
    if wanted == "products":
        return _products(d)
    if wanted == "count":
        made = _products(d)
        return Number(sum(c for c, _ in made.items)) if made and made.items else None
    if wanted in ("time", "work"):
        return _time(d)
    if wanted == "research":
        return _research(d)
    if wanted == "after":
        return Refs(_items(d.find("prerequisites")), RESEARCH)
    if wanted == "skill":
        return _skill(d)
    if wanted == "benches":
        found = _items(d.find("recipeMaker/recipeUsers")) or _items(d.find("recipeUsers"))
        return Refs(found, THING) if found else None
    if wanted == "power":
        return _power(d)
    if wanted == "mass":
        value = _num(d.findtext("statBases/Mass"))
        return Number(value, "kg") if value is not None else None
    if wanted == "size":
        found = re.findall(r"-?\d+", d.findtext("size") or "")
        return Text(" x ".join(found[:2])) if len(found) >= 2 else None
    if wanted == "icon":
        return _icon(read, d) or _worn(read, name, d)
    if wanted.startswith("field:"):
        path, bar, unit = wanted[len("field:"):].partition("|")
        value = (d.findtext(path) or "").strip()
        if bar:
            unit, slash, divisor = unit.partition("/")
            if _num(value) is None or (slash and not _num(divisor)):
                return None
            return Number(_num(value) / (_num(divisor) if slash else 1), unit)
        return Text(value) if value else None
    if wanted.startswith("refs:"):
        found = []
        for at in d.findall(wanted[len("refs:"):]):
            found += _items(at) if len(at) else [(at.text or "").strip()]
        found = [f for f in found if f]
        return Refs(list(dict.fromkeys(found))) if found else None
    raise KeyError(wanted)


def _items_of(read, nodes):
    """Each Def's (type, label, file) by the name a table calls it, merged as the game holds it; a tree's nodes only with nodes."""
    items, counts = {}, {}
    for def_type, name in read.defs:
        counts[name] = counts.get(name, 0) + 1
    for (def_type, name), (_, file) in read.defs.items():
        if def_type == NODE and not nodes:
            continue
        item = name if counts[name] == 1 else f"{def_type}/{name}"
        _, d = merged(read, item)
        items[item] = (def_type, (d.findtext("label") or "").strip(), file)
    for name, ops in read.ops.items():
        if name not in counts:
            items[name] = (ops[0][0], "", "")
    return items


def def_facts(root, options):
    """FactsRead over the Defs in options' folders (default `mods`): each Def's type, label and file, and a fact function."""
    key = (str(Path(root).resolve()), tuple(options.get("folders") or ["mods"]), tuple(options.get("with") or ()))
    cache = options.get("_cache", {})    # one read per set of mods for a whole doc-tables run, however many tables use it
    if key not in cache:
        cache[key] = read_defs(root, list(key[1]), key[2])
    read = cache[key]
    nodes = NODE in (options.get("types") or ())    # a tree's nodes are things only to a table that asks for them
    if (key, "items", nodes) not in cache:          # every Def merged once a run, not once a table (1.226.0)
        cache[(key, "items", nodes)] = _items_of(read, nodes)
    return FactsRead(items=dict(cache[(key, "items", nodes)]), fact=lambda name, wanted: fact(read, name, wanted), facts=dict(FACTS),
                     unresolved=list(read.unresolved))
