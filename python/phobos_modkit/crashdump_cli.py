"""crash-dump: what a Windows crash dump says failed, and whether a call loop ran away.

    crash-dump                       the newest dump in Windows' CrashDumps folder
    crash-dump --program RimWorld    the newest dump of one program
    crash-dump FILE.dmp              one dump, with the .NET crash report beside it if there is one
    crash-dump FILE.zip              a program's crash archive: its dump and crash report (1.203.0)
    crash-dump --also FOLDER         look in a program's own crash folder too, for dumps and crash archives (1.203.0)
    crash-dump --list                every dump kept, newest first, without opening one (quick; 1.138.0)

Reads only the dump. Windows keeps these in %LOCALAPPDATA%\\CrashDumps when a program dies without being able to report it. A small
dump holds the failing thread's stack but not the memory that would name a compiled method, and the report says what it could not tell.
A .NET crash handler may leave createdump's crash report beside the dump (DUMP.crashreport.json), or pack both in a zip: that report
names every thread's methods already, and crash-dump reads it first (1.203.0).
A dump with the full memory of a .NET program is also read by Microsoft's dotnet-dump (installed into the kit's build folder on first
use), which names the methods the stack's return addresses fall in; --no-names skips that. windows-dumps asks Windows for such dumps.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import sys

from contextlib import contextmanager
import shutil
import tempfile
import zipfile

from . import crash_report as cr
from . import dotnet_diagnostics as dd
from .crashdump import EXCEPTION_NAMES, HEAP_CORRUPTION, STACK_OVERFLOW, DumpError, name_addresses, read_dump
from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
UNNAMED_CODE = "(compiled at run time)"


def _parser():
    p = argparse.ArgumentParser(prog="crash-dump", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    p.add_argument("dump", nargs="?", help="the .dmp file, a .zip crash archive holding one, or a .crashreport.json "
                                           "(default: the newest in the crash dumps folder)")
    p.add_argument("--program", help="with no file named, only this program's dumps, by the start of the file name")
    p.add_argument("--folder", help="the crash dumps folder (else PHOBOS_CRASH_DUMPS, else %%LOCALAPPDATA%%\\CrashDumps)")
    p.add_argument("--also", action="append", default=[], metavar="FOLDER",
                   help="a program's own crash folder to look in too, for .dmp files and .zip crash archives; everything in it "
                        "counts as --program's (repeatable)")
    p.add_argument("--no-names", action="store_true", help="do not ask dotnet-dump to name methods, even in a full dump")
    p.add_argument("--list", action="store_true", help="list the dumps kept, newest first, without opening any")
    p.add_argument("--top", type=int, default=15, help="rows per table (default 15)")
    p.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    p.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _folder(args, environ):
    if args.folder:
        return Path(args.folder)
    if environ.get("PHOBOS_CRASH_DUMPS"):
        return Path(environ["PHOBOS_CRASH_DUMPS"])
    if environ.get("LOCALAPPDATA"):
        return Path(environ["LOCALAPPDATA"]) / "CrashDumps"
    raise DumpError("No crash dumps folder: name a file, or use --folder.")


NAMES_CAVEAT = ("These are the words on the stack that point into code the runtime compiled, named by dotnet-dump: most are "
                "return addresses, so a chain of calls, but a stale value left on the stack can appear among them. Words that "
                "name no method are left out.")


def _assembly(file):
    return Path(file.replace("\\", "/")).name if file else "-"


def _named_rows(addresses, names, top):
    rows = [[names[a][0], _assembly(names[a][1])] for a, _ in addresses if names.get(a, ("", ""))[0]]
    return rows[:top], len(rows)


def _names_section(report, summary, names, top):
    blocks = [NAMES_CAVEAT]
    loop = summary.loop
    if loop:
        blocks.append(Table(["The loop's return addresses", "Method", "Assembly"],
                            [[offset, names.get(value, ("(not named)", ""))[0], _assembly(names.get(value, ("", ""))[1])]
                             for offset, value in loop.return_addresses]))
    outer_title = "Beyond the loop, outermost first: how it got there" if loop else "The stack, outermost first"
    rows, total = _named_rows(summary.outer_addresses, names, top)
    if rows:
        blocks.append(Table([outer_title, "Assembly"], rows, total=total))
    if loop:
        rows, total = _named_rows(summary.inner_addresses, names, top)
        if rows:
            blocks.append(Table(["Inside the first level, innermost first: where the stack ran out", "Assembly"], rows, total=total))
    report.section("The methods, named from the dump's memory", *blocks)


def addresses_to_name(summary):
    """The loop's return addresses, then the stack's outer and inner code words, each once."""
    wanted = [value for _, value in summary.loop.return_addresses] if summary.loop else []
    for address, _ in summary.outer_addresses + summary.inner_addresses:
        if address not in wanted:
            wanted.append(address)
    return wanted


def _frame_rows(frames, top):
    rows = []
    for name, module, count in cr.runs(frames):
        if name:
            rows.append([name, module or "-"])
        else:
            rows.append([f"(native code, {count} frame{'s' if count > 1 else ''})", module or "-"])
    return rows[:top], len(rows)


def _crash_report_section(report, crash, top):
    """The crash report's account: the crashed thread's frames, which other threads were working, and held .NET exceptions."""
    blocks = [f"From .NET's crash report ({Path(crash.source).name or 'crash report'}), process {crash.process or 'unnamed'}"
              f"{', runtime ' + crash.version if crash.version else ''}: methods named by the runtime when it crashed."]
    crashed = crash.crashed
    if crashed:
        rows, total = _frame_rows(crashed.frames, top)
        blocks.append(Table([f"Thread {crashed.label}, innermost first", "Module"], rows, total=total))
    else:
        blocks.append("The report marks no thread as the one that crashed.")
    report.section("The failing thread, named by the crash report", *blocks)
    working = crash.working()
    summary = (f"{crash.waiting_count()} other thread(s) running .NET code were waiting, and {crash.native_only_count()} ran only "
               "native code (drivers, audio, overlays and the like).")
    if working:
        rows = [[t.label, " < ".join(f.name.split("(", 1)[0] for f in t.managed[:4])] for t in working]
        report.section("Other threads at work", summary,
                       Table(["Thread", "Its innermost .NET methods"], rows[:top], total=len(rows)))
    else:
        report.section("Other threads at work",
                       f"**None: every other thread running .NET code was waiting**, so no other thread was caught in the act. {summary}")
    held = crash.exceptions()
    if held:
        report.section(".NET exceptions the threads held",
                       "The last .NET exception each thread held when the report was written. A thread that is not the failing one "
                       "may have caught and handled it long before.",
                       Table(["Thread", "Exception", "Message"],
                             [[t.label, kind, message] for t, kind, message in held[:top]], total=len(held),
                             widths={2: 240}))


def _code_text(code):
    return f"0x{code:08X}" if code is not None else "none"


def build_report(summary, top, names=None, notes=(), crash=None):
    if summary is None:
        return _report_only(crash, top, notes)
    report = Report("Crash dump")
    when = datetime.fromtimestamp(summary.timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    code = _code_text(summary.exception_code)
    report.lines.append(f"{summary.path}, written {when}, {summary.size:,} bytes.")
    report.lines.append(f"**Exception: {summary.exception_name}** ({code}) on thread {summary.thread_id if summary.thread_id is not None else 'unknown'}.")
    if not summary.thread_named:
        report.lines.append("The dump names no failing thread, so this reads its first thread. .NET's own dump writer puts the failing "
                            "thread first (seen once, 18 November 2026); Windows names it.")
    for note in notes:
        report.lines.append(note)
    report.lines.append(f"{summary.stack_bytes:,} bytes of its stack, {summary.module_count} modules, {'full memory' if summary.full_memory else 'a small dump, without the full memory'}.")
    if crash:
        _crash_report_section(report, crash, top)
    loop = summary.loop
    if loop:
        report.section("A call loop ran away", Bullets([
            f"**One level of {loop.spacing_words * 8} bytes repeats {loop.repeats:,} times.**",
            f"Each level holds {len(loop.return_addresses)} return address(es), so about that many calls take part.",
            "**Every level holds the same objects**, so nothing changed between calls and it could never stop on its own."
            if loop.same_arguments else f"{loop.values_changing} of the {loop.values_compared} values each level holds change between levels, so it was walking through something.",
        ]), Table(["Offset in the level", "Return address"], [[offset, f"0x{value:X}"] for offset, value in loop.return_addresses]))
    elif summary.exception_code == STACK_OVERFLOW:
        report.section("No single call loop", "The stack overflowed without one repeating pattern: a very deep chain of different calls, or a loop too long to see.")
    if names:
        _names_section(report, summary, names, top)
    report.section("Where the stack's return addresses point",
                   Table(["Module", "Addresses"], [[name or UNNAMED_CODE, count] for name, count in summary.code_modules[:top]],
                         total=len(summary.code_modules)))
    limits = _exception_limits(summary.exception_code)
    named_by_report = bool(crash and crash.crashed and crash.crashed.managed)
    if named_by_report:
        limits.append("The dump alone could not name the methods; the crash report beside it did, as the runtime saw them.")
    elif not summary.full_memory and summary.runtime:
        limits.append("A small dump of a .NET program cannot name the methods: their names live in memory it left out. The addresses above only prove the shape.")
        limits.append("**To get the names next time, ask Windows for full dumps of the program** (windows-dumps), or run it with its "
                      "error output sent to a file (`program.exe 2> errors.txt`): .NET writes the repeating methods there on a stack overflow.")
    limits.append("Addresses are good only for this run: compare the shape between crashes, never the numbers.")
    report.section("What this cannot say", Bullets(limits))
    return report


def _exception_limits(code):
    if code == HEAP_CORRUPTION:
        return ["**Heap corruption is found, not caused, where it is reported.** Windows checks the heap when memory is freed or "
                "taken, so the failing thread found damage that earlier code, on any thread, may have done. Several crashes with "
                "the same stack point at what was being freed; different stacks point at a writer elsewhere."]
    return []


def _report_only(crash, top, notes):
    report = Report("Crash report")
    code = crash.exception_code
    name = EXCEPTION_NAMES.get(code, "unknown") if code is not None else "none recorded"
    report.lines.append(f"{crash.source}: no dump read, only .NET's crash report.")
    thread = crash.crashed.label if crash.crashed else "unknown"
    report.lines.append(f"**Exception: {name}** ({_code_text(code)}) on thread {thread}.")
    report.lines.extend(notes)
    _crash_report_section(report, crash, top)
    limits = _exception_limits(code) + ["The crash report names methods but holds no memory: it cannot show values, objects or a call loop's arguments."]
    report.section("What this cannot say", Bullets(limits))
    return report


def _names(path, summary, environ, run):
    """({address: (method, file)}, notes) from dotnet-dump, for a full dump of a .NET program; empty when it cannot."""
    wanted = addresses_to_name(summary)
    if not (summary.full_memory and summary.runtime and wanted):
        return {}, []
    try:
        found, installed = dd.ensure([dd.DUMP], environ, run)
        names = name_addresses(path, wanted, found[dd.DUMP], run)
    except dd.DiagnosticsError as failed:
        return {}, [f"dotnet-dump could not name the methods: {failed}"]
    notes = [f"Installed dotnet-dump {dd.TOOLS_VERSION} into {dd.tools_folder(environ)} first."] if installed else []
    named = sum(1 for method, _ in names.values() if method)
    notes.append(f"dotnet-dump named {named} of the {len(wanted)} code addresses on the stack.")
    return names, notes


def program_of(name):
    """The program a dump's file name names: Windows writes PROGRAM.exe.PID.dmp, or PROGRAM.exe(N).PID.dmp for a second."""
    head = name.split(".exe", 1)[0] if ".exe" in name.lower() else name.split(".", 1)[0]
    return head.split("(", 1)[0] or name


def candidates(folder, program=None, also=()):
    """[(path, program)] of every dump in the dumps folder (one program's when named) and every dump and crash archive in the
    --also folders, which count as the program's own."""
    found = []
    if folder is not None and Path(folder).is_dir():
        for path in Path(folder).glob("*.dmp"):
            if not program or path.name.lower().startswith(program.lower()):
                found.append((path, program_of(path.name)))
    for extra in also:
        if Path(extra).is_dir():
            for pattern in ("*.dmp", "*.zip"):
                found += [(path, program or program_of(path.name)) for path in Path(extra).glob(pattern)]
    return found


def _stat(path):
    try:
        return path.stat()
    except OSError:
        return None


# A program's own crash handler and Windows may each write a copy of one crash, seconds apart (RimWorld 1.7's zip came 11 s before
# Windows' dump, 6 Dec 2026): within this time of the newest, a copy with a crash report is taken as the same crash, and preferred.
SAME_CRASH_NS = 120 * 10**9


def _has_report(path):
    return path.suffix.lower() == ".zip" or cr.beside(path) is not None


def newest(folder, program=None, also=()):
    """The newest crash among the candidates, preferring a copy with a crash report written moments before; None if none."""
    stamped = [(stat.st_mtime_ns, path.name, path) for path, _ in candidates(folder, program, also) if (stat := _stat(path))]
    if not stamped:
        return None
    best = max(stamped)
    if not _has_report(best[2]):
        close = [s for s in stamped if best[0] - s[0] <= SAME_CRASH_NS and _has_report(s[2])]
        if close:
            return max(close)[2]
    return best[2]


def listed(folder, program=None, top=None, also=()):
    """[{file, program, time, size}] of the dumps (and crash archives) found, newest first; never opened."""
    found = []
    for path, owner in candidates(folder, program, also):
        stat = _stat(path)
        if stat is None:
            continue
        found.append({"file": path.name, "program": owner,
                      "time": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(timespec="seconds"),
                      "size": stat.st_size})
    found.sort(key=lambda d: (d["time"], d["file"]), reverse=True)
    return found[:top] if top else found


@contextmanager
def opened(path):
    """(dump or None, crash report or None) for a .dmp, a .zip crash archive or a .crashreport.json.

    A zip's dump is copied out to a temporary folder, under its own file name only, and removed afterwards."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        yield None, cr.read(path)
        return
    if path.suffix.lower() != ".zip":
        report = cr.beside(path)
        yield path, cr.read(report) if report else None
        return
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as failed:
        raise DumpError(f"{path} is not a zip this can read: {failed}.") from failed
    with archive, tempfile.TemporaryDirectory(prefix="crash-dump-") as scratch:
        names = sorted(n for n in archive.namelist() if not n.endswith("/"))
        dumps = [n for n in names if n.lower().endswith(".dmp")]
        reports = [n for n in names if n.lower().endswith(cr.SUFFIX)]
        if not dumps and not reports:
            raise DumpError(f"{path} holds no .dmp and no {cr.SUFFIX}.")
        crash = cr.parse(archive.read(reports[0]).decode("utf-8", "replace"), f"{path}!{reports[0]}") if reports else None
        dump = None
        if dumps:
            dump = Path(scratch) / Path(dumps[0].replace("\\", "/")).name
            with archive.open(dumps[0]) as source, open(dump, "wb") as target:
                shutil.copyfileobj(source, target, 1 << 20)
        yield dump, crash


def _crash_data(crash):
    if crash is None:
        return None
    crashed = crash.crashed
    return {"source": crash.source, "process": crash.process, "version": crash.version, "exception_code": crash.exception_code,
            "crashed": {"thread": crashed.thread_id, "frames": [{"name": f.name, "module": f.module, "managed": f.managed}
                                                                for f in crashed.frames]} if crashed else None,
            "working": [{"thread": t.thread_id, "frames": [f.name for f in t.managed]} for t in crash.working()],
            "waiting": crash.waiting_count(), "native_only": crash.native_only_count(),
            "exceptions": [{"thread": t.thread_id, "type": kind, "message": message} for t, kind, message in crash.exceptions()]}


def main(argv=None, environ=None, out=None, run=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    if args.list:
        try:
            folder = _folder(args, environ)
        except DumpError as failed:
            print(redact(str(failed)), file=sys.stderr)
            return EXIT_FAILED
        dumps = listed(folder, args.program, args.top, args.also)
        report = Report(f"Crash dumps: {len(dumps)} kept" if dumps else "Crash dumps: none kept")
        if dumps:
            report.section("Newest first", Table(["When", "Program", "File", "Bytes"],
                                                 [[d["time"], d["program"], d["file"], str(d["size"])] for d in dumps]))
        data = {"folder": str(folder), "dumps": dumps}
        out.write((envelope_text("crash-dump", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        return EXIT_OK
    try:
        if args.dump:
            path = Path(args.dump)
        else:
            try:
                folder = _folder(args, environ)
            except DumpError:
                if not args.also:
                    raise
                folder = None
            path = newest(folder, args.program, args.also)
        if path is None:
            raise DumpError("No crash dumps found.")
        with opened(path) as (dump, crash):
            summary = read_dump(dump) if dump else None
            names, notes = ({}, []) if args.no_names or summary is None else _names(dump, summary, environ, run or dd.subprocess.run)
            if dump is not None and dump != path:
                notes = [f"Read from the crash archive {path}."] + notes
                summary.path = path
            report = build_report(summary, args.top, names, notes, crash)
    except (DumpError, cr.CrashReportError) as failed:
        print(redact(str(failed)), file=sys.stderr)
        return EXIT_FAILED
    data = {"crash_report": _crash_data(crash)} if crash else None
    out.write((envelope_text("crash-dump", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS, "question": "Why did this program crash?", "scope": "machine"}
