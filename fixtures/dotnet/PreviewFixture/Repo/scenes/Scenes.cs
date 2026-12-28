using System.IO;
using FixtureMod;
using Phobos.ModKit.Preview;
using Phobos.ModKit.Preview.RimWorld;

public sealed class FixtureScenes : IScenes
{
    public void Add(SceneList scenes)
    {
        DefFiles.Read(Path.Combine(scenes.Root, "mods/Mod/Defs"));
        scenes.Window("boat", "A boat", () => new Window_Boat());
        scenes.Window("boat-pressed", "The same, its button pressed once", () => new Window_Boat()).Click("Press me").Away();
        scenes.Window("muddle", "Words over words", () => new Window_Muddle());
        scenes.Window("harbour", "Drawn with blanks", () => new Window_Harbour());
        scenes.Window("shoal", "Blanks used as the interfaces they carry", () => new Window_Shoal());
        scenes.Window("broken", "One that fails", () => new Window_Broken());
        scenes.Window("lost", "One that points at nothing", () => new Window_Boat()).Point("no such words");
    }
}
