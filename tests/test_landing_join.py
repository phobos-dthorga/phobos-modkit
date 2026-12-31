"""landing_join: one session's copy of a file joined with main's, on short texts written here."""
import json
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit.landing_join import Clash, Rules

RULES = Rules(items=[{"path": "list.md", "start": r"\| (\d+) \|", "order": "up"},
                     {"path": "evidence.json", "start": r'    "(\d+)": [\[{]', "until": r'    "|  \}', "comma": True},
                     {"path": "mods/*/CHANGELOG.md", "start": r"## \[(\d+\.\d+\.\d+)\]", "until": r"## \[", "order": "down"}],
              versions=[{"path": "README.md", "line": r"^Version (\d+\.\d+\.\d+), built .*$"},
                        {"path": "names.md", "line": r"^\| [\w ]+ \| (\d+\.\d+\.\d+) \|"}],
              adds=[{"path": "budget.json", "line": r'^ +"[^"]+": (\d+),?$'}], generated=True)


def join(path, mine, base, theirs):
    sides = [None if s is None else s.encode() for s in (mine, base, theirs)]
    found = RULES.join(path, *sides)
    return None if found is None else found.decode()


def rows(*numbers, words="# List\n\n| Row | What |\n| --- | --- |\n", end="\nThe end\n", **changed):
    return words + "".join(f"| {n} | {changed.get(f'r{n}', 'as it was')} |\n" for n in numbers) + end


class TextTests(unittest.TestCase):
    def test_one_side_only_and_the_same_on_both(self):
        self.assertEqual(join("a.txt", "2\n", "1\n", "1\n"), "2\n")
        self.assertEqual(join("a.txt", "1\n", "1\n", "2\n"), "2\n")
        self.assertEqual(join("a.txt", "2\n", "1\n", "2\n"), "2\n")
        self.assertIsNone(join("a.txt", None, "1\n", "1\n"))
        self.assertIsNone(join("a.txt", "1\r\n", "1\n", None))      # line endings are no change
        self.assertEqual(join("a.txt", "new\n", None, None), "new\n")

    def test_a_picture_keeps_every_byte(self):
        # CR LF stands in the first eight bytes of every PNG: taken out, no program opens the picture (30 Dec 2026, 19 of them in one landing).
        picture = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\r\n"
        self.assertEqual(RULES.join("a.png", picture, None, None), picture)
        self.assertEqual(RULES.join("a.png", picture, b"\0old\r\n", b"\0old\r\n"), picture)
        self.assertEqual(RULES.join("a.png", b"\0old\r\n", b"\0old\r\n", picture), picture)

    def test_both_sides_in_different_places(self):
        base = "".join(f"line {n}\n" for n in range(9))
        self.assertEqual(join("a.txt", base.replace("line 1\n", "mine\n"), base, base.replace("line 7\n", "main's\n")),
                         base.replace("line 1\n", "mine\n").replace("line 7\n", "main's\n"))

    def test_one_place_is_a_clash_that_names_it(self):
        with self.assertRaisesRegex(Clash, r"a\.txt: both sides changed line 2\. Mine: \"mine\"\. Main's: \"main's\""):
            join("a.txt", "1\nmine\n3\n", "1\n2\n3\n", "1\nmain's\n3\n")

    def test_a_side_that_holds_the_others_change_stands(self):
        """Two sessions share a checkout: what one of them landed is in the other's copy of the file too."""
        base = "[\n  old\n]\n"
        for mine, theirs, joined in (
                ("[\n  mine\n  landed\n  old\n]\n", "[\n  landed\n  old\n]\n", "[\n  mine\n  landed\n  old\n]\n"),          # only added
                ("[\n  landed\n  old, better\n]\n", "[\n  landed\n  old\n]\n", "[\n  landed\n  old, better\n]\n"),          # and one of its own changed
                ("[\n  mine\n  landed\n]\n", "[\n  landed\n]\n", "[\n  mine\n  landed\n]\n")):                               # the old one gone on both
            self.assertEqual(join("a.txt", mine, base, theirs), joined)
            self.assertEqual(join("a.txt", theirs, base, mine), joined)
        for mine, theirs in (("[\n  mine\n]\n", "[\n]\n"),                               # what main took out is no line to look for
                             ("[\n  landed\n  old\n  mine\n]\n", "[\n  landed\n]\n"),   # it still holds what main took out
                             ("[\n  two\n  one\n]\n", "[\n  one\n  two\n]\n")):          # in another order
            with self.assertRaises(Clash):
                join("a.txt", mine, base, theirs)

    def test_a_list_of_cards_that_holds_the_others_new_card_stands(self):
        """Its own old cards gone and new ones put in, right beside the one that landed (31 Dec 2026)."""
        def cards(*names, more=""):
            return "[\n" + ",\n".join(f'  {{\n    "id": "{n}",\n    "options": [\n      {{\n        "id": "a"\n      }}\n    ],\n    "why": "{n}{more}"\n  }}'
                                       for n in names) + "\n]\n"
        base, theirs = cards("old", "older"), cards("landed", "old", "older")
        for mine in (cards("landed", "one", "two"), cards("landed", "one", "two", "old")):
            self.assertEqual(join("a.json", mine, base, theirs), mine)
            self.assertEqual(join("a.json", theirs, base, mine), mine)
        for mine in (cards("one", "two"), cards("landed", "one", "two", more="!")):
            with self.assertRaises(Clash):
                join("a.json", mine, base, theirs)

    def test_what_cannot_be_joined_as_text(self):
        for mine, base, theirs, words in ((None, "1", "2", "deleted"), ("1", "2", None, "deleted"), ("1", None, "2", "new on both"),
                                          ("\0a", "\0b", "\0c", "not text")):
            with self.assertRaisesRegex(Clash, words):
                join("a.txt", mine, base, theirs)


class NumberedTests(unittest.TestCase):
    def test_rows_added_at_one_place_by_both(self):
        self.assertEqual(join("list.md", rows(1, 2, 5), rows(1, 2), rows(1, 2, 3, 4)), rows(1, 2, 3, 4, 5))
        self.assertEqual(join("list.md", rows(1, 2, 3), rows(1, 2), rows(1, 2, 4)), rows(1, 2, 3, 4))

    def test_several_new_at_the_top(self):
        self.assertEqual(join("list.md", rows(7, 8, 1, 2), rows(1, 2), rows(9, 6, 5, 1, 2)), rows(9, 6, 5, 7, 8, 1, 2))

    def test_a_row_is_never_in_twice(self):
        # The hand-made script's plain join did just this: rows both sides hold, at places that differ.
        mine, main = rows(1, 7, 8, 2), rows(1, 2, 7, 8)
        found = join("list.md", mine, rows(1, 2), main)
        self.assertEqual([found.count(f"| {n} |") for n in (1, 2, 7, 8)], [1, 1, 1, 1])

    def test_a_list_out_of_order_keeps_its_places(self):
        self.assertEqual(join("list.md", rows(9, 10, 3, 4), rows(9, 3, 4), rows(9, 3, 4, 5)), rows(9, 10, 3, 4, 5))

    def test_words_around_the_rows_join_too(self):
        more = "# List\n\nA new line of mine.\n\n| Row | What |\n| --- | --- |\n"
        found = join("list.md", rows(1, 2, 4, words=more), rows(1, 2), rows(1, 2, 3, end="\nThe end, said twice\n"))
        self.assertEqual(found, rows(1, 2, 3, 4, words=more, end="\nThe end, said twice\n"))

    def test_one_row_changed_by_each(self):
        self.assertEqual(join("list.md", rows(1, 2, r1="mine"), rows(1, 2), rows(1, 2, r2="main's")), rows(1, 2, r1="mine", r2="main's"))
        self.assertEqual(join("list.md", rows(2), rows(1, 2), rows(1, 2, 3)), rows(2, 3))
        for mine, theirs in ((rows(1, r1="a"), rows(1, r1="b")), (rows(1, 2, r2="a"), rows(1, 2, r2="b")), (rows(), rows(1, r1="b"))):
            with self.assertRaises(Clash):
                join("list.md", mine, rows(1), theirs)

    def test_an_empty_list_takes_its_first_rows(self):
        self.assertEqual(join("list.md", rows(2), rows(), rows(1)), rows(1, 2))

    def test_a_json_object_keeps_its_commas(self):
        def evidence(*numbers):
            return "{\n" + '  "rows": {\n' + ",\n".join(f'    "{n}": {{"claims": "{n}"}}' for n in numbers) + "\n  }\n}\n"
        for mine, theirs in (((5, 1, 2), (4, 1, 2)), ((1, 2, 5), (1, 2, 4)), ((1,), (4, 1, 2))):
            found = join("evidence.json", evidence(*mine), evidence(1, 2), evidence(*theirs))
            self.assertEqual(set(json.loads(found)["rows"]), {str(n) for n in (*mine, *theirs) if n != 2 or 2 in mine})

    def test_a_json_row_over_several_lines(self):
        def evidence(*rows):
            return '{\n  "rows": {\n' + ",\n".join(rows) + '\n  },\n  "more": {}\n}\n'
        long, short, new = '    "2": {"parts": {\n      "a": [1],\n      "b": [2]\n    }}', '    "1": [{"key": "a"}]', '    "3": [4]'
        self.assertEqual(join("evidence.json", evidence(new, long, short), evidence(short), evidence(long, short)), evidence(new, long, short))
        self.assertEqual(join("evidence.json", evidence(short, long.replace("1", "9")), evidence(short, long), evidence(short, long, new)),
                         evidence(short, long.replace("1", "9"), new))

    def test_two_versions_of_one_changelog(self):
        def log(*versions):
            return "# Log\n\n## [Unreleased]\n\n" + "".join(f"## [{v}] - today\n\n- What {v} did\n- And more\n\n" for v in versions)
        self.assertEqual(join("mods/A/CHANGELOG.md", log("0.3.0", "0.1.0"), log("0.1.0"), log("0.2.0", "0.1.0")), log("0.3.0", "0.2.0", "0.1.0"))
        self.assertEqual(join("mods/A/CHANGELOG.md", log("0.1.1", "0.1.0"), log("0.1.0"), log("0.2.0", "0.1.0")), log("0.2.0", "0.1.1", "0.1.0"))
        self.assertEqual(join("mods/A/CHANGELOG.md", log("0.2.0", "0.1.0"), log("0.1.0"), log("0.5.0", "0.4.0", "0.3.0", "0.1.0")),
                         log("0.5.0", "0.4.0", "0.3.0", "0.2.0", "0.1.0"))
        with self.assertRaisesRegex(Clash, "0.2.0 is new on both sides"):
            join("mods/A/CHANGELOG.md", log("0.2.0", "0.1.0").replace("What", "Mine"), log("0.1.0"), log("0.2.0", "0.1.0"))


class BothAddedTests(unittest.TestCase):
    """`both`: lines two sessions each put at the same spot of a page are all kept (a test list's newest-first notes)."""
    RULES = Rules(items=[{"path": "list.md", "start": r"\| (\d+) \|", "order": "up"},
                         {"path": "drawn.json", "start": r'    \{"file": "([^"]+)"', "comma": True}],
                  both=[{"path": "list.md", "line": r"- \*\*"}], lists=[{"path": "drawn.json", "line": r'^  "mods": (\[.*\]),$'}])

    def join(self, path, *sides):
        return self.RULES.join(path, *(s.encode() for s in sides)).decode()

    @staticmethod
    def page(*notes, rows=("1",)):
        return "# List\n\n" + "".join(f"- **{n}** words\n" for n in notes) + "\n| Row | What |\n| --- | --- |\n" + "".join(f"| {r} | a |\n" for r in rows)

    def test_every_note_is_kept_mine_first(self):
        self.assertEqual(self.join("list.md", self.page("mine", "old", rows="12"), self.page("old"), self.page("theirs", "old", rows="13")),
                         self.page("mine", "theirs", "old", rows="123"))

    def test_a_note_both_changed_is_still_a_clash(self):
        with self.assertRaisesRegex(Clash, "both sides changed line"):
            self.join("list.md", self.page("old, mine"), self.page("old"), self.page("old, theirs"))

    def test_other_lines_are_still_a_clash(self):
        base = self.page("old")
        with self.assertRaises(Clash):
            self.join("list.md", base.replace("# List\n\n", "# List\n\nMine.\n"), base, base.replace("# List\n\n", "# List\n\nTheirs.\n"))

    def test_entries_of_a_json_array_join_by_their_name(self):
        def drawn(*files):
            return '{\n  "assemblies": [\n' + ",\n".join(f'    {{"file": "{f}"}}' for f in files) + '\n  ]\n}\n'
        self.assertEqual(self.join("drawn.json", drawn("a", "mine"), drawn("a"), drawn("a", "theirs")), drawn("a", "mine", "theirs"))


    def test_one_line_that_holds_a_list(self):
        def mods(*names, end="1"):
            return f'{{\n  "mods": {json.dumps(names)},\n  "end": {end}\n}}\n'
        self.assertEqual(self.join("drawn.json", mods("a", "b", "mine"), mods("a", "b"), mods("a", "b", "theirs", end="2")),
                         mods("a", "b", "theirs", "mine", end="2"))
        self.assertEqual(self.join("drawn.json", mods("b", "mine"), mods("a", "b"), mods("a", "b", "theirs")), mods("b", "theirs", "mine"))
        with self.assertRaises(Clash):          # no list: words both changed
            self.join("drawn.json", mods("a").replace('"a"', "a, b"), mods("a"), mods("a", "c"))


class VersionAndGeneratedTests(unittest.TestCase):
    def test_the_higher_versions_line_stands(self):
        def readme(version, day):
            return f"# A\n\nVersion {version}, built {day} December.\n\nWords.\n"
        for mine, theirs in ((("0.3.0", 30), ("0.2.0", 29)), (("0.2.0", 29), ("0.3.0", 30))):
            self.assertEqual(join("README.md", readme(*mine), readme("0.1.0", 1), readme(*theirs)), readme("0.3.0", 30))

    def test_two_raises_of_one_number_add_up(self):
        def budget(a, b=300):
            return f'{{\n  "a.md": {a},\n  "b.md": {b}\n}}\n'
        self.assertEqual(join("budget.json", budget(7150), budget(7000), budget(7325)), budget(7475))
        self.assertEqual(join("budget.json", budget(7150), budget(7000), budget(7150)), budget(7150))       # one change, on both sides
        self.assertEqual(join("budget.json", budget(7150, 320), budget(7000), budget(7000, 310)), budget(7150, 330))
        with self.assertRaises(Clash):                                       # one raised it and one lowered it: a question for a reader
            join("budget.json", budget(7150), budget(7000), budget(6900))

    def test_neighbouring_products_do_not_clash(self):
        def names(a, b):
            return f"| Mod | Version |\n| --- | --- |\n| Radio | {a} | words\n| Medical | {b} | words\n"
        self.assertEqual(join("names.md", names("0.2.0", "0.1.0"), names("0.1.0", "0.1.0"), names("0.1.0", "0.1.10")), names("0.2.0", "0.1.10"))

    def test_a_generated_block_is_mains_since_it_is_written_again(self):
        def page(table, words="Words."):
            return f"{words}\n\nMore.\n\n<!-- generated: costs -->\n{table}\n<!-- end generated -->\n"
        self.assertEqual(join("page.md", page("mine", "My words."), page("old"), page("main's")), page("main's", "My words."))


if __name__ == "__main__":
    unittest.main()
