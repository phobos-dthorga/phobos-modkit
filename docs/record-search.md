# record-search and private-search: your own records

Finds where something was decided, designed, answered or said: in design records, changelogs, handoffs and decision cards of every repository on
the games list, and, once you switch them on, in agents' notes and your past conversations with agents. For a person at a command line or on D'thorga
Companion's Search page, and for an agent session that needs to know what was settled before.

## Read this first

- **Agents' notes and conversations are private, and off at first.** While one is off nothing of it is read. Switching it off deletes its index.
- **Two commands, for who is asking.** `private-search` is yours alone: no AI program is offered it, and it refuses inside an agent's session.
  `record-search` is for anybody, sessions too.
- **A switch of its own lets agent sessions search the two private ones** (owner, 1 Jan 2027: "Me, and sessions if I switch it on"). What a session
  finds goes to that session's AI service. It is looked at each time a session asks, and it never lets in a source that is off.
- **Help on a Companion page never gets either**, whatever is on.
- **It only reads, and nothing leaves this PC.** The indexes lie in the kit's cache (`search/own-*.sqlite`).
- **Asking never reads a file**: `build` brings the indexes up to date first, and each answer says how old they are.

```text
python -m phobos_modkit record-search build
python -m phobos_modkit record-search overview --words "gantry crane"
python -m phobos_modkit record-search all --words "repo:companion kind:card linux"
python -m phobos_modkit private-search switch --what chats --to on
python -m phobos_modkit private-search all --words "what did we say about the hoist"
```

## Sources

| Source | What is searched | Where a match leads |
| --- | --- | --- |
| `records` | Every AGENTS.md and README.md, and the Markdown under `docs/` and `rules/`, cut at its headings; each changelog entry with its version; each handoff in the queue | The file and line of the section; the version and entry; the handoff's ID |
| `answers` | Every decision card, waiting, answered or long taken off the list, with your answer and its day. A card that was taken off is read from git's history of `config/decisions.json` | The card's ID, and whether it still stands |
| `notes` (private) | What agents wrote down for later sessions, where a program's row in `agent-programs.json` says where its `notes` lie | The note, its project and day |
| `chats` (private) | What you and the agent wrote in each session, the questions an agent put on a card, and what you chose or typed there (1.395.0; `kind:pick` finds only those). Never what any other tool was told or answered, nor a helper agent's own file | The session's name, the time and who wrote it |

Another repository inside one, worktrees, and what was fetched or built are left out, as is any repository not on the games list. A section or message
past 60,000 characters is cut there, and says so. The home folder is written `~` before it is indexed.

**Another agent program** needs a `notes` entry in its row, and its two functions in `session_records.TALKS`: its files, and what was said in one.

## Only what changed is read

Each file is one unit of its index, kept with its size and time. A build looks at all of them, opens those that differ, takes out those that went, and reads a
conversation on from where it stopped. Measured on the owner's PC (1 Jan 2027: 23 repositories, 627 notes, 753 sessions of 5.3 GB):

| Source | Entries | First build | The next | Index |
| --- | --- | --- | --- | --- |
| `records` | 35,424 | 10 to 20 s | 1.8 s | 206 MB |
| `answers` | 1,269 | 1.6 s | 0.2 s | 9 MB |
| `notes` | 893 | 2.1 s | 0.2 s | 10 MB |
| `chats` | 48,393 | 22 s | 0.3 s | 116 MB |

An `overview` of all four took 12 to 90 ms for whole words, and up to 0.3 s for one on nearly every row.

Words, filters and ranking are [search](search.md)'s. `repo:` names a repository (`mod:` is the same), and `kind:` what it is (card, changelog, rules, note).

## Reports and options

<!-- generated: options record-search -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `sources` | Each source: whether it can be asked, its index and how old it is. | reads only |
| `build` | Brings the indexes up to date, reading only what changed. Keeps its indexes in the kit's cache. | reads only |
| `overview` | How many matches in each source and each repository, biggest first. | reads only |
| `group` | One repository's matches, best first, a page at a time. | reads only |
| `all` | Every match in the sources asked, one ranked list. | reads only |
| `open` | One match with what stands before and after it. | reads only |

Unless its row says otherwise, each report: Agents' notes and past conversations only while the person lets sessions search them.

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--games VALUE` | all | the games list whose repositories are searched (else D'thorga Companion's) |  |
| `--cache VALUE` | all | where the indexes are kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder) |  |
| `--settings VALUE` | all | a JSON settings file of the kit's |  |
| `--source VALUE` | `build` | only this source (repeat for more); else all. One of `answers`, `chats`, `notes`, `records`. |  |
| `--rebuild` | `build` | read everything again, even what did not change |  |
| `--words VALUE` | `overview`, `group`, `all` | what to look for, with any filters (repo:, kind:, in:). Required. |  |
| `--mode VALUE` | `overview`, `group`, `all` | words: whole words (default); letters: any three letters or more | `words` |
| `--page N` | `group`, `all` | which page of matches (default 1) | `1` |
| `--per N` | `group`, `all` | matches a page (default 25). One of `100`, `25`, `50`. | `25` |
| `--source VALUE` | `group`, `open` | the source it is in. Required. One of `answers`, `chats`, `notes`, `records`. |  |
| `--group VALUE` | `group` | the group: a repository's name as the overview gives it ("" for none). Required. |  |
| `--unit VALUE` | `open` | what the match is in, as a match gives it. Required. |  |
| `--spot N` | `open` | where in it the match stands, as a match gives it. Required. |  |
| `--before N` | `open` | how many entries to show before it (default 2) | `2` |
| `--after N` | `open` | how many entries to show after it (default 4) | `4` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--settings`, `--cache`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

<!-- generated: options private-search -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `sources` | Each source: whether it can be asked, its index and how old it is. | reads only |
| `build` | Brings the indexes up to date, reading only what changed. | reads only |
| `overview` | How many matches in each source and each repository, biggest first. | reads only |
| `group` | One repository's matches, best first, a page at a time. | reads only |
| `all` | Every match in the sources asked, one ranked list. | reads only |
| `open` | One match with what stands before and after it. | reads only |
| `switch` | Lets a private source be read, or lets agent sessions search those that are on. Keeps the choice in D'thorga Companion's folder; off deletes that source's index. | only on the owner's own press |

Unless its row says otherwise, each report: For the person alone: no AI program is offered it, and it refuses inside an agent's session.

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--games VALUE` | all | the games list whose repositories are searched (else D'thorga Companion's) |  |
| `--cache VALUE` | all | where the indexes are kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder) |  |
| `--settings VALUE` | all | a JSON settings file of the kit's |  |
| `--source VALUE` | `build` | only this source (repeat for more); else all. One of `answers`, `chats`, `notes`, `records`. |  |
| `--rebuild` | `build` | read everything again, even what did not change |  |
| `--words VALUE` | `overview`, `group`, `all` | what to look for, with any filters (repo:, kind:, in:). Required. |  |
| `--mode VALUE` | `overview`, `group`, `all` | words: whole words (default); letters: any three letters or more | `words` |
| `--page N` | `group`, `all` | which page of matches (default 1) | `1` |
| `--per N` | `group`, `all` | matches a page (default 25). One of `100`, `25`, `50`. | `25` |
| `--source VALUE` | `group`, `open` | the source it is in. Required. One of `answers`, `chats`, `notes`, `records`. |  |
| `--group VALUE` | `group` | the group: a repository's name as the overview gives it ("" for none). Required. |  |
| `--unit VALUE` | `open` | what the match is in, as a match gives it. Required. |  |
| `--spot N` | `open` | where in it the match stands, as a match gives it. Required. |  |
| `--before N` | `open` | how many entries to show before it (default 2) | `2` |
| `--after N` | `open` | how many entries to show after it (default 4) | `4` |
| `--what VALUE` | `switch` | notes, chats, or whether sessions may search those that are on. Required. |  |
| `--to VALUE` | `switch` | on or off; off deletes that source's index. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--settings`, `--cache`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
