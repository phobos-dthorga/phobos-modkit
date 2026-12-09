"""Sizes in words a person reads, and columns of them a program can sort (1.225.0, for save sizes).

A table column sorts as numbers only when every cell has the same unit (`report._NUMBER`), so `column` writes a whole column in
the unit its largest value needs: 0.3 MB beside 120.0 MB, never 300 KB beside 120 MB.
"""
from __future__ import annotations

UNITS = (("GB", 1e9), ("MB", 1e6), ("KB", 1e3))


def unit_for(largest):
    """The unit a value this large reads best in: GB, MB or KB (never bytes, which tables cannot sort as a unit)."""
    for unit, scale in UNITS:
        if abs(largest) >= scale:
            return unit
    return "KB"


def in_unit(value, unit):
    """"12.3 MB": value bytes in the unit named, one decimal place."""
    return f"{value / dict(UNITS)[unit]:,.1f} {unit}"


def size(value):
    """One size in its own best unit: "367.4 MB", "1.2 KB"."""
    return in_unit(value, unit_for(value))


def column(values, middle=False):
    """Sizes for one table column, all in the unit the largest needs, or with `middle` the unit the middle value needs (for a
    column of small sizes with a few large ones, such as the size of one thing); None stays an empty cell."""
    filled = sorted(v for v in values if v is not None)
    unit = unit_for((filled[len(filled) // 2] if middle else filled[-1]) if filled else 0)
    return ["" if v is None else in_unit(v, unit) for v in values]


def share(part, whole):
    """"12.3%": part as a share of whole, or an empty cell when the whole is unknown."""
    return f"{100 * part / whole:.1f}%" if whole else ""
