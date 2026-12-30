"""What a block-compressed picture holds, level by level, whether it is a file that exists or one only planned (1.361.0).

A block-compressed picture (a .dds file, and the same picture in graphics memory) is stored in blocks of four by four pixels, and
usually with its zoom levels: the picture, then the same at half the size, and half again, down to one pixel. Moved here from
RimWorld's texture tools, so `picture-budget` can reckon a picture nobody has drawn yet with the sums that read real ones.
"""
from __future__ import annotations

from dataclasses import dataclass

BLOCK_PIXELS = 4


@dataclass(frozen=True)
class DdsLayout:
    width: int
    height: int
    mips: int
    block_bytes: int
    header_bytes: int = 0        # only a file has one; nothing planned, and nothing in graphics memory, does

    def level_bytes(self, level):
        width, height = max(1, self.width >> level), max(1, self.height >> level)
        return -(-width // BLOCK_PIXELS) * -(-height // BLOCK_PIXELS) * self.block_bytes

    def data_bytes(self, levels=None):
        return sum(self.level_bytes(level) for level in range(self.mips if levels is None else levels))


def full_chain(width, height):
    """How many levels a whole chain has, the picture itself and every halving down to one pixel: 13 for 4,096 pixels."""
    return max(width, height).bit_length()


def plain_bytes(width, height, levels, pixel_bytes):
    """What the same levels hold as plain pixels, with no block compression."""
    return sum(max(1, width >> level) * max(1, height >> level) * pixel_bytes for level in range(levels))


def levels_in_step(side, levels, multiple_of, from_pixels):
    """How many levels come before the first whose side is from_pixels or more and no multiple of multiple_of; all of them when none
    is. 0 when the full-size picture itself is out of step."""
    for level in range(levels):
        there = max(1, side >> level)
        if there >= from_pixels and there % multiple_of:
            return level
    return levels
