"""The pictures in doc-tables' `catalogue`: their size on the page, and small parts cut out of large see-through pictures (1.346.0).

A game's picture may be a small part drawn on a canvas as large as the machine it sits on (an antenna on a mast), so at a catalogue's
size it would be a speck. Such a picture is cut to what is drawn in it, never redrawn or resized, and kept in a folder the config
names. Each cut carries its source's SHA-256 in the PNG's own text, so whether it is current is known without decoding either
picture, on any machine; only making one needs Pillow.

Core: no game is named here.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct

SIGNATURE = b"\x89PNG\r\n\x1a\n"
SOURCE = "Source-SHA256"    # the PNG text key a cut carries
MARGIN = 2                  # clear pixels left round what is drawn
TALL = 2                    # a picture may be this many times as tall as the column is wide


class CutError(ValueError):
    """A picture that cannot be cut, with the reason in words."""


def size(path):
    """(width, height) from a PNG's header, or None for a file that is not one."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(24)
    except OSError:
        return None
    return struct.unpack(">II", head[16:24]) if len(head) == 24 and head.startswith(SIGNATURE) else None


def shown_at(picture_size, width):
    """The one attribute that fits a picture in `width` by twice that: its height for a tall one (a mast), else its width."""
    if picture_size and picture_size[1] > TALL * picture_size[0]:
        return f'height="{TALL * width}"'
    return f'width="{width}"'


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _kept_digest(path):
    """The source's SHA-256 a cut carries, or None."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    at, key = len(SIGNATURE), SOURCE.encode("latin-1") + b"\0"
    while data.startswith(SIGNATURE) and at + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        if kind == b"tEXt" and body.startswith(key):
            return body[len(key):].decode("latin-1")
        at += 12 + length
    return None


def current(source, cut):
    return _kept_digest(cut) == _digest(source)


def _cut(source):
    try:
        from PIL import Image
    except ImportError:
        raise CutError("cutting a picture needs Pillow (pip install Pillow)") from None
    with Image.open(source) as opened:
        picture = opened.convert("RGBA")
    box = picture.getchannel("A").getbbox()
    if box is None:
        raise CutError("nothing is drawn in it")
    return picture.crop((max(0, box[0] - MARGIN), max(0, box[1] - MARGIN),
                         min(picture.width, box[2] + MARGIN), min(picture.height, box[3] + MARGIN)))


def cut_size(source, cut):
    """The size of the cut as it is, or as it would be made now."""
    return size(cut) if current(source, cut) else _cut(source).size


def write_cut(source, cut):
    from PIL.PngImagePlugin import PngInfo
    picture, text = _cut(source), PngInfo()
    text.add_text(SOURCE, _digest(source))
    Path(cut).parent.mkdir(parents=True, exist_ok=True)
    picture.save(cut, "PNG", optimize=True, pnginfo=text)
