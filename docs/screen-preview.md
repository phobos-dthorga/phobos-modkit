# Screen-preview: our windows drawn to pictures without the game

Runs a mod's own built code against small stand-ins for the game and saves what each window draws as a PNG, in seconds, with the game
closed. For a session that changes a screen and must look at it, and for a person choosing how one should look.

## Read this first

- **A picture is never proof.** It shows layout, words, colours and our own art. How a screen behaves, sounds and feels is only seen in
  the game, and only the owner's word passes it. [`pictures`](pictures.md) and [`game-runs`](game-runs.md) take pictures of the game itself.
- **It runs the repository's own mod files, and no others.** Every assembly in the config must lie in the repository and name the project
  it is built from. Another author's file is never run, here as everywhere in the kit.
- **It draws the file as it was last built.** When the source is newer the report says so; `--build` builds it first.
- **Windows only**, with the .NET SDK, from the kit's own checkout.
- **Fonts are close, not the same.** Words may be a little wider or narrower than in the game, so leave some air.
- **The game's own pictures show as a magenta check**: no file of the game is read.

## Examples

```text
python -m phobos_modkit screen-preview draw --root ../../..                       every scene, and what changed since last time
python -m phobos_modkit screen-preview draw --root ../../.. --scene parts-rack    one scene
python -m phobos_modkit screen-preview draw --root ../../.. --build --scale 2     the source as it stands, twice as large
python -m phobos_modkit screen-preview list --root ../../..                       the scenes there are
```

## Reports and options

<!-- generated: options screen-preview -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | The scenes a repository has. Builds the scenes first, in the kit's cache. | runs other programs |
| `draw` | Draw the scenes, and say what changed since the last drawing and what looks wrong. Runs the repository's own mod files, and writes pictures only in the kit's cache or the folder named. | runs other programs |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) | `.` |
| `--build` | all | build the mods' own projects first, so the pictures show the source as it stands |  |
| `--scene KEY` | `draw` | draw only this scene; may be given more than once. Repeatable. |  |
| `--out VALUE` | `draw` | the folder for the pictures (default: one of the repository's own in the kit's cache) |  |
| `--scale VALUE` | `draw` | how large to draw: 2 shows small print better (default 1). One of `1`, `1.5`, `2`. | `1` |
| `--strict` | `draw` | exit 1 when anything looks wrong, not only when a scene fails |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

`config/screen-previews.json` in the repository:

```json
{
  "schemaVersion": 1,
  "game": "rimworld",
  "mods": ["mods/PhobosFramework"],
  "assemblies": [{"file": "mods/PhobosFramework/1.7/Assemblies/PhobosFramework.dll",
                  "project": "src/PhobosFramework/PhobosFramework.csproj"}],
  "scenes": ["tools/Previews/*.cs"]
}
```

| Field | What it says |
| --- | --- |
| `game` | Whose stand-ins to use: a folder under `games/` with a `preview.json` |
| `mods` | The mod folders whose words and pictures are read |
| `assemblies` | The built files that run, each with the project it is built from |
| `scenes` | Patterns for the C# files that hold the scenes |

### Writing a scene

A scene file has a class with `IScenes`. What to point at is found by its words, so a scene still holds when the layout moves.

```csharp
public sealed class BoatScenes : IScenes
{
    public void Add(SceneList scenes)
    {
        DefFiles.Read(Path.Combine(scenes.Root, "mods/Boats/Common/Defs"));
        scenes.Window("boat", "A boat's window", () => new Dialog_Boat(Boat()));
        scenes.Window("boat-sail", "The same, after a click", () => new Dialog_Boat(Boat())).Click("Raise sail").Away();
        scenes.Tab<ITab_Boat>("boat-tab", "A boat's tab", () => Boat().parent);
    }

    static CompBoat Boat() => RimWorldScenes.Stand("Boats_Sloop").GetComp<CompBoat>();
}
```

| Call | What it does |
| --- | --- |
| `Window`, `Tab<T>`, `Part` | A window, a thing's tab with that thing chosen, or a piece of a screen on a plain ground |
| `.Point(words, which)`, `.Click(...)`, `.Scroll(words, by)`, `.Away()` | What is done before the picture is kept; `which` counts from the top. A place in figures works too |
| `DefFiles.Read(paths)` | Reads Defs from the mod's own XML into the mod's own classes |
| `RimWorldScenes.Stand(defName, temperature)` | A thing with its comps, standing on the home map |
| `RimWorldScenes.Lay((defName, count)...)` | What lies on the map's ground |
| `Inside.Get`, `Set`, `Call` | Reaches what a mod keeps to itself, to set up a state that takes hours of play |

**Let the mod work its own figures out**: move `Find.TickManager.TicksGame` on and call the comp's own update, rather than writing
numbers a player would never see. Every scene starts from a new game, so none depends on another.

## Outputs

One PNG for each scene, and `index.html`, a dark page of them all with a changed picture beside what it was. The report says, for each:

| It says | What it means |
| --- | --- |
| new, changed, same | Against the last picture in the same folder; the last one is kept in `before/`. A few pixels that each stand alone are no change: Windows draws the same letters a pixel apart now and then |
| has no room for all its words | The words are taller than their place, or cut |
| lies over, lies over the button | Words run into other words, or into a button |
| What the code said | The game's errors and warnings, a word or picture that is missing |
| Parts of the game it asked for that give nothing here | Blanks the drawing came to. A picture that looks wrong is usually explained here |

With `--json`, `data.folder` is where the pictures are and `data.scenes` holds each scene's `key`, `title`, `file`, `width`, `height`,
`state`, `failed`, `findings`, `said`, `tips` (what the pointer brought up) and `blanks`.

### Stand-ins and blanks

The stand-ins are hand-written C# in `dotnet/PhobosModKit.Preview.*`, with the game's names and shapes and our own, simpler, working.
**What they lack is written by the tool**: it reads which of the game's members the mod names, takes their shapes from the reference
assemblies the mod is built against, and makes each one blank, with the interfaces it declares. A `foreach` over a blank ends at once. So a new window usually draws at once, and one that needs more fails with
the name of what it came to. Give the stand-ins that one by hand when a scene deserves it.

## Effects

- Runs `dotnet build` and the program it makes. With `--build`, builds the mods' own projects, as any build of them does.
- Writes only in the kit's cache (`screen-preview/`) and the folder `--out` names. Never starts, reads or writes the game.

## Failures and exit codes

| Code | Meaning |
| --- | --- |
| 0 | Every scene drawn |
| 1 | A scene failed, or with `--strict` anything looks wrong |
| 2 | No config, a fault in it, or no scene of that name |
| 3 | It could not draw: not Windows, no .NET SDK, a build that failed (with the compiler's words) |

- **"NullReferenceException", with blanks named**: the window asked the last blank for something and got nothing. Set it up in the scene,
  or write a stand-in.
- **"the stand-ins do not have what it asks for"**: usually a library that is neither the game nor ours.

## Limits

- The planet, pawns, factions and other mods' code are not stood in for. A window that needs them draws its empty state or fails.
- Patches are not run, neither ours nor XML ones, and no Def of the game is read.
- It finds words in the wrong place. Whether a screen is good to look at is for a person.
- **Another game** needs a `games/<game>/preview.json`, a stand-in project for its own interface classes, and a mod folder's layout. A
  Unity game shares the engine's stand-ins (`-p:StandsInFor` names its assembly); another engine needs its own.
