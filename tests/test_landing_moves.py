"""land: main moving on before and while a landing is checked (landing_case.py)."""
import unittest
from unittest import mock

from landing_case import OTHER, LandingTests as Case, rows
from phobos_modkit import landing


class MainMovesOn(Case):
    def test_rows_both_sides_added_and_a_line_with_a_version(self):
        self.main_gets("list.md", rows(1, 2, 3, 4))
        self.main_gets("README.md", "# A\n\nVersion 0.2.0, built 2 December.\n\nWords.\n")
        self.edit("list.md", rows(1, 2, 5))
        self.edit("README.md", "# A\n\nVersion 0.3.0, built 3 December.\n\nMore words.\n")
        self.theirs()
        code, said = self.start("list.md", "README.md")
        self.assertEqual(code, 0, said)
        self.assertEqual(self.on_main("list.md"), rows(1, 2, 3, 4, 5))
        self.assertEqual(self.on_main("README.md"), "# A\n\nVersion 0.3.0, built 3 December.\n\nMore words.\n")
        self.assertEqual((self.read("list.md"), self.unfinished()), (rows(1, 2, 3, 4, 5), [" M b.txt"]))

    def test_another_sessions_unfinished_rows_stay_in_the_checkout(self):
        self.edit("list.md", rows(1, 2, 7), OTHER)
        self.edit("a.txt", "mine\n")
        self.main_gets("list.md", rows(1, 2, 3))
        self.assertEqual(self.start("a.txt")[0], 0)
        self.assertEqual((self.on_main("list.md"), self.read("list.md")), (rows(1, 2, 3), rows(1, 2, 3, 7)))
        kept = self.landings()[0]
        self.assertEqual(kept.side(kept.data["before"][0]).decode(), rows(1, 2, 7))     # as it stood, for a week

    def move(self):
        self.main_gets("moved.txt", f"{len(self.commits())}\n", "a move")

    def test_once_twice_and_three_times_from_the_checkout(self):
        self.moves_while_it_is_checked()

    def test_once_twice_and_three_times_from_a_copy(self):
        self.theirs()
        self.moves_while_it_is_checked(left=[" M b.txt"])

    def moves_while_it_is_checked(self, left=()):
        for times in (1, 2, 3):
            self.edit("a.txt", f"mine, {times}\n")
            self.at_gate = [self.move] * times
            code, said = self.start("a.txt")
            if times == 3:
                self.assertEqual(code, 1, said)
                self.assertIn("main moved 3 times", said)
                self.assertEqual((self.commits()[0], self.read("a.txt")), ("a move", "mine, 3\n"))
                code, said = self.resume()
            else:
                self.assertEqual(said.count("joining and checking again"), times)
            self.assertEqual((code, self.commits()[0], self.on_main("a.txt")), (0, "My work", f"mine, {times}\n"), said)
            self.assertEqual((self.read("moved.txt"), self.unfinished()), (self.on_main("moved.txt"), list(left)))
        self.assertEqual(self.commits().count("My work"), 3)

    def test_one_place_changed_by_both_stops_with_nothing_lost(self):
        self.edit("a.txt", "mine\n")
        self.theirs()
        self.main_gets("a.txt", "main's\n")
        code, said = self.start("a.txt")
        self.assertEqual(code, 1)
        self.assertIn("a.txt: both sides changed line 1", said)
        self.assertEqual((self.read("a.txt"), self.on_main("a.txt")), ("mine\n", "main's\n"))
        self.assertIn("both sides changed line 1", self.land("list")[1])
        self.assertEqual(self.land("forward", "--root", str(self.repo))[0], 3)       # nothing there is touched either
        self.assertEqual(self.read("a.txt"), "mine\n")

    def test_a_version_main_holds_already_is_not_checked_for_nothing(self):
        self.edit("a.txt", "mine\n")
        with mock.patch.object(landing.claims_run.Main, "landed", lambda *_, **__: {"kit": "0.2.0"}), \
                mock.patch.object(landing, "_versions", lambda given, environ: list(given or ())):
            code, said = self.start("a.txt", options=("--lands", "kit 0.2.0"))
        self.assertEqual((code, self.commits()), (1, ["first"]))
        self.assertIn("so 0.2.0 is taken", said)


if __name__ == "__main__":
    unittest.main()
