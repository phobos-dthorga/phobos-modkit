"""installs committed: installing only what is committed, on GitHub and safe, from a clean copy (1.278.0). Every repository here is a
stand-in made by hand in a temporary folder, with a bare repository as its upstream; the install command is a stand-in too."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import installs, installs_cli, installs_committed as committed

ABOUT = ('<?xml version="1.0" encoding="utf-8"?>\n<ModMetaData><name>Thing</name><packageId>test.thing</packageId>'
         '<modVersion>{version}</modVersion></ModMetaData>\n')


def log(*versions, saves="Safe both ways: nothing new is saved."):
    parts = ["# Thing changelog\n\n## [Unreleased]\n"]
    for version in reversed(versions):
        parts.append(f"\n## [{version}] - 2026-12-17\n\n### Added\n\n- **Thing {version}.** It does {version}.\n\n"
                     f"### Save compatibility\n\n- {saves}\n")
    return "".join(parts)


def git(root, *args):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL).stdout.strip()


class Fixture:
    """A repository with one mod, Thing, pushed to a bare upstream, and a game folder with Thing 0.1.0 installed from it."""

    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.repo, self.game, self.upstream = self.tmp / "repo", self.tmp / "Game", self.tmp / "upstream.git"
        self.environ = support.isolated_environ(tmp, PHOBOS_CLEAN_COPIES=str(self.tmp / "clean"),
                                                PHOBOS_CLAIMS=str(self.tmp / "claims.json"))
        self.repo.mkdir()
        git(self.tmp, "init", "-q", "--bare", str(self.upstream))
        for args in (["init", "-q", "-b", "main"], ["config", "core.fsmonitor", "false"], ["config", "user.email", "t@example.com"],
                     ["config", "user.name", "T"]):
            git(self.repo, *args)
        (self.repo / ".gitignore").write_text(".local/\n", encoding="utf-8")
        (self.repo / "config").mkdir()
        (self.repo / "config" / "installs.json").write_text(json.dumps({
            "schemaVersion": 1, "game": "rimworld", "mods": "mods", "backups": ".local/backups",
            "settings": ".local/settings.json", "install": ["{python}", "scripts/deploy.py", "--apply", "{mod}"]}), encoding="utf-8")
        (self.repo / ".local").mkdir()
        (self.repo / ".local" / "settings.json").write_text(json.dumps({"rimworldPath": str(self.game)}), encoding="utf-8")
        self.write("0.1.0", log("0.1.0"))
        self.commit("one")
        git(self.repo, "remote", "add", "origin", str(self.upstream))
        git(self.repo, "push", "-q", "-u", "origin", "main")
        installed = self.game / "Mods" / "Thing"
        (installed / "About").mkdir(parents=True)
        (installed / "About" / "About.xml").write_text(ABOUT.format(version="0.1.0"), encoding="utf-8")
        (installed / "CHANGELOG.md").write_text(log("0.1.0"), encoding="utf-8")
        installs.write_record(installed, {"format": 1, "mod": "Thing", "version": "0.1.0", "commit": git(self.repo, "rev-parse", "HEAD")})
        self.where = installs.place(self.repo, environ=self.environ)

    def write(self, version, text):
        folder = self.repo / "mods" / "Thing"
        (folder / "About").mkdir(parents=True, exist_ok=True)
        (folder / "About" / "About.xml").write_text(ABOUT.format(version=version), encoding="utf-8")
        (folder / "CHANGELOG.md").write_text(text, encoding="utf-8")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)
        return git(self.repo, "rev-parse", "HEAD")

    def claim(self, what, by="Another session [abc123]"):
        Path(self.environ["PHOBOS_CLAIMS"]).write_text(json.dumps({"format": 1, "claims": [
            {"what": what, "by": by, "taken": "2026-12-17T00:00:00+00:00"}]}), encoding="utf-8")

    def cleanup(self):
        link = committed.clean_copy_path(self.where) / ".local" / "backups"
        if link.is_symlink() or link.is_junction():
            os.unlink(link) if link.is_symlink() else os.rmdir(link)


def thing(found):
    return next(c for c in found.choices if c.mod == "Thing")


class WarnsTests(unittest.TestCase):
    def test_only_real_warnings_hold_an_update_back(self):
        for text in ("Safe both ways: nothing new is saved.", "Safe to add to a running save.", "Nothing is saved.",
                     "Delete every vehicle park before removing the mod: a zone the game cannot find the kind of fails to load.",
                     "A tank's load from an older save is converted once as it loads: nothing is lost or gained.",
                     "Looks only: safe to add and to remove."):
            self.assertFalse(committed.warns(text), text)
        for text in ("Not safe to add to a running save.", "Start a new colony: older saves cannot load it.",
                     "Set down any cargo net before choosing Ours only for the hook: a net still hanging is lost.",
                     "**Breaks older saves.** Their boats are gone."):
            self.assertTrue(committed.warns(text), text)


class PlanTests(unittest.TestCase):
    def test_a_pushed_update_goes_and_a_commit_not_pushed_waits(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.write("0.2.0", log("0.1.0", "0.2.0"))
            pushed = f.commit("two")
            git(f.repo, "push", "-q")
            f.write("0.3.0", log("0.1.0", "0.2.0", "0.3.0"))
            f.commit("three, not pushed")
            found = committed.plan(f.where, board=[])
            self.assertEqual((found.commit, found.behind), (pushed, 1))
            self.assertEqual((thing(found).state, thing(found).version, thing(found).gain), ("goes", "0.2.0", ["Thing 0.2.0."]))
            self.assertTrue(thing(found).not_pushed)

    def test_an_installed_copy_from_the_pushed_commit_is_the_same(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            (f.repo / "mods" / "Thing" / "Note.txt").write_text("not committed", encoding="utf-8")
            found = committed.plan(f.where, board=[])
            self.assertEqual((thing(found).state, thing(found).left_out), ("same", 1))
            self.assertEqual(found.goes, [])

    def test_a_claim_on_its_next_version_holds_it_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.write("0.2.0", log("0.1.0", "0.2.0"))
            f.commit("two")
            git(f.repo, "push", "-q")
            f.claim("Thing 0.2.0")
            found = committed.plan(f.where)
            self.assertEqual(thing(found).state, "waits")
            self.assertEqual([(r["kind"], r["by"]) for r in thing(found).reasons], [("claimed", "Another session [abc123]")])
            f.claim("Thing 0.1.0")         # an older version: work already in
            self.assertEqual(thing(committed.plan(f.where)).state, "goes")

    def test_a_save_warning_holds_it_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.write("0.2.0", log("0.1.0", "0.2.0", saves="Not safe with a running save: start a new colony."))
            f.commit("two")
            git(f.repo, "push", "-q")
            self.assertEqual([r["kind"] for r in thing(committed.plan(f.where, board=[])).reasons], ["saves"])

    def test_a_pushed_commit_that_takes_entries_away_waits(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            (f.game / "Mods" / "Thing" / "CHANGELOG.md").write_text(log("0.1.0", "0.1.1"), encoding="utf-8")
            f.write("0.1.0", log("0.1.0") + "\n")
            f.commit("touch")
            git(f.repo, "push", "-q")
            self.assertEqual([r["kind"] for r in thing(committed.plan(f.where, board=[])).reasons], ["goes-back"])

    def test_a_branch_with_no_upstream_is_refused_in_words(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            git(f.repo, "branch", "--unset-upstream")
            with self.assertRaisesRegex(installs.InstallsError, "no upstream"):
                committed.plan(f.where, board=[])


class InstallTests(unittest.TestCase):
    def test_install_runs_in_the_clean_copy_at_the_pushed_commit_with_the_backups_lent(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            try:
                f.write("0.2.0", log("0.1.0", "0.2.0"))
                pushed = f.commit("two")
                git(f.repo, "push", "-q")
                f.write("0.9.0", log("0.1.0", "0.2.0", "0.9.0"))        # a session's work, not committed
                fingerprint = committed.plan(f.where, board=[]).fingerprint
                seen = {}

                def run(command, **kwargs):
                    seen["command"], seen["cwd"] = command, Path(kwargs["cwd"])

                    class Result:
                        returncode, stdout, stderr = 0, "copied\n", ""
                    return Result()

                found, code, lines, copy = committed.install(f.where, fingerprint, run=run, running=lambda names: [], board=[])
                self.assertEqual((code, found.commit, seen["command"][1:]), (0, pushed, ["scripts/deploy.py", "--apply", "Thing"]))
                self.assertEqual(seen["cwd"], copy.resolve())
                self.assertEqual(copy.name, "repo")         # install records name the repository
                self.assertEqual(git(copy, "rev-parse", "HEAD"), pushed)
                self.assertIn("0.2.0", (copy / "mods" / "Thing" / "About" / "About.xml").read_text(encoding="utf-8"))
                self.assertTrue((copy / ".local" / "settings.json").is_file())
                (copy / ".local" / "backups" / "Thing-20261217-120000").mkdir()
                self.assertTrue((f.repo / ".local" / "backups" / "Thing-20261217-120000").is_dir())
                self.assertIn("0.9.0", (f.repo / "mods" / "Thing" / "About" / "About.xml").read_text(encoding="utf-8"))
                self.assertEqual(git(f.repo, "status", "--porcelain").count("\n") + 1, 2)     # the session's work, untouched
            finally:
                f.cleanup()

    def test_install_refuses_a_plan_that_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.write("0.2.0", log("0.1.0", "0.2.0"))
            f.commit("two")
            git(f.repo, "push", "-q")
            fingerprint = committed.plan(f.where, board=[]).fingerprint
            f.write("0.3.0", log("0.1.0", "0.2.0", "0.3.0"))
            f.commit("three")
            git(f.repo, "push", "-q")
            with self.assertRaisesRegex(installs.InstallsError, "changed since you said yes"):
                committed.install(f.where, fingerprint, run=lambda *a, **k: self.fail("ran"), running=lambda names: [], board=[])

    def test_install_refuses_while_the_game_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            with self.assertRaisesRegex(installs.InstallsError, "running"):
                committed.install(f.where, "x", run=lambda *a, **k: self.fail("ran"), running=lambda names: ["rimworld.exe"], board=[])

    def test_the_command_line_gives_the_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            f.write("0.2.0", log("0.1.0", "0.2.0"))
            f.commit("two")
            git(f.repo, "push", "-q")
            out = io.StringIO()
            code = installs_cli.main(["committed", "--root", str(f.repo), "--json", "--no-redact"], environ=f.environ, out=out,
                                     running=lambda names: [])
            data = json.loads(out.getvalue())["data"]
            self.assertEqual((code, data["goes"], len(data["fingerprint"])), (0, ["Thing"], 16))


if __name__ == "__main__":
    unittest.main()
