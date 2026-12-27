# RimWorld sources: where each tied mod's public source lives

It finds and checks each tied mod's public repository, for phobos-rimworld's rule to read a mod's public repository before
decompiling it: "the original source will be so much more rich in what it can offer".

## Read this first

- **A repository counts only when it is checked:** an About.xml in it must name the mod's own package ID. A link to another mod is
  ruled out by that check, so there is no hand-kept list of links to ignore. A mod's About.xml is a poor guide on its own: most
  GitHub links in the owner's tied mods were the Harmony mod's, not their own.
- **Unconfirmed is not wrong.** A repository may hold only the source, with no About.xml, or a fork or rename under another package
  ID. The report says which ("its About.xml names X", "no About.xml in it"), for a person to judge.
- **A confirmed repository can still be stale.** The report shows its last push and whether it is archived. Read it at the tag or
  commit matching the build in play, and compare with the installed build when in doubt (`rimworld-archive`).
- **Keyless and slow on purpose.** GitHub allows a client that does not log in 60 API calls an hour and 10 searches a minute.
  Calls are paced, every answer is cached for a week in the kit's cache, and a run that meets the limit says when to run again and
  keeps what it found. It never logs in or sends a token.

- **"Documents only" is an answer too** (1.305.0): some authors put a guide on GitHub and no code. A repository of nothing but
  documents and pictures is named as that.
- **Some authors ship their source inside the mod's own folder.** The register counts the C# files there (`shipped`), so look
  there before decompiling as well.

## Examples

```text
cd python
python -m phobos_modkit rimworld-sources --root ..                  every active mod the project's mods tie into
python -m phobos_modkit rimworld-sources --root .. --write          record the answers in config/source-repos.json
python -m phobos_modkit rimworld-sources --root .. --mod some.id --only-named   one installed mod
python -m phobos_modkit rimworld-sources --root .. --recheck        look again at mods the register already confirmed
python -m phobos_modkit rimworld-sources --root .. --installed --write   every tied mod, switched on or not
python -m phobos_modkit rimworld-sources --root .. --no-search      links only, no GitHub search
```

## Reports and options

<!-- generated: options rimworld-sources -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: reads public pages online. Reads GitHub and Steam keyless, paced and cached; with `--write`, writes config/source-repos.json in the project.

| Option | What it does | Default |
| --- | --- | --- |
| `--root VALUE` | the project whose mods' tie-ins decide what to look up (default: here) | `.` |
| `--mod PACKAGE_ID` | look up this installed mod too; may repeat |  |
| `--only-named` | look up only the mods named with `--mod` |  |
| `--installed` | look up every tied mod installed, switched on or not, and record those not installed as that (1.305.0) |  |
| `--write` | record the answers in config/source-repos.json under the root |  |
| `--recheck` | look again at mods the register already confirmed |  |
| `--refresh` | ignore cached GitHub answers |  |
| `--no-search` | never search GitHub by name; links only |  |
| `--clone-into DIR` | keep a lean clone of each confirmed repository here (under the root), as \<Name>-src; says what they and the drive cost |  |
| `--update-clones` | with `--clone-into`, also bring existing clones up to date |  |
| `--budget-gb N` | warn when the clones together pass this many GB (default 3.0) | `3.0` |
| `--floor-gb N` | no new clone while the drive has less free than this many GB (default 10.0) | `10.0` |
| `--floor-percent N` | no new clone while the drive has less free than this share of its size (default 3.0) | `3.0` |
| `--game VALUE` | the RimWorld folder (else RIMWORLD_PATH, the settings file, Steam's default) |  |
| `--workshop VALUE` | the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game) |  |
| `--config VALUE` | the folder holding ModsConfig.xml (else RIMWORLD_CONFIG_PATH, settings, default) |  |
| `--cache VALUE` | the kit's cache folder (else PHOBOS_MODKIT_CACHE, settings, the system's temp folder) |  |
| `--settings VALUE` | a JSON settings file with the paths above |  |
| `--top N` | rows per table (default 80) | `80` |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--game`, `--workshop`, `--config`, `--settings`, `--cache`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

Which mods: the same tie-ins as [rimworld-archive](rimworld-archive.md), every active mod named in the project's About.xml
(`modDependencies`, `loadAfter`, `forceLoadAfter`) or LoadFolders.xml (`IfModActive`, `IfModActiveAll`), plus any named with `--mod`.

### Where it looks, cheapest first

1. **The mod's About.xml**: its `url` and any GitHub address in it.
2. **Its Workshop page's description**, through the Workshop tool's cache (details are refreshed when an hour old).
3. **A GitHub search** by the words of the mod's name, with "rimworld", only when neither of the above held a confirmed
   repository. The best three results are checked. Bracketed tags and every mark are left out: a colon, dash or ampersand standing
   alone or ending a word empties GitHub's search.
4. **The other repositories of the authors already known** from the tied mods (1.305.0), for a mod still without one: up to three
   whose names hold most of the words of the mod's name. An author with one public repository often has more; on 22 Dec 2026 this
   found about fifteen that phobos-rimworld's search had missed.
5. **One wider search** (1.344.2) by the name's main words alone, for a mod still without one: many a repository never says
   "RimWorld", and GitHub wants every word to match. Only the three results most like the mod's name are checked, by their top
   About.xml.

Each candidate is checked by fetching its top-level `About/About.xml` (from raw.githubusercontent.com, outside the API's hourly
count). If that names another mod, the repository is that mod's and is passed over. If there is none, the repository's file list is
read and up to six About.xml files in it are checked, for repositories that hold several mods.

### The licence, where GitHub names none

GitHub names a licence only from a file it recognises, so an author who states one anywhere else seemed to state none (Combat
Extended's is in its README). Since 1.308.0, where GitHub names none, the author's own words are read, in this order:

1. **The repository's licence files, then its READMEs**, from its list of files. A licence file deeper down speaks only for what lies
   beside it, as a sound's own does. A repository the author links that was not confirmed is read too, but never names the mod's licence.
2. **The mod's own folder**: the same files, and About.xml's description.
3. **Its Workshop page's description.**

All are read, and `licence_read` in the row keeps the `state`, `licence`, `place`, the author's `words` and the day `checked`:

| State | Means | The table shows |
| --- | --- | --- |
| `named` | One known licence, said of the whole mod | `CC-BY-NC-SA-4.0 (README.md)` |
| `terms` | One known licence, with terms added beside it, or a licence file whose full text the tool cannot vouch for | `..., read its terms (...)` |
| `part` | A licence for the art or the sounds alone, or not said of what | `read it: ..., perhaps for a part (...)` |
| `unclear` | Words about a licence that name none the tool knows, or places that name different ones | `read it (...)` |
| `none` | Every place was read, and none says anything | `none found` |
| `unread` | A place could not be read, such as a Workshop page Steam no longer gives | `not all read (...)` |

**Nothing is guessed, and this is not legal advice**: read the words before relying on a licence. A licence without its version is
"read it". What a person found goes in the row's `notes` as `licence`, and wins. A row is read again when the mod was updated since,
with `--recheck`, or when a place could not be read. The reading rules are game-free (`licence_words.py`); a next game's tool gives
them its own places. The list of files is one API call a repository; the files themselves are outside GitHub's hourly count.

## Outputs

### The register

With `--write`, the answers go to `config/source-repos.json` under the root, by package ID: the repository, where it was found,
which About.xml confirmed it, its last push, licence and whether it is archived, the candidates passed over with why, and the date
checked; and, since 1.305.0, whether the repository takes issues, how many C# files the mod ships in its own folder, and the day
its Workshop page was last updated. Mods never looked up go first, so a run GitHub's hourly limit ends has done the most useful
part; a tied mod with no answer yet gets a row whose `missing` says why. A row's `notes` are written by hand and kept: `source`
(a link found by hand), `licence`, `guide`, `report` and `note`. doc-tables' `third-party-sources` table makes a page of it
([doc-tables](doc-tables.md)). Later runs take confirmed mods from the register without asking GitHub again, unless `--recheck`.

## Effects

### Clones, and a watch on what they cost

With `--clone-into DIR` (under the root; phobos-rimworld uses `.local/decompiled`), each confirmed repository is kept as a lean
clone, `DIR/<Name>-src`, and the report says what each one and all of them cost, and how much the drive has free.

- **Lean:** the whole commit history (git's partial clone, `--filter=blob:none`) but file contents only for what is checked out,
  and only source and project files are checked out (a sparse checkout: `*.cs`, project files, About.xml, README, licence,
  changelog). Never textures, sounds or binaries. Git LFS downloads are skipped and nothing in a clone is ever run.
- **`--update-clones`** fetches new history and moves forward only when that needs no merge; anything else is left as it was.
- **Nothing is ever deleted by the tool.** While the drive has less than `--floor-gb` free (default 10 GB) or under `--floor-percent` (default 3%), no new clone
  is made; when that happens, or when the clones together pass `--budget-gb` (default 3 GB), the report adds **"Storage needs a
  decision: nothing was deleted"**, with the largest clones and the choices: free space elsewhere, remove some clones (they come back
  with `--clone-into`), keep them on another drive, or change the limits (`--budget-gb`, `--floor-gb`, `--floor-percent`).
- A folder of the same name that is not a clone is left alone and reported.
- **Some public repositories hold built files only** (DLLs and XML, no C#). The report counts each clone's C# files and says so when
  there are none: the code still needs a decompile, while the history still says what changed and when.
