"""known: what two records say together about one thing, and how sure the join is (1.394.0). Every repository and record is a stand-in."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import support
from phobos_modkit import known, known_cli, known_faults, known_mods, known_rows, known_versions, mod_runs, products, testpass_cli

BOATS = {"id": "game-boats", "kind": "mod", "names": ["D'thorga Boats"], "folder": "Boats", "changelog": "mods/Boats/CHANGELOG.md",
         "packageIds": ["Example.Boats"], "inRows": ["Boats"], "paths": ["src/**"]}
CHANGELOG = """# D'thorga Boats changelog

## [1.2.0] - 2026-12-02

- **Boats sink when holed.** Rows 2 and 3 ask for a look.
- **The bell rings.** At noon.

## [1.1.0] - 2026-12-01

- **Boats float.** They stay up.
"""
DOC = """| # | What | Status |
| --- | --- | --- |
| 1 | **A boat floats** (Boats 1.1.0) | open |
| 2 | **A holed boat sinks** (Boats 1.2.0) | open |
| 3 | **It goes down slowly** (Boats 1.2.0) | open |
| 4 | **The harbour is pretty** | open |
"""
BOAT = """namespace Sample
{
    public class Boat
    {
        public void Float()
        {
            Seen.Note("boats.float", this);
        }
    }
}
"""
SLICES = {"schemaVersion": 1, "project": {"id": "bo", "title": "Boats that sink", "records": ["docs/boats.md"]},
          "slices": [{"id": "bo-s1", "name": "Holed and sinking", "state": "firm", "go": {"date": "2026-12-01", "words": "yes"},
                      "tests": ["2"], "built": [{"mod": "Boats", "version": "1.2.0"}]}]}


def account(state="waiting", versions=None, seen=None, keys=True, verdict=None, back=False):
    return {"title": "A row", "state": state, "versions": versions or {}, "takenBack": back, "keys": keys, "seen": seen, "verdict": verdict}


def seen(version="1.1.0", count=3):
    return {"count": count, "first": "2026-12-01T00:00:00Z", "last": "2026-12-02T00:00:00Z", "mod": "D'thorga Boats", "version": version}


def run_of(started, previous_ended="", versions=None, new=(), compared=True, error_mods=(), new_errors=None):
    return {"started": started, "previous_ended": previous_ended, "versions": versions or {}, "compared": compared, "error_mods": list(error_mods),
            "new": [{"id": i, "level": "ERROR", "count": 1, "message": f"Error {i}", "mods": mods} for i, mods in new],
            "new_errors": len(new) if new_errors is None else new_errors}


class Words(unittest.TestCase):
    def test_the_rows_an_entry_names(self):
        self.assertEqual(known.rows_named("Row 980, and rows 12, 14 and 15; rows 4071 to 4073."), ["980", "12", "14", "15", "4071", "4072", "4073"])
        self.assertEqual(known.rows_named("see row 980"), ["980"])
        self.assertEqual(known.rows_named("3 rows of boats"), [])

    def test_the_line_is_the_first_of_its_order_and_only_one(self):
        found = [known.Statement("JS2", "b", "B"), known.Statement("JS1", "a", "A")]
        self.assertEqual(known.choose_line(found, ("a", "b")).kind, "a")
        self.assertEqual([s.line for s in found], [False, True])
        self.assertIsNone(known.choose_line(found, ("c",)))

    def test_cant_tell_always_says_why(self):
        found = known.cant_tell("JS1", "x", "no record is kept")
        self.assertEqual((found.sure, found.values["why"], found.words), ("unknown", "no record is kept", "Can't tell: no record is kept"))


class RowLines(unittest.TestCase):
    def line(self, one, installed=None):
        found = known_rows.lines({"1": one}, {"D'thorga Boats": "1.1.0"} if installed is None else installed, "now")
        return found["1"].kind if "1" in found else None

    def test_what_matters_most_comes_first(self):
        named = {"D'thorga Boats": "1.1.0"}
        self.assertEqual(self.line(account(versions={"D'thorga Boats": "1.2.0"}, seen=seen())), "row-not-in-game")
        self.assertEqual(self.line(account(versions={"D'thorga Oars": "1.0.0"})), "row-not-installed")
        self.assertEqual(self.line(account(versions=named, seen=seen())), "row-seen-ask")
        self.assertEqual(self.line(account(versions=named)), "row-ready")
        self.assertEqual(self.line(account()), "row-no-version")

    def test_a_row_with_nothing_to_ask_has_no_line(self):
        named = {"D'thorga Boats": "1.1.0"}
        self.assertIsNone(self.line(account("accepted", named, seen())))
        self.assertIsNone(self.line(account("passed", named, verdict={"verdict": "passed", "time": "2026-12-01T00:00:00Z", "versions": {}})))
        # A fault took it back: it waits for a newer version, and "ready to test" would mislead.
        self.assertIsNone(self.line(account(versions=named, seen=seen(), back=True)))

    def test_nothing_installed_that_can_be_read_gives_no_false_line(self):
        self.assertIsNone(self.line(account(versions={"D'thorga Boats": "1.1.0"}), {}))
        self.assertEqual(known_rows.in_game(account(versions={"D'thorga Boats": "1.1.0"}), {}, "now").sure, "unknown")

    def test_the_newest_waiting_rows_by_product_and_version(self):
        rows = {"1": account(versions={"D'thorga Boats": "1.1.0"}), "2": account("accepted", {"D'thorga Boats": "1.1.0"})}
        self.assertEqual(known_rows.waiting(rows), {"D'thorga Boats": {"1.1.0": ["1"]}})

    def test_method_names_match_whatever_a_log_writes(self):
        for written in ("Sample.Boat.Float", "Sample.Boat+<>c__DisplayClass4_0.<Float>b__1", "Sample.Boat+<Float>d__3.MoveNext"):
            self.assertEqual(known_rows.method_name(written), "Sample.Boat.Float", written)

    def test_an_error_through_the_rows_code_is_said(self):
        thing = {"id": "cs:Sample.Boat.Float", "name": "Boat.Float"}
        log = {"read": "then", "groups": [{"id": "ab", "error": True, "count": 4, "message": "It sank", "methods": ["Sample.Boat.Float"]},
                                          {"id": "cd", "error": False, "count": 9, "message": "Hm", "methods": ["Sample.Boat.Float"]}]}
        found = known_rows.failed_last_run([thing], log, "now")
        self.assertEqual((found.kind, found.values["count"], found.to), ("row-failed", 4, [{"kind": "signature", "id": "ab"}]))
        self.assertEqual(known_rows.failed_last_run([thing], None, "now").sure, "unknown")
        self.assertEqual(known_rows.failed_last_run([], log, "now").sure, "unknown")


class Repository(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "first-mods"
        self.environ = {**os.environ, **support.isolated_environ(self.tmp.name)}
        self.write("config/products.json", json.dumps({"schemaVersion": 1, "products": [BOATS]}))
        self.write("config/test-evidence.json", json.dumps({"doc": "docs/tests.md", "rows": {"1": ["boats.float"]}}))
        self.write("config/designs/bo.json", json.dumps(SLICES))
        self.write("docs/tests.md", DOC)
        self.write("src/Boat.cs", BOAT)
        self.write("mods/Boats/CHANGELOG.md", CHANGELOG)
        self.git("init", "-q", "-b", "main")
        self.commit("The first boats", "2026-12-01T10:00:00+00:00")
        installed = mock.patch.object(products, "installed", lambda root, *_: {"game-boats": "1.1.0"})
        installed.start()
        self.addCleanup(installed.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def git(self, *words, **env):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=T", "-c", "user.email=t@example.com", "-c",
                               "core.autocrlf=false", "-c", "core.fsmonitor=false", "-c", "commit.gpgsign=false", *words], check=True,
                              capture_output=True, text=True, env={**os.environ, **env}).stdout.strip()

    def commit(self, words, when):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", words, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when)
        return self.git("rev-parse", "HEAD")

    def verdict(self, row, word, time, versions=None):
        path = testpass_cli.verdicts_path(self.root, environ=self.environ)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"row": row, "verdict": word, "time": time, "versions": versions or {}}) + "\n")

    def ask(self, *argv):
        out = io.StringIO()
        code = known_cli.main([*argv, "--json"], self.environ, out)
        return code, json.loads(out.getvalue())["data"] if out.getvalue() else None

    def statements(self, *argv):
        code, data = self.ask(*argv)
        self.assertEqual(code, 0)
        return {s["id"] + " " + s["kind"]: s for s in data["statements"]}

    def test_a_link_says_where_its_thing_lives(self):
        leads = [{"kind": "version", "product": "D'thorga Boats", "version": "1.1.0"}, {"kind": "version", "product": "Old Rafts", "version": "0.1.0"},
                 {"kind": "mod", "id": "D'thorga Boats"}, {"kind": "mod", "id": "Oars"}, {"kind": "mod", "id": "Nobody's"}]
        adapter = SimpleNamespace(mods_by_id=lambda *_: {"a.oars": {"name": "Oars", "folder": "x"}})
        known_faults._name_places([SimpleNamespace(to=leads)], [self.root], [{"product": "Old Rafts", "repository": "rafts"}], adapter, None, None)
        self.assertEqual((leads[0]["repository"], leads[0]["changelog"]), ("first-mods", "mods/Boats/CHANGELOG.md"))
        self.assertEqual(leads[1]["repository"], "rafts")
        self.assertEqual((leads[2]["folder"], leads[3]["package"]), ("Boats", "a.oars"))
        self.assertEqual(leads[4], {"kind": "mod", "id": "Nobody's"})

    def test_every_row_with_a_line_and_the_report_says_the_same(self):
        _, data = self.ask("rows", "--root", str(self.root))
        lines = {t["id"]: t["line"]["kind"] for t in data["things"]}
        self.assertEqual(lines, {"1": "row-ready", "2": "row-not-in-game", "3": "row-not-in-game", "4": "row-no-version"})
        out = io.StringIO()
        testpass_cli.main(["report", "--root", str(self.root), "--json"], self.environ, out)
        report = json.loads(out.getvalue())["data"]
        self.assertEqual({r["id"]: r["line"]["kind"] for r in report["rows"]}, lines)
        self.assertEqual(report["waiting"], {"D'thorga Boats": {"1.1.0": ["1"], "1.2.0": ["2", "3"]}})

    def test_one_row_says_where_it_comes_from(self):
        found = self.statements("rows", "--root", str(self.root), "--id", "2")
        self.assertTrue(found["JS7 row-not-in-game"]["line"])
        self.assertEqual((found["JS11 row-slice"]["sure"], found["JS11 row-slice"]["values"]["slice"]), ("exact", "bo-s1"))
        self.assertEqual((found["JS11 row-entry"]["sure"], found["JS11 row-entry"]["values"]["entry"]), ("name", "Boats sink when holed."))
        self.assertEqual(found["JS9 row-no-notes"]["sure"], "unknown")
        self.assertEqual(known_cli.main(["rows", "--root", str(self.root), "--id", "99"], self.environ, io.StringIO()), 2)

    def test_a_verdict_stands_and_says_its_code_changed_since(self):
        self.verdict("1", "passed", "2026-12-01T12:00:00+00:00")
        same = self.statements("rows", "--root", str(self.root), "--id", "1")["JS8 row-code-same"]
        self.assertEqual((same["sure"], same["line"]), ("time", False))
        self.write("src/Boat.cs", BOAT.replace("Seen.Note(", "Bob(); Seen.Note("))
        self.commit("Boats bob", "2026-12-03T10:00:00+00:00")
        code, data = self.ask("rows", "--root", str(self.root), "--id", "1")
        found = {s["kind"]: s for s in data["statements"]}["row-code-changed"]
        self.assertEqual((code, found["line"], found["sure"], found["values"]["count"], found["values"]["subject"]), (0, True, "time", 1, "Boats bob"))
        self.assertIn("Your verdict stands", found["words"])

    def test_a_verdict_that_kept_its_version_is_exact(self):
        first = self.git("rev-parse", "HEAD")
        self.write("config/test-evidence.json", json.dumps({"doc": "docs/tests.md", "game": "rimworld", "rows": {"1": ["boats.float"]}}))
        log = Path(self.environ["PHOBOS_HISTORY"]) / "rimworld.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(json.dumps({"format": 1, "time": "2026-12-01T11:00:00+00:00", "kind": "installed", "productId": "game-boats",
                                   "version": "1.1.0", "commit": first}) + "\n", encoding="utf-8")
        self.verdict("1", "passed", "2026-12-04T12:00:00+00:00", {"game-boats": "1.1.0"})
        self.write("src/Boat.cs", BOAT.replace("Seen.Note(", "Bob(); Seen.Note("))
        self.commit("Boats bob", "2026-12-03T10:00:00+00:00")
        config = known_rows.testpass.load_config(self.root)
        one = known_rows.accounts(self.root, config, self.environ)["rows"]["1"]
        found = known_rows.focus(self.root, config, "1", one, {"D'thorga Boats": "1.1.0"}, None, self.environ)
        changed = next(s for s in found if s.id == "JS8")
        # Made before the verdict, yet after the build it was given on.
        self.assertEqual((changed.kind, changed.sure), ("row-code-changed", "exact"))

    def test_versions_and_their_rows(self):
        _, data = self.ask("versions", "--root", str(self.root))
        self.assertEqual({t["version"]: t["line"]["kind"] for t in data["things"]},
                         {"1.2.0": "version-not-in-game", "1.1.0": "version-rows-wait"})
        found = self.statements("versions", "--root", str(self.root), "--changelog", "mods/Boats/CHANGELOG.md", "--version", "1.2.0",
                                "--entry", "Boats sink when holed.")
        self.assertEqual((found["JS2 version-rows-wait"]["sure"], found["JS2 version-rows-wait"]["values"]["rows"]), ("name", ["2", "3"]))
        self.assertEqual(found["JS3 version-settings-unknown"]["sure"], "unknown")
        code = known_cli.main(["versions", "--root", str(self.root), "--changelog", "mods/Boats/CHANGELOG.md", "--version", "9.9.9"],
                              self.environ, io.StringIO())
        self.assertEqual(code, 2)

    def test_settings_that_came_with_a_version_and_the_looked_at_marks(self):
        commit = self.git("rev-parse", "HEAD")
        product = products.load(self.root)[0]
        history = [{"commit": commit, "mod": "Boats", "key": "Bell", "what": "added", "label": "Ring the bell"}]
        with mock.patch.object(known_versions, "settings_of", lambda *_: (history, None)):
            found = known_versions.settings_brought(self.root, product, {commit[:12]}, "this version", self.environ, None, "now")
            self.assertEqual((found.kind, found.values["setting"]), ("version-settings", "Ring the bell"))
            marks = Path(known_versions.companion_data(self.environ)) / "settings-seen" / "first-mods.jsonl"
            marks.parent.mkdir(parents=True)
            marks.write_text(json.dumps({"format": 1, "id": f"Bell|added|{commit}", "seen": True}) + "\n", encoding="utf-8")
            found = known_versions.settings_brought(self.root, product, {commit[:12]}, "this version", self.environ, None, "now")
            self.assertEqual(found.kind, "version-settings-seen")


class Versions(unittest.TestCase):
    product = products.Product("game-boats", "mod", ("D'thorga Boats",), "mods/Boats/CHANGELOG.md", folder="Boats")

    def test_new_errors_are_its_own_only_when_they_name_it(self):
        mine = run_of("2026-12-02", versions={"D'thorga Boats": "1.2.0"}, new=[("ab", ["D'thorga Boats"]), ("cd", ["Oars"])])
        found = known_versions.first_errors(self.product, "1.2.0", [mine], "now")
        self.assertEqual((found.kind, found.sure, found.values["count"], found.values["every"]), ("version-new-errors", "time", 1, 2))
        other = run_of("2026-12-02", versions={"D'thorga Boats": "1.2.0"}, new=[("cd", ["Oars"])])
        self.assertEqual(known_versions.first_errors(self.product, "1.2.0", [other], "now").kind, "version-other-errors")
        clean = run_of("2026-12-02", versions={"D'thorga Boats": "1.2.0"})
        self.assertEqual(known_versions.first_errors(self.product, "1.2.0", [clean], "now").kind, "version-clean-run")

    def test_a_run_that_says_nothing_is_cant_tell(self):
        for runs in ([], [run_of("2026-12-02")], [run_of("2026-12-02", versions={"D'thorga Boats": "1.1.0"})],
                     [run_of("2026-12-02", versions={"D'thorga Boats": "1.2.0"}, compared=False)]):
            self.assertEqual(known_versions.first_errors(self.product, "1.2.0", runs, "now").sure, "unknown", runs)

    def test_cost_needs_a_recording_on_each_side(self):
        def made(version, share):
            return {"id": version, "at": "", "save": "S", "shares": {"D'thorga Boats": share}, "versions": {"D'thorga Boats": version}}
        found = known_versions.cost(self.product, "1.2.0", [made("1.1.0", 2.0), made("1.2.0", 3.0)], "now")
        self.assertEqual((found.values["before"], found.values["after"], found.values["sameSave"]), (2.0, 3.0, True))
        self.assertEqual(known_versions.cost(self.product, "1.2.0", [made("1.1.0", 2.0)], "now").sure, "unknown")
        self.assertEqual(known_versions.cost(self.product, "1.2.0", None, "now").sure, "unknown")

    def test_the_workshop_from_its_catalogue(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(known_versions.on_workshop(tmp, self.product, "1.2.0", "now").sure, "unknown")
            path = Path(tmp) / known_versions.CATALOGUE
            path.parent.mkdir()
            path.write_text(json.dumps({"mods": {"Boats": {"itemId": "1", "uploadedVersion": "1.1.0"}}}), encoding="utf-8")
            self.assertEqual([known_versions.on_workshop(tmp, self.product, v, "now").kind for v in ("1.2.0", "1.1.0")],
                             ["version-not-up", "version-up"])


class Faults(unittest.TestCase):
    log = {"read": "2026-12-03T01:00:00+00:00", "started": "2026-12-03T00:00:00+00:00", "versions": {"D'thorga Boats": "1.2.0"},
           "new": ["ab"], "previousEnded": "2026-12-02T00:00:00+00:00"}
    facts = [{"kind": "installed", "time": "2026-12-02T10:00:00+00:00", "product": "D'thorga Boats", "version": "1.2.0"},
             {"kind": "installed", "time": "2026-12-01T10:00:00+00:00", "product": "D'thorga Oars", "version": "1.0.0"},
             {"kind": "mod-list-change", "time": "2026-12-02T11:00:00+00:00"}]

    def group(self, identity="ab", **fields):
        return {"id": identity, "error": True, "count": 1, "message": "It sank", "mods": [], "clues": [], "methods": [], **fields}

    def test_new_in_this_run_says_what_came_before_by_time(self):
        found = known_faults.started(self.group(), self.log, [], self.facts, "now")
        self.assertEqual((found.kind, found.sure, found.values["product"], found.values["more"]), ("fault-new", "time", "D'thorga Boats", 0))
        found = known_faults.before(self.group(), self.log, [], self.facts, SimpleNamespace(), None, None, "now")
        self.assertEqual((found.values["installs"], found.values["lists"], found.values["workshop"]), (1, 1, -1))
        self.assertIn("Workshop updates could not be read", found.words)
        self.assertIn("not always the cause", found.words)

    def test_noted_since_an_earlier_run(self):
        runs = [run_of("2026-12-01T00:00:00+00:00", new=[("cd", [])]), run_of("2026-12-02T00:00:00+00:00", new=[("cd", [])])]
        found = known_faults.started(self.group("cd"), self.log, runs, [], "now")
        self.assertEqual((found.kind, found.values["run"][:10], found.values["again"]), ("fault-since", "2026-12-01", 1))

    def test_cant_tell_when_no_run_noted_it_and_never_for_a_warning(self):
        self.assertEqual(known_faults.started(self.group("zz"), self.log, [], [], "now").sure, "unknown")
        warning = {**self.group(), "error": False}
        self.assertIn("not warnings", known_faults.started(warning, self.log, [], [], "now").words)
        self.assertEqual(known_faults.lines({**self.log, "groups": [warning, self.group()]}, [], [], "now").keys(), {"ab"})

    def test_whose_it_is_is_no_surer_than_its_clue(self):
        adapter = SimpleNamespace(EXACT_CLUES=frozenset({"file"}))
        for clue, mod, sure in (("file", "Oars", "exact"), ("namespace", "Oars", "name"), ("file", "Oars or Sails", "name")):
            group = self.group(mods=[mod], clues=[{"kind": clue, "value": "x", "mod": mod}])
            self.assertEqual(known_faults.whose(group, adapter, "now").sure, sure, clue)
        self.assertEqual(known_faults.whose(self.group(), adapter, "now").sure, "unknown")

    def test_our_version_from_the_log_and_a_temporary_patch(self):
        product = Versions.product
        found = known_faults.version_running(self.group(mods=["D'thorga Boats"]), self.log, [product], "now")
        self.assertEqual(found.values["version"], "1.2.0")
        self.assertIsNone(known_faults.version_running(self.group(mods=["Oars"]), self.log, [product], "now"))
        adapter = SimpleNamespace(temporary_patches=lambda root: [{"row": 3, "patch": "Bung", "mod": "Oars", "members": ["Oar.Row", "Sail.*"]}])
        with tempfile.TemporaryDirectory() as tmp:
            environ = support.isolated_environ(tmp)
            for method, kind in (("Their.Oar.Row", "fault-patched"), ("Their.Sail.Set", "fault-patched"), ("Their.Bell.Ring", "fault-not-known")):
                found = known_faults.already_known(self.group(methods=[method]), ["r"], adapter, environ, None, "now")
                self.assertEqual(found.kind, kind, method)


class Mods(unittest.TestCase):
    answer = {"mods": {"a.oars": {"name": "Oars", "changed": [{"target": "Their.Oar.Row", "change": "new body", "when": "2026-12-02"}]}},
              "compared": ["a.oars", "a.sails"]}

    def test_only_a_mod_with_something_to_say_has_a_line(self):
        runs = [run_of("2026-12-01", error_mods=["a.bells"]), run_of("2026-12-02", error_mods=["a.bells", "a.oars"])]
        found = known_mods.lines(self.answer, "", runs, "now")
        self.assertEqual({i: s.kind for i, s in found.items()}, {"a.oars": "mod-update-touched", "a.bells": "mod-in-errors"})
        self.assertEqual((found["a.bells"].sure, found["a.bells"].values["runs"]), ("name", 2))

    def test_an_update_nobody_kept_cant_be_told(self):
        self.assertEqual(known_mods.update_touched("a.sails", self.answer, "", "now").kind, "mod-update-clear")
        self.assertEqual(known_mods.update_touched("a.bells", self.answer, "", "now").sure, "unknown")
        self.assertEqual(known_mods.update_touched("a.oars", self.answer, "no archive", "now").sure, "unknown")

    def test_a_game_with_no_reader_is_told_so(self):
        for report in ("faults", "mods"):
            out = io.StringIO()
            self.assertEqual(known_cli.main([report, "--game", "chess", "--json"], support.isolated_environ(), out), 0)
            data = json.loads(out.getvalue())["data"]
            self.assertEqual((data["supported"], data["things"]), (False, []))
            self.assertIn("chess has no reader", data["limits"][0])


class RimWorld(unittest.TestCase):
    def test_a_change_counts_only_for_the_mod_that_declares_the_very_type(self):
        from phobos_modkit.games.rimworld import known as adapter
        versions = [SimpleNamespace(owner=o, owner_name=n, file=f, sha256=s, version="", seen_at=t) for o, n, f, s, t in (
            ("A.Oars", "Oars", "Oars.dll", "1", "2026-12-01 00:00 UTC"), ("A.Oars", "Oars", "Oars.dll", "2", "2026-12-02 00:00 UTC"),
            ("A.Sails", "Sails", "Sails.dll", "3", "2026-12-01 00:00 UTC"), ("A.Sails", "Sails", "Sails.dll", "4", "2026-12-02 00:00 UTC"))]
        archive = SimpleNamespace(root=Path("archive"), versions=lambda: versions, extract=lambda v: v.sha256)
        rows = [("Oars", "Oars.dll", "1 to 2", "Flag.Wave", "new body", ""), ("Sails", "Sails.dll", "3 to 4", "Flag.Wave", "**removed**", "")]
        types = {"1": {"Oars.Flag": ()}, "2": {"Oars.Flag": ()}, "3": {"Sails.Flag": ()}, "4": {}}
        now = known.moment("2026-12-05T00:00:00+00:00")
        with tempfile.TemporaryDirectory() as tmp, mock.patch("phobos_modkit.assembly_archive.Archive", lambda root: archive), \
                mock.patch("phobos_modkit.dotnet_metadata.read_assembly_types", types.get), \
                mock.patch.object(adapter, "_update_rows", lambda *_: (rows, "")) as _:
            environ = support.isolated_environ(tmp)
            found, why = adapter.touched(["Oars.Flag.Wave"], environ, None, now)
            self.assertEqual((why, list(found["mods"]), found["compared"]), ("", ["a.oars"], ["a.oars", "a.sails"]))
            self.assertEqual(found["mods"]["a.oars"]["changed"][0]["when"], "2026-12-02T00:00:00+00:00")
            with mock.patch.object(adapter, "_update_rows", side_effect=AssertionError("kept")):
                self.assertEqual(adapter.touched(["Oars.Flag.Wave"], environ, None, now)[0], found)

    def test_the_last_log_and_what_is_new_in_it(self):
        from phobos_modkit.games.rimworld import known as adapter
        with tempfile.TemporaryDirectory() as tmp:
            environ = support.isolated_environ(tmp)
            with mock.patch.object(adapter, "_index", lambda *_, **__: SimpleNamespace(annotate=lambda entries: None)), \
                    mock.patch("phobos_modkit.games.rimworld.paths.log_file", lambda *_: Path(tmp) / "Player.log"):
                self.assertIsNone(adapter.last_log(environ))
                (Path(tmp) / "Player.log").write_text(support.fixture_text("rimworld/player-1.7.log"), encoding="utf-8")
                alone = adapter.last_log(environ)
                (Path(tmp) / "Player-prev.log").write_text(support.fixture_text("rimworld/player-prev-1.7.log"), encoding="utf-8")
                found = adapter.last_log(environ)
                with mock.patch("phobos_modkit.games.rimworld.log.parse", side_effect=AssertionError("kept")):
                    self.assertEqual(adapter.last_log(environ), found)
        self.assertEqual((alone["new"], alone["previousEnded"]), ([], ""))
        self.assertTrue(found["previousEnded"])
        self.assertTrue(any(g["error"] and g["methods"] for g in found["groups"]))
        self.assertLessEqual(set(found["new"]), {g["id"] for g in found["groups"] if g["error"]})

    def test_what_our_mods_need_and_tie_in_with(self):
        from phobos_modkit.games.rimworld import known as adapter
        need = SimpleNamespace(ids=("A.Oars",))
        tie = SimpleNamespace(conditions=(("any", ("A.Sails",)), ("none", ("A.Anchor",))))
        with mock.patch("phobos_modkit.doc_tables.read_mods", lambda *_: [("f", SimpleNamespace(name="Boats", needs=[need]), [tie])]):
            self.assertEqual(adapter.ties("r"), {"a.oars": [("Boats", "needs")], "a.sails": [("Boats", "optional")]})


if __name__ == "__main__":
    unittest.main()
