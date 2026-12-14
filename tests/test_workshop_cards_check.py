"""workshop-cards check: which Workshop page pictures no longer match their card lists (1.242.0)."""
import io
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import workshop_cards, workshop_cards_check

CHANGELOG = """# Changelog

## [Unreleased]

## [0.3.0] - 2026-12-10 - Draft

- A third.

## [0.2.0] - 2026-12-05 - Draft

- A second.

## [0.1.0] - 2026-11-30 - Released

- The first.
"""


class WorkshopCardsCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sample-repo"
        for folder in ("art", "page", "defs"):
            (self.root / folder).mkdir(parents=True)
        for name, colour in (("a", (200, 0, 0, 255)), ("b", (0, 200, 0, 255)), ("c", (0, 0, 200, 255))):
            Image.new("RGBA", (4, 4), colour).save(self.root / "art" / f"{name}.png")
        for index in range(3):
            (self.root / "defs" / f"thing{index}.xml").write_text("<Defs><ThingDef/></Defs>", encoding="utf-8")
        (self.root / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
        self.cards = [
            {"name": "grid", "layout": "grid", "headline": "Parts", "tiles": [
                {"label": "A", "icon": "art/a.png"}, {"label": "B", "icon": "art/b.png"}, {"label": "Blank"}]},
            {"name": "facts", "layout": "facts", "headline": "Numbers", "facts": [
                {"label": "things", "count": {"files": "defs/*.xml"}},
                {"label": "typed", "figure": "7"}]}]

    def tearDown(self):
        self.temp.cleanup()

    def write(self, cards=None, **extra):
        listing = {"folder": "images", "cards": cards if cards is not None else self.cards, **extra}
        (self.root / "page" / "cards.json").write_text(json.dumps(listing), encoding="utf-8")
        return "page/cards.json"

    def draw(self, date="2026-12-08"):
        workshop_cards.draw(self.root, "page/cards.json", date=date)

    def checked(self):
        out = io.StringIO()
        code = workshop_cards.main(["check", "--root", str(self.root), "--json"], out=out)
        self.assertEqual(code, workshop_cards.EXIT_OK, out.getvalue())
        data = json.loads(out.getvalue())["data"]
        return data, {card["card"]: [f["kind"] for f in card["findings"]] for card in data["lists"][0]["cards"]}

    def test_a_fresh_drawing_matches_and_only_the_blank_tile_shows(self):
        self.write()
        self.draw()
        data, kinds = self.checked()
        self.assertEqual(kinds, {"grid": ["empty-tile"], "facts": []})
        self.assertEqual(data["totals"], {"pictures": 2, "stale": 0, "emptyTiles": 1, "typedFigures": 1, "textToWrite": 0,
                                          "untrackedWords": 0})

    def test_a_counted_figure_is_drawn_and_its_count_moving_is_seen(self):
        self.write()
        self.draw()
        record = (self.root / "page" / "images" / "facts.record.md").read_text(encoding="utf-8")
        self.assertIn(workshop_cards.COUNTED_LINE + '{"things": "3"}', record)
        (self.root / "defs" / "thing3.xml").write_text("<Defs/>", encoding="utf-8")
        _, kinds = self.checked()
        self.assertEqual(kinds["facts"], ["count-differs"])

    def test_a_typed_figure_beside_a_count_is_held_to_it(self):
        self.cards[1]["facts"][0]["figure"] = "5"
        self.write()
        self.draw()
        data, kinds = self.checked()
        self.assertEqual(kinds["facts"], ["count-differs"])
        self.assertIn("the card says 5, the count is now 3", data["lists"][0]["cards"][1]["findings"][0]["detail"])

    def test_pattern_counts_matches_in_the_files(self):
        self.assertEqual(workshop_cards.count_files(self.root, {"files": "defs/*.xml", "pattern": "<ThingDef"}), 3)

    def test_every_change_since_drawing_is_named(self):
        self.write()
        self.draw()
        Image.new("RGBA", (4, 4), (9, 9, 9, 255)).save(self.root / "art" / "a.png")          # a source changed
        self.cards[0]["tiles"][2]["icon"] = "art/c.png"                                        # a tile given a picture
        self.cards[1]["headline"] = "Numbers, now"                                             # words changed
        self.cards.append({"name": "new", "layout": "facts", "headline": "N", "facts": [{"figure": "1", "label": "x"}]})
        self.write()
        Image.new("RGB", (8, 8)).save(self.root / "page" / "images" / "gone.png")              # no card names it
        data, kinds = self.checked()
        self.assertEqual(kinds["grid"], ["source-changed", "sources-differ", "words-changed"])  # A new picture changes its entry too.
        self.assertEqual(kinds["facts"], ["words-changed"])
        self.assertEqual(kinds["new"], ["never-drawn"])
        self.assertEqual(kinds[None], ["no-card"])
        self.assertEqual(data["totals"]["stale"], 4)

    def test_a_picture_edited_by_hand_and_a_missing_source_and_record(self):
        self.write()
        self.draw()
        Image.new("RGB", (8, 8)).save(self.root / "page" / "images" / "grid.png")
        (self.root / "art" / "b.png").unlink()
        (self.root / "page" / "images" / "facts.record.md").unlink()
        data, kinds = self.checked()
        self.assertEqual(kinds["grid"], ["edited-after-drawing", "source-missing", "empty-tile"])
        self.assertEqual(kinds["facts"], ["no-record"])

    def test_versions_since_counts_the_mods_versions_dated_after_drawing(self):
        self.write(changelog="CHANGELOG.md")
        self.draw("2026-12-04")
        data, kinds = self.checked()
        self.assertIn("versions-since", kinds["facts"])
        detail = [f["detail"] for f in data["lists"][0]["cards"][1]["findings"] if f["kind"] == "versions-since"][0]
        self.assertEqual(detail, "2 versions dated after 2026-12-04, the newest 0.3.0")
        self.assertEqual(data["totals"]["stale"], 0, "versions since is a hint, not proof")

    def test_a_record_from_the_old_script_is_read_and_counted_as_untracked(self):
        self.write([{"name": "facts", "layout": "facts", "headline": "N", "facts": [{"figure": "1", "label": "x"}]}],
                   changelog="CHANGELOG.md")
        self.draw()
        record = self.root / "page" / "images" / "facts.record.md"
        picture_sha = workshop_cards.sha(self.root / "page" / "images" / "facts.png")
        record.write_text("# facts\n\n**Made.** Laid out by script (`scripts/art/workshop_cards.py`, 2026-12-08) for a Workshop page.\n\n"
                          f"- none: drawn from the words in the card list\n- `facts.png`: SHA-256 `{picture_sha}`\n", encoding="utf-8")
        data, kinds = self.checked()
        self.assertEqual(kinds["facts"], ["versions-since"])
        self.assertEqual(data["totals"]["untrackedWords"], 1)
        self.assertEqual(data["lists"][0]["cards"][0]["drawn"], "2026-12-08")

    def test_lists_are_found_outside_hidden_and_external_folders(self):
        self.write()
        for folder in (".local", "external/kit", "node_modules/x"):
            (self.root / folder).mkdir(parents=True)
            (self.root / folder / "cards.json").write_text("{}", encoding="utf-8")
        self.assertEqual(workshop_cards_check.find_lists(self.root), ["page/cards.json"])

    def test_markdown_names_the_findings(self):
        self.write()
        self.draw()
        out = io.StringIO()
        workshop_cards.main(["check", "--root", str(self.root)], out=out)
        text = out.getvalue()
        self.assertIn("# Workshop cards: 0 of 2 pictures out of date, 1 tiles without a picture", text)
        self.assertIn("| grid | empty-tile | Blank has no picture |", text)


if __name__ == "__main__":
    unittest.main()
