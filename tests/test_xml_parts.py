"""Sizes in words and what fills an XML file (1.225.0, save sizes): game-free, on a census made by hand."""
from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401 - puts the kit on the import path
from phobos_modkit import sizes, xml_parts
from phobos_modkit.report import _number

# A census as xml-index writes it: a file of 1,000 bytes, its root holding a store (600) and a log (300).
CENSUS = [
    (1, None, 1, "root", "root", 1, 1000),
    (2, 1, 2, "store", "root/store", 1, 600),
    (3, 2, 3, "shelf", "root/store/shelf", 4, 580),
    (4, 3, 4, "filter", "root/store/shelf/filter", 4, 400),
    (5, 1, 2, "log", "root/log", 1, 300),
    (6, 5, 3, "filter", "root/log/filter", 1, 20),
    (7, 1, 2, "meta", "root/meta", 1, 50),
]


def census(rows=CENSUS, with_bytes=True):
    conn = sqlite3.connect(":memory:")
    if with_bytes:
        conn.execute("CREATE TABLE element_path (id, parent_id, depth, name, path, count, bytes)")
        conn.executemany("INSERT INTO element_path VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    else:
        conn.execute("CREATE TABLE element_path (id, parent_id, depth, name, path, count)")
        conn.executemany("INSERT INTO element_path VALUES (?, ?, ?, ?, ?, ?)", [r[:6] for r in rows])
    return conn


class Sizes(unittest.TestCase):
    def test_one_size_in_its_own_unit(self):
        self.assertEqual("367.4 MB", sizes.size(367_363_953))
        self.assertEqual("1.3 KB", sizes.size(1_300))
        self.assertEqual("0.5 KB", sizes.size(500))

    def test_a_column_shares_one_unit_so_it_sorts_as_numbers(self):
        cells = sizes.column([132_600_000, 200_000, None, 40])
        self.assertEqual(["132.6 MB", "0.2 MB", "", "0.0 MB"], cells)
        self.assertEqual({"MB"}, {_number(c)[1] for c in cells if c})

    def test_a_column_of_small_sizes_can_take_its_middle_values_unit(self):
        self.assertEqual(["2,135.0 KB", "172.9 KB", "1.3 KB"], sizes.column([2_135_000, 172_900, 1_300], middle=True))

    def test_shares(self):
        self.assertEqual("45.9%", sizes.share(168_800_000, 367_400_000))
        self.assertEqual("", sizes.share(5, 0))


class Parts(unittest.TestCase):
    def setUp(self):
        self.conn = census()

    def tearDown(self):
        self.conn.close()

    def test_patterns_match_whole_paths(self):
        self.assertTrue(xml_parts.matches("**/filter", "root/store/shelf/filter"))
        self.assertTrue(xml_parts.matches("root/*/shelf", "root/store/shelf"))
        self.assertTrue(xml_parts.matches("root/**", "root"))
        self.assertFalse(xml_parts.matches("root/store", "root/store/shelf"))
        self.assertFalse(xml_parts.matches("*/filter", "root/store/shelf/filter"))

    def test_parts_take_their_bytes_in_order_and_count_each_byte_once(self):
        parts = [xml_parts.Part("Filters", ("**/filter",)), xml_parts.Part("The store", ("root/store",)),
                 xml_parts.Part("Never there", ("root/gone",))]
        found = {part.name: (size, many, paths) for part, size, many, paths in xml_parts.named(self.conn, parts)}
        self.assertEqual((420, 5), found["Filters"][:2])
        # The store gets only what the filters, listed first, left of it.
        self.assertEqual((200, None, ["root/store"]), found["The store"], "an exact path is a container: no count")
        self.assertNotIn("Never there", found)
        self.assertEqual(1000, xml_parts.total(self.conn))

    def test_a_part_inside_one_already_taken_is_not_counted_again(self):
        parts = [xml_parts.Part("The store", ("root/store",)), xml_parts.Part("Filters", ("**/filter",))]
        found = {part.name: size for part, size, _, _ in xml_parts.named(self.conn, parts)}
        self.assertEqual({"The store": 600, "Filters": 20}, found)

    def test_the_first_level_shown_is_one_with_a_choice(self):
        rows = [(1, None, 1, "save", "save", 1, 1000), (2, 1, 2, "game", "save/game", 1, 990),
                (3, 2, 3, "maps", "save/game/maps", 1, 700), (4, 2, 3, "world", "save/game/world", 1, 290)]
        with closing(census(rows)) as conn:
            self.assertEqual("save/game", xml_parts.opened_under(conn))
            self.assertEqual([("maps", "save/game/maps", 1, 700), ("world", "save/game/world", 1, 290)],
                             xml_parts.level(conn, "save/game"))
        self.assertEqual("root", xml_parts.opened_under(self.conn))
        with self.assertRaises(xml_parts.PartsError):
            xml_parts.opened_under(self.conn, "root/nowhere")

    def test_sections_hold_the_parts_the_rest_and_one_level(self):
        whole, (named, tree), opened = xml_parts.sections(
            self.conn, [xml_parts.Part("Filters", ("**/filter",), "The building's", "Lists of allowed items.")], top=2,
            file_word="save")
        table, below = named.blocks[0], tree.blocks[0]
        self.assertEqual(("Filters", "0.4 KB", "42.0%", "5", "The building's", "Lists of allowed items."), table.rows[0])
        self.assertEqual(("Everything else", "0.6 KB", "58.0%", "", "", ""), table.rows[-1])
        self.assertEqual("place", table.refs[0][0].kind)
        self.assertEqual("What fills this save", named.heading)
        self.assertEqual(["store", "log"], [r[0] for r in below.rows])
        self.assertEqual(3, below.total)

    def test_an_index_without_sizes_says_to_index_again(self):
        with closing(census(with_bytes=False)) as old:
            self.assertFalse(xml_parts.has_bytes(old))
            with self.assertRaisesRegex(xml_parts.PartsError, "Index the file again"):
                xml_parts.require_bytes(old)

    def test_a_parts_file_needs_its_format(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "parts.json"
            path.write_text(json.dumps({"format": 2, "parts": []}), encoding="utf-8")
            with self.assertRaises(xml_parts.PartsError):
                xml_parts.load_parts(path)
            path.write_text(json.dumps({"format": 1, "parts": [{"name": "A", "paths": ["**/a"]}]}), encoding="utf-8")
            self.assertEqual([xml_parts.Part("A", ("**/a",))], xml_parts.load_parts(path))


if __name__ == "__main__":
    unittest.main()
