"""picture-budget: what a plan's pictures would hold in graphics memory, before any is drawn (1.361.0). Plans and rules are written
by hand; the sums are held to those that read real encoded textures (rimworld-textures)."""
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import dds, picture_budget
from phobos_modkit.games.rimworld import textures

PLAIN_RULE = {"name": "Another game", "packed": {"alpha": {"format": "A", "blockBytes": 16}, "opaque": {"format": "O", "blockBytes": 8}},
              "plainPixelBytes": 4, "canvasStep": 128}
MIB = picture_budget.MIB


def ran(plan, *how, rule=None):
    """(exit code, what it printed) for a plan written to a file, by --game rimworld unless a rule is given."""
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "plan.json"
        file.write_text(plan if isinstance(plan, str) else json.dumps(plan), encoding="utf-8")
        by = ["--game", "rimworld"]
        if rule is not None:
            (Path(tmp) / "rule.json").write_text(json.dumps(rule), encoding="utf-8")
            by = ["--rule", str(Path(tmp) / "rule.json")]
        out = io.StringIO()
        return picture_budget.main(["--file", str(file), *by, *how], out), out.getvalue()


def data(plan, rule=None):
    code, text = ran(plan, "--json", rule=rule)
    assert code == 0, text
    return json.loads(text)["data"]


class RimWorldsRule(unittest.TestCase):
    def test_square_pictures_hold_what_the_survey_reckoned(self):
        for side, packed, unpacked in ((2048, 5.3, 21.3), (4096, 21.3, 85.3), (8192, 85.3, 341.3), (16384, 341.3, 1365.3)):
            with self.subTest(side=side):
                found = data([{"width": side, "height": side}])
                self.assertEqual((round(found["packed"] / MIB, 1), round(found["unpacked"] / MIB, 1)), (packed, unpacked))
                self.assertEqual(found["held"], found["packed"])

    def test_no_alpha_is_half(self):
        found = data([{"width": 1024, "height": 1024}, {"width": 1024, "height": 1024, "alpha": False}])
        self.assertAlmostEqual(found["pieces"][0]["packed"] / found["pieces"][1]["packed"], 2, places=3)
        self.assertEqual([p["format"] for p in found["pieces"]], ["BC7", "BC1"])

    def test_every_facing_and_copy_is_a_file(self):
        one = data([{"width": 512, "height": 512}])
        six = data([{"width": 512, "height": 512, "facings": 3, "copies": 2}])
        self.assertEqual((six["files"], six["packed"], six["unpacked"]), (6, 6 * one["packed"], 6 * one["unpacked"]))
        self.assertEqual(six["canvas"]["packed"], 6 * one["packed"])

    def test_the_rule_is_the_one_encode_follows(self):
        rule = picture_budget.rule_for("RimWorld")
        self.assertEqual(rule["staysPacked"], {"side": "height", "multipleOf": textures.BLOCK_PIXELS, "fromPixels": textures.BLOCK_PIXELS,
                                               "leastLevels": textures.MIN_KEPT_MIPS})
        for height in (4, 16, 656, 876, 1024, 1152, 1156, 1280, 1408, 1792, 2880, 3072):
            with self.subTest(height=height):
                levels = dds.full_chain(700, height)
                found = picture_budget.reckon(700, height, True, rule)
                keep = textures.kept_mips(height, levels)
                self.assertEqual((found["levels"], found["levelsKept"]), (levels, keep))
                self.assertEqual(found["staysPacked"], keep == levels or keep >= textures.MIN_KEPT_MIPS)
                if found["staysPacked"]:
                    self.assertEqual(found["packed"], textures.DdsLayout(700, height, levels, 16, 148).data_bytes(keep))

    def test_a_picture_that_would_be_unpacked_is_named_and_counted_so(self):
        plan = [{"name": "Chimney", "width": 300, "height": 1156}, {"name": "Shell", "width": 512, "height": 512}]
        found = data(plan)
        self.assertEqual([p["staysPacked"] for p in found["pieces"]], [False, True])
        self.assertEqual(found["held"], found["pieces"][0]["unpacked"] + found["pieces"][1]["packed"])
        self.assertTrue(found["pieces"][0]["canvas"]["staysPacked"])
        text = ran(plan)[1]
        self.assertIn("## Would not stay packed", text)
        self.assertIn("**Chimney**: only 1 zoom level of 11", text)
        self.assertIn("held, as some would not stay packed", found["recordLine"])

    def test_the_canvas_goes_up_in_steps_and_always_stays_packed(self):
        found = data([{"width": 3840, "height": 2880, "cells": [16, 12]}])["pieces"][0]
        self.assertEqual((found["canvas"]["width"], found["canvas"]["height"]), (3840, 3072))
        self.assertEqual((found["pixelsACell"], found["canvas"]["pixelsACell"]), ([240, 240], [240, 256]))
        self.assertFalse(found["canvas"]["asPlanned"])
        rule = picture_budget.rule_for("rimworld")
        for height in range(256, 16385, 256):
            self.assertTrue(picture_budget.reckon(256, height, True, rule)["staysPacked"], height)

    def test_a_plan_already_in_steps_says_so(self):
        code, text = ran({"pieces": [{"name": "Bowl", "width": 2048, "height": 2048, "cells": [8, 8]}]})
        self.assertEqual(code, 0)
        self.assertIn("already in steps of 256", text)
        self.assertIn("| Bowl | 2,048 x 2,048 | BC7 | 1 | 5.33 MiB | 21.3 MiB | 12 of 12 | 256 |", text)
        self.assertIn("1 piece, 1 file; 5.33 MiB packed, 21.3 MiB unpacked. Arithmetic", text)


class AnotherGamesRule(unittest.TestCase):
    def test_a_rule_file_is_all_another_game_needs(self):
        found = data([{"width": 100, "height": 1156}], PLAIN_RULE)
        self.assertEqual(found["rule"], "Another game")
        self.assertEqual((found["pieces"][0]["canvas"]["width"], found["pieces"][0]["canvas"]["height"]), (128, 1280))
        self.assertTrue(found["pieces"][0]["staysPacked"])          # no staysPacked: every picture stays packed
        self.assertEqual(found["pieces"][0]["levelsKept"], found["pieces"][0]["levels"])

    def test_either_side_may_be_the_one_that_counts(self):
        for side, kept in (("height", 11), ("width", 3), ("both", 3)):
            with self.subTest(side=side):
                rule = {**PLAIN_RULE, "staysPacked": {"side": side, "multipleOf": 4, "fromPixels": 4, "leastLevels": 1}}
                self.assertEqual(picture_budget.reckon(1008, 1024, True, rule)["levelsKept"], kept)

    def test_a_rule_that_lacks_a_figure_is_refused_in_words(self):
        for field, broken in (("plainPixelBytes", None), ("canvasStep", 0), ("packed", {"alpha": {"blockBytes": 16}}),
                              ("staysPacked", {"side": "depth"})):
            with self.subTest(field=field):
                rule = {**copy.deepcopy(PLAIN_RULE), field: broken}
                code, text = ran([{"width": 4, "height": 4}], rule=rule)
                self.assertEqual(code, 2)
                self.assertIn(field, text)

    def test_a_game_with_no_rule_names_those_with_one(self):
        with self.assertRaisesRegex(picture_budget.BudgetError, "there is one for .*rimworld"):
            picture_budget.rule_for("Kenshi")


class Refusals(unittest.TestCase):
    def test_a_plan_that_cannot_be_read_says_why(self):
        good = {"name": "Tank", "width": 512, "height": 512}
        for plan, said in (("{", "is not JSON"), ([], "a list of pieces"), ({"parts": []}, "a list of pieces"), ([1], "is no object"),
                           ([{"name": "Tank", "width": 512}], "Tank: height"), ([{**good, "width": 0}], "Tank: width"),
                           ([{**good, "width": 512.5}], "Tank: width"), ([{**good, "facings": True}], "Tank: facings"),
                           ([{**good, "facing": 4}], "nothing reads facing"), ([{**good, "alpha": "no"}], "Tank: alpha"),
                           ([{**good, "cells": [4]}], "Tank: cells"), ([{**good, "cells": [4, 0]}], "Tank: cells"),
                           ([{**good, "name": 3}], "its name as text")):
            with self.subTest(said=said):
                code, text = ran(plan)
                self.assertEqual(code, 2)
                self.assertTrue(text.startswith("Refused: "))
                self.assertIn(said, text)
                self.assertFalse(json.loads(ran(plan, "--json")[1])["data"]["ok"])

    def test_a_missing_plan_and_no_rule_at_all(self):
        out = io.StringIO()
        self.assertEqual(picture_budget.main(["--file", "no-such-plan.json", "--game", "rimworld"], out), 2)
        self.assertIn("could not be read", out.getvalue())


if __name__ == "__main__":
    unittest.main()
