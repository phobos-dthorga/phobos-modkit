"""A mod's Workshop page sent again on its own, at the version Steam already has (1.344.0).

The owner's choice by card, 27 Dec 2026: "Teach the kit page-only uploads". That day phobos-rimworld's twelve pages were redone while
nine of its mods were already on Steam at their current versions, and a version is never raised only for its page.

- **What goes**: the description, and nothing else. No title, files, cover, tags, visibility, Required items or change note, so
  players download nothing and no version is announced. Extra gallery pictures keep a send of their own (gallery.py).
- **When**: the mod's version is the one Steam has. A version still to be sent takes its page along, so its page never goes alone.
- **Its pictures** stand at a tag of their own when any changed since the version's tag: that tag's name with -page2, then -page3
  (image_tags.choose). A tag is never moved. With only words changed, the tag already there shows the right pictures and is used.
- **Its record** is the catalogue's "pageUploads" (the version, day, visibility and tag of each), apart from "uploads", which the
  in-game news is built from. "uploadedPage" is the fingerprint of the page text Steam was last sent, by either kind of upload.
- **When the mod's own files changed too** at that version, the page still goes and the plan says so (the owner's card, 27 Dec 2026).

state() only reads and says whether a page waits; plan() makes the text; send() is the owner's press or console alone.
"""
from __future__ import annotations

from datetime import date, datetime
import hashlib
import os

from ...files import inside
from .. import vdf
from . import editor, gallery, image_tags, notes, presence, record_shape, senders, stage, upload
from .project import PublishError

OPERATION = "page"      # a receipt's operation, and a batch row's
SENT_FILE = stage.PAGE_FILE


def recorded_tag(project, mod, version):
    """The tag Steam's page of this version stands at: its last page upload's, else the version's own."""
    for entry in reversed(project.mods[mod].get("pageUploads") or []):
        if entry["version"] == version and entry.get("tag"):
            return entry["tag"]
    return image_tags.tag_name(project, mod, version) if image_tags.enabled(project) else None


def text_at(project, commit, path):
    """A committed file's text at a commit, or None."""
    done = image_tags._git(project, "cat-file", "blob", f"{commit}:{path}", check=False)
    return done.stdout.removeprefix("\ufeff") if not done.returncode else None


def state(project, mod):
    """Whether the page in the repository is another than the one Steam was sent, read from git and the catalogue alone:

    waiting: it is, at the version Steam has, so it can go alone. known: whether that could be told. words: the text changed.
    pictures: the files that changed. tag: what its pictures would stand at. modFiles: the mod's own files changed as well.
    why: in words, when nothing waits."""
    item, version = project.mods[mod], project.info(mod).version
    found = {"waiting": False, "known": True, "words": False, "pictures": [], "tag": None, "modFiles": None, "why": None}
    if not item.get("itemId"):
        return {**found, "why": "It is not on Steam yet: its first upload takes its page along"}
    if item.get("uploadedVersion") != version:
        return {**found, "why": f"{version} is still to be sent, and takes its page along"}
    path = project.path("page", mod)
    if not path.is_file():
        return {**found, "why": f"It has no page at {project.rel(path)}"}
    text = path.read_text(encoding="utf-8-sig")
    pictures = image_tags.picture_paths(project, text)
    sent, tag = item.get("uploadedPage"), recorded_tag(project, mod, version)
    commit = image_tags.local_commit(project, tag) if tag else None
    if commit:
        found["pictures"] = image_tags.changed_pictures(project, commit, "HEAD", pictures)
        found["tag"] = image_tags.choose(project, mod, version, pictures)[0]
        scope = [entry.format(mod=mod) for entry in project.layout["scope"]]
        changed = image_tags._git(project, "diff", "--quiet", commit, "--", *scope, check=False).returncode
        found["modFiles"] = changed == 1
        if sent is None:      # uploaded before 1.344.0: the page as it stood at the version's tag
            before = text_at(project, commit, project.rel(path))
            sent = notes.fingerprint(before) if before is not None else None
    found["words"] = sent is not None and sent != editor.fingerprint(path)
    found["known"] = sent is not None
    found["waiting"] = bool(found["words"] or found["pictures"])
    if not found["waiting"]:
        found["why"] = ("Steam has this page already" if found["known"] else
                        "Nothing here says which page Steam was last sent; it can still be sent alone")
    return found


def plan(project, mod):
    """The page as it would be sent alone, after every check; nothing is written. Its fingerprint is what a yes is for."""
    item, info = project.mods[mod], project.info(mod)
    found = state(project, mod)
    if not item.get("itemId") or item.get("uploadedVersion") != info.version:
        raise PublishError(f"{mod}: its page cannot go alone. {found['why']}.")
    path = project.path("page", mod)
    if not path.is_file():
        raise PublishError(f"{mod}: missing {project.rel(path)}")
    problem = image_tags.not_committed(project, [project.rel(path)])
    if problem:
        raise PublishError(f"{mod}: its page {problem[0]} {problem[1]}. Commit it first.")
    source = path.read_text(encoding="utf-8-sig")
    notes.check_page(project, mod, info.title, info.version, source)
    text, tag = image_tags.pinned_page(project, mod, info.version, source)
    visibility = item.get("uploadedVisibility") or "private"
    text, _ = stage.published_text(text, "", visibility)
    adapter = project.adapter
    footer = adapter.footer(project.path("mod", mod), item, mod) if hasattr(adapter, "footer") else []
    text = stage.with_footer(text, {"footer": footer, "itemId": item["itemId"]})
    size = len(text.encode("utf-8"))
    vdf.limit("Workshop page description", text.encode("utf-8"), vdf.TEXT_MAX_BYTES)
    vdf.quote(text)
    commit = project.commit()
    return {**found, "mod": mod, "title": info.title, "version": info.version, "itemId": item["itemId"], "visibility": visibility,
            "text": text, "bytes": size, "tag": tag, "page": editor.fingerprint(path), "sourceCommit": commit,
            "imageCommit": (image_tags.local_commit(project, tag) or commit) if tag else None,
            "blockers": [item["hold"]] if item.get("hold") else [],
            "fingerprint": hashlib.sha256("\n".join((item["itemId"], visibility, text)).encode("utf-8")).hexdigest()[:16]}


def card(project, mod):
    """state() for a card, with the fingerprint and size of what would go, or the problem that stops it."""
    found = {**state(project, mod), "problem": None, "fingerprint": None, "bytes": None}
    if found["waiting"] or not found["known"]:
        try:
            made = plan(project, mod)
            found.update({key: made[key] for key in ("tag", "fingerprint", "bytes")})
        except (ValueError, OSError) as error:
            found["problem"] = str(error)
    return found


def changed_words(found):
    """What changed, in words: "its words and 3 pictures"."""
    count = len(found["pictures"])
    parts = ["its words"] * bool(found["words"]) + [f"{count} picture{'' if count == 1 else 's'}"] * bool(count)
    return " and ".join(parts) or "nothing this can tell of"


def record(project, mod, version, visibility, page, tag, on=None):
    """Save a page upload in the catalogue: which page Steam has now, and one more entry of the mod's page uploads."""
    item = project.mods[mod]
    if item.get("uploadedVersion") == version:      # a receipt settled late may be of a version since replaced
        item["uploadedPage"] = page
    entry = {"version": version, "date": (on or date.today()).isoformat(), "visibility": visibility}
    if tag:
        entry["tag"] = tag
    item.setdefault("pageUploads", []).append(entry)
    project.save()


def send(project, request, say=print, run=upload.run_steamcmd, now=datetime.now, environ=None, sender=None, progress=None,
         records=None, expect=None):
    """The page alone, on the owner's press or in their console. request is upload.Request with the operation "page". expect: the
    plan's fingerprint the yes was given for. Returns the receipt's folder, or None when nothing was sent."""
    return upload.recorded(project, project.resolve(request.mod), say, now, records, lambda found: _send(
        project, request, say, run, now, environ, sender, progress, found, expect))


def _send(project, request, say, run, now, environ, sender, progress, records, expect):
    environ = os.environ if environ is None else environ
    mod = project.resolve(request.mod)
    said = presence.latest(project, mod)
    if said and said["state"] == presence.GONE:
        raise PublishError(f"Your Steam client says {mod}'s item {project.mods[mod].get('itemId')} is gone from Steam. Start it over "
                           "first; its next upload takes its page along.")
    found = plan(project, mod)
    if expect and expect != found["fingerprint"]:
        raise PublishError(f"{mod}'s page changed since it was shown: nothing was sent. Look at it again, then say yes.")
    version, visibility, tag = found["version"], found["visibility"], found["tag"]
    if found["known"] and not found["waiting"] and not request.force:
        say(f"{mod}: Steam has this page already; nothing to send. Force it to send it again.")
        return None
    if found["blockers"] and (visibility != "private" or not request.acknowledge_hold):
        raise PublishError("Blocked: " + "; ".join(found["blockers"]) + ". Only a Private item's page with acknowledge-hold may pass "
                           "a hold.")
    say(f"Page alone: {mod} {version}, {visibility}. Changed since Steam was last sent it: {changed_words(found)}.")
    say("Item: " + upload.ITEM_URL.format(item=found["itemId"]))
    say("Only the description goes: no files, change note or new version, so players download nothing.")
    if found["modFiles"]:
        say("Note: the mod's own files changed since this version was made too. They stay here until its next version is sent.")
    if found["blockers"]:
        say("Proceeding past (private, acknowledged): " + "; ".join(found["blockers"]))
    if tag:
        say(f"Pictures: the page points them at the tag {tag}, made at {found['imageCommit'][:12]} and pushed before anything is sent, "
            "if it is not on the remote yet.")
    if gallery.pending(project, mod):
        say("Its gallery plan waits: send it on its own, or with the next version.")
    saved = upload.settings(project)
    sender = sender or senders.choose(request.via, run, environ=environ, new_console=request.new_console)
    remembered = sender.ready(project, request, saved, environ)
    say(f"Sending with: {'the Steam client' if sender.name == 'steam' else 'SteamCMD'}")
    if request.what_if:
        say("What-if: no tag made, no receipt written and nothing sent to Steam.")
        return None

    image_tags.ensure(project, {"imageTag": tag, "imageCommit": found["imageCommit"], "sourceCommit": found["sourceCommit"],
                                "mod": mod, "version": version}, say)
    upload.remember(project, saved, remembered)
    started = now()
    receipt_dir = inside(project.root, project.path("receipts") / mod /
                         f"{started.strftime('%Y%m%d-%H%M%S-%f')}-{version}-{OPERATION}")
    receipt_dir.mkdir(parents=True)
    receipt = {"schemaVersion": 1, "mod": mod, "version": version, "operation": OPERATION, "visibility": visibility,
               "itemId": found["itemId"], "sourceCommit": found["sourceCommit"], "page": found["page"], "imageTag": tag,
               "via": sender.name, "acknowledgedBlockers": found["blockers"], "startedAt": started.astimezone().isoformat(),
               "status": upload.PENDING}
    upload.write_json(receipt_dir / "receipt.json", receipt)
    (receipt_dir / SENT_FILE).write_text(found["text"], encoding="utf-8", newline="\n")      # the very words sent

    outcome = sender.send_page(senders.PageJob(found["itemId"], str(project.config["appId"]), found["text"], receipt_dir),
                               upload.Speaker(say, progress))
    receipt.update(outcome.fields)
    receipt.update(senderOk=bool(outcome.ok), finishedAt=now().astimezone().isoformat(), status=upload.SUBMITTED)
    if outcome.ok:
        record(project, mod, version, visibility, found["page"], tag, started.date())
        records.append((mod, version, record_shape.page_words(visibility), []))
        say(f"Recorded the page of {version} ({visibility}) as sent in {project.rel(project.catalogue_path)}.")
    else:
        say(f"Warning: Steam did not confirm the page; it was not recorded as sent. Look at the item on Steam; if the page did "
            f"arrive, run: steam-publish reconcile \"{receipt_dir}\" --item-id {found['itemId']}")
    upload.write_json(receipt_dir / "receipt.json", receipt)
    say(f"Receipt: {receipt_dir}")
    return receipt_dir
