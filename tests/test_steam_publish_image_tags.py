"""A Workshop page's pictures frozen at a tag of the version uploaded (1.243.0), on a made-up repository with a bare remote.

Nothing reaches Steam or GitHub: SteamCMD is a stand-in, and the remote is a bare repository in a temporary folder."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import support  # noqa: F401
from phobos_modkit.games import publish_adapters
from phobos_modkit.steam.publish import image_tags, notes, stage, upload
from phobos_modkit.steam.publish.project import Project, PublishError

BASE = "https://raw.githubusercontent.com/example/repo/main/"
AT = "https://raw.githubusercontent.com/example/repo/{ref}/"
ABOUT = """<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
  <packageId>Example.Base</packageId>
  <name>Example Base</name>
  <modVersion>{version}</modVersion>
</ModMetaData>
"""
CHANGELOG = """# Example Base changelog

## [Unreleased]

## [0.3.0] - 2026-11-08 - Draft

- Third.

## [0.2.0] - 2026-11-05 - Released

- Second.
"""
PAGE = """[h1]Example Base[/h1]
[b]Version:[/b] {version}
[b]Publication status:[/b] Not published yet

[img]{base}workshop/Base/images/grid.png[/img]
What it does.
"""


def git(root, *args):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True, text=True)


class SteamCmd:
    def __init__(self):
        self.calls = []

    def __call__(self, steamcmd, user, upload_file):
        text = Path(upload_file).read_text(encoding="utf-8")
        self.calls.append(text)
        Path(upload_file).write_text(text.replace('"publishedfileid" "0"', '"publishedfileid"\t\t"3900000001"'), encoding="utf-8")
        return 0


class Clock:
    def __init__(self):
        self.time = datetime(2026, 12, 14, 9, 0, 0)

    def __call__(self):
        self.time += timedelta(minutes=1)
        return self.time


class ImageTagTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.remote = Path(self.tmp.name) / "remote.git"
        self.cache = Path(self.tmp.name) / "cache"
        self.steamcmd = Path(self.tmp.name) / "steamcmd" / "steamcmd.exe"
        self.steamcmd.parent.mkdir()
        self.steamcmd.write_bytes(b"stand-in")
        self.write("mods/Base/About/About.xml", ABOUT.format(version="0.3.0"))
        self.write("mods/Base/About/Preview.png", "not really a picture")
        self.write("mods/Base/CHANGELOG.md", CHANGELOG)
        self.write("workshop/Base/page.bbcode", PAGE.format(version="0.3.0", base=BASE))
        self.write("workshop/Base/images/grid.png", "a picture, as far as names go")
        self.layout(imageBase=BASE, imageBaseAt=AT, imageTag="{mod}-v{version}")
        self.write(".gitignore", ".local/\n")
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"),
                           ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        notes.run(self.load(), write=True)
        self.commit()
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True, capture_output=True)
        git(self.root, "remote", "add", "origin", str(self.remote))
        git(self.root, "push", "-q", "-u", "origin", "main")
        self.project = self.load()
        self.lines = []

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def layout(self, **layout):
        catalogue = {"appId": "294100", "layout": {"exclude": ["*.record.md"], **layout},
                     "mods": {"Base": {"itemId": None, "requires": [], "hold": None}}}
        self.write("config/workshop-publishing.json", json.dumps(catalogue, indent=2) + "\n")

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "change", "--allow-empty")

    def load(self):
        return Project.load(self.root, publish_adapters(), cache_folder=self.cache)

    def upload(self):
        steam = SteamCmd()
        request = upload.Request("Base", "create", steam_user="example", steamcmd=str(self.steamcmd))
        return upload.upload(self.project, request, self.lines.append, steam, Clock(), environ={}), steam

    def remote_tags(self):
        return git(self.root, "ls-remote", "--tags", "origin").stdout

    def test_the_staged_page_points_at_the_tag_and_the_repository_page_keeps_main(self):
        folder, manifest = stage.prepare(self.project, "Base")
        self.assertEqual(manifest["imageTag"], "Base-v0.3.0")
        staged = (folder / stage.PAGE_FILE).read_text(encoding="utf-8")
        self.assertIn("[img]https://raw.githubusercontent.com/example/repo/Base-v0.3.0/workshop/Base/images/grid.png[/img]", staged)
        self.assertNotIn(BASE, staged)
        self.assertIn(BASE, (self.root / "workshop/Base/page.bbcode").read_text(encoding="utf-8"))
        self.assertEqual(manifest["sizes"]["descriptionBytes"], len(staged.encode("utf-8")))

    def test_without_the_layout_keys_nothing_changes(self):
        self.layout(imageBase=BASE)
        self.commit()
        folder, manifest = stage.prepare(self.load(), "Base")
        self.assertIsNone(manifest["imageTag"])
        self.assertIn(BASE, (folder / stage.PAGE_FILE).read_text(encoding="utf-8"))

    def test_a_picture_changed_on_disk_or_never_committed_is_refused(self):
        self.write("workshop/Base/images/grid.png", "redrawn, not committed")
        with self.assertRaisesRegex(PublishError, "differs from the committed one"):
            stage.prepare(self.project, "Base")
        git(self.root, "checkout", "--", "workshop/Base/images/grid.png")
        self.write("workshop/Base/page.bbcode", PAGE.format(version="0.3.0", base=BASE).replace("grid.png", "new.png"))
        self.write("workshop/Base/images/new.png", "never added")
        with self.assertRaisesRegex(PublishError, "is not committed"):
            stage.prepare(self.project, "Base")

    def test_the_upload_makes_and_pushes_the_tag_before_steam(self):
        folder, manifest = stage.prepare(self.project, "Base")
        receipt, steam = self.upload()
        self.assertIsNotNone(receipt)
        self.assertEqual(len(steam.calls), 1)
        self.assertIn("refs/tags/Base-v0.3.0", self.remote_tags())
        self.assertEqual(image_tags.remote_commit(self.project, "Base-v0.3.0", "origin"), manifest["sourceCommit"])
        self.assertIn("Pictures: frozen at the tag Base-v0.3.0, pushed to origin.", self.lines)
        self.assertIn("Base-v0.3.0/workshop/Base/images/grid.png", steam.calls[0])

    def test_a_tag_already_pushed_at_the_same_commit_is_kept(self):
        stage.prepare(self.project, "Base")
        image_tags.ensure(self.project, json.loads(next(self.cache.rglob("manifest.json")).read_text(encoding="utf-8")),
                          self.lines.append)
        self.lines.clear()
        self.assertEqual(image_tags.ensure(self.project, {"imageTag": "Base-v0.3.0", "mod": "Base", "version": "0.3.0",
                                                          "sourceCommit": git(self.root, "rev-parse", "HEAD").stdout.strip()},
                                           self.lines.append), "Base-v0.3.0")
        self.assertEqual(self.lines, ["Pictures: frozen at the tag Base-v0.3.0, already on origin."])

    def test_a_tag_on_the_remote_at_another_commit_stops_the_upload_with_nothing_sent(self):
        git(self.root, "tag", "Base-v0.3.0")
        git(self.root, "push", "-q", "origin", "refs/tags/Base-v0.3.0")
        git(self.root, "tag", "-d", "Base-v0.3.0")
        self.commit()
        stage.prepare(self.project, "Base")
        steam = SteamCmd()
        request = upload.Request("Base", "create", steam_user="example", steamcmd=str(self.steamcmd))
        with self.assertRaisesRegex(PublishError, "never moved"):
            upload.upload(self.project, request, self.lines.append, steam, Clock(), environ={})
        self.assertEqual(steam.calls, [])
        self.assertFalse((self.root / ".local/workshop-receipts").exists())

    def test_a_picture_changed_since_the_tag_takes_a_tag_of_its_own_and_moves_none(self):
        # Before 1.344.0 this was refused ("Raise the version"); a version is never raised only for its page.
        git(self.root, "tag", "Base-v0.3.0")
        first = image_tags.local_commit(self.project, "Base-v0.3.0")
        self.write("workshop/Base/images/grid.png", "redrawn and committed")
        self.commit()
        folder, manifest = stage.prepare(self.project, "Base")
        self.assertEqual((manifest["imageTag"], manifest["imageCommit"]), ("Base-v0.3.0-page2", None))
        self.assertIn("/Base-v0.3.0-page2/workshop/", (folder / stage.PAGE_FILE).read_text(encoding="utf-8"))
        image_tags.ensure(self.project, manifest, self.lines.append)
        self.assertEqual(image_tags.local_commit(self.project, "Base-v0.3.0"), first)
        self.write("workshop/Base/images/grid.png", "redrawn again")
        self.commit()
        git(self.root, "tag", "Base-v0.3.0-page10")      # numbers count as numbers; anything else after -page is not ours
        git(self.root, "tag", "Base-v0.3.0-page-old")
        self.write("workshop/Base/images/grid.png", "and once more")
        self.commit()
        self.assertEqual(image_tags.choose(self.project, "Base", "0.3.0", ["workshop/Base/images/grid.png"]),
                         ("Base-v0.3.0-page11", None))
        self.write("workshop/Base/images/grid.png", "a picture, as far as names go")       # put back as it was
        self.commit()
        self.assertEqual(image_tags.choose(self.project, "Base", "0.3.0", ["workshop/Base/images/grid.png"]), ("Base-v0.3.0", first))

    def test_a_tag_at_an_earlier_commit_with_the_same_pictures_is_kept(self):
        # Farming 0.22.0, 20 Dec 2026: Steam refused the upload after its tag was pushed, and other work was committed since;
        # every later try was refused over the tag, though nothing the page shows had changed (1.303.0).
        git(self.root, "tag", "-a", "Base-v0.3.0", "-m", "pictures")
        tagged = image_tags.local_commit(self.project, "Base-v0.3.0")
        git(self.root, "push", "-q", "origin", "refs/tags/Base-v0.3.0")
        self.write("notes/elsewhere.md", "another mod's work\n")
        self.commit()
        folder, manifest = stage.prepare(self.project, "Base")
        self.assertEqual(manifest["imageCommit"], tagged)
        self.assertNotEqual(manifest["sourceCommit"], tagged)
        receipt, steam = self.upload()
        self.assertEqual(len(steam.calls), 1)
        self.assertIn("Pictures: frozen at the tag Base-v0.3.0, already on origin.", self.lines)
        self.assertEqual(image_tags.remote_commit(self.project, "Base-v0.3.0", "origin"), tagged)    # never moved

    def test_a_kept_tag_moved_on_the_remote_still_stops_the_upload(self):
        git(self.root, "tag", "-a", "Base-v0.3.0", "-m", "pictures")
        self.commit()
        folder, manifest = stage.prepare(self.project, "Base")
        manifest["imageCommit"] = manifest["sourceCommit"]      # a candidate that does not match the tag it names
        with self.assertRaisesRegex(PublishError, "never moved"):
            image_tags.ensure(self.project, manifest, self.lines.append)

    def test_a_tag_name_git_refuses_is_refused(self):
        self.layout(imageBase=BASE, imageBaseAt=AT, imageTag="{mod} v{version}")
        self.commit()
        with self.assertRaisesRegex(PublishError, "does not take as a tag name"):
            stage.prepare(self.load(), "Base")

    def test_the_page_budget_is_held_to_the_page_as_sent(self):
        text = (self.root / "workshop/Base/page.bbcode").read_text(encoding="utf-8")
        size = len(text.encode("utf-8"))
        self.layout(imageBase=BASE, imageBaseAt=AT, imageTag="{mod}-v{version}", pageMaxBytes=size + 3)
        project = self.load()
        sent, tag = notes.sent_text(project, "Base", "0.3.0", text)
        self.assertEqual((tag, len(sent.encode("utf-8"))), ("Base-v0.3.0", size + 7))
        problems = notes.page_problems(project, "Base", "Example Base", "0.3.0", text)
        self.assertTrue(any(f"{size + 7} UTF-8 bytes as sent, with its pictures at the tag Base-v0.3.0" in p for p in problems),
                        problems)
        self.layout(imageBase=BASE, pageMaxBytes=size + 3)
        self.assertFalse(any("UTF-8 bytes" in p for p in notes.page_problems(self.load(), "Base", "Example Base", "0.3.0", text)))


if __name__ == "__main__":
    unittest.main()
