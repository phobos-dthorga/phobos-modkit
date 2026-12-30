"""A player guide's Markdown pages, read into what an in-game guide shows (1.265.0; docs/guide.md).

The guide is one folder of Markdown pages and an index page with a table naming, for each page, the mod or area it belongs to.
`config/guide.json` says where they are:

    {"schemaVersion": 1, "folder": "docs/player-guide", "index": "README.md",
     "columns": {"page": "Chapter", "owner": "Mod or area"},
     "exclude": ["README.md", "tested-in-game.md"], "web": "https://github.com/OWNER/REPO/blob/main/"}

Each page belongs to the product (config/products.json) whose name comes first in its index row's owner cell, and ships with it.
A page says which of the game's things it covers in a comment the web never shows:

    <!-- guide covers: PhobosRadar_*, PhobosRadarConsole at read-this-first-gotchas -->

names or patterns (* for any run of letters), then the heading's anchor the guide opens at for them; without "at", the page's
"Read this first" section, else its top. A page may have several.

What is read: headings (# is the page's title, ## and deeper its sections), paragraphs, lists (- and 1., with nesting), tables,
pictures (![alt](path) and <img src>), links (inline and reference-style) and code. Mermaid diagrams and HTML comments are left
out, as an in-game page cannot draw them. A table's column of pictures alone becomes each row's picture. Text keeps **bold** as a marker the renderer turns into the game's own; every other
mark is taken away. Game-free.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import html
import json
from pathlib import Path, PurePosixPath
import re

CONFIG = "config/guide.json"
FORMAT = 1
DEFAULT_COLUMNS = {"page": "Chapter", "owner": "Mod or area"}
FIRST_LOOK = ("read-this-first-gotchas", "read-this-first")   # where a covered thing opens when its line names no section

COVERS = re.compile(r"<!--\s*guide covers:\s*(.*?)\s*-->", re.S)
COMMENT = re.compile(r"<!--.*?-->", re.S)
FENCE_OPEN = re.compile(r"^(```+|~~~+)\s*([\w-]*)")
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$")
BULLET = re.compile(r"^( *)[-*+][ \t]+(.*)$")
NUMBERED = re.compile(r"^( *)\d+[.)][ \t]+(.*)$")
PICTURE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)\s*$")
IMG_TAG = re.compile(r"<img\b[^>]*?\bsrc=\"([^\"]+)\"[^>]*>", re.I)
ALT = re.compile(r"\balt=\"([^\"]*)\"", re.I)
HTML_ANCHOR = re.compile(r"^\s*<a\s+(?:id|name)=\"([^\"]+)\"\s*>\s*</a>\s*$", re.I)
REFERENCE = re.compile(r"^\[([^\]]+)\]:\s*(\S+)")
TABLE_RULE = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
INLINE_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
REFERENCE_LINK = re.compile(r"(?<![!\]])\[([^\]]+)\](?:\[([^\]]*)\])?(?![(:])")
INLINE_PICTURE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
ITALIC = re.compile(r"(?<![\w*\\])\*([^*\s][^*\n]*?)\*(?![\w*])")
CODE_SPAN = re.compile(r"`([^`]+)`")
TAG = re.compile(r"</?[A-Za-z][^>]*>")
BOLD_OPEN, BOLD_CLOSE = "\u0001", "\u0002"   # bold kept as markers through the tag stripping, for the renderer


class GuideError(ValueError):
    """The guide could not be read, with the reason in words."""


@dataclass(frozen=True)
class Link:
    label: str
    page: str = ""          # a page of the guide, by its file's stem
    section: str = ""       # an anchor on that page (or this one)
    url: str = ""           # anywhere else: the web copy of a file, or a site

    def as_data(self):
        return {k: v for k, v in (("label", self.label), ("page", self.page), ("section", self.section), ("url", self.url)) if v}


@dataclass
class Item:
    text: str
    depth: int = 0


@dataclass
class Block:
    kind: str                                   # text, bullets, numbered, table, picture, code
    text: str = ""                              # text and code; a picture's words
    items: list = field(default_factory=list)   # Item, for lists
    header: list = field(default_factory=list)  # a table's heading cells
    rows: list = field(default_factory=list)    # a table's rows, each a list of cells
    row_pictures: list = field(default_factory=list)   # each row's picture, "" for none; empty for a table with none (1.352.0)
    picture: str = ""                           # a picture's path, relative to the repository
    links: list = field(default_factory=list)   # Link, in the order the block names them

    def as_data(self):
        data = {"kind": self.kind}
        if self.text:
            data["text"] = self.text
        if self.items:
            data["items"] = [{"text": i.text, "depth": i.depth} for i in self.items]
        if self.header:
            data["header"] = self.header
        if self.rows:
            data["rows"] = self.rows
        if self.row_pictures:
            data["rowPictures"] = self.row_pictures
        if self.picture:
            data["picture"] = self.picture
        if self.links:
            data["links"] = [link.as_data() for link in self.links]
        return data


@dataclass
class Section:
    heading: str                                # empty for what comes before the first heading under the title
    anchor: str
    level: int
    blocks: list = field(default_factory=list)
    aliases: list = field(default_factory=list)  # anchors an <a id> before it gives it too


@dataclass(frozen=True)
class Cover:
    names: tuple            # the game's names, or patterns with *
    section: str            # the anchor it opens at


@dataclass
class Page:
    name: str               # the file's stem: how links and the game name it
    file: str               # relative to the repository
    title: str
    lead: str               # the first paragraph under the title
    owner: str              # the product it ships with, by ID
    owner_name: str         # that product's name, as people see it
    order: int              # its place in the index
    sections: list
    covers: list
    revision: str           # changes whenever the page's words do

    def anchors(self):
        found = set()
        for section in self.sections:
            found.add(section.anchor)
            found.update(section.aliases)
        return found

    def pictures(self):
        """The pictures the page shows by themselves."""
        return sorted({b.picture for s in self.sections for b in s.blocks if b.kind == "picture" and b.picture})

    def row_pictures(self):
        """The pictures its tables show at the start of a row."""
        return sorted({p for s in self.sections for b in s.blocks for p in b.row_pictures if p})

    def links(self):
        return [link for s in self.sections for b in s.blocks for link in b.links]

    def as_data(self):
        return {"name": self.name, "file": self.file, "title": self.title, "lead": self.lead, "owner": self.owner,
                "ownerName": self.owner_name, "order": self.order, "revision": self.revision,
                "covers": [{"names": list(c.names), "section": c.section} for c in self.covers],
                "sections": [{"heading": s.heading, "anchor": s.anchor, "level": s.level, "aliases": s.aliases,
                              "blocks": [b.as_data() for b in s.blocks]} for s in self.sections]}


@dataclass(frozen=True)
class Config:
    folder: str
    index: str
    columns: dict
    exclude: tuple
    web: str
    raw: dict = field(default_factory=dict)     # the whole file, for the reports with keys of their own (coverage.py)


def load_config(root):
    """The repository's config/guide.json, or None when it has none (the guide is off)."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise GuideError(f"{CONFIG} could not be read: {error}") from None
    if data.get("schemaVersion") != FORMAT:
        raise GuideError(f"{CONFIG}: schemaVersion must be {FORMAT}")
    if not isinstance(data.get("folder"), str) or not data["folder"].strip():
        raise GuideError(f"{CONFIG}: folder names the guide's folder, relative to the repository")
    columns = {**DEFAULT_COLUMNS, **(data.get("columns") or {})}
    web = str(data.get("web") or "")
    if web and not web.endswith("/"):
        web += "/"
    return Config(data["folder"].strip("/"), str(data.get("index") or "README.md"), columns,
                  tuple(data.get("exclude") or ()), web, data)


def anchor(heading):
    """GitHub's anchor for a heading: links reduced to their words, lower case, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = re.sub(r"<[^>]+>", "", text).lower()
    text = "".join(ch for ch in text if ch.isalnum() or ch in " -_")
    return text.replace(" ", "-")


def split_row(line):
    """A table line's cells, with escaped bars kept."""
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells = re.split(r"(?<!\\)\|", line)
    return [c.strip().replace("\\|", "|") for c in cells]


class _Reader:
    """Reads one page's text. `resolve` turns a link's target into a Link (page, section or url)."""

    def __init__(self, text, resolve):
        self.resolve = resolve
        self.references = {}
        lines = []
        for line in COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text).splitlines():
            found = REFERENCE.match(line)
            if found:
                self.references[found.group(1).lower()] = found.group(2)
                continue
            lines.append(line.rstrip())
        self.lines = lines

    def inline(self, text):
        """(the text as the game shows it, with bold as markers, and the links it names)."""
        links = []

        def keep(label, target):
            link = self.resolve(target, self.plain(label))
            if link:
                links.append(link)
            return label

        text = INLINE_PICTURE.sub(lambda m: m.group(1), text)
        text = INLINE_LINK.sub(lambda m: keep(m.group(1), m.group(2)), text)

        def by_reference(m):
            target = self.references.get((m.group(2) or m.group(1)).lower())
            return keep(m.group(1), target) if target else m.group(0)

        text = REFERENCE_LINK.sub(by_reference, text)
        text = CODE_SPAN.sub(lambda m: m.group(1), text)
        text = BOLD.sub(lambda m: BOLD_OPEN + (m.group(1) or m.group(2)) + BOLD_CLOSE, text)
        text = ITALIC.sub(lambda m: m.group(1), text)
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
        text = TAG.sub("", text)
        text = html.unescape(text).replace("\\*", "*").replace("\\_", "_")
        return " ".join(text.split(" ")).strip(), links

    @staticmethod
    def plain(text):
        text = INLINE_LINK.sub(lambda m: m.group(1), text)
        text = BOLD.sub(lambda m: m.group(1) or m.group(2), text)
        return html.unescape(TAG.sub("", CODE_SPAN.sub(lambda m: m.group(1), text))).strip()

    def read(self):
        """(title, sections)."""
        title, sections, seen = "", [], {}
        current = Section("", "", 1)
        sections.append(current)
        pending_aliases = []
        paragraph = []
        lines, i = self.lines, 0

        def flush():
            if paragraph:
                text, links = self.inline(" ".join(part.strip() for part in paragraph))
                if text:
                    current.blocks.append(Block("text", text=text, links=links))
                paragraph.clear()

        while i < len(lines):
            line = lines[i]
            fence = FENCE_OPEN.match(line.strip())
            if fence:
                flush()
                closing, kind, body = fence.group(1), fence.group(2), []
                i += 1
                while i < len(lines) and not lines[i].strip().startswith(closing):
                    body.append(lines[i])
                    i += 1
                i += 1
                if kind != "mermaid" and any(b.strip() for b in body):
                    current.blocks.append(Block("code", text="\n".join(body)))
                continue
            if not line.strip():
                flush()
                i += 1
                continue
            alias = HTML_ANCHOR.match(line)
            if alias:
                flush()
                pending_aliases.append(alias.group(1).lower())
                i += 1
                continue
            heading = HEADING.match(line)
            if heading:
                flush()
                level, words = len(heading.group(1)), heading.group(2)
                if level == 1 and not title:
                    title = self.plain(words)
                else:
                    base = anchor(words)
                    count = seen.get(base, 0)
                    seen[base] = count + 1
                    current = Section(self.inline(words)[0], base if count == 0 else f"{base}-{count}", level)
                    current.aliases, pending_aliases = pending_aliases, []
                    sections.append(current)
                i += 1
                continue
            picture = PICTURE.match(line.strip())
            tag = IMG_TAG.search(line) if line.lstrip().startswith("<img") else None
            if picture or tag:
                flush()
                if picture:
                    words, target = picture.group(1), picture.group(2)
                else:
                    target, alt = tag.group(1), ALT.search(line)
                    words = alt.group(1) if alt else ""
                file = self.picture_file(target)
                if file:
                    current.blocks.append(Block("picture", text=html.unescape(words), picture=file))
                i += 1
                continue
            if line.lstrip().startswith("|"):
                flush()
                table = []
                while i < len(lines) and lines[i].lstrip().startswith("|"):
                    table.append(lines[i])
                    i += 1
                current.blocks.append(self.table(table))
                continue
            listed = BULLET.match(line) or NUMBERED.match(line)
            if listed and (not paragraph or listed.group(1) == ""):
                flush()
                i = self.listing(i, current)
                continue
            paragraph.append(line)
            i += 1
        flush()
        return title, [s for s in sections if s.heading or s.blocks]

    def table(self, rows):
        header, body, links = [], [], []
        pictured, shown = set(), []     # columns with a picture in a cell; and for each row, {column: that picture's file}
        for number, line in enumerate(rows):
            if TABLE_RULE.match(line.strip()):
                continue
            cells, files = [], {}
            for at, cell in enumerate(split_row(line)):
                tag, picture = IMG_TAG.search(cell), INLINE_PICTURE.search(cell)
                if tag or picture:
                    pictured.add(at)
                    files[at] = self.picture_file(tag.group(1) if tag else picture.group(2))
                text, found = self.inline(cell)
                cells.append(text)
                links.extend(found)
            if number == 0:
                header = cells
            else:
                body.append(cells)
                shown.append(files)
        # A column of pictures alone holds no words, so it is no column of the game's (1.343.0): the first gives each row its picture (1.352.0).
        alone = [at for at in sorted(pictured) if not any(at < len(cells) and cells[at] for cells in body)]
        pictures = [files.get(alone[0], "") for files in shown] if alone else []
        for at in reversed(alone):
            for cells in [header, *body]:
                del cells[at:at + 1]
        return Block("table", header=header, rows=body, row_pictures=pictures if any(pictures) else [], links=links)

    def picture_file(self, target):
        """A picture's file, by its path in the repository; "" for one on the web, or for no picture."""
        link = self.resolve(target, "")
        return link.url if link and link.url and not link.page and not re.match(r"^[a-z][a-z0-9+.-]*:", link.url, re.I) else ""

    def listing(self, i, current):
        """Reads a list from line i; returns the line after it."""
        lines = self.lines
        numbered = bool(NUMBERED.match(lines[i])) and not BULLET.match(lines[i])
        items, links, base = [], [], len(BULLET.match(lines[i]).group(1) if BULLET.match(lines[i]) else
                                         NUMBERED.match(lines[i]).group(1))
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                follow = i + 1
                if follow < len(lines) and (BULLET.match(lines[follow]) or NUMBERED.match(lines[follow])) and \
                        len(lines[follow]) - len(lines[follow].lstrip()) >= base and not HEADING.match(lines[follow]):
                    i = follow
                    continue
                break
            found = BULLET.match(line) or NUMBERED.match(line)
            if found and len(found.group(1)) >= base:
                items.append([found.group(2)])
                depth = (len(found.group(1)) - base) // 2
                items[-1].insert(0, depth)
            elif items and (line.startswith(" ") or not (HEADING.match(line) or line.lstrip().startswith("|"))):
                if line.lstrip().startswith("|"):
                    break
                items[-1].append(line.strip())
            else:
                break
            i += 1
        block = Block("numbered" if numbered else "bullets")
        for entry in items:
            depth, words = entry[0], " ".join(entry[1:])
            text, found = self.inline(words)
            block.items.append(Item(text, min(depth, 3)))
            links.extend(found)
        block.links = links
        current.blocks.append(block)
        return i


def covers(text, page_name):
    """The page's covers lines: (names, section or None for the default)."""
    found = []
    for match in COVERS.finditer(text):
        body = " ".join(match.group(1).split())
        names, _, section = body.partition(" at ")
        listed = tuple(n.strip() for n in names.split(",") if n.strip())
        if not listed:
            raise GuideError(f"{page_name}: a guide covers line names nothing")
        found.append((listed, section.strip().lstrip("#").lower() or None))
    return found


def index_owners(text, config, products_list):
    """{page file name: (order, product)} from the index's table whose headings hold the config's two columns."""
    wanted_page, wanted_owner = config.columns["page"], config.columns["owner"]
    names = sorted(((name, p) for p in products_list for name in p.names), key=lambda pair: -len(pair[0]))
    owners, order = {}, 0
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|"):
            header = split_row(lines[i])
            if wanted_page in header and wanted_owner in header:
                at_page, at_owner = header.index(wanted_page), header.index(wanted_owner)
                i += 1
                while i < len(lines) and lines[i].lstrip().startswith("|"):
                    cells = split_row(lines[i])
                    i += 1
                    if TABLE_RULE.match("|".join(cells)) or len(cells) <= max(at_page, at_owner):
                        continue
                    target = INLINE_LINK.search(cells[at_page])
                    if not target:
                        continue
                    file = target.group(2).split("#")[0]
                    cell = cells[at_owner]
                    hits = [(cell.find(name), -len(name), p) for name, p in names if cell.find(name) >= 0]
                    order += 1
                    owners[file] = (order, min(hits, key=lambda h: (h[0], h[1]))[2] if hits else None, cell)
                continue
        i += 1
    return owners


def read(root, config=None, products_list=None):
    """Every page of the repository's guide, in the index's order. Raises GuideError on a page the index does not place, an
    owner no product is called, or a covers line that names a section the page does not have."""
    root = Path(root)
    config = config or load_config(root)
    if config is None:
        return []
    if products_list is None:
        from .. import products
        products_list = products.load(root)
    folder = root / config.folder
    index_path = folder / config.index
    if not index_path.is_file():
        raise GuideError(f"the guide's index {config.folder}/{config.index} is missing")
    owners = index_owners(index_path.read_text(encoding="utf-8-sig"), config, products_list)
    names_in_guide = {p.stem for p in folder.glob("*.md")} - {Path(e).stem for e in config.exclude}
    pages, problems = [], []
    for path in sorted(folder.glob("*.md")):
        if path.name in config.exclude:
            continue
        placed = owners.get(path.name)
        if not placed:
            problems.append(f"{path.name}: its index's table ({config.index}) has no row for it; add one, or exclude the page")
            continue
        order, product, cell = placed
        if product is None:
            problems.append(f"{path.name}: no product is called by the words in its index row ({cell})")
            continue
        text = path.read_text(encoding="utf-8-sig")
        page_dir = PurePosixPath(config.folder)

        def resolve(target, label, page_dir=page_dir):
            return _resolve(target, label, page_dir, config, names_in_guide)

        try:
            listed = covers(text, path.name)
        except GuideError as error:
            problems.append(str(error))
            continue
        title, sections = _Reader(text, resolve).read()
        lead = next((b.text for s in sections[:1] if not s.heading for b in s.blocks if b.kind == "text"), "")
        page = Page(path.stem, f"{config.folder}/{path.name}", title or path.stem, lead, product.id, product.name, order,
                    sections, [], hashlib.sha256(text.encode("utf-8")).hexdigest()[:10])
        known = page.anchors()
        first_look = next((a for a in FIRST_LOOK if a in known), "")
        for names, section in listed:
            if section and section not in known:
                problems.append(f"{path.name}: its guide covers line opens at #{section}, which no heading of the page gives")
                continue
            page.covers.append(Cover(names, section or first_look))
        pages.append(page)
    if problems:
        raise GuideError("; ".join(problems))
    return sorted(pages, key=lambda p: (p.order, p.name))


def _resolve(target, label, page_dir, config, names_in_guide):
    """A link's target as a Link: a page of the guide (with its section), or the web copy of anything else."""
    if not target:
        return None
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
        return Link(label, url=target)
    path, _, section = target.partition("#")
    if not path:
        return Link(label, section=section.lower())
    parts = []
    for part in (page_dir / path).parts:
        if part == "..":
            if parts:
                parts.pop()
        elif part != ".":
            parts.append(part)
    relative = "/".join(parts)
    candidate = PurePosixPath(relative)
    if str(candidate.parent) == config.folder and candidate.suffix == ".md" and candidate.stem in names_in_guide:
        return Link(label, page=candidate.stem, section=section.lower())
    if candidate.suffix.lower() in (".png", ".jpg", ".jpeg"):
        return Link(label, url=relative)          # a picture: the renderer ships the file, by its path in the repository
    if not config.web:
        return None
    return Link(label, url=config.web + relative + ("#" + section if section else ""))


def problems(root, config=None, products_list=None):
    """What stops the guide being read, or a picture it names being shipped, as messages; [] when it reads cleanly."""
    try:
        found = read(root, config, products_list)
    except GuideError as error:
        return str(error).split("; ")
    faults = []
    root = Path(root)
    names = {p.name: p for p in found}
    for page in found:
        for picture in sorted({*page.pictures(), *page.row_pictures()}):
            if not (root / picture).is_file():
                faults.append(f"{page.name}: its picture {picture} is missing")
        for link in page.links():
            target = names.get(link.page) if link.page else (page if link.section and not link.url else None)
            if target and link.section and link.section not in target.anchors():
                faults.append(f"{page.name}: its link \"{link.label}\" names #{link.section}, which {target.name} has no heading for")
    return faults
