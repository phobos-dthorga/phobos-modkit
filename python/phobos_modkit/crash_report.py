"""Read .NET's crash report: the JSON its dump writer (createdump) leaves beside a dump, naming every thread's methods.

When a .NET program's crash handler asks for one, createdump writes `DUMP.crashreport.json` next to `DUMP`. It lists each thread
with its frames, managed ones with their method and assembly, native ones with their module (and a function name for the runtime's
own), and marks the thread that crashed. A small dump cannot name a compiled method; this report already has, so it is the best
account of a crash a small dump comes with. A program may pack both into a zip (RimWorld 1.7's crash handler does).

The field names follow what createdump writes (`payload.threads[].stack_frames[]`, `crashed`, `method_name`, `filename`,
`native_module`, `unmanaged_name`, `managed_exception_type`); its values are strings, "true"/"false" and "0x..." numbers included.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path

SUFFIX = ".crashreport.json"
# Frames that mean a thread is waiting rather than working: the runtime's waits, and .NET's own waiting types (its thread pool's
# I/O pollers wait for completions). Only frames inside the program's own code are looked at, so its methods never count.
WAIT_WORDS = ("Wait", "Sleep", "Semaphore", "Monitor", "BlockingCollection", "Poll")
# Managed frames that belong to .NET itself rather than to the program or its plugins.
LIBRARY_PREFIXES = ("System.", "Microsoft.", "Internal.", "ILStubClass.")


class CrashReportError(Exception):
    """The file is not a crash report this can read."""


@dataclass(frozen=True)
class Frame:
    name: str       # a managed method with its arguments, a runtime function, or "" when the report names none
    module: str     # the assembly or native module's file name, or ""
    managed: bool


@dataclass
class ThreadStack:
    thread_id: str
    crashed: bool
    frames: list = field(default_factory=list)     # innermost first
    exception: tuple | None = None                  # (type, message) of the last .NET exception the thread holds

    @property
    def label(self):
        """The thread as the report gives it (hexadecimal), with the decimal number Windows' dump uses."""
        number = _number(self.thread_id)
        return f"{self.thread_id} ({number})" if number is not None and self.thread_id.lower().startswith("0x") else self.thread_id

    @property
    def managed(self):
        return [f for f in self.frames if f.managed]

    @property
    def waiting(self):
        """True when the thread waits: a wait comes before (inside) its first frame of the program's own code."""
        for frame in self.frames:
            if frame.managed and not frame.name.startswith(LIBRARY_PREFIXES):
                return False
            if frame.name and any(word in frame.name for word in WAIT_WORDS):
                return True
        return False


@dataclass
class CrashReport:
    source: str
    process: str
    version: str
    exception_code: int | None
    threads: list = field(default_factory=list)

    @property
    def crashed(self):
        return next((t for t in self.threads if t.crashed), None)

    def working(self):
        """Threads other than the crashed one that were running managed code, not waiting, in the report's order."""
        return [t for t in self.threads if not t.crashed and t.managed and not t.waiting]

    def waiting_count(self):
        return sum(1 for t in self.threads if not t.crashed and t.managed and t.waiting)

    def native_only_count(self):
        return sum(1 for t in self.threads if not t.crashed and not t.managed)

    def exceptions(self):
        """[(thread, type, message)] for every thread holding a .NET exception."""
        return [(t, *t.exception) for t in self.threads if t.exception]


def _flag(value):
    return value is True or str(value).lower() == "true"


def _number(value):
    try:
        return int(str(value), 0)
    except (TypeError, ValueError):
        return None


def _frame(raw):
    managed = _flag(raw.get("is_managed"))
    name = raw.get("method_name") if managed else raw.get("unmanaged_name")
    module = raw.get("filename") if managed else raw.get("native_module")
    return Frame(str(name or ""), Path(str(module or "").replace("\\", "/")).name, managed)


def parse(text, source=""):
    """A CrashReport from the report's text."""
    try:
        data = json.loads(text)
        payload = data["payload"]
        threads = payload["threads"]
    except (ValueError, KeyError, TypeError) as failed:
        raise CrashReportError(f"{source or 'The text'} is not a .NET crash report ({failed.__class__.__name__}).") from failed
    stacks = []
    for raw in threads:
        exception = None
        if raw.get("managed_exception_type"):
            exception = (str(raw["managed_exception_type"]), str(raw.get("managed_exception_message") or ""))
        stacks.append(ThreadStack(str(raw.get("native_thread_id", "?")), _flag(raw.get("crashed")),
                                  [_frame(f) for f in raw.get("stack_frames") or []], exception))
    parameters = data.get("parameters") or {}
    return CrashReport(source, str(payload.get("process_name") or ""),
                       str((payload.get("configuration") or {}).get("version") or "").strip(),
                       _number(parameters.get("ExceptionCode")), stacks)


def read(path):
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as failed:
        raise CrashReportError(f"Cannot read {path}: {failed.strerror or failed}.") from failed
    return parse(text, str(path))


def beside(dump):
    """The crash report createdump wrote beside a dump, or None."""
    candidate = Path(str(dump) + SUFFIX)
    return candidate if candidate.is_file() else None


def runs(frames):
    """The frames as rows, innermost first: each named frame on its own, unnamed native frames gathered by module.

    [(name, module, count)]: count is 1 for a named frame, and the number of frames for a gathered run.
    """
    rows = []
    for frame in frames:
        if not frame.name and rows and not rows[-1][0] and rows[-1][1] == frame.module:
            rows[-1] = (rows[-1][0], rows[-1][1], rows[-1][2] + 1)
        else:
            rows.append((frame.name, frame.module, 1))
    return rows
