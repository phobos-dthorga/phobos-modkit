""".NET's crash report (createdump's DUMP.crashreport.json) read on its own, beside a dump, and from a crash archive (1.203.0).

The reports here are made up, in the shape createdump writes: string values, "true"/"false" flags and "0x..." numbers.
"""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import crash_report as cr
from phobos_modkit.crashdump import HEAP_CORRUPTION
from phobos_modkit.crashdump_cli import EXIT_FAILED, EXIT_OK, main
from phobos_modkit.games.rimworld import paths
from test_crashdump import looping, minidump


def managed(name, module="Game.dll"):
    return {"is_managed": "true", "method_name": name, "filename": f"C:\\game\\{module}", "native_address": "0x7ff000001000"}


def native(module, name=None):
    frame = {"is_managed": "false", "native_module": module, "native_address": "0x7ff000002000"}
    if name:
        frame["unmanaged_name"] = name
    return frame


def thread(thread_id, frames, crashed=False, **extra):
    return {"is_managed": "true", "crashed": "true" if crashed else "false", "native_thread_id": thread_id, "ctx": {},
            "stack_frames": frames, **extra}


def report_text(code=HEAP_CORRUPTION, extra_threads=()):
    threads = [
        thread("0x1a", [native("ntdll.dll"), native("ntdll.dll"), native("ucrtbase.dll"),
                        managed("Engine.Memory.Free(IntPtr)", "Engine.dll"), managed("Game.Map.Redraw()"),
                        managed("Game.Program.Main(System.String[])")], crashed=True),
        thread("0x2b", [native("ntdll.dll"), native("coreclr.dll", "CLREventWaitHelper"),
                        managed("System.Threading.Monitor.Wait(System.Object)", "System.Private.CoreLib.dll"),
                        managed("SomeMod.Worker.Run()", "SomeMod.dll")]),
        thread("0x3c", [native("ntdll.dll"), native("nvdriver.dll")]),
        thread("0x4d", [native("coreclr.dll", "CLREventWaitHelper")], managed_exception_type="System.MissingMethodException",
               managed_exception_message="Method not found: 'Void Old.Api.Call()'."),
        *extra_threads,
    ]
    return json.dumps({"payload": {"protocol_version": "1.0.0", "configuration": {"architecture": "amd64", "version": "10.0.1 "},
                                   "process_name": "Game.dll", "threads": threads},
                       "parameters": {"ExceptionType": "0x30000000", "ExceptionCode": f"0x{code:x}"}})


class ParseTests(unittest.TestCase):
    def test_the_crashed_thread_its_frames_and_the_exception_code(self):
        crash = cr.parse(report_text(), "r.json")
        self.assertEqual((crash.process, crash.version, crash.exception_code), ("Game.dll", "10.0.1", HEAP_CORRUPTION))
        self.assertEqual(crash.crashed.thread_id, "0x1a")
        self.assertEqual(crash.crashed.label, "0x1a (26)")
        self.assertEqual(crash.crashed.managed[0], cr.Frame("Engine.Memory.Free(IntPtr)", "Engine.dll", True))

    def test_a_wait_inside_the_programs_code_means_waiting(self):
        crash = cr.parse(report_text())
        self.assertEqual(crash.waiting_count(), 1)
        self.assertEqual(crash.native_only_count(), 2)
        self.assertEqual(crash.working(), [])

    def test_a_thread_in_the_programs_own_code_is_working(self):
        busy = thread("0x5e", [native("ntdll.dll"), managed("SomeMod.Cache.Fill()", "SomeMod.dll"),
                               managed("System.Threading.Monitor.Wait(System.Object)", "System.Private.CoreLib.dll")])
        crash = cr.parse(report_text(extra_threads=[busy]))
        self.assertEqual([t.thread_id for t in crash.working()], ["0x5e"])

    def test_held_exceptions_are_listed(self):
        (held, kind, message), = cr.parse(report_text()).exceptions()
        self.assertEqual((held.thread_id, kind), ("0x4d", "System.MissingMethodException"))
        self.assertIn("Old.Api.Call", message)

    def test_unnamed_native_frames_are_gathered_by_module(self):
        rows = cr.runs(cr.parse(report_text()).crashed.frames)
        self.assertEqual(rows[:3], [("", "ntdll.dll", 2), ("", "ucrtbase.dll", 1), ("Engine.Memory.Free(IntPtr)", "Engine.dll", 1)])

    def test_not_a_report_is_an_error(self):
        with self.assertRaises(cr.CrashReportError):
            cr.parse("{\"something\": 1}")
        with self.assertRaises(cr.CrashReportError):
            cr.parse("not json")


class CommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.dumps = self.folder / "CrashDumps"
        self.crashes = self.folder / "Crashes"
        self.dumps.mkdir()
        self.crashes.mkdir()

    def run_it(self, *args):
        out = io.StringIO()
        code = main(list(args) + ["--no-redact", "--no-names"], environ={"PHOBOS_CRASH_DUMPS": str(self.dumps)}, out=out)
        return code, out.getvalue()

    def archive(self, name="2026-12-06_21-03-42.zip", members=None):
        path = self.crashes / name
        members = members if members is not None else {"crash.dmp": minidump(looping(), code=HEAP_CORRUPTION),
                                                         "crash.dmp.crashreport.json": report_text()}
        with zipfile.ZipFile(path, "w") as archive:
            for member, blob in members.items():
                archive.writestr(member, blob)
        return path

    def test_a_report_beside_the_dump_names_the_failing_thread(self):
        dump = self.dumps / "Game.exe.9.dmp"
        dump.write_bytes(minidump(looping(), code=HEAP_CORRUPTION))
        Path(str(dump) + cr.SUFFIX).write_text(report_text(), encoding="utf-8")
        code, text = self.run_it(str(dump))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("The failing thread, named by the crash report", text)
        self.assertIn("Engine.Memory.Free(IntPtr)", text)
        self.assertIn("(native code, 2 frames)", text)
        self.assertIn("every other thread running .NET code was waiting", text)
        self.assertIn("Heap corruption is found, not caused", text)
        self.assertIn("the crash report beside it did", text)
        self.assertNotIn("2> errors.txt", text)

    def test_a_dump_without_a_report_reads_as_before(self):
        dump = self.dumps / "Game.exe.9.dmp"
        dump.write_bytes(minidump(looping()))
        text = self.run_it(str(dump))[1]
        self.assertNotIn("named by the crash report", text)
        self.assertIn("2> errors.txt", text)

    def test_a_crash_archive_is_read_whole(self):
        code, text = self.run_it(str(self.archive()))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Read from the crash archive", text)
        self.assertIn("**Exception: heap corruption**", text)
        self.assertIn("Game.Map.Redraw()", text)

    def test_an_archive_with_only_a_report_still_names_the_thread(self):
        text = self.run_it(str(self.archive(members={"crash.dmp.crashreport.json": report_text()})))[1]
        self.assertIn("# Crash report", text)
        self.assertIn("on thread 0x1a (26)", text)

    def test_a_member_path_never_leaves_the_scratch_folder(self):
        outside = self.folder / "evil.dmp"
        self.run_it(str(self.archive(members={"../evil.dmp": minidump([])})))
        self.assertFalse(outside.exists())

    def test_an_archive_holding_neither_is_a_failure(self):
        self.assertEqual(self.run_it(str(self.archive(members={"notes.txt": b"hello"})))[0], EXIT_FAILED)

    def test_the_report_alone(self):
        path = self.folder / "crash.dmp.crashreport.json"
        path.write_text(report_text(), encoding="utf-8")
        code, text = self.run_it(str(path))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("no dump read, only .NET's crash report", text)
        self.assertIn("MissingMethodException", text)

    def test_windows_copy_of_the_same_crash_gives_way_to_the_archive(self):
        archive = self.archive()
        os.utime(archive, (1_800_000_000, 1_800_000_000))
        windows = self.dumps / "Game.exe.2.dmp"
        windows.write_bytes(minidump(looping()))
        os.utime(windows, (1_800_000_011, 1_800_000_011))
        text = self.run_it("--program", "Game", "--also", str(self.crashes))[1]
        self.assertIn("Read from the crash archive", text)

    def test_a_later_crash_without_a_report_is_still_the_newest(self):
        archive = self.archive()
        os.utime(archive, (1_800_000_000, 1_800_000_000))
        later = self.dumps / "Game.exe.3.dmp"
        later.write_bytes(minidump(looping()))
        os.utime(later, (1_800_003_600, 1_800_003_600))
        text = self.run_it("--program", "Game", "--also", str(self.crashes))[1]
        self.assertIn("Game.exe.3.dmp", text)

    def test_also_finds_the_newest_archive(self):
        older = self.dumps / "Game.exe.1.dmp"
        older.write_bytes(minidump(looping()))
        os.utime(older, (1_700_000_000, 1_700_000_000))
        self.archive()
        text = self.run_it("--program", "Game", "--also", str(self.crashes))[1]
        self.assertIn("Read from the crash archive", text)

    def test_the_list_counts_archives_as_the_programs(self):
        self.archive()
        code, text = self.run_it("--list", "--json", "--program", "Game", "--also", str(self.crashes))
        self.assertEqual(code, EXIT_OK)
        (entry,) = json.loads(text)["data"]["dumps"]
        self.assertEqual((entry["file"], entry["program"]), ("2026-12-06_21-03-42.zip", "Game"))

    def test_json_carries_the_report(self):
        data = json.loads(self.run_it(str(self.archive()), "--json")[1])["data"]["crash_report"]
        self.assertEqual(data["crashed"]["thread"], "0x1a")
        self.assertEqual((data["waiting"], data["working"]), (1, []))
        self.assertEqual(data["exceptions"][0]["type"], "System.MissingMethodException")

    def test_output_is_the_same_every_time(self):
        path = self.archive()
        self.assertEqual(self.run_it(str(path))[1], self.run_it(str(path))[1])


class RimWorldCrashesTests(unittest.TestCase):
    def test_the_crashes_folder_and_its_setting(self):
        self.assertEqual(paths.crashes_path().name, "Crashes")
        self.assertEqual(paths.crashes_path(environ={"RIMWORLD_CRASHES_PATH": "X:/c"}), Path("X:/c"))


if __name__ == "__main__":
    unittest.main()
