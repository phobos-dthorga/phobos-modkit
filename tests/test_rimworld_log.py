"""Reading RimWorld's Player.log: entries, clues about mods, exception fingerprints and notices."""
import unittest

from support import fixture_text
from phobos_modkit.games.rimworld import log as rimworld_log
from phobos_modkit.games.rimworld.perf_watch import log_events
from phobos_modkit.logs.model import Entry, LogFile, Notice


def parse_fixture(name):
    return rimworld_log.parse(fixture_text(f"rimworld/{name}"), name)


def kinds(entry):
    return [(e.kind, e.value) for e in entry.evidence]


class LoadedVersions(unittest.TestCase):
    """The version each mod says it loaded, from its own line at start (1.177.0)."""

    def test_each_mods_own_line_gives_its_version_once(self):
        log = rimworld_log.parse("\n".join([
            "=== Waylith log ===",
            "2026-12-05 00:51:14.116  INFO [D'thorga Framework] 0.449.0 loaded. On: gas layer.",
            "2026-12-05 00:51:14.215  INFO [D'thorga Framework] 0.449.0 loaded (vehicle systems). On: 36 systems.",
            "2026-12-05 00:51:15.000  INFO [Verse] [Rivers] v1.5.0.0 loaded.",
            "2026-12-05 00:51:15.100  INFO [Verse] 1.2.3 loaded.",
            "2026-12-05 00:51:15.200  INFO [Verse] Patch 1.2.3 loaded for a thing"]), "Player.log")
        self.assertEqual(log.versions, {"D'thorga Framework": "0.449.0", "Rivers": "1.5.0.0"})


class PossibleMatches(unittest.TestCase):
    """A name the game could not resolve lists every file that mentions it: candidates, never the one that wanted it (1.195.1)."""

    def test_the_files_listed_as_possible_matches_are_matches_only(self):
        log = rimworld_log.parse("\n".join([
            "=== Waylith log ===",
            "2026-12-06 09:35:02.029 ERROR [Verse] Could not resolve cross-reference to Verse.ThingDef named Example_Bottle "
            "(wanter=thingDefs)",
            "",
            "Possible Matches:",
            "[Source: Example Hygiene]",
            r"[File: C:\Steam\steamapps\workshop\content\294100\1111111111\1.7\Defs\Items.xml]",
            "[Source: Example Tap]",
            r"[File: C:\Steam\steamapps\common\RimWorld\Mods\ExampleTap\Common\Defs\Tap.xml]"]), "Player.log")
        self.assertEqual(kinds(log.entries[0]), [("match", "Example Hygiene"), ("match", "Example Tap"),
                                                 ("match", "workshop:1111111111"), ("match", "mods:ExampleTap")])


class Layout17(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = parse_fixture("player-1.7.log")
        cls.by_line = {e.line: e for e in cls.log.entries}

    def find(self, text):
        return next(e for e in self.log.entries if text in e.headline)

    def test_layout_header_and_message_count(self):
        self.assertEqual(self.log.layout, rimworld_log.LAYOUT_17)
        self.assertEqual(self.log.header["version"], "1.7.9999.1")
        self.assertEqual(len(self.log.entries), 18)

    def test_header_keeps_no_paths_or_command_line(self):
        self.assertNotIn("log file", {k.lower() for k in self.log.header})
        self.assertFalse(any("Users" in v for v in self.log.header.values()))

    def test_levels_categories_and_padded_levels(self):
        first = self.log.entries[0]
        self.assertEqual((first.level, first.category, first.headline), ("INFO", "VulkanStartup", "Engine starting."))
        self.assertEqual({e.level for e in self.log.entries}, {"INFO", "WARN", "ERROR"})

    def test_later_lines_belong_to_their_message(self):
        loading = self.find("Loading game from file")
        self.assertIn("  - example.tools (incompatible version)", loading.body)

    def test_xml_extensions_headers_keep_the_message_line(self):
        first, second = [e for e in self.log.entries if "Start of stack trace" in e.headline]
        self.assertIn("Example_First", first.headline)
        self.assertIn("Example_Second", second.headline)

    def test_clues_from_files_sources_and_the_logging_stack(self):
        patch_error = self.find("Example_First")
        self.assertEqual(kinds(patch_error), [("source", "Example Patches"), ("file", "workshop:1111111111"),
                                              ("caller", "XmlExtensions")])
        def_error = self.find("Exception loading def")
        self.assertIn(("source", "Example Local"), kinds(def_error))
        self.assertIn(("file", "mods:Example Local"), kinds(def_error))

    def test_clues_from_an_exception_trace(self):
        overlay = self.find("for Alice")
        self.assertEqual(kinds(overlay), [("assembly", "ExampleWidgets.dll"), ("namespace", "ExampleWidgets"),
                                          ("patch", "example.widgets"), ("finalizer", "example.rescue")])

    def test_game_assemblies_and_namespaces_are_never_clues(self):
        values = {e.value for entry in self.log.entries for e in entry.evidence}
        self.assertFalse(values & {"Assembly-CSharp.dll", "Verse", "RimWorld", "Brutal", "RimWorldWaylith"})

    def test_a_trace_makes_the_logging_stack_irrelevant(self):
        overlay = self.find("for Alice")
        self.assertNotIn("caller", [e.kind for e in overlay.evidence])

    def test_info_messages_name_their_caller(self):
        self.assertEqual(kinds(self.find("[Example Tools] Ready.")), [("caller", "ExampleTools")])

    def test_one_exception_worded_twice_shares_a_fingerprint(self):
        alice, bob = self.find("for Alice"), self.find("for Bob")
        self.assertEqual(alice.fingerprint, bob.fingerprint)
        self.assertEqual(alice.fingerprint, "System.NullReferenceException at RimWorld.Pawn_GuestTracker."
                                            "get_SlaveIsSecure < ExampleWidgets.Marks.Solve < "
                                            "Verse.PawnUIOverlay.DrawPawnGUIOverlay")
        self.assertEqual(self.find("Parsed 5.5").fingerprint, "")

    def test_notices(self):
        notices = {n.kind: n for n in self.log.notices}
        self.assertEqual(set(notices), {"save-loaded", "logging-stopped", "engine-allocations-held",
                                        "engine-allocations-at-shutdown", "finalizers"})
        saved = notices["save-loaded"]
        self.assertEqual((saved.data["save"], saved.data["mods"]), ("Colony1", 5))
        self.assertIn('2 marked "incompatible version": example.tools, example.patches.', saved.text)
        self.assertEqual(notices["logging-stopped"].data["after"], {"NativeAllocationRuntime": 3})
        self.assertEqual(notices["engine-allocations-held"].data["count"], 2)
        self.assertEqual(notices["engine-allocations-at-shutdown"].data["count"], 1)
        self.assertEqual(notices["finalizers"].data["harmonyIds"], ["example.rescue"])


class MessageLimit(unittest.TestCase):
    """The game's message limit: messages are claimed missing only where its log was not turned back on (1.312.1)."""

    def notices(self, text):
        return {n.kind: n for n in rimworld_log.parse(text).notices}

    def test_a_log_turned_back_on_misses_only_the_gap(self):
        whole = fixture_text("rimworld/player-1.7-resumed.log")
        found = self.notices(whole[:whole.index("2026-01-02 10:30:00.000")])
        self.assertNotIn("logging-stopped", found)
        self.assertEqual(found["logging-resumed"].text,
                         "The game reached its message limit at 2026-01-02 10:00:01.000 (line 5), and its log was turned back on "
                         "at 2026-01-02 10:00:01.018 (line 8), 18 ms later. Only what the game reported in that gap is missing.")

    def test_a_log_never_turned_back_on_misses_the_rest(self):
        found = {n.kind: n for n in parse_fixture("player-1.7.log").notices}
        self.assertNotIn("logging-resumed", found)
        self.assertIn("was not turned back on. Anything the game reported after that is missing", found["logging-stopped"].text)

    def test_a_later_stop_is_told_apart_from_one_turned_back_on(self):
        found = {n.kind: n for n in parse_fixture("player-1.7-resumed.log").notices}
        self.assertEqual([(s["line"], s["resumedLine"]) for s in found["logging-resumed"].data["stops"]], [(5, 8)])
        self.assertEqual(found["logging-stopped"].data, {"line": 13, "time": "2026-01-02 10:30:00.000",
                                                         "after": {"NativeAllocationRuntime": 1}})

    def test_several_stops_turned_back_on_are_counted(self):
        whole = fixture_text("rimworld/player-1.7-resumed.log")
        text = self.notices(whole + "2026-01-02 10:30:05.000  INFO [Verse] Message logging is now once again on.\n")
        self.assertNotIn("logging-stopped", text)
        self.assertIn("limit 2 times, the first at 2026-01-02 10:00:01.000", text["logging-resumed"].text)
        self.assertIn("in those gaps is missing", text["logging-resumed"].text)

    def test_a_watch_marks_each_stop_as_what_it_was(self):
        events = log_events(fixture_text("rimworld/player-1.7-resumed.log"), 0, float("inf"))
        self.assertEqual([text for _, kind, text in events if kind == "logging-stopped"],
                         ["the game reached its message limit, and its log was turned back on", "the game stopped writing its messages"])


class RepeatedLoads(unittest.TestCase):
    LOAD = ("2026-01-02 10:00:0{n}.000  INFO [Verse] Loading game from file Colony1 with mods:\n"
            "  - Ludeon.RimWorld\n  - example.tools (incompatible version)\n{extra}")

    def notices(self, *extras):
        text = "".join(self.LOAD.format(n=n, extra=extra) for n, extra in enumerate(extras))
        return [n.text for n in rimworld_log.parse(text).notices if n.kind == "save-loaded"]

    def test_a_repeat_load_with_the_same_mods_is_short(self):
        first, second = self.notices("", "")
        self.assertIn('1 marked "incompatible version": example.tools.', first)
        self.assertTrue(second.endswith("The same mods and marks as the load before."))

    def test_a_changed_mod_list_is_listed_again(self):
        first, second = self.notices("", "  - example.added\n")
        self.assertIn('marked "incompatible version"', second)


class Layout16(unittest.TestCase):
    def test_unity_layout_reads_without_levels(self):
        log = parse_fixture("player-1.6.log")
        self.assertEqual(log.layout, rimworld_log.LAYOUT_16)
        self.assertEqual(len(log.entries), 4)
        self.assertEqual({e.level for e in log.entries}, {"UNKNOWN"})
        self.assertTrue(any("1.6 layout" in limit for limit in log.limits))

    def test_unity_traces_give_clues_and_fingerprints(self):
        log = parse_fixture("player-1.6.log")
        first, second = [e for e in log.entries if e.headline.startswith("Exception ticking")]
        self.assertIn(("namespace", "ExampleWidgets"), kinds(first))
        self.assertTrue(first.fingerprint)
        self.assertEqual(first.fingerprint, second.fingerprint)


class Frames(unittest.TestCase):
    def test_a_trace_gives_its_frames_nearest_the_fault_first(self):
        log = parse_fixture("player-1.7.log")
        alice = next(e for e in log.entries if "for Alice" in e.headline)
        self.assertEqual([(f["method"], f["assembly"]) for f in alice.frames], [
            ("RimWorld.Pawn_GuestTracker.get_SlaveIsSecure", "Assembly-CSharp.dll"),
            ("ExampleWidgets.Marks.Solve", "ExampleWidgets.dll"),
            ("Verse.PawnUIOverlay.DrawPawnGUIOverlay", "")])

    def test_a_frame_with_its_source_names_the_file_and_line(self):
        entry = Entry(line=1, level="ERROR", category="Verse", headline="Boom: System.Exception", body=[
            r"   at Boats.Hull.Tick(Int32 ticks) in C:\src\Boats\Hull.cs:line 307",
            "    at Verse.Log.Error(String text) [0x10]",
            "    at Verse.TickManager.DoSingleTick() [0x20]"])
        self.assertEqual(rimworld_log.frames(entry), [
            {"method": "Boats.Hull.Tick", "file": r"C:\src\Boats\Hull.cs", "line": 307, "assembly": ""}])

    def test_without_a_trace_the_logging_stack_is_the_frames_less_the_logger(self):
        entry = Entry(line=1, level="ERROR", category="Verse", headline="Something odd", body=[
            "    at Verse.Log.Error(String text) [0x10]",
            "    at Boats.Hull.Check(Hull this) [0x20]"])
        self.assertEqual([f["method"] for f in rimworld_log.frames(entry)], ["Boats.Hull.Check"])

    def test_namespace_roots(self):
        cases = {
            "Verse.Root+<>c.<Start>b__10_1()": "Verse",
            ".Verse.Log.Error_Patch3(String text)": "Verse",
            "UsefulMarks.MarkerSettings.Solve(Pawn pawn)": "UsefulMarks",
            "DMD<Verse.Thing.Tick>(Thing this)": "",
            "(wrapper dynamic-method) Verse.Thing.Tick()": "",
        }
        for frame, root in cases.items():
            self.assertEqual(rimworld_log.namespace_root(frame), root, frame)


class Comparisons(unittest.TestCase):
    def log(self, name, loaded):
        notices = [Notice("save-loaded", "x")] if loaded else []
        return LogFile(name, rimworld_log.LAYOUT_17, [], notices=notices)

    def test_a_run_without_a_save_is_named(self):
        (notice,) = rimworld_log.comparison_notices(self.log("Player.log", True), self.log("Player-prev.log", False))
        self.assertIn("Player-prev.log loaded no save", notice.text)
        self.assertIn("as new", notice.text)

    def test_even_runs_need_no_notice(self):
        self.assertEqual(rimworld_log.comparison_notices(self.log("a", True), self.log("b", True)), [])


if __name__ == "__main__":
    unittest.main()
