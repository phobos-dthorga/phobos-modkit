# Test pass

What a repository's in-game test list is waiting for, from the game's seen-in-play notes and the owner's verdicts.

## Read this first

- **Only the owner's word makes a row tested or passed** (the shared rule, `rules/every-session.md`). A test list may also
  **accept** a row without it, **by proof** or as **seen often**, and says which; that is never a pass.
- **A seen-in-play note never passes a row.** It says a feature ran without an error, not that it looked right. A row the notes
  flag is "seen working, awaiting the owner's word" until the owner gives a verdict.
- **`apply` previews unless given `--apply`**, and then writes only inside the test list. It never removes text, except the
  "awaiting the owner's word" note on a row that has just had its verdict, or that is written again naming more parts, or that
  no note stands for any more (1.19.1).
- **When something could not be read, `apply` takes nothing back and accepts nothing new** (1.354.1): a save, the save checks' file, the
  notes file, or all saves under `--no-saves`. The report says what, and which rows that holds (`unread` and `held` in the JSON).
  Verdicts and new "seen working" sentences are still written.
- **What a save showed is remembered once newer saves have replaced it** (1.355.0), the good and the bad alike, so a sentence no longer goes
  because its save did, and a fault found in a save stands until a newer version works. See [What the saves showed](#what-the-saves-showed-is-remembered).
- **The repository says where its test list is**, in `config/test-evidence.json`. Without that file the tool stops and says so.
- **Since 1.19.0 a sighting can be weaker than it looks, and the report says so**: notes whose figures miss what the row expects,
  notes older than the row, and notes out of the order a rule demands are listed apart and do not mark a row seen.

- **"Seen often" is a step, never a pass** (1.293.0): a row whose notes reach the bar is shown apart from rows seen once, in
  `report` and its JSON (`steady`). Only the owner's verdict passes a row.
- **A row can leave the waiting list without the owner** (1.315.0), [accepted](#accepted-without-the-owners-word) by proof or, weaker,
  as seen often. `apply` writes that into the list, and takes it out again when a fault takes the row back.
- **`brief` is for a session's end** (1.293.0): `brief --since REV` lists a few rows the session wrote or changed, for the owner's
  yes or no in a line. It reads only.
- **Only the notes written since the last look are read** (1.313.0), so a log of hundreds of megabytes is quick after its first
  reading. `--fresh` reads it all again. See [What is kept](#what-is-kept-between-runs).

## Examples

```text
python -m phobos_modkit test-pass report --root REPO              rows waiting, rows seen working, verdicts not yet written
python -m phobos_modkit test-pass apply --root REPO               what apply would write (a preview)
python -m phobos_modkit test-pass apply --root REPO --apply       write it
python -m phobos_modkit test-pass code --root REPO                where the code notes each row's keys
python -m phobos_modkit test-pass brief --root REPO --since REV   a short list of this session's rows for the owner
python -m phobos_modkit test-pass brief --root REPO --taken-back  rows a fault took back; prints nothing when there are none
python -m phobos_modkit test-pass claims --root REPO --rows 751   a row's fingerprints, for writing or checking its claims
```

`--seen PATH` (repeatable) and `--verdicts PATH` name other files; `--all` lists every row.

## Reports and options

<!-- generated: options test-pass -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `report` | Rows waiting for the owner, rows accepted or taken back, rows seen working, verdicts not yet written. | reads only |
| `apply` | Write verdicts, accepted rows and seen-working notes into the test list; a preview without `--apply`. | writes, with `--apply` |
| `brief` | A short list for the owner at a session's end: a few rows of its work, for a yes or no. | reads only |
| `claims` | Rows' words and claims, with the fingerprints the evidence map holds, and what each waits for. | reads only |
| `code` | Where the code notes each row's keys, and in which method, function or type. Where the code notes each row's keys; for a program joining rows to code. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) |  |
| `--seen VALUE` | all but `claims`, `code` | a seen-in-play notes file (repeatable; default: from the config's game) |  |
| `--verdicts VALUE` | all but `claims`, `code` | the owner's verdicts file (default: D'thorga Companion's, for this repository) |  |
| `--decisions VALUE` | all but `claims`, `code` | the owner's decisions on notes no row names (default: D'thorga Companion's) |  |
| `--settings VALUE` | all but `claims`, `code` | a JSON settings file naming paths |  |
| `--verdict ROW:WORD[:NOTE]` | all but `claims`, `code` | a verdict the owner gave in conversation (WORD passed, partial, failed or taken-back; repeatable) |  |
| `--no-saves` | all but `claims`, `code` | leave out the saves' histories, when the evidence map names them (1.121.0); faster |  |
| `--saves N` | all but `claims`, `code` | read the newest N saves this time, not the map's number, so what older ones show is remembered too (1.355.0) |  |
| `--fresh` | all but `claims`, `code` | read the whole notes file again, whatever is kept of it (1.313.0); slower, the same answer |  |
| `--all` | `report`, `apply` | list every row, not only those waiting |  |
| `--top N` | `report`, `apply` | rows per table (default 40) | `40` |
| `--apply` | `apply` | write the test list; without it, only show what would change |  |
| `--since REV` | `brief` | the commit the session's work started from: rows the test list gained or changed since |  |
| `--rows ID[,ID]` | `brief` | rows to list by number (repeatable) |  |
| `--taken-back` | `brief` | only the rows a fault took back; prints nothing when there are none (1.315.0) |  |
| `--top N` | `brief` | rows in the list (default 5) | `5` |
| `--rows ID[,ID]` | `claims` | rows to show by number (repeatable; default: every row whose claims are written) |  |
| `--top N` | `claims` | rows to list (default 40) | `40` |
| `--top N` | `code` | places to list (default 40) | `40` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--settings`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The repository's evidence map: `config/test-evidence.json`

| Field | What it holds |
| --- | --- |
| `doc` | The test list's path in the repository: Markdown tables whose first column is `#` and last column says what passes |
| `game` | Optional: the game adapter that knows where the mod writes its notes (`rimworld`) |
| `rows` | Each row's id, and its evidence: a list (the whole row), or `{"parts": {"name": [...]}}` for a row in parts |
| `prefixes` | Keys the mod builds at run time, by their start, with what follows |
| `order` | Rules on the order of notes on one thing: `{"name", "row", "first": evidence, "then": evidence}`, and since 1.154.0 an optional `"since": "0.197.0"`: notes from older builds of their mod are left out, for a rule a fix made true from that build on (a note that names no version is kept) |
| `shared` | Keys with nothing narrowing them that stand for more than one row on purpose, with why |
| `unrowed` | Keys that need no row, with why |
| `versionNames` | Only for a repository with no [products](products.md) yet: how each mod is written in rows (`{"D'thorga Framework": "Framework"}`, or a list). The products' `inRows` gives it otherwise (1.177.0) |
| `seenOften` | Optional (1.293.0): the bar for [seen often](#seen-often), `{"notes": 10, "days": 3, "spread": 2}`, any of the three, whole numbers of at least 1. The kit's default stands for what is left out |
| `claimShown` | Optional (1.315.0): how often each claim must be shown for proof, `{"notes": 3, "days": 2}` |
| `claimsFrom` | Optional (1.315.0): the first row number that needs its claims from the start, for the repository's own check (`testpass_accept.new_row_problems`) |
| `spotCheck` | Optional (1.334.0): [the owner's spot check](#the-owners-spot-check), `{"week": 3, "stop": 3, "of": 12}`, any of them, and `since`, the day the stopping rule counts from |
| `watch` | Optional (1.315.0): the keys of notes a mod writes about itself: `{"errors": key, "sessions": key}`. See [what a mod notes about itself](#what-a-mod-notes-about-itself) |
| `saved` | Optional (1.121.0): lists a mod keeps in its saves to read as notes too. See [Saved histories](#saved-histories). Live checks' figures (1.134.0) are read too, from the kit's cache (`live-notes/<game>.jsonl`), whenever that file exists |

**A piece of evidence** is a key, or an object narrowing it:

| Field | Meaning |
| --- | --- |
| `key` | The note's key |
| `variant` | Only notes of this case (a stage's label), or of any case this wildcard fits (`"*Findings"`, 1.354.0). Upper and lower case differ here, and a note that names no case never fits a wildcard, not even `"*"` |
| `detail` | Only notes whose detail fits this wildcard, ignoring case (`"*track*"`) |
| `expect` | The figures it should show: `{"W": ">= 300", "loadsA": "> 0"}`; forms `>= N`, `> N`, `<= N`, `< N`, `= N`, `A..B`. A note without them is about another case, never a fault |
| `must` | Figures that hold **every** time, in the same forms (1.315.0). `expect`, a case or a detail picks the notes; `must` judges each of them, and **a miss is a fault**. A note that lacks the figure shows nothing either way |

**How a part is judged**, from its matching notes: notes older than the newest version of their mod the row names are *stale*; a
fresh note that meets every expectation counts (*expected* when the item has any, *seen* when not); fresh notes that never do are
*off*. A row is seen working when a part counts. **An order rule** is broken by a `then` note on a thing with no `first` note on the
same thing since its last `then`; notes without `on` cannot be checked and are counted. `map_problems` (and the report's "Left out")
names a key with nothing narrowing it that stands for several rows without a `shared` entry; `mapped_keys` gives every key the map
names, for a repository's own checks.

**Evidence that leaves out a name is listed** (1.356.0, `nameless_evidence` in the JSON). Where notes open with the name of what they were
seen on ("fuel tank: leaks"), a row asking for `"leaks*"` can never be shown. `report` names it once a note fits past its first `": "` and none
has ever fitted whole, with the detail to ask for instead: `"*: leaks*"`. With no such note it says nothing. Order rules are not looked at.

**Every row says the versions it names** (`versions`), with evidence mapped or not (1.177.0). Verdicts and this tool's sentences are left
out: any bold text that says "the owner", so never name a row's version inside one. `row_problems` (and "Left out") names a
number two rows share, and `map_problems` evidence written twice for one row, of which JSON keeps only the last. A verdict carries
`versions`, what was installed when it was given, where D'thorga Companion kept it. From [known](known.md) (1.394.0): each row's `line`, and `waiting`,
`{product: {version: [ids]}}`.

A row's status is read from its last cell: `Passed in part` or a lower-case "passed: the owner" (part of a row) is passed in
part, `Passed` is passed, `**Failed` is failed, "Seen working by the game" is seen; the last of these in the cell decides. A row nobody can run now, its feature gone or another row
asking the same, is **closed** (1.334.0) by a person or a session writing `**Closed: why, naming the row or version.**` in that cell. It leaves
every list, and is never counted as passed or accepted.

### The seen-in-play notes

JSON lines a mod writes the first time each feature is seen working in a session. RimWorld: `PhobosSnapshots/SeenInPlay.jsonl`
beside the Config folder, written by phobos-rimworld's D'thorga Framework 0.118.0 and later with its setting on (or
`RIMWORLD_SEEN_IN_PLAY`, `rimworldSeenInPlayPath`).

```json
{"format":1,"time":"2026-11-17T12:00:00Z","key":"vehicles.field-refit","mod":"D'thorga Framework","version":"0.118.0","detail":"M1A2: left track"}
```

Optional since 1.19.0 (D'thorga Framework 0.138.0 writes them): `on`, a stable name for what it was seen on; `kind`, what kind of
thing that is; `variant`, which case of the feature; `values`, figures by name as numbers. Readers ignore fields they do not know.

```json
{"format":1,"time":"2026-11-19T12:00:00Z","key":"vehicles.grid-hook-up","mod":"D'thorga Framework","version":"0.138.0","detail":"M2A3 Bradley: 960 W","on":"Vehicle_M2A3Bradley412","kind":"M2A3Bradley","values":{"W":960,"loadsA":30,"chargingA":4}}
```

### What a mod notes about itself

Since 1.315.0, for [accepted rows](#accepted-without-the-owners-word):

- **`"failed": true`** on any note says the thing went wrong. It is a fault for every row the note stands for, unless its figures say
  it is about another case. A save check's `fault` gives it by itself: on its `note`, or, for a check with no note, against its `row`.
- **An error of the mod's own**, under the key `watch.errors` names: `on` is the method it came from (`Class.Method`), `through` a
  list of the mod's own methods it passed through, `detail` its words. It stands against every row whose notes one of those methods
  writes ([`code`](#where-the-code-notes-each-row-code)); one that fits no row is listed by itself.
- **A session's start**, under the key `watch.sessions` names: one note for each mod, with its version. Without them a silent log proves
  nothing, so "nothing red" is never taken as shown.

### Saved histories

A mod may keep lists of what happened in its saves: phobos-rimworld's vehicles keep an event log (each stage entered, fault, service
and jump-start, with its tick) and a logbook. **Named under `saved`, each list's items become notes** in the format above, judged
beside the game's own notes by the same map: expectations, parts and order rules. They need no setting in the game, and catch
every occurrence where the game's notes are once a session per thing and case. RimWorld only, so far (`games/rimworld/saved_notes.py`).

```json
"saved": {"saves": 4, "ledger": "PhobosFramework_VersionLedger", "sources": [
  {"name": "vehicle events", "mod": "D'thorga Framework", "select": {"class": "Vehicles.VehiclePawn"},
   "list": "PhobosVehicleSystems_Events", "tick": "tick", "defaults": {"kind": "Stage"},
   "keyBy": "kind", "keys": {"Stage": "saved.vehicle-stage.{detail}", "Fault": "saved.vehicle-fault.{detail}"},
   "variant": "{stage}", "detail": "{system} {detail} stage {stage}"}]}
```

| Field | What it holds |
| --- | --- |
| `saves` | How many of the newest saves to read each time (default 4); older ones are remembered |
| `ledger` | The mod's version ledger, by the name its save gives the list: lines `tick\|mod name\|version`, one each time a version began running |
| `sources` | Each list to read: `name`; `mod` (as notes name it); `select` (which things keep it, as for [save checks](checks.md)); `list` (its name in the thing's saved data, items `li[N]`); `tick` (the item's field holding its tick) |
| a source's `key` | The note's key, with `{field}` filled from the item (and `{thing}`, `{thingDef}`); or `keyBy`, a field, and `keys`, a template for each of its values (an item whose value has none is left out) |
| a source's `defaults` | Fields an item leaves out when they hold their default (RimWorld writes no field at its default: an event's kind Stage) |
| a source's `variant`, `detail`, `values` | The note's case and detail, as templates, and figures: `{"name": "field"}` |

**Which version wrote an item:** the version the ledger says was running at its tick. **An item older than the ledger's first line
is version "0"**, so it counts as stale for any row naming a version. **The same item in several saves is one note**, from the oldest
save holding it: its time is that save's, and its `tick` orders it among the notes of the same time. A note read from a save carries
`"source": "save"` and the save's name.

**Figures from save checks** (1.129.0): when the repository keeps `config/checks.json`, every save check there with a `note` is run
over the same saves, and each thing it applies to gives a note with its figures (`"source": "check"`, the check's `id` and the
save's name), at the version the ledger says was running when the save was written. Unlike a history's items, each save's figures
are their own note. A row takes them as any key, with `expect` for what each figure should be ([checks](checks.md#figures-for-a-test-list)).
A check file that cannot be read leaves the figures out, with a sentence saying why.

`report` and `apply` read them unless given `--no-saves`. A save that cannot be read is named in the report and leaves out only its own
notes (1.354.1). Two runs at once index a save once: the second waits. Reading a save for the first time indexes it (a few seconds for 450 MB); later runs reuse the index.

### What the saves showed is remembered

Since 1.355.0 (the owner's card of 29 Dec 2026, "Remember them"): a player's saves replace one another, and a sentence was taken back when
the save that showed it was gone, though nothing had failed.

- **Every note a save gives is kept**, good or bad, by the first `report`, `apply` or `brief` that reads the save, and counts with those
  of the saves there now. So a row's parts, days and saves add up over time. The report says how many are remembered (`remembered` in the JSON).
- **A sentence goes only for** a fault, a newer version named in the row, or evidence written differently.
- **`--saves N` reads the newest N once**, to remember more than the map's number. A save replaced between two runs is never seen, so run it
  after a long time away.
- **A note counts only while its source or check is written as it was** when it was read. A check's `title`, `why` and `says`, and the
  `row` of one with a `note`, may change; anything else asks it afresh of the saves there now. Give a source another `name` and it is a new one.
- **A sentence from before its evidence was remembered stays**, though no note stands for it: its save may be long gone. The report names
  those rows (`held.back`). A fault or a newer version still takes it back; if its evidence was mended since, take it out by hand.
- **After a gap** (a save holding none of a thing's remembered events, since old ones are trimmed), an order rule does not judge the first one.

They are kept in D'thorga Companion's folder, beside the owner's verdicts, one small file a month for each folder of saves
(`test-saved-notes`, or `PHOBOS_SAVED_NOTES`, or `companionSavedNotesPath`), so [records](records.md) copies them. **Never delete them to tidy up**:
nothing can read them again.

### The owner's decisions on notes no row names

JSON lines D'thorga Companion writes beside its verdicts (`test-key-decisions/<repository folder>.jsonl`, or
`PHOBOS_TEST_KEY_DECISIONS`, or a settings file's `companionTestKeyDecisionsPath`, or `--decisions`): `key`, `decision`
(`make-row`, `no-row` or `cleared`), `time` and an optional `note`. The latest line for a key wins. "No row needed" leaves the key out
of the report; "make a row" marks it as a request for the next session that edits the test list.

### The owner's verdicts

JSON lines, one per click, written by D'thorga Companion's Tests page: by default
`org.phobosdthorga.companion/test-verdicts/<repository folder>.jsonl` in the system's local application data (`LOCALAPPDATA` on
Windows), or `PHOBOS_TEST_VERDICTS`, or a settings file's `companionTestVerdictsPath`. The latest line for a row wins;
`cleared` takes a verdict back. A verdict is `passed`, `partial` (part of the row passed, the note saying which), `failed` or
`cleared`; an optional `via` says where it was given (`companion`, the default, or `conversation`).

```json
{"format":1,"time":"2026-11-17T12:05:00Z","row":"127","verdict":"passed","note":"re-fitted on the M1A2"}
```

**A verdict the owner gives an agent in conversation** goes in on the command line, never copied into the list by hand:

```text
python -m phobos_modkit test-pass apply --root REPO --verdict "55:partial:the landing; placing by hand not seen" --apply
```

`--verdict ROW:WORD[:NOTE]` is repeatable, takes `passed`, `partial` or `failed`, is stamped with the time it is run, replaces any
verdict in the file for its row, and is written "in conversation". `report` takes it too, to preview. A badly written one is
refused with what to give.

## Outputs

`--json` gives every row's cells, sightings, verdict and the sentence apply would add, for a program such as D'thorga Companion.

### Seen often

phobos-rimworld's card rv-judging-pace, the owner's "Both" (20 Dec 2026): building adds rows far faster than anyone judges them, so
the report says honestly which rows ran many times without a fault and which ran once. **A row is seen often** when the notes that
count for it (fresh, with the figures it expects) reach the bar:

| Bar | Default (agent default, for the owner to revise) | Counted as |
| --- | --- | --- |
| `notes` | 10 | notes that count for the row |
| `days` | 3 | different days (UTC) among them |
| `spread` | 2 | the saves they came from (notes read from saves carry their save), or else the different things they were seen on (`on`). Not asked of a row whose notes name neither, such as a log revived |

and besides, **every part of a row in parts is seen**, and **no note on it breaks an order rule**. `report` shows "Seen often,
awaiting your word" apart from "Seen working, awaiting your word", each with a "How often" column (`14 notes, 5 days, 2 saves`), and
its JSON gives each row `steady`: `{notes, days, saves, things, often, short}`, where `short` says in words what it falls short in
(`"4 of 10 notes"`), or null when no note counts. A game's notes are written once a session for each thing and case, so ten notes
are about ten sessions' sightings. **It never writes the test list**: a row seen often stays "seen working, awaiting the owner's
word" there.

### Accepted without the owner's word

phobos-rimworld's slice ta-s2, under the shared rule (`rules/every-session.md`): **accepted is never tested or passed**, and always says on
what. It is worked out at every reading from the notes, never set by anybody.

| | Accepted by proof | Accepted, seen often |
| --- | --- | --- |
| The row's claims | written, and agreed by a second reader, for the words as they are now | need not be written |
| What the notes show | every claim with evidence, at least 3 times on 2 days each | the row ran |
| The row as a whole | reaches the [seen-often](#seen-often) bar | the same |
| Faults | none standing | none standing |
| A look, sound or feel | left for the owner, and the row still waits for that alone | never accepted: a word search of "what passes" decides until its claims are read |
| Its wording alone (1.338.0) | left for the owner, and the row leaves the waiting list | the same |

A row with any verdict of the owner's, in part or whole, is left alone. **A row whose claims nobody has read is held by any word the search
finds**, about wording or not, since nothing yet says what would be left for the owner.

**A row's claims** are its parts, each saying how it is settled:

```json
"751": {"claims": "3f9a1c02de", "read": "session A", "checked": {"by": "session B", "as": "77b0c1a9e4"}, "parts": {
  "one is worn, the rest stay": {"proof": "figure", "evidence": [{"key": "stack.worn", "must": {"worn": "= 1", "lost": "= 0"}}]},
  "it is put back": {"proof": "result", "evidence": ["stack.returned"]},
  "nothing red": {"proof": "clean"},
  "a sleeper wakes": {"needs": "a note as they wake"},
  "the tab reads well": {"owner": "words"}
}}
```

| A claim | Settled by |
| --- | --- |
| `"proof": "figure"` | figures read back from the game; its evidence needs `must` |
| `"proof": "result"` | a note written only once the game's own state shows it done |
| `"proof": "saved"` | a save check's note that found no fault |
| `"proof": "absence"` | a figure or check that would show the bad thing |
| `"proof": "clean"` | 3 noted sessions on 2 days, of each mod the row's notes come from, with no error through the row's code |
| `"owner"` | the owner alone: `look`, `sound`, `words` or `feel` |
| `"needs"` | nothing yet: what would show it. The row can't be accepted by proof |

**`claims --rows ID` prints both fingerprints.** `claims` is of the row's words, with its title and the version in it; `checked.as` is of the
words and the claims with their evidence. Change either and the row's claims are read again. The second reader is never the first.

**A fault** is a `must` missed, a note that says it failed, an order rule broken, a save check's finding, or an error of the mod's own through the
row's code. It counts from the version the row names on. **Only notes from a newer version of the mod that failed count after it**, so a fix
proves itself afresh, and another mod's notes only where they went on after it; a fault that names no version (a save check with no note) is answered by a version first seen after it. **What a save
check found stands when that save is gone** (1.355.0); a check that was wrong is mended, and asked afresh. A row that was accepted, or would be but for the
fault, is **taken back**: it heads the report as a session's work, and `brief --taken-back` lists only those, printing nothing when there are none.

**The owner takes a row back** with the verdict word `taken-back` (in their verdicts file, or `--verdict ROW:taken-back:NOTE`). It then waits for
their own word, whatever the notes show.

In the JSON each row has `standing`: `{way, text, but_for, owner, claims, claims_state, short, taken_back, by_owner, mod, version, last, faults}`,
`way` being `"proof"`, `"often"` or null, `owner` every claim only the owner can settle (1.334.0) and `short` what each way still lacks; or null for a row with the owner's word or no evidence.
`accepted` counts them (`for_a_look`, and `for_words` where wording alone is left), and `own_errors` lists the errors that fit no row.

### The owner's spot check

Since 1.334.0 (phobos-rimworld's slice ta-s5): an accepted row is a machine's word, so the owner looks at a few each week. The JSON's
`spot_check` is `{week, a_week, rows, answered, recent, stopped}`, `rows` being those left to look at this week.

- **The draw**: `week` rows (3) in an ISO week, seen often before proven, at random by the week and the row's number. The same rows come up all
  week; one that waits for a look anyway, or was answered before, is not drawn. One whose wording alone is left is drawn (1.338.0).
- **An answer** is a verdict line with `"spot": "often"` or `"proof"`, the way the row was accepted: `passed` for a yes, `taken-back` for a no.
- **A no takes back every row accepted on the same note** (its key, case and detail) until a version first seen after it shows them again.
- **The weaker way stops** at `stop` (3) no among the last `of` (12) answers on rows seen often: no more are accepted so, and those accepted in
  the list stay. Ask the owner with a card, then write the day of their answer as `since`.

### What is kept between runs

phobos-rimworld's slice sp-s3.1 (row SP14 of its companion-speed record): the owner's log had grown to 256 MB and a million notes.
A mod only adds lines to its log, so the kit keeps how far it has read, and reads on from there. It keeps **what the notes came to,
not the notes**, in its cache (`test-pass/tally-<repository>-<tag>.sqlite`, 3.5 MB for that log); deleting it only makes the next run slow.

| Kept | Read again from the log's start when |
| --- | --- |
| Each row's tally: by part, and by the mod, version and source that wrote the notes; how many count, how many are off and how many are faults, with their first and last time, days, saves, things and kinds, and the last three; whether any note fitted each detail asked for | the row's own words in the evidence map change; the other rows stand |
| A mod's own errors and session starts (1.315.0): by mod, version and method | the key the map gives them changes |
| The notes each order rule names, whole | the rule's `first` or `then` changes |
| Each key's notes taken together | never alone |

- **A row that names a newer version is judged again without reading the log**, since the tallies are kept by version.
- **All of it is read again** when the log is shorter than what was read, or the first or last 64 KB of what was read differ. **An edit
  by hand in the middle of the log is not noticed**: use `--fresh`.
- A last line still being written counts in that answer and is not kept.
- The notes from saves, [remembered ones](#what-the-saves-showed-is-remembered) too, live checks and any `--seen` file after the first are read
  whole each time. A year of saves, 135,000 notes, took 3 s.
- Two runs at once cannot mix what they keep: the one that finishes second leaves the other's in place.

For programs: `testpass_tally.Bucket` holds sets, so versions can be added together, and `PartCheck.off_newest` gives the time and
version of the newest note that was off, whatever version the row names. An order problem says the `version` that broke the rule.

### The short list for a session's end: `brief`

`brief --since REV` reads the rows the test list gained or changed between REV (the commit the session's work started from) and
the working tree, through `git diff -U0`; `--rows 12,13` names rows instead or as well. Of those still without the owner's verdict
it lists at most `--top` (default 5):

1. **Rows the owner's saves have shown**, seen often first, then newest sighting first, each with how it was seen and what passes,
   for a yes or no.
2. **Rows no note has shown yet**, newest in the list first, with what to do and what passes, for a look when the owner next plays.

It ends with how to answer, in a line ("2780 yes", "2780 no: what you saw"), which a session writes with `apply --verdict`. A
session that built something shows it to the owner as its last words; nothing in it is a verdict. `--json` gives `since`, `chosen`
(the rows it chose from), and `seen` and `unseen`, each row with `id`, `title`, `section`, `todo`, `passes`, `seen_often` and
`last_seen`.

### Where the code notes each row: `code`

`code` finds every string in the repository's C#, Lua and Python that is a key the map names, or starts with one of its `prefixes`,
and places it in the method, function or type whose lines hold it (phobos-modkit's `connections`). Its JSON gives `places`, each
`{key, prefix, file, line, thing, rows}`, and `unplaced`: keys the map names that no string in the code matches as written. Folders
named `tests` or `test` are skipped, since a test naming a key is not where the game notes it. D'thorga Companion joins rows to
code with it: a row's code, and a method's rows. It reads text, so a key in a comment counts too.

## Effects

### What apply writes

| Case | Sentence added to the row's last cell |
| --- | --- |
| A verdict, passed | `**Passed: the owner, 17 Nov 2026, through D'thorga Companion: note.**` |
| A verdict, passed in part | `**Passed in part: the owner, 17 Nov 2026, through D'thorga Companion: note.**` |
| A verdict, failed | `**Failed: the owner, 17 Nov 2026, through D'thorga Companion: note.**` |
| A verdict given in conversation | the same, with `in conversation` in place of `through D'thorga Companion` |
| Accepted by proof (1.315.0) | `**Accepted by proof, 17 Nov 2026 (D'thorga Framework 0.118.0): 3 of 3 claims; 14 notes, 5 days.**`, with `; its look left for the owner` where one is |
| Accepted as seen often | `**Accepted, seen often, 17 Nov 2026 (D'thorga Framework 0.118.0): 14 notes, 5 days, no fault noted.**`, with `; its words left for the owner` where its wording is |
| Taken back by the owner | `**Taken back: the owner, 17 Nov 2026, in conversation: note.**` |
| Seen, no verdict, row open or passed in part | `**Seen working by the game, 17 Nov 2026 (D'thorga Framework 0.118.0); awaiting the owner's word.**` |

A sentence already in the cell is not added again, so running apply twice changes nothing the second time. An accepted sentence takes
the place of the seen-working one, keeps the counts of the day it was written, and goes when the row is no longer accepted.
