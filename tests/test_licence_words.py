"""licence_words: what an author's own words say about a licence, and when they must be read by a person. The texts are made up."""
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import licence_words as words

NC_ND = "https://creativecommons.org/licenses/by-nc-nd/4.0/"
MIT = ("MIT License\n\nCopyright (c) 2026 Someone\n\nPermission is hereby granted, free of charge, to any person obtaining a copy. "
       "The above copyright notice and this permission notice shall be included in all copies.")


class Prose(unittest.TestCase):
    def says(self, text, state, licence=""):
        read = words.read_prose(text, "README.md")
        self.assertEqual((read.state, read.licence), (state, licence), read.words)

    def test_said_of_the_whole_work(self):
        for text, licence in (
                ("### License\nThis mod is an expansion of the original [Thing](https://x.y/1.0) and is used under the "
                 "[Creative Commons 4.0 License](https://creativecommons.org/licenses/by-nc-sa/4.0/).", "CC-BY-NC-SA-4.0"),
                (f"RimWorld is owned by Ludeon.\n[url={NC_ND}](CC BY-NC-ND 4.0)[/url]\n[img]https://x.y/a.png[/img]", "CC-BY-NC-ND-4.0"),
                ("[i]This work is licensed under[/i] [url=https://creativecommons.org/licenses/by/4.0/]CC BY 4.0[/url]", "CC-BY-4.0"),
                ("Open source under the MIT License; code on GitHub.", "MIT"), ("## License\nMIT", "MIT"),
                ("Licensed under Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International.", "CC-BY-NC-SA-4.0"),
                ("Licensed under Creative Commons BY-NC-SA 4.0", "CC-BY-NC-SA-4.0"),
                ("This project is licensed under the GNU General Public License v3.", "GPL-3.0"),
                ("This mod is licensed under the LGPL-2.1.", "LGPL-2.1")):
            with self.subTest(text):
                self.says(text, words.NAMED, licence)

    def test_added_terms_must_be_read(self):
        self.says("Licensed under Creative Commons Attribution 4.0 International. We strictly prohibit feeding our art to machines.",
                  words.TERMS, "CC-BY-4.0")
        self.says("This mod is licensed under CC BY-NC-ND 4.0.\nYou may not modify it without permission.", words.TERMS, "CC-BY-NC-ND-4.0")

    def test_a_part_is_never_the_whole(self):
        self.says("The mod's original assets are released under CC BY-NC-SA 4.0.", words.PART, "CC-BY-NC-SA-4.0")
        self.says("Audio: based on [url=https://x.y]Engine Start. Idle and Stop.wav[/url], released under CC BY 4.0. Changed.",
                  words.PART, "CC-BY-4.0")
        self.says("Sound by [url=https://x.y]Someone[/url]\nCC BY 4.0", words.PART, "CC-BY-4.0")
        self.says("The code in this mod is MIT licensed.\nThe sounds in it are under CC BY-SA 4.0.", words.PART)

    def test_words_that_name_no_known_licence_are_unclear(self):
        for text in ("See the LICENSE file.", "Please do not reupload this mod.", "Released under the GPL.", "All rights reserved.",
                     "![License](https://img.shields.io/github/license/a/b)", "未经授权禁止转载", "This mod is licensed under CC BY-NC."):
            with self.subTest(text):
                self.says(text, words.UNCLEAR)
        self.says("This mod is licensed under CC BY 4.0.\nThis mod is licensed under the MIT license.", words.UNCLEAR)

    def test_nothing_about_a_licence_is_none(self):
        for text in ("", None, "Feel free to suggest things in the comments!", "Studied at MIT by the author.", "It was re-uploaded last week."):
            with self.subTest(text):
                self.says(text, words.NONE)


class Files(unittest.TestCase):
    def test_only_mit_unchanged_is_named_outright(self):
        self.assertEqual(words.read_file(MIT, "LICENSE").state, words.NAMED)
        self.assertEqual(words.read_file(MIT + "\n" + "The art is not covered. " * 60, "LICENSE").state, words.TERMS)
        read = words.read_file("GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n", "COPYING")
        self.assertEqual((read.state, read.licence), (words.TERMS, "GPL-3.0"))

    def test_a_choice_an_unknown_and_a_deeper_file(self):
        self.assertEqual(words.read_file("Apache-2.0 OR MIT", "LICENSE").state, words.UNCLEAR)
        self.assertEqual(words.read_file("Ask me first.", "LICENSE").state, words.UNCLEAR)
        self.assertEqual(words.read_file("", "LICENSE").state, words.UNCLEAR)
        self.assertEqual(words.read_file(MIT, "Sounds/LICENSE", whole=False).state, words.PART)


class Settle(unittest.TestCase):
    def test_the_first_place_that_names_one_wins_unless_another_differs(self):
        none, named = words.Reading("README.md", words.NONE), words.Reading("page", words.NAMED, "MIT")
        self.assertIs(words.settle([none, named]), named)
        self.assertIs(words.settle([words.Reading("x", words.UNCLEAR), named]), named)
        other = words.settle([named, words.Reading("LICENSE", words.NAMED, "CC-BY-4.0")])
        self.assertEqual((other.state, other.licence), (words.UNCLEAR, ""))
        terms = words.Reading("LICENSE", words.TERMS, "MIT")
        self.assertIs(words.settle([named, terms]), terms)

    def test_none_needs_every_place(self):
        self.assertEqual(words.settle([words.Reading("a", words.NONE)]).state, words.NONE)
        self.assertEqual(words.settle([words.Reading("a", words.NONE)], ["page"]).state, words.UNREAD)

    def test_what_a_table_shows(self):
        read = {"state": words.NAMED, "licence": "MIT", "place": "README.md"}
        self.assertEqual(words.shown({"licence": "", "licence_read": read}), "MIT (README.md)")
        self.assertEqual(words.shown({"licence": "GPL-3.0", "licence_read": read}), "GPL-3.0")
        self.assertEqual(words.shown({"licence": "GPL-3.0", "notes": {"licence": "MIT"}}), "MIT (found by hand)")
        self.assertEqual(words.shown({"licence": "NOASSERTION"}), "not read yet")
        self.assertEqual(words.shown({"licence_read": {"state": words.NONE}}), "none found")
        self.assertEqual(words.shown({"missing": "not installed when last looked"}), "not known")


if __name__ == "__main__":
    unittest.main()
