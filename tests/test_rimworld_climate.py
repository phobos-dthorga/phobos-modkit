"""The climate model and report (1.227.0): a tile's temperature by the season and by the day-to-day weather, and how crops would
have grown at each place. The noise table here is made up (the real one is read from an installed game, never kept), so these
tests hold the sums and the shapes, not the game's own numbers. Tests that index a save need the xml-index program."""
from contextlib import closing
import math
from pathlib import Path
import shutil
import struct
import tempfile
import unittest

from support import FIXTURES
from phobos_modkit.games.rimworld import climate, climate_reports
from phobos_modkit.games.rimworld import save as saves
from phobos_modkit.report import render_markdown

FIXTURE = FIXTURES / "rimworld" / "Example.rws"


def made_up_gradients():
    """256 vectors of length one, by a fixed rule: (x, y, z, 0) each."""
    table = []
    for k in range(climate.GRADIENTS):
        a, b = k * 0.7, k * 1.3
        table.append((math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b), 0.0))
    return table


class Table(unittest.TestCase):
    def test_the_table_is_found_by_its_shape_inside_other_bytes(self):
        table = made_up_gradients()
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        blob = b"\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x07" * 9 + b"".join(struct.pack("<4d", *row) for row in table) + b"\x00" * 40
        (folder / climate.ASSEMBLY).write_bytes(blob)
        found = climate.gradient_xs(climate.find_assembly(folder))
        self.assertEqual(found, [row[0] for row in table])

    def test_a_file_without_one_is_refused_in_words(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        (folder / climate.ASSEMBLY).write_bytes(b"\x00" * 9000 + b"nothing here")
        with self.assertRaises(climate.ClimateError):
            climate.gradient_xs(folder / climate.ASSEMBLY)
        with self.assertRaises(climate.ClimateError):
            climate.find_assembly(folder / "nowhere")


class Rules(unittest.TestCase):
    def setUp(self):
        # Four tiles: on the equator, north, the north pole, and south. Saved temperatures are (degrees + 300) * 10.
        self.model = climate.Climate([3100, 3100, 2900, 3100], [0.0, 0.5, 1.0, -0.5], [row[0] for row in made_up_gradients()])

    def test_the_swing_grows_towards_the_poles(self):
        self.assertEqual([climate.swing(0), climate.swing(0.1), climate.swing(1)], [3.0, 4.0, 28.0])
        self.assertAlmostEqual(climate.swing(0.55), 16.0)

    def test_the_north_is_coldest_where_the_south_is_warmest(self):
        coldest = int(climate.COLDEST_YEAR_SHARE * climate.DAYS_PER_YEAR * climate.TICKS_PER_DAY)
        half_year = climate.DAYS_PER_YEAR * climate.TICKS_PER_DAY // 2
        north, south = self.model.seasonal(1, coldest), self.model.seasonal(3, coldest)
        self.assertAlmostEqual(north, 10.0 - climate.swing(0.5), places=3)
        self.assertAlmostEqual(south, 10.0 + climate.swing(0.5), places=3)
        self.assertAlmostEqual(self.model.seasonal(1, coldest + half_year), south, places=3)

    def test_the_weather_is_the_same_every_time_and_stays_small(self):
        ticks = range(1, 3_600_000, 7919)
        first = [self.model.variation(2, tick) for tick in ticks]
        self.assertEqual(first, [self.model.variation(2, tick) for tick in ticks])
        self.assertTrue(any(abs(v) > 0.5 for v in first))
        # Three octaves of noise within 1, weighted 1, a half and a quarter, times 7 degrees.
        self.assertTrue(all(abs(v) <= 2.12 * 1.75 * climate.VARIATION_DEGREES for v in first))
        self.assertNotEqual(first, [self.model.variation(1, tick) for tick in ticks])

    def test_the_weather_passes_through_nothing_at_a_whole_step(self):
        # Every octave's step is a whole number of the first's, so at a whole first step every octave reads nothing.
        whole = round(4 / climate.VARIATION_FREQUENCY)
        self.assertAlmostEqual(self.model.variation(0, whole), 0.0, places=3)

    def test_a_crop_grows_between_its_bounds(self):
        self.assertEqual([climate.plant_growth(c) for c in (-5, 0, 3, 6, 20, 42, 50, 58, 70)],
                         [0.0, 0.0, 0.5, 1.0, 1.0, 1.0, 0.5, 0.0, 0.0])

    def test_samples_are_one_a_day_at_one_hour_of_play(self):
        ticks = climate.sample_ticks(3 * climate.TICKS_PER_DAY, 1000, 5)
        self.assertEqual(ticks, [1000 + (5 + 24 * day) * climate.TICKS_PER_HOUR for day in range(3)])

    def test_growth_is_summed_by_quadrum(self):
        ticks = climate.sample_ticks(20 * climate.TICKS_PER_DAY, 0, 0)
        record = climate.growing(self.model, 0, ticks)
        self.assertEqual([record[0][0], record[1][0]], [15, 6])
        # The equator's tile is 10 degrees with a swing of 3: the season alone always grows at full speed.
        self.assertEqual(record[0][2], 15.0)
        self.assertLessEqual(record[0][1], 15.0)

    def test_quadrums_are_named_from_the_first_year(self):
        self.assertEqual([climate.quadrum_label(0), climate.quadrum_label(5), climate.quadrum_label(7, 5600)],
                         ["Aprimay 5500", "Jugust 5501", "Decembary 5601"])


class OnTheFixture(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.saves = self.folder / "Saves"
        self.saves.mkdir()
        shutil.copy(FIXTURE, self.saves / "Example.rws")
        self.cache = self.folder / "cache"
        self.index, _ = saves.ensure(self.saves / "Example.rws", self.cache)
        self.gradients = [row[0] for row in made_up_gradients()]

    def gather(self, **options):
        with closing(saves.open_read_only(self.index)) as conn:
            return climate_reports.gather(conn, self.cache / "planet", None, gradients=self.gradients, **options)

    def test_every_settlement_has_a_figure_for_every_quadrum_played(self):
        quadrums, places, game = self.gather(hour="own", days=3)
        # The fixture began 5 days into the first year and has run 62 days: quadrums 0 to 4.
        self.assertEqual([q["label"] for q in quadrums], ["Aprimay 5500", "Jugust 5500", "Septober 5500", "Decembary 5500",
                                                          "Aprimay 5501"])
        self.assertEqual([p["name"] for p in places], ["Example Home", "Raider Camp"])
        for place in places:
            self.assertEqual(sum(place["days"]), 63 if place["id"] % 24 == 0 else 62)
            self.assertEqual(len(place["lastDays"]), 3)
            self.assertEqual(place["lastDays"][-1][0] % climate.TICKS_PER_HOUR, game["gameStartAbsTick"] % climate.TICKS_PER_HOUR)
        self.assertEqual(game["ticksGame"], 3720000)

    def test_every_day_can_be_given_for_a_rule_that_works_by_the_day(self):
        quadrums, places, _ = self.gather(hour="own", every_day=True)
        for place in places:
            self.assertEqual(len(place["daily"]), len(quadrums))
            self.assertEqual([len(days) for days in place["daily"]], place["days"])
            for season, real in (pair for days in place["daily"] for pair in days):
                self.assertLess(abs(real - season), climate.VARIATION_DEGREES * 2.2)
        _, plain, _ = self.gather(hour="own")
        self.assertNotIn("daily", plain[0])

    def test_one_faction_can_be_asked_for(self):
        _, places, _ = self.gather(faction="*Raider*")
        self.assertLessEqual(len(places), 1)

    def test_the_report_says_how_many_places_the_weather_moved(self):
        with closing(saves.open_read_only(self.index)) as conn:
            report = climate_reports.report_climate(conn, self.cache / "planet", None, gradients=self.gradients)
        text = render_markdown(report)
        self.assertIn("2 places over 5 quadrums", text)
        self.assertIn("## By quadrum", text)
        self.assertEqual(len(report.extra_data["places"]), 2)


if __name__ == "__main__":
    unittest.main()
