"""land: a failed gate and a crash at each step, and going on from there (landing_case.py)."""
import unittest
from unittest import mock

from landing_case import LONG, ME, OTHER, LandingTests as Case
from phobos_modkit import landing


class StoppedAndResumed(Case):
    def failed_and_mended(self):
        self.edit("a.txt", "BROKEN\n")
        code, said = self.start("a.txt")
        self.assertEqual((code, self.on_main("a.txt")), (1, "one\n"))
        self.assertIn("# A check failed", said)
        self.edit("a.txt", "mended\n")
        self.assertIn("holds a.txt already", self.start("a.txt")[1])
        code, said = self.resume()
        self.assertEqual((code, self.on_main("a.txt")), (0, "mended\n"), said)
        self.assertIn("Took the files again: 1 changed since", said)

    def test_a_file_of_mine_that_i_did_not_name_is_said_at_once_and_where_it_stops(self):
        self.edit("a.txt", "BROKEN\n")
        self.edit(LONG, "mine too\n")
        self.edit("b.txt", "theirs\n", OTHER)
        code, said = self.start("a.txt")
        self.assertEqual(code, 1)
        self.assertIn(f"NOT NAMED. You changed {LONG} too, and did not name it", said)
        self.assertIn(f"NOT NAMED, and it may be why: you changed {LONG} too", said)
        self.assertNotIn("b.txt too", said)
        self.assertIn(f"## Yours too, and not named\n\n- {LONG}", self.land("look", "--by", ME, "--root", str(self.repo), "--", "a.txt")[1])
        self.resume()
        self.assertEqual(len(self.landings()[0].data["stops"]), 2, "each stop is kept, not only the last")

    def test_nothing_is_said_of_a_file_i_committed_or_never_touched(self):
        self.edit("b.txt", "mine, and done\n")
        self.git(self.repo, "commit", "-q", "-m", "b", "--", "b.txt")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.write("b.txt", "changed by nobody known\n")
        with mock.patch.object(landing.checkout_state, "_claims_on", lambda *a: []), mock.patch.object(
                landing.Whose, "touched", lambda whose, path, real=landing.Whose.touched: real(self.older(whose), path)):
            self.edit("a.txt", "mine\n")
            self.assertNotIn("NOT NAMED", self.start("a.txt")[1])

    @staticmethod
    def older(whose):
        """Its notes, as if each had been made an hour ago: a commit's time counts whole seconds."""
        for notes in whose.notes.values():
            for note in notes.values():
                note["at"] = "2020-01-01T00:00:00+00:00"
        return whose

    def test_a_failed_gate_in_the_checkout(self):
        self.failed_and_mended()

    def test_a_failed_gate_in_a_copy(self):
        self.theirs()
        self.failed_and_mended()

    def crashes(self, left=()):
        """The command dies at one of git's own steps; resume ends with one commit, and nothing lost."""
        real = landing.git
        for step in ("fetch", "reset", "add", "commit", "push", "update-index", "merge"):
            self.edit("a.txt", f"{step}\n")
            died = []

            def dying(folder, *words, step=step, died=died, **more):
                if words[0] == step and not died:
                    died.append(step)
                    raise KeyboardInterrupt
                return real(folder, *words, **more)
            with self.subTest(step=step):
                with mock.patch.object(landing, "git", dying):
                    try:
                        self.start("a.txt")
                    except KeyboardInterrupt:
                        pass
                if any(x.unfinished for x in self.landings()):
                    code, said = self.resume()
                    self.assertEqual(code, 0, said)
                self.assertEqual((self.on_main("a.txt"), self.unfinished()), (f"{step}\n", list(left)))
                self.assertEqual(self.commits().count("My work"), self.commits().index("first"))

    def test_a_crash_at_each_step_in_the_checkout(self):
        self.crashes()

    def test_a_crash_at_each_step_with_a_copy(self):
        self.theirs()
        self.crashes([" M b.txt"])

    def test_a_crash_between_the_commit_and_its_note(self):
        self.edit("a.txt", "mine\n")
        real = landing.Landing.save

        def dying(landed, **fields):
            if fields.get("stage") == "committed":
                raise KeyboardInterrupt
            return real(landed, **fields)
        with mock.patch.object(landing.Landing, "save", dying), self.assertRaises(KeyboardInterrupt):
            self.start("a.txt")
        code, said = self.resume("--as-taken")
        self.assertEqual((code, self.commits(), self.unfinished()), (0, ["My work", "first"], []), said)

    def test_a_crash_after_the_push(self):
        self.edit("a.txt", "mine\n")
        with mock.patch.object(landing, "afterwards", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.start("a.txt")
        self.assertEqual((self.resume()[0], self.commits()), (0, ["My work", "first"]))

    def test_a_tag_is_put_on_and_never_moved(self):
        self.edit("a.txt", "mine\n")
        self.assertEqual(self.start("a.txt", options=("--tag", "v0.1.0"))[0], 0)
        self.assertIn("refs/tags/v0.1.0", self.git(self.repo, "ls-remote", "origin"))
        self.edit("a.txt", "more\n")
        self.assertIn("a tag is never moved", self.start("a.txt", options=("--tag", "v0.1.0"))[1])
        self.assertEqual(self.resume("--tag", "v0.1.1")[0], 0)

    def test_drop_forgets_the_record_alone(self):
        self.edit("a.txt", "BROKEN\n")
        self.start("a.txt")
        self.assertEqual(self.land("drop", self.landings()[0].data["id"])[0], 0)
        self.assertEqual((self.landings(), self.read("a.txt")), ([], "BROKEN\n"))


if __name__ == "__main__":
    unittest.main()
