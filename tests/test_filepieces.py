"""1.314.0: what one file gave, kept until it changes, and one walk for many patterns (phobos-rimworld's slice sp-s3). What a tool says
from kept pieces is what it says with nothing kept. Every file here is made up."""
import contextlib
import dataclasses
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import connections, filepieces, install_checks, remembered
from phobos_modkit.code import cli as code_cli, guards
from phobos_modkit.connections import csharp


def write(path, text, tick=[0]):
    """A file whose time is always new, so two writes within one tick of the clock still differ."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    tick[0] += 1000                                            # NTFS keeps a time in steps of 100 ns
    os.utime(path, ns=(10**18 + tick[0], 10**18 + tick[0]))


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "repo"
        self.root.mkdir()
        self.environ = support.isolated_environ(folder.name)


class OneWalk(Folder):
    def test_it_finds_what_glob_finds_leaving_out_the_skipped_folders(self):
        for name in ("a.cs", "src/a.cs", "src/One/b.cs", "src/One/b.txt", "src/One.Part/c.cs", "src/One.Part/deep/d.cs", "src/obj/e.cs",
                     "src/One/obj/f.cs", "src/.hidden/g.cs", "src/[x]/h.cs", "mods/M/Languages/English/Keyed/k.xml",
                     "mods/M/1.7/Languages/French/Keyed/k.xml", "mods/M/Languages/English/k.xml", "config/one.json"):
            write(self.root / name, "x")
        (self.root / "src" / "folder.cs").mkdir()
        patterns = ["src/**/*.cs", "src/One/**/*.cs", "src/One.*/**/*.cs", "src/*/*.cs", "**/*.cs", "*.cs", "config/one.json",
                    "config/none.json", "mods/**/Languages/*/Keyed/*.xml", "src/One/b.*", "nowhere/**/*.cs", "src/**", "src/?ne/b.cs"]
        found = filepieces.matching(self.root, patterns, {"obj"})
        for pattern in patterns:
            with self.subTest(pattern=pattern):
                expected = sorted({p.relative_to(self.root).as_posix() for p in self.root.glob(pattern) if p.is_file()})
                self.assertEqual(found[pattern], [n for n in expected if "obj" not in n.split("/")[:-1]])

    def test_a_skipped_folder_is_never_entered(self):
        write(self.root / "src" / "obj" / "deep" / "a.cs", "x")
        write(self.root / "src" / "b.cs", "x")
        entered, walk = [], os.walk

        def watched(top):
            for folder in walk(top):
                entered.append(Path(folder[0]).name)
                yield folder
        with mock.patch.object(filepieces.os, "walk", watched):
            filepieces.matching(self.root, ["src/**/*.cs", "src/obj/**/*.cs"], {"obj"})
        self.assertEqual(entered, ["src"])


class Kept(Folder):
    def files(self):
        return [(p.name, p) for p in sorted(self.root.glob("*.txt"))]

    def read(self, way=1, also=None, environ=None):
        self.asked = []

        def work(files):
            self.asked += [name for name, _ in files]
            return {name: path.read_text(encoding="utf-8") for name, path in files}
        return filepieces.Pieces("test", self.root, way, environ or self.environ).read(self.files(), work, also)

    def test_only_a_changed_or_new_file_is_read_and_a_gone_one_goes(self):
        for name in "abc":
            write(self.root / f"{name}.txt", name)
        self.assertEqual(self.read(), {"a.txt": "a", "b.txt": "b", "c.txt": "c"})
        self.read()
        self.assertEqual(self.asked, [])
        write(self.root / "b.txt", "B")
        write(self.root / "d.txt", "d")
        (self.root / "a.txt").unlink()
        self.assertEqual(self.read(), {"b.txt": "B", "c.txt": "c", "d.txt": "d"})
        self.assertEqual(self.asked, ["b.txt", "d.txt"])
        write(self.root / "a.txt", "a")
        os.utime(self.root / "a.txt", ns=(10**18 + 1000, 10**18 + 1000))
        self.read()
        self.assertEqual(self.asked, ["a.txt"])

    def test_another_way_or_other_words_reads_again_and_two_ways_stand_side_by_side(self):
        write(self.root / "a.txt", "a")
        for way in (1, 2):
            self.read(way)
            self.assertEqual(self.asked, ["a.txt"])
        for way in (1, 2):
            self.read(way)
            self.assertEqual(self.asked, [])
        self.read(1, lambda name: "words")
        self.assertEqual(self.asked, ["a.txt"])

    def test_fresh_reads_everything_and_a_broken_store_is_only_slower(self):
        write(self.root / "a.txt", "a")
        self.read()
        self.read(environ={**self.environ, filepieces.FRESH: "1"})
        self.assertEqual(self.asked, ["a.txt"])
        filepieces.Pieces("test", self.root, 1, self.environ).path.write_bytes(b"not a database")
        self.assertEqual(self.read(), {"a.txt": "a"})
        self.assertEqual(self.asked, ["a.txt"])
        self.read()
        self.assertEqual(self.asked, [])


class Guards(Folder):
    CONFIG = {"guards": [
        {"id": "one", "rule": "r", "use": "u", "pattern": r"Copy\(", "files": ["src/**/*.cs"],
         "except": [{"path": "src/Shared.cs", "why": "the place itself"}]},
        {"id": "two", "rule": "r", "use": "u", "pattern": "\"Key", "strings": True, "files": ["src/Mod/**/*.cs", "src/Mod/A.cs"]}]}

    def same(self):
        """The kept answer, held to the one with nothing kept; the files read for it."""
        _, found = guards.load(self.root)
        read, matched = [], guards._matched

        def watched(files, wanted):
            read.extend(name for name, _ in files)
            return matched(files, wanted)
        with mock.patch.object(guards, "_matched", watched):
            kept = guards.check(self.root, found, filepieces.Pieces(guards.PIECES, self.root, guards.WAY, self.environ))
        self.assertEqual(dataclasses.asdict(kept), dataclasses.asdict(guards.check(self.root, found)))
        return read

    def test_a_file_changed_added_moved_or_removed_gives_the_same_findings(self):
        config = self.root / "config" / "code-guards.json"
        write(config, json.dumps(self.CONFIG))
        write(self.root / "src" / "Shared.cs", "class S { void Copy() { } }")
        write(self.root / "src" / "Mod" / "A.cs", "class A { // Copy(\n string k = \"Key\"; }")
        self.assertEqual(self.same(), ["src/Mod/A.cs", "src/Shared.cs"])
        self.assertEqual(self.same(), [])
        write(self.root / "src" / "Mod" / "A.cs", "class A {\n void X() { Copy(); } }")
        self.assertEqual(self.same(), ["src/Mod/A.cs"])
        write(self.root / "src" / "Mod" / "B.cs", "class B { void X() { Copy(); Copy(); } }")
        self.assertEqual(self.same(), ["src/Mod/B.cs"])
        (self.root / "src" / "Mod" / "B.cs").rename(self.root / "src" / "B.cs")
        self.assertEqual(self.same(), ["src/B.cs"])
        (self.root / "src" / "Shared.cs").unlink()                # its exception is stale now
        self.assertEqual(self.same(), [])
        changed = json.loads(json.dumps(self.CONFIG))
        changed["guards"][0]["except"].append({"path": "src/B.cs", "why": "on purpose"})
        write(config, json.dumps(changed))
        self.assertEqual(self.same(), [])                         # exceptions are judged afresh
        changed["guards"][1]["pattern"] = "class"
        write(config, json.dumps(changed))
        self.assertEqual(self.same(), ["src/Mod/A.cs"])           # only the files that guard reads
        changed["guards"].reverse()
        write(config, json.dumps(changed))
        self.same()

    def test_the_command_says_the_same_with_fresh(self):
        write(self.root / "config" / "code-guards.json", json.dumps(self.CONFIG))
        write(self.root / "src" / "Mod" / "A.cs", "class A { void X() { Copy(); } }")
        said = []
        for more in ([], [], ["--fresh"]):
            out = io.StringIO()
            with mock.patch.dict(os.environ, self.environ), contextlib.redirect_stdout(out):
                self.assertEqual(code_cli.main(["guards", "--root", str(self.root), *more]), code_cli.EXIT_FAILED)
            said.append(out.getvalue())
        self.assertEqual(said[0], said[1])
        self.assertEqual(said[0], said[2])


class Graph(Folder):
    def graph(self, fresh=False):
        environ = {**self.environ, filepieces.FRESH: "1"} if fresh else self.environ
        found = connections.read_graph(self.root, environ)
        return [dataclasses.asdict(n) for n in found.nodes.values()], [dataclasses.asdict(e) for e in found.edges], found.readers

    def same(self):
        read, scanned = [], csharp._scanned

        def watched(files):
            read.extend(name for name, _ in files)
            return scanned(files)
        with mock.patch.object(csharp, "_scanned", watched):
            kept = self.graph()
        self.assertEqual(kept, self.graph(fresh=True))
        return read

    def test_the_graph_from_kept_files_is_the_graph_read_whole(self):
        write(self.root / "src" / "A.cs", "namespace N { class A { void Go() { Stop(); } } }")
        write(self.root / "src" / "B.cs", "namespace N { class B { void Stop() { } } }")
        self.assertEqual(self.same(), ["src/A.cs", "src/B.cs"])
        self.assertEqual(self.same(), [])
        # B's method takes another name: what A calls moves, though A itself is not read again.
        write(self.root / "src" / "B.cs", "namespace N { class B { void Halt() { } } }")
        self.assertEqual(self.same(), ["src/B.cs"])
        (self.root / "src" / "A.cs").rename(self.root / "src" / "C.cs")
        self.assertEqual(self.same(), ["src/C.cs"])
        (self.root / "src" / "B.cs").unlink()
        self.assertEqual(self.same(), [])

    def test_an_assembly_is_asked_about_again_only_when_it_changed(self):
        dlls = [self.root / "One.dll", self.root / "Two.dll"]
        for dll in dlls:
            write(dll, dll.name)
        asked = []

        def run(tool, command, paths):
            asked.append((command, [p.name for p in paths]))
            return [{"assembly": p.stem, "said": p.read_text(encoding="utf-8")} for p in paths]
        with mock.patch.object(csharp, "_run", run):
            whole = csharp._read_assemblies(self.root, "tool", dlls, self.environ)
            self.assertEqual(csharp._read_assemblies(self.root, "tool", dlls, self.environ), whole)
            write(dlls[1], "changed")
            calls, _, _ = csharp._read_assemblies(self.root, "tool", dlls, self.environ)
        self.assertEqual([c["said"] for c in calls], ["One.dll", "changed"])
        self.assertEqual(asked, [("calls", ["One.dll", "Two.dll"]), ("patches", ["One.dll", "Two.dll"]), ("calls", ["Two.dll"]),
                                 ("patches", ["Two.dll"])])


class SettingsInputs(Folder):
    def test_the_command_runs_again_only_for_the_files_it_reads(self):
        write(self.root / "src" / "One" / "Settings.cs", "a")
        write(self.root / "src" / "One" / "obj" / "Made.cs", "a")
        write(self.root / "docs" / "Record.md", "a")
        config = {"settingsChanges": ["x", "{commit}"], "settingsInputs": ["src/**/*.cs"]}
        answers, calls = remembered.Answers("installs", self.root, self.environ), []

        class Result:
            returncode, stdout, stderr = 0, "[]", ""

        def ask():
            state = install_checks.settings_state(self.root, config)
            install_checks.remembered_settings_changes(self.root, config, "abc", state, answers, lambda *a, **k: calls.append(1) or Result())
            return len(calls)
        self.assertEqual((ask(), ask()), (1, 1))
        write(self.root / "docs" / "Record.md", "b")
        write(self.root / "src" / "One" / "obj" / "Made.cs", "b")
        self.assertEqual(ask(), 1)
        write(self.root / "src" / "One" / "Settings.cs", "b")
        self.assertEqual(ask(), 2)
        write(self.root / "src" / "Two" / "New.cs", "b")
        self.assertEqual(ask(), 3)
        (self.root / "src" / "Two" / "New.cs").unlink()
        self.assertEqual(ask(), 4)


if __name__ == "__main__":
    unittest.main()
