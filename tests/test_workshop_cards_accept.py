"""`workshop-cards draw --preview` and `accept` (1.249.0): pictures drawn into the kit's own cache to look at, then put in place
only while each still matches its card. On a made-up repository; the cache is a temporary folder."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import workshop_cards


class AcceptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sample-repo"
        self.cache = Path(self.temp.name) / "cache"
        (self.root / "art").mkdir(parents=True)
        (self.root / "page").mkdir()
        for name, colour in (("a", (200, 0, 0, 255)), ("b", (0, 200, 0, 255))):
            Image.new("RGBA", (4, 4), colour).save(self.root / "art" / f"{name}.png")
        self.cards = [{"name": "grid", "layout": "grid", "headline": "Parts", "tiles": [
                          {"label": "A", "icon": "art/a.png"}, {"label": "B", "icon": "art/b.png"}]},
                      {"name": "facts", "layout": "facts", "headline": "Numbers", "facts": [{"label": "typed", "figure": "7"}]}]
        self.write()
        patch = mock.patch.dict(os.environ, {"PHOBOS_MODKIT_CACHE": str(self.cache)})
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        self.temp.cleanup()

    def write(self):
        (self.root / "page" / "cards.json").write_text(json.dumps({"folder": "images", "cards": self.cards}), encoding="utf-8")

    def run_cards(self, *arguments):
        out = io.StringIO()
        code = workshop_cards.main([*arguments, "--root", str(self.root), "--json", "--no-redact"], out=out)
        return code, json.loads(out.getvalue())["data"]

    def preview(self):
        code, data = self.run_cards("draw", "--list", "page/cards.json", "--preview")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        return data

    def test_a_preview_lands_in_the_cache_and_leaves_the_list_folder_alone(self):
        data = self.preview()
        folder = workshop_cards.preview_folder(self.root, "page/cards.json")
        self.assertTrue(str(folder).startswith(str(self.cache)))
        self.assertEqual({Path(p["file"]).parent for p in data["lists"][0]["pictures"]}, {folder})
        self.assertFalse((self.root / "page" / "images").exists())
        code, checked = self.run_cards("check", "--list", "page/cards.json")
        cards = {c["card"]: c for c in checked["lists"][0]["cards"]}
        self.assertEqual(cards["grid"]["title"], "Parts")
        self.assertEqual(cards["grid"]["preview"], str(folder / "grid.png"))
        self.assertIn("never-drawn", [f["kind"] for f in cards["grid"]["findings"]])

    def test_accept_puts_every_previewed_picture_and_record_in_place(self):
        self.preview()
        code, data = self.run_cards("accept", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        self.assertEqual([a["card"] for a in data["accepted"]], ["grid", "facts"])
        for name in ("grid.png", "grid.record.md", "facts.png", "facts.record.md"):
            self.assertTrue((self.root / "page" / "images" / name).is_file(), name)
        code, checked = self.run_cards("check", "--list", "page/cards.json")
        self.assertEqual(checked["totals"]["stale"], 0)

    def test_accept_one_card_only(self):
        self.preview()
        code, data = self.run_cards("accept", "--list", "page/cards.json", "--card", "facts")
        self.assertEqual([a["card"] for a in data["accepted"]], ["facts"])
        self.assertFalse((self.root / "page" / "images" / "grid.png").exists())

    def test_a_source_or_card_changed_since_the_preview_refuses_and_puts_nothing_in_place(self):
        self.preview()
        Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(self.root / "art" / "a.png")
        code, data = self.run_cards("accept", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("art/a.png changed since the preview was drawn", data["refusal"])
        self.assertFalse((self.root / "page" / "images").exists())
        self.preview()
        self.cards[1]["headline"] = "Figures"
        self.write()
        code, data = self.run_cards("accept", "--list", "page/cards.json")
        self.assertIn("facts: its card changed since the preview was drawn", data["refusal"])

    def test_nothing_previewed_or_an_unknown_card_is_refused_in_words(self):
        code, data = self.run_cards("accept", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("draw it with --preview first", data["refusal"])
        code, data = self.run_cards("accept", "--list", "page/cards.json", "--card", "nope")
        self.assertIn("no card in page/cards.json is named nope", data["refusal"])

    def test_a_new_preview_empties_the_old_one_first(self):
        self.preview()
        folder = workshop_cards.preview_folder(self.root, "page/cards.json")
        (folder / "old.png").write_bytes(b"left over")
        self.preview()
        self.assertFalse((folder / "old.png").exists())

    def test_preview_and_out_take_one_list_and_not_both(self):
        code, data = self.run_cards("draw", "--list", "page/cards.json", "--list", "page/cards.json", "--preview")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("--preview takes one card list", data["refusal"])


if __name__ == "__main__":
    unittest.main()
