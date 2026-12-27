"""workshop-cards text: the words of each grid and facts picture, and the points of a section or shot card, written as text
under it on the mod's Workshop page (1.252.0; points 1.339.0).

Words drawn into a picture cannot be searched, translated or read aloud, so the page carries each grid's and facts card's words a
second time, as text, just under its picture: its text twin. Before this they were typed by hand beside the card list, and drifted
whenever one changed without the other. Now the card list is the one place they are written, and this makes the page's text from
it (the owner's word of 14 Dec 2026: the next slice of the Pictures tab, "the text under each picture").

A twin, made from the card alone:

    [h3]<headline>[/h3]
    [list]
    [*][b]<label>:[/b] <line>.          a grid tile (a line with no full stop at its end gains one)
    [*][b]<figure>[/b] <label>.         a facts figure (a counted one shows the count as it is now)
    [/list]

A section or shot card may carry `points` (1.339.0), so a page can give every feature a painted picture with a few bullets
under it, all from the card list: its twin is its headline and one bullet a point. A point is words alone (detail), or a `label`
and a `line` (a bold lead, which a welcome kit reads as a feature). Points are not drawn, so changing them leaves the picture as
it is:

    [h3]<headline>[/h3]
    [list]
    [*]<words>.                         a point of words alone
    [*][b]<label>:[/b] <line>.          a point with a label
    [/list]

The page is the list's `page` (default `page.bbcode`, beside the list). A card's twin is the first [h3] to [/list] after the
line that shows its picture; free lines between the picture and the [h3] (a caption) are the author's and are kept. **An [h3]
after a blank line is the card's twin only when it is the card's own headline** (1.340.1): any other is a section the author wrote
by hand, and is left alone, so a card with no text yet never takes the author's section for its own. A header
card, and a section or shot card with no points, has no twin: the words under those are prose, written by hand.

The twins' bullets are also what a welcome kit reads as a mod's setup features (`welcome/features.py`), with each bold lead its
label, so a lead longer than `longestLead` (default 48 characters, the RimWorld setup card's: phobos-rimworld's
tests/test_workshop_features.py) is reported, and refused when written. Game-free.
"""
from __future__ import annotations

from pathlib import Path

from . import workshop_cards as cards_module
from .files import atomic_write

TWINNED = ("grid", "facts")  # The layouts whose words are always written again as text on the page.
PAGE = "page.bbcode"
LONGEST_LEAD = 48  # Characters a bold lead may run to: the RimWorld setup card's (phobos-rimworld, 14 Dec 2026).
ENDS = (".", "!", "?", "…")


def _sentence(text):
    text = " ".join(str(text).split())
    return text if not text or text.endswith(ENDS) else text + "."


def twinned(card):
    """Whether the card has a text twin: every grid and facts card, and a section or shot card with points (1.339.0)."""
    return card["layout"] in TWINNED or (card["layout"] in cards_module.POINTED and bool(card.get("points")))


def leads(card, root=None):
    """Each bold lead the card's twin would carry, as the setup card shows it (a grid label; a facts figure; a point's label)."""
    if card["layout"] == "grid":
        return [" ".join(str(tile.get("label", "")).split()) for tile in card["tiles"]]
    if card["layout"] == "facts":
        return [cards_module.figure_of(root, fact) for fact in card["facts"]]
    if twinned(card):
        return [" ".join(str(point["label"]).split()) for point in card["points"] if isinstance(point, dict)]
    return []


def twin(card, root=None):
    """The card's text twin as the page's lines, or None for a card with no twin."""
    if not twinned(card):
        return None
    lines = [f"[h3]{' '.join(str(card['headline']).split())}[/h3]", "[list]"]
    if card["layout"] in cards_module.POINTED:
        for point in card["points"]:
            if isinstance(point, dict):
                label = " ".join(str(point["label"]).split())
                lines.append(f"[*][b]{label}:[/b] {_sentence(point['line'])}")
            else:
                lines.append(f"[*]{_sentence(point)}")
    elif card["layout"] == "grid":
        for tile in card["tiles"]:
            label = " ".join(str(tile.get("label", "")).split())
            line = _sentence(tile.get("line", ""))
            lines.append(f"[*][b]{label}:[/b] {line}".rstrip())
    else:
        for fact in card["facts"]:
            lines.append(f"[*][b]{cards_module.figure_of(root, fact)}[/b] {_sentence(fact['label'])}".rstrip())
    lines.append("[/list]")
    return lines


def page_path(cards):
    """The page a list's twins are written on: its `page`, relative to the list's folder (default page.bbcode beside it)."""
    named = cards.spec.get("page", PAGE)
    if not isinstance(named, str) or not named:
        raise cards_module.CardError("a card list's `page` is the file name of its Workshop page")
    page = (cards.listing.parent / named).resolve()
    try:
        page.relative_to(cards.root)
    except ValueError:
        raise cards_module.CardError(f"{named} is not inside the repository") from None
    return page


def picture_name(card):
    return card["name"] + (".png" if card["layout"] in cards_module.SHARP else ".jpg")


def _shows(line, folder, name):
    return "[img]" in line and line.rstrip().endswith(f"{folder}/{name}[/img]")


def find(lines, folder, card):
    """Where the card's picture and twin are on the page: (picture line, twin start, twin end) as indexes, twin end exclusive;
    None for each that is not there. The twin is looked for between the picture and the next picture or [h2]/[h1] heading. Past
    a blank line, only an [h3] of the card's own headline is its twin (1.340.1): another is the author's own section."""
    name = picture_name(card)
    shown = next((i for i, line in enumerate(lines) if _shows(line, folder, name)), None)
    if shown is None:
        return None, None, None
    own = f"[h3]{' '.join(str(card.get('headline', '')).split())}[/h3]"
    gap = False
    for at in range(shown + 1, len(lines)):
        stripped = lines[at].strip()
        if not stripped:
            gap = True
            continue
        if "[img]" in stripped or stripped.startswith(("[h2]", "[h1]")):
            break
        if stripped.startswith("[h3]"):
            if gap and stripped != own:
                break  # A section the author wrote by hand, after a blank line: never this card's text.
            for end in range(at + 1, len(lines)):
                if lines[end].strip() == "[/list]":
                    return shown, at, end + 1
                if lines[end].strip().startswith(("[h3]", "[h2]", "[h1]")) or "[img]" in lines[end]:
                    break
            return shown, at, at + 1
    return shown, None, None


def longest_lead(cards):
    value = cards.spec.get("longestLead", LONGEST_LEAD)
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise cards_module.CardError("a card list's `longestLead` is a whole number of characters")
    return value


def read(cards):
    """Every twinned card's twin against the page: a dict by card name of {wanted, onPage, state, longLeads}; state is
    `same`, `differs`, `missing` (the picture is shown, with no twin after it), `no-picture` (the page does not show the
    picture) or `no-page`."""
    page = page_path(cards)
    lines = page.read_text(encoding="utf-8").splitlines() if page.is_file() else None
    folder = cards.spec.get("folder", "images")
    limit = longest_lead(cards)
    found = {}
    for card in cards.spec["cards"]:
        wanted = twin(card, cards.root)
        if wanted is None:
            continue
        long_leads = [lead for lead in leads(card, cards.root) if len(lead) > limit]
        if lines is None:
            found[card["name"]] = {"wanted": wanted, "onPage": None, "state": "no-page", "longLeads": long_leads}
            continue
        shown, start, end = find(lines, folder, card)
        if shown is None:
            state, on_page = "no-picture", None
        elif start is None:
            state, on_page = "missing", None
        else:
            on_page = [line.rstrip() for line in lines[start:end]]
            state = "same" if on_page == wanted else "differs"
        found[card["name"]] = {"wanted": wanted, "onPage": on_page, "state": state, "longLeads": long_leads}
    return found


def write(root, listing, only=None):
    """Write the twins of a list's cards (only those named, or every twinned card) onto its page, in place: a twin that
    differs is replaced, a missing one goes straight after its picture and any caption under it. A card whose picture the page
    does not show is left for its author to place, and reported. Refuses, writing nothing, when a named card has no twin or a
    lead is too long. Returns {page, written, unchanged, notShown, changed}."""
    cards = cards_module.Cards(root, listing)
    by_name = {card["name"]: card for card in cards.spec["cards"]}
    unknown = [name for name in (only or []) if name not in by_name]
    if unknown:
        raise cards_module.CardError(f"no card in {cards.name} is named {', '.join(unknown)}")
    untwinned = [name for name in (only or []) if not twinned(by_name[name])]
    if untwinned:
        raise cards_module.CardError(f"{', '.join(untwinned)} has no text twin: only grid and facts cards, and section and shot "
                                     "cards with points, do")
    page = page_path(cards)
    if not page.is_file():
        raise cards_module.CardError(f"{page.relative_to(cards.root).as_posix()} is not there to write on")
    limit = longest_lead(cards)
    chosen = [card for card in cards.spec["cards"] if twinned(card) and (not only or card["name"] in only)]
    too_long = [f"{card['name']}: {lead!r}" for card in chosen for lead in leads(card, cards.root) if len(lead) > limit]
    if too_long:
        raise cards_module.CardError(f"a bold lead is longer than {limit} characters ({'; '.join(too_long)}), so it would wrap on "
                                     "the setup card: shorten it in the card list first")
    raw = page.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()
    folder = cards.spec.get("folder", "images")
    written, unchanged, not_shown = [], [], []
    for card in chosen:
        wanted = twin(card, cards.root)
        shown, start, end = find(lines, folder, card)
        if shown is None:
            not_shown.append(card["name"])
            continue
        if start is None:
            at = shown + 1
            while at < len(lines) and lines[at].strip() and not lines[at].strip().startswith("["):
                at += 1  # A caption under the picture stays above its twin.
            lines[at:at] = wanted
            written.append(card["name"])
        elif [line.rstrip() for line in lines[start:end]] == wanted:
            unchanged.append(card["name"])
        else:
            lines[start:end] = wanted
            written.append(card["name"])
    text = newline.join(lines) + (newline if raw.endswith(("\n", "\r")) else "")
    changed = text != raw
    if changed:
        atomic_write(page, text.encode("utf-8"))
    return {"page": page.relative_to(cards.root).as_posix(), "written": written, "unchanged": unchanged, "notShown": not_shown,
            "changed": changed}
