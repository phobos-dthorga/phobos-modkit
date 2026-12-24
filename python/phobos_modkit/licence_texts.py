"""licence-texts: the licence texts that must travel with a program, gathered from what it was built with (1.320.0).

    licence-texts check --root REPO                                     whether every package has its text; what has none, by name
    licence-texts make  --root REPO --out FOLDER [--folder NAME=PATH]   writes the inventory and every text, for an installer

MIT, BSD, Apache-2.0 and most other licences ask that their text goes with every copy of the work, so a name and a licence's name are
not enough. A repository says in config/licence-texts.json what its program is made of; the packages come from its lock files, and each
text from the package itself, as its author published it. A package with no text is a failure, never a gap.

It gathers what the packages say. It is not legal advice.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
import zipfile

from .manifest import RUNS, WRITES
from .report import Bullets, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_MISSING, EXIT_USAGE = 0, 1, 2
CONFIG = "config/licence-texts.json"
SCHEMA = 1
TEXT_FILE, DATA_FILE = "THIRD_PARTY_LICENCES.txt", "licences.json"
KEPT = "licences"               # beside ready-built tools: what each carries, one file a tool (`programs bundle`)
ADDON_NOTICES = "THIRD_PARTY_NOTICES.txt"
MIT = """Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."""
STANDARD = "Its package names this licence and carries no text of it, so this is the licence's standard text."
BY_ADDRESS = "Its package gives its terms by address alone and carries no text of them."
# Microsoft's Visual Studio packages that give their terms by address alone (read 24 Dec 2026). Any other without a text is refused.
ONLY_AN_ADDRESS = ("Microsoft.VisualStudio.RemoteControl", "Microsoft.VisualStudio.Utilities.Internal")
LICENCE = re.compile(r"(?:.*[-_.])?(?:un)?licen[cs]es?(?:[-_. ].*)?|copying(?:[-_. ].*)?", re.I)
NOTICE = re.compile(r"(?:third[-_ ]?party[-_ ]?)?notices?(?:[-_. ].*)?|copyright(?:[-_. ].*)?", re.I)
NOT_TEXT = re.compile(r"\.(?:rs|js|mjs|cjs|ts|mts|cts|py|pyc|cs|c|h|cpp|json|html?|svg|png|ya?ml|toml|xml|map|css|sh|ps1|dll|exe|tmpl|hbs)$",
                      re.I)
ELSEWHERE = {"node_modules", "tests", "test", "fixtures", "examples", "benches", "docs", "lib", "ref", "analyzers", "target", ".git"}
SKIPPED_RTF = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "listtable", "listoverridetable"}
SECONDS = 15 * 60


class Missing(RuntimeError):
    """Something a program carries has no licence text here."""


@dataclass
class Component:
    """One thing a program carries: whose it is, what it is under, and every text that goes with it."""
    name: str
    version: str = ""
    licence: str = ""
    source: str = ""
    part: str = ""
    note: str = ""
    texts: list = field(default_factory=list)


# ---- Reading a text ----

def _rtf(text):
    """An RTF notice's words, without its groups of fonts, colours and pictures."""
    out, stack, skip, at = [], [], False, 0
    pattern = re.compile(r"\\'([0-9a-f]{2})|\\([a-z]+)(-?\d+)? ?|\\([^a-z])|([{}])|[\r\n]+|(.)", re.I | re.S)
    while at < len(text):
        found = pattern.match(text, at)
        at = found.end()
        byte, word, number, symbol, brace, char = found.groups()
        if brace == "{":
            stack.append(skip)
        elif brace == "}":
            skip = stack.pop() if stack else False
        elif symbol == "*" or word in SKIPPED_RTF:
            skip = True
        elif skip:
            continue
        elif word in ("par", "line", "row", "sect"):
            out.append("\n")
        elif word in ("tab", "cell"):
            out.append("\t")
        elif word == "u" and number:
            out.append(chr(int(number) % 65536))
            at += 1 if text[at:at + 1] == "?" else 0
        elif byte:
            out.append(bytes([int(byte, 16)]).decode("cp1252", "replace"))
        elif symbol and symbol in "\\{}":
            out.append(symbol)
        elif symbol == "~":
            out.append(" ")
        elif char:
            out.append(char)
    return "".join(out)


class _Words(HTMLParser):
    BLOCKS = {"p", "br", "li", "h1", "h2", "h3", "h4", "pre", "div", "tr", "summary"}
    UNSEEN = {"style", "script", "title"}

    def __init__(self):
        super().__init__()
        self.out, self.off = [], 0

    def handle_starttag(self, tag, attrs):
        self.off += tag in self.UNSEEN
        if tag in self.BLOCKS:
            self.out.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        self.off -= tag in self.UNSEEN
        if tag in self.BLOCKS and tag != "li":
            self.out.append("\n")

    def handle_data(self, data):
        if not self.off:
            self.out.append(data)


def words_of(content, name=""):
    """A licence file's words, whatever it was written in."""
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = content.decode("utf-16")
    else:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("cp1252", "replace")
    if text.lstrip().startswith("{\\rtf"):
        text = _rtf(text)
    elif name.lower().endswith((".html", ".htm")):
        reader = _Words()
        reader.feed(text)
        text = "".join(reader.out)
    text = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    return re.sub(r"\n{4,}", "\n\n\n", text).strip("\n")


def texts_in(folder, named=None):
    """(licence texts, notices) in a package's folder, those of what it carries inside it too. `named`: a file it names as its licence."""
    folder = Path(folder)
    named = Path(named).as_posix() if named else None
    licences, notices = [], []
    for path in sorted(folder.rglob("*"), key=lambda p: (len(p.relative_to(folder).parts), p.as_posix().lower())):
        inside = path.relative_to(folder)
        said = inside.as_posix() == named
        if not said and (NOT_TEXT.search(path.name) or ELSEWHERE & {part.lower() for part in inside.parts[:-1]}):
            continue
        into = licences if said or LICENCE.fullmatch(path.name) else notices if NOTICE.fullmatch(path.name) else None
        if into is not None and path.is_file():
            text = words_of(path.read_bytes(), path.name)
            if text:
                into.append(text)
    return licences, notices


def _all(found):
    """Every text of a package, or none when it has notices but no licence: a notice alone is not the licence."""
    licences, notices = found
    return licences + notices if licences else []


# ---- What each kind of build carries ----

def _asked(command, cwd, run):
    program = shutil.which(command[0]) or command[0]
    try:
        ran = run([program, *command[1:]], cwd=str(cwd), capture_output=True, encoding="utf-8", errors="replace",
                  stdin=subprocess.DEVNULL, timeout=SECONDS)
    except OSError as problem:
        raise Missing(f"{command[0]} could not be started: {problem}") from None
    if ran.returncode:
        raise Missing(f"{' '.join(command[:2])} failed in {cwd}: {(ran.stderr or '').strip()[-600:]}")
    return ran.stdout


def cargo(manifest, package, target=None, own=(), run=subprocess.run):
    """Every crate linked into one package of a workspace, from its lock file: not those only tests or build scripts use."""
    manifest = Path(manifest)
    command = ["cargo", "metadata", "--locked", "--format-version", "1", "--manifest-path", str(manifest)]
    said = json.loads(_asked(command + (["--filter-platform", target] if target else []), manifest.parent, run))
    crates = {one["id"]: one for one in said["packages"]}
    nodes = {one["id"]: one for one in said["resolve"]["nodes"]}
    wait = [key for key, one in crates.items() if one["name"] == package and one["source"] is None]
    if not wait:
        raise Missing(f"{manifest} has no package {package}")
    seen = set()
    while wait:
        key = wait.pop()
        if key not in seen:
            seen.add(key)
            wait += [one["pkg"] for one in nodes[key]["deps"] if any(kind["kind"] is None for kind in one["dep_kinds"])]
    found = []
    for one in sorted((crates[key] for key in seen), key=lambda c: (c["name"], c["version"])):
        if one["source"] is None or one["name"] in own:
            continue
        found.append(Component(one["name"], one["version"], one.get("license") or "",
                               f"https://crates.io/crates/{one['name']}/{one['version']}",
                               texts=_all(texts_in(Path(one["manifest_path"]).parent, one.get("license_file")))))
    return found


def rust_library(folder, run=subprocess.run):
    """Rust's own standard library, which every Rust program carries, at the toolchain this folder pins."""
    root = Path(_asked(["rustc", "--print", "sysroot"], folder, run).strip()) / "share" / "doc" / "rust"
    version = _asked(["rustc", "--version"], folder, run).split()[1]
    files = [root / "COPYRIGHT-library.html", root / "licenses" / "MIT.txt", root / "licenses" / "Apache-2.0.txt"]
    return Component("Rust standard library", version, "MIT OR Apache-2.0", "https://github.com/rust-lang/rust",
                     texts=[words_of(f.read_bytes(), f.name) for f in files] if all(f.is_file() for f in files) else [])


def npm(folder, left_out=()):
    """Every package a web build may bundle, from package-lock.json: not those only its tools and tests use."""
    folder = Path(folder)
    locked = json.loads((folder / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    found = {}
    for place, one in sorted(locked.items()):
        name = one.get("name") or place.rpartition("node_modules/")[2]
        if not place or one.get("dev") or one.get("devOptional") or name in left_out:
            continue
        if not (folder / place).is_dir():
            if one.get("optional"):
                continue            # a build for another system, which npm did not install and nothing here carries
            raise Missing(f"{place} is not installed: run npm ci first")
        if (name, one["version"]) not in found:
            found[name, one["version"]] = Component(name, one["version"], one.get("license") or "",
                                                    f"https://www.npmjs.com/package/{name}/v/{one['version']}",
                                                    texts=_all(texts_in(folder / place)))
    return list(found.values())


def _nuspec(folder):
    root = ElementTree.fromstring(next(Path(folder).glob("*.nuspec")).read_bytes())
    said = {}
    for one in root.iter():
        key = one.tag.rpartition("}")[2]
        if key in ("id", "version", "authors", "copyright", "license", "licenseUrl") and key not in said:
            said[key] = (one.text or "").strip()
            if key == "license":
                said["kind"] = one.get("type")
    return said


def nuget(folder):
    """One package as NuGet restored it."""
    said = _nuspec(folder)
    expression = said.get("license") if said.get("kind") == "expression" else ""
    licences, notices = texts_in(folder, said.get("license") if said.get("kind") == "file" else None)
    note = ""
    if not licences and expression == "MIT":
        holder = said.get("copyright") or f"Copyright (c) {said.get('authors', '')}"
        licences, note = [f"MIT License\n\n{holder}\n\n{MIT}"], STANDARD
    elif not licences and said["id"] in ONLY_AN_ADDRESS and said.get("licenseUrl"):
        licences, note = [f"{said['id']}\n{said.get('copyright', '')}\nIts terms: {said['licenseUrl']}"], BY_ADDRESS
    return Component(said["id"], said["version"], expression or "its own terms, in its text",
                     f"https://www.nuget.org/packages/{said['id']}/{said['version']}", note=note, texts=_all((licences, notices)))


def nuget_folder(run=subprocess.run):
    said = _asked(["dotnet", "nuget", "locals", "global-packages", "--list"], Path.cwd(), run)
    return Path(said.partition("global-packages:")[2].strip())


def app_host(program=None):
    """The small program .NET puts in front of a tool's own assembly: Microsoft's, from the SDK that built it."""
    program = program or shutil.which("dotnet")
    root = Path(program).resolve().parent if program else Path("dotnet")
    files = [root / "LICENSE.txt", root / "ThirdPartyNotices.txt"]
    return Component(".NET app host", "", "Microsoft's own terms, in its text", "https://dotnet.microsoft.com",
                     texts=[words_of(f.read_bytes(), f.name) for f in files] if all(f.is_file() for f in files) else [])


def dotnet(folder, packages, host=app_host):
    """What a published .NET tool carries beside our own assembly, from the list the build itself wrote (`*.deps.json`)."""
    found = {}
    for listed in sorted(Path(folder).glob("*.deps.json")):
        for key, one in json.loads(listed.read_text(encoding="utf-8"))["libraries"].items():
            if one["type"] == "package":
                found[key] = nuget(Path(packages) / one["path"])
    return [*(found[key] for key in sorted(found)), host()]


def extension(vsix, assets):
    """What a Visual Studio add-on carries: each assembly in it that a restored package holds (`project.assets.json`)."""
    said = json.loads(Path(assets).read_text(encoding="utf-8"))
    holds = {}
    for one in said["libraries"].values():
        if one["type"] == "package":
            for file in one["files"]:
                name = file.rpartition("/")[2].lower()
                if name.endswith(".dll") and (name not in holds or one["path"].split("/")[0] == name.removesuffix(".dll")):
                    holds[name] = one["path"]       # the package named for the assembly, where several hold a copy
    with zipfile.ZipFile(vsix) as held:
        names = {name.rpartition("/")[2].lower() for name in held.namelist() if name.lower().endswith(".dll")}
    names.discard(Path(said["project"]["restore"]["projectPath"]).stem.lower() + ".dll")
    unknown = sorted(name for name in names if name not in holds)
    if unknown:
        raise Missing(f"{Path(vsix).name} carries {', '.join(unknown)}, which no restored package holds")
    roots = [Path(root) for root in said["packageFolders"]]
    return [nuget(next(root / place for root in roots if (root / place).is_dir())) for place in sorted({holds[name] for name in names})]


def wheels(folder):
    """Python packages unpacked into a folder, each with the licence files its wheel carries."""
    found = []
    for info in sorted(Path(folder).glob("*.dist-info")):
        said = {}
        for line in (info / "METADATA").read_text(encoding="utf-8").split("\n\n")[0].splitlines():
            key, _, value = line.partition(": ")
            said.setdefault(key, value)
        found.append(Component(said["Name"], said["Version"], said.get("License-Expression") or said.get("License") or "",
                               f"https://pypi.org/project/{said['Name']}/{said['Version']}/", texts=_all(texts_in(info))))
    return found


def addons(folder):
    """The editor add-ons in a folder, each with the notices inside it."""
    found = []
    for path in sorted(Path(folder).glob("*.vsix")):
        with zipfile.ZipFile(path) as held:
            texts = [words_of(held.read(name), name) for name in held.namelist() if name.rpartition("/")[2] == ADDON_NOTICES]
        found.append(Component(f"What {path.stem} carries", "", "each named in its text", note="The same text is inside the add-on.",
                               texts=texts))
    return found


# ---- Keeping, joining and writing ----

def lacking(components):
    return [f"{one.name} {one.version}".strip() for one in components if not any(text.strip() for text in one.texts)]


def whole(components, what):
    """The components, or a refusal that names each one with no text."""
    gone = lacking(components)
    if gone:
        raise Missing(f"{what}: no licence text for {', '.join(gone)}")
    return components


def once(components):
    """Each thing once in each part, though two tools carry it."""
    found = {}
    for one in components:
        found.setdefault((one.part, one.name, one.version), one)
    return list(found.values())


def as_data(components):
    """The inventory, each different text once: `texts` in a component are places in the list of texts."""
    texts, at, listed = [], {}, []
    for one in components:
        places = []
        for text in one.texts:
            place = at.setdefault(" ".join(text.split()), len(texts))
            if place == len(texts):
                texts.append(text)
            if place not in places:
                places.append(place)
        listed.append({**asdict(one), "texts": places})
    return {"version": SCHEMA, "components": listed, "texts": texts}


def from_data(data):
    return [Component(**{**one, "texts": [data["texts"][place] for place in one["texts"]]}) for one in data["components"]]


def as_text(title, components):
    """The same as one page of plain text: what is carried, then every text with the names it goes with."""
    data = as_data(components)
    out = [title, "=" * len(title), "", "What this carries that others made, and the licence each came with. The numbers in brackets are where the",
           "texts are, below."]
    part = None
    for one in data["components"]:
        if one["part"] != part:
            part = one["part"]
            out += ["", part, "-" * len(part)] if part else [""]
        out.append(f"{(one['name'] + ' ' + one['version']).strip()}: {one['licence'] or 'its text says'} "
                   f"[{', '.join(str(place + 1) for place in one['texts'])}]")
        out += [f"    {one[key]}" for key in ("source", "note") if one[key]]
    for place, text in enumerate(data["texts"]):
        names = [f"{one['name']} {one['version']}".strip() for one in data["components"] if place in one["texts"]]
        out += ["", "=" * 100, f"[{place + 1}] {', '.join(names)}", "=" * 100, "", text]
    return "\n".join(out) + "\n"


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def keep_for_tools(out, crates, tools, root, run=subprocess.run):
    """Beside ready-built tools (`programs bundle`), what each carries: `licences/<tool>.json`. Refused when a text is missing."""
    out = Path(out)
    shutil.rmtree(out / KEPT, ignore_errors=True)
    made = {name: [*cargo(Path(root) / "Cargo.toml", name, run=run), rust_library(root, run)] for name in crates}
    packages = nuget_folder(run) if tools else None
    made |= {name: dotnet(out / name, packages) for name in tools}
    for name, components in made.items():
        write_json(out / KEPT / f"{name}.json", as_data(whole(components, name)))


def kept(folder, tool="*"):
    """What `keep_for_tools` wrote, for one tool or all of them."""
    return once(one for path in sorted((Path(folder) / KEPT).glob(f"{tool}.json"))
                for one in from_data(json.loads(path.read_text(encoding="utf-8"))))


# ---- A repository's program ----

def read_config(root):
    path = Path(root) / CONFIG
    try:
        said = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise ValueError(f"{CONFIG} is not there") from None
    except ValueError as problem:
        raise ValueError(f"{CONFIG} is not JSON: {problem}") from None
    if said.get("schemaVersion") != SCHEMA or not isinstance(said.get("parts"), list) or not isinstance(said.get("title"), str):
        raise ValueError(f"{CONFIG} needs schemaVersion {SCHEMA}, a title and a list of parts")
    return said


def _made(part, place, run):
    kind = part["kind"]
    if kind == "cargo":
        return [*cargo(place, part["package"], part.get("target"), part.get("own", ()), run), rust_library(place.parent, run)]
    if kind == "npm":
        return npm(place, part.get("leftOut", ()))
    if kind == "given":
        return [Component(row["name"], row.get("version", ""), row["licence"], row.get("source", ""), note=row.get("note", ""),
                          texts=[words_of((place / name).read_bytes(), name) for name in row["files"]]) for row in part["components"]]
    if kind in ("wheels", "tools", "addons"):
        return {"wheels": wheels, "tools": kept, "addons": addons}[kind](place)
    raise ValueError(f"{CONFIG}: {part['name']} is of an unknown kind, {kind!r}")


def gather(root, config, folders, run=subprocess.run):
    """(components, the parts skipped because the folder they are read from was not given)."""
    root = Path(root)
    found, skipped, texts = [], [], config.get("texts", {})
    for part in config["parts"]:
        named = part.get("folder")
        if named and named not in folders:
            skipped.append(f"{part['name']} (needs --folder {named}=PATH)")
            continue
        place = (Path(folders[named]) if named else root) / part.get("path", "")
        made = _made(part, place, run)
        if not made:
            raise Missing(f"{part['name']}: nothing was found at {place}")
        for one in made:
            one.part = part["name"]
            row = texts.get(one.name, {})
            one.licence = one.licence or row.get("licence", "")
            if "file" in row and not one.texts:
                one.texts, one.note = [words_of((root / row["file"]).read_bytes(), row["file"])], row.get("note", "")
        found += made
    return once(found), skipped


def _parser():
    p = argparse.ArgumentParser(prog="licence-texts", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    for name, words in (("check", "whether everything the program carries has its licence text; fails, by name, when one has none"),
                        ("make", "writes the inventory and every text into a folder, for the installer to carry")):
        s = sub.add_parser(name, help=words)
        s.add_argument("--root", default=".", help="the repository (default: the current folder)")
        s.add_argument("--folder", action="append", default=[], metavar="NAME=PATH",
                       help="where a folder the config names is, such as the installer's runtime (repeatable)")
        if name == "make":
            s.add_argument("--out", required=True, help="the folder to write the two files into")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, run=subprocess.run):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root).resolve()
    data, code = {"components": 0, "texts": 0, "lacking": [], "skipped": []}, EXIT_OK
    try:
        folders = dict(one.split("=", 1) for one in args.folder)
        config = read_config(root)
        components, skipped = gather(root, config, folders, run)
        if args.report == "make" and skipped:
            raise Missing(f"not read, so nothing was written: {'; '.join(skipped)}")
        gone, held = lacking(components), as_data(components)
        data = {"components": len(components), "texts": len(held["texts"]), "lacking": gone, "skipped": skipped}
        report = Report(f"Licence texts: {len(gone)} missing" if gone else f"Licence texts: all {len(components)} have theirs")
        report.section("What is carried", Table(["Part", "Things"], [
            [part["name"], str(sum(one.part == part["name"] for one in components))] for part in config["parts"]]))
        if gone:
            code = EXIT_MISSING
            report.section("No text", Bullets(gone))
            report.lines.append("Find each one's licence file where its author publishes it, keep it in the repository, and name it "
                                f"under \"texts\" in {CONFIG}.")
        elif args.report == "make":
            folder = Path(args.out)
            write_json(folder / DATA_FILE, held)
            (folder / TEXT_FILE).write_text(as_text(config["title"], components), encoding="utf-8", newline="\n")
            report.facts.append(Fact("Written to", str(folder)))
        if skipped:
            report.section("Not read here", Bullets(skipped))
    except Missing as problem:
        code, report = EXIT_MISSING, Report("Licence texts: not complete", lines=[str(problem)])
    except (ValueError, KeyError, OSError) as problem:
        code, report = EXIT_USAGE, Report("Licence texts: could not be read", lines=[str(problem)])
    out.write((envelope_text("licence-texts", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": RUNS,
            "question": "Does everything a program carries have its licence text?",
            "reports": {"check": {"note": "runs cargo to read the lock file, which may fetch a crate; exits 1 when a text is missing; "
                                          "a repository's gate step"},
                        "make": {"effect": WRITES, "note": "writes only the two files, into the folder named"}}}


if __name__ == "__main__":
    sys.exit(main())
