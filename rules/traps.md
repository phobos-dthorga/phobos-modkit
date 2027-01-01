# Traps: mistakes sessions keep repeating, and the way round each

**Every session reads this as it starts, in every repository** (owner, 20 Dec 2026: "write down all of these issues somewhere to
prevent repeats of them all of the time ... so that it persists throughout all sessions, new and previous"). A start-up hook in
the owner's own Claude settings prints this file from the kit's own checkout, so a trap added here reaches every session at its
next start or resume, with no pin to move. The counts are from the owner's 1,794 past transcripts, read on 20 Dec 2026.

- **Keeping this list.** When a guard, a tool or a check refuses you for a mistake this list does not name, and it has happened
  before (or would cost real work if it did again), add one line here in the same session: the mistake, the way round, and a
  count or date. Keep each line to the way round, not the story; the story goes in the changelog. A trap that a guard now refuses
  outright still stays listed, so sessions stop hitting the guard.
- **Guarded traps** (the owner's guards in `claude-hooks/`, 20 Dec 2026): Python with a lone dash; a commit chained on a pipe;
  checking out, restoring, stashing, resetting, cleaning or sweeping (`add -A`, `commit -a`) a shared checkout; force-pushing,
  moving a pushed tag or `--no-verify`; a waiting loop written by hand for "PC heavy run"; escaped spaces and retyped folder names in the file tools. Stopping a gate
  that has run for less than 45 minutes is refused, and a decisions file the kit would refuse is reported as soon as it is saved. A refusal from "the owner's
  guard" names its way round; take it.
- **Name your own paths in every commit** in a shared checkout: `git add -- path1 path2`, then `git commit -m ... -- path1 path2`.
  `git add -A`, `.` or `-u` sweeps other sessions' work in (95 times in the past, most in single-session days, now refused).

## Shell commands

- **A Python script goes in a file**: the Write tool, in the scratchpad, then `python path/to/script.py </dev/null`. **A command with no
  script needs no Python in it at all**: nearly 800 held an empty one, for nothing, and one such filled C: with an 89 GB log. The owner's
  guard mends most by itself since 31 Dec 2026 (your record shows the command as you wrote it), and refuses a script piped into Python. In
  auto mode a mended call can cost one sent beside it its approval: send that one again by itself.
- **Never chain a commit on a pipe** (`gate | tail && git commit`): `&&` sees `tail`'s exit code, and a failed gate's commit has
  gone through. Write the output to a file and chain on the gate itself: `gate > out.txt 2>&1 && git commit ...; tail out.txt`.
- **Never write a loop that waits for "PC heavy run"** (221 in one week of Dec 2026; one kept the PC for hours after its session closed):
  `claims run "PC heavy run" --by SESSION -- COMMAND` waits in order, passes your command's exit code on (75: it never ran) and lets go.
- **The shell's folder resets after every call**: give scripts and commands absolute paths into the tree you mean. A relative path
  in a scratch script has edited the owner's checkout instead of a worktree.
- **A new Def-facing class takes a name no other part of the same mod uses**: two classes of one short name, in different namespaces, are read as
  one another by the checks and by a modder's XML (2 Jan 2027: a plants `CompPhobosFeeder` was read as the vehicles' fuel-bridge one, and a gate
  step refused the whole landing). Before naming one, `grep -rn "class <Name>\b" --include=*.cs src/`.
- **Never put `cmd /c` in a Bash command**: Git Bash turns the `/c` into `C:/`, so `cmd` opens with nothing to do, **exits 0, and the
  run passes having built and tested nothing** (2 Jan 2027, a whole place in the heavy-run line spent for no work). Put the steps in a
  Python file and run that file instead; the same goes for a `.cmd` or `.bat` wrapper.
- **Paths with spaces, as the owner's GitHub folder has**: quote them whole (`"D:/SynologyDrive/.../Google Drive/..."`). Never pass a
  shell-escaped path (`Google\ Drive`) to Read, Grep, Glob or Edit, which take the path as it is; and copy the path, never retype it
  (`Google Guide` has been typed). About 350 reads failed on a wrong folder or a mangled path.
- **Never `git checkout -- FILE`, `git restore` or `git checkout REV -- FILE` on a file another session may be editing**: it wipes
  their uncommitted work too. Reverse only your own lines, and read `git diff` first.
- **Never stop a running gate, and never ask the owner whether to**: let it finish, or, past 45 minutes, stop it as hung (its turn and,
  from kit 1.363.0, its build lock are then free by themselves). Start a gate chained to the commit the first time.
- **A gate or test with no CPU use, whose last child is `git add -A` in a Temp folder, is stuck on git's file watcher** (at least four
  times, 23 and 24 Dec 2026): it will wait for ever. Run `git fsmonitor--daemon stop` in that Temp folder; if it stays stuck, end that
  one daemon and nothing else, and only when the gate is yours. From kit 1.321.0 `gate` and `python-tests` switch the watcher off.
- **`git worktree add` can hang for ever on the same file watcher** (30 Dec 2026: the new folder holds only `.git`, and a `git reset --hard`
  waits on it). Make every worktree with the watcher off: `git -c core.fsmonitor=false worktree add --detach PATH origin/main`.
- **A gate from a shared checkout fails on another session's half-done work, not only on your own** (30 Dec 2026: a slice marked
  built against mod versions no changelog carried yet failed the design-progress step and cost a session its whole run, with four
  sessions in the tree that night). Staging only your own paths does not help: that step, the changelog checks and the Def checks
  read the whole tree. **`land start` takes a clean copy by itself then** (kit 1.369.0). By hand: gate and commit from a **clean worktree at `origin/main` holding
  only your own files**, then say in the reply that you did and why. Copy your files in, never `git checkout` over theirs.
- **Run the small text checks before you wait for the PC** (30 and 31 Dec 2026: 17 of 35 failed landings fell on one, after the wait). In phobos-rimworld
  they take 6 seconds together: `python scripts/check-all.py --only "doc links" --only "doc status" --only "doc index" --only "doc budget" --only
  "design progress" --only words --only "code guards" --only "research tree" --only "picture edges"`; elsewhere `--list` names the steps. **A
  record's status is at most 90 words**: that alone failed seven.
- **Windows Python prints in the console's old code page**: a script printing arrows or other non-Latin text fails with
  `UnicodeEncodeError` at its first such line. Start it with `sys.stdout.reconfigure(encoding="utf-8")`.

- **`land start --rows` leaves out a changelog named with it, without a word, in a kit older than 1.394.2** (1 Jan 2027), as a repository's pinned copy may
  be: there, give `--own PATH=COPY` for the numbered lists instead, or run `land` from the kit's own checkout (`--root` names yours).

- **On Ubuntu 24.04, never end a group of programs with the `kill` program** (1 Jan 2027: `kill -TERM -19999` there is read as `-1`, every program the
  person has, and ended all of Ubuntu in WSL). In a script `kill -TERM -- -19999`; in code the system's own call (`killpg`, `kill_process_group`).
- **Before a large build in WSL look at the drive its disk file is on** (`df -h /k` on the owner's PC; 1 Jan 2027: it filled K: to nothing, and Ubuntu's disk
  broke until `wsl --shutdown`). Linux shows its own, far larger free space. Build there with `CARGO_INCREMENTAL=0` and no debug information.

## Files and edits

- **Read a file before you Write or Edit it**, even one you made earlier with a shell command, and Read again after anything else
  may have changed it (385 refusals, plus 22 "modified since read"). A failed Write leaves the old file of that name in place, and
  the next command runs it.
- **An Edit's old text must be copied exactly and occur once** (about 70 refusals): copy it from a fresh Read, without the line
  number prefix, and add surrounding lines until it is unique.
- **A large file is read in parts** (about 360 refusals): for logs, generated JSON, saves and long records, Grep for the place first,
  or Read with `offset` and `limit`.
- **Edits in a sibling repository land before its gate**: send the edits, see each succeed, and only then start the gate and commit
  in a later step. A gate started beside a refused edit has committed the wrong thing.
- **Two checkouts of one Rust repository share a build folder, and Cargo takes the newer build for both** (23 Dec 2026: "no
  `held_answers` in the root", for a file plainly there): after another worktree's gate, `touch` the crate's `src/lib.rs` files
  before building, under the "PC heavy run" claim.
- **A mod's changelog takes no square brackets (a web link aside), backticks, `<`, `>` or `|`** (in 29 session transcripts by 30 Dec 2026), though a mod may carry
  them in its name ("[LTS]Furnishing"): write the name without. The gate refuses it only after two minutes, so first run the
  repository's own changelog check (phobos-rimworld: `python scripts/release.py changelog mods/<Mod>/CHANGELOG.md`).

## Tool calls

- **Calls sent together fail together** (571 cancelled): when one call in a batch errors, the others are cancelled. Batch only
  calls that are sure to work (reads of paths you have seen); send a guess, a first command in a new folder or anything that may
  fail on its own.
- **A suggested session's prompt is at most 1,500 characters** (109 refusals): count before sending; point at a record or a file
  instead of copying it in.
- **Deferred tools need their schema first**: load them with one ToolSearch `select:` call for all you expect to need.

## Data the tools read

- **Decision card and option ids are lower case letters, digits and dashes only** (`^[a-z0-9][a-z0-9-]{0,79}$`, no dots): one
  bad id makes `decisions list` refuse the whole file and stalls the owner's Decisions page. Run `decisions list` after adding
  cards, before committing.
- **Never reuse a decision card's id, even one long gone from the file** (three times, 28 Nov to 28 Dec 2026): the owner's old answer
  is kept by id and showed as the new card's. `git log --oneline -S'"the-id"' -- config/decisions.json` must print nothing first.
- **A free claim does not mean a free number**: the board forgets a test row or version once it is committed and released (8 and 28 Dec
  2026: three sessions claimed used rows). Before `claims take`, look for the number itself in the test list (`| 3260 |`) and in the changelog.
- **A changelog names each slice with its own word**: "slice cc-s28 and slice cc-s29", never "slices cc-s28 and cc-s29", which the design-progress check
  does not read (31 Dec 2026 and 1 Jan 2027: each time a second landing, only to mend the wording).
