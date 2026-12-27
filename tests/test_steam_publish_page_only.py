"""A mod's Workshop page sent again on its own (1.344.0): when one waits, what goes, its tag, its record, and a batch of them.

On the made-up repository of the picture-tag and batch tests, with a bare remote; the Steam library and SteamCMD are stand-ins."""
import io
import json
from pathlib import Path
import unittest

import support  # noqa: F401
from phobos_modkit.steam import client
from phobos_modkit.steam.publish import batch, cli, editor, image_tags, notes, page_only, senders, stage, upload, welcome_files
from phobos_modkit.steam.publish.project import PublishError
import test_steam_publish_batch as batches
import test_steam_publish_client as clients
import test_steam_publish_image_tags as tagged

PICTURE, PAGE_PATH = "workshop/Base/images/grid.png", "workshop/Base/page.bbcode"
ITEM = "3900000001"


class PageOnly(unittest.TestCase):
    write, commit, load, remote_tags, layout = (tagged.ImageTagTests.write, tagged.ImageTagTests.commit, tagged.ImageTagTests.load,
                                                tagged.ImageTagTests.remote_tags, tagged.ImageTagTests.layout)
    tearDown = tagged.ImageTagTests.tearDown

    def setUp(self):
        tagged.ImageTagTests.setUp(self)
        self.set_item(itemId=ITEM, uploadedVersion="0.3.0", uploadedVisibility="private")
        tagged.git(self.root, "tag", "Base-v0.3.0")
        tagged.git(self.root, "push", "-q", "origin", "refs/tags/Base-v0.3.0")

    def set_item(self, **values):
        (self.root / "mods/Base/About/PublishedFileId.txt").write_text(ITEM, encoding="utf-8")
        self.project.mods["Base"].update(values)
        self.project.save()
        self.commit()

    def change(self, words=True, picture=True):
        if words:
            text = (self.root / PAGE_PATH).read_text(encoding="utf-8")
            self.write(PAGE_PATH, text.replace("What it does.", "What it does, told better."))
        if picture:
            self.write(PICTURE, "redrawn")
        self.commit()

    def state(self):
        return page_only.state(self.project, "Base")

    def send(self, fake=None, expect=None, **options):
        fake = fake or clients.FakeUgc()
        sender = senders.SteamClient(library=lambda path: fake, environ={}, find_install=lambda app, environ: None)
        request = upload.Request("Base", "page", via="steam", **options)
        return page_only.send(self.project, request, self.lines.append, now=tagged.Clock(), environ={}, sender=sender,
                              expect=expect), fake

    def test_nothing_waits_while_the_page_is_the_one_sent(self):
        self.assertEqual({k: self.state()[k] for k in ("waiting", "known", "words", "pictures", "modFiles")},
                         {"waiting": False, "known": True, "words": False, "pictures": [], "modFiles": False})
        receipt, fake = self.send()
        self.assertIsNone(receipt)
        self.assertEqual(fake.calls, [])
        self.assertIn("Steam has this page already", self.lines[-1])

    def test_a_page_waits_only_at_the_version_steam_has(self):
        self.change()
        self.assertTrue(self.state()["waiting"])
        self.set_item(uploadedVersion="0.2.0")
        self.assertFalse(self.state()["waiting"])
        with self.assertRaisesRegex(PublishError, "cannot go alone. 0.3.0 is still to be sent"):
            self.send()

    def test_only_the_description_goes_with_no_change_note(self):
        self.change()
        receipt, fake = self.send()
        self.assertEqual(list(fake.sets), ["Description"])
        self.assertIn("told better", fake.sets["Description"])
        self.assertIn("/Base-v0.3.0-page2/workshop/Base/images/grid.png", fake.sets["Description"])
        self.assertEqual([c for c in fake.calls if c[0] in ("start", "submit", "create", "dependency")],
                         [("start", int(ITEM)), ("submit", None)])
        saved = json.loads((receipt / "receipt.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["operation"], saved["status"], saved["senderOk"], saved["imageTag"]),
                         ("page", "submitted-unverified", True, "Base-v0.3.0-page2"))
        self.assertEqual((receipt / page_only.SENT_FILE).read_text(encoding="utf-8"), fake.sets["Description"])

    def test_the_first_tag_stays_and_the_record_says_page_alone(self):
        first = image_tags.remote_commit(self.project, "Base-v0.3.0", "origin")
        self.change()
        self.send()
        self.assertEqual(image_tags.remote_commit(self.project, "Base-v0.3.0", "origin"), first)
        self.assertIn("refs/tags/Base-v0.3.0-page2", self.remote_tags())
        item = self.load().mods["Base"]
        self.assertEqual([{**e, "date": ""} for e in item["pageUploads"]],
                         [{"version": "0.3.0", "date": "", "visibility": "private", "tag": "Base-v0.3.0-page2"}])
        self.assertEqual((item["uploadedVersion"], item.get("uploads")), ("0.3.0", None))      # no version, so no news
        self.assertEqual(welcome_files.backfill(self.project, "Base"), ([], []))
        self.assertFalse(self.state()["waiting"])
        self.change(words=False)
        self.write(PICTURE, "redrawn a third time")
        self.commit()
        self.assertEqual((self.state()["pictures"], self.state()["tag"]), ([PICTURE], "Base-v0.3.0-page3"))

    def test_words_alone_keep_the_tag_they_have(self):
        self.change(picture=False)
        self.assertEqual((self.state()["words"], self.state()["pictures"]), (True, []))
        _, fake = self.send()
        self.assertIn("/Base-v0.3.0/workshop/", fake.sets["Description"])
        self.assertNotIn("page2", self.remote_tags())
        self.assertFalse(self.state()["waiting"])

    def test_a_page_or_picture_not_committed_is_refused(self):
        self.change()
        self.write(PAGE_PATH, (self.root / PAGE_PATH).read_text(encoding="utf-8") + "\nMore.\n")
        with self.assertRaisesRegex(PublishError, "its page workshop/Base/page.bbcode differs from the committed one"):
            self.send()
        self.assertIn("Commit it first", editor.show(self.project, "Base")["page"]["problem"])
        self.commit()
        self.write(PICTURE, "drawn, not committed")
        with self.assertRaisesRegex(PublishError, "grid.png differs from the committed one"):
            self.send()

    def test_a_yes_is_for_the_page_shown(self):
        self.change()
        shown = editor.show(self.project, "Base")["page"]
        self.assertEqual((shown["waiting"], shown["problem"]), (True, None))
        self.write(PAGE_PATH, (self.root / PAGE_PATH).read_text(encoding="utf-8") + "\nMore.\n")
        self.commit()
        with self.assertRaisesRegex(PublishError, "changed since it was shown"):
            self.send(expect=shown["fingerprint"])
        self.assertIsNotNone(self.send(expect=editor.show(self.project, "Base")["page"]["fingerprint"])[0])

    def test_a_hold_lets_a_private_page_go_only_when_acknowledged(self):
        self.change()
        self.set_item(hold="Held: not yet")
        with self.assertRaisesRegex(PublishError, "Blocked: Held"):
            self.send()
        self.assertIsNotNone(self.send(acknowledge_hold=True)[0])
        self.change(words=False)
        self.write(PICTURE, "again")
        self.set_item(uploadedVisibility="public")
        with self.assertRaisesRegex(PublishError, "Blocked: Held"):
            self.send(acknowledge_hold=True)

    def test_the_mods_own_changed_files_are_said_and_do_not_stop_it(self):
        self.write("mods/Base/1.7/Defs/Things.xml", "<Defs />\n")
        self.change()
        self.assertTrue(self.state()["modFiles"])
        self.assertIsNotNone(self.send()[0])
        self.assertTrue(any("the mod's own files changed" in line for line in self.lines))

    def test_a_what_if_and_a_refusal_leave_nothing_recorded(self):
        self.change()
        self.assertIsNone(self.send(what_if=True)[0])
        self.assertNotIn("page2", self.remote_tags())
        receipt, _ = self.send(clients.FakeUgc(submit=2))
        self.assertNotIn("pageUploads", self.load().mods["Base"])
        self.assertTrue(self.state()["waiting"])
        self.assertEqual(self.state()["tag"], "Base-v0.3.0-page2")      # the tag made is kept, and used at the next try
        upload.reconcile(self.project, receipt, item_id=ITEM, say=self.lines.append)
        self.assertFalse(self.state()["waiting"])
        self.assertEqual(len(self.load().mods["Base"]["pageUploads"]), 1)

    def test_steamcmd_is_given_the_description_alone(self):
        self.change()
        steam = tagged.SteamCmd()
        request = upload.Request("Base", "page", steam_user="example", steamcmd=str(self.steamcmd))
        page_only.send(self.project, request, self.lines.append, steam, tagged.Clock(), environ={})
        self.assertEqual(len(steam.calls), 1)
        self.assertIn(f'"publishedfileid" "{ITEM}"', steam.calls[0])
        for key in ("contentfolder", "previewfile", "visibility", "title", "changenote"):
            self.assertNotIn(f'"{key}"', steam.calls[0])

    def test_a_candidate_from_before_the_page_went_is_refused(self):
        stage.prepare(self.project, "Base")
        self.change()
        self.send()
        with self.assertRaisesRegex(PublishError, "would put an older page back"):
            upload.upload(self.project, upload.Request("Base", "update", "public", confirm_public=True, steam_user="example",
                                                       steamcmd=str(self.steamcmd)),
                          self.lines.append, tagged.SteamCmd(), tagged.Clock(), environ={})
        self.assertEqual(stage.prepare(self.project, "Base")[1]["imageTag"], "Base-v0.3.0-page2")

    def test_a_repository_with_no_tags_tells_by_the_page_last_sent(self):
        for key in ("imageBase", "imageBaseAt", "imageTag"):
            self.project.config["layout"].pop(key)
        self.project.save()
        self.project = self.load()
        self.set_item(itemId=ITEM, uploadedVersion="0.3.0", uploadedVisibility="private")
        self.assertEqual((self.state()["waiting"], self.state()["known"]), (False, False))
        self.set_item(uploadedPage=editor.fingerprint(self.root / PAGE_PATH))
        self.assertTrue(self.state()["known"])
        self.change()
        self.assertEqual((self.state()["waiting"], self.state()["tag"]), (True, None))
        _, fake = self.send()
        self.assertIn(tagged.BASE, fake.sets["Description"])
        self.assertNotIn("tag", self.load().mods["Base"]["pageUploads"][0])

    def test_the_command_line_says_what_waits(self):
        self.change()
        out = io.StringIO()
        for command in (["pending"], ["show", "Base"], ["send-page", "Base", "--what-if", "--via", "steamcmd", "--steam-user", "me",
                                                        "--steamcmd", str(self.steamcmd)]):
            self.assertEqual(cli.main([*command, "--root", str(self.root), "--cache", str(self.cache)], out=out, environ={}), 0)
        said = out.getvalue()
        self.assertIn("1 more has only a changed page", said)
        self.assertIn("Page alone: ready. Changed since Steam was sent it: its words and 1 picture.", said)
        self.assertIn("nothing sent to Steam", said)


class PageSender(batches.Sender):
    def __init__(self, failing=()):
        super().__init__(failing)
        self.pages = []

    def send_page(self, job, say):
        self.pages.append(job.item_id)
        return senders.Outcome(ok=job.item_id not in self.failing)


class PagesInABatch(unittest.TestCase):
    setUp, tearDown, write, commit, load, plan, rows, set_item, run_batch = (
        getattr(batches.Batches, name) for name in ("setUp", "tearDown", "write", "commit", "load", "plan", "rows", "set_item",
                                                    "run_batch"))

    def page_waits(self, mod, **values):
        path = f"workshop/{mod}/page.bbcode"
        self.set_item(mod, uploadedVersion="0.3.0", uploadedPage=editor.fingerprint(self.root / path), **values)
        self.write(path, (self.root / path).read_text(encoding="utf-8").replace("What it does.", "Told better."))
        self.commit()
        batches.git(self.root, "push", "-q")

    def test_a_waiting_page_is_ticked_and_marked(self):
        self.page_waits("Content")
        found = self.plan()
        row = self.rows(found)["Content"]
        self.assertEqual((row["chosen"], row["state"], row["operation"], row["waiting"]), (True, batch.GO, "page", False))
        self.assertIn("Its page alone: its words changed", row["notes"])
        self.assertEqual(self.rows(self.plan(["Content"]))["Content"]["state"], batch.GO)      # it waits for no library
        self.assertEqual(self.rows(self.plan(["Content"], installed=True))["Content"]["blockers"], [])
        shown = found["fingerprint"]
        self.write("workshop/Content/page.bbcode", (self.root / "workshop/Content/page.bbcode").read_text(encoding="utf-8") + "\nMore\n")
        self.assertIn("not committed (1 file", self.rows(self.plan())["Content"]["blockers"][0])
        self.commit()
        self.assertIn("not pushed", self.rows(self.plan())["Content"]["blockers"][0])
        batches.git(self.root, "push", "-q")
        self.assertNotEqual(self.plan()["fingerprint"], shown)

    def test_a_public_batch_takes_the_whole_mod(self):
        self.page_waits("Other")
        self.assertEqual(self.rows(self.plan(["Other"], public=True))["Other"]["operation"], "update")

    def test_a_batch_sends_pages_and_versions_and_a_lost_page_loses_nothing_else(self):
        self.page_waits("Base")
        sender = PageSender(failing={batches.IDS["Base"]})
        _, results = self.run_batch(sender)
        self.assertEqual({r["mod"]: r["outcome"] for r in results}, {"Base": batch.FAILED, "Content": batch.SENT, "Other": batch.SENT})
        self.assertEqual((sender.pages, sender.sent), ([batches.IDS["Base"]], [("Other", "private"), ("Content", "private")]))
        sender = PageSender()
        _, results = self.run_batch(sender)
        self.assertEqual([(r["mod"], r["outcome"], r["why"]) for r in results], [("Base", batch.SENT, "its page alone")])
        self.assertFalse(self.rows(self.plan())["Base"]["pageWaiting"])


class NoChangeNote(unittest.TestCase):
    def test_the_library_is_given_null_for_no_change_note(self):
        given = []

        class Dll:
            def SteamAPI_ISteamUGC_SubmitItemUpdate(self, ugc, handle, note):
                given.append(note)
        library = client.Library.__new__(client.Library)
        library.SteamAPI_ISteamUGC_SubmitItemUpdate = Dll().SteamAPI_ISteamUGC_SubmitItemUpdate
        library.submit(1, 2, None)
        library.submit(1, 2, "words")
        self.assertEqual(given, [None, b"words"])


if __name__ == "__main__":
    unittest.main()
