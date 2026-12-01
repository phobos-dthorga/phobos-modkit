# Rules for code kept in one place, in every Phobos and D'thorga repository

Read before gathering a repeated rule into one shared place (a helper, a service, a base class), and before writing a check that
looks like one the code already has somewhere. The rules for every session are in [every-session.md](every-session.md); how this
folder works is in [README.md](README.md).

## A gathered rule is held by a code guard

- **A rule gathered into one shared place gets a code guard in the same change** (owner, 1 Dec 2026, for phobos-rimworld by card:
  "lock it in", and a new copy fails the gate; for every repository the same day: "Yes, every repository"). The repository's
  `config/code-guards.json` names the rule in one plain sentence, the shared place to use instead, a narrow pattern, and every file
  allowed its own copy with why ([code guards](../docs/code-guards.md)). A repository turns on the gate step "code guards" when it has
  its first guard.
- **Ask the repeat finder before gathering a rule** ([code repeats](../docs/code-repeats.md)): where its copies are, and which have
  drifted apart. A drifted copy is a choice for the owner, not a merge to make silently: the copies may disagree on purpose, so the
  record of the work names each difference, and the owner chooses where the answer changes what a player or user sees.
- **An exception that no longer excuses anything is listed, not failed** (owner's card, 1 Dec 2026): it may name a shared place still
  being built. Take it out once its file truly has no copy.

## Why

The first record of this work is phobos-rimworld's `docs/development/code-tidy-2026-12-01.md`: a day of sweeps found the same rule
written many times, and the copies had drifted apart (a flying vehicle counted as moving for some refusals and not others; patients
set to "No care" still treated by bed machines). Gathering each rule fixed the drift; a guard stops it growing back one feature at a
time, which a sweep would only find again months later.
