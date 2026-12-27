"""The welcome kit's files for an upload or an install (1.244.0; docs/welcome-kit.md): in-game news from the changelog and the
catalogue's upload history, and the setup card's features from the Workshop page, rendered by the game's welcome module
(games/<game>/welcome.py, named by "welcome" in its workshop.json).

They are never committed: `prepare` adds them to the candidate and an install script writes them into the installed copy, so
they are always worked out afresh from what is committed. The upload history is the catalogue's "uploads" list, appended by
record_uploaded_version and filled once from the receipts by backfill. Game-free.
"""
from __future__ import annotations

from datetime import date
import json
import subprocess

from ...welcome import features as features_module
from ...welcome import news
from .project import VERSION, PublishError

SENT = ("submitted-unverified", "created-unverified")   # upload.py's statuses for a receipt Steam answered
WORKSHOP_ITEM = "https://steamcommunity.com/sharedfiles/filedetails/?id={item_id}"
UPLOAD_KEYS = {"version", "date", "visibility", "news"}


def check_uploads(name, uploads):
    """Problems with a mod's upload history, as messages (the catalogue's validation reads them)."""
    if uploads is None:
        return []
    if not isinstance(uploads, list):
        return [f"{name}: uploads must be a list"]
    problems = []
    for upload in uploads:
        if not isinstance(upload, dict) or set(upload) - UPLOAD_KEYS or not VERSION.fullmatch(str(upload.get("version", ""))):
            problems.append(f"{name}: each upload needs a version number, and only {', '.join(sorted(UPLOAD_KEYS))}")
        elif upload.get("news") not in (None, news.ARCHIVE):
            problems.append(f"{name}: an upload's news is archive or left out")
    return problems


def record(item, version, visibility, on=None):
    """Appends an upload to the mod's history unless it is already its last; True when it changed."""
    uploads = item.setdefault("uploads", [])
    if uploads and uploads[-1].get("version") == version:
        return False
    entry = {"version": version, "date": (on or date.today()).isoformat()}
    if visibility:
        entry["visibility"] = visibility
    uploads.append(entry)
    return True


def renderer(project):
    """The game's welcome renderer, only where the catalogue's layout turns the kit on ("welcome": true): a repository that
    publishes with steam-publish and has not chosen it ships what it always has."""
    return getattr(project.adapter, "welcome", None) if project.layout.get("welcome") else None


def history(item, version):
    """The upload history the news is built from. A mod uploaded with no history kept (before 1.244.0, until backfill) has
    its last upload alone, archived, so the past never opens as a page per version; a mod never uploaded has this version as
    its first upload, which carries it alone, as its Steam change note will."""
    if item.get("uploads"):
        return item["uploads"]
    if item.get("uploadedVersion"):
        return [{"version": item["uploadedVersion"], "news": news.ARCHIVE}]
    return [{"version": version}]


def pages(project, mod, version=None):
    """The mod's news pages, oldest first."""
    item, version = project.mods[mod], version or project.info(mod).version
    text = project.path("changelog", mod).read_text(encoding="utf-8-sig")
    try:
        return news.pages(text, history(item, version), version)
    except news.NewsError as error:
        raise PublishError(f"{mod}: {project.rel(project.path('changelog', mod))}: {error}") from None


def features(project, mod):
    """The Workshop page's features; None when the page has no What it does list."""
    path = project.path("page", mod)
    return features_module.features(path.read_text(encoding="utf-8-sig")) if path.is_file() else None


def link(project, mod):
    """The Workshop page's address, only once players can open it."""
    item = project.mods[mod]
    if item.get("itemId") and item.get("uploadedVisibility") == "public":
        return WORKSHOP_ITEM.format(item_id=item["itemId"])
    return None


def generated(project, mod, version=None):
    """{path in the mod: bytes}: every welcome file for the mod, or none when its game has no welcome renderer. A page with no
    What it does list gives no features file (a repository that wants one on every card checks its pages itself)."""
    render = renderer(project)
    if not render:
        return {}
    if hasattr(render, "loads_root") and not render.loads_root(project.path("mod", mod)):
        raise PublishError(f"{mod}: its LoadFolders.xml does not load the mod's root folder, where the welcome files go")
    files = render.render(mod, pages(project, mod, version), features(project, mod) or [], link(project, mod))
    files.update(guide(project, mod))
    return files


def guide(project, mod):
    """The in-game guide's files for the mod (1.265.0; docs/guide.md): the pages of the repository's player guide that it ships,
    as the game's renderer writes them (its workshop.json's "guide" module, 1.265.1). None for a repository with no config/guide.json,
    or a game with no guide renderer."""
    from ... import products
    from ...guide import pages as guide_pages
    write = getattr(getattr(project.adapter, "guide", None), "guide_files", None)
    try:
        config = guide_pages.load_config(project.root)
        if config is None or write is None:
            return {}
        listed = products.load(project.root)
        owner = next((p for p in listed if p.folder == mod), None)
        if owner is None:
            return {}
        return write(owner.id, guide_pages.read(project.root, config, listed), project.root, config.folder)
    except (guide_pages.GuideError, products.ProductsError, OSError) as error:
        raise PublishError(f"{mod}: the in-game guide could not be made: {error}") from None


def last_changed(root, files):
    """The day git last committed one of the files (YYYY-MM-DD), or None: not committed yet, or no git to ask."""
    try:
        done = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%cs", "--", *[str(f) for f in files]],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def first_steps(project, mod, changed=last_changed):
    """How current a mod's first steps are (1.247.0): its files that write them, the day they last changed, and the changelog's
    Added items since, for a look before a release. None for a game whose renderer has no first steps; files [] for a mod
    with none. Steps never committed count as changed today, so nothing comes after them."""
    render = renderer(project)
    find = getattr(render, "first_steps_files", None) if render else None
    if not find:
        return None
    files = find(project.path("mod", mod))
    if not files:
        return {"files": [], "changed": None, "addedSince": []}
    day = changed(project.root, files) or date.today().isoformat()
    text = project.path("changelog", mod).read_text(encoding="utf-8-sig")
    try:
        added = news.added_since(text, day)
    except news.NewsError as error:
        raise PublishError(f"{mod}: {project.rel(project.path('changelog', mod))}: {error}") from None
    return {"files": [project.rel(f) for f in files], "changed": day,
            "addedSince": [{"version": version, "item": item} for version, item in added]}


def summary(project, mod, version=None, changed=last_changed):
    """What a mod's welcome files will hold, for a card: the pages, which open by themselves, the newest headline, the features."""
    if not renderer(project):
        return None
    shown = pages(project, mod, version)
    found = features(project, mod) or []
    newest = shown[-1] if shown else None
    facing = [item for _, items in (newest.sections + newest.modders if newest else []) for item in items
              if news.owner_facing(item)]
    return {"newsPages": len(shown), "opensByItself": [p.version for p in shown if p.major],
            "newest": newest.as_data() if newest else None, "ownerFacing": facing, "features": len(found),
            "groups": sorted({f.group for f in found if f.group}), "firstSteps": first_steps(project, mod, changed)}


def backfill(project, mod):
    """The mod's upload history rebuilt from its receipts (every upload Steam answered), marked archive so none opens by itself,
    merged with any history already kept. Returns (history, added): nothing is saved."""
    folder = project.path("receipts") / mod
    found = {}
    if folder.is_dir():
        for path in sorted(folder.glob("*/receipt.json")):
            try:
                receipt = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if receipt.get("operation") == "page":      # 1.344.0: a page sent alone brings no version, so no news
                continue
            if receipt.get("status") not in SENT or not VERSION.fullmatch(str(receipt.get("version", ""))):
                continue
            entry = {"version": receipt["version"], "date": str(receipt.get("startedAt", ""))[:10] or path.parent.name[:8],
                     "news": news.ARCHIVE}
            if receipt.get("visibility"):
                entry["visibility"] = receipt["visibility"]
            found.setdefault(receipt["version"], entry)
    kept = {u["version"]: u for u in project.mods[mod].get("uploads") or []}
    added = [v for v in found if v not in kept]
    history = sorted({**found, **kept}.values(), key=lambda u: news.version_key(u["version"]))
    return history, added
