# Plugins: making one for D'thorga Companion, and the public list

For anyone who makes a plugin for D'thorga Companion, and for the Companion itself, which reads the public list through it. **How to
make one, step by step, is in phobos-companion's `docs/plugin-authors.md`**; this page is the command's own.

## Read this first

- **`try` runs the plugin's own program, as you.** Use it on your own plugin, or on one whose programs you have read.
- **`try … --do` really does the job it planned**, and spends money if the job does. What it makes stays in the folder you name with
  `--into`: nothing goes into a repository, or on the Picks page. Without `--do`, a job is only planned.
- **`try` never asks an AI service anything, and never spends on one.** A job whose plan has requests to AI services is handed answers
  stood in for here: a plain picture of the size asked, silence, a line of words, or the file you name with `--answer`. Only the
  Companion really asks, after the person's yes, with their own key, which no plugin sees.
- **The Companion has the last word.** `check` follows the same rules, and `manifests.json`, `plans.json`, `facts.json` and `parts.json` in
  `fixtures/plugins/` hold both to the same answers, but a theme's colours and a signature are checked only there.
- **The format may still change** until D'thorga Companion's first full release (1.0). A change is said in the Companion's changelog.
- **`authorise` is the owner's alone**, as is any signing with House D'thorga's key: agents, tests and CI never do either.
- **`publish` and `withdraw` send nothing.** They write a folder of a repository; committing and pushing it is what makes it public.

## Examples

```text
python -m phobos_modkit plugins new hello --id org.example.hello --name "Hello" --author "Your name" --page
python -m phobos_modkit plugins try hello hello
python -m phobos_modkit plugins try hello hello --setting most=50 --setting hidden=true
python -m phobos_modkit plugins try hello draw icons --repository my-mods=C:/work/my-mods
python -m phobos_modkit plugins try hello draw icons --repository my-mods=C:/work/my-mods --do --into made
python -m phobos_modkit plugins try hello draw icons --do --into made --answer kettle=my-own-kettle.png
python -m phobos_modkit plugins check hello
python -m phobos_modkit plugins check my-words --english locales/en-AU.json
python -m phobos_modkit plugins chart my-charts/charts/starting.json
python -m phobos_modkit plugins pack hello
python -m phobos_modkit plugins pack hello --sign my.key --author-card org.example.author
python -m phobos_modkit plugins list --source phobos-dthorga/phobos-companion
```

## Reports and options

<!-- generated: options plugins -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `new` | Writes a small plugin that already works, to change into your own. Writes the new folder named. | writes |
| `check` | What is wrong with a plugin, and what would not work. | reads only |
| `chart` | Works out one chart a plugin holds, from the kit's report it names. Runs the one report of the kit's that the chart names, which must only read. | reads only |
| `try` | Runs one of your plugin's reports, or plans one of its jobs, as the Companion would, and shows its answer. Runs the plugin's own program as you, as the Companion would. | runs other programs |
| `pack` | Packs a plugin's folder into one .dthorgaplugin file, signed when a key is named. Writes one file; with `--sign`, Tauri's signer asks for the key's password. | writes |
| `authorise` | Signs a card that lets an author's own key count as authorised. Signs with House D'thorga's key, which is the owner's alone. | only the owner runs it |
| `publish` | Puts a signed plugin into a public list's folder, in place of its older version. Writes the list and its copy of the plugin in the folder named; sends nothing. | writes |
| `withdraw` | Says on a public list that a plugin or an author's key must no longer run. Writes the list in the folder named; sends nothing. | writes |
| `list` | The public list as it stands on GitHub, with the last good copy kept. GitHub's raw files, keyless; asked at most about once a day. | reads public pages online |
| `fetch` | Fetches one plugin the list names, checked against it, into the kit's cache. GitHub's raw files, keyless; keeps the plugin in the kit's cache. | reads public pages online |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `FOLDER` | `new` | a new or empty folder |  |
| `--id VALUE` | `new` | its id for good, such as org.example.name: a name of yours first, then the plugin's. Required. |  |
| `--name VALUE` | `new` | what people see it called. Required. |  |
| `--author VALUE` | `new` | who made it, as people see it. Required. |  |
| `--page` | `new` | with a page of its own in the Companion |  |
| `--data-only` | `new` | with no program: themes, Guide entries, charts, translations and games |  |
| `PLACE` | `check` | the plugin's folder, or a packed file |  |
| `--english FILE` | `check` | the Companion's locales/en-AU.json, to say what its translations lack |  |
| `FILE` | `chart` | the chart's file, in the plugin's charts/ |  |
| `FOLDER` | `try`, `pack` | the plugin's folder |  |
| `COMMAND` | `try` | the command, as plugin.json names it |  |
| `NAME` | `try` | (optional) the report when it has a name, or the job |  |
| `--input VALUE` | `try` | what its page would send, as JSON |  |
| `--repository NAME=FOLDER` | `try` | a repository to tell it of, when it asks for them (repeatable) |  |
| `--keep-in VALUE` | `try` | the folder of its own, when it asks for one |  |
| `--setting NAME=VALUE` | `try` | one of its settings, in place of its default, as the person would choose it (repeatable) |  |
| `--top N` | `try` | how many rows to ask for, when the report takes it |  |
| `--do` | `try` | do the job it planned: it really runs, and spends money if it says so |  |
| `--into VALUE` | `try` | with `--do`, the folder what it makes is left in; nothing goes into a repository |  |
| `--answer REQUEST=FILE` | `try` | with `--do`, a file to stand in for an AI service's answer to one of the plan's requests (repeatable; others get a plain one) |  |
| `--out VALUE` | `pack` | where the file goes (default: the folder you are in) | `.` |
| `--author-card VALUE` | `pack` | the .author card House D'thorga made for you, when your key is an authorised author's |  |
| `--sign KEYFILE` | `pack` | the private key file to sign with; the signer asks for its password |  |
| `--signer VALUE` | `pack`, `authorise` | Tauri's tauri.js, or its program (default: tauri on the path) |  |
| `--name VALUE` | `authorise` | the author, as people will see it. Required. |  |
| `--ids VALUE` | `authorise` | what their plugins' ids must begin with, such as org.example. Required. |  |
| `--out VALUE` | `authorise` | where the card goes (default: the folder you are in) | `.` |
| `--sign KEYFILE` | `authorise` | the private key file to sign with; the signer asks for its password. Required. |  |
| `--key VALUE` | `authorise` | the author's public key file (.pub). Required. |  |
| `FILE` | `publish` | the signed .dthorgaplugin file |  |
| `--into VALUE` | `publish`, `withdraw` | the list's folder (the repository's plugins/). Required. |  |
| `--plugin VALUE` | `withdraw` | the plugin's id |  |
| `--version VALUE` | `withdraw` | only this version of it (repeatable; default: all) |  |
| `--why VALUE` | `withdraw` | why, in one plain line that people who use it are shown. Required. |  |
| `--key VALUE` | `withdraw` | the author's public key file (.pub) |  |
| `--source VALUE` | `list`, `fetch` | OWNER/REPO, then :FOLDER when the list isn't in plugins/. Required. |  |
| `--refresh` | `list`, `fetch` | ask GitHub again even when the last answer is under a day old |  |
| `--cache VALUE` | `list`, `fetch` | the kit's cache folder (default: the setting, then the temporary folder) |  |
| `ID` | `fetch` | the plugin's id |  |
| `VERSION` | `fetch` | its version, as the list says |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--cache`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

- **A plugin's folder**: `plugin.json` without its list of files, and `themes/`, `guide/`, `tools/`, `pages/`, `README.md`, `LICENSE`
  and `CHANGELOG.md`. `__pycache__` is left out; anything else in those folders that has no place is refused.
- **A packed `.dthorgaplugin`**: a ZIP with `plugin.json`, `signature` when signed, and `author.json` with `author.signature` when the
  signer is an authorised author.
- **A public list's folder**: `list.json` (below) and `files/`, the plugins themselves.

## Outputs

### The public list

`list.json`, format 1. `plugins` holds, for each, `id`, `name`, `author`, `summary`, `version`, `companion`, `file`, `bytes` and `sha256`:
only its newest version, and only signed ones. `withdrawn` holds `plugin` with `versions` (none named means all), or `key`, an author's
public key; each with `why` and `since`.

### With `--json`

`data.ok`, with `refusal` when it is false. `check`: `advice`. `try`: the tool's whole `answer`, and `joins`, the notes for Home or
the places and lines for the Atlas that a report gives, checked as the Companion checks them (null for any other report); for a job its `plan`, and with `--do`
`made`, `missing` (planned and not made) and `extra` (made and not planned, which the Companion leaves out). `pack`: `file`. `list`: the `list` as it
is, and `stale`, since when, when the last good copy stands in. `fetch`: `file`, the plugin in the kit's cache.

## Effects

| Report | What it touches |
| --- | --- |
| `new` | Writes a new or empty folder; one with anything in it is refused |
| `try` | Runs the plugin's program with a cleared environment, as the Companion does: five minutes at most. With `--do`, the job for as long as its plan said, and the folder named is written |
| `pack`, `authorise` | Write one file. Signing runs Tauri's own signer, which asks for the password; nothing here sees or keeps it |
| `publish`, `withdraw` | Write `list.json` and `files/` in the folder named |
| `list`, `fetch` | Read GitHub's raw files, keyless, outside its hourly count: the list about once a day, a plugin once |

## Failures and exit codes

- A refusal exits 3 and says what is wrong in one line; a fault in how it was called exits 2.
- **"signing needs Tauri's signer"**: install Node.js, then `npm install -g @tauri-apps/cli`, or name its `tauri.js` with `--signer`.
- **"is not the file the list names"**: GitHub may be serving a list a few minutes newer or older than the file. Try again shortly.

## Limits

- It does not check a signature; the Companion does.
- **A request to an AI service names its maker** (`openai/gpt-image-2.6-flare`), and only the Companion knows which there are, what each can
  make and what it costs (phobos-companion, `config/ai-makers.json`): `check` and `try` look at a request's form alone.
- A request may hold lines, tabs and any script, and nothing that can't be seen: no control or direction marks, and no joiners, so some
  joined emoji are refused.
- The cost in a job's plan is the plugin's own word. Nothing here, or in the Companion, can measure it.
- **Where a place or a line lands on a planet is seen only in the Companion**: `try` checks their form, and draws nothing.
- It knows no game. A plugin for one names the game's id in `plugin.json`, and a next game needs nothing here.
