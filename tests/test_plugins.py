"""plugins: starting, checking, trying, packing and vouching, and the public list read from made-up raw files (1.167.0).
Nothing reaches the network, and nothing signs with a real key: the signer is a stand-in."""
import base64
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import zipfile

import support
from phobos_modkit.github import RAW, GitHubError
from phobos_modkit.report import Report, Table, envelope_text
from phobos_modkit.plugins import cli, facts, form, packing, parts, public_list, sums, trying

ID = "org.example.hello"
CASES = support.ROOT / "fixtures" / "plugins" / "manifests.json"
PLANS = CASES.with_name("plans.json")
FACTS = CASES.with_name("facts.json")
PARTS = CASES.with_name("parts.json")
JOB = '''import json, sys
from pathlib import Path
from phobos_modkit.report import Report, envelope_text

told = json.load(sys.stdin)
job = told["job"]
assert sys.argv[1:] == ["write", job["step"], "--json"]
if job["step"] == "plan":
    if told["input"] == "nothing":
        data = {"ok": False, "refusal": "there is nothing to write"}
    else:
        data = {"plan": {"does": ["Writes one file."], "minutes": 2, "files": [
            {"repository": "mine", "path": "a.txt"}, {"repository": "mine", "path": "b.txt"}], "own": told["input"]}}
else:
    out = Path(job["out"], "mine")
    out.mkdir()
    (out / "a.txt").write_text(job["plan"]["own"])
    (out / "stray.txt").write_text("not planned")
    data = {}
print(envelope_text("hello", Report("Write"), data=data))
'''
ASKING = '''import json, sys
from pathlib import Path
from phobos_modkit.report import Report, envelope_text

job = json.load(sys.stdin)["job"]
if job["step"] == "plan":
    data = {"plan": {"does": ["Asks for three things."], "minutes": 2, "requests": [
        {"id": "name", "makes": "words", "prompt": "Name a kettle.", "most_tokens": 50},
        {"id": "kettle", "makes": "picture", "with": "openai/x", "prompt": "A kettle.", "width": 64, "height": 128, "tries": 2},
        {"id": "whistle", "makes": "sound", "with": "elevenlabs/x", "prompt": "A kettle.", "seconds": 1.5}]}}
else:
    said = []
    for one in job["answers"]:
        held = Path(one["path"]).read_bytes()
        more = f"{one['text']} {one['cut']}" if "text" in one else             f"{held[:8].hex()} {held[16:24].hex()}" if one["path"].endswith(".png") else f"{held[:4].hex()} {len(held) // 417}"
        said.append(f"{one['id']} {one['try']} {more}")
    data = {"said": said}
print(envelope_text("hello", Report("Write"), data=data))
'''


def stand_in_signer(command, **_):
    """Writes the .sig Tauri's signer would, saying only which key signed how many bytes."""
    key, file = command[-2], Path(command[-1])
    Path(f"{file}.sig").write_text(f"signed {file.stat().st_size} with {Path(key).name}", encoding="utf-8")
    return SimpleNamespace(returncode=0)


def public_key_file(folder, name="author.pub"):
    line = base64.b64encode(b"Ed" + bytes(40)).decode()
    file = Path(folder) / name
    file.write_text(base64.b64encode(f"untrusted comment: minisign public key\n{line}\n".encode()).decode(), encoding="utf-8")
    return file


class Base(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.here = Path(held.name)
        self.folder = self.here / "hello"

    def run_cli(self, *argv, get=None):
        out = io.StringIO()
        code = cli.main([*map(str, argv), "--json"], out, {}, get=get)
        return code, json.loads(out.getvalue()) if out.getvalue() else None

    def start(self, *more):
        code, _ = self.run_cli("new", self.folder, "--id", ID, "--name", "Hello & co", "--author", "A tester", *more)
        self.assertEqual(code, 0)

    def packed(self, **how):
        """A packed plugin, signed by the stand-in when a key is named."""
        key = self.here / "key"
        key.write_text("not a key", encoding="utf-8")
        signer = self.here / "tauri.js"
        signer.write_text("", encoding="utf-8")
        return packing.pack(self.folder, self.here / "out", key if how.get("sign", True) else None, how.get("author"), signer,
                            stand_in_signer)[2]


class FormTests(unittest.TestCase):
    def test_the_shared_cases_come_out_as_the_companion_reads_them(self):
        for name, manifest, may in form.cases(CASES):
            with self.subTest(name):
                if may:
                    form.check(manifest)
                else:
                    with self.assertRaises(form.Refused):
                        form.check(manifest)

    def test_the_shared_plans_come_out_as_the_companion_reads_them(self):
        for name, asks, plan, may in form.plan_cases(PLANS):
            with self.subTest(name):
                if may:
                    form.check_plan(plan, asks)
                else:
                    with self.assertRaises(form.Refused):
                        form.check_plan(plan, asks)


    def test_the_shared_facts_come_out_as_the_companion_reads_them(self):
        for name, surface, given, may in form.fact_cases(FACTS):
            with self.subTest(name):
                if may:
                    self.assertEqual(facts.check(surface, {surface: given}), given)
                else:
                    with self.assertRaises(form.Refused):
                        facts.check(surface, {surface: given})
        self.assertIsNone(facts.check("log", {}))
        with self.assertRaisesRegex(form.Refused, "no data.home"):
            facts.check("home", {"home": None})


    def test_the_shared_data_parts_come_out_as_the_companion_reads_them(self):
        for name, kind, held, may in form.part_cases(PARTS):
            with self.subTest(name):
                content = json.dumps(held, ensure_ascii=False).encode("utf-8")
                if may:
                    self.assertEqual(parts.read(f"{kind}/one.json", content), held)
                else:
                    with self.assertRaises(form.Refused):
                        parts.read(f"{kind}/one.json", content)
        for content in (b"{", b"\xff", b"NaN", b'{"first": Infinity}', b" " * (parts.MAX_PART + 1), b"[" * 5000):
            with self.assertRaises(form.Refused):
                parts.read("charts/one.json", content)


def option(name, kind="text", required=False):
    return {"name": name, "kind": kind, "required": required}


class ChartTests(Base):
    """Charts worked out from a made-up report of the kit's (1.173.0)."""

    REPORT = {"name": "report", "effect": "reads", "question": "How large are the textures?", "scope": None,
              "options": [option("--json"), option("--top", "integer")]}
    MANIFEST = {"commands": [{"name": "textures", "game": "rimworld", "reports": [REPORT]},
                             {"name": "records", "game": None, "reports": [
                                 {**REPORT, "name": None, "scope": "machine"}, {**REPORT, "name": "wide"}]}]}

    def setUp(self):
        super().setUp()
        self.chart = next(held for name, kind, held, _ in form.part_cases(PARTS) if name == "a chart")

    def answer(self, rows, total=None, heading="By mod", headers=("Mod", "MB", "Textures")):
        made = Report("Textures")
        made.section("Other", Table(["Mod"], [["Not this one"]]))
        made.section(heading, Table(list(headers), rows, total=total))
        return json.loads(envelope_text("textures", made))

    def worked(self, *rows, **how):
        answer = self.answer([list(row) for row in rows], **how)
        report, data = sums.report(self.chart, answer, self.REPORT)
        return json.loads(envelope_text("plugins", report))["report"], data

    def test_sums_are_done_row_by_row_and_the_rows_put_in_order(self):
        report, data = self.worked(("Lamps", "1.5 MB", 3), ("Walls", "4.5 MB", 2), total=40)
        chart, (section,) = report["blocks"][0], report["sections"]
        self.assertEqual(chart["categories"], ["Walls", "Lamps"])
        self.assertEqual(chart["series"], [{"label": "KB each", "role": "comparison", "values": [2304.0, 512.0]}])
        table = section["blocks"][0]
        self.assertEqual(table["headers"], ["Mod", "MB", "Textures", "For each picture (KB)", "All of them", "Share (%)"])
        self.assertEqual(table["rows"], [["Walls", 4.5, 2.0, 2304.0, 6.0, 75.0], ["Lamps", 1.5, 3.0, 512.0, 6.0, 25.0]])
        self.assertIn("the first 2 of the 40 rows", report["lines"][0])
        self.assertEqual((data["rows"], data["of"], data["total"]), (2, 2, 40))
        self.assertEqual(report["facts"], [{"label": "Worked out from", "value": self.REPORT["question"]}])

    def test_the_first_rows_may_stand_the_other_way_round(self):
        self.chart |= {"backwards": True, "first": 2}
        del self.chart["by"]
        report, _ = self.worked(("Newest", 3, 1), ("Before", 2, 1), ("Oldest", 1, 1))
        self.assertEqual(report["blocks"][0]["categories"], ["Before", "Newest"])

    def test_a_number_that_is_missing_is_never_nothing(self):
        self.chart["sums"].append({"name": "both", "title": "Both", "do": "add", "of": ["size", "pictures"]})
        report, _ = self.worked(("None", "", 3), ("Empty", "2 MB", 0), ("Lamps", "1 MB", 4))
        rows = report["sections"][0]["blocks"][0]["rows"]
        self.assertEqual(rows, [["Lamps", 1.0, 4.0, 256.0, 3.0, 33.3333, 5.0], ["None", None, 3.0, None, 3.0, None, None],
                                ["Empty", 2.0, 0.0, None, 3.0, 66.6667, 2.0]])

    def test_every_sum_and_one_too_large_to_be_a_number(self):
        of = {"a": 8.0, "b": 2.0, "none": None, "huge": 1e308}
        for do, names, times, expected in (
                ("add", "ab", None, 10), ("subtract", "ab", None, 6), ("multiply", "aab", None, 128), ("divide", "ab", None, 4),
                ("divide", "ab", 10, 40), ("scale", "a", 0.5, 4), ("add", ["a", "none"], None, None), ("multiply", ["huge", "huge"], None, None),
                ("scale", ["huge"], 1e9, None)):
            row = dict(of)
            sums._add_sum({"name": "it", "do": do, "of": list(names), "times": times}, [row])
            self.assertEqual(row["it"], expected, (do, names))
        rows = [{"huge": 1e308}, {"huge": 1e308}]
        sums._add_sum({"name": "it", "do": "total", "of": ["huge"]}, rows)
        self.assertIsNone(rows[0]["it"])

    def test_a_table_that_is_not_there_and_one_with_nothing_in_it(self):
        with self.assertRaisesRegex(form.Refused, "no table with Mod, MB, Textures under By mod"):
            self.worked(("Lamps", 1, 2), heading="By maker")
        with self.assertRaisesRegex(form.Refused, "may have changed"):
            self.worked(("Lamps", 1, 2), headers=("Mod", "MB", "Pictures"))
        report, _ = self.worked()
        self.assertEqual((report["blocks"], report["sections"]), ([], []))
        self.assertIn("no rows just now", report["lines"][0])
        report, _ = self.worked(("Lamps", "", 2))
        self.assertIn("none of the rows has a number for it", report["lines"][0])

    def test_only_a_report_the_companion_lists_for_the_game_is_read(self):
        def source(game, command, report=None):
            return sums.source({**self.chart, "game": game, "reads": {"command": command, "report": report}}, self.MANIFEST)

        self.assertEqual(source("rimworld", "textures", "report")["name"], "report")
        self.assertIsNone(source(None, "records")["name"])
        self.assertIsNone(source("rimworld", "records")["name"])
        for game, command, report, why in (("zomboid", "textures", "report", "may be read"), (None, "textures", "report", "may be read"),
                                           (None, "records", "wide", "may be read"), ("rimworld", "textures", "clean", "has no report"),
                                           ("rimworld", "nothing", None, "has no report")):
            with self.assertRaisesRegex(form.Refused, why):
                source(game, command, report)
        for change in ({"effect": "writes"}, {"question": None}, {"options": [option("--root", required=True)]}):
            with self.assertRaisesRegex(form.Refused, "only read"):
                sums.source(self.chart, {"commands": [{"name": "textures", "game": "rimworld", "reports": [{**self.REPORT, **change}]}]})

    def test_the_report_is_run_as_the_companion_runs_it_and_its_silence_is_told(self):
        asked = []

        def run(argv, cwd):
            asked.append(argv)
            return 0, json.dumps(self.answer([])), ""

        sums.answered(self.chart, self.REPORT, run)
        self.assertEqual(asked, [["textures", "report", "--json", "-", "--top=5000"]])
        for said in ("", "[]", '{"report": null}'):
            with self.assertRaisesRegex(form.Refused, "it broke"):
                sums.answered(self.chart, self.REPORT, lambda argv, cwd, said=said: (1, said, "it broke\n"))

    def test_a_chart_is_worked_out_from_its_file_and_a_plugin_of_data_is_described(self):
        self.start("--data-only")
        for kind, name in (("charts", "room"), ("words", "de"), ("games", "colony")):
            held = json.loads(PARTS.read_text(encoding="utf-8"))["base"][kind]
            (self.folder / kind).mkdir()
            (self.folder / kind / f"{name}.json").write_text(json.dumps(held, ensure_ascii=False), encoding="utf-8")
        english = self.here / "en.json"
        english.write_text(json.dumps({"messages": {"action-back": "Back", "tools-found": "{ $found } found", "more": "x"}}), encoding="utf-8")
        code, answer = self.run_cli("check", self.folder, "--english", english)
        self.assertEqual(code, 0, answer)
        self.assertEqual(answer["data"]["beside_english"], {"de": {"missing": ["more"], "unknown": [], "blanks": ["tools-found"]}})
        advice = " ".join(answer["data"]["advice"])
        for words in ("charts/room.json: the tool kit has no report textures report", "It has charts", "It has translations",
                      "It has details of games", "0.141.0"):
            self.assertIn(words, advice)
        code, answer = self.run_cli("chart", self.folder / "charts" / "room.json")
        self.assertEqual((code, answer["data"]["refusal"]), (3, "the tool kit has no report textures report"))
        self.assertEqual(self.run_cli("chart", self.folder / "charts" / "none.json")[0], 3)
        (self.folder / "words" / "de.json").write_text("{}", encoding="utf-8")
        code, answer = self.run_cli("check", self.folder)
        self.assertEqual(code, 3)
        self.assertIn("its words/de.json can't be used", answer["data"]["refusal"])


class MakingTests(Base):
    def test_a_new_plugin_already_works_and_packs_to_the_same_bytes(self):
        self.start("--page")
        code, answer = self.run_cli("check", self.folder)
        self.assertEqual((code, answer["data"]["advice"]), (0, ["There is no LICENSE file, so nobody may copy or change it."]))
        code, answer = self.run_cli("try", self.folder, "hello")
        self.assertEqual((code, answer["data"]["answer"]["data"]["companion"]), (0, cli.COMPANION))
        first, second = self.packed().read_bytes(), self.packed().read_bytes()
        self.assertEqual(first, second)
        manifest, files, signed = packing.unpacked(self.packed())
        self.assertTrue(signed)
        self.assertIn(b"Hello &amp; co", files["pages/index.html"])
        self.assertEqual(manifest["files"][0]["path"], "guide/task-use.md")

    def test_data_alone_has_no_program(self):
        self.start("--data-only")
        self.assertFalse((self.folder / "tools").exists())
        self.assertEqual(self.run_cli("check", self.folder)[0], 0)

    def test_a_folder_with_something_in_it_is_left_alone(self):
        self.folder.mkdir()
        (self.folder / "mine.txt").write_text("mine", encoding="utf-8")
        code, answer = self.run_cli("new", self.folder, "--id", ID, "--name", "Hello", "--author", "A tester")
        self.assertEqual(code, cli.EXIT_REFUSED)
        self.assertIn("something in it", answer["data"]["refusal"])
        self.assertEqual([p.name for p in self.folder.iterdir()], ["mine.txt"])

    def test_what_a_page_cannot_do_is_advised(self):
        self.start("--page")
        page = self.folder / "pages" / "index.html"
        page.write_text('<script>alert(1)</script><img src="https://example.org/x.png">', encoding="utf-8")
        advice = " ".join(self.run_cli("check", self.folder)[1]["data"]["advice"])
        for words in ("script written in it", "from the internet", "doesn't load companion.js"):
            self.assertIn(words, advice)

    def test_a_file_out_of_place_and_a_packed_file_changed_are_refused(self):
        self.start()
        (self.folder / "themes").mkdir()
        (self.folder / "themes" / "notes.txt").write_text("x", encoding="utf-8")
        self.assertIn("no place", self.run_cli("check", self.folder)[1]["data"]["refusal"])
        (self.folder / "themes" / "notes.txt").unlink()
        file = self.packed()
        with zipfile.ZipFile(file) as archive:
            held = {name: archive.read(name) for name in archive.namelist()}
        held["tools/hello.py"] += b"#"
        file.write_bytes(packing.archived(held.items()))
        self.assertIn("not the file that was packed", self.run_cli("check", file)[1]["data"]["refusal"])


class TryingTests(Base):
    def test_a_tool_is_told_only_what_its_plugin_asks_for(self):
        self.start()
        manifest = trying.read(self.folder)[1]
        told = trying.context(manifest, "0.136.0", [{"name": "a"}], [{"id": "g"}], "kept", {"x": 1})
        self.assertEqual((told["repositories"], told["games"], told["folder"], told["input"]), ([], [], None, {"x": 1}))
        manifest["asks"] = {"repositories": True, "folder": True}
        told = trying.context(manifest, "0.136.0", [{"name": "a"}], [{"id": "g"}], self.here / "kept")
        self.assertEqual((told["repositories"], told["games"]), ([{"name": "a"}], []))
        with self.assertRaises(form.Refused):
            trying.context(manifest, "0.136.0")

    def test_what_the_companion_would_refuse_is_said(self):
        self.start()
        program = self.folder / "tools" / "hello.py"
        for text, words in [("print('hello')", "did not answer with one JSON envelope"), ("raise SystemExit('sorry')", "sorry"),
                            ("print('{}')", "not an envelope"),
                            (program.read_text(encoding="utf-8").replace('"hello", report', '"other", report'), "must be the command's name")]:
            program.write_text(text, encoding="utf-8")
            code, answer = self.run_cli("try", self.folder, "hello")
            self.assertEqual(code, cli.EXIT_REFUSED)
            self.assertIn(words, answer["data"]["refusal"])
        self.assertIn("no command called other", self.run_cli("try", self.folder, "other")[1]["data"]["refusal"])

    def test_a_report_for_home_is_told_its_settings_and_its_notes_are_checked(self):
        self.start()
        (self.folder / "tools" / "hello.py").write_text(
            "import json, sys\nfrom phobos_modkit.report import Report, envelope_text\ntold = json.load(sys.stdin)\n"
            "print(envelope_text('hello', Report('x'), data={'home': [{'title': str(told['settings'])}]}))\n", encoding="utf-8")
        place = self.folder / "plugin.json"
        manifest = json.loads(place.read_text(encoding="utf-8"))
        manifest["settings"] = [{"name": "most", "title": "Most", "kind": "number", "default": 3, "least": 1, "most": 9},
                                {"name": "also", "title": "Also", "kind": "folder"}]
        manifest["commands"][0]["reports"][0] |= {"surface": "home", "itself": True}
        place.write_text(json.dumps(manifest), encoding="utf-8")
        for more, said in ([], "{'most': 3, 'also': None}"), (["--setting", "most=9", "--setting", "also=C:/x"],
                                                              "{'most': 9, 'also': 'C:/x'}"):
            code, answer = self.run_cli("try", self.folder, "hello", *more)
            self.assertEqual((code, answer["data"]["joins"]), (0, [{"title": said}]))
        for wrong, words in ("most=10", "can't be 10"), ("most=x", "a whole number"), ("least=1", "no setting called"), ("most", "NAME=VALUE"):
            self.assertIn(words, self.run_cli("try", self.folder, "hello", "--setting", wrong)[1]["data"]["refusal"])
        advice = " ".join(self.run_cli("check", self.folder)[1]["data"]["advice"])
        self.assertIn("It has settings, which Companions before 0.140.0 refuse", advice)
        self.assertIn("It has reports that run by themselves", advice)

    def test_a_job_is_planned_and_done_only_when_told_to_with_nothing_put_in_a_repository(self):
        self.start()
        (self.folder / "tools" / "hello.py").write_text(JOB, encoding="utf-8")
        place = self.folder / "plugin.json"
        manifest = json.loads(place.read_text(encoding="utf-8"))
        manifest["asks"] = {"repositories": True, "changes": "It writes a file."}
        manifest["commands"][0] |= {"reports": [], "jobs": [{"name": "write", "title": "Write it"}]}
        place.write_text(json.dumps(manifest), encoding="utf-8")
        mine, out = self.here / "mine", self.here / "made"
        mine.mkdir()
        job = ["try", self.folder, "hello", "write", "--repository", f"mine={mine}", "--input", '"words"']
        code, answer = self.run_cli(*job)
        self.assertEqual((code, answer["data"]["plan"]["own"], "made" in answer["data"]), (0, "words", False))
        self.assertIn("--do needs --into", self.run_cli(*job, "--do")[1]["data"]["refusal"])
        code, answer = self.run_cli(*job, "--do", "--into", out)
        self.assertEqual((code, answer["data"]["made"], answer["data"]["missing"], answer["data"]["extra"]),
                         (0, ["mine/a.txt"], ["mine/b.txt"], ["mine/stray.txt"]))
        self.assertEqual(((out / "mine" / "a.txt").read_text(), list(mine.iterdir())), ("words", []))
        self.assertIn("has something in it", self.run_cli(*job, "--do", "--into", out)[1]["data"]["refusal"])
        self.assertIn("there is nothing to write", self.run_cli(*job[:-1], '"nothing"')[1]["data"]["refusal"])

    def test_a_job_that_asks_an_ai_service_is_handed_answers_stood_in_for_and_nothing_is_asked(self):
        self.start()
        (self.folder / "tools" / "hello.py").write_text(ASKING, encoding="utf-8")
        place = self.folder / "plugin.json"
        manifest = json.loads(place.read_text(encoding="utf-8"))
        manifest["asks"] = {"ai": "It asks for a name, a picture and a sound."}
        manifest["commands"][0] |= {"reports": [], "jobs": [{"name": "write", "title": "Write it"}]}
        place.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertIn("It has requests to AI services, which Companions before 0.142.0",
                      " ".join(self.run_cli("check", self.folder)[1]["data"]["advice"]))
        job = ["try", self.folder, "hello", "write"]
        code, answer = self.run_cli(*job)
        self.assertEqual((code, [one["id"] for one in answer["data"]["plan"]["requests"]]), (0, ["name", "kettle", "whistle"]))
        named = self.here / "name.txt"
        named.write_text("Whistler", encoding="utf-8")
        answer = self.run_cli(*job, "--do", "--into", self.here / "made", "--answer", f"name={named}")[1]
        said = answer["data"]["answer"]["data"]["said"]
        self.assertEqual(said[0], "name 1 Whistler False")
        self.assertEqual(said[1:3], [f"kettle {n} 89504e470d0a1a0a 0000004000000080" for n in (1, 2)])
        self.assertEqual(said[3], "whistle 1 fffb90c4 58")          # frames of 26 ms: a second and a half
        self.assertIn("What it said", json.dumps(answer["report"]))
        for wrong, words in (("other=x", "a file that is there"), (f"other={named}", "no request called other")):
            self.assertIn(words, self.run_cli(*job, "--do", "--into", self.here / "more", "--answer", wrong)[1]["data"]["refusal"])
        self.assertIn("goes with --do", self.run_cli(*job, "--answer", f"name={named}")[1]["data"]["refusal"])


class VouchingTests(Base):
    def test_an_authorised_authors_plugin_carries_the_card_and_only_for_their_own_ids(self):
        self.start()
        key, signer = self.here / "house", self.here / "tauri.js"
        key.write_text("", encoding="utf-8")
        signer.write_text("", encoding="utf-8")
        card = packing.authorise("A tester", "org.example", public_key_file(self.here), key, self.here, signer, stand_in_signer)
        with zipfile.ZipFile(self.packed(author=card)) as archive:
            held = json.loads(archive.read(form.AUTHOR))
            self.assertEqual((held["name"], held["ids"]), ("A tester", "org.example"))
            self.assertIn(b"with house", archive.read(form.AUTHOR_SIGNATURE))
            self.assertIn(b"with key", archive.read(form.SIGNATURE))
        other = packing.authorise("Other", "org.other", public_key_file(self.here), key, self.here, signer, stand_in_signer)
        with self.assertRaisesRegex(form.Refused, "begin with org.other"):
            self.packed(author=other)
        with self.assertRaisesRegex(form.Refused, "goes with a signed plugin"):
            self.packed(author=card, sign=False)

    def test_only_a_public_key_goes_on_a_card(self):
        private = self.here / "private.key"
        private.write_text(base64.b64encode(b"untrusted comment: rsign encrypted secret key\nAAAA\n").decode(), encoding="utf-8")
        with self.assertRaisesRegex(form.Refused, "not a public key"):
            packing.author_card("A tester", "org.example", private)
        with self.assertRaisesRegex(form.Refused, "--ids"):
            packing.author_card("A tester", "org", public_key_file(self.here))


class PublicListTests(Base):
    """A list kept in a folder, served as GitHub's raw files would be."""

    def setUp(self):
        super().setUp()
        self.start()
        self.site = self.here / "plugins"
        self.offline = False
        self.calls = []

    def get(self, url, headers=None):
        self.calls.append(url)
        if self.offline:
            raise GitHubError("GitHub could not be reached: made up")
        file = self.site / url.removeprefix(f"{RAW}/me/companion/HEAD/plugins/")
        return (200, file.read_bytes(), {}) if file.is_file() else (404, b"", {})

    def ask(self, *argv):
        return self.run_cli(*argv, "--source", "me/companion", "--cache", self.here / "cache", "--no-redact", get=self.get)

    def newer(self, number):
        manifest = json.loads((self.folder / "plugin.json").read_text(encoding="utf-8"))
        (self.folder / "plugin.json").write_text(json.dumps(manifest | {"version": number}), encoding="utf-8")
        return self.packed()

    def test_a_signed_plugin_is_listed_fetched_and_replaced_by_its_newer_version(self):
        public_list.publish(self.packed(), self.site)
        code, answer = self.ask("list")
        self.assertEqual((code, answer["data"]["list"]["plugins"][0]["version"]), (0, "0.1.0"))
        code, answer = self.ask("fetch", ID, "0.1.0")
        fetched = Path(answer["data"]["file"])
        self.assertEqual((code, fetched.read_bytes()), (0, self.packed().read_bytes()))
        asked = len(self.calls)
        self.ask("fetch", ID, "0.1.0")
        self.assertEqual(len(self.calls), asked, "the list and the plugin are both in the cache")
        public_list.publish(self.newer("0.2.0"), self.site)
        self.assertEqual([p.name for p in (self.site / "files").iterdir()], [f"{ID}-0.2.0.dthorgaplugin"])
        self.assertEqual(self.ask("list", "--refresh")[1]["data"]["list"]["plugins"][0]["version"], "0.2.0")

    def test_the_list_takes_only_signed_plugins_and_never_one_version_twice(self):
        with self.assertRaisesRegex(form.Refused, "not signed"):
            public_list.publish(self.packed(sign=False), self.site)
        public_list.publish(self.packed(), self.site)
        (self.folder / "LICENSE").write_text("MIT", encoding="utf-8")
        with self.assertRaisesRegex(form.Refused, "newer version"):
            public_list.publish(self.packed(), self.site)

    def test_a_file_that_is_not_the_one_listed_is_refused(self):
        public_list.publish(self.packed(), self.site)
        (self.site / "files" / f"{ID}-0.1.0.dthorgaplugin").write_bytes(b"other")
        code, answer = self.ask("fetch", ID, "0.1.0")
        self.assertEqual(code, cli.EXIT_REFUSED)
        self.assertIn("not the file the list names", answer["data"]["refusal"])

    def test_a_line_that_names_a_place_elsewhere_is_never_fetched(self):
        public_list.publish(self.packed(), self.site)
        held = json.loads((self.site / "list.json").read_text(encoding="utf-8"))
        for file in ("https://example.org/x.dthorgaplugin", "files/../../x.dthorgaplugin", "/x.dthorgaplugin"):
            held["plugins"][0]["file"] = file
            (self.site / "list.json").write_text(json.dumps(held), encoding="utf-8")
            self.calls.clear()
            self.assertIn("can't be used", self.ask("fetch", ID, "0.1.0", "--refresh")[1]["data"]["refusal"])
            self.assertEqual(len(self.calls), 1, "only the list was asked for")

    def test_the_last_good_list_stands_when_github_cannot_be_reached(self):
        public_list.publish(self.packed(), self.site)
        self.assertIsNone(self.ask("list")[1]["data"]["stale"])
        self.offline = True
        code, answer = self.ask("list", "--refresh")
        self.assertEqual((code, len(answer["data"]["list"]["plugins"])), (0, 1))
        self.assertTrue(answer["data"]["stale"])

    def test_withdrawing_takes_a_plugin_off_the_list_and_says_why(self):
        public_list.publish(self.packed(), self.site)
        public_list.withdraw(self.site, "It deletes saves.", ID, ["0.1.0"], day="2026-12-03")
        public_list.withdraw(self.site, "Their key was stolen.", public_file=public_key_file(self.here))
        held = json.loads((self.site / "list.json").read_text(encoding="utf-8"))
        self.assertEqual(held["plugins"], [])
        self.assertEqual(held["withdrawn"][0], {"plugin": ID, "versions": ["0.1.0"], "why": "It deletes saves.", "since": "2026-12-03"})
        self.assertIn("key", held["withdrawn"][1])
        self.assertFalse(any((self.site / "files").iterdir()))
        for wrong in ({"plugin_id": ID, "public_file": public_key_file(self.here)}, {}, {"plugin_id": "x"},
                      {"plugin_id": ID, "versions": ["one"]}):
            with self.assertRaises(form.Refused):
                public_list.withdraw(self.site, "Why.", **wrong)


if __name__ == "__main__":
    unittest.main()
