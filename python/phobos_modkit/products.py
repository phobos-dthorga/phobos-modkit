"""Products: one fixed ID for each mod, tool and program the owner makes, whatever it is called on a page (1.177.0). Game-free.

The owner's choice of 5 Dec 2026, by card ("Yes, a fixed ID each"): a product is known by one ID that never changes, with its
folder, package IDs, changelog, Workshop item and every name it has had, so nothing has to be matched by words. Before this, one mod
went by its folder in one tool, its display name in another, its package ID in a third and its changelog's title in a fourth, and a
rename broke a join without saying so.

Each repository declares its own products in config/products.json; the games list gathers them. An ID is for tools and records and
is never shown to a person, who sees the newest name. Another author's mod is not a product here: it is known as its game knows it,
by its package ID or Workshop item.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re

CONFIG = "config/products.json"
SCHEMA_VERSION = 1
KINDS = ("mod", "tool", "program", "plugin")
_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)+")
_FIELDS = {"id", "kind", "names", "changelog", "folder", "packageIds", "workshopItem", "inRows", "mergedInto", "paths"}


class ProductsError(ValueError):
    """config/products.json could not be read, with the reason in words."""


@dataclass(frozen=True)
class Product:
    id: str
    kind: str
    names: tuple                  # the newest first
    changelog: str                # relative to its repository; where it was, for one that ended
    folder: str = ""              # its mod folder's name, for one that has one
    package_ids: tuple = ()       # the newest first
    workshop_item: str = ""
    in_rows: tuple = ()           # how the test list writes it before a version
    merged_into: str = ""         # the product that took it in, once it has ended
    repository: str = ""
    paths: tuple = ()             # globs of the files it is built from beyond its changelog's folder, such as its source (1.236.0)

    @property
    def name(self):
        return self.names[0]

    def known_as(self):
        """Everything it goes by: its ID, names, folder, package IDs and Workshop item."""
        return [v for v in (self.id, *self.names, self.folder, *self.package_ids, self.workshop_item) if v]


def _words(entry, key, where):
    value = entry.get(key) or []
    value = [value] if isinstance(value, str) else value
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ProductsError(f"{where}: {key} is a list of words")
    return tuple(value)


def _product(entry, number, repository):
    where = f"{CONFIG}, product {number}"
    if not isinstance(entry, dict):
        raise ProductsError(f"{where} is not an object")
    where = f"{CONFIG}, {entry.get('id') or f'product {number}'}"
    unknown = sorted(set(entry) - _FIELDS)
    if unknown:
        raise ProductsError(f"{where} has fields this kit does not know: {', '.join(unknown)}")
    identity, kind = str(entry.get("id") or ""), entry.get("kind")
    if not _ID.fullmatch(identity):
        raise ProductsError(f"{where}: an ID is small letters and numbers in two or more parts, such as rimworld-framework")
    if kind not in KINDS:
        raise ProductsError(f"{where}: kind is one of {', '.join(KINDS)}")
    names = _words(entry, "names", where)
    if not names or not isinstance(entry.get("changelog"), str) or not entry["changelog"]:
        raise ProductsError(f"{where} needs names, the newest first, and a changelog")
    return Product(identity, kind, names, entry["changelog"], str(entry.get("folder") or ""), _words(entry, "packageIds", where),
                   str(entry.get("workshopItem") or ""), _words(entry, "inRows", where), str(entry.get("mergedInto") or ""), repository,
                   _words(entry, "paths", where))


def owns(product, path):
    """Whether a repository path (forward slashes) is one of the product's files (1.236.0): inside its changelog's folder, for a
    product with a folder of its own, or matching one of its `paths`."""
    from .gate.tree import compile_glob
    home = product.changelog.rsplit("/", 1)[0] + "/" if product.folder and "/" in product.changelog else None
    return bool(home and path.startswith(home)) or any(compile_glob(p).match(path) for p in product.paths)


def load(root):
    """A repository's products, in its file's order; none when it declares none. Raises ProductsError for a file that is wrong."""
    root = Path(root).resolve()
    path = root / CONFIG
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise ProductsError(f"{CONFIG} in {root.name} could not be read: {error}") from None
    if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA_VERSION or not isinstance(data.get("products"), list):
        raise ProductsError(f"{CONFIG} in {root.name} needs schemaVersion {SCHEMA_VERSION} and a list of products")
    return [_product(entry, number, root.name) for number, entry in enumerate(data["products"], 1)]


def load_or_none(root):
    """A repository's products, or none when its file is wrong: for a tool whose own answer should not fail over it. The gate's
    `products check` is what says it is wrong."""
    try:
        return load(root)
    except ProductsError:
        return []


def repeated(products):
    """What two products share that only one may have: an ID, a package ID or a Workshop item anywhere; a name or a folder within
    one repository, since two games may each have a mod of the same name."""
    found, seen = [], {}
    for product in products:
        here = product.repository
        claimed = [("ID", "", product.id), *(("package ID", "", v) for v in product.package_ids),
                   *(("name", here, v) for v in product.names)]
        if product.workshop_item:
            claimed.append(("Workshop item", "", product.workshop_item))
        if product.folder:
            claimed.append(("folder", here, product.folder))
        for what, scope, value in claimed:
            other = seen.setdefault((what, scope, value.casefold()), product)
            if other is not product:
                found.append(f"{other.id} and {product.id} share the {what} {value}")
    return found


def problems(root, others=()):
    """What is wrong with a repository's products, in words: something two of them share, a changelog no product has, a product
    whose changelog is missing or titled otherwise, and an ending that names no product. <others>: other repositories' products."""
    from . import changes
    root = Path(root).resolve()
    products = load(root)
    found = repeated([*products, *others])
    known = {p.id for p in (*products, *others)}
    listed = set(changes.changelogs(root))
    for product in products:
        if product.merged_into:
            if product.merged_into not in known:
                found.append(f"{product.id} was merged into {product.merged_into}, which no repository declares")
            continue
        if product.changelog not in listed:
            found.append(f"{product.id}: there is no changelog at {product.changelog}")
            continue
        title = changes.product_name(changes.read_listed(root, product.changelog).title, product.changelog, root)
        if title != product.name:
            found.append(f"{product.id}: its changelog is titled {title}, and its newest name is {product.name}. A new name goes "
                         "first in names; the old one stays after it")
    for path in sorted(listed - {p.changelog for p in products if not p.merged_into}):
        found.append(f"{path} belongs to no product: add one to {CONFIG}")
    return found


def find(products, words):
    """The products known by these words, whatever the case: an ID, a name it has or had, a folder, a package ID or a Workshop item."""
    wanted = " ".join(str(words).split()).casefold()
    return [p for p in products if wanted in {v.casefold() for v in p.known_as()}]


def by_changelog(products):
    """{changelog path: product ID}, ended products included: what a tool that has a changelog puts beside its name."""
    return {p.changelog: p.id for p in products}


def by_folder(products):
    return {p.folder: p.id for p in products if p.folder and not p.merged_into}


def row_names(products):
    """How the test list writes each product, by its newest name: what `versionNames` held before (docs/test-pass.md)."""
    return {p.name: list(p.in_rows) for p in products if p.in_rows and not p.merged_into}


def installed(root, settings=None, environ=None):
    """The version of each of a repository's products installed in its game now, {product ID: version}, from each copy's install
    record or else its own files. Empty where the repository installs nothing, or its game's folder cannot be found."""
    from . import installs
    products = load_or_none(root)
    folders = by_folder(products)
    if not folders:
        return {}
    try:
        place = installs.place(root, settings, environ)
    except (installs.InstallsError, OSError, ValueError):
        return {}
    found = {}
    for folder, identity in folders.items():
        copy = place.installed(folder)
        if not copy.is_dir():
            continue
        record = installs.read_record(copy) or {}
        version = str(record.get("version") or "") or place.game.identity(copy)[1]
        if version:
            found[identity] = version
    return found
