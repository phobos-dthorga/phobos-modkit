"""place_costs (1.273.0): each place's own cost from a game meter's per-place counter, game-free, on made-up counters."""
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the kit on the path)
from phobos_modkit import place_costs as pc


SPEC = pc.Spec(counter="game.place.ms", place_tag="place", work_tag="work", kind_tag="kind", ticking=("a", "b"), drawing=("draw",),
               kinds={"home": "the home", "asleep": "asleep"}, no_kind="not said", place_word="place", drawing_word="drawing")


class SplitTagsTests(unittest.TestCase):
    def test_tags_in_any_order(self):
        self.assertEqual({"place": "p 1", "work": "a", "kind": "home"}, pc.split_tags("work=a,kind=home,place=p 1", SPEC.tag_keys))

    def test_a_name_may_hold_a_comma_or_an_equals_sign(self):
        self.assertEqual({"place": "p 1: Ash, the old = home", "work": "a"},
                         pc.split_tags("place=p 1: Ash, the old = home,work=a", SPEC.tag_keys))

    def test_nothing(self):
        self.assertEqual({}, pc.split_tags("", SPEC.tag_keys))
        self.assertEqual({}, pc.split_tags(None, SPEC.tag_keys))


class PlacesTests(unittest.TestCase):
    NAMED = {
        "place=p 0: Home,work=a,kind=home": (10.0, 12.0, 4),
        "place=p 0: Home,work=b,kind=home": (2.0, 3.0, 4),
        "place=p 0: Home,work=draw,kind=home": (1.0, 1.0, 4),
        "place=p 2: Far,work=a,kind=home": (4.0, 4.0, 2),           # awake for two seconds,
        "place=p 2: Far,work=a,kind=asleep": (0.0, 0.0, 2),         # then asleep for two
        "place=p 3: Old,work=a": (1.0, 1.0, 4),                     # a meter that names no kind
        "place=p 4,kind=home": (9.0, 9.0, 4),                       # no work: not read
    }

    def test_a_row_for_each_place_and_kind_costliest_first(self):
        found = pc.places(self.NAMED, SPEC)
        self.assertEqual([("p 0: Home", "home"), ("p 2: Far", "home"), ("p 3: Old", ""), ("p 2: Far", "asleep")],
                         [(p.name, p.kind) for p in found])
        self.assertEqual(48.0, found[0].total(SPEC.ticking))         # (10 + 2) a second for four seconds
        self.assertEqual(4.0, found[0].total(SPEC.drawing))

    def test_rows_give_shares_and_ms_a_tick(self):
        found = pc.places(self.NAMED, SPEC)
        rows = pc.rows(found, SPEC, ticks=2400, sampled_tick_ms=120)
        # every place's ticking: 48 + 8 + 4 + 0 = 60 ms
        self.assertEqual(("p 0: Home", "the home", "12.00", "0.020", "80.0%", "40.0%", "1.00", "4"), rows[0])
        self.assertEqual(("p 3: Old", "not said", "1.00", "0.002", "6.7%", "3.3%", "0.00", "4"), rows[2])
        self.assertEqual(("p 2: Far", "asleep", "0.00", "0.000", "0.0%", "0.0%", "0.00", "2"), rows[3])
        self.assertEqual(len(pc.headers(SPEC)), len(rows[0]))

    def test_without_ticks_or_a_sampler_the_columns_say_so(self):
        row = pc.rows(pc.places(self.NAMED, SPEC), SPEC)[0]
        self.assertEqual(("-", "80.0%", "-"), (row[3], row[4], row[5]))

    def test_work_rows(self):
        found = pc.places(self.NAMED, SPEC)
        self.assertEqual(["Place", "What it is", "a", "b", "draw"], pc.work_headers(SPEC))
        self.assertEqual(("p 0: Home", "the home", "10.00", "2.00", "1.00"), pc.work_rows(found, SPEC)[0])

    def test_no_counter_no_places(self):
        self.assertEqual([], pc.places({}, SPEC))


class LoadTests(unittest.TestCase):
    def test_a_game_s_data_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "spec.json"
            path.write_text(json.dumps({"counter": "c", "placeTag": "p", "workTag": "w", "ticking": ["t"]}), encoding="utf-8")
            spec = pc.load(path)
        self.assertEqual(("p", "w"), spec.tag_keys)               # no kind tag: none read
        self.assertEqual(("t",), spec.ticking)
        self.assertEqual("not said", spec.no_kind)

    def test_rimworld_s_file_reads(self):
        from phobos_modkit.games.rimworld import perf
        spec = pc.load(perf.MAPS_FILE)
        self.assertEqual("rimworld.map.ms", spec.counter)
        self.assertEqual({"home", "pocket", "resting", "other"}, set(spec.kinds))


if __name__ == "__main__":
    unittest.main()
