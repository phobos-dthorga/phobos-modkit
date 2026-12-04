"""savings: the pieces of work of some mods' own code, on recordings made up here as (stack, kind, ms), and a small git repository."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401 - the import path
from phobos_modkit import sampling, savings
from phobos_modkit.games.rimworld import perf, perf_cli

TICK = "Assembly-CSharp!Verse.TickManager.DoSingleTick()"
DRAW = "Assembly-CSharp!Verse.Map.MapUpdate()"
LOCK = "System.Private.CoreLib.il!System.Threading.Monitor.Enter_Slowpath(object)"
SEALED = "Assembly-CSharp!Verse.GenTypes.IsSealedWithCache(class System.Type)"
COMP = "Assembly-CSharp!Verse.ThingWithComps.GetComp()"
NET = "ExampleRadio!Example.Radio.Net.Tick()"
EACH = "ExampleRadio!Example.Radio.Net.Each()"
END = "ExampleRadio!Example.Radio.End..ctor(int32)"
SEEN = "ExampleRadio!Example.Radio.Seen.Wants(string)"
OTHER = "OtherMod!Other.Patch.Postfix()"
MODS = {"exampleradio": "Example Radio", "othermod": "Other Mod"}


def recording(folder, stacks, meta=None):
    """An index of one main thread that was in each stack (root first) for its ms, one after another."""
    frames, events, at = ["CPU_TIME"], [], 0.0
    for stack, ms in stacks:
        ids = []
        for name in stack:
            if name not in frames:
                frames.append(name)
            ids.append(frames.index(name))
        ids.append(0)
        events += [{"type": "O", "frame": i, "at": at} for i in ids]
        at += ms
        events += [{"type": "C", "frame": i, "at": at} for i in reversed(ids)]
    data = {"shared": {"frames": [{"name": n} for n in frames]},
            "profiles": [{"type": "evented", "name": "Thread (100)", "unit": "milliseconds", "startValue": 0, "endValue": at,
                          "events": events}]}
    trace = Path(folder) / "made-up.speedscope.json"
    trace.write_text(json.dumps(data), encoding="utf-8")
    index = Path(folder) / perf_cli.INDEX_NAME
    sampling.index_speedscope(trace, index, {"game_name": "RimWorld", "recorded_at": "2026-12-04 19:00:00", **(meta or {})})
    sampling.write_owners(index, perf.classify(sampling.modules(index), set(), MODS))
    return sampling.Recording(index)


STACKS = [([TICK, NET, EACH], 28), ([TICK, NET, EACH, END, COMP, SEALED, LOCK], 30), ([TICK, NET, EACH, END], 2),
          ([TICK, NET, SEEN, LOCK], 6), ([TICK, OTHER, SEEN, LOCK], 2), ([DRAW, SEEN, LOCK], 4), ([TICK, OTHER], 10), ([TICK], 12)]


class NameTests(unittest.TestCase):
    def test_names_as_the_source_has_them(self):
        for given, wanted in {
            "A.B.Type.Method": "A.B.Type.Method",
            "A.Type..ctor": "A.Type.Type",
            "A.Type..cctor": "A.Type.Type",
            "A.Type.get_Value": "A.Type.Value",
            "A.Type+Nested.Run": "A.Type.Nested.Run",
            "A.Type+<>c.<ToStation>b__16_0": "A.Type.ToStation",
            "A.Type+<>c__DisplayClass3_0.<Best>g__Hop|0": "A.Type.Best",
            "A.Type.<Best>g__Hop|2_0": "A.Type.Best",
            "A.Type+<Gizmos>d__36.MoveNext": "A.Type.Gizmos",
            "A.Type+<>c.<.cctor>b__0_1": "A.Type.Type",
            "A.Cache`2[System.ValueTuple`2[System.UInt16,System.Int32],System.Double].TryGet": "A.Cache.TryGet",
            "Verse.ThingOwner`1[System.__Canon].System.Collections.Generic.ICollection<T>.CopyTo": "Verse.ThingOwner.CopyTo",
        }.items():
            self.assertEqual(wanted, savings.source_name(given), given)


class FindTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.rec = recording(self.tmp, STACKS)
        self.samples = self.rec.thread_samples(self.rec.main_thread())
        phases, ticking = perf.phases()
        self.ticking = {n for n, _, _ in self.rec.in_phase(self.samples, phases, ticking)}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def find(self, pattern="Example*"):
        return savings.find(self.rec, self.samples, self.ticking, savings.ours_matcher(pattern))

    def test_a_method_and_its_callers_are_one_cost_and_a_shared_one_is_its_own(self):
        costs, _ = self.find()
        self.assertEqual([("Example.Radio.Net.Tick", 60, 0), ("Example.Radio.Seen.Wants", 8, 4)],
                         [(c.method, round(c.ticking), round(c.other)) for c in costs])
        self.assertEqual([("Example.Radio.End.End", 32), ("Example.Radio.Net.Each", 28)],
                         [(m, round(ms)) for m, ms in costs[0].busiest])

    def test_the_costs_add_up_to_every_sample_with_the_mods_on_it(self):
        self.assertAlmostEqual(72, sum(c.total for c in self.find()[0]))
        self.assertAlmostEqual(82, sum(c.total for c in self.find("*")[0]))

    def test_what_each_waits_on(self):
        costs, waited = self.find()
        self.assertEqual({"its own work": 30, "ThingWithComps.GetComp (a lock in GenTypes.IsSealedWithCache)": 30},
                         {k: round(v) for k, v in costs[0].waits.items()})
        self.assertEqual({"a lock of its own": 12}, {k: round(v) for k, v in costs[1].waits.items()})
        owner, ms, by, lock = waited["Verse.GenTypes.IsSealedWithCache"]
        self.assertEqual(("RimWorld", 30, ["Example.Radio.End.End"], 30), (owner.name, round(ms), list(by), round(lock)))

    def test_methods_that_call_each_other_round_in_a_ring_end_as_one(self):
        whole = {"A": 10.0, "B": 10.0}
        self.assertEqual({"A": "A", "B": "A"}, savings._fold(whole, {"A": {"B": 10.0}, "B": {"A": 10.0}}, 10.0))


class SourcesTests(unittest.TestCase):
    """A repository whose mod went from 1.0.0 (recorded) to 1.1.0, with one method changed since."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / "repo"
        (self.root / "src").mkdir(parents=True)
        (self.root / "config").mkdir()
        (self.root / "About").mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("1.0.0", "1")
        self.commit("first")
        self.write("1.1.0", "2")
        self.commit("second")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *arguments):
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "core.fsmonitor=false",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=none", "-C", str(self.root), *arguments], check=True,
                       capture_output=True)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def write(self, version, figure):
        (self.root / "About" / "About.xml").write_text(
            f"<ModMetaData><name>Example Radio</name><modVersion>{version}</modVersion></ModMetaData>", encoding="utf-8")
        (self.root / "src" / "Net.cs").write_text(
            "namespace Example.Radio;\n\npublic class Net\n{\n    public void Tick()\n    {\n        Each();\n    }\n\n"
            f"    public int Each()\n    {{\n        return {figure};\n    }}\n}}\n", encoding="utf-8", newline="\n")
        (self.root / "config" / "performance-notes.json").write_text(json.dumps({"notes": [
            {"method": "Seen.Wants", "note": "Only with the testing setting on."}]}), encoding="utf-8")

    def sources(self):
        return savings.Sources([self.root], self.tmp / "cache")

    def test_a_method_is_found_and_what_changed_since_its_version_is_said(self):
        sources = self.sources()
        each, tick = sources.place("Example.Radio.Net.Each"), sources.place("Example.Radio.Net.Tick")
        self.assertEqual(("src/Net.cs", 10, 0), (each.path, each.start, each.others))
        self.assertRegex(sources.changed(each, "Example Radio", "1.0.0"), r"^changed since \(1, last [0-9a-f]+\)$")
        self.assertEqual("no", sources.changed(tick, "Example Radio", "1.0.0"))
        self.assertEqual("no", sources.changed(each, "Example Radio", "1.1.0"))
        self.assertEqual("", sources.changed(each, "Example Radio", "0.9.0"))       # a version the repository never had
        self.assertEqual("", sources.changed(each, "Another Mod", "1.0.0"))
        self.assertIsNone(sources.place("Example.Radio.Net.Gone"))

    def test_an_edit_not_yet_committed_is_said(self):
        path = self.root / "src" / "Net.cs"
        path.write_text(path.read_text(encoding="utf-8") + "\n// more\n", encoding="utf-8", newline="\n")
        sources = self.sources()
        self.assertIn("not committed", sources.changed(sources.place("Example.Radio.Net.Tick"), "Example Radio", "1.0.0"))

    def test_notes(self):
        self.assertEqual("Only with the testing setting on.", self.sources().note(["Example.Radio.Seen.Wants"]))
        self.assertEqual("", self.sources().note(["Example.Radio.Net.Tick"]))
        (self.root / "config" / "performance-notes.json").write_text('{"notes": [{"method": ""}]}', encoding="utf-8")
        with self.assertRaises(savings.SavingsError):
            self.sources()

    def run_cli(self, *argv):
        cache = self.tmp / "cache"
        folder = cache / perf_cli.CACHE_FOLDER / "20261204-190000-made-up"
        if not folder.exists():
            folder.mkdir(parents=True)
            recording(folder, STACKS, {"mod_versions": json.dumps({"Example Radio": "1.0.0"})})
        out = io.StringIO()
        code = perf_cli.main(["savings", "--mods", "Example*", "--cache", str(cache), *argv],
                             environ={"LOCALAPPDATA": str(self.tmp / "local")}, out=out)
        return code, out.getvalue()

    def test_the_report(self):
        code, text = self.run_cli("--root", str(self.root))
        self.assertEqual(perf_cli.EXIT_OK, code, text)
        self.assertIn("| Net.Tick | - | 66.7% | 0.0% | End.End 53% (not found), Net.Each 47% (src/Net.cs:10) |", text)
        self.assertIn("Net.Each: changed since (1, last ", text)
        self.assertIn("| Seen.Wants | Only with the testing setting on. |", text)
        code, text = self.run_cli("--root", str(self.root), "--json")
        data = json.loads(text)["data"]
        self.assertEqual(["Example.Radio.Net.Tick", "Example.Radio.Seen.Wants"], [c["method"] for c in data["costs"]])
        self.assertEqual({"repository": "repo", "path": "src/Net.cs", "line": 5, "end": 8}, data["costs"][0]["code"])

    def test_without_a_repository_or_without_the_mods(self):
        code, text = self.run_cli()
        self.assertEqual(perf_cli.EXIT_OK, code, text)
        self.assertIn("no code is looked up", text)
        self.assertEqual(perf_cli.EXIT_FAILED, self.run_cli("--mods", "Nobody*")[0])


if __name__ == "__main__":
    unittest.main()
