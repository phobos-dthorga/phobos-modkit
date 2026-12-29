"""Trade stock: which of a repository's goods a trader can sell, against the repository's own table of who should. Game-free.

A mod's item reaches players two ways: they make it, or a trader sells it. Whether a trader can is decided far from the item, in the
game's trader kinds and their stock lists, so an item can ship with nobody able to sell it and nobody noticing (phobos-rimworld, 14 Dec
2026: only two of its goods were stocked anywhere). The owner's rule: **every item a player could buy says who sells it, or why
nobody does, when it is made**.

The repository's table, `config/trade-stock.json`, holds that answer for each good, by its name:

- `{"sellers": ["Orbital_BulkGoods", ...]}`: these trader kinds sell it. Each must be able to stock it, once the game is read.
- `{"nobody": "why"}`: no trader sells it, and why (a story item, a part only made). No trader may be able to stock it.
- `{"undecided": true}`: not decided yet. It passes, and the report lists it as waiting.

Each may carry a `note`. **Another author's traders** (1.359.0): `traderMods` names a mod by the ID the game knows it by, and the trader
kinds of its that the table may name. They are read where that mod is installed; where it is not, a row naming one is taken on its
word, so a machine without the mod passes what one with it has shown. A seller that is neither the game's, the repository's nor
named there still fails.

The table's `game` names the game whose adapter (`games/<game>/trade_stock.py`, its `read`) finds the goods
and what each trader kind can stock; `description` is shown in the report. A good with no row fails, as does a row naming a good found
nowhere. What a trader *can* stock is not what one carries on a given visit: stock is drawn at random from what it can.

A next game needs only its adapter: Project Zomboid's would read loot and trader distributions, Kenshi's its traders' inventories.
It only reads.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path

CONFIG = Path("config") / "trade-stock.json"
FORMS = ("sellers", "nobody", "undecided")


class TradeStockError(ValueError):
    """A table that cannot be used; the words say why."""


@dataclass
class Good:
    name: str                 # its Def name: "PhobosFarming_Seed"
    label: str                # what players see: "seed"
    mod: str                  # the mod folder it comes from
    file: str                 # where it is defined, relative to the root
    kind: str = "item"        # "item", or "machine" for a building that packs up
    tradeable: bool = True    # whether the game lets a trader sell it at all
    why_not: str = ""         # when not, the game's reason: "tradeability None"
    reached_by: list[str] = field(default_factory=list)  # trader kinds whose stock lists can hold it
    tech: str = ""            # the game's tech level for it, where the game has one: "Industrial"
    groups: list[str] = field(default_factory=list)  # the game's own groupings it sits in (RimWorld: thingCategories)
    tags: list[str] = field(default_factory=list)    # the selling tags it carries, that traders read (RimWorld: tradeTags)


@dataclass
class Reading:
    """What a game's adapter found: the goods, and whether the traders were read (they are not where the game is not installed)."""
    goods: list[Good]
    traders: int = 0
    game_read: bool = False
    notes: list[str] = field(default_factory=list)
    # Where the goods cannot all be found (no game, so parents the game defines are missing), every name of the repository's that
    # could be one: a row is found nowhere only when it names none of these.
    known: set[str] | None = None
    # Trader kinds of a mod the table names that is not installed here: nothing was read of them, so a row is taken on its word.
    on_word: set[str] = field(default_factory=set)
    # What the table says of another mod that is not so: a trader kind it no longer has.
    table_faults: list[str] = field(default_factory=list)


@dataclass
class Row:
    good: Good
    form: str                 # "sellers", "nobody", "undecided" or "missing"
    entry: dict
    problems: list[str] = field(default_factory=list)


@dataclass
class Judgement:
    rows: list[Row]
    gone: list[str]           # names in the table found nowhere
    faults: list[str] = field(default_factory=list)  # what the table says of another mod's traders that is not so

    @property
    def problems(self):
        return [(r, p) for r in self.rows for p in r.problems] + [(None, f"{g} is in the table but is no good of ours")
                                                                 for g in self.gone] + [(None, fault) for fault in self.faults]

    def count(self, form):
        return sum(1 for r in self.rows if r.form == form)


def load_table(root: Path, path: Path | None = None) -> dict:
    path = path or Path(root) / CONFIG
    if not path.is_file():
        raise TradeStockError(f"{path} does not exist; docs/trade-stock.md says its shape")
    try:
        table = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as fault:
        raise TradeStockError(f"{path} is not JSON: {fault}") from fault
    entries = table.get("entries")
    if not isinstance(entries, dict):
        raise TradeStockError(f"{path} has no \"entries\" object")
    for name, entry in entries.items():
        forms = [f for f in FORMS if f in entry] if isinstance(entry, dict) else []
        if len(forms) != 1:
            raise TradeStockError(f"{name}: an entry needs exactly one of {', '.join(FORMS)}")
        if forms[0] == "sellers" and not (isinstance(entry["sellers"], list) and entry["sellers"]):
            raise TradeStockError(f"{name}: \"sellers\" must list at least one trader kind")
        if forms[0] == "nobody" and not str(entry["nobody"]).strip():
            raise TradeStockError(f"{name}: \"nobody\" must say why")
    trader_mods = table.get("traderMods", {})
    if not isinstance(trader_mods, dict) or not all(isinstance(kinds, list) and kinds and all(isinstance(k, str) and k for k in kinds)
                                                    for kinds in trader_mods.values()):
        raise TradeStockError("\"traderMods\" must give each mod's ID a list of its trader kinds the table may name")
    return table


def judge(reading: Reading, table: dict) -> Judgement:
    entries = table["entries"]
    rows = []
    for good in sorted(reading.goods, key=lambda g: (g.mod, g.name)):
        entry = entries.get(good.name)
        if entry is None:
            rows.append(Row(good, "missing", {}, ["no row in the table: say who sells it, or why nobody does"]))
            continue
        form = next(f for f in FORMS if f in entry)
        row = Row(good, form, entry)
        if form == "sellers":
            if not good.tradeable:
                row.problems.append(f"the table names sellers, but no trader can sell it ({good.why_not})")
            elif reading.game_read:
                for seller in entry["sellers"]:
                    if seller not in good.reached_by and seller not in reading.on_word:
                        row.problems.append(f"{seller} cannot stock it")
        elif form == "nobody" and reading.game_read and good.tradeable and good.reached_by:
            row.problems.append(f"the table says nobody sells it, but {', '.join(good.reached_by)} can")
        # A table may ask every good a trader could carry to name its tech level (phobos-rimworld, the owner's card ts-tech-levels of
        # 14 Dec 2026): a good with none passes every trader's tech limit. Judged only with the game read, as a tech level may be
        # inherited from one of the game's own Defs.
        if table.get("requireTech") and reading.game_read and form != "nobody" and not good.tech:
            row.problems.append("no tech level: it passes every trader's tech limit, tribal ones included")
        rows.append(row)
    found = {g.name for g in reading.goods} | (reading.known or set())
    return Judgement(rows, sorted(set(entries) - found), list(reading.table_faults))
