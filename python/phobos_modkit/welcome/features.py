"""A Workshop page's "What it does" list as a setup card's features (1.244.0; docs/welcome-kit.md).

The section runs from its [h2] heading to the next [h2] or [h1]. Each [*] bullet in it is a feature: its bold lead (a trailing
colon dropped) is the label, the rest its text; a bullet with no bold lead is detail, not a feature, and is left out (1.247.2).
So is one whose bold lead is a bare number, a counter for the page alone ("9 working machines"; 1.380.0).
An [h3] heading names the group the
bullets after it belong to. Pictures, links' addresses and other tags are left out; a link keeps its words. Game-free.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

WHAT_IT_DOES = "What it does"
TAG = re.compile(r"\[/?(?:b|i|u|url(?:=[^\]]*)?|h3|list|img)\]")
IMAGE = re.compile(r"\[img\][^\[]*\[/img\]")
LEAD = re.compile(r"^\[b\](.+?)\[/b\]\s*(.*)$")
COUNTER = re.compile(r"^[\d.,+%\s]+$")


@dataclass(frozen=True)
class Feature:
    group: str
    label: str
    text: str

    def as_data(self):
        return {"group": self.group, "label": self.label, "text": self.text}


def _plain(text):
    return re.sub(r"\s+", " ", TAG.sub("", IMAGE.sub("", text))).strip()


def section_lines(page, heading=WHAT_IT_DOES):
    """The page's lines between [h2]heading[/h2] and the next [h2] or [h1]; None when it has no such heading."""
    lines, inside = [], False
    for line in page.splitlines():
        stripped = line.strip()
        if stripped.startswith(("[h2]", "[h1]")):
            if inside:
                break
            inside = stripped == f"[h2]{heading}[/h2]"
            continue
        if inside:
            lines.append(stripped)
    return lines if inside or lines else None


def features(page, heading=WHAT_IT_DOES):
    """Every feature in the page's section, in order; None when the page has no such section."""
    lines = section_lines(page, heading)
    if lines is None:
        return None
    found, group = [], ""
    for line in lines:
        if line.startswith("[h3]"):
            group = _plain(line)
        elif line.startswith("[*]"):
            text = line[3:].strip()
            match = LEAD.match(text)
            if not match:
                continue
            label, rest = _plain(match[1]).rstrip(":").strip(), match[2]
            if label and not COUNTER.match(label):
                found.append(Feature(group, label, _plain(rest)))
    return found
