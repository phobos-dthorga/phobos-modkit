"""What a program's Publish page reads and writes (1.99.0, for D'thorga Companion). Game-free.

- `page`: a mod's Workshop page as text, with every problem the checks find, its size and budget, and each picture with the
  repository file it is served from (1.233.0); `--check` checks a text
  without writing; `--write` saves it, only when it has no problems, and with `--expect` only when the page file still holds what
  it held when the editor began (1.340.0).
- `show`: everything one mod's card shows: the change note Steam would get next, the tags and Required items it would set,
  blockers, sizes, the item and what was last sent, whether its page alone waits (1.344.0), and each upload's receipt, newest first.

Reading changes nothing; `--write` writes only the page file.
"""
from __future__ import annotations

import json

from ...files import atomic_write
from . import notes, stage
from .project import PublishError

ITEM_URL = "https://steamcommunity.com/sharedfiles/filedetails/?id={item}"


CARDS_FILE = "cards.json"  # A page's card list for `workshop-cards`, kept beside the page (1.249.0).


def starter(info):
    """A new page's first lines: the three lines every page needs."""
    return (f"[h1]{info.title}[/h1]\n[b]Version:[/b] {info.version}\n"
            "[b]Publication status:[/b] Not published yet\n\nWhat it does, in plain words.\n")


NO_PAGE = "none"  # The fingerprint of a page not written yet.


def fingerprint(path):
    """Sixteen letters and digits that stand for a page file's text, whatever its line endings, or NO_PAGE (1.340.0)."""
    return notes.fingerprint(path.read_text(encoding="utf-8-sig")) if path.is_file() else NO_PAGE


def page_info(project, mod, text=None):
    """The page (or text, when given) with its problems. A missing page is offered as a starter, not written."""
    info = project.info(mod)
    path = project.path("page", mod)
    exists = path.is_file()
    if text is None:
        text = path.read_text(encoding="utf-8-sig") if exists else starter(info)
    text = text.replace("\r\n", "\n")
    return {"mod": mod, "path": project.rel(path), "exists": exists, "text": text, "title": info.title,
            "version": info.version,
            "fingerprint": fingerprint(path),   # 1.340.0: of the file, whatever text is being checked; `--expect` takes it back.
            "bytes": len(text.encode("utf-8")), "budget": project.layout["pageMaxBytes"],
            # 1.243.1: the bytes Steam gets, pictures at their tag; the budget is held to these.
            "sentBytes": len(notes.sent_text(project, mod, info.version, text)[0].encode("utf-8")),
            "problems": notes.page_problems(project, mod, info.title, info.version, text),
            "pictures": notes.page_pictures(project, text),
            # 1.249.0: the page's card list (workshop-cards), the cards.json beside it, for Companion's Pictures tab.
            "cards": project.rel(path.parent / CARDS_FILE) if (path.parent / CARDS_FILE).is_file() else None}


def page_write(project, mod, text, expect=None):
    """Save the page when it has no problems; returns its info. The release notes it feeds are not rewritten here. `expect` is the
    fingerprint the page had when the editor began: a file changed since is never written over."""
    found = page_info(project, mod, text)
    if expect is not None and expect != found["fingerprint"]:
        raise PublishError(f"{mod}: not saved: {found['path']} changed after this text was begun, so saving would write over that "
                           "change. Keep a copy of your text, read the page again and put your change in")
    if found["problems"]:
        raise PublishError(f"{mod}: not saved: " + "; ".join(found["problems"]))
    path = project.path("page", mod)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, found["text"].encode("utf-8"))
    found["exists"] = True
    found["fingerprint"] = fingerprint(path)
    return found


def receipts(project, mod):
    """Each upload's receipt for mod, newest first."""
    folder = project.path("receipts") / mod
    found = []
    for receipt in sorted(folder.glob("*/receipt.json"), reverse=True) if folder.is_dir() else []:
        try:
            data = json.loads(receipt.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        found.append({"folder": receipt.parent.name, **{k: data.get(k) for k in (
            "version", "operation", "visibility", "via", "status", "itemId", "startedAt", "finishedAt", "needsAgreement")}})
    return found


def show(project, mod):
    """One mod's card, read-only. A mod whose package is not ready says why in error and shows the rest."""
    item = project.mods[mod]
    found = {"mod": mod, "itemId": item.get("itemId"), "uploadedVersion": item.get("uploadedVersion"),
             "uploadedVisibility": item.get("uploadedVisibility"), "hold": item.get("hold"),
             "requires": project.requires(mod), "itemUrl": ITEM_URL.format(item=item["itemId"]) if item.get("itemId")
             else None, "receipts": receipts(project, mod), "reminders": project.adapter.after_upload(project, mod)}
    try:
        info = project.info(mod)
        found.update(title=info.title, version=info.version, tags=list(info.tags))
        # 1.344.0: whether its page alone waits, and could go. Read first, since it needs nothing of the mod's package.
        from . import page_only      # here, not at the top: it reads the page's fingerprint from this module
        found["page"] = page_only.card(project, mod)
        manifest, _, _, note = stage.plan(project, mod)
        found.update(operation=manifest["operation"], blockers=manifest["blockers"], sizes=manifest["sizes"],
                     requiredItems=manifest["requiredItemDetails"], changeNote=note,
                     changeNoteVersions=manifest["changeNoteVersions"], changeNoteOmitted=manifest["changeNoteOmitted"],
                     preview=manifest["preview"], files=len(manifest["files"]))
        found["due"] = bool(item.get("itemId")) and item.get("uploadedVersion") != info.version
    except (ValueError, OSError, KeyError, IndexError) as error:
        found["error"] = str(error)
    return found
