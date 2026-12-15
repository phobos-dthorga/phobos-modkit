"""`workshop-cards gaps`, `request` and `fill` (1.253.0): tiles with no picture sent to a night run, and their picks taken back.
On a made-up repository with a made-up game's night settings."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import workshop_cards

NIGHT = {"requests": "art/requests", "file": "night-{night}-pages.json", "name": "n{night}-{slug}",
         "tries": "art/generated/{name}/{name}-[0-9]*.png", "shipsAs": "{folder}/pictures/{slug}.png", "references": 1,
         "fallbackReferences": ["art/fallback.png"],
         "entry": {"engine": "local", "width": 512, "height": 512, "seeds": ["{night}01", 7]},
         "prompt": "house, {Subject}. In the house style."}


class NightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        for folder in ("art/requests", "page", "config"):
            (self.root / folder).mkdir(parents=True)
        for name in ("a", "fallback"):
            Image.new("RGBA", (4, 4), (200, 0, 0, 255)).save(self.root / "art" / f"{name}.png")
        self.cards = [{"name": "grid", "layout": "grid", "headline": "Parts", "tiles": [
            {"label": "A", "line": "Has one", "icon": "art/a.png"},
            {"label": "Coast station", "line": "No picture"},
            {"label": "Held towns", "line": "No picture either"}]}]
        (self.root / "page" / "cards.json").write_text(json.dumps({"cards": self.cards}), encoding="utf-8")
        (self.root / "config" / "workshop-night.json").write_text(json.dumps(NIGHT), encoding="utf-8")

    def run_cards(self, *arguments, stdin=None):
        out = io.StringIO()
        buffer = io.BytesIO(json.dumps(stdin).encode("utf-8") if stdin is not None else b"")
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=buffer)):
            code = workshop_cards.main([*arguments, "--root", str(self.root), "--list", "page/cards.json", "--json",
                                        "--no-redact"], out=out)
        return code, json.loads(out.getvalue())["data"]

    def gaps(self):
        return {tile["label"]: tile for tile in self.run_cards("gaps")[1]["tiles"]}

    def ask(self, *tiles, night=None):
        return self.run_cards("request", "--stdin", stdin={"night": night, "tiles": [
            {"card": "grid", "label": label, "subject": subject} for label, subject in tiles]})

    def test_tiles_with_no_picture_are_gaps_and_a_request_goes_to_the_next_night(self):
        code, data = self.run_cards("gaps")
        self.assertEqual(code, 0)
        self.assertEqual([t["label"] for t in data["tiles"]], ["Coast station", "Held towns"])
        self.assertEqual(data["counts"]["gap"], 2)
        self.assertEqual(data["nextNight"], 1)
        self.assertEqual(data["tiles"][0]["references"], ["art/a.png"])

    def test_a_request_writes_each_tile_in_the_game_style_and_is_then_waiting(self):
        (self.root / "art" / "requests" / "night-4-other.json").write_text("[]", encoding="utf-8")
        code, data = self.ask(("Coast station", "a small white hut with a tall thin mast on grey rocks"))
        self.assertEqual(code, 0, data)
        self.assertEqual(data["night"], 5)
        entry = json.loads((self.root / data["file"]).read_text(encoding="utf-8"))[0]
        self.assertEqual(entry["name"], "n5-coast-station")
        self.assertEqual(entry["prompt"], "house, A small white hut with a tall thin mast on grey rocks. In the house style.")
        self.assertEqual(entry["seeds"], [501, 7])
        self.assertEqual(entry["art_plan"]["ships_as"], "page/pictures/coast-station.png")
        self.assertEqual(entry["art_plan"]["tile"], {"list": "page/cards.json", "card": "grid", "label": "Coast station"})
        self.assertEqual(self.gaps()["Coast station"]["state"], "waiting")
        code, data = self.ask(("Coast station", "a small white hut with a tall thin mast on grey rocks"))
        self.assertEqual(code, 3)
        self.assertIn("not asked twice", data["refusal"])

    def test_a_subject_must_say_what_is_seen(self):
        for subject in ("", "hut", "Coast station."):
            code, data = self.ask(("Coast station", subject))
            self.assertEqual(code, 3, subject)
        self.assertEqual(list((self.root / "art" / "requests").iterdir()), [])

    def test_a_hand_written_entry_is_matched_by_its_words_and_kept(self):
        written = [{"name": "n9-by-hand", "subject": "towns", "art_plan": {
            "for": 'page/cards.json, the tile "Held towns"', "how_it_ships": "exported to page/pictures/towns.png"}}]
        path = self.root / "art" / "requests" / "night-9-pages.json"
        path.write_text(json.dumps(written), encoding="utf-8")
        self.assertEqual(self.gaps()["Held towns"]["state"], "waiting")
        self.assertEqual(self.gaps()["Held towns"]["shipsAs"], "page/pictures/towns.png")
        code, data = self.ask(("Coast station", "a small white hut with a tall mast"), night=9)
        self.assertEqual(code, 0, data)
        entries = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(entries[0], written[0])
        self.assertEqual([e["name"] for e in entries], ["n9-by-hand", "n9-coast-station"])

    def test_a_night_that_has_run_takes_no_more(self):
        self.ask(("Held towns", "three small grey houses behind a wall"), night=2)
        tries = self.root / "art" / "generated" / "n2-held-towns"
        tries.mkdir(parents=True)
        Image.new("RGBA", (4, 4)).save(tries / "n2-held-towns-201.png")
        Image.new("RGBA", (4, 4)).save(tries / "n2-held-towns-sheet.png")
        tile = self.gaps()["Held towns"]
        self.assertEqual((tile["state"], tile["tries"]), ("tried", 1))
        self.assertEqual(tile["tryFiles"], ["art/generated/n2-held-towns/n2-held-towns-201.png"])
        self.assertIsNone(tile["pick"])
        (self.root / "config" / "picks.json").write_text(json.dumps({"schemaVersion": 1, "picks": [
            {"id": "n2-held-towns", "title": "Held towns", "kind": "picture", "tries": [
                {"id": "201", "label": "201", "path": str(tries / "n2-held-towns-201.png")}]}]}), encoding="utf-8")
        self.assertEqual(self.gaps()["Held towns"]["pick"], "n2-held-towns")
        code, data = self.ask(("Coast station", "a small white hut with a tall mast"), night=2)
        self.assertEqual(code, 3)
        self.assertIn("night 3", data["refusal"])

    def test_a_tile_whose_tries_were_all_declined_is_asked_again_in_new_words(self):
        """1.262.0: "none of these" on the Picks page makes the tile declined, and a later night may ask for it again."""
        from phobos_modkit import picks
        environ = {"PHOBOS_PICKS": str(Path(self.temp.name) / "answers")}
        patch = mock.patch.dict("os.environ", environ)
        patch.start()
        self.addCleanup(patch.stop)
        self.ask(("Held towns", "three small grey houses behind a wall"), night=2)
        tries = self.root / "art" / "generated" / "n2-held-towns"
        tries.mkdir(parents=True)
        Image.new("RGBA", (4, 4)).save(tries / "n2-held-towns-201.png")
        (self.root / "config" / "picks.json").write_text(json.dumps({"schemaVersion": 1, "picks": [
            {"id": "n2-held-towns", "title": "Held towns", "kind": "picture", "tries": [
                {"id": "201", "label": "201", "path": str(tries / "n2-held-towns-201.png")}]}]}), encoding="utf-8")
        code, data = self.ask(("Held towns", "three grey houses behind a stone wall with a flag"))
        self.assertEqual(code, 3)
        self.assertIn("not asked twice", data["refusal"])
        picks.answer(self.root, "n2-held-towns", "none", words="needs a flag", environ=environ)
        tile = self.gaps()["Held towns"]
        self.assertEqual((tile["state"], tile["declinedWords"]), ("declined", "needs a flag"))
        code, data = self.ask(("Held towns", "three small grey houses behind a wall"))
        self.assertEqual(code, 3)
        self.assertIn("new words", data["refusal"])
        code, data = self.ask(("Held towns", "three grey houses behind a stone wall with a flag"))
        self.assertEqual((code, data["night"]), (0, 3), data)
        tile = self.gaps()["Held towns"]
        self.assertEqual((tile["state"], tile["entry"], tile["request"]), ("waiting", "n3-held-towns", "art/requests/night-3-pages.json"))
        self.assertTrue((self.root / "art" / "requests" / "night-2-pages.json").is_file())

    def test_the_latest_night_is_read_whatever_the_file_names_sort_as(self):
        for number in (9, 10):
            written = [{"name": f"n{number}-towns", "subject": f"towns {number}", "art_plan": {
                "for": 'page/cards.json, the tile "Held towns"', "how_it_ships": "exported to page/pictures/towns.png"}}]
            (self.root / "art" / "requests" / f"night-{number}-pages.json").write_text(json.dumps(written), encoding="utf-8")
        self.assertEqual(self.gaps()["Held towns"]["entry"], "n10-towns")

    def test_an_arrived_pick_is_filled_into_its_tile(self):
        self.ask(("Held towns", "three small grey houses behind a wall"))
        (self.root / "page" / "pictures").mkdir()
        Image.new("RGBA", (4, 4)).save(self.root / "page" / "pictures" / "held-towns.png")
        self.assertEqual(self.gaps()["Held towns"]["state"], "arrived")
        code, data = self.run_cards("fill")
        self.assertEqual(code, 0, data)
        self.assertEqual(data["filled"], [{"card": "grid", "label": "Held towns", "icon": "page/pictures/held-towns.png"}])
        tiles = json.loads((self.root / "page" / "cards.json").read_text(encoding="utf-8"))["cards"][0]["tiles"]
        self.assertEqual(tiles[2]["icon"], "page/pictures/held-towns.png")
        self.assertNotIn("Held towns", self.gaps())
        self.assertEqual(self.run_cards("fill")[1]["filled"], [])

    def test_without_night_settings_nothing_is_written(self):
        (self.root / "config" / "workshop-night.json").unlink()
        code, data = self.run_cards("gaps")
        self.assertEqual((code, data["settings"], data["counts"]["gap"]), (0, None, 2))
        code, data = self.ask(("Coast station", "a small white hut with a tall mast"))
        self.assertEqual(code, 3)
        self.assertIn("workshop-night.json", data["refusal"])


if __name__ == "__main__":
    unittest.main()
