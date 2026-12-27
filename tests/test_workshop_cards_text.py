"""`workshop-cards text` and `write-text` (1.252.0): each grid and facts card's words, written as text under its picture on the
page, from the card list alone. On a made-up repository; the cache is a temporary folder."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import workshop_cards, workshop_cards_text

BASE = "https://example.invalid/page/images"
PAGE = """[h1]Sample[/h1]

[h2]What it does[/h2]
[img]{base}/grid.png[/img]
A caption the author wrote.
[h3]Old parts[/h3]
[list]
[*][b]A:[/b] The first.
[/list]

[img]{base}/facts.png[/img]

[h2]Credits[/h2]
Nobody.
""".format(base=BASE)


class TextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sample-repo"
        self.cache = Path(self.temp.name) / "cache"
        (self.root / "art").mkdir(parents=True)
        (self.root / "page").mkdir()
        for name, colour in (("a", (200, 0, 0, 255)), ("b", (0, 200, 0, 255))):
            Image.new("RGBA", (4, 4), colour).save(self.root / "art" / f"{name}.png")
        self.cards = [{"name": "grid", "layout": "grid", "headline": "Parts", "tiles": [
                          {"label": "A", "line": "The first", "icon": "art/a.png"},
                          {"label": "B", "line": "The second!", "icon": "art/b.png"}]},
                      {"name": "facts", "layout": "facts", "headline": "Numbers", "facts": [
                          {"label": "typed things", "figure": "7"},
                          {"label": "counted pictures", "count": {"files": "art/*.png"}}]}]
        self.write_list()
        (self.root / "page" / "page.bbcode").write_text(PAGE, encoding="utf-8", newline="")
        patch = mock.patch.dict(os.environ, {"PHOBOS_MODKIT_CACHE": str(self.cache)})
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        self.temp.cleanup()

    def write_list(self):
        (self.root / "page" / "cards.json").write_text(json.dumps({"folder": "images", "cards": self.cards}), encoding="utf-8")

    def page(self):
        return (self.root / "page" / "page.bbcode").read_text(encoding="utf-8")

    def run_cards(self, *arguments):
        out = io.StringIO()
        code = workshop_cards.main([*arguments, "--root", str(self.root), "--json", "--no-redact"], out=out)
        return code, json.loads(out.getvalue())["data"]

    def test_a_twin_is_made_from_the_card_alone(self):
        grid, facts = self.cards
        self.assertEqual(workshop_cards_text.twin(grid), [
            "[h3]Parts[/h3]", "[list]", "[*][b]A:[/b] The first.", "[*][b]B:[/b] The second!", "[/list]"])
        self.assertEqual(workshop_cards_text.twin(facts, self.root), [
            "[h3]Numbers[/h3]", "[list]", "[*][b]7[/b] typed things.", "[*][b]2[/b] counted pictures.", "[/list]"])
        self.assertIsNone(workshop_cards_text.twin({"name": "h", "layout": "header", "title": "T", "source": "art/a.png"}))

    def test_text_reports_what_differs_and_what_is_missing(self):
        code, data = self.run_cards("text", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        self.assertEqual(data["page"], "page/page.bbcode")
        self.assertEqual(data["cards"]["grid"]["state"], "differs")
        self.assertEqual(data["cards"]["grid"]["onPage"][0], "[h3]Old parts[/h3]")
        self.assertEqual(data["cards"]["facts"]["state"], "missing")

    def test_write_text_replaces_one_twin_and_adds_the_other_keeping_the_caption(self):
        code, data = self.run_cards("write-text", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        self.assertEqual(data["written"], ["grid", "facts"])
        page = self.page()
        self.assertIn(f"[img]{BASE}/grid.png[/img]\nA caption the author wrote.\n[h3]Parts[/h3]\n[list]\n"
                      "[*][b]A:[/b] The first.\n[*][b]B:[/b] The second!\n[/list]\n", page)
        self.assertIn(f"[img]{BASE}/facts.png[/img]\n[h3]Numbers[/h3]\n", page)
        self.assertNotIn("Old parts", page)
        self.assertTrue(page.endswith("[h2]Credits[/h2]\nNobody.\n"))
        code, again = self.run_cards("write-text", "--list", "page/cards.json")
        self.assertEqual((again["changed"], again["written"], again["unchanged"]), (False, [], ["grid", "facts"]))
        code, read = self.run_cards("text", "--list", "page/cards.json")
        self.assertEqual({entry["state"] for entry in read["cards"].values()}, {"same"})

    def test_a_crlf_page_keeps_its_line_endings(self):
        (self.root / "page" / "page.bbcode").write_bytes(PAGE.replace("\n", "\r\n").encode("utf-8"))
        self.run_cards("write-text", "--list", "page/cards.json", "--card", "grid")
        raw = (self.root / "page" / "page.bbcode").read_bytes()
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertIn(b"[h3]Parts[/h3]\r\n", raw)

    def test_a_long_lead_is_reported_by_check_and_refused_when_written(self):
        self.cards[0]["tiles"][0]["label"] = "A" * 49
        self.write_list()
        before = self.page()
        code, data = self.run_cards("write-text", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("longer than 48", data["refusal"])
        self.assertEqual(self.page(), before)
        code, checked = self.run_cards("check", "--list", "page/cards.json")
        grid = {c["card"]: c for c in checked["lists"][0]["cards"]}["grid"]
        kinds = [f["kind"] for f in grid["findings"]]
        self.assertIn("lead-too-long", kinds)
        self.assertIn("text-differs", kinds)
        self.assertEqual(grid["text"]["state"], "differs")
        self.assertEqual(checked["totals"]["textToWrite"], 2)

    def test_a_picture_the_page_does_not_show_is_left_to_its_author(self):
        (self.root / "page" / "page.bbcode").write_text(PAGE.replace(f"[img]{BASE}/facts.png[/img]\n", ""), encoding="utf-8")
        code, data = self.run_cards("write-text", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        self.assertEqual(data["notShown"], ["facts"])
        self.assertNotIn("Numbers", self.page())
        code, checked = self.run_cards("check", "--list", "page/cards.json")
        facts = {c["card"]: c for c in checked["lists"][0]["cards"]}["facts"]
        self.assertIn("not-on-page", [f["kind"] for f in facts["findings"]])

    def test_a_card_with_no_twin_is_refused_by_name(self):
        code, data = self.run_cards("write-text", "--list", "page/cards.json", "--card", "nobody")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("nobody", data["refusal"])

    def test_accept_writes_the_twin_with_the_picture(self):
        code, data = self.run_cards("draw", "--list", "page/cards.json", "--preview")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        code, data = self.run_cards("accept", "--list", "page/cards.json", "--card", "grid")
        self.assertEqual(code, workshop_cards.EXIT_OK, data)
        self.assertEqual(data["text"]["written"], ["grid"])
        self.assertIn("[*][b]B:[/b] The second!", self.page())
        self.assertNotIn("Numbers", self.page())  # Only the accepted card's text.

    def section(self, **more):
        return {"name": "scene", "layout": "section", "source": "art/a.png", "headline": "On the road", **more}

    def test_a_section_cards_points_are_its_twin(self):
        card = self.section(points=["Tow a trailer", {"label": "Air brakes", "line": "Idle a while first!"}])
        self.assertEqual(workshop_cards_text.twin(card), [
            "[h3]On the road[/h3]", "[list]", "[*]Tow a trailer.", "[*][b]Air brakes:[/b] Idle a while first!", "[/list]"])
        self.assertEqual(workshop_cards_text.leads(card), ["Air brakes"])
        self.assertIsNone(workshop_cards_text.twin(self.section()))  # With no points its words stay prose, by hand.

    def test_points_are_written_under_a_section_picture_and_leave_it_current(self):
        self.cards.append(self.section(points=["Tow a trailer"]))
        self.write_list()
        (self.root / "page" / "page.bbcode").write_text(
            PAGE.replace("[h2]Credits[/h2]", f"[img]{BASE}/scene.jpg[/img]\n\n[h2]Credits[/h2]"), encoding="utf-8", newline="")
        self.run_cards("draw", "--list", "page/cards.json")
        code, data = self.run_cards("write-text", "--list", "page/cards.json", "--card", "scene")
        self.assertEqual((code, data["written"]), (workshop_cards.EXIT_OK, ["scene"]), data)
        self.assertIn(f"[img]{BASE}/scene.jpg[/img]\n[h3]On the road[/h3]\n[list]\n[*]Tow a trailer.\n[/list]\n", self.page())
        self.cards[-1]["points"].append({"label": "Hills", "line": "Slow the laden"})
        self.write_list()
        code, checked = self.run_cards("check", "--list", "page/cards.json")
        scene = {c["card"]: c for c in checked["lists"][0]["cards"]}["scene"]
        kinds = [f["kind"] for f in scene["findings"]]
        self.assertIn("text-differs", kinds)
        self.assertNotIn("words-changed", kinds)  # Points are not drawn, so the picture is still the card's.
        self.assertFalse(scene["stale"])

    def test_points_are_refused_where_they_cannot_go_or_are_not_whole(self):
        for card, said in ((dict(self.cards[0], points=["x"]), "only section and shot cards take points"),
                           ({"name": "s", "layout": "shot", "source": "art/a.png", "points": ["x"]}, "needs a headline"),
                           (self.section(points=[]), "at least one point"),
                           (self.section(points=[{"label": "L"}]), "each point is words, or a label and a line"),
                           (self.section(points=["  "]), "each point is words, or a label and a line")):
            self.cards = [card]
            self.write_list()
            code, data = self.run_cards("text", "--list", "page/cards.json")
            self.assertEqual(code, workshop_cards.EXIT_REFUSED, card)
            self.assertIn(said, data["refusal"])

    def test_a_hand_written_section_after_a_blank_line_is_never_a_cards_text(self):
        hand = "[h3]By hand[/h3]\n[list]\n[*]The author's own.\n[/list]\n"
        self.cards.append(self.section(points=["Tow a trailer"]))
        self.write_list()
        (self.root / "page" / "page.bbcode").write_text(
            PAGE.replace("[h2]Credits[/h2]", f"[img]{BASE}/scene.jpg[/img]\n\n{hand}\n[h2]Credits[/h2]"), encoding="utf-8", newline="")
        code, read = self.run_cards("text", "--list", "page/cards.json")
        self.assertEqual(read["cards"]["scene"]["state"], "missing")  # Not "differs": the section is not the card's.
        self.run_cards("write-text", "--list", "page/cards.json", "--card", "scene")
        self.assertIn(f"[img]{BASE}/scene.jpg[/img]\n[h3]On the road[/h3]\n[list]\n[*]Tow a trailer.\n[/list]\n\n{hand}", self.page())
        # A card's own headline past a blank line is still its text, so a page laid out that way is not given a second copy.
        (self.root / "page" / "page.bbcode").write_text(
            PAGE.replace("[h2]Credits[/h2]", f"[img]{BASE}/scene.jpg[/img]\n\n[h3]On the road[/h3]\n[list]\n[*]Old.\n[/list]\n"
                                             "\n[h2]Credits[/h2]"), encoding="utf-8", newline="")
        code, read = self.run_cards("text", "--list", "page/cards.json")
        self.assertEqual(read["cards"]["scene"]["state"], "differs")

    def test_a_page_outside_the_repository_is_refused(self):
        spec = {"folder": "images", "page": "../../elsewhere.bbcode", "cards": self.cards}
        (self.root / "page" / "cards.json").write_text(json.dumps(spec), encoding="utf-8")
        code, data = self.run_cards("text", "--list", "page/cards.json")
        self.assertEqual(code, workshop_cards.EXIT_REFUSED)
        self.assertIn("not inside the repository", data["refusal"])


if __name__ == "__main__":
    unittest.main()
