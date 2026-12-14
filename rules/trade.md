# Rules for goods players could buy, in every Phobos and D'thorga repository

Read before making a new item, or a machine that can be packed up and carried, and before changing whether or where one is sold.
The rules for every session are in [every-session.md](every-session.md); how this folder works is in [README.md](README.md).

## Every good says who sells it

- **Every item a player could buy says who sells it, or why nobody does, when it is made** (owner, 14 Dec 2026, for phobos-rimworld:
  "make many of our unique items found throughout our mods available at traders/merchants throughout the world", given "the
  appropriate amount of seriousness" so "it's something that becomes a regular part of doing things"; for every game the same day,
  by card: "Shared kit rule + RimWorld detail"). The answer goes in the repository's `config/trade-stock.json` in the same commit as
  the item: the traders that sell it, or why nobody does (a story item, a part only made), never left for a later sweep.
- **"Not decided yet" is for goods made before the rule**, and is a question for the owner, never a resting place for a new one.
- **Our own traders may carry our goods** (owner, 14 Dec 2026, by card: "Our own new merchants as well"): a game's existing traders
  first, through the game's own way of grouping goods (RimWorld's trade tags), so other mods' traders can carry them too; traders
  of our own for deeper stock of one kind.
- **`trade-stock check` holds it** ([trade-stock](../docs/trade-stock.md)): a repository whose game has an adapter adds it to its gate.
  A game without one says what its adapter would need, under [every game from the start](every-session.md#every-game-from-the-start).

## Why

On 14 Dec 2026, in phobos-rimworld, only four of 283 goods were stocked on purpose: whether a trader can sell an item is decided far
from the item, in the game's traders, so nothing near the item asks. About 45 more were reachable only by accident, through the
game's own categories, tribal settlements included. Asking when the item is made costs one row; asking later costs a sweep.
