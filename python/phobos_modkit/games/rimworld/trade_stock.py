"""RimWorld's adapter for trade-stock: a repository's goods, and which trader kinds' stock lists can hold each.

A good is a ThingDef of the repository's mods that is not abstract and is an item (`category` Item) or a building that packs up (a
`minifiedDef`). With the game installed, its Defs and the DLCs' are read with the repository's, the repository's patches applied
and inheritance followed, as the game would at load; each TraderKindDef's stock generators are then matched as the game matches them:

- `StockGenerator_SingleDef` (`thingDef`) and `StockGenerator_MultiDef` (`thingDefs`) by name;
- `StockGenerator_Tag` and `StockGenerator_MarketValue` by `tradeTag`, against the good's `tradeTags`;
- `StockGenerator_Category` by `categoryDef`, against the good's `thingCategories` and every category above them;

each skipping its `excludedThingDefs` and `excludedCategories`, and a good above its `maxTechLevelGenerate`. Buy-only generators
(`StockGenerator_Buy*`) never sell, and the rest (animals, slaves, techprints, tomes) never hold a ThingDef of ours. A trader can
sell a good only with `tradeability` All or Buyable (All when unwritten).

Other mods' trader kinds are read only for the mods the table names (`traderMods`, by package ID, 1.359.0): their Defs, for the game
version read, with the repository's patches applied to them. Their own patches are not read. Every trader kind of theirs then counts
as one that can stock a good; the kinds listed beside the package ID are those a row may name where the mod is not installed.
"""
from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from ...trade_stock import Good, Reading
from .def_check_cli import OurMod, installed_mods
from . import loading, paths
from .mod_xml import ModXml, items, resolve_defs, text
from .xml_patches import Patcher

TECH = ["Undefined", "Animal", "Neolithic", "Medieval", "Industrial", "Spacer", "Ultra", "Archotech"]
BY_NAME = {"StockGenerator_SingleDef", "StockGenerator_MultiDef"}
BY_TAG = {"StockGenerator_Tag", "StockGenerator_MarketValue"}
TRADER_SELLS = {"All", "Buyable"}


def _names(element, tag):
    return [li.text.strip() for li in items(element, tag) if li.text and li.text.strip()]


def _tech(value):
    return TECH.index(value) if value in TECH else 0


class _Categories:
    """Each ThingCategoryDef's parent, to ask whether a category lies under another."""

    def __init__(self, nodes):
        self.parent = {text(n, "defName"): text(n, "parent") for n in nodes if text(n, "defName")}

    def under(self, category, ancestor):
        seen = set()
        while category and category not in seen:
            if category == ancestor:
                return True
            seen.add(category)
            category = self.parent.get(category)
        return False


def _holds(generator, good, categories):
    """Whether one stock generator of a trader kind can put this ThingDef (resolved) on sale."""
    kind = generator.get("Class", "")
    name = text(good, "defName")
    if name in _names(generator, "excludedThingDefs"):
        return False
    own = _names(good, "thingCategories")
    if any(categories.under(c, x) for c in own for x in _names(generator, "excludedCategories")):
        return False
    limit = text(generator, "maxTechLevelGenerate")
    if limit and _tech(text(good, "techLevel", "Undefined")) > _tech(limit):
        return False
    if kind in BY_NAME:
        return name == text(generator, "thingDef") or name in _names(generator, "thingDefs")
    if kind in BY_TAG:
        tag = text(generator, "tradeTag")
        return bool(tag) and tag in _names(good, "tradeTags")
    if kind == "StockGenerator_Category":
        wanted = text(generator, "categoryDef")
        return bool(wanted) and any(categories.under(c, wanted) for c in own)
    return False


def game_folder(explicit=None, environ=None, settings_file=None):
    """The RimWorld folder: an argument, RIMWORLD_PATH, the settings file, Steam's default."""
    return paths.game_path(explicit, environ, settings_file)


def mods_folder(game, explicit=None, environ=None, settings_file=None):
    """The Workshop folder: an argument, RIMWORLD_WORKSHOP_PATH, the settings file, the one beside the game's own folder."""
    return paths.workshop_path(game, explicit, environ, settings_file)


def _named_mods(config, installed, version):
    """The mods the table's traderMods names: (their files read, the trader kinds taken on the table's word, one note for each)."""
    read_from, on_word, notes = [], set(), []
    active = set(installed)
    for package, kinds in sorted((config.get("traderMods") or {}).items()):
        found = installed.get(loading.bare_id(package))
        if found is None:
            on_word |= set(kinds)
            notes.append(f"{package} is not installed here, so what its traders can stock is taken on the table's word.")
            continue
        folder, _ = found
        read_from.append((ModXml(folder, loading.bare_id(package), loading.load_folders(folder, version, active), lines=False), kinds))
        notes.append(f"{package}'s traders are read too, as it is installed here.")
    return read_from, on_word, notes


def read(root, config, game=None, workshop=None) -> Reading:
    """The repository's goods; with the game's Data folder, which trader kinds can stock each."""
    root = Path(root)
    mods = [OurMod(folder, config.get("version")) for folder in sorted(root.glob(config.get("mods", "mods/*")))
            if (folder / "About" / "About.xml").is_file()]
    mods = [m for m in mods if m.xml is not None]
    others, named, on_word, notes = [], [], set(), []
    game_read = game is not None and Path(game, "Data").is_dir()
    if game_read:
        installed = installed_mods(game, workshop if config.get("traderMods") else None)
        for package, (folder, source) in sorted(installed.items()):
            if source == "Ludeon":
                others.append(ModXml(folder, package, [folder], lines=False))
        newest = config.get("version") or max((m.version for m in mods), key=loading.version_key, default=None)
        named, on_word, notes = _named_mods(config, installed, newest)
        others += [files for files, _ in named]
    document, owner_of, mod_of, source_of = ET.Element("Defs"), {}, {}, {}
    for files in others + [m.xml for m in mods]:
        for node, source in files.defs:
            document.append(node)
            owner_of[id(node)], source_of[id(node)] = files.label, source
    ours = {id(node): m.label for m in mods for node, _ in m.xml.defs}
    patcher = Patcher(document, lambda xpath: False)
    for m in mods:
        for patch, source in m.xml.patches:
            patcher.apply(patch, source)
    nodes = []
    for node in document:
        if isinstance(node.tag, str):
            owner_of.setdefault(id(node), "patched")
            nodes.append((node, source_of.get(id(node), "")))
    wanted = lambda n: n.tag in ("TraderKindDef", "ThingCategoryDef") or (n.tag == "ThingDef" and id(n) in ours)
    resolved, _, written = resolve_defs(nodes, owner_of, tags=("ThingDef", "TraderKindDef", "ThingCategoryDef"), wanted=wanted)
    categories = _Categories([n for n, _ in resolved["ThingCategoryDef"]])
    traders = [(text(n, "defName"), [g for g in items(n, "stockGenerators")]) for n, _ in resolved["TraderKindDef"]
               if text(n, "defName")]
    goods = []
    for node, source in resolved["ThingDef"]:
        original = written.get(id(node), node)
        if id(original) not in ours:
            continue
        machine = text(node, "minifiedDef") is not None
        if text(node, "category") != "Item" and not machine:
            continue
        name = text(node, "defName")
        if not name:
            continue
        tradeability = text(node, "tradeability", "All")
        good = Good(name, text(node, "label", name), ours[id(original)], source,
                    kind="item" if text(node, "category") == "Item" else "machine",
                    tradeable=tradeability in TRADER_SELLS,
                    why_not="" if tradeability in TRADER_SELLS else f"tradeability {tradeability}",
                    tech=text(node, "techLevel", "") or "", groups=_names(node, "thingCategories"),
                    tags=_names(node, "tradeTags"))
        if good.tradeable:
            good.reached_by = sorted(t for t, generators in traders if any(_holds(g, node, categories) for g in generators))
        goods.append(good)
    if game_read:
        kinds_read = {name for name, _ in traders}
        faults = [f"{files.label} has no trader kind {kind}: take it out of traderMods, and out of the rows that name it"
                  for files, kinds in named for kind in kinds if kind not in kinds_read]
        return Reading(goods, traders=len(traders), game_read=True, notes=notes, on_word=on_word, table_faults=faults)
    # Without the game, a ThingDef of ours under a parent the game defines cannot be told an item, so it is not listed as a good;
    # its row still names a ThingDef of ours, and is not found nowhere.
    known = {text(node, "defName") for m in mods for node, _ in m.xml.defs if node.tag == "ThingDef" and text(node, "defName")}
    notes = ["The game is not installed here, so which traders can stock each good was not read, and goods whose parents the "
             "game defines were not found; only the rows were checked."]
    return Reading(goods, traders=len(traders), game_read=False, notes=notes, known=known)
