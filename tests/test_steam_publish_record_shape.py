"""Upload records the commit guard lets through without a full gate run (1.301.0), and nothing else.

phobos-rimworld's uploads of 15-22 Dec 2026 were all left uncommitted: the guard lets through only what a full passing run saw,
and an upload writes its record after the gate last ran. The guard now recognises a commit of the catalogue alone, changed only
as an upload records it; these tests hold it to that and to nothing wider."""
import copy
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit.gate import cli
from phobos_modkit.steam.publish import record_shape

HAVE_GIT = shutil.which("git") is not None
CATALOGUE = record_shape.CATALOGUE

BASE = {
    "appId": "294100",
    "layout": {"exclude": ["*.record.md"], "commitRecords": True},
    "mods": {
        "Base": {"itemId": "3900000001", "requires": [], "hold": None, "uploadedVersion": "0.2.0",
                 "uploadedVisibility": "private", "uploads": [{"version": "0.2.0", "date": "2026-12-20", "visibility": "private"}]},
        "Extra": {"itemId": None, "requires": ["Base"], "hold": "Held"},
    },
}


def text(config):
    return record_shape.written(config)


def uploaded(config, mod="Base", version="0.3.0", day="2026-12-22", visibility="private"):
    """config as the uploader leaves it after an upload of mod."""
    config = copy.deepcopy(config)
    item = config["mods"][mod]
    item["uploadedVersion"], item["uploadedVisibility"] = version, visibility
    item.setdefault("uploads", []).append({"version": version, "date": day, "visibility": visibility})
    return config


class RecordShapeTests(unittest.TestCase):
    def test_an_upload_is_a_record(self):
        self.assertEqual(record_shape.records_only(text(BASE), text(uploaded(BASE))),
                         [("Base", "0.3.0", "private", "2026-12-22")])

    def test_several_uploads_and_a_new_item_are_records(self):
        new = uploaded(uploaded(BASE, version="0.3.0"), version="0.4.0", day="2026-12-23")
        new["mods"]["Extra"]["itemId"] = "3900000002"
        new = uploaded(new, "Extra", "0.1.0")
        self.assertEqual(record_shape.records_only(text(BASE), text(new)),
                         [("Base", "0.3.0", "private", "2026-12-22"), ("Base", "0.4.0", "private", "2026-12-23"),
                          ("Extra", "0.1.0", "private", "2026-12-22")])

    def test_a_visibility_change_alone_is_a_record(self):
        new = copy.deepcopy(BASE)
        new["mods"]["Base"]["uploadedVisibility"] = "public"
        self.assertEqual(record_shape.records_only(text(BASE), text(new)), [("Base", "0.2.0", "public", None)])

    def test_a_page_sent_alone_is_a_record(self):
        def sent(config, **entry):
            config = copy.deepcopy(config)
            config["mods"]["Base"]["uploadedPage"] = "0123456789abcdef"
            config["mods"]["Base"].setdefault("pageUploads", []).append(
                {"version": "0.2.0", "date": "2026-12-27", "visibility": "private", "tag": "Base-v0.2.0-page2", **entry})
            return config
        self.assertEqual(record_shape.records_only(text(BASE), text(sent(BASE))),
                         [("Base", "0.2.0", "private, page alone", "2026-12-27")])
        self.assertEqual(record_shape.records_only(text(sent(BASE)), text(uploaded(sent(BASE)))),
                         [("Base", "0.3.0", "private", "2026-12-22")])
        self.refused(sent(BASE, tag="a tag; and more"))
        self.refused(sent(BASE, note="hello"))
        self.refused(sent(BASE), old=sent(BASE, date="2026-12-01"))      # history rewritten
        new = sent(BASE)
        new["mods"]["Base"]["uploadedPage"] = "anything at all"
        self.refused(new)

    def test_no_change_is_no_record(self):
        self.assertEqual(record_shape.records_only(text(BASE), text(BASE)), [])

    def refused(self, new, old=BASE):
        self.assertIsNone(record_shape.records_only(text(old), new if isinstance(new, str) else text(new)))

    def test_any_other_change_is_not_a_record(self):
        for change in (
                lambda c: c["mods"]["Base"].update(hold="Held again"),
                lambda c: c["mods"]["Base"].update(requires=["Other"]),
                lambda c: c["layout"].update(pageMaxBytes=7400),
                lambda c: c.update(appId="108600"),
                lambda c: c["mods"].update(New={"itemId": None, "requires": [], "hold": None}),
                lambda c: c["mods"].pop("Extra"),
                lambda c: c["mods"]["Base"]["uploads"][0].update(date="2026-12-01"),        # history rewritten
                lambda c: c["mods"]["Base"]["uploads"].pop(),                                # history lost
                lambda c: c["mods"]["Base"].update(itemId="3900000009"),                    # an item ID replaced
                lambda c: c["mods"]["Extra"].update(itemId="3900000001"),                   # another mod's item
                lambda c: c["mods"]["Extra"].update(itemId="not a number"),
                lambda c: c["mods"]["Base"].update(uploadedVersion="0.4.0"),                # disagrees with its history
                lambda c: c["mods"]["Base"].update(uploadedVisibility="everyone"),
        ):
            new = uploaded(BASE)
            change(new)
            with self.subTest(new=new):
                self.refused(new)

    def test_a_bad_history_entry_is_not_a_record(self):
        for entry in ({"version": "0.3", "date": "2026-12-22", "note": "hidden"}, {"version": "three", "date": "2026-12-22"},
                      {"version": "0.3.0", "date": "yesterday"}, {"version": "0.3.0"}, "0.3.0"):
            new = copy.deepcopy(BASE)
            new["mods"]["Base"]["uploads"].append(entry)
            new["mods"]["Base"]["uploadedVersion"] = "0.3.0"
            with self.subTest(entry=entry):
                self.refused(new)

    def test_text_the_uploader_would_not_write_is_not_a_record(self):
        new = text(uploaded(BASE))
        self.refused(new.replace('  "appId"', '  "appId": "1",\n  "appId"', 1))    # a duplicate key: json keeps the last
        self.refused(new.rstrip("\n"))
        self.refused(new.replace("\n", "\r\n"))
        self.refused("not json")

    def test_a_catalogue_that_does_not_commit_its_records_has_none(self):
        old = copy.deepcopy(BASE)
        old["layout"].pop("commitRecords")
        self.refused(uploaded(old), old)


def git(root, *args):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True, text=True)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class GuardTests(unittest.TestCase):
    """The commit guard on a throwaway repository where no gate run has passed at all."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("user.email", "test@example.com"), ("user.name", "Test"), ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        (self.root / "config" / "gate.json").write_text(json.dumps({"schemaVersion": 1, "stages": []}), encoding="utf-8")
        self.write(CATALOGUE, text(BASE))
        self.write("a.txt", "one\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "start")

    def write(self, name, content):
        (self.root / name).write_text(content, encoding="utf-8", newline="\n")

    def verify(self, *paths):
        git(self.root, "add", "--", *paths)
        out = io.StringIO()
        return cli.main(["--root", str(self.root), "--verify-staged"], out=out), out.getvalue()

    def test_a_commit_of_upload_records_alone_is_covered(self):
        self.write(CATALOGUE, text(uploaded(BASE)))
        code, said = self.verify(CATALOGUE)
        self.assertEqual(cli.EXIT_OK, code, said)
        self.assertIn("Upload records only", said)
        self.assertIn("Base 0.3.0 (private)", said)

    def test_a_record_with_another_file_is_refused(self):
        self.write(CATALOGUE, text(uploaded(BASE)))
        self.write("a.txt", "two\n")
        code, said = self.verify(CATALOGUE, "a.txt")
        self.assertEqual(cli.EXIT_FAILED, code, said)
        self.assertIn("Commit refused", said)

    def test_a_catalogue_changed_otherwise_is_refused(self):
        new = uploaded(BASE)
        new["mods"]["Base"]["hold"] = "Held"
        self.write(CATALOGUE, text(new))
        code, said = self.verify(CATALOGUE)
        self.assertEqual(cli.EXIT_FAILED, code, said)
        self.assertIn(CATALOGUE, said)

    def test_what_is_staged_is_judged_not_the_disk(self):
        self.write(CATALOGUE, text(uploaded(BASE)))
        git(self.root, "add", CATALOGUE)
        new = uploaded(BASE)
        new["mods"]["Base"]["hold"] = "Held"
        self.write(CATALOGUE, text(new))                  # on disk only: the commit holds the staged record
        out = io.StringIO()
        self.assertEqual(cli.EXIT_OK, cli.main(["--root", str(self.root), "--verify-staged"], out=out), out.getvalue())


if __name__ == "__main__":
    unittest.main()
