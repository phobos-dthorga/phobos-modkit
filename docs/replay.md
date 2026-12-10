# replay: a repository's own rule run over a history

For tuning a rule's figures before they reach a game: run the real rule over a long history, see which state each place was in
period by period and how often it changed, then change a figure and run it again. First built for phobos-rimworld's living
economy (booms and recessions from measured harvests, 10 December 2026).

## Read this first

- **The rule is never written a second time.** A repository names two programs of its own in `config/replays.json`. One prints
  the history. The other compiles or imports the real rule and runs it over a history handed to it. This command joins them,
  changes figures by name and reports; it knows nothing of the rule.
- **A replay shows what a rule would have done with a history, never that a mod works in play.**
- **The history is only as whole as its source.** The inputs program says what it could not know in its `notes`, and they are
  printed with every report. A history kept with `--keep` can be changed by hand and run with `--inputs`, to ask what if.
- **`--set` and `--sweep` take a figure's name as the runner knows it.** The runner's answer lists every figure with its own
  value (`data.result.defaults` with `--json`), and refuses a name it does not have.
- **States are the runner's, in its order, and the first is the ordinary one**: "never left" counts places that were only ever in it.
- **`run` starts the repository's programs** (and its `build` command first, when it names one). It writes only the file `--keep`
  names and its own kept copy (below).
- **Every run is kept for `history`** (1.229.0), one file a replay in the kit's cache (`replays/NAME.json`): the history's names
  and periods, the rule's answer and the figures changed, never the measures themselves. A later run replaces it, a sweep is never
  kept, and a run of a history read with `--inputs` says so. **`history` runs nothing and needs no repository**, so D'thorga
  Companion offers it on its Reports page for every game: the whole history as pictures.

## Examples

```text
python -m phobos_modkit replay list --root REPO
python -m phobos_modkit replay run living-economy --root REPO
python -m phobos_modkit replay run living-economy --root REPO --pass "--save PG19"
python -m phobos_modkit replay run living-economy --root REPO --set recessionGap=-0.08 --set boomRun=1
python -m phobos_modkit replay run living-economy --root REPO --sweep recessionRun=2,3,4
python -m phobos_modkit replay run living-economy --root REPO --keep K:/history.json
python -m phobos_modkit replay run living-economy --root REPO --inputs K:/history.json --place "Red*"
python -m phobos_modkit replay history
python -m phobos_modkit replay history living-economy --json
python -m phobos_modkit replay figures living-economy --root REPO --json
python -m phobos_modkit replay compare living-economy --root REPO --inputs K:/history.json --set frostLearn=0.5
python -m phobos_modkit replay own living-economy --root REPO --set frostLearn=0.5 --write
```

## Reports and options

<!-- generated: options replay -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | The replays the repository has, from its config/replays.json. Needs a repository with config/replays.json. | reads only |
| `run` | A history through the repository's own rule: which state each place was in, period by period, and how often it changed. Runs the two programs the repository names for the replay; `--keep` writes the one file you name, and the run is kept in the kit's cache for history. | runs other programs |
| `figures` | The rule's figures: each at the rule's own value and the owner's, with the round steps a page's slider stops at and the range swept so far. Runs the replay's build, its runner over an empty history and its own program, which only answers. | runs other programs |
| `compare` | The same history run twice, at the figures in use now and with some changed: period by period, and which places turned. Runs the two programs the repository names for the replay, and its own program; `--keep` writes the one file you name. | runs other programs |
| `own` | The owner's own figures, kept in a file of the repository's choosing that its game reads: shown, or with `--set` and `--write`, changed. Runs the replay's own program, which only answers; `--write` writes the one file it names, inside the repository. | runs other programs |
| `history` | The latest run of a replay over its whole history, as pictures: the whole against its trend, each time it left its ordinary state and why, and each group. Reads the run kept in the kit's cache; needs no repository. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository whose replays are run (default: here) | `.` |
| `NAME` | all but `list`, `history` | the replay's name, as list gives it |  |
| `--set NAME=NUMBER` | `run` | one of the rule's figures changed for this run (repeatable) |  |
| `--sweep NAME=NUMBER,NUMBER` | `run` | the same history once for each value of one figure, a line of results each |  |
| `--pass WORDS` | `run` | words handed on to the repository's inputs program, in one quoted piece, such as "`--save` PG19" (repeatable) |  |
| `--inputs FILE` | `run` | read the history from this JSON file instead of running the inputs program: a history kept with `--keep` and changed by hand, to ask what if |  |
| `--keep FILE` | `run`, `compare` | also write the history gathered to this file |  |
| `--place VALUE` | `run` | in the table of places, only those whose name matches; \* and ? are wildcards |  |
| `--top N` | `run`, `compare` | rows in each table, and periods shown (default 30) | `30` |
| `--set NAME=NUMBER` | `compare` | a figure changed in the second run (repeatable) |  |
| `--rule-own` | `compare` | run the first at the rule's own figures, leaving out the owner's |  |
| `--pass WORDS` | `compare` | words handed on to the repository's inputs program, in one quoted piece (repeatable) |  |
| `--inputs FILE` | `compare` | read the history from this JSON file instead of running the inputs program |  |
| `--set NAME=NUMBER` | `own` | a figure to keep as the owner's own (repeatable) |  |
| `--remove NAME` | `own` | a figure to give back to the rule (repeatable) |  |
| `--write` | `own` | write the file; default only shows what it would hold |  |
| `NAME` | `history` | (optional) the replay's name (default: the newest run kept) |  |
| `--top N` | `history` | rows in the table of groups (default 30) | `30` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--root`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### `config/replays.json`, in the repository

```json
{"replays": [{"name": "living-economy", "title": "the living economy over a save's whole past",
              "inputs": ["{python}", "scripts/economy-replay.py", "inputs"],
              "build": ["dotnet", "build", "tools/EconomyReplay/EconomyReplay.csproj", "--nologo", "-v", "q"],
              "runner": ["dotnet", "tools/EconomyReplay/bin/net10.0/EconomyReplay.dll"],
              "place": "town", "period": "quadrum", "group": "faction", "whole": "world"}]}
```

| Key | What it is |
| --- | --- |
| `name`, `title` | What `run` is asked for, and what the report's title says is replayed |
| `inputs` | The command that prints the history as JSON on standard output. `{python}` is the Python running the kit. Words given with `--pass` are added to it |
| `runner` | The command that reads `{"figures": {...}, "inputs": {...}}` on standard input and prints its answer as JSON |
| `build` | Optional: a command run once before the runner, such as a compile |
| `place`, `period`, `group`, `whole` | The words the report uses for one place, one step of time, a set of places and all of them (defaults: those four words) |
| `figures` | Optional (1.231.0): the figures a page offers as sliders, in the order shown, each `{name, label, about, steps}`. `steps` are the round values a slider stops at (two or more); their least and most are **the range swept so far**, and a figure set outside it is warned of. A figure not listed can still be changed by name |
| `own` | Optional (1.231.0): a command that keeps **the owner's own figures** in a file the repository's game reads (below). Without it, `own` refuses and `figures` and `compare` start from the rule's own |

Every command runs in the repository's root.

### The history (what `inputs` prints)

| Field | What it holds |
| --- | --- |
| `periods` | The name of each step of time, oldest first |
| `places` | Each `{key, name, group, measures}`. **`measures` is the runner's own business**: this command passes it on unread |
| `facts` | Optional: `[label, value]` pairs shown above the report, such as the save it came from |
| `notes` | Optional: lines printed with every report. **Say here what the history does not hold** |
| anything else | Passed on to the runner unread (the living economy sends `arrivals`, its trade between towns) |

### The answer (what `runner` prints)

| Field | What it holds |
| --- | --- |
| `states` | The states' names, the ordinary one first |
| `places` | Each `{key, values, trends, states}`, a figure for every period: the place's value, the trend it was set against, and its state as a number into `states`. `null` where it was not measured. Optional `causes` (a number into the answer's `causes`, 0 for none) and `series` (`{name: [a figure a period]}`, other figures the rule gives, reported as a spread) |
| `groups` | Each `{key, name, values, trends, states}` |
| `whole` | `{values, trends, states}` for everything together |
| `causes` | Optional: the causes' names, "none" first |
| `figures`, `defaults` | Every figure by name: as used in this run, and the rule's own |

A runner refuses a figure it does not know by ending with an error and saying which names it has.

### The owner's own figures (what `own` answers)

The command reads `{"figures": {name: value}, "remove": [names]}` on standard input and prints `{"path", "figures", "text"}`: the file it
would write with those changes, as a path inside the repository (no folder starting with a dot, never `..`), the figures in it, and its
whole text. **It writes nothing itself**: `replay own --write` writes it, and a D'thorga Companion plugin's job hands it to the Companion
to put in place. Handed nothing to change, it answers the file as it stands, which is how `figures` and `compare` learn the figures in
use now. Where the file lives, and how the game comes to read it, are the repository's to say.

## Outputs

A run's report gives, in order: the share of every place's periods in each state, and how many places never left the ordinary
one; the figures changed; **how long each state lasts** (1.228.0: how many times the whole and the places entered each
state, the usual and longest stay, and each of the whole's stays in order); the whole and each group (periods in each state, changes of state, furthest from trend); the places in
each state period by period, as a table and a chart; the places that changed state most, with their commonest cause; the causes
counted; and the spread of each other series. A sweep's report gives one line a value.

**`history`** (1.229.0) shows the newest kept run, or the one named, over **every** period, not the last `--top`: the whole's output
against its trend and its gap in percent, as charts; **each time the whole left its first state**, from when to when, the most
places in that state at once, and the causes that moved its places then; the places in each state, as a chart; for each other
state, **what put places in it**, period by period by cause (the five commonest named, the rest summed) with the causes counted;
and each group's periods in each state, longest stays and commonest causes. Causes are said in words (`PoorHarvest` reads "Poor
harvest"). Its `--json` data holds `replay`, `kept`, `periods` and `episodes` (`state`, `from`, `to`).

With `--json` ([common options](common-options.md)), a run's `data` holds `replay`, `periods`, `result` (the runner's whole
answer), and the summary: `shares`, `still`, `places`, `flips`, `whole`, `wholeFlips`, and `stays` and `wholeStays` (for each state: `times`, `middle`, `longest`; the whole's also
`lengths`). A sweep's holds `figure` and `runs`, each
`{value, figures}` with the same summary.

**`figures`** (1.231.0) lists every figure the runner has, offered ones first: `name`, `label`, `about`, `default` (the rule's),
`own` (the owner's, or null), `now` (the one in use), `steps` and `offered`. It asks the runner over an empty history, so it gathers
nothing and takes about a second. **`compare`** runs one history twice: the **kept** run at the figures in use now (the rule's own and
the owner's; `--rule-own` leaves the owner's out) and the **changed** run with `--set` on top. Its JSON holds `states`, `base` (the
owner's figures used), `figures` (the changes), `defaults`, `outside` (figures past the swept range), `kept` and `changed` (each a
summary as above), `turnedPlaces`, and `periods`, each `{period, kept, changed}` (places in each state), `wholeKept`, `wholeChanged`,
`gapKept`, `gapChanged` and `turned` (each place in another state: `key`, `name`, `group`, `from`, `to`). **`own`** shows the file,
and with `--write` writes it; it refuses a figure the rule does not have.

## Effects

`list` reads `config/replays.json`. `run` starts the commands that file names, in the repository's root, and writes only the
file `--keep` names and its kept copy in the kit's cache. `figures` and `compare` also run the `own` program, which only answers;
`own --write` writes the one file it names, inside the repository. `history` reads only that kept copy. It reads no game by itself; what the repository's own programs read is theirs to say.

## Limits

- **A place's gap is its value against its trend**, as the runner gives both; a rule with no trend may give the value twice.
- **Changes of state are counted between periods a place was measured in**; a gap in its record is skipped, not counted.
- **A sweep changes one figure.** For two together, give the other with `--set` and sweep the first.
- **A run can take as long as the repository's programs do**: 15 minutes each at most.
- **A next game needs** only its own two programs and a `config/replays.json`; nothing here names a game.
