# crash-dump: what a Windows crash dump says

When a program dies too suddenly to log anything, Windows may leave a minidump (`.dmp`) in `%LOCALAPPDATA%\CrashDumps`. This reads
one without a debugger or symbols; `windows-dumps` asks Windows to keep full dumps of one program. **When .NET's crash report lies
beside the dump, or in a program's crash zip with it, crash-dump reads that first**: it already names every thread's methods (1.203.0).

## Examples

```text
python -m phobos_modkit crash-dump                     the newest dump
python -m phobos_modkit crash-dump --program RimWorld  the newest dump of one program
python -m phobos_modkit crash-dump FILE.dmp            one dump, with the crash report beside it if there is one
python -m phobos_modkit crash-dump FILE.zip            a program's crash archive: its dump and crash report
python -m phobos_modkit crash-dump FILE.crashreport.json   the crash report alone
python -m phobos_modkit crash-dump --program RimWorld --also FOLDER   the newest of RimWorld's dumps and of the crash zips in FOLDER
python -m phobos_modkit crash-dump --list              every dump kept, newest first, by program, without opening one
python -m phobos_modkit windows-dumps --program RimWorld          what Windows does now, and the lines that change it
python -m phobos_modkit windows-dumps --program RimWorld --apply  full dumps of that program only (administrator window)
python -m phobos_modkit windows-dumps --program RimWorld --off    back to Windows' default for it
```

## Reports and options

### `crash-dump`

<!-- generated: options crash-dump -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: reads only.

| Option | What it does | Default |
| --- | --- | --- |
| `DUMP` | (optional) the .dmp file, a .zip crash archive holding one, or a .crashreport.json (default: the newest in the crash dumps folder) |  |
| `--program VALUE` | with no file named, only this program's dumps, by the start of the file name |  |
| `--folder VALUE` | the crash dumps folder (else PHOBOS_CRASH_DUMPS, else %LOCALAPPDATA%\CrashDumps) |  |
| `--also FOLDER` | a program's own crash folder to look in too, for .dmp files and .zip crash archives; everything in it counts as `--program`'s (repeatable) |  |
| `--no-names` | do not ask dotnet-dump to name methods, even in a full dump |  |
| `--list` | list the dumps kept, newest first, without opening any |  |
| `--top N` | rows per table (default 15) | `15` |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

### `windows-dumps`

<!-- generated: options windows-dumps -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: reads only. `--apply` and `--off` write the one registry key for the program named; they need an administrator window.

| Option | What it does | Default |
| --- | --- | --- |
| `--program VALUE` | the program's file name, with or without .exe (RimWorld). Required. |  |
| `--count N` | how many full dumps Windows keeps (default 2) | `2` |
| `--folder VALUE` | where they go (default Windows' own, %LOCALAPPDATA%\CrashDumps) |  |
| `--apply` | ask Windows for full dumps of this program (administrator window) |  |
| `--off` | remove this program's own setting (administrator window) |  |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
- Only one of `--apply`, `--off` at a time.
<!-- end generated -->

## Outputs

### What crash-dump reports

- The exception, by name and code, and the thread it happened on.
- **A call loop that ran away.** On a stack overflow the failing thread's stack is always in the dump, so a loop shows as the same return addresses at a steady spacing. It says how many times one level repeats and how many calls make up a level.
- **Whether every level holds the same objects.** The same objects mean nothing changed between calls, so the loop could never stop by itself. Objects that change mean it was walking through something, such as a chain or a tree. Saved stack pointers are left out of this comparison, since they change at every level in any loop.
- Which modules the stack's return addresses fall in.

### Full dumps: the methods by name

When the dump holds the program's full memory and the program is .NET, crash-dump asks Microsoft's `dotnet-dump` (installed into
the kit's build folder on first use, which needs the .NET SDK) which method each code address on the failing stack falls in:

- **the loop's return addresses**, for a stack overflow;
- **beyond the loop, outermost first**: the calls that led into it;
- **inside the first level**: where the stack ran out.

Only addresses in code the runtime compiled are asked about, since a game's and its mods' methods all run there. They are
words on the stack that point into code: most are return addresses, but a stale value can appear among them. `--no-names`
skips this. On a small test program's stack overflow (18 November 2026) it named `Recurse` repeating and `Main` beyond it, the same
as .NET's own error output, in about 3 seconds.

- **dotnet-dump stops at the first lookup that fails**, so the addresses are asked in order and, after a failure, the rest are
  asked again without the one that failed.
- **The stack walker itself cannot read an overflowed thread** (`clrstack` printed no frames for it), which is why the addresses
  come from the stack's memory, as for a small dump.
- **A dump .NET writes itself** (createdump, from `DOTNET_DbgEnableMiniDump`) names no failing thread and keeps the stack only in
  the full memory list; crash-dump reads the first thread, where that writer put the failing one.

### .NET's crash report (1.203.0)

A .NET program's crash handler can ask the runtime's dump writer, createdump, for a crash report as well as a dump: a JSON file
named `DUMP.crashreport.json`, beside `DUMP`. It lists every thread with its frames, **managed ones with their method and
assembly already named**, native ones with their module, marks the thread that crashed, and keeps the last .NET exception each
thread held. A small dump cannot name a compiled method; this report has, so crash-dump reads it whenever it is there:

- **beside a dump** (`FILE.dmp.crashreport.json`);
- **inside a zip** a program packs a crash into (RimWorld 1.7 writes one per crash to its `Crashes` folder, holding `crash.dmp`,
  its crash report, the log and a system summary). The dump is copied out to a temporary folder under its own file name and
  removed afterwards; nothing else in the zip is read;
- **on its own**, named as the file, when the dump is gone.

It adds three sections:

- **The failing thread, named by the crash report**, innermost first, with native frames the report does not name gathered by
  module (`(native code, 5 frames)`).
- **Other threads at work**: threads running .NET code that were not waiting. A thread counts as waiting when a wait (the
  runtime's waits, .NET's `Monitor`, `SemaphoreSlim`, `BlockingCollection`, thread pool pollers) lies inside its first frame of the
  program's own code. "None" means no other thread was caught in the act, which matters for a crash a race might explain.
- **.NET exceptions the threads held**: the last one each thread held, which it may have caught and handled long before.

**Heap corruption** (0xC0000374) also gets a warning: Windows finds it when memory is freed or taken, so the failing thread found
the damage, and earlier code on any thread may have done it. `data.crash_report` in `--json` holds the same: the crashed thread's
frames, the working threads, the counts of waiting and native-only threads, and the exceptions.

`--also FOLDER` (repeatable) adds a program's own crash folder to the search for the newest crash, and to `--list`: its `.dmp`
files and `.zip` archives all count as `--program`'s, since a crash zip's name is only a date. **When Windows also dumps the same
crash**, seconds after the program's own handler, the copy with a crash report wins: one written up to two minutes before the
newest counts as the same crash (1.203.1). phobos-rimworld's
`scripts/crash-dump.py` passes RimWorld's `Crashes` folder (`games.rimworld.paths.crashes_path`, setting `rimworldCrashesPath`).

The field names follow what createdump wrote in December 2026 (`payload.threads[].stack_frames[]`, `crashed`, `method_name`,
`filename`, `native_module`, `unmanaged_name`, `managed_exception_type`), with string values throughout.

### The list (1.138.0)

`--list` names every `.dmp` in the folder, newest first, with its program (from Windows' `PROGRAM.exe.PID.dmp` name), its time
in UTC and its size, opening none of them (about 0.1 s): D'thorga Companion's Home reads it to say a program crashed since you
last looked. `data` holds `folder` and `dumps` [{file, program, time, size}]; `--program` keeps one program's, `--top` the newest N.

## Effects

### `crash-dump`

The dump can be read while the owner of the program is doing something else: nothing is written, and no code from the dump is run.

### `windows-dumps`

Windows Error Reporting writes a dump when a program crashes if the key `HKLM\SOFTWARE\Microsoft\Windows\Windows Error
Reporting\LocalDumps` exists; a key under it named after one program sets that program alone ([Microsoft, "Collecting User-Mode
Dumps"](https://learn.microsoft.com/windows/win32/wer/collecting-user-mode-dumps)). `--apply` sets `DumpType` 2 (full) and
`DumpCount` (default 2; Windows deletes the oldest), and `DumpFolder` only when `--folder` is given. **A full dump is as large as
the memory the program used when it crashed**, so the report gives the free space. Writing to that key needs an administrator
window: without one it changes nothing and prints the PowerShell lines instead.

## Limits

The report repeats these.

- **A small dump of a .NET program cannot name the methods.** Their names live in memory the dump left out, and `dotnet-dump` needs that memory too. The addresses prove the shape of the failure, not who caused it. **A crash report beside it names them** (1.203.0).
- The crash report names methods but holds no memory: no values, no objects, no call loop's arguments.
- **To get the names of a stack overflow, run the program again with its error output sent to a file** (`program.exe 2> errors.txt`): .NET writes the repeating methods there when a stack overflows.
- Addresses are good only for one run. Compare the shape between crashes, never the numbers.
- The format facts follow Microsoft's published minidump structures. It reads 64-bit Windows dumps, and treats addresses from `0x7FF000000000` to `0x7FFF00000000` as code, which is where 64-bit Windows places images and nearby compiled code.
- A loop counts as one at 50 repeats or more, with at least 90% of them at one spacing. A loop shorter than that is reported as no single loop.
