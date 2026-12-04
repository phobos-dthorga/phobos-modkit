"""Facts a plugin's report gives beside its answer, for a page of the Companion to draw in its own way (1.172.0): notes for Home, and
places and lines for the Atlas. The Companion is the authority (phobos-companion, `src-tauri/core/src/plugin_facts.rs`), and
`fixtures/plugins/facts.json` holds both to the same verdicts.
"""
from __future__ import annotations

import math

from ..report import CHART_ROLES
from .form import ATLAS, HOME, MAX_NAME, WORD, Refused, _list, _only, line

MAX_NOTES, MAX_PLACES, MAX_LINES, MAX_POINTS = 3, 2000, 200, 500
MAX_TILE = 2 ** 31 - 1


def check(surface, data):
    """The facts for the page a report joins, or None for a report that joins none. Raises Refused with the first thing wrong."""
    if surface not in (HOME, ATLAS):
        return None
    facts = (data or {}).get(surface)
    if facts is None:
        raise Refused(f"its report is for {surface}, and its answer has no data.{surface}")
    (check_home if surface == HOME else check_atlas)(facts)
    return facts


def check_home(notes):
    """Up to three notes; none at all is an answer too, and takes the last ones away."""
    for note in _list(notes, "data.home", MAX_NOTES):
        _only(note, {"title", "text", "attention", "page"}, "a note for Home")
        if not line(note.get("title"), MAX_NAME):
            raise Refused(f"a note for Home needs a title of one plain line, up to {MAX_NAME} characters")
        if note.get("text") is not None and not line(note["text"]):
            raise Refused("the text of a note for Home is not one plain line")
        if not isinstance(note.get("attention", False), bool):
            raise Refused("attention in a note for Home is true or left out")
        # A page of the plugin's own, which the note then opens (1.176.0).
        if note.get("page") is not None and not (isinstance(note["page"], str) and WORD.fullmatch(note["page"])):
            raise Refused("page in a note for Home is the name of one of the plugin's own pages")


def check_atlas(facts):
    _only(facts, {"places", "lines"}, "data.atlas")
    for place in _list(facts.get("places", []), "data.atlas.places", MAX_PLACES):
        _only(place, {"title", "kind", "detail", "role", "at"}, "a place for the Atlas")
        _check_named(place, "place")
        if place.get("detail") is not None and not line(place["detail"]):
            raise Refused("the detail of a place for the Atlas is not one plain line")
        _check_at(place.get("at"))
    for drawn in _list(facts.get("lines", []), "data.atlas.lines", MAX_LINES):
        _only(drawn, {"title", "kind", "role", "through"}, "a line for the Atlas")
        _check_named(drawn, "line")
        through = _list(drawn.get("through"), "the points of a line for the Atlas", MAX_POINTS)
        if len(through) < 2:
            raise Refused("a line for the Atlas goes through two points or more")
        for at in through:
            _check_at(at)


def _check_named(thing, what):
    if not line(thing.get("title"), MAX_NAME) or (thing.get("kind") is not None and not line(thing["kind"], MAX_NAME)):
        raise Refused(f"a {what} for the Atlas needs a title, and a kind if it has one, of one plain line each")
    if thing.get("role", "neutral") not in CHART_ROLES:
        raise Refused(f"the role of a {what} for the Atlas is one of {', '.join(CHART_ROLES)}")


def _check_at(at):
    """A tile by its number, as the game's save has it, or [longitude, latitude] in degrees."""
    if isinstance(at, int) and not isinstance(at, bool) and 0 <= at <= MAX_TILE:
        return
    if isinstance(at, list) and len(at) == 2 and all(_degrees(*pair) for pair in zip(at, (180, 90))):
        return
    raise Refused(f"{at!r} is no place on the Atlas: a tile's number, or [longitude, latitude] in degrees")


def _degrees(value, most):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and abs(value) <= most
