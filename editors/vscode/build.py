"""Builds the VS Code add-on's .vsix in the kit's build folder, never in the repository (a cloud-synced clone would upload its
node_modules). Run it with Python: `python editors/vscode/build.py`. Needs Node.js and npm.

It copies the add-on's own files to `<build folder>/editors/vscode`, installs the exact packages `package-lock.json` names (the
first build writes the lock and copies it back here, to be committed), checks the TypeScript, bundles it, and packs
`<build folder>/editors/dthorga-editor-link-<version>.vsix`.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
KIT = HERE.parent.parent
sys.path.insert(0, str(KIT / "python"))
from phobos_modkit.licence_texts import texts_in  # noqa: E402
from phobos_modkit.native import build_dir  # noqa: E402

FILES = ("package.json", "tsconfig.json", ".vscodeignore", "README.md")
FOLDERS = ("src", "media")


def run(*command, cwd):
    print("  " + " ".join(command), flush=True)
    executable = shutil.which(command[0]) or command[0]
    subprocess.run([executable, *command[1:]], cwd=cwd, check=True, stdin=subprocess.DEVNULL)


def notices(stage):
    """THIRD_PARTY_NOTICES.txt beside the bundle: each package bundled into it (every dependency npm installs for running), with its
    own licence text, which their licences ask to travel with the code."""
    npm = shutil.which("npm") or "npm"
    listed = subprocess.run([npm, "ls", "--omit=dev", "--all", "--parseable"], cwd=stage, capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, check=False).stdout.splitlines()
    parts = ["Packages bundled into dist/extension.js, each with its own licence.\n"]
    for folder in sorted({Path(line) for line in listed if "node_modules" in line}, key=lambda p: p.name.lower()):
        package = json.loads((folder / "package.json").read_text(encoding="utf-8"))
        licences, others = texts_in(folder)
        if not licences:
            raise SystemExit(f"{package['name']} {package['version']} carries no licence text: nothing was packed")
        body = "\n\n".join(licences + others)
        parts.append(f"{'=' * 72}\n{package['name']} {package['version']}\n{'=' * 72}\n{body}\n")
    (stage / "THIRD_PARTY_NOTICES.txt").write_text("\n".join(parts), encoding="utf-8")


def main():
    stage = build_dir() / "editors" / "vscode"
    stage.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copy2(HERE / name, stage / name)
    shutil.copy2(KIT / "LICENSE", stage / "LICENSE")
    for folder in FOLDERS:
        shutil.rmtree(stage / folder, ignore_errors=True)
        shutil.copytree(HERE / folder, stage / folder)
    lock = HERE / "package-lock.json"
    if lock.is_file():
        shutil.copy2(lock, stage / "package-lock.json")
        run("npm", "ci", "--no-audit", "--no-fund", cwd=stage)
    else:
        run("npm", "install", "--no-audit", "--no-fund", cwd=stage)
        shutil.copy2(stage / "package-lock.json", lock)
        print(f"Wrote {lock.relative_to(KIT)}: commit it with the add-on.")
    run("npm", "run", "check", cwd=stage)
    run("npm", "run", "bundle", cwd=stage)
    notices(stage)
    version = json.loads((HERE / "package.json").read_text(encoding="utf-8"))["version"]
    out = stage.parent / f"dthorga-editor-link-{version}.vsix"
    run("npm", "run", "package", "--", str(out), cwd=stage)
    print(f"Built {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
