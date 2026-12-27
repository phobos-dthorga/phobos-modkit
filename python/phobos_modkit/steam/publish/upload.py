"""The owner's uploader: a verified candidate sent to the Workshop, through the running Steam client or Valve's SteamCMD.

Run only on the owner's press or in the owner's own console (the manifest's owner-press, 1.98.0). The Steam client route uses
the client already signed in; SteamCMD takes "+login <account>" and asks for the password and Steam Guard code in its own
prompt. Neither route lets this module see, store or pass a password (steam/publish/senders.py). Agents, tests and continuous
integration never run a real upload: tests pass stand-ins.

Rules, in order: an update with nothing new does nothing; the candidate must verify and match the source, the
catalogue and the operation; new items are created Private; anything wider than Private needs a candidate prepared
from committed work, and making an item Public for the first time needs confirm_public; blockers can be passed only
for a Private upload with acknowledge_hold, and a missing cover never; a create is refused while an earlier one is
unresolved, because a blind retry could make a duplicate. A receipt is written before Steam is asked, and no answer is
taken as proof: receipts end "unverified" until the owner checks the item.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

from ...files import inside, sha256
from ...progress import Progress
from . import editor, gallery, image_tags, notes, older, presence, record_commits, record_shape, senders, stage
from .project import ITEM_ID, PublishError

PENDING, SUBMITTED, CREATED = "pending", "submitted-unverified", "created-unverified"
RECONCILED, NOT_CREATED = "reconciled-submitted", "reconciled-not-created"
OPEN = (PENDING, SUBMITTED)
STEAMCMD_ENV, STEAMCMD_DEFAULT, STEAMCMD_GUIDE = senders.STEAMCMD_ENV, senders.STEAMCMD_DEFAULT, senders.STEAMCMD_GUIDE
ITEM_URL = "https://steamcommunity.com/sharedfiles/filedetails/?id={item}"
# Receipts written by the PowerShell uploader this replaces named visibilities in title case.
VISIBILITY_ALIASES = {"private": "private", "friendsonly": "friends", "friends": "friends", "unlisted": "unlisted",
                      "public": "public"}


def visibility_name(value):
    return VISIBILITY_ALIASES.get(str(value or "private").lower(), "private")


run_steamcmd = senders.run_steamcmd
find_steamcmd = senders.find_steamcmd


@dataclass
class Request:
    mod: str
    operation: str                 # create or update
    visibility: str = None         # default: private for a create; the recorded visibility for an update
    candidate: str = None          # default: the newest candidate for the mod
    steam_user: str = None         # account name only, remembered locally; never a password
    steamcmd: str = None
    acknowledge_hold: bool = False
    confirm_public: bool = False
    what_if: bool = False
    force: bool = False
    via: str = "steamcmd"          # steam (the running Steam client) or steamcmd; the command line defaults to steam
    steam_library: str = None      # the game's steam_api library, when it cannot be found from the install
    new_console: bool = False      # SteamCMD in a console window of its own, for a program


@dataclass
class Job:
    """One upload in progress, as a sender sees it."""
    candidate: Path
    manifest: dict
    operation: str
    visibility: str
    receipt_dir: Path
    started: datetime
    on_created: object = None      # called with the new item's number the moment Steam gives one
    gallery: dict = None           # ordered, prepared gallery plan to include in this same item update


class Speaker:
    """say() for senders: a line for the person, and with progress=True a progress line for a program (progress.py)."""

    def __init__(self, say, progress=None):
        self.say, self.progress = say, progress or Progress()

    def __call__(self, text, progress=False, step=None, of=None):
        if progress:
            self.progress(label=text, step=step, of=of)
            if step is not None:
                return
        self.say(text)


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def read_receipt(folder):
    path = Path(folder) / "receipt.json"
    if not path.is_file():
        raise PublishError(f"No receipt.json in {folder}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def settings(project):
    path = project.path("settings")
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def newest_candidate(project, mod):
    folder = project.staging() / mod
    found = sorted((p for p in folder.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime_ns,
                   reverse=True) if folder.is_dir() else []
    if not found:
        raise PublishError(f"No prepared candidate for {mod}. Prepare one first: steam-publish prepare {mod}")
    return found[0]


def open_creates(project, mod):
    folder = project.path("receipts") / mod
    if not folder.is_dir():
        return []
    return [d for d in sorted(folder.iterdir()) if d.is_dir() and (d / "receipt.json").is_file()
            and read_receipt(d).get("operation") == "create" and read_receipt(d).get("status") in OPEN]


def upload(project, request, say=print, run=run_steamcmd, now=datetime.now, environ=None, sender=None, progress=None,
           records=None):
    """records (1.257.0): None, and the upload commits what it recorded itself when the catalogue asks for it
    (record_commits.py); a list, and each record is added to it for the caller's one commit (update_all, batch.run)."""
    return recorded(project, project.resolve(request.mod), say, now, records, lambda found: _upload(
        project, request, say, run, now, environ, sender, progress, found))


def recorded(project, mod, say, now, records, act):
    """act(records) under the mod's own lock; what it recorded is committed here, unless records is the caller's to commit."""
    before = record_commits.snapshot(project, say) if records is None else None
    found = [] if records is None else records
    with gallery.locked(project, mod):
        receipt_dir = act(found)
    if records is None:
        commit_records(project, before, found, now, say)
    return receipt_dir


def remember(project, saved, remembered):
    """Keeps what a sender asked to remember (a path, an account name; never a password) in the local settings file."""
    if remembered:
        settings_file = project.path("settings")
        settings_file.parent.mkdir(parents=True, exist_ok=True)
        write_json(settings_file, {**saved, **remembered})


def commit_records(project, before, records, now=datetime.now, say=print):
    """One commit, and its push, for the records a run gathered (record_commits.py)."""
    files = [path for _, _, _, written in records for path in written]
    day = now()
    return record_commits.commit(project, before, [r[:3] for r in records], f"{day.day} {day:%b %Y}", say, files)


def _upload(project, request, say=print, run=run_steamcmd, now=datetime.now, environ=None, sender=None, progress=None,
            records=None):
    """Send one mod's candidate. Returns the receipt folder, or None when nothing was sent. sender is a stand-in for tests;
    otherwise request.via chooses one (steam/publish/senders.py). Each version or item ID recorded is added to records as
    (mod, version, visibility, files written besides the catalogue)."""
    records = [] if records is None else records
    environ = os.environ if environ is None else environ
    mod = project.resolve(request.mod)
    operation = request.operation.lower()
    if operation not in ("create", "update"):
        raise PublishError("The operation is create or update")
    item = project.mods[mod]
    gallery_plan = gallery.pending(project, mod, request.via)
    current, version = item.get("itemId"), project.info(mod).version
    recorded = item.get("uploadedVisibility")
    visibility = visibility_name(request.visibility) if request.visibility else (
        recorded if operation == "update" and recorded else "private")

    # 0. Nothing new: another upload would only repeat this version's change note.
    if operation == "update" and current and item.get("uploadedVersion") == version and recorded == visibility \
            and not request.force and gallery_plan is None:
        say(f"{mod} {version} is already on Steam as {visibility}; nothing to upload. Raise the version for a new "
            "release, or force it to send it again. A page changed since goes alone: steam-publish send-page.")
        return None

    # 0b. An item the owner's own Steam client named as gone cannot take an update (1.213.0).
    said = presence.latest(project, mod) if operation == "update" else None
    if said and said["state"] == presence.GONE:
        raise PublishError(f"Your Steam client says {mod}'s item {current} is gone from Steam. Start it over first, so the "
                           "next upload makes a new item.")

    # 1. The candidate: verified, current and matching the requested operation.
    candidate = older.rebuilt(project, request.candidate) if request.candidate else newest_candidate(project, mod)
    manifest = stage.verify(candidate)
    if manifest["mod"] != mod:
        raise PublishError(f"The candidate is for {manifest['mod']}, not {mod}.")
    if manifest["operation"] != operation:
        raise PublishError(f"The candidate is prepared for {manifest['operation']}, not {operation}.")
    if current and not manifest["itemId"]:
        raise PublishError(f"{mod} already has item {current}. Prepare a fresh candidate, which updates it instead of "
                           "creating a duplicate.")
    if manifest["itemId"] and manifest["itemId"] != current:
        raise PublishError("The catalogue's item ID changed since this candidate was prepared. Prepare a fresh one.")
    if current and manifest["uploadedVersion"] != item.get("uploadedVersion"):
        raise PublishError("Another upload was recorded since this candidate was prepared, so its change note is out "
                           "of date. Prepare a fresh candidate.")
    if manifest["version"] != version:
        raise PublishError(f"The candidate is {manifest['version']} but the source is now {version}. Prepare a fresh one.")
    if item.get("uploadedVersion") == version and manifest.get("pageSource") not in (
            None, item.get("uploadedPage"), editor.fingerprint(project.path("page", mod))):
        raise PublishError("The page was changed and sent since this candidate was prepared, so this one would put an older page "
                           "back. Prepare a fresh candidate.")
    newer = [r["name"] for r in stage.requirements(project, mod)[0]
             if r["itemId"] and r["itemId"] not in manifest["requiredItems"]]
    if newer:
        raise PublishError(f"The candidate does not list {', '.join(newer)} as a Required item, and it should now: it was prepared "
                           "before that was known. Prepare a fresh one.")

    # 2. Publication rules.
    blockers = list(manifest["blockers"])
    waivable = [b for b in blockers if (item.get("hold") and b == item["hold"]) or stage.UNPUBLISHED_DEPENDENCY in b]
    if blockers and (visibility != "private" or not request.acknowledge_hold or len(waivable) != len(blockers)):
        raise PublishError("Blocked: " + "; ".join(blockers) + ". Only a Private upload with acknowledge-hold may pass "
                           "holds or unpublished dependencies.")
    if visibility != "private":
        if operation == "create":
            raise PublishError("New items are created Private. Test a subscription, then update with the wider visibility.")
        if manifest["workingTreeDirty"]:
            raise PublishError("The candidate was prepared from uncommitted changes. Commit, then prepare a fresh one.")
        if visibility == "public" and recorded != "public" and not request.confirm_public:
            raise PublishError("Making an item Public needs confirm-public, after a successful private subscription test.")
    if operation == "update" and item.get("uploadedVersion") == version:
        why = f"a visibility change from {recorded}" if recorded != visibility else "force"
        say(f"Warning: {version} is already on Steam; sending it again for {why} adds another change note for it.")
    if operation == "create" and open_creates(project, mod):
        raise PublishError(f"An earlier create for {mod} is unresolved: {open_creates(project, mod)[0]}. Check your "
                           "Workshop items on Steam, then reconcile it with an item ID or as not created. A retry "
                           "could create a duplicate.")
    if manifest["workingTreeDirty"]:
        say("Warning: the candidate was prepared from uncommitted changes; acceptable only for a private test.")

    required = [f"{r['name']} ({r['itemId']})" if r["itemId"] else f"{r['name']} (not published yet)"
                for r in manifest["requiredItemDetails"]]
    say(f"Upload plan: {operation} {mod} {version} as {visibility}")
    say(f"Candidate: {candidate}")
    if manifest["itemId"]:
        say("Item: " + ITEM_URL.format(item=manifest["itemId"]))
    say("Required items: " + ("; ".join(required) or "none"))
    covers = "Change note covers: " + ", ".join(manifest["changeNoteVersions"])
    if manifest["changeNoteOmitted"]:
        covers += " (too long for Steam, so it points to CHANGELOG.md for " + ", ".join(manifest["changeNoteOmitted"]) + ")"
    say(covers)
    if blockers:
        say("Proceeding past (private, acknowledged): " + "; ".join(blockers))
    if manifest.get("imageTag"):
        made_at = manifest.get("imageCommit") or manifest["sourceCommit"]
        say(f"Pictures: the page points them at the tag {manifest['imageTag']}, made at {made_at[:12]} and pushed "
            "before anything is sent, if it is not on the remote yet.")

    saved = settings(project)
    sender = sender or senders.choose(request.via, run, environ=environ, new_console=request.new_console)
    remembered = sender.ready(project, request, saved, environ)
    say(f"Sending with: {'the Steam client' if sender.name == 'steam' else 'SteamCMD'}")
    if request.what_if:
        say("What-if: no receipt written and nothing sent to Steam.")
        return None

    # 2b. The pictures' tag (1.243.0), before the receipt: a tag that can't be made or pushed stops the upload with nothing sent.
    image_tags.ensure(project, manifest, say)

    # 3. The receipt, before contacting Steam. The candidate itself stays untouched.
    remember(project, saved, remembered)
    started = now()
    receipt_dir = inside(project.root, project.path("receipts") / mod /
                         f"{started.strftime('%Y%m%d-%H%M%S')}-{version}-{operation}")
    receipt_dir.mkdir(parents=True)
    receipt = {"schemaVersion": 1, "mod": mod, "version": version, "operation": operation, "visibility": visibility,
               "itemId": manifest["itemId"], "candidate": str(candidate), "sourceCommit": manifest["sourceCommit"],
               "manifestSha256": sha256((candidate / "manifest.json").read_bytes()), "via": sender.name,
               "tags": manifest.get("tags", []), "page": manifest.get("pageSource"), "acknowledgedBlockers": blockers,
               "startedAt": started.astimezone().isoformat(), "status": PENDING}
    if gallery_plan:
        receipt["gallery"] = gallery_plan
    write_json(receipt_dir / "receipt.json", receipt)
    recorded_files = []

    def created(item_id):
        # Kept the moment Steam gives a number, so a failure later never loses the item and a retry updates it.
        receipt["itemId"] = item_id
        write_json(receipt_dir / "receipt.json", receipt)
        recorded_files.extend(stage.record_item_id(project, mod, item_id))
        if gallery_plan:
            # Keep the pictures usable if creation succeeds but the subsequent upload fails.
            gallery_plan["itemId"] = item_id
            gallery.write(project, mod, gallery_plan)

    # 4. Steam, through the chosen sender.
    job = Job(candidate, manifest, operation, visibility, receipt_dir, started, created, gallery_plan)
    outcome = sender.send(job, Speaker(say, progress))
    receipt.update(outcome.fields)
    receipt["senderOk"] = bool(outcome.ok)     # the sender's own word (1.101.0); still not proof
    receipt["finishedAt"] = now().astimezone().isoformat()
    if outcome.ok and gallery_plan:
        gallery.sent(project, mod, gallery_plan, outcome.item_id or current)

    # 5. What Steam said. The sender's word is not proof: receipts stay unverified until the owner looks.
    receipt["status"] = SUBMITTED
    if operation == "create" and outcome.item_id:
        if receipt.get("itemId") != outcome.item_id:
            created(outcome.item_id)
        if outcome.ok:
            stage.record_uploaded_version(project, mod, version, visibility, manifest.get("pageSource"))
            records.append((mod, version, visibility, list(recorded_files)))
            receipt["status"] = CREATED
            say(f"Steam returned item {outcome.item_id}; recorded with version {version} in "
                f"{', '.join(dict.fromkeys(recorded_files + [project.rel(project.catalogue_path)]))}"
                f"{record_commits.suffix(project)}.")
        else:
            records.append((mod, version, "item made, files not sent", list(recorded_files)))
            say(f"Warning: Steam made item {outcome.item_id} (recorded) but the files did not go up. Prepare again and "
                f"upload {mod} with --update.")
    elif operation == "create":
        say(f"Warning: no item ID came back. Check your Workshop items on Steam before anything else, then run: "
            f"steam-publish reconcile \"{receipt_dir}\" --item-id <id>   (or --not-created)")
    elif outcome.ok:
        # The next change note starts after this version. A failed run records nothing, so its versions are
        # described again next time.
        stage.record_uploaded_version(project, mod, version, visibility, manifest.get("pageSource"))
        records.append((mod, version, visibility, []))
        say(f"Recorded version {version} ({visibility}) as uploaded in {project.rel(project.catalogue_path)}"
            f"{record_commits.suffix(project)}.")
    else:
        code = receipt.get("steamCmdExitCode")
        why = f"SteamCMD exited with code {code}" if code is not None else "Steam did not confirm the upload"
        say(f"Warning: {why}; version {version} was not recorded as uploaded. Check the item "
            f"on Steam; if the update did arrive, run: steam-publish reconcile \"{receipt_dir}\" --item-id "
            f"{receipt['itemId']}")
    write_json(receipt_dir / "receipt.json", receipt)
    say(f"Receipt: {receipt_dir}")
    if receipt["itemId"]:
        say("Next: open " + ITEM_URL.format(item=receipt["itemId"]) + " and check the title, description, change "
            "note, cover and visibility. Accept the Workshop legal agreement if Steam asks.")
        if not outcome.sets_extras:
            say("Set Required items (Owner controls > Add/Remove Required Items): " + ("; ".join(required) or "none"))
            if manifest.get("tags"):
                say("Set the item's tags on Steam: " + ", ".join(manifest["tags"]) + " (SteamCMD cannot).")
        for reminder in project.adapter.after_upload(project, mod):
            say(reminder)
    if visibility == "public":
        say(f"After confirming the public item, mark {version} Released with today's date in its changelog, update "
            "the page's Publication status and write the release notes again (or run steam-publish pull).")
    return receipt_dir


def reconcile(project, folder, item_id=None, not_created=False, now=datetime.now, say=print):
    """After an uncertain upload: record the item Steam shows, or that none was created. Returns the new status. What it
    records is committed when the catalogue asks for it (record_commits.py)."""
    folder = Path(folder).resolve()
    before = record_commits.snapshot(project, say)
    written, visibility = [], None
    receipt = read_receipt(folder)
    if receipt.get("status") not in OPEN:
        raise PublishError(f"The receipt is already {receipt.get('status')}.")
    if bool(item_id) == bool(not_created):
        raise PublishError("Give exactly one of --item-id (the item Steam shows) or --not-created.")
    mod = project.resolve(receipt["mod"])
    if item_id:
        if not ITEM_ID.fullmatch(item_id):
            raise PublishError("Item IDs are positive decimal numbers")
        if receipt["operation"] in ("update", "page") and item_id != receipt.get("itemId"):
            raise PublishError(f"This update was for item {receipt.get('itemId')}.")
        if receipt["operation"] == "create":
            written = stage.record_item_id(project, mod, item_id)
        visibility = visibility_name(receipt.get("visibility"))
        if receipt["operation"] == "page":      # 1.344.0: a page sent alone (page_only.py)
            from . import page_only
            page_only.record(project, mod, receipt["version"], visibility, receipt["page"], receipt.get("imageTag"),
                             datetime.fromisoformat(receipt["startedAt"]).date())
            visibility = record_shape.page_words(visibility)
        else:
            stage.record_uploaded_version(project, mod, receipt["version"], visibility, receipt.get("page"))
        receipt.update(itemId=item_id, status=RECONCILED)
    else:
        receipt["status"] = NOT_CREATED
    receipt["reconciledAt"] = now().astimezone().isoformat()
    write_json(folder / "receipt.json", receipt)
    if item_id:
        commit_records(project, before, [(mod, receipt["version"], visibility or "recorded", written)], now, say)
    return receipt["status"]


BUILD_SECONDS = 600   # the longest one build is waited for (1.221.0; agent default): a build stuck on a lock fails, never hangs


def build_command(project, mod, mods=None):
    """The mod's build command (its catalogue entry's "build", else the layout's), if any, with {mod} filled in. A part that
    is exactly "{mods}" becomes the names in mods (default: this mod alone), so one build can serve a whole batch (1.221.0)."""
    command = []
    for part in project.mods[mod].get("build") or project.layout["build"] or ():
        if part == "{mods}":
            command.extend(mods or [mod])
        else:
            command.append(part.format(mod=mod))
    return tuple(command)


def build(project, mod, run=subprocess.run, mods=None, seconds=BUILD_SECONDS):
    """Run the mod's build command, if any, from the repository; mods fills its "{mods}". A build over seconds is stopped."""
    command = build_command(project, mod, mods)
    if not command:
        return False
    # The build's own output goes to standard error (1.105.1), so a program reading --json on standard output still gets
    # one whole answer; progress lines a build writes reach the program there too.
    try:
        done = run(list(command), cwd=project.root, stdout=build_output(), timeout=seconds)
    except subprocess.TimeoutExpired:
        raise PublishError(f"The build for {mod} took over {seconds // 60} minutes and was stopped; no candidate prepared. "
                           "Another build may hold the files: try again once it is done.") from None
    if done.returncode:
        raise PublishError(f"The build failed for {mod}; no candidate prepared.")
    return True


def build_output():
    """Where a build's standard output goes: this process's standard error, when it is a real stream."""
    try:
        sys.stderr.fileno()
        return sys.stderr
    except (AttributeError, OSError, ValueError):
        return subprocess.DEVNULL


def update_all(project, mods=None, say=print, no_build=False, what_if=False, acknowledge_hold=False,
               steam_user=None, steamcmd=None, run=run_steamcmd, build_run=subprocess.run, environ=None, via="steamcmd",
               sender=None, steam_library=None, new_console=False, progress=None):
    """Update only the items whose mod has a newer version than the one last uploaded, dependencies first.

    Each is built (unless no_build), its release notes written, prepared and sent as an update keeping its recorded visibility. Stops at the
    first failure or unrecorded upload. Returns the mods updated."""
    selected = set(project.select(mods)) if mods else None
    rows = [r for r in stage.pending(project) if selected is None or r["mod"] in selected]
    todo = [r for r in rows if r["needsUpload"]]
    for row in rows:
        if not row["itemId"]:
            say(f"Not on the Workshop yet: {row['mod']} {row['version']}. Create it with: steam-publish upload "
                f"{row['mod']} --create")
        elif not row["needsUpload"]:
            say(f"Up to date: {row['mod']} {row['version']} ({row['uploadedVisibility']})"
                + (f". Its page changed: steam-publish send-page {row['mod']}" if row["page"]["waiting"] else ""))
    for row in todo:
        say(f"To update: {row['mod']} {row['uploadedVersion'] or '(no version recorded)'} -> {row['version']}")
    if not todo:
        say("Nothing to update.")
        return []
    if what_if:
        say("What-if: nothing built, prepared or uploaded.")
        return []
    done, built, records = [], set(), []
    before = record_commits.snapshot(project, say)   # before the release notes, so the commit carries them too
    try:
        for row in todo:
            _update_one(project, row, built, records, say, no_build, acknowledge_hold, steam_user, steamcmd, run, build_run,
                        environ, via, sender, steam_library, new_console, progress)
            done.append(f"{row['mod']} {row['version']}")
    finally:
        commit_records(project, before, records, say=say)
    say(f"Updated: {', '.join(done)}."
        + ("" if record_commits.enabled(project) else f" Commit {project.rel(project.catalogue_path)}."))
    return done


def _update_one(project, row, built, records, say, no_build, acknowledge_hold, steam_user, steamcmd, run, build_run, environ,
                via, sender, steam_library, new_console, progress):
    """One mod of update_all: built, its note written, prepared and sent; its record added to records."""
    say(f"--- {row['mod']} {row['version']}")
    command = build_command(project, row["mod"])
    if not no_build and command not in built:      # one command that builds every mod runs once (1.180.0)
        build(project, row["mod"], build_run)
        built.add(command)
    notes.run(project, [row["mod"]], write=True)   # a new version's note is not written yet (1.180.1)
    stage.prepare(project, row["mod"], say)
    upload(project, Request(row["mod"], "update", steam_user=steam_user, steamcmd=steamcmd,
                            acknowledge_hold=acknowledge_hold, via=via, steam_library=steam_library,
                            new_console=new_console), say, run, environ=environ, sender=sender, progress=progress,
           records=records)
    if project.mods[row["mod"]].get("uploadedVersion") != row["version"]:
        raise PublishError(f"{row['mod']} {row['version']} was not recorded as uploaded; check the item on Steam "
                           "before running this again.")

