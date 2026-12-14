"""`workshop-cards save` and `pictures` (1.250.0): a card list written from a form only when it is whole and sound, and the pictures a
tile may take. On a made-up repository."""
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


class Stdin:
    def __init__(self, text):
        self.buffer = io.BytesIO(text.encode("utf-8"))


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sample-repo"
        textures = self.root / "mods" / "Base" / "Textures"
        textures.mkdir(parents=True)
        (self.root / "page").mkdir()
        for name in ("a", "b"):
            Image.new("RGBA", (4, 4), (200, 0, 0, 255)).save(textures / f"{name}.png")
        (self.root / "mods" / "Base" / "CHANGELOG.md").write_text("# Base\n", encoding="utf-8")
        (self.root / "mods" / "Base" / "About.xml").write_text("<x/>", encoding="utf-8")
        self.spec = {"changelog": "mods/Base/CHANGELOG.md", "folder": "images", "cards": [
            {"name": "grid", "layout": "grid", "headline": "Parts", "tiles": [
                {"label": "A", "line": "The first", "icon": "mods/Base/Textures/a.png"}]}]}
        (self.root / "page" / "cards.json").write_text(workshop_cards.list_text(self.spec), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def run_cards(self, *arguments, stdin=None):
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", stdin or Stdin("")):
            code = workshop_cards.main([*arguments, "--root", str(self.root), "--json", "--no-redact"], out=out)
        return code, json.loads(out.getvalue())["data"]

    def save(self, spec):
        return self.run_cards("save", "--list", "page/cards.json", "--stdin", stdin=Stdin(json.dumps(spec)))

    def written(self):
        return (self.root / "page" / "cards.json").read_text(encoding="utf-8")

    def test_a_sound_list_is_written_as_the_file_holds_lists(self):
        self.spec["cards"][0]["tiles"].append({"label": "B", "line": "The second", "icon": "mods/Base/Textures/b.png"})
        code, data = self.save(self.spec)
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        self.assertEqual((data["changed"], data["cards"]), (True, 1))
        self.assertEqual(self.written(), json.dumps(self.spec, indent=2, ensure_ascii=False) + "\n")

    def test_the_same_list_is_left_alone(self):
        code, data = self.save(self.spec)
        self.assertEqual((code, data["changed"]), (workshop_cards.EXIT_OK, False))

    def test_an_unsound_list_is_refused_and_nothing_written(self):
        before = self.written()
        for change, words in (
            (lambda s: s["cards"][0]["tiles"][0].update(icon="mods/Base/Textures/none.png"), "is not in the repository"),
            (lambda s: s["cards"][0]["tiles"][0].update(icon="../outside.png"), "is outside the repository"),
            (lambda s: s["cards"][0]["tiles"][0].update(icon="mods/Base/About.xml"), "is not a PNG or JPEG picture"),
            (lambda s: s["cards"][0].update(name="../escape"), "a card's name becomes its picture's file name"),
            (lambda s: s["cards"][0].pop("headline"), "needs headline"),
        ):
            spec = json.loads(json.dumps(self.spec))
            change(spec)
            code, data = self.save(spec)
            self.assertEqual(code, workshop_cards.EXIT_REFUSED, words)
            self.assertIn(words, data["refusal"])
            self.assertEqual(self.written(), before)

    def test_text_that_is_not_json_is_refused(self):
        code, data = self.run_cards("save", "--list", "page/cards.json", "--stdin", stdin=Stdin("{not json"))
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("is not JSON", data["refusal"])

    def test_pictures_offers_the_mods_own_from_beside_its_changelog(self):
        code, data = self.run_cards("pictures", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        self.assertEqual(data["folders"], ["mods/Base"])
        self.assertEqual([p["path"] for p in data["pictures"]], ["mods/Base/Textures/a.png", "mods/Base/Textures/b.png"])

    def test_pictures_takes_the_lists_own_folders_and_refuses_one_outside(self):
        self.spec["pictures"] = ["mods/Base/Textures"]
        (self.root / "page" / "cards.json").write_text(workshop_cards.list_text(self.spec), encoding="utf-8")
        code, data = self.run_cards("pictures", "--list", "page/cards.json")
        self.assertEqual(len(data["pictures"]), 2)
        self.spec["pictures"] = ["../"]
        (self.root / "page" / "cards.json").write_text(workshop_cards.list_text(self.spec), encoding="utf-8")
        code, data = self.run_cards("pictures", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("outside the repository", data["refusal"])


if __name__ == "__main__":
    unittest.main()
