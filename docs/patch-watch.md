# patch-watch: our patches waiting on another mod gaining a feature

Some of our patches exist only because another mod has no way to say something in data: an exclusion list, a flag a Def can carry,
an extension point. Once that mod gains the feature, the patch can become data and go. This command keeps the list of such patches,
and says when an update of the other mod shows a **sign** that the feature arrived. D'thorga Companion's patch-watch plugin reads
its JSON. Asked for by phobos-rimworld's owner (decision `patch-retirement-watch`, 8 Dec 2026: "Build the page").

## Read this first

- **It only reads**: the repository's `config/patch-watch.json`, and the other mod's own files on this PC, through the game's
  mod-list reader (any game the kit reads the mods of). Assemblies are read through their metadata, never loaded.
- **A sign is a lead to read, never a verdict.** A watch's signs are guesses at what the feature would be called. When one is found,
  read the mod's update before taking the patch out.
- **"Updated since last checked"** means the mod's assemblies or XML changed after the watch's `checked` date with no sign found:
  read the update for a feature the signs did not guess, then move `checked` to today.
- **Signs match without regard to case**, as parts of names: `"contains": "AutoFill"` finds `AutoFillExclusions` and
  `excludeFromAutoFill`. A match that is there already when a sign is written goes in its `ignore` list, so it never counts.

## The watch list

`config/patch-watch.json` in a repository:

```json
{
  "schemaVersion": 1,
  "watches": [
    {
      "id": "vehicleraid-autofill",
      "game": "rimworld",
      "mod": "gabrieel1482.raidvehicleframework",
      "name": "VehicleRaid Framework",
      "ours": "src/Thing/AutoFillGuard.cs",
      "waitsFor": "A way to keep a vehicle out of its Auto-fill",
      "retiresAs": "A flag on our vehicles' Defs",
      "checked": "2026-12-08",
      "signs": [
        {"kind": "field", "contains": "excludeFromAutoFill"},
        {"kind": "type", "contains": "AutoFillExclu"},
        {"kind": "text", "contains": "noAutoFill", "ignore": []}
      ]
    }
  ]
}
```

| Field | What it is |
| --- | --- |
| `id` | Its fixed name |
| `game`, `mod` | The game (as the kit names it) and the other mod's package ID |
| `name` | The other mod's name, for people |
| `ours` | Where our patch lives |
| `waitsFor`, `retiresAs` | The feature it waits on, and what the patch becomes once it is there |
| `checked` | The day a person last read the mod for the feature |
| `signs` | Each a `kind` (`type`: a type's full name; `field`: a field of any type; `text`: words in its XML) and `contains`; `ignore` is optional |

## States

| State | Meaning |
| --- | --- |
| A sign appeared | A sign's words are in the mod's files, and not in its `ignore` list |
| Updated since last checked | No sign, but the mod changed after `checked` |
| Waiting | No sign, and no change since `checked` |
| Not on this PC | The mod is not installed, or the game's mods can't be read |

**Marking a watch as read** (1.220.0): `patch_watch.mark(text, watch_id, day, seen)` gives the file's text with that watch's
`checked` moved to the day and each match `look` saw added to its sign's `ignore`, so it reads "Waiting" again. D'thorga
Companion's Patch watch page does it with its "Mark as read" button, as a job you approve. The file is rewritten with a
two-space indent.

## A next game

Nothing to add here: a watch names its game, and any game whose mods the kit reads is read. A game whose mods ship code in another
form than .NET assemblies would need a reader for its type and field signs; text signs work already.

## Reports and options

<!-- generated: options patch-watch -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Each watched patch, the mod it waits on, and whether a sign of the feature appeared. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository whose config/patch-watch.json lists the watches. Required. |  |
| `--settings VALUE` | all | a JSON settings file with the games' paths |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--settings`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
