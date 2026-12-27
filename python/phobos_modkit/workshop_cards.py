"""workshop-cards: a mod's Workshop page pictures drawn from a card list, with the words laid on by script, never generated (1.241.0).

    workshop-cards draw --root REPO --list workshop/Mod/cards.json             draw every card into the list's own folder
    workshop-cards draw --root REPO --list LIST --out DIR                      draw them somewhere else, to look first
    workshop-cards check --root REPO [--list LIST ...]                         which pictures no longer match their card lists (1.242.0)
    workshop-cards text --root REPO --list LIST                                each card's words as text on its page (1.252.0)
    workshop-cards write-text --root REPO --list LIST [--card NAME ...]        write them under their pictures (1.252.0)
    workshop-cards gaps --root REPO --list LIST                                the tiles with no picture, and their night requests (1.253.0)
    workshop-cards request --root REPO --list LIST --stdin                     write a night request for some of them (1.253.0)
    workshop-cards fill --root REPO --list LIST                                name each arrived pick as its tile's icon (1.253.0)

Moved from phobos-rimworld's scripts/art/workshop_cards.py (the owner's cards of 14 Dec 2026: the full Pictures tab in D'thorga
Companion, the drawer in the kit first, Pillow allowed kit-wide). The owner's choice of 30 Nov 2026 for Workshop pages: pictures
first, text behind, hosted from the public repository. A card list names each picture's layout, its source and its words, so the
whole set is drawn again in seconds and a page's pictures need never go stale. The layouts:

- header: a wide scene with the house crest, "D'thorga", the mod's name and a line, on a dark band at the left;
- section: a wide scene with a headline and a line at the bottom left;
- shot: a screenshot, cropped to a box, with a headline on a dark band above it;
- grid: many features in one picture (the owner's request of 8 Dec 2026, "dense information"): a headline, then tiles of a
  picture, a label and a short line each, `columns` across (default 3);
- facts: big figures with a label under each, `columns` across (default 4).

A grid tile's picture is an `icon` (one file) or a `paint`: layers drawn one over another, each tinted through its mask (red takes
the first colour, green the second, as RimWorld's masks do), then parts placed by their centre and size as fractions of the
picture. A game whose masks work another way needs a mask kind added here.

Words drawn into a picture cannot be searched or translated, so a page also carries each grid's and facts card's words as text,
and a section or shot card's `points` (1.339.0) as the bullets under its picture.
Paintings are written as JPEG and everything with lettering or icons as PNG. Every picture gets a record beside it naming its
sources by SHA-256. Paths in a card list are the repository's own (relative to --root).

A card list (cards.json):

    {"folder": "images", "crest": "docs/crest.png", "made": "Drawn from the mod's own textures.",
     "cards": [
       {"name": "header", "layout": "header", "source": "art/scene.png", "title": "Weather", "line": "Forecasts for the colony"},
       {"name": "on-the-air", "layout": "grid", "headline": "On the air", "columns": 3,
        "tiles": [{"label": "Hand-helds", "line": "VHF and UHF on the move", "icon": "Textures/Handheld.png"},
                  {"label": "Truck", "paint": {"colours": [[180, 40, 30], [230, 230, 230]],
                                               "layers": [{"picture": "Truck_south.png", "mask": "Truck_southm.png"}],
                                               "components": [{"path": "Mast.png", "centre": [0.5, 0.2], "size": [0.3, 0.5]}]}}]},
       {"name": "facts", "layout": "facts", "headline": "In numbers", "facts": [{"figure": "200", "label": "features"}]}]}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date as calendar
from pathlib import Path

try:  # Only drawing needs Pillow (1.246.1): without it the kit still loads, lists its commands and checks pictures.
    from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError
except ImportError:
    Image = ImageDraw = ImageFont = None

    class UnidentifiedImageError(Exception):
        """Stands in for Pillow's, so the names stay defined where Pillow is absent."""

PILLOW_MISSING = "drawing needs Pillow, which this Python does not have (python -m pip install Pillow)"

from .files import atomic_write
from .manifest import READS, WRITES
from .paths import cache_root
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3

WIDTH = 1270  # Twice the width Steam draws a description's picture at (about 635), so it stays sharp on dense screens.
HEADER_HEIGHT = 430
SECTION_HEIGHT = 400
TILE_HEIGHT = 250
FACT_HEIGHT = 170
TOP = 96
ICON_SIDE = 128
BAND = (10, 12, 14)

# The house style: phobos-rimworld's make_preview.py colours and fonts, the same on every game's pages (agent default).
HOUSE = "D'thorga"
INK = (238, 236, 230, 255)
ACCENT = (214, 170, 92, 255)  # Brass, the house colour.
SUB_INK = (186, 196, 204, 255)
OUTLINE = (10, 12, 14, 255)   # A thin dark edge on every letter, so the words read on a light picture too.
OUTLINE_WIDTH = 2
BOLD = ("arialbd.ttf", "DejaVuSans-Bold.ttf")
PLAIN = ("arial.ttf", "DejaVuSans.ttf")

LAYOUTS = ("header", "section", "shot", "grid", "facts")
SHARP = ("shot", "grid", "facts")  # Lettering and icons stay sharp as PNG; paintings are JPEG.
POINTED = ("section", "shot")  # The layouts that may carry `points`: bullets for the page's text, never drawn (1.339.0).
NEEDS = {"header": ("source", "title"), "section": ("source", "headline"), "shot": ("source",),
         "grid": ("headline", "tiles"), "facts": ("headline", "facts")}


class CardError(ValueError):
    """A card list this command refuses, with the reason in words."""


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


CARD_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}")  # A card's name is its picture's file name (1.250.0).
PICTURE_SUFFIXES = (".png", ".jpg", ".jpeg")
MAX_OFFERED = 5000  # The most pictures `pictures` lists for a tile: far beyond any one mod's textures.


def list_text(spec) -> str:
    """A card list as its file holds it: two-space JSON, words as they are, one newline at the end."""
    return json.dumps(spec, indent=2, ensure_ascii=False) + "\n"


def save(root, listing, spec):
    """Write a card list after reading it whole against the repository (1.250.0): every card, field and source as `draw` needs it,
    and each source a picture inside the repository. Raises CardError, writing nothing, when the list is not sound."""
    if not isinstance(spec, dict):
        raise CardError("a card list is a JSON object with a list of cards")
    cards = Cards(root, listing, spec=spec)
    if cards.listing.suffix != ".json":
        raise CardError(f"{listing} is not a .json file")
    for card in spec["cards"]:
        for source in cards.sources(card):
            if Path(source).suffix.lower() not in PICTURE_SUFFIXES:
                raise CardError(f"{card['name']}: {source} is not a PNG or JPEG picture")
    text = list_text(spec)
    unchanged = cards.listing.is_file() and cards.listing.read_text(encoding="utf-8") == text
    if not unchanged:
        atomic_write(cards.listing, text.encode("utf-8"))
    return {"list": cards.name, "cards": len(spec["cards"]), "changed": not unchanged}


def offered(root, listing):
    """The pictures a tile may take (1.250.0): every PNG and JPEG under the list's `pictures` folders, or, with none named, under
    the folder of its `changelog` (the mod's own); each with its path and size. A folder outside the repository is refused."""
    cards = Cards(root, listing, strict=False)
    folders = cards.spec.get("pictures")
    if folders is None:
        folders = [Path(cards.spec["changelog"]).parent.as_posix()] if cards.spec.get("changelog") else []
    if not isinstance(folders, list) or not all(isinstance(f, str) and f for f in folders):
        raise CardError(f"{cards.name}: pictures must be a list of folders")
    found, seen, cut = [], set(), False
    for folder in folders:
        base = (cards.root / folder).resolve()
        try:
            base.relative_to(cards.root)
        except ValueError:
            raise CardError(f"{cards.name}: the folder {folder} is outside the repository") from None
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.suffix.lower() not in PICTURE_SUFFIXES or not path.is_file():
                continue
            relative = path.relative_to(cards.root).as_posix()
            if relative in seen:
                continue
            if len(found) >= MAX_OFFERED:
                cut = True
                break
            seen.add(relative)
            found.append({"path": relative, "bytes": path.stat().st_size})
    return {"list": cards.name, "folders": folders, "pictures": found, "cut": cut}


def preview_folder(root, listing) -> Path:
    """Where `draw --preview` puts a list's pictures to look at before `accept` (1.249.0): the kit's cache, never the repository,
    in a folder of its own for each repository and list, so two repositories' lists of one name never meet."""
    root = Path(root).resolve()
    listing = Path(listing)
    relative = (listing.resolve().relative_to(root) if listing.is_absolute() else listing).parent.as_posix()
    mark = hashlib.sha256(str(root).lower().encode("utf-8")).hexdigest()[:10]
    return Path(cache_root()) / "workshop-cards" / f"{root.name}-{mark}" / relative


def card_hash(card) -> str:
    """The SHA-256 of a card's entry in its list, keys sorted, so a record can tell whether the card's words changed. Its
    `points` are left out (1.339.0): they are the page's text and are not drawn, so changing them leaves the picture current."""
    drawn = {key: value for key, value in card.items() if key != "points"}
    return hashlib.sha256(json.dumps(drawn, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def count_files(root, count) -> int:
    """A facts figure counted from the repository: the files matching `files` (a glob below the repository), or with `pattern`
    (a regular expression) the times it matches in them, read as UTF-8."""
    if not isinstance(count, dict) or not isinstance(count.get("files"), str) or not count["files"].strip():
        raise CardError("a count names its files with a glob, as {\"files\": \"mods/Mod/Defs/**/*.xml\"}")
    if Path(count["files"]).is_absolute() or ".." in Path(count["files"]).parts:
        raise CardError(f"a count's files stay inside the repository: {count['files']}")
    try:
        pattern = re.compile(count["pattern"], re.MULTILINE) if count.get("pattern") else None
    except re.error as error:
        raise CardError(f"a count's pattern is not a regular expression: {error}") from None
    files = sorted(path for path in Path(root).glob(count["files"]) if path.is_file())
    if pattern is None:
        return len(files)
    return sum(len(pattern.findall(path.read_text(encoding="utf-8", errors="replace"))) for path in files)


def figure_of(root, fact) -> str:
    """The figure a facts card shows: the counted one when the fact has a count and no figure of its own."""
    if fact.get("figure"):
        return str(fact["figure"])
    return str(count_files(root, fact["count"]))


def font(names, size):
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def cover(image, size):
    """Crop to the target's shape from the centre, then scale: nothing is stretched."""
    width, height = image.size
    target = size[0] / size[1]
    if width / height > target:
        new_width = round(height * target)
        left = (width - new_width) // 2
        image = image.crop((left, 0, left + new_width, height))
    else:
        new_height = round(width / target)
        top = (height - new_height) // 2
        image = image.crop((0, top, width, top + new_height))
    return image.resize(size, Image.LANCZOS)


def left_shade(image, reach=0.62, darkest=215):
    """Darken the left part, most at the edge and nothing past <reach> of the width, so words can sit there."""
    width, height = image.size
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    end = int(width * reach)
    for x in range(end):
        draw.line((x, 0, x, height), fill=BAND + (int(darkest * (1 - x / end) ** 1.4),))
    return Image.alpha_composite(image, overlay)


def bottom_shade(image, start=0.5, darkest=230):
    width, height = image.size
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    top = int(height * start)
    for y in range(top, height):
        draw.line((0, y, width, y), fill=BAND + (int(darkest * (y - top) / max(1, height - top)),))
    return Image.alpha_composite(image, overlay)


def words(draw, at, text, size, bold=True, fill=INK, anchor="ls"):
    draw.text(at, text, font=font(BOLD if bold else PLAIN, size), fill=fill, anchor=anchor,
              stroke_width=OUTLINE_WIDTH + 1, stroke_fill=OUTLINE)


class Cards:
    """One card list, read against its repository: every path checked before anything is drawn.

    With strict=False (for `check`), a missing file is kept in `missing` as (card name, path) instead of refusing the list; a
    list that is not whole in its structure is refused either way."""

    def __init__(self, root, listing, strict=True, spec=None):
        self.strict = strict
        self.missing = []
        self.root = Path(root).resolve()
        self.listing = (self.root / listing).resolve() if not Path(listing).is_absolute() else Path(listing).resolve()
        if spec is not None:  # A list not yet written (`save`, 1.250.0), read against where it will be.
            self.spec = spec
        else:
            try:
                self.spec = json.loads(self.listing.read_text(encoding="utf-8"))
            except OSError as error:
                raise CardError(f"{listing} can't be read: {error.strerror or error}") from None
            except ValueError as error:
                raise CardError(f"{listing} is not JSON: {error}") from None
        if not isinstance(self.spec, dict) or not isinstance(self.spec.get("cards"), list):
            raise CardError(f"{listing} has no list of cards")
        try:
            self.name = self.listing.relative_to(self.root).as_posix()
        except ValueError:
            raise CardError(f"{listing} is not inside the repository {self.root}") from None
        self.crest = self.path(self.spec["crest"], "the crest", "") if self.spec.get("crest") else None
        names = set()
        for index, card in enumerate(self.spec["cards"]):
            where = f"card {index + 1}" + (f" ({card['name']})" if isinstance(card, dict) and card.get("name") else "")
            if not isinstance(card, dict) or not card.get("name"):
                raise CardError(f"{where} has no name")
            if not isinstance(card["name"], str) or not CARD_NAME.fullmatch(card["name"]):
                raise CardError(f"{where}: a card's name becomes its picture's file name, so it takes letters, digits, '.', '_' "
                                "and '-', opening with a letter or digit")
            if card["name"] in names:
                raise CardError(f"two cards are named {card['name']}")
            names.add(card["name"])
            if card.get("layout") not in LAYOUTS:
                raise CardError(f"{where}: layout {card.get('layout')!r} is not one of {', '.join(LAYOUTS)}")
            missing = [field for field in NEEDS[card["layout"]] if not card.get(field)]
            if missing:
                raise CardError(f"{where} ({card['layout']}) needs {', '.join(missing)}")
            if "points" in card:
                if card["layout"] not in POINTED:
                    raise CardError(f"{where}: only {' and '.join(POINTED)} cards take points; a {card['layout']} card's own "
                                    "words are its text")
                if not card.get("headline"):
                    raise CardError(f"{where}: a card with points needs a headline, the heading its points go under")
                if not isinstance(card["points"], list) or not card["points"]:
                    raise CardError(f"{where}: points is a list of at least one point")
                for point in card["points"]:
                    plain = isinstance(point, str) and point.strip()
                    led = (isinstance(point, dict) and set(point) == {"label", "line"}
                           and all(isinstance(point[key], str) and point[key].strip() for key in ("label", "line")))
                    if not (plain or led):
                        raise CardError(f"{where}: each point is words, or a label and a line")
            if card["layout"] == "facts":
                for fact in card["facts"]:
                    if not isinstance(fact, dict) or not fact.get("label") or not (fact.get("figure") or fact.get("count")):
                        raise CardError(f"{where}: each fact needs a label, and a figure or a count")
                    if fact.get("count"):
                        count_files(self.root, fact["count"])  # A count that can't be read is refused here.
            for source in self.sources(card):
                self.path(source, where, card["name"])

    def path(self, relative, where, card):
        if not isinstance(relative, str) or not relative:
            raise CardError(f"{where}: a path must be words, not {relative!r}")
        found = self.root / relative
        try:
            found.resolve().relative_to(self.root)
        except ValueError:
            raise CardError(f"{where}: {relative} is outside the repository") from None
        if not found.is_file():
            if self.strict:
                raise CardError(f"{where}: {relative} is not in the repository")
            self.missing.append((card, relative))
        return found

    def sources(self, card):
        """Every repository file a card is drawn from, in order."""
        layout = card["layout"]
        if layout == "facts":
            return []
        if layout != "grid":
            return [card["source"]]
        found = []
        for tile in card["tiles"]:
            paint = tile.get("paint")
            if paint:
                for layer in paint.get("layers", []):
                    found.append(layer["picture"])
                    if layer.get("mask"):
                        found.append(layer["mask"])
                found.extend(part["path"] for part in paint.get("components", []))
                found.extend(paint.get("references", []))
            elif tile.get("icon"):
                found.append(tile["icon"])
        return found

    def picture(self, relative):
        try:
            return Image.open(self.root / relative).convert("RGBA")
        except (UnidentifiedImageError, OSError) as error:
            raise CardError(f"{relative} can't be read as a picture: {error}") from None


def tinted(body, mask, colours):
    """A picture tinted through its mask: red takes the first colour, green the second, the rest keeps its own."""
    if mask is None:
        return body
    main, second = colours
    if mask.size != body.size:
        mask = mask.resize(body.size, Image.Resampling.LANCZOS)
    px, mp = body.load(), mask.load()
    out = body.copy()
    op = out.load()
    for y in range(body.height):
        for x in range(body.width):
            r, g, b, a = px[x, y]
            if not a:
                continue
            fr, fg = mp[x, y][0] / 255, mp[x, y][1] / 255
            k = [(1 - fr - fg) + fr * main[i] / 255 + fg * second[i] / 255 for i in range(3)]
            op[x, y] = (int(r * k[0]), int(g * k[1]), int(b * k[2]), a)
    return out


def painted(cards, paint):
    """A paint tile's picture: its layers tinted and laid over the first, then its parts placed, growing the picture to fit."""
    colours = tuple(tuple(c) for c in paint["colours"])
    layers = paint.get("layers") or []
    if not layers:
        raise CardError("a paint tile has no layers")
    picture = None
    for layer in layers:
        mask = cards.picture(layer["mask"]) if layer.get("mask") else None
        overlay = tinted(cards.picture(layer["picture"]), mask, colours)
        if picture is None:
            picture = overlay
            continue
        if overlay.size != picture.size:
            overlay = overlay.resize(picture.size, Image.Resampling.LANCZOS)
        picture.alpha_composite(overlay)
    components = paint.get("components", [])
    if components:
        width, height = picture.size
        placed = []
        for part in components:
            overlay = cards.picture(part["path"])
            overlay = overlay.resize((round(width * part["size"][0]), round(height * part["size"][1])), Image.Resampling.LANCZOS)
            if part.get("rotate"):
                overlay = overlay.rotate(part["rotate"], expand=True, resample=Image.Resampling.BICUBIC)
            x = round(width * part["centre"][0] - overlay.width / 2)
            y = round(height * part["centre"][1] - overlay.height / 2)
            placed.append((overlay, x, y))
        left = min([0] + [x for _, x, _ in placed])
        top = min([0] + [y for _, _, y in placed])
        right = max([width] + [x + part.width for part, x, _ in placed])
        bottom = max([height] + [y + part.height for part, _, y in placed])
        canvas = Image.new("RGBA", (right - left, bottom - top))
        canvas.alpha_composite(picture, (-left, -top))
        for part, x, y in placed:
            canvas.alpha_composite(part, (x - left, y - top))
        picture = canvas
    return picture


def header(cards, card):
    image = left_shade(bottom_shade(cover(cards.picture(card["source"]), (WIDTH, HEADER_HEIGHT)), 0.7, 160))
    x = 44
    if cards.crest is not None:
        side = HEADER_HEIGHT - 80
        mark = Image.open(cards.crest).convert("RGBA").resize((side, side), Image.LANCZOS)
        image.alpha_composite(mark, (24, 40))
        x = 24 + side + 18
    draw = ImageDraw.Draw(image)
    middle = HEADER_HEIGHT // 2
    words(draw, (x + 2, middle - 52), HOUSE, 34, fill=ACCENT)
    words(draw, (x, middle + 20), card["title"], 72)
    if card.get("line"):
        words(draw, (x + 2, middle + 70), card["line"], 30, bold=False, fill=SUB_INK)
    return image.convert("RGB")


def section(cards, card):
    image = bottom_shade(cover(cards.picture(card["source"]), (WIDTH, SECTION_HEIGHT)))
    draw = ImageDraw.Draw(image)
    bottom = SECTION_HEIGHT - 34
    if card.get("line"):
        words(draw, (40, bottom), card["line"], 30, bold=False, fill=SUB_INK)
        bottom -= 50
    words(draw, (38, bottom), card["headline"], 58)
    return image.convert("RGB")


def shot(cards, card):
    picture = cards.picture(card["source"]).convert("RGB")
    if card.get("box"):
        picture = picture.crop(tuple(card["box"]))
    height = round(picture.height * WIDTH / picture.width)
    picture = picture.resize((WIDTH, height), Image.LANCZOS)
    band = 84 if card.get("headline") else 0
    image = Image.new("RGB", (WIDTH, height + band), BAND)
    image.paste(picture, (0, band))
    if band:
        draw = ImageDraw.Draw(image)
        words(draw, (34, band - 26), card["headline"], 46)
        if card.get("line"):
            words(draw, (WIDTH - 34, band - 28), card["line"], 26, bold=False, fill=SUB_INK, anchor="rs")
    return image


def band_with_headline(card, height):
    image = Image.new("RGB", (WIDTH, height), BAND)
    draw = ImageDraw.Draw(image)
    draw.line((34, TOP - 18, WIDTH - 34, TOP - 18), fill=ACCENT[:3], width=2)
    words(draw, (34, TOP - 34), card["headline"], 46)
    if card.get("line"):
        words(draw, (WIDTH - 34, TOP - 36), card["line"], 26, bold=False, fill=SUB_INK, anchor="rs")
    return image, draw


def grid(cards, card):
    tiles = card["tiles"]
    columns = card.get("columns", 3)
    rows = -(-len(tiles) // columns)
    image, draw = band_with_headline(card, TOP + rows * TILE_HEIGHT + 20)
    width = (WIDTH - 68) // columns
    for index, tile in enumerate(tiles):
        x = 34 + (index % columns) * width
        y = TOP + (index // columns) * TILE_HEIGHT
        draw.rounded_rectangle((x + 6, y + 6, x + width - 6, y + TILE_HEIGHT - 6), 14, fill=(22, 26, 30), outline=(48, 54, 60), width=2)
        middle = x + width // 2
        if tile.get("paint") or tile.get("icon"):
            icon = painted(cards, tile["paint"]) if tile.get("paint") else cards.picture(tile["icon"])
            icon.thumbnail((ICON_SIDE, ICON_SIDE), Image.LANCZOS)
            image.paste(icon, (middle - icon.width // 2, y + 18 + (ICON_SIDE - icon.height) // 2), icon)
        words(draw, (middle, y + 18 + ICON_SIDE + 40), tile["label"], 30, anchor="ms")
        if tile.get("line"):
            words(draw, (middle, y + 18 + ICON_SIDE + 76), tile["line"], 22, bold=False, fill=SUB_INK, anchor="ms")
    return image


def facts(cards, card):
    items = card["facts"]
    columns = card.get("columns", 4)
    rows = -(-len(items) // columns)
    image, draw = band_with_headline(card, TOP + rows * FACT_HEIGHT + 10)
    width = (WIDTH - 68) // columns
    for index, fact in enumerate(items):
        middle = 34 + (index % columns) * width + width // 2
        y = TOP + (index // columns) * FACT_HEIGHT
        words(draw, (middle, y + 86), figure_of(cards.root, fact), 72, fill=ACCENT, anchor="ms")
        words(draw, (middle, y + 130), fact["label"], 26, bold=False, fill=SUB_INK, anchor="ms")
    return image


DRAW = {"header": header, "section": section, "shot": shot, "grid": grid, "facts": facts}

RECORD = """# {name}

**{made}** Laid out by script (phobos-modkit `workshop-cards draw`, {date}) for a Workshop page, from `{list}`: layout `{layout}`. Its
words were laid on by script, never generated. Its card in the list: SHA-256 `{card}`.{counted} Sources:

{sources}
- `{file}`: SHA-256 `{sha}`
"""
COUNTED_LINE = "Counted figures, as drawn: "  # Then the figures as one line of JSON, {label: figure}, so `check` sees a count move.


def counted_figures(cards, card):
    """{label: figure} of a facts card's figures that come from a count and not from the card's own words."""
    if card["layout"] != "facts":
        return {}
    return {fact["label"]: figure_of(cards.root, fact) for fact in card["facts"] if fact.get("count") and not fact.get("figure")}


def draw(root, listing, out=None, date=""):
    """Draw every card of a list; returns one entry per picture written: its card, file, size, hash and sources.

    The records give `date` (YYYY-MM-DD), today's when none is given, so `check` can count the versions since."""
    cards = Cards(root, listing)
    date = date or calendar.today().isoformat()
    folder = Path(out) if out else cards.listing.parent / cards.spec.get("folder", "images")
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for card in cards.spec["cards"]:
        layout = card["layout"]
        image = DRAW[layout](cards, card)
        target = folder / (card["name"] + (".png" if layout in SHARP else ".jpg"))
        if layout in SHARP:
            image.save(target, optimize=True)
        else:
            image.save(target, quality=88, optimize=True, progressive=True)
        sources = [{"path": path, "sha256": sha(cards.root / path)} for path in cards.sources(card)]
        if layout == "header" and cards.crest is not None:
            sources.append({"path": cards.spec["crest"], "sha256": sha(cards.crest)})
        lines = [f"- `{s['path']}`: SHA-256 `{s['sha256']}`" for s in sources] or ["- none: drawn from the words in the card list"]
        digest = sha(target)
        counted = counted_figures(cards, card)
        target.with_suffix(".record.md").write_text(RECORD.format(
            name=card["name"], made=card.get("made") or cards.spec.get("made") or "Made from the sources below.",
            date=date, list=cards.name, layout=layout, card=card_hash(card), sources="\n".join(lines),
            counted=("\n" + COUNTED_LINE + json.dumps(counted, ensure_ascii=False) + "\n") if counted else "",
            file=target.name, sha=digest), encoding="utf-8", newline="\n")
        written.append({"card": card["name"], "layout": layout, "file": str(target), "width": image.width, "height": image.height,
                        "bytes": target.stat().st_size, "sha256": digest, "cardSha256": card_hash(card), "counted": counted,
                        "sources": sources})
    return written


def _parser():
    p = argparse.ArgumentParser(prog="workshop-cards", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    d = sub.add_parser("draw", help="draws every card of a list, each with its record")
    d.add_argument("--root", default=".", help="the repository the card list and its sources are in (default: this folder)")
    d.add_argument("--list", required=True, action="append", dest="lists",
                   help="a card list, relative to the repository (repeatable)")
    where = d.add_mutually_exclusive_group()
    where.add_argument("--out", help="draw into this folder instead of each list's own (to look before accepting)")
    where.add_argument("--preview", action="store_true",
                       help="draw into the kit's own preview folder for the list, emptied first, for `accept` to put in place")
    d.add_argument("--date", default="", help="the date the records give, YYYY-MM-DD (default: today)")
    c = sub.add_parser("check", help="which pictures no longer match their card lists, card by card")
    c.add_argument("--root", default=".", help="the repository the card lists are in (default: this folder)")
    c.add_argument("--list", action="append", dest="lists", default=[],
                   help="a card list, relative to the repository (repeatable; default: every cards.json in it)")
    a = sub.add_parser("accept", help="puts a list's previewed pictures in place, each only while it still matches its card")
    a.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    a.add_argument("--list", required=True, dest="listing", help="the card list, relative to the repository")
    a.add_argument("--card", action="append", dest="cards", default=[],
                   help="accept only this card's picture (repeatable; default: every picture previewed)")
    s = sub.add_parser("save", help="writes a card list read from standard input, only when it is whole and sound")
    s.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    s.add_argument("--list", required=True, dest="listing", help="the card list to write, relative to the repository")
    s.add_argument("--stdin", action="store_true", required=True, help="read the card list's JSON from standard input")
    o = sub.add_parser("pictures", help="the pictures a list's tiles may take: the mod's own, or its `pictures` folders")
    o.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    o.add_argument("--list", required=True, dest="listing", help="the card list, relative to the repository")
    t = sub.add_parser("text", help="each card's words or points, as the text under its picture on the page should read")
    t.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    t.add_argument("--list", required=True, dest="listing", help="the card list, relative to the repository")
    w = sub.add_parser("write-text", help="writes each card's words as text under its picture on the page")
    w.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    w.add_argument("--list", required=True, dest="listing", help="the card list, relative to the repository")
    w.add_argument("--card", action="append", dest="cards", default=[],
                   help="write only this card's text (repeatable; default: every card that has text)")
    g = sub.add_parser("gaps", help="the grid tiles with no picture, each gap, waiting, tried or arrived from a night run")
    g.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    g.add_argument("--list", required=True, dest="listing", help="the card list, relative to the repository")
    r = sub.add_parser("request", help="writes a night request for tiles with no picture, read from standard input; never runs it")
    r.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    r.add_argument("--list", required=True, dest="listing", help="the card list, relative to the repository")
    r.add_argument("--stdin", action="store_true", required=True,
                   help='read {"night": N or null, "tiles": [{"card", "label", "subject"}]} from standard input')
    f = sub.add_parser("fill", help="names each tile's arrived night pick as its icon, in the card list")
    f.add_argument("--root", default=".", help="the repository the card list is in (default: this folder)")
    f.add_argument("--list", required=True, dest="listing", help="the card list, relative to the repository")
    for parser in (d, c, a, s, o, t, w, g, r, f):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


MAX_LIST_BYTES = 1024 * 1024  # A card list sent to `save`: far beyond any real one.


def _save(args, write):
    raw = sys.stdin.buffer.read(MAX_LIST_BYTES + 1)
    try:
        if len(raw) > MAX_LIST_BYTES:
            raise CardError("that card list is far larger than any real one")
        try:
            spec = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError) as error:
            raise CardError(f"the card list sent is not JSON: {error}") from None
        saved = save(args.root, args.listing, spec)
    except CardError as refused:
        write(Report(f"Refused: {refused}. Nothing was written"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    title = f"Saved: {saved['list']}, {saved['cards']} cards" if saved["changed"] else f"Unchanged: {saved['list']}"
    write(Report(title), {"ok": True, **saved})
    return EXIT_OK


def _pictures(args, write):
    try:
        found = offered(args.root, args.listing)
    except CardError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    report = Report(f"Pictures a tile may take: {len(found['pictures'])}" + (" (cut short)" if found["cut"] else ""))
    report.lines.append("From " + (", ".join(found["folders"]) or "no folder: the list names no pictures and no changelog") + ".")
    write(report, {"ok": True, **found})
    return EXIT_OK


def _accept(args, write):
    from . import workshop_cards_check as checking

    try:
        accepted = checking.accept_list(args.root, args.listing, args.cards or None)
    except CardError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    text = accepted["text"]
    accepted = accepted["accepted"]
    report = Report(f"Accepted: {len(accepted)} picture{'s' if len(accepted) != 1 else ''} put in place from the preview")
    report.section(args.listing, Bullets([f"{entry['file']} ({entry['card']})" for entry in accepted]))
    if text:
        report.lines.append(_text_line(text))
    write(report, {"ok": True, "list": args.listing, "accepted": accepted, "text": text})
    return EXIT_OK


def _text_line(written):
    said = [f"{written['page']}: " + (f"the text under {', '.join(written['written'])} written" if written["written"]
                                       else "its text already matched")]
    if written["notShown"]:
        said.append(f"the page does not show {', '.join(written['notShown'])}, so place those pictures by hand first")
    return "; ".join(said) + "."


def _text(args, write):
    from . import workshop_cards_text as texts

    try:
        cards = Cards(args.root, args.listing)
        found = texts.read(cards)
        page = texts.page_path(cards).relative_to(cards.root).as_posix()
    except CardError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    to_write = sum(1 for entry in found.values() if entry["state"] in ("differs", "missing"))
    report = Report(f"Text under the pictures: {to_write} of {len(found)} to write on {page}")
    words = {"same": "matches its card", "differs": "differs from its card", "missing": "not under its picture",
             "no-picture": "the page does not show its picture", "no-page": "the page is not there"}
    report.section("Cards", Table(["Card", "On the page"], [[name, words[entry["state"]]] for name, entry in found.items()]))
    for name, entry in found.items():
        if entry["state"] != "same":
            report.section(name, Bullets(entry["wanted"]))
    write(report, {"ok": True, "list": cards.name, "page": page, "cards": found})
    return EXIT_OK


def _write_text(args, write):
    from . import workshop_cards_text as texts

    try:
        written = texts.write(args.root, args.listing, args.cards or None)
    except CardError as refused:
        write(Report(f"Refused: {refused}. Nothing was written"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    report = Report(f"Written: the text under {len(written['written'])} picture{'s' if len(written['written']) != 1 else ''}"
                    if written["changed"] else "Unchanged: the text under every picture already matched")
    report.lines.append(_text_line(written))
    write(report, {"ok": True, "list": args.listing, **written})
    return EXIT_OK


GAP_WORDS = {"gap": "no picture, not asked for", "waiting": "waiting for a night run", "tried": "tries made: pick on the Picks page",
             "declined": "none of the tries was right: ask again in new words",
             "arrived": "the pick is in: fill puts it in the tile"}


def _gaps(args, write):
    from . import workshop_cards_night as nights

    try:
        found = nights.read(args.root, args.listing)
    except (CardError, nights.NightError) as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    counts = found["counts"]
    report = Report(f"Tiles with no picture: {len(found['tiles'])} ({counts['gap']} not asked for, {counts['waiting']} waiting, "
                    f"{counts['tried']} tried, {counts['declined']} declined, {counts['arrived']} arrived)")
    if found["settings"]:
        report.lines.append(f"A request would be written into {found['nextFile']} (night {found['nextNight']}), as "
                            f"{found['settings']} says.")
    else:
        report.lines.append(f"This repository has no {nights.NIGHT_FILE}, so no request can be written for its tiles.")
    if found["tiles"]:
        report.section(found["list"], Table(["Card", "Tile", "State", "Request"], [
            [t["card"], t["label"], GAP_WORDS[t["state"]], t["request"] or ""] for t in found["tiles"]], widths={3: 80}))
    write(report, {"ok": True, **found})
    return EXIT_OK


def _request(args, write):
    from . import workshop_cards_night as nights

    raw = sys.stdin.buffer.read(MAX_LIST_BYTES + 1)
    try:
        if len(raw) > MAX_LIST_BYTES:
            raise nights.NightError("that request is far larger than any real one")
        try:
            asked = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError) as error:
            raise nights.NightError(f"the request sent is not JSON: {error}") from None
        written = nights.request(args.root, args.listing, asked)
    except (CardError, nights.NightError) as refused:
        write(Report(f"Refused: {refused}. Nothing was written"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    report = Report(f"Asked for: {len(written['added'])} tile{'s' if len(written['added']) != 1 else ''} in {written['file']} "
                    f"(night {written['night']})")
    report.lines.append("Nothing is drawn yet: the night run waits for the owner's go, and its tries come to the Picks page.")
    report.section("Entries added", Bullets(written["added"]))
    write(report, {"ok": True, **written})
    return EXIT_OK


def _fill(args, write):
    from . import workshop_cards_night as nights

    try:
        filled = nights.fill(args.root, args.listing)
    except (CardError, nights.NightError) as refused:
        write(Report(f"Refused: {refused}. Nothing was written"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    report = Report(f"Filled: {len(filled['filled'])} tile{'s' if len(filled['filled']) != 1 else ''} given its night pick"
                    if filled["filled"] else "Unchanged: no tile's night pick has arrived")
    if filled["filled"]:
        report.section(filled["list"], Bullets([f"{t['label']} ({t['card']}): {t['icon']}" for t in filled["filled"]]))
        report.lines.append("Draw the pictures again to see them on the page.")
    write(report, {"ok": True, **filled})
    return EXIT_OK


def _check(args, write):
    from . import workshop_cards_check as checking

    lists = args.lists or checking.find_lists(args.root)
    checked = []
    try:
        for listing in lists:
            checked.append(checking.check_list(args.root, listing))
    except CardError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    totals = checking.summary(checked)
    report = Report(f"Workshop cards: {totals['stale']} of {totals['pictures']} pictures out of date, "
                    f"{totals['emptyTiles']} tiles without a picture")
    report.lines.append(f"{len(checked)} card list{'s' if len(checked) != 1 else ''} read"
                        + ("" if args.lists else " (every cards.json in the repository)") + ".")
    if totals["typedFigures"]:
        report.lines.append(f"{totals['typedFigures']} facts figures are typed, not counted, so nothing checks them.")
    if totals["untrackedWords"]:
        report.lines.append(f"{totals['untrackedWords']} pictures were drawn before records kept their card's words; drawing them "
                            "again lets a change of words be seen.")
    for entry in checked:
        rows = [[card["card"] or "(none)", finding["kind"], finding["detail"]] for card in entry["cards"]
                for finding in card["findings"]]
        stale = sum(1 for card in entry["cards"] if card["stale"])
        heading = f"{entry['list']}: {stale} of {len(entry['cards'])} out of date"
        if rows:
            report.section(heading, Table(["Card", "Finding", "Detail"], rows, widths={2: 140}))
        else:
            report.section(heading, Bullets(["Every picture matches its card."]))
    write(report, {"ok": True, "lists": checked, "totals": totals})
    return EXIT_OK


def main(argv=None, out=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("workshop-cards", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    if args.report == "check":
        return _check(args, write)
    if args.report == "accept":
        return _accept(args, write)
    if args.report == "save":
        return _save(args, write)
    if args.report == "pictures":
        return _pictures(args, write)
    if args.report == "text":
        return _text(args, write)
    if args.report == "write-text":
        return _write_text(args, write)
    if args.report == "gaps":
        return _gaps(args, write)
    if args.report == "request":
        return _request(args, write)
    if args.report == "fill":
        return _fill(args, write)
    if Image is None:
        write(Report(f"Refused: {PILLOW_MISSING}"), {"ok": False, "refusal": PILLOW_MISSING})
        return EXIT_REFUSED
    if (args.out or args.preview) and len(args.lists) > 1:
        which = "--out" if args.out else "--preview"
        write(Report(f"Refused: {which} takes one card list, so two lists' pictures never share a folder"),
              {"ok": False, "refusal": f"{which} takes one card list"})
        return EXIT_REFUSED
    lists = []
    try:
        for listing in args.lists:
            Cards(args.root, listing)  # Every list is checked before any is drawn.
        for listing in args.lists:
            into = args.out
            if args.preview:
                into = preview_folder(args.root, listing)
                if into.is_dir():
                    for old in into.iterdir():
                        if old.is_file() and (old.suffix in (".png", ".jpg") or old.name.endswith(".record.md")):
                            old.unlink()
            lists.append({"list": listing, "preview": bool(args.preview),
                          "pictures": draw(args.root, listing, str(into) if into else None, args.date)})
    except CardError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused), "drawn": lists})
        return EXIT_REFUSED
    count = sum(len(entry["pictures"]) for entry in lists)
    report = Report(f"Drawn: {count} picture{'s' if count != 1 else ''} from {len(lists)} card list{'s' if len(lists) != 1 else ''}")
    for entry in lists:
        report.section(entry["list"], Bullets([
            f"{p['file']}: {p['layout']}, {p['width']} x {p['height']}, {p['bytes'] // 1024} KB" for p in entry["pictures"]]))
    write(report, {"ok": True, "lists": lists})
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": WRITES,
            "reports": {"draw": {"effect": WRITES, "question": "What do a mod's Workshop page pictures look like, drawn from its card list?",
                                 "note": "writes each card's picture and record into the list's folder, into --out, or with "
                                         "--preview into the kit's own preview folder"},
                        "save": {"effect": WRITES, "question": "Write a mod's Workshop card list, checked whole first?",
                                 "note": "writes the card list from standard input, only when it is sound"},
                        "pictures": {"effect": READS, "question": "Which pictures may a Workshop card list's tiles take?"},
                        "text": {"effect": READS,
                                 "question": "What should the text under each Workshop picture say, and does the page say it?"},
                        "write-text": {"effect": WRITES, "question": "Write each Workshop card's words under its picture on the page?",
                                       "note": "writes the text under each picture in the list's page"},
                        "accept": {"effect": WRITES,
                                   "question": "Put a list's previewed Workshop pictures in place, each only while it still matches?",
                                   "note": "copies previewed pictures and their records into the list's folder, and writes "
                                           "each one's words as text under it on the page"},
                        "gaps": {"effect": READS,
                                 "question": "Which Workshop picture tiles have no picture, and where is each in its night run?"},
                        "request": {"effect": WRITES, "question": "Ask a night run for Workshop picture tiles with no picture?",
                                    "note": "adds entries to a night request file in the game's requests folder, as its "
                                            "config/workshop-night.json says; never starts a run"},
                        "fill": {"effect": WRITES, "question": "Put each arrived night pick in its Workshop picture tile?",
                                 "note": "names each shipped pick as its tile's icon in the card list"},
                        "check": {"effect": READS,
                                  "question": "Which of a repository's Workshop page pictures no longer match their card lists?"}}}
