# Phobos ModKit changelog

Maintained from 7 November 2026. Versions are tags of this repository; consumers pin a commit.

## [Unreleased]

## [1.395.0] - 2027-01-02

What you chose on a question card can be searched, as part of your past conversations: the owner's yes of 2 Jan 2027, by card, for the Companion's 0.257.0.

### Added

- **`private-search` finds what you picked on a card an agent put to you**, such as "Yes", with the question it answered, and what you typed there in place of a
  choice ([record-search](docs/record-search.md)). Until now only the question and its choices were found. `kind:pick` finds only these.
- **It is under the same switches**: read only while **Your past conversations** is on, and found by an agent session only while sessions may search them too.
  What any other tool was told or answered is still never read.

### Changed

- **The index of past conversations is made anew once**, since each session has to be read again for its cards. The other three are kept as they are: each
  source now has a format number of its own.

## [1.394.2] - 2027-01-01

A landing keeps its changelog beside `--rows`: found when phobos-rimworld's hoist and stacker were to land without their entries.

### Fixed

- **`land start --rows` no longer leaves out a changelog named with it.** A changelog is a list too, and its things are versions, never among the rows, so
  every change in it was put back to the last commit and the file dropped without a word. `--rows` now cuts only lists numbered by plain whole numbers.
  Any other file is taken as it is without `--rows`: whole, or refused where another session works on it too.
- **A file named itself of which nothing would land is refused, with the reason**, in `start`, `resume` and `look`: no row that `--rows` names is changed
  in it, or the copy `--own` gives is the same as the last commit. One in a folder you named is said instead ("LEFT OUT"), and the landing goes on.

## [1.394.1] - 2027-01-01

A landing of hundreds of files: found when 540 files of phobos-rimworld stopped one.

### Fixed

- **`land start` no longer stops with "The filename or extension is too long"** when it takes several hundred files. The names went to git as words on one
  command line, and Windows takes 32,767 letters there. A landing that stopped so goes on with `land resume`.

## [1.394.0] - 2027-01-01

Your own records and what you wrote can be searched, several tools' facts are joined into one line about a thing, and what only some games have is read from a
file of data: for the Companion's 0.253.0 (the owner's cards of 1 Jan 2027, four pieces in one version).

### Added

- **`record-search` finds where something was decided, designed or answered** ([record-search](docs/record-search.md)): the design records, docs,
  changelogs, handoffs and decision cards of every repository on the games list, cards long gone too. Each build reads only what changed.
- **Agents' notes and past conversations can be searched too, once the person switches each on.** Both are off at first, and switching one off deletes its
  index. `private-search` is the person's own command: no AI program is offered it, and it refuses inside an agent session. A third switch, also off at
  first, lets sessions search whichever is on; it is checked at every call. Help on a page never gets either.
- **`known` says what several tools know together about one thing** ([known](docs/known.md)): a test row, a version, a fault in the log, or a mod in the mod
  list. Each statement says how sure it is, where it came from and when that was read, and one is marked as the line worth showing. Where a join can't be made
  it says why. `--json` gives the links too. It only reads. Another game joins by its adapter's `known` part; until then it says what it lacks.
- **`game-files extras` says what only some games have: how long each start took, and what the person made in the game** ([game-files](docs/game-files.md)).
  Each game's own `extras.json` says where to look, in the kit or in that game's package: RimWorld (starts from the Startup Impact mod's records, and ten kinds
  of things made), Kenshi (starts from its log), Workers & Resources (your own Workshop items) and Project Zomboid (sandbox presets). A game with no such
  file gives nothing. A start that can't be timed says why. `--without GAME` leaves out a game whose tools are switched off.
- **Starts are kept from now on**, the newest 500 for each game, in the kit's own cache, so the chart outlives the game's own records. The report says when
  the record begins.
- **`game-files crashes` lists a game's crashes that left a file**, each with its time and one plain sentence from the dump. Copies of one crash are counted
  once. One that came within a minute before, or two minutes after, the PC went off without shutting down says that may be the cause.

### Changed

- **Search's indexes stand behind one engine** (`search_engine.py`), and `repo:` narrows by repository as `mod:` does. The games' indexes are built again once.
- **`test-pass report --json` says what each waiting row waits on** (`waiting`), and each row's line in the list, so no window works it out.

## [1.393.0] - 2027-01-01

Several slices in one handoff, an AI's sorting held to the lists, and ideas that no list holds: for slice cc-s28 and slice cc-s29 of phobos-rimworld's design
lists (the owner's cards of 1 Jan 2027: "All of it" and "Both ways").

### Added

- **`design-progress queue-add` takes several slices for one handoff** ([design-progress](docs/design-progress.md#the-handoff-queue)), up to six in one
  repository, with a name and your own words first. Any of their IDs finds it.
- **`next-work mark apart` keeps a slice by itself**, and `together` takes that back.
- **`next-work sort-ask`, `sort-check`, `sort-use` and `sort-plain`: an AI may say which slices make one evening's work**
  ([next-work](docs/next-work.md#an-ais-sorting)). Plain code holds its answer to the lists and names each fault; what can run side by side is still
  reckoned from the files alone. The kit asks no AI itself.
- **`next-work prepare` puts a handoff in the queue for each of the first four groups that can start now**, and takes back its own, unopened, once they no
  longer can. It starts nothing.
- **`ideas`: work that no design list holds** ([ideas](docs/ideas.md)). A session may leave one as it ends, or an AI is asked for one; the newest five
  stand, and one waved away is not offered again.

### Changed

- **Each handoff's last line says how a session leaves an idea as it ends**, and the rules every session reads say so too.

## [1.392.0] - 2027-01-01

Who came from whom, told from the sessions' own records: for slice cc-s26.2, slice cc-s27.2 and slice cc-s30 of phobos-rimworld's design lists (the owner's answer
on Decisions, 1 Jan 2027: "All three").

### Added

- **`sessions family` is a tree now, with a branch for each design** ([sessions](docs/sessions.md)). It gives each session's parent, how deep it stands,
  and the session it came from where that one was for another design.
- **A session that began with the words another one offered is joined to it.** An editor's button to start a suggested session leaves no handoff, so until
  now such a session stood alone. On the PC it was made on, handoffs joined none of a week's sessions, and this joins 115.
- **Each notice has `facts`**: its figures and names apart from its sentence, so a page can say it in its own words and language.

### Changed

- **The kit's cache keeps a mark for each first message and each offer**, so a month of records is read whole only once. A mark cannot be read back.

## [1.391.0] - 2027-01-01

What next, in plain code: slice cc-s25.2 of phobos-rimworld's design lists, the half with no screen (the owner's go of 1 Jan 2027: "It looks good, you
may go ahead with what's next").

### Added

- **`next-work show` answers "what next?"** ([next-work](docs/next-work.md)): what needs you, which designed work can be started side by side now, what
  comes after something and after what, what names no files so nobody can tell, and why the rest is held back. Slices of one project that change the same
  files stand together, and each group says which file joined it. Work that changes what a running session has claimed never stands in the first turn.
- **`next-work mark` keeps your own word about one slice**: it is not ready, with your reason; put it first; it changes these files. Each is taken back by
  itself.
- **`next-work show --kept` sorts the last reading again in a second**, and says whether a list changed since. Reading every list can take minutes on a
  busy PC.
- **`design-progress queue-add --with-words` puts your own words first in a handoff**, whole, under "From the person, first:".

### Changed

- **A handoff refused because one waits already says who queued that one.**

## [1.390.0] - 2027-01-01

The copies D'thorga Companion's installer makes before each install had filled 11.45 GB (the owner's four cards of 1 Jan 2027).

### Added

- **`records installs`, `fold` and `thin`: the copies made before each install are listed, kept once, and thinned**
  ([records](docs/records.md#the-copies-made-before-each-install)). Two real copies of 456 MB fold into 125 MB. Thinning keeps the newest 5 and the last of
  each day for two weeks, and deletes only what was listed, with its number typed, after reading the newest copy whole.
- **`records originals`: whether every picture and sound made for a plugin is on GitHub**, byte for byte, as this PC last saw it.

### Fixed

- **`records tidy` lets nothing go while the list of a copy cannot be read.** It took that copy's files for ones no copy names.
- **The kit's own tests pass on Linux again.** One looked for the bare word "python" in what the reports server says, where the plugin's option has that
  name; it now looks for a path to a Python. No tool changed.
- **The session plugin's page names the Companion's panel as it is called**: Let your sessions work together.

## [1.389.0] - 2027-01-01

Slice cc-s25.1 of phobos-rimworld's design lists (the owner's go of 1 Jan 2027, by card: "Yes, build that part"). The
page follows with a go of its own.

### Added

- **A slice's piece may have its own `waits`, `after` and `go`** ([design progress](docs/design-progress.md#a-slice)). Lists wrote them already, and the reader
  passed over them without a word. A handoff now says beside each piece what it still waits on.

### Changed

- **"Ready" is judged on what is left to build** ([the plan](docs/design-progress.md#the-plan)). A slice whose every piece not yet built waits is held back, with
  those reasons, in the plan, the list and its handoff. A ready one names the pieces that must wait. A piece already built no longer makes a clash
  with another slice's files.

### Fixed

- **A slice that comes after one piece of another is free once that piece is built.** It used to wait for ever, since only whole slices were looked up.

## [1.388.0] - 2027-01-01

Slice cc-s26.1 and slice cc-s27.1 of phobos-rimworld's design lists (the owner's go of 1 Jan 2027, by card: "The parts with no
screen now"). The pages follow the mock-up.

### Added

- **`sessions notices` says what is worth knowing once** ([sessions](docs/sessions.md#notices)): a session that has waited 20 minutes for you, a question left
  unanswered in a session's last words, a landing stopped twice for one reason, a session whose memory was shortened six times or more, a drive getting
  full, and a handoff nobody took for a day. All of it is plain code. A question's one sentence is read when asked for, and kept nowhere.
- **`sessions family` says which session came from which**, by the handoffs between them. A handoff now keeps the ID of the session that wrote it and of
  the one that took it.

### Changed

- **`land` says which files you changed and did not name** ([land](docs/landing.md)): as it starts, in `look`, and again where it stops, since the file left out is
  often why. It also keeps each stop, not only the last.

## [1.387.0] - 2026-12-31

### Changed

- **The guard against Python with a lone dash mends the command instead of refusing it** ([claude-hooks](claude-hooks/README.md#a-guard-that-mends); the owner,
  31 Dec 2026: "It's happening literally all the time"). An empty one is left out and the rest of the command runs; one with a heredoc runs the same
  script in a form that has no prompt to start. A script piped in, and PowerShell, are refused as before. Replayed over the 1,003 commands it had
  refused since 9 December, 998 now run.
- **The traps list says what to do instead**, and no longer spells out the form to avoid.

## [1.386.0] - 2026-12-31

Slice sc-s16 of phobos-rimworld's design lists.

### Added

- **A build can be left out of a gate without a stale file standing in for it** ([gate](docs/gate.md); the owner's go of
  31 Dec 2026: "Yes please, create a session for documents-only landings too"). A step with `inputs` can now also name:
  - `outputs`, what it makes. It is skipped only while they are byte for byte as its last pass left them.
  - `builtInputs`, files it reads that other steps make and git ignores.
  - `state`, a command whose answer counts as an input, for program versions and files outside the repository.
  - Whatever cannot be told, such as a pattern that finds nothing or a command that fails, makes the step run.

### Changed

- **A gate with many steps that name their inputs hashes each file once a run**, and its report names six steps it left out and counts the rest.
  `--verbose` still names every one.

## [1.385.0] - 2026-12-31

### Added

- **`drive-space` says what fills a drive** ([drive-space](docs/drive-space.md); the owner's go of 31 Dec 2026: "make it a proper part of the
  toolkit"). `look` reads a whole drive and keeps the answer; `open` shows one folder's level at once; `changed` says what grew and shrank between
  looks; `drives` says how full each drive is. It only reads, and never says a thing may go.
  - It names what it recognises in plain words (git repositories, build output, node_modules, safe copies, AI models, Steam and more), from a table
    of data, `drive-kinds.json`. Each byte counts under one kind.
  - It counts room on the disk: a hard-linked file once, a packed file at its packed size, a file kept only online as what is here. It follows no
    link, and never makes a sync program fetch anything, tried against a stand-in one on Windows.
  - Getting full is under 50 GB or 10% free, whichever is less; nearly full under 20 GB or 5% (the owner's card, "Two steps").
  - Read in 10 s for a drive of 956,000 files, and 106 s for one of 4.4 million. On the first, it accounts for 922.1 GB of the 923.9 GB taken.
  - No report of it is offered to AI programs, since each shows the names of a person's own files.
  - Linux is read by the same command; tried on one Ubuntu drive.

## [1.384.0] - 2026-12-31

Slice sc-s11, slice sc-s13, slice sc-s14, slice cc-s22, slice sq-s2, slice cc-s17.1 and slice cc-s17.2 of phobos-rimworld's design lists.

### Added

- **A landing checks the quick things before it waits for the PC.** `land start` and `resume` join your files with `main` in a small clean copy and run
  the steps the gate marks `quick`. A long status line or a clash now costs seconds instead of a turn. The whole gate still decides, in its turn. A
  repository names the command in `config/landing.json` (`quick`), and marks its steps in `config/gate.json`; `gate --quick` runs them alone.
- **A run can let another go first out of courtesy**: `--let-pass` on `claims run` and `land`. Unlike `--after` it holds nobody up: once the other
  fails, leaves or is not running, the turn is yours again.
- **Two sessions that each raise one word budget no longer clash**: the raises add up (`adds` in `config/landing.json`).
- **A landing says when a newer version of a submodule it pins is on its way**, and who brings it.
- **Every record names the PC that wrote it**: claims, runs, landings, messages, locks and the night's story. Another PC's session is never called
  ended because its process is not found on this one. Edit notes and the away record do not name theirs yet.
- **`phone-summary`**: what needs you, the sessions, the line, the last night and the PC in one small reading with no path and no words of a
  conversation. Its `needs` report is the one place that counts what needs you.
- **D'thorga Sessions, a plugin for Claude Code**, holds the lines that let sessions work together, for one command instead of copying. `sessions
  plugin` writes its repository from the same table as the lines, `sessions setup` shows the command, and both say when the two ways are on at once.
- **`claims mine --how`** says how sessions work together, for a session whose own instructions do not.

### Changed

- **A question two hooks turn back is counted once, and a message two hooks look for is shown once**, for someone with both the lines and the plugin.
- **A lock file is JSON and names its PC.** Kits from 1.363.0 on read it.

- **A trap for sessions: run a repository's small text checks before waiting for the PC.** Half the landings that failed on 30 and 31 Dec 2026 fell on
  one that takes seconds. `rules/traps.md` gives the command, and the 90 words a record's status may have. Words only.

### Fixed

- **A landing from a session's own worktree could build another worktree's code.** The files in `touch` were renewed only in the clean copy, so a
  build folder two checkouts share kept the newer build for both. They are now renewed wherever the gate runs.

## [1.383.2] - 2026-12-31

### Fixed

- **`guide coverage` failed where the game is not installed**, as on GitHub, when `leaveOut` named a thing whose parent the game defines: it could not
  tell that thing for one of ours, and said the row named nothing. There, a row is at fault only when none of our Defs has the name at all.

## [1.383.1] - 2026-12-31

### Fixed

- **A session hears of a handoff in the person's own words where its project is opened through a link**, or by one of Windows' short folder names.
  The handoff kept the folder's full name, and the two were compared as written.
- **A test of the handoff queue needs the editors' library only where that is installed.** It and the fault above failed 1.382.0's and 1.383.0's
  check on GitHub, and passed on the owner's PC.

## [1.383.0] - 2026-12-31

### Added

- **A RimWorld mod's settings page can be drawn without the game.** `screen-preview` stands in for the game's list of rows, `Listing` and
  `Listing_Standard`, which every settings page is built on; before, all its rows were drawn on one spot. It also has the colours of a section's
  heading and the frame round a page's name, and a choice that is switched off is grey.

## [1.382.0] - 2026-12-31

**A handoff can be opened in an editor, and a session can be left a message** (slice cc-s5 and slice cc-s6 of phobos-rimworld's list; the owner's
goes of 31 Dec 2026: "open in VS Code, I press Enter" and "a pointer, read at its next step"). D'thorga Companion 0.244.0 has the page.

### Added

- **`messages`** (`docs/messages.md`) keeps words for an agent session: `send` from another session, `leave` by the person's press. A hook tells the
  session at its next step who left one and which command prints it, **never a word of it**. `list` says whether each was kept, shown or read, and
  `take-back` works until it was read. A message approves nothing. At most five an hour go from one session to another.
- **A fifth part of `sessions setup`**: the lines for that hook, at four events. It costs a step about 0.2 seconds, and nothing at all is said where
  nothing is kept, in a helper agent, or in a program the kit does not know.
- **A handoff in the person's own words, for any project** (`design-progress queue-write`), with no design list. `queue-page` and `queue-beside` give
  the queue to a page, the second with what cannot run side by side, by `plan`'s own reckoning. `queue-opened` notes that one was opened, and
  `queue-not-needed` takes one off the list and deletes nothing.
- **Three settings**: *Which window a handoff opens in* (its project's own), *A message at the end of a session's turn* (the person's own keeps it
  working, once) and *How long a message's words are kept* (a week after they were read).
- **`sessions show` says why no message can be left for a session**, and the night's `story` tells which were left and never read.

### Changed

- **A handoff's file is pressed to the disk before it counts as saved**, so a power cut leaves the whole of it or none.

## [1.381.0] - 2026-12-31

**Hooks answer only an agent program they know** (slice cc-s21 of phobos-rimworld's list; the owner's go of 31 Dec 2026). GitHub Copilot CLI reads a
repository's Claude Code hooks, and Grok Build's window reads the person's own too, so ours could run there and answer in Claude Code's shape.

### Fixed

- **Every guard, `away judge` and each start-up line says nothing, and ends cleanly, in a program whose hooks the kit does not know.** Claude Code is
  told by its session's ID, which must be the same in the hook's input and in its own variable. That held in a new, a resumed and a forked session,
  after /clear and in a helper agent (Claude Code 2.1.358). Neither of the other programs was run.
- **No note of an edit, and none of a question turned back, is kept for such a program** as if it were Claude Code.

### Added

- **`rules traps`** prints the list of mistakes sessions keep repeating, and `decisions brief` takes `--session-start`, as the other start-up lines do.
- **`python KIT/python COMMAND`** runs the kit by its folder alone, so a start-up hook is one plain command that every shell reads alike.
- **`hookSession`** in `agent-programs.json`: the row's hooks are known. The rule for adding one stands beside it: read first what that program takes
  silence for, since in JetBrains Junie a permission hook that says nothing approves.

## [1.380.0] - 2026-12-31

**Whether a player guide is whole, and which of its pages have fallen behind** (slice wz-s6 of phobos-rimworld's list; the owner's cards of 31 Dec
2026). On phobos-rimworld the first run found 174 things with no page, of 731.

### Added

- **`guide coverage`** lists every machine, item, vehicle, research project, work type, floor and named window of a repository's mods that no page
  covers, and fails while there is one, for a gate. `config/guide.json` names those that need no page, each with why. It also lists covers lines that
  name nothing of ours.
- **`guide stale`** lists the pages with commits, since the page last changed, to what they tell about. A page read again and still true is marked
  with its day.

### Changed

- **A setup card's features leave out a page's counters** ("9 working machines"): the card showed a bare number as a feature's name.

## [1.377.3] - 2026-12-31

### Fixed

- **A shared checkout stayed behind `main` where its files held what had just landed beside a session's own new lines.** `land` took that for a clash.
  A copy that already holds the other side's change now stands, so the checkout comes forward by itself. A line one side changed and the other took out
  is still a clash.
- **GitHub's own check of the kit was cut off at its time limit on Windows.** It runs several test files at once now, as the gate does.

## [1.377.2] - 2026-12-31

### Fixed

- **The entries written with a change were cut at the end of their first line**: `changes entry` and `connections history` gave only that line, so
  D'thorga Companion showed them stopping in the middle of a sentence. Each is given whole now.

## [1.377.1] - 2026-12-31

### Fixed

- **A landing that waits for the version before its own was refused as standing in a circle with itself**, once that version had its turn: `claims run`
  and `land start` with `--after`. It waits on.
- **A long list of answers, or of screen notes, could push what to do with them out of a session's sight as it started.** Claude Code shows a session at
  most 10,000 characters of what a hook says. What to do and how a command begins now stand first, and a long list says how many more there are.
- **A screen note handed to a session named commands that only a checkout of this kit can run.** They can be typed from any folder, as can those that
  `claims mine` names at a session's start.
- **A screen note from a page with no game went unheard once a games list held another project.**
- **What the reports server says no longer holds commands that cannot run**: it hides the home folder, and `sessions setup` says where its lines are.
- **One of the kit's own checks failed with git 2.48 or later**, so 1.376.0 and 1.377.0 have no release of their own: this one holds them.

## [1.377.0] - 2026-12-31

**What a session is told as it starts holds the answers themselves, and commands it can type** (toward slice cc-s10 of phobos-rimworld's list). A reading
of 1.376.0 as a person with only D'thorga Companion found that such a session heard that a question was answered, and had no way to learn how.

### Added

- **`decisions brief` prints each question with the answer and your own words**, where it gave only its name. Long ones are cut short, and say so.
- **`sessions setup` has a fourth part**: as it starts, a session reads the notes you left on the Companion's pages of its project.
- **`sessions setup` prints words for your own `CLAUDE.md`**: a claim before a file is reworked, and the line for a check that keeps the computer busy.
  No setting can do either.
- **Every command named to a session as it starts can be typed as it stands**: `decisions brief` and `screen-notes brief` end with the words each begins with.

### Fixed

- **A session's worktree that is on the games list itself was listed twice** by `decisions list --at-work`.
- **`sessions setup` refused where the games list does not read.** Its lines need no list.
- **A screen note from a page with no game reached no session.** Every repository's sessions are told of it.

## [1.376.0] - 2026-12-31

**The reports about agent sessions work for a person with git and Claude Code alone**: no games list, no repository of ours, perhaps no remote (slice
cc-s10.1 of phobos-rimworld's list; the owner's answer by card, 30 Dec 2026: "Others from the start"). A trial in an empty home found where they
did not. D'thorga Companion 0.240.0 draws on it.

### Added

- **`sessions setup`** prints the lines that let sessions work together, with this PC's own paths, and says which are in Claude Code's settings
  already: questions turned back while you are away, your answers read as a session starts, and what it still holds. The lines need no Node.js and
  no checkout of this kit, and a fault in one, even a kit that is gone, never blocks a question. It writes nothing.
- **`decisions list --at-work`** adds the repositories sessions work in, or were turned back in, so a question is found with no list. A session's
  own worktree adds the questions that began there, under its repository's name. Each repository says whether its sessions are told of answers as they start.
- **A clash names the session that stands in the folder** where nobody noted or claimed the file and only one runs there, and says that it is no more
  than that.

### Fixed

- **`sessions checkouts` stopped with an error where there is no games list.** It looks where the sessions work, as `clashes` does. A list that is
  there and does not read is said, by both.
- **A main branch by another name, or on a remote not called origin, was taken for none at all.** With no remote, this PC's own main or master counts:
  its worktrees are compared for clashes, and a commit on another branch no longer counts as having reached main.
- **Work merged by a press on GitHub was told as someone else's**, and its branch commit as not on main. It is yours where you wrote it, and told
  once where git finds the two to be one change.
- **Of several remotes, a commit on any one's main has reached main.**
- **Each worktree of a bare repository kept answers of its own**, so an answer given in one was not told in another. They share one file now.
- **A submodule, and a clone whose store lies elsewhere, were compared with git's internal folder**: false clashes, or an error.
- **`sessions checkouts` tells of worktrees that hold unfinished files**, which only its data did.
- **After a clash with a main that is not origin's, the way on named `land forward`**, which cannot work there. It names git's own merge.
- **Nothing was turned back, and `away show` did not say so**, where Claude Code has no settings file, or where the lines stood outside its hooks.
- **A session turned back is told what the questions file looks like**, not to read a document it may not have.
- **`sessions show` begins with how your sessions stand** where nobody uses the line, and names a session with no name by its folder.

## [1.375.3] - 2026-12-30

**`land` keeps every byte of a picture or a sound.** It read each file with one kind of line ending before it asked whether the file was words at all,
so a picture lost bytes from its first line on and no program could open it. Found when nineteen new pictures of phobos-rimworld failed its gate; nothing
had been pushed. A test now holds it.

## [1.375.2] - 2026-12-30

**A version's opening words are read whole.** `changes list` and `history` gave only their first line, so a changelog wrapped at a line's end lost
the rest of its sentence, on D'thorga Companion's Changes and Timeline pages too. `history` works out its facts from git once more for this, so
its first reading of each repository takes longer. For every game's changelogs.

## [1.375.1] - 2026-12-30

**`story last-words` says that a session went on working after its last message where it did so without a word**, as when it only used tools. It
said the session had finished. Found by a reader of the code, and mended with a test.

## [1.375.0] - 2026-12-30

**A session hears of a clash the moment it edits a file another session has changed, and one session's last words can be read on a press** (slice
cc-s9 and slice cc-s8.1 of phobos-rimworld's list; the owner's answers by card, 30 Dec 2026: "Yes, a warning" and "Yes, on a press, never kept").

### Added

- **A warning right after an edit.** Where another session noted the same file in the last two days, the hook that notes edits asks
  `clashes at-edit` whether the two would clash, and the session reads the file, the place, both sessions and who changes theirs. The edit stands.
  Each file is said once for each other session, and the kit is asked at most every three minutes. It uses the hook the settings name already
  (`claude-hooks/note-edit.js`), so nothing is added to them.
- **`story last-words --session ID`**: what one session said last to the person, read from its program's own record as it is asked for, and kept
  nowhere. A short last message brings those before it, up to three. It is the only report that shows words of a conversation, and it is never
  offered to an AI program that asks the kit's reports.

## [1.374.2] - 2026-12-30

**What the clash report tells you to do can now be followed to the end, and the night's story misses no session that waits for you** (toward
slices cc-s1 and cc-s4). A second review tried 1.374.1 the same way; every fault it could prove is mended, with a test for each.

### Fixed

- **A session that asked before you left was missing from "Left for you"** in `story`, where it did nothing since: the story said that nothing
  waits. Every session whose program says it waits is told of now. Where no program says it, the story says that it could not be told.
- **What to do where main went past a landing did not work**, in `clashes` and where `land` itself stops: mending the file alone was stopped
  again. The words give the steps that do, each tried to the end; a worktree with commits of its own has steps of its own.
- **Each session in a shared checkout hears of its own files** that main went past, not only the one whose file comes first by name; and every
  such file is named, not the first alone. The first line counts pieces of work.
- **Two worktrees where one was made from the other**: what one of them took in of main is no longer told as its session's work, the false clash
  after both took main in is gone, and files both hold alike are asked of git once (300 of them took 12 seconds).
- **After a landing of only some rows** of a file, the other session still hears of its own clash there.
- **A session that only holds a claim is no longer said to have changed the file last.**
- **`story` names nobody where a later session only quoted a commit's message**: nobody else may have written it, however long before. A message
  may now be written 24 hours before its commit, as when a landing waits all night, even by a session that did nothing since.
- **`story` gives the same answer from any folder**, and knows a session that worked in a worktree outside its repository.
- **A cut-off session that was only opened again is no longer said to have gone on.**
- **`story` gives the day with a time before the stretch it tells of.**
- **main is called by its own name** (`origin/main`) where a checkout only says `origin/HEAD`.

### Added

- `story show --json` gives `waitingKnown`, and the `name` of each session that waits.

## [1.374.1] - 2026-12-30

**The clash report and the night's story say what is true in the cases they got wrong** (toward slices cc-s1 and cc-s4). A review of 1.373.0 and
1.374.0 tried each in throwaway repositories and on real records; every fault it could prove is mended, with a test for each.

### Fixed

- **`claims mine` looked at the kit's own checkout as a session started**, whichever repository the session worked in. It takes the folder from
  `CLAUDE_PROJECT_DIR` now; the hook's own line needs no change.
- **One kept landing whose worktree was gone switched `clashes` off everywhere**, under "Nothing would clash". Only that landing is passed over
  now. The first line says how many repositories could not be looked at, and `--mine` speaks of this session's work alone.
- **Files taken away, given another name, or committed under names with `@` or non-Latin letters were missed** by `clashes`.
- **A worktree made from another's commit is no longer said to clash** with the work it already holds.
- **A clash is told once after `land start`**, with one side to change. It was told again of the checkout, with the other side to change.
- **`land look`, `land start` and `land resume` speak of that landing's files alone**, and say where main has gone past them.
- **A file somebody only claimed is no longer said to be changed by them**, and such a claim hides no clash. Where nobody knows whose a piece is,
  nobody is said "not running".
- **What to do about a clash with main can be done**: `land forward` refuses in that case, so the words say what comes first.
- **A `config/landing.json` with a broken rule is refused by name**, in place of a fault with no words. A landing's record that lacks what each has
  is passed over by every reader.
- **`story` said a session "did not go on"** where it went on after the person came back.
- **`story` left out a repository's oldest commits past 400**, so a week's count was too low.
- **`story` knows more commits, and names fewer wrongly**: subjects over 400 letters, wrapped over lines, with quotes in them, or committed in the
  second they were written; and only what was written in the 12 hours before. Of one subject in several repositories it names only who worked there.
- **`story nights` says "still going" only while it is**, and times of a stretch longer than a day come with their day.

### Added

- `story show --json` gives each session's `id`, so two with one name are told apart. A side of a clash says whether it has commits of its own
  (`ahead`), and which of its sessions only claims the file (`claim`).

## [1.374.0] - 2026-12-30

**Two sessions whose work would clash hear of it before either lands** (slice cc-s4.1 of phobos-rimworld's list, and more of slice cc-s1.1; the
owner's go of 30 Dec 2026: "As far as the time allows"). The design is phobos-companion's `docs/coordinator.md`. It names no game, and with git
alone it still tells the sessions apart by their worktrees.

### Added

- **`clashes show`**: every piece of unfinished work, in every checkout, worktree and kept landing, joined in memory with every other one by the
  rules `land` uses. It names each place that would not join, both sessions, and who changes theirs, by fixed rules. A number both gave to
  different things (a version, a test row) is found too. It only reads.
- **`land start`, `land resume` and `land look` say where that landing would clash**, before it waits in the line. They go on all the same.
- **`claims mine` says what this session is one side of**, so a session hears of it as it starts. With nothing to say it stays silent.

### Fixed

- **`story` names the session behind most commits, where it named few.** Over one real day it now says whose 90 of 98 commits are, where it said
  so for 21. A session often writes a commit's message in one step and commits in another whose answer goes to a file. A commit is now also a
  session's when that session, and no other, wrote its subject beforehand. What a session wrote is kept in memory as numbers alone, never on
  disk, and shown nowhere.
- **`story` said "0 sessions worked" in place of "Nothing happened"** where the PC was started in that time and nobody worked.

## [1.373.0] - 2026-12-30

**What every agent session did while you were away, told in order** (slice cc-s1.1 of phobos-rimworld's list; the owner's go of 30 Dec 2026:
"As far as the time allows"). The design is phobos-companion's `docs/night-story.md`. Tried over one real day of the owner's: 41 sessions,
95 commits in four repositories, and 14 failed checks, each put right later. It names no game, and works with one agent program and git alone.

### Added

- **`story show`**: the last time away (or `--hours`, or one `--night`), with what is left for the person first, each session once, and every
  commit, failed check, stopped landing, turned-back question and interruption in order. No word of a conversation is read out or kept.
- **`story nights`**: the times away of the last week that can be told again.
- **The runs of the line are kept eight days**, in `claims-runs.jsonl` beside the board. The line itself keeps 50, which one busy evening fills.
- **`away` keeps each time away for a week**: from when, until when, and whether it began by a press.

### Changed

- `sessions show --json` gives each session's own ID. `away` keeps up to 200 of the week's turned-back questions, where it kept 50.

## [1.372.1] - 2026-12-30

**Queueing two runs of one session no longer puts it ahead of the others in the line** (toward phobos-rimworld's sc-s3, SC32).

### Fixed

- A run that others wait for goes first, and a session's own next run was counted among those others. So a session with one landing queued
  behind another passed everybody who had waited longer; it did just that on 30 Dec 2026, and gave the place back. Only other sessions count now.

## [1.372.0] - 2026-12-30

**A check that fails for want of another session's work says whose, and the next try waits for it by itself** (slice sc-s10 of
phobos-rimworld's list; the owner's card of 30 Dec 2026: "Design it and build it"). The design is phobos-companion's
`docs/session-coordination.md`, SC60 to SC66. It showed its worth while it was being built: an unfinished changelog entry in one checkout
stopped the gate of the repository beside it for four sessions.

### Added

- **`claims needs WHAT`**, and `claims_run.needs` in Python: a check inside a `claims run` states the version or claimed file its fault needs.
  When the run fails, it says who claims or brings that, and the place kept waits for it. A circle is told with every name, and no wait is
  set. `--go-anyway` leaves such a wait out. [docs/claims-line.md](docs/claims-line.md#a-check-that-names-what-it-needs).
- **`config/landing.json` takes `both`**: lines that two sessions each added at the same spot of a page are all kept, where `land` stopped.
- **`config/landing.json` takes `lists`**: one line that holds a list, changed by two sessions, becomes the one line with both their changes.
- **`away show` and `sessions show` say when Claude Code's settings do not name the hook**, without which nothing is turned back.

### Changed

- **`design-progress check` reads another repository's changelog as it is committed**, never a session's unfinished words. A slice it names
  that the list does not mark built yet is noted, never refused, so one repository's commit no longer stops another's gate.
- **A claim may name several paths** ("src/A and mods/A"), and `claims files` finds each. Before, such a claim matched no file.

### Fixed

- `land` joins the entries of a JSON array, and not only the lines of an object.

## [1.371.0] - 2026-12-30

**Every agent session in one report, and one of them put next in the line** (slice sc-s7.1 of phobos-rimworld's list, with the kit's part of
sc-s8; the owner's go of 30 Dec 2026). The design is phobos-companion's `docs/session-coordination.md`, SC29 and SC50 to SC59.

### Added

- **`sessions show`**: who has the PC and who waits, the last runs, every session with what it is doing and holds, the landings not done, and
  whether the owner is away. Names and "waits for you" come from Claude Code's own files, read leniently and never used to decide anything.
  [docs/sessions.md](docs/sessions.md).
- **`sessions checkouts`**: whose each unfinished file is, in every repository on the games list, whatever the game.
- **`claims next SESSION`**: marks one waiting session to go next, and the same again takes the mark off. Only on the owner's own press, and
  never past something the session said it waits for: that is refused with its reason.
- `claims list` says of each place in the line how long that command usually takes and which repository it is for, where it is known.

## [1.370.0] - 2026-12-30

**While you are away, agents' questions are turned back and their requests for permission answered no** (slice sc-s5.1 of phobos-rimworld's
list; the owner's go of 30 Dec 2026). The design is phobos-companion's `docs/session-coordination.md`, SC43 to SC49.

### Added

- **`away`**: you count as away after 30 minutes with no key or mouse, or at once by a press. The next key ends the first; the press lasts
  through a bumped mouse, until you say you are here or the first key after a night. Only how long ago a key was pressed is read, never
  which. [docs/away.md](docs/away.md).
- **A hook, `claude-hooks/while-away.js`**: a question card or a plan is turned back with words that say where to write it, so the session goes
  on with the rest. A request for permission is answered no, **never yes**. What was turned back is kept a week: when, whose and where, none
  of its words.
- **A setting: "When I count as away"** (`awayAfter`): after 30 minutes (the default), 15, 60, or never by the clock.
- The shared rules say what a session does with a question that was turned back.

## [1.369.0] - 2026-12-30

**Finished work goes to `main` with one command: `land`** (slice sc-s6 of phobos-rimworld's list; the owner's go of 30 Dec 2026: "I want to
get as much of, "Coordinating many sessions at once", built in one go with the fewest sessions"). The design is phobos-companion's
`docs/session-coordination.md`, SC5.

### Added

- **`land start --by SESSION -F MESSAGE -- FILES`** keeps a session's named files, waits for the PC's one heavy run, joins them with the
  newest `main`, runs the repository's gate, commits, pushes, and brings the shared checkout forward. It works from the checkout itself when
  nobody else has unfinished work there, else from a clean copy, and says which. [docs/landing.md](docs/landing.md).
- **Numbered lists are joined by their numbers**: test rows, their evidence, and the versions of a changelog. A plain line-by-line join once
  put another session's rows in twice.
- **A file two sessions changed is refused, naming the other**, never split by guess. `--rows`, `--own` and `--whole` say which part is yours.
- **`land resume` goes on after a failed check, a clash or a crash**, from the last step written down. `land look` says what would happen,
  `land list` what waits, and `land forward` brings any checkout up to its `main` with everybody's unfinished lines kept.
- **config/landing.json** says what a repository needs: its gate, its numbered lists and its version lines. Another game's repository needs
  only that file.

### Changed

- The shared rules name `land` as the way to check, commit and push, and no landing script is written by hand any more.

## [1.368.0] - 2026-12-30

**A formula may name one kind of atom** (for slice fc-s18 of phobos-rimworld's fine chemicals works, row FC53; the owner's go of
30 Dec 2026).

### Added

- **`substance-estimate` reads an isotope in square brackets**, as chemists write it: `[2H]2O` is heavy water, `[10B]` boron-10. It is
  counted apart from the element's natural mix and has its own weight. Fifteen kinds are known, with weights from the Atomic Mass
  Evaluation of 2026 and natural shares from NIST. Every formula that read before reads the same.
- **An estimate is refused for a structure that names an isotope**: no group method can tell one from its element.
  [docs/substance-estimate.md](docs/substance-estimate.md).

## [1.367.0] - 2026-12-30

**A new material is never a nuisance: a shared rule for every game** (the owner's card of 30 Dec 2026, after a mod's factory floors, which
must be laid before anything useful can stand).

### Added

- **Five lines a new material, part or step passes before it is built**: it is in the thing's own bill, it replaces a good there, only big
  things ask for it, it can be had from the first day, and it needs no babysitting. A rare exception gives its reason.
  [rules/designs.md](rules/designs.md#a-new-material-is-never-a-nuisance).

## [1.366.0] - 2026-12-30

**Whose is this change? `claims files` answers for every changed file of a shared checkout** (slice sc-s4 of phobos-rimworld's list; the
owner's go of 30 Dec 2026). The design is phobos-companion's `docs/session-coordination.md`, SC39 to SC42.

### Added

- **`claims files --root REPO`**: each changed file is one session's, nobody's or two sessions', with who claims it, who edited it last, and
  whether that session runs. It lists worktrees that are behind or hold unfinished work, and a turn left behind. It changes nothing, and
  never says a file may be thrown away. [docs/claims.md](docs/claims.md#whose-each-changed-file-is).
- **A hook notes each edit a session makes**: the file's path, the session and the time, nothing of the file, kept seven days on this PC.
  `claude-hooks/note-edit.js`.

## [1.365.0] - 2026-12-30

**One line for the PC's one heavy run, and a run that always lets go** (slice sc-s3 of phobos-rimworld's list: slice sc-s3.1 the order,
slice sc-s3.2 the run and its setting, slice sc-s3.3 the guard and the rules; the owner's go of 30 Dec 2026). The design is phobos-companion's `docs/session-coordination.md`, SC20 to SC38.

### Added

- **`claims run "PC heavy run" --by SESSION -- COMMAND` waits in line, runs the command and lets go however it ends**: a pass, a failure, a
  closed window, a crash or a restart. The turn goes straight to the next session. [docs/claims-line.md](docs/claims-line.md).
- **Who goes next follows from what sessions state**: `--after` a version or a session, `--lands` a version. A circle, or a wait nobody
  can meet, is said at once.
- **A setting: "When an agent's check fails"** (`claimsAfterFailure`). By default the session lets go of the PC and keeps its place for an
  hour. It is the first setting that is a choice, not a path; `settings` lists its values.
- **A guard refuses a waiting loop written by hand** for "PC heavy run", and names `claims run`: `claude-hooks/no-home-made-line.js`. Over
  60,314 past commands it stopped 300, each such a wait.

### Changed

- **`claims list` shows each line**: who has the turn, for how long of its usual time, and who waits and why. `claims mine` shows a
  session's own places, and `power-cut` the places a cut left behind.
- **`claims take` of a thing others wait in line for is refused**, so nobody steps in between. While nobody waits it works as before.
- **The guard on stopping a gate knows `claims run`**: one still waiting in line may be stopped.
- **The shared rules and the handoffs' words name `claims run`** in place of taking "PC heavy run" by hand.

## [1.364.0] - 2026-12-30

**The claims board says whether the session holding a claim is running** (slice sc-s2 of phobos-rimworld's list; the owner's go of 30 Dec
2026). The design is phobos-companion's `docs/session-coordination.md`, SC12 to SC19.

### Added

- **`claims`: a claim knows its agent session.** `claims list` says of each whether its session is running, is not running and when it was last
  seen, or cannot be told. A session that is not running may be resumed, so it is never said to have ended. Which programs, and
  where each says who it is, are rows of a table, `agent-programs.json`: Claude Code and Codex now. [docs/claims.md](docs/claims.md).
- **`claims mine`: what this session still holds.** With `--session-start`, for a hook as a session starts or resumes, it says nothing when the
  session holds nothing.

### Changed

- **A name another running session uses is refused**, so two sessions never let go of each other's claims. One session under two names is
  known as one.
- **`running` in `file_lock` tells a reused process number apart on Linux too**, as it did on Windows.

## [1.363.0] - 2026-12-30

### Changed

- **The guard on stopping a gate decides by itself and never asks the owner** (the owner, 30 Dec 2026: "some sessions hang-up on
  offering with whether a task or process should be stopped ... yet I'm asleep", and by card "Decide by itself, never ask"). In two weeks four
  such questions waited 1.9 to 59.6 hours, and three of the gates had ended meanwhile. A gate that has run for less than 45 minutes is
  let finish; one that has run longer has hung and may be stopped; one still waiting its turn for the PC may be stopped at any time.
  `claude-hooks/ask-before-stopping-a-gate.js`, which keeps its name for the owner's settings. **No guard asks any more**
  (`claude-hooks/README.md`, `rules/traps.md`).

### Fixed

- **A stopped gate no longer holds every later one up for 15 minutes.** A build's lock names its process in another form than the kit's
  other locks, and only theirs was looked up, so a lock whose gate had ended was kept for an hour. It is now broken at once, as the
  others are. Not covered: a compiler the dead gate started may run on for a moment, and a build that meets it fails saying so.
  `file_lock.py`.

## [1.362.0] - 2026-12-30

### Added

- **`game-runs`: the largest picture a game takes, and what each size holds in the graphics card's own memory** (toward slice hm-s15.2
  of phobos-rimworld, huge pictures HM78 to HM81). A kind of run may list `pictures`: the tools draw test pictures of the sizes it names, as a PNG,
  packed and unpacked, in folders of their own outside every mod; the game holds one at a time and says what it came to, and
  `game-runs pictures` shows each beside the size reckoned for it. [docs/game-runs.md](docs/game-runs.md#test-pictures-the-largest-a-game-takes-and-what-each-holds-13620).
- **`graphics_memory`: a program's graphics memory read from outside**, by Windows' own counter of each program, with nothing attached to
  it and no tool to install. It states what its own reading cost, and says why when there is no counter.

### Changed

- **A run that only measures the game holds no commit and no upload**, whatever its log says, and is due only until it has run to its end
  or when the game's build changes.

## [1.361.0] - 2026-12-30

### Added

- **`picture-budget`: the graphics memory a plan's pictures would hold, reckoned before any of them is drawn.** Give it a JSON list of
  picture files (pixels, alpha or not, facings, copies, and the cells each is drawn over) and it says what each holds packed and unpacked,
  the total, which would not stay packed, the canvas each should have, and one line to paste into the design's record. How a game packs a
  picture is a small file of its own: RimWorld's is there, and `--rule` takes one for any other game. The sums are those `rimworld-textures`
  reads real files with, moved to `dds.py` so both use one copy. It is arithmetic, and says so: nothing is read from a graphics card. For
  phobos-rimworld's huge machines (slice hm-s15.1). [docs/picture-budget.md](docs/picture-budget.md).

### Changed

- **The lone-dash guard says why `python - </dev/null` is dangerous**, and to leave out a line with no script to run: on Windows it prints
  errors for ever. For about ten minutes on 30 Dec 2026 the guard let that form through, in the belief that it did nothing; it is refused again,
  and a test holds it so. [claude-hooks/README.md](claude-hooks/README.md).
- **A trap for sessions: `git worktree add` can hang on git's file watcher**, and how to make one without it ([rules/traps.md](rules/traps.md)).
- **A trap for sessions: a gate from a shared checkout fails on another session's half-done work**, since the design-progress, changelog and Def
  steps read the whole tree and not only what you staged; gate from a clean worktree at `origin/main` with your own files alone
  ([rules/traps.md](rules/traps.md)). The owner's word of 30 Dec 2026, after it cost a session a whole run.
- **A trap for sessions: a mod's changelog takes no square brackets, not even in another mod's name** (words only; [rules/traps.md](rules/traps.md)).

## [1.360.1] - 2026-12-30

### Fixed

- **`design-progress` reads a thing a design list names twice once**, in the order written: a record, a design row, an `after`, a wait or a
  build, as `touches` always was. Two of phobos-rimworld's lists named one record several times after its records were merged, and D'thorga
  Companion's Designs page could not draw them (the owner's screen note of 30 Dec 2026). [docs/design-progress.md](docs/design-progress.md).

## [1.360.0] - 2026-12-30

### Added

- **`substance-estimate`: where each figure of a substance came from, and figures for a molecule nobody has measured.** For a chemistry mod
  whose substances carry real figures. Every figure says one of three words: measured (and cites it), estimated (by a named method and the
  library that worked it out) or authored. `check` holds a repository's substances to that, for its gate, and works every estimated figure
  out again; `list` shows each substance's words; `estimate` gives a molecule's heat of formation, entropy and heat capacity by Joback's
  method (thermo) and Benson's (pgradd), beside any published value, and how far each method misses on measured molecules like it.
  **A method answers only when its groups account for every atom**: thermo's Joback returns a confident figure for a boron cage from one
  carbon, and this refuses instead. A published value that is really Joback's estimate under another name is never shown as published.
  The chemistry libraries are installed by the person and are no part of the kit; without them `check` holds the three words, says what
  it could not work out again, and passes. For phobos-rimworld's fine chemicals works (its slice `fc-s1`); the estimator names no game.
  [docs/substance-estimate.md](docs/substance-estimate.md).

## [1.359.0] - 2026-12-30

### Added

- **`trade-stock` reads another author's traders, where the table names their mod.** `traderMods` gives a mod's ID and the trader kinds of its that
  rows may name. Installed, its traders are read with the game's, so a row is held to what they can really stock and a kind the mod dropped is
  a problem; not installed, a row naming one is taken on its word and the report says so. `--mods-folder` names where the game's downloaded mods lie.
  For phobos-rimworld's goods at the stations of Hard Burn (its slice `hb-s4`), which no row could name before. A table without the key reads as it
  did. [docs/trade-stock.md](docs/trade-stock.md#another-authors-traders).

## [1.358.0] - 2026-12-29

### Added

- **A shared rule: sessions offered together are sorted and merged in the first offer** (owner, 29 Dec 2026: "so that all future session
  propositions are done just likewise"). The small ones that read the same files or rules become one session, and the offer says which can
  run side by side, which must follow one another and what each may wait on. Six sessions offered one for each slice had to be asked about
  and offered again as four. [rules/every-session.md](rules/every-session.md), under "Sharing the machine with other sessions"; the wording
  is the agent's, for the owner to revise.

## [1.357.0] - 2026-12-29

### Added

- **`rimworld-code` reads the decompiles made by hand from a setting, `decompiledPath`** (`PHOBOS_DECOMPILED`, or the new `--decompiled`), as it
  already read the source clones from theirs. It looked only in the repository's `.local/decompiled`, so once those were moved to another drive
  "their code" in D'thorga Companion no longer found them, and said nothing. With nothing set, `.local/decompiled` is still the folder.
  phobos-rimworld declares the setting, and its `scripts/query-code.py` reads the same one.
  [docs/rimworld-code.md](docs/rimworld-code.md#where-source-is-looked-for).

## [1.356.0] - 2026-12-29

### Added

- **`test-pass report` names evidence no note can fit because it leaves out the thing's name.** A note's detail often opens with what it was seen on
  ("fuel tank: leaks"), so a row asking for `leaks` could never be shown, and nothing said so: 26 pieces of evidence in 21 rows of phobos-rimworld,
  one with 567 notes waiting. The report now gives the row, the part, the newest note it misses, how many there are, and the detail to ask for
  instead (`*: leaks`); the JSON has them under `nameless_evidence`. A row that has merely not been seen yet is not named.
  [docs/test-pass.md](docs/test-pass.md#the-repositorys-evidence-map-configtest-evidencejson).

The notes kept between runs are read once more from the log's start (`testpass_tally.WAY` 4), as the old ones do not say this.

## [1.355.0] - 2026-12-29

### Added

- **`test-pass` remembers what a save showed once newer saves have replaced it** (the owner's card of 29 Dec 2026, "Remember them"). It read the
  newest few saves only, so a "seen working" sentence or an acceptance was taken back when the save behind it was gone, though nothing had failed.
  Every note a save gives is now kept, good and bad alike, and counts with those of the saves there now. A sentence goes only for a fault, a newer
  version named in the row, or evidence written differently. [docs/test-pass.md](docs/test-pass.md#what-the-saves-showed-is-remembered).
- **`test-pass --saves N`** reads the newest N saves this once, so what older ones show is remembered too.
- **The setting `companionSavedNotesPath`** (`PHOBOS_SAVED_NOTES`): where they are kept. By default that is D'thorga Companion's folder, beside the
  verdicts, one small file a month, so `records` copies them. They are not in the kit's cache, which may be emptied.

### Changed

- **What a save check finds wrong stands after that save is gone**, until a newer version works. It went with its save before, so a fault could
  fade by itself.
- **A sentence from before anything was remembered stays though no note stands for it**, and the report names its row. A fault or a newer version
  in the row still takes it back.
- **An order rule does not judge a thing's first event after a gap between two saves**, since the one that should come before it may have been
  trimmed from the list. Two saved sources with one name are refused.

**When a repository's pin moves:** run `test-pass apply --saves 60` once, without `--apply`, while the older saves are still there: it reads and
remembers them all. Rows can gain parts and days, so look at what it says before writing. A repository's own words on when a finding goes may need
changing.

## [1.354.1] - 2026-12-29

### Fixed

- **`test-pass apply` takes nothing back when something it needs could not be read**: a save, the save checks' file or the notes file, or
  the saves under `--no-saves`. The report said so in one sentence and carried on, and `apply --apply` would then have taken five of
  phobos-rimworld's rows back and one row's acceptance, though nothing had gone wrong. No row is newly accepted then either, since its
  fault may be in what was not read. The report names the rows it holds; the JSON has `unread` and `held`. [docs/test-pass.md](docs/test-pass.md).
- **One save that cannot be read no longer loses the others' notes.** It is named, and only its own are left out.
- **Two runs can meet a new save at once.** Both made its copy and half-built index under the same names, and failed with "cannot move the
  index into place ... (os error 32)" or "table meta already exists". Now one builds it and the other waits and uses it. An index another
  program is still reading is replaced once the reading ends, within a minute.
- **`cleanup` clears an index that a stopped run left half made**, and so does the next run that indexes that save.

**When a repository's pin moves:** nothing to do. A kit from before this, such as the one inside D'thorga Companion, takes no lock, but no
longer spoils a newer kit's index.

## [1.354.0] - 2026-12-29

### Added

- **`test-pass`: a piece of evidence's `variant` takes a wildcard, as its `detail` does.** `"*Findings"` counts notes of the case "Findings" and
  of "PhobosRadio_PaperFindings". Such a wildcard was compared letter by letter before, so it matched nothing and said nothing: six of
  phobos-rimworld's rows asked for one, and one of them, already accepted, was about to be taken back though its notes were there. Upper and lower
  case still differ, and a note that names no case never fits a wildcard. [docs/test-pass.md](docs/test-pass.md).

**When a repository's pin moves:** the first report reads the whole notes file once more, and a row asking for a case with a wildcard counts notes
it left out before. Its standing can rise, so look at `test-pass apply` before writing it.

## [1.353.1] - 2026-12-29

### Fixed

- **`test-pass`: a row's versions are read from the bracket after its title, whatever bold words follow.** A title's closing `**` was taken for
  an opening one, so "(Framework 0.785.0; the owner's card ...)" was cut out as if it were a verdict, or the row's own "seen working" sentence was
  left in and read as its version. Notes were then judged by the wrong version: in phobos-rimworld, for 75 rows. A name in bold with its number
  after the marks is read too. [docs/test-pass.md](docs/test-pass.md).

**When a repository's pin moves:** the fingerprint of a row's words (`claims`) changes where such a bracket had been left out. The row's words did
not change, so the new fingerprint from `test-pass claims --rows ID` is copied into `config/test-evidence.json` in the same commit.

## [1.353.0] - 2026-12-29

### Added

- **`rimworld-save lists`: any list a mod keeps in a save, as a table, from data alone.** A repository's `config/save-lists.json` says
  where each list is saved, which of its items to keep and what each column reads, with days worked out from ticks and references shown by
  name. With no name it says which lists there are and how many each holds; `lists waits` in phobos-rimworld shows the letters that wait for
  something to come true (slice rw-s4 there). A new list is an entry in that file. [docs/rimworld-save.md](docs/rimworld-save.md#lists).

## [1.352.1] - 2026-12-29

### Fixed

- **`screen-preview`: a window that asks a thing for its picture is drawn.** The stand-in kept `graphicData` one class higher than the
  game does, so .NET found no such field on a `ThingDef` and the scene failed with "Field not found". Found on phobos-rimworld's
  Upgrades window.

## [1.352.0] - 2026-12-29

**The in-game guide gets the pictures its tables show, one for each row** (the kit's half of slice fg-s5 of phobos-rimworld's fittings
catalogue; the game draws them from D'thorga Framework 0.971.0).

### Changed

- **`guide`: a table's column of pictures alone gives each row its picture.** It was left out before, so a table of fittings came to the game
  as words only. `list` counts them, and `check` names one whose file is missing. [docs/guide.md](docs/guide.md).
- **RimWorld's guide names a mod's own texture instead of copying it.** Every other picture in a row ships with the page, as pictures did.

## [1.351.0] - 2026-12-29

### Added

- **`doc-tables`' `catalogue`: one upgrade tree may belong to several vehicles.** `holders` takes a list, so a row's last column names
  every model that shares it. phobos-rimworld's farm tractors and cultivators come in two models with one tree between them.
  [docs/doc-tables.md](docs/doc-tables.md).

## [1.350.1] - 2026-12-28

### Fixed

- **`screen-preview`: a type of the game's written blank carries the interfaces the game's own declares.** A mod that walks one of the
  game's own collections with `foreach` failed to draw with "Entry point was not found": nine of phobos-rimworld's 42 scenes, once a mod
  walked a building's cells. The same goes for one handed over as something to walk, cast, or looked for in a list. A walk over a blank
  ends at once, and a member that a mod overrides is the one reached. [docs/screen-preview.md](docs/screen-preview.md).

## [1.350.0] - 2026-12-28

**A shared rule for every game: a mod's own code lives in that mod, and a shared library takes only what two mods use today** (the owner's
answer to phobos-rimworld's card fh-shared-rule, 28 Dec 2026: "Yes, every repository").

### Added

- **A shared rule, in a file of its own: new code starts in the mod it is for.** It moves to the game's shared library when a second mod of
  ours uses it, in the change that adds that use; when in doubt, the mod. It is read before writing a mod's code, not in every session.
  [rules/libraries.md](rules/libraries.md); the "Before" table of [rules/every-session.md](rules/every-session.md) names it.
- **What another game needs for its check is written there too**: RimWorld's reads C#, so Project Zomboid's PhobosLib needs a reader of Lua
  and Ostranauts' Framework one of its C# and data files, each written when that game is next worked on.

## [1.349.0] - 2026-12-28

**A picture can no longer be refused unseen because another one was picked for the same folder.** Two sheets of different parts gave one folder
as the file they become, so the Picks page took them for one picture: picking one answered the other "none".

### Fixed

- **A pick's `slot` is one file with its ending.** `picks offer` refuses a folder and says what to give instead; `picks check`, so every gate,
  refuses one already in the file ([picks](docs/picks.md)). None of the repositories on the owner's games list held one.
- **A folder that an older tool wrote is read as no slot**, so each card stands alone and waits for its own answer.
- **A test file ended at its time limit no longer hides the count of the whole run.** On a busy PC it could print "Ran 0 tests" of its own as
  it was ended, and the gate read that line. `python-tests`.

### Added

- **A trap in the list every session reads**: a free claim does not mean a free number, as the board forgets a test row or version once it is
  committed. rules/traps.md.

## [1.348.0] - 2026-12-28

**An old answer is never shown as the answer to a new card that reuses its id.** phobos-rimworld's card yd-raid-aim showed as answered with an
option it never offered, so the owner would not have been asked; two earlier cards had done the same.

### Fixed

- **`decisions` counts an answer only for the card it was given to.** One whose option the card does not offer, or given before the card's `asked`
  day, is set aside: the card stays open, `list` says so, and its JSON has `setAside` ([decisions](docs/decisions.md#an-answer-counts-only-for-its-own-card)).
- **A worktree reads its repository's answers**, not those of a repository named after the worktree's folder, which held none.

### Added

- **`decisions check`, so every gate, refuses a card whose id was answered before**, and says to choose a new id. It and `answer` refuse an
  `asked` day that has not begun, as no answer to it would count.
- **A trap for sessions**: never reuse a decision card's id.

## [1.347.0] - 2026-12-28

**What is built in stages can be read from a save, and priced before anybody builds it** (slice sub-yd-s8 of phobos-rimworld, YD30 and YD31).

### Added

- **`rimworld-save works`** says how far each work built in stages is, the one thing it waits for, what it still takes, and what
  wears and is due a refit. Where the mods save it is a repository's own `config/works.json`.
- **`bills`**, a new command: `list` gives every work's days at the site and at the benches, and `tree` opens one down to raw goods, with
  its slowest bench.
- **A save check may count what stands around a thing**: things on its map, or cells of a terrain, and `{"each": "map"}` reads each map as
  one row ([checks](docs/checks.md#what-stands-around-it)).
- **RimWorld: a map's temporary terrain** (a flood, lava, thin ice) is read with its other layers. **Each save's index is built once more**.
- **Both cores take a game-free snapshot**, so another game needs only an adapter ([works](docs/works.md) says what).
- **A new surface, `works`**, so a program may give the save report a page of its own.
- **`game-runs`: a screen may be a thing put down for its picture alone** (`thing`, and `stage` for how many of its stages stand).

## [1.346.2] - 2026-12-28

### Fixed

- **The save check example of a caravan's camp looks where a caravan is.** It chose vehicles under a world object, which are only those left
  parked on the world map, and took the heater's switch for its burning. phobos-rimworld copied both, and its checks read no camp.
  [docs/checks.md](docs/checks.md#a-saved-series-11300).

## [1.346.1] - 2026-12-28

### Fixed

- **`mod-list check` says apart what it could not read.** Its JSON has `limits`, as `sort` and `rules` do: which mods' code could not be read
  and why, or that none could, and empty when all was read. Until now those sentences were only among `notes`, where a program keeping the
  answer could not tell them from ordinary ones; they stay there too. [docs/mod-list.md](docs/mod-list.md).

## [1.346.0] - 2026-12-28

**A catalogue shows a building upgrade as the building wears it** (slice fg-s3 of phobos-rimworld, FG6): most have no icon of their own.

### Added

- **RimWorld: the `icon` fact finds what a building shows while an upgrade is fitted**, where the upgrade names no picture itself.
- **`doc-tables`' `catalogue`: `pictures`** names a mod's picture for a thing that only its code ties together, and fails if the file goes.
- **`cuts`** cuts a small part out of a large see-through picture, so an antenna drawn on a mast's canvas is no speck at 48 pixels. `--write`
  makes it, with Pillow; the check fails when its source changes, and needs no Pillow.

### Changed

- **A group where nothing has a picture has no empty picture column**, and a tall picture is held to twice the column's width.

## [1.345.0] - 2026-12-28

**One upgrade that several vehicles offer is one row of a catalogue, naming them all** (slice fg-s2 of phobos-rimworld).

### Added

- **`doc-tables`' `catalogue`: a group with `fits`** gets a last column naming what each thing goes on, and joins those with the same name,
  picture and line into one row. `holders` says where the names come from: a list by pattern, or a fact each thing's own files hold.
- **`from`** shows only the things under some of the folders read, so a page can use a shared library's pictures without listing its things.
- **`lines`, `notes` and `leave` take patterns**, so one entry serves the same upgrade on every vehicle.

### Fixed

- **RimWorld: only an upgrade tree's nodes are read as upgrades.** Any Def with keyed `nodes` was, so a vehicle's parts bill and its systems'
  layout would have shown as upgrades with no name. A `fact-cells` table that asks for `UpgradeNode` no longer sees them either.

## [1.344.2] - 2026-12-28

### Fixed

- **`rimworld-sources` finds mods with a colon, dash or ampersand in their name.** GitHub's search answers nothing when such a mark stands
  alone or ends a word, so "Altered Carbon 2: ReSleeved" was reported as having no repository. Only the words are sent now.
- **It searches once more, wider, when nothing was confirmed.** GitHub wants every word to match, and many repositories never say
  "RimWorld". The last search leaves that word and the small ones out, and checks only repositories named like the mod.
  [docs/rimworld-sources.md](docs/rimworld-sources.md).

## [1.344.1] - 2026-12-28

### Fixed

- **A mod's assembly that could not be read is no longer taken for one with nothing in it.** While another program held a DLL, or Steam
  had it half written, `rimworld-patches who` said "No active mod patches" a method it does patch, and the mod-list sorter lost what
  the mod is built on; both were kept until the file changed. It is now asked about again every time, and named with the reason in every
  `rimworld-patches` report, `mod-list`'s `check`, `sort` and `rules`, `rimworld-readiness`, `mod-review` and `rimworld-perf`.
- **The sort says when it could not read any mod's code**, such as with no .NET SDK, instead of leaving those rules out silently.
- **A half-written file is no longer called "a native DLL"**, or read as an assembly with no name. Only a whole native file is, and that
  answer is still kept.
- **`rimworld-readiness` never shows a count it could not read as a change** the next time it runs.

## [1.344.0] - 2026-12-27

**A mod's Workshop page and its pictures can go up again on their own, with no new mod version** (the owner, by card, 27 Dec 2026:
"Teach the kit page-only uploads"). phobos-rimworld redid twelve pages on a day nine of those mods were already on Steam at their current
versions, and `show` could only say "Raise the version."

### Added

- **`steam-publish send-page MOD`** sends the description and nothing else: no files, no change note, no in-game news, so players download
  nothing. Pictures that changed stand at a tag of their own, `<Mod>-v<version>-page2` and counting up; the first tag never moves. It is the
  owner's press or console alone, like `upload`. [docs/workshop-publishing.md](docs/workshop-publishing.md#a-page-on-its-own-13440).
- **`pending`, `show` and `batch-plan` say when a page alone waits**, and what changed in it. `batch-run` sends it with the rest,
  ticked from the start (the owner's card, 27 Dec 2026).
- **Each page sent alone is recorded apart**, in the catalogue's `pageUploads`, so the news and the version Steam has stay as they were.
  `uploadedPage` keeps which page text Steam was last sent.

### Changed

- **A page whose pictures changed after its version's tag is ready to send**, no longer refused with "Raise the version". Where the mod's own
  files changed too, the page still goes and the plan says so (the owner's card). Agent's choice: when only words changed, the tag
  already there is used again.
- **`upload` refuses a candidate prepared before a newer page went up**, since it would put the older page back. Prepare it again.

## [1.343.0] - 2026-12-27

**A guide can show everything a mod offers, with its picture, from the mod's own files** (the owner, 27 Dec 2026: "the full catalogue in the
guide would be better"). For phobos-rimworld's catalogue of fittings, tunes and upgrades (slice fg-s1 there).

### Added

- **`doc-tables` has a `catalogue` kind**: every thing of the types named, in groups, each with its picture, its name and one plain line. The
  line is a sentence picked from the thing's own description, so nothing is typed twice. A new thing in no group fails the check, so
  none is ever missing. [docs/doc-tables.md](docs/doc-tables.md).
- **RimWorld's Def facts give a thing's picture** (`icon`): the file in the mods' own Textures that the Def names.

### Changed

- **The in-game guide leaves out a table's column of pictures alone**, which would have been an empty strip in the game.

## [1.342.3] - 2026-12-27

### Fixed

- **`connections` never gives a poorer answer without saying so.** When a repository's built C# assemblies could not be read, it fell back
  to the source by name, called that "nothing built was found", and left out patches, overrides and calls to properties. A single
  unreadable one was counted as read and kept as empty until it changed. Every report now names what could not be read and why (`limits`
  in its JSON), as do `rimworld-patches targets` and the editors' log, and it is tried again after a minute.
  [docs/connections.md](docs/connections.md).
- **Two builds of a C# tool no longer break each other.** Each held a lock on its own output folder, but all wrote their half-made files
  into one shared `obj` folder: 19 of 111 overlapping builds failed, and none of 125 now that each has its own. This was behind
  `tests/test_connections.py` failing now and then with `KeyError: 'calls'`.

## [1.342.2] - 2026-12-27

### Fixed

- **`screen-preview` builds from inside a game's repository**, where the kit is pinned. That repository's own build targets reached the kit's C#
  (`dotnet/`) and the stand-ins failed to build; an empty `dotnet/Directory.Build.targets` now keeps them out, for every C# tool of the kit.

## [1.342.1] - 2026-12-27

### Fixed

- **`screen-preview` no longer calls a screen changed when nothing in it did.** On some PCs Windows draws the same letters a pixel apart now
  and then (1 pixel of 92,400 on GitHub's Windows machine). A few pixels that each stand alone now count as the same picture; one
  changed digit still counts as a change.
- **A mod file on another drive is refused on every system.** On Linux, where nothing is drawn, a config naming `C:/...` was read as a folder inside
  the repository.

## [1.342.0] - 2026-12-27

**Our mods' own windows can be drawn to pictures in seconds, with the game closed** (the owner, 27 Dec 2026: "Yes, make that preview
program a proper kit tool"). It runs the very file players get, against small stand-ins for the game.

### Added

- **`screen-preview`**: a repository writes its scenes in C# (a window, a tab, what is pointed at or clicked) and `draw` makes a PNG of
  each, with a dark page of them all. It says what changed since the last drawing, keeps the picture from before beside the new one, and
  finds words with no room, words over words and words over a button. [docs/screen-preview.md](docs/screen-preview.md).
- **What the stand-ins lack writes itself**: the tool reads which of the game's members a mod names, takes their shapes from the reference
  assemblies the mod is built against, and makes each one blank. A picture's report names the blanks it came to, so a window that draws
  wrongly says why. On phobos-rimworld's two largest mods, 10 of the 15 windows that open with no arguments drew with nothing written for
  them.
- **Stand-ins for Unity and RimWorld** (`dotnet/PhobosModKit.Preview.*`), written by hand. No file of a game is read or needed.

### Changed

- **Our own built mod files may be run by this one command** ([AGENTS.md](AGENTS.md)): only those inside the repository, with their project
  beside them. Another author's file is still never run. The wording is the agent's, for the owner to revise.

## [1.341.0] - 2026-12-27

**Large files that must stay readable can take less room: `safe-copies small` has the disk itself keep the tools' indexes and the newest
save copies small. And the reports server can offer what your mods are set to, only with a flag of its own, and never a value that could
be private** (slice cg-s8.1 and slice cg-s9.1 of phobos-rimworld; the owner's cards of 23 and 27 Dec 2026).

### Added

- **`safe-copies small`** says what each place holds, the room it takes and what could be kept small, or why not. **`--apply`** does it
  and lets the daily run keep up; **`--off`** stops that. Nothing happens before the first `--apply`. `safe_copies_small.py`;
  [docs/safe-copies.md](docs/safe-copies.md#kept-small-in-place).
- **Each file system's way is a row of data**, `small-files.json`: NTFS on Windows, btrfs and bcachefs on Linux, and why not for ZFS,
  F2FS, ext4 and XFS. The Linux rows follow their documentation and have run on no Linux disk yet. `file_compression.py`.
- **`safe-copies status` gives the plain folder's `bytes` and `disk`** for each set: what the copies hold, and the room they take.
- **`mcp serve --mod-settings`** also offers `rimworld-settings`: its summary, one mod, what changed and two dates compared. `mcp setup`
  writes the line with it, and `mcp tools` and `mcp call` take it too. Without the flag nothing about it is offered.
  [docs/mcp.md](docs/mcp.md).
- **`rimworld-settings --for-ai`**: only true or false, a number, or one short plain word is shown. Any other text is hidden whatever its
  name, a name that looks like a key, a password or something private hides even a short value, and the answer counts what it
  hid. [docs/rimworld-settings.md](docs/rimworld-settings.md).
- **A report's manifest entry may name the flag it is offered with** (`offeredWith`). It still reads as not offered, so an older
  server keeps it back.

### Changed

- **`cleanup` counts the room deleting would give back**, so a file the disk keeps small counts for what it takes, with its full size
  beside it as `plain`. `cleanup.py`.
- **`safe-copies run-all` keeps large new files small** after packing, once you have started it, for ten minutes at most.

## [1.340.1] - 2026-12-27

### Fixed

- **`workshop-cards write-text` no longer writes over a section the author wrote by hand under a picture that had no text yet.**
  Past a blank line, only a heading of the card's own headline is taken as its text. It happened twice on 27 Dec 2026, on
  phobos-rimworld's page previews. `workshop_cards_text.py`; [docs/workshop-cards.md](docs/workshop-cards.md#text-and-write-text).

## [1.340.0] - 2026-12-27

**A screen note can say "may change", the editors list your notes with Start in Claude Code, and saving a Workshop page never writes
over another's change** (slice cg-s6.1 and slice cg-s6.4 of phobos-rimworld; the owner's cards of 23 Dec 2026, for D'thorga Companion's
Ask a session).

### Added

- **`screen-notes`: a note may carry a may-change mark**, naming a repository and the files it covers; `list`, `show` and `brief` say
  so, and `brief` also tells the repository the mark names. A mark with anything wrong in it counts as none.
  [docs/screen-notes.md](docs/screen-notes.md).
- **`screen-notes show` prints the text you were editing**, and says whether it was saved, where the page has an editor.
- **The editor add-ons list the open screen notes**: VS Code's **Screen notes** view, with Copy, Start in Claude Code and the picture;
  Visual Studio's Handoffs window, with Copy and Read, from that add-on's next version. The server's request is `dthorga/notes`.
  [docs/editors.md](docs/editors.md#screen-notes-13400).
- **`steam-publish page` gives the page file's `fingerprint`, and `page --write --expect FINGERPRINT` refuses a file changed since**.

### Changed

- **A shared rule**: a session may act on a note marked may change without raising it first, for the files it names only, under the
  claim `screen note ID` ([rules/every-session.md](rules/every-session.md)). The wording is the agent's, for the owner to revise.

## [1.339.0] - 2026-12-27

**A Workshop page can give every feature a painted picture with bullets under it, all from the card list** (for phobos-rimworld;
the owner, 27 Dec 2026, wanting pages as broad as another author's, "while still retaining their automatic generation style").

### Added

- **`workshop-cards`: a section or shot card takes `points`**, written as the bullets under its picture by `text`, `write-text`
  and `accept`, and held to the page by `check`. A point is words alone, or a label and a line. Points are not drawn, so changing
  them leaves the picture current. `workshop_cards_text.py`; [docs/workshop-cards.md](docs/workshop-cards.md#the-layouts).

## [1.338.0] - 2026-12-27

**Wording alone no longer keeps a test row from being accepted as seen often: it is kept as what is left for the owner** (slice
ta-s11 of phobos-rimworld; the owner's card of 27 Dec 2026, "Accept them but for their words"). On phobos-rimworld's list that took the rows
accepted as seen often from 131 to 242.

### Changed

- **A row whose only claims left to the owner are of kind `words` is accepted as seen often**, with those claims in `but_for`. A look, a sound
  or a feel still stops it. A row whose claims nobody has read is held by the word search as before. `testpass_accept.py`;
  [docs/test-pass.md](docs/test-pass.md#accepted-without-the-owners-word).
- **An accepted row with only its wording left no longer counts as waiting**, by proof or as seen often. `accepted` in the JSON counts
  them as `for_words`, and `for_a_look` no longer does.
- **The spot check draws such rows too**, since their wording waits last and nobody might otherwise ever look at one.
- **`apply` writes an accepted row's sentence again when what is left for the owner changes.**

### Fixed

- **`rimworld-update-check` says when a temporary patch's member is in neither build**, as `not-found` with `missingMembers`. A
  misspelt method had read as "unchanged".
- **A member of a type outside every namespace is now found.** It never matched, so a row naming one would read as "unchanged" after any update
  (phobos-rimworld's row 4, Visit Settlements).

## [1.337.0] - 2026-12-27

**A temporary patch whose mod name matches nothing in the archive is now reported, not passed over.** Six of phobos-rimworld's rows
named mods that had been renamed or forked. They read as "only one build kept", so they were never compared, and RimPacts' own fix
of 9 December went unseen.

### Added

- **`rimworld-update-check` has a `not-found` status**, counted in the report's lead and listed first. Each such row names the mods the
  archive has that file from (`archiveHas` in `--json`).
- **A temporary patch's row may give a `packageId`**, which then decides whose file is meant, so a renamed mod is still found.
  [docs/rimworld-update-check.md](docs/rimworld-update-check.md).

## [1.336.0] - 2026-12-24

**Earlier copies of your saves can be packed to about a twenty-fifth of their size** (slice cg-s5.1 and slice cg-s5.2 of
phobos-rimworld; the owner's card of 23 Dec 2026, "Pack each alone"). The newest copy of every file stays plain, and nothing is packed until you ask
once.

**Install backups keep each file once** (slice cg-s5.4 of phobos-rimworld; the owner's card of 23 Dec 2026, "Store each file once",
which reverses "One zip per backup" of 23 Nov 2026). Most of each backup repeats the one before.

**Performance recordings older than 14 days take less room** (slice cg-s5.3 of phobos-rimworld; the owner's card of 23 Dec 2026). They
still list, compare and answer as before.

**Older Workshop upload copies keep each file once** (slice cg-s5.6 of phobos-rimworld; the owner's card of 23 Dec 2026, "Store each
file once"). A mod's newest copy stays a plain folder for Steam.

**Every mod's saved settings, what changed in them and when, and one file put back** (slice cg-s4.2 and slice cg-s4.3 of
phobos-rimworld; the owner's cards of 23 Dec 2026).

### Added

- **`safe-copies pack`** says what packing would free; `--apply` packs, and lets the daily run keep up from then on. Never while a
  game runs, never on battery. `safe_copies_packing.py`; [docs/safe-copies.md](docs/safe-copies.md#packing-the-rules).
- **`safe-copies restore --earlier TIME`** brings back a copy set aside earlier, packed or plain.
- **`packEarlier`** in a list's set, on for every game's saves.
- **`packed.repack`** packs a packed file again, harder, and keeps the smaller one. `packed.py`.
- **`installs export`** gives a backup back as one zip.
- **`installs pack --zips`** turns the zips made before into the new form, each checked file for file first. Until then they stay, and
  go back as before.
- **`status` gives each backup's `form`**, and `space.backupsShared` and `space.zips`.
- **`cleanup` counts a packed backup as what removing it frees**, gives what it holds beside it (`plain`), and lets go of the files
  only it held.
- **The daily safe-copies run puts old recordings away**: the trace packed harder, the index packed too. Only once you have started
  its packing, never while a game runs. `perf_away.py`, `cleanup.put_away`; [docs/rimworld-perf.md](docs/rimworld-perf.md).
- **A tool's cache policy can say `putAway`**, for any game's tools. [docs/cleanup.md](docs/cleanup.md).
- **`rimworld-settings one`, `history` and `between`**: one mod's values, what changed and when, and what differs between two dates, from
  the safe copies. `settings_history.py`; [docs/rimworld-settings.md](docs/rimworld-settings.md).
- **`rimworld-settings put-back`** says what putting a file back would change; `--apply`, the owner's alone, does it. Refused while
  RimWorld runs. The file it replaces is kept and can be put back in turn. `safe_copies.put_back_file` serves any game's files.
- **HugsLib's settings file is read**, each mod in it named, and its folder joins RimWorld's safe copies as a set of its own.
- **A new setting, HugsLib's folder of mod settings** (`rimworldHugsLibPath`): beside the Config folder by default.
- **`--defaults-of` reads the defaults and labels a repository's own command gives** for its mods (`settingsDefaults` in
  `config/installs.json`). `install_checks.settings_defaults`.
- **A file left by a mod uploaded again under a new number names its likely owner now**, and files in a shape of their own are named.

### Changed

- **Pruning, sizes, `let-go` and `verify` read plain and packed copies alike**, and `verify` holds each packed one to its SHA-256.
- **A look after a power cut covers the safe copies too.** `power_cut.py`.
- **A new backup is a list of files beside a store of them**, where it was one zip. Going back, comparing, the changelog and the
  pictures read all three forms. `backup_archive.py`, `installs.py`; [docs/installs.md](docs/installs.md#backups-keep-each-file-once).
- **A backup's size is what removing it would free**: files several share count once, in the total.
- **`steam-publish prepare` puts a mod's older copies into a store** beside the staging folder, each read back and matched first. One it
  cannot keep stays a folder, and preparing carries on. `steam/publish/older.py`;
  [docs/workshop-publishing.md](docs/workshop-publishing.md).
- **`upload --candidate` and `verify` build an older copy again** when given its old folder, and refuse one that no longer matches its
  upload's receipt.
- **`rimworld-settings` answers about four times sooner**: it no longer walks every mod's folders.
- **A value that looks like a key or a password is hidden** until `--reveal` asks. `setting_secrets.py`.
- **AI programs are no longer offered `rimworld-settings`**, since a mod may save a key in its settings. A command says so with
  `offered` in its manifest. `mcp.py`.

### Fixed

- **Packing a file survives a power cut.** The packed file was not sent to the disk before the plain one was removed. It is now sent,
  read back, and the plain file checked again before it goes. This covers performance recordings too. `packed.py`.
- **Packing refuses in words** when the disk is missing or has too little room, and clears what a stopped run left half written.
- **One damaged backup no longer stops `status`**: it is listed without a version, and going back to it says what is wrong.
- **Listing recordings after a kit update no longer makes old ones look new to Clean up**: each summary made again had moved the
  recording's date.

## [1.335.0] - 2026-12-24

**The mod list shows every copy of a mod, and which one the game loads** (slice cg-s2.1 of phobos-rimworld; the owner's go of 23 Dec
2026). Before, a second copy was dropped without a word.

### Added

- **`mod-list mods` gives each mod its `copies`, its `links` and the other mods of its Workshop item.** The row is the copy the game
  loads. `mod_list_cli.py`; [docs/mod-list.md](docs/mod-list.md).
- **`mod-list check` names mods with more than one copy** (`copies`): a note where the list says which it means, else a warning.
  `mod_list.py`.
- **Workshop numbers beside names**: in a sort's moves, in what loading a saved list would change, and in search, where `id:` takes a
  whole number.
- **The kit's own gate runs code guards**, with one: which copy of a RimWorld mod a list means is told in one place, where two were.
  `config/code-guards.json`, `games/rimworld/loading.py`.

### Changed

- **The memory of mods seen and the review's baseline keep each copy**, in fields added to the same format, so nothing kept is lost.

### Fixed

- **Unsubscribing no longer switches a mod off when your own copy is the one that loads.** `mod_list_cli.py`.
- **A mod review no longer reads two copies as an update**, nor a Workshop update as one to your own copy. `mod_review.py`.
- **A Project Zomboid item with several mods names them all**, where it named the first.
- **The gate no longer fails when both of its Pythons build the same test project at once**: it waits and builds again for the second of
  .NET's two messages too. `tests/test_connections.py`.

## [1.334.0] - 2026-12-24

**The owner's spot check on accepted test rows: three a week, and what a no does** (phobos-rimworld's slice ta-s5, row TA7 of its
`docs/development/accepting-tests.md`; the owner's go of 24 Dec 2026).

### Added

- **`test-pass report --json` gives this week's rows to look at** (`spot_check`), drawn at random from the rows accepted, seen often
  first. The same rows come up all week, and nothing is kept. `testpass_spot.py`; [docs/test-pass.md](docs/test-pass.md#the-owners-spot-check).
- **A no in the spot check takes back every row accepted on the same note**, until a version first seen after it shows them working.
- **The weaker way stops when the spot check goes badly**: at 3 no among the last 12 answers on rows seen often, no more rows are accepted
  that way until the owner was asked. The report says so, and `spotCheck` in the evidence map holds the numbers.
- **Each row's `standing` names every claim only the owner can settle** (`owner`), accepted or not, so a program can gather the looks.
- **`design-progress` counts accepted rows beside "seen in play"** (`seen.accepted`), never in it.
- **A row can be closed**: `**Closed: ...**` in its last cell, for one whose feature is gone or that another row covers. It leaves the lists,
  and is never counted as passed or accepted. `testpass.py`; [docs/test-pass.md](docs/test-pass.md).

## [1.333.0] - 2026-12-24

**A power cut can no longer empty the claims board without a word** (24 Dec 2026: a cut left it its right size and full of random
bytes, `claims list` said "nothing held", and the next claim taken would have written over 76).

### Added

- **The board as it was before its last change stays beside it**, as `claims.json.last-good`. When the board is damaged or gone, the
  next `take` or `release` sets the damaged file aside, puts that copy back and says so; with no copy, both refuse and leave the file
  alone. `claims.py`; [docs/claims.md](docs/claims.md).
- **`power-cut` and `zeroed check` call a text file full of random bytes damaged**, and name the claims board, whatever its fault,
  with its own way back. `power_cut.py`; [docs/power-cut.md](docs/power-cut.md).

### Fixed

- **`claims list` says when the board cannot be read, and never calls it empty**: it shows the last good copy's claims and their time,
  changing nothing, or exits 3 when there is no copy.
- **Each change to the board is on the disk before it takes the old board's place**, through the kit's own `files.atomic_write`.
- **`design-progress plan` stops, saying why, when the board cannot be read**, rather than planning as if nothing were held.

## [1.329.0] - 2026-12-24

**Surfaces that repeat, drawn by a script and seamless because they are built that way** (slice pt-s1 and slice pt-s2.1 of
phobos-rimworld's drawn patterns, PT1 to PT3 and PT7; the owner's idea of 19 Dec 2026, their card "The mix" of 20 Dec 2026 and their
go of 24 Dec 2026). For every game's floors, decks and mats.

### Added

- **`patterns` draws a floor, deck plate or matting from a few lines**: ribs (`stripes`), boards (`planks`) or steel `tread` plate,
  with its spacing, colours and a seed. Nothing is trimmed or blended afterwards: what crosses one edge comes in at the other, and
  a spacing that does not fit is refused with the nearest that do. `patterns.py`; [docs/patterns.md](docs/patterns.md).
- **A drawn pattern can take its colours and grain from a painted picture.** `from` names it; a colour given as a number is its tone so
  far up from the darkest, 0 to 100, and `grain` lays patches of its boards or ribs along the drawn ones, chosen by the seed. The
  spacing stays the description's, so the tile still meets itself.
- **`patterns.draw` and `patterns.laid` are stable names** for a repository's own art scripts. [docs/library-api.md](docs/library-api.md).
- **`patterns seams` says whether any picture meets itself at its edges**, whoever made it, and in which direction it does not.

## [1.327.0] - 2026-12-24

**A recording says what each kind of machine costs** (slice ms-s6 of phobos-rimworld's one systems model, MS15). Every building machine runs
the same method, so the sampler could never tell a chipper from a generator hall. D'thorga Framework 0.898.0 now times its own named
sections while a recording listens, and this reads them.

### Added

- **`rimworld-perf sections` gives a cost line for each of our timed sections**: a tick, a call, how many things it ran for and a tick for
  one, every section, with `--budget` marking what is over a limit. Nothing is switched on in the game first.
  [docs/rimworld-perf.md](docs/rimworld-perf.md).
- **A recording's report has the same table**, "What our timed sections cost".
- **The timing's own cost is said on a line of its own**, never inside a mod's figures' names.
- **The arithmetic names no game** (`section_costs.py`): a next game's meter publishes the three counters and names them in a data file.

## [1.322.0] - 2026-12-24

**The gate says why a Rust test failed, not only which one** (a test in D'thorga Companion failed now and then on GitHub, where the
full output is lost with the machine, so nobody could see at which line).

### Added

- **A failed Rust test's line in the gate's report carries where it panicked and what it said**, both sides of an assertion included,
  or the error the test returned. The first panic is shown, as later ones mostly follow from it; past 600 characters it is cut.
  `gate/parsers.py`; [docs/gate.md](docs/gate.md).

## [1.321.0] - 2026-12-24

**A hung git file watcher can no longer hold a gate** (found in a phobos-rimworld gate that stood still for 20 minutes on 24 Dec
2026, after at least three test runs on 23 and 24 Dec that never ended).

### Added

- **`python-tests` ends a test file that hangs, and fails it by name**, after 600 seconds; `--file-timeout` changes the limit, and 0
  means none. The other files' results stand. `python_tests.py`; [docs/python-tests.md](docs/python-tests.md).
- **A line in the list of traps** for a gate that uses no processor time while it waits on `git add -A` in a Temp folder.
  `rules/traps.md`.

### Fixed

- **Git's file watcher is off in every gate step and every test file.** With `core.fsmonitor` on for the whole PC, each repository a
  test made started a watcher; now and then one hung, and the test's git waited on it for ever. It is switched off through git's own
  environment variables, after any settings already there. `child_runs.py`, `gate/runner.py`, `python_tests.py`.
- **A gate step's time limit ends everything the step started.** It ended only the step's own program, then waited for whatever that
  had started: with a 2 second limit and a 12 second grandchild, it came back after 12 seconds. `child_runs.py`.

## [1.320.0] - 2026-12-24

**The licence texts that must travel with a program** (the owner's screen note of 24 Dec 2026 on D'thorga Companion's About page:
"Where did all the third-party tool mentions go? Isn't this a bit of a liability issue?"). For every repository that ships a program.

### Added

- **`licence-texts` gathers the licence text of everything a program carries**, from its lock files (Rust and npm), its restored
  NuGet packages and its Python wheels, and writes one page for people and one file for a program. `check` is a gate step: it fails,
  by name, for a package with no text. `licence_texts.py`; [docs/licence-texts.md](docs/licence-texts.md).

### Fixed

- **A game's package and the ready-built tools carry their licence texts.** RimWorld's package held third-party assemblies with a
  list of names and licences and none of the texts. `programs bundle` now keeps each tool's texts beside it and refuses to finish
  without them, and the package's `THIRD_PARTY_NOTICES.md` holds those of its own tools, so every Companion since 0.137.0 still
  takes it. `programs.py`, `game_tools.py`.
- **The Visual Studio add-on carries the texts of Microsoft's assemblies inside it**, as the VS Code add-on already did for its
  packages; that one now refuses to build where a package has none. `lsp/runtime.py`, `editors/vscode/build.py`.

## [1.319.0] - 2026-12-24

### Added

- **A shared rule: gates, checks, builds and tests run without asking, even while the owner is in a game** (owner, 24 Dec 2026: "I
  would prefer them to be back to being automatic"; "Yes, add it to the shared rules"). One heavy run at a time, under the claim
  "PC heavy run", at normal speed; generating pictures or sound still waits for a "go". Sessions had begun to ask before each
  gate, reading a note about long jobs during play as covering it. The wording is the agent's, for the owner to revise. In
  `rules/every-session.md`.

## [1.318.0] - 2026-12-23

**A run of the kit begun before it is asked, for programs that ask it often** (the owner's go, 23 Dec 2026; slice sp-s5.1 of
phobos-rimworld, rows SP20 and SP25 of its docs/development/companion-speed.md).

### Added

- **`python -m phobos_modkit --ready` waits for its words, answers once and ends.** It reads what almost every report uses, then
  waits for one line, a JSON list of an ordinary run's words; the answer and the exit code are the ordinary run's. Its input ending
  first ends it. `ready.py`; [docs/architecture.md](docs/architecture.md#the-command-model). `claims list` took 0.02 s that way
  against 0.13 s, and `settings list` 0.16 s against 0.39 s, with the installed Python on the owner's PC on one day.
- **A program can keep the kit's compiled files in a folder of its own**, with `-X pycache_prefix=FOLDER`, while
  PYTHONDONTWRITEBYTECODE still keeps what the kit starts from writing any. `cleanup` lists D'thorga Companion's once a version has not
  used them for a while.

### Changed

- **This repository's own pages have word budgets, held by its gate.** The README and each page of docs have a number in
  config/doc-budget.json, their size on 23 Dec 2026 plus a quarter and never under 600; the gate's new doc budget step fails a
  commit that takes a page over it. Generated option tables are not counted. No tool changes.

## [1.317.1] - 2026-12-23

### Fixed

- **`doc-budget` counted a table's bars as words**, so turning a paragraph into a table cost a page room. A token with
  no letter or digit in it is no longer counted.

## [1.317.0] - 2026-12-23

**A word budget for each documentation page** (the owner's choice by card, 23 Dec 2026: "Budget in the gate", after a guide tidied
on 5 Dec had doubled in eighteen days).

### Added

- **`doc-budget`: a page over its word budget fails a repository's gate.** It counts only what a person wrote, and a budget is
  raised by hand in `config/doc-budget.json`, so the raise shows in its commit. [docs/doc-budget.md](docs/doc-budget.md).

## [1.316.0] - 2026-12-23

**A shared rule for every game and tool: a screen reads clearly** (the owner's yes by card `lc-read-shared-rule`, 23 Dec 2026: "Yes,
for every game"; the checklist of phobos-rimworld's `docs/development/launch-control.md`). The trap and the test fix below were
committed earlier the same day and are released with it.

### Added

- **A screen reads clearly**: seven lines every screen is held to, read before designing or changing one, and D'thorga Companion's
  pages are held to them too. The wording is the agent's, for the owner to revise. [rules/designs.md](rules/designs.md#a-screen-reads-clearly);
  the "Before" table of [rules/every-session.md](rules/every-session.md) now names screens.
- **A trap in the list every session reads**: two checkouts of one Rust repository share a build folder, and Cargo takes the newer build
  for both. rules/traps.md.

### Fixed

- **A test of the short list could hang the gate** (23 minutes on 23 Dec 2026): its throwaway repository left Git's file watcher on.
  tests/test_testpass_steady.py.

## [1.315.0] - 2026-12-23

**A test row can leave the waiting list without the owner's word: accepted by proof, or, weaker, as seen often. A later fault takes
it back** (phobos-rimworld's slice ta-s1, slice ta-s2.1 and slice ta-s2.2, rows TA1 to TA4, TA7 and TA9 of its `docs/development/accepting-tests.md`).
Accepted is never tested or passed. The rule and the tool that needs it are in one commit.

### Changed

- **The shared rule on testing has the owner's new words** (their yes, 23 Dec 2026), in
  [rules/every-session.md](rules/every-session.md): only their word makes a thing tested or passed, and a test list may accept a row
  without it, always saying on what. How a thing looks, sounds, reads or feels is only ever theirs. Every guide that repeated the old
  rule now says the same.
- **`test-pass report` counts accepted rows apart**, and no longer among those waiting. `apply` writes an accepted row's sentence into
  the test list, and takes it out when the row is no longer accepted. `brief` leaves accepted rows out.
- **A row that asks for a look, a sound or wording is never accepted for being seen often.** Until a session has read what the row
  claims, a word search decides.
- **Two versions of the kit in use at once no longer throw out each other's tallies** of the game's log: each way of working them out
  keeps its own file, so switching between them reads nothing again.

### Added

- **Claims**: a row's parts can each say how they are settled (a figure, a result, a save check, no error, or the owner alone), agreed
  by a second reader. `test-pass claims` prints the fingerprints that tie them to the row's words
  ([docs/test-pass.md](docs/test-pass.md#accepted-without-the-owners-word)).
- **`must`**: a figure that has to hold every time, where `expect` only picks which notes count. A miss is a fault.
- **What takes a row back**: a `must` missed, a note that says it failed, an order rule broken, a save check's fault, or an error of the
  mod's own through the row's code. Only a newer version can prove the row again. `brief --taken-back` lists those rows, for a
  session's start.
- **The owner takes a row back** with the word `taken-back`, and it then waits for them.
- **A check for new rows** (`claimsFrom` in the evidence map): from that number on, a row comes with its claims.

## [1.314.0] - 2026-12-23

**The Mods page, the code map and Code health answer sooner while work is going on**: each now reads only the files that changed since
it last looked (phobos-rimworld's slice sp-s3.2, slice sp-s3.3 and slice sp-s3.4, rows SP15 to SP17 of its
`docs/development/companion-speed.md`). Every answer is as it was, word for word. Times are the owner's PC, on phobos-rimworld.

### Changed

- **How the code connects is read from the C# files and assemblies that changed.** The Tests page's list of where the code notes each
  row takes 10 seconds after an edit, where it took 16; the code map, Changes and the editors read the same graph
  ([docs/connections.md](docs/connections.md)).
- **`code guards` takes under a second, where it took 18**: it goes through the folders once for all the guards, and reads only files
  that changed ([docs/code-guards.md](docs/code-guards.md)).

### Added

- **A repository can name the files its settings command reads** (`settingsInputs` in its `config/installs.json`), so `installs status`
  asks it again only when one of those changes. A look at the Mods page takes 5 seconds, where it took 17, after a commit that touched
  none of them ([docs/installs.md](docs/installs.md)). A repository that names none keeps the old rule.
- **`code guards --fresh`** reads every file again, whatever is kept, and so does every tool of the kit in a gate run `--fresh`.

## [1.313.0] - 2026-12-23

**The Tests page's reading takes seconds, however large the game's log of features seen working has grown** (phobos-rimworld's slice
sp-s3.1, row SP14 of its `docs/development/companion-speed.md`).

### Changed

- **`test-pass` reads only the notes written since its last look.** On the owner's log, 256 MB and a million notes, a report took 41
  seconds and now takes 5; the first run after this update reads it all once, in about 20. The answer is the same, word for word
  ([docs/test-pass.md](docs/test-pass.md#what-is-kept-between-runs)).

### Added

- **`--fresh`** on `report`, `apply` and `brief` reads the whole log again, whatever is kept.
- **For programs that judge the notes**: each part of a row says when, and on which version, a note last missed the figures the row
  expects, and a broken order rule names the version it was broken on.

## [1.312.1] - 2026-12-23

**RimWorld log triage says when the game's log was turned back on after its message limit**, instead of calling everything after
the limit missing.

### Fixed

- **`rimworld-log` claims missing messages only where the log stayed off.** Where the game says its logging is on again, a new
  notice, `logging-resumed`, gives the gap (18 ms in the log that showed the fault) and says only that is missing. A later stop with no
  such line is still reported as before ([docs/rimworld-log.md](docs/rimworld-log.md)).
- **`rimworld-perf watch` marks such a stop as turned back on**, not as the game going silent.

## [1.312.0] - 2026-12-22

**A slice built wholly in another repository is handed to a session there** (phobos-rimworld's slice ho-s7, row HO10 of its
`docs/development/design-handoffs.md`; the owner's go of 22 Dec 2026).

### Added

- **`design-progress handoff` names the repository a slice is built in.** Where every path in its `touches` lies in one other
  repository, the prompt is for a session there, with that repository's rules to read, version to claim, changelog, gate and
  release rule. Marking the slice built in its list follows as a second, small commit, with the list's own repository's gate.
  Before, it was handed to the list's repository and told to run the wrong gate
  ([docs/design-progress.md](docs/design-progress.md#a-slice-built-wholly-in-another-repository-ho10)).
- **A piece built wholly elsewhere is handed off alone** when asked for by its ID, where its slice is spread over repositories.
- **The handoff queue files it under that repository**, so a session starting there is told of it and the editors list it there.
  A queued handoff's new `listRepository` says where its list is, so Open the record still finds the rows. Handoffs saved before
  are read as they were.

### Unchanged

- A slice with paths in more than one repository, one with no `touches`, and a planning handoff stay with the list's repository. A
  repository that is not on this PC is said, never refused.

## [1.311.0] - 2026-12-22

**A place for the timings of D'thorga Companion's own pages, and Clean up lists them** (phobos-rimworld's slice sp-s1.2, the kit's
part).

### Added

- **A setting, `companionSpeedPath` ("Timings of the Companion's own pages")**: the folder the Companion keeps them in, inside one
  named companion-speed. It starts as the tools' cache (`modkitCachePath`), so nothing needs choosing where that is on a roomy disk.
- **`cleanup` lists the timings of a Companion version not used for 14 days**, wherever that setting puts them, and says that what
  they came to is kept. A cache policy may name such a `setting` ([docs/cleanup.md](docs/cleanup.md#a-tools-cache-policy)).

## [1.310.1] - 2026-12-22

**The Mods page no longer sits for minutes at a full bar** (the owner's screen note 20261222-173410, "This page is repeatedly
stalling again when it shouldn't be").

### Fixed

- **`installs status` reads settings changes only for mods an install would change.** An uncommitted edit anywhere under
  `sharedSources` had counted every mod as out of step, so while any session was editing code, the repository's `settingsChanges`
  command ran again for every installed commit: eight on phobos-rimworld, about 18 seconds each
  ([docs/installs.md](docs/installs.md#what-else-status-compares)).
- **The bar moves while they are read, and names the mods.** It had shown its last step, "13 of 13", for all of them.

## [1.310.0] - 2026-12-22

**A slice can be seen in play by another repository's test rows** (phobos-rimworld's slice dp-s6, the kit's part; the owner's card
sp-seen-on-screen, 22 Dec 2026: "Companion gets its own test list").

### Added

- **`tests` in a design list takes `{"repository": ..., "row": ...}`**, a row in another repository's test list, beside a row's
  number in its own. The repository is found as a built entry's is, and its verdicts are the Companion's file named after it. One
  not on this PC, or with no test list, is noted by `design-progress check`, never refused; `list` gives those rows under
  `seen.unread` ([docs/design-progress.md](docs/design-progress.md#seen-in-play)).

## [1.309.0] - 2026-12-22

**One stuck reading must never freeze every page: the tool kit's part** (the owner, 22 Dec 2026: "Can we defend against this sort of
thing in the future?").

### Added

- **A run that waits for another says so, and names it.** While it waits for a lock (the shared index files, the kit's C# tools, a
  repository's builds), its progress lines give the process it waits for every three seconds, then say the wait is over. D'thorga
  Companion can then tell a reading that waits from one that is stuck ([docs/manifest.md](docs/manifest.md#progress)).
- **Odd but valid C# is read under a time limit in the gate** (`fixtures/dotnet/OddFixture`, `tests/test_odd_csharp.py`): generic
  namesakes, types built on themselves, nested namesakes, awkward strings. A reader that goes round for ever fails the gate, named.

### Checked

- **Every other walk up a parent chain in the kit**, Python and C#, for the fault 1.308.1 mended: each already looks at a name once,
  stops at a set depth, or climbs a tree that cannot loop. None needed changing.

## [1.308.1] - 2026-12-22

### Fixed

- **Reading a repository's connections no longer goes on for ever when a generic class is built on a plain one of the same name**
  (`Net<T> : Net`; the owner's screen notes 20261222-142949 and 20261222-144759, D'thorga Companion's Make-up and Mods pages
  stalled). The reader knows a type by its name without its type parameters, so such a class looked like its own base, and the walk
  up the bases never ended. It held the lock on the shared file meanwhile, so every reading that needed it waited too.

## [1.308.0] - 2026-12-22

### Added

- **The licence an author states outside GitHub's own label** (the owner's task, 22 Dec 2026: phobos-rimworld's page said "none stated"
  for Combat Extended, whose README names CC BY-NC-SA 4.0). Where GitHub names none, `rimworld-sources` now reads the repository's
  licence files and READMEs, the mod's own folder and its Workshop page, and keeps what was found, where, and the author's words in the
  row's `licence_read`. A licence is named only when the words say it of the whole mod; anything else is marked to be read, and "none
  found" is said only when every place was read. [docs/rimworld-sources.md](docs/rimworld-sources.md#the-licence-where-github-names-none).
- **A hand-written `licence` in a register row's `notes`**, which wins over what the tool found.

### Changed

- **doc-tables' `third-party-sources` table shows the licence and where it was found**, for mods with no public source too. "None
  stated" and "its own: read it" are gone.

## [1.307.0] - 2026-12-22

The handoff queue in Visual Studio (phobos-rimworld's slice ho-s6.2, which finishes ho-s6).

### Added

- **A D'thorga: Handoffs window in D'thorga Editor Link for Visual Studio** (add-on 0.3.0), from the D'thorga toolbar, Extensions,
  D'thorga, or View, Other Windows: each handoff with Copy, Read the prompt, Open the record at its rows and Mark taken.
  [docs/editors.md](docs/editors.md#handoffs-13060).

### Changed

- **The Visual Studio add-on asks the server nothing until the server has been told it is ready**, and its windows can ask again at
  that moment.

## [1.306.0] - 2026-12-22

The handoff queue in VS Code (phobos-rimworld's slice ho-s6.1; the owner's go, 22 Dec 2026: "Go ahead with ho-s6 as a new session").

### Added

- **A Handoffs view in D'thorga Editor Link for VS Code**: the handoffs saved from D'thorga Companion's Designs page, newest first,
  each with Copy, Start in Claude Code (a new panel, the prompt filled in and not sent), Open the record at its rows and Mark taken.
  It follows the queue's folder by itself. [docs/editors.md](docs/editors.md#handoffs-13060).
- **Three requests in the language server** for any editor: `dthorga/handoffs`, `dthorga/takeHandoff` and `dthorga/handoffRecord`,
  over `design_queue.listed`, `to_give` and `record_places`.

## [1.305.0] - 2026-12-22

### Added

- **One table of the other authors' mods ours tie into, and where each one's source is** (the owner, 22 Dec 2026: "compiling a
  document not only on the third-party things we depend upon the most, but additionally on where they keep their public source
  code"). doc-tables' new kind `third-party-sources`: the most used first, with the source, licence, last update, where to report a
  fault, and guides and notes. It fails for a tied mod the source register does not name. `third_party_table.py`;
  docs/doc-tables.md.
- **rimworld-sources looks up tied mods that are switched off too** (`--installed`), and records those not installed as that.
- **It checks the known authors' other repositories** for a mod still without a source, by name and then by package ID
  (`github.Client.repositories`). Two authors held most of the sources phobos-rimworld's search had missed.
- **It tells a repository of documents from one of source**, counts the C# files a mod ships in its own folder, and keeps each
  mod's last Workshop update and whether its repository takes issues.
- **A register row's `notes` are written by hand and kept**: `source`, `guide`, `report` and `note`.

### Changed

- **Mods never looked up go first**, so a run GitHub's hourly limit ends has done the most useful part, and `--write` leaves a row
  saying so for each it did not reach.

## [1.304.0] - 2026-12-22

### Added

- **A shared rule: a tool that measures a game states its own cost, and its report shows that cost apart** (the owner, 22 Dec 2026,
  by card: "Yes, a shared rule"). `rules/measuring.md`, read before building or changing a meter, a timer, a profiler's hook or a
  watch. It came from phobos-rimworld, where D'thorga Framework's per-map meter cost about 2 ms a tick of every recording for six
  days and was counted as our mods' own. The rule also has a tool list everything that switches it on, and choose a sampling figure
  that reaches every thing in turn. A repository reads it when its pin next moves.

## [1.303.0] - 2026-12-22

### Fixed

- **A version whose upload Steam refused can be sent again** (the owner's request, 22 Dec 2026). phobos-rimworld's Farming 0.22.0
  failed at every batch since 20 Dec: Steam answered the first upload with result 2, after its pictures' tag was already pushed.
  Each later try was then refused because "the tag already marks commit 1b4a49c75c86, and a tag is never moved", though nothing
  in Farming had changed since. A tag already made for the version is now kept when every picture the page names is the same at
  its commit as now. The tag still never moves, and a changed picture still needs a new version, the refusal naming the picture.
  The manifest's new `imageCommit` says which commit the tag stands at. `steam/publish/image_tags.py`;
  docs/workshop-publishing.md.

## [1.302.0] - 2026-12-22

### Added

- **A pick may choose several tries, ranked** (the owner, 22 Dec 2026, of D'thorga Companion's Picks page: "I am sometimes left
  desiring the ability to choose multiple things", then "Maybe give the ability to rank those multiple choices, too?"). `picks
  answer` takes `--pick` more than once, best first, and `--use`, which records what the owner meant, their choice each time:
  `top`, the first ships and the rest are runners-up that steer the next tries, or `all`, every one ships, as variants, in that
  order. The answer keeps the top try as `pick`, so a tool that reads one pick reads the right one, and adds `ranked` and `use`;
  `list` gives every answer both, an answer of one as `[pick]`. "none" is never ranked beside a try, and a try is ranked once. A
  pick whose variants all ship is never settled by itself, since more than the file in use ships. docs/picks.md.

## [1.301.0] - 2026-12-22

### Fixed

- **An upload's own record now gets past the commit guard** (the owner's request and choice, 22 Dec 2026). `commitRecords` (1.257.0)
  had never once worked in phobos-rimworld. The batch logs of 15 to 22 Dec 2026 show the guard refused every record ("Staged files
  no passing run saw like this"), because an upload writes its record after the gate last ran. Each later run then found that
  refused record still uncommitted and committed nothing, so sessions committed them all by hand. The guard now lets a commit
  through when its one file is the Workshop catalogue and the change is upload records and nothing else: a version sent, its
  date and visibility, a new item's number, history only added to, and the text exactly as the uploader writes it. Any other
  change still needs a full gate run. `steam/publish/record_shape.py`, `gate.cli.upload_records`; docs/gate.md,
  docs/workshop-publishing.md.
- **An earlier record left uncommitted goes in with the next upload's**, its message naming it, where it had stopped every later
  commit. When the guard refuses the catalogue together with other files (a new item's files, release notes), the catalogue is
  committed alone and the rest are named.
- **Every line saying a record was not committed or pushed starts "Warning:"**, so D'thorga Companion marks it among a run's lines.
  Before, it sat unmarked inside the folded lines, which is how eight refusals went unseen.

## [1.300.0] - 2026-12-22

### Changed

- **rimworld-update-check keeps the newest builds before it compares them** (owner, 22 Dec 2026). That day it said every temporary
  patch stays while nine tied mods had new builds the archive had not kept, so none of them had been compared. It now takes the
  archive's snapshot first and says how many files it kept; when it can't, it says in bold that an update may be missing.
  `--no-keep` leaves the archive as it is. The report and `rimworld-archive snapshot` share one function, `keep_builds`.
  docs/rimworld-update-check.md.

### Fixed

- **Two updates inside one window are both counted**: the newest build is compared with the last one kept before the window (or,
  for a temporary patch, a later build already read), where only the last two builds were compared and an earlier update's change
  could go unseen. "Last kept" no longer says UTC twice.

## [1.299.0] - 2026-12-20

### Added

- **Five more guards for agent sessions, for the other traps that repeat** (owner, 20 Dec 2026: "Add guards for the other
  repeated traps too"), each chosen and narrowed by replaying the owner's past tool calls (53,548 commands, 52,981 file paths).
  The shared-checkout guard now also refuses `git stash` (18 past cases), `reset --hard`, `clean -f`, and `git add -A`, `.`, `-u`
  or `commit -a` (95), each with its own way round; temporary folders count as a session's own tree, beside K: and worktrees. A
  history guard refuses a force-push, moving or deleting a pushed tag (16 past cases) and `--no-verify`. Stopping a background
  task that is a gate now asks the owner first (13 past cases left a stale build lock), reading the session's transcript for the
  task's command. A path guard refuses shell-escaped spaces (64) and near-miss folder names (79 "Google Guide") in the file tools
  and names the right path; short names, such as sibling worktrees, are left alone. And after a session saves a
  `config/decisions.json`, the kit's own decisions reader checks it and the session hears at once if the file would be refused.
  claude-hooks/, tests/test_claude_hooks.py, rules/traps.md.

### Changed

- **The shell guards run in one process**, `claude-hooks/shell-guards.js`, so a command waits for one start of Node.js (about
  100 ms) rather than one per guard; each guard file still runs alone for its tests. The shared helper is now
  `claude-hooks/lib/guard.js`, as it holds the guards' plumbing as well as setting aside quoted text.

## [1.298.0] - 2026-12-20

### Added

- **Claude hooks: the owner's guards for agent sessions, kept here** (owner, 20 Dec 2026: "Put the hooks folder in a git
  repository"). Three Claude Code hooks, moved from the owner's own settings folder, that refuse a command before it runs: Python
  with a lone dash as its script (since 4 Dec 2026); a git commit, push or tag chained after a pipe that hides a command doing real
  work, such as `gate | tail && git commit`; and `git checkout` or `git restore` of files in a shared checkout, which throws away
  other sessions' changes (K: and worktrees let through). The last two were narrowed by running them over the owner's 53,548 past
  commands, until every refusal was a real case. One helper, `lib/bare.js`, sets aside quoted text, commit messages and heredocs
  for all three, and a fault in any guard lets the command run. The owner's settings run them from this checkout.
  `tests/test_claude_hooks.py` runs their case list and each guard as a session runs it. The traps list names the three.
  claude-hooks/, tests/test_claude_hooks.py, rules/traps.md, README.md.

## [1.297.0] - 2026-12-20

### Added

- **timing: a cost line for each section a game's own dev-mode timing measured.** `timing read --log PATH` (or `--game-log
  rimworld`, for Player.log) reads the newest timing block a mod wrote to its log, and shows each section's ms a tick, µs a call
  and, where the block counts them, the cost of one thing; `--budget` marks what is over a limit, `--all` shows every block. For
  phobos-rimworld's slice ms-s6 (a cost line for each kind of machine). It reads only; nothing attaches to the game. A next game adds
  a row to `games.LOG_GAMES`. docs/timing.md.

## [1.296.0] - 2026-12-20

### Added

- **Traps: one list of the mistakes sessions keep repeating, with the way round each** (owner, 20 Dec 2026: "write down all of
  these issues somewhere to prevent repeats of them all of the time"). Gathered from the owner's 1,794 past transcripts (440
  refusals of Python with a lone dash, 385 writes before a read, 571 batches cancelled by one failed call, about 350 reads of a
  wrong or mangled path, about 360 files too large to read whole, 109 suggested sessions over 1,500 characters) and from lessons
  one repository's memory held alone (a commit chained on a pipe, a checked-out shared file, a stopped gate's lock, decision ids
  with dots). A start-up hook in the owner's own settings prints it into every session from the kit's checkout, so a new line
  reaches every repository at its next start or resume with no pin to move; `every-session.md` points at it for anywhere else,
  and says to add a line when a repeat is refused. rules/traps.md, rules/README.md, rules/every-session.md.

## [1.295.1] - 2026-12-20

### Fixed

- **1.295.0's entries name their piece with the word "slice"**, as phobos-rimworld's design-progress gate reads it, where they had
  said "piece ho-s4.1", so its list can mark the piece built at 1.295.0. Only the changelog's words changed.

## [1.295.0] - 2026-12-20

### Added

- **The handoff queue: `design-progress queue-add`, `queue-list`, `queue-take` and `queue-brief`** (phobos-rimworld's slice
  ho-s4.1, row HO7; the owner's card ho-delivery, "Copy and a queue", and their go of 20 Dec 2026). `queue-add ID` runs the slice's
  handoff through the same reader and saves its prompt, mode (build or plan, with a warning's waits under `stops`) and
  when, one file per handoff in D'thorga Companion's own `handoffs` folder, so a handoff waits for a session even while none is
  open; it refuses a built slice, and a slice already queued and not taken. `queue-take ID --by NAME` marks one taken, by its id
  or its slice's ID, saying who and when, and prints its prompt; a second taker is refused unless `--force`. `queue-list` gives
  the untaken ones newest first (`--all`: the taken too), and `queue-brief --root DIR --session-start` lists them for a session's
  start, reading the folder as `screen-notes brief --session-start` does, and says nothing when none waits. Nothing is ever
  deleted. design_queue.py, design_progress.py, docs/design-progress.md, tests/test_design_queue.py.
- **The handoff queue's file format, written down first** (phobos-rimworld's slice ho-s4.1, row HO7; the owner's go of
  20 Dec 2026), so D'thorga Companion's half (piece ho-s4.2) can be built beside it: one file per saved handoff in the Companion's
  own `handoffs` folder (slice, mode, prompt, when queued, who took it and when), and the four reports that will read and write it.
  docs/design-progress.md, "The handoff queue".

### Changed

- **`design-progress plan` says the same-mod clash once per mod** (asked for with phobos-rimworld's slice ho-s4, 20 Dec 2026). The
  soft clash of two slices raising one mod was written on nearly every row (19 slices raise D'thorga Framework on phobos-rimworld),
  burying the hard ones; a section after the waves now names each mod two or more slices raise, with those slices by wave, and
  each row keeps only its order, same-files and held-now clashes. `--json` gives the groups as `sameMod`, and each wave slice's
  `clashes` leaves out `mod`; the top-level `clashes` still lists every kind. design_plan.py, docs/design-progress.md,
  tests/test_design_plan.py.

## [1.294.0] - 2026-12-20

### Added

- **A shared rule: a session's end gives the owner the short list** (phobos-rimworld's card rv-brief-rule, the owner's "Make the
  short list a shared rule for every repository", 20 Dec 2026). A session that wrote or changed rows in a repository's test list
  ends its last reply with `test-pass brief --since REV`, from the commit its work started from; a repository with no test list
  skips it. rules/every-session.md.

## [1.293.0] - 2026-12-20

### Added

- **"Seen often" is a step of its own in test-pass** (phobos-rimworld's card rv-judging-pace, the owner's "Both", 20 Dec 2026). A
  row whose counting notes reach a bar, by default 10 notes on 3 days from 2 saves or on 2 things (an agent default, for the
  owner to revise; a map may set its own under `seenOften`), with every part seen and none out of order, is shown as "Seen often,
  awaiting your word" apart from rows seen once, with a "How often" column; the report's title counts both, and its JSON gives
  each row `steady` (notes, days, saves, things, often, and what it falls short in). Notes read from saves now keep their save's
  name. It never writes the test list, and only the owner's verdict passes a row. testpass.py, testpass_cli.py,
  docs/test-pass.md, tests/test_testpass_steady.py.
- **`test-pass brief`, a short list for a session's end** (the same card). `brief --since REV` picks the rows the test list gained
  or changed since the commit a session's work started from (or `--rows`), still without the owner's verdict, and lists at most
  five: those the owner's saves have shown first, seen often before seen once, each with what passes, for a yes or no; then those
  no note has shown yet, with what to do, for a look when the owner next plays. It ends with how to answer in a line. Reads only.
  testpass_brief.py, testpass_cli.py, docs/test-pass.md, tests/test_testpass_steady.py.

## [1.292.0] - 2026-12-20

### Added

- **A design slice can be built by its commit** (phobos-rimworld's slice ho-s5, the owner's go of 19 Dec 2026: "Go ahead with
  ho-s5 as a new session", and the owner's card ho-s5-built-where: "Let a slice be built by its commit"). Work that changed no
  product's files, as writing `touches` on other slices' lists does, names its commit in `built`, `{"commit": "2698a1a8e"}`, with
  `repository` for another repository's, instead of a version no player would see a change in. `check` refuses a commit the
  repository's history does not hold, a merge, and one that changed a file a product owns, which names that product's version
  instead; the slice counts as built; the handoff and plan say "commit 2698a1a8e"; and the git cross-check reads the commit itself
  for what it changed. `list --json` gives the entry as written, so a reader of `built` must not assume every entry names a mod.
  design_progress.py, design_crosscheck.py, docs/design-progress.md, tests/test_design_progress_commit.py.

### Changed

- **1.290.0's two entries now name the pieces they built**, fa-s6.1 and fa-s6.2, rather than only their slice, so phobos-rimworld's
  list can mark each piece built at 1.290.0 (asked by the session building fa-s6). Their openings are unchanged.

## [1.291.0] - 2026-12-20

### Added

- **The git cross-check: what each built design slice's commits really changed, against its `touches`** (phobos-rimworld's
  slice ho-s3, the owner's go of 19 Dec 2026: "Can ho-s3 be run in unison with ho-s5? Propose it as a new session if it can then,
  please"; HO5). A built slice's commits are the ones that last wrote the changelog lines naming it, a mod's opening paragraph or
  a tool's entry alike; its files are what those commits changed, less the changelog, its design list, a submodule's pin, and
  the files a version raise writes where `config/maintained-constants.json` lists them. A file its `touches` missed is reported,
  never refused; a planned slice is shown what a built one changed that its `touches` overlap; a slice with no `touches` says so,
  and a planned one is never read as safe. `design-progress plan` gives it after the waves and in their clash column (`--json`:
  `crossCheck`, and each slice's `builtOverlaps`); `handoff` gives a built slice's missed files, and a planned one's overlaps under
  "What to read first" (`crossCheck`). Kept in the kit's cache as `changes list` keeps its answers: on phobos-rimworld, 12.7 s
  with nothing kept and 0.3 s after. design_crosscheck.py, design_plan.py, design_progress.py, tests/test_design_crosscheck.py,
  [design-progress](docs/design-progress.md#the-git-cross-check).
- **`changes.line_commits` and `changes.commit_paths`**: every line of a changelog with the commit that last wrote it, headings
  and opening paragraphs too, which `entry_commits` now reads its entries from; and one commit's subject and the paths it
  changed, with renames followed. `changes.KeptLines` keeps both in the kit's cache. changes.py, [changes](docs/changes.md).

## [1.290.0] - 2026-12-19

### Added

- **`rimworld-save plans`: plans of attack a repository's mods keep, and what each side knows** (phobos-rimworld's slice fa-s6.1,
  FA121, the owner's go of 19 Dec 2026, card fa-later-slices-go: "They have my go"). The plans afoot, those that struck and those
  that came to nothing, each with its stages by day, and every fact by knower, way, date and how sure, with what is worth a look (a
  plan afoot whose sender, town or target is gone; a fact about a plan no longer kept). The core is game-free, `plans.py`, from a
  stated snapshot; RimWorld's adapter reads where plans are saved from a repository's `config/operations.json`. Its manifest surface
  is `plans`, for D'thorga Companion. [plans](docs/plans.md); save_plans.py, save_cli.py, tests/test_plans.py.
- **Save checks know the world's places and factions** (slice fa-s6.2, FA122): `worldObjects`, the ids of the world map's objects,
  and `factions`, the factions as a save refers to them, beside 1.272.0's `maps`, so a record naming a town or a faction can be held
  to those there are. checks.py, save_checks.py, docs/checks.md.

## [1.289.0] - 2026-12-19

### Added

- **A design slice can say what it changes, in `touches`** (phobos-rimworld's slice ho-s2, the owner's go of 19 Dec 2026: "Go
  ahead with ho-s2 as a new session"; HO3). An optional list on a slice or a piece: paths in its repository, `"record: PATH"` for
  a shared system named by its record, or `{"repository": ..., "path": ...}` for another repository. It is written by hand when
  the slice is planned (the owner's card ho-touches). The list reader reads and checks it, never a second copy: `check` refuses a
  path outside the repository, a pattern, or a field it does not know. The mods a slice raises follow from its paths, by the
  products' folders (`products.owns`); in a repository with one product, every path is that product's.
- **`design-progress plan`: the slices ready to build, the waves they can run in side by side, and their clashes** (the same
  slice, HO4). It plans every repository on the owner's games list that has design lists (the owner's card
  ho-across-repositories), or the `--root`s given. **Ready** means a go and every wait cleared, as the handoff reads it. **Waves**
  are a greedy sort in the lists' order. **Four clashes**, each with its reason: one comes after the other, and the same files
  (overlapping `touches`, or the same record), both hard, so the later slice goes to a later wave; the same mod, soft, so they stay
  in one wave and share a version; and held now, a claim on the board covering the slice's list file, a path it touches or its
  mod's next version, which is shown but never moves a slice. A slice with no `touches` is never read as safe: its row says its
  clashes are unknown. Slices held back by waits, and those waiting for a go, are listed. Markdown, and `--json` for D'thorga
  Companion's Run together view. design_plan.py, design_progress.py (`plan`, `plan_roots`).

### Changed

- **The handoff uses `touches`** (HO1's parts 4 and 5). It lists the touches in part 1. Part 4 lists only the rules files whose
  folders they fall in, plus a record it touches and another repository's AGENTS.md where it touches that repository. Part 5
  claims the paths it touches and the next version of each mod they raise. A slice with no `touches` reads as before, and says why.
  `claims.file_of` and `claims.age_words` are public now, so the plan reads claims as the board does.
  design_progress.py, claims.py, docs/design-progress.md, tests/test_design_plan.py.

## [1.288.1] - 2026-12-19

### Fixed

- **The 1.288.0 entry no longer names a later slice in passing.** It named the slice that will add `touches` as if it were built,
  and a game repository's design-progress gate reads every "slice ID" in a tool's version as built there, so pinning 1.288.0
  was refused. The entry now names the record's row instead; nothing else changed. CHANGELOG.md.

## [1.288.0] - 2026-12-19

### Added

- **`design-progress handoff ID` gives one slice's ready prompt for a session** (phobos-rimworld's slice ho-s1, the owner's go
  of 19 Dec 2026: "Go ahead with ho-s1 as a new session"; HO1, HO2). Six parts, in order: what to build (the slice, its project,
  its records at its rows), where it stands (the go, each `after` built with its versions or not, every other wait cleared or
  not), the cards and picks for it (answered ones to act on first, with the owner's answer), what to read first (the records, the
  shared rules' designs, changelogs and words rows, and every rules file the root AGENTS.md links), what to claim (the list file,
  and the next version of each mod the project has raised), and what finishing means (marked built, `slice ID` in the version's
  opening, the gate the AGENTS.md names, settings told to the owner, claims released). **No go makes it a planning handoff**:
  plan and write cards, never build; **a go with other waits open warns and hands off**, those waits in bold first (the owner's
  card ho-blocked). Built slices say so; dropped, merged and unknown ones are refused. Markdown, and `--json` with the parts as
  fields for D'thorga Companion. It reads through the same reader as `list`, never a second copy, and until a slice can say what it
  touches (the record's HO3, still to build) it says that it lists every rules file. design_progress.py (`handoff`, `handoff_report`, `rules_files`, `shared_rules`,
  `gate_of`, `project_mods`), docs/design-progress.md, tests/test_design_progress_handoff.py.

## [1.287.0] - 2026-12-19

### Changed

- **A version a design list marks built that is older than its project's `since` is taken on the list's word** (phobos-rimworld's
  slice dp-s5, the owner's go of 19 Dec 2026: "Create new sessions for the next lot of work", and their card dp-convert: the three
  active records first; DP11). `since` kept older changelog prose from being read, but every built mark was still held to its
  version's opening, so a record converted after its builds could not mark them without rewording old entries. Such a mark must still
  name a version the changelog has, and `check` notes how many each list holds. A mark at or after `since` is held as before.
  **A piece may be numbered 0** (`wi-s3.0`), for a record that counts its pieces from 0, in lists, on cards and picks, and in
  changelogs. design_progress.py, docs/design-progress.md, tests/test_design_progress_hold.py.

## [1.286.0] - 2026-12-19

### Added

- **`design-progress list` works out "seen in play" from the owner's test-list verdicts** (phobos-rimworld's slice dp-s4, the
  owner's go of 19 Dec 2026: "Create new sessions for the next lot of work"; the owner's card dp-seen: "When every test row it names
  has a passed verdict; counts shown otherwise"; DP4). A slice or piece names its test-list rows in a new optional `tests` field;
  a firm slice is seen in play once every row it and its firm pieces name has a passed verdict, and `false` until then, with the
  count in `seen` (named, passed, partial, failed, and the rows the test list does not hold). The Markdown column shows "yes" or
  "2 of 3 passed". A slice naming no rows, or whose test list cannot be read, stays `null` with the reason under `notYet`. **The
  rows and verdicts are read by the test-pass code**, the test list's own cells with D'thorga Companion's latest verdicts over them,
  never a second copy (DP9). `check` notes, never refuses, a named row the test list does not hold. design_progress.py
  (`test_rows`, `seen_step`, `unknown_tests`), docs/design-progress.md, tests/test_design_progress_seen.py.

## [1.285.0] - 2026-12-19

### Added

- **`design-progress list --json` says what kind each wait is, and which slices wait on the owner**, for D'thorga Companion's
  Designs page and Home (phobos-rimworld's slice dp-s3, the owner's go of 19 Dec 2026: "Go ahead with dp-s3"; DP10). Each slice
  gains `waitsFor`, one object per wait beside the words in `waitsOn` (its kind: a go, another slice, a card, a pick or the list's
  own words; the ID it names; whether that card is answered or that pick picked; whether it waits on the owner), and `needsYou`, true
  for a firm slice not yet built with a wait on the owner. Each project gains `lastChanged`, the date of the last commit to its
  list file, so a page can show the most recently worked on first. The Markdown report is unchanged. design_progress.py
  (`_wait`, `last_changed`), docs/design-progress.md, tests/test_design_progress_hold.py.

## [1.284.0] - 2026-12-18

### Added

- **Every repository with design lists gets a "design progress" step in its gate, holding the lists to the changelogs**
  (phobos-rimworld's slice dp-s2, the owner's go of 18 Dec 2026: "Go ahead with dp-s2"; DP7). `design-progress check` now refuses
  a version a list marks built whose changelog does not name the slice ("slice wi-s2.3"), a slice a changelog names that its list
  does not show as built at that version (unless written "toward slice ID"), a slice ID no list holds, and a slice named in a mod's
  item rather than its version's opening paragraph; a tool's changelog is read whole. A mod's changelog is read from the project's
  `since`. **A built entry may name another repository** (the owner's card dp-other-repository, "Name the repository"):
  `"repository": "phobos-modkit"`, found as a submodule or on the games list, and only noted when it is on neither. The step runs
  again at the commit on what is staged. design_progress.py (`hold`, `changelog_versions`, `find_repository`), gate/runner.py.
- **Cards and picks may name the design slices they block** (DP6): an optional `slices` list in `config/decisions.json` and
  `config/picks.json`, carried through `decisions list` and `picks list`; their gate steps refuse a slice ID no list holds.
  `design-progress list` now works out **answered** (no card names the slice or a piece of it) and lists the cards and picks a
  slice waits on; `check` notes cards from a listed record that name no slice. decisions.py, picks.py, docs/design-progress.md,
  tests/test_design_progress_hold.py.

## [1.283.0] - 2026-12-18

### Added

- **`design-progress list`, `check` and `brief`: how far along each design project is, slice by slice** (phobos-rimworld's slice
  dp-s1, the owner's go of 18 Dec 2026: "Go ahead with dp-s1"; cards dp-where and dp-format). A repository lists each project in
  its own `config/designs/<project>.json`: the project (ID, title, records, `since`), then its slices in the order planned, each
  `firm`, a `sketch`, `dropped` (with `why`) or `merged` (with `into`), with its `go`, `after`, `waits`, `rows`, and `built` (a
  mod and a version), and at most one level of pieces (`wi-s2.3`). `list` shows each slice's steps and what it waits on, with
  sketches and dropped ones apart, and keeps a repository whose lists are refused to its own line; `brief` names slices with a go
  still to build and those waiting only for a go, and prints nothing when none. **`check` refuses** a list that does not read, a
  file not named after its project, two projects with one ID, an ID used twice, a sketch that is built, names a version or has a
  go, an `after` or `into` naming no slice, and **an ID the last commit held that is gone**; it reads what is staged when the
  commit guard asks. "Answered" and "seen in play" are not worked out yet: they stay empty, with the reason in the JSON's
  `notYet`, until slices dp-s2 (the gate step, `slices` on cards and picks) and dp-s4 (the verdicts). design_progress.py,
  docs/design-progress.md, tests/test_design_progress.py.

## [1.282.0] - 2026-12-18

### Added

- **`picks list` keeps a refused file to its own repository**, as `decisions list` has since 1.281.0: its entry has no grounds and
  no picks and a `refusal` with the reader's reason, the Markdown names it, and every other repository is listed as before. A pick
  the reader refuses (an id such as `Bad Id`) in one repository's uncommitted `config/picks.json` had refused the whole run, so the
  Companion's Picks page, which reads every repository at once, showed nobody's picks; the gate's "picks file" step stops it only
  at a commit. picks.py (`_each`), docs/picks.md.

## [1.281.0] - 2026-12-18

### Added

- **Every repository's gate reads its `config/decisions.json` and `config/picks.json` as the kit's readers do, and fails with the
  reader's reason.** A card with the option id `x1.5` passed phobos-rimworld's gate on 18 Dec 2026, then made `decisions list`
  refuse the whole file, so all its cards vanished from the Companion's Decisions page. The gate now adds a "decisions file" and a
  "picks file" step to a repository that has the file, with no line in its `config/gate.json`, running the new `decisions check`
  and `picks check`; both run again at the commit on what is staged. The owner's answer of 18 Dec 2026, card
  `gate-reads-decisions`. gate/runner.py (`kit_steps`), decisions.py and picks.py (`parse_config`, `parse_file`, `check`),
  gate/tree.py (`one_text`), docs/gate.md.
- **`claims take` and `release`, run inside a repository, name a file as "<repository> <path>"**, so "config/decisions.json" and
  "phobos-rimworld config/decisions.json" are one claim; on 18 Dec 2026 sessions held both at once. A submodule's checkout counts
  as the repository holding it, a bare path claimed before still clashes with the same path in any repository, and a refusal now
  says why in its title, not only in JSON. The owner's answer of 18 Dec 2026, card `claims-one-name`. claims.py (`in_repository`,
  `clash`), docs/claims.md.
- **`decisions list` and `brief` keep a refused file to its own repository**: its entry has no decisions and a `refusal` with the
  reader's reason, and every other repository is listed as before. One refused file had refused the whole run, so the Companion's
  Decisions page, which reads every repository at once, showed nobody's cards. The owner's answer of 18 Dec 2026, card
  `decisions-page-refusal`. decisions.py (`_each`), docs/decisions.md.

## [1.280.0] - 2026-12-17

### Added

- **`changes entry` shows what a moved submodule pin brought: an `inside` list, one for each submodule whose pin the commit
  moved.** A commit that only moves a pin showed one line taken out and one put in, and the code it stood for could not be reached:
  D'thorga Companion 0.195.1 moved its kit from 1.278.0 to 1.279.0, and kit commit d77f5de was nowhere to be seen. Now each move
  lists the submodule's own commits between the old pin and the new, newest first (at most 100, with `commitsInAll`), each with
  the changelog entries it wrote, the files it changed and its lines added and removed. A pin moved back lists the commits it took
  away (`direction` `back`), and one moved to another line of history lists the new side's (`sideways`). They are read from the
  submodule's checkout and **never fetched**: a checkout that does not hold a pin, or a submodule not checked out, says so in
  words (`reason`). Each commit opens like any other, with `--root` on the submodule. Each file now says whether it is a pin
  (`submodule`). The owner's request of 17 Dec 2026, for the Companion's code viewer. changes.py (`pin_move`, `inside_commits`,
  `inside_moves`), changes_cli.py, docs/changes.md.

## [1.279.0] - 2026-12-17

### Changed

- **`changes list` and `changes entry` remember each changelog's entry commits**, in the store `installs status` has used since
  1.211.0, so the two pages spare each other the walk of git's history. Finding which commit wrote each entry replays every
  change ever made to the changelog (`git log -p`), and that was 8.4 of the Changes page's 9.2 seconds on phobos-rimworld. Now
  git is asked again only for a changelog with a new commit or an edit not committed yet. On phobos-rimworld (12 changelogs) it
  took 12.3 s with nothing remembered and 0.5 s after, with the same answer byte for byte. The owner's go-ahead, 17 Dec 2026.
  changes_cli.py (`kept_commits`), changes.py (`entry_code` takes `commits`), docs/changes.md.
- **Kits of different versions share the remembered answers instead of emptying them for each other.** A file another kit
  version wrote was started again empty, so D'thorga Companion's own kit and a repository's pinned one each threw the other's
  answers away, as they did the Def index until 1.277.0. Now each kind of answer carries its own way's number in what it depends
  on (`changes.ENTRY_COMMITS_WAY`, `install_checks.SETTINGS_CHANGES_WAY`), raised whenever a kit works that answer out
  differently, so no kit takes an answer worked out another way. The file's format is now 2, so every store starts once afresh.
  remembered.py.

## [1.278.0] - 2026-12-17

### Added

- **Install only what is committed, on GitHub and safe: `installs committed` and `installs install-committed`.** The owner, 17 Dec
  2026, for D'thorga Companion's Mods page: a press that installs "only ... new updates ... that are both safe and are fully
  committed", for when agent sessions are still at work and the owner wants to play. Their choices by card the same day: build
  from a clean copy of the last commit; leave a mod out when a session holds a claim on its next version, when its commits are not
  on GitHub yet, or when its update warns about saves; and one yes first. `committed` only reads: from the newest commit on both
  the branch and its upstream, each installed mod `goes`, `waits` (claimed, a save warning, would go back, or cannot be told) or is
  the `same`, with a fingerprint of the plan. `install-committed --plan FINGERPRINT` refuses a plan that changed and refuses while
  the game runs; otherwise it checks out that commit in a clean copy (a `git clone --shared` in the kit's cache, its submodules
  cloned from the repository's, the local settings lent and the backups folder linked to the repository's own) and runs the
  repository's install command there, so work not committed never reaches the game and the repository is only read. On
  phobos-rimworld on 17 Dec 2026 the plan put 6 mods in and held 1 for a session's claims, and the copy took 10 seconds to make and
  2 to reuse; no install was run, as the game was open. The save warnings are the agent's reading of that repository's 700-odd Save
  compatibility entries: only a sentence saying not safe, a new save or colony, something lost or failing to load holds one back,
  unless it is about removing the mod. Only phobos-rimworld and its private sibling keep `config/installs.json` so far; another
  game's repository needs only that file and an install command. installs_committed.py, installs_cli.py, docs/installs.md.
- **`claims.meanings`**: each claim on the board with the version and products its words name, as the board's clash check reads
  them. claims.py.
- **A setting for where clean copies live: `cleanCopiesPath`** ("Clean copies for installing", `PHOBOS_CLEAN_COPIES`), by default
  `clean-copies` in the kit's cache. kit_settings.py.

## [1.277.0] - 2026-12-17

### Fixed

- **Kits of different versions share the Def index instead of rebuilding each other's.** The Def and patched-Defs indexes
  expected the kit version that built them, so D'thorga Companion's own kit (1.275.0) and the repository's pinned one (1.276.0)
  each threw the other's index away, and every other run waited silently on the build lock for up to 20 minutes: the owner's
  screen note of 17 Dec 2026, "Checking our XML patches 4 of 5" that "seems to have stalled". They now expect only their format,
  which is raised whenever what they hold changes, and keep each format in its own file (`defs.v5.sqlite`,
  `patched-defs.v1.sqlite`, named by `cache.shared_name`); the version that built them is still recorded. The old `defs.sqlite`
  and `patched-defs.sqlite` are left for older kits. games/rimworld/defs.py, games/rimworld/patched_defs.py, cache.py.

### Added

- **A run that waits on a build lock, or builds the Def index, says so.** `file_lock.held` and `cache.one_builder` take a
  callback heard once a run has to wait, and `defs.ensure` and `patched_defs.ensure` take `waiting` and `building`;
  `rimworld-update-check`'s XML step passes both to its progress line as a detail, so the bar says what step 4 is doing.
  file_lock.py, games/rimworld/update_check_cli.py.

## [1.276.0] - 2026-12-17

### Added

- **A patch that needs a node only a later patch adds is named: `loads-late`.** RimWorld's update of 17 Dec 2026 (1.7.5041)
  changed the order a mod's XML files are read in, and the owner asked for a warning "when a patch depends on a file that now
  loads after it". `rimworld-update-check`'s XML answer gains the status, with `addedLate` and `addedLateBy` naming the patch, and
  the lead counts them. It is looked for before the patched-Defs file is read, since that file shows the node, added late, and
  would hide the fault; a patch that asks first (a Conditional with a `nomatch`) is still found, as before. On the owner's mods
  today: none. games/rimworld/update_check_cli.py, [rimworld-update-check](docs/rimworld-update-check.md).

### Changed

- **The Def index reads a mod's files in the order the installed game build does.** Up to 1.7.5028 the game read every file by
  its path inside its load folder, case ignored, whatever folder held it; from 1.7.5041 it reads load folders from the last listed
  to the first, and inside each, files fewer folders deep first, then by name (read in Verse.DirectXmlLoader, 17 Dec 2026). The
  index had used an order of its own, load folders first to last, so "earlier" and "later" between patches, and which copy of a
  Def a mod holds twice keeps, could differ from the game's in both builds. `loading.file_order` names the way for a build, and
  `xml_files` takes the build's text; the old order uses the machine's own separator, as a backslash and a slash rank differently
  against digits and `_`. The build comes from the game's `Version.txt`, not ModsConfig.xml, which still names the old build
  until the game is started; a file whose name starts with a dot is left out, as the game leaves it. The index format is 5, so
  every index is built again. Game-free in shape: a next game's adapter names its own order. games/rimworld/loading.py,
  games/rimworld/defs.py, [rimworld-defs](docs/rimworld-defs.md).

## [1.275.0] - 2026-12-17

### Added

- **A game's update that changes its Steam library is heard of before Publish is pressed.** After 1.274.1's fix the owner asked
  for "the update-check warning too" (17 Dec 2026). `rimworld-update-check` gains a fifth answer, `steam`: the game's Steam library,
  read from its file and never loaded, with each accessor version it offers against the newest an upload has gone through with
  (`client.READ_WITH`, SteamUGC v021 and SteamUtils v010 until an upload through v011 works), and every function the uploader
  binds. It says the library is ready, newer than uploads were checked with (Publish should still work, and the first upload
  confirms it), or that Publish through the Steam client will stop (a function gone, or no accessor at all), and whether the file
  changed in the window. Which functions the uploader binds is learned from `client.Library` itself, handed a recorder, so the
  list cannot drift from the code. Game-free: a next game's tool calls `library_check.check` with its game folder.
  steam/library_check.py, games/rimworld/update_check_cli.py, [rimworld-update-check](docs/rimworld-update-check.md).

## [1.274.1] - 2026-12-17

### Fixed

- **Uploads through the Steam client work again after a game's Steam library moves on.** RimWorld's update of 17 Dec 2026 brought a
  `steam_api64.dll` whose ISteamUtils is `v011`, and D'thorga Companion's Publish page stopped every upload with "The game's Steam
  library has none of the interface versions the tools know": the kit knew only `v010` and `v009` (the owner's screen note of
  17 Dec, "I have no idea what's going on"). Every function the tools call is bound by its own unversioned name, and all 32 are
  still in the new library, so only the accessor's name had moved. The tools now try every accessor from `SteamUGC_v040` and
  `SteamUtils_v030` down to the oldest they have read, newest first, so the next raise of a version no longer stops Publish, and
  the message names the range tried. steam/client.py.

## [1.274.0] - 2026-12-16

### Added

- **Whether a place put away comes back as it went, for any game.** phobos-rimworld's rooms that close (a room kept as a saved list
  off any map) and places that sleep (a map at rest) asked the kit for "a round-trip check and a replay for any game whose places can
  be put to sleep" (the strategic submarine's hub, "What it changes elsewhere"). `place-trips compare` sets a place's print before it
  was put away against its print after (each thing's def, id, cell, turn, stack, hit points and quality, matched by id: missing,
  extra, changed, moved, and the place's own layers), the comparison D'thorga Framework's `RoomRoundTripRule` makes in the game;
  `place-trips runs` judges a run of many trips, each place's exact trips and the rest, and the whole run's drift from its first
  print to its last; `place-trips history` follows places through a series of saves and finds a count that disagrees with what was
  written, a thing in two places, a thing that left while the place stayed away, and a place gone with its things, with a thing not
  seen after opening as worth a look. Game-free: the game writes the prints and snapshots. place_trips.py,
  [place-trips](docs/place-trips.md).
- **A RimWorld save series, place by place.** `rimworld-save places --history PATTERN` reads every save of the chosen save's world,
  oldest first, through the save index, and runs place-trips' history over them. Where each kind of place keeps its record (its
  component, list, name, state and held things) is the repository's data, `config/place-trips.json`, found as save checks find
  theirs. games/rimworld/save_places.py, [rimworld-save](docs/rimworld-save.md).
- **Round trips in a game run.** A `game-runs` kind with a save may list `trips` (`key`, `select`, `times`, a hundred by default):
  the request asks the game for each, the game writes its prints to `trips.jsonl`, and a changed or refused trip, drift, an empty
  select or a missing file is a finding, holding the mod's commits and uploads as any finding does. For rooms that close's step 5,
  the hundred-times run on a copy of the owner's save. game_trips.py, game_runs.py, game_screens.py,
  [game-runs](docs/game-runs.md).

## [1.273.0] - 2026-12-16

### Added

- **A performance report shows each map's own cost.** D'thorga Framework 0.725.0 times each map on its own while a recording
  listens (`rimworld.map.ms`), and `rimworld-perf report` (phobos-rimworld's `scripts/perf.py report`) now gives it a section of
  its own, after the game's own figures: a row for each map, named by its id and place and by what it is (the player's home, a
  pocket map such as the Osprey's cabin, a place resting under places that sleep, another map), with its ticking in milliseconds
  a second and a tick, its share of every map's ticking and of the sampler's ticking, its frame update, and a second table by
  work. A map that went to rest or woke while recording has a row for each. What a map is comes from the meter's `kind` tag
  (Framework 0.727.0); earlier recordings say "not said". This is what the owner's next recordings need to show a room's own cost:
  CB0 with the cabin closed and M2 with a second map open (phobos-rimworld, docs/development/rooms-that-close.md and
  places-that-sleep.md). The arithmetic is game-free (place_costs.py); RimWorld's counter, its tags and the kinds' names are data
  (games/rimworld/perf-maps.json). games/rimworld/perf.py, perf_cli.py, [rimworld-perf](docs/rimworld-perf.md).

## [1.272.0] - 2026-12-16

### Added

- **A save check can hold a record to the maps the save has.** RimWorld's save checks give every rule the name `maps`, the unique ids
  of the maps the save holds, beside `now` and `ofPlayer`, so a component's record that names a map by its id can be checked with
  `not contains(maps, map)`. First for D'thorga Framework's places that rest (phobos-rimworld, docs/development/places-that-sleep.md,
  PS15: a resting place names a map that exists). Live checks give None. checks.py, games/rimworld/save_checks.py,
  [Checks](docs/checks.md).

## [1.271.0] - 2026-12-16

### Changed

- **Copies of the Companion's records are on by default, in a folder outside its data folder.** The owner, 16 Dec 2026, after
  reinstalling D'thorga Companion wiped its data folder (verdicts, history, screen notes, shortcuts and settings, the chosen copies
  folder with them): "turn records backups on by default to a safe folder". With `recordsBackupPath` not set, `records` now copies
  to `Documents\Dthorga Companion records` in the person's home folder (agent default; no apostrophe, so no shell reads the name
  as a quote), so the Companion's timer makes copies from its first start; a folder the person chooses still wins. records.py,
  kit_settings.py, [Records](docs/records.md).

## [1.270.0] - 2026-12-16

### Added

- **The daily safe copies can run several times a day.** The owner, 16 Dec 2026: "there needs to be a sub-setting for it to run
  multiple times a day, for if the user desires". `safe-copies schedule --at HH:MM --times N` (1, 2, 3, 4, 6, 8 or 12; agent
  defaults) repeats the run every 24/N hours from that time, in the one scheduled task. The check of every copy still runs once a
  day: `run-all --verify-daily` hashes them only when the last check is 20 hours old or more. `schedule` reads `times` back, and
  `next` is the next of the day's runs. safe_copies_daily.py, safe_copies.py, [Safe copies](docs/safe-copies.md).

## [1.269.0] - 2026-12-16

### Added

- **A game's Workshop mods can be restored from the safe copies straight into its Workshop folder.** The owner's answer on D'thorga
  Companion's Decisions page, 16 Dec 2026: "Yes: restore straight into the Workshop folder, on my press and yes".
  `safe-copies restore-workshop --game G` says what it would copy, and with `--apply` copies the game's `workshop-mods` set back,
  making the folder when Steam deleted it. Only while Steam is closed; a file that differs from the copy is left as it is and
  counted; nothing is deleted. The kit's safety rules name it as the one game folder the safe copies write. The look after a cut
  now gives this command. `restore` gained the two options it needs (keep a different file, preview). safe_copies.py,
  workshop_look.py, AGENTS.md, [Safe copies](docs/safe-copies.md).

## [1.268.0] - 2026-12-16

### Added

- **The look after a power cut notices a Workshop folder that has gone.** On 15 Dec 2026 a breaker cut at 20:26 led Steam, when it
  started again at 20:35, to delete all of RimWorld's Workshop folder and its record of it (`appworkshop_294100.acf`), and
  `power-cut` and `zeroed check` said "nothing damaged", since they open only files that are there. Both now count, for each game on
  the games list that Steam has installed: a Workshop folder missing, or holding at most half of what Steam's record or the last safe
  copy lists (and at least 5 fewer; agent defaults), or Steam's record missing. Only a game that shows it had Workshop mods is reported
  (Steam's record, the safe copies on K:, or a subscription in Steam's Workshop log). Each comes with how its mods come back: Steam's
  download, or `safe-copies restore --game G --set workshop-mods --to FOLDER` from the K: copies, into a new folder. The JSON carries
  them as `data.workshop`, for D'thorga Companion's Home; `power-cut` exits 1 when one is found. Each game is a row of
  `game_folders.STEAM_WORKSHOPS`. workshop_look.py, power_cut.py, zeroed.py, game_folders.py,
  [Power cut](docs/power-cut.md#a-workshop-folder-that-has-gone-12680).

## [1.267.0] - 2026-12-15

### Added

- **Safe copies keep other authors' mods too.** The owner's choices of 15 Dec 2026, after a power cut left Steam deleting every
  RimWorld Workshop mod: each game's list gains a `workshop-mods` set (the Workshop folder, found by the game's Steam app ID) and,
  where the game's mods folder is known, a `local-mods` set without our own, both game-derived, with three earlier copies of each
  changed file. Kenshi needs a setting for its install folder before its mods folder can be listed, and Ostranauts' is not yet
  confirmed. game_folders.py, kit_settings.py, config/safe-copies/, [Safe copies](docs/safe-copies.md).

## [1.266.0] - 2026-12-15

### Added

- **A file only an install has can be named by its path in the mod.** An `installOnly` pattern with a `/` now matches the file's path
  (`Textures/PhobosGuide/*`); one without matches its name, as before. The in-game guide's pictures have ordinary names, so naming
  them by name alone would have hidden every picture of that name. install_checks.py, [Installs](docs/installs.md).

## [1.265.1] - 2026-12-15

### Fixed

- **The one-file welcome tool can be bundled again.** 1.265.0's welcome module named the in-game guide, which brought products,
  changes and installs into the bundle, and they import one another in a loop. The guide's renderer is now named in the game's own
  file (`"guide": ".guide"` in games/rimworld/workshop.json), beside the welcome renderer, and the welcome module no longer names it.
  steam/publish/game_data.py, steam/publish/welcome_files.py, games/rimworld/welcome.py.

## [1.265.0] - 2026-12-15

### Added

- **A player guide can be shown in the game, made from the same Markdown pages.** The owner's go of 15 Dec 2026 for slice 1 of
  phobos-rimworld's in-game guide, which must never be written twice. A repository opts in with `config/guide.json`. Each page ships
  with the mod its index row names first, by `config/products.json`'s names. A page says what it covers in a comment the web never
  shows (`<!-- guide covers: NAMES at anchor -->`), and the game opens it there for those things. `guide/pages.py` reads headings,
  paragraphs, lists, tables, pictures, links and code, game-free; Mermaid diagrams are left out. RimWorld's renderer writes D'thorga
  Framework's `PhobosGuideDef` and the pictures as textures. They ride with the welcome files, so every install and upload carries
  them, never committed. `guide list`, `show` and `check` (for a gate). guide/, guide_cli.py, games/rimworld/guide.py,
  steam/publish/welcome_files.py, games/packages.json, [The in-game guide](docs/guide.md).

## [1.264.0] - 2026-12-15

### Added

- **A save check can read a game component's saved list, one row for each item.** D'thorga Framework 0.706.0 saves each closed
  room in its own game component, `GameComponent_PhobosRooms`, on no thing, so a check's `select`, which chose only things, could
  not reach it. `select` now takes `component` (its class, with `*` and `?`) and `list` (the list it saves): each item is a row,
  read from inside the item, with the things it holds cut out as a holder's are. Without `list` the whole component is one row.
  save_checks.py, [Checks](docs/checks.md#a-components-saved-list).

## [1.263.0] - 2026-12-15

### Added

- **A shared rule: every session hears of the owner's open screen notes as it starts.** The owner chose it by card, 15 Dec
  2026: "Yes, make it a shared rule". **One start-up hook in their own Claude settings** serves every repository, since only 3
  of their 23 repositories pin the kit (their choice the same day: "One hook in my own settings"). `screen-notes brief
  --session-start` takes wherever the session opened. A listed repository, or a worktree inside one, hears its game's notes, and
  D'thorga Companion's own repository hears every game's. A folder in the games list's root but in no listed repository hears
  every note, and anywhere else nothing. screen_notes.py, games_list.py, rules/every-session.md, [Screen notes](docs/screen-notes.md).

## [1.262.0] - 2026-12-15

### Added

- **A Workshop tile whose every try was declined can be asked for again, in new words.** The owner, 15 Dec 2026, of night
  31's Ships on a chart: "this can be done better with the use of actual, charting tools in the mix". `workshop-cards
  request` refused it as already asked. Now `gaps` reads the owner's "none of these" on the Picks page as a fifth state,
  **declined**, with their words as `declinedWords`. `request` asks for a declined tile on a later night, and refuses the
  declined words again. When several nights name one tile, the latest night is read, by its number (night 10 after night 9).
  workshop_cards_night.py, [Workshop cards](docs/workshop-cards.md).

## [1.261.0] - 2026-12-15

### Added

- **`screen-notes brief` tells a session as it starts which of the owner's screen notes concern its repository.** The owner,
  15 Dec 2026, of the Companion's Something's off: sessions don't see notes. Their note on the Mods page reached no session
  working in phobos-rimworld, so they pasted its picture in by hand. The brief lists the open notes on the repository's game's
  pages, by the games list, and prints nothing when there are none; D'thorga Companion's repository passes `--every-game`. It
  runs as a second SessionStart hook beside `decisions brief`. screen_notes.py, [Screen notes](docs/screen-notes.md).
- **A note's picture may come in parts**, `picture.png` then `picture-2.png` and on, top to bottom, for Companion 0.187.0's
  pictures of long pages (the owner's other choice of the same day: long pictures are unreadable). `show` names every part,
  and the JSON carries `pictures` and `gameId`.

## [1.260.1] - 2026-12-15

### Fixed

- **A bold opening reworded for players pairs as reworded too.** 1.259.0 paired a bold entry only by its opening, so the owner's
  rewording of bold openings that speak to them ("**The tipper's light deck tent is the owner's pick**", about 20 in
  phobos-rimworld's mods) would read on the Mods page as one entry lost and one gained. A bold entry now also pairs with three
  quarters of its words alike (`REWORDED_SIMILARITY_BOLD`; "**Sails.** Boats have sails." and "**Oars.** Boats have oars." are
  never paired by likeness), or as the only one left under its heading in a version that still shares an entry. installs.py,
  [How gains and losses are read](docs/installs.md#how-gains-and-losses-are-read).

## [1.260.0] - 2026-12-15

### Added

- **changes looks past a commit listed in .git-blame-ignore-revs, so a reworded entry keeps the commit that wrote its change.**
  phobos-rimworld reworded 788 changelog entries for players on 15 Dec 2026, and the owner then asked for the bold openings too;
  git blame gave every reworded first line to the rewording commit, so D'thorga Companion's code viewer would have shown the
  rewording as each entry's code. Each listed hash is checked to be a commit first, since git refuses a whole blame for one it
  cannot find. The every-session rule on openings says how a rewording the owner asks for is listed. changes.py,
  [How an entry's commit is found](docs/changes.md#how-an-entrys-commit-is-found).

### Fixed

- **1.258.1's entry counted lines, not items**: "78 items naming a row" was 78 lines, some of them versions' openings.

## [1.259.0] - 2026-12-15

### Added

- **A changelog only reworded or trimmed no longer reads as entries taken away and given.** The owner's screenshot of 15 Dec
  2026: after phobos-rimworld's changelogs were reworded for players, D'thorga Companion's Mods page said installing Factory
  Additions 0.20.0 over itself would take away 14 entries and give 5, and red badges ran down the page. A plain entry's opening
  is its first twelve words, so a trim inside them broke the pairing. Now two plain entries under one version and section also
  pair as reworded when half their words are alike, or when each is the only one left there; an entry with a bold opening still
  pairs only by it. A line dropped from an older version both copies hold is `trimmed`, never from the newest. A mod with only
  such differences has the new state `reworded` (it read as `unlisted` before). Across that sweep's nine mods, nothing is now
  gained or lost: 397 entries reworded, 13 trimmed. installs.py (compare, trim), installs_cli.py,
  [How gains and losses are read](docs/installs.md#how-gains-and-losses-are-read).

## [1.258.1] - 2026-12-15

### Fixed

- **The welcome report's warning also finds a test list's row in an item**, written "Row 804" or "Rows 874 to 876". 1.258.0 knew
  only "test row", and phobos-rimworld's hand rewording found 78 items naming a row its way. Capitalised only, so a farm's "one
  more row" never trips it. welcome/news.py.

## [1.258.0] - 2026-12-15

### Added

- **News items leave out brackets written for maintainers, and the welcome report warns of what still speaks to them.** The owner's
  choices of 15 Dec 2026, by card ("Rule, then hand-reword", and "Yes, add the rule"): phobos-rimworld's items carry credits such as
  "(the owner's card of 8 Dec 2026)", record codes and file paths (1,766 such items across ten mods). The news now drops a bracket,
  or a part of one, that is only that, keeping where a setting is and whether it is on (1,453 brackets changed); the 760 items that
  still speak to the owner in a sentence are listed by the report, to reword by hand. A new rule in rules/changelogs.md: a mod's
  items are written for players. welcome/news.py (for_players, owner_facing), steam/publish/welcome_files.py and cli.py,
  docs/welcome-kit.md.

## [1.257.0] - 2026-12-15

### Added

- **An upload commits and pushes its own record, when the catalogue's layout sets `commitRecords`.** The owner, 15 Dec 2026: "make
  uploads commit their own records automatically", after two rounds of uploads left phobos-rimworld's new uploaded versions
  uncommitted while their tags were pushed. An upload, update run, batch or reconcile commits the catalogue, a new item's ID file
  and its release notes by name, only where the run changed them, through the repository's commit guard; a catalogue already
  changed before the run is left alone. steam/publish/record_commits.py; [Records committed by the upload](docs/workshop-publishing.md#records-committed-by-the-upload).

## [1.256.4] - 2026-12-15

### Fixed

- **A news page leaves out each version's opening paragraphs, apart from its newest "Needs ..." sentence.** phobos-rimworld's
  openings are its owner's record (who asked, when, the design link; 426 such lines across eight mods), and the news showed them to
  players. The owner's choice of 15 Dec 2026, "Leave openings out of News": only each mod's newest "Needs <mod> <version>" sentence
  stays, bold read through (1.256.3 missed a bold "No setting is new or changed."). welcome/news.py, docs/welcome-kit.md.

## [1.256.3] - 2026-12-15

### Fixed

- **A news page no longer repeats each version's "No setting is new or changed. Needs ..." line.** Seen by the owner in
  phobos-rimworld's news, 15 Dec 2026: Signals and Society's page of ten versions opened with eight such lines. The quiet sentence
  was dropped only when it was a whole line; now it goes wherever it stands, and a "Needs <mod> <version>." sentence is kept only
  from the newest version that names that mod. welcome/news.py, docs/welcome-kit.md.

## [1.256.2] - 2026-12-15

### Changed

- **A repository gets the decisions brief hook in the commit that gives it its first config/decisions.json** (the owner, 15 Dec
  2026), rather than "when next touched": before then the hook has nothing to report. The rule also names the ignored
  .claude/settings.local.json for a repository that tracks .claude/; rules/every-session.md, docs/decisions.md.

## [1.256.1] - 2026-12-15

### Fixed

- **rules/trade.md gives the true count of goods traders could sell by accident: 33, not about 45.** The figure is phobos-rimworld's
  catalogue of 14 Dec 2026, as its trade stock record gives it.

## [1.256.0] - 2026-12-15

### Added

- **`workshop-cards gaps` lists each tile's tries and their pick** (the owner's answer of 15 Dec 2026 on the Companion's Decisions
  page: show each tile's tries on the Pictures tab too). Each tile gains `tryFiles`, the first 12 try files a night run made of it,
  and `pick`, the Picks page's id for them once the repository offers them there (null until then), so the Companion can show the
  tries and open the pick.

## [1.255.0] - 2026-12-15

### Added

- **Search finds the methods in your performance recordings** (the owner's answer on the Companion's Decisions page, 15 Dec 2026:
  "Add recordings as a source"). A fifth source, `recordings`, holds every method each kept recording saw on its stacks for a
  millisecond or more, in the mod it belongs to (or the game, or its engine), with its time in that recording, so "which recording
  had RadioTick in it?" is one search. Only the method's name is searched, so a recording's label never matches every method in it.
  The index is built again only when a recording is added or removed: the owner's kept recordings gave 80,448 methods in about 10 s.
  The source is game-free (`search.recordings_source` over a folder of `sampling` indexes); RimWorld names `rimworld-perf`'s
  folder, and another game is told its tools cannot record it yet.

## [1.254.0] - 2026-12-15

### Added

- **decisions brief tells a session at its start which of the owner's answers wait to be acted on** (the owner, 15 Dec 2026, after
  answering in the Companion with "no idea what session it belongs towards"). It lists them by the record that asked, with the
  questions raised in the Companion, and prints nothing while none wait, so a repository's SessionStart hook stays quiet. The doc
  gives the hook; [decisions](docs/decisions.md).

## [1.253.0] - 2026-12-15

### Added

- **`workshop-cards gaps`, `request` and `fill` send Workshop picture tiles with no picture to a night run, and take the picks
  back** (the owner's cards of 14 Dec 2026, the Pictures tab's last slice: "Send gaps to the night queue writes a night request,
  whose picks come back into their tiles"). `gaps` gives each tile with no picture a state: not asked for, waiting for a run,
  tried (the owner picks on the Picks page) or arrived. `request` adds entries for the tiles named to a night request file, each
  with a subject typed in plain words, and never starts a run, never changes an entry already there and never asks a tile twice.
  `fill` names each arrived pick as its tile's icon. How a game's requests are made is its own `config/workshop-night.json`;
  phobos-rimworld's is taken from night 31's hand-written entries, which these read as they are. A next game needs that file and
  a night runner that reads the entries and ships a pick to `art_plan.ships_as`.

## [1.252.0] - 2026-12-14

### Added

- **`workshop-cards write-text` writes each grid's and facts card's words as text under its picture on the page** (the owner's
  word of 14 Dec 2026, the Pictures tab's next slice, "the text under each picture"), made from the card list alone: an `[h3]`
  headline, then a bullet a tile or figure. Text that differs is replaced and missing text is added after the picture and its
  caption; a picture the page does not show is left for its author. **`workshop-cards text`** says what the text should be and
  whether the page has it. `accept` now writes each accepted card's text too, so a picture and its words change together, and
  `check` reports text that differs or is missing, a picture not on the page, and a bold lead longer than 48 characters (the
  list's `longestLead`), which a welcome kit would wrap on its setup card. Every one of phobos-rimworld's 35 grid and facts cards
  already matches its text as made.

## [1.251.0] - 2026-12-14

### Added

- **trade-stock check can require every good to name its tech level**: a table with "requireTech": true fails, where the game is
  read, on a good not sold by nobody that names none, since such a good passes every trader's tech limit, tribal ones included.
  phobos-rimworld asks for it (the owner's card ts-tech-levels of 14 Dec 2026: a tech level on every good).

## [1.250.0] - 2026-12-14

### Added

- **`workshop-cards save` writes a card list sent to it, only when the whole list is sound** (the owner's word of 14 Dec 2026, for
  the Pictures tab's tile form): every card and field `draw` needs, every source a PNG or JPEG inside the repository; nothing is
  written otherwise, and a list sent back unchanged is left alone. **`workshop-cards pictures` lists the pictures a tile may take**:
  the mod's own, from the folder beside its changelog, or the list's own `pictures` folders.

### Changed

- **A card list's paths and names are held to the repository**: a source that leads outside it is refused, and a card's name, which
  becomes its picture's file name, takes letters, digits, `.`, `_` and `-`. Every list in phobos-rimworld already does.

## [1.249.0] - 2026-12-14

### Added

- **`workshop-cards draw --preview` and `accept`: draw a mod's Workshop page pictures to look at, then put them in place** (step 4
  of the owner's Pictures tab plan, 14 Dec 2026). `--preview` draws into the kit's own preview folder for the list, in its cache
  and emptied first, so nothing in the repository changes; `accept` copies the previewed pictures and their records into the
  list's folder (`--card` for one), only while each still matches its card's words, every source it was drawn from and the
  picture its record names: one that does not stops it with nothing copied. `check` gives each card its `title` and its `preview`.
- **The Workshop page reading names the card list beside the page** (`steam-publish page`'s `cards`), so D'thorga Companion's
  Pictures tab finds a mod's list without knowing a game's folders.
- **Companion's portable Python can carry Pillow**: `lsp runtime` now also unpacks Pillow 12.3.0 (MIT-CMU), the build for Windows'
  64-bit Python 3.14, checked by PyPI's sha256, so `workshop-cards draw` runs inside Companion. Tried on a copy of Companion's
  Python 3.14.10: Weather's pictures drew with it.

## [1.248.0] - 2026-12-14

### Added

- **trade-stock list shows each good's tech level, groups and tags** (Tech, Groups, Tags; `tech`, `groups` and `tags` in JSON), for
  phobos-rimworld's trade stock record, so which traders fit a good is read, not guessed. In RimWorld they are `techLevel`,
  `thingCategories` and `tradeTags`. A good with no `techLevel` passes every trader's tech limit, tribal ones included: the game
  fills in none, so 218 of phobos-rimworld's 283 goods could be stocked by tribal traders that carry their kind.

## [1.247.2] - 2026-12-14

### Fixed

- **A Workshop page's bullet with no bold lead is no longer a setup card feature.** The welcome kit took every bullet under What it
  does, and made one with no bold lead all label, so a list of plain detail after a picture (phobos-rimworld's Water Tap page) put
  whole sentences on the card as labels. Such a bullet is detail now, and stays off the card.

## [1.247.1] - 2026-12-14

### Fixed

- **trade-stock no longer fails where the game is not installed**: without the game, our ThingDefs under a parent the game defines
  cannot be told items, so their rows read as rows for goods found nowhere, and phobos-rimworld's GitHub checks went red. Without the
  game, a row is now found nowhere only when no ThingDef of the repository has its name, and the report says only the rows were
  checked.

## [1.247.0] - 2026-12-14

### Added

- **A mod's first steps are held against its changelog** (the welcome kit's slice 5, the owner's plan of 14 Dec 2026):
  `steam-publish show` and `welcome` gain a line saying when the mod's first steps last changed in git and how many Added items, not
  for modders, came since, so a release catches steps that missed a new feature. Game-free in `welcome.news.added_since` and
  `welcome_files.first_steps`; RimWorld's renderer finds the files (`first_steps_files`).

### Changed

- **The generated news and features say where they come from**: "never edit it by hand, as it is made again from" its source, true
  for a modder running dthorga-welcome.py as well as for our install and upload. A committed copy, such as phobos-rimworld's welcome
  example's, is made again once when the pin moves.
- **docs/welcome-kit.md says where dthorga-welcome.py is published**: phobos-rimworld's reference site, bundled at every site build,
  rather than a committed copy held by bundle --check (the bundle names the kit's version, so a copy would go stale at every pin move).

## [1.246.1] - 2026-12-14

### Fixed

- **The kit loads again on a Python without Pillow**, as D'thorga Companion's bare embedded Python is: `workshop-cards` imported
  Pillow as it loaded (since 1.241.0), and listing the commands loads every module, so every command failed there, not only the
  pictures (Companion's checks on GitHub, moving its pin from 1.240.0). Only drawing needs Pillow now: `workshop-cards draw` refuses
  in words without it, and `check` and every other command run.

## [1.246.0] - 2026-12-14

### Added

- **A shared rule for goods players could buy, rules/trade.md** (owner, 14 Dec 2026, by card: "Shared kit rule + RimWorld detail"):
  every item a player could buy says who sells it, or why nobody does, when it is made, in the repository's
  `config/trade-stock.json`; "not decided yet" only for goods made before the rule; the game's own traders first, through its own
  grouping of goods, and traders of our own for deeper stock. `trade-stock check` holds it. every-session.md names the file to read
  before making an item.

## [1.245.0] - 2026-12-14

### Added

- **trade-stock: which of a repository's goods a trader can sell, against its table of who should** (the owner's plan of 14 Dec
  2026, for phobos-rimworld: "make many of our unique items ... available at traders/merchants throughout the world", as "a regular
  part of doing things"; docs/trade-stock.md). The repository's `config/trade-stock.json` gives each good its sellers, or why nobody
  sells it, or that it is not decided yet. `check` fails on a good with no row, a seller that cannot stock it, a "nobody" some trader
  can stock after all, and a row for a good found nowhere; `list` shows every good. The core (`phobos_modkit.trade_stock`) is
  game-free.
- **RimWorld's adapter** reads the game's and DLCs' Defs with the repository's, applies the repository's patches and follows
  inheritance, then matches each trader kind's stock generators as the game does: by name, by trade tag, by category and the
  categories above it, with exclusions, tech-level limits and tradeability. Other mods' trader kinds are not read. Where the game is
  not installed only the rows are checked.
- **What a next game would need**: an adapter, `games/<game>/trade_stock.py` (Project Zomboid's would read loot and trader
  distributions, Kenshi's its traders' inventories).

## [1.244.0] - 2026-12-14

### Added

- **The welcome kit: a mod's in-game news from its changelog, and its setup card's features from its Workshop page** (the owner's
  plan of 14 Dec 2026: "deterministic scripts over having to use AI tokens", and a kit other modders can use; docs/welcome-kit.md).
  News is one page per Workshop upload, holding the versions that upload's change note carried, with For modders kept apart for its
  own tab. Features are the bullets under the page's What it does heading. The builders (`phobos_modkit.welcome`) are game-free;
  RimWorld's renderer writes D'thorga Framework's Defs.
- **steam-publish adds them to every candidate of a catalogue that chooses it** (layout `"welcome": true`; `Defs/PhobosWorkshopNews.xml`, `Defs/PhobosSetupFeatures.xml` for RimWorld,
  named in the manifest's `welcomeFiles`), so they are never committed and never stale. It refuses a mod folder holding its own
  copy, or a `LoadFolders.xml` that does not load the mod's root. `steam-publish welcome MOD [--out FOLDER]` shows them or writes
  them into an installed copy, and `show` gains their lines.
- **The catalogue keeps each mod's upload history** (`uploads`), appended by each upload's record. `steam-publish uploads --backfill
  [--apply]` rebuilds it once from the receipts, each upload marked archive, so the past waits in the news archive.
- **rimworld-welcome**, the same for any modder's mod, from a changelog in Keep a Changelog's form or ours; and
  `bundles/dthorga-welcome.py`, which `bundle` makes into one file for modders without the kit (its syntax checked against Python
  3.10; run on 3.14).
- **What a next game would need**: a renderer module beside its `workshop.json`, named by `"welcome"`.

## [1.243.1] - 2026-12-14

### Fixed

- **The page budget is held to the page as Steam gets it, its pictures at their tag**: a tag address is longer than the branch's,
  so a page just under the budget on the branch could go over it once sent, and the page check never said so (phobos-rimworld's
  Framework page: 7,594 bytes as sent against its 7,500). The check now measures the sent page and says so, the editor's reading
  gains `sentBytes` beside `bytes`, and preparing makes the sent page through the same one function.

## [1.243.0] - 2026-12-14

### Added

- **An upload can freeze its Workshop page's pictures at a tag of the version sent** (step 3 of the owner's Pictures tab plan;
  the owner's card of 14 Dec 2026: "A tag per upload, there's nothing stopping us from creating these in the future"). With the
  layout's new `imageBaseAt` (`imageBase` with `{ref}` for the branch) and `imageTag` (such as `{mod}-v{version}`), preparing
  writes the candidate's page with its pictures at the tag and refuses a picture not committed as it is on disk; the upload then
  makes the tag at the candidate's commit and pushes it to `imageRemote` (default `origin`) before anything reaches Steam. A tag is
  never moved: one at another commit, here or on the remote, stops the upload with nothing sent. The repository's own page keeps
  its branch addresses, so a preview still shows pictures not yet pushed. Without the two keys nothing changes. Checked on a
  made-up repository with a bare remote; no upload was run.

## [1.242.0] - 2026-12-14

### Added

- **`workshop-cards check` says which Workshop page pictures no longer match their card lists**, card by card (step 2 of the
  owner's Pictures tab plan, 14 Dec 2026): a picture never drawn or with no record, one edited by hand, a source missing or changed
  since drawing, a card now naming other files or other words, a counted figure that moved, and a picture no card names, each
  called out of date; a blank tile, and the mod's versions dated after the drawing day, as hints. With no `--list` it reads every
  `cards.json` in the repository. A report, never a gate failure. Its first run over phobos-rimworld's 10 lists found the 35 blank
  tiles, and no picture out of date.
- **A fact can be counted from the repository** (`count`: files matching a glob, or a pattern's matches in them): with no `figure`
  it is drawn as the count, and with one, `check` holds the figure to it.
- **A card list may name its mod's `changelog`**, for the versions since drawing.

### Changed

- **A picture's record keeps the date drawn, the SHA-256 of its card's entry and any counted figures**, so `check` can see the card
  and its counts move. `--date` defaults to today. Records written before this are read, and their cards counted as untracked
  until drawn again.

## [1.241.0] - 2026-12-14

### Added

- **`workshop-cards draw` draws a mod's Workshop page pictures from its card list**, moved from phobos-rimworld's
  `scripts/art/workshop_cards.py` (the owner's cards of 14 Dec 2026: a Pictures tab in D'thorga Companion, with the drawer in the kit
  first). Five layouts (header, section, shot, grid, facts), every word laid on by script, and a record beside each picture naming
  its sources by SHA-256. `--out` draws into a folder of your own to look first; `--json` gives each picture's size, bytes and hash
  for a program. Every list is checked whole before anything is drawn, and a missing source, an unknown layout or a field a layout
  needs is refused with the card's name. Redrawn from phobos-rimworld's 31 card pictures, every one came out the same as the
  committed picture, pixel for pixel.
- **A grid tile's `paint`** takes the place of the RimWorld-only vehicle tile: layers, each a picture and an optional two-colour mask
  (red takes the first colour, green the second), laid over one another, then parts placed by centre and size. Paths are written
  out, so nothing in the drawer names a game.

### Changed

- **Pillow is allowed kit-wide for pictures** (the owner's choice by card, 14 Dec 2026, "Yes, kit-wide"): `AGENTS.md`'s language rule
  says so, `THIRD_PARTY_NOTICES.md` names Pillow 12.3.0 (MIT-CMU), and CI installs it before the Python tests.

## [1.240.0] - 2026-12-14

### Added

- **A planet's `Shape` gives the game's own heading and distance between tiles**, for phobos-rimworld's sea replay (its coast
  station's step 3): `centre` (the mean of a tile's corners, PlanetLayer.GetTileCenter), `heading` (degrees clockwise from north,
  PlanetLayer.GetHeadingFromTo through Unity's LookRotation), `tile_size` (the mean distance between neighbours' centres) and
  `tiles_apart` (PlanetLayer.ApproxDistanceInTiles), each read from the RimWorld 1.7 code on 14 December 2026. The mean tile size
  averages every 97th tile, not every one as the game does, which moves it by far less than a tenth of a percent.
- **Five planet names are on the library page as stable**: `load_shape`, `subdivisions_for`, `decode`, `Shape` and
  `atlas.short_hash`, which the sea replay imports.

## [1.239.0] - 2026-12-13

### Added

- **`rimworld-def-check` reads a repository's own Defs against the classes they fill.** For phobos-rimworld's gate (its gate review
  item 8): each element must be a field of its class, each value one the field can take, each class named must exist, and, with the
  game installed, each Def a field names must be defined by the game, the repository's mods, an installed mod they name or the code
  (`made-in-code.json`'s new `defNames`: blueprints, frames, meat, corpses and the like). The repository's patches are applied first,
  so what they put into the game's Defs is checked at the patch's line, and inheritance follows the game's own parents; short class
  names are looked up in the game's namespaces as the game does. What loads only with a mod that is not installed is not judged.
  `--gate` exits 1 on a finding `config/def-check.json` does not accept. Its first run over phobos-rimworld's 2,819 Defs found none;
  a made-up mod with ten planted faults found all ten. The game logs the same faults at start-up; this finds them before a commit.
- **The field checker is the kit's** (`def_fields.py`): moved from phobos-rimworld's vehicle schema checker, which now imports
  `check_fields`, so the two checks read Def XML one way.

### Changed

- **Patches applied to a large document no longer walk it at every operation.** The patcher keeps each element's parent and an index
  of the top-level Defs by defName up to date as it changes them, with the same results as ElementPath's: phobos-rimworld's 592
  operations over the game's own Defs went from 4.6 s to a fraction of one.
- `resolve_defs` takes `wanted`, the Defs to resolve, the rest serving only as parents; `ModXml` takes `lines=False`, which reads
  without each element's line, several times faster, for files no finding will name.

## [1.238.0] - 2026-12-13

### Added

- **`repos red` says when GitHub's checks are red.** For a repository's gate (phobos-rimworld's gate review item 10): exit 1 when the
  checks failed for the branch's last push, or a workflow's last finished run failed while the newest push's run is still going, with
  the failed runs' links; one line each with `--gate`. It asks GitHub as the Companion's automatic look does (one keyless call at most,
  only when something may have changed), never counts an unknown light as red, and is skipped on CI. Until now a red main showed only
  on the Companion's gate lights, so sessions committing on top of it did not hear of it.

### Fixed

- **The C# scanner no longer ends a member at a ";" inside a lambda passed to a call.** An expression-bodied property whose body
  calls a cache with a lambda (`homes.Get(this, valley => { double fastest = 0; ... })`) was cut short at the lambda's first
  statement, so its locals were taken for fields of the type and the rest of the member for more declarations. Found by
  phobos-rimworld's saved-fields check (gate review item 7); `code` outlines and guards read such members whole now.

## [1.237.0] - 2026-12-13

### Added

- **A save check that every faction's type still exists.** The new `factions` kind of RimWorld's save checks finds a faction whose
  type no active mod defines, which the game drops when the save loads, with all that was its. `without` lists mods to count as
  switched off, so a save can be checked before a mod is taken away: on phobos-rimworld's PG22 it names RimPacts' three factions
  (a client, a mercenary company and the hired mercenaries) until the move off RimPacts ends them. The checks command reads the
  installed mods' Defs for it, and takes `--game`, `--workshop`, `--config` and `--no-defs` as `mods` does.

## [1.236.0] - 2026-12-13

### Added

- **A game run's finding holds commits to the mod it names.** The owner's choice of 13 Dec 2026 ("Block commits to that mod only",
  phobos-rimworld's gate review item 5): the commit guard refuses a commit that changes a mod's files while the last run that loaded
  the version its changelog still names found a problem naming it; raising the version in the commit, as its fix does, lets it
  through, and the upload waits for a clean run of the new version. A finding that names no mod holds no commit. The satellite mail
  fault sat a day as a note and an upload hold; this makes the next commit to its mod deal with it.
- **Accepted findings.** config/game-runs.json's `accepted` lists findings that are right anyway, by id and mod, with why; they
  hold neither commits nor uploads. Until now a finding could only be cleared by a clean run.
- **A product's `paths`.** config/products.json may list globs of the files a product is built from beyond its own folder, such
  as its source projects; `products.owns` answers whether a path is one of them. gate.tree's glob is public as `compile_glob`.

## [1.235.0] - 2026-12-13

### Added

- **The commit guard checks what the commit holds when it is not the tree the gate passed.** A step marked `atCommit` (true, or a
  quicker command of its own) runs again under `gate --verify-staged`, on what is staged, whenever the commit leaves out a file the
  passing run saw or HEAD moved since it ran; one that fails refuses the commit, naming the files left out. phobos-rimworld's CI
  failed 9 times in 7-12 Dec 2026 on doc links and test keys that held on the PC only because of files never committed (its gate
  review, item 3). When the commit is the tree the run saw, nothing runs, so most commits cost nothing more.
- **phobos_modkit.gate.tree: one way for a check to read either tree.** `tree.at(root)` is the working tree, or, with
  PHOBOS_TREE=staged, what is staged, read from git's index (by the hook's own GIT_INDEX_FILE) without touching the working tree:
  files, folders (a submodule counts as one), globs, and content, many files in one git process. docs/gate.md has the calls.

## [1.234.0] - 2026-12-13

### Added

- **words check fails a gate on the findings that are always wrong.** A new report, `words check`, exits 1 when a text has `avoided`,
  `nobody-asks` or the new `repeated` and the repository's `config/words.json` does not accept it, with its id, the finding and why;
  it names an accept that excuses nothing any more, and reads no kept answers, so it is the same on every machine. Every other
  finding stays a reason to look. Asked for in phobos-rimworld's gate review (item 6, the owner's go of 13 Dec 2026); read on its
  17,726 texts, it fails on one.
- **A word twice in a row is a finding, `repeated`.** The same word in the same case, never across a placeholder or inside a word
  with an apostrophe ("it goes in in better condition", found in phobos-rimworld). A sentence the code puts together from texts that
  are right one by one is beyond it, and docs/words.md says so.

## [1.233.1] - 2026-12-13

### Fixed

- **A game-run finding that names a mod only by its name is put on that mod.** A mod's own note about an error it saw ("passed
  through D'thorga code: Method (D'thorga Radio Framework)") named no mod, and a finding with no mod refuses the upload of every mod
  the run loaded, so phobos-rimworld's PhobosVehicles was held on the Publish page for a Radio Framework fault (the owner's report of
  13 Dec 2026). `findings` now also reads each product's names, old ones included, as whole phrases in the message, the longest
  first, so "D'thorga Framework" never claims "D'thorga Radio Framework". Its effect on a result already written waits for the next
  run.

## [1.233.0] - 2026-12-13

### Added

- **steam-publish page names each picture's file.** Its answer gains `pictures`: every [img] address on the page, in order, with
  the repository file it is served from, or none when it is not under the layout's imageBase, not a picture, missing or outside the
  repository. D'thorga Companion's Publish preview showed every picture as its bare address (the owner's screen note of 7 Dec 2026);
  this lets it show the file instead, fetching nothing. Read on phobos-rimworld (all 31 pictures on its ten pages named) and
  phobos-ostranauts (no imageBase, no pictures).

## [1.232.1] - 2026-12-11

### Fixed

- **A broken picture no longer waits for an encode that can never happen.** `rimworld-textures status` reads each picture that has
  no .dds, and lists one that is not a whole PNG under "Broken pictures: nothing to encode" (`broken`), instead of as never encoded:
  todds cannot read it, so no encode ever makes its .dds. Found from the owner's report: RimSimManagementFramework's damaged 1x1
  `CustomSignBase.png` kept D'thorga Companion's Mods page asking for an encode.

## [1.232.0] - 2026-12-11

Two sessions took the same version of one mod on the claims board, worded "PhobosFramework 0.608.0" and "phobos-rimworld Framework
0.608.0", and the board let both stand. The owner asked for it to match both wordings.

### Changed

- **The claims board refuses a claim that names a held thing another way**, and says it is the same thing worded another way. A
  version clashes with a held one of the same number whose words name the same product by any name the products of the repositories on
  the games list give it: its ID, a name it has or had, its folder or a package ID ("PhobosFramework", "D'thorga Framework",
  "phobos-rimworld Framework"). A repository's name before them narrows it to that repository. Test rows clash when a number is in
  both ("test row 2246" and "rows 2246-2247"), unless they name different repositories. Anything else still matches by its words.
  With no games list to read, the board matches by words alone, as before.
## [1.231.2] - 2026-12-10

### Fixed

- **`plugins try` hands a plugin allowed to run programs Windows' own program folders too** (`ProgramFiles`, `ProgramFiles(x86)`,
  `ProgramW6432`, `ProgramData`, `CommonProgramFiles`), as D'thorga Companion 0.170.0 does: without them `dotnet build` stops at once
  with "Value cannot be null", so a plugin running a repository's .NET rule could not be tried.

## [1.231.1] - 2026-12-10

### Fixed

- **`replay figures` no longer says the owner's figures are kept in a file while it keeps none**: it says the owner has kept no
  figure of their own, as it should.

## [1.231.0] - 2026-12-10

The owner wants to tune phobos-rimworld's living economy over their own save without a session: sliders, the run in use beside a
changed one, and a figure kept as their own, as a D'thorga Companion plugin. A page needs the figures, a comparison and a way to keep
one, from any repository with a replay.

### Added

- **`replay figures`: every figure a replay's rule has**, at the rule's own value and the owner's, with the round steps a slider stops
  at. A replay's config may now offer figures (`figures`: a name, a label, a line about it and its steps); their least and most are the
  range swept so far, and a figure set outside it is warned of. It asks the runner over an empty history, so it reads no save.
- **`replay compare`: one history run twice**, at the figures in use now and with some changed: both runs' shares, period by period
  the places in each state and the whole's state in each, and which places turned and how.
- **`replay own`: the owner's own figures**, kept in a file the repository chooses and its game reads, through a program the replay
  names (`own`), which answers the file and writes nothing. `--write` writes it, inside the repository only; a figure the rule does
  not have is refused.

### What a next game would need

- A replay of its own, and an `own` program if it has figures a player may keep: the kit names no game.

## [1.230.0] - 2026-12-10

phobos-rimworld's living economy now counts a killing frost, which harms a crop by the night, not by the quadrum; its replay needs
every day of a save's past to run that rule, and the climate report gave only the quadrum's sums.

### Added

- **`rimworld-save climate --daily`: every day of every quadrum**, the season's degrees and the real ones, a pair a day, in the
  JSON's `daily`. A repository's own rule can work out from them whatever it measures by the day; the kit adds no rule of its own.

### What a next game would need

- Nothing new: a game's own climate adapter gives its days the same way, if it has one.

## [1.229.0] - 2026-12-10

A replay's report showed only its last 30 periods, as tables, and only while a session ran it. The owner wants to see a world's
economic story over its whole past, in pictures, in D'thorga Companion.

### Added

- **`replay history`: the latest run over its whole history, as pictures.** Each `replay run` is now kept in the kit's cache, one
  file a replay. `history` shows it again with nothing run and no repository: the whole's output against its trend, each time it
  left its ordinary state with what moved its places then, the places in each state, what put them in each other state cause by
  cause, and each group's story. It only reads and needs nothing typed, so D'thorga Companion's Reports page offers it ("What has
  the latest replay's world been through?").

### What a next game would need

- Nothing more than `replay` already needs: its causes are said in words from the runner's own names.

## [1.228.0] - 2026-12-10

How long a state lasts matters as much as when it starts: in phobos-rimworld a recession's length decides when another mod may
start a world war, and the replay's report gave only counts.

### Added

- **`replay` says how long each state lasts**: how many times the whole and the places entered each state, the usual and the
  longest stay in periods, and each of the whole's stays in order. A sweep's line gives the whole's stays too, and `--json` has
  them as `stays` and `wholeStays`.

## [1.227.0] - 2026-12-10

A rule's figures could only be tuned by playing: phobos-rimworld's living economy calls booms and recessions from measured
harvests, and nobody could see what its thresholds would do over years of a world. Now a repository's real rule can be run over
a save's whole past, and a figure changed and run again.

### Added

- **`replay`: a repository's own rule run over a history** (`docs/replay.md`). `replay run NAME --root REPO` joins two programs
  the repository names in `config/replays.json`, one that prints the history and one that runs the real rule over it, and
  reports each place's state period by period: shares, places that never changed, changes of state, the whole and each group,
  causes, and a chart. `--set NAME=NUMBER` changes a figure, `--sweep NAME=A,B,C` gives a line of results a value, `--keep` and
  `--inputs` keep a history and run one changed by hand. The rule is never written a second time, and nothing in it names a game.
- **`rimworld-save climate`: how crops would have grown at each place, quadrum by quadrum since the game began**, in the
  temperatures its tile really had against the season's alone. RimWorld seeds a tile's day-to-day weather by the tile's number
  only, so any past day is worked out again exactly (`games/rimworld/climate.py`: the season's cosine, the weather's noise, the
  ordinary crop's growth by temperature). The noise table is read from the installed game's assembly, found by its shape, and no
  copy is kept. `--hour own` samples each place at its own hour, `--days N` adds the newest daily samples to the JSON. Checked on
  the owner's save of 10 December 2026: for 469 towns, the growth sums the game itself had saved agree with these.

### What a next game would need

- For `replay`: its own inputs program and rule runner, and a `config/replays.json`. For past weather: its own adapter, if the
  game's weather can be worked out again at all.

## [1.226.2] - 2026-12-10

### Fixed

- **A gate step's inputs missed a submodule moving to another commit**: git lists a submodule as one entry, which was read as a
  missing file every time. It now counts by the commit it has checked out, so a pin moved runs the step again.

## [1.226.1] - 2026-12-10

### Fixed

- **The gate's new test of inputs in a git repository left git's file watcher running** where it is on for the whole machine: the
  test now turns it off in the repository it makes, as every other such test does.

## [1.226.0] - 2026-12-10

**Faster gates: slow steps run only when their files change, and doc tables read each mod once** (the owner's ask of 10 Dec
2026: "Whatever is taking the longest after every commit"). On phobos-rimworld's gate of about 220 s, three steps of about two
minutes each set the pace; this release gives a repository what it needs to cut all three.

### Added

- **`python-tests` runs a repository's Python tests a file to a process, several at once**, and sums them up in unittest's own
  words, so a gate step's parser reads it unchanged: phobos-rimworld's fell from 131 s to 44 s. This kit's own gate now uses it.
  See [python-tests](docs/python-tests.md).
- **A gate step can name its `inputs`**, glob patterns of the files it reads: it then runs only when one of them, or its command,
  changed since its last passing run, and otherwise passes saying so. Files are listed with git, so ignored build output never
  counts; fingerprints stay in the kit's cache folder, and a failed run is never remembered. `gate --fresh` runs every step. See
  [the gate](docs/gate.md).

### Changed

- **`doc-tables` reads each mod's settings and Defs once a run**, not once a table: phobos-rimworld's run fell from 113 s to 19 s,
  with the same tables. Reading a mod's settings also no longer searches the whole text before each call for its name, which took
  time growing with the square of each file's length.

### Fixed

- **Nine of this kit's test files passed only when run after another one**: they never imported `support`, which puts the kit on
  the import path, and relied on an earlier file having done it. Each now imports it, so it passes on its own.

## [1.225.1] - 2026-12-10

**A version written as paragraphs has its entries again** (the owner's screen note of 10 Dec 2026 on D'thorga Companion's Changes
page, "Where are all the CHANGELOGs?").

### Fixed

- **Changelog versions written as paragraphs, with no bullet entry, showed "No entries"** and only their first line as a summary,
  on the Companion's Changes page and in `changes`, `history` and `installs`. Each paragraph under such a version is now an entry,
  found by its bold opening, and Show the code finds the commit that wrote it. A version with bullets reads as before. Companion
  0.166.0 to 0.169.0 and this kit's 1.220.0 to 1.225.0 were written that way.

## [1.225.0] - 2026-12-10

**Save sizes: how much room each mod takes, and what fills a save** (the owner's ask of 6 Dec 2026, "more fine-grained", for
D'thorga Companion's Save explorer; all four slices in one release, their choice). `rimworld-save mods` gives each mod its size,
its share of the save and how much of it is storage filters, biggest first, counting each byte once: a thing nothing holds counts
for the mod behind its kind, a pawn's gear in the pawn, and kept state and places on the world map less any thing inside them.
`--mod` opens one mod's kinds by size, with the size of one and its kept state by class. The new `parts` report names the save's
biggest parts with whose each is and what it holds, then walks the save a level at a time. **On the owner's PG19 (367 MB) it found
VFE Factory's 767 conveyors' storage filters were 154 MB, 42% of the save**, where the 6 Dec reading had put filters down to the
game's shelves; all nine D'thorga mods together take 2.9 MB. Underneath: xml-index measures every element path in bytes, the save
schema records where kept state, world places and storage filters start and end, and a game-free `xml_parts` and `sizes` serve any
XML save. **Kinds a mod makes in code** count for it while it is active (`made-in-code.json`, loose end A): Hospitality's guest
beds are no longer listed as left behind. Indexes made before this release rebuild on their next use. See
[rimworld-save](docs/rimworld-save.md).

## [1.224.0] - 2026-12-09

**Stored charge is never flattened by surprise: a new shared design rule** (owner, 9 Dec 2026, for every game). Where a battery is
modelled in reasonable detail, what draws on it switches off in order before it runs flat, keeping enough to start the engine or
recharge to the last; what keeps someone alive or safe while in use stays on with a warning; every switch-off is said, and comes back
on once charge recovers. Existing systems follow it when next touched. In [rules/designs.md](rules/designs.md#stored-charge-is-never-flattened-by-surprise).

## [1.223.0] - 2026-12-09

**Honest data, not dice: a new shared design rule** (owner, 9 Dec 2026, by card, for every game). What happens in a world follows
from facts the game holds, never from a roll, wherever the game holds the data; an exception names its strong, valid reason beside it,
in the design record and by the code. Existing dice follow it when next touched. In [rules/designs.md](rules/designs.md#honest-data-not-dice);
first applied in phobos-rimworld's living economy record.

## [1.222.0] - 2026-12-09

**Workshop gallery pictures, in a local plan before sending.** Show the current gallery, choose its whole order, add or
remove images, and send pictures alone or with a version through the Steam client; SteamCMD explains why it cannot.
Smaller copies show their paths and original/sent sizes before a send, with originals preserved, a check for changes on Steam,
and receipts. The game-free command accepts paths from every screenshot source; Companion supplies the picker.
See [gallery pictures](docs/workshop-publishing.md#gallery-pictures-12220), including Valve's limits and the optional FFmpeg setting.

## [1.221.0] - 2026-12-08

**A batch run never hangs in silence** (the owner's screen note of 8 Dec 2026 in D'thorga Companion, "It keeps stalling here",
on Send several at once). The batch built before its first upload with a command that rebuilt every project, showed nothing while
it did, and had no time limit, so a build waiting on another build's lock looked like a frozen bar. Now a build command part
`"{mods}"` becomes every mod of the batch, for one build of just those; a build over 10 minutes (`upload.BUILD_SECONDS`, an agent
default) is stopped and fails its mods with the reason; each step (building, release notes, preparing, waiting for Steam) is said
and shown; and every run writes its lines as they happen to a log under `%LOCALAPPDATA%/phobos-modkit/batch-runs`
(`PHOBOS_BATCH_LOGS`), the newest 30 kept.

## [1.220.0] - 2026-12-08

**A watch marked as read: `patch_watch.mark(text, watch_id, day, seen=None)`** (D'thorga Companion's Patch watch page, its
"Mark as read" button). It gives `config/patch-watch.json`'s text with one watch's `checked` moved to the day, and each match seen
set aside in its sign's `ignore`, so the watch reads "waiting" again. A stable library name (77 now).

**Agents publish GitHub releases themselves: a new rule in `rules/every-session.md`** (owner, 8 Dec 2026: "It needs to be recorded
somewhere that you, Claude, have authorization to publish releases"). Tag, push, wait for every check, publish the drafted release
by the repository's own release document, and tell the owner which version is out; never a go asked for. Keys, secrets and Steam
Workshop uploads stay out of it.

## [1.219.0] - 2026-12-08

**Our patches waiting on another mod gaining a feature: `patch-watch list --root REPO`** (phobos-rimworld's decision
`patch-retirement-watch`, the owner's answer "Build the page", 8 Dec 2026).

### Added

- **patch-watch**: a repository's `config/patch-watch.json` lists each patch that exists only because another mod lacks a way to say
  something in data, with **signs** that would show the feature arrived: a type or field in its assemblies, or words in its XML. The
  command reads the mod's own files on this PC, for any game whose mods the kit reads, and says per watch whether a sign appeared,
  or whether the mod changed since a person last checked. It only reads; a sign is a lead, never a verdict. `patch_watch.load`,
  `look` and `WatchError` are stable library names, for D'thorga Companion's plugin.

## [1.218.1] - 2026-12-08

### Fixed

- **An order rule no longer judges the first event a trimmed saved history kept** (`test-pass`): a vehicle's event log keeps its newest
  events only, so its oldest kept one may have lost what came before it. phobos-rimworld's test row 69 flagged an M1A2 whose log
  began with "too weak", its warning trimmed away. A later refusal with no warning is still found.

## [1.218.0] - 2026-12-08

**The new-mods review knows our by-name readers, and writes a record: `mod-review review --defs --repo ROOT`, and
`mod-review record --out FILE --apply`** (the design's steps 6 and 7, phobos-rimworld's `docs/development/mod-review-tool.md`; the
owner's "you are welcome to complete the three, remaining, things", 8 Dec 2026).

### Added

- **Tied by code**: the types the repository's C# names by string (the kit's target scanner, plus a type looked up alone with
  `TypeByName`) that a mod under review defines in its own assemblies. **Already tied** now says yes for them: on the owner's setup
  VehicleRaid Framework, tied only in C# (five of its types), the transport helicopters and the VTOL framework.
- **Namesakes**: a mod's own type with the short name of one our code reads from another mod, the way a framework that takes other
  mods' mechanics over shows (the first review's NF1 to NF3). On the owner's setup it named the VTOL framework's `VtolVehiclePawn` and
  the C-130's flare dispenser; both were checked against the code and are not faults, so `namesakesChecked` in the repository's
  `config/mod-review.json` marks a checked one with its reason. A mod's settings or entry class is never counted.
- **Read by name, but gone from the Defs once XML patches ran**: with a patched-Defs file, the types our code reads by name that a
  mod's own Defs name and no patched Def does.
- **`record --out FILE [--apply]`**, a report of its own (it writes, with `--apply`): the review as a dated record skeleton in the
  layout of the first review, refusing a file that exists.

### Changed

- `games/rimworld/mod_review.defs` returns a third value, `{"replaced": [...]}`.

## [1.217.0] - 2026-12-08

**The new-mods review reads each mod's Defs and XML patches, switched-off mods too, and gives tie-in hints: `mod-review review
--defs [--repo ROOT] [--dump FILE]`** (the design's steps 3 to 5, phobos-rimworld's `docs/development/mod-review-tool.md`; the
owner's "let's do Step #3 through #5", 8 Dec 2026).

### Added

- **`--defs`**: a defs index of the active list plus every mod under review, built from a copy of the list in the kit's cache
  (`mod-review-defs`), never the game's own `ModsConfig.xml`. Per mod: its Defs and XML patches, the Defs it defines that one of the
  `--ours` mods defines too and which one loads, its XML patches on theirs and theirs on it (one row a Def, its operations counted), and
  how many Defs of mods before it it replaces. On the owner's setup the first run read 360-odd mods' Defs; the Supplemental Framework
  for VTOL Vehicle and the transport helicopters show the Defs D'thorga Patches and D'thorga Vehicles patch.
- **The patched-Defs file by mod** (step 4): how many of each mod's Defs the running game wrote, so a mod that was off then shows none,
  and a note when the file is older than the newest mod under review.
- **Tie-in hints** (step 5), with `--repo ROOT`: the topic tags in that repository's `config/mod-review.json` (`topics`), the Def types
  and classes of its mods' a mod names (`ourNamespaces`), and **Already tied** for a mod their About.xml or LoadFolders.xml names. A
  hint is a lead to read, never a verdict. The Harmony result keeps each mod's target types (`types`) for these words.

## [1.216.0] - 2026-12-08

**The new-mods review reads each mod's Harmony patches, switched-off mods too: `mod-review review --harmony`** (the design's step 3,
phobos-rimworld's `docs/development/mod-review-tool.md`; the owner's word of 8 Dec 2026, "tool by the Companion session").

### Added

- **`--harmony`**: each mod under review, switched on or off, has its Harmony patches read through the game's code reader (RimWorld's
  `games/rimworld/mod_review.py`, on the .NET patch reader), with its assemblies chosen as the game would load them with the active
  list plus that mod. A new section, **Methods yours patch too**, lists every method it patches that one of the `--ours` mods also
  patches, prefixes that may skip the original first. A game with no code reader says so in words. On the owner's RimWorld setup it took
  3 s for 26 mods: the Supplemental Framework for VTOL Vehicle has 255 patches, the first review's figure, 37 of them on methods ours
  patch, among them prefixes that may skip on `CompVehicleLauncher.CanTarget`, `.Launch` and `.CanLaunchWithCargoCapacity`.
- **The review's names in the library API** (`docs/library-api.md`): `mod_review.main`, `survey`, `accept` and `ReviewError`, and
  `games.mod_list_game` and `mod_list_adapter`, which D'thorga Companion's own mod-review plugin imports. 73 stable names.

## [1.215.0] - 2026-12-08

**The new-mods review: `mod-review`** (the owner's request of 7 Dec 2026 for the review they ask for every few days to be one
command, and their word of 8 Dec 2026: "tool by the Companion session"; designed in phobos-rimworld's
`docs/development/mod-review-tool.md`, steps 1 to 3 in part).

### Added

- **`mod-review review | baseline | accept`** ([mod-review](docs/mod-review.md)), game-free on the mod-list adapters: what is new
  (switched on or off), switched on, switched off, updated on Steam or gone since the last accepted review, and each mod's health
  **judged as if it were switched on** (an off mod at the end of the list, an on mod against the list without it), keeping only the
  problems it adds: needs, load order, incompatibilities and, with `--known`, the feeds' known problems, which today fire only when
  every mod they name is on. `--online` asks Steam's public Workshop API once about every item; `--ours PREFIX` lists the
  repository's own mods apart. **`accept --apply` writes the baseline**, `mod-review/<game>.json` in the kit's cache, and nothing
  else; before the first accept, mods first seen on or after `--since` (default 7 days) count as new.
- **Checked against the first review** (phobos-rimworld's `new-mods-review-2026-12-07.md`, made by hand from about twenty tool runs).
  On the owner's RimWorld setup `review --since 2026-11-24 --ours phobosdthorga.` took under 2 s and found 12 of the record's 14
  mods newly switched on, and all 5 of its newly subscribed but off. **The 2 it missed** (Ascension Megacorp, Intimacy) were first
  seen on 23 Nov, the day the record's list was kept: a date cannot split a day. **The record's switches** (Radio Framework switched
  on, Research Commission switched off) need an accepted baseline, which the first review had in the committed list. Its health
  matched the record's: no missing need or load-order break among the switched-on mods; for the off ones, Delta-V needs Launch into
  empty space (also off), Launch into empty space declares 1.6 only, and VehicleRaid Framework would load in the wrong place among
  RimThunder's mods.
- **A second game.** Project Zomboid's adapter runs the same review (new and switched mods; it keeps no record of Steam's update
  times yet). On this PC the game is not installed, so the run showed only that the path works.

### Fixed

- **A bool prefix applied by hand with `harmony.Patch` is read as able to skip the original** (`rimworld-patches`, the .NET patch
  reader), as an attribute's always was: it was always read as not skipping, which hid [LTS]Furnishing's prefix on
  `GenTemperature.GetTemperatureForCell` in the first review (its NF5). On the owner's setup it now shows "may skip the original".
  Only a patch method in the mod's own assembly can be read.

### Not yet

- Harmony patches and Def clashes for **switched-off** mods, patched Defs by mod, tie-in hints and our by-name readers (the design's
  step 3 remainder to step 6) follow in later releases.

## [1.214.0] - 2026-12-07

**Search, overview first: `search`** (the owner's request of 21 Nov 2026 for "some sort of global, search functionality", and their
word of 6 Dec 2026, "Go ahead with Search in a fresh session"; for D'thorga Companion's Search page).

### Added

- **`search sources | build | overview | group | all`**, every report `reads` with the new `search` surface: everything the tools
  read for a game, counts by source and by mod first, then one group's matches or every match, ranked
  ([search](docs/search.md)). Each source has one SQLite file in the kit's cache folder `search` (`<game>-<source>.sqlite`), with a
  words index (FTS5 `unicode61`, accents folded) and a letters index (FTS5 `trigram`, three letters or more, whole words first),
  ranked by bm25 with a name weighing 10, a name's parts 6, a label 4 and a description 1. `build` makes each in a temporary file
  under the cache's one-builder lock, stamped with what it was built from, and builds again only when that changed (`--rebuild`
  forces it), with progress lines. Filters `mod:`, `kind:`, `in:`, `id:` and `def:`; words of at most 300 characters.
- **Sources.** RimWorld's adapter (`games/rimworld/search.py`): the Defs as patched (the def index with the mods that define and
  patch each, and the patched label and description), the save (pawns, things by kind, factions, world objects), and `Player.log`
  grouped as `triage-log` groups it. Game-free: the mods' settings from a repository's `config/doc-tables.json` settings tables, at
  their file and line, and a game's log where the game-files table names one. A source a game lacks says so in words ("The tools
  cannot read Farming Simulator 25's data files yet.").
- **The heap reader's `types` request**: every type whose name, or a part of it, matches the words, with each type's owner; and
  **`look-serve`'s `search`**, adding the descriptions already read in the held snapshot (at most 50,000 kept), for the Companion's
  Search and the Explorer's find a kind by name.

**Credit:** filtering with `mod:`, `id:` and `def:`, and building the index once ahead, are ideas from ZIPender's Needle
([Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3834934844)); none of its code is used or read.

**Checked** against the owner's RimWorld (about 360 mods): the first build took 2 min 7 s (Defs 46,356 things in 89 s, the save
4,602 in 3.9 s, the log 2,475 in 5.9 s, settings 383 in 28 s); an overview answered in 33 to 41 ms ("steel": 397 matches;
"ste" as any letters: 6,156). Against Farming Simulator 25, which this PC lacks: all four sources said why in words. The heap
request against the test fixture.

## [1.213.0] - 2026-12-07

**Whether Workshop items are still on Steam, and starting over when they are not: `steam-publish on-steam` and `start-over`** (the
owner, 7 Dec 2026: "I deleted all of my mods from Steam for Rimworld so I could start over with the CHANGELOGs ... But Companion seems
to have no ability to detect when things are no longer there on Steam! Please rectify this").

### Added

- **`on-steam [MODS]`** reads Steam's public pages and says of each item "On Steam" or "Not visible publicly: deleted, or private",
  since those pages answer the same for both. **`on-steam --client`** (owner-press: Steam shows the owner playing the game while it
  asks) asks the running Steam client as the signed-in owner through ISteamUGC's details query (`Session.details`), which sees
  private items too and names a deleted item **"Gone from Steam"** (Steam's `k_EResultFileNotFound`, 9); any other code is "Steam did
  not say", never gone. Without a reachable client it says why and reads the public pages instead. Each way's latest answer is kept
  in the kit's cache. Run on the public pages against phobos-rimworld (its nine numbered items: not visible publicly) and
  phobos-ostranauts (six on Steam, four not visible); the client route against stand-ins
  ([Gone from Steam, and starting over](docs/workshop-publishing.md#gone-from-steam-and-starting-over-12130)).
- **`start-over MODS | --all-gone`**, writing only with `--apply`: for a mod whose item the owner's own Steam client named gone in
  the last 24 hours (agent default), for the number the catalogue still holds, it keeps a copy (catalogue entry, the game's ID file,
  the upload receipts) in `.local/workshop-start-over/`, then forgets the item number in the ID file as `workshop.json`'s `idFile`
  defines it (`item_forgotten`) and clears the catalogue's `itemId`, `uploadedVersion` and `uploadedVisibility`, so the next upload,
  alone or in a batch, makes a new private item. Changelogs keep their Released marks. A new layout key, `startOver`, names the folder.

### Changed

- **A gone item is not live**: `pending` rows carry `onSteam` (the last reading's word) and no longer count a gone item's update as
  due; `batch-plan` leaves it out ("start it over first") and `upload --update` refuses it.
- **`pull`'s note on an item the public cannot see** now reads "Not visible on Steam to the public: deleted, or private" and points
  at `on-steam --client`.

## [1.212.0] - 2026-12-07

**The look after a power cut opens only files written near the cut** (the owner's choice by card, 7 Dec 2026).

### Changed

- **`zeroed check` and `restore` open only files whose time falls near a cut Windows recorded** in the days they reach back:
  from 30 minutes before Windows last noted it was running to when it came back, for each cut (`power_cut.cut_windows`; power-cut's
  own `--before` default, an agent default). A file a cut damaged was being written when the power went, so its time is at or
  before the cut; the margin is wide because a folder listing's time can lag a write while a program holds the file open. With no
  cut recorded in those days, every file written in them is opened, as before; files git sees as changed are opened whatever their
  time. `data.windows` lists the windows. Every folder is still listed: a folder's time cannot say nothing below it was written
  over. On the owner's PC, `check --days 4` took 778 s before and 18 s after; the old look's 565 findings were all empty files
  written away from either cut, and neither look found any near the 3 Dec or 6 Dec cuts
  ([Near the cut](docs/zeroed.md#near-the-cut-12120)).

### Added

- **`zeroed check --whole-days`** (and `restore`) opens every file written in those days, not only those near a cut.

## [1.211.0] - 2026-12-07

**The Mods page remembers by commit: `installs status` keeps its slow answers by what they depend on** (the owner's choice by
card, 7 Dec 2026).

### Changed

- **`installs status` keeps the settings changes and each changelog's entry commits in the kit's cache**, each with a digest of
  what it depends on (the settings: the command, the installed commit, HEAD and every changed or new file with its size and time;
  a changelog's commits: the newest commit that touched it and its size and time), so a commit or an uncommitted edit works the
  answer out afresh. **It asks git once a run where it asked per mod or per project**: one `git diff` per installed commit for
  every project's `rebuilt` check, one `git status` and one `git log` per installed commit for `uncommitted` and `commitsSince`, one
  walk of the history for the changelogs. Each shared answer is the one the per-mod question gives, which is asked instead where
  they could differ. On phobos-rimworld: about 14 s before, 3.3 s with nothing changed, 12 s with nothing kept yet; git and the
  settings command ran 116 times before and 25 after; the whole `--json` output was the same before and after
  ([Answers kept by what they depend on](docs/installs.md#answers-kept-by-what-they-depend-on-12110)).

### Added

- **`remembered.Answers`**: answers kept in the kit's cache, one SQLite file per repository, each with what it depends on.

## [1.210.0] - 2026-12-07

**Several mods at once: `steam-publish batch-plan` and `batch-run`** (the owner, 7 Dec 2026: "some method of publishing and
updating ALL or MULTIPLE mods in one go, with appropriate warnings and such", and their cards of the same day).

### Added

- **`batch-plan`** (reads) says, for each mod in publication order, whether it goes up, how, and why it is left out: work not
  committed or not pushed, a library Steam has at an older version that is not in the batch, a hold, and the two checks the owner
  made settings, an installed copy that differs from the repository (on by default) and test rows for its version with no verdict
  (off by default). **`batch-run`** (owner-press) plans again, refuses a plan other than the one said yes to (`--expect`), and sends
  each mod through `upload`, libraries first; a failure skips only the mods that need it. `--public` makes the batch's items public;
  new items still go up private. Checked with plans and what-if runs on phobos-rimworld and phobos-ostranauts. First tagged v1.208.0 on a line beside main, before 1.209.0 reached it; that tag stays where it is, and this is the same change on main
  ([Several mods at once](docs/workshop-publishing.md#several-mods-at-once-12100)).

### Changed

- **`stage.package_blockers`** holds what stops a package going up, for a candidate and a batch's plan alike.

### Fixed

- **`tests/test_steam_manifests.py`** writes its Windows paths with doubled backslashes (the same strings): `"\A"` is an invalid
  escape, which failed the gate under `-W error` from 1.209.0.

## [1.209.0] - 2026-12-07

**Steam's own textures are left alone, and notes beside the code need no build** (the owner's cards of 7 Dec 2026 on needless
compiling and encoding).

### Added

- **steam_manifests.shipped_files**: the files a Workshop item ships, read from Steam's manifest of it (appworkshop_<app>.acf, then
  depotcache). Game-free.

### Fixed

- **rimworld-textures never shortens a .dds the Workshop item ships**, and status lists such a file as shippedUnpacked, not unpacked.
  Steam put its own copy back each time, so Adaptive Ideology Storage and Warehouse Storage, which ship their encoded textures, were
  flagged and encoded again after 40 of the owner's 63 encodes since 20 Nov.
- **installs status: a project needs a build only when a build input changed** (.cs, .csproj, .props, .targets, .resx, .json in its
  folder), not a note beside the code such as its AGENTS.md.

## [1.207.0] - 2026-12-07

**Screen checks judge by shapes where scikit-image is installed** (the owner's card of 6 Dec 2026, "SSIM for screen checks", and
their go of 7 Dec: "You may go ahead with the SSIM picture check too").

### Added

- **`game-runs screens` decides by SSIM when it can**: `png.likeness` (scikit-image's structural similarity, on grey copies a quarter
  the size) beside the share of pixels, in a new Alike column. A screen is the same while its likeness is at least the run kind's
  `likeness` (default 0.99, an agent default from measurements). Measured on a 1280x720 screen of text: smoothing 0.997 and a
  brighter picture 0.996 pass, where the pixel count called the smoothing 9.4% changed; five reworded lines (0.967), a panel gone
  (0.955) and a one-pixel shift of the whole screen (0.944) are changes. The panel gone was 0.35% of pixels, which the pixel rule
  passed. At full size SSIM ranked smoothing (0.953) below the reworded lines (0.961), so the shrinking is what makes it work. A row
  where the two measures disagree says why. Without scikit-image the pixel rule stands, unchanged.

## [1.206.0] - 2026-12-07

**No "untested" labels, in any repository** (the owner, 7 Dec 2026: "I do test things, I'm just really bad at reporting it").

### Changed

- **`rules/every-session.md`**: the testing rule keeps its honesty (never claim a test the owner has not reported) and now forbids
  the labels. Nothing is written as "untested", "not yet tested" or "partly tested" in a changelog, Workshop page, README, About
  file, guide, record, reply or Companion page. A test row with no verdict means no verdict given, never "untested".
- **`rules/changelogs.md`**: a mod's changelog records what a player needs and no longer whether it is tested.

## [1.205.0] - 2026-12-07

### Added

- **words points at a placeholder alone in brackets** (`bracket-hole`; phobos-rimworld's radio-mail-answers.md, MA5): a text such as
  "Our trader ({TRADER}) has most of this" with no other text holding the same words without the brackets. When the value is empty
  for some things, as the game's settlement traders' labels are, players read "Our trader ()". A report, never a gate failure.

## [1.204.0] - 2026-12-06

**Flame graphs of a recording's time** (the owner's card of 6 Dec 2026, "Both": a whole recording per thread, and Callers drawn
as one).

### Added

- **rimworld-perf `flame`**: one thread's time as a flame graph, the main thread unless `--thread` names another, with its boxes
  in a table (each a method with its owner, depth, time and share) and every thread listed. Boxes under half a percent of the
  whole are gathered into one "smaller" box beside their neighbours.
- **rimworld-perf `callers` draws its paths as a flame graph too**: the call paths from the thread's start to the method, cut at
  its outermost call, as `callers` already counts them.
- **A chart of kind `flame`** in reports (`report.Flame`, `report.FlameBox`): a tree of boxes with roles and refs, an indented
  list in Markdown (docs/manifest.md). `sampling.Recording.flame` builds one from any samples; `sampling.short_method` names a box
  by its type and method, keeping a generic's dots inside its brackets.

## [1.203.1] - 2026-12-06

### Fixed

- **crash-dump takes the copy of a crash that has a crash report**: RimWorld 1.7's crash zip came 11 s before Windows' own dump
  of the same crash, and "newest" picked Windows' dump, which has none. A copy with a report written up to two minutes before
  the newest is now taken as the same crash and read instead.

## [1.203.0] - 2026-12-06

**crash-dump reads .NET's crash report, which names every thread's methods** (the owner, 6 Dec 2026, after a RimWorld crash read
by hand: "yes, teach the crash tool to read that report").

### Added

- **crash-dump reads createdump's crash report** (`DUMP.crashreport.json`) beside a dump, inside a crash zip (`crash-dump
  FILE.zip`), or on its own: the failing thread's methods, innermost first; whether any other thread was running .NET code
  rather than waiting; and the .NET exceptions the threads held. A small dump alone named none of these. New module
  `crash_report`.
- **`--also FOLDER`** looks in a program's own crash folder too, for the newest crash and for `--list`; its dumps and zips count
  as `--program`'s.
- **Heap corruption gets its warning**: found where memory is freed, not where it was damaged.
- `games.rimworld.paths.crashes_path` (setting `rimworldCrashesPath`, `RIMWORLD_CRASHES_PATH`): 1.7's `Crashes` folder, for
  phobos-rimworld's `scripts/crash-dump.py`.

## [1.202.0] - 2026-12-06

**Screens are compared about twenty times faster with Pillow and numpy** (the owner, 6 Dec 2026, of the offer to install them:
"yes please"; both were already installed in their Python).

### Changed

- **`png.files_differ` uses Pillow and numpy when both are installed**, by the same measure as the kit's own reader (alpha left out,
  grey spread over all three colours, 24/255 threshold): 0.19 s against 3.9 s for a 2560×1440 picture. Without either it reads
  as before. `png.fast()` says which way it takes; tests check both ways agree on every filter, RGBA and grey.

## [1.201.0] - 2026-12-06

**What counts as a strong reason to hide a button** (the owner's answers by card, 6 Dec 2026, in phobos-rimworld's sweep of every
button).

### Changed

- **rules/designs.md names the strong reasons**: gear the thing lacks, a state it is not in where the partner button shows, and a
  feature switched off in the settings stay hidden, beside a thing that cannot exist in the game and a thing not the player's.
  Existing buttons were swept on the owner's word, so the rule no longer waits for each to be touched.

## [1.200.0] - 2026-12-06

**What is possible stays in view** (owner, 6 Dec 2026, after a caravan button in phobos-rimworld vanished once its part was fitted
and read as a fault: "Never hide what is possible unless there's a strong reason for doing otherwise").

### Changed

- **A new shared rule in rules/designs.md**: a button, order or option the player could use stays in view, greyed out with its
  reason, when it cannot be used right now. Hiding one needs a strong reason, written beside the code. Existing buttons follow it
  when next touched.

## [1.199.0] - 2026-12-06

**Questions the owner raises in the Companion** (the owner's answer on the Decisions page, 6 Dec 2026: "The Companion keeps the
question; a session writes it"). Not yet tested on screen.

### Added

- **decisions raise** keeps a question the owner raised, from a finding on the Companion's Code health page, in
  `raised/<repository>.jsonl` beside the answers in the Companion's folder; nothing in the repository changes. **decisions list**
  shows it at once, marked RAISED, with two options (put it right, or leave it and say why), and it can be answered like any other.
- **decisions settle** is for the agent session that writes a raised question into the repository's `config/decisions.json` with
  the same id: the Companion then stops listing its own copy, and an answer already given carries over.
- **The shared rule on decisions** says so: a RAISED question is written into the file with its id and the agent's lean, then
  settled.

## [1.198.0] - 2026-12-06

**The editor link ready to install, and buttons in Visual Studio** (the owner, 6 Dec 2026: "Let's put pygls into the installer. We
can also follow along on every page and put buttons into Visual Studio. If possible, we package it as a ready-to-go, installable
thingy"; `docs/editors.md`). Not yet tested on screen.

### Added

- **lsp runtime** fills an installer's runtime folder: the wheels the language server needs, pinned by file and sha256
  (`lsp/wheels.json`: pygls 3.0.0 and the four it asks for), unpacked into `site/`; and both editor add-ons built into `editors/`
  with a list of what each file must be. D'thorga Companion's installer runs it.
- **The Visual Studio add-on (0.2.0) has a button for every action**: a D'thorga toolbar, the five most used in the editor's
  right-click menu, an Extensions, D'thorga menu, a What to do here dialog of big buttons, and a D'thorga: Here window like VS
  Code's panel. Go to where it's declared, Show every place, List what this file holds and Find by name ask the language server,
  so they work in C# files too. No keys were added.

### Changed

- **Both add-ons find a Python by themselves**: the Python setting; else a Python with pygls when the open folder has the kit; else
  D'thorga Companion's own Python and kit, from `editors/runtime.json` in Companion's folder; else as before, saying to install
  Companion. The log says which and why. `lsp check` names Companion's Python.

## [1.197.0] - 2026-12-06

**Pictures of each screen, taken by the game on a copy of a save, and compared with the accepted ones** (phobos-rimworld's GR3 and
GR4; the owner's go of 6 Dec 2026, "The very latest save should be good enough, and let's proceed with these slices").

### Added

- **game-runs standard** copies one of the player's saves, the newest by default, into the kit's cache as the standard save the
  screens run loads; the player's save is only read. RimWorld's adapter lists the saves and puts the copy in a run's own data folder.
- **A kind of run may load the standard save and open screens** (`"save": true`, `screens`, one line each), and may name the mod lists
  it runs with (`"mods": ["all"]`). The run's request (`request.txt`) tells the game the save and the screens; what it took and passed
  over comes back in `screens.json`, its pictures beside the run's result. A save that did not load is a finding.
- **game-runs screens** compares each picture with the accepted one at a small tolerance: unchanged, new, passed over, changed while
  its code changed, or changed while its code did not. **accept** and **flag** are the owner's answers; **publish** puts accepted
  pictures at their docs paths and offers Workshop ones on the Picks page.
- **png**: PNG pictures read with the standard library alone (8-bit grey, RGB and RGBA), and the share of pixels two of them differ by.

## [1.196.0] - 2026-12-06

**How deeply each thing is modelled, as a list a tool keeps whole** (phobos-rimworld's FDP5, slice 25 of its 6 Dec 2026 round).

### Added

- **effects depth** lists every thing a repository's effects table finds (fittings, tunes, an upgrade tree's nodes) beside the depth
  a second table gives it (full, partial, flat or nothing, or whatever levels the repository names), with what is not judged yet and
  what was judged but is found nowhere now. The effects table names the depth table under depth; a kind's subjects path makes an
  upgrade tree's nodes subjects of their own. It never fails on a judgement. docs/effects.md says the shape.

## [1.195.1] - 2026-12-06

**The first night's start-up check, read right** (night 27, 6 Dec 2026). Both runs reached the main menu; the whole-list run blamed
D'thorga Water Tap for another mod's missing water bottle, and both missed a real fault of ours.

### Fixed

- **A file listed under "Possible Matches" no longer counts as the mod at fault** (`rimworld-log`, and so `game-runs`): for a name
  the game could not resolve, it lists every file that mentions the name, so their clues are now "match", never "source" or "file".
  A Def that failed to load still names its own file as before.
- **A run loads the game with the player's own mod settings**: every settings file of the Config folder is copied into the run's
  data folder. With Dubs Bad Hygiene at its defaults, its water bottle was gone, which no game the player plays has shown.
- **A finding names its mod from a package ID of ours in its message** ("Mod PhobosDthorga.RadioFramework has multiple ..."), so an
  upload is refused only for that mod.

## [1.195.0] - 2026-12-06

**A start-up check's findings are only ours, each put on its mod** (the owner's answers of 6 Dec 2026 to the two choices GR1 left).

### Changed

- **Only a message with one of our marks is a finding, in a run of our mods alone too** (the owner: counting any error "is going
  to fail 100% of the time otherwise"). An error without a mark is counted among others' errors.
- **A finding's mod is worked out from the code that failed** (the owner agreed with the lean): an assembly on its stack that an
  installed mod of ours ships (`PhobosRadio.dll`) names that mod, besides a file in its folder. So a Workshop upload is refused only
  for the mod at fault; a finding that names no mod still refuses every mod the run loaded.

## [1.194.0] - 2026-12-06

**The game can be started by the tools to check itself at start-up** (GR1, the owner's go of 6 Dec 2026: "Yes, start building GR1").
The owner's cards chose the start-up check first, run from the night queue when stale, our mods alone each time and the full list
weekly, and a fault giving a note and a refused release, never a failed gate. Not yet run against the real game: its first run needs
D'thorga Framework with the run harness installed.

### Added

- **`game-runs`** ([docs/game-runs.md](docs/game-runs.md)): `take` starts the game on a data folder of its own in the kit's cache
  (the player's mod list and settings copied in, the sound off), waits for it to write `run.json` and close itself, and reads its log
  for errors and warnings of ours; `take --stale` takes only the runs that are due (ours when an install of ours or the game's build
  changed, the whole list weekly); `list` says each run's state and findings, and `list --gate` gives one line per finding for an
  advisory gate step. Each result is kept in the cache, with a line in a history file, for the Companion's page to come.
- **The log guard** (`log_guard`): before a run the tools start, the player's own logs are copied aside, and afterwards put back
  exactly, times included, with the run's own log kept beside its result. A guard stopped half-way (a power cut) is put right by the
  next one. RimWorld writes Player.log in the player's folder whatever it is started with, so without it every run replaced the
  player's log.
- **RimWorld's adapter can start a run**: our mods alone in the player's own order with everything they need, a data folder of the
  run's own, and the argument that points the game at it (`-savedatafolder`).

### Changed

- **A Workshop upload is refused while a game run's finding stands** (`steam-publish`): the last run that loaded that version of the
  mod found an error or a warning of ours, or never reached the main menu. It clears once a later run of that version is clean.
- **`pictures take` keeps the player's log, saves, settings and mod list**: the game runs on a data folder of its own in the staging
  folder, as a game run does, and under the log guard, with the run's own log kept in the staging folder's `logs`. Before, a run that
  crashed could have had RimWorld reset the player's own mod list (its "reset the mod list after a crash" setting).

## [1.193.0] - 2026-12-06

**D'thorga Companion's look after a cut is power-cut's look** (the owner, 6 Dec 2026: "Yes, have Companion auto-run it after a cut").
The Companion already ran `zeroed check` by itself once after each unexpected shutdown (since 1.138.0), and did on 6 Dec, 40 minutes
after the seventh cut; so rather than a second look beside it, `zeroed` now finds all that power-cut finds, and one judge serves both.

### Changed

- **`zeroed check` finds what power-cut finds**: empty files of kinds that hold something, files wholly or partly of zero bytes and
  PNGs cut short (no longer only files wholly of zeros), in power-cut's places (each repository's worktrees and submodules, the games'
  own places, the kit's cache and agents' notes, with the kit's build folder and the Companion's data as before), and every file git
  sees as changed whatever its age. Each row says what is wrong (`what`) and, for a file claimed on the claims board, who was writing
  it (`claimedBy`); its other fields keep their names, so the Companion reads them as before. Its own narrower finder is gone.
- **`zeroed restore --apply` writes back any damaged file git keeps a whole copy of**, not only wholly zero ones; still only on
  `--apply`, and only while the file is still damaged.
- **power-cut's whole look counts as a check for `zeroed status`**, so the Companion does not look again after one.
- **power-cut says what each damaged file is** (`kind`, `restorable`, `repository`, `size` and `changed` in its JSON, the kinds
  `zeroed` always named) and reads the kit's build folder too.

### Fixed

- **power-cut is fast enough to run by itself**: the dates come with the folder listing, as `zeroed` always did, instead of one
  question to Windows per file (the Workshop's copies took over eight minutes; now about four seconds); a binary file is judged by its
  first bytes; and `zeroed`'s look does not parse JSON and XML for "worth a look" lines nobody is shown. A whole look over every place, after three days of work, took about four minutes on the owner's PC, three of them in the kit's shared build folder (33 GB of builds).
- **git's own small files are judged**: a zeroed `.git/HEAD` was passed over as maybe zeros by design.
- **A repository serving several games is read once**: the games list names phobos-modkit for five games, and 1.191.0 would have read
  it five times.

## [1.192.0] - 2026-12-06

### Added

- **`power-cut` reads the claims board** (phobos-rimworld-a9's idea, 6 Dec 2026): a claim that names a file
  (`phobos-rimworld docs/development/x.md`, or a top-level `AGENTS.md`) marks that file as one a session was writing at the cut. It
  is read whatever its age, and when damaged the report names the session that claimed it, which has the work to write it again.
  Versions and test rows on the board are left alone.

## [1.191.0] - 2026-12-06

After the seventh power cut in six weeks, a tool that finds what a cut damaged (the owner's card, 6 Dec 2026: "Yes, you build it"),
from two sessions' scanners proven against that morning's cut. Guide: [docs/power-cut.md](docs/power-cut.md).

### Added

- **`power-cut`**: the cuts Windows recorded (`--cuts`, from event 6008's own binary time, so any date format reads), and every file
  changed since a little before the last one that came back empty, wholly of zero bytes, with a long run of them, or as a broken
  PNG, across every repository on the games list with its worktrees, submodules and ignored build outputs, the games' own places,
  the Companion's data and claims board, the kit's cache and the agents' notes; `git fsck` on each repository. Reads only, and says
  for each damaged file how it comes back: a build output is deleted and built again, never restored.
- **RimWorld's adapter names its own places** (`places()`: installed mods, Workshop copies, saves, settings), for any tool that must
  look at a game's own folders.

### Fixed

- **`editors/vscode/package-lock.json` agrees with the version again**: 1.190.0 left it at 1.189.1.

## [1.190.0] - 2026-12-06

Every action of the Editor Link has a button, and its keys come in two sets (the owner, 6 Dec 2026: shortcuts that span the
keyboard are hard, and their keyboard needs Fn for every F-key; "two types of shortcuts ... toggleable in settings"). Record:
[docs/editors.md](docs/editors.md#buttons-for-everything-and-two-key-sets-1190).

### Added

- **The D'thorga panel in VS Code**: what the cursor is in, where it is declared, every place that names it, its history and the
  file's findings, each a button, with every action labelled under Things to do. The server answers it through `dthorga/here`, and
  says when a folder is read through `dthorga/state`, shown in the status bar.
- **Buttons on hover cards, a D'thorga button at the top right of each file, and one labelled menu** from there, the status bar
  and the right-click menu.
- **The Editor Link's Keys setting**: Usual keys (VS Code's own, the default) or Easier keys, Alt and a letter on the left of the
  keyboard, never Fn or an F-key (the owner's choice by card); a test holds the easier set to that.

## [1.189.1] - 2026-12-06

### Fixed

- **doc-tables' game-version table gives the whole build** ("1.7.5028 rev893", from RimWorld's Version.txt through the adapter's new
  `game_build()`), not the version ModsConfig.xml keeps ("1.7"), and names the game's own content by its folder (Core, Royalty)
  where its name is only its package ID.
- **`doc-tables --advisory` builds only the advisory tables**: it built all of them, about two minutes in phobos-rimworld, for a
  gate note that needs one.

## [1.189.0] - 2026-12-06

A reference page's game version filled in by doc-tables, so it cannot go stale unseen (the owner, 6 Dec 2026, of a row that still
named RimWorld 1.6 weeks after 1.7: "perhaps that previously stale row can be updated alongside our own version numbers").
Guide: [docs/doc-tables.md](docs/doc-tables.md).

### Added

- **doc-tables' `game-version` kind**: the game installed on this PC, its version and its own content (its expansions), through
  the game's mod-list adapter, so any game the kit reads has it. Where the game is not found the table is kept as written, so a
  PC without the game, or a machine in the cloud, never fails on it.
- **Advisory tables**: a table marked `"advisory": true` in `config/doc-tables.json` is listed as a note when out of date, never a
  failure, as a game update changes it without a commit; `doc-tables --advisory` reports only those tables, one line each, exit 1
  when one is, for a gate step marked advisory (1.187.0). A doc's state reads "out of date (advisory)" when only such tables changed.

## [1.188.0] - 2026-12-06

The pictures taken by one command (the owner's card of 6 Dec 2026 for the D'thorga UI kit: "the game takes them", and "we might even
be able to roll it in with the GPU queue at night"). Guide: [docs/pictures.md](docs/pictures.md).

### Added

- **`pictures take --root REPO --set NAME --apply`**: starts the game a set names (`game`) with the argument that starts its
  picture run (`argument`, `{folder}` for a staging folder in the kit's cache), waits for the game to close itself, and copies the
  pictures it wrote into the set's folder. Without `--apply` it says what it would start; refused while the game runs. It uses the
  graphics card: only on the owner's word, or in the night queue.

## [1.187.0] - 2026-12-06

A gate step that reports and never fails, so the gate can show pictures older than their code at every run (the owner's card of
6 Dec 2026 for the D'thorga UI kit: "the gate reports stale pictures but never fails"). Guide: [docs/gate.md](docs/gate.md#the-step-list-configgatejson).

### Added

- **Advisory gate steps** (`"advisory": true` in `config/gate.json`): an error exit shows the step's last lines under "Note" in the
  report and counts as noted, never failed; the gate still passes, and its count line says how many steps have a note.
- **`pictures list --gate`**: one line per set that is not fresh (what is wrong and how to take them again), and exit 1 when there
  is one, for an advisory step.

## [1.186.0] - 2026-12-06

Whether the pictures a game takes of our own screens are older than their code (the owner, 6 Dec 2026, on the D'thorga UI kit's
gallery: "the game takes them, the gate checks"). Guide: [docs/pictures.md](docs/pictures.md).

### Added

- **`pictures list --root REPO`**: each set of pictures a repository lists in `config/pictures.json` (its folder, the sources that
  draw it, how to take it again), with its state: fresh, stale (its sources were committed after the pictures were taken), changed
  but not committed, pictures missing, or never taken. It reads the `pictures.json` the game writes beside them; it only reads and
  never fails a gate, since pictures may lag behind the code for a while.

## [1.185.0] - 2026-12-06

What a save holds, counted for the right mod (the owner, 6 Dec 2026, after the save report listed D'thorga Patches' bomb parts as
left behind by a removed mod: "Yes, fix the report in phobos-modkit"). Guide: [docs/rimworld-defs.md](docs/rimworld-defs.md#what-the-index-holds).

### Added

- **Defs a patch adds whole** (`patch_def` in the Def index): an Add at the `Defs` root or an Insert beside a top-level Def, with
  the FindMod and Conditional around it. `rimworld-defs who` lists them under "Added whole by a patch". The index rebuilds once.

### Fixed

- **doc-tables' line in the README's command index** names what it fills now: settings, and the fact columns and cells of
  hand-written tables, as well as projects, Harmony patches and mod requirements.
- **`rimworld-save mods` no longer calls kinds a patch or the game makes "left behind"**: a kind a patch adds counts for that
  patch's mod, and techprints, psytrainers and neurotrainers for their research project's, psycast's or skill's mod. On the
  owner's newest save, "not in your mods now" fell from 51 kinds to 1. `thing` names a patch-made kind's mod too.

## [1.184.0] - 2026-12-06

The rest of the player guide's fact tables (the owner, 6 Dec 2026: "Script the rest of the hand-written tables too, please, if that
is possible"): figures in "Fact | Figure" tables, tables laid on their side, upgrade-tree weights, sizes and ranges. Guide:
[docs/doc-tables.md](docs/doc-tables.md#fact-cells-through-the-games-adapter-or-from-settings).

### Added

- **fact-cells' single cells** (`cells`): row, column, the thing and its fact, for a "Fact | Figure" table or one laid on its side.
  A column or cell may give a `format` (`{} chemfuel tank, {} a day`) to place several facts, or `each` to show each thing's value
  in turn (`52 kg, 64 kg`) where several would be combined into a range. A heading matches by its words, bold or not.
- **RimWorld's new facts**: `size` (`3 x 7`); `field:PATH|UNIT`, a number in a unit, divided first where the unit says `km/1000`;
  `refs:PATH`, names shown as their labels; and an ingredient given as a thing category.
- **An upgrade tree's nodes as things** (`UpgradeNode`, `<tree>.<key>`), for a table whose `types` asks for them: a fitting kit's
  weight or research read from Vehicle Framework's UpgradeTreeDef, with the tree's parents and our patches applied.

### Fixed

- **`find` never wraps a table already between another block's marks**: a second table whose heading starts the same way as a
  filled one above it is found, rather than the filled one taken again.

## [1.183.0] - 2026-12-05

The fact columns of hand-written tables, filled by a script (the owner, 5 Dec 2026: "Go, implement all of it", of the plan to have
a script fill the player guide's settings, recipes, research, costs, equipment and bomb tables). Guide:
[docs/doc-tables.md](docs/doc-tables.md#fact-cells-through-the-games-adapter-or-from-settings).

### Added

- **doc-tables' `fact-cells` kind**: a table stays written by hand, and the columns the config names (a cost, a recipe's inputs, a
  research project, a power draw, a weight, a setting's default) are filled from the files. Each row is matched to the things it
  describes by its words, or by name in the config; words after "; " in a filled cell stay the writer's. The check fails when a
  filled cell has drifted, a row names nothing, or a thing has no name to show.
- **RimWorld's facts** (`games/rimworld/def_facts.py`): Defs with their parents merged, `MayRequire` honoured, Defs our patches add,
  and what our patches set in other mods' Defs, read as a game with only the mods a table names would load them.

## [1.182.0] - 2026-12-05

What the kit knows, inside VS Code and Visual Studio (the owner, 5 Dec 2026: "I really like how VS Code and I guess, by extension,
Visual Studio, outlines your code and symbollically ties-in its informational services with everything else"; by card: all four
parts, all three slices at once, pygls, VS Code and Visual Studio built tonight and the other editors written down for later).
Record: [docs/editors.md](docs/editors.md). **Nothing here is tested in an editor on screen.**

### Added

- **`lsp serve`, a language server any editor can start**: an outline of Defs and keys, Go to Definition and Find References
  between data and code, hover cards (pictures a Def names too), a CodeLens of each thing's history, and the kit's findings as
  underlines that never block. It needs pygls, the kit's one Python library from outside the standard library.
- **`lsp check`**: whether the server has what it needs for a folder, and where an editor was last.
- **Follow along and Open in D'thorga Companion**: the server writes two small files in Companion's folder, where the cursor is and
  a place to open, for Companion 0.147.0.
- **D'thorga Editor Link for VS Code and for Visual Studio** (`editors/`): each starts the server and follows the cursor; Visual
  Studio 2022 17.14 or newer and 2026, VS Code 1.89 or newer.

## [1.181.0] - 2026-12-05

A page that lists a mod's settings by hand is held to the settings window (the owner, 5 Dec 2026, after phobos-rimworld's Radio and
Framework READMEs were found eighteen rows short: "build the settings-row gate check too, please").

### Added

- **`doc-tables` checks that a hand-written page names every setting the settings window shows**: a settings table's `listedIn`
  names the pages ([mod-settings](docs/doc-tables.md#mod-settings-through-the-games-adapter)), and the check fails for each setting
  one leaves out, by its label. A slider's label is found by its words around the number, and a cell such as "Tox gas: injures the
  eyes / burns the skin" names each setting it groups. Any game whose adapter reads settings gets it.

## [1.180.1] - 2026-12-05

### Fixed

- **`steam-publish update` writes each mod's release notes before it prepares it.** It was refused as stale for any mod with a new version,
  which is every mod it is for, unless the notes had been written by hand first.

## [1.180.0] - 2026-12-05

Required items on Steam are right from the first upload (the owner, after the first nine uploads from D'thorga Companion: "Are we able to
create a fix for the dependencies too?").

### Added

- **`steam-publish` finds which of a repository's own mods a mod needs from the mod's own file**, beside the catalogue's `requires`
  ([Required items](docs/workshop-publishing.md#required-items)). phobos-rimworld's radio mod told the game it needs the framework and the
  catalogue did not, so Steam was never told. RimWorld's game file says where its IDs are; another game needs one line.

### Changed

- **Update all runs a build that builds everything once**, not once for each mod.

### Fixed

- **An upload no longer leaves out a mod that has since gone up.** Seven mods were sent from candidates prepared before the framework had its
  Steam number, so Steam does not list it under their Required items. Such a candidate is now refused, with "Prepare a fresh one".
- **A Required item Steam turns down is said.** It was only in the receipt.

## [1.179.2] - 2026-12-05

### Fixed

- **`words` reads a repository with big data files in about a second.** phobos-ostranauts took 9 to 20 seconds, nearly all of it counting
  lines from the top of a file for every name in it. The answers are the same.
- **What was seen is always listed in the same order**, the gravest first, in `words summary --json` and `words list --json`.

## [1.179.1] - 2026-12-05

The owner's screen note on D'thorga Companion's Publish page: "It's still not working :(".

### Fixed

- **A renumbered draft version no longer blocks a mod's upload.** Preparing a mod writes a change note for each version. If a version not
  yet released was renumbered afterwards, its old note stayed, and `steam-publish notes` refused the mod from then on ("release files with
  no changelog entry"), so the Companion's Prepare failed every time. `notes --write` now removes such a leftover, and says so. A note Git
  keeps, a Released one and anything written by hand are still refused and never removed.

## [1.179.0] - 2026-12-05

### Added

- **A new shared rule: a session reads the texts about what it changes** (your card: "Sessions, as they touch them"). `rules/words.md`,
  read before changing how something works that players read about: put right what is no longer true in the same commit, and keep an
  answer for each text that was read.
- **`words list --shown-by PATH` finds the texts a changed file decides**, so that a session asks with the files it changed.
- **`words list` says how all the texts stand, what was seen in them and which folders they are in, and what was said of each**, so that
  a page asks once. `--in` narrows the list, and the folders to choose from stay whole.

## [1.178.1] - 2026-12-05

### Fixed

- **`products check` passes in a worktree.** Run there, it took the repository's main folder for another repository and said every
  product shared its ID with itself, so a gate run in a worktree failed. Two working copies of one repository are now one repository.

## [1.178.0] - 2026-12-05

Every text a player reads, checked (the owner: "a new feature ... where translatable strings are verified for their accuracy,
notability, etc.").

### Added

- **`words` reads every text a repository shows its players** and asks three things of each: is it true, is it worth saying, and is it
  plain? ([words](docs/words.md)). Beside a text stands the code that asks for it, or the whole thing it describes.
- **It points at what is likely wrong**: a text nothing asks for, a quoted button or setting that no longer has that name, a figure
  nothing beside it has, a promise, a text said twice, a long one, and words a repository's `config/words.json` says to avoid.
- **Answers are kept for the words and the proof that were read**, yours and each session's apart. When either changes, the text is
  asked about again. A session that calls a text true must name the line that shows it, and nothing can be approved in bulk.
- **Any game, by one small file**: RimWorld's and Ostranauts' are in. phobos-rimworld has 12,950 texts and phobos-ostranauts 4,965.

## [1.177.0] - 2026-12-05

The first slice of D'thorga Companion's joined statements (the owner's "Build slice 1 whole"): what the tools say of a mod is true
before anything is joined to it.

### Added

- **Every mod, tool and program can have one fixed ID** (the owner's "Yes, a fixed ID each"). A repository lists its products in
  `config/products.json`: the ID, every name it has had, its folder, changelog, package IDs, Workshop item, and how the test list writes
  it. `products list`, `which`, `installed` and `check` read it ([products](docs/products.md)). `changes list`, `installs status`, the
  install record and `history` give the ID beside the name. A repository with no list works as before.
- **The log reader says which version of each mod a run loaded** (`log.versions`), from the line a mod writes at start, and `mod-list`
  keeps it with each run it judges. D'thorga Framework and the rest of ours write that line already.
- **A verdict may carry the versions installed when it was given** (`versions`, by product ID), and `test-pass report --json` gives them.
- **test-pass says when two rows share a number**, and when the evidence map names a row twice, of which only the last is read.

### Changed

- **test-pass gives the versions of every row**, not only of rows with evidence mapped: 304 waiting rows of phobos-rimworld's could never
  be listed under a version.

### Fixed

- **A row naming "(Radio Framework 0.97.0" is no longer read as D'thorga Framework 0.97.0.** The bracket hid the word before the name.
  540 rows of phobos-rimworld's test list were filed under a Framework version they never name.

## [1.176.1] - 2026-12-05

### Fixed

- **rimworld-perf knows the game's main loop by what it runs.** It took the busiest thread, and in a recording of the owner's that was
  the sound mixer by a hair, so the report said the game had hardly ticked. Every report on that recording is right when run again.

## [1.176.0] - 2026-12-04

### Added

- **A pick's try may have up to four other files beside it** (`also`, each a label and a path): a sound's copy with the high notes moved down,
  or its picture. `picks list` says whether each is there. For D'thorga Companion's Picks page (0.143.0), and the owner's art and sound plugin
  ("Let's go ahead with Steps #1 through #3").
- **A plugin's note for Home may name one of the plugin's own pages** (`page`), which the note then opens. `plugins try` checks it, with five new
  shared cases in `fixtures/plugins/facts.json`.
- **`picks.file_text`** gives a picks file as it is written, for a tool whose files someone else puts in place.

### Changed

- **A file a plugin puts in a repository may be up to 15 folders deep**, where it was 7. RimWorld's own folders, with a record kept beside them,
  are deeper than that.

### Fixed

- **A pick offered again waits again.** It kept the answer given to its earlier tries, so a picture asked for again after "none of these" came back
  already answered. `picks offer` now notes the time, and an older answer is left out.

## [1.175.1] - 2026-12-04

### Fixed

- **Two runs at once no longer spoil each other's decompile** (the owner's screen note of 4 Dec 2026: "Another problem with file-locking").
  The check after an update stopped with "being used by another process": both runs wrote one assembly into the same folder, and the second
  deleted it under the first. Now one decompiles and the other waits, then uses what the first made. Each works in a folder of its own, and
  a file held for a moment by something else, such as a virus scanner, gets one more try.
- **A decompile that came out short is no longer used.** In such a clash the first run could finish, count as whole and lack files: the owner's
  kept copy of RimPacts had 1,158 of 1,196. Its missing classes would have been reported as removed by the update. Which older copies
  are whole cannot be told, so **each is made again once, the first time it is asked for**: the first check takes longer.
- **The same gap is closed in the kit's other shared files**: a repository's connections, the kept builds (two runs could also have recorded
  one new build twice) and the files unpacked from them, a planet's shape, a save's answers, pictures unpacked from the game, and which
  assemblies each is built on.
- **A lock left by a run that was stopped is noticed at once**, where the next run could wait 20 minutes for one that was gone. A lock now says
  which process holds it. D'thorga Companion 0.142.1 ends its own reading tools as it closes, which would have left such locks.

## [1.175.0] - 2026-12-04

### Added

- **A plugin's job may ask AI services, through D'thorga Companion** (the owner, 4 Dec 2026: "let's go with AI asked through the
  Companion"). A plan now has `requests`: words, a picture or a sound, each with every word that is asked. The plugin says why under
  `asks.ai`. The Companion (0.142.0) shows all of it with a price it worked out itself, asks after the yes, and hands the job the answers;
  the plugin never sees a key. `plugins check` and `plugins try` hold requests to the Companion's own rules, with 44 new shared cases in
  `fixtures/plugins/plans.json` and 3 in `manifests.json`.
- **`plugins try --do` stands in for the answers, so trying such a job is free**: nothing is sent and nothing is spent. `--answer REQUEST=FILE`
  hands it a file of your own instead. It now shows what the job said at its end, too.

## [1.174.0] - 2026-12-04

### Added

- **`rimworld-perf savings` says where our own mods could cost less, on one page** (the owner, 4 Dec 2026: "Yes, build the savings report
  first"). Each piece of work is listed once, not again for every caller above it, so the rows add up to the mods' whole. Each says what it
  waits on (a game method, a lock or its own work), its file and line as the code is now, and whether that code changed after the version
  recorded. Game methods waited in from several places have a table of their own.
- **A repository may keep notes on its costs** in `config/performance-notes.json`, such as a cost that is there only with a testing setting
  on; the report shows them beside the cost.

## [1.173.0] - 2026-12-04

### Added

- **A plugin for D'thorga Companion may hold parts that run nothing** (the owner, 4 Dec 2026: "Go ahead with slice 8, please"): **charts**
  worked out from one of the kit's own reports (`charts/`), the Companion's **words in another language** (`words/`), and **details of a
  game**, where it keeps its files (`games/`). `plugins check` reads each strictly, and `fixtures/plugins/parts.json` holds it and the
  Companion to the same answers. `check --english locales/en-AU.json` says what a translation lacks.
- **`plugins chart FILE` works out one such chart.** It runs the report the chart names, which must be one the Companion lists for that
  game and only read, takes one of its tables, and does the plugin's sums row by row: add, subtract, multiply, divide, scale and total. **A
  number that is missing is never counted as nothing**, and a number divided by nothing has no value.
- **`game-files log` reads any game's log**, for a game with no reader of its own, by the signs most logs share: the words ERROR and WARNING,
  the names of exceptions, and the stacks of .NET, Unity and Java. Messages are grouped and compared with the run before, as
  `rimworld-log` does. No mod is named.
- **`game-files` takes places a program knows** (`--known saves=locallow:Maker/Game/Saves`, and `--known-data` for `steam-games`): a home
  every PC has and a path inside it, used when that kind isn't given and it is on this PC. `placesFound` says which were given, known or
  guessed.
- **A chart may be an area**: a line with the room under it filled.

## [1.172.0] - 2026-12-04

### Added

- **A plugin for D'thorga Companion may join Home and the Atlas, have settings, and have reports that run by themselves** (the owner, 4 Dec
  2026: "you are welcome to go ahead with slice 7 as well"). `plugins check` knows the new parts of `plugin.json`: `settings` (a switch, a
  choice, a number, a text or a folder), `itself` on a report, and the surfaces `home` and `atlas`. The facts such a report gives,
  `data.home` and `data.atlas`, have a form of their own, which `fixtures/plugins/facts.json` holds the Companion to as well.
- **`plugins try` takes `--setting NAME=VALUE`**, and shows what a report would put on Home or the Atlas.
- **`plugins check` says when a plugin uses something its oldest Companion would refuse**, with the version to name instead.

### Fixed

- **`plugins try` of a command that has only jobs** answered with an error of its own when the job's name was wrong. It names what there is.

## [1.171.0] - 2026-12-04

### Added

- **A shared rule: the owner compiles and installs everything themself, in D'thorga Companion** (the owner, 4 Dec 2026: "Can that be
  recorded somewhere so it's remembered for the future, across all sessions?"). A session says what is committed and ready, and never
  offers an install or asks for a game to be closed for one. In `rules/every-session.md`.

## [1.170.0] - 2026-12-04

### Added

- **A plugin for D'thorga Companion may have jobs** (the owner, 4 Dec 2026: "I want to expand on the plugin system", and by card: all four
  new abilities, "What your art plugin needs" first). A job changes something, so it runs twice: first it only says what it would do, as a
  plan; the person sees all of it and says yes or no; then it does that. `plugins check` knows the new fields (`jobs`, `asks.changes`,
  `asks.money`) and the plan's own form, which `fixtures/plugins/plans.json` holds the Companion to as well.
- **`plugins try` plans a job, and does it only with `--do --into FOLDER`.** What it makes stays in that folder.

## [1.169.0] - 2026-12-03

### Added

- **A game's own tools can come apart from the kit** (the owner, 3 Dec 2026: "doing Slice #5", "Fetched when wanted", and own updates "Yes,
  on its own"). `game-tools split` cuts the kit for D'thorga Companion's installer: a plain kit with no RimWorld commands, and RimWorld's
  tools as one file of 3 MB that is fetched when wanted. The kit finds them as if they had never left. Nothing changes in a
  repository: every command is here, as before. How: [game tools](docs/game-tools.md).
- **A fix to a game's tools can reach people without a new Companion**: `game-tools pack` joins the new tools to each kit that installed
  Companions carry, compares what they offer, runs the kit's tests of the game on the pair, and makes nothing when one fails. The owner
  signs it; `publish` puts it on the public list.

### Changed

- RimWorld's commands are listed in `games/rimworld/commands.py`. `phobos_modkit.commands.COMMANDS` still holds every command, in the
  same order.

## [1.168.1] - 2026-12-03

### Fixed

- **The kit's checks pass on Linux again** (the owner, 3 Dec 2026: "Go ahead and fix the Linux checks"). They had failed since the kit
  moved to Python 3.14, which warns where a record handed to Steam doesn't say how it lies in memory; the checks count a warning as a
  fault, so 13 test files never ran there. Each record now says it. Two tests were wrong there
  as well: one looked for a Windows program, and one could look a moment too early. Nothing changes on Windows, and Steam is handed
  the same bytes.

## [1.168.0] - 2026-12-03

### Added

- **A shared rule: an upgrade and the picture of what it is fitted to agree, both ways** (the owner, 3 Dec 2026: "Yes please, move the
  rule to the shared rules"). What an upgrade adds that could be seen is drawn once fitted and shown before it is paid for, in words
  about that very thing; a picture never shows gear the thing lacks. In `rules/designs.md`, read before adding or changing an
  upgrade. First stated in phobos-rimworld.

## [1.167.0] - 2026-12-03

### Added

- **`plugins`: make a plugin for D'thorga Companion** (the owner, 3 Dec 2026: "Go ahead with slice 4, opening it to everyone").
  `plugins new` starts a small one that already works, `try` runs a report of it as the Companion would, `check` says what is wrong
  and what would not work, and `pack` makes the one file, signed when a key is named. The rules are the Companion's own: one file of
  93 cases holds both to the same answers. How: [plugins](docs/plugins.md).
- **An author can be authorised**: `plugins authorise` signs a card with the owner's key, and the author's own key then counts for
  plugins whose ids begin as the card says.
- **The public list of plugins** (the owner's card of 3 Dec 2026, "Plugins too: found, fetched, updated"): `publish` and `withdraw` keep
  it in a repository's folder, and `list` and `fetch` read it from GitHub's raw files, keyless, each file held to its size and hash.

## [1.166.0] - 2026-12-03

### Added

- **A screen note can be a question, and carries the page's own text** (the owner, 3 Dec 2026, of a check's answers in D'thorga
  Companion: "There should be an easier way for me to report that back to you"). `note.json` may hold `kind` (`off` or `question`)
  and `shown`, the text of the part the note is about; `screen-notes list` says which kind each is, and the new `screen-notes show
  ID` prints one note whole, for a session handed its name. Notes made before read as they did.

## [1.165.1] - 2026-12-03

### Fixed

- **The check after an update no longer calls a patch broken when it asks first** (the owner's question of 3 Dec 2026, "Is this all
  good?", over two such lines). A patch inside a Conditional's `match` runs only once its node is found, and the `nomatch` does the
  work otherwise, yet `rimworld-update-check` reported the node as missing: phobos-rimworld's flares for the Chinook and the
  Caracal. Such a patch now passes, and the `nomatch` is still checked on its own row. A Conditional with no `nomatch` is still
  reported, since without its node it quietly does nothing.

## [1.165.0] - 2026-12-01

### Added

- **A shared rule: a rule gathered into one shared place is held by a code guard** (the owner's card of 1 Dec 2026, "Yes, every
  repository"). The new `rules/one-place.md`, read before gathering a repeated rule: the guard goes in the same change, the repeat
  finder is asked first, a drifted copy is the owner's choice, and a stale exception is listed, not failed. First stated in
  phobos-rimworld, which drops its copy when its pin moves.

## [1.164.0] - 2026-12-01

### Added

- **Code guards: a new copy of a rule kept in one place fails the gate** (the owner's card of 1 Dec 2026, after a day of merging
  repeated rules in phobos-rimworld's mods). A repository lists its rules in `config/code-guards.json`, each a pattern, the shared
  place to use instead and its exceptions with why; `code guards` finds every new copy over code with comments and strings
  blanked, and a repository turns it on with one gate step. How: [code guards](docs/code-guards.md).
- **The repeat finder: blocks repeated across files, and copies that have drifted apart** (the same card). `code repeats` finds
  blocks of the same shape apart from names and values, ranks them by the lines a shared version would save, and shows each
  drifted near-copy's differing lines side by side; a repository leaves families on purpose in `config/code-repeats.json`. It
  reports and never fails; phobos-rimworld's `src` takes under a second once cached. How: [code repeats](docs/code-repeats.md).

## [1.163.0] - 2026-11-30

### Added

- **The assembly reader reads a field's LoadAlias names** (phobos-rimworld's vehicle schema check, once 1.162.1 let the reader see
  its Framework's fields, called 16 valid aliased fields mistakes). Each type gains `aliases`, and `TypeIndex.fields` answers an
  alias as its field, so a checker accepts the XML the game accepts. The attribute is matched by its class name.

## [1.162.1] - 2026-11-30

### Fixed

- **The assembly reader reads RimWorld 1.7's own assembly** (found by phobos-rimworld's machine noise report, 30 Nov 2026). A
  field naming a type parameter inside a generic (a Dictionary of T) made `read_assembly_types` give up on the whole file and
  return nothing; it now reads past type parameters, pointers and many-dimensioned arrays, and reads the game's 16,225 types in
  under a second. A test fixture type holds each shape.

## [1.162.0] - 2026-11-30

### Added

- **The atlas finds the game's own pictures** (the owner's card of 30 Nov 2026, "the game's own, read locally"): biome
  textures, hill sheets, the land's large-scale texture and place icons, looked for as the game looks, from mods' loose files and
  the base game's and DLCs' Assets.zip, with Waylith's reordered BC7 textures put back into ordinary DDS files in the kit's cache.
  The globe block names each file in `textures`. How: [Atlas](docs/rimworld-save.md#atlas).

## [1.161.0] - 2026-11-30

### Added

- **The atlas carries how the game draws its world** (the owner's choice of 30 Nov 2026, for D'thorga Companion's atlas to look
  like the game's world view): rivers and roads styled from their Defs (modded ones, such as railways, too), each place's icon
  and faction colour, water and textures for biomes, hill pictures, the sun at the save's hour with its day and night setting,
  and that the game's coordinates are left-handed. The save index reads factions' colours and the world view's switches, so a
  save indexed before reads again once. How: [Atlas](docs/rimworld-save.md#atlas), and the globe block in
  [the manifest](docs/manifest.md).

## [1.160.1] - 2026-11-30

### Fixed

- **rimworld-perf keeps the longest frame before a recording apart from the recording's own** (the owner's yes of 30 Nov 2026,
  after a recording's facts said "Longest frame: 30,212 ms" for a frame from before it began): D'thorga Framework's meter gives
  the longest frame since it was last read, so its first reading covers the time since the game loaded. The report now shows it
  as its own row, "Longest frame before the recording began", with what it covers; the facts, the averages and the summary's
  `longest_frame_ms` are the recording's alone, and the summary adds `longest_frame_before_ms`. A memory watch says it apart in
  the same way. `reindex` counts a recording's kept counters again, so older recordings get it too.

## [1.160.0] - 2026-11-30

### Added

- **Workshop pages may hold pictures** (the owner's choice of 30 Nov 2026 for the D'thorga pages: pictures first, text behind,
  hosted from the public repository): `[img]` with one HTTPS address passes a page's check, and change notes still refuse it.
  A catalogue's new `imageBase` makes every picture served from its own repository a committed file, or the page check names
  the missing one. How: [workshop publishing](docs/workshop-publishing.md).

## [1.159.0] - 2026-11-29

### Added

- **rimworld-save diff opens on what changed most, and links each pawn and kind** (the owner's yes of 29 Nov 2026 to "save against
  save", for D'thorga Companion's Save explorer and Timeline): who arrived and left, things that came and went, and health
  gained and healed, in a few sentences before the tables; the two saves and the in-game days between them as facts; pawns as
  `thing` refs and kinds as `def` refs. Its report carries the `save` surface. How: [rimworld-save](docs/rimworld-save.md).

## [1.158.0] - 2026-11-29

### Added

- **rimworld-save mods: what each mod has in a save, and what removing it would lose** (the owner's card of 29 Nov 2026, "Save
  explorer: each mod in a save", for D'thorga Companion): things, people, animals and vehicles, health conditions, traits,
  memories, places on the world map, factions and kept state, per mod, most first, with a plain verdict; and the kinds no
  installed mod defines, "not in your mods now". On the owner's PG3 it named 214 mods and 31 kinds left behind by removed mods.
  A new `def` ref. How: [rimworld-save](docs/rimworld-save.md).

## [1.157.0] - 2026-11-29

### Fixed

- **rimworld-archive compare answers as itself** (the owner's screen note of 28 Nov 2026 on D'thorga Companion's Code map: "Is
  this supposed to be?"): it handed the work to `code compare`, whose answer said it came from `code`, so every program that
  checks which tool answered (D'thorga Companion's "What the last update changed in ...") refused it, from 1.49.0 on. The code
  tool now names the command asked.

## [1.156.0] - 2026-11-28

### Fixed

- **rimworld-perf no longer says "no thread waited on a lock" when the waits could not be read** (a review of 1.151.0 to 1.153.0
  the owner asked for, 28 Nov 2026): the index stops claiming the events were recorded, so the failure's note stands alone. The
  log kept with a recording now starts when the tools attach, not before a first install; a hand-recorded counters file at more
  than a second is read a second, as recordings are; and a recording whose context cannot be read is kept, not lost.
- **trend and costs leave out a recording in which the game hardly ran**, and count a mod with no time in an earlier recording
  as 0 there in both, so they agree; costs says when the newest recording cannot be read instead of calling an older one the
  newest; a summary made by another kit is made again; reindex keeps a speedscope file `--keep-speedscope` kept and never leaves
  a recording without its index; the lock-wait finding names the holding thread whole. How:
  [rimworld-perf](docs/rimworld-perf.md).

## [1.155.0] - 2026-11-28

### Added

- **What a save explorer needs from rimworld-save** (the owner's card of 28 Nov 2026, "Save explorer, first slice", for D'thorga
  Companion): `search TEXT` finds anything whose ID, kind or name matches (people and animals, things with what holds each,
  kinds, places on the world map, parts of the save); `schema` gives its paths as data and as `place` refs, to open a save a
  level at a time; `find` and `thing` link each thing (`thing` refs); and `thing` names its kind as the installed mods label it
  and the mod that defines it, or "not in your mods now", with what holds it out to the map or the world. Their reports carry a
  new `save` surface. A next game needs a reader for its saves that gives the same refs. How:
  [rimworld-save](docs/rimworld-save.md).

## [1.154.0] - 2026-11-28

### Added

- **test-pass order rules can start from a version** (the owner's card of 28 Nov 2026, "Order rules start from a version"): an order
  rule's `"since"` leaves out notes from older builds of their mod, so a false alarm a later fix ended (phobos-rimworld's row 69: a
  refusal noted after a load, before the build that notes the warning standing before it) stops being reported, while a new one
  still is. A note that names no version is kept. How: [test-pass](docs/test-pass.md).

## [1.153.0] - 2026-11-28

### Added

- **rimworld-perf costs: what each mod costs, by the newest recording** (the owner's go for slice two of D'thorga Companion's
  Performance page, 28 Nov 2026): each mod's share of ticking in the newest recording against the middle of the earlier ones,
  our own mods' share, and the busiest methods, from the recordings' summaries alone, for a program's tags and badges. Summaries
  keep the busiest 100 methods, our mods' versions, the mods' settings prints and the errors logged (summary format 2). How:
  [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf keeps what the game logged while recording**, grouped as the log reader groups it, each message linked to the
  Logs page by a new `signature` ref, ten errors or more a finding. How: [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf compare says when mods' settings or our versions changed**: each recording keeps a print of every mod's settings
  file and our mods' versions; changed settings make two recordings not like for like. How: [rimworld-perf](docs/rimworld-perf.md).
- **Recordings and memory watches are facts on the timeline** (`perf-recorded`, `memory-watched`), and a lock wait's holder links
  to the method it was running. How: [history](docs/history.md).

## [1.152.0] - 2026-11-28

### Added

- **Reports can say what each row is about, and lead with what matters** (the owner's ask of 28 Nov 2026 for "relevant,
  compiled, condensed information and how it relates to everything else", for D'thorga Companion's Performance page): a table's
  rows may carry refs (a mod, a method, a type, a thread, a recording or a day, by column), and a new findings block holds the few
  things that matter most, ranked, each with its refs. Game-free in `report`; a program links them without reading the words. How:
  [manifest](docs/manifest.md).
- **rimworld-perf opens on its findings and the game's own figures, with every row linked**: at most five findings (lock waits,
  hot spots, the busiest mod, the longest stall with the mods inside it, a busy thread that is not the main one, garbage
  collection), a strip of figures, charts of who caused the ticking and of ticking over time, and refs on every table (with the
  mods' package IDs from now on). Each recording keeps a `summary.json`, and `list --json` gives every recording's summary. On
  the owner's recordings the findings put first a 2,445 ms stall in Smart Medicine's medicine search and the vanilla lock in
  `GenTypes.IsSealedWithCache`. Its reports carry the new `performance` surface. How: [rimworld-perf](docs/rimworld-perf.md).
- **The memory watch shows the game's pace beside its memory**: it reads D'thorga Framework's meter with the runtime's counters,
  so a watch with the framework running gives ticks and frames a second and the longest frame over time, and `watch-status` the
  latest. Rates dotnet-counters writes over its refresh interval are now given a second. How:
  [rimworld-perf](docs/rimworld-perf.md).

## [1.151.0] - 2026-11-28

### Added

- **rimworld-perf callers, and a table of hot spots in the game's own code** (the owner's "implement all of these", 28 Nov 2026,
  after a read of their recordings found 35% of the main thread in one vanilla method that no table named). `callers METHOD` says
  what calls a method, the mods above it and where its time goes; the report's hot spots put back together time in one game or
  engine method that caused by spreads over many mods. Game-free in `sampling`. How: [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf names the game's threads, and how much of a core each keeps busy**: the main loop, the render thread, audio and
  the engine's job workers from a RimWorld data file, and .NET's own (the JIT compiling through Harmony's hook among them) from the
  core. The owner's recordings showed the audio thread at up to 88% of a core, listed till now as "the engine". A next game lists
  its engine's threads in its own data file. How: [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf keeps each recording's timeline, with tables over time and the longest stalls of the main thread**: who was
  busiest window by window, marked where a mod did twice its usual share, and the longest stretches a method held the main thread
  with the mods inside each. The owner's recordings showed job searches of up to 174 ms. `reindex` rebuilds older recordings from
  their kept traces in about 10 s each. Game-free in `sampling`. How: [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf records lock waits, and with --alloc allocations, from the runtime's own events**: where the main thread
  waited, for how long, and which thread held the lock and what it was running; who allocates what, by mod, type and method. Read
  from the trace dotnet-trace keeps, by the new game-free `nettrace` and `dotnet_events`. Checked on a small program of our own; not
  yet seen on the game. How: [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf names who patched each patched game method**: the mods seen running inside it in the recording (prefixes and
  postfixes among them), and the transpilers from rimworld-patches' list, whose work no sample can tell from the game's. How:
  [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf reads the game's own ticks and frames, and says what each recording was of**: D'thorga Framework's new meter
  gives ticks and frames a second, the worst frame, the speed and the colony's size, and with it the main thread's milliseconds a
  tick; each recording notes its game version, save and mods. compare warns when two recordings are not like for like and gives
  each mod's cost in milliseconds a tick. A next game needs only its own meter's name in its adapter. How:
  [rimworld-perf](docs/rimworld-perf.md).
- **rimworld-perf trend follows our own mods across every recording**: their share of ticking and milliseconds a tick in each,
  marked where it moved 2 points from the earlier recordings' middle, and each mod in the newest against that middle. On the
  owner's recordings ours caused 0.1% to 2.6% of ticking. How: [rimworld-perf](docs/rimworld-perf.md).

### Changed

- **rimworld-perf heap takes a Windows snapshot, as look does**: a pause of about half a second instead of a forced full garbage
  collection (20 to 30 s on the owner's game), and every object instead of the first ten million or so. `heap --gcdump` keeps
  the old way. How: [rimworld-perf](docs/rimworld-perf.md).

## [1.150.0] - 2026-11-28

### Added

- **mod-list starts the game with its own program and an arguments line kept per game** (the owner's choices by card, 28 Nov 2026:
  "Always the game's program", one line per game, so RimSort's Run game and its arguments can retire). `start` runs RimWorld 1.7's
  `RimWorld.exe` (or a game's own program, named by its adapter) detached, with the line `launch --set=TEXT --apply` keeps, such as
  `-harmony-detours`; it says when Steam is not running. It used Steam's Play before, which took no arguments of ours. A next game
  needs only its adapter's `program()`. How: [mod-list](docs/mod-list.md).

## [1.149.1] - 2026-11-28

### Fixed

- **installs forgets the peeks of backups that are gone** when it lists a mod's backups: a backup removed as a repeat or by hand
  had left its copied-out files in the kit's cache, and 184 of the owner's 208 peeks were of backups long gone. Only that mod's,
  and none when the backups folder cannot be read. How: [installs](docs/installs.md).

## [1.149.0] - 2026-11-28

### Added

- **records keeps each file once, compressed** (the owner's choices by card, 28 Nov 2026: "Store-once", and "Convert, checked
  first" for the copies already made). Each copy is now one small list beside a shared `store/`; 24 copies as plain folders measured
  155 MB, kept once about 10.5 MB. `restore` writes a copy out to an empty folder, `pack --apply` turns the old folder copies into
  store copies (each checked before its folder goes) and `tidy --apply` lets go of kept files no copy names. How:
  [records](docs/records.md). The game-free helper is `packed`.
- **rimworld-perf keeps its recordings and heap dumps packed** (the owner's choice by card, 28 Nov 2026: "Compress them too"). A
  trace is packed once indexed (11 times smaller), a heap's `.gcdump` once read (about 1.7 times); `unpack` writes one out plain for
  PerfView, and `pack --apply` packs those kept before. A next game's recorder needs only to call `packed.pack` on its own files.
  How: [rimworld-perf](docs/rimworld-perf.md).

### Changed

- **The kit needs Python 3.14 or newer** (the owner's choice by card, 28 Nov 2026: "Raise the floor to 3.14"; it was 3.10), so
  zstd compression, built into Python from 3.14, is always there for the kit's kept copies. An older Python is refused in words;
  D'thorga Companion's installer already ships 3.14. A file `bundle` makes still promises 3.10 to modders.

### Fixed

- **A zipped install backup copies out only the changed files a program compares** (pictures, textures and sounds), with its
  name and version. Every changed file was copied out before, and the owner's 200 peeks held 188 MB, 150 MB of it assemblies and
  XML nothing compared; each peek lets go of them the next time it is read. How: [installs](docs/installs.md).

## [1.148.0] - 2026-11-28

### Added

- **bundle: a script and the kit modules it imports as one file that runs with Python alone** (the owner's choice of 28 Nov 2026,
  "Kit, bundled to one file", for phobos-rimworld's vehicle schema checker, which modders download). Game-free; the same script
  and kit give the same bytes, and `--check` says whether a file is still what bundling gives. How: [bundle](docs/bundle.md).
- **The vehicle schema checker's readers, moved here from phobos-rimworld for every game's tools**: an assembly's types and
  fields read in pure Python (`dotnet_metadata`), and one RimWorld mod's XML read without the game (`games/rimworld/mod_xml`,
  `xml_patches`, `loading.load_folders_by_version`: lines, inheritance across mods, patches applied). Stable names:
  [library API](docs/library-api.md).

## [1.147.3] - 2026-11-28

### Fixed

- **The update reports read their decompiled code much faster, with the same answers** (the owner's speed round for D'thorga
  Companion, 28 Nov 2026). `rimworld-patches targets --updates`, which the Companion's page numbers run, took over five minutes on
  phobos-rimworld. The C# reader copies plain text a run at a time instead of a character at a time (13 to 15 times faster, equal
  on 32,000 files); the wildcards that choose what to compare are looked up at each dot of a name, not tried one by one (92 million
  tries before); and **decompiles used in the last 7 days are kept** as well as the 12 newest, so a report needing more is not made
  to decompile them all again after another compare trims the store. Every code index is rebuilt once, as after any new version.

## [1.147.2] - 2026-11-28

### Fixed

- **records leaves out D'thorga Companion's kept answers** (its `answers` folder, from Companion 0.116.0): each slow page's last
  reading, kept so the page shows at once, is read afresh by the program itself, so copying it every six hours would only fill the
  backup folder. How: [records](docs/records.md).

## [1.147.1] - 2026-11-28

### Fixed

- **test-pass and the code map read much faster, with the same answers** (the owner's speed round for D'thorga Companion, 28 Nov
  2026: "it's becoming quite a dire need"). On phobos-rimworld, `test-pass report` took about 44 s and `test-pass code` 38 s. Each
  test row's part now looks only at notes with its own keys, not all 97,000 (that step went from about 33 s to 1.6 s). Each save's
  notes and figures are kept beside its index while the save, the evidence map and the check file are unchanged, taking the report
  to about 2 s once kept. A code-map rebuild no longer remakes its table of base types for every virtual method (38 s to 11 s).
  Checked equal on the owner's repository: every part of every row, and each save's kept answer against a fresh read.

## [1.147.0] - 2026-11-28

### Added

- **mod-list updates: Workshop items Steam has not brought up to date** (the owner's choice of 28 Nov 2026, "Workshop updates
  waiting", the last piece of retiring RimSort). Reads Steam's own record of a game's Workshop items (`appworkshop_<app id>.acf`):
  each item where a newer version waits, part has downloaded, or none is on disk, named by its mod, and whether the game is running
  (Steam usually holds its Workshop updates until it closes). With `--item` and `--apply`, the running Steam client is asked, as
  the game, to download them now, refused while the game runs. Game-free (`workshop_updates.py`). On the owner's PC it found two
  waiting while the game ran. How: [mod-list](docs/mod-list.md).

## [1.146.0] - 2026-11-28

### Added

- **mod-list start: the game started through Steam** (the owner's choice of 28 Nov 2026, "Save and start the game", the third
  piece of retiring RimSort, as its Run game). Hands `steam://rungameid/<app id>` to the system's opener, so the Steam client starts
  the game as from its library, with its own launch options; refused while the game already runs. Marked `runs` with `--apply`, so
  D'thorga Companion runs it only on a press. How: [mod-list](docs/mod-list.md).

## [1.145.0] - 2026-11-28

### Changed

- **todds without RimSort** (the owner's choice of 28 Nov 2026, the second piece of retiring RimSort). With no setting naming it,
  todds is now looked for on the PATH, then **on its own** (`todds.exe` in `%LOCALAPPDATA%\Programs\todds`), then in RimSort's
  install, so texture encoding keeps working once RimSort goes. `programs status` says when RimSort's copy is the one found and
  where a copy of your own goes, with the release to take it from (todds 0.4.1, MPL-2.0, byte for byte RimSort's; the project is
  archived). The `toddsPath` setting's default follows the same order.

## [1.144.0] - 2026-11-28

### Added

- **mod-list databases: the community lists, fetched by the kit itself** (the owner's choice of 28 Nov 2026, "Own data + your
  rules", the first piece of retiring RimSort). The four lists RimSort clones for RimWorld (the community's load-order rules, the
  Steam Workshop database, No Version Warning, Use This Instead) are fetched from the same public repositories, keyless, into the
  kit's cache, each file asked for with its ETag so an unchanged one is not downloaded again; `--stale` fetches only those over 7
  days old. The sorter and the check read **the newer copy**, the kit's or RimSort's, so nothing changes while RimSort still
  refreshes its own. Game-free: a game names its lists as `Database` rows. How: [mod-list](docs/mod-list.md).
- **mod-list rules --import-manager: your RimSort rules brought over** into your own rules, each with its note, skipping any kept
  already. Once brought over, RimSort's copy is no longer read, so no rule counts twice, until it changes in RimSort. Rules of your
  own now keep their notes.

## [1.143.0] - 2026-11-28

### Added

- **steam-reviews: what players say about a game or one of its DLCs** (the owner, 27 Nov 2026: "what players say for the actual
  vanilla game itself and the DLCs, it'll just be reviews instead"). How many recommend it, all time and in the last 30 days, from
  the store's review histogram; for the game, the newest reviews from its community page, those that do not recommend it first,
  reviewers' names left out. A DLC, found by name with `--match`, gives its own counts alone, since Steam keeps no review cards on
  a DLC's page. Steam's JSON reviews feed now sends every request to its front page, so this reads the public pages, keyless. How:
  [steam-reviews](docs/steam-reviews.md).

## [1.142.0] - 2026-11-27

### Added

- **mod-list write: a whole new list at once** (the owner's choice of 27 Nov 2026, "Hold until Save", for D'thorga Companion's
  rebuilt Mod list). The new order comes as JSON on standard input, so no list is too long for a command line and nothing typed
  becomes an option. It keeps a backup first, as every change, and refuses a list changed since the editing began (the game, a
  save or RimSort wrote it), a mod listed twice, a mod switched on that is not on this PC, or no change. `mods` now gives each mod's
  folder, what its own files say it loads after, before and refuses, and each need's ids, for the Companion's info panel and warnings. How:
  [mod-list](docs/mod-list.md).

## [1.141.1] - 2026-11-27

### Fixed

- **code: two runs building one index at once no longer crash** (seen 27 Nov 2026: a query died deleting the half-built index a
  background summary was still writing). Each run now writes its own half-built file, a second run waits for the first's build
  and uses it, a file that will not delete is never an error, and one a stopped run left is cleared after five minutes.
- **code: a narrowed query builds only the indexes it reads** (the same day: one corpus's question rebuilt about ninety). A calling
  script's own trees go in the new `--default-corpus` and `--default-each-in`, read only when the command line names no corpus, so
  `--corpus NAME=PATH` alone reads that tree; `--in` already narrowed, and its help now says so. How: [code](docs/code.md).

## [1.141.0] - 2026-11-27

### Fixed

- **A full re-sort keeps the order the list has where no rule decides** (the owner's choice of 27 Nov 2026, "Sort first", after a
  full re-sort from D'thorga Companion left a game unable to make a map). It put such mods in order of their names: on the owner's
  RimSort-sorted list it moved 135 of 387 mods, ten UI Rethemed parts from about place 258 to 28, ahead of what they restyle. Now
  only rules and groups move a mod, and the same list re-sorts with none moved. How: [mod-list](docs/mod-list.md).

## [1.140.0] - 2026-11-27

### Added

- **rimworld-defs' look-ups of one definition carry the surface `definitions`** (the owner's choice of 27 Nov 2026, "Look up a
  Def page"): `who`, `show` and `patched`, so D'thorga Companion's Look up page finds them by what they do, and another game's
  look-up can serve the same page. How: [rimworld-defs](docs/rimworld-defs.md#defs-with-every-patch-applied-patched).

### Fixed

- **rimworld-defs patched finds the patched-Defs file where D'thorga Framework writes it** (found the same day building the page).
  It found nothing unless a setting named the file, though the update check found the same file by itself; and the default
  for both ignored a Config folder given with `--config`, so a test given a stand-in game read the owner's real file.

## [1.139.0] - 2026-11-27

### Added

- **The manifest says which reports read the whole PC** (found on 27 Nov 2026 while building D'thorga Companion's crash note:
  its Reports page offered only a game's own reports, so "Why did this program crash?" could not be reached). A report's new
  `scope` is `machine` when it reads this PC as a whole, with no repository: `crash-dump`, `windows-dumps` and `zeroed`. A program
  may offer those beside any game's own; the rest stay null, since run with no repository they would read the wrong folder. How:
  [manifest](docs/manifest.md).

## [1.138.0] - 2026-11-27

### Added

- **zeroed status: whether a look for zero-filled files is due** (the owner's choice of 27 Nov 2026, "Home notices by itself").
  It asks Windows' System log for the last unexpected shutdown and reads when a check of the usual folders last ran, in about
  0.1 s, so D'thorga Companion runs the two-minute check by itself once after each crash or power cut, reaching back to it. How:
  [zeroed](docs/zeroed.md#read-this-first).
- **crash-dump --list: every dump kept, newest first, without opening one** (the same choice), so Home can say a program crashed
  since you last looked. How: [crash-dump](docs/crash-dump.md#the-list-1138.0).

### Fixed

- **zeroed leaves WebView2's own cache out** (the same day). The first look reported the Companion's
  `EBWebView\BrowserMetrics-spare.pma`, which WebView2 keeps filled with zeros on purpose, as a crash's damage.

## [1.137.0] - 2026-11-27

### Added

- **reviews: what the owner has marked as read** (the owner's choice of 27 Nov 2026, "Finish today's loop", after marking eight
  rows reviewed meant an agent editing a JSON file). `reviews mark` keeps one mark per thing and build in D'thorga Companion's
  folder, so nothing in a repository changes; a newer build asks again. The update check reads the owner's marks beside the
  repository's own notes, and says whose it used. How: [reviews](docs/reviews.md).
- **The update check says when its patched-Defs file is old, and when its own kit is** (the same choice). A patched-Defs file
  written before the window began is called out, with the repository's own `patchedDefsHow` words for writing it again; a check
  run by a kit older than the one the repository pins says so first, as D'thorga Companion's copy was that day. `pins` reads the
  version a repository pins from its checkout, which a kit older than the pin can read. How:
  [rimworld-update-check](docs/rimworld-update-check.md#reading-the-answers).

## [1.136.0] - 2026-11-27

### Added

- **A temporary patch's row can say its update was read** (the owner, 27 Nov 2026: "mark the jet rows as reviewed"). The update
  check kept calling the jets' rearm, sortie and class rows `changed` though phobos-rimworld had rewritten them for those very
  builds, and nothing could say so. A row's `reviewed` note names the build read; while it is the newest, the row reads
  `reviewed` and is not compared, and each compared row now shows its `build` to copy. How:
  [rimworld-update-check](docs/rimworld-update-check.md#reading-the-answers).

## [1.135.0] - 2026-11-27

### Added

- **`look --json` gives the overview as data**, in the shape look-serve's overview answer has (totals, who each kind belongs to, the
  largest kinds), and `look` and `look-kind` say how long a frozen read held the game (`frozenMs`). So a program's page can browse
  the game read frozen (the owner's choice of 27 Nov 2026, for D'thorga Companion's Explorer on a machine with no room for a
  snapshot).

## [1.134.0] - 2026-11-27

### Added

- **A live check can note figures for the test list** (the owner, 27 Nov 2026: "build what is still remaining"). As a save check's
  `note` does, but a snapshot is not kept: each figure is kept as a line in the kit's cache (`live-notes/<game>.jsonl`), with the
  time the game was read and the version of its mod as installed, and test-pass reads it beside the game's own notes. Both
  `look-check` and a held snapshot's checks (`look-serve`) keep them. How: [checks](docs/checks.md).
- **`look` and `look-kind` can read the game frozen** (`--freeze`), as `look-check` can since 1.132.0, for a machine with no room for
  a snapshot. `look-why` never freezes: its paths may take longer than a frozen game's limit.
- **`rimworld-perf look-thaw`** lets a game run on that a look inside left standing still, by hand: only when every thread of it is
  suspended; otherwise it changes nothing.

## [1.133.1] - 2026-11-27

### Fixed

- **The update check reads what an earlier patch adds** (the owner's screenshot of 27 Nov 2026). phobos-rimworld's C-17 airdrop
  patch read as `node-missing` because the patched-Defs file predates it, though the same file's Conditional adds the missing
  `modExtensions` first. The `xml` part now reads each earlier Add, Insert or AddModExtension on the Def (a `nomatch` Add
  included, one for an inactive mod not) and counts the row `found`, with `addedBy` naming that patch. How:
  [rimworld-update-check](docs/rimworld-update-check.md#reading-the-answers).

## [1.133.0] - 2026-11-27

### Added

- **effects: whether anything reads what a repository's data declares** (the owner's choice of 27 Nov 2026, "yes, as a gate check,
  and maybe put it into Companion too", after an audit of phobos-rimworld's vehicle fittings found promises only partly kept).
  `effects check --root REPO` fails on a name a thing declares as an effect (a grant, a figure, a mount, an upgrade node) that no
  other data file or quoted string in code reads; `effects list` adds the accepted ones and why. Which things count is the
  repository's own `config/effects.json`, so it knows no game. `list` has a question and counts what waits, so D'thorga Companion's
  Reports page offers it. How: [effects](docs/effects.md).

## [1.132.0] - 2026-11-27

### Added

- **Live checks can read the game frozen, when a snapshot has no room** (the owner's choice of 27 Nov 2026, "freeze-and-read
  mode"). The first live check on the owner's game failed: Windows copies a game for a snapshot, and the game's 21.3 GB of private
  memory was more than the 19.6 GB of commit left, so Windows refused with error 1450. `rimworld-perf look-check --freeze` freezes
  the game and reads it in place with no copy: the owner's game stood still for 28.6 s, and both live checks found nothing across
  216 vehicles. The game is always let go: when the read is done, at a 120 s limit, on Ctrl+C, and, if the reader is stopped before
  it can, by the reader's new `thaw`, which the kit runs at once. A snapshot refused with error 1450 now says to use `--freeze`. How:
  [the heap reader](docs/heap-reader.md#read-this-first).

### Fixed

- **A file of live and save checks no longer refuses its live checks.** The live reader read the save checks too, and refused the
  save adapter's own kinds (`numbers`, `references`) as unknown; it now reads only the checks it runs.

## [1.131.0] - 2026-11-26

### Added

- **A save check knows the save's tick and whose a thing is** (the owner's go-ahead of 26 Nov 2026 to look into the leads the
  histories showed). Every rule may use `now`, the game's tick when the save was written, and `ofPlayer`, whether the thing is the
  player's; RimWorld's save checks give both. Another faction's vehicle off a map is never updated, so its saved history can be
  months old: two raiders' engines "at 200 C for ten hours" in the owner's save were a day from 157 days before.

## [1.130.0] - 2026-11-26

### Added

- **A check can read a saved series** (the owner's go-ahead of 26 Nov 2026: "build the graph history decoding too"). `samples(text,
  low, high)` reads a series saved as base64 16-bit values scaled over a range, as D'thorga Framework keeps each vehicle's last day of
  every quantity it shows; `first`, `last`, `at`, `tail`, `diffs` and `mean` take a level, a rate or a step from it. So a figure rule
  can judge what happened over a day, and quantities the saved values leave out. How: [checks](docs/checks.md#a-saved-series).

## [1.129.0] - 2026-11-26

### Added

- **A save check can note figures for the test list** (the owner's choice of 26 Nov 2026, "#2", figures as evidence). A rule's
  `note` names figures to read from each thing it applies to; test-pass reads them from the newest saves, beside the saved
  histories, and a row's `expect` judges them, so a claim about a number is read from the save rather than taken on trust. Live
  checks cannot take a note yet. How: [checks](docs/checks.md#figures-for-a-test-list).
- **A report can say which count waits on the person** (the owner's choice of 26 Nov 2026, "#3", checks on each new save). The
  manifest's `waits` names it in the report's data: `rimworld-save checks` gives `waiting`, its faults and things worth a look
  together, for D'thorga Companion to show without reading the report's words.

## [1.128.1] - 2026-11-26

### Fixed

- **Two runs never build the RimWorld Def index at once** (the owner's screen note of 26 Nov 2026 on D'thorga Companion's update
  check: "being used by another process"). The Def index and the patched-Defs index are each built by one run at a time; a second
  run waits for the first, then uses what it built rather than building it again. It gives up after 20 minutes, saying so.

## [1.128.0] - 2026-11-25

### Added

- **`connections` reads TypeScript, Svelte and Rust, and joins a window's asks to the host commands that answer them** (the
  owner's answer on D'thorga Companion's Decisions page, "All three"). Functions, classes, components and Rust types with their
  lines; imports and a Svelte file's components exactly; calls by name; and each `ask("command")` or `invoke("command")` joined
  exactly to the `#[tauri::command]` function of that name. `names` reads names in those files by name too. On D'thorga
  Companion: every one of its 177 commands joined. The graph's schema moves to 2, so caches are read again once.

## [1.127.0] - 2026-11-25

### Added

- **`makeup now` measures each mod's size as installed** (the owner's answer on D'thorga Companion's Decisions page, "Add it"):
  for a repository with `config/installs.json`, each mod's folder where its game installs it, encoded textures and all, beside its
  folder in the repository (`data.installed`, and a **Size as installed** table). Reads only.

## [1.126.0] - 2026-11-25

### Changed

- **A shared rule: choices for the owner to revise, and questions left open, go in each repository's `config/decisions.json`**
  (`rules/every-session.md`; the owner's answer on D'thorga Companion's Decisions page, "Yes, every repository"). It was the
  Companion's own rule; D'thorga Companion's Decisions page already reads every repository on the games list. A question
  answered by card in the session needs no entry.

## [1.125.0] - 2026-11-25

### Added

- **`picks`: cards that ship as the same file are one pick, and a pick already in the game settles by itself** (the owner's
  answers of 23 Nov 2026 on D'thorga Companion's Decisions page, Picks round two). A pick's optional `slot` names the file it ships
  as; answering one card answers the rest of its slot with "none", saying which was picked. `list` says `inGame` when the picked
  try is the file in use, byte for byte, and `settle --applied` removes every such pick with its slot's other cards.

### Changed

- **`picks list` with no `--root` reads every repository on the games list**, and says which it read and which have no
  `config/picks.json` ("Every repository on the games list"); run from the kit's own folder it said "0 waiting" while picks waited.
- **`picks settle` says what it settled, with which answer, and a refusal says why** in its title, instead of "Refused" alone.

## [1.124.0] - 2026-11-25

### Added

- **`programs status` fetches git and .NET 10 on Linux from the system's own package feed** (the owner's choice by card,
  25 Nov 2026). Through `pkexec`, which asks for an administrator's yes in a window: `apt-get` on Debian and Ubuntu, `dnf` on
  Fedora, `pacman` on Arch (git only), the family read from `/etc/os-release`. Steam on Linux and Arch's .NET still give the page
  alone. `data.family` names the family. **No Linux command has been run.**

### Changed

- **The .NET 10 runtime counts as everyday**, so D'thorga Companion's Home names it while it is missing (the owner's choice by
  card, 25 Nov 2026: "Steam and .NET 10").

## [1.123.1] - 2026-11-25

### Fixed

- **`picks list` shows the owner's words with each pick**: a pick of "none" with the reason why, or a wish beside a pick ("use
  both"), was saved by D'thorga Companion's Picks page but left out of the list, so the sessions applying picks never read it.
  [Picks](docs/picks.md).

## [1.123.0] - 2026-11-25

### Added

- **`look-serve` runs the live checks from the snapshot it holds** (`{"op": "checks"}`), for D'thorga Companion's Explorer page:
  the person's one snapshot answers them, with no second pause. Its data is the check data with the report under `report`.
  [The heap reader](docs/heap-reader.md).

## [1.122.0] - 2026-11-25

### Changed

- **Checks find a game's check files through the games list** when none is named and there is none in the current folder: every
  repository the games list gives the game is read, and the report names the files. D'thorga Companion runs the kit from the
  kit's own folder, so its Reports page can now offer `rimworld-save checks` with nothing typed. [Checks](docs/checks.md).

## [1.121.0] - 2026-11-25

### Added

- **test-pass reads saved histories as notes** (the owner's choice of 25 Nov 2026). Lists a mod keeps in its saves (phobos-rimworld's
  vehicle event logs and logbooks) become notes in the seen-in-play format when the evidence map names them under `saved`, judged
  beside the game's own: every occurrence, where the game's notes are once a session per thing and case. A mod's version ledger in
  the save says which version ran at each item's tick; an item older than the ledger counts as stale for any row naming a version.
  `--no-saves` leaves them out. RimWorld only, so far: [saved histories](docs/test-pass.md#saved-histories).

## [1.120.0] - 2026-11-25

### Added

- **Live checks: every check in a file answered from one snapshot of the running game** (the owner's "I especially want to do
  #4", 25 Nov 2026). `rimworld-perf look-check` takes one Windows snapshot, reads each live check's values from every object of
  its kind, lets the snapshot go and reports as save checks do; `checks_live.py` is game-free. The heap reader's new `values`
  request reads named paths from every object of a kind in one pass: through links and structs, `[]` to open a list, set, array or
  dictionary, and `#` to count one. Tested on the fixture program's real snapshot; not yet run on a game.

### Fixed

- **The heap reader shows a set's items**: .NET's HashSet names its entry fields with a capital (Next, Value), and the reader
  looked for Dictionary's lower-case ones, so `object` showed a set with none.

## [1.119.0] - 2026-11-25

### Added

- **Checks: rules written as data that say when a game's state is wrong** (the owner's choice of 25 Nov 2026, after the HEMTT
  in phobos-rimworld held 975 steel in its work store for a day before anyone noticed). A check file names what to read and a
  condition that makes it a fault, in a small language that can never run code (`checks.py`); `rimworld-save checks` runs a
  repository's save checks over a save. RimWorld's adapter adds two kinds with no rule of their own: values saved as NaN or
  infinity, and references to things the save does not hold. Run over PG20, the first save the HEMTT's pile was in, it finds it.
  How to write one: [checks](docs/checks.md).

### Changed

- **A thing another holds keeps its def, ID and stack count** in `rimworld-save thing`'s values and in checks, at the paths its
  own XML would give, read from the index; before, only a line saying it was left out.

## [1.118.0] - 2026-11-25

### Added

- **`programs status` says how a missing program is fetched** (the owner, 25 Nov 2026, for D'thorga Companion's setup check:
  "Show command, run on press"). Each row now carries the page to get it from (`url`), the command that fetches it on this
  system where one is known (`fetch`: Windows' winget for git, .NET 10 and Steam, `dotnet tool install` for ilspycmd), whether
  the program that command starts is here (`fetchHere`), what must be here first (`after`) and whether a page most people open
  needs it (`everyday`). The Markdown report lists the commands for what is missing. **The kit runs none of them.** winget's
  names were read from winget; no fetch command has been run.

### Changed

- **The .NET 10 SDK is a row of its own**, and the old ".NET 10" row is the runtime: the runtime alone runs the kit's readers,
  and only watching memory, fetching ilspycmd and building need the SDK. A PC with the runtime and no SDK read as "here" before,
  with "no SDK" in small words.

## [1.117.0] - 2026-11-24

### Added

- **`connections` reads the names that cross between a game's data files and its code** (the owner's go for D'thorga
  Companion's step 7, 24 Nov 2026). With `--game`, a translation key the code asks for, a class or a Def a data file names and a
  Def named in code become names to follow in `names` and connections in the graph, by a table of rules in the game's adapter
  (`games/<game>/data-names.json`; RimWorld's and Ostranauts' now), read by the game-free `data_names`. Every rule was counted on
  phobos-rimworld and phobos-ostranauts first, and the new `connections jumps` repeats that count on any repository. See
  [connections](docs/connections.md).

### Fixed

- **A name at its own declaration means that thing**, in `connections names` by name: a Def whose name another Def shares was
  given as either of them on its own line.

## [1.116.0] - 2026-11-24

### Added

- **`connections calls` says what a commit did to its C# methods' calls, and the rings of calls it made or cut** (the owner's go
  for D'thorga Companion's step 6, 24 Nov 2026: "proceed with steps 5 and 6"). The names reader (Roslyn) reads every method in
  the C# files the commit changed twice, before and after it, and gives each changed method's calls gone, new and kept, and calls
  that moved whole into another method. A ring is followed through our code, a virtual call on the same object into an override
  of ours, and, with `--game`, a game method a change hands on to whose own body calls back into ours: the game's real assemblies
  are read for it (`calls-of`, a new command of the assembly reader; a game's adapter offers them through
  `games.real_assemblies`, RimWorld's now), since the reference package mods build against has empty bodies. On phobos-rimworld's
  stove-bills fix it finds exactly the cut ring behind the crashes of 23 Nov 2026 (`AvailableOnNow → AvailableReport → the game's
  RecipeWorker.AvailableReport`), in about 7 s. See [connections](docs/connections.md).

## [1.115.0] - 2026-11-24

### Added

- **`connections names` reads Lua, Python and XML too, by name** (the owner's go for D'thorga Companion's step 5, 24 Nov 2026:
  "proceed with steps 5 and 6"). A word in the file that names one of the repository's things in the connections graph (in code,
  never in a comment or a string; in XML only element text and attribute values) becomes a name, with the things it may stand
  for (up to 8), its first thing's connections id and its lines, all marked by name. A dotted name is matched whole when the graph
  has it (`Lamps.shine`, a C# class a Def names). Checked on phobos-rimworld (a Def file: 39 names; a Python script: 152) and
  Project Zomboid's PhobosLib (a Lua file: 37). See [connections](docs/connections.md).

## [1.114.0] - 2026-11-24

### Added

- **`installs` counts a mod's own docs as their own kind, `docs`**: Markdown files, and a README, changelog or licence by any
  suffix, outside the game's folders. When every file installing would change is `docs`, nothing in play changes, and D'thorga
  Companion 0.80.0 can show such a mod quietly (the owner's screen notes of 24 Nov 2026: every mod said "the repository has more"
  only because its README was slimmed). They were counted as `other` before.
- **`doc_tables.settings_reader` is a stable library name** (`docs/library-api.md`, now 52): phobos-rimworld's settings history
  takes each setting's label from it, so settings named outside the Prefix_SettingThing pattern (D'thorga Radio Framework's,
  D'thorga Farming's) show their window labels.

## [1.113.3] - 2026-11-24

### Changed

- **The README is short again: what the kit is, what it needs, how a repository adds it, and the command index** (docs rewrite,
  step 7). About 600 words of its own, from 2,600: the per-tool notes and the "Run a tool" list that repeated the index go (each
  fact was already on its tool's page), and so does the Project map ([architecture](docs/architecture.md) has the module map).
  It no longer says everything but the save indexer is standard-library Python: the C# readers and `rimworld-perf`'s recorders
  need the .NET SDK too, and `programs status` says what a PC has.

## [1.113.2] - 2026-11-24

### Changed

- **One page for the owner's three queues: [owner queues](docs/owner-queues.md)** (docs rewrite, step 7; the owner's decision D7
  of 23 Nov 2026). How decisions, picks and screen notes all work, said once: what waits is kept beside the work, answers in
  D'thorga Companion's folder, act then settle in one commit; then the three side by side and a short section each.
  `decisions.md`, `picks.md` and `screen-notes.md` become short pages to the tool page template that link to it.

## [1.113.1] - 2026-11-24

### Changed

- **One template for every tool page: [writing a tool page](docs/writing-a-tool-page.md)** (docs rewrite, step 7, the owner's
  go-ahead of 24 Nov 2026). What it is for, Read this first, Examples, the generated Reports and options, Inputs, Outputs,
  Effects, Failures and exit codes, Limits; no versions in headings and no "built in" status lines, whose history is here. All
  46 tool pages are reordered to it, facts kept; topical sections become subsections of the heading they belong to.

## [1.113.0] - 2026-11-24

### Added

- **One page for the options many commands share: [common options](docs/common-options.md)** (docs rewrite, step 7, the owner's
  go-ahead of 24 Nov 2026). `--root`, `--game`, `--workshop`, `--config`, `--settings`, `--cache`, `--top`, `--json` and
  `--no-redact`, what each does and what is read when it is left out, and the commands where a name means something else. Every
  generated block now ends with a line linking there for the shared options its command takes (`commonDoc` and `common` in
  `config/command-docs.json`); the check names the page as a problem when it is missing.

## [1.112.1] - 2026-11-24

### Changed

- **The first-class design moves from `rules/` to [docs/first-class.md](docs/first-class.md)** (docs rewrite, step 7, the owner's
  go-ahead of 24 Nov 2026). It says itself it is a design, not yet rules, so `rules/` now holds rules only; the rules index drops
  its row. A file in `rules/` whose status says "not yet rules" is still counted as a design holding none.

## [1.112.0] - 2026-11-24

### Added

- **`connections changed` says where each changed thing stood at that commit** (`at`: its file and lines then), for D'thorga
  Companion to light a changed method's lines and its box together (its `docs/code-reading.md`, step 3). `file` and `line` still
  say where it stands now. See [connections](docs/connections.md).

## [1.111.0] - 2026-11-24

### Added

- **`connections names`: what every name in one C# file is, and where it is declared** (the owner's choice by card, 24 Nov 2026:
  "Roslyn for C#", for D'thorga Companion's names to follow; its `docs/code-reading.md`, step 4). A new C# tool, the names reader
  (`dotnet/PhobosModKit.Names`), reads the file's project from source with Microsoft's Roslyn, after MSBuild lists its files and
  references without building it, and every project it refers to as well, so a name declared in another of the repository's
  projects is placed in its file. For each name: its kind, its signature, its documentation id, and where it is declared, as lines
  of this repository (with those lines) or as another assembly. `--commit` reads the file as it stood then. On phobos-rimworld's
  `FieldKitchen.cs`: 350 names, 203 declared in the repository, 0 errors, about 7 s. Roslyn is the kit's second C# package, listed
  in `THIRD_PARTY_NOTICES.md`; the installer bundle carries the reader. See [connections](docs/connections.md).

## [1.110.0] - 2026-11-23

### Added

- **`mcp tools` and `mcp call`: the MCP server's three tools for a program that asks a model itself** (the owner, 23 Nov 2026:
  "go ahead with the kit's tools for the model", for D'thorga Companion's help on pages). `tools` lists them as they are handed
  to a model, with the games list's repositories; `call` answers one call a model asked for, exactly as `serve` would, with
  every check it makes: only reports that read, repositories by name, no paths, redacted. One process for each call, so the
  program needs no server running. A refusal is an answer marked as an error, in words. See [mcp](docs/mcp.md).

## [1.109.0] - 2026-11-23

### Added

- **`mcp`: the kit's reports that read, offered to AI programs over the Model Context Protocol** (the owner, 23 Nov 2026, choosing
  all three parts of D'thorga Companion's AI design, and "a small one of our own" for the server). `mcp serve` is started by an AI
  program (Claude Desktop, Claude Code, LM Studio, Gemini CLI and others) and offers three tools: `find_reports`, `describe_report`
  and `ask_report`. **It runs only reports whose manifest effect is `reads`**, checked at every call, and `reads-online` only with
  `--online`; a repository is named from the games list, never by a path; a text value that looks like a path is refused; every
  answer is redacted. It answers revision 2026-07-28 of the protocol and the older `initialize` handshake both. `mcp setup` gives
  the lines to paste into a program's settings. Standard library only, no new dependency. Checked by its tests and one real run
  over standard input and output; not yet tried from any AI program. See [mcp](docs/mcp.md).

### Changed

- **The games list is read in one place, `games_list.py`**, moved out of `safe_copies_daily`, which keeps `GAMES`, `games_file`
  and `repositories` under the same names. Each entry now also names the game that lists it.

## [1.108.1] - 2026-11-23

### Added

- **Two docs: the kit's architecture and its library API** (docs rewrite, step 4, the owner's go-ahead of 23 Nov 2026). An audit
  had found the architecture spread over `AGENTS.md` and `project-direction.md`, and no doc of what other repositories import.
  [architecture.md](docs/architecture.md), written fresh from the code: the three layers with a diagram, the module map, the five
  game adapters, the command model (manifest, report, envelope, progress, generated blocks), derived data, the Rust and C# parts
  and where they build, the paths order, tests and the gate, a checklist for a new command, and how a consumer uses the kit.
  [library-api.md](docs/library-api.md), from every `phobos_modkit` import in phobos-rimworld, D'thorga Companion and
  phobos-ostranauts: 51 names stable (30 command entry points with the keywords consumers pass, 21 library names), whose change
  raises the major version, and 20 internal names imported today, each with its way out. `tests/test_library_api.py` fails when a
  stable name or keyword disappears, or the doc stops listing one. Stable versus internal is an agent choice, for the owner to
  revise.

### Changed

- **`project-direction.md` keeps only direction**: decisions, what is out of scope, what waits and what was not adopted. Its
  layers, languages and frameworks tables moved to the architecture doc, and its "Order of work" history went (each step is in
  this changelog). `AGENTS.md` points to the architecture doc instead of repeating the layers table, and names the library API
  as what its major-version rule protects; the README and `CONTRIBUTING.md` link both docs.

## [1.108.0] - 2026-11-23

### Added

- **doc-tables: a `mod-settings` kind, a table of one mod's settings generated from its code** (docs rewrite, step 3, the owner's
  go-ahead of 23 Nov 2026: settings tables generated instead of written by hand in several places). In the order the settings
  window draws them: the label as the window shows it, what it does (its tooltip or description), its default as a player sees it
  (On or Off, an option's label, a number), and its page and section; under the table, the saved settings it did not find drawn.
  The core asks the game's adapter (`mod_settings.py`, game-free); **RimWorld's** (`games/rimworld/mod_settings.py`) reads each
  `ModSettings` class's `ExposeData` for keys and defaults, constants and enum members followed, and the window's drawing calls by
  the habit nearly every mod has (a translated label first, the setting's field among the later arguments, a translated tooltip
  after it), with labels from the mod's `Keyed` language files, pages from calls that pass a translated label beside a drawing method,
  and sections from the calls `sectionCalls` names. What it cannot resolve shows as its key and is listed in the command's report.
  **What a next game needs**: a `mod_settings(root, options)` in `games/<game>/mod_settings.py` returning a `SettingsRead`; Project
  Zomboid's would read a mod's `sandbox-options.txt`. Until then its table says so in words ([doc-tables.md](docs/doc-tables.md)).

## [1.107.0] - 2026-11-23

### Added

- **doc-tables: tables in a repository's own docs, filled from its own files** (docs rewrite, step 3, the owner's go-ahead of
  23 Nov 2026). `config/doc-tables.json` names each table's doc, kind and options; `doc-tables --write` writes it between
  `<!-- generated: table NAME -->` marks, and without `--write` it checks, for a repository's gate. Three kinds:
  `dotnet-projects` (every `.csproj`: what it builds into from its own properties, its project and assembly references, whether
  its C# uses Harmony, its test projects), `harmony-patches` (per project, the methods its `[HarmonyPatch]` attributes name, class
  and method attributes combined, with their kinds; `TargetMethod` patches and manual `.Patch(` calls counted; any attribute form
  it cannot read listed with its file and line) and `mod-requirements` (needs, load order, game versions and optional tie-ins,
  through the game's adapter: RimWorld's reads About.xml and LoadFolders.xml). **What a next game needs**: a
  `mod_requirements(folder)` in its `games/<game>/mod_list.py`; until then its table says so in words
  ([doc-tables.md](docs/doc-tables.md)).
- **command-docs and doc-tables share one block mechanism**, `generated_blocks.py`: the marks, replacing and appending a block,
  and keeping a doc's own line endings.

### Fixed

- **rimworld-perf's manifest no longer says every report attaches to the running game.** Only `record` (dotnet-trace and
  dotnet-counters), `stack` (dotnet-stack), `heap` (dotnet-gcdump), `watch` (dotnet-counters, unless `--no-counters`) and the
  `look` reports (a Windows snapshot) do, and each now says so in its own note; `report`, `index`, `mod`, `compare`, `list` and the
  other reports read files only.
- **workshop.md and rimworld-log.md drop their hand-written options tables**, which repeated their generated blocks; the few
  facts only they held (how often Workshop details are fetched, what `--json` and `--brief` give) move into the text.

## [1.106.0] - 2026-11-23

### Added

- **Every command's doc now lists all its reports and options** (docs rewrite, step 3, the owner's go-ahead of 23 Nov 2026: an
  audit found 33 of 48 commands with options their doc never named). `command-docs --write` writes a block between
  `<!-- generated: options COMMAND -->` marks in each doc, from the command's own parser: each report with its effect, each option
  once with the reports that take it, its help and its default. `config/command-docs.json` names each command's doc. The
  README's out-of-order Tools table, with its frozen "Built" versions, becomes a generated index of every command. Without
  `--write` it checks, and the gate (and CI) fail when a block is out of date ([command-docs.md](docs/command-docs.md)).
- **The manifest gives each option's `metavar`**, the placeholder its usage shows (`--set KEY=VALUE`), or null.

### Fixed

- **25 options that had no help text now have one**: the `sql` reports' `QUERY`, `rimworld-settings snapshot` and `compare`'s
  files, `steam-publish`'s mod names, `--visibility`, `--description` and `--changelog` on `pull`, `release`'s `FILES`,
  `--catalogue`, `--set` and `--expect`, and `code find`'s `PATTERN`.

## [1.105.1] - 2026-11-23

### Fixed

- **A build before preparing no longer spoils the JSON answer**: `steam-publish prepare --build` and `update` send the
  build's own output to standard error, so a program reading `--json` (D'thorga Companion's Build first and Update all
  waiting) gets one whole answer. Found building a phobos-ostranauts package through its new build command.

## [1.105.0] - 2026-11-23

### Changed

- **The twelve rules every repository repeated now live here** (the owner's word of 23 Nov 2026 in the docs rewrite, D4: "Move all
  12 now"; each wording chosen by the moving agent from the repositories' own, for the owner to revise). Ten join
  `rules/every-session.md` (working slices and no hour estimates; nothing tested until the owner says so; never the mouse,
  keyboard or saves; choices labelled; writing plainly with Mermaid, never Figma; commit to `main`, never force-push; version
  numbers; the gate before every commit; what is never committed). Two get files of their own, read before the work:
  `rules/brand.md` (D'thorga, plain names, the "dthorga" spelling) and `rules/changelogs.md` (a mod's changelog form, and the
  owner's choice D2 of the same day: existing entries are never moved, new entries are short). This repository's `AGENTS.md`
  drops its copies, and `every-session.md`'s reasoning about commit costs moves to `rules/README.md`, so the file read every
  session holds rules only. **Consumers drop their own copies when their pin moves to this version.**

## [1.104.0] - 2026-11-23

### Added

- **Records can be kept out of the folders a repository ships** (the owner's choice of 23 Nov 2026, docs rewrite D6: phobos-rimworld's
  deploy copied about 492 `*.record.md` notes beside their images and sounds into the game's Mods folder). The art audit's config
  takes `records.mirrors`, mapping a leading folder to where its records are kept (`{"mods": "assets/records"}`), and looks for an
  image's record beside it first, then in the same place under the mirror, so a record not yet moved still pairs. A tool that writes
  records asks `artaudit.record_home(path, artaudit.mirrors_of(root))` where a new one goes. Without `mirrors`, nothing changes
  ([art-audit.md](docs/art-audit.md)).

## [1.103.2] - 2026-11-23

### Fixed

- **The README's facts match the kit again** (the owner's docs rewrite, step 1, 23 Nov 2026). It said "Ten tools are built"
  where 48 commands are, and that the uploader goes through SteamCMD, where the Steam client has been the default since 1.98.0;
  its project map now names the Kenshi and Workers & Resources publishing data. `project-direction.md` no longer draws a
  `games/fs25` that never existed, and says why the game adapter contract still waits now that five games have adapters.

## [1.103.1] - 2026-11-23

### Fixed

- **A pick is never replaced by one of the other kind.** `picks offer` refuses a sound under a waiting picture's id (or the
  reverse), saying so: phobos-rimworld's night 12 made a picture and a sound both named `n12-exhaust-brake`, and the sound's offer
  replaced the picture, which never reached the owner's Picks page. A repository's art tools give each kind its own ids.
- **Writing the picks file is tried again while another program holds it**, as the kit's other writers are: one refused swap
  ("Access is denied", the Companion or a sync reading the file that moment) stopped a run of offers part-way.

## [1.103.0] - 2026-11-23

### Added

- **One build at a time in a repository** (the owner's report of 23 Nov 2026, and "Build the lock in phobos-modkit": an install's build
  failed because another session's gate was building the same projects into the same folders at the same moment). `build_lock.held`
  holds a repository's build lock, in the kit's cache; a second build waits, saying who holds it and since when, and goes on, or after
  15 minutes gives up naming the holder; a lock older than an hour is broken. The gate's steps may say `"holds": "build"`, so their
  lane runs inside the lock and a wait shows as a warning. Consumers add `holds` to their build steps and take the lock in their own
  install scripts ([gate.md](docs/gate.md), "The build lock").

### Fixed

- **The tests' isolated environment points the kit's cache into the test's own folder too.** The gate runs the tests on two Pythons
  side by side, and installs' backup peeks, unpacked into the one shared cache, could be deleted by one run under the other, failing
  `test_status_reads_a_zipped_backup_and_copies_out_a_changed_picture_to_compare` now and then.

## [1.102.0] - 2026-11-23

### Added

- **A catalogue can name its own payload hook** (`layout.payloadHook`, `"scripts/file.py:function"` inside the repository), so a
  repository whose package is built (phobos-ostranauts: its dist package, plugin assemblies, read-only data headers) gives the
  same package to every runner, D'thorga Companion's Publish page included, not only to its own wrapper. A wrapper's hook still
  wins.

## [1.101.1] - 2026-11-23

### Fixed

- **A short mod name picks the mod it names**: `Framework` is PhobosFramework, not also PhobosRadioFramework (the prefix every
  mod shares is taken off first). Found on phobos-rimworld's real catalogue.
- **The upload plan says "Required items"**, not "to set on Steam afterwards": the Steam client route sets them itself, and
  SteamCMD's reminder still follows its upload.

## [1.101.0] - 2026-11-23

### Added

- **Every steam-publish answer a program reads carries JSON data** (asked for by D'thorga Companion's Publish page): a refusal
  says `ok: false` and why; `upload` and `update` with `--json` give their lines, the receipt, the item, its status and whether
  the sender said it went up, instead of loose lines; `prepare`, `pull` and `notes` give the candidate and manifest, the rows
  and files written, and the notes' state. Receipts keep the sender's word as `senderOk`. Guide: `docs/workshop-publishing.md`.

## [1.100.0] - 2026-11-23

### Added

- **Workshop publishing for Project Zomboid, Kenshi and Workers & Resources** (the owner's choice of 23 Nov 2026), each a game
  file of data in `games/<game>/workshop.json`, with its format facts and sources. Project Zomboid builds the item as the game's
  own uploader does (the mod under `Contents/mods/<mod>/`, the cover's rules checked, refused files named, `Workshop ID` and
  `Mod ID` lines ending the page) from a repository holding one mod; Kenshi and Workers & Resources take each mod's version from
  the catalogue, as their files keep no release number, and keep the game's own record of the item number in step. Read against
  the owner's own PZ, Kenshi and Workers & Resources repositories; **none has published through it yet**.
- **Each mod's own Required items** are read from its metadata (RimWorld: every `<modDependencies>` entry with a Workshop link,
  named by its `displayName`) or listed in its catalogue entry (`requiredItems`), beside the project-wide ones.
- **More the game file can say as data**: a field from the catalogue (`catalogue:<key>`), the highest version folder's metadata
  (`"pick": "highest"`), `$KEY value` lines and quoted values, an item number kept in an XML element or before an `$END` line,
  the cover's rules and refused file endings as blockers, and a footer for the page. A catalogue's layout may hold one mod at the
  repository's top (`"mod": "."`), put the content under a folder of the item, and take the cover from elsewhere.

### Fixed

- **A cover path naming the mod (`{mod}`) is filled in**, and mod names may hold single spaces, as Kenshi's do.
- **Version control never ships**: `.git` is always left out of an item's content.

## [1.99.0] - 2026-11-23

### Added

- **`steam-publish page`**, for D'thorga Companion's Workshop page editor: a mod's page with **every problem at once**, its
  size against the budget and a starter for a page not written yet; `--check` checks a text from standard input or a file,
  and `--write` saves it only when it has no problems.
- **`steam-publish show`**: one mod's card, read-only: the change note exactly as Steam would get it next, its tags and
  Required items, blockers, sizes, whether an update is due, and every upload's receipt, newest first.
- **`status` and `pending` give their rows as JSON data**, beside the report. Guide: `docs/workshop-publishing.md`, "For a
  program's Publish page".

## [1.98.0] - 2026-11-23

### Added

- **Workshop uploads through the running Steam client** (the owner's choice of 23 Nov 2026 for D'thorga Companion's Publish
  page: "Both, chosen per upload"). `steam-publish upload` and `update` take `--via steam` (now the default) or `--via steamcmd`.
  The Steam client route uses the game's own Steam library and the client already signed in, so nothing is typed and no
  password is ever used; it sets the item's tags and Required items, which SteamCMD cannot, and reports Steam's own progress
  as progress lines. A new item's number is recorded the moment Steam gives it. RimWorld 1.7's library exports every function
  it uses; **it has not yet sent anything to Steam**. Guide: `docs/workshop-publishing.md`, "Uploading".
- **`--new-console`** runs SteamCMD in a console window of its own, so a program can start it and still never see the login.
- **A manifest effect for the owner's press, `owner-press`**: a program may run it only on the person's own press and yes;
  never an agent, a test or CI. `upload` and `update` move to it from `owner-only`, and this repository's Steam rule says so.

### Changed

- **`steam-publish upload` sends through the Steam client unless `--via steamcmd` is given.** SteamCMD's options work as
  before with it; receipts name the route as `via`, and list the tags.

## [1.97.0] - 2026-11-23

### Changed

- **Workshop publishing reads each game from a data file** (the owner, 23 Nov 2026: "The Steam Workshop uploader should be
  genericized as far as is possible"; first step of D'thorga Companion's Publish page). `games/<game>/workshop.json` says where a
  game's mods keep their title, version, cover, tags and Workshop ID file, in XML, JSON or key=value form, found in any letter
  case; `steam/publish/game_data.py` reads it, and the core names no game. RimWorld's and Ostranauts' Python adapters became game
  files: the titles and versions of all 18 mods in phobos-rimworld and phobos-ostranauts read the same as before.
- **A catalogue can describe its own game** in a `game` block of the same shape, for a game nobody has written a file for; with
  `"format": "catalogue"` the title, version and tags come from each mod's catalogue entry, and the folder goes up as it is.
- **Every candidate records the tags its item is given** (RimWorld: Mod and each supported version). The manifest's format is 4,
  so candidates prepared before this are refused: prepare a fresh one. Guide: `docs/workshop-publishing.md`, "Games, as data".

## [1.96.0] - 2026-11-23

### Added

- **Install backups are kept as zips** (the owner's choice of 23 Nov 2026, "One zip per backup"). `installs backup` writes one zip,
  checked file for file; **`installs pack`** turns backups kept as folders into zips, each checked before its folder goes; and the
  tidying after every install and go-back packs too, so older backups turn into zips at the next install. On the owner's
  RimWorld backups: 4,254 MB as folders, about 855 MB as zips; the largest, 735 MB, became 95 MB in 7 seconds.
- **A zipped backup reads as a folder did**: `status` names its name, version and changelog, its size on disk, and a folder in the
  kit's cache holding the files that changed, so a program can compare a picture with it. Going back unpacks it; repeated zipped
  backups are found and removed as repeated folders were. Guide: `docs/installs.md`.

### Changed

- **The go-back answer lists `packed` apart from `removedRepeats`.**

## [1.95.0] - 2026-11-23

### Added

- **`settings list` gives each setting a few words to list it by**, `name` (D'thorga Companion 0.66.0 shows the settings one line
  each, the owner's choice of 23 Nov 2026). Every setting the kit reads has one; a repository's own `config/settings.json` may give
  one too, and without it `name` is null and the description stands. Guide: `docs/settings.md`.

## [1.94.0] - 2026-11-23

The fourth slice of going online (D'thorga Companion's `docs/online.md`, O4: report links; the owner's choice of the Logs page).

### Added

- **`issue-links`: where a fault in a mod is reported, and the new-issue form filled in.** `where` says for each mod a fault names
  whether it is ours (installed from one of a listed repository's own mod folders, on GitHub), theirs (its public source
  confirmed in a source register) or unknown; `new` builds the address of GitHub's new-issue form with a title, text and label,
  putting a text too long for an address on the clipboard instead; `issues` lists a repository's issues, open and closed, those
  naming every word of the fault first, keyless. **Nothing is ever posted.** Guide: `docs/issue-links.md`.

### Fixed

- **A feed's `index.json` is written with plain line ends** on Windows too, so git no longer warns of changing them.

## [1.93.0] - 2026-11-23

The third slice of going online (D'thorga Companion's `docs/online.md`, O2: known problems, the owner's choice of "public, facts
and links").

### Added

- **Known problems, a feed kind**: mods that go wrong together, each with the mods that must all be active, what goes wrong,
  what to do, the day it was checked and what it was checked against, and optionally the game versions it holds for, the author's
  report and the day it was fixed. `feeds` checks every entry before it is used or published. Guide: `docs/feeds.md`.
- **`mod-list check --known`** warns of each known problem the list has (every mod it names active, on a game version it holds
  for, not marked fixed), from the last good copies the kit keeps, with no network. Without a feed read yet, it says so.
- **`feeds read --root REPO --from published`** reads a repository's own `feeds/` folder on its default branch, as `--from
  results` (the default) reads its nightly results.

## [1.92.0] - 2026-11-23

### Added

- **`feeds read --root REPO`**: a repository on this PC, read for its nightly results on the GitHub repository its `origin` names
  (`--results`, default `companion-results`), so D'thorga Companion names repositories by folder, as everywhere else. One not on
  GitHub is listed apart (`data.offGithub`), and a feed with no files now keeps its line in the report (`missing`). The first
  nightly run on GitHub (phobos-rimworld, 23 Nov 2026) found 16 commits in 24 fresh clones in 56 seconds.

## [1.91.1] - 2026-11-23

### Fixed

- **The nightly workflow starts on GitHub**: 1.90.1's named the `runner` context in the job's `env`, which GitHub refuses before
  a run begins (phobos-rimworld's first try, 23 Nov 2026). The folders are now named in the first step. `kit-ref` is required, as
  the `job.workflow_sha` fallback could not be checked (`actionlint` 1.7.12 does not know it yet); the workflow passes
  `actionlint`, which the feed guide now asks for before every push of a workflow.

## [1.91.0] - 2026-11-23

After the owner's full re-sort preview with 1.88.0 (23 Nov 2026: "Thoughts?"): the five "moved into their group" mods on their
list were already in their group. The owner chose all three fixes on a question card.

### Changed

- **A move counts as into its group only when the mod passes a mod of another group** (`kind` `group`); one that only changes
  places inside its group is a names move (`order`), or in fewest moves a room move. A mod no group claims that passes a group's
  mod is a group move too, with its reason. On the owner's list a full re-sort's 134 moves are now all names moves; fewest moves
  still finds none.
- **A group move's reason follows the links back to the member that has its own reason**, up to four links: "Deserters: Combat
  Extended loads after it, and Vanilla Expanded Framework after Combat Extended (Vanilla Expanded Framework: it is a known
  framework)". Each group keeps its own links, so a chain never runs through another group.

## [1.90.1] - 2026-11-23

### Fixed

- **The nightly workflow runs the kit at its own version**, not the calling repository's pin of it: the caller passes `kit-ref`
  (the tag it calls the workflow at), else the commit GitHub says the workflow came from. phobos-rimworld pins kit 1.83.0, which
  has neither `feeds` nor `--clone-into`, so 1.90.0's workflow would have failed there. The caller no longer needs submodules.

## [1.90.0] - 2026-11-23

The second slice of going online (D'thorga Companion's `docs/online.md`, S3 and S5, for O3's nightly watch).

### Added

- **`feeds`: small files of data a repository publishes for D'thorga Companion.** `index --write` writes a feed folder's index
  (each file's kind, size and SHA-256), `check` says whether the index still matches its files and each file passes its kind's
  check (for a gate), and `read` fetches feeds keyless from GitHub's raw files, using a file only when its size, hash and kind
  check pass, and **otherwise keeping the last good copy**, which is also what it gives when GitHub can't be reached. Kinds in
  format 1: `upstream-watch` (checked here), `theme` and `guide` (checked by the program that uses them). Guide: `docs/feeds.md`.
- **A reusable nightly workflow**, `.github/workflows/nightly-feed.yml`: a game repository calls it on a schedule with the kit
  command that writes its feed; it publishes to a results branch (`companion-results`) **only when the answer changed**, never
  force-pushing, with the run's own token for that job alone.
- **`rimworld-upstream pending --clone-into DIR`** makes or updates lean clones straight from the source register, with no GitHub
  API call, and **`--feed FILE`** writes the findings as an `upstream-watch` feed file, left untouched when only its time would
  change. **`--json` now carries every finding as data**, each pending one with a link to its commit on GitHub. First real run
  (the owner's clones, 30 days): 14 findings in 23 clones.

## [1.89.0] - 2026-11-23

The first slice of going online (D'thorga Companion's `docs/online.md`, O4's gate lights; the owner's go-ahead and answers of
23 Nov 2026).

### Added

- **`repos status`: where each repository stands with its remote.** For each repository named: its branch, commits not pushed,
  tracked files changed, and with `--online` whether GitHub's checks passed for its last push (passed, failed and which, running,
  no run yet for the last push, no checks), and each nightly run's last result, marked late after two days (GitHub switches a
  schedule off after 60 days without activity). One keyless call a repository, and one more only where its own workflow files hold
  a schedule. `--automatic` (a look nobody pressed for) asks again only when the pushed commit moved, a run was going five minutes
  ago, or a day has passed. Game-free; manifest surface `repo-status`. Guide: `docs/repos.md`.
- **One hourly GitHub allowance for every tool.** The GitHub reader keeps the calls left this hour from each answer, so every tool
  sees the same figure; it stops asking at none, and an automatic look stops at 15, keeping them for a press.
- **The last answer when GitHub cannot be asked.** A reader made to keep it gives its last answer with its age, instead of failing,
  when GitHub cannot be reached or the allowance is spent. Used by `repos status`; `rimworld-sources` is unchanged.

### Changed

- **A stale cached GitHub answer is asked for again with its ETag**, and "not modified" keeps the cached one. **Measured: for a
  keyless client GitHub still counts it as a call** (two such answers and one new one took the allowance from 57 to 54), so it
  saves the download, not the call.

## [1.88.0] - 2026-11-23

After the owner's first full re-sort preview with 1.86.0 (23 Nov 2026): all 146 moves on their list were group or name-order
moves, with no rule broken, and the owner chose on a question card to drop the one group rule RimSort does not have.

### Changed

- **A mod others' code builds on no longer joins the frameworks' group** in a full re-sort (the owner's choice): its code rules
  still order each pair, but it is not pulled up, so the groups are RimSort's tiers and no more. On the owner's list 1.86.0 lifted
  Vanilla Vehicles Expanded 198 places, Dubs Bad Hygiene 62, Rimefeller 149 and D'thorga Framework 310 this way. Now a full
  re-sort of that list moves 134 mods (5 into their group, 129 only to put names in order, none for a rule), with Vanilla
  Expanded Framework 13th, Combat Extended 18th and Vehicle Framework 21st; fewest moves still finds none. 1.87.0 is unused
  (another session's claim, released).
- **Each group move names its own reason**: "a known framework", "loads at the top (whose rule)", "a loader that goes with the
  game's own", or which member loads after it ("Vanilla Expanded Framework loads after it"), instead of every reason a group has.
- **A mod whose place number stays the same is not listed as moved**, though the mods around it moved (Adaptive Storage Framework,
  "12 → 12", on the owner's list).

## [1.86.0] - 2026-11-23

The sorter after the RimSort study (`docs/research/rimsort-sorting.md`; the owner's choices on question cards of 23 Nov 2026:
groups as RimSort's tiers, needs as RimSort reads them, Workshop requirements weakest, "top" and "bottom" as RimSort means them,
and a full re-sort's moves told apart by kind).

### Changed

- **Mods sort in groups, as RimSort's tiers**: the game's own and its loaders (Harmony, Prepatcher, Visual Exceptions); then
  frameworks (a list kept as the RimWorld adapter's data, from the facts RimSort lists) and "load at the top" mods, joined in a
  full re-sort by the mods others' code builds on; then the rest; then "load at the bottom" mods. **Each of the first two takes
  in every mod its members must load after, and the last every mod that must load after its members**: what both earlier full
  re-sorts lacked (Vanilla Backgrounds Expanded must load before Vanilla Expanded Framework, and held it back). Unlike RimSort,
  every rule still counts across groups: the group is only the first thing chosen by. On the owner's list a full re-sort moves
  146 mods (204 before) with Vanilla Expanded Framework 20th, Combat Extended 25th and Vehicle Framework 33rd.
- **"Load at the top" and "at the bottom" mean the group**, as in RimSort, not "as high (or low) as its rules allow". Fewest moves
  no longer lifts a top mod past others in its group: on the owner's list it now finds no moves (XML Extensions and Vehicle
  Framework were flagged by every earlier sort).
- **Needs make no order rule for frameworks and "top" or "bottom" mods**, as RimSort: their needs usually mean "install this".
- **Workshop requirements are the weakest rule source**, below the community rules: RimSort does not sort by them at all.
- **Each move says what kind it is** (`kind`): a rule asks for it, its group places it, or (in a full re-sort) names put in order;
  for the Companion to show the rule moves and fold the rest.

### Removed

- **"Libraries first, the most used first" (1.84.0)**, which counted any mod others load after: it lifted big content mods such as
  Vanilla Vehicles Expanded 214 places, and narrowed, let the frameworks sink again. The groups replace it. (Not wholly: in a
  full re-sort a mod others' code builds on still joined the frameworks' group, lifting Vanilla Vehicles Expanded 198 places;
  1.88.0 ends that.)

### Docs

- **RimSort's sorting studied** (`docs/research/rimsort-sorting.md`; the owner, 23 Nov 2026: study it "before any further
  changes"): its four tiers, each pulling in what its mods depend on (what our full re-sort lacked), its rule merge, its sorts and
  its handling of loops, compared with ours, with proposals. Read from its public GPL-3.0 source and summarised, nothing copied.

## [1.85.0] - 2026-11-23

Helpers for the player in the mod manager (the owner, 23 Nov 2026: "Is there anything more we can do, especially to help the
player?"; their choices on a question card: all four offered). Each came in its own commit.

### Added

- **mod-list check names libraries carried in several copies, where an older copy loads first**: when two or more active mods
  carry their own copy of the same assembly and the one loaded first (load order decides: RimWorld loads every copy, with no check
  for a name already loaded) is older than another, a note names both mods and both versions. A note, not a warning: such copies
  are often stubs that do nothing until their own mod runs, and whether a newer copy's mods need what it adds cannot be read from
  outside. The assembly reader's `refs` now also gives each assembly's version. On the owner's list: one, 0MultiplayerAPI, carried
  by 16 mods (0.5.0.0 from Adaptive Storage Framework first, 0.6.0.0 from Exosuit Framework).
- **Version notes name only the mods really in doubt**: a mod that does not say it works with the game's version, but has a folder
  for it (or a LoadFolders section), a Workshop page naming it (RimSort's Steam Workshop Database), or a place on the community's
  No Version Warning list, joins one note saying why each is likely to work. On the owner's list none yet: the Workshop database
  copy predates 1.7, and the No Version Warning list names one mod for 1.7.
- **A continued version is offered** for a mod that is missing, or does not say it works with the game's version, when the
  community's Use This Instead list (2,846 rules, MIT, read where RimSort keeps it) names a continuation that does: a note with
  the continuation's name, author and Workshop number. None on the owner's list, which already uses the continuations.
- **Did my change break it? `mod-list since`**, and the check's data (`since`, `last_run`): after a change made here, the first
  game run that started after it is compared with the run before, which ended before it, and the error signatures new since are
  named with the mods their clues point at. New since is not the same as caused by, and the words say so. Only like with like is
  compared: a run that loaded a save against one that did (on 23 Nov 2026 a two-minute run that loaded nothing made 76 errors from
  loading a save look new). When the list was changed since by something else (the game, RimSort, by hand), it says so rather
  than judge the wrong change. Each run is judged once, when the game has closed, and kept in `runs.json`; 3 s on the owner's
  logs. `mod_runs.py`; the RimWorld adapter's `runs()` and `run_report()` read Player.log and Player-prev.log with the kit's log
  reader.
- **Ran clean**: the copy of the list kept at a game start is marked with that run's verdict (`ran` in `lists`), and
  `compare` / `load --last-clean` take the newest one that ran clean.
- **No errors from it**: a mod that does not say it works with the game's version, but was on the list and named by no error in
  the newest run, counts as likely to work. On the owner's list the version notes go from 98 to 5.
## [1.84.0] - 2026-11-23

From the owner's log of 23 Nov 2026: after a full re-sort, I Am Mother's compat code failed to load ("ReflectionTypeLoadException
... PipeSystem") and a save's mechs went missing. The full re-sort had put Vanilla Expanded Framework 176 places lower (15 to 191),
with Vehicle Framework, Combat Extended, Fortified Features Framework and HugsLib likewise, below mods that build on them without
saying so. The owner's choices on question cards: libraries first, and rules read from the mods' assemblies.

### Added

- **The sorter reads what each mod's code builds on** (a new rule source, **code**, ranked under yours only): where a type in one
  of a mod's loaded assemblies (compat folders by LoadFolders.xml included) has a parent class or an interface from another mod's
  assembly, the mod loads after that one, since the game needs a type's parents the moment it reads it. A reference used only
  inside a method does not count: Combat Extended calls into Dubs Rimatomics from far above it without fault. On the owner's
  list: 139 such rules, 3 s the first read and under a second after (answers kept per file version in the kit's cache); I Am
  Mother loads after Vanilla Expanded Framework. **mod-list check** flags a mod loading before what its code builds on as a
  problem. The kit's assembly reader gains `refs` (each assembly's name, what it references, and what its types inherit from),
  shared as `assembly_refs.read_references`.

### Changed

- **A full re-sort puts libraries first**: after the game's own, a mod others load after goes as early as its rules allow, the
  most used first, then the rest by name. On the owner's list Vanilla Expanded Framework comes 17th, Vehicle Framework 18th and
  HugsLib 21st, where the 1.79.0 full re-sort put them 191st, 192nd and 181st. Fewest moves is unchanged.
## [1.83.0] - 2026-11-23

The picks page (the owner, 23 Nov 2026: "Go ahead and build the picks page", after answering its design's questions: a file each
repository keeps, a pick kept as an answer).

### Added

- **picks**: the pictures and sounds waiting for the owner to pick one (`docs/picks.md`). A repository's art tools offer a pick
  (`picks offer`) into its `config/picks.json`: a title, picture or sound, the file in use and each try's file, anywhere on this PC,
  with the grounds its game's pictures are seen on. `picks list` names every pick, waiting ones first, each file checked;
  `picks answer` keeps the owner's pick (a try, or none with words) in the Companion's folder, one line each, the last deciding;
  `picks settle` removes a pick once applied. Game-free; the manifest's `picks` surface finds it.
## [1.82.0] - 2026-11-23

Pictures and sounds beyond the code viewer (the owner, 23 Nov 2026: "Can we introduce these new features anywhere else?", choosing
on question cards the Mods page, repositories with no changelog, the Mod list's previews, screenshots and encoded textures). Each
tool now names the files a program can show; none of them decodes anything.

### Added

- **changes commits**: a repository's newest commits, newest first (`--top`, `--skip`), each with how many files it changed and
  how many of them aren't text, and the count of every commit. For a repository with no changelog, where no entry leads to its code:
  Workers & Resources' buildings repository lists 45 commits, one of them changing 142 textures and models.
- **changes entry --commit no longer needs --changelog**: it names the entries the commit wrote only when given one.
- **installs: each copy names its folder** (`folder` on the installed copy, the repository's and each backup), so a program can
  show a changed picture or sound from two copies.
- **mod-list mods: each mod's own picture** (`preview`): RimWorld's `About/Preview.png` (399 of the owner's 407 mods have one);
  Project Zomboid's `poster` from the `mod.info` the game reads, beside it (checked with made-up files only: the game is not
  installed here).
- **rimworld-textures pairs --mod NAME**: each of a mod's pictures beside the encoded texture the game loads in its place, with its
  state (fresh, stale, missing, left over) and sizes, and `flipped`, since RimSort's preset stores the texture upside down (checked
  on the owner's armour kits: turned over, it matches its picture). Found by the manifest's `texture-pairs` surface. 563 pairs for
  D'thorga Vehicles.
## [1.81.0] - 2026-11-23

### Added

- **zeroed: files a crash left filled with zero bytes** (`python -m phobos_modkit zeroed check`; `docs/zeroed.md`; the owner,
  23 Nov 2026, after a crash left two of the kit's files and a test assembly as zeros). Looks through every repository on D'thorga
  Companion's games list (`.git` included), the kit's build folder and the Companion's own folder, opening only files written in
  the last three days (`--days N`, `--all`), and names each zero-filled file with its kind and what puts it right: tracked (git's
  last commit has it: `zeroed restore --apply` writes it back), committed zeros, untracked, git's own store (`git fsck`), built (a
  full rebuild) or Companion data. Nothing is deleted. On the owner's PC: 24 folders, none found, 5.8 s with the folders cached
  and about two minutes straight after a restart.
## [1.80.0] - 2026-11-23

### Added

- **A cleanup rule can name its folder by a path setting: `{setting:KEY}`** (the owner's go, 23 Nov 2026). It is read as every
  path is: the repository's local settings file that `--settings` names, then the central settings file. A rule whose setting is
  unset is skipped, as one naming an unset environment variable is. phobos-rimworld's art tools moved their working files to a
  folder chosen by a setting (`artWorkPath`, on another drive), which no rule could name until now, so their staging folders and
  the owner's review cards were never offered for clearing.

## [1.79.1] - 2026-11-23

### Fixed

- **Tests no longer write into the home folder.** The tests' shared environment (`isolated_environ`) now points D'thorga
  Companion's own data folder into the test's folder too (`LOCALAPPDATA`, `XDG_DATA_HOME`). Without them `paths.companion_data`
  fell back to `~/.local/share`, so safe-copies' run-all test wrote its record there, and two runs at once collided (the gate
  failed once on 23 Nov 2026 with "being used by another process"). A full test run now leaves that folder untouched.
- **The kit's C# tools are built into a folder of their own for each kit version** (`<build>/dotnet/tool/<tool>/<version>`).
  Repositories pin different versions of the kit, and with one shared folder each rebuilt the assembly reader over the other's
  whenever their versions differed, so a run could find it half written (Windows: "not compatible with the version of Windows")
  or built from other source; on 23 Nov 2026 phobos-rimworld's pinned 1.75.0 and the kit's own tests did so in turns and eight
  reader tests failed. Each version now keeps its own build (about 250 KB each; older ones are left in place, never deleted
  here). This and the entry above are one commit: both were in the tree when the gate first failed.

## [1.79.0] - 2026-11-23

### Added

- **The sorter reads the Workshop's required items** (the owner, 23 Nov 2026: "add RimSort's Workshop database as a source"): a
  mod loads after each item its Workshop page lists as required, which catches needs a mod never wrote into its own files.
  RimWorld reads RimSort's Steam Workshop Database (`steamDB.json`, CC0) where RimSort keeps it, never copied; about 50 MB and
  57,679 items, read once per file version (0.6 s the first sort, 0.2 s after). A new rule source, **workshop**, ranks between a
  mod's needs and the community rules when a loop is broken (agent's order). On the owner's list it adds 19 rules the mods' own
  files do not state; the list already kept all of them.
## [1.78.0] - 2026-11-22

Pictures and sounds in the code behind an entry (the owner, 22 Nov 2026: "We should support the ability to display multimedia in
parts like this", of D'thorga Companion's code viewer, which could only say a changed picture "isn't text").

### Added

- **changes entry names what each file that isn't text is, and its size before and after**: `media` (picture, texture, sound,
  video, model, font, document, archive, program or other, by extension; null for text) and `sizeBefore` and `sizeAfter` in bytes,
  read from git's trees in one call a hundred files (`docs/changes.md`). A program can then draw a picture, play a sound or name a
  model and its sizes, where before it had only `binary`. Checked on two games' repositories: phobos-rimworld's truck armour kits
  (30 pictures) and phobos-ostranauts' washer pump (4 sounds, removed).
## [1.77.0] - 2026-11-22

Subscribing through Steam, step 5 of the mod manager (the owner, 22 Nov 2026: "Start step 5, subscribing through Steam"). The
owner's choices on question cards: through the running Steam client, at once, with the game's own Steam library; unsubscribing
asks first and switches the mod off; downloads shown until done.

### Added

- **mod-list subscribe and unsubscribe** (`steam/client.py`): through the Steam client already running and signed in on this PC,
  as RimSort does, by borrowing the game's own Steam library (RimWorld's `steam_api64.dll`; Project Zomboid's once installed) for
  the few seconds a press takes, so nothing of Steam's is shipped and no credentials are held. While it runs, Steam shows the person
  as playing the game. `subscribe --item N ... [--wait SECONDS] --apply` subscribes, asks for each download at once, and with
  `--wait` says how far Steam is until every item is installed; its answer names the mod each number installed. `unsubscribe --list
  KEY --item N ... --apply` first switches those mods off (after a backup, refused while the game or RimSort runs), then
  unsubscribes, after which Steam deletes their files. Whether each worked is read back from Steam's own item state. Not yet
  tested against a real Steam client: agents never subscribe on the owner's account, so the first real use is the owner's own press.
## [1.76.0] - 2026-11-22

Saved lists, step 4 of the mod manager (the owner, 22 Nov 2026: "Start step 4, saved lists"). The owner's choices on question
cards: lists from each save, RimSort's history and files as well as lists saved by name; loading shows the difference, then a yes;
mods not on this PC are left out, named with why, and offered in Steam; a copy kept at each game start.

### Added

- **mod-list lists, compare and load** (`mod_lists.py`): every list on offer, by source: **saved** by name, **kept** at game
  starts, each **save**'s own record of its mods (RimWorld: the `.rws` header, read no further than `</meta>`; saves are never
  changed) and a mod manager's **history** (RimWorld: RimSort's, read where it keeps it), or a **file** (`--file`: the game's own
  `.rml`, a save, an exported RimSort list or RimSort's JSON). `compare` says what loading one would switch on, switch off and
  move, and which mods it names are not on this PC, each with why; `load --apply` writes the rest after a backup, refused while
  the game or RimSort runs, and `undo` takes it back. 0.2 s for the owner's 46 saves and 100 RimSort lists.
- **mod-list save, forget and export**: keep the list as it stands by name (`--as NAME`, `--replace`), take a saved list away,
  and write any list as the game's own `.rml`, which the game's mod menu loads too.
- **A copy kept at each game start**: every read of the list (`check`, `mods`) keeps a copy of the list the game last started
  with when it differs from the last copy kept. RimWorld's start is its log's `Started:` line, else the time its Logs folder was
  last written; a list changed more than two minutes after the game last wrote its log is not what it started with, so nothing is
  kept. Kept copies are never deleted here. Project Zomboid has no start record yet, so it keeps none.

### Changed

- A save records a Steam number only for the game's expansions (Workshop mods get 0), so those are never taken for Workshop items;
  a missing mod a list cannot place says to look for it on the Workshop by its name.
- The RimWorld adapter's running check can be handed in (`adapter.running`), so tests never depend on the owner's game.
## [1.75.0] - 2026-11-22

A rule for every session: ask the owner to install a tool

### Added

- **Ask the owner to install a tool rather than work round its absence** (`rules/every-session.md`, "Tools the owner can install"; the
  owner, 22 Nov 2026: "I honestly don't mind installing more tools; just let me know!", then "add that as a rule"). Say what it is, what
  it gains and its licence; installing stays the owner's.

## [1.74.0] - 2026-11-22

The sorter's side of the mod manager (the owner, 22 Nov 2026: step 3, "our own sorter", and moving mods "more freely"). The
owner's choices on question cards: both sorts, chosen at the press; the owner's RimSort rules read as they are, plus new ones kept
here.

### Added

- **mod-list sort: the list sorted from every rule, each move explained** (`mod-list sort --name GAME --list KEY [--full]
  [--apply]`; `mod_sort.py`). Rules from each mod's own files, from what mods need, from the community rules a game's managers
  share (RimWorld: RimSort's Community Rules database, read where RimSort keeps it, never copied) and from the owner's own rules.
  **The fewest moves** keeps the list's order and moves only what a rule says is out of place, trying a forward and a backward pass
  and keeping whichever moves fewer; **`--full`** rebuilds the order, the game's own first and then by name where no rule decides.
  "Load at the top" never goes above the game's own. **A loop of rules is not a refusal**: its weakest rule (community, then needs,
  then a mod's own, then yours) is set aside and named. Each move says from where to where and why, with whose rule. Written with
  `--apply` after a backup, like every change, and taken back by `undo`. 0.2 s on the owner's 378 active mods, where it finds
  2 moves on a list RimSort sorted: two "load at the top" rules RimSort reads more loosely.
- **mod-list rules**: the owner's own load-order rules kept here (`rules.json` in the game's mod-list folder; `--mod ID --after
  OTHER`, `--before`, `--top`, `--bottom`, `--drop N`, each only with `--apply`), the owner's RimSort rules read as they are, and
  every rule set the sorter reads, with where it is. The RimWorld adapter's `rule_sets()` reads RimSort's files (variable
  `PHOBOS_RIMSORT` names another folder).
- **Several mods at once**: `fix` takes `--move`, `--enable` and `--remove` more than once; moved or switched on together, they go
  to `--to` as one block, in the order the list had them.
## [1.73.0] - 2026-11-22

The list editor's side of the mod manager (the owner, 22 Nov 2026: switching mods on and off and moving them in D'thorga
Companion, each change saved at once).

### Added

- **mod-list mods**: every mod on this PC (key, name, source, Workshop number, authors, versions, needs) and each list's entries
  in order, joined by the key the game compares, with how many changes each list can still go back on. 1.2 s on the owner's
  RimWorld (407 mods).
- **mod-list fix --move ID --to PLACE** moves a mod to a place (1 is first), and **--enable ID --to PLACE** switches one on there.
  Every change now answers with the list as it then stands (`ids`, `keys`).

### Changed

- **undo walks back one change at a time**: each undo marks the change it went back on (`undone` in its record), so pressing it
  again goes back on the one before. Before, a second undo went back on the same change again.
- **Moving and switching off no longer read every mod's files**: only switching on needs to know what is on this PC.
- The RimWorld adapter reads ModsConfig.xml afresh each time a list is asked for, so an undo answers with the list as restored.

## [1.72.0] - 2026-11-22

The first step of D'thorga Companion's own mod manager (the owner, 22 Nov 2026: "We actually should have our own, third-party, mod
managing", after RimSort said only "1 missing mod" for a patch whose author had taken it off the Workshop, without naming it).

### Added

- **mod-list: what is wrong with a game's list of active mods, and why** (`python -m phobos_modkit mod-list check --name GAME
  [--online]`; `docs/mod-list.md`). Missing mods with the likeliest reason they went (taken off the Workshop, no longer subscribed,
  a download not finished, a local folder gone, never seen here), who needs them, and a clue when one of the mods a missing patch
  joined now names the other in its own files; needs switched off or not on this PC; order and clashes as the game itself reads
  them; a mod listed twice; early warnings (a mod the Workshop no longer has, or Steam no longer keeps for you); and mods that do
  not say they work with this game version. **RimWorld** (ModsConfig.xml, the 1.7 game's own rules: a version list replaces the
  plain one, force rules count, needs are not order rules) and **Project Zomboid** (mods/default.txt and each save's mods.txt;
  mod.info by version folder); any other game is told in words that it is not read yet. Checked on the owner's RimWorld (407 mods,
  1.5 s, 9 s with Steam) and Project Zomboid lists (the game not installed: its Workshop mods are counted as "could not be looked
  for", never as missing).
- **mod-list fix, undo and backups**: one change at a time (`--remove`, `--remove-extra`, `--enable`), only with `--apply`, each
  after a byte-for-byte backup of the list; refused while the game or RimSort runs. `undo` refuses when something else changed
  the list since. Both writers give back the owner's real files byte for byte when nothing changes. Recorded in the history log.
- **The check's memory of every mod it has seen**, so a mod is still known after its files go. Backups and memory live in
  D'thorga Companion's folder (new setting `modListPath`, `PHOBOS_MOD_LIST`); nothing deletes either.
- The manifest's `surface` gains `mod-list`.

## [1.71.0] - 2026-11-22

Safe copies for every game (the owner, 22 Nov 2026: "we should be trying to genericize as much as possible too so whatever is
achievable can work across as many individual games and their mods from the get go, or with lesser follow-up at the very least").

### Added

- **rules: every game from the start** (`every-session.md`; the owner's words of 22 Nov 2026, above): a tool, check or Companion
  page is written game-free and what one game needs is data; what cannot be generic yet says what a next game would need.
- **rules/safe-copies.md: what cannot be made again** (the owner's yes of 22 Nov 2026): listed in the same commit as the work that
  first makes it; a game's own files listed once, for the game, so a new game adds two small things and nothing in its mod
  repositories; each kind said truthfully, the narrower when unsure; the numbers and every removal the owner's.
- **safe-copies: a game's own list, kept by any repository** (`config/safe-copies/<game>.json`, read with `--game`). A game's
  saves and settings are the game's, not one mod repository's, so a new game needs one file. This kit keeps the owner's:
  **RimWorld's** saves, Config folder and RimSort lists, moved here from phobos-rimworld with the same set names so their copies
  stay as they are, and, new, **Ostranauts'** saves and settings, **Kenshi's** saves and **Project Zomboid's** saves and settings.
  Their numbers follow the owner's RimWorld choices (the newest two saves, autosaves left out, five earlier copies, K: only), an
  agent default each list says it is.
- **safe-copies: a save that is a folder** is copied, kept and let go whole: `units` with `newest` takes the newest folders, each
  dated by its newest file, `unitExclude` leaves autosave folders out by name, and `status` offers a save that left the rotation
  as one copy with its file count, never thousands of rows.
- **safe-copies: fresh files wait for the next run** when a run asks (`settle`, for the daily run in this version): a file written
  in the last two minutes is left, and a save that is a folder waits whole, so a game saving mid-run is never half copied.
- **safe-copies run-all: every list on the games list, in one run** (`--settle`, `--verify`): each repository's own list and every
  game's list it keeps, so a new game or repository joins by being on the owner's games list. A refused list or a missing
  repository is a row with its reason, and the rest still run; what it did is kept for D'thorga Companion
  (`safe-copies/last-run-all.json`). The games list is the new setting `companionGamesPath` (`PHOBOS_COMPANION_GAMES`, as the
  Companion reads it).
- **safe-copies schedule: the daily run** (the owner's word of 22 Nov 2026), one Windows scheduled task of the owner's own,
  "D'thorga Safe Copies": `--at HH:MM` sets or moves it, `--off` removes it, and on its own it says how it stands and how the
  last run went. Caught up at the next sign-in when the PC was off, never two at once, low priority, no window, no administrator.
- **Settings for where games keep the player's own files** (`game_folders.py`, one row per folder, each with its Windows
  default): `rimsortPath` (declared by phobos-rimworld until now), `ostranautsDataPath`, `kenshiDataPath`, `zomboidDataPath`.

### Fixed

- **safe-copies: a list speaks only for its own sets.** A run marked gone, and `status` offered to let go, every copy of its game
  it had not taken itself, so two lists of one game (Farming Simulator's or Project Zomboid's several repositories, or a game's
  saves kept apart from its art) would have taken each other's copies away. Each copy now records which list made it (`from`;
  one recorded before learns it at the next run), a list speaks only for the sets it names, and two lists naming the same set of
  one game are refused, with both names, until one is renamed.

## [1.70.2] - 2026-11-22

### Fixed

- **Two runs starting together after a kit update build a C# tool once.** Both found the heap reader (or the assembly reader)
  built by the last version and ran `dotnet build` into the same folder at once, and one failed on a file the other held; the
  gate's two Python lanes did so after each version change. The build now takes a lock beside the tool's folder, and a run
  that waited finds the tool built and goes on. The heap-reader test builds its made-up program under the same lock.

### Changed

- **One lock file for the whole kit** (`file_lock.py`): the claims board and safe copies' destinations each had their own copy
  of the same loop; both now hold the shared one, with the same waits and the same words when busy.

## [1.70.1] - 2026-11-22

### Fixed

- **safe-copies restore brings back one file a set lists on its own**, such as one installed style model, when the unit names it
  as status does. It looked only for a folder of that name, so D'thorga Companion's Restore on a model's row found nothing.

## [1.70.0] - 2026-11-22

The owner's word for reports to other authors (22 Nov 2026).

### Added

- **rules/reports.md: how a fault in another author's work is reported, in every game** (owner, 22 Nov 2026: "We'll make this
  the handling of issue reports to all third-party authors, moving forward", after Vehicle Framework's issue #390). Find it with
  the tools and look for an existing report first; a plain draft in the owner's private tracker, ready to paste (the title apart,
  code in fenced blocks, angle brackets in backticks); the owner posts; check how it shows, then mark it posted everywhere.
  Listed in the rules index and in every-session.md's table of files to read before some kinds of work.

## [1.69.0] - 2026-11-22

The owner's go for the safe copies' follow-ups (22 Nov 2026).

### Added

- **safe-copies status says when the repository's copy holds commits not sent yet** (`unsent`), and keeps saying so until a run
  sends them; before this, a failed push was said only once, by the run it failed in.
- **safe-copies status lists copies of files the list no longer takes** (`keptOnly`): a file gone from its source, or a save that
  left the newest pair, each with its size and its earlier copies'.
- **safe-copies let-go removes them, on request**: one named with `--file`, or `--all`; a preview unless `--apply`. It removes the
  copy, its earlier copies and its record from the plain folder only, and refuses any copy the list still takes.

### Changed

- AGENTS.md: let-go joins what safe copies may remove, each copy named and only with --apply.

## [1.68.0] - 2026-11-22

The owner's go for safe copies of their RimWorld saves (22 Nov 2026): the newest pair of their rotation, five earlier versions of
each, on a private, local folder only. Corruption has taken their saves before, and the game's folder is not synced.

### Added

- **safe-copies: `newest`**, for a set that takes only the newest few files it matches, by when each was last written (a save
  rotation). A file that falls out of them keeps its copies and is never called gone.
- **safe-copies: `keepEarlier`**, the first thing the tool lets go, by the owner's word: a set keeps that many earlier copies of
  each file in the plain folder, and the oldest beyond them are deleted from the destination's own `_safe-copies/earlier`, each
  named in the run's record and its report. Nothing at a source, no copy in use, and nothing of a set without it.

### Changed

- AGENTS.md, the README and the guide say exactly what may now go, in place of "never deletes".

## [1.67.0] - 2026-11-22

The owner's go for the next step of safe copies (22 Nov 2026): the notes Claude Code keeps about them, and their game settings,
copied to a private, local folder only.

### Added

- **safe-copies: a personal kind**, for the owner's own files that stay private: notes about them, a game's settings. It follows
  the game-derived rule: a folder marked private and local only, never a repository, and never a folder that looks synced.
- **This repository's own list, config/safe-copies.json**: Claude Code's notes about the owner from every project
  (`projects/*/memory`) and their global instructions (`CLAUDE.md`), personal, under the game id `tools`.
- **A set's root falls back to the default the kit knows for its setting**, so RimWorld's Config folder and the new
  claudeHomePath (CLAUDE_CONFIG_DIR, default `~/.claude`) need no value set by hand.

### Changed

- **The walk skips folders the list could never take a file from**: a list taking `projects/*/memory/**` from Claude Code's folder
  no longer reads its transcripts, logs and caches, and no longer notes their links. phobos-rimworld's plan went from about a
  second to under one, with the same 1,587 files.

## [1.66.0] - 2026-11-21

The owner asked for copies of "our training sets, models, etc." (21 Nov 2026), after the first style model of our own art took
158 minutes of the graphics card to train, and chose the name, the places and the rules for files made from a game's own.

### Added

- **safe-copies: copies of what cannot be made again, kept apart by kind** (docs/safe-copies.md). A repository lists its sets in
  config/safe-copies.json; `plan` says what a run would copy and where each kind may go, `run` copies what changed, `status` says
  what is copied, changed since or never copied, `verify` hashes every copy again, `restore` copies a set back into a folder the
  owner names, and `mark` marks a destination on the owner's word. Nothing is ever deleted, at the source or in a copy.
- **Files made from a game's own never reach a shared place.** They go only to a plain folder marked private and local, which is
  refused when it looks synced (a Synology, OneDrive or Dropbox folder, or a git clone, there or above), and never to a repository.
- **A training is ours only when proven**: every picture listed by hash in its manifest, beside its marker. One unlisted picture
  makes the whole training game-derived; a model follows the training it was made from, and a model no training explains is
  game-derived. Checkpoints and resume files stay in the plain folder only.
- **The repository's copy is committed and pushed after each run**; a quiet run makes no commit, and a failed push is reported and
  sent with the next run. Every run records what rebuilds its copies (each tool's commit, a file's hash) and adds a line to the
  history log.
- Settings safeCopiesPath and safeCopiesRepositoryPath (the Settings page lists them).
- AGENTS.md: safe copies join the list of tools that write, and what they may write where.

## [1.65.1] - 2026-11-21

A program reading look-serve reads one JSON line first; with the game not running it got the error as Markdown instead.

### Fixed

- rimworld-perf look-serve says that the game is not running, or that no snapshot could be taken, in its first line's own shape
  ({"ready": false, "error": ...}), as it already did for a refused snapshot.

## [1.65.0] - 2026-11-21

The owner asked for debugging tools in D'thorga Companion that attach to a game and show "variables in memory" and the
relationships between things, and chose looking inside a snapshot of the running game first (20 Nov 2026).

### Added

- **The heap reader looks inside a running .NET game** (docs/heap-reader.md): a Windows snapshot, a pause of about half a second
  (431 to 470 ms on the owner's colony), then every object by type, one kind's objects each described, any object with every value
  it holds (enums by name, structs opened, lists and dictionaries as their items), what holds it, and paths from a root that say
  why it is still in memory, or that nothing holds it. No limit on objects: 27.4 million read in 17.6 s. Read-only.
- dotnet/PhobosModKit.Heap, the reader, on Microsoft's ClrMD 4.2.751201 (MIT): the kit's one C# package, by the owner's yes.
  It loads only the memory-reading library beside the running program's own coreclr.dll in the install the caller names;
  RimWorld 1.7's (Waylith) is not signed by Microsoft, so that folder check stands in for the signature check.
- heap_reader: run_requests for a command line (one snapshot, then let go), Session for a program (held, at most ten minutes, the
  owner's choice), and the reports.
- rimworld-perf look (every object by type and by mod, kept beside the gcdump heaps so heap-report and heap-compare read it),
  look-kind (with --open, --match, --largest), look-why, and look-serve, which holds a snapshot and answers one JSON request a
  line for D'thorga Companion; manifest surface look-inside.
- programs lists the heap reader, and bundle carries it ready-built in heap/.

### Changed

- dotnet_tools: how the kit's C# tools are built, published and found, once; the assembly reader uses it, with the same names
  as before.
- A heap report from a snapshot says what a snapshot is: no collection forced, garbage included, how long the game paused, the
  free space; it no longer points to a gcdump file it does not have.
- AGENTS.md: two written exceptions, the owner's of 20 Nov 2026: ClrMD as the one C# package, and loading a game's own
  memory-reading library (never a mod's file); reading a game's memory is reading, asked for before every snapshot.

### First real use

- On the owner's colony, 453 MB of XML (9.8 million objects, 10,499 documents) was live: every mod's patch list, which the game
  clears after loading, read again by Vanilla Expanded Framework's settings code, so the game loads every patch file again and
  keeps it. Recorded in phobos-rimworld.

## [1.64.0] - 2026-11-20

### Changed

- **Going back to a backup removes the mod's repeated backups** (the owner, 20 Nov 2026: removing them "should be part of the
  normal process of install/updating mods"). installs restore runs the same removal as dedupe, both kinds, for the mod it moved,
  keeping the oldest of each run, and says which it removed; its data adds removedRepeats and tidyProblem. A failure there is
  reported and the go-back still stands.

### Added

- installs.tidy and installs.tidy_lines: the removal for a repository's own install command to run after an install, never
  raising, with its lines for a person. phobos-rimworld's deploy.py runs it (docs/installs.md).

## [1.63.0] - 2026-11-20

### Changed

- rules/designs.md gains a second rule, the owner's for every mod and game (20 Nov 2026): a behaviour that puts the player's
  things or people at risk has its own setting to switch it off, on by default unless its risk is high or higher, then off; the
  design record grades the risk and says why. A new rule raises the middle number.

## [1.62.0] - 2026-11-20

For D'thorga Companion's release audit (the owner, 20 November 2026: the Companion is to be released for others): A4, ship the
kit's compiled tools built, and B7, each tool says what it needs.

### Added

- programs status: every other program the tools use (git, the kit's XML indexer and assembly reader, .NET 10, Microsoft's
  diagnostics tools, ilspycmd, Steam, and a game's own through its adapter: RimSort's todds for RimWorld), whether each is on this
  PC and how it was found, what needs it, and where to get it. It only looks, and runs none of them (docs/programs.md).
- programs bundle --out FOLDER: builds the XML indexer and the assembly reader (published to need only the .NET 10 runtime) and
  copies them into one folder, stamped last with bundle.json, for an installer to carry.

### Changed

- The XML indexer and the assembly reader are found ready-built first, in PHOBOS_MODKIT_TOOLS or a tools folder beside the kit's
  package folder, before any build: a PC that installs them needs neither Rust nor the .NET SDK.

## [1.61.1] - 2026-11-20

### Fixed

- rimworld-update-check's manifest gives it the update-check surface, so D'thorga Companion finds it by role, and calls its effect
  runs (it decompiles new builds with ilspycmd, as rimworld-archive compare does), so a program runs it on a person's press. It no
  longer offers a question of its own: it needs a repository, which a page of reports does not give.

## [1.61.0] - 2026-11-20

For D'thorga Companion's Since you last played: the checks an agent ran by hand after the updates of 18-20 November 2026 (the
owner's request, by question card: "All four").

### Added

- rimworld-update-check: the game or mods updated; what does it mean for ours? One run, four parts: whether every member our C#
  names still exists (rimworld-targets' check), whether an update touched the members a temporary patch's fault lives in
  (the repository's config/temporary-patches.json), how big each kept update was with the new types it brought, and whether our
  XML patches still find their Defs and, for a simple xpath, the node inside, as written, then in the patched-Defs file. The
  repository says what is ours in config/update-check.json. On the owner's game it found every one of 622 targets and 371 Def
  names, and flagged VFE Factory's belt tick for row 12 (docs/rimworld-update-check.md).

### Changed

- rimworld-targets' check is a function (targets_cli.check) the new command shares; its report is unchanged.

## [1.60.0] - 2026-11-20

A shared rule for licences (the owner's decisions of 20 November 2026, by question card).

### Added

- rules/licences.md: code, data and documents stay MIT; our own art and sound are CC BY 4.0, credited to House D'thorga; the names
  D'thorga and House D'thorga, the mods' and tools' names and their preview images are kept out of both grants, so a fork or
  reupload uses its own name. It gives the two paragraphs every repository's LICENSE adds, read before writing a LICENSE, starting
  a repository or preparing a mod's first public page.

### Changed

- This repository's LICENSE carries the two paragraphs. Nothing it granted before is withdrawn.

## [1.59.0] - 2026-11-20

For D'thorga Companion's screenshot gallery on the Timeline (docs/later.md, item 5, agreed by the owner on 19 November 2026).

### Added

- game-files screenshots: only one game's screenshots, from the same folders the report reads (its own and Steam's), up to 2,000
  newest first with the counts covering all. It does not size the data folder or the saves, so it answers at once (0.3 s for the
  owner's 330 RimWorld screenshots).

## [1.58.0] - 2026-11-20

For D'thorga Companion's Add a game from Steam (docs/later.md, item 5, agreed by the owner on 19 November 2026; built overnight on
their go-ahead of 20 November).

### Added

- game-files steam-games gives each game up to three candidates for its data folder (dataGuesses: path, score, reason), surest
  first, read in one look at the usual homes.

### Fixed

- The data folder is found where Windows keeps Documents (the owner's is moved into SynologyDrive, so Documents\My Games was never
  looked in), or PHOBOS_DOCUMENTS. Names that differ the way games' folders do now match: FarmingSimulator2025 for Farming
  Simulator 25, Zomboid for Project Zomboid, AutomationGame for Automation. A folder for the game's mods or backups ranks below the
  game's own, and mod managers' copies (Vortex) are not looked inside.
- Looking for a data folder takes 0.4 s instead of 15 s on the owner's PC: folders are read with os.scandir, and temporary files
  are not looked inside.

## [1.57.1] - 2026-11-20

The owner, on D'thorga Companion's code viewer (20 November 2026): "It doesn't seem to be showing the full extent of the code
that was/is involved? I've had this feeling for sometime now." For an entry not yet committed it showed 25 files and 104 lines
of D'thorga Farming's first build, which was 113 files and 5,432 lines.

### Fixed

- changes entry, for an entry in no commit yet, now shows every new file git has not been told of, added whole, beside the edits
  to files it tracks. They were left out, and a new feature is mostly new files. Files .gitignore leaves out are skipped; a new
  file over 2 MB, or with a NUL byte near its start, is listed as binary.

## [1.57.0] - 2026-11-20

The owner (20 November 2026): the Waylith fix in 1.54.0 is truly effective only once D'thorga Companion's own install and encode steps
carry it. Its install runs the repository's deploy, and its encode runs this kit, but its texture check read names and dates only, so a
mod whose textures Waylith unpacks looked in step and was never offered encoding. A first check of the owner's 358 active mods found
4,770 such textures in 116 mods, about 7.75 GiB of what Graphics Settings' profiler counts.

### Added

- rimworld-textures status counts, for each mod, the encoded textures Waylith unpacks that encode would shorten (unpacked, unpackedPaths;
  totals unpackedMods and unpacked), in their own section and in the title. Those left whole are not counted, since encode cannot help.
- Each .dds header is read once and its verdict remembered in the kit's cache (rimworld-textures/dds-headers.sqlite) by path, size and
  date; only new or changed files are read again, and the file is rewritten only when something changed. The JSON says how many were
  read this run (headersReadNow). On the owner's PC the first run took about 9 seconds, later ones about 0.3 seconds more than before.
- textures.HeaderCache and textures.classify; check_folder takes headers to count them.

### Compatibility and limits

- A mod with only unpacked textures now counts as needing encoding (Freshness.needs_encoding), so a program offering encode from it
  offers it for those mods too.

## [1.56.0] - 2026-11-20

A new shared rule, at the owner's word (20 November 2026): a new behaviour in any game or mod says what outside the thing itself
notices it. A review of the RimWorld vehicles had found them detailed within each vehicle, with almost nothing reaching the rest
of the game.

### Added

- rules/designs.md, read before designing or building a new behaviour: the three questions every new behaviour answers (what it
  lets the player do, what it stops them doing, how it changes the way they do things; the owner's rule of 8 November 2026, moved
  here from phobos-rimworld so the four stand together) and the new fourth (what outside the thing itself notices; nothing is
  allowed as a stated choice, never by accident). every-session.md's table and the rules index name it.

## [1.55.0] - 2026-11-20

For D'thorga Companion's automatic records backup (the owner, 20 November 2026: "every few hours when it's open, and if the
schedule is missed, the soonest next opportunity should then arise"). The owner had found backups not working: no folder had
ever been saved, and nothing ran by itself.

### Added

- records status --every-hours N adds due (a folder is chosen, and there is no copy yet or the newest is N hours old or more)
  and everyHours; every status adds ageHours. records backup --automatic marks the copy as made by the Companion's own timer, in
  its backup.json and in each copy status lists.

### Fixed

- A backup folder that cannot be reached or written to (a drive not there, a NAS asleep) is refused in words, copying nothing and
  leaving no partial folder, instead of stopping with Python's own error.

## [1.54.0] - 2026-11-20

The owner asked (20 November 2026) why D'thorga Vehicles held 2.0 GB of textures in Graphics Settings' memory profiler, more than
mods with larger art. The game was running on Waylith, which unpacks a compressed texture to plain pixels, at four times the memory,
when any mip level four or more pixels tall has a height that is not a multiple of four: 255 of the mod's 459 textures, 1.9 of its
2.0 GiB. The owner chose to shorten the mip chains when encoding.

### Added

- rimworld-textures encode shortens the mip chain of every .dds in the named mods that Waylith would unpack, those todds left alone
  included: the chain is cut just before the first such level, the header's mip count lowered and the smaller levels dropped; the
  full-size picture is untouched. A texture that would keep fewer than four levels is left whole (agent default: it would shimmer when
  zoomed out). Only block-compressed 2D files whose size the header fully explains are changed. The report and its JSON give, for each
  mod, mip chains shortened, left whole and any that could not be written; a failure to write one makes the run fail.
- textures.trim_folder, trim_mips, read_layout and kept_mips, for phobos-rimworld's deploy to use after its own todds run.

### Compatibility and limits

- Not yet seen in game. Predicted from the installed files: D'thorga Vehicles from 2.0 to about 0.6 GiB in the profiler, with the
  Osprey's 24 nacelle frames (heights 654 to 1156) still unpacked. Unity's own loader reads a shorter chain as it reads any other.

## [1.53.0] - 2026-11-20

The owner's screen note on D'thorga Companion's Mods page (20 November 2026): "Why is it showing me as taking away nine
entries?" Two sessions had both numbered their work Framework 0.184.0; the one installed was renumbered, and its nine entries
read as a loss though their code was still in the repository.

### Added

- installs status sets aside, from what installing from the repository would lose, the entries a changelog cannot call lost:
  a version number used twice (both copies have it, with no entry in common) and uncommitted work the repository's changelog
  does not hold now (the install record says the copy was built with uncommitted changes, under a version newer than any in the
  repository). The update's JSON adds unlisted and unlistedWhy (reused or uncommitted, by version); the state is unlisted when
  nothing else differs, and the Markdown says why for each version. An entry dropped from a version both share, and any move to
  a backup, is still a loss.

## [1.52.0] - 2026-11-20

The owner asked (20 November 2026) for one command to read what a vehicle has saved, after a fault on a dirt bike could be
traced only by reading the save by hand: the index held each thing's def, place and health, but none of what its comps
wrote.

### Added

- rimworld-save thing ID: one thing's saved data in full, every value its comps and mods wrote with its path inside the
  thing, dictionaries paired as name[key], list items numbered. The things it holds are listed and left out unless --held;
  --path and --value narrow it. It reads only that thing's bytes from the save (a 200 KB vehicle in a 340 MB save in a
  moment), and refuses once the save has been saved again since it was indexed.
- xml-index: a column may hold an element's byte offsets in the input (offset = "start" or "end"); a UTF-8 byte-order
  mark is counted, as RimWorld's saves begin with one. The save schema records them for every thing, so older indexes
  are rebuilt on their next use.

## [1.51.0] - 2026-11-20

For D'thorga Companion's "Since you last played" line on the Mods page (the owner's go-ahead, 20 November 2026): what updated since the session before, and whether those updates changed a method our mods patch.

### Added

- game-files report --since previous: the launch before the last. Steam records only the latest launch, so while a game runs "since you last played" meant since this launch; each report now remembers the launch it sees in the kit's cache (the newest 30 per game), and until it has seen an earlier one it uses the last and says so. The report's changed part adds sincePrevious, previousLaunchAt and launchesSeen.
- rimworld-patches targets --updates gives each change's newestKept: when the assembly archive first kept the newer build, as an ISO time, so a program can tell an update since the last launch from an older one.
- rimworld-archive snapshot carries the manifest surface updates, so a program can offer to keep new builds before comparing them.

## [1.50.0] - 2026-11-20

The owner asked (20 November 2026) for an ongoing cleanup in D'thorga Companion, with their yes before anything goes; the listing found 33.7 GB, 29 GB of it the kit's development build, beside install backups they may want to keep.

### Added

- cleanup --group, repeatable: only the groups named are listed or deleted, so a program can let its user keep some, such as install backups. The git file-watcher daemons are a group of their own then, stopped only when named.
- cleanup's JSON gives each group's items, bytes and reason (data.groups) and how many git file-watcher daemons run (data.daemons).

## [1.49.0] - 2026-11-19

The owner chose (19 November 2026) that D'thorga Companion should read and compare other authors' code on their press: follow one of our patches into the method it patches, and see what an update changed. The tools could already do both from a console, but only phobos-rimworld's own script knew where the source clones and decompiles were kept.

### Added

- rimworld-code show: a type's or member's source from the best copy kept, public clones first, then the repository's own decompiles, then the kit's. Each line comes with its own number, and the decompiler's IL notes are left out. The first search indexes every place once (about four minutes on the owner's machine), then answers in under a second.
- rimworld-code holder: which of the game's and active mods' assemblies declares a type, and which mod ships it, read through metadata alone (about five seconds).
- rimworld-code decompile: decompiles one assembly into the kit's cache on request, once per build, shared with code compare and rimworld-upstream.
- rimworld-archive list gives each kept file as data (owner, versions kept, the newest and the one before), so a program can offer a comparison wherever there are two.
- Manifest surfaces other-code (rimworld-code's three reports) and updates (rimworld-archive list and compare).

## [1.48.0] - 2026-11-19

The owner found the top of D'thorga Companion's atlas cluttered (19 November 2026): every save report opened with one long sentence naming the save, how it was read and a count of every kind of element in it, and the atlas added another for the world seed.

### Added

- A report may carry facts: short labelled values saying where it came from, such as the save it read. JSON gives them as a list of label and value under report.facts (an empty list when a report has none); Markdown prints them as one line before the opening. Redaction reaches them as it does every other text.

### Changed

- **rimworld-save reports open with facts instead of the "Index of" sentence**: Save, Read (now, from a frozen copy, in how many seconds; or from the index already built) and, when built just now, how many elements the index holds. The count of each kind of element moved to the JSON data, as elements.
- The atlas gives the world seed and the number of surface tiles as facts; its note on how tile positions are worked out stays as the opening line.

## [1.47.0] - 2026-11-19

The owner chose (19 November 2026) to run memory profiling from D'thorga Companion rather than through agents, and two reloads asked for during watches never reached the log; a program could not stop a watch, follow it, or put the owner's intentions beside its figures.

### Added

- rimworld-perf watch-status: a running or kept watch as it stands, in about 0.2 s, light enough for a program to read every few seconds: its state (running, finishing, ended, or cut off when its watcher stopped without finishing), the latest figures, the timeline so far, the marks and the watches kept. .NET's figures come from dotnet-counters' own file as far as it has been written.
- rimworld-perf watch-stop ends a running watch early from another console or a program: it writes a stop file the watch looks for every second, and the watch then stops dotnet-counters too and writes its report as usual.
- rimworld-perf watch-mark puts your own words beside a watch's figures ("reloading now"), now or at a moment up to a minute either side of it.
- The manifest surface memory-watch on watch, watch-report, watch-status, watch-stop and watch-mark, so a program finds them without naming the game.

### Changed

- **A watch's report says what happened before any figure**: the saves the log shows loaded, or in bold that none was; your marks; the errors logged; and, in bold, a mark naming a load or reload that no save loading followed within 3 minutes. The jumps table names your marks beside the log's events.
- rimworld-perf's --json answers a failure (the game not running, a watch not found) with ok false and the reason in data, as every other tool refuses, so a program can say it in words.
- watch-report with no name reads the watch still running, if one is, before a newer one; a report of a running watch says so instead of "it ended because".

## [1.46.0] - 2026-11-19

The owner asked (19 November 2026) what the games themselves write that D'thorga Companion could show, made general so a new game needs little setting up, and said yes to the views proposed.

### Added

- game-files report, for any Steam game: what changed since you last played (the build, and every Workshop item Steam updated since its last launch, named from the item's own files where they name it), the saves newest first with autosaves marked, the screenshots (the game's own and Steam's), and where the data folder's space goes beside the install's and the Workshop's. About a second for RimWorld. Checked on RimWorld, Farming Simulator 25 and Project Zomboid.
- game-files steam-games: every game Steam has installed, from its library records.
- steamPath (PHOBOS_STEAM), Steam's own folder, listed with every other setting.

### Fixed

- claims could lose a claim when many sessions took one at once on Windows (seen once in a gate run, 11 of 12): Windows can answer a lock being let go, or a file a virus scanner holds for a moment, with a refusal rather than "busy", and the claim was dropped. Those are now waited out. The cause is likely but was not reproduced; the test now runs 24 sessions at once and names any error.
## [1.45.1] - 2026-11-19

The first memory watch with the runtime's counters (19 November 2026) showed the .NET heap labelled wrongly: its size counts the gaps between objects.

### Fixed

- rimworld-perf watch called the runtime's whole heap "live". Its size counts the gaps between objects too (Microsoft's runtime metrics reference), so the report now shows the heap with its gaps, then live objects and gaps apart, and its closing line says how .NET's share splits.
- rimworld-perf heap compares its snapshot with the runtime's live objects (the heap less its gaps), since a snapshot lists objects only; it had compared with the heap and gaps together, so a snapshot looked more partial than it was.
## [1.45.0] - 2026-11-19

The owner said yes (19 November 2026) to a Decisions page in D'thorga Companion, gathering the choices agents made for them to revise.

### Added

- decisions list: each repository's open questions from its config/decisions.json, with their options, the agent's lean and why, open ones first, and the owner's answer where given.
- decisions answer records the owner's answer (an option, or other with words), one line appended to a file per repository in the Companion's folder; the last answer decides. Agents act on an answer and remove the decision from the config in the same commit.
- companionDecisionsPath (PHOBOS_DECISIONS), the folder for those answers, listed with every other setting.
## [1.44.0] - 2026-11-19

The owner said yes (19 November 2026) to a claims board, so agent sessions sharing the machine stop asking each other in messages which version number is free.

### Added

- claims list, take and release: one board where a session holds a version number, a test row or a file, refused while another session holds the same thing (compared ignoring case and spacing). A claim over a day old is shown as old, and --force takes it over. Changes hold a lock file and write the board whole, so sessions taking at once lose nothing.
- claimsPath (PHOBOS_CLAIMS), the board's file, listed with every other setting.
- A shared rule in rules/every-session.md: take a claim before using anything another session may want, release it once committed, and ask a claim's holder rather than pick around it.

### Fixed

- records backup and screen-notes resolve and reopen now answer a refusal in JSON (ok false, with the reason) when asked for JSON, as every other command does, instead of plain text a program could not read.
## [1.43.0] - 2026-11-19

The owner said yes (19 November 2026) to backing up D'thorga Companion's own records, which sit in a folder their NAS does not back up.

### Added

- records status: what would be copied (everything in the Companion's folder but the window's browser cache, and any record a setting keeps elsewhere), the backup folder, the copies already there, and whether the newest is at least a week old.
- records backup copies them into a new folder named for the local time, written whole, with a backup.json saying what it holds. It never deletes.
- recordsBackupPath (PHOBOS_RECORDS_BACKUP), the folder the copies go into, listed with every other setting.
## [1.42.0] - 2026-11-19

The owner asked (19 November 2026) to take memory profiles of the running game and see where it goes, after RimWorld's use climbed from about 12.5 GB to 17.5 GB and more.

### Added

- rimworld-perf watch: the game's memory over minutes or hours without pausing it. Every few seconds, what it claimed and what is in RAM (Windows' own figures), and .NET's heap and collector (dotnet-counters, attached once; --no-counters leaves them out); every minute, the memory map by kind, block and block size, and code and mapped files by name. Ctrl+C, the game closing or the time running out ends it, keeping everything.
- Its report says whether memory held steady, climbed in jumps or climbed steadily; the start, end, lowest, average and highest of each figure; .NET's share and the rest; the largest jumps with the saves loaded and errors logged around each; the figures over time as a chart; and which blocks grew, naming the one that is .NET's heap. watch-report shows a kept watch again; list shows them.
- process_memory: a program's memory figures and memory map, read from outside on Windows (figures on Linux too); nothing in the program is read or paused.

### Fixed

- rimworld-perf heap no longer presents a partial snapshot as the whole heap. dotnet-gcdump stopped at 10,000,003 objects and 667 MB on a heap the runtime had counted at 6 GB and more; heap now reads the runtime's own count straight after, and says in bold when the snapshot holds less than 90% of it. Older snapshots near ten million objects are flagged too.
- The heap report's shares are of what the tool listed, so they no longer add up to more than 100%. It also says how long taking the snapshot took, which is about how long the game was paused.
## [1.41.0] - 2026-11-19

The owner said yes (19 November 2026) to a "something's off" key in D'thorga Companion whose notes agent sessions read at the start.

### Added

- screen-notes list: what the owner flagged in the Companion, newest first, each with its page, address, words, the Companion's version and the path of its picture; --all adds the dealt-with ones.
- screen-notes resolve ID --how WORDS marks a note dealt with, writing resolved.json beside it; reopen undoes that. Nothing is ever deleted.
## [1.40.0] - 2026-11-19

The owner asked (19 November 2026) for repeated backups to be removable, for new settings to be followed alongside the timeline, and for paging further back in D'thorga Companion.

### Added

- installs status marks backups that repeat the one before them: identical (the same file for file) or rebuilt (the same version and files but the assemblies, with none of the mod's own sources changed between their commits). installs dedupe removes them, keeping the oldest of each run, after checking each again. Digests are kept in the cache, so only new backups are read.
- installs settings: every setting the repository's mods ever added, removed or gave a new default, newest first, from the repository's own settingsHistory command in installs.json.
- history timeline adds those settings changes as facts (setting-added, setting-removed, setting-default) on each mod's lane.
- changes list --versions 0 gives every version, and connections history --limit gives more than 25 commits (up to 500), so a program can page further back.
## [1.39.0] - 2026-11-19

The owner asked (19 November 2026) to show "how the contents of our mods, code, etc. is consisted of in a graphical manner", for D'thorga Companion.

### Added

- makeup now: every committed file by product (a changelog's folder; a C# project by its ModFolder), kind (code, tests, data, words, pictures, sounds, build, other), language, lines and size. 0.3 s for phobos-rimworld.
- makeup growth: the same totalled by kind and by product, one point a day since the first commit; each file version's lines are kept in the kit's cache, so a run reads only new versions (about 2 s for phobos-rimworld's whole history).
- makeup churn: the files commits changed lately, how often, lines added and removed, and when last.
- makeup census: each product's Defs by type, pictures, sounds and text keys.
## [1.38.0] - 2026-11-19

For D'thorga Companion's cross-links (19 November 2026, docs/cross-links.md there, S2): pins as installs.

### Added

- pins status: which version of this kit each repository pins (the commit its HEAD records), how many versions newer this kit is, and what moving the pin would bring, version by version, from this kit's changelog.

### Fixed

- The connections tests' .NET fixture no longer fails the gate now and then: the gate runs the tests under two Pythons at once, and the second build could find the first's DLL still open. It now waits and builds again.
## [1.37.1] - 2026-11-19

### Fixed

- The manifest marks rimworld-patches targets as a patch-targets reader (surface patch-targets), so a program can find it for any game whose tools have one without naming the game.
## [1.37.0] - 2026-11-19

For D'thorga Companion's cross-links (19 November 2026, docs/cross-links.md there, L5): risk where it sits.

### Added

- rimworld-patches targets: each method a repository's code patches (from its connections graph), with every other active mod patching the same method and how many of their patches may skip the original; with --updates, what the archive's newest update of that file changed in it (rimworld-upstream's comparison: new signature, new body or removed). About 5 s on the owner's list.
## [1.36.0] - 2026-11-19

For D'thorga Companion's cross-links (19 November 2026, docs/cross-links.md there, L3): test rows joined to code.

### Added

- test-pass code: where the code notes each test row's keys, as strings in C#, Lua or Python (a key built at run time by its prefix), each placed in the method, function or type that holds it, with the rows it stands for; and the keys no code writes as the map names them. Folders named tests are skipped.
## [1.35.0] - 2026-11-19

For D'thorga Companion's cross-links (19 November 2026, docs/cross-links.md there, L1): the game's log as a page, its stack lines leading to code.

### Added

- rimworld-log: each signature's JSON names its stack frames (method, source file and line where the log gives them, assembly), nearest the fault first; a message without an exception gives the stack that logged it.
- rimworld-log --brief: with --json, only the top signatures of the listed levels, without their line lists, and as many of each comparison list with counts for all: a page's worth (about 300 KB instead of 4 MB from a 200,000-line log).
- The manifest marks rimworld-log as a log reader (surface log), so a program can offer a log page for any game whose tools have one.
## [1.34.0] - 2026-11-19

For D'thorga Companion's cross-links (19 November 2026, docs/cross-links.md there, L2): a thing's own history.

### Added

- connections history: the commits that changed one thing's lines (a method, class, Def or function), newest first, followed back as the lines moved (git's line-range log), each with the changelog entries that commit wrote: why the thing changed. At most 25 commits, saying when there are more.
## [1.33.0] - 2026-11-19

The owner asked for it (19 November 2026): "flow-charts and the such which show relationships between functions, classes, etc. of the code I'm viewing", with exact C# from built code, for C#, XML Defs, Lua and Python, in D'thorga Companion's code viewer and a page of its own.

### Added

- connections: how a repository's code fits together, as one graph for every language: summary, find, around (everything one connection away, grouped: calls and called by, holds and belongs to, builds on, overrides, patches, uses, imports), flow (the calls a few steps each way) and changed (the things a commit's lines changed, read from each file as it stood). Every connection says whether it is exact. Kept in the kit's cache and read again when a file it came from changes: about 7 s the first time for phobos-rimworld or phobos-ostranauts, under a second after.
- The assembly reader reads which methods call which (calls): exact from an assembly's metadata and method bodies, across the game and other mods, with the calls a method's lambdas, local functions, iterators and async parts make counted as its own. C# connections come from it, placed in the source by the code scanner; where nothing is built, from the source by name.
- XML Defs (parents exact; Defs and C# classes used), Lua (by name: functions, calls, require) and Python (Python's own parser; calls by name).

### Changed

- The assembly reader's build and run helpers moved from the RimWorld adapter to a module of their own (assemblies), so a tool that is not RimWorld's can use them; rimworld-patches and rimworld-targets use them as before.
## [1.32.0] - 2026-11-19

For D'thorga Companion's shared-code audit (19 November 2026, docs/shared-code-audit.md there, X1): its Home page read changelogs with a parser of its own beside this kit's.

### Added

- changes pending: what each changelog has not released yet (entries with no version, and the newest Draft version with its date and how many older drafts), for one or more repositories in one run. It reads the files only, never git: about 0.35 s for three repositories, quick enough for a program's first page.

### Changed

- changes list reads each changelog it has just found straight from disk, instead of walking the repository again for each one: about 0.95 s instead of 1.65 s for phobos-rimworld.
## [1.31.0] - 2026-11-19

From the owner's first look at D'thorga Companion's Timeline (19 November 2026): "I'm unable to view the applicable changes to the code, as you can in normal views".

### Added

- history at gives each entry the commit that wrote it, as the changelog stood then (its first 12 characters, or null), so a program can offer the code behind any entry of an old changelog, as changes list does for today's.
- changes.entry_commits reads a changelog as it stood at a commit when given one (at).
## [1.30.0] - 2026-11-19

The owner asked for it (19 November 2026): "a timeline ... that records/shows how updates were applied, changed, removed, etc. over time ... I like coming back and reading the CHANGELOGs from a particular update-in-moment but I can't because it is now lost to time", with the history kept in D'thorga Companion's own folder and "a central settings page where everything or at least, most, of these sorts of things are managed".

### Added

- history timeline: every fact about a game's products over time, newest first. From git, back to each repository's first commit: a changelog started, a version written, released or removed, entries added, reworded or removed, a product renamed, a product ended and the product it was merged into. From this PC's history log: installed, went back, backed up, built, textures encoded. Facts from git are cached, so only new commits are read after the first time (about 4 s, then under a second, for phobos-rimworld).
- history at: any changelog as it stood at a commit or a moment, each entry marked kept, reworded (with its words now) or removed, and a count of what was added since. A removed changelog can still be read.
- The history log: one JSON line a fact, one file a game, in the history folder of D'thorga Companion's own folder (historyPath, PHOBOS_HISTORY). installs writes installed, backed up, went back and built; an install through a repository's deploy writes installed through the install record; rimworld-textures encode writes encoded. Recorded from 19 November 2026 on; earlier installs were not recovered (owner's choice).
- The central settings file: settings.json in D'thorga Companion's own folder (PHOBOS_SETTINGS names another), read after a repository's own settings file and before the default, for every path the tools read.
- settings list: every setting the tools read, its value, and whether it comes from the environment, a repository's own file, the central file or the default; a repository declares its own scripts' settings in config/settings.json. settings set writes one into the central file, or clears it.
- changes entry --commit: one commit's code with every entry it wrote, for a fact on the timeline.
- rules/first-class.md, a design for the owner to edit and not yet rules: the six properties that make a thing first-class (an identity not a label, an address, a history, the same shape in every game, one shape in tools and window, rules can be about it), eleven citizens with how far each is today, and principles such as "identity is origin and continuity, never the label". The timeline is built on the first five.
- rules list marks a file whose status says it is not yet rules as "a design to edit", and counts no rules in it.

### Changed

- paths.where says which layer a value comes from; paths.companion_data and changes.product_name moved to where every tool can use them.
- The tests point the history log and the central settings file into a folder of their own. Found while building it: two test runs had written stand-in installs into the owner's real history log; those lines were removed before anything else read them.
## [1.29.0] - 2026-11-19

The owner asked for it (19 November 2026), after D'thorga Companion read every mod as changed because .NET stamped the git commit into each assembly.

### Added

- A shared rule, in rules/builds.md: the same code builds to the same bytes, whatever the commit, the clock or the folder. Nothing that changes from build to build goes into what is built; the commit belongs in the install record, the changelog or the tag. For .NET, Deterministic and IncludeSourceRevisionInInformationalVersion set to false in Directory.Build.props, and how to check.
- rules/every-session.md says which file to read before which kind of work, starting with builds.md.

### Changed

- The kit's own .NET helpers follow the rule: dotnet/Directory.Build.props no longer lets the SDK stamp the commit.

## [1.28.0] - 2026-11-19

### Fixed

- An entry that many versions repeat word for word, such as "Not yet tested in game.", was given the commit that first ever wrote that line, in every version. Seen on the owner's Changes page the same day: 0.142.0 and 0.141.0 each split off their last entry into a group of its own. Each entry's commit now comes from git blame, by version and first line, with the history pass kept for entries no longer in the changelog.

## [1.27.0] - 2026-11-19

### Added

- installs status names, for a changed assembly that was not only rebuilt, the sources that changed since the installed commit (sources, up to five, and sourcesInAll). Found the same day: turning off .NET's commit stamp in phobos-rimworld's shared build file changed every mod's build inputs, so every assembly read as changed with nothing to say why; now each names Directory.Build.props.

## [1.26.0] - 2026-11-19

From the owner's look at the Companion's Mods page (19 November 2026): "It seems to see changes in DLLs, across the board, where there might not be any", and a tidier page with fewer repeated buttons.

### Added

- changes.entry_commits: every entry a changelog ever held, with the commit that first added its first line, from one pass over its history (about 0.4 s for seven changelogs). changes list and installs status give each entry its commit, so a program can offer one "show the code" for all the entries one commit wrote; changes entry takes its commit from the same pass, so both always agree.
- installs status marks a changed assembly as rebuilt when its project's own sources (its folder, its compiled includes, the shared build files) have not changed since the installed commit, committed or not, with no new source files. Found on the owner's PC: .NET stamps the current git commit into every assembly it builds, so every commit anywhere changed every rebuilt assembly by about 100 bytes. A rebuilt assembly still counts as a change.
- Two states for a mod whose changelogs agree but whose files differ: rebuilt (every changed file only rebuilt) and unlogged (something else changed that no entry describes). A mod in this case read as up to date before.

### Changed

- installs status says what it is doing while it matches entries to their commits.

## [1.25.1] - 2026-11-19

### Changed

- rules/README.md says to name the shared rules' path in backticks, never as a Markdown link: on GitHub a pinned kit's folder is a pointer to this repository, and a link into it leads nowhere. Found when phobos-rimworld's link check refused the first such link. No rule changed.

## [1.25.0] - 2026-11-19

Asked for by the owner (19 November 2026), on choosing how commits are cut for the Companion's code viewer: "a central point from which global rules for all mods can be read and modified", as a folder in this repository to be used as the root for such rules from now on.

### Added

- rules/: the rules every Phobos and D'thorga repository shares. rules/every-session.md is read at the start of every session; rules/README.md says what the folder holds, how a repository takes the rules up, how a rule is changed and where a rule belongs.
- The first shared rules, on commits and changelog entries (the owner's choice): a change and its entry go in one commit; separate changes are committed separately where they are separate anyway, one finished before the next is started; one piece of work stays one commit; nothing is untangled afterwards by staging part of a file; a batch may share a version; an entry keeps its opening words when reworded.
- rules list prints the rule files with when each is read and how many rules it holds. rules check --root REPO says whether a repository reads them (the import in its CLAUDE.md, the pointer in its AGENTS.md, the file its pin holds) and fails when one is missing, for a repository's gate.
- This repository reads its own rules: a CLAUDE.md that imports AGENTS.md and rules/every-session.md.

### Compatibility

- Twelve rules repeated across the repositories are listed in rules/README.md as waiting to move; none was moved. A new or changed rule raises this repository's middle version number from now on, a rewording the last.

## [1.24.1] - 2026-11-19

### Added

- installs status gives each mod's changelog as a path in the repository (changelog), so a program can ask changes for the code behind any entry it lists.

## [1.24.0] - 2026-11-19

Asked for by the owner for D'thorga Companion (19 November 2026): progress bars with status updates wherever they fit, and a code viewer showing the code behind any changelog entry, for every game they mod and not only RimWorld.

### Added

- Progress lines: with PHOBOS_MODKIT_PROGRESS=1 a command writes one JSON line a step to standard error (label, step and of when it can count, detail for a line of the work's own output). Standard output is untouched, and without the variable nothing changes. installs (status, backup, restore, build, install), rimworld-textures (status, encode), rimworld-save and changes speak them.
- progress.run_streaming runs a repository's own command, passes its progress lines on and turns its ordinary output into details, so a build or an install can report each project and mod as it goes. installs build and install use it.
- changes list: every changelog in a repository with its newest versions and their entries. changes entry: the code behind one entry, as the commit that first wrote it into its changelog (found with git log -S) and that commit's diff, file by file with line numbers, code first; an entry in no commit yet shows the uncommitted changes. It names the other entries the same commit wrote. No game in it: checked on RimWorld, Ostranauts, Project Zomboid and Kenshi repositories.
- The manifest's surface gains changes; installs.parse_changelog keeps each version's heading text (headings).

### Compatibility

- Nothing changes for a caller that does not set the variable. A changelog needs no new markup for changes to read it.

## [1.23.0] - 2026-11-18

The third tool the owner wanted that day (18 November 2026): a watch on the mods we tie into, so a change to a method we patch is found on purpose rather than by chance. Vehicle Framework's upgrade research check (VF-412) had been noticed by hand; this finds it, and twelve more like it, in 34 seconds.

### Added

- rimworld-upstream: every member our C# names on another author's type (the scan rimworld-targets checks), against two sources. updates compares the newest two versions rimworld-archive kept of each file updated in the last --days, member by member, through the code tool's compare, and lists those it changed, gave a new signature or removed. pending reads the source clones rimworld-sources made and lists commits since --days ago whose hunks change one of those members, a warning before the Workshop build carries them. Both name the line of ours that depends on the member.

### Changed

- The commit guard's guide says what it cannot pass: a commit that stages only part of a file, since the gate checked the whole file.

## [1.22.0] - 2026-11-18

The owner's go-ahead for two of the tools proposed that day (18 November 2026): readers for a game that hangs, holds too much memory or crashes, and a guard that refuses a commit the gate has not passed. A gate piped through tail had once lost its exit code and let a broken commit in.

### Added

- rimworld-perf stack: a few snapshots of every thread's stack in the running game (Microsoft's dotnet-stack), a moment apart. It finds the thread running the game's loop, says whether it moved between snapshots and which frames never did, names the part of the loop and the innermost mod on its stack, and lists other threads with game or mod code on them. stack-report reads them again.
- rimworld-perf heap: what the game's managed heap holds, by type and by the mod each type belongs to (Microsoft's dotnet-gcdump, which forces a full garbage collection first). A .NET collection whose generic arguments name a mod's type counts for that mod. heap-report reads one again; heap-compare sets two side by side, who grew and which types. The .gcdump file is kept for PerfView or Visual Studio.
- crash-dump names the methods in a dump that holds the full memory of a .NET program: the loop's return addresses, the calls beyond it and those where the stack ran out, through Microsoft's dotnet-dump, with each method's assembly. --no-names skips it. Checked on a stack overflow of a small test program: it named the same method and caller as .NET's own error output.
- windows-dumps: whether Windows keeps full crash dumps of one program, the PowerShell lines that ask it to, and --apply or --off to do it from an administrator window. Only that program's own key is written.
- The gate's commit guard: a full passing run (no --only or --skip) notes, in the repository's .git folder, the content of every changed file it saw unchanged from start to end; gate --verify-staged, run from a pre-commit hook, refuses a commit whose staged files no single passing run saw exactly so. A failing run, a narrowed run or an edit after the pass is refused; another session's failing run leaves an earlier pass standing.
- dotnet_diagnostics installs and runs dotnet-stack, dotnet-gcdump and dotnet-dump beside dotnet-trace and dotnet-counters, each at the pinned version and only when first needed; dotnet_snapshots reads their text.

### Fixed

- crash-dump read the wrong bytes as the stack in a dump .NET writes itself (createdump): its thread record points to no stack, which is kept in the full memory list instead. It now looks there, and a stack overflow's loop is found.
- A test of installs status could fail by timing: two files of the same size written in the same clock tick were taken for the same file. The test now gives them different times.

### Changed

- The kit's rules allow one more writer, for Windows' crash dump setting only: windows-dumps --apply and --off write the one LocalDumps key of the program named, on request, from an administrator window.

## [1.21.0] - 2026-11-18

The owner's four asks for D'thorga Companion's Mods page (18 November 2026): compile as needed, refresh after, see before and after ahead of a compile, and know whether textures need encoding before the next launch, Workshop mods included. Their picks: check and fix textures, a build button plus installing everything that changed, all four before-and-after extras, and a "before you play" strip.

### Added

- rimworld-textures status: every active mod's encoded textures against its pictures. Stale (the game would show the old picture, since it loads a .dds instead of the .png beside it without comparing dates), never encoded, and left over. About 3 seconds for 342 mods.
- rimworld-textures encode: RimSort's own todds preset on the named mods, Workshop ones included (owner's choice), refused while the game runs; each mod is checked again afterwards. The preset moved here from phobos-rimworld's deploy.py, so both use one copy.
- installs status, for each mod: the files installing would add, change or remove, by kind; whether its C# projects need a build; the installed commit (the record's, or the one that first set its version); its settings changes since then, from the repository's own command; and the test rows the install would bring.
- installs build runs the repository's build command, which writes only inside the repository, so it does not wait for the game to close. installs install takes --mod more than once, for one run and one restart.
- installs.json keys: installOnly, build (projects, modProperty, shared, command) and settingsChanges.

### Changed

- The kit's rules allow one more writer, for textures only: encode writes .dds files into the mod folders it is named, never deletes, and never runs while the game does.
- The status summary says "1 mod", not "1 mods".

### Compatibility

- installs install's JSON names its mods under mods (a list) instead of mod.

## [1.20.0] - 2026-11-18

Asked for by the owner for D'thorga Companion (18 November 2026): a part of it for updating, going back and backups, starting with a live view of what each change to the changelogs would give them or take away. This is the install helper the kit's rules have named since 1.0.0, and the first step of moving deploy.py's install pattern here (docs/migration.md).

### Added

- installs status: each of a repository's mods, its installed copy, the repository's copy and every backup, with what moving to the repository or to each backup gains, loses or rewords, read from the changelog each copy carries. An entry is matched by its text wherever it sits, so one that moved from Unreleased into a version is neither gained nor lost. Entries under Save compatibility are listed apart. Backups' sizes, free space on both drives and whether the game is running come with it.
- installs backup copies an installed mod into the backups folder. installs restore puts a backup back: the replaced install becomes a backup first and the backup is kept, the swap is two renames on the game's drive, and it refuses while the game runs or while something holds the folder open. installs install runs the repository's own install command. Each refuses rather than leave a drive with less than 1 GB free.
- The install record (InstallRecord.json): the commit, the time and any uncommitted files a copy was installed from, written by the repository's install and read by status. installs.record_for and write_record make it.
- A repository opts in with config/installs.json (docs/installs.md). RimWorld's adapter: games/rimworld/installs.py.

### Compatibility

- Read-only unless backup, restore or install is asked for; manifest effects say which (writes, runs). Backups use deploy.py's names, so cleanup's install-backup rule still covers them.

## [1.19.1] - 2026-11-18

Found on the first run against phobos-rimworld's test list: four rows still said "seen working" from notes that, judged by the new evidence, no longer stand for them (an engine stop on a thrown-track row, a 0 W grid draw, a warning from before its row changed).

### Fixed

- apply takes back its own "seen working, awaiting the owner's word" sentence when no note read stands for the row any more. Never when the row has a verdict, and never when no notes were read at all, so a missing or moved notes file takes nothing back.
- The report says "1 kind", not "1 kinds".

## [1.19.0] - 2026-11-18

Asked for by the owner in phobos-rimworld (18 November 2026, its design record "Seen-in-play checks"): two faults sat in the seen-in-play notes and only a reading by eye found them, a grid hook-up noted at 0 W on a row expecting about a kilowatt, and a refusal with no warning before it.

### Added

- test-pass reads optional note fields: what a note was seen on (on), its kind, its case (variant) and its figures (values). Every note is kept, not only the last of each key.
- Evidence that judges: a row in named parts; a piece of evidence narrowed by a case or a wildcard on the detail; expected figures (>= N, > N, <= N, < N, = N, A..B). A part whose notes never show the figures is listed as seen but off, and does not mark its row seen.
- Order rules: a note that must come before another on the same thing, such as a warning before a refusal. Each break is listed with the thing and the time.
- Sightings older than the row: versionNames says how each mod is written in the rows, and a note from an older version than the newest the row names is listed apart.
- How widely a row was seen: the kinds of thing its notes came from.
- The owner's decisions on notes no row names, read from D'thorga Companion's folder (test-key-decisions, or --decisions): no row needed leaves a key out, make a row lists it as a request.
- testpass.map_problems: a key with nothing narrowing it that stands for several rows without a shared entry. testpass.mapped_keys: every key the map names, in any form.
- --json: each row's parts with their state, figures and staleness, its kinds, the versions it names and its order problems; and the whole map's order problems, notes no row names and map problems.

### Changed

- apply's seen sentence names the parts seen ("2 of 3 parts (wet brakes, air filter)"), and is written again when more parts are seen.

### Compatibility

- Every existing evidence map, note and verdict reads as before: a list of keys is one part, and a note without the new fields is a sighting with no figures, which cannot meet an expectation or be checked for order.

## [1.18.0] - 2026-11-18

The owner's first clones (19 repositories, 59 MB on K:) showed five that hold built files only: Dubs Bad Hygiene, Rimatomics, Rimefeller, Medical System Expansion 2 and Frontline Workshop.

### Added

- rimworld-sources --clone-into: each clone's C# file count, read from the repository's file list, and a note when there is none: decompile for code, and read its history for what changed and when.

## [1.17.0] - 2026-11-18

Asked for by the owner in phobos-rimworld (18 November 2026): clone the confirmed repositories, watch what they cost as they grow, and ask before anything is deleted.

### Added

- rimworld-sources --clone-into DIR: a lean clone of each confirmed repository (whole history, but only source and project files checked out and fetched), --update-clones to move them forward without ever discarding work, and a report of each clone's size, their total against a budget and the drive's free space. When the drive is short (under 10 GB or 3% free, both adjustable) no new clone is made; when it is short or the budget is passed, the report asks for a decision and lists the choices. The tool never deletes.
- source_clones: the game-free clones and the storage watch behind it.

### Fixed

- rimworld-sources: a register entry missing a field no longer stops the report.

## [1.16.0] - 2026-11-18

Asked for by the owner in phobos-rimworld (18 November 2026), beside its new rule to read a mod's public repository before decompiling it.

### Added

- rimworld-sources: where the public source of each mod a project ties into lives. Candidates come from the mod's About.xml, then its Workshop page, then a GitHub search by name, cheapest first; one counts only when an About.xml in the repository names the mod's package ID, so links to another mod (the Harmony mod's, most often) are ruled out by the check. With --write it keeps a register in the project (config/source-repos.json) that later runs reuse. On the owner's 54 tied mods: 19 confirmed, 22 with only unconfirmed candidates, 13 with none.
- github: a keyless, paced client with a week's cache in the kit's cache folder, for repository facts, file lists, raw files and searches. It stops at GitHub's limit for clients that do not log in and says when to run again.

### Changed

- rimworld-archive: the tie-ins it watches come from one function the source finder shares.

## [1.15.0] - 2026-11-18

Asked for by the owner in phobos-rimworld (18 November 2026): that day's game update could not be compared with the build before it, because Steam had replaced the file and nothing had kept it.

### Added

- rimworld-archive: keeps every version of the game's Assembly-CSharp.dll and of each active mod a project's own mods name (About.xml dependencies and load order, LoadFolders.xml IfModActive), each distinct file once and compressed, with an SQLite index of owner, file, version text and first-seen time. Reports snapshot, list, get and compare; compare hands two kept versions to code compare. Its folder is its own (PHOBOS_ASSEMBLY_ARCHIVE, assemblyArchivePath, else the user's local application data), never the cache, which defaults to a temp folder.
- The guide (docs/rimworld-archive.md) says how the owner can fetch a game build the archive never saw with SteamRE's DepotDownloader, which logs in with the owner's account and is never run by the kit.

## [1.14.0] - 2026-11-18

A tooling round asked for by the owner in phobos-rimworld (18 November 2026), for three gaps met that day: a part-pass written into the test list by hand, a profile that could not find the game loop, and a scratch script for heights.

### Added

- test-pass: a `partial` verdict, written "Passed in part", for a row of which only some has been seen; and `--verdict ROW:WORD[:NOTE]` on report and apply, for a verdict the owner gives an agent in conversation, written "in conversation" and replacing the file's for its row. Verdict lines may say `via`.
- rimworld-save terrain: how high the land stands and how rough it is; land heights and hilliness across the world, the player's places with their height, the steps between neighbouring land tiles, and with --near the heights in rings round a place.
- rimworld-perf: the alerts column, sound and music, and the engine's own frame drawing are named parts of the loop.

### Fixed

- rimworld-perf: Harmony 3's names for rewritten methods (`Type.Method_PatchN` and its `Glue:AbiFixup` glue) read as the original method, so a patched game loop is found. The owner's recording of 18 November 2026 had put two thirds of the main thread outside every named part; it now names all but 2%. Recordings already indexed are read the new way.

## [1.13.1] - 2026-11-17

The first recording of the owner's game (3 minutes, many wounded) put 95.6% of ticking down to Smart Medicine, when Search and Rescue was calling it in a scoring loop; the headline named the mod doing the work, not the one deciding how often.

### Fixed

- rimworld-perf report: a new table, one mod's code running another's, pairs the outermost mod on each stack with the innermost, so a mod that calls another in a loop is named beside it.
- The phase list and the guide say what the first recording of the game confirmed: the named parts matched 99.2% of the main thread, and every mod assembly with time was matched to its mod.

## [1.13.0] - 2026-11-17

In phobos-rimworld (17 November 2026) a slow game with many wounded pawns could only be answered by reading code, because nothing measured the running game. RimWorld 1.7 turned out to run on Microsoft's CoreCLR with its diagnostics pipe open, so Microsoft's own tools can record it from outside; the owner asked for a tool built on that.

### Added

- rimworld-perf record: attaches dotnet-trace and dotnet-counters (10.0.750501, installed into the kit's build folder on first use) to the running game for --seconds, indexes the trace with the owners of every module against the mod list of the day, and reports it. --label, --pid, --keep-speedscope.
- rimworld-perf report: the main thread by part of the game loop (ticking, drawing, interface, loading), who caused the time (the innermost mod on the stack), mods' busiest methods, where the thread was when sampled, game methods other mods patched, garbage collection and runtime counters, other busy threads, and time outside the named parts.
- rimworld-perf mod, compare (as shares of the main thread and of ticking), list, and index for a trace recorded by hand.
- The core reader of sampled stacks (sampling.py) and the diagnostics tools' runner (dotnet_diagnostics.py), with no game in them.
- A cache policy may give its own reason for the age rule (aged); rimworld-perf's says a recording cannot be made again.

### Changed

- AGENTS.md: in-game instrumentation stays Phobos Scope's; sampling a game from outside belongs here.

## [1.12.0] - 2026-11-17

In phobos-rimworld (17 November 2026) a one-off audit of stand-in art took two throwaway scripts and a hand check of every "mixed" result; the owner asked for it as a reusable tool.

### Added

- art-audit report: every shipped image paired with its records (its own name, the name before each underscore, or its folder's name) and classed by the record's first statement of how it was made, using the repository's patterns; images drawn in code, without a record, or with a record no rule recognises; generated images whose record calls them a stand-in; and pictures used by a Def that belong to another thing or are not ours, open or accepted with a reason. --mod, --kind, --all, --json.
- art-audit check: exits 1 when an image has no record, for a repository's gate.
- The RimWorld adapter's art part: the names a texture answers to (facings, masks, folders), and every use in Defs (with list-item parts and ParentName inheritance), patch operations and C# literals.
- A repository's config/art-audit.json describes its images, records, kinds and accepted borrowings; docs/art-audit.md describes it.

## [1.11.0] - 2026-11-17

In phobos-rimworld (17 November 2026), a Workshop report gave an update date some hours old for a mod updated minutes before, while its first line said nothing was reused from the cache. Details, reused for a day, were never counted. The owner asked for it fixed. This entry followed the tagged commit, which went up without it.

### Added

- --details-max-age H for steam-workshop and rimworld-workshop: how long fetched details (update date, version tags, subscribers) stay fresh. Default 1 hour, since details cost one request per 100 items; --max-age (default 24) now covers comments and collections only.

### Fixed

- The first line of a report names what came from the cache: items' details with the age of the oldest, and comment pages or collections, and says --refresh gives the newest. It used to count reused comments only, so a report built on old details looked freshly fetched.

## [1.10.0] - 2026-11-17

A crash in phobos-rimworld (17 November 2026) was fixed with a patch whose target is named as a "Type:Member" string, and its parameters had to be checked against Combat Extended by hand: the target check read neither. The owner asked for the gap closed.

### Added

- rimworld-targets reads Harmony's "Namespace.Type:Member" names in AccessTools lookups, and types found by name with a fixed name (AccessTools.TypeByName, Type.GetType, the game's GenTypes.GetTypeInAnyAssembly, and a project's own lookups given with --type-lookup), directly or through a variable every assignment in its file sets to the same type. String constants count, joined with +, from the file itself or as Class.Name from any file scanned.
- A patch class's TargetMethod whose body names one member gives the class that target, so its parameters are checked too.
- Patch parameters Harmony matches by name with the original's (every name in a prefix, postfix or finalizer but Harmony's own) are checked against the original's parameter names; a name the original lacks fails, with the names it has. The assembly reader's member listing now gives each method's parameterNames.

### Fixed

- A typeof that a call follows, as in typeof(X<>).MakeGenericType(...), is no longer read as the type X.

## [1.9.0] - 2026-11-17

The owner sees in-game tests pass but the news rarely reaches the test list, and asked for the checklist to live in D'thorga Companion (phobos-rimworld, 17 November 2026).

### Added

- test-pass report: a repository's in-game test list (named by its config/test-evidence.json), the rows waiting for the owner, the rows the game has seen working, and verdicts not yet written; --json gives every row's cells, sightings and verdict for a program to show. test-pass apply writes each verdict into its row, and "seen working, awaiting the owner's word" for a row the notes flag that has no verdict; a preview without --apply, and it writes only inside the test list.
- The seen-in-play notes file and the owner's verdicts file, both JSON lines, described in docs/test-pass.md. A note never passes a row; only a verdict does. Verdicts default to D'thorga Companion's own folder, one file per repository.
- rimworld paths: seen_in_play_path, where D'thorga Framework 0.118.0 writes its notes (PhobosSnapshots/SeenInPlay.jsonl beside the Config folder).

## [1.8.0] - 2026-11-11

The owner asked for a cleanup of every temporary file the RimWorld work had left, and for the tool to live here (phobos-rimworld, 11 November 2026).

### Added

- cleanup: lists what the kit's tools and a repository's builds and tests left behind, with sizes and the reason each may go, and deletes it only with --apply. It covers the kit's cache (a file a tool says is stale, anything unchanged for 14 days, frozen copies a stopped run left), the kit's development build (never the release programs the tools run, and never while cargo or rustc runs), the folders and patterns a repository names in config/cleanup.json, and git's file-watcher daemons. docs/cleanup.md describes the rules file.
- A command may declare CACHE_POLICIES for its cache folders: a stale test, or a reason to keep the folder. rimworld-save's index is stale once its save has been saved again or has gone; the Workshop cache is always kept, its pages being slow to fetch.

## [1.7.0] - 2026-11-10

The owner asked for the atlas in D'thorga Companion: the whole world map, with biomes, settlements, pollution, climate and terrain views, roads and rivers (phobos-rimworld, 10 November 2026).

### Added

- rimworld-save atlas: every surface tile of a save's world as a globe a program can draw, with its biome, elevation, temperature, rainfall, hills, swampiness, pollution, named region and landscape features; settlements and other world objects grouped by how their faction stands with the player; roads, rivers and the game's region labels. Tables list biomes, places with latitude and longitude, named regions, and roads and rivers.
- A globe block in the report model: tile positions, each tile's neighbours in order round it, layers of one value per tile, places, lines, tags and labels, with arrays as base64 in JSON. docs/manifest.md describes it.
- The save index holds the surface layer's per-tile arrays, the world's named regions, and how each faction stands with the others.
- The manifest's surface field names a report that is mostly a picture (globe for the atlas), so a program can give it a page of its own.
- Biome colours and road and river widths in a data file (atlas-palette.json), agent-authored for the owner to revise.

### Changed

- The planet model keeps each tile's neighbours in order round it as well, and gives a tile's outline, longitude and latitude as the game reckons them. Its cache rebuilds once.

### Fixed

- The planet model kept each tile's neighbours in an order of its own, not the game's. Saves name a road's or river's other end by its place in that list, so the model would have put every road and river piece on the wrong neighbour; no report read them before the atlas. Now in the game's order: on the owner's save, river pieces join into 233 river systems and road pieces into 33 networks, where the wrong order scattered them into thousands of scraps. The planet's cache rebuilds once.

### Notes

- The planet's orientation is settled from the game's code: it builds the world from the same icosahedron and never rotates it, so no in-game reading is needed.

## [1.6.0] - 2026-11-10

The owner said yes to naming the half of mood a save leaves out, to suggested fixes labelled as advice, and to colonists, slaves and prisoners together (10 November 2026).

### Added

- rimworld-save mood reads the colony mood file D'thorga Framework writes at each save, when its tick count and world seed match the save: every thought as the game counted it, bedrooms, pain, cold and beliefs included, with each pawn's own break thresholds. A file from another save, or of another shape, is said and set aside. --mood-file names one; --no-mood-file ignores it.
- Where to start: the costliest causes a player can do something about, each with a suggestion. Needs running low and one pawn's thoughts carry advice too. The suggestions are ours, kept in a data file anyone can add to, and always labelled as advice.
- The save index records the world's seed.

## [1.5.1] - 2026-11-10

### Fixed

- rimworld-save mood: the charts of what hurts and helps most have titles of their own, instead of repeating their section's heading (seen in D'thorga Companion).

## [1.5.0] - 2026-11-10

The owner's colony showed "Extreme break risk x29" and they asked to see where it was lacking mood-wise, in D'thorga Companion (phobos-rimworld, 10 November 2026). They also asked for graphs.

### Added

- rimworld-save mood: each pawn's mood against its own break thresholds, the remembered events that cost the colony most and help it most, needs running low, and addictions and drug needs. --pawn gives one pawn in full; --who narrows it to colonists, slaves or prisoners.
- It counts remembered events by the game's own rules (stage, strength, fading, stacking, trait cancelling) from the Defs as patched where a patched-Defs file exists, else as written, and says plainly that situational thoughts are not in a save. What they cost comes as one figure, mood minus the remembered events.
- The save index gains need and memory tables, and each pawn's prisoner or slave status.
- A chart block in the report model: bars or lines, with series and reference lines that carry a meaning (risk, success and so on), never a colour. Markdown shows text bars; JSON carries the chart for a program to draw.
- The patched-Defs file is found by default where D'thorga Framework writes it, beside the Config folder.

### Fixed

- A need whose level is 0 is left out of the save by the game; the mood report reads that as 0, not as unknown.

## [1.4.0] - 2026-11-09

A game died with a stack overflow and nothing in its log, and reading its crash dump took a debugger, a downloaded tool and a hand-written script (phobos-rimworld, 9 November 2026).

### Added

- crash-dump: reads a Windows minidump with no debugger or symbols. It names the exception and the thread, finds a call loop that ran away (how big one level is, how often it repeats, and whether every level held the same objects), and says which modules the stack points at.
- It says what a small dump cannot tell, and for a .NET stack overflow how to get the method names next time.

## [1.3.0] - 2026-11-09

What changed between two builds of an assembly could not be answered well by the metadata tools tried: one read nearly every method of a small rebuild as changed, and could not read a game's main assembly at all (phobos-rimworld, 9 November 2026).

### Added

- code compare OLD NEW: what changed between two builds, declaration by declaration. Each side is a .dll, an indexed corpus, or a folder of C#. It lists what was added and removed, new signatures, and new bodies with lines changed, marking a change that touches only strings or numbers as values only; a new type is one row. --only narrows it by name and --show prints one declaration's changes as a diff.
- A .dll is decompiled once with ilspycmd, named by --decompiler, PHOBOS_MODKIT_ILSPYCMD, ilspycmdPath or the PATH, and kept in the kit's cache by its bytes and --reference folders; the 12 most recently used are kept. ilspycmd reads the file without loading or running it.
- A side with no declarations is an error, never a list of removals, and two sides with nothing in common are called out.

## [1.2.0] - 2026-11-09

Which vehicle types other mods already provide could not be answered without reading a Steam collection, and Steam's item pages refuse automated fetches while its keyless APIs do not (phobos-rimworld, 9 November 2026).

### Added

- steam-workshop and rimworld-workshop collection: a Steam collection's items by ID or URL, in the collection's order, with each item's update date, declared versions, whether it declares the game's version, and the opening of its description with the BBCode stripped; --grep keeps the items whose title or description match (* and ? wildcards). One request per 100 collections and one per 100 items; no comments are fetched. A collection Steam does not return is named as such.
- The cache keeps each item's description (column description) and each collection's members (table collection), so sql can ask across them. Caches made before this version gain the column on first use.


A program showing the kit's reports needs to sort numbers as numbers, and to name a report as a person would ask for it (owner, 9 November 2026).

### Added

- Every table in a report's JSON now has values: the number each cell sorts by, so 12.5% sorts as a number. A column that isn't all numbers in one unit has none.
- A report in the manifest can carry a question: the report as a person would ask for it. The RimWorld reports that need nothing typed have theirs.

## [1.0.0] - 2026-11-09

A desktop program over the tools needs to read every command the same way, and to know what each one does before it runs it (owner, 9 November 2026).

### Changed

- **Incompatible: every command's --json now prints one envelope**: envelope, tool, kit_version, report and data. What consumers must change: the report that was at the top level (release, gate, code, steam-publish, rimworld-patches, rimworld-readiness, rimworld-settings, rimworld-startup, rimworld-targets) is now under report; the save, index and built fields of rimworld-save and rimworld-defs are now under data; rimworld-log's JSON is now under data, beside its summary report. Nothing in phobos-rimworld reads this output.
- The command table moved to commands.py, and the dispatcher imports each command's module by name.

### Added

- manifest: every command, its reports and options read from its own parser, and what each report reads or changes (reads, reads-online, writes, runs, owner-only). See docs/manifest.md.

## [0.19.0] - 2026-11-09

Why a world tile is polluted could not be answered from a save without reading the file by hand (owner, 9 November 2026).

### Added

- rimworld-save planet: pollution on the world map from the save's planet layer, by band and as patches of touching tiles with what stands on or nearest each, rings of tiles around a named place or tile (--near, --hops), what changed against another save (--compare), and every save of the same world by in-game day (--history, read straight from the saves without indexing them).
- The save index holds the planet's pollution layer (table planet_grid).
- A planet's tile centres and neighbours are rebuilt from a model of its shape and cached by subdivision count; a world generated with less than full coverage is reported as such and its tiles are not placed.

## [0.18.0] - 2026-11-09

The compiler checks typeof and nameof; nothing checked the names C# holds in strings (owner, 9 November 2026).

### Added

- rimworld-targets: every Harmony patch and reflected lookup in a source tree, and the parameters Harmony fills at run time, checked against the game's and active mods' assemblies as metadata. Exit 1 when a name no longer matches.
- The assembly reader's members command: the fields, methods and properties of named types and their base types.

## [0.17.0] - 2026-11-08

Two tools from the planned list (owner, 8 November 2026).

### Added

- rimworld-startup: every recorded launch from Loading Progress's StartupImpact sessions, the costliest mods and slowest stages over the launches with the newest mod list, a comparison of any two launches, and one mod across them.
- rimworld-readiness: per active mod, the versions its About.xml and Steam tags declare, its Harmony transpilers, and byte scans for Prepatcher and asset bundles, riskiest first, with what changed since the last run. It says what a mod declares and how closely it depends on the game, not whether it works.

## [0.16.0] - 2026-11-08

The patched view becomes the first place to look (owner, 8 November 2026), so it has to say when it cannot be trusted.

### Added

- rimworld-defs patched says when the file may be out of date: a different count of active mods or game version, a mod list or Workshop manifest saved after it, or XML changed after it in the game's Mods folder, naming those folders.
- rimworld-defs who and show take --dump and add one line pointing at the patched report when the file exists.

### Fixed

- The Workshop publishing and release history tests set core.fsmonitor false in their test repositories. They had passed it only on their own git calls, so the plain git status in the code under test started a watcher for each test repository that never exited, and one could hang the test run.

### Changed

- README: the opening list names all ten built tools and says the Harmony patch reader needs the .NET SDK.

## [0.15.0] - 2026-11-09

The resolved-Defs half of the plan's shared frameworks, at the owner's go-ahead (9 November 2026): a Def with every
patch applied, which no file on disk holds.

### Added

- rimworld-defs patched NAME: the Def with every mod's XML patches applied (before inheritance), from a patched-Defs file a running game wrote, and a diff against the kept definition as written. A Def only a patch adds, and one the patches leave alone, each say so. The file is indexed in the cache by streaming, again whenever it changes, and is named by --dump, RIMWORLD_PATCHED_DEFS or the rimworldPatchedDefsPath setting.
- docs/rimworld-defs.md: what such a file holds and how phobos-rimworld's D'thorga Framework writes one; 2 tests on a hand-written file.

## [0.14.0] - 2026-11-09

The plan's tool 4, the assembly metadata reader, at the owner's request (9 November 2026). On the owner's 254 active mods:
5,356 Harmony patches in 333 assemblies, read in 6 seconds.

### Added

- rimworld-patches: which active mods patch a method (who, with wildcards on the member and type), what one mod patches (mod), and methods several mods patch (hotspots), each patch with its kind, its patch method, its priority, and whether a prefix returning bool may stop the original. Only the assemblies the game loads are read (each active mod's load folders for the game's version), and only ones that changed since last time.
- PhobosModKit.Assemblies (C#, dotnet/): reads assemblies through System.Reflection.Metadata, never loading them. Finds [HarmonyPatch] classes (merged as Harmony merges class and method attributes, with MethodType, argument types and HarmonyPriority), the targets a TargetMethod's code names through AccessTools, and harmony.Patch calls read from the IL. Its build goes to the kit's build folder, outside the repository.
- docs/rimworld-patches.md; a made-up mod assembly in C# source (fixtures/dotnet/PatchFixture) and 4 tests that build and read it.

### Changed

- CI installs .NET 10 so the reader's tests run, as the Rust tools' do.

## [0.13.1] - 2026-11-09

### Fixed

- code outline: line numbers print plainly (8765, not 8,765), as a file:line reads them.

## [0.13.0] - 2026-11-09

At the owner's request (9 November 2026) for tools that keep agent sessions lean: research into a mod's code used to
mean agents searching hundreds of thousands of decompiled lines. On the owner's 54 trees (about 330,000 declarations)
the first index took 34 seconds; a query then takes under a second.

### Added

- code: indexes C# source trees (decompiled assemblies kept on the researcher's machine, a project's own source) into the cache, and answers find (declarations by name, with wildcards and kinds), outline (a type's members with their lines), show (a member's source by bare, dotted or full name, numbered, every overload, decompiler notes hidden) and refs (every line using a name, grouped by the member holding it). Indexes rebuild when a tree's files change.
- The scanner blanks comments and every kind of string first (verbatim, interpolated with quotes nested in their holes, raw) and reads attributes with braces, default parameters with casts, tuple types, expression bodies and file-scoped namespaces; on the owner's trees it misses about two declarations in 100,000.
- docs/code.md; 6 tests on made-up C#.

## [0.12.0] - 2026-11-09

At the owner's request (9 November 2026) for a tool that captures the settings they play with, to help work out what
causes an error. Run on the owner's Config folder: 154 settings files, 118 of them for active mods, 36 left by mods no
longer active (among them five of phobos-rimworld's, merged on 7 November).

### Added

- rimworld-settings: which mod each settings file belongs to and whether it is active; the values of chosen mods (name, package ID or folder, with wildcards); files left by removed, merged or renamed mods; snapshot and compare. A defaults file from the mod's own source shows each value beside its default, the keys left at default, keys no longer read, and defaults that disagree between a field's starting value and the one a missing key loads as.
- docs/rimworld-settings.md: why a file lists only what the player changed (RimWorld writes nothing for a value at its default), and how files are matched to mods (class names may hold underscores, as Vanilla Expanded Framework's do).
- 7 tests on a made-up install.

## [0.11.0] - 2026-11-09

At the owner's request (9 November 2026) for tools that keep agent sessions lean: one command for every check before a
commit, printing only what failed.

### Added

- gate: runs a repository's checks from its config/gate.json in stages and lanes (steps sharing a lane in order, lanes side by side), repeats a step for every file a glob finds, skips a step whose program is missing and says so, stops later stages when one fails, and keeps a failed step's full output in the cache. Parsers for MSBuild, dotnet test, unittest and cargo keep the errors, failed tests and counts and drop the rest; a passing run prints three lines.
- This repository's own config/gate.json, the list of checks in AGENTS.md.
- docs/gate.md; 11 tests on hand-written tool output and a made-up repository.

## [0.10.1] - 2026-11-09

### Fixed

- release changelog and steam-publish notes: a # inside a line is text again (C#, issue #12); only a line that starts with # is refused, as a stray Markdown heading. phobos-rimworld's changelogs failed on "C# assembly".
- A formatting refusal now names what it found (a backtick, a pipe, # at the start, a numbered list), instead of only quoting the line.

## [0.10.0] - 2026-11-08

At the owner's request (8 November 2026): phobos-ostranauts' Steam Workshop and release tools, made generic and
moved here. Read-only checks against phobos-ostranauts gave the same results as its own scripts: release notes for
444 changelog entries byte for byte, due updates, combined change notes, change-note worksheets, pull findings and
149 constants. Not yet used for a real upload from the kit.

### Added

- steam-publish notes: each changelog entry as a Steam change note in BBCode, written beside the Workshop page; checks the page's title, version and publication status lines, its size and its text; --base refuses content changed without changelog and page edits.
- steam-publish status, pending, prepare and verify: publication order, blockers and sizes; which items have a newer version than the one uploaded; a hashed candidate staged offline in the kit's cache, with a change note covering every version since the last upload, cut to Steam's limit.
- steam-publish upload and update, run by the owner only: SteamCMD takes the login in its own prompt, so the tool never sees a password. New items are created Private; going public needs committed work and --confirm-public; a receipt is written before SteamCMD starts; an update with nothing new does nothing; a create with no returned ID must be reconciled before another. update builds, prepares and updates every due item, dependencies first.
- steam-publish reconcile, pull and change-notes: settle an uncertain upload; bring an item's live visibility, page and release date back from Steam's public API; worksheets for tidying an item's Change Notes tab by hand.
- Game adapters for publishing: RimWorld reads About.xml and keeps About/PublishedFileId.txt in step with the catalogue, and reminds the owner that SteamCMD sets no tags (a Ludeon forum report, not checked against Valve's documentation); Ostranauts reads mod_info.json. A repository may pass its own package checks as a payload hook.
- release changelog: checks changelogs in the Phobos form, including whether every entry fits the store-page text.
- release constants: keeps every registered copy of a version or figure in step, checking all of them before writing any, with read-back and rollback.
- release history: screens every file in a repository's history for credentials, personal paths and refused file types before it goes public.
- Shared modules: phobos_modkit.files (link refusal, tree reads, atomic writes), phobos_modkit.steam.bbcode and phobos_modkit.steam.vdf. The Workshop item model keeps an item's description in memory (not cached).
- 33 tests on made-up repositories, with stand-ins for SteamCMD and Steam's API.

### Changed

- AGENTS.md, README and project direction: the owner-run uploader is the one exception to the read-only Steam rule. Agents, tests and CI never run a real upload.
- Hard-wrapped bullets and paragraphs in a changelog now join, as Markdown reads them, and a heading ending in history after the releases closes the log (mods merged into another keep their old logs there). The Ostranauts scripts refused indented lines.

### Fixed

- Constants: a JSON pointer to a string value now edits inside its quotes; the Ostranauts copy captured the quotes and could not match a string.

### Compatibility and limits

- Moving phobos-ostranauts onto the kit needs layout entries in its catalogue and its package checks as a payload hook; docs/migration.md lists every difference. phobos-rimworld adopts publishing when its first mod reaches its public beta gate.
- Not moved: the Workshop cover composer (Ostranauts' art, and it needs Pillow) and Ostranauts' documentation packager.

## [0.9.0] - 2026-11-09

### Added

- rimworld-defs show --lines N: how many XML lines each Def and parent shows before it is cut (default 80, as before; 0 shows every line). A long VehicleDef's parts list was cut off at 80 lines with no way to see the rest (phobos-rimworld, 9 November 2026). The cut line now names the option.

## [0.8.0] - 2026-11-08

### Added

- rimworld-save world --id: one world object's values in full, such as an aircraft's flight path and destination or a site's parts. The save schema gains the world_object_value table and world_object_value_view.

### Changed

- The save schema changed, so indexes rebuild on their next use (about 70,000 more rows on the owner's save).

## [0.7.0] - 2026-11-08

### Added

- rimworld-save world: world objects (settlements, sites, caravans) counted by def and faction, or listed with ID, name, faction and tile.
- rimworld-save components: the game's, the world's and each map's components with their value counts, or every value with text inside them with its path in the component, so a mod's saved state (a diplomacy mod's wars and battles, for example) can be read without opening the save.
- rimworld-save diff now lists world objects that changed faction, appeared or went (by ID), component values that changed and component lists that grew or shrank; --component narrows those sections to matching component classes.
- The RimWorld save schema gains the world_object, component and component_value tables and the world_object_view and component_view views. 3 new tests and a larger fixture save.

### Changed

- The save schema changed, so indexes rebuild on their next use. An index is larger and slower to build: about 1.1 million more rows and 3.5 s instead of about 2 s on the owner's 11-million-element save.

### Compatibility and limits

- Component values are matched between saves by class, map position and path, so items of a list are compared only by count. State a mod keeps outside components is not covered.

### Changed

- AGENTS.md now holds the rules learned while building the first tools: run every check before a commit and gate the commit on their exit codes; a version bump changes the package, Cargo.toml and Cargo.lock together, and pushed tags are never moved; set CARGO_TARGET_DIR outside the repository when developing; a tool's first change in a consumer adds that consumer's AGENTS.md rule; report filters go through phobos_modkit.query. CONTRIBUTING.md says how to run the checks. Documents only; no tool changed.

## [0.6.0] - 2026-11-07

### Added

- rimworld-save grid: a map's layers counted (terrain, foundations, roofs, each gas, fog, snow, pollution, deep resources), one layer in full with a text picture, or every layer at one cell with the things standing there; --area limits the counts to a rectangle. Grids are decoded as the 1.7 game code writes them, and Defs are named through the Def index; a 325 by 325 map's ten grids decode in 0.02 s.
- rimworld-save diff: what changed since another save, matched by thing ID and hediff load ID: counts, things that appeared and went by def, stacks that grew or shrank, pawns that moved, arrived or left, and pawns' hediffs gained, lost, worse or better (the player's by default).
- The Def index now adds the Defs the game makes in code for stone floors and carpets, with their source (333 on the owner's install), so terrain on the owner's maps is named for 98 to 99 percent of cells instead of 70. show says such a Def has no XML of its own.
- xml-index: a column can hold an element's own tag or its parent's (tag = "self" or "parent"). The RimWorld schema gains a map_grid table.
- 19 Python tests for grids, hashing, comparison and game-made Defs, and 3 Rust tests.

### Changed

- The save index's schema and the Def index's format changed, so both rebuild on their next use.

### Compatibility and limits

- A Def's number follows the game's short-hash rule; when names tie, the game's string order is approximated and such names are marked (?). Defs from other generators (blueprints, frames, meat, corpses, techprints, mods' own) are not named.
- Sand depth, temperatures and terrain colours are not decoded yet.

## [0.5.0] - 2026-11-07

### Added

- Workshop research (python -m phobos_modkit steam-workshop and rimworld-workshop): report, details, comments and sql over a SQLite cache of Steam's public item details (batched 100 at a time) and each item's newest comments. Per item it gives the update date, declared versions, subscribers, comments in the last 90 days, the uploader's last reply and the newest comments that mention problems. Comment requests go 8 s apart and back off 150 s once after HTTP 429, then stop and say so; anything fetched in the last 24 hours is reused; --offline never contacts Steam.
- rimworld-workshop takes mods by name (with wildcards), package ID, Workshop ID or URL, flags comments that mention the game's version from ModsConfig.xml, and adds a versions report: every active Workshop mod that does not declare the game's version (about 10 s for 320 mods).
- 20 tests with a fake Steam and hand-written fixtures in Steam's markup.

### Compatibility and limits

- Items whose uploader's profile is private show no comments to visitors who are not signed in; the report names them with Steam's reason. Only the uploader's own replies are recognised, not other team members'.
- Checked against Steam on 7 November 2026.

## [0.4.0] - 2026-11-07

### Added

- RimWorld Def index (python -m phobos_modkit rimworld-defs): summary, mods, who, show, list, patches and sql reports over a SQLite index of every active mod's Defs and patch operations. It follows the game's load rules (ModsConfig order and the _steam suffix, LoadFolders.xml with IfModActive, IfModActiveAll and IfModNotActive, version-folder fallback, shadowed files, MayRequire and MayRequireAnyOf, abstract Defs) and marks which definition the game keeps when mods share a name: the later mod's, and the first inside one mod, as the 1.7 game code does. show prints a Def's XML with each parent up the chain, choosing parents as the game's XmlInheritance does: the same Name from the latest mod at or before the child's, with its MayRequire met.
- The index rebuilds itself when ModsConfig.xml, the Workshop manifest, the game's version file or any XML file in the game's Mods folder changes. 336 active mods (42,418 Defs, 15,208 patch operations) index in about 8 s; reports take about 0.3 s.
- phobos_modkit.query: the report filters (LIKE patterns with literal underscores, the WHERE builder, counts and capped rows), moved out of the save index so both tools share them. Config-folder setting rimworldConfigPath (RIMWORLD_CONFIG_PATH).
- 23 tests on a synthetic install covering every load rule and the parent rule.

### Compatibility and limits

- Defs are shown as written: other mods' patches are not applied. Patches are found under a Def's name only when their xpath names its defName. Subclass Def tags are kept apart from their base type.
- A Workshop file edited by hand, without Steam, is not noticed until --rebuild.

## [0.3.0] - 2026-11-07

### Added

- A shared report model (phobos_modkit.report): every tool builds a Report of paragraphs, bullets, tables and code blocks, rendered as Markdown or JSON, with redaction applied to every piece of text and table cut-offs stated. Log triage and the save index now use it; their Markdown is unchanged byte for byte (checked on the fixtures, the owner's live log with all 1,560 signature details, and 12 save reports on a real index).
- A shared derived-data cache (phobos_modkit.cache): the cache folder, provenance stamps and hashes, a staleness check over a SQLite meta table, frozen copies of files another program may be writing, and removal of read-only files. The save index now uses it.
- The convention that all derived data is SQLite with a meta table of provenance, written into AGENTS.md and the project direction, so later tools can be joined in one query.
- 23 tests for the report model and the cache.

### Changed

- rimworld-save --json now prints the shared report shape: each section holds typed blocks (text, bullets, table, code), so a table's headers are at sections[n].blocks[m].headers. Log triage's --json data export is unchanged.

### Fixed

- The version test added in 0.2.2 could not be loaded, so the v0.2.2 tag's test run fails. Tests only: the tools in v0.2.2 are unchanged and build and run correctly.
- The save index's command tests now find the indexer in its build folder outside the repository.

## [0.2.2] - 2026-11-07

### Fixed

- Cargo.lock now matches the crate's version. In 0.2.1 it still named 0.2.0, so every build with --locked (CI and --build-indexer) refused to start; **do not build v0.2.1**. A test now checks that the Python package, Cargo.toml and Cargo.lock name one version.

## [0.2.1] - 2026-11-07

### Fixed

- The Rust tools now build outside the repository by default (%LOCALAPPDATA%\phobos-modkit\target on Windows, ~/.cache/phobos-modkit/target elsewhere; PHOBOS_MODKIT_BUILD overrides it). A Rust build folder runs to hundreds of megabytes, and a repository or submodule in a cloud-synced folder would upload it. A build in the repository's own target folder is still found.

## [0.2.0] - 2026-11-07

### Added

- xml-index, a Rust program that reads a large XML file once and writes a SQLite index, driven by a schema file: tables from element-path patterns, columns from child text, attributes, sibling positions and enclosing rows, typed values, indexes and views, plus a census of every element path. A 308 MB RimWorld save (8.2 million elements) indexes in 1.4 s.
- RimWorld save index (python -m phobos_modkit rimworld-save): summary, schema, things, pawns, hediffs, find and sql reports over an index of a save, in Markdown or JSON. The RimWorld schema covers the game header, mods, factions, maps, things (with what holds each), pawns, hediffs, traits and skills, with views for where each thing is and for pawns' names and factions.
- Each index is built from a frozen copy of the save, deleted afterwards, and rebuilt when the save or the schema changes. Indexes live under the system's temp folder by default, away from cloud-synced folders.
- A shared Markdown table helper, the kit's cache-folder setting (modkitCachePath, PHOBOS_MODKIT_CACHE) and RimWorld's Saves-folder setting (rimworldSavesPath, RIMWORLD_SAVES_PATH).
- A hand-written fixture save, 6 Rust integration tests of the RimWorld schema, 19 Rust unit tests and 26 more Python tests; CI now checks Rust formatting and lints, runs the Rust tests and runs the Python tests with the program built.

### Dependencies

- The Rust build downloads quick-xml, rusqlite with SQLite bundled, serde and toml from crates.io; licences are in THIRD_PARTY_NOTICES.md.

### Compatibility and limits

- Checked against RimWorld 1.7.5000 saves. Mods' patches are not applied; the index holds def names, not labels, and body-part indexes, not part names.
- Comparing two saves and reading map grids (terrain, roofs, gas) are not built yet.

## [0.1.1] - 2026-11-07

### Fixed

- RimWorld log triage: when a save is loaded again with the same mods, its notice says so in one sentence instead of listing the same marked mods again (seen with three loads of one save in one session).

## [0.1.0] - 2026-11-07

### Added

- RimWorld log triage (python -m phobos_modkit rimworld-log). It groups a Player.log's messages into signatures, compares them with the previous run, groups signatures that share one exception, and names the mods each points at from clues in the log (source lines, file paths, assemblies and namespaces in traces, the calling code, Harmony patches). It also reports the save loaded and the mods the game marked, where the game stopped logging, engine memory warnings and Harmony finalizers. Output is a short Markdown summary or full JSON; one signature can be shown in full. The home folder is redacted by default.
- A game-free log core (signatures, grouping, comparison, clusters, rendering), a path resolver shared by every tool, and an installed-mod index for RimWorld that reads only About.xml and assembly file names.
- Hand-written fixtures, 71 tests run on Python 3.10, 3.12 and 3.14, and continuous integration on Windows and Linux.

### Compatibility and limits

- Checked against RimWorld 1.7.5000 logs (November 2026). The 1.6 layout is read in a basic way and has not been checked against a real 1.6 log.
- The Linux and macOS default folders are the usual Unity and Steam places and have not been checked.

## [0.0.0] - 2026-11-07

### Added

- The repository's design documents: the README, contributor rules, the project direction (three layers,
  languages, how consumers use it) and the migration list of scripts copied across the Phobos repositories.
  No tools yet.
