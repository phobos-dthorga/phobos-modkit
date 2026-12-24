# Licence texts: what must travel with a program

For whoever makes an installer or a package others download. Most licences ask that **their text goes with every copy**, so a list of
names is not enough. This gathers the texts from the packages a build used. It is not legal advice.

## Read this first

- **A package with no text fails the check, by name.** Find its licence file where its author publishes it, keep it in the repository
  and name it under `texts`.
- **Run it after the packages are there**: `npm ci` first; cargo and rustc on the path.
- **`make` writes nothing while any part could not be read.** `check` lists such parts, so a gate can run it before an installer's
  folders exist.
- **`programs bundle` keeps each compiled tool's texts beside it** (`licences/<tool>.json`), and `game-tools` puts them in a game
  package's `THIRD_PARTY_NOTICES.md`. The editor add-ons carry their own inside them.

## Examples

```text
python -m phobos_modkit licence-texts check --root ../../..
python -m phobos_modkit licence-texts make --root ../../.. --folder runtime=C:\\build\\runtime --out C:\\build\\runtime\\licences
```

## Reports and options

<!-- generated: options licence-texts -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `check` | Whether everything the program carries has its licence text; fails, by name, when one has none. Runs cargo to read the lock file, which may fetch a crate; exits 1 when a text is missing; a repository's gate step. | runs other programs |
| `make` | Writes the inventory and every text into a folder, for the installer to carry. Writes only the two files, into the folder named. | writes |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) | `.` |
| `--folder NAME=PATH` | all | where a folder the config names is, such as the installer's runtime (repeatable) |  |
| `--out VALUE` | `make` | the folder to write the two files into. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

`config/licence-texts.json` in the repository:

```json
{
  "schemaVersion": 1,
  "title": "Licences of what the program carries",
  "parts": [
    {"name": "In the program", "kind": "cargo", "path": "src-tauri/Cargo.toml", "package": "my-program", "target": "x86_64-pc-windows-msvc"},
    {"name": "In its window", "kind": "npm", "leftOut": {"some-package": "why nothing of it is carried"}}
  ],
  "texts": {"a-package": {"file": "config/licence-texts/a-package.txt", "note": "where the text came from"}}
}
```

| Kind | Reads |
| --- | --- |
| `cargo` | The crates linked into `package`, from `Cargo.lock` through `cargo metadata`, and Rust's own library. `own` names our own crates. Crates only a build script or a test uses are left out |
| `npm` | The packages in `package-lock.json` that are not only for development. Some may not end up in the built window: listing one too many does no harm |
| `wheels` | Python packages unpacked in a folder, from each `.dist-info` |
| `tools` | What `programs bundle` kept beside the compiled tools |
| `addons` | The notices inside each `.vsix` in a folder |
| `given` | Things no lock file names, each with `name`, `version`, `licence`, `source` and `files` |

`folder` names a folder given with `--folder`, and `path` a place inside it, or inside the repository when there is no `folder`.

## Outputs

`make` writes `THIRD_PARTY_LICENCES.txt`, for people, and `licences.json`, for a program: `components`, each with the places of its
texts in `texts`. A text many packages share is there once.

## Failures and exit codes

| Code | Means |
| --- | --- |
| 0 | Everything read has its text |
| 1 | A text is missing, or a part could not be read whole |
| 2 | The config or a file it names cannot be read |

## Limits

- It takes a package's word for its licence, and does not judge whether two licences go together.
- A NuGet package that names MIT and carries no text gets MIT's standard text with the copyright line it states, and says so.
- Two of Microsoft's Visual Studio packages give their terms by address alone; that address stands in place of a text, and says so.
- It knows no game. A next program needs only its own config file.
