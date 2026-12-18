"""claims: a file is one claim however it is written (1.281.0, the owner's card claims-one-name): `take` inside a repository names a
path as "<repository> <path>", and a bare path taken before still clashes with it. Folders made by hand: no git is run."""
import io
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import claims


class FileClaimTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.board = base / "claims.json"
        self.environ = {"PHOBOS_CLAIMS": str(self.board), "PHOBOS_COMPANION_GAMES": str(base / "no-games.json")}
        # A game's repository, with the kit as a submodule and a worktree of its own elsewhere.
        self.game = base / "game-repo"
        (self.game / ".git" / "modules" / "external" / "kit").mkdir(parents=True)
        (self.game / "config").mkdir()
        (self.game / "config" / "decisions.json").write_text("{}", encoding="utf-8")
        self.kit = self.game / "external" / "kit"
        (self.kit / "python").mkdir(parents=True)
        (self.kit / ".git").write_text("gitdir: ../../.git/modules/external/kit\n", encoding="utf-8")
        self.worktree = base / "worktrees" / "wt"
        (self.worktree / "config").mkdir(parents=True)
        (self.worktree / ".git").write_text(f"gitdir: {(self.game / '.git' / 'worktrees' / 'wt').as_posix()}\n", encoding="utf-8")
        self.outside = base / "outside"
        self.outside.mkdir()

    def run_cli(self, cwd, *argv):
        out = io.StringIO()
        return claims.main(list(argv), out, self.environ, cwd=cwd), out.getvalue()

    def test_a_path_is_named_with_its_repository(self):
        self.assertEqual("game-repo config/decisions.json", claims.in_repository("config/decisions.json", self.game))
        self.assertEqual("game-repo config/decisions.json", claims.in_repository("decisions.json", self.game / "config"))
        self.assertEqual("game-repo config/decisions.json", claims.in_repository(str(self.game / "config" / "decisions.json"),
                                                                                  self.outside))

    def test_inside_a_submodule_it_is_the_repository_that_holds_it(self):
        self.assertEqual("game-repo config/decisions.json", claims.in_repository("config/decisions.json", self.kit / "python"))

    def test_a_worktree_is_its_repository_with_paths_from_its_own_top(self):
        self.assertEqual("game-repo config/new.json", claims.in_repository("config/new.json", self.worktree))

    def test_other_words_stay_as_they_are(self):
        for words in ("phobos-modkit 1.281.0", "1.281.0", "row 237", "D'thorga Framework 0.774.0", "game-repo config/x.json"):
            self.assertEqual(words, claims.in_repository(words, self.game))
        self.assertEqual("config/decisions.json", claims.in_repository("config/decisions.json", self.outside),
                         "outside a repository a path stays bare")

    def test_both_spellings_are_one_claim(self):
        code, out = self.run_cli(self.kit / "python", "take", "config/decisions.json", "--by", "session-a")
        self.assertEqual(claims.EXIT_OK, code)
        self.assertIn("Claimed: game-repo config/decisions.json", out)
        code, out = self.run_cli(self.outside, "take", "game-repo config/decisions.json", "--by", "session-b")
        self.assertEqual(claims.EXIT_REFUSED, code)
        self.assertIn("session-a", out)

    def test_an_old_bare_claim_still_clashes_and_is_let_go_by_its_words(self):
        claims.take(self.board, "config/decisions.json", "session-a")
        self.assertTrue(claims.clash("config/decisions.json", "game-repo config/decisions.json"))
        self.assertFalse(claims.clash("game-repo config/decisions.json", "other-repo config/decisions.json"))
        code, out = self.run_cli(self.game, "take", "config/decisions.json", "--by", "session-b")
        self.assertEqual(claims.EXIT_REFUSED, code)
        self.assertIn("worded another way", out)
        code, out = self.run_cli(self.game, "release", "config/decisions.json", "--by", "session-a")
        self.assertEqual(claims.EXIT_OK, code)
        self.assertEqual([], claims.read_board(self.board))

    def test_a_new_claim_is_let_go_from_anywhere_in_the_repository(self):
        self.run_cli(self.game, "take", "config/decisions.json", "--by", "session-a")
        code, _ = self.run_cli(self.kit / "python", "release", "config/decisions.json", "--by", "session-a")
        self.assertEqual(claims.EXIT_OK, code)
        self.assertEqual([], claims.read_board(self.board))

    def test_versions_and_rows_are_not_files(self):
        self.assertFalse(claims.clash("phobos-modkit 1.281.0", "game-repo 1.281.0"))
        self.assertFalse(claims.clash("row 12", "config/decisions.json"))


if __name__ == "__main__":
    unittest.main()
