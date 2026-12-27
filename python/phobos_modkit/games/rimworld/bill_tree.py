"""RimWorld's half of bills and of rimworld-save works (1.347.0): the works a repository builds in stages, read from its own Defs through
its config/works.json, as the game-free snapshot `bill_tree` takes.

Format facts, from the 1.7 game code (Verse.ThingDef, RimWorld.RecipeMakerProperties, Verse.RecipeDef, read December 2026), in our words:

- a ThingDef with a `costList` and a `recipeMaker` is made at the first of its `recipeUsers` for its `WorkToMake`, `productCount` a
  batch; without one, a RecipeDef whose one product it is makes it, for its `workAmount`;
- work at a bench is counted in ticks at a work speed of 100%, so how much of it one person does in a day is the repository's figure
  (`benchWorkPerDay`): a day is 60,000 ticks, less sleep, meals and walking.

A stage is an element of the list `stages` names in a Def, with its `label`, `personDays` and `cost`; other names go under
`stageFields`. A stage's cost may be filled by role from Defs of their own (`bills`), as D'thorga Framework's parts bills do.
"""
from __future__ import annotations

from collections import Counter
from fnmatch import fnmatchcase
from pathlib import Path

from ...bill_tree import FORMAT, BillsError
from . import def_facts

STAGE_FIELDS = {"name": "label", "days": "personDays", "cost": "cost"}
WORK_KEYS = ("id", "defs", "stages")
BENCH_WORK_PER_DAY = 30000
THING, RECIPE = "ThingDef", "RecipeDef"


def works_of(config):
    """The config's works, each checked for the keys every reader needs."""
    found = []
    for number, work in enumerate(config.get("works") or []):
        if not isinstance(work, dict) or any(not work.get(key) for key in WORK_KEYS):
            raise BillsError(f"work {number + 1} in the works file must give {', '.join(WORK_KEYS)}")
        found.append({**work, "names": work.get("names") or "*", "stageFields": {**STAGE_FIELDS, **(work.get("stageFields") or {})}})
    ids = [w["id"] for w in found]
    if len(set(ids)) != len(ids):
        raise BillsError("two works in the works file share an id")
    return found


def _text(element, path):
    return (element.findtext(path) or "").strip() if element is not None else ""


def _number(element, path, default=0.0):
    try:
        return float(_text(element, path))
    except ValueError:
        return default


def _amounts(element):
    """{good: count} of a cost written as the game writes one, or as a list of thingDef and count."""
    found = Counter()
    for child in element if element is not None else []:
        if not isinstance(child.tag, str):
            continue
        if child.tag == "li":
            name, count = _text(child, "thingDef"), _number(child, "count", 1.0)
        else:
            name, count = child.tag, _number(child, ".", 0.0)
        if name and count:
            found[name] += int(count)
    return found


class Defs:
    """A repository's Defs as its works file asks for them, each merged once."""

    def __init__(self, root, config):
        where = config.get("defs") or {}
        try:
            self.read = def_facts.read_defs(root, list(where.get("folders") or ["mods"]), tuple(where.get("with") or ()))
        except OSError as problem:
            raise BillsError(f"the repository's Defs could not be read: {problem}") from None
        self._merged, self.names = {}, dict(config.get("goodNames") or {})      # what the game's own goods are called, whose Defs are not read
        self.notes = [f"{len(self.read.unresolved):,} file{'s' if len(self.read.unresolved) != 1 else ''} could not be read"] if self.read.unresolved else []

    def of(self, def_type):
        return [name for kind, name in self.read.defs if kind == def_type]

    def get(self, def_type, name):
        if (def_type, name) not in self._merged:
            self._merged[(def_type, name)] = def_facts.merged(self.read, f"{def_type}/{name}")[1] if (def_type, name) in self.read.defs else None
        return self._merged[(def_type, name)]

    def label(self, name, def_type=THING):
        return _text(self.get(def_type, name), "label") or self.names.get(name) or name


class Works:
    """Every work the config names, with its stages as the Defs give them, and the goods they take."""

    def __init__(self, root, config):
        self.config, self.defs = config, Defs(root, config)
        self.works = works_of(config)
        self.by_id = {work["id"]: work for work in self.works}
        self._supplies = self._read_supplies()
        self._bills = self._read_bills()
        self._makers = None

    # ---- Stages, with what is asked for by role ----

    def _read_supplies(self):
        """role -> [(item, how many for one, covers the whole)] or its materials, the first Def that has the role winning, as in the game."""
        found = {}
        for def_type in (self.config.get("bills") or {}).get("supplies") or []:
            for name in self.defs.of(def_type):
                supply = self.defs.get(def_type, name)
                item = _text(supply, "item")
                each = {item: int(_number(supply, "itemCount", 1.0))} if item else dict(_amounts(supply.find("materials")))
                for li in supply.findall("roles/li"):
                    role = (li.text or "").strip()
                    if role and each:
                        found.setdefault(role, (each, _text(supply, "coversWholeBuild").lower() == "true"))
        return found

    def _read_bills(self):
        """(target Def, stage counted from 1) -> [(role, count)]."""
        found = {}
        for def_type in (self.config.get("bills") or {}).get("types") or []:
            for name in self.defs.of(def_type):
                bill = self.defs.get(def_type, name)
                parts = [(child.tag, int(_number(child, ".", 1.0))) for child in (bill.find("parts") if bill.find("parts") is not None else [])
                         if isinstance(child.tag, str)]
                found.setdefault((_text(bill, "target"), int(_number(bill, "stage", 1.0))), []).extend(parts)
        return found

    def stages(self, work, name):
        """A work's own stages on one Def: [{"name", "days", "needs", "skill"}]; empty when the Def has none."""
        element = self.defs.get(work["defs"], name)
        if element is None:
            return []
        fields, found = work["stageFields"], []
        for number, stage in enumerate(element.findall(work["stages"]), 1):
            needs = _amounts(stage.find(fields["cost"]))
            for role, count in self._bills.get((name, number), []) if work.get("billed", True) else []:
                if role not in self._supplies:
                    self.note(f"nothing in these mods fills the role {role}, so it is counted as a good of that name")
                    needs[role] += count
                    continue
                each, whole = self._supplies[role]
                for good, n in each.items():
                    needs[good] += n if whole else n * count
            found.append({"name": _text(stage, fields["name"]) or f"stage {number}", "days": _number(stage, fields["days"]), "needs": dict(needs)})
        return found

    def note(self, text):
        if text not in self.defs.notes:
            self.defs.notes.append(text)

    def then(self, work, name):
        """The work that carries on from this one, and its Def: what a frame becomes, with stages of its own; else (None, None)."""
        after = work.get("then")
        if not after:
            return None, None
        follows = self.by_id.get(after.get("work"))
        if follows is None:
            raise BillsError(f"the work {work['id']} goes on to {after.get('work')!r}, which the works file does not name")
        becomes = _text(self.defs.get(work["defs"], name), after.get("path") or "")
        return (follows, becomes) if becomes and self.stages(follows, becomes) else (None, None)

    def whole(self, work, name):
        """All of a work's stages: its own, and those of what it becomes."""
        after, becomes = self.then(work, name)
        return self.stages(work, name) + (self.stages(after, becomes) if after else [])

    def names(self, work):
        """The Defs a work is found on: those its `names` matches (one pattern or several) that have stages."""
        patterns = work["names"] if isinstance(work["names"], list) else [work["names"]]
        return [name for name in self.defs.of(work["defs"]) if any(fnmatchcase(name, p) for p in patterns) and self.stages(work, name)]

    # ---- Goods ----

    def _maker(self, good):
        """(bench, work, makes, needs) for a good these Defs say how to make, else None."""
        element = self.defs.get(THING, good)
        if element is not None and element.find("recipeMaker") is not None and element.find("costList") is not None:
            work = _number(element, "recipeMaker/workAmount") or _number(element, "statBases/WorkToMake")
            needs = _amounts(element.find("costList"))
            if _number(element, "costStuffCount"):
                needs["any material"] += int(_number(element, "costStuffCount"))
            return _text(element, "recipeMaker/recipeUsers/li"), work, int(_number(element, "recipeMaker/productCount", 1.0)) or 1, dict(needs)
        if self._makers is None:
            self._makers = {}
            for name in self.defs.of(RECIPE):
                recipe = self.defs.get(RECIPE, name)
                made = _amounts(recipe.find("products"))
                if len(made) == 1:
                    self._makers.setdefault(next(iter(made)), recipe)
        recipe = self._makers.get(good)
        if recipe is None:
            return None
        needs = Counter()
        for li in recipe.findall("ingredients/li"):
            things = [(t.text or "").strip() for t in li.findall("filter/thingDefs/li")]
            needs[things[0] if len(things) == 1 else "any of several goods"] += int(_number(li, "count", 1.0))
        return _text(recipe, "recipeUsers/li"), _number(recipe, "workAmount"), sum(_amounts(recipe.find("products")).values()), dict(needs)

    def goods(self, wanted):
        """The goods named and everything they are made from, as the bills snapshot holds them."""
        per_day = float(self.config.get("benchWorkPerDay") or BENCH_WORK_PER_DAY)
        found, waiting = {}, list(wanted)
        while waiting:
            good = waiting.pop()
            if good in found:
                continue
            found[good] = {"name": self.defs.label(good)}
            maker = self._maker(good)
            if maker:
                bench, work, makes, needs = maker
                found[good].update({"bench": bench, "benchName": self.defs.label(bench) if bench else "", "days": work / per_day, "makes": makes,
                                    "needs": needs})
                waiting += needs
        return found


def read(root, config):
    """The bills snapshot of a repository's works. A work that another goes on to is counted as its last stages, not by itself."""
    works = Works(Path(root), config)
    carried, found = set(), []
    for work in works.works:
        for name in works.names(work):
            after, becomes = works.then(work, name)
            if after:
                carried.add((after["id"], becomes))
    for work in works.works:
        for name in works.names(work):
            if (work["id"], name) in carried:
                continue
            title = works.defs.label(name, work["defs"])
            if work.get("name"):
                title = f"{title}: {work['name']}"
            found.append({"id": f"{name}.{work['id']}", "name": title, "stages": [{k: s[k] for k in ("name", "days", "needs")}
                                                                                  for s in works.whole(work, name)]})
    titles = Counter(work["name"] for work in found)
    for work in found:
        if titles[work["name"]] > 1:                # two Defs of one label, a sister ship say: told apart by the Def's name
            work["name"] += f" ({work['id'].partition('.')[0]})"
    wanted = Counter()
    for work in found:
        for stage in work["stages"]:
            wanted.update(stage["needs"])
    notes = list(works.defs.notes)
    if (config.get("bills") or {}).get("supplies"):
        notes.append("A role is filled by these mods' own part; with another mod installed the game may take that mod's part instead.")
    return {"format": FORMAT, "works": found, "goods": works.goods(wanted), "notes": notes}
