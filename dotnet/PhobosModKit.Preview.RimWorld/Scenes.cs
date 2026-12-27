using System.Xml;
using Phobos.ModKit.Preview;
using RimWorld;
using UnityEngine;
using Verse;

namespace Phobos.ModKit.Preview.RimWorld;

/// <summary>Reads the mods' words and pictures for the scenes, as the game would with only these mods on.</summary>
public sealed partial class Game : IPreviewGame
{
    /// <summary>Where a RimWorld mod keeps what every version shares, and what is one version's own.</summary>
    static readonly string[] Parts = { "", "Common", "1.7" };

    public void Prepare(IReadOnlyList<string> modFolders)
    {
        foreach (string mod in modFolders.SelectMany(m => Parts.Select(p => Path.Combine(m, p))))
        {
            string pictures = Path.Combine(mod, "Textures"), words = Path.Combine(mod, "Languages", "English", "Keyed");
            if (Directory.Exists(pictures)) Content.Pictures.Add(pictures);
            if (!Directory.Exists(words)) continue;
            foreach (string file in Directory.GetFiles(words, "*.xml", SearchOption.AllDirectories).Order(StringComparer.Ordinal))
            {
                var document = new XmlDocument();
                document.Load(file);
                foreach (XmlElement key in document.DocumentElement!.ChildNodes.OfType<XmlElement>()) Translator.Keys[key.Name] = key.InnerText.Replace("\\n", "\n");
            }
        }
    }

    public void StartOver() => Verse.Find.StartOver();

    public void Reset()
    {
        Text.StartOver();
        RealTime.frameCount = Time.frameCount;
    }
}

/// <summary>What a RimWorld scene is made of: windows, tabs, and things standing on a map.</summary>
public static partial class RimWorldScenes
{
    /// <summary>A window, opened as the game opens it.</summary>
    public static Scene Window(this SceneList scenes, string key, string title, Func<Window> make) => scenes.Add(key, title, () =>
    {
        Window window = make();
        Verse.Find.WindowStack.Add(window);
        return new Screen(window.windowRect.size, () => { window.WindowUpdate(); window.Paint(); });
    });

    /// <summary>One tab of a thing, with that thing chosen on the map.</summary>
    public static Scene Tab<T>(this SceneList scenes, string key, string title, Func<Thing> on) where T : InspectTabBase, new() => scenes.Add(key, title, () =>
    {
        Verse.Find.Selector.SingleSelectedObject = on();
        var tab = new T();
        tab.OnOpen();
        return new Screen(tab.Sized(), tab.Paint);
    });

    /// <summary>A part of a screen on a plain ground, drawn by the mod's own calls.</summary>
    public static Scene Part(this SceneList scenes, string key, string title, Vector2 size, Action<Rect> draw) => scenes.Add(key, title, () => new Screen(size, () =>
    {
        Widgets.DrawWindowBackground(new Rect(0f, 0f, size.x, size.y));
        draw(new Rect(0f, 0f, size.x, size.y));
    }));

    /// <summary>A thing of this Def with its comps, standing on the home map.</summary>
    public static ThingWithComps Stand(string defName, float roomTemperature = 21f)
    {
        ThingDef def = DefDatabase<ThingDef>.GetNamed(defName);
        var thing = new ThingWithComps { def = def, At = Verse.Find.AnyPlayerHomeMap, RoomTemperature = roomTemperature };
        thing.InitializeComps();
        foreach (ThingComp comp in thing.AllComps) comp.PostSpawnSetup(false);
        return thing;
    }

    /// <summary>Lays these on the home map's ground, and nothing else.</summary>
    public static void Lay(params (string DefName, int Count)[] things)
    {
        List<Thing> ground = Verse.Find.AnyPlayerHomeMap.listerThings.AllThings;
        ground.Clear();
        foreach ((string defName, int count) in things)
            ground.Add(new ThingWithComps { def = DefDatabase<ThingDef>.GetNamed(defName), stackCount = count, At = Verse.Find.AnyPlayerHomeMap });
    }
}
