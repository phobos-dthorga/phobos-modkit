# plans: plans of attack, and what each side knows

Which plans of attack a game's mods keep afoot, at what stage, for what cause, and what each side knows of the other: since when, by
which way and how sure. First built for phobos-rimworld's faction attacks (its `docs/development/faction-attacks.md`, FA121; slice
fa-s6, 1.290.0), for any game whose mods keep plans and facts.

## Read this first

- **A save keeps only what its mods still hold.** A plan is kept while it is afoot and for a few after it ends, so the report is
  what stands now, never a full history.
- **A look is worth checking, never a fault.** The report lists a plan afoot whose sender, sending place or target is gone, a plan
  whose stage is not the last it reached or whose stages run backwards, and a fact about a plan or a knower no longer kept. A
  state the game's own rules say is impossible inside one plan is a repository's save check, written as data
  ([checks](checks.md)), not this report's.
- **The core is game-free** (`python/phobos_modkit/plans.py`): it takes a **snapshot** in the shape below. A game's adapter reads
  its save into one: RimWorld's is `rimworld-save plans`, from a repository's `config/operations.json`.
- **It only reads**, from a frozen copy of the save, as every save report does.

## Examples

```text
python -m phobos_modkit rimworld-save plans                          the newest save, with config/operations.json here
python -m phobos_modkit rimworld-save plans --save PG5 --json        one save, for a program
python -m phobos_modkit rimworld-save plans --operations FILE        another repository's file
```

**Which file runs**: the one named with `--operations`; else `config/operations.json` in the current folder; else that file in
every RimWorld repository on the owner's games list, all read together, as the save checks find theirs. With none, it says in words
that no mod there keeps plans of attack.

## The snapshot

JSON, format 1. A plan's `state` is `afoot`, `struck` (it became an attack) or `ended` (it came to nothing). Everything a plan or a
fact names is `{kind, id, name, standing}`, where `standing` is whether it is still in the save (false: gone; null: the adapter
could not tell). A fact's `until` is null when it lasts until replaced; a `plan` subject's `id` is a plan's own `id`.

```json
{"format": 1, "tick": 74040000, "ticksPerDay": 60000,
 "plans": [{"id": 7, "sender": {"kind": "faction", "id": "39", "name": "Raiders", "standing": true},
            "from": {"kind": "place", "id": "521", "name": "Camp", "standing": true},
            "target": {"kind": "map", "id": "0", "name": "Home", "standing": true},
            "reason": "Raiding", "cause": "they live by raiding", "stage": "Gather", "state": "afoot",
            "since": 73900000, "tiles": 41.5, "stages": [["Look", 73780000], ["Gather", 73900000]], "commander": "", "campaign": null}],
 "facts": [{"knower": {"kind": "faction", "id": "39", "name": "Raiders", "standing": true},
            "subject": {"kind": "map", "id": "0", "name": "Home", "standing": true},
            "way": "Pictured", "learned": 73000000, "until": null, "sure": 1.0, "detail": [12, 40]}]}
```

The kinds a knower or a subject may be: `faction`, `place` (on the world map), `map`, `colony` (the player's own), `thing`,
`tile`, `kind` and `plan`; a kind an adapter does not know is passed on as its own word.

## RimWorld's operations file

`config/operations.json` says where a repository's mods save their plans and facts: each list's component and the paths a save
check reads; the value each field takes when the game left it out (**RimWorld saves no value equal to its default**, so a plan at
its first stage may save no stage at all); the state each saved stage stands for; and the generic kind each saved kind of knower
or subject is. Either list may be left out.

```json
{"schemaVersion": 1,
 "plans": {"select": {"component": "Example.GameComponent_Operations", "list": "Operations_Plans"},
           "read": {"id": "PlanId", "sender": "PlanFaction", "from": "PlanTown", "fromName": "PlanTownName",
                    "targetKind": "PlanTargetKind", "target": "PlanTarget", "reason": "PlanReason", "cause": "PlanCause",
                    "stage": "PlanStage", "since": "PlanSince", "tiles": "PlanTiles",
                    "stages": "PlanStages/li[*]", "stageTicks": "PlanStageTicks/li[*]"},
           "defaults": {"stage": "Look", "targetKind": "Map"},
           "states": {"Look": "afoot", "Gather": "afoot", "Ripe": "afoot", "Struck": "struck", "StoodDown": "ended"}},
 "facts": {"select": {"component": "Example.GameComponent_Knowledge", "list": "Knowledge_Facts"},
           "read": {"knowerKind": "KnowerKind", "knower": "Knower", "subjectKind": "SubjectKind", "subject": "Subject",
                    "way": "Way", "learned": "Learned", "until": "Until", "sure": "Sure", "detail": "Detail/li[*]"},
           "defaults": {"knowerKind": "Faction", "subjectKind": "Thing", "knower": 0, "subject": 0, "learned": 0, "until": -1, "sure": 1},
           "never": -1},
 "kinds": {"Faction": "faction", "Town": "place", "Site": "place", "Colony": "colony", "Thing": "thing",
           "WorldObject": "place", "Map": "map", "Tile": "tile", "Kind": "kind", "Plan": "plan"}}
```

| Field | What it holds |
| --- | --- |
| `plans.read` | Paths inside one plan. `sender` (a faction reference, `Faction_` and its load ID) and `target` are required; `from` is a world object's ID, and `fromName` the name it had when the plan was made, shown when the place is gone |
| `facts.read` | Paths inside one fact. `knower` and `subject` are required |
| `defaults` | The value a field takes when the save left it out |
| `states` | Each saved stage's state; a stage not named counts as afoot |
| `never` | The saved `until` that means "until replaced" |
| `kinds` | Each saved kind of knower or subject, as one of the kinds above |

## Outputs

**The report**: counts as facts (plans by state, facts and knowers, the day); up to five findings (the plans afoot first, then
looks); then the plans afoot, the plans ended (how, when, and how many days each lasted), each plan's stages with their days, who
knows what by which ways, every fact, what was learned of plans, and what is worth a look.

**`--json`** carries under `data`: `snapshot` (the snapshot as read), `looks` (each `what`, `plan` or `fact`, and `text`; `what` is
`sender-gone`, `from-gone`, `target-gone`, `stage`, `order`, `plan-gone` or `knower-gone`) and `counts` (`plans`, `afoot`,
`struck`, `ended`, `facts`, `looks`). The manifest calls the report's surface `plans`, so a program such as D'thorga Companion can
give it a page of its own for any game whose adapter offers one.

## Limits

- A thing, a tile or a kind named by a fact is shown by its number: the save index does not say which thing a bare ID number is.
- A fact's `detail` is shown only in the JSON: its numbers mean what the fact's way says, which only the game's mods know.
- A plan's means (what a sender would send) are not read yet: phobos-rimworld's slice fa-s4 is adding them to the save.
