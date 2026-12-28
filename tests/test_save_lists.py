"""rimworld-save lists (1.353.0): any list a repository's mods keep, from one entry of data, on the hand-written fixture save."""
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from support import FIXTURES
from phobos_modkit import native
from phobos_modkit.games.rimworld import save_lists
from phobos_modkit.games.rimworld.save_cli import EXIT_OK, EXIT_USAGE, main as save_main

HAVE_INDEXER = native.tool_path("xml-index").is_file()
needs_indexer = unittest.skipUnless(HAVE_INDEXER, "xml-index is not built (cargo build --release)")
ONLY_INDEXER = {"PHOBOS_XML_INDEX": str(native.tool_path("xml-index"))}
WAITS = {
    "question": "Which letters wait for something, and since when?", "select": {"component": "Example.GameComponent_Mail", "list": "Mail_Affairs"},
    "where": {"Stage": ["Waits", "True"]}, "defaults": {"Stage": "None", "Paid": 0},
    "columns": [{"label": "Letter", "read": "Kind"}, {"label": "Whose", "read": "Whose", "as": "reference"}, {"label": "Town", "read": "Town", "as": "reference"},
                {"label": "Paid", "read": "Paid"}, {"label": "Since", "read": "Since", "as": "world-tick"}, {"label": "Seen", "read": "Seen", "as": "game-tick"}]}
FILE = {"schemaVersion": 1, "lists": {"waits": WAITS}}

COMPONENTS = """    </maps>
    <components>
      <li Class="Example.GameComponent_Mail">
        <Mail_Affairs>
          <li><Kind>Prince</Kind><Stage>Waits</Stage><Whose>Faction_2</Whose><Town>WorldObject_2</Town><Paid>150</Paid><Since>3900000</Since><Seen>3600000</Seen></li>
          <li><Kind>News</Kind><Since>3900000</Since></li>
          <li><Kind>Envelope</Kind><Stage>True</Stage><Whose>Faction_99</Whose><Since>4020000</Since></li>
        </Mail_Affairs>
      </li>
    </components>
  </game>"""


class ListsFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def file(self, data, name="save-lists.json"):
        path = Path(self.tmp.name) / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_what_is_wrong_with_a_file_is_said_in_words(self):
        for change, words in (({"question": ""}, "question"), ({"select": {"component": "X"}}, "a list in it"), ({"columns": []}, "columns"),
                              ({"columns": [{"label": "A", "read": "B", "as": "moon"}]}, "moon"), ({"where": {"Stage": "Waits"}}, "list of values")):
            with self.assertRaises(save_lists.ListsError) as caught:
                save_lists.load_lists([self.file({"schemaVersion": 1, "lists": {"waits": {**WAITS, **change}}})])
            self.assertIn(words, str(caught.exception))
        with self.assertRaises(save_lists.ListsError):
            save_lists.load_lists([self.file({"schemaVersion": 2})])

    def test_one_name_in_two_files_is_refused(self):
        with self.assertRaises(save_lists.ListsError) as caught:
            save_lists.load_lists([self.file(FILE, "a.json"), self.file(FILE, "b.json")])
        self.assertIn("waits", str(caught.exception))


@needs_indexer
class SaveListsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saves, self.cache, self.lists = root / "Saves", root / "cache", root / "save-lists.json"
        self.saves.mkdir()
        text = (FIXTURES / "rimworld" / "Example.rws").read_text(encoding="utf-8")
        (self.saves / "Mail.rws").write_text(text.replace("    </maps>\n  </game>", COMPONENTS), encoding="utf-8")
        self.lists.write_text(json.dumps(FILE), encoding="utf-8")

    def tearDown(self):
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()

    def run_main(self, *args):
        out = io.StringIO()
        code = save_main([*args, "--saves", str(self.saves), "--cache", str(self.cache)], environ=ONLY_INDEXER, out=out)
        return code, out.getvalue()

    def test_a_list_shows_what_its_where_keeps_with_names_and_days(self):
        code, text = self.run_main("lists", "waits", "--lists", str(self.lists), "--json")
        self.assertEqual(code, EXIT_OK)
        found = json.loads(text)["data"]["lists"]["waits"]
        self.assertEqual(found["columns"], ["Letter", "Whose", "Town", "Paid", "Since", "Seen"])
        # The fixture's game is 3,720,000 ticks old and began at 300,000: the world's clock says 4,020,000.
        self.assertEqual(found["rows"], [["Prince", "Example Raiders", "Raider Camp", "150", "2.0 days ago", "2.0 days ago"],
                                         ["Envelope", "Faction_99", "", "0", "0.0 days ago", ""]])

    def test_with_no_name_it_says_which_lists_there_are(self):
        code, text = self.run_main("lists", "--lists", str(self.lists))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("| waits | Which letters wait for something, and since when? | 2 |", text)

    def test_a_name_there_is_none_of_is_said_in_words(self):
        code, _ = self.run_main("lists", "moons", "--lists", str(self.lists))
        self.assertEqual(code, EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
