"""ideas: what no design list holds, left by a session or asked of an AI, kept or waved away by the person. Synthetic words and folders only."""
import io
import json
from unittest import mock

import unittest

import support
from phobos_modkit import ideas
from test_design_plan import Base, Repo, one, project


class Ideas(Base):
    def setUp(self):
        super().setUp()
        self.environ["PHOBOS_IDEAS"] = str(self.base / "ideas.json")

    def run_it(self, *argv, given=""):
        out = io.StringIO()
        code = ideas.main([*argv, "--json"], out, self.environ, io.BytesIO(given.encode()))
        return code, json.loads(out.getvalue())["data"]

    def leave(self, idea, **more):
        return ideas.leave(idea, environ=self.environ, **more)

    def test_a_session_leaves_one_with_why_and_the_person_reads_it(self):
        code, said = self.run_it("leave", "--by", "Lamp pictures", given="Let the lamp dim at dawn\nIt burns oil all night.\nNobody asked.")
        self.assertEqual((0, "left"), (code, said["idea"]["how"]))
        [found] = self.run_it("list")[1]["ideas"]
        self.assertEqual(("Let the lamp dim at dawn", "It burns oil all night. Nobody asked.", "Lamp pictures"), (found["idea"], found["why"], found["by"]))

    def test_the_newest_five_stand_and_those_the_person_keeps(self):
        first = self.leave("Number zero stands alone")
        ideas.settle(first["id"], True, self.environ)
        words = ("bees", "wells", "roofs", "boats", "gates", "lanterns", "kettles")
        for word in words:
            self.leave(f"Something about {word}")
        self.assertEqual([f"Something about {w}" for w in reversed(words[2:])] + ["Number zero stands alone"], [i["idea"] for i in ideas.listed(self.environ)])

    def test_one_waved_away_is_not_offered_again_in_nearly_the_same_words(self):
        one_ = self.leave("Let the garden lamp dim slowly at dawn")
        with self.assertRaisesRegex(ideas.IdeaError, "stands already"):
            self.leave("let the garden lamp dim slowly at dawn")
        self.assertEqual(0, self.run_it("wave", one_["id"])[0])
        code, said = self.run_it("leave", given="Let the lamp dim at dawn in the garden, slowly")
        self.assertEqual((3, True), (code, "waved away" in said["refusal"]))
        self.leave("Let the bees have a door of their own")
        self.assertEqual(3, self.run_it("keep", one_["id"])[0])

    def test_what_is_no_idea_is_refused(self):
        for given in ("", "x" * 300):
            self.assertEqual(3, self.run_it("leave", given=given)[0])
        (self.base / "ideas.json").write_text("{", encoding="utf-8")
        self.assertEqual(3, self.run_it("leave", given="An idea")[0])
        self.assertEqual("{", (self.base / "ideas.json").read_text(encoding="utf-8"))

    def test_an_ai_is_given_what_is_planned_and_what_there_was_and_its_answer_is_kept_as_its_own(self):
        repo = Repo(self.base, "repo")
        repo.lists(project("ab", [one("ab-s1"), one("ab-s2", go="waits")]))
        self.games(repo)
        waved = self.leave("Paint every door green")
        ideas.settle(waved["id"], False, self.environ)
        text = self.run_it("ask")[1]["text"]
        for words in ("repo, ", "Paint every door green"):
            self.assertIn(words, text)
        self.assertNotIn(str(self.base), text)
        code, said = self.run_it("answered", "--by", "An AI", given='Well: {"idea": "A bell by the well", "why": "To call for help.", "repository": "repo"}')
        self.assertEqual((0, "asked", "An AI", "repo"), (code, said["idea"]["how"], said["idea"]["by"], said["idea"]["repository"]))
        self.assertEqual(3, self.run_it("answered", given="I have none.")[0])
        with mock.patch.object(ideas, "MAX_GIVEN", 5):
            self.assertIn("left out", self.run_it("ask")[1]["text"])


if __name__ == "__main__":
    unittest.main()
