# rimworld-def-check: a repository's own Defs against the classes they fill

Every Def of a repository's mods read as the game would read it at load: each element a field its class has, each value one the
field can take, each class it names found, and each Def a field names defined somewhere. The game logs the same faults at start-up;
this finds them before a commit. First built for phobos-rimworld's gate (1.239.0), from its gate review's item 8.

## Read this first

- **Most of it needs the game installed.** With the game, its own assembly and Defs are read, and so are the installed mods the
  repository's mods name. Without it (on CI, say), only the repository's own classes are checked: a vanilla `ThingDef` is judged only
  for the classes of the repository's own placed inside it, and no Def reference is checked. The report's opening says which.
- **What loads only with a mod that is not installed is not judged** for classes and Def names (a load folder's `IfModActive`, a
  `MayRequire`, an About.xml dependency); the report names those mods.
- **The repository's patches are applied first**, so what they put into the game's and other mods' Defs is checked as well, at the
  patch's own line. Elements inherited from another mod's parent Def are never reported: they are that mod's.
- **It reads assemblies as files and never loads them.** What each assembly held is kept in the kit's cache by its size and time, so
  a second run reads only what changed (about 10 s for phobos-rimworld's 10 mods with 83 tied mods installed).

## Examples

```text
python -m phobos_modkit rimworld-def-check --root REPO           every Def of the repository's mods
python -m phobos_modkit rimworld-def-check --root REPO --gate    exit 1 on a finding the repository has not accepted
python -m phobos_modkit rimworld-def-check --root REPO --no-game only the repository's own assemblies, as on CI
```

## What it checks

| Check | Needs the game | The game at load (1.7) |
| --- | --- | --- |
| An element names a field of its class (or a `LoadAlias` of one), with the nearest field as a hint | for the game's classes | an error, the element ignored |
| A number, whole number, true or false, or an enum's value is one the field can take | for the game's classes | an error |
| A `Class` attribute, or a Def's tag, names a type an assembly defines | for short names | an error, the object not made |
| A field holding a Def names a Def of that type (or one built on it) | yes | "could not resolve cross-reference" |
| `StatModifier`, `SkillRequirement` and `ThingDefCountClass` items (`<Steel>50</Steel>`): the tag a Def's name, the text a figure | yes | an error |
| A `ParentName` names a Def that exists | yes | an error, the Def left without its parent |
| A file is well-formed XML | no | the file skipped |

- **A short class name** (`CompProperties_Power`) is looked up as the game does: in its own namespaces (`Verse.GenTypes`'
  list, from RimWorld, Verse and LudeonTK to System), in its assembly and every mod's. A name found nowhere is a fault only when the
  game was read and the element waits on no mod that was not.
- **A class in one of the repository's own namespaces** (taken from its own assemblies, leaving out the game's namespaces) that no
  assembly defines is always a fault, with the game or without it.
- **Defs made in code** count as defined: the game's blueprints, frames, meat, corpses, techprints, neurotrainers and generated
  recipes, and Vehicle Framework's blueprints, as `made-in-code.json`'s `defNames` lists them (`*` standing for the Def they are made
  from). A Def that some other mod makes in code counts as missing: accept it, with why.
- **A Def whose own type no assembly read describes** (another mod's Def type, with that mod not installed) counts by its name alone.

## The repository's settings

`config/def-check.json` in the repository, every key optional:

```json
{
  "mods": "mods/*",
  "version": "1.7",
  "accept": [{"says": "words of the problem", "def": "Its_DefName", "file": "part of its file", "why": "why it is right anyway"}]
}
```

- `mods`: a glob, from the repository's root, of the mod folders to check (default `mods/*`); a folder needs `About/About.xml`.
- `version`: the game version whose load folders are read; each mod's newest without it. A mod with none for it is listed as not read.
- `accept`: findings that are right anyway. An entry matches a finding whose problem contains `says` (and, when given, whose Def is
  `def` and whose file contains `file`); one that matches nothing is listed under "Accepted findings that no longer happen".

## Not checked

- Classes that read their own XML (`LoadDataFromXmlCustom`) are not looked inside, except the three list items above.
- Other mods' patches are not applied; a patch of the repository's whose XPath the patcher cannot follow changes nothing here.
- Dictionary fields are not looked inside.

## Reports and options

<!-- generated: options rimworld-def-check -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: reads only.

| Option | What it does | Default |
| --- | --- | --- |
| `--root VALUE` | the repository whose mods are checked (default: here) | `.` |
| `--version VALUE` | the game version whose load folders are read (default: config, else each mod's newest) |  |
| `--game VALUE` | the RimWorld folder (else RIMWORLD_PATH, the settings file, Steam's default) |  |
| `--workshop VALUE` | the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game) |  |
| `--settings VALUE` | a JSON settings file with rimworldPath and workshopPath |  |
| `--cache VALUE` | where what was read from assemblies is kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder) |  |
| `--no-game` | read only the repository's own files, as where the game is not installed |  |
| `--gate` | exit 1 on a finding config/def-check.json does not accept |  |
| `--top N` | findings shown (default 40) | `40` |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--game`, `--workshop`, `--settings`, `--cache`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
