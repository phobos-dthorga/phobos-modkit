"""Hand-written galleries and images; stand-ins only, never the owner's Steam account."""
import ctypes
import io
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest import mock
import zlib

import support  # noqa: F401
from phobos_modkit.steam import client
from phobos_modkit.steam.publish import cli, gallery, gallery_images, senders, stage, upload
from phobos_modkit.steam.publish.project import PublishError
import test_steam_publish as base
from test_steam_publish_client import FakeUgc

BASE_ID = base.BASE_ID


def png():
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


class GallerySteam(FakeUgc):
    def __init__(self, previews=(), **kwargs):
        super().__init__(**kwargs)
        self.images = list(previews)
        self.queries, self.releases = [], []
        self.query_answer = client.RESULT_OK
        self.failed_query = False

    def bind_gallery(self):
        self.calls.append("gallery-bind")

    def query_details(self, ugc, items):
        self.queries.append(items)
        return 123

    def return_previews(self, ugc, handle):
        self.calls.append("return-previews")
        return not self.failed_query

    def send_query(self, ugc, handle):
        return 504

    def query_result(self, ugc, handle, index):
        return int(self.queries[-1][0]), self.query_answer

    def previews(self, ugc, handle):
        return self.images

    def release_query(self, ugc, handle):
        self.releases.append(handle)

    def remove_preview(self, ugc, handle, index):
        self.calls.append(("remove", index))
        return "remove" not in self.refuse

    def add_preview(self, ugc, handle, path):
        self.calls.append(("add", Path(path).name))
        return "add" not in self.refuse


class Galleries(unittest.TestCase):
    setUp, tearDown, write, commit, load = (base.Publishing.setUp, base.Publishing.tearDown, base.Publishing.write,
                                           base.Publishing.commit, base.Publishing.load)

    def picture(self, name="new.png"):
        path = self.root.parent / name
        path.write_bytes(png())
        return str(path)

    def base(self, types=(0, 0, 0)):
        self.project.mods["Base"]["itemId"] = BASE_ID
        images = [{"index": i, "url": f"https://example.invalid/{i}.png", "filename": f"{i}.png", "type": kind}
                  for i, kind in enumerate(types)]
        gallery.write(self.project, "Base", {"schema": 1, "itemId": BASE_ID, "base": images, "wanted": None})
        return images

    def make_plan(self, entries):
        return gallery.plan(self.project, "Base", entries, fetch=lambda url: png())

    def test_reorder_prepares_retained_tail_and_removes_in_descending_order(self):
        images = self.base()
        state = self.make_plan([{"index": 0}, {"index": 2}, {"index": 1}])
        self.assertEqual(gallery.prefix(state), 1)
        self.assertNotIn("prepared", state["wanted"][0])
        self.assertTrue(all(Path(e["prepared"]).is_file() for e in state["wanted"][1:]))
        fake = GallerySteam(images)
        with client.Session(fake, 294100, {}) as steam:
            gallery.check(steam, state, BASE_ID)
            gallery.apply(steam, 77, state)
        self.assertEqual([c for c in fake.calls if isinstance(c, tuple) and c[0] == "remove"], [("remove", 2), ("remove", 1)])
        self.assertEqual(len([c for c in fake.calls if isinstance(c, tuple) and c[0] == "add"]), 2)
        self.assertEqual(fake.releases, [123])

    def test_append_and_remove_all_and_no_change(self):
        self.base()
        same = self.make_plan([{"index": i} for i in range(3)])
        self.assertFalse(gallery.changes(same))
        append = self.make_plan([*({"index": i} for i in range(3)), {"source": self.picture()}])
        self.assertEqual(gallery.prefix(append), 3)
        self.assertTrue(gallery.changes(append))
        empty = self.make_plan([])
        self.assertTrue(gallery.changes(empty))
        fake = GallerySteam()
        with client.Session(fake, 294100, {}) as steam:
            gallery.apply(steam, 77, empty)
        self.assertEqual(fake.calls, [("remove", 2), ("remove", 1), ("remove", 0)])

    def test_invalid_entries_and_nonimage_reorder_preserve_previous_plan(self):
        self.base((0, 1, 0))
        before = gallery.read(self.project, "Base")
        for entries in ([{"index": 99}], [{"index": 0}, {"index": 0}], [{"index": True}], [{}],
                        [{"index": 2}, {"index": 1}], {"source": "x"}):
            with self.subTest(entries), self.assertRaises(PublishError):
                self.make_plan(entries)
            self.assertEqual(gallery.read(self.project, "Base"), before)

    def test_stale_gallery_and_query_failure_never_start_update_and_release_query(self):
        images = self.base()
        self.make_plan([])
        for fake in (GallerySteam(images[:1]), GallerySteam(images)):
            if len(fake.images) == 3:
                fake.failed_query = True
            with self.subTest(fake), self.assertRaises((PublishError, client.SteamError)):
                gallery.send(self.project, "Base", library=lambda path: fake, environ={})
            self.assertEqual(fake.releases, [123])
            self.assertFalse(any(isinstance(c, tuple) and c[0] in ("start", "submit") for c in fake.calls))

    def test_send_only_has_receipt_and_never_sets_content_or_version(self):
        images = self.base()
        self.make_plan([{"index": 1}])
        fake = GallerySteam(images)
        result = gallery.send(self.project, "Base", library=lambda path: fake, environ={}, say=lambda text: None)
        self.assertTrue(result["ok"])
        self.assertEqual(fake.sets, {})
        self.assertNotIn("uploadedVersion", self.project.mods["Base"])
        self.assertIsNone(gallery.read(self.project, "Base")["wanted"])
        receipt = json.loads(Path(result["receipt"]).read_text())
        self.assertEqual(receipt["operation"], "gallery")
        self.assertEqual(receipt["plan"]["wanted"][0]["index"], 1)

    def test_failure_keeps_plan_and_refused_mutation_never_submits(self):
        images = self.base()
        state = self.make_plan([])
        for fake in (GallerySteam(images, submit=2), GallerySteam(images, refuse=["remove"])):
            if "remove" in fake.refuse:
                with self.assertRaises(PublishError):
                    gallery.send(self.project, "Base", library=lambda path: fake, environ={})
                self.assertFalse(any(isinstance(c, tuple) and c[0] == "submit" for c in fake.calls))
            else:
                self.assertFalse(gallery.send(self.project, "Base", library=lambda path: fake, environ={})["ok"])
            self.assertEqual(gallery.read(self.project, "Base"), state)

    def test_steamcmd_and_changed_prepared_file_are_refused(self):
        self.base()
        state = self.make_plan([{"source": self.picture()}])
        with self.assertRaisesRegex(PublishError, "SteamCMD cannot"):
            gallery.pending(self.project, "Base", "steamcmd")
        Path(state["wanted"][0]["prepared"]).write_bytes(png() + b"changed")
        with self.assertRaisesRegex(PublishError, "changed"):
            gallery.pending(self.project, "Base")

    def test_what_if_does_not_connect_or_consume_plan_or_make_receipt(self):
        self.base()
        state = self.make_plan([])
        with mock.patch.object(gallery, "connect", side_effect=AssertionError("must not connect")):
            result = gallery.send(self.project, "Base", what_if=True)
        self.assertTrue(result["whatIf"])
        self.assertEqual(gallery.read(self.project, "Base"), state)
        self.assertFalse((gallery.folder(self.project, "Base") / "receipts").exists())

    def test_changed_plan_fingerprint_is_refused_before_connecting(self):
        self.base()
        self.make_plan([])
        with mock.patch.object(gallery, "connect", side_effect=AssertionError("must not connect")):
            with self.assertRaisesRegex(PublishError, "plan changed"):
                gallery.send(self.project, "Base", expect="older-plan")

    def test_refresh_keeps_viewable_copies_without_changing_remote_identity(self):
        images = self.base()
        fake = GallerySteam([dict(row) for row in images])
        state = gallery.refresh(self.project, "Base", library=lambda path: fake, environ={}, fetch=lambda url: png())
        self.assertTrue(Path(state["base"][0]["picture"]).is_file())
        state = self.make_plan([])
        with client.Session(GallerySteam(images), 294100, {}) as steam:
            gallery.check(steam, state, BASE_ID)

    def test_item_changed_requires_discard(self):
        self.base()
        self.make_plan([])
        self.project.mods["Base"]["itemId"] = "1234"
        with self.assertRaisesRegex(PublishError, "item number changed"):
            gallery.pending(self.project, "Base")
        self.assertEqual(gallery.discard(self.project, "Base")["itemId"], "1234")

    def test_new_item_gallery_rides_with_create(self):
        state = self.make_plan([{"source": self.picture()}])
        stage.prepare(self.project, "Base")
        fake = GallerySteam()
        sender = senders.SteamClient(library=lambda path: fake, environ={})
        receipt = upload.upload(self.project, upload.Request("Base", "create", via="steam"),
                                say=lambda text: None, sender=sender, now=self.clock, environ={})
        saved = upload.read_receipt(receipt)
        self.assertTrue(saved["senderOk"])
        self.assertEqual(saved["gallery"], {**state, "itemId": self.project.mods["Base"]["itemId"]})
        self.assertIsNone(gallery.read(self.project, "Base")["wanted"])
        self.assertEqual(len([c for c in fake.calls if isinstance(c, tuple) and c[0] == "submit"]), 1)

    def test_cli_plan_show_and_manifest_never_offer_gallery_to_ai(self):
        out = io.StringIO()
        code = cli.main(["gallery", "plan", "Base", "--stdin", "--root", str(self.root),
                         "--cache", str(self.cache), "--json"], stdin=io.StringIO(json.dumps([{"source": self.picture()}])), out=out)
        self.assertEqual(code, 0, out.getvalue())
        self.assertTrue(json.loads(out.getvalue())["data"]["hasChanges"])
        self.assertEqual(cli.MANIFEST["reports"]["gallery"]["effect"], "owner-press")

    def test_failed_first_upload_keeps_plan_bound_to_the_created_item(self):
        self.make_plan([{"source": self.picture()}])
        stage.prepare(self.project, "Base")
        fake = GallerySteam(submit=2)
        sender = senders.SteamClient(library=lambda path: fake, environ={})
        upload.upload(self.project, upload.Request("Base", "create", via="steam"), say=lambda text: None,
                      sender=sender, now=self.clock, environ={})
        self.assertEqual(gallery.pending(self.project, "Base")["itemId"], self.project.mods["Base"]["itemId"])


class Preparing(unittest.TestCase):
    def test_original_unchanged_and_source_may_be_removed_after_preparing(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "original.png"
            source.write_bytes(png())
            entry = gallery_images.prepare(source, Path(tmp) / "copies")
            self.assertEqual(source.read_bytes(), png())
            self.assertNotEqual(entry["prepared"], str(source))
            self.assertFalse(entry["converted"])
            source.unlink()
            gallery_images.verify(entry)

    def test_exact_limit_converts_and_records_before_after_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, program = Path(tmp) / "large.png", Path(tmp) / "ffmpeg"
            source.write_bytes(png().ljust(gallery_images.MAX_BYTES, b"x"))
            program.touch()
            calls = []

            def run(args, **kwargs):
                calls.append(args)
                Path(args[-1]).write_bytes(b"\xff\xd8\xffsmall-jpeg-stand-in")
                return subprocess.CompletedProcess(args, 0)

            entry = gallery_images.prepare(source, Path(tmp) / "copies", ffmpeg=program, run=run)
            self.assertTrue(entry["converted"])
            self.assertEqual(entry["sourceBytes"], gallery_images.MAX_BYTES)
            self.assertLess(entry["bytes"], gallery_images.MAX_BYTES)
            self.assertIn("-nostdin", calls[0])
            self.assertEqual(source.stat().st_size, gallery_images.MAX_BYTES)


class Bindings(unittest.TestCase):
    def test_gallery_signatures_match_valves_flat_header(self):
        lib = object.__new__(client.Library)
        signatures = {}
        lib.bind_query = lambda: None
        lib._bind = lambda name, restype, args: signatures.update({name: (restype, args)})
        lib.bind_gallery()
        name = "SteamAPI_ISteamUGC_"
        self.assertEqual(signatures[name + "GetQueryUGCNumAdditionalPreviews"][0], ctypes.c_uint32)
        self.assertEqual(signatures[name + "GetQueryUGCAdditionalPreview"][1],
                         [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint32, ctypes.c_uint32,
                          ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
                          ctypes.POINTER(ctypes.c_int32)])
        self.assertEqual(signatures[name + "AddItemPreviewFile"][1][-1], ctypes.c_int32)
