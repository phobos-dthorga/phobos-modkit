"""place-trips (1.274.0): a place's print before and after a round trip, a run of many, and places followed through saves; game-runs'
trips on a fake game; RimWorld's history on the hand-written fixture save. Nothing starts a game."""
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

from support import FIXTURES
from phobos_modkit import game_runs, game_screens, game_trips, native, place_trips
from phobos_modkit.games.rimworld import save_places
from phobos_modkit.games.rimworld.save_cli import EXIT_OK as SAVE_OK, main as save_main
from test_game_runs import CONFIG, PRODUCTS
from test_game_screens import FakeSavingGame

HAVE_INDEXER = native.tool_path("xml-index").is_file()
needs_indexer = unittest.skipUnless(HAVE_INDEXER, "xml-index is not built (cargo build --release)")
ONLY_INDEXER = {"PHOBOS_XML_INDEX": str(native.tool_path("xml-index"))}


def thing(id_, def_="Steel", x=1, z=1, turn=0, stack=10, hp=100, quality=-1, person=False, **own):
    return {"id": id_, "def": def_, "cell": [x, z], "turn": turn, "stack": stack, "hitPoints": hp, "quality": quality,
            "person": person, **own}


def printed(*things, place="cabin", trip=None, taken=None, layers=None):
    return place_trips.read_print({"format": 1, "place": place, "trip": trip, "taken": taken, "things": list(things),
                                   "layers": layers or {}})


class CompareTests(unittest.TestCase):
    """The same cases as D'thorga Framework's RoomRoundTripRule tests, so the two comparisons agree."""

    def test_the_same_print_has_no_differences(self):
        one = printed(thing(1), thing(2, "Human", person=True))
        self.assertEqual(place_trips.compare(one, one), [])

    def test_each_kind_of_difference_in_the_rules_order(self):
        before = printed(thing(1), thing(2, x=3), thing(3, hp=80), thing(4, "Bed", turn=1))
        after = printed(thing(5, "Meal"), thing(4, "Bed", turn=2), thing(3, hp=79), thing(2, x=4))
        found = place_trips.compare(before, after)
        self.assertEqual([(d["id"], d["change"]) for d in found],
                         [("1", "missing"), ("2", "moved"), ("3", "changed"), ("4", "moved"), ("5", "extra")])
        self.assertIn("hp 80 q -1 -> Steel x10 hp 79 q -1", found[2]["detail"])
        self.assertEqual(found[1]["detail"], "3,1 turn 0 -> 4,1 turn 0")

    def test_a_change_of_kind_wins_over_a_move_and_a_games_own_field_counts(self):
        before = printed(thing(1, x=1, colour="red"))
        after = printed(thing(1, x=2, colour="blue"))
        found = place_trips.compare(before, after)
        self.assertEqual(found[0]["change"], "changed")
        self.assertIn("colour red -> blue", found[0]["detail"])

    def test_a_repeated_id_counts_once_and_ids_compare_as_text(self):
        before = printed(thing(7), thing(7, x=9))
        after = printed(thing("7"))
        self.assertEqual(place_trips.compare(before, after), [])

    def test_layers_are_compared_whole(self):
        before = printed(layers={"terrain": 12345, "zones": {"Stockpile 1": 40}})
        after = printed(layers={"terrain": 12345, "zones": {"Stockpile 1": 39}, "gas": 1})
        found = place_trips.compare(before, after)
        self.assertEqual([(d["id"], d["change"]) for d in found], [("gas", "layer"), ("zones", "layer")])

    def test_a_print_that_is_not_one_is_refused(self):
        with self.assertRaisesRegex(place_trips.TripsError, "has no id"):
            place_trips.read_print({"things": [{"def": "Steel"}]})
        with self.assertRaisesRegex(place_trips.TripsError, "format 2"):
            place_trips.read_print({"format": 2})


def run_lines(trips=3, wear_on=None, refuse=None, place="cabins: cabin of Osprey"):
    """A run's prints: the place comes back exactly, except one hit point lost on trip wear_on, and a refused trip."""
    lines, hp = [], 100
    for trip in range(1, trips + 1):
        if trip == refuse:
            lines.append({"format": 1, "place": place, "trip": trip, "taken": "before", "refused": "a fire is burning"})
            continue
        lines.append({"format": 1, "place": place, "trip": trip, "taken": "before", "things": [thing(1, hp=hp), thing(2)]})
        if trip == wear_on:
            hp -= 1
        lines.append({"format": 1, "place": place, "trip": trip, "taken": "after", "things": [thing(1, hp=hp), thing(2)]})
    return "\n".join(json.dumps(line) for line in lines) + "\n"


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "trips.jsonl"

    def test_a_clean_run(self):
        self.path.write_text(run_lines(100), encoding="utf-8")
        judged = place_trips.judge_run(place_trips.read_run(self.path))
        self.assertEqual((judged[0]["trips"], judged[0]["clean"], judged[0]["things"]), (100, 100, 2))
        self.assertTrue(place_trips.run_is_clean(judged))

    def test_a_trip_that_differs_and_one_refused_and_the_drift(self):
        self.path.write_text(run_lines(5, wear_on=2, refuse=4), encoding="utf-8")
        judged = place_trips.judge_run(place_trips.read_run(self.path))[0]
        self.assertEqual((judged["clean"], [d["trip"] for d in judged["differing"]]), (3, [2]))
        self.assertEqual(judged["refused"], [{"trip": 4, "why": "a fire is burning"}])
        self.assertEqual([d["change"] for d in judged["drift"]], ["changed"])
        self.assertFalse(place_trips.run_is_clean([judged]))

    def test_a_folder_of_prints_and_a_missing_half(self):
        folder = Path(self.tmp.name) / "prints"
        folder.mkdir()
        (folder / "001-before.json").write_text(json.dumps({"place": "deck", "trip": 1, "taken": "before", "things": [thing(1)]}))
        judged = place_trips.judge_run(place_trips.read_run(folder))[0]
        self.assertEqual(judged["refused"], [{"trip": 1, "why": "its after print is missing"}])

    def test_the_command_exits_one_when_a_trip_differs(self):
        self.path.write_text(run_lines(3, wear_on=1), encoding="utf-8")
        out = io.StringIO()
        self.assertEqual(place_trips.main(["runs", str(self.path)], out), place_trips.EXIT_DIFFERS)
        self.assertIn("1 trip(s) differ (1 changed)", out.getvalue())
        self.path.write_text(run_lines(3), encoding="utf-8")
        out = io.StringIO()
        self.assertEqual(place_trips.main(["runs", str(self.path), "--json"], out), place_trips.EXIT_OK)
        self.assertTrue(json.loads(out.getvalue())["data"]["clean"])

    def test_compare_by_command(self):
        before, after = Path(self.tmp.name) / "b.json", Path(self.tmp.name) / "a.json"
        before.write_text(json.dumps({"place": "deck", "things": [thing(1)]}))
        after.write_text(json.dumps({"place": "deck", "things": []}))
        out = io.StringIO()
        self.assertEqual(place_trips.main(["compare", str(before), str(after)], out), place_trips.EXIT_DIFFERS)
        self.assertIn("| 1 | missing | Steel | was at 1,1 |", out.getvalue())
        self.assertEqual(place_trips.main(["compare", str(before), str(Path(self.tmp.name) / "none.json")], io.StringIO()),
                         place_trips.EXIT_USAGE)


def snap(name, tick, *places, seen=None):
    return {"name": name, "tick": tick, "places": list(places), "seen": seen or {}}


def room(state, held=(), written=None, since=None, name="cabin"):
    return {"name": name, "kind": "room", "state": state, "away": state == "closed", "since": since, "held": list(held),
            "written": len(held) if written is None and state == "closed" else written}


class HistoryTests(unittest.TestCase):
    def found(self, *snapshots):
        return place_trips.history(place_trips.read_history(list(snapshots)))

    def test_a_room_closed_and_opened_with_everything_still_there(self):
        found = self.found(snap("B", 200, room("open"), seen={"a": 1, "b": 1}),
                           snap("A", 100, room("closed", ["a", "b"], since=50), seen={"a": 1, "b": 1}))
        self.assertEqual(found["findings"], [])
        line = found["places"][0]
        self.assertEqual([r["save"] for r in line["rows"]], ["A", "B"])   # oldest first, by tick
        self.assertEqual((line["wentAway"], line["longestAway"]), (1, 50))

    def test_faults_count_twice_left_and_gone(self):
        found = self.found(
            snap("1", 100, room("closed", ["a", "b", "c"], since=90), room("closed", ["p"], since=10, name="hold"),
                 seen={"a": 1, "b": 2, "c": 1, "p": 1}),
            snap("2", 200, room("closed", ["a"], written=3, since=90), seen={"a": 1, "b": 1, "c": 0, "p": 0}))
        what = [(f["save"], f["what"], f["place"]) for f in found["findings"]]
        self.assertIn(("1", "twice", "cabin"), what)
        self.assertIn(("2", "count", "cabin"), what)
        self.assertIn(("2", "left", "cabin"), what)
        self.assertIn(("2", "gone", "hold"), what)
        left = next(f for f in found["findings"] if f["what"] == "left")
        self.assertEqual(left["ids"], ["b", "c"])
        self.assertIn("1 of them now elsewhere", left["text"])

    def test_a_thing_unseen_after_opening_is_worth_a_look_not_a_fault(self):
        found = self.found(snap("1", 100, room("closed", ["meal"], since=90), seen={"meal": 1}),
                           snap("2", 200, room("open"), seen={"meal": 0}))
        self.assertEqual([(f["level"], f["what"]) for f in found["findings"]], [("look", "unseen")])

    def test_reopened_and_closed_again_between_saves_is_no_leaving(self):
        found = self.found(snap("1", 100, room("closed", ["a", "b"], since=90), seen={"a": 1, "b": 1}),
                           snap("2", 200, room("closed", ["a"], since=150), seen={"a": 1, "b": 1}))
        self.assertEqual(found["findings"], [])
        self.assertEqual(found["places"][0]["wentAway"], 2)

    def test_the_command_reads_a_snapshot_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            path.write_text(json.dumps({"snapshots": [snap("1", 0, room("closed", ["a"], since=0), seen={"a": 2})]}))
            out = io.StringIO()
            self.assertEqual(place_trips.main(["history", str(path), "--ticks-per-day", "60000"], out), place_trips.EXIT_DIFFERS)
            self.assertIn("also elsewhere in the save: a", out.getvalue())


class GameRunTripsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        kind = {"name": "round-trip", "mods": ["all"], "save": True, "trips": [{"key": "cabins", "select": "cabin", "times": 4},
                                                                               {"key": "camps", "select": "place"}]}
        (self.root / "config" / "game-runs.json").write_text(json.dumps(dict(CONFIG, kinds=[*CONFIG["kinds"], kind])))
        (self.root / "config" / "products.json").write_text(json.dumps(PRODUCTS))
        self.environ = {"PHOBOS_MODKIT_CACHE": str(Path(self.tmp.name) / "cache")}
        self.game = FakeSavingGame(Path(self.tmp.name) / "game-place")
        patcher = mock.patch.object(game_runs, "installed_now", side_effect=lambda root, environ=None: {"PhobosFramework": "1 x"})
        patcher.start()
        self.addCleanup(patcher.stop)
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)

    def take(self, trips_text):
        def runner(command, **options):
            value = next(a for a in command if a.startswith("-dthorga-run="))[len("-dthorga-run="):]
            kind, folder = value.split(":", 1)
            self.request = Path(folder, "request.txt").read_text(encoding="utf-8")
            (self.game.logs / "Player.log").write_text("INFO|Loaded\n", encoding="utf-8")
            Path(folder, "screens.json").write_text(json.dumps({"save": "DthorgaRun", "loaded": True, "taken": [], "passed": []}))
            if trips_text is not None:
                Path(folder, game_trips.TRIPS_FILE).write_text(trips_text, encoding="utf-8")
            Path(folder, "run.json").write_text(json.dumps({"kind": kind, "mods": ["a"]}))
        return game_runs.take(self.root, "round-trip", None, True, self.environ, runner=runner, running=lambda names: set(),
                              adapter=self.game)

    def test_the_request_asks_for_each_trip_and_a_clean_cabin_run_finds_only_the_empty_select(self):
        result = self.take(run_lines(4))
        self.assertIn("trip\tcabins\tselect=cabin\ttimes=4\n", self.request)
        self.assertIn("trip\tcamps\tselect=place\ttimes=100\n", self.request)
        self.assertEqual(result["trips"]["places"][0]["clean"], 4)
        self.assertEqual([f["id"] for f in result["findings"]], ["trip-camps-nothing"])

    def test_a_changed_trip_and_no_file_are_findings(self):
        result = self.take(run_lines(4, wear_on=3))
        self.assertIn("trip-differs", [f["id"] for f in result["findings"]])
        self.assertIn("trip 3: changed 1 (Steel)", next(f for f in result["findings"] if f["id"] == "trip-differs")["headline"])
        result = self.take(None)
        self.assertIn("trips-not-written", [f["id"] for f in result["findings"]])

    def test_trips_need_a_save_and_a_key(self):
        with self.assertRaisesRegex(game_trips.TripsConfigError, "needs a key"):
            game_trips.trips_of({"trips": [{"select": "cabin"}]})
        with self.assertRaisesRegex(game_trips.TripsConfigError, "times"):
            game_trips.trips_of({"trips": [{"key": "a", "select": "cabin", "times": 0}]})


ROOMS = """    </maps>
    <components>
      <li Class="Example.GameComponent_Rooms">
        <Rooms_Ledgers>
          <li>
            <Room_Host>Thing_Boat9</Room_Host>
            <Room_Key>deck</Room_Key>
            <Room_Closed>{closed}</Room_Closed>
            <Room_ClosedAt>3600000</Room_ClosedAt>
            <Room_HeldCount>{count}</Room_HeldCount>
            <Room_Held>
              <innerList>
{held}
              </innerList>
            </Room_Held>
          </li>
        </Rooms_Ledgers>
      </li>
    </components>
  </game>"""
HELD = """                <li Class="ThingWithComps">
                  <def>{def_}</def>
                  <id>{id_}</id>
                  <stackCount>1</stackCount>
                </li>"""
PLACES = {"schemaVersion": 1, "places": [
    {"kind": "room", "select": {"component": "Example.GameComponent_Rooms", "list": "Rooms_Ledgers"},
     "name": ["Room_Host", "Room_Key"], "state": "Room_Closed", "away": ["True"], "states": {"True": "closed", "False": "open"},
     "since": "Room_ClosedAt", "held": "Room_Held/innerList/li[*]/id", "written": "Room_HeldCount"}]}


@needs_indexer
class RimWorldHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saves = Path(self.tmp.name) / "Saves"
        self.cache = Path(self.tmp.name) / "cache"
        self.saves.mkdir()
        self.places = Path(self.tmp.name) / "place-trips.json"
        self.places.write_text(json.dumps(PLACES), encoding="utf-8")

    def tearDown(self):
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()

    def save(self, name, ticks, held, count, closed="True"):
        text = (FIXTURES / "rimworld" / "Example.rws").read_text(encoding="utf-8")
        text = text.replace("<ticksGame>3720000</ticksGame>", f"<ticksGame>{ticks}</ticksGame>")
        body = "\n".join(HELD.format(def_=d, id_=i) for d, i in held)
        text = text.replace("    </maps>\n  </game>", ROOMS.format(closed=closed, count=count, held=body))
        (self.saves / f"{name}.rws").write_text(text, encoding="utf-8")

    def run_main(self, *args):
        out = io.StringIO()
        code = save_main(["places", "--saves", str(self.saves), "--cache", str(self.cache), "--places", str(self.places), *args],
                         environ=ONLY_INDEXER, out=out)
        return code, out.getvalue()

    def test_a_ledger_followed_through_two_saves_finds_what_left_while_closed(self):
        self.save("Run-1", 3720000, [("Steel", "Steel501"), ("MealSimple", "MealSimple502")], 2)
        self.save("Run-2", 3780000, [("Steel", "Steel501")], 2)
        code, text = self.run_main("--json")
        self.assertEqual(code, SAVE_OK)
        data = json.loads(text)["data"]
        self.assertEqual([s["name"] for s in data["snapshots"]], ["Run-1", "Run-2"])
        self.assertEqual(data["places"][0]["name"], "Thing_Boat9 deck")
        what = sorted((f["save"], f["what"]) for f in data["findings"])
        self.assertEqual(what, [("Run-2", "count"), ("Run-2", "left")])
        self.assertEqual(next(f for f in data["findings"] if f["what"] == "left")["ids"], ["MealSimple502"])

    def test_a_held_thing_also_on_the_map_is_in_two_places(self):
        self.save("Run-1", 3720000, [("Steel", "Steel101")], 1)   # the fixture's map already holds Steel101
        code, text = self.run_main()
        self.assertEqual(code, SAVE_OK)
        self.assertIn("also elsewhere in the save: Steel101", text)

    def test_no_places_file_is_said_in_words(self):
        self.save("Run-1", 3720000, [], 0)
        with self.assertRaises(save_places.PlacesError):
            save_places.places_files(None, {"PHOBOS_GAMES": str(Path(self.tmp.name) / "none.json")}, cwd=self.tmp.name)


if __name__ == "__main__":
    unittest.main()
