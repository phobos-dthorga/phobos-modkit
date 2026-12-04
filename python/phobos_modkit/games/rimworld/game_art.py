"""The game's own pictures, found by the path the game names them by (World/Biomes/TemperateForest), for a program on
the same PC to draw. It reads the person's own install and keeps what it unpacks in the kit's cache; nothing is ever
committed or shipped (phobos-rimworld's rule on game files).

Where RimWorld 1.7 keeps its pictures, as the owner's install showed them (30 Nov 2026):

- A mod's own pictures are loose files under Textures in any of its load folders (png, jpg or dds).
- On Waylith, the engine the owner's game runs on, the base game's and each DLC's are packed in an Assets.zip (Zstandard
  inside): the base game's beside RimWorld.exe under Resources/Textures/, each DLC's in its own Data folder under
  Textures/. Each picture is named by its path, its source's extension and .dds, often with .split after it.
- A .split texture is a DDS whose BC7 blocks are stored reordered so they pack smaller: first one byte per block saying
  which of eleven kinds it is, then every block's endpoint bytes grouped by kind, then every block's index bytes grouped
  by kind (the order 9, 6, 10, 5, 1, 3, 4, 0, 2, 7, 8 for both). Kinds 0 to 7 are the BC7 mode (the lowest set bit of the
  first byte) and keep their first eight bytes as endpoints and last eight as indices; kind 8 is a block whose first
  byte is zero, kept whole the same way. Kind 9 is mode 6 with its alpha endpoints at full; kind 10 is mode 5 with no
  rotation, full alpha and blank alpha indices; for both, and for modes 5 and 6 themselves, the six seven-bit colour
  fields are kept as differences from the third and fourth fields, and the index bits of modes 5 and 10 are
  spread to sit on byte edges. A BC1 texture is split into two streams: every block's first four bytes, then every
  block's last four. This module puts them back, so the result is an ordinary DDS any reader can draw.

Unity installs keep the base game's pictures inside Unity's own files, which this module does not read: there, only
mods' pictures are found, and the rest are reported as not found.
"""
from __future__ import annotations

from hashlib import sha1
from pathlib import Path
import struct
import zipfile

from ... import file_lock

CACHE_FOLDER = "game-art"
HEADER = 148                       # a DDS header with the DX10 extension, as Waylith writes them
DXGI_BC1 = (71, 72)
DXGI_BC7 = (98, 99)
LOOSE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".dds")
PACKED_SUFFIXES = (".dds.split", "-premul.dds.split", ".dds", "-premul.dds")

# BC7 kinds in a split stream: endpoint and index bytes per block, and the order the kinds are laid out in.
ENDPOINT_BYTES = (8, 8, 8, 8, 8, 9, 9, 8, 8, 6, 7)
INDEX_BYTES = (8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 4)
KIND_ORDER = (9, 6, 10, 5, 1, 3, 4, 0, 2, 7, 8)


class ArtError(ValueError):
    pass


# ---- Putting a split texture back together ----

def _colour_fields(endpoints, shift):
    """The six seven-bit colour fields of a mode 5 or 6 block, from their stored differences, placed at `shift`."""
    first = endpoints[2]                                # the third field, kept as it is
    second = (endpoints[3] + first) & 0x7F               # the fourth, kept as its difference from the third
    fields = ((endpoints[0] + first) & 0x7F, (endpoints[1] + second) & 0x7F, first, second,
              (endpoints[4] + first) & 0x7F, (endpoints[5] + second) & 0x7F)
    value = 0
    for i, field in enumerate(fields):
        value |= field << (shift + 7 * i)
    return value


def _unspread(word):
    """Index bits stored one place apart after the first, back together."""
    return (word & 1) | ((word >> 1) & 0x7FFFFFFE)


def _join_bc7(split, blocks):
    """The BC7 blocks of a split stream, or None when the stream does not add up."""
    if len(split) < blocks:
        return None
    kinds = split[:blocks]
    counts = [0] * 11
    for kind in kinds:
        if kind >= 11:
            return None
        counts[kind] += 1
    endpoint_at, index_at, at = [0] * 11, [0] * 11, blocks
    for kind in KIND_ORDER:
        endpoint_at[kind] = at
        at += counts[kind] * ENDPOINT_BYTES[kind]
    for kind in KIND_ORDER:
        index_at[kind] = at
        at += counts[kind] * INDEX_BYTES[kind]
    if at != len(split):
        return None
    out = bytearray(blocks * 16)
    mask = (1 << 64) - 1
    for block, kind in enumerate(kinds):
        e = split[endpoint_at[kind]:endpoint_at[kind] + ENDPOINT_BYTES[kind]]
        x = split[index_at[kind]:index_at[kind] + INDEX_BYTES[kind]]
        endpoint_at[kind] += ENDPOINT_BYTES[kind]
        index_at[kind] += INDEX_BYTES[kind]
        if kind == 6:
            low = 0x40 | _colour_fields(e, 7) | (e[6] << 49) | (e[7] << 56) | (e[8] << 63)
            high = int.from_bytes(x, "little")
        elif kind == 9:
            low = 0x40 | _colour_fields(e, 7) | 0xFFFE000000000000
            high = int.from_bytes(x, "little")
        elif kind == 5:
            low = 0x20 | (e[0] << 6) | _colour_fields(e[1:], 8) | (e[7] << 50) | (e[8] << 58)
            high = (e[8] >> 6) | (_unspread(int.from_bytes(x[:4], "little")) << 2) \
                | (_unspread(int.from_bytes(x[4:], "little")) << 33)
        elif kind == 10:
            low = 0x20 | _colour_fields(e, 8) | 0x3FC000000000000 | (e[6] << 58)
            high = (e[6] >> 6) | (_unspread(int.from_bytes(x, "little")) << 2)
        else:
            low = int.from_bytes(e, "little")
            high = int.from_bytes(x, "little")
        struct.pack_into("<QQ", out, block * 16, low & mask, high & mask)
    return bytes(out)


def _block_count(width, height, mips, block_bytes):
    count, w, h = 0, width, height
    for _ in range(max(1, mips)):
        count += max(1, (w + 3) // 4) * max(1, (h + 3) // 4)
        w, h = max(1, w // 2), max(1, h // 2)
    return count


def join(split):
    """An ordinary DDS from a Waylith .split one: the same header, the blocks back in order. Raises ArtError for a kind
    it cannot put back."""
    if len(split) < HEADER or split[:4] != b"DDS " or split[84:88] != b"DX10":
        raise ArtError("not a DDS with the DX10 header")
    height, width = struct.unpack_from("<II", split, 12)
    mips = struct.unpack_from("<I", split, 28)[0]
    dxgi = struct.unpack_from("<I", split, 128)[0]
    body = split[HEADER:]
    if dxgi in DXGI_BC7:
        blocks = _join_bc7(body, _block_count(width, height, mips, 16))
        if blocks is None:
            raise ArtError("the BC7 streams do not add up")
    elif dxgi in DXGI_BC1:
        half = len(body) // 2
        blocks = b"".join(body[i * 4:i * 4 + 4] + body[half + i * 4:half + i * 4 + 4] for i in range(half // 4))
    else:
        raise ArtError(f"DXGI format {dxgi} is not one this reader puts back")
    return split[:HEADER] + blocks


# ---- Finding pictures ----

class GameArt:
    """Where each of the game's pictures is, searched as the game searches: the last-loaded mod first, then the DLCs and
    the base game. `mods` is the Def index's mod table in load order: (package ID, folder, load folders)."""

    def __init__(self, game, mods, cache):
        self.game = Path(game) if game else None
        self.cache = Path(cache)
        self.sources = []          # (kind, place, prefix): loose folder, or packed zip with its prefix
        for package, folder, load_folders in reversed(list(mods)):
            if not folder:
                continue
            folder = Path(folder)
            packed = folder / "Assets.zip"
            if packed.is_file():
                self.sources.append(("packed", packed, "Textures/"))
            if (package or "").lower() == "ludeon.rimworld" and self.game is not None:
                core = self.game / "Assets.zip"
                if core.is_file():
                    self.sources.append(("packed", core, "Resources/Textures/"))
            for name in [n.strip() for n in (load_folders or "(root)").split(",") if n.strip()]:
                base = folder if name == "(root)" else folder / name
                textures = base / "Textures"
                if textures.is_dir():
                    self.sources.append(("loose", textures, ""))
        self._zips = {}
        self._entries = {}

    def _entries_of(self, packed, prefix):
        if packed not in self._entries:
            try:
                archive = zipfile.ZipFile(packed)
            except (OSError, zipfile.BadZipFile):
                archive = None
            self._zips[packed] = archive
            entries = {}
            if archive is not None:
                for name in archive.namelist():
                    if not name.startswith(prefix):
                        continue
                    for suffix in PACKED_SUFFIXES:
                        if name.endswith(suffix):
                            stem = name[len(prefix):-len(suffix)]
                            stem = stem.rsplit(".", 1)[0] if "." in stem.rsplit("/", 1)[-1] else stem
                            entries.setdefault(stem.lower(), name)
                            break
            self._entries[packed] = entries
        return self._entries[packed]

    def find(self, path):
        """The file that draws a game path: a mod's own file, or one unpacked into the cache. None when none is found or
        it cannot be read."""
        if not path:
            return None
        for kind, place, prefix in self.sources:
            if kind == "loose":
                for extension in LOOSE_EXTENSIONS:
                    candidate = place / (path + extension)
                    if candidate.is_file():
                        return candidate
                continue
            name = self._entries_of(place, prefix).get(path.lower())
            if name is not None:
                return self._unpack(place, name)
        return None

    def _unpack(self, packed, name):
        stat = packed.stat()
        key = sha1(f"{packed}|{stat.st_size}|{stat.st_mtime_ns}|{name}".encode("utf-8")).hexdigest()[:16]
        target = self.cache / key[:2] / (key + ".dds")
        if target.is_file():
            return target
        try:
            data = self._zips[packed].read(name)
            if name.endswith(".split"):
                data = join(data)
        except (OSError, KeyError, ArtError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = file_lock.own_name(target, ".part")
        partial.write_bytes(data)
        file_lock.patiently(lambda: partial.replace(target))
        return target


def mods_from_index(written):
    """(package ID, folder, load folders) of every mod in the Def index, in load order."""
    try:
        return written.execute("SELECT package_id, folder, load_folders FROM mod ORDER BY position").fetchall()
    except Exception:
        return []
