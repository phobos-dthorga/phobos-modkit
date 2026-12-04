"""A plugin's folder into one .dthorgaplugin file, and back; signing it; and vouching for another author.

The same folder always packs to the same bytes, so what was signed can be made again. Signing runs Tauri's own signer, which asks for
the key's password itself: nothing here ever sees a password or keeps a key. **House D'thorga's key is the owner's alone**: agents,
tests and CI never sign with it.
"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from . import form, parts
from .form import Refused

LEFT_OUT = ("__pycache__",)
MOMENT = (1980, 1, 1, 0, 0, 0)      # one moment for every file, the earliest a ZIP can hold: the same content, the same bytes
SIGNER = "tauri"
HOW_TO_SIGN = ("signing needs Tauri's signer, which is free: install Node.js, then `npm install -g @tauri-apps/cli`; or name its tauri.js "
               "with --signer")


def gathered(folder):
    """Every file of a plugin's folder that goes in, by its path in the plugin."""
    folder = Path(folder)
    found = {name: (folder / name).read_bytes() for name in form.READ_BY_PEOPLE if (folder / name).is_file()}
    for top in form.FOLDERS:
        for path in sorted((folder / top).rglob("*")):
            within = path.relative_to(folder)
            if path.is_symlink():
                raise Refused(f"{within.as_posix()} is a link, and a plugin holds only files")
            if not path.is_file() or any(part in LEFT_OUT for part in within.parts):
                continue
            found[within.as_posix()] = path.read_bytes()
    if not found:
        raise Refused(f"{folder} holds nothing to pack: a plugin has {'/, '.join(form.FOLDERS)}/")
    return found


def listed(folder, files):
    """plugin.json with the list of files filled in, checked, and as the bytes that are signed."""
    source = Path(folder) / form.MANIFEST
    if not source.is_file():
        raise Refused(f"{folder} has no {form.MANIFEST}")
    try:
        manifest = json.loads(source.read_text(encoding="utf-8"))
    except ValueError as problem:
        raise Refused(f"{source} can't be read: {problem}") from None
    if not isinstance(manifest, dict):
        raise Refused(f"{source} is not an object")
    if "files" in manifest:
        raise Refused(f"{source} lists its files; leave that out, packing makes the list")
    manifest["files"] = [{"path": path, "size": len(content), "sha256": form.digest(content)}
                         for path, content in sorted(files.items())]
    form.check(manifest)
    _sizes(files)
    parts.check(files)
    content = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if len(content) > form.MAX_MANIFEST:
        raise Refused(f"its {form.MANIFEST} is larger than {form.MAX_MANIFEST // 1024} KB")
    return manifest, content


def _sizes(files):
    for path, content in files.items():
        read_as_text = path.startswith(("themes/", "guide/"))
        if len(content) > (form.MAX_GUIDE if read_as_text else form.MAX_FILE):
            raise Refused(f"{path} is larger than such a file may be")
        if read_as_text:
            try:
                content.decode("utf-8")
            except UnicodeDecodeError:
                raise Refused(f"{path} is not UTF-8 text") from None
    if sum(map(len, files.values())) > form.MAX_EXPANDED:
        raise Refused(f"it is larger than a plugin may be ({form.MAX_EXPANDED // 1024 // 1024} MB)")


def archived(members):
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, content in members:
            entry = zipfile.ZipInfo(path, MOMENT)
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, content)
    return made.getvalue()


def pack(folder, out, key=None, author=None, signer=None, run=subprocess.run):
    """Packs a folder, signed when a key is given; `author` is the card House D'thorga signed for the key's owner."""
    files = gathered(folder)
    manifest, content = listed(folder, files)
    members = [(form.MANIFEST, content)]
    if author and not key:
        raise Refused("an author's card goes with a signed plugin; name the author's own key with --sign")
    if author:
        members.extend(_vouched(author, manifest["id"]))
    if key:
        members.append((form.SIGNATURE, signed(content, key, signer, run)))
    made = archived(members + sorted(files.items()))
    if len(made) > form.MAX_ARCHIVE:
        raise Refused(f"packed, it is larger than a plugin may be ({form.MAX_ARCHIVE // 1024 // 1024} MB)")
    target = Path(out) / f"{manifest['id']}-{manifest['version']}{form.EXTENSION}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(made)
    return manifest, files, target


def unpacked(file):
    """(plugin.json, every file, signed or not) of a packed plugin, checked against its own list."""
    file = Path(file)
    if file.stat().st_size > form.MAX_ARCHIVE:
        raise Refused("it is larger than a plugin may be")
    try:
        with zipfile.ZipFile(file) as archive:
            entries = archive.infolist()
            if sum(entry.file_size for entry in entries) > form.MAX_EXPANDED or len(entries) > form.MAX_FILES + 4:
                raise Refused("it holds more than a plugin may")
            held = {entry.filename: archive.read(entry) for entry in entries}
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as problem:
        raise Refused(f"it is not a plugin ({problem})") from None
    if len(held) != len(entries):
        raise Refused("it holds two files of one name")
    try:
        manifest = json.loads(held.pop(form.MANIFEST).decode("utf-8"))
    except KeyError:
        raise Refused(f"it has no {form.MANIFEST}, so it is not a plugin") from None
    except ValueError as problem:
        raise Refused(f"its {form.MANIFEST} can't be read: {problem}") from None
    signed_now = held.pop(form.SIGNATURE, None) is not None
    for beside in (form.AUTHOR, form.AUTHOR_SIGNATURE):
        held.pop(beside, None)
    form.check(manifest)
    for entry in manifest["files"]:
        content = held.get(entry["path"])
        if content is None or len(content) != entry["size"] or form.digest(content) != entry["sha256"]:
            raise Refused(f"{entry['path']} is missing, or not the file that was packed")
    if len(held) != len(manifest["files"]):
        raise Refused("it holds a file its list doesn't name")
    _sizes(held)
    return manifest, held, signed_now


# ---- Signing ----

def signed(content, key, signer=None, run=subprocess.run):
    """The signature of these bytes, by Tauri's signer, which asks for the key's password on the console."""
    if not Path(key).is_file():
        raise Refused(f"there is no key file {key}")
    with tempfile.TemporaryDirectory() as place:
        file = Path(place) / "content"
        file.write_bytes(content)
        ran = run([*_signer(signer), "signer", "sign", "-f", str(key), str(file)], stdout=subprocess.DEVNULL)
        signature = Path(f"{file}.sig")
        if ran.returncode or not signature.is_file():
            raise Refused("it was not signed; the signer says why above")
        return signature.read_bytes()


def _signer(named):
    if named:
        if not Path(named).is_file():
            raise Refused(f"there is no signer at {named}")
        return ["node", str(named)] if Path(named).suffix == ".js" else [str(named)]
    found = shutil.which(SIGNER)
    if not found:
        raise Refused(HOW_TO_SIGN)
    return [found]


# ---- Vouching for an author ----

def _public(file):
    """The one line of a key maker's .pub file, held to the shape of one."""
    text = Path(file).read_text(encoding="utf-8").strip()
    try:
        inside = base64.b64decode(text, validate=True).decode("utf-8").splitlines()
        sound = len(inside) == 2 and inside[0].startswith("untrusted comment:") and len(base64.b64decode(inside[1], validate=True)) == 42
    except ValueError:
        sound = False
    if not sound:
        raise Refused(f"{file} is not a public key's file (the .pub one the signer wrote beside the private key)")
    return text


def author_card(name, ids, public_file):
    """Who an author is: their name as people see it, what their plugins' ids begin with, and their public key."""
    if not form.line(name, form.MAX_NAME):
        raise Refused(f"the author's name must be one plain line of up to {form.MAX_NAME} characters")
    parts = ids.split(".")
    if not 2 <= len(parts) <= 5 or not all(map(form.word, parts)):
        raise Refused("--ids is what all of their plugins' ids begin with, such as org.example")
    return {"format": form.FORMAT, "name": name, "ids": ids, "public": _public(public_file)}


def authorise(name, ids, public_file, key, out, signer=None, run=subprocess.run):
    """Writes the signed card an author packs with: one file holding the card and House D'thorga's signature of it."""
    content = (json.dumps(author_card(name, ids, public_file), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    signature = signed(content, key, signer, run)
    made = {"card": content.decode("utf-8"), "signature": signature.decode("utf-8").strip()}
    target = Path(out) / f"{ids}.author"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(made, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return target


def _vouched(file, plugin_id):
    try:
        made = json.loads(Path(file).read_text(encoding="utf-8"))
        card, signature = made["card"], made["signature"]
        ids = json.loads(card)["ids"]
    except (ValueError, KeyError, TypeError) as problem:
        raise Refused(f"{file} is not an author's card ({problem})") from None
    if not plugin_id.startswith(f"{ids}."):
        raise Refused(f"that card is for plugins whose ids begin with {ids}., and this is {plugin_id}")
    return [(form.AUTHOR, card.encode("utf-8")), (form.AUTHOR_SIGNATURE, signature.encode("utf-8"))]
