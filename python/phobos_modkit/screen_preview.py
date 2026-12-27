"""screen-preview: our mods' own windows drawn to pictures without the game, and looked over (1.342.0).

    screen-preview list --root REPO                 the scenes a repository has
    screen-preview draw --root REPO [--scene KEY]   draw them, say what changed since the last drawing and what looks wrong

A repository writes its scenes in C# (a window, a tab, what is pointed at or clicked) and names them, with its mods, in
config/screen-previews.json. The mods' own built files run against small stand-ins for the game, so what is drawn is the code
players get. A picture shows layout, words, colours and our own art; only the game shows the game.

Runs only assemblies that lie in the repository. Windows only, and it needs the .NET SDK.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import sys

from . import cache
from . import dotnet_tools
from . import file_lock
from . import native
from .manifest import RUNS
from .report import Bullets, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_WRONG, EXIT_USAGE, EXIT_CANNOT = 0, 1, 2, 3
CONFIG = "config/screen-previews.json"
SCHEMA = 1
CACHE = "screen-preview"
LOCK_WAIT_S, LOCK_STALE_S = 10 * 60, 20 * 60
DRAW_LIMIT_S = 5 * 60
SCALES = ("1", "1.5", "2")
NOT_WINDOWS = "The pictures are drawn with Windows' own drawing library, so this runs on Windows only."

PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <!-- Written by screen-preview for one repository's scenes; never edited, never kept in a repository. -->
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0-windows</TargetFramework>
    <UseWindowsForms>true</UseWindowsForms>
    <Nullable>enable</Nullable>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
    <AssemblyName>scenes</AssemblyName>
    <BaseIntermediateOutputPath>obj/</BaseIntermediateOutputPath>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="Start.cs" />
{compiled}
{linked}
{assemblies}
  </ItemGroup>
</Project>
"""
LIBRARY = """<Project Sdk="Microsoft.NET.Sdk">
  <!-- Written by screen-preview: a library the mods name, with nothing in it. -->
  <PropertyGroup>
    <TargetFramework>net10.0-windows</TargetFramework>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
    <AssemblyName>{name}</AssemblyName>
    <AssemblyVersion>9999.0.0.0</AssemblyVersion>
    <BaseIntermediateOutputPath>obj/</BaseIntermediateOutputPath>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="{source}" />
    <ProjectReference Include="{surface}" />
  </ItemGroup>
</Project>
"""
START = "return Phobos.ModKit.Preview.Runner.Run(args, new {game}(), typeof(Program).Assembly);\n"


# The most pixels, each alone, that still count as Windows drawing the same letters twice [A: 1 was seen; a large screen has more letters].
MOST_STRAYS = 20


class PreviewError(RuntimeError):
    """The scenes could not be built or drawn; the message says why."""


def game_facts(game):
    """What the tool knows of a game, or None where it has no stand-ins for it."""
    path = Path(__file__).parent / "games" / str(game) / "preview.json"
    return json.loads(path.read_text(encoding="utf-8")) if re.fullmatch(r"[a-z0-9-]+", str(game)) and path.is_file() else None


def _inside(root, name):
    """The path a config names, or None when it leaves the repository. A Windows drive leaves it on every system."""
    if PureWindowsPath(name).drive:
        return None
    path = (root / name).resolve()
    return path if path.is_relative_to(root) else None


def read_config(root):
    """(the config with its paths found, None) or (None, why it cannot be used)."""
    root = Path(root).resolve()
    path = root / CONFIG
    if not path.is_file():
        return None, f"{CONFIG} is not there: this repository has no scenes to draw"
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as problem:
        return None, f"{CONFIG} is not JSON: {problem}"
    if not isinstance(found, dict) or found.get("schemaVersion") != SCHEMA:
        return None, f"{CONFIG} needs \"schemaVersion\": {SCHEMA}"
    facts = game_facts(found.get("game"))
    if facts is None:
        return None, f"{CONFIG}: there are no stand-ins for the game \"{found.get('game')}\""
    mods, assemblies = [], []
    for name in found.get("mods") or []:
        folder = _inside(root, name)
        if folder is None or not folder.is_dir():
            return None, f"{CONFIG}: the mod folder {name} is not in this repository"
        mods.append(folder)
    for given in found.get("assemblies") or []:
        name, project = given.get("file"), given.get("project")
        file = _inside(root, name) if isinstance(name, str) else None
        if file is None or file.suffix.lower() != ".dll":
            return None, f"{CONFIG}: {name} is not an assembly inside this repository, and no other is ever run"
        source = _inside(root, project) if isinstance(project, str) else None
        if source is None or not source.is_file():
            return None, f"{CONFIG}: {name} needs the \"project\" it is built from, so it is known to be ours"
        assemblies.append({"file": file, "project": source, "name": name})
    scenes = sorted({p for pattern in found.get("scenes") or [] for p in root.glob(pattern) if p.is_file()})
    if not assemblies or not scenes:
        return None, f"{CONFIG} needs at least one assembly and one scene file"
    return {"root": root, "game": found["game"], "facts": facts, "mods": mods, "assemblies": assemblies, "scenes": scenes}, None


def stale(assembly):
    """What to say of an assembly that is missing or older than its source, or None when it is up to date."""
    if not assembly["file"].is_file():
        return f"{assembly['name']} is not built"
    built = assembly["file"].stat().st_mtime
    folder = assembly["project"].parent
    newer = sum(1 for p in folder.rglob("*.cs") if "obj" not in p.relative_to(folder).parts and p.stat().st_mtime > built)
    return f"{assembly['name']} is older than {newer} of its source files, so the pictures show the code before those changes" if newer else None


def references(package, environ=None, inside="ref"):
    """The newest reference assemblies of a package in NuGet's own folder, where a build of the mod put them."""
    environ = os.environ if environ is None else environ
    home = Path(environ["NUGET_PACKAGES"]) if environ.get("NUGET_PACKAGES") else Path.home() / ".nuget" / "packages"
    kept = [p for p in (home / package).glob(f"*/{inside}/net[0-9]*.0") if p.is_dir()]
    if not kept:
        raise PreviewError(f"The reference assemblies {package} are not in NuGet's folder: build the mod once, which brings them.")
    return max(kept, key=lambda p: ([int(n) for n in re.findall(r"\d+", p.parent.parent.name)], [int(n) for n in re.findall(r"\d+", p.name)]))


def libraries(facts, shapes, environ=None):
    """The assemblies that are blank from end to end, as (name, the file their shapes are read from), where NuGet has them."""
    found = []
    for library in facts.get("libraries", []):
        try:
            folder = references(library["package"], environ, library.get("folder", "ref")) if "package" in library else shapes
        except PreviewError:
            continue
        if (folder / library["file"]).is_file():
            found.append((Path(library["file"]).stem, folder / library["file"]))
    return found


def fingerprint(config):
    """What the built scenes were made from: the kit's own C#, the mods' files, the scenes and where they lie."""
    seen = hashlib.sha256(str(config["root"]).encode("utf-8"))
    kit = sorted(p for p in (native.KIT_ROOT / "dotnet").glob("PhobosModKit.Preview*/*") if p.is_file())
    facts = Path(__file__).parent / "games" / config["game"] / "preview.json"
    for path in [Path(__file__), facts, *kit, *(a["file"] for a in config["assemblies"]), *config["scenes"]]:
        seen.update(str(path).encode("utf-8") + b"\0" + path.read_bytes())
    return seen.hexdigest()


def _run(command, doing, environ=None, cwd=None, limit=None):
    try:
        result = subprocess.run([str(c) for c in command], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL, env=environ, cwd=cwd, timeout=limit, check=False)
    except subprocess.TimeoutExpired:
        raise PreviewError(f"{doing} took over {limit // 60} minutes and was stopped.") from None
    if result.returncode != 0:
        said = (result.stdout or "") + (result.stderr or "")
        faults = sorted({re.sub(r" \[[^\]]*\]$", "", line.strip()) for line in said.splitlines() if ": error " in line})
        raise PreviewError(f"{doing} failed:\n" + ("\n".join(faults[:20]) if faults else said[-2000:]))
    return result.stdout or ""


def build_mods(config):
    """Builds each mod's own project, for a drawing of the source as it stands."""
    for assembly in config["assemblies"]:
        _run(["dotnet", "build", assembly["project"], "-c", "Release", "-v", "q", "--nologo"], f"Building {assembly['project'].name}")


def build(config, folder):
    """The program that draws this repository's scenes, built when anything it is made from changed."""
    program, stamp = folder / "program" / "scenes.exe", folder / "built-from.txt"
    now = fingerprint(config)
    if program.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8") == now:
        return program
    if shutil.which("dotnet") is None:
        raise PreviewError(dotnet_tools.SDK_MISSING.format(purpose="draw the scenes"))
    stamp.unlink(missing_ok=True)
    facts, projects = config["facts"], native.KIT_ROOT / "dotnet"
    if not projects.is_dir():
        raise PreviewError("The stand-ins' source is not here: run this from the kit's own checkout, not from a program that carries the kit.")
    # The kit's own projects build in here too, so two repositories never write over each other's.
    environ = {**os.environ, native.BUILD_ENV: str(folder / "kit")}
    writer, blanks = folder / "blanks-program", folder / "blanks"
    _run(["dotnet", "build", projects / facts["blanks"] / f"{facts['blanks']}.csproj", "-c", "Release", "-o", writer, "-v", "q", "--nologo"],
         "Building the stand-ins", {**environ, native.BUILD_ENV: str(folder / "bare")})
    shapes = references(facts["references"])
    whole = libraries(facts, shapes)
    _run([writer / f"{facts['blanks']}.exe", blanks, "|".join(str(a["file"]) for a in config["assemblies"]),
          "|".join([*(str(shapes / name) for name in facts["provides"]), *(str(file) for _, file in whole)]),
          "|".join(str(writer / name) for name in facts["provides"]), "|".join(name for name, _ in whole)],
         "Writing what the stand-ins lack")
    linked = [projects / facts["standIns"] / f"{facts['standIns']}.csproj"]
    for name, _ in whole:
        place = folder / "libraries" / name
        place.mkdir(parents=True, exist_ok=True)
        (place / f"{name}.csproj").write_text(LIBRARY.format(name=name, source=escape(str(blanks / f"{name}.cs")),
                                                             surface=escape(str(projects / facts["surface"] / f"{facts['surface']}.csproj"))), encoding="utf-8")
        linked.append(place / f"{name}.csproj")
    (folder / "Start.cs").write_text(START.format(game=facts["game"]), encoding="utf-8")
    (folder / "scenes.csproj").write_text(PROJECT.format(
        compiled="\n".join(f'    <Compile Include="{escape(str(p))}" />' for p in config["scenes"]),
        linked="\n".join(f'    <ProjectReference Include="{escape(str(p))}" />' for p in linked),
        assemblies="\n".join(f'    <Reference Include="{escape(a["file"].stem)}"><HintPath>{escape(str(a["file"]))}</HintPath></Reference>'
                             for a in config["assemblies"])), encoding="utf-8")
    _run(["dotnet", "build", folder / "scenes.csproj", "-c", "Release", "-o", folder / "program", "-v", "q", "--nologo",
          f"-p:PreviewBlanks={blanks}"], "Building the scenes", environ)
    stamp.write_text(now, encoding="utf-8")
    return program


def run_scenes(config, folder, program, out, keys=(), scale=1.0, listing=False):
    order, answer = folder / "order.json", folder / "answer.json"
    answer.unlink(missing_ok=True)
    order.write_text(json.dumps({"Root": str(config["root"]), "Out": str(out), "Scale": scale, "List": listing,
                                 "Mods": [str(m) for m in config["mods"]], "Assemblies": [a["file"].stem for a in config["assemblies"]],
                                 "Scenes": list(keys)}), encoding="utf-8")
    _run([program, order, answer], "Drawing the scenes", cwd=folder, limit=DRAW_LIMIT_S)
    return json.loads(answer.read_text(encoding="utf-8"))


def keep_last(out, keys):
    """The last pictures' bytes by scene, so a new one can be told from an old one."""
    return {key: (out / f"{key}.png").read_bytes() for key in keys if (out / f"{key}.png").is_file()}


def only_strays(now, had):
    """
    True when two pictures differ in a few pixels that each stand alone. Windows' own letter drawing gives one now and then on some PCs, from the
    same words twice (seen on GitHub's Windows machine, 27 Dec 2026: 1 pixel of 92,400). Anything that really moved or changed, even one
    digit, has pixels that touch. Without Pillow no two different files are taken for the same.
    """
    try:
        from PIL import Image, ImageChops, UnidentifiedImageError
    except ImportError:
        return False
    try:
        with Image.open(io.BytesIO(now)) as a, Image.open(io.BytesIO(had)) as b:
            if a.size != b.size:
                return False
            marks = None
            for band in ImageChops.difference(a.convert("RGBA"), b.convert("RGBA")).split():
                marks = band if marks is None else ImageChops.lighter(marks, band)
    except UnidentifiedImageError:
        return False
    marks = marks.point(lambda level: 255 if level else 0)
    count = marks.histogram()[255]
    if count > MOST_STRAYS:
        return False
    data, wide = marks.tobytes(), marks.width
    at, places = data.find(255), []
    while at >= 0:
        places.append((at % wide, at // wide))
        at = data.find(255, at + 1)
    return all(max(abs(x - u), abs(y - v)) > 1 for i, (x, y) in enumerate(places) for u, v in places[:i])


def compare(out, scene, last):
    """new, changed or same; a changed scene's last picture goes beside it in before/. One that differs in strays alone keeps the last."""
    file, had = out / f"{scene['Key']}.png", last.get(scene["Key"])
    before = out / "before" / file.name
    if had is None:
        return "new"
    if file.read_bytes() == had:
        return "same"
    if only_strays(file.read_bytes(), had):
        file.write_bytes(had)
        return "same"
    before.parent.mkdir(exist_ok=True)
    before.write_bytes(had)
    return "changed"


FINDING_WORDS = {"no room": "has no room for all its words", "over other words": "lies over", "over a button": "lies over the button"}


def finding_words(finding):
    other = f" \"{finding['Other']}\"" if finding["Other"] else ""
    return f"\"{finding['Words']}\" {FINDING_WORDS.get(finding['Kind'], finding['Kind'])}{other}, at {finding['X']}, {finding['Y']}"


PAGE_STYLE = """:root{color-scheme:dark}body{margin:0;padding:24px;background:#14181c;color:#d8dee4;font:15px/1.5 system-ui,sans-serif}
h1{font-size:22px}h2{font-size:17px;margin:32px 0 4px}small{color:#93a1ad}.pair{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}
figure{margin:8px 0}figcaption{color:#93a1ad;font-size:13px}img{max-width:100%;border:1px solid #2b333b}
.new{color:#7fd38a}.changed{color:#f0b95a}.failed{color:#ff8a7a}ul{margin:4px 0}"""


def page(scenes, out):
    """A dark page of every picture, a changed one beside what it was."""
    parts = [f"<!doctype html><meta charset=\"utf-8\"><title>Screen previews</title><style>{PAGE_STYLE}</style><h1>Screen previews</h1>"
             "<p>Our own drawing code run without the game. Fonts are close, not the same.</p>"]
    for s in scenes:
        state = "failed" if s["Failed"] else s["state"]
        parts.append(f"<h2>{escape(s['Title'])} <small>{escape(s['Key'])}, <span class=\"{state}\">{state}</span></small></h2>")
        if s["Failed"]:
            parts.append(f"<p class=\"failed\">{escape(s['Failed'])}</p>")
            continue
        shown = f"<figure><img src=\"{s['Key']}.png\" alt=\"{escape(s['Title'])}\"><figcaption>Now</figcaption></figure>"
        if s["state"] == "changed":
            shown = f"<figure><img src=\"before/{s['Key']}.png\" alt=\"\"><figcaption>Before</figcaption></figure>" + shown
        parts.append(f"<div class=\"pair\">{shown}</div>")
        wrong = [finding_words(f) for f in s["Findings"]] + s["Said"]
        if wrong:
            parts.append("<ul>" + "".join(f"<li>{escape(w)}</li>" for w in wrong) + "</ul>")
    (out / "index.html").write_text("\n".join(parts) + "\n", encoding="utf-8")


def draw_report(scenes, said, notes, out):
    failed = [s for s in scenes if s["Failed"]]
    wrong = sum(len(s["Findings"]) + len(s["Said"]) for s in scenes)
    title = f"Screen previews: {len(scenes) - len(failed)} drawn"
    title += f", {len(failed)} failed" if failed else ""
    title += f", {wrong} to look at" if wrong else ", nothing looks wrong"
    report = Report(title)
    report.facts += [Fact("Pictures", str(out)), Fact("All on one page", str(out / "index.html"))]
    report.lines += notes
    report.section("Scenes", Table(["Scene", "What it shows", "Size", "Since last time", "To look at"],
                                   [[s["Key"], s["Title"], f"{s['Width']} x {s['Height']}" if not s["Failed"] else "", s["state"],
                                     len(s["Findings"]) + len(s["Said"]) or ""] for s in scenes]))
    if failed:
        report.section("Not drawn", Bullets([f"{s['Key']}: {s['Failed']}" for s in failed]))
    looks = [f"{s['Key']}: {finding_words(f)}" for s in scenes for f in s["Findings"]]
    if looks:
        report.section("What looks wrong", Bullets(looks))
    told = [f"{s['Key']}: {w}" for s in scenes for w in s["Said"]] + [f"as the scenes were read: {w}" for w in said]
    if told:
        report.section("What the code said", Bullets(told))
    blank = [f"{s['Key']}: {', '.join(s['Blanks'])}" for s in scenes if s["Blanks"]]
    if blank:
        report.section("Parts of the game it asked for that give nothing here", Bullets(blank))
    report.section("Limits", Bullets(["A picture shows layout, words, colours and our own art. It is never proof of how a screen behaves in the game.",
                                      "Fonts are close, not the same, so words may be a little wider or narrower; the game's own pictures show as a magenta check."]))
    return report


def _parser():
    p = argparse.ArgumentParser(prog="screen-preview", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)

    def common(s):
        s.add_argument("--root", default=".", help="the repository (default: the current folder)")
        s.add_argument("--build", action="store_true", help="build the mods' own projects first, so the pictures show the source as it stands")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")

    common(sub.add_parser("list", help="the scenes a repository has"))
    draw = sub.add_parser("draw", help="draw the scenes, and say what changed since the last drawing and what looks wrong")
    common(draw)
    draw.add_argument("--scene", action="append", default=[], metavar="KEY", help="draw only this scene; may be given more than once")
    draw.add_argument("--out", help="the folder for the pictures (default: one of the repository's own in the kit's cache)")
    draw.add_argument("--scale", choices=SCALES, default="1", help="how large to draw: 2 shows small print better (default %(default)s)")
    draw.add_argument("--strict", action="store_true", help="exit 1 when anything looks wrong, not only when a scene fails")
    return p


def main(argv=None, out=None, platform=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def answer(report, data, code):
        out.write((envelope_text("screen-preview", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        return code

    config, why = read_config(args.root)
    if config is None:
        return answer(Report("Screen previews: nothing to draw", lines=[why]), {"scenes": [], "problem": why}, EXIT_USAGE)
    if (platform or sys.platform) != "win32":
        return answer(Report("Screen previews: not on this computer", lines=[NOT_WINDOWS]), {"scenes": [], "problem": NOT_WINDOWS}, EXIT_CANNOT)
    root = config["root"]
    folder = cache.folder(CACHE) / f"{root.name}-{hashlib.sha256(str(root).lower().encode('utf-8')).hexdigest()[:8]}"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with file_lock.held(folder / "drawing.lock", LOCK_WAIT_S, LOCK_STALE_S):
            if args.build:
                build_mods(config)
            missing = [a["name"] for a in config["assemblies"] if not a["file"].is_file()]
            if missing:
                raise PreviewError(f"Not built yet: {', '.join(missing)}. Add --build, or build the mod first.")
            notes = [note for a in config["assemblies"] if (note := stale(a))]
            program = build(config, folder)
            if args.report == "list":
                found = run_scenes(config, folder, program, folder, listing=True)["scenes"]
                report = Report(f"Screen previews: {len(found)} scenes", lines=notes)
                report.section("Scenes", Table(["Scene", "What it shows"], [[s["Key"], s["Title"]] for s in found]))
                return answer(report, {"scenes": [{"key": s["Key"], "title": s["Title"]} for s in found]}, EXIT_OK)
            known = {s["Key"] for s in run_scenes(config, folder, program, folder, listing=True)["scenes"]}
            unknown = [key for key in args.scene if key not in known]
            if unknown:
                line = f"No scene is called {', '.join(unknown)}. There are: {', '.join(sorted(known))}."
                return answer(Report("Screen previews: no such scene", lines=[line]), {"scenes": [], "problem": line}, EXIT_USAGE)
            pictures = Path(args.out).resolve() if args.out else folder / "pictures"
            pictures.mkdir(parents=True, exist_ok=True)
            last = keep_last(pictures, args.scene or known)
            drawn = run_scenes(config, folder, program, pictures, args.scene, float(args.scale))
    except PreviewError as problem:
        return answer(Report("Screen previews: could not draw", lines=str(problem).splitlines()), {"scenes": [], "problem": str(problem)}, EXIT_CANNOT)
    except file_lock.LockBusy:
        line = "Another run is drawing this repository's scenes; try again when it ends."
        return answer(Report("Screen previews: busy", lines=[line]), {"scenes": [], "problem": line}, EXIT_CANNOT)
    scenes = drawn["scenes"]
    for scene in scenes:
        scene["state"] = "failed" if scene["Failed"] else compare(pictures, scene, last)
    page(scenes, pictures)
    data = {"folder": str(pictures), "notes": notes, "said": drawn["said"], "scenes": [
        {"key": s["Key"], "title": s["Title"], "file": s["File"], "width": s["Width"], "height": s["Height"], "state": s["state"], "failed": s["Failed"],
         "findings": [{"kind": f["Kind"], "words": f["Words"], "other": f["Other"], "x": f["X"], "y": f["Y"]} for f in s["Findings"]],
         "said": s["Said"], "tips": s["Tips"], "blanks": s["Blanks"]} for s in scenes]}
    wrong = any(s["Failed"] for s in scenes) or args.strict and (drawn["said"] or any(s["Findings"] or s["Said"] for s in scenes))
    return answer(draw_report(scenes, drawn["said"], notes, pictures), data, EXIT_WRONG if wrong else EXIT_OK)


MANIFEST = {"game": None, "parser": _parser, "effect": RUNS,
            "question": "What do our mods' own windows look like, without starting the game?",
            "reports": {"list": {"note": "builds the scenes first, in the kit's cache"},
                        "draw": {"note": "runs the repository's own mod files, and writes pictures only in the kit's cache or the folder named"}}}


if __name__ == "__main__":
    sys.exit(main())
