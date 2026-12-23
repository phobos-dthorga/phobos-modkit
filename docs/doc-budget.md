# Doc-budget: a word budget for each documentation page

Keeps a tidied page tidy. A repository's gate runs `check`; a person or a session reads `list` to see which pages have least room.

## Read this first

- **A page over its budget fails the repository's gate.** Tighten the page, or raise its number by hand in
  `config/doc-budget.json`; the raise shows in the commit, so say why in its message.
- **Only words a person wrote are counted**: generated blocks, HTML comments and code blocks are left out, and so are a
  table's bars and a list's dashes, so a paragraph made into a table costs no room.
- **A new page takes the config's `default`** until it is given a budget of its own.
- **`set --all` is for the commit that ends a tidy-up**, never a way to let a grown page through.

## Examples

```text
python -m phobos_modkit doc-budget list --root ../../..           the pages with least room first
python -m phobos_modkit doc-budget check --root ../../..          the gate's step
python -m phobos_modkit doc-budget set --root ../../.. --write    a budget for each page that has none
```

## Reports and options

<!-- generated: options doc-budget -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every page held to a budget: its words, its budget and the room left. | reads only |
| `check` | Fails when a page is over its budget, or the config names a page that is gone. Exits 1 when a page is over its budget; a repository's gate step. | reads only |
| `set` | Give a budget to each page that has none: its words now, plus the headroom. Writes only config/doc-budget.json, and only with `--write`. | writes, with `--write` |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) | `.` |
| `--top N` | `list` | rows shown, the pages with least room first (default 40) | `40` |
| `--all` | `set` | work every page's budget out again, for the commit that ends a tidy-up; never to let a grown page through |  |
| `--headroom N` | `set` | per cent added to a page's words (default: the config's, else 25) |  |
| `--write` | `set` | write the budgets into the config; without it, only show them |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

`config/doc-budget.json` in the repository:

```json
{
  "schemaVersion": 1,
  "headroom": 25,
  "default": 2000,
  "pages": ["docs/player-guide/*.md", "docs/modding/*.md"],
  "exclude": ["docs/player-guide/tested-in-game.md"],
  "budgets": {"docs/player-guide/radar.md": 6500}
}
```

| Field | What it says |
| --- | --- |
| `pages` | Patterns for the pages held to a budget, from the repository's root (`**` crosses folders) |
| `exclude` | Patterns for pages the list above names and no budget holds |
| `budgets` | A page's path and its budget in words |
| `default` | The budget of a page with none of its own. Left out, such a page is listed and never fails |
| `headroom` | Per cent `set` adds to a page's words (25 when left out). Budgets are rounded up to 50 |

## Outputs

`list` shows each page's words, budget and room, pages over budget first, then those with least room. With `--json`
([common options](common-options.md)), `data.pages` holds for each page `page`, `words`, `budget`, `room`, `over` and `own`
(false when it takes the default); `data.problems` the config's faults; `data.words` the words in all.

## Effects

- `list` and `check` read only.
- `set --write` writes `config/doc-budget.json` and nothing else. Without `--write` it only shows what it would set.

## Failures and exit codes

| Code | Means | What to do |
| --- | --- | --- |
| 0 | Every page is within its budget | |
| 1 | A page is over, or a budget names a page that is gone | Tighten the page or raise its number; take a gone page's line out |
| 2 | The config is missing or cannot be read | Write `config/doc-budget.json`, as above |

## Limits

- It counts words, not worth: a short page can still be unclear.
- It knows no game; a next game needs only its own config file.
