# code guards: has anyone written a new copy of a rule we keep in one place?

Once a repeated rule has been gathered into one shared place (a helper, a service, a constant), a new copy written elsewhere is
the same fault coming back. A repository lists its "one place" rules as patterns; `code guards` finds every new copy and fails,
so a repository's gate holds them. Read by a person, an agent session before a commit, and D'thorga Companion.

## Read this first

- **A repository opts in by writing `config/code-guards.json`.** Without it the command says so and exits 2.
- **A new copy fails the gate** (the owner's card of 1 Dec 2026). Fix it by using the shared place, or, when a file must keep its
  own, by adding it to the guard's `except` list with its `why`. There is no other way to pass.
- **Comments and strings never trip a guard**: both are blanked before matching, by the same blanker `code` uses. A guard that
  must see a string literal (a refusal shaped `return "Key"`) says `"strings": true`; comments are still blanked.
- **A pattern is matched over the whole file**, so it may span lines (`\)\s*return`); each match is reported at the line where
  it starts, once per line.
- **Matching is text, never meaning.** A guard is as good as its pattern: write it narrow enough that the shared place's callers
  do not match it, and test it on the repository before turning the gate step on.
- **Only files that changed are read again** (1.314.0): what the guards found in a file is kept in the kit's cache (`code-guards/`)
  until the file, or the words of a guard that reads it, changes. Exceptions are judged afresh every time. `--fresh` reads every
  file, and so does a gate run `--fresh`.
- **An exception that excuses nothing now is listed, not failed** (agent choice, for the owner to revise): it may be the shared
  place while it is being built. Take it out when it is truly gone.

## Examples

```text
cd python
python -m phobos_modkit code guards --root ../../phobos-rimworld          new copies; exit 1 when there is one
python -m phobos_modkit code guards --root ../../phobos-rimworld --all    also each match an exception excuses, with why
python -m phobos_modkit code guards --root REPO --json                    the same, for a program
```

The options are in [code](code.md)'s generated table, under `guards`.

## Inputs

### The guards: config/code-guards.json

```json
{
  "schemaVersion": 1,
  "description": "Rules this repository keeps in one place.",
  "guards": [
    {"id": "one-tick-cache",
     "rule": "A cache emptied every tick goes through TickCache, never a dictionary of its own.",
     "use": "Phobos.Framework.TickCache",
     "pattern": "static\\s+(?:readonly\\s+)?Dictionary<[^>]*>\\s+\\w*[Cc]ache\\b",
     "files": ["src/**/*.cs"],
     "except": [{"path": "src/PhobosFramework/TickCache.cs", "why": "the shared place itself"}]},
    {"id": "refusal-shape",
     "rule": "A refusal returns its key through Refusals, so every refusal reads the same.",
     "use": "Phobos.Framework.Refusals.Key",
     "pattern": "\\)\\s*return\\s+\"Phobos\\w*_Refused",
     "files": ["src/**/*.cs"],
     "strings": true}
  ]
}
```

| Field | What it holds |
| --- | --- |
| `id` | A short name, unique in the file |
| `rule` | The rule in one plain sentence, shown beside every new copy |
| `use` | The shared place to use instead, shown beside every new copy |
| `pattern` | A Python regular expression, matched over the whole file (`^` and `$` match at each line) |
| `files` | Globs from the repository's root (`src/**/*.cs`); `obj`, `bin`, `.git`, `external` and `.local` folders are never read |
| `strings` | `true` keeps string and character literals for this guard; comments are still blanked. Default `false` |
| `except` | Paths this guard leaves alone, each a glob or a folder (`src/Shared`), each with its required `why` |

### Turning the gate step on

A repository that pins the kit adds one step to its `config/gate.json` ([the gate](gate.md)), as it does for the shared rules:

```json
{"name": "code guards", "cwd": "external/phobos-modkit/python",
 "run": ["{python}", "-m", "phobos_modkit", "code", "guards", "--root", "../../.."]}
```

The gate's `text` parser shows the report's last lines when the step fails: the new copies, each with its rule and its shared place.

## Outputs

The Markdown names each new copy as `path:line`, with the guard's rule, its shared place and the line itself; then every guard with
its counts; with `--all` each excused match and why; and any exception that excuses nothing now.

### JSON: the envelope's data

`--json` prints [the envelope](manifest.md) with the report under `report` and these under `data`:

| Field | What it holds |
| --- | --- |
| `repository` | The repository folder's name |
| `files` | Files read |
| `guards` | Each guard: `id`, `rule`, `use`, `pattern`, `files`, `strings`, `except` (each `path`, `why`), `new` and `excused` (counts) |
| `new` | Each new copy: `guard`, `path`, `line`, `text` (the line, trimmed), `rule`, `use` |
| `excused` | Each match an exception excused: `guard`, `path`, `line`, `text`, `why` |
| `stale` | Each exception that excused nothing: `guard`, `path`, `why` |
| `unread` | Files no language row reads, matched as written (comments and strings included) |
| `waiting` | How many new copies wait to be dealt with: the manifest's `waits` |

A file that cannot be used gives `data` `{"error": "..."}` and exit 2.

## Effects

It reads the repository's files and its `config/code-guards.json`, and writes nothing.

## Failures and exit codes

- **0**: no new copy. **1**: at least one new copy. **2**: the file is missing, is not JSON, or a guard lacks a field, has a
  pattern that is not a regular expression, or an exception without `why`; the words say which.

## Limits

- Text, never meaning: a copy written differently enough from the pattern passes, and a pattern too wide finds the shared
  place's callers.
- Exceptions are by path, for a whole file or folder; there is no mark for one line.
- **C# only, for now.** A file of another language is matched as written, comments and strings included, and listed as such. A
  next language (Lua for Project Zomboid, for one) needs one row in `python/phobos_modkit/code/languages.py`: its suffixes, a
  blanker for comments and literals that keeps every newline, a comment-only blanker, and its keywords. The kit's Lua reader
  (`connections/lua.py`) already blanks Lua's comments and strings.
