"""screen-notes: what the owner flagged in D'thorga Companion, listed, resolved and reopened (1.41.0)."""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import screen_notes


def write_note(folder, note_id, time, words, page="Mods", picture=True, **more):
    where = Path(folder) / note_id
    where.mkdir(parents=True)
    (where / "note.json").write_text(json.dumps({
        "format": 1, "time": time, "game": "Sample Game", "page": page, "address": f"dthorga://{page.lower()}/sample",
        "words": words, "version": "0.22.0", "window": {"width": 1600, "height": 900}, **more}), encoding="utf-8")
    if picture:
        (where / "picture.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    return where


class ScreenNotesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name) / "screen-notes"
        self.environ = {screen_notes.VARIABLE: str(self.folder)}

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = screen_notes.main(list(argv), out, self.environ)
        return code, out.getvalue()

    def test_the_folder_is_the_companions_unless_named(self):
        self.assertEqual(screen_notes.folder(self.environ), self.folder)
        found = screen_notes.folder({"LOCALAPPDATA": self.temp.name})
        self.assertEqual(found.name, "screen-notes")

    def test_open_notes_newest_first_with_their_picture(self):
        write_note(self.folder, "20261119-090000", "2026-11-18T22:00:00+00:00", "The chart overlaps")
        write_note(self.folder, "20261119-100000", "2026-11-18T23:00:00+00:00", "", page="Timeline", picture=False)
        (self.folder / "not-a-note").mkdir()
        found = screen_notes.notes(self.folder)
        self.assertEqual([n["id"] for n in found], ["20261119-100000", "20261119-090000"])
        self.assertIsNone(found[0]["picture"])
        self.assertTrue(found[1]["picture"].endswith("picture.png"))
        self.assertEqual(found[1]["window"], {"width": 1600, "height": 900})

    def test_resolve_hides_a_note_until_all_is_asked_and_reopen_brings_it_back(self):
        write_note(self.folder, "20261119-090000", "2026-11-18T22:00:00+00:00", "Too small")
        note = screen_notes.resolve(self.folder, "20261119-090000", "Made the text larger",
                                    now=datetime(2026, 11, 19, tzinfo=timezone.utc))
        self.assertEqual(note["resolved"], {"time": "2026-11-19T00:00:00+00:00", "how": "Made the text larger"})
        self.assertEqual(screen_notes.notes(self.folder), [])
        self.assertEqual(len(screen_notes.notes(self.folder, include_resolved=True)), 1)
        screen_notes.reopen(self.folder, "20261119-090000")
        self.assertEqual(len(screen_notes.notes(self.folder)), 1)
        self.assertTrue((self.folder / "20261119-090000" / "note.json").is_file())

    def test_refusals(self):
        write_note(self.folder, "20261119-090000", "2026-11-18T22:00:00+00:00", "x")
        with self.assertRaises(screen_notes.NoteError):
            screen_notes.resolve(self.folder, "../elsewhere", "done")
        with self.assertRaises(screen_notes.NoteError):
            screen_notes.resolve(self.folder, "20261119-090001", "done")
        with self.assertRaises(screen_notes.NoteError):
            screen_notes.resolve(self.folder, "20261119-090000", "   ")
        with self.assertRaises(screen_notes.NoteError):
            screen_notes.reopen(self.folder, "20261119-090000")

    def test_a_question_carries_the_text_it_is_about_and_an_older_note_has_neither(self):
        write_note(self.folder, "20261203-051200", "2026-12-02T18:12:00+00:00", "Is this all good?", kind="question",
                   shown="2 of 605 things could not be found:\nChinook")
        write_note(self.folder, "20261119-090000", "2026-11-18T22:00:00+00:00", "Too small")
        asked, older = screen_notes.notes(self.folder)
        self.assertEqual(("question", "off", ""), (asked["kind"], older["kind"], older["shown"]))
        code, text = self.run_cli("show", "20261203-051200")
        self.assertEqual(code, 0)
        for part in ("a question", "Is this all good?", "2 of 605 things could not be found:\nChinook", "picture.png",
                     "screen-notes resolve 20261203-051200"):
            self.assertIn(part, text)
        code, text = self.run_cli("show", "20261119-090000", "--json")
        self.assertEqual("Too small", json.loads(text)["data"]["note"]["words"])
        self.assertNotIn("What the page said", text)
        code, text = self.run_cli("show", "20261119-090001")
        self.assertEqual(code, screen_notes.EXIT_REFUSED)

    def test_command_line(self):
        code, text = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("never saved a note", text)
        write_note(self.folder, "20261119-090000", "2026-11-18T22:00:00+00:00", "The chart overlaps")
        code, text = self.run_cli("list", "--json")
        data = json.loads(text)["data"]
        self.assertEqual(data["open"], 1)
        code, text = self.run_cli("resolve", "20261119-090000", "--how", "Moved the legend")
        self.assertEqual(code, 0)
        self.assertIn("dealt with", text)
        code, text = self.run_cli("resolve", "nonsense", "--how", "x")
        self.assertEqual(code, screen_notes.EXIT_REFUSED)
        code, text = self.run_cli("list", "--all")
        self.assertIn("Moved the legend", text)


class BriefAndPartsTests(unittest.TestCase):
    """1.261.0: the owner's screen note of 15 Dec 2026 reached no session in the game's repository, and its picture of a long page
    was one strip 16,123 pixels tall."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.folder = base / "screen-notes"
        (base / "repo").mkdir()
        (base / "other").mkdir()
        (base / "games.json").write_text(json.dumps({"root": str(base), "games": [
            {"id": "sample", "name": "Sample Game", "repositories": ["repo"]},
            {"id": "other", "name": "Other Game", "repositories": ["other"]}]}), encoding="utf-8")
        self.base = base
        self.environ = {screen_notes.VARIABLE: str(self.folder), "PHOBOS_COMPANION_GAMES": str(base / "games.json")}

    def tearDown(self):
        self.temp.cleanup()

    def brief(self, root, *more):
        out = io.StringIO()
        code = screen_notes.main(["brief", "--root", str(self.base / root), *more], out, self.environ)
        return code, out.getvalue()

    def test_a_brief_names_the_open_notes_on_its_repositorys_game(self):
        write_note(self.folder, "20261215-100950", "2026-12-14T23:10:04Z", "Meep o..o;;")
        write_note(self.folder, "20261215-110000", "2026-12-15T00:00:00Z", "Another game's page", address="dthorga://mods/other")
        resolved = write_note(self.folder, "20261214-090000", "2026-12-13T22:00:00Z", "Dealt with")
        (resolved / "resolved.json").write_text(json.dumps({"format": 1, "time": "x", "how": "fixed"}), encoding="utf-8")
        code, text = self.brief("repo")
        self.assertEqual(code, 0)
        self.assertIn("1 open on Sample Game's pages", text)
        self.assertIn("Meep o..o;;", text)
        self.assertNotIn("Another game's page", text)
        self.assertNotIn("Dealt with", text)
        _, every = self.brief("repo", "--every-game")
        self.assertIn("Another game's page", every)

    def test_a_brief_says_nothing_when_nothing_concerns_it(self):
        write_note(self.folder, "20261215-110000", "2026-12-15T00:00:00Z", "Another game's page", address="dthorga://mods/other")
        (self.base / "repo2").mkdir()
        self.assertEqual(self.brief("repo")[1], "")
        # A repository the games list does not name sees every open note: one too many beats one missed.
        self.assertIn("Another game's page", self.brief("repo2")[1])

    def test_a_long_pages_picture_in_parts_is_read_top_to_bottom(self):
        where = write_note(self.folder, "20261215-100950", "2026-12-14T23:10:04Z", "Meep")
        for name in ("picture-10.png", "picture-2.png", "picture-3.png", "picture-x.png"):
            (where / name).write_bytes(b"\x89PNG\r\n\x1a\n")
        note = screen_notes.read_note(where)
        self.assertEqual([Path(p).name for p in note["pictures"]],
                         ["picture.png", "picture-2.png", "picture-3.png", "picture-10.png"])
        self.assertTrue(note["picture"].endswith("picture.png"))
        self.assertIn("4 parts from top to bottom", screen_notes.render_markdown(screen_notes.show_report(note), str))

    def test_one_hook_in_the_owners_settings_speaks_only_inside_their_repositories(self):
        """1.263.0: the owner's choice by card, 15 Dec 2026, "One hook in my own settings", for every repository at once."""
        write_note(self.folder, "20261215-100950", "2026-12-14T23:10:04Z", "Meep o..o;;")
        write_note(self.folder, "20261215-110000", "2026-12-15T00:00:00Z", "Another game's page", address="dthorga://mods/other")
        start = lambda folder: self.brief(folder, "--session-start")[1]
        self.assertIn("1 open on Sample Game's pages", start("repo"))
        self.assertNotIn("Another game's page", start("repo"))
        # A worktree or a subfolder is its repository.
        (self.base / "repo" / ".claude" / "worktrees" / "w1").mkdir(parents=True)
        self.assertIn("Meep o..o;;", start("repo/.claude/worktrees/w1"))
        # D'thorga Companion's own repository draws every game's pages, so hears of every note.
        (self.base / "phobos-companion").mkdir()
        games = json.loads((self.base / "games.json").read_text(encoding="utf-8"))
        games["games"].append({"id": "tools", "name": "Tools", "repositories": ["phobos-companion"]})
        (self.base / "games.json").write_text(json.dumps(games), encoding="utf-8")
        self.assertIn("2 open on every game's pages", start("phobos-companion"))
        # In the owner's GitHub folder but on no list: every note, one too many beats one missed.
        (self.base / "new-repo").mkdir()
        self.assertIn("Another game's page", start("new-repo"))
        # Anywhere else on the PC, nothing at all.
        with tempfile.TemporaryDirectory() as elsewhere:
            out = io.StringIO()
            screen_notes.main(["brief", "--root", elsewhere, "--session-start"], out, self.environ)
            self.assertEqual(out.getvalue(), "")
        # With no games list to read, nothing either: the hook never guesses.
        out = io.StringIO()
        screen_notes.main(["brief", "--root", str(self.base / "repo"), "--session-start"], out,
                          {**self.environ, "PHOBOS_COMPANION_GAMES": str(self.base / "missing.json")})
        self.assertEqual(out.getvalue(), "")

    def test_the_game_of_an_address(self):
        self.assertEqual(screen_notes.game_of_address("dthorga://mods/rimworld?tab=installed"), "rimworld")
        self.assertEqual(screen_notes.game_of_address("https://example.com/mods"), "")
        self.assertEqual(screen_notes.game_of_address(""), "")


if __name__ == "__main__":
    unittest.main()
