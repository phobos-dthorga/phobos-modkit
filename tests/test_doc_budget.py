"""doc-budget: a page's words are counted outside what a script wrote, and a page over its budget fails the check (1.317.0).
Stand-in repositories are written by hand in temporary folders."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import doc_budget

PAGE = """# A page

Five words stand here now.

<!-- generated: table things -->
| A | B |
| --- | --- |
| these words | are a script's |
<!-- end generated -->

<!-- guide covers: Thing at a-page -->

```xml
<these><are>code</are></these>
```

Three more words.
"""


def repository(tmp, config, pages):
    root = Path(tmp)
    (root / "config").mkdir()
    if config is not None:
        (root / "config" / "doc-budget.json").write_text(json.dumps(config), encoding="utf-8")
    for name, text in pages.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def run(root, *args):
    out = io.StringIO()
    code = doc_budget.main([*args, "--root", str(root)], out=out)
    return code, out.getvalue()


class CountingWords(unittest.TestCase):
    def test_generated_blocks_comments_and_code_are_not_counted(self):
        # "A page" is 2 (its # is no word), "Five words stand here now." 5, "Three more words." 3
        self.assertEqual(10, doc_budget.count_words(PAGE))

    def test_a_tables_bars_and_a_lists_dashes_are_not_words(self):
        self.assertEqual(4, doc_budget.count_words("| One | two |\n| --- | --- |\n- three\n* * *\nfour\n"))

    def test_windows_line_ends_count_the_same(self):
        self.assertEqual(10, doc_budget.count_words(PAGE.replace("\n", "\r\n")))

    def test_a_budget_is_the_words_plus_headroom_rounded_up(self):
        self.assertEqual(50, doc_budget.budget_for(11))
        self.assertEqual(1250, doc_budget.budget_for(1000))
        self.assertEqual(1300, doc_budget.budget_for(1001))
        self.assertEqual(1100, doc_budget.budget_for(1000, headroom=10))


class TheCheck(unittest.TestCase):
    def test_a_page_within_its_budget_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, {"pages": ["docs/*.md"], "budgets": {"docs/a.md": 11}}, {"docs/a.md": PAGE})
            code, text = run(root, "check")
            self.assertEqual(doc_budget.EXIT_OK, code)
            self.assertIn("all 1 pages within budget", text)

    def test_a_page_over_its_budget_fails_and_says_by_how_much(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, {"pages": ["docs/*.md"], "budgets": {"docs/a.md": 9}}, {"docs/a.md": PAGE})
            code, text = run(root, "check")
            self.assertEqual(doc_budget.EXIT_OVER, code)
            self.assertIn("docs/a.md: 10 words, budget 9 (1 over)", text)
            self.assertIn("config/doc-budget.json", text)

    def test_a_page_with_no_budget_takes_the_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, {"pages": ["docs/*.md"], "default": 5}, {"docs/new.md": PAGE})
            code, text = run(root, "check")
            self.assertEqual(doc_budget.EXIT_OVER, code)
            self.assertIn("docs/new.md", text)

    def test_a_page_with_no_budget_and_no_default_is_listed_and_not_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, {"pages": ["docs/*.md"]}, {"docs/new.md": PAGE})
            self.assertEqual(doc_budget.EXIT_OK, run(root, "check")[0])
            self.assertIn("docs/new.md", run(root, "list")[1])

    def test_a_budget_for_a_page_that_is_gone_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, {"pages": ["docs/*.md"], "budgets": {"docs/a.md": 50, "docs/gone.md": 50}}, {"docs/a.md": PAGE})
            code, text = run(root, "check")
            self.assertEqual(doc_budget.EXIT_OVER, code)
            self.assertIn("docs/gone.md has a budget but is not a page", text)

    def test_an_excluded_page_is_not_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = {"pages": ["docs/**/*.md"], "exclude": ["docs/archive/*"], "default": 5}
            root = repository(tmp, config, {"docs/archive/old.md": PAGE})
            self.assertEqual(doc_budget.EXIT_OK, run(root, "check")[0])

    def test_no_config_is_a_usage_failure_that_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, None, {})
            code, text = run(root, "check")
            self.assertEqual(doc_budget.EXIT_USAGE, code)
            self.assertIn("is not there", text)


class SettingBudgets(unittest.TestCase):
    def test_set_shows_and_writes_only_with_write_and_only_pages_without_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = {"schemaVersion": 1, "pages": ["docs/*.md"], "budgets": {"docs/a.md": 999}}
            root = repository(tmp, config, {"docs/a.md": PAGE, "docs/b.md": PAGE})
            code, text = run(root, "set")
            self.assertEqual(doc_budget.EXIT_OK, code)
            self.assertIn("Nothing is written", text)
            self.assertEqual(config, json.loads((root / "config/doc-budget.json").read_text(encoding="utf-8")))
            run(root, "set", "--write")
            written = json.loads((root / "config/doc-budget.json").read_text(encoding="utf-8"))
            self.assertEqual({"docs/a.md": 999, "docs/b.md": 50}, written["budgets"])
            self.assertEqual(1, written["schemaVersion"])

    def test_set_all_works_every_budget_out_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, {"pages": ["docs/*.md"], "headroom": 0, "budgets": {"docs/a.md": 999}}, {"docs/a.md": PAGE})
            run(root, "set", "--all", "--write")
            written = json.loads((root / "config/doc-budget.json").read_text(encoding="utf-8"))
            self.assertEqual({"docs/a.md": 50}, written["budgets"])

    def test_json_names_each_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp, {"pages": ["docs/*.md"], "budgets": {"docs/a.md": 20}}, {"docs/a.md": PAGE})
            code, text = run(root, "list", "--json")
            data = json.loads(text)["data"]
            self.assertEqual([{"page": "docs/a.md", "words": 10, "budget": 20, "room": 10, "over": False, "own": True}], data["pages"])


if __name__ == "__main__":
    unittest.main()
