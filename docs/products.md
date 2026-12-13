# Products: one fixed ID for each mod, tool and program

What the owner makes, each under one ID that never changes, with every name it goes by. The owner's choice of 5 Dec 2026, by card:
"Yes, a fixed ID each". Why, and the other options put, are in D'thorga Companion's
[joined-statements.md](https://github.com/phobos-dthorga/phobos-companion/blob/main/docs/joined-statements.md).

## Read this first

- **An ID is for tools and records, never for a person.** People see the newest name.
- **An ID never changes and is never used again**, even when the mod is renamed, merged or ended.
- **A rename adds a name at the front** of `names`; the old one stays after it, so old records still find the mod.
- **A merged mod stays in the list**, with `mergedInto`.
- **Another author's mod is not a product.** It is known by its package ID or Workshop item, as its game knows it.
- **A repository with no list still works**: every tool goes on naming a product by its changelog's title, with no ID beside it.

## The list: `config/products.json` in each repository

```json
{"schemaVersion": 1, "products": [
  {"id": "rimworld-framework", "kind": "mod", "names": ["D'thorga Framework"], "folder": "PhobosFramework",
   "changelog": "mods/PhobosFramework/CHANGELOG.md", "packageIds": ["PhobosDthorga.Framework"], "inRows": ["Framework"]}]}
```

| Field | What it holds |
| --- | --- |
| `id` | Small letters and numbers in two or more parts: the game (or `tools`), then a short word for the thing |
| `kind` | `mod`, `tool`, `program` or `plugin` |
| `names` | Every name it has had, the newest first |
| `changelog` | Its changelog, in this repository; for a merged mod, where it was |
| `folder` | Its mod folder's name, as installed. Optional |
| `packageIds` | The game's own IDs for it, the newest first. Optional |
| `workshopItem` | Its Steam Workshop item, once it has one. Optional |
| `inRows` | How the test list writes it before a version ([test-pass](test-pass.md)). Optional |
| `mergedInto` | The product that took it in, once it has ended. Optional |
| `paths` | Globs of the files it is built from beyond its changelog's folder, such as its source: `["src/PhobosRadio/**", "src/PhobosRadio.*/**"]` (1.236.0). `**` crosses folders, `*` stays inside one. A game run's finding holds commits to these files as well as the folder's ([game runs](game-runs.md)). Optional |

## Where the ID goes

| Record | Field |
| --- | --- |
| `changes list`, each changelog | `productId` |
| `installs status`, each mod; the install record in an installed copy; the history log's `installed` facts | `productId` |
| `history`, each fact from git | `productId` |
| A verdict kept by D'thorga Companion | `versions`, the version of each product installed when it was given |

`productId` is null where the repository has no list.

## What a next game needs

Nothing in the kit: a repository writes its own list. `products installed` also needs the game to have an install adapter (RimWorld's
today); without one it answers with nothing.

## Examples

```text
python -m phobos_modkit products list
python -m phobos_modkit products which "D'thorga Vehicle Patches"
python -m phobos_modkit products installed --root ../phobos-rimworld
python -m phobos_modkit products check --root ../../..
```

`check` is for a repository's gate. It fails when two products share what only one may have, when a changelog belongs to no product,
when a changelog's title is not its product's newest name, and when a product's changelog is missing.

## Reports and options

<!-- generated: options products -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every product, with its ID and the names it goes by. | reads only |
| `which` | The product known by these words. Fails when nothing is known by the words. | reads only |
| `installed` | The version of each product installed in its game now. For a program keeping what a verdict was given on. | reads only |
| `check` | What is wrong with a repository's products. Fails when a repository's products are wrong; for its gate. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `list`, `which` | the repository (default: every one on the games list) |  |
| `--games VALUE` | `list`, `which`, `check` | the games list (default: D'thorga Companion's) |  |
| `WORDS` | `which` | a name it has or had, a folder, a package ID, a Workshop item or an ID |  |
| `--root VALUE` | `installed`, `check` | the repository (default: the current folder) |  |
| `--settings VALUE` | `installed` | local settings file |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--root`, `--settings`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
