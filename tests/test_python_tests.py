"""python-tests (1.226.0): test files run several at once, on a made-up test folder with real subprocesses, summed up so the
gate's unittest parser reads it."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import python_tests
from phobos_modkit.gate import parsers

PASSING = """import unittest


class Good(unittest.TestCase):
    def test_one(self):
        self.assertTrue(True)

    def test_two(self):
        self.assertEqual(1 + 1, 2)

    @unittest.skip("not here")
    def test_skipped(self):
        pass
"""
FAILING = """import unittest


class Bad(unittest.TestCase):
    def test_adds(self):
        self.assertEqual(1 + 1, 3)

    def test_fine(self):
        pass
"""
BROKEN = "import missing_module_nobody_has\n"
LEANS_ON_ANOTHER = """import unittest
import helper_only_imported_elsewhere  # noqa: F401


class Leans(unittest.TestCase):
    def test_it(self):
        pass
"""


class PythonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tests").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, **files):
        for name, text in files.items():
            (self.root / "tests" / f"{name}.py").write_text(text, encoding="utf-8")

    def run_it(self, *extra):
        out = io.StringIO()
        code = python_tests.main(["--root", str(self.root), "--no-redact", *extra], out=out)
        return code, out.getvalue()

    def test_passing_files_add_up_to_unittests_own_summary(self):
        self.write(test_a=PASSING, test_b=PASSING)
        code, text = self.run_it("--jobs", "2")
        self.assertEqual(code, python_tests.EXIT_OK)
        self.assertIn("Ran 6 tests in", text)
        self.assertTrue(text.rstrip().endswith("OK (skipped=2)"), text)
        parsed = parsers.unittest(text, True)
        self.assertEqual((parsed.counts["tests"], parsed.summary), (6, "6 passed"))

    def test_failures_and_files_that_cannot_load_fail_the_run_by_name(self):
        self.write(test_good=PASSING, test_bad=FAILING, test_broken=BROKEN)
        code, text = self.run_it()
        self.assertEqual(code, python_tests.EXIT_FAILED)
        parsed = parsers.unittest(text, False)
        self.assertEqual(parsed.counts["failed"], 2)
        self.assertTrue(any(p.startswith("FAIL Bad.test_adds: AssertionError") for p in parsed.problems), parsed.problems)
        self.assertTrue(any("test_broken" in p for p in parsed.problems), parsed.problems)
        self.assertIn("FAILED (failures=1, errors=1, skipped=1)", text)

    def test_a_stopped_files_own_summary_is_not_taken_for_the_whole_runs(self):
        good = ("test_good.py", 0, f"{'-' * 70}\nRan 3 tests in 0.1s\n\nOK\n", 0.1)
        stopped = ("test_hangs.py", python_tests.STOPPED,
                   f"before\n\n{'-' * 70}\nRan 0 tests in 2.9s\n\nNO TESTS RAN\n\nstopped after 3 s, with everything it had started", 3.0)
        text, _, bad = python_tests.summary([good, stopped], 3.0)
        parsed = parsers.unittest(text, False)
        self.assertTrue(bad)
        self.assertEqual((parsed.counts["tests"], parsed.counts["failed"]), (3, 1), text)
        self.assertTrue(any("test_hangs" in p and "stopped after 3 s" in p for p in parsed.problems), parsed.problems)

    def test_each_file_runs_on_its_own(self):
        (self.root / "tests" / "helper_only_imported_elsewhere.py").write_text("", encoding="utf-8")
        self.write(test_leans=LEANS_ON_ANOTHER)
        self.assertEqual(self.run_it()[0], python_tests.EXIT_OK)      # its own folder is on the path, as discover puts it

    def test_warnings_filters_reach_every_file(self):
        self.write(test_warns="import unittest, warnings\n\n\nclass W(unittest.TestCase):\n    def test_w(self):\n"
                              "        warnings.warn('old', DeprecationWarning)\n")
        self.assertEqual(self.run_it()[0], python_tests.EXIT_OK)
        self.assertEqual(self.run_it("-W", "error")[0], python_tests.EXIT_FAILED)

    def test_json_names_the_slowest_files(self):
        self.write(test_a=PASSING)
        code, text = self.run_it("--json")
        data = json.loads(text)
        self.assertEqual(code, python_tests.EXIT_OK)
        self.assertEqual(data["data"]["totals"]["tests"], 3)
        self.assertEqual([f["file"] for f in data["data"]["files"]], ["test_a.py"])

    def test_nested_test_files_are_refused_rather_than_left_out(self):
        self.write(test_a=PASSING)
        (self.root / "tests" / "more").mkdir()
        (self.root / "tests" / "more" / "__init__.py").write_text("", encoding="utf-8")
        (self.root / "tests" / "more" / "test_deep.py").write_text(PASSING, encoding="utf-8")
        code, text = self.run_it()
        self.assertEqual(code, python_tests.EXIT_USAGE)
        self.assertIn("more/test_deep.py", text)

    def test_no_test_folder_says_so(self):
        code = python_tests.main(["--root", str(self.root), "--start", "elsewhere"], out=io.StringIO())
        self.assertEqual(code, python_tests.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
