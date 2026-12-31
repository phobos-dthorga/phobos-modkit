# claims run: the line for the PC's one heavy run

One gate, build or test runs at a time on the owner's PC. `claims run` waits in line for that turn, runs your command, and lets go however
it ends. The board, and every option, are in [claims](claims.md).

## Read this first

- **Run a heavy command through it, in the background**: `claims run "PC heavy run" --by SESSION -- COMMAND`. Never write a waiting
  loop: the owner's guard refuses one.
- **Its exit code is your command's**, so a commit is chained on it as on the gate: `claims run ... -- python gate.py > out.txt 2>&1 &&
  git commit ...`. **75 means your command never ran.** Its own words go to standard error.
- **To check, commit and push, use [`land start`](landing.md)**, which does all of it in one turn.
- **Say what must come first** with `--after`, and what you bring with `--lands`. The order follows from it, and nobody has to be asked.
- **After a failed check, run the same command again**: your place is kept for an hour. When the check needed another session's work, the
  run says whose, and your next run waits for it by itself ([below](#a-check-that-names-what-it-needs)).
- **Closed while waiting?** Your place is kept for a day. The same command takes it up; `claims release "PC heavy run" --by SESSION` gives
  it up.

## Examples

```text
python -m phobos_modkit claims run "PC heavy run" --by "gs-s6 build" -- python scripts/check-all.py
python -m phobos_modkit claims run "PC heavy run" --by "gs-s6 build" --lands "D'thorga Framework 0.1014.0" -- bash land.sh
python -m phobos_modkit claims run "PC heavy run" --by "hm-s15 build" --after "D'thorga Framework 0.1014.0" -- bash land.sh
python -m phobos_modkit claims run "PC heavy run" --by "hm-s15 build" --after "gs-s6 build" --limit 60 -- bash land.sh
python -m phobos_modkit claims list                   who has it, and who waits, in the order they will go
```

## Who goes next

Each rule decides only what the one before left open. `claims_line.py` holds them.

| # | Rule |
| --- | --- |
| 1 | One whose `--after` is not met never goes |
| 2 | What the owner put next: **Put next** in D'thorga Companion, or `claims next SESSION`. One mark at a time, never past rule 1; the same press again takes it back |
| 3 | One that three later sessions have passed already |
| 4 | The lower version of one product (`--lands`), so a higher number never strands it |
| 5 | The one most runs of other sessions wait for |
| 6 | The longest wait |

- **`--after` with a version** is met once `origin/main`'s changelog holds it or a newer one, for a product of a repository on the games list.
  That is read at most every two minutes.
- **`--after` with a session's name** is met when its run passes, unless that run said `--more`.
- **`--let-pass X` is a courtesy, not a wait** (1.384.0): X goes first while it stands in the line and could go. Once it fails, leaves or is not
  running, you wait no longer. For a long run that a short one should slip past.
- **A wait nobody brings and nobody claims is refused at once**, and so is one that would close a circle, naming the ring.
- **After ten minutes with nobody there to meet it**, a wait ends with the facts and exit code 75. Your place is kept: run it again, with
  or without that `--after`.

## How a run ends

| What happens | What it does |
| --- | --- |
| The command passes | Lets go, and gives the turn straight to the next |
| It fails | Lets go and keeps your place for an hour, or what the owner chose: [the setting](#the-setting) |
| The runner is closed or crashes | On Windows and Linux the command ends with it. The turn is free once both have gone, on every system |
| The PC restarts | The turn is free. Places are kept for a day; `power-cut` lists them |
| It runs past `--limit` | The command is ended, exit code 124. Without `--limit` nothing ends it: past three times its usual length it is only shown as "looks stuck" |
| Somebody takes the claim over with `--force` | The command runs on, and does not let go of the other's claim |
| The line's file is damaged | It is set aside. Each waiting run puts itself back with its own number, and nobody takes a turn for about six seconds |

- **A run inside a run** of the same name goes straight through, and so does `claims take` or `release` of it there.
- **What the command leaves running on purpose** (a compiler's server) stays after a normal end.
- **`claims take "PC heavy run"` still works while nobody waits.** With a line it is refused, naming `claims run`. A kit older than 1.365.0
  does not see the line.

### The setting

"When an agent's check fails" (`claimsAfterFailure`, `PHOBOS_CLAIMS_AFTER_FAILURE`; Settings in D'thorga Companion):

| Value | What it does |
| --- | --- |
| `let-go` (default) | Lets go of the PC, and keeps the place in the line for an hour |
| `keep-2`, `keep-5`, `keep-10` | Keeps the PC for so many minutes, for the session to mend it and go again |
| `back` | Lets go, and joins again at the back |

## A check that names what it needs

A gate can fail on work that only another session can finish: a slice marked built in a version that is not on `main` yet. Such a check states
that work, and the run reads it once the command has failed.

| What it finds | What it does |
| --- | --- |
| Another session claims it, or brings it from the line | Says who. The place kept waits for it: the same command goes once it landed |
| `main` holds it by now | Says to bring it in and run again |
| This session claims it, or nobody does | Says so. It is yours to mend, and nothing is waited for |
| That session is not running | Says so, and sets no wait |
| It waits for you | **Names the circle, and sets no wait.** One of the two lands in two parts, what the other needs first |

- **Mended another way?** `--go-anyway` leaves those waits out (`land resume` takes it too).
- **With such a wait it lets go of the PC at once**, whatever the setting after a failure says, so it never keeps out the one it waits for.
- **In a check of your own**: `claims_run.needs("phobos-modkit 1.372.0", "why")` in Python, or `python -m phobos_modkit claims needs
  "phobos-modkit 1.372.0" --why "..."` in anything else, in the words of a claim: a version, or a claimed file. State only what the check
  knows. With no run around it, nothing happens. `design-progress check` was the first to use it.

## The file

`claims-line.json`, beside the board and changed under the board's own lock: who waits, the last 50 runs (who, when, how long, whether it
passed), and the places given up. Whoever has the turn is an ordinary claim with a `run` in it. "Usual" is the middle one of the last
five runs of that command, in that repository, that passed.
