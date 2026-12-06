"""Which files a Workshop item ships, from Steam's manifest (1.209.0), and the texture tools leaving those alone."""
from pathlib import Path
import struct
import tempfile
import time
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import steam_manifests
from phobos_modkit.games.rimworld import textures
from test_rimworld_textures import dds, write


def varint(value):
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


def field(number, payload):
    return varint(number << 3 | 2) + varint(len(payload)) + payload


def manifest(paths):
    """A depot manifest as Steam writes one: a payload section listing each file (path, then its size as a varint field)."""
    body = b"".join(field(1, field(1, p.encode()) + varint(2 << 3) + varint(1234)) for p in paths)
    metadata = struct.pack("<II", 0x1F4812BE, 3) + b"abc"     # another section, skipped
    return struct.pack("<II", steam_manifests.PAYLOAD_MAGIC, len(body)) + body + metadata


def workshop_item(tmp, paths, item="3301337278", app="294100", manifest_id="2176080605233246375"):
    steamapps = Path(tmp) / "Steam" / "steamapps"
    folder = steamapps / "workshop" / "content" / app / item
    folder.mkdir(parents=True)
    (steamapps / "workshop" / f"appworkshop_{app}.acf").write_text(
        f'"AppWorkshop"\n{{\n\t"WorkshopItemsInstalled"\n\t{{\n\t\t"{item}"\n\t\t{{\n\t\t\t"manifest"\t\t"{manifest_id}"\n\t\t}}\n\t}}\n}}\n',
        encoding="utf-8")
    depot = Path(tmp) / "Steam" / "depotcache"
    depot.mkdir()
    (depot / f"{app}_{manifest_id}.manifest").write_bytes(manifest(paths))
    return folder


class ManifestTests(unittest.TestCase):
    def test_the_paths_are_read_from_the_payload(self):
        self.assertEqual(steam_manifests.manifest_paths(manifest(["Textures\\A.dds", "About\\About.xml"])),
                         ["Textures\\A.dds", "About\\About.xml"])

    def test_a_file_it_cannot_read_gives_nothing(self):
        self.assertEqual(steam_manifests.manifest_paths(b"not a manifest at all"), [])
        self.assertEqual(steam_manifests.manifest_paths(struct.pack("<II", steam_manifests.PAYLOAD_MAGIC, 4) + b"\x0f\xff\xff\xff"), [])

    def test_an_item_is_found_through_steams_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = workshop_item(tmp, ["Textures\\Barrel\\Barrel_D_east.dds", "About\\About.xml"])
            self.assertEqual(steam_manifests.shipped_files(folder), frozenset({"textures/barrel/barrel_d_east.dds", "about/about.xml"}))

    def test_a_local_folder_or_an_unrecorded_item_ships_nothing_known(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(steam_manifests.shipped_files(Path(tmp) / "Mods" / "Ours"))


class ShippedTexturesTests(unittest.TestCase):
    def test_a_shipped_texture_waylith_unpacks_is_never_counted_or_shortened(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("Shipped", "Ours"):
                write(Path(tmp) / "Textures" / f"{name}.png", time.time() - 600)
                dds(Path(tmp) / "Textures" / f"{name}.dds", 8, 1408)
            shipped = frozenset({"textures/shipped.dds", "textures/shipped.png"})
            found = textures.check_folder(tmp, headers=textures.HeaderCache(), shipped=shipped)
            self.assertEqual((found.unpacked, found.shipped), (["Textures/Ours.dds"], ["Textures/Shipped.dds"]))
            before = (Path(tmp) / "Textures" / "Shipped.dds").read_bytes()
            self.assertEqual(textures.trim_folder(tmp, shipped=shipped).trimmed, ["Textures/Ours.dds"])
            self.assertEqual((Path(tmp) / "Textures" / "Shipped.dds").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
