"""pictures: a made-up repository with one set of pictures, its sources committed before and after the pictures were taken."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import pictures

CONFIG = {"schemaVersion": 1, "sets": [{"name": "kit", "folder": "docs/images/kit", "sources": ["src/Kit"],
                                        "what": "The kit's pieces.", "take": "start the game with -take-pictures=FOLDER",
                                        "game": "somegame", "argument": "-take-pictures={folder}"}]}


class FakeGame:
    name = "Some Game"
    processes = ("SomeGame.exe",)


def git(root, *args, when=None):
    env = {**os.environ, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when} if when else None
    subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True, env=env)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


class PicturesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        git(self.root, "init", "-q")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"),
                           ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        write(self.root / "config" / "pictures.json", json.dumps(CONFIG))
        write(self.root / "src" / "Kit" / "Rows.cs", "class Rows { }\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "kit", when="2026-12-01T10:00:00Z")
        self.folder = self.root / "docs" / "images" / "kit"

    def tearDown(self):
        self.temp.cleanup()

    def take(self, when, pieces=("rows",), leave_out=()):
        write(self.folder / "pictures.json", json.dumps({"taken": when, "framework": "0.475.0", "pieces": list(pieces)}))
        for piece in pieces:
            if piece not in leave_out:
                (self.folder / f"{piece}.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    def state(self):
        return pictures.check(self.root, pictures.sets(self.root)[0])

    def commit_change(self, when):
        write(self.root / "src" / "Kit" / "Rows.cs", "class Rows { int shaded; }\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "rows", when=when)

    def test_never_taken_until_the_game_writes_its_file(self):
        self.assertEqual(self.state()["state"], pictures.NEVER)

    def test_fresh_when_taken_after_the_last_change(self):
        self.commit_change("2026-12-02T10:00:00Z")
        self.take("2026-12-03T10:00:00Z")
        found = self.state()
        self.assertEqual(found["state"], pictures.FRESH)
        self.assertEqual(found["made_by"], {"framework": "0.475.0"})

    def test_stale_when_the_code_changed_after(self):
        self.take("2026-12-02T10:00:00Z")
        self.commit_change("2026-12-04T10:00:00Z")
        self.assertEqual(self.state()["state"], pictures.STALE)

    def test_an_uncommitted_change_is_named(self):
        self.commit_change("2026-12-02T10:00:00Z")
        self.take("2026-12-03T10:00:00Z")
        write(self.root / "src" / "Kit" / "Rows.cs", "class Rows { int edged; }\n")
        found = self.state()
        self.assertEqual(found["state"], pictures.CHANGED)
        self.assertEqual(found["uncommitted"], ["src/Kit/Rows.cs"])

    def test_a_picture_named_but_not_there(self):
        self.take("2026-12-03T10:00:00Z", pieces=("rows", "tiles"), leave_out=("tiles",))
        found = self.state()
        self.assertEqual(found["state"], pictures.MISSING)
        self.assertEqual(found["missing"], ["tiles"])

    def test_the_report_never_fails_and_says_how_to_take_them(self):
        self.take("2026-11-01T10:00:00Z")
        out = io.StringIO()
        self.assertEqual(pictures.main(["list", "--root", str(self.root)], out), pictures.EXIT_OK)
        text = out.getvalue()
        self.assertIn("0 of 1 sets fresh", text)
        self.assertIn("start the game with -take-pictures=FOLDER", text)

    def test_gate_mode_is_one_line_per_set_and_exits_one(self):
        out = io.StringIO()
        self.assertEqual(pictures.main(["list", "--root", str(self.root), "--gate"], out), pictures.EXIT_NOT_FRESH)
        self.assertEqual(out.getvalue().splitlines(), [
            "Pictures kit: never taken (no pictures.json in docs/images/kit). To take them again: start the game with "
            "-take-pictures=FOLDER."])
        self.take("2026-12-03T10:00:00Z")
        out = io.StringIO()
        self.assertEqual(pictures.main(["list", "--root", str(self.root), "--gate"], out), pictures.EXIT_OK)
        self.assertEqual(out.getvalue(), "")

    def run_take(self, apply, runner=None, running=None):
        environ = {"PHOBOS_MODKIT_CACHE": str(self.root / "cache")}
        program = self.root / "game" / "SomeGame.exe"
        with mock.patch.object(pictures, "_game", return_value=(FakeGame(), program)):
            return pictures.take(self.root, pictures.sets(self.root)[0], apply, environ, runner=runner or self.fake_game,
                                 running=running or (lambda names: set()))

    def fake_game(self, command, **options):
        """The game as the run expects it: writes two pictures and its list into the folder its argument names, then closes."""
        self.started = command
        folder = Path(command[1].split("=", 1)[1])
        for piece in ("rows", "tiles"):
            (folder / f"{piece}.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (folder / "pictures.json").write_text(json.dumps({"taken": "2026-12-09T10:00:00Z", "pieces": ["rows", "tiles"]}))

    def test_take_without_apply_only_says_what_it_would_do(self):
        plan = self.run_take(False)
        self.assertFalse(plan["applied"])
        self.assertTrue(plan["argument"].startswith("-take-pictures="))
        self.assertFalse(self.folder.exists())

    def test_take_starts_the_game_and_copies_what_it_wrote(self):
        plan = self.run_take(True)
        self.assertEqual(plan["copied"], ["rows.png", "tiles.png", "pictures.json"])
        self.assertEqual(self.started[1], "-take-pictures=" + plan["staging"])
        self.assertEqual(self.state()["pieces"], ["rows", "tiles"])

    def test_take_runs_on_its_own_data_folder_and_keeps_the_players_log(self):
        logs = self.root / "Logs"
        logs.mkdir()
        (logs / "Player.log").write_text("the player's own log\n", encoding="utf-8")

        class GuardedGame(FakeGame):
            game = "somegame"

            def log_folder(self):
                return logs

            def run_arguments(self, data):
                return [f"-data={data}"]

            def prepare_run(self, data, ids=None):
                self.prepared = (data, ids)

        game = GuardedGame()

        def runner(command, **options):
            (logs / "Player.log").write_text("the run's log\n", encoding="utf-8")
            self.fake_game([command[0], command[2]], **options)
            self.started = command

        environ = {"PHOBOS_MODKIT_CACHE": str(self.root / "cache")}
        with mock.patch.object(pictures, "_game", return_value=(game, self.root / "game" / "SomeGame.exe")):
            plan = pictures.take(self.root, pictures.sets(self.root)[0], True, environ, runner=runner, running=lambda names: set())
        self.assertEqual(self.started[1], "-data=" + str(Path(plan["staging"]) / "data"))
        self.assertEqual(game.prepared[1], None)
        self.assertEqual((logs / "Player.log").read_text(encoding="utf-8"), "the player's own log\n")
        self.assertEqual((Path(plan["staging"]) / "logs" / "Player.log").read_text(encoding="utf-8"), "the run's log\n")

    def test_take_refuses_while_the_game_runs_or_when_it_wrote_nothing(self):
        with self.assertRaisesRegex(pictures.PicturesError, "is running"):
            self.run_take(True, running=lambda names: {"SomeGame.exe"})
        with self.assertRaisesRegex(pictures.PicturesError, "closed without writing"):
            self.run_take(True, runner=lambda command, **options: None)
        self.assertFalse(self.folder.exists())

    def test_json_and_a_set_by_name(self):
        out = io.StringIO()
        self.assertEqual(pictures.main(["list", "--root", str(self.root), "--set", "kit", "--json"], out), pictures.EXIT_OK)
        self.assertEqual(json.loads(out.getvalue())["data"]["sets"][0]["state"], pictures.NEVER)

    def test_refuses_a_repository_with_no_list_or_an_unknown_set(self):
        out = io.StringIO()
        self.assertEqual(pictures.main(["list", "--root", str(self.root), "--set", "nope"], out), pictures.EXIT_REFUSED)
        (self.root / "config" / "pictures.json").unlink()
        self.assertEqual(pictures.main(["list", "--root", str(self.root)], io.StringIO()), pictures.EXIT_REFUSED)


if __name__ == "__main__":
    unittest.main()
