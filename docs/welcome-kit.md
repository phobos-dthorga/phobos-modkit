# The welcome kit: in-game news and setup cards from what is already written

`rimworld-welcome` turns a mod's changelog into in-game news, and its Workshop page's "What it does" list into its setup card's
features, as D'thorga Framework's Defs. steam-publish does the same for a repository's own mods at every upload, and an install
script writes them into the installed copy. So nobody writes the news or the card a second time, and neither goes stale. Read by
modders who build on D'thorga Framework, by a game repository's install script, and by an agent preparing an upload. The in-game half
(the news window, the setup wizard, the new-colony page and the first-steps letter) is D'thorga Framework's; its guide for modders
is phobos-rimworld's `docs/modding/welcome-kit.md`.

## Read this first

- **News is one page per Workshop upload**, holding the versions that upload's Steam change note carried: the first upload its own
  version alone, then each later one the versions since the last. Give `--uploads` to follow your uploads. **Without it, each version
  is its own page.**
- **Every page opens by itself once on the main menu**, unless its upload says `"news": "archive"`. D'thorga Framework shows a player
  new to your mod only its newest page, and the player can turn news off; the rest wait in the archive.
- **The headline is the bold opening of the newest version's first Added item**, else its first Changed item, else its first Fixed
  item. **So begin each item with a plain, bold sentence a player understands.** A page with none gets a plain "what changed in"
  headline.
- **For modders goes to its own tab**: a "For modders" section, or an item whose bold opening is followed by "(for modders)" or which
  starts "For modders:".
- **Sections merge across a page's versions** in the order Added, Changed, Fixed, Balance, Dependencies, Save compatibility,
  Compatibility and limits, then any other heading. A line repeated word for word is kept once.
- **A version's opening paragraphs stay out of the news** (1.256.4, the owner's choice of 15 Dec 2026: "Leave openings out of
  News"): a changelog writes them for its maintainers (who asked, when, the design), and players get the headline and the sections.
  **Only a "Needs <mod> <version>" sentence is kept**, bold or not, from the newest version that has one for that mod, so a page of
  eight versions says once which Framework it needs.
- **An item's brackets written for maintainers stay out of the news too** (1.258.0, the owner's choice of 15 Dec 2026: "Rule,
  then hand-reword"): a bracket, or a part of one between semicolons, that names who asked (the owner, "your card"), a session or the
  agent, a file, a design record's code (GZ10, FDP3), a slice of a round or a date alone. **What says where a setting is, or whether
  it is on, always stays**, with any "owner:" before it cut, and a real name in a list (the HMMWV, M113, Bradley) is never touched.
  Text outside brackets is never changed: **a sentence that speaks to the owner is reworded by hand, in the changelog**.
- **The welcome report warns when the newest page still speaks to maintainers** (1.258.0): `steam-publish show` and the game's
  `welcome` command count the items that, once their brackets are read, still name the owner, a session, a file or the test list, or
  hold a record's code or name inside a bracket, and quote the first, to be reworded before the upload. It is a warning, never a
  failure: a real name in a bracket can trip it.
- **A changelog in Keep a Changelog's form works as it is** (`## [1.2.0] - 2026-11-08`), as does ours (`... - Draft`). Text keeps
  **bold**; a link keeps its words; backticks go.
- **Features come from the bullets under `[h2]What it does[/h2]`**: a bullet's bold lead is the label (a trailing colon dropped), the
  rest its text, and an `[h3]` heading names the group of the bullets after it. **Keep each bold lead short**: it is the card's line.
  **A bullet with no bold lead is detail, not a feature**, and stays off the card (1.247.2), so a list of plain detail can follow a
  picture without its sentences becoming labels.
- **In a repository that publishes with steam-publish, and turns the kit on** (its catalogue's layout `"welcome": true`), **the files are never committed**: `prepare` adds them to the candidate
  (`Defs/PhobosWorkshopNews.xml`, `Defs/PhobosSetupFeatures.xml` at the mod's root, which its `LoadFolders.xml` must load), and
  refuses a mod folder that holds its own copy. `steam-publish welcome MOD --out FOLDER` writes them into an installed copy.
- **The upload history is the catalogue's `uploads` list**, appended by each upload's record. A mod uploaded before 1.244.0 needs it
  once: `steam-publish uploads --backfill --apply` rebuilds it from the receipts, each marked archive, so the past waits in the
  archive. Until then, its news is its last upload alone, archived, and what came after it.
- **A page with no What it does list gives no features file**, and nothing is refused. A repository that wants a list on every card
  checks its own pages.
- **First steps are held against the changelog** (1.247.0): `steam-publish show` and `welcome` say when a mod's first steps last
  changed in git and how many Added items, not for modders, came in versions dated after that day, so a release can catch steps that
  missed a new feature. A version dated the same day counts as known; steps never committed count as changed today. RimWorld's first
  steps are the mod's XML files holding a `PhobosFirstStepsDef`; a game whose renderer has no `first_steps_files` shows no line.
- **Other games**: the builders (`phobos_modkit.welcome`) are game-free. A game's `workshop.json` names its renderer (`"welcome"`), a
  module beside it that turns pages and features into that game's files. RimWorld's is the only one yet; Project Zomboid's would
  write a Lua table for PhobosLib.

## Examples

```text
python -m phobos_modkit rimworld-welcome news --changelog CHANGELOG.md --prefix MyMod_News --out Defs/MyModNews.xml
python -m phobos_modkit rimworld-welcome news --changelog CHANGELOG.md --uploads uploads.json --prefix MyMod_News --out Defs/MyModNews.xml
python -m phobos_modkit rimworld-welcome features --page workshop.bbcode --prefix MyMod_Features --out Defs/MyModFeatures.xml
python -m phobos_modkit rimworld-welcome news ... --check          exit 1 if the file is out of date (for a gate)
python -m phobos_modkit steam-publish uploads --backfill           each mod's upload history from its receipts (a preview)
python -m phobos_modkit steam-publish welcome Framework            what Framework's next candidate would carry
```

Without the kit, the same command is one file: `python dthorga-welcome.py news ...`, made from `bundles/dthorga-welcome.py` with
`python -m phobos_modkit bundle ../bundles/dthorga-welcome.py --python 3.10 --out dthorga-welcome.py` (from `python/`). It needs
Python 3.10 or newer and nothing else. phobos-rimworld publishes it at its reference site's root
(https://phobos-dthorga.github.io/phobos-rimworld/dthorga-welcome.py), bundled from the kit it pins at every site build, beside its
welcome example mod (`examples/DthorgaWelcomeExample`), whose test bundles it afresh and runs it alone against the example's news.

An uploads file:

```json
[{"version": "1.0.0", "date": "2026-11-01", "news": "archive"}, {"version": "1.1.0", "date": "2026-12-01"}]
```

## Reports and options

<!-- generated: options rimworld-welcome -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `news` | Your changelog as D'thorga Framework news Defs. Writes the one XML file named by `--out`. | writes, when without `--check` |
| `features` | A Workshop page's What it does list as your setup card's features. Writes the one XML file named by `--out`. | writes, when without `--check` |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--changelog VALUE` | `news` | the changelog, in Keep a Changelog's form or ours. Required. |  |
| `--uploads VALUE` | `news` | a JSON list of your Workshop uploads (default: each version is its own page) |  |
| `--current VALUE` | `news` | your mod's version now: later entries are left out (default: every entry) |  |
| `--link VALUE` | `news` | a web address for each page's button, such as your mod's Workshop page |  |
| `--prefix VALUE` | all | the start of every defName written, your own (MyMod_News). Required. |  |
| `--out VALUE` | all | the XML file to write, in one of your mod's Defs folders. Required. |  |
| `--check` | all | write nothing; fail when the file is missing or out of date |  |
| `--page VALUE` | `features` | the Workshop page, in Steam's BBCode. Required. |  |
| `--heading VALUE` | `features` | the [h2] heading the list is under | `What it does` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
