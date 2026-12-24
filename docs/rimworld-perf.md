# rimworld-perf: where a running RimWorld spends its time and memory

Where a running RimWorld spends its time: by mod, by method and by part of the game loop, with the runtime's garbage collection
figures beside them. It records the game from outside with Microsoft's own .NET diagnostics tools, and reads what they write.

## Read this first

- **RimWorld 1.7 or newer only.** 1.7 runs on Microsoft's CoreCLR runtime and opens the standard .NET diagnostics pipe; that is
  what lets the tools attach (seen November 2026: `coreclr.dll` in the process, `\\.\pipe\dotnet-diagnostic-<pid>` open). 1.6 and
  earlier ran on Mono, which these tools cannot record.
- **Record with the game in the state that feels slow**: the save loaded, unpaused, at the speed you play. A paused game records
  almost nothing, and the report says so.
- **Save first.** Attaching can make the game hitch for a moment, about as long as an autosave. Nothing in the game is changed.
- **The first recording installs `dotnet-trace` and `dotnet-counters`** (version 10.0.750501, Microsoft) into the kit's build
  folder with `dotnet tool install`, which needs the .NET SDK 10 or newer and fetches them from NuGet once.
- **A recording measures; it is not an in-game test.** It says where time went, never whether a feature works.
- **The large files are kept packed** (1.149.0; the owner's choice by card, 28 Nov 2026, "Compress them too"): a recording's
  `trace.nettrace` once indexed, a heap's `.gcdump` and its text once read, each checked before its plain file goes. A trace came
  out 11 times smaller, a `.gcdump` about 1.7 times. **To open one in PerfView or Visual Studio, run `unpack` first**; `pack --apply`
  packs those kept before 1.149.0.
- **Recordings older than 14 days are put away smaller** (1.336.0; the owner's card of 23 Dec 2026), by the daily safe-copies run
  once you have started [its packing](safe-copies.md#packing-the-rules): the trace packed harder, the index packed too. The list and
  `costs` read as before; a report that needs the index writes it out by itself. Clean up offers them at the same age as before.

## Examples

```text
python -m phobos_modkit rimworld-perf record                       30 seconds of the running game, then its report
python -m phobos_modkit rimworld-perf record --seconds 60 --label "many wounded"
python -m phobos_modkit rimworld-perf record --alloc --label "stutter"   also sample allocations: who allocates what
python -m phobos_modkit rimworld-perf report                       the newest recording again (or name one by ID or label)
python -m phobos_modkit rimworld-perf mod "Combat Extended"        one mod: its busiest methods and where its time went
python -m phobos_modkit rimworld-perf callers GenTypes.IsSealedWithCache   what calls one method, and the mods above it
python -m phobos_modkit rimworld-perf savings                      where our own code could cost less, each piece of work once
python -m phobos_modkit rimworld-perf compare                      the last two recordings, as shares
python -m phobos_modkit rimworld-perf compare before after         two recordings by ID or label
python -m phobos_modkit rimworld-perf list                         every recording kept
python -m phobos_modkit rimworld-perf trend                        our own mods' share of ticking in every recording, and where it rose
python -m phobos_modkit rimworld-perf reindex --all                recordings indexed before 1.151.0, rebuilt with their timelines
python -m phobos_modkit rimworld-perf index FILE.speedscope.json --counters FILE.json   a trace recorded by hand
```

Snapshots of a frozen game, and of memory:

```text
python -m phobos_modkit rimworld-perf stack --label "frozen"   3 snapshots of every thread's stack, 2 s apart (--times, --every)
python -m phobos_modkit rimworld-perf stack-report             the newest again (or name one)
python -m phobos_modkit rimworld-perf heap --label "day 40"    the managed heap by type and by mod, from a snapshot (as look)
python -m phobos_modkit rimworld-perf heap --gcdump            the same after a full garbage collection, as before 1.151.0
python -m phobos_modkit rimworld-perf heap-report              the newest again
python -m phobos_modkit rimworld-perf heap-compare             the last two heaps (or name two): who grew
```

Memory over time, and following a watch from a program:

```text
python -m phobos_modkit rimworld-perf watch --minutes 120 --label "reloads"   up to two hours; Ctrl+C ends it early
python -m phobos_modkit rimworld-perf watch --no-counters                      Windows' figures only: nothing attaches
python -m phobos_modkit rimworld-perf watch-report                             the newest again (or name one)
python -m phobos_modkit rimworld-perf watch-status --json            the running watch (else the newest) as it stands
python -m phobos_modkit rimworld-perf watch-mark "reloading now"     your words beside the running watch's figures
python -m phobos_modkit rimworld-perf watch-stop                     end the running watch early
```

## Reports and options

<!-- generated: options rimworld-perf -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `report` | A recording: phases, who caused the time, busiest methods, garbage collection. | reads only |
| `record` | Record the running game, then report it. Attaches Microsoft's dotnet-trace and dotnet-counters to the running game; it changes nothing in it. | runs other programs |
| `index` | Index a speedscope file recorded by hand with dotnet-trace. | reads only |
| `reindex` | Rebuild a recording's index from its kept trace, with its timeline. Runs Microsoft's dotnet-trace convert on a recording's kept trace (a file; no program is attached) and writes a new index for it in the kit's cache; the trace is untouched. | runs other programs |
| `mod` | One mod in a recording. | reads only |
| `callers` | How the stacks running one method reach it, and the mods above it. | reads only |
| `flame` | A thread's time as a flame graph: each call path from its start as a box as wide as its time. | reads only |
| `savings` | Where some mods' own code could cost less: each piece of work once, with what it waits on, its file and line, and whether it changed after the version recorded. Reads a kept recording, the mods' source and its git history; the source's index is made in the kit's cache. | reads only |
| `sections` | What each timed section of our mods cost: a line for each kind of machine and vehicle, a tick, a call and for one. | reads only |
| `compare` | Two recordings, as shares of the main thread and of ticking. | reads only |
| `trend` | Some mods' share of ticking in every recording kept, and where it rose. | reads only |
| `costs` | Each mod's share in the newest recording against the earlier ones. Reads the recordings' summaries (made in the kit's cache the first time); the newest ten. | reads only |
| `list` | Every recording and snapshot kept. Each recording with its summary file (its figures, findings and mods' shares), made in the kit's cache the first time a recording is listed after 1.152.0. | reads only |
| `pack` | Pack the large files of recordings and heaps kept plain (before 1.149.0). With `--apply`, packs each recording's trace and each heap's own files with zstd in the kit's cache, removing a plain file only once its packed one reads back the same; without, only says. | writes |
| `unpack` | Write a recording's trace or a heap's .gcdump out plain, for PerfView. Writes one recording's trace or one heap's .gcdump out plain beside its packed copy, in the kit's cache; never writes over a file. | writes |
| `stack` | A frozen or stuck game: every thread's stack, a few times. Attaches Microsoft's dotnet-stack to the running game a few times; it changes nothing in it. | runs other programs |
| `stack-report` | Stack snapshots taken earlier. | reads only |
| `heap` | What holds the game's memory, by type and by mod (a snapshot, as look). Takes a Windows snapshot of the running game (a pause of about half a second) and reads it with the game's own memory-reading library from its install folder; nothing is written to the game. With `--gcdump` it attaches Microsoft's dotnet-gcdump instead, which forces a full garbage collection: the game pauses until it is done. | runs other programs |
| `heap-report` | A heap taken earlier. | reads only |
| `heap-compare` | Two heaps: who grew. | reads only |
| `watch` | The game's memory over time, without pausing it; Ctrl+C ends it early. Reads Windows' memory figures without pausing the game; attaches dotnet-counters once unless `--no-counters`. Ends early when watch-stop asks. | runs other programs |
| `watch-report` | A memory watch taken earlier. | reads only |
| `watch-status` | A running or kept watch as it stands, light enough to read every few seconds. Light enough to read every few seconds: the latest figures, the timeline so far, your marks, the watches kept. | reads only |
| `watch-stop` | End a running watch early, from another console or a program. Writes a stop file into the running watch's own folder in the kit's cache; the watch ends at its next look. | writes |
| `watch-mark` | Put a few words of your own beside a watch's figures. Adds the owner's words to the watch's own database in the kit's cache; nothing else. | writes |
| `look` | Inside the running game from a snapshot: every object by type and by mod. Takes a Windows snapshot of the running game (a pause of about half a second) and reads it with the game's own memory-reading library from its install folder; nothing is written to the game. | runs other programs |
| `look-kind` | One kind's objects in the running game, each described. Takes a Windows snapshot of the running game (a pause of about half a second) and reads it with the game's own memory-reading library from its install folder; nothing is written to the game. | runs other programs |
| `look-why` | Why a kind is still in memory: paths from a root to its largest objects. Takes a Windows snapshot of the running game (a pause of about half a second) and reads it with the game's own memory-reading library from its install folder; nothing is written to the game. | runs other programs |
| `look-check` | A repository's live checks, all answered from one snapshot of the running game: states its rules say should never be. Takes a Windows snapshot of the running game (a pause of about half a second) and reads it with the game's own memory-reading library from its install folder; nothing is written to the game. One snapshot answers every live check in the file (docs/checks.md). Figures a check notes are kept in the kit's cache for test-pass. | runs other programs |
| `look-thaw` | Let the game run on if a look inside left it frozen (it stopped before it could); changes nothing when the game is running. Resumes each of the game's threads once, only when every one of them is suspended (as a freezing reader stopped early leaves it); changes nothing when any thread runs. | runs other programs |
| `look-serve` | Hold a snapshot and answer JSON requests a line at a time, for a program. Takes a Windows snapshot of the running game (a pause of about half a second) and reads it with the game's own memory-reading library from its install folder; nothing is written to the game. Holds the snapshot and answers one JSON request a line on standard input until it closes or the time limit passes; for a program's page, not a person's console. | runs other programs |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--cache VALUE` | all | where recordings are kept (else PHOBOS_MODKIT_CACHE, the settings file, the temp folder) |  |
| `--game VALUE` | all | the RimWorld folder (else RIMWORLD_PATH, the settings file, Steam's default) |  |
| `--workshop VALUE` | all | the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game) |  |
| `--config VALUE` | all | the folder holding ModsConfig.xml (else RIMWORLD_CONFIG_PATH, settings, default) |  |
| `--settings VALUE` | all | a JSON settings file with the paths above |  |
| `--top N` | all | rows per table (default 15) | `15` |
| `RECORDING` | `report` | (optional) a recording's ID (its start is enough) or label; the newest when left out |  |
| `--seconds N` | `record` | how long to record (default 30) | `30` |
| `--label VALUE` | `record` | a few words to find the recording by, such as what was happening |  |
| `--pid N` | `record`, `stack`, `heap`, `watch`, `look`, `look-kind`, `look-why`, `look-check`, `look-thaw`, `look-serve` | the game's process ID, when more than one RimWorld runs |  |
| `--keep-speedscope` | `record` | keep the converted trace beside the index (large) |  |
| `--alloc` | `record` | also sample allocations (about every 100 KB): who allocates what; the runtime writes more events |  |
| `FILE` | `index` | a .speedscope.json file from dotnet-trace |  |
| `--counters VALUE` | `index` | dotnet-counters' JSON file from the same time |  |
| `--label VALUE` | `index` | a few words to find the recording by |  |
| `RECORDING` | `reindex`, `mod`, `callers`, `flame`, `savings`, `sections` | (optional) a recording's ID or label; the newest when left out |  |
| `--all` | `reindex` | every recording kept |  |
| `NAME` | `mod` | a mod's name; \* and ? are wildcards |  |
| `METHOD` | `callers` | Namespace.Type.Method, or its end (GenTypes.IsSealedWithCache); \* and ? are wildcards |  |
| `--all-threads` | `callers` | every thread, not only the main one |  |
| `--thread VALUE` | `flame` | a thread by its name in this report's list of threads; the main thread when left out |  |
| `--mods VALUE` | `savings` | whose code, by mod name; \* and ? are wildcards (default "D'thorga\*": our own) | `D'thorga*` |
| `--root VALUE` | `savings` | a repository holding the mods' source; may be given more than once (default: RimWorld's repositories on the games list). Repeatable. |  |
| `--budget N` | `sections` | mark sections over this many ms a tick |  |
| `FIRST` | `compare` | (optional) the earlier recording; the second newest when both are left out |  |
| `SECOND` | `compare` | (optional) the later recording; the newest when both are left out |  |
| `NAME` | `trend` | (optional) the mods to follow, by name; \* and ? are wildcards (default "D'thorga\*": our own) | `D'thorga*` |
| `NAME` | `costs` | (optional) the mods counted as ours, by name; \* and ? are wildcards (default "D'thorga\*") | `D'thorga*` |
| `--apply` | `pack` | pack them; without this, only say which and how large |  |
| `NAME` | `unpack` | a recording's or a heap's ID (its start is enough) or label |  |
| `--times N` | `stack` | how many snapshots (default 3) | `3` |
| `--every N` | `stack` | seconds between them (default 2) | `2.0` |
| `--label VALUE` | `stack` | a few words to find the snapshots by, such as what the game was doing |  |
| `--frames N` | `stack`, `stack-report` | frames of the main thread shown (default 40) | `40` |
| `SNAPSHOT` | `stack-report`, `heap-report` | (optional) its ID (its start is enough) or label; the newest when left out |  |
| `--label VALUE` | `heap` | a few words to find the heap by, such as the in-game day |  |
| `--gcdump` | `heap` | the heap as dotnet-gcdump takes it instead: a full garbage collection first, which pauses the game until done |  |
| `--freeze` | `heap`, `look`, `look-kind`, `look-check` | freeze the game and read it in place instead of a snapshot, when Windows has no room to copy it (error 1450); it stands still while it is read, 120 s at most |  |
| `FIRST` | `heap-compare` | (optional) the earlier heap; the second newest when both are left out |  |
| `SECOND` | `heap-compare` | (optional) the later heap; the newest when both are left out |  |
| `--minutes N` | `watch` | how long to watch (default 60) | `60` |
| `--every N` | `watch` | seconds between samples (default 5) | `5` |
| `--map-every N` | `watch` | seconds between memory maps, 0 for none (default 60; Windows only) | `60` |
| `--no-counters` | `watch` | leave .NET's counters out: nothing attaches to the game at all |  |
| `--label VALUE` | `watch` | a few words to find the watch by, such as what you plan to do |  |
| `--logs VALUE` | `watch` | the folder holding Player.log (else RIMWORLD_LOGS_PATH, settings, default) |  |
| `WATCH` | `watch-report` | (optional) its ID (its start is enough) or label; the newest when left out |  |
| `WATCH` | `watch-status` | (optional) its ID or label; the one running, else the newest, when left out |  |
| `WATCH` | `watch-stop` | (optional) its ID or label; the one running when left out |  |
| `TEXT` | `watch-mark` | what you are doing or about to do, such as "reloading now" (at most 200 characters) |  |
| `--watch VALUE` | `watch-mark` | its ID or label; the one running, else the newest, when left out |  |
| `--at N` | `watch-mark` | the moment it names, in seconds since 1970; now when left out |  |
| `--label VALUE` | `look` | a few words to find it by, such as the in-game day |  |
| `TYPE` | `look-kind` | the type's full name, as look lists it (Verse.Pawn) |  |
| `--match VALUE` | `look-kind` | only objects whose description holds this text (a pawn's name, a defName) |  |
| `--largest` | `look-kind` | largest first |  |
| `--open` | `look-kind` | also show the first one with every value it holds |  |
| `TYPE` | `look-why` | the type's full name, as look lists it (System.Xml.XmlDocument) |  |
| `--sample N` | `look-why` | paths to show, each to a different object (default 3) | `3` |
| `--checks VALUE` | `look-check` | the check file (default: config/checks.json here, else in RimWorld's repositories on the games list) |  |
| `--check VALUE` | `look-check` | only checks whose id matches; \* and ? are wildcards |  |
| `--label VALUE` | `look-serve` | a few words to keep its overview by |  |
| `--limit-seconds N` | `look-serve` | let the snapshot go after this long (default 600: it costs memory while held) | `600` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--game`, `--workshop`, `--config`, `--settings`, `--cache`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Outputs

### Reading the report

- **What matters comes first** (1.152.0; the owner's ask for "relevant, compiled, condensed information", for D'thorga
  Companion's Performance page): the report opens with a strip of figures (when it was recorded, its length and label; with
  D'thorga Framework's meter, ticks and frames a second, milliseconds a tick, the longest frame, the speed, pawns and maps; the
  save, the game's version and the mods active) and **at most five findings, most important first**. A finding is one sentence
  about something past a mark, each also in a table below:

  | Finding | From | Ranked by |
  | --- | --- | --- |
  | The game hardly ticked | Ticking under 1% of the main thread | Always first |
  | Lock waits | The main thread waited 2% of its time or more (a risk from 10%) | Its share of the main thread |
  | A hot spot | A game or engine method at 5% of ticking or more (a risk from 25%) | Its share of the main thread |
  | The busiest mod | A mod causing 5% of ticking or more | Its share of the main thread |
  | The longest stall | One stall of 100 ms or more (a risk from 250 ms), with the mods inside it | 1 point a 10 ms |
  | A busy thread that is not the main one | Half of one core or more (the first such thread only) | A quarter of its share of one core |
  | Garbage collection | Paused 2% of the time or more, with the type allocated most when `--alloc` ran | Its share of the time |

  The marks and the ranking are agent choices, owner to revise (D'thorga Companion's `docs/performance.md`). On the owner's
  recordings of 17 and 18 November 2026 they put first a stall of 2,445 ms in Smart Medicine's `FindBestMedicine.Find` (the many
  wounded), a stall of 363 ms in `JobGiver_Work.TryIssueJobPackage` caused 80% by DMS Legion, and the vanilla lock in
  `GenTypes.IsSealedWithCache` at 45% and 49% of ticking.
- **The log while recording** (1.153.0): `record` keeps what the game logged from its start to a moment after it ends, grouped
  as the log reader groups it, and the report lists it, most severe first, each message linked to the Logs page; ten errors or
  more are a finding (ranked a point for each ten, to 30). An error storm costs time too.
- **`costs`** (1.153.0) says what each mod cost in the newest recording against the middle of the earlier ones (the newest ten),
  from the recordings' summaries alone, with our own mods' share (`D'thorga*` unless named) and the busiest methods: for a
  program's tags on its mod lists and badges on its code. A change is a place to look, not a verdict.
  A recording in which the game hardly ran is left out of the earlier middle, in `costs` and `trend` alike (1.156.0), and a
  mod with no time in an earlier recording counts as 0 there.
- **Fair comparisons** (1.153.0): `record` keeps a short print of each mod's settings file in the game's Config folder and our own
  mods' versions (their About.xml's `modVersion`); `compare` says how many mods' settings changed, counts it as not like for
  like, and lists each of our mods whose version differs.
- **For programs, every row says what it is about** (1.152.0): with `--json`, a table's `refs` give each row's mods, methods,
  types, threads or recordings by column, and each finding its own (`docs/manifest.md`), so a page links them without reading the
  words. A mod carries its package ID where the recording knew it (recordings from 1.152.0).
- **The main thread** is the one running RimWorld's game loop, known by its methods (`games/rimworld/perf-threads.json`), and the
  busiest in managed code when none is known so. Until 1.176.1 it was the busiest alone, and the sound mixer could be that.
- **Parts of the game loop** come from `games/rimworld/perf-phases.json`: ticking (`Verse.TickManager.DoSingleTick`, the
  simulation), map and world drawing, the alerts column, the interface, sound and music, the engine's own frame drawing, and
  loading or saving. Each sample belongs to the first part whose method is
  on its stack, from the root down. Time outside them is listed by its first non-.NET method, so a missing part shows itself.
- **Caused by** is the innermost frame on the stack that belongs to a mod. A mod's code calling the game's counts for the mod;
  a Harmony prefix or postfix is its own frame and counts for the mod that wrote it. With no mod on the stack the game caused it,
  the engine's drawing included. **Work a transpiler adds inside a game method counts as the game's**, and so does a small method
  the compiler inlined into its caller.
- **One mod's code running another's** pairs the outermost mod on a stack with the innermost one. The first decides when and how
  often; the second does the work. The first recording of the owner's game (17 November 2026) needed it: Search and Rescue called
  Smart Medicine's medicine search inside a scoring loop, and the caused-by table alone named only Smart Medicine.
- **Where the thread was** is the method running when the sample was taken: the place to look for the slow line.
- **Hot spots** (1.151.0) put back together what **caused by** scatters: time in one game or engine method, or in .NET code it
  called, with where the thread mostly was, what called it and the mods that lead to it. Caused by gives such time to whichever mod
  is innermost above it, a little to each, so a slow game method that many mods call shows nowhere else. The owner's recording of
  18 November 2026 needed it: 49% of ticking was the game's own `GenTypes.IsSealedWithCache`, which `ThingWithComps.GetComp` calls
  and which takes a lock on every call, spread over 47 mods' calls of `GetComp` and listed only as .NET's
  `Monitor.Enter_Slowpath`. A game or engine method is listed at 2% of ticking or more.
- **`callers METHOD`** (1.151.0) follows one method: its total, the parts of the loop it ran in, what called it directly, the
  first game, engine or mod method above it (passing over .NET and libraries such as Harmony), the innermost and the outermost
  mods above it, and where its time went below it. A name without wildcards matches the end of a method's name after a dot
  (`GenTypes.IsSealedWithCache`); `*` and `?` are the only wildcards, since generic names hold brackets. `--all-threads` looks
  at every thread, with a table by thread.
- **Thread names** (1.151.0) say what each thread is from what its stacks hold: the data file `games/rimworld/perf-threads.json`
  names the game's and its engine's (the main loop, the render thread, audio, the engine's job workers, the loading thread), and
  the kit's core names .NET's own (`sampling.DOTNET_THREADS`): the JIT compiling through Harmony's hook, the runtime's counters
  read for the recording, the finalizer, the thread pool. A thread takes the name whose methods hold the most of its time, at least
  30%. **Of one core** is a thread's time running managed code against the recording's length. In the owner's recordings of 17
  and 18 November 2026 the engine's audio thread kept 47% to 88% of a core busy in its own memory allocator, and the JIT's threads,
  through Harmony's hook, 13 to 45 s of processor time a minute; both had shown only as "the engine" and "Harmony".
- **Running managed code** against **in native code or waiting**: the runtime marks each sample. Native time is the engine,
  the operating system, garbage collection or a wait; it is still time the frame took.
- **Patched game methods** are methods Harmony rewrote, with everything they call. Harmony 2 names them
  `dynamicClass.DMD<Type::Method>`; Harmony 3 on .NET names them after the original with a patch count
  (`dynamicClass.Verse.TickManager.DoSingleTick_Patch6`), and adds glue named `dynamicClass.Glue:AbiFixup<... Type:Method(...)>`.
  All three read as the original method, so a patched part of the loop is still found. Recordings indexed by an older version
  are read the same way: their frame names are split again when they load.
- **Who patched a patched game method** (1.151.0): **mods seen running inside it** are those whose code ran directly inside the
  rewritten method in the recording, its prefixes and postfixes among them (Harmony runs them as calls from it). **A transpiler
  rewrites the method itself**, so its work counts as the game's and no sample can tell it apart; transpilers are named from
  `rimworld-patches`' list, read only and as it stands today (its mods, not the recording's day's), with a count of the other
  patches it lists. The two see different things: on the owner's game the list missed a postfix Turn It On and Off - RePowered
  adds at run time, which the recording saw run, and only the list can name a transpiler. Without the list the report says to run
  `rimworld-patches` once.
- **Owners**: `Assembly-CSharp` and `RimWorld` are the game; other DLLs in the install folder are the engine and Ludeon's
  libraries (Waylith, Brutal, Steamworks); `System.*` and `Microsoft.*` are .NET; Harmony and MonoMod are libraries; every active
  mod's assemblies for the game's version are that mod's, the first in load order winning when two ship one name. A module no
  rule matches is listed as unmatched.
- **Over time** (1.151.0) splits the main thread into windows (5 s for a recording up to 90 s, 15 s up to 5 minutes, 30 s beyond):
  its share spent ticking, and the mod that caused the most of that ticking, **marked when it took at least twice its usual share
  and 10 points more**: work a mod does now and then, which totals over the whole recording hide. A window less than half full
  (the recording's last moments) is left out. `callers` has its own table over time: on the owner's recording of 18 November 2026
  the lock in `GenTypes.IsSealedWithCache` took 32% to 38% of every 5 s, a steady cost rather than bursts.
- **The longest unbroken stretches** (1.151.0): how long a method stayed on the main thread's stack with no sample outside it.
  The main thread did nothing else for at least that long, so a stretch over a frame's length (16.7 ms at 60 frames a second) is a
  hitch. Listed from 50 ms. Each stall is listed once, by its innermost method: a method whose stretch a deeper one covers at least
  90% of, within 2 ms, counts as "above it in the same stall". **Caused by, inside the stall** totals who caused the time over every
  moment of it, not only its first. Methods on the stack for a fifth of the time or more are the loop itself and left out, and
  **back-to-back calls with no sample between them look like one stretch**: a long `Pawn.TickInterval` can be many pawns in a row.
  The owner's recording of 18 November 2026 had job searches of 154 to 174 ms, one with The Dead Man's Switch - Legion causing 63% of
  it.
- **Lock waits** (1.151.0): `record` asks the runtime for its lock-contention events too (dotnet-trace's default profiles,
  `dotnet-common` and `dotnet-sampled-thread-time`, with the runtime's provider given as `0x100003C01D`: their keywords and
  contention's `0x4000`). Every wait is reported, not sampled: where the main thread waited (the first game, engine or mod method
  above the wait, the code that took the lock), how often and how long, the mods that led there, and **which thread held the
  lock**, with what it was running then from its timeline. The runtime names the holder from .NET 8 on (ContentionStart version
  2). Read from the `.nettrace` dotnet-trace keeps (`nettrace`, `dotnet_events`; their stacks named from the trace's own method
  events, as dotnet-trace's export names them). **Recordings from before 1.151.0 have no lock waits**: the report says so when the
  runtime's lock counter shows any. Checked on a small lock-taking program of our own (28 November 2026), where it named the
  waiting method and the thread holding the lock in every one of 1,404 waits; **not yet seen on the game**.
- **Allocations** (`record --alloc`, 1.151.0): the runtime's allocation samples (GCAllocationTick, about every 100 KB, which needs
  its provider at Verbose: more events, so it is asked for only with `--alloc`), by the innermost mod on the stack, by type with the
  method mostly allocating it, and by the first game, engine or mod method above the allocation. Each sample stands for the bytes
  since the last one, put down to the allocation that crossed the line, so large objects stand out more than they should.
- **The timeline** is kept in the index from 1.151.0 (index format 2): each thread's stack from one sample to the next. Recordings
  indexed before then still read, without the tables over time, and the report says so. **`reindex`** rebuilds them from their kept
  trace (`trace.nettrace.zst`) with dotnet-trace's own converter, which reads the file only (about 10 s for a minute of the owner's
  game), keeping who owned each module on the day it was recorded, its counters and its label; the index grows about three and a
  half times (1 MB to 3.5 MB for a minute).
- **The game, as it counts itself** (1.151.0): D'thorga Framework 0.380.0 and newer publish a .NET meter, `DThorga.RimWorld`
  (phobos-rimworld's `GameMeter`), which `record` asks dotnet-counters to read beside the runtime's own counters: ticks and frames a
  second with their slowest second, each second's longest frame, the game speed, spawned pawns and maps. With the ticks, the report
  gives **the main thread's ticking a tick**, in milliseconds: what the player feels, whatever the speed. Without the framework the
  report says the figures were not recorded. The meter's names are its source's; **not yet seen in a real recording**.
  **The longest frame before the recording began** (1.160.1) is set apart: the meter gives the longest frame since it was last
  read, and nothing reads it before a recording, so its first reading covers the time since the game loaded (a window opened,
  an autosave, the game left in the background). The report shows it as its own row, never as the recording's longest frame;
  `reindex` counts a recording's kept `counters.json` again, so older recordings get the same.
- **Each map's own cost** (1.273.0): D'thorga Framework 0.725.0 and newer time each map on its own while a recording listens
  (`rimworld.map.ms`: its things' ticks, its two map ticks, its frame update). The report gives a row for each map, named by its
  id and place and by what it is (the player's home, a pocket map such as a vehicle's cabin, a place resting under places that
  sleep, another map; the kind from Framework 0.727.0, "not said" before), with its ticking in milliseconds a second and a tick,
  its share of every map's ticking and of the sampler's ticking, and its frame update; a second table splits each by work. A
  map that went to rest or woke while recording has a row for each kind. The arithmetic is game-free (`place_costs.py`); what
  RimWorld's counter is called, its tags and what each kind is called are data (`games/rimworld/perf-maps.json`). A recording
  without the counter has no such section.
- **What our timed sections cost** (1.327.0): D'thorga Framework 0.898.0 and newer time named sections of our mods' work while a
  recording listens, so each kind of machine has a line where the sampler sees one shared method. The report shows the costliest;
  **`sections [RECORDING] --budget MS`** shows every one and marks those over a limit. Each section includes what runs inside it. The
  timing's own cost is said above the table, and only a recording pays it. The names are data (`games/rimworld/perf-sections.json`).
- **`trend [NAME]`** (1.151.0): the share of ticking the mods matching a name caused in every recording kept, oldest first (by
  default `D'thorga*`, our own, the adapter's `OWN_MODS`), with their milliseconds a tick where the game's meter ran, the busiest
  of them, and a mark where the share moved 2 points or more from the earlier recordings' middle value; then each of them in the
  newest recording against that middle. Recordings differ in what was on screen, the save and the speed, so a mark is a place to
  look, not a verdict. On the owner's three recordings of 17 and 18 November 2026 our mods caused 0.1% to 2.6% of ticking.
- **`savings [RECORDING]`** (1.174.0; `savings` in the library): where the mods matching `--mods` (by default our own) could cost less,
  largest first. `mod` and the busiest methods list one cost many times: a method, its caller and that one's caller, each with the same
  time. Here **each sample counts once**, at the innermost method of the mods' on the stack, and a method is folded into its caller when
  four fifths of its time arrives through it and it is half or more of that caller's time (or under 3% of everything listed). So the rows
  never overlap and add up to the mods' whole. Each row says **what it waits on**: the game's or another mod's method the code called, a
  lock and the method it is in, or its own work; **its file and line now** in the source of the repositories given with `--root` (else
  RimWorld's on the games list); and **whether that code changed after the version recorded**, from the commit that first wrote that
  version into the mod's `About.xml`. A second table gives the game's methods waited in from several places, which one answer may serve.
  **The share is larger than *caused by* where our code calls a method in which another mod runs**: it is our call.
  A repository's own words about a cost go in `config/performance-notes.json`, as `{"notes": [{"method": "Type.Method", "note": "..."}]}`
  (wildcards as in `callers`): a cost that is there only with a testing setting on, or one kept on purpose. Another game's recordings need
  only its adapter to hand over the recording and its ticking samples; the rest names no game.
- **Context** (1.151.0): `record` notes the game's version and the save last loaded before it (from Player.log) and how many mods
  ModsConfig.xml has active; the report says them in one line.
- **Compare** uses shares of the main thread and of ticking, not milliseconds: a faster game ticks more often, so a mod's
  milliseconds per second can rise when the game speeds up. From 1.151.0 it opens with what each recording was of (the game's
  version, the save, the mods, the speed, the pawns, ticks a second), and says **"not like for like"** in bold when the save, the
  mods active or the speed differ, or the pawns by more than a fifth. With the game's own tick count on both sides it adds the main
  thread's ticking a tick, and **each owner's cost in milliseconds a tick**, which unlike a share does not move when another mod
  gets cheaper.

### Snapshots: a frozen game, and memory

- **stack** runs Microsoft's `dotnet-stack report` a few times. It finds the thread running the game's loop (a frame from the
  named parts or `Verse.Root*`), says whether its stack moved between snapshots, and if it moved, the outer frames that never did:
  the place to look for a loop that never ends or the same slow work again and again. Then the part of the loop, the innermost mod
  on its stack (as **Caused by** above), its frames innermost first, and other threads with game or mod code on them. Each snapshot
  stops the game for a moment; on a small test program one took half a second.
- **heap takes a Windows snapshot from 1.151.0**, as `look` does (the [heap reader](heap-reader.md)): the game pauses only while
  it is copied (about half a second), nothing is forced, and every object is read, with no limit on how many; garbage not yet
  collected is counted, so answer "is it a leak?" with `look-why`. `--freeze` reads the game in place when Windows has no room to
  copy it. The heaps before it, from dotnet-gcdump, stopped near ten million objects on the owner's game (below). **`heap
  --gcdump`** takes the heap the old way: `dotnet-gcdump collect`, **which forces a full garbage collection, so the game pauses
  until it is done**, then its report: one row per type, with its count and the average size of one object, read here as totals. Each type belongs to its
  module's owner, as frames do. A .NET collection whose generic arguments name a mod's type (`List<Example.Dose>`) counts for that
  mod, "through" that type. **Memory counts under the type that is it**: the arrays and strings a mod's objects hold count as
  .NET's. What holds what is in the `.gcdump` file kept beside the report, packed, for PerfView or Visual Studio (`unpack` first).
- **On a large heap the snapshot holds only part of it.** On the owner's game (19 November 2026) dotnet-gcdump listed exactly
  10,000,003 objects and 667 MB, while the runtime's own counters had put the heap at 6 to 11.5 GB in earlier recordings, of it
  4 to 6 GB live objects and the rest gaps between them: it stops near ten million objects (Microsoft documents no such limit;
  seen, not explained). **Since 1.42.0, heap reads the runtime's own count straight after the snapshot** (dotnet-counters, a few
  seconds), and the report says in bold when the snapshot holds less than 90% of it, with shares of what it listed, never of the
  whole heap. Since 1.45.1 it compares with the runtime's live objects (its heap size less the gaps), since the heap size counts
  the gaps too (Microsoft's runtime metrics reference) and a snapshot lists objects only. Older snapshots with a count near ten million are
  flagged the same way. The report also says how long taking it took (about 20 to 30 s on the owner's game, by the owner's
  watch). For the whole heap over time, use **watch**.
- **On .NET 10 runtimes dotnet-gcdump warns that it can drop events on a large heap** ("non-lossy buffering requires .NET 11+"),
  so counts can come out low. The report repeats the warning; trust a difference between heaps that repeats.
- **A leak is a heap that keeps growing** across several snapshots of the same game minutes apart with the same thing on screen.
  Two can mislead; take a third.
- Snapshots are kept in the kit's cache, `rimworld-stacks/` and `rimworld-heaps/`, and listed by `list`; cleanup lists them once a
  fortnight old.

### Memory over time: watch

**The question it answers: does the game's memory climb steadily or in bursts, and is it .NET's or the engine's?** A heap
snapshot shows one instant and pauses the game; a watch follows the whole program for as long as asked, without pausing it.

- **Run it in a console of its own and leave it**: it ends when the minutes run out, when the game closes, or on Ctrl+C, and
  prints its report then. Everything up to that moment is kept, whichever way it ends.
- **Cost**: reading Windows' figures and the memory map does not pause or touch the game (a map of the owner's game, about
  21,000 regions, took 0.3 s of the watcher's own time). The runtime's counters attach once at the start, as `record` does, which
  can hitch the game for a moment; `--no-counters` leaves them out.
- **Every `--every` seconds (default 5)**: what the game has claimed (private bytes, Windows' commit charge) and what of it is in
  RAM, from Windows' `GetProcessMemoryInfo`; the machine's free RAM. On Linux, `/proc/<pid>/status` stands in (anonymous resident
  memory plus swap for private bytes; not yet checked against a running game there).
- **From the runtime, at the same pace** (dotnet-counters): what the collector holds from Windows, the .NET heap after its last
  collection, and the gaps inside it. **The heap's size counts its gaps** ([Microsoft's runtime metrics
  reference](https://learn.microsoft.com/dotnet/core/diagnostics/built-in-metrics-runtime)), so since 1.45.1 the report shows live
  objects as the heap less the gaps (1.42.0 called the whole heap "live"). **Claimed less the collector's is "outside .NET"**: the
  engine (textures, meshes, sound), graphics drivers, native code and .NET's own bookkeeping together.
- **Every `--map-every` seconds (default 60; Windows only)**: the memory map from `VirtualQueryEx`, as Microsoft's VMMap shows
  it: committed memory by kind (private, loaded code files, mapped files), private memory by block and by block size, and code
  and mapped files by file name (never their folder). The block whose size matches the collector's figure within 10% is named as
  .NET's heap; other blocks have addresses only, since Windows cannot say who asked for them.
- **The report**: a bold verdict (held steady; climbed mostly in jumps; or mostly a steady climb, with where it ended against
  where it began); start, end, lowest, average and highest of each figure; the largest jumps (rises of 250 MB or more within a
  minute) with what Player.log says from a minute before to a minute after (saves loaded, errors counted, the engine holding
  allocations); the figures over time as a line chart; and the first and last memory maps side by side.
- **The game's pace beside its memory** (1.152.0): the watch reads D'thorga Framework's meter with the runtime's counters, so a
  watch with the framework running also shows ticks and frames a second and each interval's longest frame over time, with the
  lowest, the average and the highest; `watch-status` gives the latest of them. The meter's first longest frame covers the time
  before the watch, so it is said apart (1.160.1). Without the framework it says why they are missing.
  dotnet-counters writes a rate over its refresh interval ("{tick} / 5 sec"); the kit gives every such rate a second.
- **First reading of the owner's game** (19 November 2026, `--no-counters`, 2 minutes, not a test): 26 GB claimed; one 135 GB
  reservation with 12.9 GB committed (most likely .NET's heap, unconfirmed without the counters), and about 12 GB in some 2,400
  native blocks of 1 to 64 MB. Reloading a save dropped the claim 1.6 GB, then raised it 3.4 GB within a minute, mostly in 390
  new blocks of 1 to 16 MB.
- **First watch with the counters** (19 November 2026, 15 minutes, a fresh game with one save loaded before it began, no reload
  during it): 17.4 GB claimed at the start, 18.2 GB at the end. .NET's collector held 8.3 GB throughout (heap 7.8 GB, of it about
  5.3 GB live objects and 2.5 to 3.1 GB gaps); outside .NET rose from 9.0 to 9.9 GB in two jumps a minute apart (+568 MB,
  +274 MB), all native, mostly in 20 new blocks of 16 to 64 MB.

Watches are kept in the kit's cache, `rimworld-memory/<start>-<label>/watch.sqlite` (with dotnet-counters' own file beside it),
and listed by `list`; cleanup lists them once a fortnight old.

### Following and steering a watch from a program

D'thorga Companion's Memory page uses these: the owner chose (19 November 2026) to run memory profiling from there rather than
through agents. All five commands carry the manifest surface `memory-watch`, so a program finds them without naming the game.

- **watch-status** is light enough to read every few seconds (about 0.2 s): the state (`running`, `finishing`, `ended`, or
  `cut-off` when its watcher stopped without finishing), the latest figures, the timeline so far (up to 120 points), the marks and
  the 20 newest watches. While a watch runs, .NET's figures come from dotnet-counters' own file as far as it has written it; if
  the tool holds them back until it closes, they show only at the end (not yet seen on the owner's game).
- **watch-stop** writes a `stop` file into the running watch's folder. The watch looks for it every second, ends, stops
  dotnet-counters (whose file is read up to where it was cut) and writes its report as usual. Ctrl+C in its console still works.
- **watch-mark** adds an `owner-mark` event to the watch's database, now or `--at` a moment up to a minute either side of the
  watch. It exists because two reloads asked for during watches never reached the log: **the report now says what happened
  before any figure** (the saves the log shows loaded, or that none was; the marks; the errors), and says so in bold when a mark
  naming a load or reload is not followed by a save loading within 3 minutes. The jumps table names marks beside the log's events.
- **Not built:** carrying a watch across a game restart, or starting one when the game starts (owner to decide, on the
  Companion's Decisions page).

### Looking inside

`look`, `look-kind`, `look-why` and `look-serve` read a Windows snapshot of the game with the kit's heap reader instead of
dotnet-gcdump: every object with no limit on how many, any object's values, and why something is still in memory, without forcing a
collection. See [the heap reader](heap-reader.md).

**`look-check` (1.120.0) runs a repository's live checks** from one snapshot: every check with `"source": "live"` in the check
file (default `config/checks.json`) becomes one values request, all answered before the snapshot is let go, then judged and
reported as `rimworld-save checks` reports a save's. How checks are written, and what a live check's `select` and paths take:
[checks](checks.md). **Ask before every run on someone's game**, as for every snapshot. **`--freeze`** (1.132.0) reads the game
frozen instead of from a snapshot, when Windows has no room to copy it (error 1450): the game stands still for the whole read, 120 s
at most, and is always let go; see [the heap reader](heap-reader.md#read-this-first).

## Effects

### What a recording is

`record` finds the running `RimWorld` process (`--pid` when there are two) and runs, side by side for `--seconds`:

| Tool | What it records |
| --- | --- |
| `dotnet-trace collect --format Speedscope` | Every managed thread's call stack about once a millisecond, then converted to speedscope's JSON |
| `dotnet-counters collect --format json` | The runtime's counters once a second: time paused for garbage collection, collections by generation, memory allocated, JIT compiling, lock waits, processor and memory use |

The converted trace is indexed into SQLite (`index.sqlite`) with the owners of every module worked out against the mod list as
it is then, and the counters' averages and worst seconds. The raw `trace.nettrace` stays beside it for PerfView or Visual Studio, packed as `trace.nettrace.zst` (`unpack` gives it back);
the speedscope file is deleted unless `--keep-speedscope` is given, because it is large. Beside the index, `summary.json` (1.152.0) keeps what a list or another page needs without opening
it: the figures, the findings, each mod's share of ticking and its package ID, and from 1.153.0 (its format 2, so older
summaries are made again) the busiest 100 methods with their shares, our mods' versions, the settings prints and the errors
logged. It is written whenever the report is made, and
`list` makes it for any recording that has none, whose index is newer, or that another kit made (1.156.0); `list --json` gives every recording's summary under
`data.recordings`. Each recording, and each watch when it ends, is a fact on the
game's timeline (`perf-recorded`, `memory-watched`; [history](history.md)). Recordings live in the kit's cache
(`rimworld-perf/<date>-<time>-<label>/`), outside every repository; `cleanup` lists them once they are a fortnight old, saying they
cannot be made again.

## Limits

- Sampling sees about one stack per millisecond per thread in principle; **on the owner's game a sample came every 1.5 ms**
  (median of 38,676 on the main thread, 18 November 2026), once 43 ms apart. Totals over many seconds are reliable to a few
  percent; a method that ran for less than a couple of milliseconds in all can be missed or over-counted by chance.
- **Each sample stops the runtime** (the trace held 38,698 suspensions in its 60 s), and a thread stops where the runtime may stop
  it, so samples land on such places and code with many of them, such as a lock's spin, can look hotter than it is. A lock's real
  waits are measured as events from 1.151.0, not sampled.
- The trace counts no calls and no ticks, so it cannot give ticks per second by itself: those come from D'thorga Framework's
  meter, when it runs.
- Overloads of one method are counted together (the report drops argument lists).
- The phase patterns were read from the game's code. In the first recording of the game (RimWorld 1.7.5011, 349 mods, 17 November
  2026) they matched 99.2% of the main thread; the rest sat in the program's entry point. A second recording (18 November 2026)
  matched only 66.7% until Harmony 3's names were read, then all but 2% once the alerts column, sound and the engine's frame
  drawing were named: the game's loop methods had Harmony patches that day and not the day before. The loading patterns saw
  little time there and are the least checked.
