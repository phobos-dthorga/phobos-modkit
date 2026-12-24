"""search: indexes of made-up sources built ahead, overview first, a group, every match; words, letters, filters and marks; a source
a game lacks said in words; a plain log for a game with no reader; the held snapshot's answer through a stand-in reader."""
import io
import json
from pathlib import Path
import tempfile
import unittest

from support import isolated_environ
from phobos_modkit import cache as derived
from phobos_modkit import heap_reader as hr
from phobos_modkit import search
from phobos_modkit import search_cli
from phobos_modkit.sampling import MOD, Owner

GAME = "made-up-game"


def made_up(stamp="1", rows=None):
    rows = rows if rows is not None else [
        search.Entry("ChunkGranite", "granite chunks", "Rough stone left by mining.", "Core", kind="ThingDef",
                     def_type="ThingDef", package="core.game", target={"kind": "def", "name": "ChunkGranite"}),
        search.Entry("Steel", "steel", "A strong metal, made from iron ore.", "Core", ("Better Metals",), "core.game",
                     "ThingDef", "ThingDef", {"kind": "def", "name": "Steel"}),
        search.Entry("SteelWall", "steel wall", "A wall of steel plates.", "Walls Galore", kind="ThingDef", def_type="ThingDef",
                     package="someone.walls", workshop="1000000001"),
        search.Entry("Steelhead", "steelhead trout", "A fish.", "Fish Mod", kind="PawnKindDef", def_type="PawnKindDef"),
        search.Entry("Radio", "radio", "Talks with steel towers far away.", "D'thorga Radio", kind="ThingDef",
                     def_type="ThingDef", package="dthorga.radio"),
    ]
    return search.Source(search.DATA, "Game data", "made-up rows", lambda: {"version": stamp}, lambda progress: iter(rows))


class Words(unittest.TestCase):
    def test_filters_stand_among_the_words_and_unknown_keys_are_words(self):
        query = search.parse('steel mod:"Walls Galore" kind:ThingDef http:x "two words"')
        self.assertEqual(query.terms, ["steel", "http:x", "two words"])
        self.assertEqual(query.filters, {"mod": "Walls Galore", "kind": "ThingDef"})

    def test_any_letters_drops_what_is_too_short_and_says_so(self):
        query = search.parse("st ee", search.LETTERS)
        self.assertTrue(query.short)
        self.assertEqual(query.dropped, ["st", "ee"])

    def test_more_than_one_line_or_too_long_is_refused(self):
        for words in ("a\nb", "x" * (search.MAX_WORDS_LENGTH + 1)):
            with self.assertRaises(search.SearchError):
                search.parse(words)

    def test_marks_find_whole_words_and_a_names_parts(self):
        self.assertEqual(search.marks("ChunkGranite", ["granite"], search.WORDS), [[5, 12]])
        self.assertEqual(search.marks("Steelhead", ["steel"], search.WORDS), [])
        self.assertEqual(search.marks("Steelhead steel", ["steel"], search.LETTERS), [[0, 5], [10, 15]])

    def test_a_long_description_is_cut_around_its_first_match(self):
        text = "word " * 100 + "granite here"
        shown, marks = search.snippet(text, ["granite"], search.WORDS)
        self.assertLessEqual(len(shown), search.SNIPPET + 4)
        self.assertEqual(shown[marks[0][0]:marks[0][1]], "granite")


class Indexes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = Path(self.temp.name)

    def test_an_index_is_built_once_and_again_when_its_source_changes(self):
        self.assertEqual(search.ensure(made_up(), self.cache, GAME)["state"], "built")
        self.assertEqual(search.ensure(made_up(), self.cache, GAME)["state"], "reused")
        again = search.ensure(made_up("2"), self.cache, GAME)
        self.assertEqual((again["state"], again["entries"]), ("built", 5))
        meta = derived.read_meta(search.index_path(self.cache, GAME, search.DATA))
        self.assertEqual(meta["version"], "2")
        self.assertTrue(meta["built_at"])

    def test_the_overview_counts_by_source_then_by_group_biggest_first(self):
        source = made_up()
        search.ensure(source, self.cache, GAME)
        lacking = search.unavailable(search.SAVE, "A save", "The tools cannot read this game's saves yet.")
        found = search.overview([source, lacking], self.cache, GAME, search.parse("steel"))
        data, save = found["sources"]
        self.assertEqual(data["count"], 3)
        self.assertEqual(sorted(g["name"] for g in data["groups"]), ["Core", "D'thorga Radio", "Walls Galore"])
        self.assertEqual((save["available"], save["reason"]), (False, "The tools cannot read this game's saves yet."))
        letters = search.overview([source], self.cache, GAME, search.parse("steel", search.LETTERS))
        self.assertEqual(letters["total"], 4, "Any letters finds Steelhead too")

    def test_a_group_ranks_names_before_descriptions_and_marks_the_words(self):
        source = made_up()
        search.ensure(source, self.cache, GAME)
        found = search.every([source], self.cache, GAME, search.parse("steel"))
        self.assertEqual([i["name"] for i in found["items"]][:2], ["Steel", "SteelWall"])
        self.assertEqual(found["items"][-1]["name"], "Radio", "a description's match comes last")
        radio = found["items"][-1]
        self.assertEqual(radio["text"][radio["marks"]["text"][0][0]:radio["marks"]["text"][0][1]], "steel")
        core = search.group([source], self.cache, GAME, search.parse("granite"), search.DATA, "Core")
        self.assertEqual((core["count"], core["items"][0]["target"]), (1, {"kind": "def", "name": "ChunkGranite"}))

    def test_any_letters_puts_whole_words_first(self):
        source = made_up()
        search.ensure(source, self.cache, GAME)
        found = search.every([source], self.cache, GAME, search.parse("steel", search.LETTERS))
        self.assertTrue(found["items"][0]["whole"])
        self.assertFalse(found["items"][-1]["whole"])
        self.assertEqual(found["items"][-1]["name"], "Steelhead")

    def test_filters_narrow_by_mod_changer_kind_package_and_source(self):
        source = made_up()
        search.ensure(source, self.cache, GAME)

        def names(words):
            return sorted(i["name"] for i in search.every([source], self.cache, GAME, search.parse(words), per=100)["items"])
        self.assertEqual(names("mod:better"), ["Steel"], "a mod that changes it counts")
        self.assertEqual(names("steel def:PawnKind"), [])
        self.assertEqual(names("kind:PawnKindDef"), ["Steelhead"])
        self.assertEqual(names("id:someone"), ["SteelWall"])
        self.assertEqual(names("id:1000000001"), ["SteelWall"], "a Workshop number finds its mod's things")
        self.assertEqual(names("id:100000000"), [], "but only the whole number")
        self.assertEqual(names("id:1000000001"), ["SteelWall"], "a Workshop number finds its mod's things")
        self.assertEqual(names("id:100000000"), [], "but only the whole number")
        self.assertEqual(names("steel in:save"), [])

    def test_quotes_and_syntax_in_words_are_only_words(self):
        source = made_up()
        search.ensure(source, self.cache, GAME)
        for words in ('"steel', 'NEAR(a b)', "a* OR b", "-", '""'):
            search.overview([source], self.cache, GAME, search.parse(words))
            search.overview([source], self.cache, GAME, search.parse(words, search.LETTERS))

    def test_pages_hold_a_fixed_number_and_others_are_refused(self):
        source = made_up(rows=[search.Entry(f"Steel{n}", "steel") for n in range(30)])
        search.ensure(source, self.cache, GAME)
        found = search.group([source], self.cache, GAME, search.parse("steel"), search.DATA, "", page=2, per=25)
        self.assertEqual((found["count"], found["pages"], len(found["items"])), (30, 2, 5))
        with self.assertRaises(search.SearchError):
            search.every([source], self.cache, GAME, search.parse("steel"), per=7)

    def test_asking_never_builds(self):
        found = search.overview([made_up()], self.cache, GAME, search.parse("steel"))
        self.assertEqual((found["sources"][0]["built"], found["total"]), (False, 0))
        self.assertFalse(search.index_path(self.cache, GAME, search.DATA).exists())


class Command(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.environ = isolated_environ(self.temp.name)

    def run_main(self, *argv):
        out = io.StringIO()
        code = search_cli.main([*argv, "--json"], out=out, environ=self.environ)
        return code, json.loads(out.getvalue())["data"]

    def test_a_game_with_no_reader_has_its_log_and_says_what_it_lacks(self):
        log = Path(self.temp.name) / "game.log"
        log.write_text("2026-12-07 10:00:01 ERROR Something broke in the barn\n   at Barn.Open()\n"
                       "2026-12-07 10:00:02 INFO Loaded the farm\n", encoding="utf-8")
        args = ("--game", "farming-simulator-25", "--name", "Farming Simulator 25", "--log", str(log))
        code, states = self.run_main("sources", *args)
        self.assertEqual(code, 0)
        by_id = {s["id"]: s for s in states["sources"]}
        self.assertEqual(by_id["data"]["reason"], "The tools cannot read Farming Simulator 25's data files yet.")
        self.assertEqual(by_id["save"]["reason"], "The tools cannot read Farming Simulator 25's saves yet.")
        self.assertIn("No repository of this game lists its mods' settings", by_id["settings"]["reason"])
        self.assertTrue(by_id["log"]["available"])
        code, built = self.run_main("build", *args)
        self.assertEqual(by_id["recordings"]["reason"], "The tools cannot record Farming Simulator 25's performance yet.")
        self.assertEqual([s.get("state") for s in built["sources"]], [None, None, "built", None, None])
        code, found = self.run_main("overview", *args, "--words", "barn")
        log_row = next(s for s in found["sources"] if s["id"] == "log")
        self.assertEqual((log_row["count"], log_row["groups"]), (1, [{"name": "", "count": 1}]))
        code, group = self.run_main("group", *args, "--words", "barn", "--source", "log", "--group", "")
        self.assertEqual(group["items"][0]["target"]["kind"], "log")

    def test_settings_a_repository_lists_are_read_through_the_games_adapter(self):
        root = Path(self.temp.name) / "repository"
        (root / "config").mkdir(parents=True)
        (root / "src").mkdir()
        (root / "mods" / "Mine" / "Languages" / "English" / "Keyed").mkdir(parents=True)
        (root / "config" / "doc-tables.json").write_text(json.dumps({"schemaVersion": 1, "tables": [
            {"doc": "README.md", "kind": "mod-settings",
             "options": {"game": "rimworld", "sources": ["src"], "mod": "mods/Mine"}}]}), encoding="utf-8")
        (root / "src" / "Settings.cs").write_text(
            "public class MineSettings : ModSettings {\n public bool loudRadios = true;\n"
            " public override void ExposeData() { Scribe_Values.Look(ref loudRadios, \"loudRadios\", true); }\n}\n"
            "public class MineMod : Mod {\n public override void DoSettingsWindowContents(Rect r) {\n"
            "  listing.CheckboxLabeled(\"Mine_Loud\".Translate(), ref settings.loudRadios, \"Mine_LoudTip\".Translate());\n }\n}\n",
            encoding="utf-8")
        (root / "mods" / "Mine" / "Languages" / "English" / "Keyed" / "Mine.xml").write_text(
            "<LanguageData><Mine_Loud>Loud radios</Mine_Loud><Mine_LoudTip>Radios crackle at night.</Mine_LoudTip>"
            "</LanguageData>", encoding="utf-8")
        source = search.doc_tables_settings([root], "rimworld")
        self.assertFalse(source.missing)
        rows = list(source.rows(lambda *a, **k: None))
        self.assertEqual((rows[0].name, rows[0].group), ("Loud radios", "Mine"))
        self.assertIn("crackle", rows[0].description)


class Snapshot(unittest.TestCase):
    def test_a_held_snapshot_answers_kinds_by_name_with_their_mods_and_what_was_described(self):
        asked = []

        def ask(request):
            asked.append(request)
            return {"ok": True, "data": {"count": 1, "more": False, "types": [
                {"type": "Mine.RadioTower", "module": "MyMod", "count": 3, "bytes": 300}]}}

        described = set()
        hr.remember_described(described, {"op": "kind"}, {"ok": True, "data": {"type": "Mine.Pawn", "items": [
            {"summary": "Radio operator Abbes"}, {"summary": "Cook Ben"}]}})
        found = hr.search_answer(ask, {"words": "radio", "mode": "words"}, described,
                                 lambda modules: ({"MyMod": Owner(MOD, "My Mod")}, []))
        self.assertEqual(asked[0], {"op": "types", "words": ["radio"], "letters": False, "take": hr.SEARCH_TAKE})
        self.assertEqual((found["types"][0]["owner"], found["types"][0]["marks"]), ("My Mod", [[5, 10]]))
        self.assertEqual(found["groups"], [{"name": "My Mod", "count": 1}])
        self.assertEqual([d["summary"] for d in found["described"]], ["Radio operator Abbes"])

    def test_nothing_to_look_for_asks_the_reader_nothing(self):
        found = hr.search_answer(lambda r: self.fail("asked"), {"words": "ab", "mode": "letters"}, set(), None)
        self.assertTrue(found["short"])


if __name__ == "__main__":
    unittest.main()
