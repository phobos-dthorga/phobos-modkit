# Steam Workshop publishing: taking a repository's mods to the Workshop

`steam-publish` turns each mod's changelog into Steam change notes, checks the Workshop page, stages a hashed candidate offline,
uploads it when the owner runs it, records what went up, and brings Steam's live state back. It came from phobos-ostranauts'
publishing scripts (owner's request, 8 November 2026), made to work for any game with an adapter: RimWorld and Ostranauts so far.

## Read this first

- **Only the owner uploads**, in their own console or by their own press in D'thorga Companion. `upload` and `update`
  send through the **Steam client** already running and signed in (`--via steam`, the default), or through
  **SteamCMD** (`--via steamcmd`), which asks for the Steam password and Steam Guard code in its own prompt. The tool never
  sees, stores or passes them. Agents, tests and CI never run a real upload.
  Gallery refresh also joins the Steam client on the owner's press; gallery plans are local.
- **Whether an item is still on Steam** (1.213.0): `on-steam` reads Steam's public pages, where a deleted item and a private one
  look the same ("Not visible publicly: deleted, or private"); `on-steam --client` asks the running Steam client as its owner,
  **only on the owner's press** (Steam shows them playing the game while it asks), and names a deleted item "Gone from Steam".
  `start-over` then forgets a gone item so the next upload makes a new one. See [Gone from Steam, and starting over](#gone-from-steam-and-starting-over-12130).
- **New items are always created Private.** Test a private subscription, then update with `--visibility public
  --confirm-public`. Anything wider than Private needs a candidate prepared from committed work.
- **Never retry a create blindly.** If SteamCMD returns no item ID, check your Workshop items on Steam first, then
  `reconcile` the receipt with `--item-id` or `--not-created`. The tool refuses a second create until you do.
- **SteamCMD cannot set Required items; the Steam client route does.** Add them on the item's page (Owner controls, Add/Remove Required Items);
  the uploader prints the list.
- **SteamCMD sets no tags; the Steam client route sets the game file's tags.** RimWorld's own uploader tags an item "Mod" and with each game version (such as
  1.7); after a SteamCMD upload, check the tags. Source: a
  [Ludeon forum report](https://ludeon.com/forums/index.php?msg=337218), not checked against Valve's documentation.
- **RimWorld: About/PublishedFileId.txt must agree with the catalogue.** The game's own uploader writes it; the tool
  writes it too when it records a new item, and refuses to work while the two disagree, so one mod never becomes
  two items.
- **Workshop text may not hold ASCII double quotes or backslashes.** It travels inside a SteamCMD file whose escapes
  Valve does not document. Changelog quotes become typographic ones; pages must use them already.
- **Pages stay under 7,500 bytes** (our headroom; Steam's limit is 8,000), and a change note longer than Steam's
  limit drops its oldest versions and names them in a closing line.
- **A page may hold pictures** (1.160.0): `[img]` with one absolute HTTPS address, on its own; change notes never take
  them. Where a catalogue's layout names `imageBase` (the address its repository's files are served under, such as a public
  repository's raw address), every picture under it must be a committed file, so a page never points at one that is gone.
  Each address counts toward the page's bytes.
- **With `imageBaseAt` and `imageTag` in the layout, an upload freezes its page's pictures at a tag** (1.243.0, the owner's
  card of 14 Dec 2026: "A tag per upload"), so a picture pushed later never changes a page already on Steam. Preparing points
  every `imageBase` address at the tag, and refuses a picture not committed as it is on disk; **the upload creates the tag at
  the candidate's commit and pushes it before anything reaches Steam**, and refuses rather than move a tag. The page in the
  repository keeps its branch addresses. See [Pictures frozen at a tag](#pictures-frozen-at-a-tag).
- **A changed page goes up on its own, with no new version** (1.344.0): `send-page`. See [A page on its own](#a-page-on-its-own-13440).
- **With `commitRecords` in the layout, an upload commits and pushes what it recorded** (1.257.0, the owner, 15 Dec 2026: "make
  uploads commit their own records automatically"): the catalogue, a new item's ID file and the release notes the run wrote, by
  name only, through the repository's own commit guard. One commit per upload, update run, batch or reconcile. See
  [Records committed by the upload](#records-committed-by-the-upload).
- The publishing logic was carried over from phobos-ostranauts' PowerShell uploader (asked for by the owner on
  29 September 2026); the checks against its records are under [Checked](#checked).

## Gallery pictures (1.222.0)

The owner's choices of 9 December 2026: show the current gallery, add, remove and reorder pictures; send them with a
version or alone; automatically prepare smaller copies, showing the result before sending; choose from Steam screenshots,
the game's screenshots, accepted screen pictures or any file. The kit accepts file paths from all four sources; Companion's
picker supplies them. No game-specific paths or screenshot rules belong in this command.

```text
steam-publish gallery show Framework --refresh       OWNER'S PRESS: read Steam's gallery
steam-publish gallery show Framework --json          local state, without contacting Steam
steam-publish gallery plan Framework --from order.json
steam-publish gallery send Framework --what-if        local checks only; nothing written or sent
steam-publish gallery send Framework                  OWNER ONLY: pictures alone
steam-publish gallery discard Framework               forget the plan and starting gallery
```

`order.json` is the whole wanted order: `[{"index": 0}, {"source": "screenshots/new.png"}, {"index": 2}]`.
An index is from the last Steam reading, never the wanted position. Omitted indexes are removed. A new item can have a plan
before its first upload; pictures then go with its private creation. Existing items need a starting reading. A saved plan
rides with the next normal version upload, inside the same item update; pictures alone change no mod version, description,
cover, tags or visibility. SteamCMD is refused whenever gallery changes are waiting.

The JSON answer gives `base`, `wanted`, `hasChanges` and a plan `fingerprint`. Each prepared entry has `source`, `sourceBytes`,
`sourceSha256`, `prepared`, `bytes`, `sha256` and `converted`. The prepared path is the exact copy to show before sending.
Refreshed image rows also carry a local `picture` path (or `pictureError`), so Companion can show Steam's current pictures
without its window fetching any URL. `send --expect FINGERPRINT` refuses a plan changed since the owner was shown it.
The original stays untouched; even a small supported picture is copied so a later change to the original cannot change the send.
Steam images retained after the first changed position are downloaded and prepared at plan time too. All wanted pictures
after that position are ready before a send starts. A video or other non-image preview may stay in the unchanged prefix;
moving one is refused, since video authoring is outside this feature.

[Valve's ISteamUGC documentation](https://partner.steamgames.com/doc/api/ISteamUGC#AddItemPreviewFile) specifies **under 1 MB**
and PNG, JPG or GIF. The agent choice is a conservative decimal ceiling: strictly less than 1,000,000 bytes. Larger pictures
and other formats use the installed [FFmpeg project's converter](https://ffmpeg.org/) to make a JPEG copy: progressively
smaller dimensions and lower quality until it fits, no enlargement, one frame. A missing converter is explained only when one
is needed. Set **FFmpeg for gallery pictures** (`ffmpegPath`, environment `PHOBOS_FFMPEG`) in Settings, or pass `--ffmpeg`;
otherwise it is found on PATH. The FFmpeg build's own LGPL/GPL licence applies; none is bundled here.

Bindings were checked against Valve's published
[isteamugc.h](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/public/steam/isteamugc.h) and
[steam_api_flat.h](https://github.com/ValveSoftware/source-sdk-2013/blob/master/src/public/steam/steam_api_flat.h).
Reordering keeps the unchanged prefix, removes the old tail in descending index order, then adds the wanted tail in order.
The handoff's assumption is that Steam preserves add order; only the owner's observation on Steam confirms the displayed order.
Before mutation, a fresh query must match the starting gallery exactly, and every prepared file must match its hash and byte
limit. A changed gallery or item number is refused. Any refused add/remove stops before submission.

State is local, under the repository's `gallery` folder in the resolved kit cache (`modkitCachePath`, `--cache`): a SQLite
plan with provenance, downloaded originals, prepared copies and gallery-only receipts. Choose a local drive outside the
repository (the owner's cache setting is on K:). A per-mod lock covers edits and sends. Successful sends consume the plan and
require a fresh reading; failures retain it and their receipt. A timeout is an uncertain result: check Steam before retrying;
the next send also re-reads the starting gallery. Gallery-only receipts do not enter release-note history or mark versions sent.

## Examples

Run from the repository, or pass `--root`. A game repository normally calls these through a thin wrapper script.

```text
python -m phobos_modkit steam-publish notes --check           release notes current? pages valid?
python -m phobos_modkit steam-publish notes --write           write workshop/<Mod>/releases/<version>.bbcode
python -m phobos_modkit steam-publish notes --check --base origin/main   content changes came with their records?
python -m phobos_modkit steam-publish status                  every mod: package, blockers, sizes, order
python -m phobos_modkit steam-publish pending                 which items have a newer version than uploaded
python -m phobos_modkit steam-publish prepare Framework [--build]
python -m phobos_modkit steam-publish verify <candidate folder>
python -m phobos_modkit steam-publish upload Framework --create [--what-if]          OWNER ONLY
python -m phobos_modkit steam-publish upload Framework --update [--visibility public --confirm-public]
python -m phobos_modkit steam-publish send-page Framework [--what-if] [--acknowledge-hold]   OWNER ONLY: its page alone
python -m phobos_modkit steam-publish update [--what-if] [--no-build] [--acknowledge-hold]   OWNER ONLY
python -m phobos_modkit steam-publish batch-plan [MODS] [--public] [--acknowledge-hold] [--check-verdicts]
python -m phobos_modkit steam-publish batch-run [MODS] [--public] [--acknowledge-hold] --what-if   OWNER ONLY without --what-if
python -m phobos_modkit steam-publish reconcile <receipt folder> --item-id 123 | --not-created
python -m phobos_modkit steam-publish on-steam [MODS]          still on Steam? public pages only
python -m phobos_modkit steam-publish on-steam --client        OWNER'S PRESS: asks the running Steam client as you
python -m phobos_modkit steam-publish start-over --all-gone [--apply]   forget items your Steam client named gone
python -m phobos_modkit steam-publish pull [--visibility] [--description] [--changelog] [--write]
python -m phobos_modkit steam-publish change-notes [--no-write]
python -m phobos_modkit steam-publish page Framework [--check|--write] [--stdin|--from FILE]
python -m phobos_modkit steam-publish show Framework
```

Mods are named in full or by a unique ending, ignoring case: `Framework` for `PhobosFramework`. `--json` gives JSON
([common options](common-options.md)).

### The flow

```mermaid
flowchart TD
    Notes["notes --write, then --check"] --> Status["status: order, blockers, sizes"]
    Status --> Prepare["prepare MOD (offline, hashed)"]
    Prepare --> Create["upload MOD --create (OWNER: always Private)"]
    Create --> Steam["On Steam: Required items, text, cover, tags"]
    Steam --> Test["Private subscription test"]
    Test -->|"passes"| Public["prepare, then upload MOD --update --visibility public --confirm-public"]
    Public --> Pull["pull --visibility --changelog --write: mark Released"]
    Later["A new version"] --> Update["update --what-if, then update (OWNER)"]
```

## Reports and options

<!-- generated: options steam-publish -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `notes` | Check or write per-version change notes from changelogs. | writes, with `--write` |
| `status` | Every mod's package, blockers, sizes and publication order. | reads only |
| `pending` | Which items have a newer version than the one uploaded, or a changed page. | reads only |
| `prepare` | Stage a checked candidate for one mod, offline. Stages a candidate in the kit's cache. | runs other programs, with `--build` |
| `verify` | Re-check a staged candidate's files. | reads only |
| `upload` | OWNER ONLY: send one candidate to Steam. Only on the owner's press or in their own console; never an agent. | only on the owner's own press |
| `send-page` | OWNER ONLY: send a mod's changed page and its pictures alone, at the version Steam has. Only on the owner's press or in their own console; never an agent. | only on the owner's own press |
| `update` | OWNER ONLY: build, prepare and update every due item. Only on the owner's press or in their own console; never an agent. | only on the owner's own press |
| `batch-plan` | Several mods at once: what would go up, in which order, and why any is left out. Reads git, the installed copies and the test list; never Steam. | reads only |
| `batch-run` | OWNER ONLY: send a batch, one mod at a time, libraries first. Only on the owner's press or in their own console; never an agent. | only on the owner's own press |
| `reconcile` | Settle an uncertain upload's receipt. Settles an upload's receipt. | writes |
| `pull` | Bring Steam's live visibility, page and release dates back. Reads Steam. | writes, with `--write` |
| `on-steam` | Whether each item is still on Steam; keeps the answer for the Publish page. Reads Steam's public pages; `--client` asks the running Steam client as the owner, who shows as playing the game meanwhile: only on their press. | only on the owner's own press, with `--client` |
| `start-over` | Forget items your own Steam client named as gone, so the next upload makes new ones. Forgets items the owner's own Steam client named gone, keeping a copy. | writes, with `--apply` |
| `page` | A mod's Workshop page with its problems; check or save a new text. Writes only the page file, only without problems. | writes, with `--write` |
| `show` | One mod's card: next change note, tags, Required items, receipts. | reads only |
| `uploads` | Each mod's upload history, the in-game news is built from. Writes only the catalogue's upload history. | writes, with `--apply` |
| `welcome` | The welcome kit's files a mod would ship: in-game news, card features. Writes the welcome files into the folder named, such as an installed copy. | writes, with `--out` |
| `change-notes` | Worksheets for tidying each item's Change Notes tab. `--no-write` only counts. | writes |
| `gallery` | Plan a Workshop image gallery; refresh and send use the owner's Steam client. Local plans and prepared copies; refresh and send ask the owner's Steam client; never an agent. | only on the owner's own press |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) |  |
| `--catalogue VALUE` | all | the Workshop catalogue, relative to the root (default config/workshop-publishing.json) |  |
| `--cache VALUE` | all | the kit's cache folder, where candidates are staged (else PHOBOS_MODKIT_CACHE, settings, temp) |  |
| `--settings VALUE` | all | a JSON settings file with modkitCachePath |  |
| `MODS ...` | `notes`, `update`, `pull`, `on-steam`, `uploads`, `change-notes` | (optional) the mods, in full or by a unique ending (none named: every one it applies to) |  |
| `--version VALUE` | `notes` | one version only (needs one mod) |  |
| `--base VALUE` | `notes` | also require changelog and page edits for content changed since this commit |  |
| `--check` | `notes` | fail when generated files are missing or stale |  |
| `--write` | `notes` | write missing or stale files |  |
| `MOD` | `prepare`, `upload`, `send-page`, `page`, `show`, `welcome` | the mod, in full or by a unique ending (Framework for PhobosFramework) |  |
| `--build` | `prepare` | run the catalogue's build command first |  |
| `CANDIDATE` | `verify` | the staged candidate's folder |  |
| `--create` | `upload` | a new item (always private) |  |
| `--update` | `upload` | the mod's existing item |  |
| `--visibility VALUE` | `upload` | default: private, or the recorded one. One of `friends`, `friendsonly`, `private`, `public`, `unlisted`. |  |
| `--candidate VALUE` | `upload` | a staged candidate folder (default: the newest) |  |
| `--confirm-public` | `upload` | needed the first time an item goes public |  |
| `--force` | `upload` | send a version already on Steam again |  |
| `--via VALUE` | `upload`, `send-page`, `update`, `batch-run` | steam: the running, signed-in Steam client (default); steamcmd: Valve's SteamCMD | `steam` |
| `--steam-library VALUE` | `upload`, `send-page`, `update`, `batch-run` | the game's steam_api library, when it cannot be found; remembered locally |  |
| `--new-console` | `upload`, `send-page`, `update`, `batch-run` | SteamCMD in a console window of its own (for a program) |  |
| `--steam-user VALUE` | `upload`, `send-page`, `update`, `batch-run` | SteamCMD: the Steam account name, remembered locally; never a password |  |
| `--steamcmd VALUE` | `upload`, `send-page`, `update`, `batch-run` | SteamCMD: its program, remembered locally |  |
| `--acknowledge-hold` | `upload`, `send-page`, `update`, `batch-run` | private only: pass holds and unpublished dependencies |  |
| `--what-if` | `upload`, `send-page`, `update`, `batch-run` | show the plan; write nothing and never ask Steam |  |
| `--force` | `send-page` | send a page Steam already has again |  |
| `--expect FINGERPRINT` | `send-page` | refuse a page other than the one shown (page.fingerprint in show `--json`) |  |
| `--no-build` | `update` | stage what is already built |  |
| `MODS ...` | `batch-plan`, `batch-run` | (optional) the batch, in full or by a unique ending (none named: every mod with a version or a page waiting) |  |
| `--public` | `batch-plan`, `batch-run` | make the batch's items public too (new items still go up private) |  |
| `--no-check-installed` | `batch-plan`, `batch-run` | leave out a mod whose installed copy differs from the repository (default: on) | on |
| `--no-check-verdicts` | `batch-plan`, `batch-run` | leave out a mod with a test row for its version that has no verdict (default: off) |  |
| `--no-build` | `batch-plan`, `batch-run` | stage what is already built, without building first |  |
| `--acknowledge-hold` | `batch-plan` | take held mods too, private only (as batch-run's) |  |
| `--expect VALUE` | `batch-run` | the plan's fingerprint the owner said yes to; any other plan is refused |  |
| `RECEIPT` | `reconcile` | the upload's receipt folder |  |
| `--item-id VALUE` | `reconcile` | the item Steam shows |  |
| `--not-created` | `reconcile` | Steam shows no such item |  |
| `--visibility` | `pull` | bring back the item's visibility; without any of the three, only report |  |
| `--description` | `pull` | bring back the item's description; without any of the three, only report |  |
| `--changelog` | `pull` | bring back the item's changelog; without any of the three, only report |  |
| `--write` | `pull` | apply; default only reports |  |
| `--client` | `on-steam` | OWNER'S PRESS: ask the running Steam client as its signed-in owner, which sees private items too; else Steam's public pages |  |
| `--steam-library VALUE` | `on-steam`, `gallery` | the game's steam_api library, when it cannot be found |  |
| `MODS ...` | `start-over` | (optional) the mods, in full or by a unique ending (none named: show every mod's state) |  |
| `--all-gone` | `start-over` | every mod your Steam client named as gone |  |
| `--apply` | `start-over` | do it, keeping a copy of what it replaces; default only plans |  |
| `--check` | `page` | check the text given, without writing |  |
| `--write` | `page` | save the text given, only when it has no problems |  |
| `--stdin` | `page` | the text, as UTF-8 on standard input |  |
| `--from VALUE` | `page` | the text, from a file |  |
| `--expect FINGERPRINT` | `page` | with `--write`: save only when the page file still has this fingerprint, as page gave it when the editing began |  |
| `--backfill` | `uploads` | rebuild it from the upload receipts, each marked archive |  |
| `--apply` | `uploads` | with `--backfill`: save it in the catalogue (else a preview) |  |
| `--out VALUE` | `welcome` | write them into this folder, such as the installed copy (else only a summary) |  |
| `--no-write` | `change-notes` | only count entries |  |
| `ACTION` | `gallery` | show local state, save wanted order, discard it, or send pictures only. One of `discard`, `plan`, `send`, `show`. |  |
| `MOD` | `gallery` | the mod, in full or by a unique ending |  |
| `--refresh` | `gallery` | OWNER'S PRESS: read the current gallery through Steam (show only) |  |
| `--stdin` | `gallery` | wanted order as a JSON list on standard input (plan only) |  |
| `--from VALUE` | `gallery` | wanted order as a JSON list from a file (plan only) |  |
| `--ffmpeg VALUE` | `gallery` | FFmpeg for smaller JPEG copies; else ffmpegPath, PHOBOS_FFMPEG, or PATH |  |
| `--via VALUE` | `gallery` | gallery sending requires steam; steamcmd is refused | `steam` |
| `--what-if` | `gallery` | send only: verify the local plan, write nothing and never ask Steam |  |
| `--expect VALUE` | `gallery` | send only: refuse a plan with a different fingerprint from the one shown |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--settings`, `--cache`, `--json` and `--no-redact`, which many commands share.
- Only one of `--check`, `--write` at a time (`notes`, `page`).
- Only one of `--create`, `--update` at a time (`upload`).
- Only one of `--item-id`, `--not-created` at a time (`reconcile`).
- Only one of `--stdin`, `--from` at a time (`page`, `gallery`).
<!-- end generated -->

## Inputs

### The catalogue

`config/workshop-publishing.json` lists every mod; the tool refuses a catalogue that misses one.

```json
{
  "appId": "294100",
  "layout": {"exclude": ["*.record.md"], "build": ["python", "scripts/deploy.py", "--build"]},
  "mods": {
    "PhobosFramework": {"itemId": null, "requires": [], "hold": null},
    "PhobosMedical": {"itemId": "3900000000", "requires": ["PhobosFramework"],
                      "hold": "Held: awaiting play checks", "uploadedVersion": "0.7.0", "uploadedVisibility": "private"}
  },
  "externalRequiredItems": ["1000000001"],
  "externalRequiredItemNames": {"1000000001": "Someone's loader (a made-up example)"}
}
```

`appId` chooses the game adapter. `itemId`, `uploadedVersion`, `uploadedVisibility`, `uploads`, `uploadedPage` and `pageUploads` are
written by the tools from what Steam returned; never invent one. A mod may carry its own `build` command.

| Layout key | Default | What it is |
| --- | --- | --- |
| `mod` | `mods/{mod}` | The mod's source folder; the adapter reads its metadata there |
| `changelog` | `mods/{mod}/CHANGELOG.md` | |
| `page` | `workshop/{mod}/page.bbcode` | The Workshop description |
| `releases` | `workshop/{mod}/releases` | Generated change notes |
| `content` | `mods/{mod}` | The folder uploaded, unless the repository passes its own payload |
| `exclude` | none | Globs left out of the content, by path or file name |
| `preview` | the adapter's | The cover, inside the content |
| `textFolder` | none | A content folder to carry the page and change note (Ostranauts used `documentation`) |
| `scope` | `mods/{mod}/` | Changes here need changelog and page edits (`notes --base`) |
| `dirtyExempt` | none | Folders whose uncommitted changes do not block a wider upload; the catalogue always is |
| `receipts`, `settings`, `worksheets` | under `.local/` | Owner records; keep receipts |
| `staging` | the kit's cache | Where candidates go |
| `pageMaxBytes`, `previewMaxBytes` | 7,500 and 1,000,000 | Our budgets, not Valve figures |
| `pageRules` | all on | `title`, `version`, `status` lines required on the page |
| `build` | none | A command run before preparing, `{mod}` replaced |
| `payloadHook` | none | `"scripts/file.py:function"` inside the repository: builds the item's files |
| `contentPrefix`, `previewSource` | none | A folder in the item the content goes under; the cover's file when it is not in the content |
| `imageBase` | none | The address the repository's files are served under on its branch; a page's pictures there must be committed |
| `imageBaseAt`, `imageTag` | none | Both together freeze an upload's pictures: `imageBase` with `{ref}` where the branch goes, and the tag's name from `{mod}` and `{version}` (phobos-rimworld: `{mod}-v{version}`) |
| `imageRemote` | `origin` | The remote the pictures' tag is pushed to, and the upload's record commit (1.257.0) |
| `commitRecords` | `false` | `true`: an upload commits and pushes what it recorded (phobos-rimworld: `true`) |

### Release notes

Changelogs follow the [Phobos form](release.md#changelogs): an Unreleased section, then
`## [1.2.0] - 2026-11-08 - Draft` or `Released` entries. Each entry becomes
`[h1]<title> <version>[/h1]`, a status line and its body in BBCode. The Markdown kept is paragraphs, dash (`-`) bullets
(hard-wrapped lines join them), `###` headings, `**bold**` and `[label](https://...)` links; anything else is
refused rather than lost. Generated files are never edited by hand.

A release file with no changelog entry is refused, except **a leftover draft**: one this tool wrote, still marked Draft, in a
folder Git ignores. A draft version renumbered after its note was written leaves one; `--write`, and so the Companion's Prepare,
removes it (1.179.1). A file Git keeps, a Released one and anything written by hand are never removed.

A page needs `[h1]<title>[/h1]`, one `[b]Version:[/b] <version>` line and a `[b]Publication status:[/b] ...` line
(each can be switched off with `pageRules`). `--base <commit>` also refuses content changed since that commit without
both a changelog and a page edit.

### Required items

Steam lists what a mod needs under Required items. They come from the game's own metadata, the catalogue's `requires` and its
`externalRequiredItems`, and the Steam client route sets them with every upload.

- **Put a mod up after the mods it needs**: one that is not on Steam yet has no number to list. `status` gives the order.
- **A candidate prepared before that number was known is refused** (1.180.0): prepare a fresh one.
- **A mod uploaded too early** gets the missing ones with its next upload. Nothing is ever taken off the list.
- If Steam turns one down, the upload says which, and it is added on the item's page by hand.

### Games, as data

**Each game is a small data file, `python/phobos_modkit/games/<game>/workshop.json`** (the owner, 23 November 2026:
"The Steam Workshop uploader should be genericized as far as is possible"). The core never names a game; the file says where a
mod keeps what Steam needs. A repository whose game has no file describes it in its catalogue instead, as a `game` block of the
same shape. `steam/publish/game_data.py` reads both.

| Game | App | Title and version | Cover | Tags | The game's ID file |
| --- | --- | --- | --- | --- | --- |
| RimWorld | 294100 | `About/About.xml` `<name>`, `<modVersion>` | `About/Preview.png` | `Mod`, then each `<supportedVersions><li>` | `About/PublishedFileId.txt` |
| Ostranauts | 1022980 | `mod_info.json` `0.strName`, `0.strModVersion` | `preview.png` | none | none |
| Project Zomboid | 108600 | The highest version folder's `mod.info` (`42.15/mod.info`) `name=`, `modversion=` | `preview.png`, a square PNG of 256 or 512 px, at most 1,024,000 bytes | `Build 42` | none (the catalogue) |
| Kenshi | 233860 | The catalogue (title defaults to the folder name); `<mod>.mod` marks the folder | `_<mod>.img` | the catalogue's | `_<mod>.info` `<id>`, when the game's tool made it |
| Workers & Resources | 784150 | `workshopconfig.ini` `$ITEM_NAME`; version from the catalogue | `previewimage.png` | none (the game's own are numbers) | `workshopconfig.ini` `$ITEM_ID`, before `$END` |

**Project Zomboid** suits a repository holding one mod at its top (`"mod": "."`, the game file's default): the item
is built as the game's own uploader builds it, the repository under `Contents/mods/<mod>/` and the cover from
`workshop/preview.png`, with dot files, `workshop/`, `docs/`, `scripts/` and `tests/` left out. It refuses what the game's
uploader refuses (`.exe`, `.dll`, `.zip` and the like) and ends the page with `Workshop ID:` and `Mod ID:` lines, which players
and servers use. **Kenshi and Workers & Resources** keep no release number the tools can read (Kenshi's `.mod` counts saves;
Workers & Resources has none), so each mod's catalogue entry gives its `version`. Their facts, with sources, are in their game
files; Workers & Resources' visibility numbers and tag names, and Kenshi's full tag list, were not found.

| Key | What it says |
| --- | --- |
| `appId`, `name`, `title` | The Steam app number, a short name, and the game's name for people |
| `metadata` | `file` (relative to the mod folder, any letter case, `{mod}` allowed), `format` and the `title` and `version` fields |
| `preview` | The cover, relative to the uploaded folder |
| `tags` | `fixed` tags, then each `fields` value; a catalogue entry's own `tags` are added |
| `required` | Each mod's own Required items from its metadata: `each` element with its `number` and `name` children (XML), or `fields` and `names`; a catalogue entry's `requiredItems` are added. `id` (1.180.0) is the field a mod is named by, its own and in `each`: with it, the repository's own mods a mod needs come from its metadata too, beside the catalogue's `requires` |
| `previewRules`, `refuse` | The game's cover rules (`format` png, `square`, `sizes`, `maxBytes`) and file endings its uploader refuses: blockers |
| `footer` | Lines ending the page as the game's uploader ends it; `{itemId}` and `{field:<name>}` filled in when sending |
| `idFile` | Where the game writes the item number: `file` and `format` (`text`, or `keyvalue` with `key` and `separator`) |
| `layout` | The game's own defaults for the catalogue's layout keys; the catalogue still wins |
| `reminders` | What the owner must still do on Steam afterwards |
| `facts` | The format facts, in our own words, with their sources |
| `hook` | Only where data cannot say it: a module beside the file (`.hook`) whose `read(adapter, folder, item)` gives the title and version |

| Metadata format | A field is |
| --- | --- |
| `xml` | Child elements from the root joined by `/`, any letter case (`supportedVersions/li`); bare `&` forgiven |
| `json` | Keys and list positions joined by `.` (`0.strName`) |
| `keyvalue` | A key on `key=value` lines (`separator` changes `=`; a space splits at the first space); a repeated key gives several values; `quoted` strips double quotes |
| `catalogue` | The mod's own catalogue entry (`title`, `version`, `tags`), for mods with no such file; the title defaults to the folder name |

In any format a field written `catalogue:<key>` comes from the catalogue entry. A metadata `file` may hold `*`; with `"pick":
"highest"` the match in the highest version-numbered folder wins, and `fallback` names a file for when nothing matches. ID files
may also be `xmltag` (one element's text, kept only in a file the game made). A catalogue's `layout` may set `"mod": "."` for a
repository of one mod, `contentPrefix` (a folder in the item the content goes under) and `previewSource` (the cover's file in
the repository). Mod names may hold single spaces.

A game with no file at all, described only by a catalogue block with `"metadata": {"format": "catalogue"}`, uploads its folder as
it is, with the title and version the catalogue gives. Moving RimWorld and Ostranauts to files changed nothing they read: the
titles and versions of all 18 mods in phobos-rimworld and phobos-ostranauts came out the same (23 November 2026), and every
candidate now records its `tags`.

What a package must hold beyond its folder is the repository's policy, not the game's format. **Name it in the catalogue**
(`"layout": {"payloadHook": "scripts/workshop_payload.py:payload"}`), so every runner, a console or D'thorga
Companion, builds the same package; the file must be inside the repository, and is loaded as the repository's own wrapper would
run it. A wrapper may still pass one in, which wins. A wrapper passes it as
a payload hook, `payload(project, mod) -> {relative path: bytes}`, which may also raise on a stale build:

```python
from phobos_modkit.steam.publish.cli import main
sys.exit(main(root=ROOT, settings_file=SETTINGS, payload=my_package_checks))
```

### Adopting it

- **phobos-rimworld:** its AGENTS.md adopts publication tooling in the change that prepares the first mod for its
  public beta gate, not before. Then: a catalogue with `"appId": "294100"`, a `workshop/<Mod>/page.bbcode` per mod, a
  wrapper script, `exclude` for files that should not ship (asset records), and a rule in its AGENTS.md. Its
  changelogs already pass `release changelog`, except one bracket in D'thorga Factory Additions 0.11.0 (8 November 2026).
- **phobos-ostranauts:** when it next touches its publishing scripts. Its catalogue needs `layout` entries to keep
  its behaviour: `scope` of `src/{mod}/`, `mods/{mod}/` and `translations/{mod}/`; `dirtyExempt` of `docs/research/`
  and `docs/development/`; `textFolder` of `documentation`; and its package checks (the `dist/` package, plugin DLLs
  against compiled output, read-only data headers, sounds, translations) as a payload hook. See
  [migration](migration.md) for every difference.

## Outputs

### Preparing

`prepare` runs every check, then writes a fresh folder (older ones are kept) holding `content/` (what the item will
hold), the page and change note, `workshop.vdf.draft` and `manifest.json` with each file's SHA-256 hash, the version,
commit, blockers and text sizes. Candidates live in the kit's cache folder, outside a cloud-synced repository.

Blockers: a catalogue `hold`, a missing or oversized cover, and a dependency with no item yet. A Private upload with
`--acknowledge-hold` may pass a hold or an unpublished dependency, for the owner's own test; a missing cover never.

The change note holds every changelog version after the item's `uploadedVersion`, newest first, so versions never
uploaded on their own still reach players. A first upload carries its own version only.

### Welcome files (1.244.0)

With the layout's `"welcome": true`, for a game whose `workshop.json` names a `welcome` renderer (RimWorld's does), `prepare` adds the welcome kit's files to `content/`
and lists them in the manifest's `welcomeFiles`: the mod's in-game news, one page per upload holding what that upload's change note
held, and its setup card's features from the page's What it does list. They are worked out afresh for every candidate and never
committed; a mod folder holding its own copy is refused. **The news follows the catalogue's `uploads` history**, which each
upload's record appends to; for a mod uploaded before 1.244.0, run `uploads --backfill --apply` once, and until then its news starts
at its last upload. `welcome MOD --out FOLDER` writes the same files into an installed copy. How they read, and the command for
other modders, are in [the welcome kit](welcome-kit.md).

### For a program's Publish page

`page` and `show` are what D'thorga Companion's Publish page reads and writes; with `--json`, the envelope's `data`
holds everything it shows, and `status` and `pending` carry their rows there too.

- **`page MOD`** gives the page's text, its path, whether it exists (a missing page is offered as a starter with the three
  required lines, never written), its size against the budget, and **every problem at once**: unknown or unbalanced tags,
  ASCII quotes or backslashes, size, and the title, version and status lines. **`--check`** checks a text given on standard
  input (`--stdin`) or in a file (`--from`) and fails when it has problems; **`--write`** saves it, only when it has none, with
  LF line endings. Release notes are not rewritten by saving a page. The answer's `fingerprint` stands for the file as it is now;
  **`--write --expect FINGERPRINT`** (1.340.0) refuses when the file changed after the text was begun, so no save writes over
  another's.
- **`show MOD`** gives one mod's card: title, version, tags, what the next upload would be, blockers, sizes, the Required
  items it would set, **the change note exactly as Steam would get it**, the item and what was last sent, whether an update is
  due, the game's reminders, and every receipt, newest first. A mod that is not ready says why in `error` and shows the rest.

**Every answer a program reads carries data** (the shapes the Companion's Publish page asked for): a refusal is
`{"ok": false, "refusal", "lines"}`; `upload --json` and `update --json` put what the uploader says in the report and give
`{"ok", "receipt", "itemId", "status", "lines"}` (`update` adds `updated`; a what-if adds `whatIf`), where `ok` means nothing
was due, a what-if, or a receipt whose sender said the files went up (still not proof); `prepare` gives `{"candidate",
"manifest"}`, `pull` `{"rows", "written"}` and `notes` `{"state", "checked", "files"}`. `pending` rows (and `batch-plan` rows) carry
`onSteam` (1.213.0): the last reading's word on the item, `{"state", "words", "via", "at", "result"}`, or null; `on-steam` gives
`{"via", "why", "at", "appId", "items"}` and `start-over` `{"rows", "applied"}`. Receipts record the sender's word as
`senderOk`.

### Tidying change notes

Steam has no tool route to edit or delete a change note: [ISteamUGC](https://partner.steamgames.com/doc/api/ISteamUGC)
and SteamCMD only add one per upload. `change-notes` rebuilds each item's entries from the receipts and writes a
worksheet: an entry repeating a version gets a one-line pointer, and a Draft heading on a now-public item becomes
Released or Uploaded privately. Paste the text into the item's Change Notes tab. Receipts live only in the checkout
that uploaded.

## Effects

| Command | Writes | Reaches Steam |
| --- | --- | --- |
| `notes` | Generated change notes, only with `--write` | No |
| `status`, `pending`, `verify` | Nothing | No |
| `prepare` | A new candidate in the staging folder; the mod's older ones go into the store beside it | No |
| `upload`, `update` | Receipt, catalogue records, RimWorld's ID file | **Yes, through SteamCMD, owner only** |
| `batch-plan` | Nothing | No |
| `batch-run` | As `upload`, for each mod of the batch, and its release notes | **Yes, owner only** |
| `reconcile` | The receipt and catalogue records | No |
| `pull` | Catalogue, page and changelog, only with `--write` | Public API, no key |
| `change-notes` | Worksheets in `.local/workshop-change-notes/` | No |
| `page` | The page file, only with `--write` and only without problems | No |
| `show` | Nothing | No |
| `on-steam` | Its answer, in the kit's cache | Public API, no key; **with `--client`, the Steam client as the owner, owner's press only** |
| `start-over` | Only with `--apply`: the catalogue entry, the game's ID file, the receipts moved into the kept copy | No |

### Pictures frozen at a tag

A page whose pictures load from the repository's main branch would change the moment a redrawn picture is pushed, before the
version it shows is uploaded. With `imageBaseAt` and `imageTag` in the layout:

1. **Preparing** writes the candidate's page with each `imageBase` address moved to `imageBaseAt` at the tag (`PhobosWeather-v0.3.0`),
   and records the tag in the manifest's `imageTag`. It refuses a picture the page names that is not committed, or differs from the
   committed one. A tag already made for this version at an earlier commit, with every picture the same, is kept, and the manifest's
   `imageCommit` names its commit (1.303.0), so an upload Steam refused after its tag was pushed can be sent again. **A picture
   changed since takes a tag of its own** at the same version: `PhobosWeather-v0.3.0-page2`, then `-page3` (1.344.0; before, this was
   refused until the version was raised). The repository's own page keeps `imageBase`.
2. **Uploading** says which tag, then, after every other check and before the receipt, makes the tag at the candidate's
   `imageCommit`, else its `sourceCommit`, if this clone lacks it (an annotated tag, "Workshop page pictures for MOD VERSION"), and pushes it to
   `imageRemote`. A tag already on the remote at the same commit is kept, so a private upload and then a public one of the same
   candidate share it. **Either copy at another commit stops the upload with nothing sent**: a tag is never moved, so fetch the tags
   and prepare again, which takes the next one. A push that fails stops it the same way. A what-if run makes and pushes nothing.

Tags are made going forward only: a page already on Steam keeps its branch addresses until its next upload.

### A page on its own (1.344.0)

The owner's choice by card, 27 Dec 2026: "Teach the kit page-only uploads". phobos-rimworld's twelve pages had been redone while nine
of its mods were on Steam at their current versions, and a version is never raised only for its page. `steam/publish/page_only.py`.

- **Steam is sent the description and nothing else**: no files, title, cover, tags, visibility or change note, so players download
  nothing. Valve's guide says a key is given ["if the key should be
  updated"](https://partner.steamgames.com/doc/features/workshop/implementation#SteamCmd). Both senders can do it.
- **`pending` and `show` say when a page waits**: its words, or a picture it shows, are not what Steam was last sent, **at the version
  Steam has**. A version still to be sent takes its page along, so its page never goes alone.
- **Changed pictures are frozen at the next page tag**, and the first tag never moves. With only words changed the tag it has is used.
- **No candidate is prepared**: `send-page` checks the page, its size and that it and its pictures are committed, makes the tag, writes
  a receipt (operation `page`, with the very text beside it) and sends. `--expect` holds it to the page shown (`page.fingerprint` in
  `show --json`). A hold is passed as `upload` passes one: private items only, with `--acknowledge-hold`.
- **The record is kept apart from the versions'**: the catalogue's `pageUploads` (version, date, visibility, tag), so the in-game news
  and the change notes know nothing of it. `uploadedPage` is the fingerprint of the page Steam was last sent, by either kind of upload.
- **When the mod's own files changed too** at that version, the page still goes and the plan says so (the owner's card, 27 Dec 2026).
- **A candidate prepared before the page went is refused**, since it would put the older page back. A gallery plan is left waiting.
- **Without page tags** (no `imageTag`), a page waits by its words alone, once an upload has noted which page it sent.

### Records committed by the upload

Two rounds of uploads in a row (14 and 15 Dec 2026) left phobos-rimworld's catalogue with its new uploaded versions uncommitted on
the owner's disk, while their tags were already pushed. With `"commitRecords": true` in the layout (`steam/publish/record_commits.py`):

1. **Before the run** (an upload, `update`, `batch-run` or `reconcile`), the repository's uncommitted paths are noted.
2. **After it**, the files the run recorded are committed by name, `git commit -- PATH...`, and pushed to `imageRemote` on the
   current branch: the catalogue, the files the game's adapter wrote for a new item ID, and the run's mods' release notes (layout
   `releases`). Only a path the run changed goes in, so another session's work in a shared tree is never carried. The message is
   "Record the Workshop uploads of DATE: MOD VERSION (VISIBILITY), ...". A batch or an update run makes one commit for all its mods,
   including after a failure part-way.
3. **The repository's commit guard judges it**, as any commit; it is never bypassed. **A commit of the catalogue alone whose change
   is upload records and nothing else passes the guard without a full gate run** (1.301.0, the owner's choice of 22 Dec 2026), as
   [the gate](gate.md#the-commit-guard) says; a commit with other files still needs one, so when the guard refuses the whole set,
   the catalogue is committed alone and the other files are named.

**Before 1.301.0 this never worked in phobos-rimworld.** Every upload from 15 to 22 Dec 2026 left its record uncommitted, as the
batch logs show: the guard refused each one ("Staged files no passing run saw like this"), because an upload writes its record
after the gate last ran, and each later run then found that refused record still there and committed nothing. Sessions committed
the records by hand.

**An earlier upload's record still uncommitted goes in with the next**, and the message names it ("and earlier uploads left
uncommitted: ..."). **Nothing is committed when the catalogue had other uncommitted changes before the run**, because the commit
would carry someone else's edit; nor when the repository is not on a branch. A refused commit puts the files back as changed and
unstaged, and a refused push keeps the commit for the next push. Neither undoes the upload, which Steam already has: each says
what is left to do, on a line starting "Warning:", which D'thorga Companion marks as a warning in the run's lines.

**What counts as upload records** (`steam/publish/record_shape.py`): the committed catalogue's layout sets `commitRecords` and the
layout is unchanged; the text is exactly as the uploader writes it (two-space JSON, a newline at the end), so nothing hides in a
duplicate key; no mod is added or removed; in each mod only `itemId` (from none to a number no other mod has), `uploadedVersion`,
`uploadedVisibility` and `uploads` change, with the old history kept as it was and new entries (a version, a date, a visibility)
only added at its end, the last of them the version now recorded; or `uploadedPage` and, in the same way, `pageUploads` (1.344.0).
Anything else is not a record.

### Uploading (owner only)

**Two senders, chosen per upload** (the owner's choice of 23 November 2026), in `steam/publish/senders.py`:

| | `--via steam` (default) | `--via steamcmd` |
| --- | --- | --- |
| Login | The Steam client already running and signed in; nothing asked | SteamCMD's own prompt; `--new-console` gives it a window of its own, for a program |
| What it needs | The game's own `steam_api64.dll`, found from Steam's records of the install (`--steam-library` or `PHOBOS_STEAM_LIBRARY` otherwise) | [Valve's SteamCMD](https://developer.valvesoftware.com/wiki/SteamCMD), installed by the owner; `--steamcmd` and `--steam-user` once |
| Tags and Required items | Set (`SetItemTags`, `AddDependency`) | Not settable: the uploader says what to set on Steam |
| Progress | Steam's own figures, as progress lines (`PHOBOS_MODKIT_PROGRESS=1`) | SteamCMD's window |
| While it runs | Steam shows the owner as playing the game | |

Both remember their paths and account name in `.local/workshop-settings.json`, never a password, and write the same receipt.
A create through the Steam client records the new item's number the moment Steam gives it, so if the files then fail to go
up, the next upload updates that item instead of making another. **The Steam client route reads three of Valve's answer
structures** (`CreateItemResult_t`, `SubmitItemUpdateResult_t`, `AddUGCDependencyResult_t`) as Valve's headers lay them out; a
test holds the layout, and RimWorld 1.7's own library was checked to export every function it uses (23 November 2026). It has
not yet sent anything to Steam.

**Older candidates keep each file once** (1.336.0, `older.py`). A mod's newest candidate stays a plain folder, as Steam must be handed
one. `prepare` turns the others into lists beside a store, outside the staging folder, so none is taken for a candidate. Each is read
back and matched before its folder goes. **To send an older one again, name its old folder** to `--candidate`: it is built again there,
and refused if it no longer matches its receipt.

In order, `upload`:

1. For an update, stops when this version is already on the item with this visibility (`--force` sends it again).
2. Takes the newest candidate (or `--candidate`), re-checks every hash, and checks it matches the source version,
   the catalogue's item ID, the last uploaded version and the operation.
3. Applies the rules: blockers, Private-only creation, committed work for wider visibility, `--confirm-public` when
   an item first goes public, no second create while one is unresolved.
4. Writes `receipt.json` (and, for SteamCMD, `upload.vdf`) under `.local/workshop-receipts/<Mod>/` **before** Steam is
   asked. A public
   upload sends "Not published" status lines as public and Draft headings as Released on the day; the repository is
   untouched until you record it.
5. Sends: the Steam client creates the item if needed, sets its title, page, visibility, tags, files and cover, submits
   it with the change note and sets its Required items; or SteamCMD runs `+login <account> +workshop_build_item <file>
   +quit` and its fresh logs are kept.
6. Records the item ID Steam gave (a create), and the version and visibility sent, in the catalogue: commit it. A failed update records nothing, so its versions are described again next time.

Neither sender's answer is proof: receipts end `created-unverified` or `submitted-unverified`. Open the item and
check it. `update` does all of this for every item whose mod has a newer version, dependencies first, building each
with the catalogue's `build` command unless `--no-build`, and stops at the first failure.

### Several mods at once (1.210.0)

The owner asked on 7 Dec 2026 for "some method of publishing and updating ALL or MULTIPLE mods in one go, with appropriate warnings
and such". `batch-plan` says what a batch would do and only reads; `batch-run` sends it, **owner only**, one mod at a time through
the same path as `upload`, so every rule above still holds for each mod. D'thorga Companion's Publish page is built on the two
(its `docs/publishing.md`, "Several mods at once"). The code is `steam/publish/batch.py`.

**The owner's choices, by card, 7 Dec 2026:**

- **"Batch may go public"**: an update keeps its item's own visibility and a new item goes up private; `--public` makes the batch's
  items public too (new items still go up private). The Companion asks a second, stronger yes that names every item, its version
  and "everyone" before it sends `--public`.
- **"Stop, unless it's unrelated"**: when a mod fails, every mod in the batch that needs it, directly or through another, is
  skipped; the others carry on, and the end says what was sent, what failed, what was skipped and what was left out.
- **Always left out**: work on the mod not committed or not pushed, and a library of the repository it needs that Steam has at an
  older version than the repository, when that library is not in the batch.
- **Two settings**: `--check-installed` (on by default; `--no-check-installed` turns it off) leaves out a mod whose installed copy
  differs from the repository; `--check-verdicts` (off by default) leaves out a mod with a test row for its version that has no
  verdict. The Companion keeps both under Settings, Publishing.
- **Libraries first** (an agent default the owner saw on the card): the repository's publication order.

**What a plan says, for each mod** (`--json` gives it all under `data`): its version and what Steam has, whether it is chosen,
its state (`go`, `blocked`, `not-chosen` or `nothing`), the upload (`create` or `update`), the visibility it goes up as
(`sendAs`), whether it goes past a hold, every reason it is left out (`blockers`), notes, and the mods it needs. `order` lists the
mods that go, and `fingerprint` is what a yes is for. With no mods named, the batch is every mod with a version waiting: an item
whose version differs from the one Steam has, or a mod not on Steam yet (agent default: a new item counts as waiting).

**A mod whose page alone changed is chosen too** (1.344.0; the owner's card, 27 Dec 2026: "Yes, ticked"), with the operation `page`. Only
its page, pictures and hold are checked. It waits for no library, and nothing is skipped when it fails.

**A run never hangs in silence (1.221.0;** the owner's screen note of 8 Dec 2026, "It keeps stalling here", where a batch sat on
its first mod while a full rebuild waited on another build's lock):

- **One build for the batch**: a build command part that is exactly `"{mods}"` becomes the names of every mod that goes, so one
  build serves them all instead of a rebuild of everything (`"{mod}"` still fills in one mod's name).
- **A time limit**: a build over `BUILD_SECONDS` (10 minutes, an agent default) is stopped, and its mods fail with the reason; the
  rest of the batch carries on as after any failure.
- **Each step said**: "Building", "Writing its release notes", "Preparing the upload" and "Waiting for Steam" each go to the
  progress label and the lines.
- **A log of each run**: every line, as it happens, to `batch-YYYYMMDD-HHMMSS.log` in `PHOBOS_BATCH_LOGS`, else
  `%LOCALAPPDATA%` (or `XDG_DATA_HOME`)`/phobos-modkit/batch-runs`; the newest 30 are kept. The run's first line names it.

How each blocker is read:

| Blocker | Read from |
| --- | --- |
| Not committed | `git status` on the mod's scope, changelog, page and content, and the code projects that build it (from `config/installs.json`'s `build`, so shared build files count). The catalogue and the release notes an upload writes, and `dirtyExempt`, never block |
| Not pushed | Commits on those paths between the branch's remote copy (as last fetched; the plan never fetches) and `HEAD`. A branch with no remote copy blocks every mod |
| A library Steam has older | The library's version in the repository against the one last uploaded. **The repository's version stands for the version the mod needs**, since a mod is built and played against the library beside it (agent default; a game whose mods name their minimum versions, as Ostranauts' `config/mod-dependency-minimums.json` does, could narrow it with an adapter hook) |
| A held mod | Its hold, unless `--acknowledge-hold`: then it goes up private, never public, and an item already wider than private is left out |
| Going wider than private | Every change in the repository committed, and the release notes for the version written and committed, as `upload` requires |
| The package | `stage.package_blockers`, the same list a candidate gets: cover, the game's blockers, a game run's standing finding. When the run builds first and the package cannot be made before the build (Ostranauts' "rebuild first"), it is a note, and checked again after the build |
| Installed copy (setting) | `config/installs.json`: the installed folder file by file against the repository's, and whether its code changed since its build. A mod not installed is left out. Where the repository keeps no install list, the plan says it cannot compare, and nothing is left out for it |
| Test verdicts (setting) | `config/test-evidence.json`'s test list: rows naming the mod at this version (by the products' row names) with no verdict in the list or the Companion's verdicts. A mod with no rows for its version is not left out (agent default) |

**`batch-run`** plans again from a fresh reading, and with `--expect FINGERPRINT` refuses any plan but the one the owner said yes
to. Then, for each mod that goes: the catalogue's `build` (once per command; a failed build fails every mod it builds), release
notes, `prepare`, and `upload` with the plan's operation and visibility (`--confirm-public` only for `sendAs` public,
`--acknowledge-hold` only for a held mod). A mod counts as sent only when the catalogue records its version and visibility.
`--what-if` plans and says what would go, and builds, prepares and sends nothing. Its answer is `{"ok", "plan", "results",
"lines"}`, `ok` false when anything failed or was skipped; progress lines count the mods.

### Pulling from Steam

`pull` reads Valve's
[GetPublishedFileDetails](https://partner.steamgames.com/doc/webapi/ISteamRemoteStorage#GetPublishedFileDetails)
without a key: `--visibility` records the item's live visibility, `--description` replaces the page with the live
text (never when Steam shows another version), and `--changelog` marks a public item's uploaded version Released,
dated by Steam's last update in local time, and writes its notes again. Private and friends-only items read as not
found and are left alone.

### Gone from Steam, and starting over (1.213.0)

The owner, 7 Dec 2026: "I deleted all of my mods from Steam for Rimworld so I could start over with the CHANGELOGs ... But Companion
seems to have no ability to detect when things are no longer there on Steam! Please rectify this." The code is
`steam/publish/presence.py` and `Session.details` in `steam/client.py`. The design below is the agents' (agent defaults), for the
owner to revise.

**Two ways to ask, one record.** Valve's keyless GetPublishedFileDetails answers `result` 9 for a deleted item and for a private or
friends-only one alike, so the public pages alone can never say an item is gone; the owner's own Steam client can, because it is
signed in as the item's owner.

| | `on-steam` (public pages) | `on-steam --client` (as the owner) |
| --- | --- | --- |
| Asks | [GetPublishedFileDetails](https://partner.steamgames.com/doc/webapi/ISteamRemoteStorage#GetPublishedFileDetails), no key | The running Steam client, through the game's own steam_api library, as uploads do |
| Says of a deleted item | Not visible publicly: deleted, or private | **Gone from Steam** |
| Says of a private item | Not visible publicly: deleted, or private | On Steam |
| Runs | Any time; manifest `owner-press` only with `--client` | **Only on the owner's press**: Steam shows them playing the game while it asks |

- **The client's question** is Valve's [ISteamUGC](https://partner.steamgames.com/doc/api/ISteamUGC) details query:
  `CreateQueryUGCDetailsRequest` (up to 1,000 items, Valve's figure), `SetAllowCachedResponse(0)`, `SendQueryUGCRequest`,
  `GetQueryUGCResult` for each item and `ReleaseQueryUGCRequest`. Of each `SteamUGCDetails_t` only `m_nPublishedFileId` and
  `m_eResult`, its first two fields, are read; no other layout is assumed.
- **Which results it relies on**: `k_EResultOK` (1) is on Steam and `k_EResultFileNotFound` (9) is gone, the numbers in Valve's
  `steamclientpublic.h`. Valve's ISteamUGC page describes `SteamUGCDetails_t.m_eResult` only as "the result of the operation", so
  that a deleted item answers 9 is how Steam answers, not a documented promise; any other code is shown as "Steam did not say", with
  the code, and is never taken as gone. The first press on a real Steam settles it.
- **When the client cannot be asked** (Steam not running or not signed in, the game's library not found), the reading says why in
  words and reads the public pages instead.
- **Each way's latest answer is kept** in the kit's cache (`steam-publish/on-steam/<repository>/on-steam.json`), so `pending`,
  `batch-plan` and the Companion show it without asking again. The client's word on the catalogue's current item number wins over
  the public one.
- **A gone item is not live**: `pending` no longer counts its update as due, `batch-plan` leaves it out with "start it over first",
  and `upload --update` refuses it.

**Start over** (`start-over MODS` or `--all-gone`, writing only with `--apply`) is the one sanctioned way past "never create an item
twice": the owner's own Steam client's word that the old item is gone. It takes only a mod whose item the last client reading named
gone, **within 24 hours** (agent default), **for the item number the catalogue still holds**. For each it:

1. keeps a copy under the layout's `startOver` folder (`.local/workshop-start-over/<mod>/<time>-<item>/`): `start-over.json` with
   the catalogue entry and the client's answer, the game's ID file as it was, and the mod's upload receipts, moved there whole;
2. forgets the number in the game's ID file as `workshop.json`'s `idFile` defines it (a `text` file is removed, a `keyvalue` line
   dropped, an `xmltag` element emptied);
3. clears the catalogue's `itemId`, `uploadedVersion` and `uploadedVisibility`, so the next upload, alone or in a batch, makes a new
   private item.

It leaves changelogs' Released marks as they are (the owner is rewriting the changelogs), and names any other mod whose own
metadata still points at the old number as a Required item, without changing it.

**The four questions** (`rules/designs.md`). It lets the owner see which items Steam no longer has and start those mods over in one
press. It stops an update being sent to an item that is gone, and a second item being made while the old one may still be there. It
changes the Publish page from trusting the catalogue to asking Steam. What outside notices: Steam itself (the owner shows as playing
the game during a client reading), and the Companion's Home, whose "versions waiting" no longer counts a gone item. **Risk: low**
(agent's grade): it changes only the repository's own records, keeps a copy of each, and acts only on the client's word; nothing on
Steam changes. No setting is added.

**What a next game needs**: nothing but its `workshop.json` `idFile`, which every game with one already has; a game without one
has only the catalogue cleared.

## Limits

### Checked

`on-steam` against Steam's public API, 7 Dec 2026: phobos-rimworld's nine items with numbers all read "Not visible publicly:
deleted, or private" (result 9; the owner had deleted them, and they were private before); phobos-ostranauts' read six on Steam and
four not visible publicly (its private items). The client route and Start over ran only against stand-ins.

Run read-only on 8 November 2026 against phobos-ostranauts, whose scripts made its real uploads, and compared with those scripts:

| Check | Result |
| --- | --- |
| Release notes for 444 changelog entries | Byte for byte the same as the committed files |
| Due updates (`pending`) | Same 5 of 10 items |
| Combined change notes, all 10 mods, plus three far-back starting versions that need versions cut | Byte for byte the same |
| Change-note worksheets from its real receipts | Same counts for all 10 items |
| `pull` against Steam's public API | Same findings for all 10 items |
| 149 registered constants | All verified |

Tests (`tests/test_steam_publish.py` and the `test_release_*` files) build made-up repositories in temporary folders
and use stand-ins for SteamCMD and Steam's API. None of this is an upload test.
