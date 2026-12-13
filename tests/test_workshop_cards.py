"""workshop-cards: Workshop page pictures drawn from a card list, with records of their sources (1.241.0)."""
import io
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import workshop_cards


class WorkshopCardsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sample-repo"
        (self.root / "art").mkdir(parents=True)
        (self.root / "page").mkdir()
        Image.new("RGBA", (2, 2), (200, 200, 200, 255)).save(self.root / "art" / "Body.png")
        Image.new("RGBA", (2, 2), (255, 0, 0, 255)).save(self.root / "art" / "Bodym.png")
        load = Image.new("RGBA", (2, 2), (0, 0, 0, 0))
        load.putpixel((1, 1), (0, 0, 255, 255))
        load.save(self.root / "art" / "Load.png")
        Image.new("RGBA", (2, 2), (0, 0, 255, 255)).save(self.root / "art" / "part.png")
        Image.new("RGB", (64, 36), (40, 80, 120)).save(self.root / "art" / "scene.png")
        Image.new("RGBA", (16, 16), (214, 170, 92, 255)).save(self.root / "art" / "crest.png")

    def tearDown(self):
        self.temp.cleanup()

    def write(self, cards, crest=True):
        listing = {"folder": "images", "cards": cards}
        if crest:
            listing["crest"] = "art/crest.png"
        (self.root / "page" / "cards.json").write_text(json.dumps(listing), encoding="utf-8")
        return "page/cards.json"

    def run_main(self, *argv):
        out = io.StringIO()
        code = workshop_cards.main(["draw", "--root", str(self.root), *argv, "--json"], out=out)
        return code, json.loads(out.getvalue())

    def test_paint_tints_through_the_mask_and_lays_layers_over(self):
        cards = workshop_cards.Cards(self.root, self.write([{"name": "f", "layout": "facts", "headline": "H", "facts": [{"figure": "1", "label": "x"}]}]))
        picture = workshop_cards.painted(cards, {"colours": [[255, 0, 0], [255, 255, 255]],
                                                 "layers": [{"picture": "art/Body.png", "mask": "art/Bodym.png"},
                                                            {"picture": "art/Load.png"}]})
        self.assertEqual(picture.getpixel((0, 0)), (200, 0, 0, 255))
        self.assertEqual(picture.getpixel((1, 1)), (0, 0, 255, 255))

    def test_a_part_past_the_edge_grows_the_picture(self):
        cards = workshop_cards.Cards(self.root, self.write([{"name": "f", "layout": "facts", "headline": "H", "facts": [{"figure": "1", "label": "x"}]}]))
        Image.new("RGBA", (4, 4), (200, 200, 200, 255)).save(self.root / "art" / "Plane.png")
        picture = workshop_cards.painted(cards, {"colours": [[255, 255, 255], [255, 255, 255]],
                                                 "layers": [{"picture": "art/Plane.png"}],
                                                 "components": [{"path": "art/part.png", "centre": [0, 0.5], "size": [0.5, 0.5]}]})
        self.assertEqual(picture.size, (5, 4))
        self.assertEqual(picture.getpixel((0, 1)), (0, 0, 255, 255))

    def test_every_layout_draws_with_its_record(self):
        listing = self.write([
            {"name": "header", "layout": "header", "source": "art/scene.png", "title": "Weather", "line": "Forecasts"},
            {"name": "section", "layout": "section", "source": "art/scene.png", "headline": "Storms"},
            {"name": "shot", "layout": "shot", "source": "art/scene.png", "headline": "In the game", "box": [0, 0, 32, 18]},
            {"name": "grid", "layout": "grid", "headline": "Parts", "tiles": [
                {"label": "Icon", "line": "one file", "icon": "art/part.png"},
                {"label": "Truck", "paint": {"colours": [[255, 0, 0], [255, 255, 255]],
                                             "layers": [{"picture": "art/Body.png", "mask": "art/Bodym.png"}],
                                             "references": ["art/scene.png"]}},
                {"label": "Words only"}, {"label": "Fourth"}]},
            {"name": "facts", "layout": "facts", "headline": "Numbers", "facts": [{"figure": "3", "label": "machines"}]}])
        code, data = self.run_main("--list", listing, "--date", "2026-12-14")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        pictures = {p["card"]: p for p in data["data"]["lists"][0]["pictures"]}
        folder = self.root / "page" / "images"
        self.assertTrue((folder / "header.jpg").is_file())
        self.assertTrue((folder / "section.jpg").is_file())
        for name in ("shot", "grid", "facts"):
            self.assertTrue((folder / f"{name}.png").is_file())
        self.assertEqual((pictures["header"]["width"], pictures["header"]["height"]), (workshop_cards.WIDTH, workshop_cards.HEADER_HEIGHT))
        self.assertEqual(pictures["grid"]["height"], workshop_cards.TOP + 2 * workshop_cards.TILE_HEIGHT + 20)
        self.assertEqual([s["path"] for s in pictures["grid"]["sources"]],
                         ["art/part.png", "art/Body.png", "art/Bodym.png", "art/scene.png"])
        self.assertEqual(pictures["header"]["sources"][-1]["path"], "art/crest.png")
        record = (folder / "grid.record.md").read_text(encoding="utf-8")
        self.assertIn("workshop-cards draw`, 2026-12-14", record)
        self.assertIn("`page/cards.json`", record)
        self.assertIn(pictures["grid"]["sha256"], record)
        self.assertIn("none: drawn from the words", (folder / "facts.record.md").read_text(encoding="utf-8"))

    def test_out_draws_elsewhere_and_leaves_the_list_folder_alone(self):
        listing = self.write([{"name": "facts", "layout": "facts", "headline": "N", "facts": [{"figure": "1", "label": "x"}]}])
        elsewhere = Path(self.temp.name) / "look"
        code, _ = self.run_main("--list", listing, "--out", str(elsewhere))
        self.assertEqual(code, workshop_cards.EXIT_OK)
        self.assertTrue((elsewhere / "facts.png").is_file())
        self.assertFalse((self.root / "page" / "images").exists())

    def test_a_missing_source_is_refused_before_anything_is_drawn(self):
        listing = self.write([
            {"name": "facts", "layout": "facts", "headline": "N", "facts": [{"figure": "1", "label": "x"}]},
            {"name": "grid", "layout": "grid", "headline": "H", "tiles": [{"label": "Gone", "icon": "art/gone.png"}]}])
        code, data = self.run_main("--list", listing)
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("art/gone.png is not in the repository", data["data"]["refusal"])
        self.assertFalse((self.root / "page" / "images").exists())

    def test_bad_lists_are_refused_in_words(self):
        for cards, words in (([{"name": "a", "layout": "poster"}], "is not one of"),
                             ([{"name": "a", "layout": "grid", "headline": "H"}], "needs tiles"),
                             ([{"layout": "facts"}], "has no name"),
                             ([{"name": "a", "layout": "facts", "headline": "H", "facts": [{"label": "x"}]}], "a figure or a count"),
                             ([{"name": "a", "layout": "facts", "headline": "H", "facts": [{"label": "x", "count": {"files": "../up"}}]}], "stay inside"),
                             ([{"name": "a", "layout": "facts", "headline": "H", "facts": [{"figure": "1", "label": "x"}]},
                               {"name": "a", "layout": "facts", "headline": "H", "facts": [{"figure": "1", "label": "x"}]}], "two cards are named a")):
            code, data = self.run_main("--list", self.write(cards, crest=False))
            self.assertEqual(code, workshop_cards.EXIT_REFUSED, cards)
            self.assertIn(words, data["data"]["refusal"])

    def test_out_takes_one_list(self):
        code, data = self.run_main("--list", "a.json", "--list", "b.json", "--out", "x")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("one card list", data["data"]["refusal"])


if __name__ == "__main__":
    unittest.main()
