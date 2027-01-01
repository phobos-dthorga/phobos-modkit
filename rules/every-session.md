# Rules for every session, in every Phobos and D'thorga repository

These are the owner's standing rules for **every** game, mod, framework and tool repository: stated once here, in their current
form, and read at the start of every session. A repository's own `AGENTS.md` adds what is particular to it. **Where a repository
must differ from a rule here, it says so beside its own rule, with the owner's reason**; a difference with no such note is a
mistake to report, not a choice to follow. How this folder works, how a rule is changed, and what else it holds are in
[README.md](README.md).

**Keep this file short.** It is read every session, in every repository. A rule that matters only before one kind of work (art, a
release, a game's own systems) goes in a file of its own, listed in the README and read before that work.

**Mistakes sessions keep repeating are listed in [traps.md](traps.md)** (owner, 20 Dec 2026), with the way round each. On the
owner's PC a start-up hook prints it into every session; anywhere else, read it before the first command. When a guard or tool
refuses you for a repeat it does not name, add the line there.

## Before some kinds of work

Read the file named before doing the work, even when no file of that kind is open yet.

| Before | Read |
| --- | --- |
| Setting up or changing how a repository builds code, or adding a project or a build script | [builds.md](builds.md) |
| Naming anything players or the public see, or writing a public page (a README's opening, a Workshop description) | [brand.md](brand.md) |
| Writing a changelog entry | [changelogs.md](changelogs.md) |
| Designing or building a new behaviour for a game or mod, designing or changing any screen (a tool's page too), adding or changing an upgrade or its picture, adding a material things are built from, or changing anything that draws on a stored charge | [designs.md](designs.md) |
| Writing new code for a mod in a game whose mods share a library, putting anything into such a library, or starting one | [libraries.md](libraries.md) |
| Writing or changing a `LICENSE`, starting a repository, or preparing a mod's first public page | [licences.md](licences.md) |
| Building or changing anything that measures a running game (a meter, a timer, a profiler's hook, a watch), or the report that shows its figures | [measuring.md](measuring.md) |
| Gathering a repeated rule into one shared place, or writing a check the code may already have | [one-place.md](one-place.md) |
| Drafting a report of another author's fault, or hearing from the owner that one is posted | [reports.md](reports.md) |
| Making something that cannot be made again (a training, a model, notes or masters kept outside git), or starting on a new game | [safe-copies.md](safe-copies.md) |
| Making a new item or a machine that packs up, or changing whether or where one is sold | [trade.md](trade.md) |
| Changing how something works that players read about, or writing texts for them | [words.md](words.md) |

## Working with the owner

Moved here from every repository's `AGENTS.md` on the owner's word (23 Nov 2026: "Move all 12 now"); the wording is chosen from
theirs by the agent that moved them, for the owner to revise.

- **Practical working slices over speculative frameworks, and never invent hour estimates.** Explain what works, what was
  checked and what remains uncertain.
- **Only the owner's word makes a thing tested or passed.** A repository's test list may also **accept** a row without it, and always
  says on what: **by proof**, when every claim a machine can check was shown true in the running game by figures or checked results;
  or **seen often**, when it ran there many times, on several days, with no fault noted, which is weaker. Say "accepted", which of
  the two, and the version; never "tested" or "passed". A later fault takes it back. How a thing looks, sounds, reads or feels is
  only ever the owner's. A build, a unit test, a run on a fixture or a browser audit is never proof. (Owner, 23 Dec 2026: "Yes to the
  wording", replacing "Nothing counts as tested until the owner says so".)
- **Never label anything "untested", "not yet tested" or "partly tested"** (owner, 7 Dec 2026: "I do test things, I'm just really bad at reporting it"): not in a changelog,
  a Workshop page, a README, an About file, a guide, a record, a reply or a Companion page. The owner plays far more than they
  report; their verdicts live in the test list, and a row with none means no verdict given, never "untested".
- **A session that wrote or changed rows in a repository's test list ends its last reply with the short list** (owner, 20 Dec
  2026, card rv-brief-rule: "Make the short list a shared rule for every repository"): `python -m phobos_modkit test-pass brief
  --root REPO --since REV`, where REV is the commit its work started from, so the owner can give a yes or no in a line. A
  repository with no test list (`config/test-evidence.json`) skips it.
- **An idea no design list holds may be left for the owner as a session ends**, one at most, and none is a good answer (owner, 1 Jan 2027, by card:
  "Both ways"; the wording is the agent's): `python -m phobos_modkit ideas leave --by "<your session's name>"`, the idea in a sentence on standard
  input's first line, why under it. It stands on the Companion's What next page. Never start it.
- **Never control the owner's mouse or keyboard**; give instructions for interactive steps. **Never edit, replace or delete the
  owner's saves**; read-only copies for diagnosis are fine, and are deleted afterwards.
- **The owner compiles and installs everything themself, in D'thorga Companion** (owner, 4 Dec 2026: "I actually do all of my
  compilations and installs via Companion"). So **never offer an install, ask for a "go" to install, or ask them to close a game
  for one**: end with what is committed and pushed, its version, and that it is ready for them in Companion. An agent still builds
  for its own checks, and runs an install script only when the owner asks for that install. To say what is in their game, read
  what is installed; never assume.
- **Owner choices, agent defaults and agent choices are labelled as such** in design records, so the owner can revise them.
- **Choices for the owner to revise, and questions left open, go in the repository's `config/decisions.json`** (owner, on D'thorga
  Companion's Decisions page, answered "Yes, every repository"; moved here 25 Nov 2026): a question, two or more options, the
  agent's lean and why, so the Decisions page lists them for every repository. A question answered by card in the session needs
  no entry. Read the answers at the start of a session (`python -m phobos_modkit decisions list --root REPO`), **act on each and
  remove its decision from the file in the same commit**. **A question the owner raised in the Companion** (marked RAISED; owner,
  6 Dec 2026: "The Companion keeps the question; a session writes it") is written into the file with its id and your lean, then
  `decisions settle --root REPO --id ID`. **Answers belong to the record that asked, not to a session** (owner, 15 Dec 2026, "Go
  ahead"): a repository that keeps decisions runs `decisions brief` at a session's start, from its `.claude/settings.json` or,
  where `.claude/` is not ignored, an ignored `.claude/settings.local.json` (the hook is in the kit's `docs/decisions.md`), and any
  session acts on what it lists. **A repository gets the hook in the commit that gives it its first `config/decisions.json`**
  (owner, 15 Dec 2026): before then it has nothing to report.
- **While the owner is away, a question card is turned back and a permission is answered no** (their go of 30 Dec 2026, after a card
  waited all night: "infinitely waiting for the end-user to do something yet I'm asleep"; kit 1.370.0, its `docs/away.md`). Write the
  question in `config/decisions.json`, with every option and your lean, go on with what does not depend on it, and never guess the answer.
- **Every session hears of the owner's open screen notes as it starts** (owner, 15 Dec 2026, by card: "Yes, make it a shared
  rule", after their note on Companion's Mods page reached no session). On the owner's PC one start-up hook in their own Claude
  settings runs `screen-notes brief --session-start` for every repository in their GitHub folder (their choice the same day: "One
  hook in my own settings"), so no repository carries its own. **Raise each note it lists with the owner before other work, unless it
  carries the owner's "may change" mark** (their card of 23 Dec 2026; the wording is the agent's, for them to revise): then take the
  claim `screen note ID`, change the files it names without asking first, and only those, and say in its answer what you changed and in
  which version; anything beyond them is raised as before. Once a note is dealt with, `screen-notes resolve ID --how` says what was
  done and in which version; never delete a note.
- **Write plainly**: answer first, short sentences, **bold** for must-dos, tables for comparisons. Diagrams are Mermaid in the
  Markdown; never use Figma.

## Git, versions and checks

- **Commit and push directly to `main`**, with no pull requests unless the owner asks. **Never force-push or rewrite history.**
  Several sessions may share a tree: commit explicit paths, and leave others' uncommitted work alone.
- **Versions**: a fix raises the last number, new functionality the middle, an incompatible change or a total rework the first.
  A release mixing a fix and a feature takes the middle.
- **Agents publish GitHub releases themselves** (owner, 8 Dec 2026: "It needs to be recorded somewhere that you, Claude, have
  authorization to publish releases. I'm getting tired of telling every session"). When a version of a repository that releases
  on GitHub is ready, tag it, push the tag, and once every check on GitHub has passed, publish the release its workflow drafted,
  following that repository's own release document; then tell the owner which version is out. **Never ask for a go, and never
  end on "ready to publish".** This covers GitHub releases only: never touch signing or update keys or a repository's secrets,
  and Steam Workshop uploads stay the owner's.
- **Run the repository's gate before every commit and chain the commit on its exit code** (`gate && git commit ...`), never on
  reading its output, and never pass `--no-verify`. Each repository's `AGENTS.md` names its gate.
- **Where a repository has `config/landing.json`, `land start` does it** (kit 1.369.0, its `docs/landing.md`; owner's go, 30 Dec 2026):
  `python -m phobos_modkit land start --by SESSION -F MESSAGE.txt --lands "PRODUCT VERSION" -- YOUR FILES`, in the background. It waits in
  line, joins with `main`, runs the gate, commits, pushes and brings the shared checkout forward, keeping everybody's unfinished lines. It
  uses a clean copy only when others have unfinished work there: say which in your reply. Never write a landing script by hand.
- **Gates, checks, builds and tests run without asking, even while the owner is in a game** (owner, 24 Dec 2026: "I would prefer
  them to be back to being automatic"). Never wait for a "go" or for the game to close, unless the owner says to hold off. **One
  heavy run at a time on the owner's PC**: run it through `python -m phobos_modkit claims run "PC heavy run" --by <your session's name> --
  <command>`, in the background, which waits in line and always lets go (kit 1.365.0, its `docs/claims-line.md`; from a repository
  with an older pin, set `PYTHONPATH` to the kit's own checkout). Say what must land first with `--after` and what yours lands with
  `--lands`, so nobody has to ask. Run at normal speed: a gate slowed for a game ran out of time. Generating pictures or sound still waits for
  the owner's "go" while they play.
- **Never commit** credentials, personal paths, saves, logs, game files or assemblies, decompiled code, or other authors' mod
  files.

## Every game from the start

- **Build for every game from the start** (owner, 22 Nov 2026: "we should be trying to genericize as much as possible too so
  whatever is achievable can work across as many individual games and their mods from the get go, or with lesser follow-up at the
  very least"). A tool, a check or a Companion page is written game-free, in phobos-modkit or D'thorga Companion, and what one game
  needs is data: a row, a setting, or a small file. Code goes in one game's repository only when it is about that game's engine,
  and code shared by one game's mods goes in that game's own library, once two of them use it ([libraries.md](libraries.md)).
- **What cannot be generic yet says what a next game would need**, in its design record or changelog entry, so the follow-up is
  small and known rather than found later.

## Tools the owner can install

- **Ask the owner to install a tool rather than work round its absence** (owner, 22 Nov 2026: "I honestly don't mind installing more
  tools; just let me know!", and "add that as a rule"). When a library, program or model would make the work clearly better or simpler
  (numpy for picture checks, a converter, a profiler), say what it is, what it gains and its licence, and ask; a workaround is for when
  the owner says no, or until it is installed. Installing still goes through the owner: agents never install system-wide by themselves.

## Commits and changelog entries

- **A change and its changelog entry go in the same commit.** The entry is how the owner reads what changed, and the commit that
  first wrote an entry is how the tools find its code (phobos-modkit's `changes`; D'thorga Companion's code viewer).
- **Commit separate changes separately, where they are separate anyway** (owner, 19 Nov 2026: of three ways to cut commits, once
  the code viewer showed that one commit writing eight entries gives the same 21 files for each of them). **Finish and commit one
  change before starting an unrelated one.** Two changes are separate when either could be shipped, or taken back, without the
  other.
- **One piece of work stays one commit**, however many entries it writes: changes that share code, or that make no sense without
  each other, are not split to look tidy. The tools name the entries a commit wrote together, so nothing is hidden.
- **Never untangle afterwards.** Two separate changes already in one working tree go in one commit, and its message says so.
  Never stage part of a file to split them: that commits something no check run ever saw, and a repository's commit guard
  refuses it.
- **A batch still shares a version.** Separate commits may write their entries under one version heading, for one install and one
  test list; the first of them carries the version's own lines.
- **Keep an entry's opening words when rewording it**, its bold opening where it has one: the tools match an entry by its opening,
  so a changed opening reads as one entry lost and another gained. **Where the owner asks for openings reworded** (as on 15 Dec
  2026, for players), commit the rewording alone and add its full hash to the repository's `.git-blame-ignore-revs` in a commit
  after it: `changes` then looks past it (kit 1.260.0).

## Sharing the machine with other sessions

- **Take a claim before using anything another session may also want** (owner's go-ahead, 19 Nov 2026, for the claims board in
  D'thorga Companion): a version number, a test row, a file being reworked. `python -m phobos_modkit claims list` shows who holds
  what; `claims take "phobos-modkit 1.44.0" --by <your session's name>` takes it, and is refused while another session holds it.
  **Release it once committed** (`claims release ... --by ...`, or `--all`). The Companion's Home shows the board.
- **Sessions offered together are sorted and merged in the first offer** (owner, 29 Dec 2026, after six were offered, one for each
  slice: "Which of these sessions can be run in unison and are there any that are relatively small and would benefit from being
  merged with others?", then "so that all future session propositions are done just likewise"). Merge the small ones that read the
  same files or rules into one session, and keep apart one that is large or needs sources of its own. **Say which can run side by
  side** (none changes another's files), which must follow one another, and what each may wait on: a claim another session holds,
  the gate's one run at a time. The wording is the agent's, for the owner to revise.
- **Before acting on a change in a shared checkout that is not yours**, ask whose it is: `python -m phobos_modkit claims files --root REPO`
  (kit 1.366.0). "Nobody's" is a question for the other sessions, never leave to throw it away.
- **A refused claim is a question for its holder**, sent as a message, never a reason to pick around it silently. A claim more than
  a day old is shown as old; take it over with `--force` only once the board says its session is not running and it will not come back, or it agreed.
