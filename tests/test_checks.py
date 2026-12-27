"""Checks (1.119.0): the game-free engine, RimWorld's save checks on the hand-written fixture save, and live checks over a
stand-in heap reader (1.120.0; test_heap_reader runs them on a real snapshot).

Save tests need the compiled xml-index program and skip when it is not built, as test_rimworld_save's do.
"""
import base64
import io
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import tempfile
import unittest

from support import FIXTURES
from phobos_modkit import checks
from phobos_modkit import checks_live
from phobos_modkit import native
from phobos_modkit.games.rimworld import save as saves
from phobos_modkit.games.rimworld import grids, save_checks
from phobos_modkit.games.rimworld.save_cli import EXIT_OK, EXIT_USAGE, main
from phobos_modkit.report import render_markdown

FIXTURE = FIXTURES / "rimworld" / "Example.rws"
HAVE_INDEXER = native.tool_path("xml-index").is_file()
needs_indexer = unittest.skipUnless(HAVE_INDEXER, "xml-index is not built (cargo build --release)")
ONLY_INDEXER = {"PHOBOS_XML_INDEX": str(native.tool_path("xml-index"))}


def rule(**fields):
    entry = {"id": "a", "title": "A rule", "source": "save", "select": {"def": "Human"}, "read": {"x": "x"}, "fault": "x > 1"}
    entry.update(fields)
    return checks.parse_check(entry, "test")


class Values(unittest.TestCase):
    def test_numbers_flags_and_text(self):
        self.assertEqual(checks.value_of("75"), 75)
        self.assertEqual(checks.value_of("0.993"), 0.993)
        self.assertEqual(checks.value_of("-2"), -2)
        self.assertEqual(checks.value_of("True"), True)
        self.assertEqual(checks.value_of("Steel"), "Steel")
        self.assertEqual(checks.value_of(["1", "x", None]), [1, "x", None])
        self.assertTrue(checks.FUNCTIONS["isnan"](checks.value_of("NaN")))
        self.assertTrue(checks.FUNCTIONS["isnan"](checks.value_of(["1", "-Infinity"])))
        self.assertFalse(checks.FUNCTIONS["isnan"](checks.value_of(["1", "2"])))


class Expressions(unittest.TestCase):
    def test_what_the_language_does(self):
        e = checks.Expression("sum(stacks) > 300 and count(orders) < 6")
        self.assertTrue(e({"stacks": [75] * 13, "orders": ["a"] * 5}))
        self.assertFalse(e({"stacks": [75, 2], "orders": []}))
        self.assertEqual(checks.Expression("max(a) - min(a)")({"a": [3, 9, 4]}), 6)
        self.assertEqual(checks.Expression("unique(a)")({"a": ["Steel", "Steel", "Cloth"]}), ["Steel", "Cloth"])
        self.assertEqual(checks.Expression("x / y")({"x": 1, "y": 0}), None)
        self.assertTrue(checks.Expression("contains(k, 'Steel')")({"k": ["Cloth", "Steel"]}))
        self.assertEqual(checks.Expression("'big' if x > 2 else 'small'")({"x": 3}), "big")

    def test_a_missing_value_never_makes_a_fault_by_comparing(self):
        self.assertFalse(checks.Expression("x > 1")({"x": None}))
        self.assertFalse(checks.Expression("x < 1")({}))
        self.assertTrue(checks.Expression("x == None")({}))
        self.assertFalse(checks.Expression("x > 1")({"x": "text"}))

    def test_anything_that_could_run_code_is_refused(self):
        for text in ("__import__('os')", "x.real", "open('f')", "[a for a in b]", "lambda: 1", "x[0]", "f(**k)", "sum(x, start=1)"):
            with self.assertRaises(checks.CheckError, msg=text):
                checks.Expression(text, "test")

    def test_a_bad_expression_says_where(self):
        with self.assertRaises(checks.CheckError) as raised:
            checks.Expression("x >", "checks.json, check 3")
        self.assertIn("checks.json, check 3", str(raised.exception))


class Parsing(unittest.TestCase):
    def test_a_rule_names_only_what_it_reads(self):
        with self.assertRaises(checks.CheckError) as raised:
            rule(fault="y > 1")
        self.assertIn("names y", str(raised.exception))
        self.assertEqual(rule(fault="id == 'x' or label == 'y'").fault.names, ["id", "label"])

    def test_required_fields_and_choices(self):
        for broken, words in (({"source": "disk"}, "source"), ({"level": "bad"}, "level"), ({"fault": ""}, "fault"),
                              ({"kind": "numbers"}, "kind"), ({"read": {"sum": "x"}}, "cannot name"),
                              ({"read": {"x": 3}}, "read")):
            with self.assertRaises(checks.CheckError, msg=broken) as raised:
                rule(**broken)
            self.assertIn(words, str(raised.exception))
        self.assertEqual(checks.parse_check({"id": "n", "title": "N", "source": "save", "kind": "numbers"}, "t",
                                            ("numbers",)).kind, "numbers")

    def test_a_file_by_source_and_its_faults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "checks.json"
            path.write_text(json.dumps({"checks": [
                {"id": "a", "title": "A", "source": "save", "read": {"x": "x"}, "fault": "x"},
                {"id": "b", "title": "B", "source": "live", "read": {"x": "x"}, "fault": "x"}]}), encoding="utf-8")
            self.assertEqual([c.id for c in checks.load_checks(path, "live")], ["b"])
            self.assertEqual(len(checks.load_checks(path)), 2)
            # 1.132.0: a save check of the save adapter's own kind no longer refuses the file's live checks
            path.write_text(json.dumps({"checks": [
                {"id": "n", "title": "N", "source": "save", "kind": "numbers"},
                {"id": "b", "title": "B", "source": "live", "read": {"x": "x"}, "fault": "x"}]}), encoding="utf-8")
            self.assertEqual([c.id for c in checks.load_checks(path, "live")], ["b"])
            with self.assertRaises(checks.CheckError):
                checks.load_checks(path)
            path.write_text(json.dumps({"checks": [{"id": "a", "title": "A", "source": "save", "read": {"x": "x"}, "fault": "x"}] * 2}),
                            encoding="utf-8")
            with self.assertRaises(checks.CheckError):
                checks.load_checks(path)
            with self.assertRaises(checks.CheckError):
                checks.load_checks(Path(tmp) / "none.json")


class FindingTheFile(unittest.TestCase):
    """1.122.0: a program running the kit from its own folder finds a game's check files through the games list."""

    def test_named_then_here_then_the_games_lists_repositories(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            mine, other, empty = base / "phobos-rimworld", base / "phobos-kenshi", base / "elsewhere"
            for repo in (mine, other):
                (repo / "config").mkdir(parents=True)
                (repo / "config" / "checks.json").write_text('{"checks": []}', encoding="utf-8")
            empty.mkdir()
            games = base / "games.json"
            games.write_text(json.dumps({"games": [{"id": "rimworld", "repositories": [str(mine), str(empty)]},
                                                   {"id": "kenshi", "repositories": [str(other)]}]}), encoding="utf-8")
            environ = {"PHOBOS_COMPANION_GAMES": str(games)}
            self.assertEqual(checks.check_files("rimworld", "x.json", environ, empty), [Path("x.json")])
            self.assertEqual(checks.check_files("rimworld", None, environ, other), [other / "config" / "checks.json"])
            self.assertEqual(checks.check_files("rimworld", None, environ, empty), [mine / "config" / "checks.json"])
            with self.assertRaises(checks.CheckError):
                checks.check_files("factorio", None, environ, empty)
            found, names = checks.load_files([mine / "config" / "checks.json"])
            self.assertEqual((found, names), ([], ["phobos-rimworld/config/checks.json"]))


class Judging(unittest.TestCase):
    def test_findings_sentences_and_the_report(self):
        check = rule(read={"stacks": "s", "kinds": "k"}, fault="sum(stacks) > 300", level="look",
                     says="{sum(stacks)} laid out ({unique(kinds)})", row="513", why="The store keeps only what work needs.")
        rows = [checks.Row("HEMTT1", "HEMTT1, map 0", {"stacks": ["75"] * 13, "kinds": ["Steel"] * 13}),
                checks.Row("Truck2", "Truck2, map 0", {"stacks": ["20"], "kinds": ["Steel"]})]
        result = checks.judge(check, rows)
        self.assertEqual(result.read, 2)
        self.assertEqual([f.text for f in result.findings], ["975 laid out (Steel)"])
        text = render_markdown(checks.report("Save checks", [result, checks.Result(rule(id="b"), problem="no select")]))
        self.assertIn("Worth a look: A rule", text)
        self.assertIn("Test row 513.", text)
        self.assertIn("Could not run", text)
        data = checks.data([result])
        self.assertEqual((data["faults"], data["looks"], data["waiting"]), (0, 1, 1))

    def test_when_narrows_what_a_rule_applies_to(self):
        check = rule(read={"x": "x", "kind": "k"}, when="kind == 'Truck'", fault="x > 1")
        rows = [checks.Row("a", "a", {"x": "5", "kind": "Car"}), checks.Row("b", "b", {"x": "5", "kind": "Truck"})]
        self.assertEqual([f.row.id for f in checks.judge(check, rows).findings], ["b"])


class Series(unittest.TestCase):
    """A series saved as base64 16-bit values (1.130.0): D'thorga Framework's graph histories, read and taken apart."""

    @staticmethod
    def saved(*shares):
        import base64
        import struct
        return base64.b64encode(struct.pack(f"<{len(shares)}H", *(round(s * 0xFFFF) for s in shares))).decode()

    def test_a_series_decodes_over_its_range_oldest_first(self):
        found = checks.Expression("samples(h, -60, 80)")({"h": self.saved(0, 0.5, 1)})
        self.assertEqual([round(v, 2) for v in found], [-60.0, 10.0, 80.0])
        self.assertIsNone(checks.Expression("samples(h, 0, 1)")({"h": "not base64!"}))
        self.assertIsNone(checks.Expression("samples(h, 0, 1)")({"h": None}))
        self.assertIsNone(checks.Expression("samples(h, 'a', 1)")({"h": self.saved(1)}))

    def test_rates_steps_and_levels(self):
        values = {"h": self.saved(1, 0.9, 0.5, 0.45, 0.4)}
        e = lambda text: checks.Expression(text)(values)  # noqa: E731
        self.assertEqual(e("first(samples(h, 0, 1))"), 1.0)
        self.assertAlmostEqual(e("last(samples(h, 0, 1))"), 0.4, 4)
        self.assertAlmostEqual(e("at(samples(h, 0, 1), -2)"), 0.45, 4)
        self.assertIsNone(e("at(samples(h, 0, 1), 9)"))
        self.assertEqual(e("count(tail(samples(h, 0, 1), 2))"), 2)
        self.assertAlmostEqual(e("min(diffs(samples(h, 0, 1)))"), -0.4, 4)     # the largest single drop
        self.assertAlmostEqual(e("mean([1, 2, None, 3])"), 2)
        self.assertIsNone(e("mean([])"))
        self.assertEqual(e("tail([1, 2, 3], 0)"), [])


class FigureNotes(unittest.TestCase):
    """A rule's note (1.129.0): figures read from each thing it applies to, as seen-in-play notes for a test list."""

    NOTE = {"key": "check.example.skill", "mod": "Example Widgets", "figures": {"level": "level", "double": "level * 2"},
            "variant": "{kind}"}

    def test_built_in_names_are_known_and_cannot_be_read_over(self):
        self.assertIsNotNone(rule(fault="now != None and ofPlayer").fault)
        with self.assertRaises(checks.CheckError) as raised:
            rule(read={"now": "x"})
        self.assertIn("built-in", str(raised.exception))
        result = checks.judge(rule(fault="now == None"), [checks.Row("a", "a", {"x": "1"})])
        self.assertEqual(len(result.findings), 1)     # an adapter that cannot tell gives None

    def test_a_note_is_checked_when_read(self):
        check = rule(fault=None, read={"level": "l", "kind": "k"}, note=self.NOTE)
        self.assertIsNone(check.fault)
        self.assertEqual(sorted(check.note["figures"]), ["double", "level"])
        for broken, words in (({}, "needs \"fault\""),
                              ({"note": {"key": "k", "mod": "m"}}, "figures"),
                              ({"note": {"key": "k", "figures": {"a": "x"}}}, "mod"),
                              ({"note": dict(self.NOTE, colour="red")}, "not colour"),
                              ({"note": {"key": "k", "mod": "m", "figures": {"a": "nothing_read"}}}, "nothing_read"),
                              ({"note": {"key": "k.{gone}", "mod": "m", "figures": {"a": "x"}}}, "gone")):
            with self.assertRaises(checks.CheckError, msg=broken) as raised:
                rule(**dict({"fault": None}, **broken))
            self.assertIn(words, str(raised.exception))
        # 1.134.0: a live check may note figures too; they are kept in the kit's cache, since a snapshot is not
        live = rule(fault=None, source="live", select={"type": "T"}, read={"x": "X"},
                    note={"key": "k", "mod": "m", "figures": {"a": "x"}})
        self.assertEqual(live.source, "live")

    def test_a_fault_marks_the_figures_note_or_stands_against_its_row(self):
        """1.315.0: a test row's evidence says when the same rule found a fault on the thing."""
        rows = [checks.Row("T1", "one", {"level": 3}), checks.Row("T2", "two", {"level": 30})]
        rule = {"id": "high", "title": "High", "source": "save", "read": {"level": "x"}, "fault": "level > 20", "row": "9"}
        noting = checks.parse_check({**rule, "note": {"key": "k", "mod": "m", "figures": {"level": "level"}}}, "x")
        notes = checks.notes_of(checks.judge(noting, rows), "2026-11-26T00:00:00Z", "1.1.0")
        self.assertEqual([note.get("failed", False) for note in notes], [False, True])
        self.assertEqual(checks.findings_of(checks.judge(noting, rows), "t"), [])
        found = checks.findings_of(checks.judge(checks.parse_check(rule, "x"), rows), "2026-11-26T00:00:00Z")
        self.assertEqual([(n["on"], n["row"], n["failed"]) for n in found], [("T2", "9", True)])
        look = checks.parse_check({**rule, "level": "look"}, "x")
        self.assertEqual(checks.findings_of(checks.judge(look, rows), "t"), [])

    def test_a_live_checks_figures_are_kept_for_test_pass(self):
        """1.134.0: each noted figure becomes one seen-in-play line, with its mod's version and marked live."""
        check = rule(fault=None, source="live", select={"type": "T"}, read={"watts": "leadWatts"},
                     note={"key": "check.lead", "mod": "Example Widgets", "figures": {"watts": "watts"}})
        result = checks.judge(check, [checks.Row("0x10", "Truck1", {"watts": "300"}, "")])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "live-notes" / "game.jsonl"
            kept = checks_live.keep_notes([result], path, lambda mod: {"Example Widgets": "1.2.0"}.get(mod, ""),
                                          "2026-11-27T00:00:00+00:00")
            self.assertEqual(kept, 1)
            checks_live.keep_notes([result], path, lambda mod: "", "2026-11-27T01:00:00+00:00")
            lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(n["key"], n["version"], n["values"], n["live"]) for n in lines],
                         [("check.lead", "1.2.0", {"watts": 300}, True), ("check.lead", "0", {"watts": 300}, True)])

    def test_each_thing_it_applies_to_gives_a_note_with_its_figures(self):
        check = rule(fault="level > 9", read={"level": "l", "kind": "k"}, when="kind != 'Rock'", note=self.NOTE, row="12")
        rows = [checks.Row("Human200", "Human200, map 0", {"level": "8", "kind": "Shooting"}, "Human"),
                checks.Row("Human201", "Human201, map 0", {"level": "12", "kind": "Shooting"}, "Human"),
                checks.Row("Rock1", "Rock1", {"level": "1", "kind": "Rock"}, "Granite")]
        result = checks.judge(check, rows)
        self.assertEqual([n.row.id for n in result.noted], ["Human200", "Human201"])
        self.assertEqual([f.row.id for f in result.findings], ["Human201"])     # a fault is still a fault beside its note
        notes = checks.notes_of(result, "2026-11-26T00:00:00Z", "1.1.0", extra={"save": "PG1.rws"})
        self.assertEqual(notes[0], {"format": 1, "time": "2026-11-26T00:00:00Z", "key": "check.example.skill",
                                    "mod": "Example Widgets", "version": "1.1.0", "on": "Human200", "kind": "Human",
                                    "source": "check", "check": "a", "detail": "Human: level 8, double 16",
                                    "variant": "Shooting", "values": {"level": 8, "double": 16}, "save": "PG1.rws"})
        text = render_markdown(checks.report("Save checks", [result]))
        self.assertIn("1 checks noted the figures of 2 things", text)
        self.assertIn("Figures noted for the test list", text)
        data = checks.data([result])
        self.assertEqual((data["faults"], data["waiting"]), (1, 1))
        self.assertEqual(data["checks"][0]["noted"][1]["figures"], {"level": 12, "double": 24})

    def test_only_numbers_are_figures(self):
        check = rule(fault=None, read={"x": "x"}, note={"key": "k", "mod": "m", "figures": {"n": "x", "flag": "x == 'on'",
                                                                                          "none": "x / 0"}})
        noted = checks.judge(check, [checks.Row("a", "a", {"x": "on"})]).noted[0]
        self.assertEqual(noted.figures, {"flag": 1})
        self.assertEqual(noted.detail, "flag 1")


class Paths(unittest.TestCase):
    def test_wildcards_within_and_across_steps(self):
        rows = [("a/li[0]/stackCount", "75"), ("a/li[1]/stackCount", "2"), ("a/li[1]/x/stackCount", "9"), ("b", "1")]
        found = save_checks.read_values(rows, {"one": "a/li[*]/stackCount", "deep": "a/**/stackCount", "b": "b", "gone": "c"})
        self.assertEqual(found, {"one": ["75", "2"], "deep": ["75", "2", "9"], "b": "1", "gone": None})


@needs_indexer
class SaveChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saves = Path(self.tmp.name) / "Saves"
        self.cache = Path(self.tmp.name) / "cache"
        self.saves.mkdir()
        self.save = self.saves / "Example.rws"
        self.checks = Path(self.tmp.name) / "checks.json"

    def tearDown(self):
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()

    def write(self, *entries, change=()):
        text = FIXTURE.read_text(encoding="utf-8")
        for old, new in change:
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.save.write_text(text, encoding="utf-8")
        self.checks.write_text(json.dumps({"checks": list(entries)}), encoding="utf-8")

    def run_main(self, *args):
        out = io.StringIO()
        code = main(["checks", "--saves", str(self.saves), "--cache", str(self.cache), "--checks", str(self.checks), *args],
                    environ=ONLY_INDEXER, out=out)
        return code, out.getvalue()

    def test_a_rule_knows_the_saves_tick_and_whose_a_thing_is(self):
        """1.131.0: now and ofPlayer, for rules that must skip a thing no one has updated for months."""
        self.write({"id": "mine", "title": "Whose", "source": "save", "select": {"class": "Pawn", "def": "Human"},
                    "read": {"born": "ageTracker/ageBiologicalTicks"}, "fault": "now != None",
                    "says": "now {now}, mine {ofPlayer}"})
        code, text = self.run_main("--json")
        self.assertEqual(code, EXIT_OK)
        findings = json.loads(text)["data"]["checks"][0]["findings"]
        self.assertTrue(findings)
        self.assertTrue(all("now " in f["text"] for f in findings))
        self.assertIn("mine True", " ".join(f["text"] for f in findings if f["id"] == "Human200"))

    def test_a_rule_knows_the_saves_maps(self):
        """1.272.0: maps, so a record of ours naming a map by its id can be held to the maps the save holds."""
        self.write({"id": "there", "title": "Names a map there is", "source": "save",
                    "select": {"component": "Example.GameComponent_Rooms", "list": "Rooms_Ledgers"},
                    "read": {"key": "Room_Key"}, "fault": "contains(maps, 0) and not contains(maps, 99)", "says": "{key}: maps {maps}"},
                   change=(self.ROOMS,))
        code, text = self.run_main("--json")
        self.assertEqual(code, EXIT_OK)
        findings = json.loads(text)["data"]["checks"][0]["findings"]
        self.assertTrue(findings)
        self.assertIn("deck: maps 0", [f["text"] for f in findings])   # a list of one reads as its item

    def test_a_rule_reads_a_held_things_stack_from_the_index(self):
        self.write({"id": "carry", "title": "Nobody carries meals", "source": "save", "select": {"class": "Pawn", "def": "Human"},
                    "read": {"stacks": "inventory/innerContainer/innerList/li[*]/stackCount",
                             "kinds": "inventory/innerContainer/innerList/li[*]/def"},
                    "fault": "sum(stacks) > 1", "says": "{sum(stacks)} of {unique(kinds)}"})
        code, text = self.run_main()
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Human200, map 0 at 20, 21 | 2 of MealSimple", text)

    def flooded(self, *cells):
        """The fixture's map with a layer of temporary water on these cells, and a gate and a hull standing at (3, 3) and (5, 5)."""
        number = grids.base_short_hash("Ex_DockWater")
        layer = b"".join(struct.pack("<H", number if (i % 8, i // 8) in cells else 0) for i in range(64))
        things = "".join(f"<thing Class=\"Example.{cls}\"><def>Ex_{cls}</def><id>Ex_{cls}90{x}</id><map>0</map><pos>({x}, 0, {x})</pos></thing>"
                         for cls, x in (("Gate", 3), ("Hull", 5)))
        return (("        <terrainGrid>\n", f"        <terrainGrid>\n          <tempGrid>{base64.b64encode(layer).decode()}</tempGrid>\n"),
                ("        <things>\n", f"        <things>\n{things}\n"))

    def test_a_rule_counts_what_stands_around_a_thing_and_on_a_map(self):
        """1.347.0: counts, for a rule about the ground under a thing or what else its map holds."""
        water = {"terrain": "Ex_DockWater", "layer": "temporary-terrain"}
        self.write({"id": "map", "title": "Water has a gate", "source": "save", "select": {"each": "map"},
                    "counts": {"water": water, "gates": {"def": "Ex_Gate*"}, "locks": {"class": "*Lock"}}, "fault": "water > 0 and locks == 0",
                    "says": "{water} wet, {gates} gates, {locks} locks"},
                   {"id": "here", "title": "Nothing stands in water", "source": "save", "select": {"class": "Example.*"},
                    "counts": {"wet": {**water, "here": True}}, "fault": "wet == 1"},
                   {"id": "nowhere", "title": "A component is on no map", "source": "save", "select": {"component": "Example.GameComponent_*"},
                    "counts": {"wet": water}, "fault": "wet != None"},
                   change=self.flooded((5, 5), (6, 5)))
        code, text = self.run_main("--json")
        self.assertEqual(code, EXIT_OK)
        found = {c["id"]: c for c in json.loads(text)["data"]["checks"]}
        self.assertEqual([f["text"] for f in found["map"]["findings"]], ["2 wet, 1 gates, 0 locks"])
        self.assertEqual([f["id"] for f in found["here"]["findings"]], ["Ex_Hull905"])
        self.assertEqual((found["nowhere"]["findings"], [c["problem"] for c in found.values()]), ([], [""] * 3))

    def test_counts_that_cannot_be_read_say_why(self):
        rule = {"id": "a", "title": "A", "source": "save", "select": {"each": "map"}, "fault": "n > 0"}
        for counts in ({"n": "Gate"}, {"n": {}}, {"sum": {"def": "x"}}):
            with self.assertRaises(checks.CheckError):
                checks.parse_check({**rule, "counts": counts}, "a file")
        with self.assertRaises(checks.CheckError):
            checks.parse_check({**rule, "read": {"n": "a"}, "counts": {"n": {"def": "x"}}}, "a file")
        self.write({**rule, "counts": {"n": {"terrain": "Soil", "layer": "sky"}}}, {**rule, "id": "b", "counts": {"n": {"colour": "red"}}},
                   {**rule, "id": "c", "select": {"each": "town"}, "counts": {"n": {"def": "x"}}})
        _, text = self.run_main("--json")
        problems = [c["problem"] for c in json.loads(text)["data"]["checks"]]
        self.assertTrue("temporary-terrain" in problems[0] and "colour" in problems[1] and "map" in problems[2], problems)

    def test_nan_and_dangling_references_are_found(self):
        self.write({"id": "numbers", "title": "No NaN", "source": "save", "kind": "numbers", "select": {"def": "Human"},
                    "paths": "Example**"},
                   {"id": "refs", "title": "References hold", "source": "save", "kind": "references", "select": {"def": "Human"},
                    "paths": "jobs/**"},
                   change=(("<li>0.993</li>", "<li>NaN</li>"), ("<thing>Thing_Steel101</thing>", "<thing>Thing_Steel999</thing>")))
        code, text = self.run_main("--json")
        self.assertEqual(code, EXIT_OK)
        found = {c["id"]: c["findings"] for c in json.loads(text)["data"]["checks"]}
        self.assertIn("ExampleSystems_Values[Electrical/charge]", found["numbers"][0]["text"])
        self.assertIn("jobs/curJob/thing = Thing_Steel999", found["refs"][0]["text"])
        self.assertNotIn("targetA", found["refs"][0]["text"])

    def test_the_fixture_as_written_is_clean(self):
        self.write({"id": "numbers", "title": "No NaN", "source": "save", "kind": "numbers", "select": {"def": "Human"},
                    "paths": "**"},
                   {"id": "refs", "title": "References hold", "source": "save", "kind": "references", "select": {"def": "Human"},
                    "paths": "jobs/**"})
        code, text = self.run_main()
        self.assertIn("2 found nothing", text)

    ROOMS = ("    </maps>\n  </game>", """    </maps>
    <components>
      <li Class="Example.GameComponent_Rooms">
        <Rooms_Ledgers>
          <li>
            <Room_Key>deck</Room_Key>
            <Room_Closed>True</Room_Closed>
            <Room_HeldCount>2</Room_HeldCount>
            <Room_Held>
              <innerList>
                <li Class="ThingWithComps">
                  <def>Steel</def>
                  <id>Steel501</id>
                  <stackCount>40</stackCount>
                </li>
                <li Class="ThingWithComps">
                  <def>MealSimple</def>
                  <id>MealSimple502</id>
                  <stackCount>3</stackCount>
                </li>
              </innerList>
            </Room_Held>
          </li>
          <li>
            <Room_Key>plant</Room_Key>
            <Room_Closed>True</Room_Closed>
            <Room_HeldCount>1</Room_HeldCount>
            <Room_OpenMap>Map_0</Room_OpenMap>
          </li>
        </Rooms_Ledgers>
      </li>
    </components>
  </game>""")

    def test_a_component_list_gives_a_row_for_each_item(self):
        """1.264.0: D'thorga Framework's rooms that close save each closed room in a game component, not on a thing."""
        self.write({"id": "held", "title": "A closed room holds what it wrote", "source": "save",
                    "select": {"component": "*.GameComponent_Rooms", "list": "Rooms_Ledgers"},
                    "read": {"held": "Room_Held/innerList/li[*]/id", "stacks": "Room_Held/innerList/li[*]/stackCount",
                             "written": "Room_HeldCount", "key": "Room_Key"},
                    "fault": "count(held) != written", "says": "{key}: {count(held)} held, {written} written"},
                   {"id": "open", "title": "A closed room names no open map", "source": "save",
                    "select": {"component": "Example.GameComponent_Rooms", "list": "Rooms_Ledgers"},
                    "read": {"closed": "Room_Closed", "map": "Room_OpenMap", "key": "Room_Key"},
                    "fault": "closed == True and map != None", "says": "{key} is closed and names {map}"},
                   {"id": "whole", "title": "The component as a whole", "source": "save",
                    "select": {"component": "Example.GameComponent_Rooms"},
                    "read": {"stacks": "**/stackCount"}, "fault": "sum(stacks) != 43", "says": "{sum(stacks)}"},
                   change=(self.ROOMS,))
        code, text = self.run_main("--json")
        self.assertEqual(code, EXIT_OK)
        found = {c["id"]: c["findings"] for c in json.loads(text)["data"]["checks"]}
        self.assertEqual([f["id"] for f in found["held"]], ["GameComponent_Rooms Rooms_Ledgers[1]"])
        self.assertIn("plant: 0 held, 1 written", found["held"][0]["text"])
        self.assertIn("of GameComponent_Rooms, the game's component", found["held"][0]["label"])
        self.assertEqual(len(found["open"]), 1)
        self.assertIn("plant is closed and names Map_0", found["open"][0]["text"])
        self.assertEqual(found["whole"], [])

    def test_a_component_select_takes_no_thing_fields(self):
        self.write({"id": "mixed", "title": "Mixed", "source": "save", "select": {"component": "Example.*", "def": "Steel"},
                    "read": {"x": "x"}, "fault": "x == 1"}, change=(self.ROOMS,))
        code, text = self.run_main()
        self.assertEqual(code, EXIT_OK)
        self.assertIn("takes only component and list, not def", text)

    def test_a_check_with_no_select_cannot_run_and_says_why(self):
        self.write({"id": "all", "title": "Everything", "source": "save", "read": {"x": "def"}, "fault": "x == 'Steel'"})
        code, text = self.run_main()
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Could not run", text)
        self.assertIn("reading every thing would take minutes", text)

    def stand_in_defs(self, *factions):
        """A Def index holding only these (FactionDef name, package ID), as _written_defs would give it."""
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE mod (position INTEGER, name TEXT, package_id TEXT)")
        conn.execute("CREATE TABLE def (def_type TEXT, def_name TEXT, abstract INTEGER, mod_position INTEGER)")
        packages = sorted({p for _, p in factions})
        conn.executemany("INSERT INTO mod VALUES (?, ?, ?)", [(i, p, p) for i, p in enumerate(packages)])
        conn.executemany("INSERT INTO def VALUES ('FactionDef', ?, 0, ?)", [(n, packages.index(p)) for n, p in factions])
        return conn

    def run_factions(self, defs, **fields):
        from unittest import mock
        self.write({"id": "factions", "title": "Every faction's type exists", "source": "save", "kind": "factions", **fields})
        with mock.patch("phobos_modkit.games.rimworld.save_cli._written_defs", return_value=(defs, [])):
            code, text = self.run_main("--json")
        self.assertEqual(code, EXIT_OK)
        return json.loads(text)["data"]["checks"][0]

    def test_a_faction_whose_type_no_active_mod_defines_is_found(self):
        """1.237.0: the move off RimPacts' check, that no faction's type is missing before the save loads."""
        found = self.run_factions(self.stand_in_defs(("PlayerColony", "ludeon.rimworld"), ("Pirate", "ludeon.rimworld")))
        self.assertEqual([f["id"] for f in found["findings"]], ["Faction_3"])
        self.assertEqual(found["findings"][0]["label"], "Example Traders (Faction_3)")
        self.assertIn("its type OutlanderCivil is defined by no active mod", found["findings"][0]["text"])

    def test_a_mod_named_in_without_counts_as_switched_off(self):
        defs = self.stand_in_defs(("PlayerColony", "ludeon.rimworld"), ("Pirate", "Example.Raiders"), ("OutlanderCivil", "ludeon.rimworld"))
        self.assertEqual(self.run_factions(defs)["findings"], [])
        defs = self.stand_in_defs(("PlayerColony", "ludeon.rimworld"), ("Pirate", "Example.Raiders"), ("OutlanderCivil", "ludeon.rimworld"))
        found = self.run_factions(defs, without=["example.raiders"])
        self.assertEqual([f["id"] for f in found["findings"]], ["Faction_2"])
        self.assertIn("defined by only Example.Raiders, counted as switched off", found["findings"][0]["text"])

    def test_a_factions_check_without_the_defs_cannot_run_and_says_why(self):
        found = self.run_factions(None)
        self.assertIn("installed mods' Defs", json.dumps(found))

    def test_a_broken_file_is_a_usage_error(self):
        self.write({"id": "x", "title": "X", "source": "save", "read": {"x": "x"}, "fault": "open('f')"})
        self.assertEqual(self.run_main()[0], EXIT_USAGE)


def live(**fields):
    entry = {"id": "store", "title": "A store holds no more than its work asks", "source": "live",
             "select": {"type": "Phobos.Store"}, "read": {"held": "held.innerList[].stackCount", "orders": "orders#"},
             "fault": "sum(held) > 100 and orders == 0", "says": "{sum(held)} held for no orders"}
    entry.update(fields)
    return checks.parse_check(entry, "test")


class LiveChecks(unittest.TestCase):
    def test_one_snapshot_answers_every_check_in_order(self):
        asked = []

        def reader(pid, folder, requests, describe, environ):
            asked.append(requests)
            first = {"ok": True, "data": {"type": "Phobos.Store", "count": 3, "take": 2, "more": True, "itemLimit": 1000,
                                          "items": [{"address": "0x1", "summary": "HEMTT 1", "values": {
                                              "held.innerList[].stackCount": ["75", "75"], "orders#": 0}},
                                                    {"address": "0x2", "summary": "", "type": "Phobos.Store", "cut": True,
                                                     "values": {"held.innerList[].stackCount": ["5"], "orders#": 0}}]}}
            return {"pid": pid, "snapshotMs": 440}, [first, {"ok": False, "error": "Unknown type"}]

        broken = live(id="broken", select={"name": "x"})
        ready, results = checks_live.run(7, "game", [live(), live(id="second", select={"type": "Other"}), broken], ("Name",),
                                         None, reader)
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0][0], {"op": "values", "type": "Phobos.Store", "paths": ["held.innerList[].stackCount", "orders#"],
                                       "subclasses": False})
        self.assertEqual([r.check.id for r in results], ["store", "second", "broken"])
        store, second, broken_result = results
        self.assertEqual([(f.row.label, f.text) for f in store.findings], [("HEMTT 1", "150 held for no orders")])
        self.assertEqual(len(store.limits), 2)
        self.assertIn("first 2 of 3", store.limits[0])
        self.assertEqual(second.problem, "Unknown type")
        self.assertIn("select takes type", broken_result.problem)
        self.assertEqual(ready["snapshotMs"], 440)

    def test_no_snapshot_is_taken_when_no_check_can_ask(self):
        def reader(*args):
            raise AssertionError("no snapshot should be taken")
        _, results = checks_live.run(7, "game", [live(select={})], (), None, reader)
        self.assertIn("needs \"type\"", results[0].problem)


if __name__ == "__main__":
    unittest.main()
