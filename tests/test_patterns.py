"""patterns: surfaces that repeat, drawn from a description and seamless by construction (1.329.0)."""
import copy
import io
import json
from pathlib import Path
import random
import tempfile
import unittest

from PIL import Image, ImageChops

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import patterns

STRIPES = {"kind": "stripes", "tile": [32, 32], "pitch": 4, "raised": 2.5, "edge": 0.5,
           "colours": {"raised": "#555555", "groove": "#2c2c2c", "light": "#666666", "shade": "#404040"}}
PLANKS = {"kind": "planks", "tile": [128, 64], "width": 16, "length": 64, "seam": 1, "edge": 0.75, "vary": 6, "streaks": 4, "seed": 3,
          "colours": {"plank": "#b67838", "seam": "#4a2a10", "light": "#c98a48", "streak": "#a66a2e"}}
TREAD = {"kind": "tread", "tile": [128, 128], "pitch": 8, "bar": [7, 2], "plate": [64, 64], "stagger": "half", "seam": 1.5, "edge": 1,
         "rivet": 1.5, "vary": 3, "seed": 1,
         "colours": {"plate": "#57575b", "bar": "#7a7a7e", "shade": "#3c3c40", "light": "#77777b", "seam": "#26262a"}}


def but(pattern, **changes):
    changed = copy.deepcopy(pattern)
    changed.update(changes)
    return changed


def same(a, b):
    return a.size == b.size and ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox() is None


def ramp():
    """A picture that grows lighter from left to right, so it cannot meet itself side by side."""
    picture = Image.new("RGB", (32, 32))
    for x in range(32):
        picture.paste((x * 8, x * 8, x * 8), (x, 0, x + 1, 32))
    return picture


class DrawTests(unittest.TestCase):
    def test_every_kind_meets_itself_at_its_edges(self):
        for pattern in (STRIPES, PLANKS, TREAD):
            with self.subTest(pattern["kind"]):
                tile = patterns.draw(pattern)
                self.assertEqual(tile.size, tuple(pattern["tile"]))
                self.assertTrue(all(found["meets"] for found in patterns.seam(tile).values()), patterns.seam(tile))

    def test_a_tile_twice_the_size_is_the_tile_laid_twice(self):
        # The strongest proof there is no seam: with nothing left to chance, the edge is drawn as any place inside is.
        for pattern in (STRIPES, but(TREAD, vary=0), but(PLANKS, vary=0, streaks=0, stagger="half")):
            with self.subTest(pattern["kind"]):
                wide, high = pattern["tile"]
                larger = patterns.draw(but(pattern, tile=[wide * 2, high * 2]))
                self.assertTrue(same(larger, patterns.laid(patterns.draw(pattern), 2, 2)))

    def test_what_crosses_one_edge_comes_in_at_the_other(self):
        canvas = patterns.Canvas((8, 8), (0, 0, 0))
        canvas.box(6, 6, 10, 10, (255, 255, 255))
        tile = canvas.finished()
        for spot in ((7, 7), (0, 0), (7, 0), (0, 7)):
            self.assertEqual(tile.getpixel(spot), (255, 255, 255))
        self.assertEqual(tile.getpixel((3, 3)), (0, 0, 0))

    def test_the_same_description_draws_the_same_picture_and_another_seed_another(self):
        self.assertTrue(same(patterns.draw(PLANKS), patterns.draw(copy.deepcopy(PLANKS))))
        self.assertFalse(same(patterns.draw(PLANKS), patterns.draw(but(PLANKS, seed=4))))

    def test_a_pattern_runs_down_or_across(self):
        down = patterns.draw(STRIPES)
        across = patterns.draw(but(STRIPES, runs="across"))
        self.assertTrue(same(across, down.transpose(Image.Transpose.TRANSPOSE)))

    def test_random_joints_keep_clear_of_the_next_row_and_across_the_edge(self):
        for seed in range(20):
            starts = patterns._starts(8, 64, "random", random.Random(seed))
            for a, b in zip(starts, starts[1:] + starts[:1]):
                apart = abs(a - b) % 64
                self.assertGreaterEqual(min(apart, 64 - apart), 64 / 5)


class ColourTests(unittest.TestCase):
    def test_a_grey_made_lighter_or_darker_takes_no_tint(self):
        for hundredth in range(-10, 11):
            red, green, blue = patterns.lighter((90, 90, 92), hundredth / 100)
            self.assertEqual((green - red, blue - red), (0, 2))
        self.assertEqual(patterns.lighter((0, 0, 0), 0.5), (0, 0, 0))


class RefusalTests(unittest.TestCase):
    def refused(self, pattern, *words):
        with self.assertRaises(patterns.PatternError) as caught:
            patterns.draw(pattern)
        for word in words:
            self.assertIn(word, str(caught.exception))

    def test_a_spacing_that_does_not_fit_names_the_nearest_that_do(self):
        self.refused(but(STRIPES, tile=[64, 64], pitch=7), "a pitch of 7 px does not fit", "6.4 or 7.11111 would")

    def test_a_tread_needs_an_even_count_since_its_bars_lean_by_turns(self):
        self.refused(but(TREAD, tile=[120, 128]), "an even number of times", "7.5 or 8.57143")

    def test_a_missing_or_unknown_colour_is_named(self):
        colours = dict(STRIPES["colours"])
        del colours["shade"]
        self.refused(but(STRIPES, colours=colours), "missing shade")
        self.refused(but(STRIPES, colours={**STRIPES["colours"], "glow": "#ffffff"}), "no colour named glow")
        self.refused(but(STRIPES, colours={**STRIPES["colours"], "shade": "grey"}), "the colour shade")

    def test_what_cannot_be_drawn_is_said_in_words(self):
        self.refused("stripes", "must be an object")
        self.refused({"kind": "grating"}, "'grating'", "stripes, planks, tread")
        self.refused(but(STRIPES, raised=4), "less than the pitch")
        self.refused(but(STRIPES, pich=4), "no measure named pich")
        self.refused(but(STRIPES, pitch="wide"), "pitch must be a number")
        self.refused(but(STRIPES, tile=[4096, 32]), "2048 at most")
        self.refused(but(PLANKS, stagger="third"), "divides by 3")
        self.refused(but(TREAD, plate=[64, 128]), "even number of rows")


class SourceTests(unittest.TestCase):
    """A made-up picture of boards: four rows, dark seams between them, each board a tone with a lighter knot in it."""

    BOARD, KNOT, SEAM = (150, 100, 50), (180, 130, 80), (30, 20, 10)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        picture = Image.new("RGB", (100, 80), self.SEAM)
        for row in range(4):
            picture.paste(self.BOARD, (0, row * 20 + 2, 100, row * 20 + 20))
            picture.paste(self.KNOT, (30 + row * 10, row * 20 + 8, 50 + row * 10, row * 20 + 14))
        picture.save(self.folder / "boards.png")
        picture.transpose(Image.Transpose.TRANSPOSE).save(self.folder / "ribs.png")

    def tearDown(self):
        self.temp.cleanup()

    def source(self, **said):
        return patterns.Source({"picture": "boards.png", **said}, self.folder)

    def test_a_tone_is_so_far_up_from_the_darkest(self):
        source = self.source()
        self.assertEqual([source.tone(share) for share in (0, 50, 100)], [self.SEAM, self.BOARD, self.KNOT])

    def test_boards_are_found_clear_of_their_seams_whichever_way_they_run(self):
        found = self.source().found()
        self.assertEqual(found, [(5, 17), (25, 37), (45, 57), (65, 77)])
        self.assertEqual(self.source(picture="ribs.png", runs="down").found(), found)

    def test_grain_keeps_the_tone_asked_for_and_loops_without_a_step(self):
        source = self.source()
        for seed in range(10):
            patch = source.grain((300, 24), (90, 90, 90), 1, random.Random(seed), loop=True)
            self.assertEqual(patch.size, (300, 24))
            self.assertTrue(patterns.seam(patch)[patterns.SIDE_BY_SIDE]["meets"])
            for value in patch.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0)):
                self.assertAlmostEqual(value, 90, delta=2)

    def test_planks_and_stripes_take_grain_and_still_meet_themselves(self):
        said = {"grain": 1, "from": {"picture": "boards.png"}}
        plain = but(PLANKS, streaks=0, vary=0, colours={"plank": 50, "seam": 0, "light": 100})
        for pattern in (plain, but(STRIPES, colours={"raised": 50, "groove": 0, "light": 100, "shade": 10})):
            with self.subTest(pattern["kind"]):
                flat = patterns.draw(but(pattern, **{"from": said["from"]}), self.folder)
                grained = patterns.draw(but(pattern, **said), self.folder)
                self.assertFalse(same(flat, grained))
                self.assertTrue(all(found["meets"] for found in patterns.seam(grained).values()), patterns.seam(grained))
                self.assertTrue(same(grained, patterns.draw(but(pattern, **said), self.folder)))

    def test_what_a_source_cannot_give_is_said_in_words(self):
        for pattern, word in ((but(STRIPES, grain=1), "from names none"),
                              (but(STRIPES, colours={**STRIPES["colours"], "groove": 5}), "from names none"),
                              (but(TREAD, grain=1), "no measure named grain"),
                              (but(STRIPES, **{"from": {"picture": "gone.png"}}), "gone.png is not there"),
                              (but(STRIPES, **{"from": {"picture": "boards.png", "box": [0, 0, 500, 80]}}), "is not left, top"),
                              (but(STRIPES, grain=1, **{"from": {"picture": "boards.png", "box": [0, 0, 20, 2]}}), "no boards or ribs")):
            with self.subTest(word), self.assertRaises(patterns.PatternError) as caught:
                patterns.draw(pattern, self.folder)
            self.assertIn(word, str(caught.exception))


class SeamTests(unittest.TestCase):
    def test_a_ramp_does_not_meet_itself_and_says_which_way(self):
        found = patterns.seam(ramp())
        self.assertEqual(found[patterns.SIDE_BY_SIDE], {"edge": 248.0, "inside": 8.0, "meets": False})
        self.assertTrue(found[patterns.UP_AND_DOWN]["meets"])


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def run_main(self, *argv):
        out = io.StringIO()
        code = patterns.main([*argv, "--json"], out=out)
        return code, json.loads(out.getvalue())["data"]

    def write(self, listed):
        path = self.folder / "patterns.json"
        path.write_text(json.dumps(listed), encoding="utf-8")
        return str(path)

    def test_draw_reads_an_art_request_and_writes_the_tile_and_three_by_three(self):
        listed = self.write([{"name": "Hull", "art_plan": {"sheet": [2, 1]}}, {"name": "Mat", "art_plan": {"pattern": STRIPES}}])
        code, data = self.run_main("draw", "--file", listed, "--out", str(self.folder / "out"))
        self.assertEqual((code, [r["name"] for r in data["patterns"]], len(data["written"])), (patterns.EXIT_OK, ["Mat"], 2))
        with Image.open(self.folder / "out" / "Mat.png") as tile, Image.open(self.folder / "out" / "Mat-laid.png") as sheet:
            self.assertEqual((tile.size, sheet.size), ((32, 32), (96, 96)))

    def test_check_writes_nothing_and_keeps_the_good_beside_the_refused(self):
        listed = self.write({"entries": [{"name": "Mat", "pattern": STRIPES}, {"name": "Off", "pattern": but(STRIPES, pitch=5)}]})
        code, data = self.run_main("check", "--file", listed)
        self.assertEqual(code, patterns.EXIT_FOUND)
        self.assertEqual([bool(r["refusal"]) for r in data["patterns"]], [False, True])
        self.assertEqual([p.name for p in self.folder.iterdir()], ["patterns.json"])

    def test_a_name_that_could_leave_the_folder_is_refused(self):
        for name in ("../Mat", "..", "a/b", ""):
            code, data = self.run_main("draw", "--file", self.write([{"name": name, "pattern": STRIPES}]), "--out", str(self.folder / "out"))
            self.assertEqual(code, patterns.EXIT_REFUSED)
            self.assertIn("usable as a file's", data["refusal"])

    def test_a_file_that_holds_no_pattern_is_refused(self):
        self.assertIn("holds no pattern", self.run_main("check", "--file", self.write([{"name": "Hull"}]))[1]["refusal"])
        self.assertIn("no pattern is named Deck",
                      self.run_main("check", "--name", "Deck", "--file", self.write([{"name": "Mat", "pattern": STRIPES}]))[1]["refusal"])

    def test_seams_looks_at_one_tile_of_a_larger_picture(self):
        path = str(self.folder / "ramp.png")
        patterns.laid(ramp()).save(path)
        whole, one = self.run_main("seams", path), self.run_main("seams", path, "--tile", "32x32")
        self.assertEqual((whole[0], one[0]), (patterns.EXIT_OK, patterns.EXIT_FOUND))
        self.assertEqual(self.run_main("seams", path, "--tile", "wide")[0], patterns.EXIT_REFUSED)


if __name__ == "__main__":
    unittest.main()
