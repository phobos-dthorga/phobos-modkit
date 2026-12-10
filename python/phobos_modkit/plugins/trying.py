"""Starting a plugin from nothing, and running one of its reports or jobs as the Companion does, before anything is packed or
installed. A job tried here puts nothing in a repository: what it makes stays in the folder named.

**Trying runs the plugin's own program**, as the person who types it: only ever one's own plugin, or one read first.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import zlib

from . import facts, form, packing
from .form import Refused

# What the Companion does itself (phobos-companion `plugin_tools.rs`): the same start, time and environment, so what works here
# works there.
START = ("import runpy, sys\n"
         "program, tools, kit = sys.argv[1:4]\n"
         "sys.path.insert(0, tools)\n"
         "sys.path.append(kit)\n"
         "sys.argv = [program] + sys.argv[4:]\n"
         "runpy.run_path(program, run_name='__main__')\n")
ALWAYS = ("SystemRoot", "SystemDrive", "windir", "TEMP", "TMP", "TMPDIR")
FOR_PROGRAMS = ("PATH", "PATHEXT", "ComSpec", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "HOME",
                # Windows' own program folders (1.231.2): .NET's build tools look them up, and fail without them.
                "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "CommonProgramFiles")
TIME_LIMIT = 5 * 60
MAX_ANSWER = 32 * 1024 * 1024
MAX_INPUT = 64 * 1024
KIT = Path(__file__).resolve().parents[2]


def asked_report(manifest, command, report):
    found = next((one for one in manifest.get("commands", []) if one["name"] == command), None)
    if not found:
        names = ", ".join(one["name"] for one in manifest.get("commands", [])) or "none"
        raise Refused(f"it has no command called {command}; it has: {names}")
    reports = found.get("reports", [])
    declared = next((one for one in reports if one.get("name") == report), None)
    if not declared:
        names = ", ".join(one.get("name") or "(the one without a name)" for one in reports) or "none"
        raise Refused(f"its command {command} has no such report; it has: {names}")
    return found, declared


def context(manifest, companion, repositories=(), games=(), kept=None, said=None, chosen=None):
    """What the tool is told on standard input: only what the plugin asks for, as in the Companion."""
    asks = manifest.get("asks", {})
    if len(json.dumps(said)) > MAX_INPUT:
        raise Refused(f"a page may say at most {MAX_INPUT // 1024} KB to its tool")
    if asks.get("folder") and not kept:
        raise Refused("it keeps files in a folder of its own: name one to try with, with --folder")
    return {"format": 1, "companion": companion, "plugin": {"id": manifest["id"], "version": manifest["version"]},
            "folder": str(Path(kept).resolve()) if asks.get("folder") else None,
            "repositories": list(repositories) if asks.get("repositories") else [],
            "games": list(games) if asks.get("games") else [], "input": said, "settings": settings(manifest, chosen or {}),
            "by_itself": False}


def settings(manifest, chosen):
    """Each setting as it stands, with what was chosen in place of its default; the Companion leaves a folder null until one is picked."""
    declared = {one["name"]: one for one in manifest.get("settings", [])}
    for name, value in chosen.items():
        if name not in declared:
            raise Refused(f"it has no setting called {name}; it has: {', '.join(declared) or 'none'}")
        if not form.fits_setting(declared[name], value):
            raise Refused(f"its setting {name} can't be {value!r}")
    return {name: chosen.get(name, one.get("default")) for name, one in declared.items()}


def joined(manifest, command, report, answer):
    """The facts a report gives for Home or the Atlas, checked as the Companion checks them; None for a report that joins neither."""
    _, declared = asked_report(manifest, command, report)
    return facts.check(declared.get("surface"), answer.get("data"))


def run(folder, manifest, command, report, told, top=None, start=subprocess.run, environ=None):
    """Runs one report and gives its envelope; raises Refused with what the Companion would say."""
    found, declared = asked_report(manifest, command, report)
    arguments = ([report] if report else []) + ["--json"] + (["--top", str(top)] if top and declared.get("top") else [])
    return _answer(folder, manifest, found, arguments, told, TIME_LIMIT, start, environ)


def run_job(folder, manifest, command, job, told, limit=TIME_LIMIT, start=subprocess.run, environ=None):
    """Runs one step of a job, `told["job"]["step"]`: "plan" reads and says what it would do, "do" does it."""
    found, _ = asked_job(manifest, command, job)
    return _answer(folder, manifest, found, [job, told["job"]["step"], "--json"], told, limit, start, environ)


def asked_job(manifest, command, job):
    found = next((one for one in manifest.get("commands", []) if one["name"] == command), None)
    declared = next((one for one in (found or {}).get("jobs", []) if one["name"] == job), None)
    if not declared:
        raise Refused(f"it has no job called {command} {job}")
    return found, declared


def planned(answer, manifest):
    """The plan in a job's answer, checked as the Companion checks it."""
    plan = (answer.get("data") or {}).get("plan")
    if plan is None:
        raise Refused((answer.get("data") or {}).get("refusal") or "it answered with no plan (data.plan)")
    form.check_plan(plan, manifest.get("asks", {}))
    return plan


# ---- Answers of an AI service, stood in for ----

def stand_ins(plan, folder, given=None):
    """The answers a job that asks AI services is handed, made here so trying one sends nothing and costs nothing: a plain picture of
    the size asked, silence of the length, a line of words; or the file named for a request's id in `given`."""
    given = given or {}
    requests = plan.get("requests") or []
    unknown = sorted(set(given) - {request["id"] for request in requests})
    if unknown:
        raise Refused(f"its plan has no request called {', '.join(unknown)}")
    folder, answers = Path(folder).resolve(), []
    for request in requests:
        ending, made_of = STAND_INS[request["makes"]]
        content = Path(given[request["id"]]).read_bytes() if request["id"] in given else made_of(request)
        for attempt in range(1, request.get("tries", 1) + 1):
            folder.mkdir(parents=True, exist_ok=True)
            file = folder / f"{request['id']}-{attempt}.{ending}"
            file.write_bytes(content)
            answer = {"id": request["id"], "try": attempt, "path": str(file)}
            answers.append(answer | ({"text": content.decode("utf-8"), "cut": False} if request["makes"] == "words" else {}))
    return answers


def _words(request):
    return f"This stands in for the answer to {request['id']}. Nothing was asked.".encode("utf-8")


def _picture(request):
    """A PNG of one colour, of the size asked."""
    width, height = request["width"], request["height"]
    rows = zlib.compress((b"\0" + b"\x80\x60\xa0" * width) * height, 9)
    parts = ((b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)), (b"IDAT", rows), (b"IEND", b""))
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(content)) + kind + content + struct.pack(">I", zlib.crc32(kind + content)) for kind, content in parts)


def _sound(request):
    """Silence as an MP3: whole frames of 128 kbit/s and 44.1 kHz, each 1,152 samples with nothing in them."""
    return (b"\xff\xfb\x90\xc4" + bytes(413)) * -(-int(request["seconds"] * 44_100) // 1152)


STAND_INS = {"words": ("txt", _words), "picture": ("png", _picture), "sound": ("mp3", _sound)}


def made(out, plan):
    """What a finished job left in its folder: (files the plan named, named and not made, made and not named)."""
    out = Path(out)
    found = {path.relative_to(out).as_posix() for path in out.rglob("*") if path.is_file()}
    named = {f"{file['repository']}/{file['path']}" for file in plan.get("files") or []}
    return sorted(found & named), sorted(named - found), sorted(found - named)


def _answer(folder, manifest, found, arguments, told, limit, start, environ):
    environ = os.environ if environ is None else environ
    command = found["name"]
    names = ALWAYS + (FOR_PROGRAMS if manifest.get("asks", {}).get("programs") else ())
    environment = {name: environ[name] for name in names if name in environ}
    environment["PHOBOS_MODKIT_PROGRESS"] = "1"
    folder = Path(folder).resolve()
    if told["folder"]:
        Path(told["folder"]).mkdir(parents=True, exist_ok=True)
    try:
        ran = start([sys.executable, "-I", "-B", "-X", "utf8", "-c", START, str(folder / found["program"]), str(folder / "tools"),
                     str(KIT), *arguments], input=json.dumps(told).encode("utf-8"), capture_output=True, cwd=folder, env=environment,
                    timeout=limit)
    except subprocess.TimeoutExpired:
        raise Refused(f"it took longer than {limit} seconds, so it was ended") from None
    said = ran.stderr.decode("utf-8", errors="replace").strip()
    if len(ran.stdout) > MAX_ANSWER:
        raise Refused("it answered with more than any report holds")
    try:
        answer = json.loads(ran.stdout)
    except ValueError:
        raise Refused(f"it did not answer with one JSON envelope on standard output. It ended with {ran.returncode}, and said:\n"
                      f"{said or '(nothing)'}") from None
    if not isinstance(answer, dict) or answer.get("envelope") != 1 or not isinstance(answer.get("report"), dict):
        raise Refused("its answer is not an envelope; make it with phobos_modkit.report.envelope_text")
    if answer.get("tool") != command:
        raise Refused(f"its answer says it is from {answer.get('tool')!r}; the envelope's tool must be the command's name, {command!r}")
    return answer, said


# ---- Starting one ----

TOOL = '''"""What this plugin's one report does, in a sentence."""
import argparse
import json
import sys

from phobos_modkit.report import Bullets, Report, envelope_text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.parse_args()
    told = json.load(sys.stdin)         # what the Companion tells it; see the authors' guide for what is in it
    report = Report("Hello from a plugin")
    report.section("What it was told", Bullets([f"The Companion is {told['companion']}."]))
    print(envelope_text("hello", report, data={"companion": told["companion"]}))


if __name__ == "__main__":
    main()
'''
PAGE = '''<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>{name}</title>
    <!-- Both are the Companion's own, served beside this page: plain looks in the theme's colours, and the door to speak through. -->
    <link rel="stylesheet" href="companion.css" />
    <script src="companion.js"></script>
    <script src="page.js" defer></script>
  </head>
  <body>
    <button type="button" id="ask">Ask its report</button>
    <p id="said" role="status"></p>
  </body>
</html>
'''
SCRIPT = '''"use strict";
const said = document.getElementById("said");

document.getElementById("ask").addEventListener("click", async () => {
  said.textContent = "Asking…";
  try {
    const { data } = await companion.ask("hello");
    // As text, never as HTML: what a plugin shows may be called anything.
    said.textContent = `The Companion is ${data.companion}.`;
  } catch (problem) {
    said.textContent = `That did not work: ${problem.message}`;
  }
});
'''
GUIDE = """---
title: Use {name}
kind: task
words: {name}
---
**One sentence on what it is for.**

1. Open **Reports** and press **Is this plugin working?**
"""
THEMES = "themes/"


def begin(folder, plugin_id, name, author, companion, tool=True, page=False):
    """Writes a small working plugin into a new or empty folder; the files written."""
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise Refused(f"{folder} has something in it already; name a new folder")
    manifest = {"format": form.FORMAT, "id": plugin_id, "name": name, "author": author, "version": "0.1.0",
                "summary": "One line on what it is for.", "companion": {"from": companion}}
    files = {"guide/task-use.md": GUIDE.format(name=name)}
    if tool or page:
        report = {"effect": "reads", "question": "Is this plugin working?", "scope": "machine"}
        manifest["commands"] = [{"name": "hello", "summary": "Says hello.", "program": "tools/hello.py", "reports": [report]}]
        files["tools/hello.py"] = TOOL
    if page:
        manifest["pages"] = [{"name": "main", "title": name[:form.MAX_TITLE].strip(), "file": "pages/index.html"}]
        files |= {"pages/index.html": PAGE.format(name=_text(name)), "pages/page.js": SCRIPT}
    packed = {path: text.encode("utf-8") for path, text in files.items()}
    form.check({**manifest, "files": [{"path": path, "size": len(content), "sha256": form.digest(content)}
                                      for path, content in packed.items()]})
    packed[form.MANIFEST] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    for path, content in packed.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(content)
    return sorted(packed)


def _text(words):
    return words.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def read(place):
    """(folder or None, plugin.json, files, signed) of a plugin's folder, or of a packed file."""
    place = Path(place)
    if place.is_dir():
        files = packing.gathered(place)
        manifest, _ = packing.listed(place, files)
        return place, manifest, files, False
    if not place.is_file():
        raise Refused(f"there is no {place}")
    manifest, files, signed = packing.unpacked(place)
    return None, manifest, files, signed
