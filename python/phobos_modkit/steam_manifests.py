"""Which files a Workshop item ships, from Steam's own manifest of it (1.209.0). Game-free.

Found on the owner's PC, 7 Dec 2026: two Workshop mods (Adaptive Ideology Storage and Warehouse Storage) ship their own encoded
textures (.dds). The kit shortened their mip chains for Waylith, Steam later put its own copies back, the texture check called them
unpacked again, and D'thorga Companion encoded them again: 40 of 63 encodes since 20 Nov. A file the item ships is Steam's: a tool
that changes it is undone by Steam, so it is better left alone.

Steam records each installed item's manifest in `steamapps/workshop/appworkshop_<app id>.acf` (`WorkshopItemsInstalled`, its
`manifest`), and keeps the manifest itself as `depotcache/<app id>_<manifest>.manifest` in Steam's own folder. That file is a run of
sections (a 4-byte magic, a 4-byte length, the section); the payload section (magic 0x71F617D0) is a protocol buffer whose field 1
is repeated, one per file, each with the file's path as its own field 1. Workshop items' paths are stored plain (seen in both
manifests above; a depot whose names are encrypted gives nothing readable, and is then treated as unknown).

Reads local files only; nothing is sent.
"""
from __future__ import annotations

from pathlib import Path
import struct

from .game_files import _read_vdf, steam_root

PAYLOAD_MAGIC = 0x71F617D0
MAX_MANIFEST_BYTES = 64 * 1024 * 1024


def _varint(data, at):
    value, shift = 0, 0
    while at < len(data):
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, at
        shift += 7
    raise ValueError("a varint runs past the end")


def _fields(data):
    """(field number, wire type, value) for each field of a protocol buffer message: bytes for length-delimited ones."""
    at = 0
    while at < len(data):
        key, at = _varint(data, at)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, at = _varint(data, at)
        elif wire == 1:
            value, at = data[at:at + 8], at + 8
        elif wire == 2:
            length, at = _varint(data, at)
            value, at = data[at:at + length], at + length
        elif wire == 5:
            value, at = data[at:at + 4], at + 4
        else:
            raise ValueError(f"wire type {wire} is not read")
        yield number, wire, value


def manifest_paths(data):
    """The file paths a Steam depot manifest lists, as given ("Textures\\Barrel\\Barrel_D_east.dds"); [] for one it cannot read."""
    at, found = 0, []
    try:
        while at + 8 <= len(data):
            magic, length = struct.unpack_from("<II", data, at)
            section = data[at + 8:at + 8 + length]
            at += 8 + length
            if magic != PAYLOAD_MAGIC:
                continue
            for number, wire, mapping in _fields(section):
                if number != 1 or wire != 2:
                    continue
                for inner, inner_wire, value in _fields(mapping):
                    if inner == 1 and inner_wire == 2:
                        found.append(value.decode("utf-8", errors="replace"))
                        break
    except (ValueError, struct.error):
        return []
    return found


def item_manifest(item_folder, environ=None):
    """The manifest file of a Workshop item installed at item_folder (steamapps/workshop/content/<app id>/<item id>), or None."""
    item_folder = Path(item_folder)
    try:
        app, item, workshop = item_folder.parent.name, item_folder.name, item_folder.parents[2]
    except IndexError:
        return None
    record = _read_vdf(workshop / f"appworkshop_{app}.acf").get("AppWorkshop", {})
    installed = record.get("WorkshopItemsInstalled") if isinstance(record, dict) else None
    entry = installed.get(item) if isinstance(installed, dict) else None
    manifest = entry.get("manifest") if isinstance(entry, dict) else None
    if not manifest:
        return None
    for root in (workshop.parent.parent, steam_root(environ)):       # the library's own folder, then Steam's
        path = Path(root) / "depotcache" / f"{app}_{manifest}.manifest"
        if path.is_file():
            return path
    return None


def shipped_files(item_folder, environ=None):
    """The files a Workshop item ships, as lowercased paths relative to its folder with forward slashes; None when Steam's manifest
    of it cannot be found or read, so a caller treats nothing as shipped."""
    path = item_manifest(item_folder, environ)
    if path is None:
        return None
    try:
        if path.stat().st_size > MAX_MANIFEST_BYTES:
            return None
        paths = manifest_paths(path.read_bytes())
    except OSError:
        return None
    return frozenset(p.replace("\\", "/").lower() for p in paths) if paths else None
