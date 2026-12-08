"""An ordered local Workshop gallery plan. Reading/sending Steam is only on the owner's press.

State and prepared pictures live outside the repository, under its resolved kit cache. A plan is tied to an item and
an exact starting gallery; all files are prepared before sending, so the owner can inspect every copy and byte count.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
import urllib.request
from urllib.parse import urlparse

from ... import __version__, cache, file_lock
from ...files import sha256
from .. import client
from . import gallery_images, senders
from .project import PublishError

SCHEMA = 1
DOWNLOAD_BYTES = 32 * 1024 * 1024  # agent safety budget for a retained Steam image


def folder(project, mod):
    return project.cache("gallery") / project.resolve(mod)


@contextmanager
def locked(project, mod):
    path = folder(project, mod)
    path.mkdir(parents=True, exist_ok=True)
    try:
        with file_lock.held(path / "gallery.lock", wait_s=10, stale_s=7200):
            yield
    except file_lock.LockBusy:
        raise PublishError("Another gallery edit or send is running for this mod. Try again after it finishes.") from None


def read(project, mod, allow_old=False):
    path = folder(project, mod) / "gallery.sqlite"
    if not path.exists():
        return {"schema": SCHEMA, "itemId": project.mods[mod].get("itemId"), "base": None, "wanted": None}
    with closing(sqlite3.connect(path)) as db:
        state = json.loads(db.execute("SELECT value FROM state").fetchone()[0])
    if state.get("schema") != SCHEMA:
        raise PublishError("This gallery plan needs a newer version of the tools.")
    if not allow_old and state["itemId"] != project.mods[mod].get("itemId"):
        if state["wanted"] is None:
            return {"schema": SCHEMA, "itemId": project.mods[mod].get("itemId"), "base": None, "wanted": None}
        raise PublishError("The Workshop item number changed. Discard the gallery plan and read the new item first.")
    return state


def write(project, mod, state):
    path = folder(project, mod) / "gallery.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL)")
        db.execute("INSERT OR REPLACE INTO state VALUES (1, ?)", (json.dumps(state),))
        cache.write_meta(db, {"kit_version": __version__, "schema_sha": str(SCHEMA),
                              "source": str(project.root), "item_id": state["itemId"] or ""})


def query(steam, item):
    lib = steam.library
    handle = lib.query_details(steam.ugc, [item])
    if handle == client.QUERY_INVALID:
        raise client.SteamError("Steam refused the gallery query.")
    try:
        if not lib.return_previews(steam.ugc, handle) or not steam._wait(lib.send_query(steam.ugc, handle)):
            raise client.SteamError("Steam did not answer the gallery query.")
        answer = lib.query_result(steam.ugc, handle, 0)
        if not answer or str(answer[0]) != str(item) or answer[1] != client.RESULT_OK:
            raise client.SteamError("Steam did not return this item's gallery. Nothing was changed.")
        return lib.previews(steam.ugc, handle)
    finally:
        lib.release_query(steam.ugc, handle)


def connect(project, named=None, saved=None, environ=None, library=None):
    environ = os.environ if environ is None else environ
    path, _ = senders.library_for(project, named, saved or {}, environ)
    if library is None and (path is None or not path.is_file()):
        raise PublishError("The game's Steam library was not found. Pass --steam-library.")
    lib = (library or client.Library)(path)
    lib.bind_gallery()
    return client.Session(lib, project.config["appId"], environ)


def refresh(project, mod, fetch=None, progress=None, **options):
    state = read(project, mod)
    if state["wanted"] is not None:
        raise PublishError("A gallery plan is waiting. Send or discard it before reading a new starting gallery.")
    if state["itemId"]:
        with connect(project, **options) as steam:
            state["base"] = query(steam, state["itemId"])
    else:
        state["base"] = []
    for position, entry in enumerate(state["base"], 1):
        if entry["type"] != 0:
            continue
        if progress:
            progress(label="Reading gallery pictures", step=position, of=len(state["base"]))
        try:
            data = (fetch or download)(entry["url"])
            entry["picture"] = str(keep_download(project, mod, data))
            entry["pictureSha256"] = sha256(data)
        except (OSError, ValueError) as error:
            entry["pictureError"] = str(error)
    state["readAt"] = datetime.now().astimezone().isoformat()
    write(project, mod, state)
    return state


def prefix(state):
    wanted, base = state["wanted"], state["base"]
    count = 0
    for index, entry in enumerate(wanted or []):
        if index >= len(base or []) or entry.get("index") != index:
            break
        count += 1
    return count


def changes(state):
    if state["wanted"] is None:
        return False
    return prefix(state) != len(state["base"]) or len(state["wanted"]) != len(state["base"])


def download(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise PublishError("Steam returned a gallery image without a plain HTTPS address.")
    with urllib.request.urlopen(url, timeout=30) as response:
        if urlparse(response.url).scheme != "https":
            raise PublishError("The gallery image redirected away from HTTPS.")
        data = response.read(DOWNLOAD_BYTES + 1)
    if len(data) > DOWNLOAD_BYTES:
        raise PublishError("The retained Steam picture exceeds the 32 MiB download budget.")
    return data


def keep_download(project, mod, data):
    kind = gallery_images.image_kind(data)
    if kind is None:
        raise PublishError("Steam's retained picture is not PNG, JPEG or GIF.")
    raw = folder(project, mod) / "downloads" / (sha256(data) + kind)
    raw.parent.mkdir(parents=True, exist_ok=True)
    if not raw.exists() or raw.read_bytes() != data:
        raw.write_bytes(data)
    return raw


def plan(project, mod, entries, fetch=download, prepare=gallery_images.prepare, progress=None, **options):
    state = read(project, mod)
    if state["base"] is None:
        if state["itemId"]:
            raise PublishError("Read the Workshop gallery first: gallery show MOD --refresh.")
        state["base"] = []
    if not isinstance(entries, list):
        raise PublishError("The gallery plan must be a JSON list of {index: N} or {source: PATH} entries.")
    wanted, seen = [], set()
    for position, entry in enumerate(entries, 1):
        if progress:
            progress(label="Preparing gallery pictures", step=position, of=len(entries))
        if not isinstance(entry, dict) or set(entry) not in ({"index"}, {"source"}):
            raise PublishError("Each gallery entry needs only index or source.")
        if "index" in entry:
            index = entry["index"]
            if type(index) is not int or not 0 <= index < len(state["base"]) or index in seen:
                raise PublishError("An existing gallery index is invalid or repeated.")
            seen.add(index)
            wanted.append({"index": index, **state["base"][index]})
        else:
            if not isinstance(entry["source"], str) or not entry["source"]:
                raise PublishError("A picture source must be a file path.")
            wanted.append(prepare(entry["source"], folder(project, mod) / "pictures", **options))
    candidate = {**state, "wanted": wanted}
    candidate.pop("lastPlan", None)
    # Reorder/remove rebuilds the tail. Retained pictures in that tail must have local, viewable copies too.
    for entry in wanted[prefix(candidate):]:
        if "index" in entry:
            if progress:
                progress(label="Preparing a retained Steam picture")
            if entry["type"] != 0:
                raise PublishError("This change would move a video or another non-image preview. Leave it in place; "
                                   "only image galleries can be reordered here.")
            raw = Path(entry["picture"]) if entry.get("picture") else None
            if raw is None or not raw.is_file() or sha256(raw.read_bytes()) != entry.get("pictureSha256"):
                raw = keep_download(project, mod, fetch(entry["url"]))
            entry.update(prepare(raw, folder(project, mod) / "pictures", **options))
    candidate.pop("fingerprint", None)
    candidate["fingerprint"] = sha256(json.dumps(candidate, sort_keys=True).encode())
    write(project, mod, candidate)
    return candidate


def pending(project, mod, via="steam"):
    state = read(project, mod)
    if not changes(state):
        return None
    if via == "steamcmd":
        raise PublishError("SteamCMD cannot send gallery pictures. Choose the Steam client or discard the gallery plan.")
    for entry in state["wanted"][prefix(state):]:
        gallery_images.verify(entry)
    return state


def check(steam, state, item):
    if state["itemId"] and state["itemId"] != str(item):
        raise PublishError("The gallery plan is for a different Workshop item.")
    def identity(rows):
        return [[r[key] for key in ("index", "url", "filename", "type")] for r in rows]
    if identity(query(steam, item)) != identity(state["base"]):
        raise PublishError("The Workshop gallery changed after this plan was made. Nothing was sent. "
                           "Discard the plan, read the gallery again and choose the wanted order.")
    for entry in state["wanted"][prefix(state):]:
        gallery_images.verify(entry)


def apply(steam, handle, state):
    start = prefix(state)
    # Valve indexes the starting previews. Descending order also avoids index shifts in implementations that compact them.
    for index in reversed(range(start, len(state["base"]))):
        if not steam.library.remove_preview(steam.ugc, handle, index):
            raise PublishError(f"Steam refused to remove gallery picture {index}. Nothing was submitted.")
    for entry in state["wanted"][start:]:
        if not steam.library.add_preview(steam.ugc, handle, entry["prepared"]):
            raise PublishError("Steam refused a gallery picture. Nothing was submitted.")


def sent(project, mod, state, item):
    # Consume only the plan actually sent. A later edit must never be cleared by an older send finishing.
    current = read(project, mod, allow_old=True)
    if current.get("fingerprint") != state.get("fingerprint"):
        return
    write(project, mod, {"schema": SCHEMA, "itemId": str(item), "base": None, "wanted": None,
                         "lastSent": datetime.now().astimezone().isoformat(), "lastPlan": state})


def discard(project, mod):
    state = {"schema": SCHEMA, "itemId": project.mods[mod].get("itemId"), "base": None, "wanted": None}
    write(project, mod, state)
    return state


def send(project, mod, via="steam", what_if=False, say=print, now=datetime.now, expect=None, progress=None, **options):
    """Pictures alone: no content, title, description, tags, visibility or uploaded-version writes."""
    from . import upload
    state = pending(project, mod, via)
    if state is None:
        return {"ok": True, "nothingToSend": True}
    if expect and state.get("fingerprint") != expect:
        raise PublishError("The gallery plan changed since it was shown. Read it again before sending.")
    item = project.mods[mod].get("itemId")
    if not item:
        raise PublishError("Create the Workshop item with its first version; its gallery will go with it.")
    if what_if:
        return {"ok": True, "whatIf": True, "plan": state}
    started = now().astimezone()
    receipt_dir = folder(project, mod) / "receipts" / started.strftime("%Y%m%d-%H%M%S-%f")
    receipt_dir.mkdir(parents=True)
    receipt_file = receipt_dir / "receipt.json"
    receipt = {"operation": "gallery", "itemId": item, "plan": state, "status": upload.PENDING,
               "startedAt": started.isoformat(), "senderOk": False}
    upload.write_json(receipt_file, receipt)
    try:
        with connect(project, **options) as steam:
            steam.library.bind_upload()
            check(steam, state, item)
            handle = steam.library.start_update(steam.ugc, project.config["appId"], item)
            apply(steam, handle, state)
            say("Sending gallery pictures through Steam.")
            def tick():
                if progress:
                    status, done, total = steam.library.update_progress(steam.ugc, handle)
                    progress(label=client.UPDATE_STATUS.get(status, "Sending gallery pictures"),
                             step=done if total else None, of=total or None)
            answer = steam.answer(steam.library.submit(steam.ugc, handle, ""), client.SubmitItemUpdateResult,
                                  client.SUBMIT_ITEM_RESULT, client.UPLOAD_SECONDS, tick)
            receipt.update(submitResult=answer.result if answer else None,
                           needsAgreement=bool(answer and answer.needs_agreement),
                           senderOk=bool(answer and answer.result == client.RESULT_OK), status=upload.SUBMITTED)
        if receipt["senderOk"]:
            sent(project, mod, state, item)
    except (client.SteamError, PublishError, OSError) as error:
        receipt["error"] = str(error)
        raise
    finally:
        receipt["finishedAt"] = now().astimezone().isoformat()
        upload.write_json(receipt_file, receipt)
    return {"ok": receipt["senderOk"], "receipt": str(receipt_file), **receipt}
