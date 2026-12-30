# Changes: what the changelogs say changed, and the code behind an entry

D'thorga Companion's Changes page and its code viewer are its first consumers.

## Read this first

- **Nothing new is asked of a changelog.** An entry's code is the commit that first wrote the entry into its changelog; git finds
  it. This is right wherever a change and its changelog entry go in one commit, which is the rule in the Phobos repositories.
- **One commit may write several entries.** The answer then holds the whole commit and names the other entries; it cannot say
  which lines belong to which. Smaller commits give sharper answers.
- **An entry in no commit yet** shows every uncommitted change in the repository: edits to files git tracks, and from 1.57.1 every
  new file git has not been told of, added whole (files `.gitignore` leaves out are skipped; a file over 2 MB, or with a NUL byte
  near its start, is listed as binary). Before 1.57.1 new files were left out, so a new feature looked a fraction of its size.
- **Any game.** It reads every `CHANGELOG.md` up to three folders deep, skipping dependency and build folders. A repository
  with no changelog file has nothing to list.

## Examples

```text
python -m phobos_modkit changes list --root REPO
python -m phobos_modkit changes list --root REPO --versions 10
python -m phobos_modkit changes list --root REPO --versions 0      every version, for a program that pages
python -m phobos_modkit changes entry --root REPO --changelog mods/Thing/CHANGELOG.md --text "Boats float."
python -m phobos_modkit changes entry --root REPO --changelog mods/Thing/CHANGELOG.md --commit 401c6a93
python -m phobos_modkit changes pending --root REPO [--root REPO ...]
python -m phobos_modkit changes commits --root REPO [--top N] [--skip N]
```

`--commit` shows one commit's code with every entry it wrote into the changelog, for a fact on the timeline whose entries may
since have been reworded or removed (docs/history.md); the changelog may be one the repository no longer has.

`--text` takes the entry's whole text or its bold opening. Add `--json` for the envelope ([common options](common-options.md)). `list` gives each changelog's `productId` (1.177.0), or null for
a repository with no list of products ([products](products.md)).

## Reports and options

<!-- generated: options changes -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every changelog in the repository, its newest versions and their entries. | reads only |
| `entry` | The commit that wrote one changelog entry, and what it changed. The commit that wrote one entry, and its diff; needs the changelog and the entry. | reads only |
| `commits` | The newest commits, for a repository with no changelog (1.82.0). | reads only |
| `pending` | What each changelog has not released yet, for one or more repositories. What each changelog has not released yet; reads files only, for a program's first page. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `list`, `entry`, `commits` | the repository (default: the current folder) |  |
| `--versions N` | `list` | versions of each changelog to list, newest first (default 5; 0 for every version) | `5` |
| `--top N` | all | rows per table (default 40) | `40` |
| `--changelog VALUE` | `entry` | the changelog's path in the repository, as list gives it; needed with `--text` |  |
| `--text VALUE` | `entry` | the entry's text, or its bold opening |  |
| `--commit VALUE` | `entry` | instead of an entry, a commit: what it changed, with every entry it wrote |  |
| `--skip N` | `commits` | newer commits to pass over first (default 0) | `0` |
| `--root VALUE` | `pending` | a repository (repeatable; default: the current folder) |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### How an entry's commit is found

1. **An entry's commit is the one that last wrote its first line where it stands now** (`git blame`, about 0.1 s for a changelog
   of 4,000 lines). A line many versions repeat word for word ("Not yet tested in game.") so gets each version's own
   commit. An entry no longer in the changelog (one an installed copy has and the repository dropped) falls back to the oldest
   commit that ever added a line opening that way, from one pass over the history (`git log -p`). `changes list` gives every entry its commit this way, and so does `installs status`, so a program can show
   one "the code behind these" for all the entries one commit wrote.
   **A commit listed in the repository's `.git-blame-ignore-revs` is looked past** (1.260.0; git's own file, one full hash a
   line, `#` for a note): blame gives each line it changed to the commit before, so a commit that only rewords entries, openings
   too, leaves every entry with the commit that wrote its change. A hash git cannot find there is skipped, never an error.
2. `changes entry` looks the entry up in the changelog as it stands, by its text or its bold opening, and takes its commit from
   the same pass. Only an entry the pass cannot place is searched for by its opening (`git log -S`, openings of 80, 48 and 28
   characters and the bold opening, longest first).
3. That commit's diff is read (`git show`), or `git diff HEAD` when no commit holds the entry.

**Every line's commit** (1.291.0): the blame pass is `changes.line_commits`, every line of a changelog with the commit that last
wrote it, headings and opening paragraphs too; the entries above are read from it. design-progress's git cross-check uses it to
find a design slice's commits from the lines naming it, and `changes.commit_paths` for the files a commit changed
([design-progress](design-progress.md#the-git-cross-check)).

**Each changelog's answer is remembered** (1.279.0, as `installs status` has since 1.211.0, and in the same store, so either
spares the other): in the kit's cache (`installs/answers-<repository>-<tag>.sqlite`), with what it depends on, the newest commit
that touched the changelog and the changelog's size and time on disk. A commit to it, or an edit not committed yet, reads git again
for that changelog only. On phobos-rimworld (12 changelogs, 17 Dec 2026) `changes list` took 12.3 s with nothing remembered and
0.5 s after, the same answer byte for byte. `changes entry` takes its entry's commit from the same answers. Kits of different
versions share them; each kind of answer names its own way of working out in what it depends on (`remembered.py`).

## Outputs

### What the answer holds (`data`)

| Field | What it holds |
| --- | --- |
| `commit` | `hash`, `time`, `author`, `subject`; null when the entry is in no commit yet. In `changes list`, each entry's `commit` is its hash's first 12 characters, or null |
| `writtenWith` | The other entries the same commit wrote into this changelog, each whole on one line (1.377.2; its first line only before) |
| `files` | Each file but the changelog itself: `path`, `oldPath` (a rename), `change` (added, changed, removed, renamed), `kind` (code, data, words, other), `language`, `binary`, `additions`, `deletions`, `hunks`, `truncated`, and for a binary file `media`, `sizeBefore` and `sizeAfter` |
| `hunks` | `header` (the function or section git names) and `lines`: `kind` (`+`, `-` or a space), `old` and `new` line numbers, `text` |

Files come code first, then data (XML, JSON), then words (Markdown, text), then the rest, each by path. `language` names what a
file is (csharp, lua, xml, python, rust...) so a program can colour it; it is never a colour. At most 600 diff lines are kept for
a file and 8,000 for an answer; a file cut short says `truncated`, and its `additions` and `deletions` still count every line.

A file that isn't text has no lines to show, so it says what it is instead: `media` is `picture`, `texture`, `sound`,
`video`, `model`, `font`, `document`, `archive`, `program` or `other`, by its extension, and null for a text file. `sizeBefore` and
`sizeAfter` are its bytes in the commit's parent and the commit (for changes in no commit yet, the last commit and the file on
disk), null on the side where it did not exist. A program draws the pictures and plays the sounds itself, from bytes it reads with
git; the kit never decodes them.

### Inside a submodule whose pin moved (`inside`, 1.280.0)

A commit that moves a submodule's pin changes one line of the repository (`Subproject commit` and a hash), so its diff alone shows
nothing of the code the move stood for. `changes entry` therefore gives `inside`: one item for each file of the answer that is a
pin (each file's `submodule` says which), read from the submodule's own checkout at that path.

| Field | What it holds |
| --- | --- |
| `path` | The submodule's path in the repository |
| `old`, `new` | The pins before and after, full hashes; `old` is null where the commit added the submodule, `new` where it removed it |
| `direction` | `forward` (the new pin comes after the old), `back` (the commits listed are the ones the move took away), `sideways` (another line of history: the new pin's commits the old did not have), `added`, `removed` or `same`; null when the checkout could not say |
| `commits` | Newest first, at most 100: `hash`, `time`, `author`, `subject`, `files` (how many it changed), `additions`, `deletions`, `paths` (the first 40 it changed), and `changelogs`, each `changelog` with the `entries` that commit wrote into it (their first lines, as written) |
| `commitsInAll` | How many commits lie between the pins, listed or not |
| `reason` | Why nothing is listed, in words: a submodule not checked out, a pin the checkout does not hold, or a submodule that came or went with the commit |

Each commit opens like any other: `changes entry --root REPO/PATH --commit HASH --changelog ITS-CHANGELOG`. **Nothing is ever
fetched**: a checkout that does not hold a pin says so, and fetching is left to the person. Changelogs are those the checkout has
now, so an entry written into a changelog since moved or removed is not named. A submodule inside a submodule is read the same way,
one level at a time, from the inner commit's own answer.

### What `pending` and `commits` hold

`changes pending --root REPO [--root REPO ...]` lists what each changelog has not released yet: entries with no version
(`unreleased`), and the newest Draft version (`draftVersion`, `draftDate`) with `earlierDrafts`. It reads the files only, never git.

`changes commits --root REPO [--top N] [--skip N]` lists a repository's newest commits for one with no changelog: each
`hash`, `time`, `author`, `subject`, `files` (how many it changed) and `binary` (how many of those aren't text), with `total`, the
count of every commit. `changes entry --commit HASH` then shows one without `--changelog`, naming no entries.

## Effects

- **It only reads**, with git's optional locks and file watcher off. Its one write is the kit's own cache of remembered answers
  (above), which a program may delete at any time: the next run is only slower.

## Failures and exit codes

- **A refusal is still an envelope**, with `data.ok` false and `data.refusal` saying why.

## Limits

- A reworded entry is found by its present opening, so it shows the commit that reworded it if the opening itself changed.
- An entry moved in from another file (a merged mod's old changelog) shows the commit that moved it.
- Two entries with the same first 28 characters cannot be told apart.
