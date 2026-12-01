# code repeats: which blocks of our code are repeated, and which copies have drifted apart?

It finds blocks of code that are the same shape apart from names and values, ranks them by roughly how many lines one shared
version would save, and shows where near-copies differ: the sign that one rule, copied, has drifted apart. Read by a person, an
agent session looking for the next thing to gather into one place, and D'thorga Companion.

## Read this first

- **It reports and never fails.** It is not a gate step; [code guards](code-guards.md) is the one that fails, once a rule has
  been gathered into one place.
- **Drifted families matter most.** A copy can be gathered into a shared place at leisure; a drifted one means two places
  already answer the same question differently, and one of them is probably wrong. Each is shown with its differing lines side
  by side.
- **Three kinds.** *Copy*: the same apart from strings and each member's own class and method names. *Drifted*: the same rule
  with a few places changed (at most a quarter of its lines, or 1 to 3 lines put in or taken out). *Same shape*: the same
  structure with other names and values throughout: often a shared version, sometimes only a pattern of the language.
- **Strings never count as a difference**: a key, a label or a message is each copy's own. **Names do**: a field, a variable
  or an enum value changed in one copy is shown, because `PathEndMode.Touch` against `PathEndMode.OnCell` may be the drift. So
  a copy whose names were renamed throughout reads as "same shape", and one renamed in two lines may read as drifted.
- **Lines are lines of code**: blank lines, comments, lines of brackets alone, `using`, `namespace` and preprocessor lines are
  not counted. Lists (a run of lines of one or two shapes: fields, Scribe calls, registrations) are not repeats.
- **Fast**: phobos-rimworld's `src` (1,274 files, 184,000 lines) took about 4 seconds the first time and well under a second
  after, on the owner's PC; each file's reading is kept in the kit's cache by its size and time, and read again when the
  reader's own code changes.
- **Silence a family left on purpose** in `config/code-repeats.json`, with why; it is then listed only with `--all`.

## Examples

```text
cd python
python -m phobos_modkit code repeats --root ../../phobos-rimworld --include src        the top 40 families, drifted ones shown
python -m phobos_modkit code repeats --root REPO --min-lines 10                         only blocks of ten lines of code or more
python -m phobos_modkit code repeats --root REPO --exclude "*.Designer.cs" --top 0      every family, a kind of file left out
python -m phobos_modkit code repeats --root REPO --min-same 0                           also blocks alike only in shape
python -m phobos_modkit code repeats --root REPO --all --json                          everything, the accepted families too, for a program
```

The options are in [code](code.md)'s generated table, under `repeats`.

## Inputs

### What it reads

Every file a language row reads (C#: `.cs`) under the repository, or under each `--include` folder; never `obj`, `bin`,
`.git`, `.vs`, `node_modules`, `external`, `.local`, `target`, `dist` or any folder starting with a dot. `--exclude` leaves out
a glob or a folder, wherever it is.

### What the repository left on purpose: config/code-repeats.json

Optional; modelled on [effects](effects.md)' accepted list.

```json
{
  "schemaVersion": 1,
  "include": ["src"],
  "exclude": ["src/Generated"],
  "minLines": 6,
  "accepted": [
    {"shape": "34344553764d",
     "why": "every DefOf class has this shape; the game asks for one per class"},
    {"files": ["src/PhobosPatches.*/Seen.cs"],
     "why": "each patch mod keeps its own Seen, so it loads without the others"}
  ]
}
```

| Field | What it holds |
| --- | --- |
| `include`, `exclude`, `minLines` | Defaults for `--include`, `--exclude` (added to the command line's) and `--min-lines` |
| `accepted` | Families left on purpose. Each names a `shape` (the key the report prints; a prefix will do), `files` (globs or folders every member must lie in), or both; and its required `why` |

An accepted entry that covers nothing now is listed under "Left on purpose, but no longer found". A family's shape key changes
when its structure does, so an entry by `shape` asks to be looked at again after the code changes; one by `files` does not.

### How it works

1. Each line of code is reduced to its shape: comments and literals blanked (the blanker `code` uses), every name a `$`, every
   number, `true` and `false` a `0`, every string a `"`; keywords and punctuation kept.
2. Every run of `--min-lines` lines (a window) is hashed, unless it has under 40 tokens or fewer than half its lines (and three)
   differ in shape from each other. Windows hashed alike in two or more places are the seeds.
3. Each seed grows backward and forward while every place still matches, to the largest block: a family. Members that overlap
   or touch in one file are one run, not copies, and are left out.
4. Two families in the same files, the second following the first within three lines in every member, are joined into one: the
   lines between are a difference (a line put in, taken out or rewritten).
5. Within a family, lines whose text (strings blanked) differs are differences; a line naming each member's own class, method
   or constructor is a name, not a difference.
6. Families rank by lines times members less one; shape families with under a tenth of their lines alike (`--min-same`) are
   counted but not listed.

The defaults (6 lines, 40 tokens, a tenth alike, three lines between parts, a quarter for drift) are agent choices of 1 Dec 2026,
tried on phobos-rimworld's `src`, for the owner to revise.

## Outputs

The first lines are the title (families and lines a shared version would save), the files read, a count of each kind, and the
top five families as sentences. Then a table of families (kind, lines, places, lines saved, share of text alike, the members'
classes and methods, where, shape key), and for each drifted family listed (up to ten), a table with a column per member (up to
four) and a row per difference.

### JSON: the envelope's data

| Field | What it holds |
| --- | --- |
| `repository`, `files`, `lines`, `minLines` | The repository's name, files read, lines of code read, the smallest block |
| `readNow` | Files read now rather than taken from the cache |
| `families`, `saving`, `drifted`, `faint` | Families listed in all, lines a shared version would save, drifted families, shape families left out by `--min-same` |
| `shown` | The top `--top` families, each as below |
| `accepted` | How many families the repository's file silences; `acceptedFamilies` lists them (each as below, with `why`) under `--all`, else `[]` |
| `stale` | Accepted entries that silence nothing now, as written |
| `waiting` | Drifted families not accepted: the manifest's `waits` |

A family:

| Field | What it holds |
| --- | --- |
| `shape` | Its 12-character shape key, what an accepted entry may name |
| `kind` | `copy`, `drift` or `shape` |
| `lines`, `places`, `saving` | Lines of code in its smallest member, its members, and lines times members less one |
| `same` | The share of its lines alike in every member, 0 to 1 |
| `members` | Each `path`, `start` and `end` (line numbers in the file), and `in`: the class and method it lies in (`Type.Member`), or "" |
| `differences` | Each difference, as one list per member (in `members` order) of the lines it holds there, each `line` and `text` (comments out); an empty list where a member lacks it. Empty for a copy |
| `why` | Its reason, in `acceptedFamilies` only |

## Effects

It reads the repository's files and its `config/code-repeats.json`, and writes only its cache (`code-repeats/` in the kit's cache
folder): one SQLite file per repository, a row per file with its lines' hashes, never its text.

## Failures and exit codes

- **0** always, when it could read. **2** when the file is not JSON, an accepted entry lacks `why` or names neither `shape` nor
  `files`, `--config` names no file, an `--include` folder is missing, or `--min-lines` is under 2.

## Limits

- **Shape, never meaning.** Two blocks that do the same thing written differently are not found; two that look alike and mean
  different things are.
- A drift in the middle of a block whose halves are each shorter than `--min-lines` is not found.
- A copy renamed throughout reads as "same shape", however small its real change.
- Joined drift needs the same members on both sides of the gap; a copy that drifted in one member of three is shown as two
  families.
- **C# only, for now.** A next language (Lua for Project Zomboid, for one) needs one row in
  `python/phobos_modkit/code/languages.py`: its suffixes, a blanker for comments and literals that keeps every newline, a
  comment-only blanker, its keywords and its literal words (`true`, `false`, `nil`), and its token pattern; optionally a reader
  of its declaration lines, without which a member's own function name reads as a difference. The kit's Lua reader
  (`connections/lua.py`) already blanks Lua's comments and strings.
