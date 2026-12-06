"""PNG pictures read with the standard library alone (1.197.0, for game-runs' screens): their size and pixels, and how far two differ.

Reads 8-bit greyscale, grey with alpha, RGB and RGBA pictures, not interlaced: what a game engine's PNG writer makes (Unity's
EncodeToPNG among them). Anything else is refused with the reason, never misread. Pure Python, so a large picture takes a second or
two. Since 1.202.0, when Pillow and numpy are both installed (the owner has them, 6 Dec 2026), files_differ uses them instead, by
the same measure; this reader stays for a machine without them.
"""
from __future__ import annotations

from pathlib import Path
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}       # colour type: channels


class PngError(ValueError):
    """A file this reader refuses, with the reason in words."""


class Picture:
    """A picture's width, height and channels, and its rows of bytes, unfiltered."""

    def __init__(self, width, height, channels, rows):
        self.width, self.height, self.channels, self.rows = width, height, channels, rows

    def rgb(self, x, y):
        """The pixel at (x, y) as (r, g, b): grey is spread over all three, and alpha is left out."""
        row, c = self.rows[y], self.channels
        if c >= 3:
            return row[x * c], row[x * c + 1], row[x * c + 2]
        grey = row[x * c]
        return grey, grey, grey


def read(path):
    """The picture in `path`. Raises PngError for a file that is not a PNG this reader can read."""
    data = Path(path).read_bytes()
    if not data.startswith(SIGNATURE):
        raise PngError(f"{Path(path).name} is not a PNG file")
    at, header, packed = len(SIGNATURE), None, bytearray()
    while at + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        at += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            packed += body
        elif kind == b"IEND":
            break
    if header is None:
        raise PngError(f"{Path(path).name} has no header")
    width, height, depth, colour, _compression, _filter, interlace = header
    if depth != 8 or colour not in CHANNELS or interlace:
        raise PngError(f"{Path(path).name} is {depth}-bit, colour type {colour}{', interlaced' if interlace else ''}: "
                       "only 8-bit grey, RGB and RGBA pictures that are not interlaced are read")
    channels = CHANNELS[colour]
    raw = zlib.decompress(bytes(packed))
    stride = width * channels
    if len(raw) < height * (stride + 1):
        raise PngError(f"{Path(path).name} holds fewer pixels than its size says")
    rows, previous = [], bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        kind, row = raw[start], bytearray(raw[start + 1:start + 1 + stride])
        _unfilter(kind, row, previous, channels)
        rows.append(row)
        previous = row
    return Picture(width, height, channels, rows)


def _unfilter(kind, row, previous, step):
    """Undoes one row's filter in place (PNG's five: none, sub, up, average, Paeth)."""
    n = len(row)
    if kind == 0:
        return
    if kind == 1:
        for i in range(step, n):
            row[i] = (row[i] + row[i - step]) & 0xFF
    elif kind == 2:
        for i in range(n):
            row[i] = (row[i] + previous[i]) & 0xFF
    elif kind == 3:
        for i in range(n):
            left = row[i - step] if i >= step else 0
            row[i] = (row[i] + ((left + previous[i]) >> 1)) & 0xFF
    elif kind == 4:
        for i in range(n):
            a = row[i - step] if i >= step else 0
            b = previous[i]
            c = previous[i - step] if i >= step else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 0xFF
    else:
        raise PngError(f"a row has filter {kind}, which PNG does not have")


def difference(first, second, threshold=24):
    """The share of pixels (0 to 1) that differ by more than `threshold` in any colour; 1.0 when the sizes differ. Small differences,
    such as font smoothing, stay under the threshold."""
    if (first.width, first.height) != (second.width, second.height):
        return 1.0
    if first.width == 0 or first.height == 0:
        return 0.0
    changed = 0
    for y in range(first.height):
        a_row, b_row = first.rows[y], second.rows[y]
        if a_row == b_row and first.channels == second.channels:
            continue
        for x in range(first.width):
            a, b = first.rgb(x, y), second.rgb(x, y)
            if abs(a[0] - b[0]) > threshold or abs(a[1] - b[1]) > threshold or abs(a[2] - b[2]) > threshold:
                changed += 1
    return changed / (first.width * first.height)


def fast():
    """Whether Pillow and numpy are both there, so files_differ takes the fast way (1.202.0, the owner installed both)."""
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        return False
    return True


def _fast_difference(first, second, threshold):
    """files_differ's measure, read by Pillow and counted by numpy: the same rule (alpha left out, grey spread over all three
    colours), many times faster on a full screen."""
    import numpy
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(first) as a, Image.open(second) as b:
            if a.size != b.size:
                return 1.0
            if a.size[0] == 0 or a.size[1] == 0:
                return 0.0
            x = numpy.asarray(a.convert("RGB"), dtype=numpy.int16)
            y = numpy.asarray(b.convert("RGB"), dtype=numpy.int16)
    except (UnidentifiedImageError, OSError) as problem:
        raise PngError(f"{Path(first).name} or {Path(second).name} can't be read: {problem}") from problem
    return float((numpy.abs(x - y) > threshold).any(axis=2).mean())


def shapes():
    """Whether scikit-image is there beside Pillow and numpy, so `likeness` can measure (1.207.0, the owner installed it, 7 Dec 2026)."""
    if not fast():
        return False
    try:
        from skimage.metrics import structural_similarity  # noqa: F401
    except ImportError:
        return False
    return True


SHRINK = 4      # likeness compares copies this many times smaller on each side


def likeness(first, second):
    """How alike two pictures' shapes and edges are, by SSIM (structural similarity, scikit-image's), on grey copies `SHRINK` times
    smaller: 1.0 for the same picture, lower as layout, lines and text change. Measured on a 1280x720 screen of text (7 Dec 2026):
    smoothing and a brighter picture stay at 0.996 or above, a blinking caret or one changed number at 0.9998 or above; five reworded
    lines 0.967, a panel gone 0.955, everything shifted by one pixel 0.944. At full size SSIM gave smoothing (0.953) less than reworded
    lines (0.961), so the copies are shrunk. None when scikit-image, Pillow or numpy is missing, the sizes differ, or a picture is
    smaller than SSIM's 7-pixel window."""
    if not shapes():
        return None
    if Path(first).read_bytes() == Path(second).read_bytes():
        return 1.0
    import numpy
    from PIL import Image, UnidentifiedImageError
    from skimage.metrics import structural_similarity
    try:
        with Image.open(first) as a, Image.open(second) as b:
            if a.size != b.size or min(a.size) < 7:
                return None
            shrink = SHRINK if min(a.size) >= 7 * SHRINK else 1
            size = (a.size[0] // shrink, a.size[1] // shrink)
            x = numpy.asarray(a.convert("L").resize(size, Image.BOX), dtype=numpy.float32)
            y = numpy.asarray(b.convert("L").resize(size, Image.BOX), dtype=numpy.float32)
    except (UnidentifiedImageError, OSError) as problem:
        raise PngError(f"{Path(first).name} or {Path(second).name} can't be read: {problem}") from problem
    return float(structural_similarity(x, y, data_range=255.0))


def files_differ(first, second, threshold=24, quick=None):
    """The share of pixels that differ between two PNG files: 0.0 at once when their bytes are the same. With Pillow and numpy
    there (`quick` None asks fast()), they read and count; without, this module's own reader does, the same measure, only slower."""
    if Path(first).read_bytes() == Path(second).read_bytes():
        return 0.0
    if fast() if quick is None else quick:
        return _fast_difference(first, second, threshold)
    return difference(read(first), read(second), threshold)
