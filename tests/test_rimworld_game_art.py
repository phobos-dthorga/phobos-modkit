"""The game's pictures: putting Waylith's split textures back together, and finding a picture where the game would.
The splitting here is the test's own, written from the layout game_art's docstring describes, so a join that drifted
from that layout fails."""
from pathlib import Path
import random
import shutil
import struct
import tempfile
import unittest
import zipfile

import support  # noqa: F401  (puts the kit on the path)
from phobos_modkit.games.rimworld import game_art

MASK = (1 << 64) - 1


def kind_of(low, high):
    if low & 0xFF == 0:
        return 8
    lowest = (low & -low).bit_length() - 1
    if lowest == 6 and low >> 49 == 0x7FFF:
        return 9
    if lowest == 5 and (low >> 6) & 3 == 0 and (low >> 50) & 0xFF == 0xFF and high >> 33 == 0:
        return 10
    return lowest


def colour_differences(low, shift):
    f = [(low >> (shift + 7 * i)) & 0x7F for i in range(6)]
    return [(f[0] - f[2]) & 0x7F, (f[1] - f[3]) & 0x7F, f[2], (f[3] - f[2]) & 0x7F, (f[4] - f[2]) & 0x7F,
            (f[5] - f[3]) & 0x7F]


def spread(word):
    return ((word & 1) | ((word & 0xFFFFFFFE) << 1)) & 0xFFFFFFFF


def records(kind, low, high):
    if kind == 6:
        e = colour_differences(low, 7) + [(low >> 49) & 0x7F, (low >> 56) & 0x7F, low >> 63]
        return bytes(e), high.to_bytes(8, "little")
    if kind == 9:
        return bytes(colour_differences(low, 7)), high.to_bytes(8, "little")
    if kind == 5:
        e = [(low >> 6) & 3] + colour_differences(low, 8) + [(low >> 50) & 0xFF, ((low >> 58) | (high << 6)) & 0xFF]
        x = spread((high >> 2) & 0x7FFFFFFF).to_bytes(4, "little") + spread(high >> 33).to_bytes(4, "little")
        return bytes(e), x
    if kind == 10:
        e = colour_differences(low, 8) + [((low >> 58) | (high << 6)) & 0xFF]
        return bytes(e), spread((high >> 2) & 0x7FFFFFFF).to_bytes(4, "little")
    return low.to_bytes(8, "little"), high.to_bytes(8, "little")


def split_bc7(blocks):
    """Blocks laid out as Waylith lays them out: kinds, then endpoints by kind, then indices by kind."""
    pairs = [struct.unpack_from("<QQ", blocks, i) for i in range(0, len(blocks), 16)]
    kinds = [kind_of(low, high) for low, high in pairs]
    endpoints = {k: b"" for k in range(11)}
    indices = {k: b"" for k in range(11)}
    for kind, (low, high) in zip(kinds, pairs):
        e, x = records(kind, low, high)
        endpoints[kind] += e
        indices[kind] += x
    order = game_art.KIND_ORDER
    return bytes(kinds) + b"".join(endpoints[k] for k in order) + b"".join(indices[k] for k in order)


def random_block(rng, kind):
    low, high = rng.getrandbits(64), rng.getrandbits(64)
    if kind == 8:
        return low & ~0xFF & MASK, high
    if kind == 9:
        low = (low & ~0x7F) | 0x40
        return low | (0x7FFF << 49), high
    if kind == 10:
        low = (low & ~0xFF) | 0x20
        low = (low & ~(0xFF << 50)) | (0xFF << 50)
        return low & MASK, high & ((1 << 33) - 1)
    mode = kind
    low = (low >> (mode + 1) << (mode + 1)) | (1 << mode)
    if mode == 6 and low >> 49 == 0x7FFF:
        low &= ~(1 << 50)
    if mode == 5 and (low >> 6) & 3 == 0 and (low >> 50) & 0xFF == 0xFF:
        low |= 1 << 6
    return low & MASK, high


def dds(width, height, mips, dxgi, body):
    header = bytearray(game_art.HEADER)
    header[0:4] = b"DDS "
    struct.pack_into("<I", header, 4, 124)
    struct.pack_into("<II", header, 12, height, width)
    struct.pack_into("<I", header, 28, mips)
    header[84:88] = b"DX10"
    struct.pack_into("<I", header, 128, dxgi)
    return bytes(header) + body


class Join(unittest.TestCase):
    def test_every_kind_of_bc7_block_comes_back_as_it_was(self):
        rng = random.Random(7)
        blocks = b"".join(struct.pack("<QQ", *random_block(rng, kind)) for _ in range(30) for kind in range(11))
        self.assertEqual(sorted({kind_of(*struct.unpack_from("<QQ", blocks, i)) for i in range(0, len(blocks), 16)}),
                         list(range(11)))
        # 330 blocks: a 4 x 4 picture of 1 block is too small, so describe them as one row 1,320 pixels wide.
        split = dds(1320, 4, 1, 98, split_bc7(blocks))
        self.assertEqual(game_art.join(split), dds(1320, 4, 1, 98, blocks))

    def test_a_whole_mip_chain_is_counted(self):
        rng = random.Random(3)
        count = 4 + 1 + 1          # 8 x 8, then 4 x 4, then 2 x 2 (still one block)
        blocks = b"".join(struct.pack("<QQ", *random_block(rng, rng.randrange(11))) for _ in range(count))
        self.assertEqual(game_art.join(dds(8, 8, 3, 98, split_bc7(blocks))), dds(8, 8, 3, 98, blocks))

    def test_bc1_streams_interleave_again(self):
        blocks = bytes(range(32))       # four 8-byte blocks
        split = blocks[0:4] + blocks[8:12] + blocks[16:20] + blocks[24:28] + blocks[4:8] + blocks[12:16] \
            + blocks[20:24] + blocks[28:32]
        self.assertEqual(game_art.join(dds(8, 8, 1, 71, split)), dds(8, 8, 1, 71, blocks))

    def test_what_does_not_add_up_is_refused(self):
        with self.assertRaises(game_art.ArtError):
            game_art.join(dds(4, 4, 1, 98, b"\x00" * 5))
        with self.assertRaises(game_art.ArtError):
            game_art.join(dds(4, 4, 1, 80, b"\x00" * 8))
        with self.assertRaises(game_art.ArtError):
            game_art.join(b"not a texture")


class Find(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        game = self.root / "RimWorld"
        (game / "Data" / "Core").mkdir(parents=True)
        (game / "Data" / "Odyssey").mkdir(parents=True)
        rng = random.Random(1)
        blocks = b"".join(struct.pack("<QQ", *random_block(rng, rng.randrange(11))) for _ in range(16))
        self.original = dds(16, 16, 1, 98, blocks)
        with zipfile.ZipFile(game / "Assets.zip", "w") as packed:
            packed.writestr("Resources/Textures/World/Biomes/Desert.psd.dds.split", dds(16, 16, 1, 98, split_bc7(blocks)))
            packed.writestr("Resources/Textures/World/Hills/SmallHills.psd.dds.split", b"broken")
        with zipfile.ZipFile(game / "Data" / "Odyssey" / "Assets.zip", "w") as packed:
            packed.writestr("Textures/World/Biomes/Grasslands.psd.dds", self.original)
        mod = self.root / "SomeMod"
        (mod / "1.7" / "Textures" / "World" / "Biomes").mkdir(parents=True)
        (mod / "1.7" / "Textures" / "World" / "Biomes" / "Grasslands.png").write_bytes(b"png")
        self.mods = [("ludeon.rimworld", str(game / "Data" / "Core"), "(root)"),
                     ("ludeon.rimworld.odyssey", str(game / "Data" / "Odyssey"), "(root)"),
                     ("someone.somemod", str(mod), "(root), 1.7")]
        self.art = game_art.GameArt(game, self.mods, self.root / "cache")

    def test_a_split_base_game_texture_is_unpacked_whole_into_the_cache(self):
        found = self.art.find("World/Biomes/Desert")
        self.assertTrue(str(found).startswith(str(self.root / "cache")))
        self.assertEqual(found.read_bytes(), self.original)
        self.assertEqual(self.art.find("world/biomes/desert"), found)     # the game finds paths in any case

    def test_a_later_mod_wins_as_it_does_in_the_game(self):
        self.assertEqual(self.art.find("World/Biomes/Grasslands").name, "Grasslands.png")
        alone = game_art.GameArt(self.root / "RimWorld", self.mods[:2], self.root / "cache")
        self.assertEqual(alone.find("World/Biomes/Grasslands").read_bytes(), self.original)

    def test_nothing_is_found_for_a_missing_or_unreadable_picture(self):
        self.assertIsNone(self.art.find("World/Biomes/Nowhere"))
        self.assertIsNone(self.art.find("World/Hills/SmallHills"))
        self.assertIsNone(self.art.find(""))


if __name__ == "__main__":
    unittest.main()
