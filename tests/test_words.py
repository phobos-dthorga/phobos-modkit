"""words: texts read by a game's table, what asks for each, what is seen in it, and answers kept for what was read (no Companion, no game)."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import words, words_cli

KEYED = """<?xml version="1.0" encoding="utf-8"?>
<LanguageData>
  <!-- <Mod_Old>not a text</Mod_Old> -->
  <Mod_Refuse>It holds {COUNT} &amp; no more.</Mod_Refuse>
  <Mod_Left>Nothing needs this.</Mod_Left>
  <Mod_Setting10>Ten in a day</Mod_Setting10>
  <Mod_RouteLostHold>Waiting</Mod_RouteLostHold>
  <Mod_Tip>Press "Send a convoy" or "Send nobody".</Mod_Tip>
  <Mod_Send>Send a convoy</Mod_Send>
  <Mod_Wear>It loses 30% in 45 days.</Mod_Wear>
</LanguageData>
"""
DEFS = """<?xml version="1.0" encoding="utf-8"?>
<Defs>
  <ThingDef>
    <defName>Mod_Lamp</defName>
    <label>lamp</label>
    <description>A lamp.\\n\\nIt draws 50 watts.</description>
    <watts>50</watts>
    <stages>
      <li><label>dim</label></li>
      <li><label>bright</label></li>
    </stages>
  </ThingDef>
</Defs>
"""
CODE = """class Thing
{
    // "Mod_Left" is only a comment here.
    string Refuse(int count)
    {
        return "Mod_Refuse".Translate(count.Named("COUNT"));
    }

    void Draw(string prefix)
    {
        Row("Mod_Setting");
        Show("Mod_Tip"); Show("Mod_Send");
        Wear("Mod_Wear", 0.3f);
        var after = waiting switch { true => "LostHold", _ => "LostTurn" };
        Show("Mod_Route" + after);
    }
}
"""


class WordsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "some-repository"
        self.environ = {"PHOBOS_WORDS": str(Path(self.temp.name) / "answers")}
        self.write("mods/Mod/Languages/English/Keyed/Mod.xml", KEYED)
        self.write("mods/Mod/Defs/Lamp.xml", DEFS)
        self.write("src/Thing.cs", CODE)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def texts(self, game="rimworld"):
        return words.read(self.root, game)[0]

    def findings(self, text_id):
        return {kind for kind, _words in self.texts()[text_id].findings}

    def run_main(self, *argv):
        out = io.StringIO()
        code = words_cli.main([argv[0], "--root", str(self.root), "--game", "rimworld", "--json", *argv[1:]], out=out, environ=self.environ)
        return code, json.loads(out.getvalue())["data"]

    def test_keys_and_fields_are_read_with_their_lines_and_never_a_comment(self):
        texts = self.texts()
        self.assertEqual("It holds {COUNT} & no more.", texts["Mod_Refuse"].text)
        self.assertEqual(4, texts["Mod_Refuse"].line)
        self.assertNotIn("Mod_Old", texts)
        self.assertEqual("A lamp.\n\nIt draws 50 watts.", texts["ThingDef/Mod_Lamp.description"].text)
        self.assertEqual(["dim", "bright"], [texts[f"ThingDef/Mod_Lamp.stages.li.label{end}"].text for end in ("", "#2")])

    def test_a_key_has_the_whole_statement_that_asks_for_it(self):
        one = self.texts()["Mod_Refuse"]
        self.assertEqual(("src/Thing.cs", 6, False), (one.proof[0].file, one.proof[0].line, one.from_pieces))
        self.assertIn("Named(", one.proof[0].lines[0])

    def test_a_key_made_of_pieces_is_found_by_its_beginning(self):
        texts = self.texts()
        self.assertTrue(texts["Mod_Setting10"].from_pieces)       # the beginning is handed on whole
        self.assertTrue(texts["Mod_RouteLostHold"].from_pieces)   # the beginning is put to an ending
        self.assertEqual("nobody-asks", texts["Mod_Left"].findings[0][0])

    def test_a_quoted_name_must_be_one_of_the_texts_or_listed(self):
        self.assertEqual(["It quotes \"Send nobody\", and no text here is called that"], [said for kind, said in self.texts()["Mod_Tip"].findings if kind == "names-nothing"])
        self.write("config/words.json", json.dumps({"names": ["Send nobody"], "avoid": [{"match": "lamps?", "why": "say light"}]}))
        self.assertNotIn("names-nothing", self.findings("Mod_Tip"))
        self.assertIn("avoided", self.findings("ThingDef/Mod_Lamp.description"))

    def test_a_figure_is_pointed_at_only_when_nothing_beside_it_has_it(self):
        self.assertNotIn("figure", self.findings("ThingDef/Mod_Lamp.description"))
        self.assertEqual(["It states 45, which nothing shown beside it has"], [said for kind, said in self.texts()["Mod_Wear"].findings if kind == "figure"])

    def test_a_placeholder_alone_in_brackets_needs_a_twin_without_it(self):
        self.write("mods/Mod/Languages/English/Keyed/Trade.xml", """<LanguageData>
  <Mod_Trader>Our trader ({TRADER}) has steel.</Mod_Trader>
  <Mod_Town>{TOWN} ({KIND})</Mod_Town>
  <Mod_TownPlain>{TOWN}</Mod_TownPlain>
  <Mod_Where>{TOWN} ({KM} km {BEARING})</Mod_Where>
</LanguageData>
""")
        self.assertEqual(["\"({TRADER})\" shows as \"()\" when its value is empty, and no text has the words without it"],
                         [said for kind, said in self.texts()["Mod_Trader"].findings if kind == "bracket-hole"])
        self.assertNotIn("bracket-hole", self.findings("Mod_Town"))
        self.assertNotIn("bracket-hole", self.findings("Mod_Where"))

    def test_an_answer_holds_until_the_words_or_the_proof_change(self):
        one = self.texts()["Mod_Refuse"]
        words.judge(self.root, one, "agent:reader", {"true": "yes"}, against="src/Thing.cs:6", environ=self.environ)
        kept = words.read_kept(words.kept_file(self.root, self.environ))
        self.assertEqual("read", words.state_of(one, kept)[0])
        self.write("src/Thing.cs", "// a line more\n" + CODE)
        self.assertEqual("read", words.state_of(self.texts()["Mod_Refuse"], kept)[0])
        self.write("src/Thing.cs", CODE.replace("count.Named", "most.Named"))
        self.assertEqual(("changed", "what shows it changed since it was judged"), words.state_of(self.texts()["Mod_Refuse"], kept))
        self.write("mods/Mod/Languages/English/Keyed/Mod.xml", KEYED.replace("no more", "nothing more"))
        self.assertEqual(("changed", "its words changed since it was judged"), words.state_of(self.texts()["Mod_Refuse"], kept))

    def test_the_owners_answer_outweighs_a_sessions_and_doubts_come_first(self):
        texts = self.texts()
        words.judge(self.root, texts["Mod_Send"], "agent:reader", {"plain": "unsure"}, note="a convoy of what?", environ=self.environ)
        kept = words.read_kept(words.kept_file(self.root, self.environ))
        self.assertEqual("Mod_Send", words.queue(texts, kept)[0][0].id)
        words.judge(self.root, texts["Mod_Send"], "owner", {"plain": "yes"}, environ=self.environ)
        kept = words.read_kept(words.kept_file(self.root, self.environ))
        self.assertEqual(("settled", ""), words.state_of(texts["Mod_Send"], kept))
        words.take_back(self.root, "Mod_Send", "owner", self.environ)
        self.assertEqual("doubted", words.state_of(texts["Mod_Send"], words.read_kept(words.kept_file(self.root, self.environ)))[0])

    def test_a_session_must_say_against_what_and_what_is_wrong(self):
        one = self.texts()["Mod_Refuse"]
        for by, answers, extra in (("agent:reader", {"true": "yes"}, {}), ("agent:reader", {"plain": "no"}, {}), ("somebody", {"true": "yes"}, {}), ("owner", {}, {}),
                                   ("owner", {"true": "perhaps"}, {}), ("owner", {"true": "yes"}, {"read_text": "0000"})):
            with self.assertRaises(words.WordsError):
                words.judge(self.root, one, by, answers, environ=self.environ, **extra)
        self.assertFalse(words.kept_file(self.root, self.environ).exists())

    def test_an_answer_given_in_a_worktree_is_kept_with_the_repository(self):
        tree = Path(self.temp.name) / "lines"
        tree.mkdir()
        (tree / ".git").write_text("gitdir: K:/somewhere/some-repository/.git/worktrees/lines\n", encoding="utf-8")
        self.assertEqual(words.kept_file(self.root, self.environ), words.kept_file(tree, self.environ))

    def test_a_json_file_of_keys_tells_two_mods_apart(self):
        for mod in ("One", "Two"):
            self.write(f"translations/{mod}/en.json", json.dumps({"lamp.lit": f"{mod} is lit"}, indent=2))
        self.write("src/Lit.cs", 'class Lit { string Say() => Text("lamp.lit"); }\n')
        texts = self.texts("ostranauts")
        self.assertEqual({"One/lamp.lit": 1, "Two/lamp.lit": 1}, {key: one.asks for key, one in texts.items()})

    def test_the_command_answers_and_refuses(self):
        code, data = self.run_main("summary")
        self.assertEqual((0, 11, 1), (code, data["texts"], data["findings"]["nobody-asks"]))
        code, data = self.run_main("list", "--finding", "nobody-asks")
        self.assertEqual(["Mod_Left"], [one["id"] for one in data["texts"]])
        code, data = self.run_main("show", "--id", "Mod_Refuse")
        self.assertEqual("src/Thing.cs", data["proof"][0]["file"])
        code, data = self.run_main("judge", "--id", "Mod_Left", "--by", "agent:reader", "--worth", "no", "--note", "nothing uses it")
        self.assertEqual((0, True), (code, data["ok"]))
        code, data = self.run_main("judge", "--id", "Mod_Lef", "--by", "owner", "--true", "yes")
        self.assertEqual((words_cli.EXIT_REFUSED, "no text is called Mod_Lef: perhaps Mod_Left"), (code, data["refusal"]))

    def listed(self, *argv):
        code, data = self.run_main("list", *argv)
        self.assertEqual(0, code)
        return data

    def test_the_list_says_how_all_of_them_stand_and_what_was_said(self):
        data = self.listed()
        self.assertEqual(sum(data["states"].values()), data["all"])
        self.assertEqual(sum(data["folders"].values()), data["all"])
        self.assertEqual(data["texts"][0]["answers"], {})
        folder = sorted(data["folders"])[0]
        self.assertEqual(self.listed("--in", folder)["folders"], data["folders"], "the other folders stay to choose from")

    def test_the_texts_a_changed_file_shows_are_found_by_it(self):
        self.assertIn("Mod_Wear", [one["id"] for one in self.listed("--shown-by", "src/Thing.cs", "--top", "99")["texts"]])
        self.assertEqual(self.listed("--shown-by", "src/Thin")["total"], 0, "a path is a file or a folder, never the beginning of one")

    def test_a_word_twice_in_a_row_is_seen_but_never_across_a_placeholder_or_a_name(self):
        self.write("mods/Mod/Languages/English/Keyed/Twice.xml", """<LanguageData>
  <Mod_Twice>It goes in in better condition.</Mod_Twice>
  <Mod_Across>{TOWN} {TOWN} trades.</Mod_Across>
  <Mod_Cased>That That is a ship's name.</Mod_Cased>
  <Mod_Apart>It is is'nt.</Mod_Apart>
</LanguageData>
""")
        self.assertEqual(["\"in in\""], [said for kind, said in self.texts()["Mod_Twice"].findings if kind == "repeated"])
        for text_id in ("Mod_Across", "Mod_Apart"):
            self.assertNotIn("repeated", self.findings(text_id), text_id)
        self.assertIn("repeated", self.findings("Mod_Cased"), "the same word in the same case, however it is written")

    def test_the_check_fails_on_what_is_not_accepted_and_names_an_accept_that_excuses_nothing(self):
        code, data = self.run_main("check")
        self.assertEqual((words_cli.EXIT_FOUND, False), (code, data["ok"]))
        self.assertEqual([("Mod_Left", "nobody-asks")], [(one["id"], one["finding"]) for one in data["failed"]])
        self.assertEqual([], [one for one in data["failed"] if one["finding"] in ("figure", "names-nothing")], "a report's findings never fail")
        self.write("config/words.json", json.dumps({"accept": [{"id": "Mod_Left", "finding": "nobody-asks", "why": "a tie-in asks for it"},
                                                               {"id": "Mod_Send", "finding": "repeated", "why": "kept from before"}]}))
        code, data = self.run_main("check")
        self.assertEqual((words_cli.EXIT_OK, ["Mod_Left"], ["Mod_Send"]),
                         (code, [one["id"] for one in data["accepted"]], [one["id"] for one in data["unused"]]))

    def test_an_accept_needs_a_finding_the_check_fails_on_and_why(self):
        for entry in ({"id": "Mod_Left", "finding": "figure", "why": "x"}, {"id": "Mod_Left", "finding": "nobody-asks", "why": " "}, {"finding": "nobody-asks", "why": "x"}):
            self.write("config/words.json", json.dumps({"accept": [entry]}))
            code, data = self.run_main("check")
            self.assertEqual(words_cli.EXIT_REFUSED, code, entry)

    def test_a_game_with_no_table_is_refused(self):
        with self.assertRaises(words.WordsError):
            words.table_for("some other game")


if __name__ == "__main__":
    unittest.main()
