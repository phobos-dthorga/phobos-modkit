"""What an installer carries so the language server runs on a PC with no Python of its own (1.198.0, docs/editors.md, "Ready to
install"): the pinned wheels pygls needs, unpacked into a site folder, and both editor add-ons, built, with a list saying what each
is. D'thorga Companion's installer calls it (`lsp runtime --into <runtime>`) beside `game-tools split`.

It also reads the file Companion writes for the add-ons, `editors/runtime.json` in Companion's folder: where Companion's own Python
and kit are, so an add-on on a stranger's PC can start the server with them.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

from .. import licence_texts
from ..native import build_dir

WHEELS_FILE = Path(__file__).with_name("wheels.json")
SITE = "site"                  # the wheels, unpacked: the portable Python's ._pth names ..\site
EDITORS = "editors"            # the add-ons' files and their list
LIST = "editors.json"
RUNTIME = "runtime.json"       # what Companion writes for the add-ons, in its own editors folder
RUNTIME_VERSION = 1
USER_AGENT = "phobos-modkit"   # a generic client name: nothing personal
TIMEOUT_SECONDS = 60
HEX64 = re.compile(r"^[0-9a-f]{64}$")

KIT = Path(__file__).resolve().parents[3]          # the kit's repository: python/phobos_modkit/lsp -> the root
VSCODE = KIT / "editors" / "vscode"
VISUAL_STUDIO = KIT / "editors" / "visualstudio"


class RuntimeProblem(RuntimeError):
    """Something an installer must not carry: a wheel that failed its checksum, an add-on that did not build."""


def wheels(path=WHEELS_FILE):
    """The pinned wheels, each checked for shape: a PyPI file address over https and a sha256."""
    said = json.loads(Path(path).read_text(encoding="utf-8"))
    if said.get("version") != 1:
        raise RuntimeProblem(f"{path}: version {said.get('version')!r} is not 1")
    found = []
    for row in said.get("wheels", []):
        url, digest = row.get("url", ""), row.get("sha256", "")
        if not url.startswith("https://files.pythonhosted.org/") or not url.endswith(".whl"):
            raise RuntimeProblem(f"{row.get('name')}: {url!r} is not a wheel on PyPI's file host")
        if not HEX64.match(digest):
            raise RuntimeProblem(f"{row.get('name')}: {digest!r} is not a sha256")
        found.append(row)
    return found


def _download(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer:
            return answer.read()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RuntimeProblem(f"PyPI could not be reached for {url}: {error}") from None


def fetch(rows, cache, get=_download):
    """Each wheel's file in the cache folder, downloaded once; a copy whose checksum differs is refused and fetched again."""
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    files = []
    for row in rows:
        file = cache / row["url"].rsplit("/", 1)[1]
        if not (file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == row["sha256"]):
            body = get(row["url"])
            found = hashlib.sha256(body).hexdigest()
            if found != row["sha256"]:
                raise RuntimeProblem(f"{row['name']} {row['version']}: the download's sha256 is {found}, not the pinned "
                                    f"{row['sha256']}: refused, nothing was unpacked")
            file.write_bytes(body)
        files.append(file)
    return files


def unpack(files, site):
    """Each wheel unpacked into the site folder, as pip would lay a pure-Python wheel out; a name that would leave the folder is
    refused."""
    site = Path(site)
    site.mkdir(parents=True, exist_ok=True)
    root = site.resolve()
    for file in files:
        with zipfile.ZipFile(file) as wheel:
            for name in wheel.namelist():
                target = (site / name).resolve()
                if root not in target.parents and target != root:
                    raise RuntimeProblem(f"{file.name}: {name!r} would land outside {site}")
            wheel.extractall(site)
    return site


def _run(command, cwd, env=None):
    executable = shutil.which(command[0]) or command[0]
    done = subprocess.run([executable, *command[1:]], cwd=cwd, env=env, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise RuntimeProblem(f"{' '.join(command)} failed in {cwd} (exit {done.returncode})")


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_vscode():
    """The VS Code add-on's .vsix, built by its own build script (Node.js and npm)."""
    _run([sys.executable, str(VSCODE / "build.py")], cwd=VSCODE)
    version = json.loads((VSCODE / "package.json").read_text(encoding="utf-8"))["version"]
    built = build_dir() / "editors" / f"dthorga-editor-link-{version}.vsix"
    if not built.is_file():
        raise RuntimeProblem(f"the VS Code add-on built, but {built} is not there")
    return built, version


def build_visual_studio():
    """The Visual Studio add-on's .vsix (the .NET SDK), into the same build folder its Directory.Build.props names."""
    env = {**os.environ, "PHOBOS_MODKIT_BUILD": str(build_dir())}
    build = ["dotnet", "build", "-c", "Release", "--nologo"]
    notices = build_dir() / "editors" / "visualstudio" / licence_texts.ADDON_NOTICES
    notices.unlink(missing_ok=True)
    _run(build, cwd=VISUAL_STUDIO, env=env)
    project = (VISUAL_STUDIO / "DThorgaEditorLink.csproj").read_text(encoding="utf-8")
    version = re.search(r"<Version>([^<]+)</Version>", project).group(1)
    bin_folder = build_dir() / "dotnet" / "bin" / "DThorgaEditorLink" / "Release"
    built = next(iter(sorted(bin_folder.glob("*/DThorgaEditorLink.vsix"))), None)
    if built is None:
        raise RuntimeProblem("the Visual Studio add-on built, but no DThorgaEditorLink.vsix is in the build folder")
    # 1.320.0: what the build put in the add-on is known only once it is built, so its licence texts go in with a second build.
    try:
        carried = licence_texts.whole(licence_texts.extension(built, build_dir() / "dotnet" / "obj" / "DThorgaEditorLink" /
                                                              "project.assets.json"), "the Visual Studio add-on")
    except licence_texts.Missing as problem:
        raise RuntimeProblem(str(problem)) from None
    notices.parent.mkdir(parents=True, exist_ok=True)
    notices.write_text(licence_texts.as_text("What D'thorga Editor Link for Visual Studio carries", carried), encoding="utf-8",
                       newline="\n")
    _run([*build, f"-p:ThirdPartyNotices={notices}"], cwd=VISUAL_STUDIO, env=env)
    with zipfile.ZipFile(built) as held:
        if licence_texts.ADDON_NOTICES not in held.namelist():
            raise RuntimeProblem("the Visual Studio add-on was built without its licence texts")
    return built, version


ADDONS = (
    ("vscode", "Visual Studio Code", build_vscode),
    ("visualstudio", "Visual Studio", build_visual_studio),
)


def addons(out, builders=ADDONS):
    """Both add-ons into the folder, and `editors.json` saying what each file is: the editor it is for, its version, its sha256
    and size, which Companion checks before it hands one to an editor."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    listed = []
    for editor, label, build in builders:
        built, version = build()
        name = Path(built).name if editor == "vscode" else f"dthorga-editor-link-vs-{version}.vsix"
        shutil.copy2(built, out / name)
        listed.append({"editor": editor, "label": label, "file": name, "version": version, "sha256": _sha(out / name),
                       "bytes": (out / name).stat().st_size})
    (out / LIST).write_text(json.dumps({"version": 1, "addons": listed}, indent=2) + "\n", encoding="utf-8", newline="\n")
    return listed


def build(into, cache=None, get=_download, builders=ADDONS):
    """The whole of it, into an installer's runtime folder: `site/` with the wheels and `editors/` with the add-ons."""
    into = Path(into)
    rows = wheels()
    files = fetch(rows, cache or build_dir() / "lsp-wheels", get=get)
    shutil.rmtree(into / SITE, ignore_errors=True)
    unpack(files, into / SITE)
    shutil.rmtree(into / EDITORS, ignore_errors=True)
    listed = addons(into / EDITORS, builders)
    return {"site": str(into / SITE), "wheels": [f"{r['name']} {r['version']}" for r in rows], "addons": listed}


def companion_runtime(editors_folder):
    """What Companion said of its own Python and kit, or None when it has said nothing, or something this kit doesn't read."""
    try:
        said = json.loads((Path(editors_folder) / RUNTIME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(said, dict) or said.get("version") != RUNTIME_VERSION:
        return None
    if not all(isinstance(said.get(key), str) for key in ("python", "kit")):
        return None
    return said
