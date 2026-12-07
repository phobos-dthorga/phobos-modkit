"""Whether items are still on Steam, and starting over (1.213.0), against stand-ins. Nothing here speaks to a real Steam.

The stand-in library answers a details question as Steamworks would: one SteamUGCDetails_t per item asked, in order, its
m_eResult 1 for an item that is there (private ones too, asked as the owner) and 9 (k_EResultFileNotFound) for a deleted one.
The public pages are a function returning a hand-written GetPublishedFileDetails answer."""
from datetime import datetime, timedelta
import ctypes
import io
import json
import unittest

import support  # noqa: F401
from phobos_modkit.steam import client
from phobos_modkit.steam.publish import batch, cli, presence, stage, upload
from phobos_modkit.steam.publish.game_data import DataAdapter
from phobos_modkit.steam.publish.project import PublishError

import test_steam_publish as base

BASE_ID, NEW_ID = base.BASE_ID, base.NEW_ID


class FakeQuery:
    """Stands in for the Steamworks library's details question."""

    def __init__(self, answers, init=0, zero_numbers=False):
        self.answers, self.init_code, self.zero_numbers = answers, init, zero_numbers
        self.asked, self.released, self.shut, self.bound = [], [], False, False

    def bind_query(self):
        self.bound = True

    def init(self):
        return self.init_code, "" if self.init_code == 0 else "no Steam here"

    def shutdown(self):
        self.shut = True

    def pump(self):
        pass

    def ugc(self):
        return 1

    def utils(self):
        return 2

    def completed(self, utils, call):
        return True, False

    def query_details(self, ugc, items):
        self.asked.append(list(items))
        return 40

    def send_query(self, ugc, handle):
        return 41

    def query_result(self, ugc, handle, index):
        asked = self.asked[-1]
        if index >= len(asked) or asked[index] not in self.answers:
            return None
        return (0 if self.zero_numbers else int(asked[index])), self.answers[asked[index]]

    def release_query(self, ugc, handle):
        self.released.append(handle)


def public_answer(results):
    answer = {"response": {"publishedfiledetails": [{"publishedfileid": i, "result": r} for i, r in results.items()]}}
    return lambda url, data: (200, json.dumps(answer).encode())


class Clock:
    def __init__(self, at=datetime(2026, 12, 7, 9, 0, 0)):
        self.time = at

    def __call__(self):
        return self.time


class Presence(unittest.TestCase):
    setUp, tearDown, write, commit, load, catalogue_now = (base.Publishing.setUp, base.Publishing.tearDown,
                                                          base.Publishing.write, base.Publishing.commit,
                                                          base.Publishing.load, base.Publishing.catalogue_now)

    def on_steam(self, base_number=BASE_ID, new_number=NEW_ID):
        self.project.mods["Base"].update(itemId=base_number, uploadedVersion="0.3.0", uploadedVisibility="private")
        self.project.mods["Content"].update(itemId=new_number, uploadedVersion="0.2.0", uploadedVisibility="private")
        self.write("mods/Base/About/PublishedFileId.txt", base_number)
        self.write("mods/Content/About/PublishedFileId.txt", new_number)
        self.project.save()
        receipt = self.root / ".local/workshop-receipts/Base/20261205-0.3.0-create"
        receipt.mkdir(parents=True)
        (receipt / "receipt.json").write_text('{"status": "created-unverified"}', encoding="utf-8")

    def ask(self, fake, now=None, use_client=True):
        lines = []
        reading = presence.read(self.project, use_client=use_client, say=lines.append, environ={}, library=lambda path: fake,
                                post=public_answer({BASE_ID: 9, NEW_ID: 1}), now=now or Clock())
        return reading, lines

    def test_the_session_reads_each_items_result(self):
        fake = FakeQuery({BASE_ID: 9, NEW_ID: 1})
        with client.Session(fake, 294100, {}) as steam:
            self.assertEqual(steam.details([BASE_ID, NEW_ID]), {BASE_ID: 9, NEW_ID: 1})
        self.assertEqual(fake.released, [40])
        self.assertTrue(fake.shut)
        # Steam gives the number back; when it gives none, the answer's place says which item it is.
        with client.Session(FakeQuery({BASE_ID: 9}, zero_numbers=True), 294100, {}) as steam:
            self.assertEqual(steam.details([BASE_ID]), {BASE_ID: 9})

    def test_only_the_first_two_fields_are_read(self):
        library = object.__new__(client.Library)

        def get(ugc, handle, index, details):
            head = client.DETAILS_HEAD.pack(int(BASE_ID), client.FILE_NOT_FOUND)
            ctypes.memmove(details, head, len(head))
            return index == 0
        library.SteamAPI_ISteamUGC_GetQueryUGCResult = get
        self.assertEqual(library.query_result(1, 40, 0), (int(BASE_ID), 9))
        self.assertIsNone(library.query_result(1, 40, 1))

    def test_asked_as_the_owner_a_deleted_item_is_gone(self):
        self.on_steam()
        fake = FakeQuery({BASE_ID: 9, NEW_ID: 1})
        reading, lines = self.ask(fake)
        self.assertTrue(fake.bound)
        self.assertIn("Steam shows you playing the game", lines[0])
        self.assertEqual(reading["via"], "client")
        self.assertEqual(reading["items"]["Base"]["words"], "Gone from Steam")
        self.assertEqual(reading["items"]["Content"]["words"], "On Steam")
        pending = {r["mod"]: r for r in stage.pending(self.project)}
        self.assertEqual(pending["Base"]["onSteam"]["state"], "gone")
        self.assertFalse(pending["Base"]["needsUpload"])
        stage.prepare(self.project, "Base")
        with self.assertRaisesRegex(PublishError, "gone from Steam"):
            upload.upload(self.project, upload.Request("Base", "update", force=True), lambda line: None, environ={})

    def test_without_the_client_the_public_pages_are_read_instead(self):
        self.on_steam()
        reading, lines = self.ask(FakeQuery({}, init=1))
        self.assertEqual(reading["via"], "public")
        self.assertIn("could not be asked", reading["why"])
        self.assertIn("is it running and signed in", reading["why"])
        self.assertEqual(reading["items"]["Base"]["words"], "Not visible publicly: deleted, or private")
        self.assertEqual(presence.latest(self.project, "Base")["state"], "hidden")
        self.assertTrue(stage.pending(self.project)[0]["mod"])
        self.assertEqual(presence.start_over(self.project, ["Base"])[0]["why"],
                         "your own Steam client has not been asked yet: check Steam as you first")

    def test_an_unknown_result_is_never_gone(self):
        self.on_steam()
        reading, _ = self.ask(FakeQuery({BASE_ID: 15}))
        self.assertEqual(reading["items"]["Base"]["state"], "unknown")
        self.assertEqual(reading["items"]["Content"]["state"], "unknown")      # no answer at all

    def test_start_over_keeps_a_copy_and_makes_the_next_upload_new(self):
        self.on_steam()
        self.ask(FakeQuery({BASE_ID: 9, NEW_ID: 1}))
        plan = {r["mod"]: r for r in presence.start_over(self.project, all_gone=True, now=Clock())}
        self.assertEqual(list(plan), ["Base"])
        self.assertTrue(plan["Base"]["ready"])
        self.assertEqual(self.catalogue_now()["Base"]["itemId"], BASE_ID)       # a plan writes nothing
        rows = presence.start_over(self.project, all_gone=True, apply=True, now=Clock())
        self.assertEqual(rows[0]["files"], ["mods/Base/About/PublishedFileId.txt", "config/workshop-publishing.json"])
        entry = self.catalogue_now()["Base"]
        self.assertEqual((entry["itemId"], "uploadedVersion" in entry, "uploadedVisibility" in entry), (None, False, False))
        self.assertFalse((self.root / "mods/Base/About/PublishedFileId.txt").exists())
        self.assertFalse((self.root / ".local/workshop-receipts/Base").exists())
        copy = self.root / rows[0]["kept"]
        kept = json.loads((copy / "start-over.json").read_text(encoding="utf-8"))
        self.assertEqual((kept["itemId"], kept["catalogueEntry"]["uploadedVersion"]), (BASE_ID, "0.3.0"))
        self.assertEqual((copy / "files/mods/Base/About/PublishedFileId.txt").read_text(), BASE_ID)
        self.assertTrue((copy / "receipts/20261205-0.3.0-create/receipt.json").is_file())
        self.assertIn("Released", (self.root / "mods/Base/CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertEqual(self.catalogue_now()["Content"]["itemId"], NEW_ID)     # a live item is never touched
        self.commit()
        found = batch.plan(self.load(), ["Base"], checks=batch.Checks(installed=False))
        row = next(r for r in found["mods"] if r["mod"] == "Base")
        self.assertEqual((row["operation"], row["sendAs"]), ("create", "private"))

    def test_start_over_needs_a_fresh_client_reading_of_this_item(self):
        self.on_steam()
        self.ask(FakeQuery({BASE_ID: 9, NEW_ID: 1}))
        later = Clock(datetime(2026, 12, 7, 9, 0, 0) + timedelta(hours=25))
        self.assertIn("over 24 hours ago", presence.start_over(self.project, ["Base"], now=later)[0]["why"])
        self.assertIn("not gone", presence.start_over(self.project, ["Content"], now=Clock())[0]["why"])
        self.assertEqual(presence.start_over(self.project, all_gone=True, apply=True, now=later), [])
        self.project.mods["Base"]["itemId"] = "3900000009"
        self.assertIn("was not asked about item 3900000009", presence.start_over(self.project, ["Base"], now=Clock())[0]["why"])

    def test_the_commands(self):
        self.on_steam()
        out = io.StringIO()
        code = cli.main(["on-steam", "--root", str(self.root), "--cache", str(self.cache), "--json"], out=out,
                        post=public_answer({BASE_ID: 9, NEW_ID: 1}))
        answer = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(answer["data"]["items"]["Base"]["state"], "hidden")
        self.assertEqual(answer["report"]["title"], "On Steam: public pages")
        out = io.StringIO()
        cli.main(["start-over", "--root", str(self.root), "--cache", str(self.cache), "--all-gone", "--apply", "--json"],
                 out=out)
        self.assertEqual(json.loads(out.getvalue())["data"]["rows"], [])
        out = io.StringIO()
        self.assertEqual(cli.main(["start-over", "--root", str(self.root), "--cache", str(self.cache), "--apply"], out=out), 1)
        self.assertIn("Name the mods", out.getvalue())


class ForgettingTheNumber(unittest.TestCase):
    def forget(self, spec, text):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            mod = Path(folder) / "mods/Thing"
            mod.mkdir(parents=True)
            (mod / "id.txt").write_text(text, encoding="utf-8")

            class Project:
                root = Path(folder)

                def path(self, key, name=None):
                    return mod

                def rel(self, path):
                    return Path(path).relative_to(folder).as_posix()
            adapter = DataAdapter({"appId": "1", "idFile": {"file": "id.txt", **spec}})
            changed = adapter.item_forgotten(Project(), "Thing")
            after = (mod / "id.txt").read_text(encoding="utf-8") if (mod / "id.txt").exists() else None
            return changed, after, adapter.recorded_id(Project(), "Thing")

    def test_each_format(self):
        changed, after, recorded = self.forget({"format": "text"}, BASE_ID)
        self.assertEqual((changed, after, recorded), ({"mods/Thing/id.txt": BASE_ID.encode()}, None, None))
        _, after, recorded = self.forget({"format": "keyvalue", "key": "id"}, f"title=Thing\nid={BASE_ID}\n")
        self.assertEqual((after, recorded), ("title=Thing\n", None))
        _, after, recorded = self.forget({"format": "xmltag", "key": "id"}, f"<mod>\n  <id>{BASE_ID}</id>\n</mod>\n")
        self.assertEqual((after, recorded), ("<mod>\n  <id></id>\n</mod>\n", None))
        self.assertEqual(self.forget({"format": "text"}, "")[0], {})


if __name__ == "__main__":
    unittest.main()
