# Rules for designing a new behaviour, in every Phobos and D'thorga repository

Read before designing or building a new behaviour for any game or mod (something a player can newly do, or that newly happens to
them), before adding or changing an upgrade or its picture, before adding a material or part that things are built from, and **before designing or changing any screen**. The four questions a
behaviour answers, the setting a riskier one has, an upgrade that agrees with the picture of what it is fitted to, what is possible
staying in view, a screen that reads clearly, honest data rather than dice, a new material that is never a nuisance, and stored charge that is never flattened by surprise. The rules for every session are in [every-session.md](every-session.md); how this folder works is in [README.md](README.md).

## A new behaviour answers for itself

- **Every new behaviour answers three questions before it is built** (owner, 8 Nov 2026, first for the RimWorld mods; for every
  game on 20 Nov 2026): its design record says **what it lets the player do, what it stops them doing, and how it changes the way
  they do things**. Ask this when a behaviour is introduced, not for every figure or data entry. A behaviour with no answer to any
  of the three is not built.
- **And a fourth: what outside the thing itself notices?** (the owner's yes for every mod, 20 Nov 2026, to an agent's proposal,
  after a review found the RimWorld vehicles "deep inside, thin outside": detailed within each vehicle, with almost nothing
  reaching the rest of the game). The record names who or what else in the game takes notice: a person, another faction, the map
  or the world, the game's own records, a letter or an alert. **"Nothing" is allowed as a choice the record states, never by
  accident**: depth that nothing outside the thing can see makes no story.

## A riskier behaviour has its own setting

- **A behaviour that puts the player's things or people at risk has its own setting to switch it off** (owner, 20 Nov 2026, for
  every mod and game, first said of the RimWorld depots' pressures: "Activities with a higher risk should get a proper setting to
  disable them as such but otherwise, they are enabled by default UNLESS they are a HIGH or HIGHER risk"). **It starts on, unless
  its risk is high or higher: then it starts off**, and the player chooses it.
- **The design record grades the risk and says why**, in plain words: what the player can lose, how much at once, and whether they
  can see it coming. A slow loss the player is warned of is low or moderate; losing a whole thing at once, or a person, is high. The
  grade is the designer's proposal until the owner confirms it, and the setting's default follows the grade.
- **Existing behaviours follow the rule when next touched**, not in a sweep. Telling the owner about a new setting, its default and
  where it is stays each repository's own rule.

## An upgrade and the picture agree, both ways

- **What an upgrade adds that could be seen from outside is drawn on the thing once it is fitted, and the picture never shows gear
  the thing does not have** (owner, 3 Dec 2026, of a lattice tower offered on a radio antenna that showed none: "The tower and any
  like it should resemble visually what the upgrades can offer and vice versa. It's disingenious otherwise in my opinion"; for every
  game the same day: "Yes please, move the rule to the shared rules"). A taller tower stands taller, a second antenna is on the mast,
  wires in the ground are on the ground. It holds for anything that takes upgrades: a building, a vehicle, a ship, a tool.
- **The player sees that picture before paying**, where the upgrade is offered, and the words there describe this very thing, not the
  family it belongs to: the tower's words were true of another antenna and false of that one.
- **An upgrade whose part cannot be drawn yet waits for its picture.** Gear inside a case (a filter, a computer) needs none.
- **An upgrade already in a game follows the rule when next touched**, not in a sweep (the agent's default, after the rule above); one
  found not to match is written down where that repository keeps its open work.

## What is possible stays in view

- **A button, order or option the player could use stays in view, greyed out with its reason, when it cannot be used right now**
  (owner, 6 Dec 2026, for every game, after a caravan's "Fit data relay" button vanished once its relay was fitted and read as a
  fault: "That should be the default option everywhere as the bare minimum. Never hide what is possible unless there's a strong
  reason for doing otherwise"). Research not done, goods not carried, a part already fitted: each greys it out and says so. A
  button that disappears looks like a fault, and teaches the player nothing about what the game holds.
- **Hiding needs a strong reason, written beside the code that hides it.** These are strong reasons (the owner's answers by card,
  6 Dec 2026, in the first sweep of phobos-rimworld):
  - **It cannot exist in this game**: no mod or content gives it (the agent's default).
  - **It belongs to someone else**: another faction's caravan, a thing not the player's (the agent's default).
  - **Gear the thing lacks**: a button for a piece of gear the vehicle or building does not have stays hidden, since every bar would
    fill with them; the fittings and upgrades windows show what each piece would give (the owner: "Keep hidden").
  - **A state the thing is not in, where its partner shows**: Stop only while running (Start shows otherwise), Take down only when
    something is up, Fight fire only while burning (the owner: "Keep hidden").
  - **A feature the player switched off in the settings**: text in play never names a setting, and the player chose it (the owner:
    "Keep hidden").
- **Existing buttons were swept on the owner's word** (6 Dec 2026: "sweep every button now and list them first"); a button added
  later follows the rule as it is written.

## A screen reads clearly

- **Read this before designing or changing any screen**: a window, a panel, a tab, a map with marks on it, a page. **Every screen
  is held to the seven lines below** (owner, 23 Dec 2026, by card, asked whether the checklist written for the RimWorld launch
  control screen should become a rule for every game: "Yes, for every game"). The seven lines are the agent's wording, taken from
  that screen's design record, for the owner to revise.
  1. **Each part of the screen has a name.**
  2. **Every coloured picture has a key, and no meaning rests on colour alone**: a shape, a letter or a word stands beside it.
  3. **A figure is never cut, and says its time and its unit.**
  4. **A step shows its answer; the last step says the whole in one sentence.**
  5. **One thing has one name, on every screen and in every letter**; where a game has display modes, one name in each mode.
  6. **The keys that work are shown.**
  7. **An empty screen says the next thing to do.**
- **D'thorga Companion's pages are held to it too** (the owner, with the rule): a page of a tool is a screen, and its reader is
  owed the same. Where a line speaks of a game, read the tool: its figures, its steps, its names, its keys.
- **The design record of a screen says how it meets each line**, or which line does not apply and why (a screen with no steps has
  no fourth line to meet). This is the agent's default, for the owner to revise.
- **Existing screens follow the rule when next touched**, not in a sweep (the agent's default, after the other rules here), unless
  the owner asks for a review round.

## Honest data, not dice

- **What happens in a world follows from what is in it, never from a roll of the dice, wherever the game holds the data** (owner,
  9 Dec 2026, of the RimWorld living economy, on learning that another mod's boom and recession were a dice roll each quarter: "I want
  the three-state cycle (Normal, Boom, or Recession) to NOT be random but instead be driven by real, honest, data", and "That should
  be the case wherever possible and in cases where it's the exception, there should be a strong, valid, reason"; for every game, by
  card, the same day). A boom, a shortage, a famine, a trader's route or a part failing comes from facts the game holds and a player
  could trace: the weather that tile really had, the trade that really arrived, the town that was really hit.
- **An exception names its strong, valid reason beside it**, in the design record and in a comment by the code that rolls. The usual
  one is that **the game holds no data for it** (weather far from any loaded map): then use what it does hold, or leave the effect out,
  before inventing it. Reports of the world may differ by **what each place has seen and how old its news is**, which needs no dice;
  the world under them stays honest.
- **Existing dice follow the rule when next touched**, not in a sweep (the agent's default, after the other rules here). Another
  author's dice are theirs; a tie-in may stand in for them with measured data where the owner chooses it.

## A new material is never a nuisance

- **A new material, part or step passes the five lines below before it is built** (owner, 30 Dec 2026, of cement in the RimWorld designs:
  "It'd be a genuinely good gameplay loop in my mind as long as we handle it correctly and without making it a nuisance material. Right
  now, factory floors from VFE - Factory IS an example of what nuisance steps could be. I fucking hate having to build factory
  floors."; for every game, by card, the same day: "A shared rule for every game but as per the usual, I still believe in exceptions,
  however rare"). The five lines are the agent's wording, for the owner to revise.
  1. **It is in the thing's own bill**, never a step laid down first.
  2. **It replaces a good on that bill**, and never makes the bill longer.
  3. **Only big things ask for it, in round amounts.**
  4. **It can be bought, or made in a simple way, from the first day** it is asked for.
  5. **Nothing to babysit**: no drying, spoiling or topping up for its own sake.
- **An exception is rare, and its reason stands beside it** in the design record.
- **Existing materials follow the rule when next touched**, not in a sweep (the agent's default, after the other rules here).

## Stored charge is never flattened by surprise

- **Where a battery or other store of charge is modelled in reasonable detail, the things drawing on it switch themselves off before
  it runs flat, wherever that is the sensible thing to do** (owner, 9 Dec 2026, for every game, after a parked aircraft's fridge,
  direction-finding set and radar were left on until its battery was flat and nothing could start: "the player [should] not be left
  with the surprise of a suddenly flattened battery"). The player should never come back to a dead machine they had no warning of.
- **Shed in order, and keep enough to start again.** Comforts and idle sets go first (a fridge, a heater, a radio nobody is
  listening to), then the rest; **what is needed to start the engine or generator, or to recharge, is kept to the last**, as a fuel
  heater that switches off to keep enough to start the engine already does. The threshold for each is a named value, an agent's
  proposal until the owner sets it.
- **Never shed what keeps someone alive or safe while it is in use**: cabin oxygen with someone aboard, a hoist with someone on the
  cable, life support, a fire alarm. These stay on and the player is warned instead.
- **Every switch-off is said where the player looks**: the item's own line gives the reason ("off to keep enough to start the
  engine"), and a message or alert says what was switched off and why. Each item comes back on by itself once the charge recovers,
  if the player had it on. A player's order to switch something back on is obeyed, with the warning.
- **Existing systems follow the rule when next touched**, not in a sweep (the agent's default, after the other rules here), unless the
  owner asks for a sweep.

## Why

Unplanned stories come from rules meeting each other. A behaviour that reaches nothing beyond itself can be as detailed as it
likes and still give the player nothing to tell. The four questions cost a few lines in a design record and catch that before the
work is done.
