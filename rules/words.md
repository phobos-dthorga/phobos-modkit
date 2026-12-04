# Rules for the texts players read, in every Phobos and D'thorga repository

Read before changing how something works that players read about (a setting, a button, a thing's description, a letter), and before
writing new texts for them. The rules for every session are in [every-session.md](every-session.md); how this folder works is in
[README.md](README.md).

## Read the texts about what you change

- **A session that changes how something works reads the texts about it, and keeps its answers** (owner, 5 Dec 2026, by card, of who
  reads a repository's texts first: "Sessions, as they touch them"; offered too: the worst ones in one go, and the owner first). Ask for
  them with the files that were changed, from the kit's `python` folder:
  `python -m phobos_modkit words list --root REPO --shown-by src/Thing.cs` ([words](../docs/words.md)).
- **Put right what is no longer true, in the same commit.** Then `words judge` each text that was read with the code beside it, under the
  session's own name and with the line that shows it. **Never one that was not read**: an unread yes is worse than none.
- **Only what the change touched.** Reading the rest is work of its own, which the owner may ask for.
- **A text whose words are a matter of taste is the owner's**: answer `unsure` with a note, and it waits for them.

## What a text must be

- **True**: it says what the code and data do now, and promises no more.
- **Worth saying**: a player needs it, in that place. If not, cut it.
- **Plain**: somebody who knows none of our words understands it. No notes of our own, no versions, no names of code.

## Why

The first run of the checker over phobos-rimworld (5 Dec 2026) found eight texts that nothing used, a setting that named the game's
choices wrongly, and eleven texts that showed players our own notes. A text goes wrong when the thing it describes changes, and the
session that changes it has just read the code.
