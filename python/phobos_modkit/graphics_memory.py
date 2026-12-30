"""The graphics memory a program holds, read from outside through Windows' own counter, while the program runs (1.362.0).

Windows counts, for every program, the bytes it holds on each graphics card: the counter set "GPU Process Memory", the one Task
Manager's "Dedicated GPU memory" column shows. `Counter` reads two of its counters through PDH, Windows' performance data library
(Microsoft, https://learn.microsoft.com/windows/win32/perfctrs/using-the-pdh-functions-to-consume-counter-data):

- **dedicated**: what the program holds in the card's own memory;
- **shared**: what the card uses of the computer's memory for it, where a driver moves things when its own is full.

Nothing is attached to the program, nothing is written to it, and nothing runs in it. `Watch` starts a program, reads the counter
every half second until it closes, and says what the reading itself cost. Only Windows has this counter; anywhere else `Counter`
says so in words. Nothing here names a game.
"""
from __future__ import annotations

from datetime import datetime, timezone
import re
from statistics import median
import subprocess
import sys
import threading
import time

EVERY = 0.5                      # seconds between two readings
KINDS = {"dedicated": r"\GPU Process Memory(*)\Dedicated Usage", "shared": r"\GPU Process Memory(*)\Shared Usage"}
INSTANCE = re.compile(r"^pid_(\d+)_")
PDH_FMT_LARGE = 0x400
PDH_MORE_DATA = 0x800007D2
VALID = (0, 1)                   # a value's own status: valid, or valid and new


class GraphicsMemoryError(RuntimeError):
    """Why the counter cannot be read here, in words."""


class Counter:
    """Windows' per-program graphics memory counters, opened once and read many times."""

    def __init__(self):
        if sys.platform != "win32":
            raise GraphicsMemoryError("graphics memory is read from a counter only Windows has")
        import ctypes
        from ctypes import wintypes

        class Value(ctypes.Structure):
            _fields_ = [("status", wintypes.DWORD), ("large", ctypes.c_longlong)]

        class Item(ctypes.Structure):
            _fields_ = [("name", wintypes.LPWSTR), ("value", Value)]

        self._ctypes, self._dword, self._item = ctypes, wintypes.DWORD, Item
        handle, size = ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)
        self._pdh = pdh = ctypes.WinDLL("pdh.dll")
        for name, takes in (("PdhOpenQueryW", [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(handle)]),
                            ("PdhAddEnglishCounterW", [handle, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(handle)]),
                            ("PdhCollectQueryData", [handle]), ("PdhCloseQuery", [handle]),
                            ("PdhGetFormattedCounterArrayW", [handle, wintypes.DWORD, size, size, ctypes.c_void_p])):
            call = getattr(pdh, name)
            call.argtypes, call.restype = takes, wintypes.DWORD
        self._query = handle()
        self._check(pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)), "the counters could not be opened")
        self._counters = {}
        for kind, path in KINDS.items():
            found = handle()
            try:
                self._check(pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(found)), f"Windows has no counter {path}")
            except GraphicsMemoryError:
                self.close()
                raise
            self._counters[kind] = found

    @staticmethod
    def _check(status, words):
        if status:
            raise GraphicsMemoryError(f"{words} (PDH status 0x{status:08X})")

    def _array(self, counter):
        ctypes, size, count = self._ctypes, self._dword(0), self._dword(0)
        status, buffer = PDH_MORE_DATA, None
        for _ in range(4):       # a program that starts between the two calls makes the list longer
            status = self._pdh.PdhGetFormattedCounterArrayW(counter, PDH_FMT_LARGE, ctypes.byref(size), ctypes.byref(count), buffer)
            if status != PDH_MORE_DATA:
                break
            buffer = ctypes.create_string_buffer(size.value)
        if status or buffer is None:
            return {}
        items, found = ctypes.cast(buffer, ctypes.POINTER(self._item)), {}
        for index in range(count.value):
            named = INSTANCE.match(items[index].name or "")
            if named and items[index].value.status in VALID:      # one program has an instance for each card
                pid = int(named.group(1))
                found[pid] = found.get(pid, 0) + items[index].value.large
        return found

    def read(self, pid):
        """{dedicated, shared} in bytes for one program now, or None while Windows counts nothing for it."""
        if self._pdh.PdhCollectQueryData(self._query):
            return None
        found = {kind: self._array(counter).get(pid) for kind, counter in self._counters.items()}
        return None if found["dedicated"] is None else {kind: value or 0 for kind, value in found.items()}

    def close(self):
        if self._query:
            self._pdh.PdhCloseQuery(self._query)
            self._query = None


class Watch:
    """Runs a program as subprocess.run does, reading its graphics memory until it closes. `samples` is [(when, dedicated, shared)],
    when in seconds since 1970; `why_not` says why there are none; `readings` and `cost` what the reading took of this process."""

    def __init__(self, counter=Counter, every=EVERY, start=subprocess.Popen):
        self._counter, self._every, self._start = counter, every, start
        self.samples, self.why_not, self.readings, self.cost = [], "", 0, 0.0

    def _read_until(self, pid, closed):
        try:
            counter = self._counter()
        except (GraphicsMemoryError, OSError) as refused:
            self.why_not = str(refused)
            return
        try:
            while True:          # one reading at the least, however soon the program closes
                began = time.perf_counter()
                found = counter.read(pid)
                self.cost += time.perf_counter() - began
                self.readings += 1
                if found is not None:
                    self.samples.append((time.time(), found["dedicated"], found["shared"]))
                if closed.wait(self._every):
                    break
        finally:
            counter.close()
        if not self.samples:
            self.why_not = "Windows counted no graphics memory for the program while it ran"

    def run(self, command, timeout=None, check=False, **options):
        """subprocess.run's own call, so a caller may use either; the program is ended when the time runs out, as there."""
        program = self._start(command, **options)
        closed = threading.Event()
        reader = threading.Thread(target=self._read_until, args=(program.pid, closed), daemon=True)
        reader.start()
        try:
            code = program.wait(timeout=timeout)
        except BaseException:
            program.kill()
            program.wait()
            raise
        finally:
            closed.set()
            reader.join()
        if check and code:
            raise subprocess.CalledProcessError(code, command)
        return subprocess.CompletedProcess(command, code)

    def between(self, start, end):
        """The middle reading of a stretch ({dedicated, shared, readings}), times in seconds since 1970; None when none fell in it."""
        found = [s for s in self.samples if start <= s[0] <= end]
        if not found:
            return None
        return {"dedicated": round(median(s[1] for s in found)), "shared": round(median(s[2] for s in found)), "readings": len(found)}

    def lines(self):
        """Every reading as text, one a line: the time in UTC, dedicated and shared bytes, apart by tabs."""
        return "".join(f"{datetime.fromtimestamp(when, timezone.utc).isoformat(timespec='milliseconds')}\t{dedicated}\t{shared}\n"
                       for when, dedicated, shared in self.samples)
