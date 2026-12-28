using System;
using System.Collections.Generic;
using UnityEngine;
using Verse;
namespace FixtureMod;

public class BoatDef : Def { public int masts; public List<string> crew; public BoatDef sister; public Tide tide; }

/// <summary>Draws with what the stand-ins have.</summary>
public class Window_Boat : Window
{
    int pressed;
    readonly BoatDef boat = DefDatabase<BoatDef>.GetNamed("Fixture_Sloop");
    public override Vector2 InitialSize => new(400f, 200f);
    public override void DoWindowContents(Rect inRect)
    {
        Widgets.Label(new Rect(0f, 0f, 300f, 30f), boat.label + ", " + boat.masts + " masts, with " + string.Join(" and ", boat.crew) + ", beside " + boat.sister.label);
        if (Widgets.ButtonText(new Rect(0f, 40f, 100f, 30f), "Fixture_Press".Translate())) pressed++;
        Widgets.Label(new Rect(0f, 80f, 300f, 30f), "pressed " + pressed + (new ThingDef().graphicData == null ? "" : ", with a picture"));
    }
}

/// <summary>Two texts in one place, and one with too little room.</summary>
public class Window_Muddle : Window
{
    public override Vector2 InitialSize => new(400f, 200f);
    public override void DoWindowContents(Rect inRect)
    {
        Widgets.Label(new Rect(0f, 0f, 300f, 30f), "The first of two");
        Widgets.Label(new Rect(4f, 2f, 300f, 30f), "The second of two");
        Widgets.Label(new Rect(0f, 80f, 60f, 24f), "Far more words than a box of this size has any room for");
    }
}

/// <summary>Draws with what they do not have: every shape here must come out as a blank.</summary>
public class Window_Harbour : Window_Chart
{
    public override Vector2 InitialSize => new(400f, 200f);
    protected override string Named(Tide tide) => base.Named(tide) ?? "no name";
    public override void DoWindowContents(Rect inRect)
    {
        Harbour<BoatDef>.ships++;
        int from = 1;
        Harbour<BoatDef>.Berth berth = Harbour<BoatDef>.Find(new List<BoatDef>()) ?? new Harbour<BoatDef>.Berth();
        Widgets.Label(new Rect(0f, 0f, 300f, 30f), "depth " + berth.Depth(ref from, "chart") + ", tide " + (int)berth.tide + ", " + Named(Tide.High) + ", " + (Tides() == null ? "no tides" : "tides"));
    }
}

/// <summary>Overrides a member that only an interface asks for: what is reached through the interface must be this one.</summary>
public class Buoy_Bell : Buoy { public int rung; public override void ExposeData() => rung++; }

/// <summary>Uses what they do not have as the interfaces it carries.</summary>
public class Window_Shoal : Window
{
    public override Vector2 InitialSize => new(400f, 200f);
    public override void DoWindowContents(Rect inRect)
    {
        Shoal shoal = new() { width = 2 };
        int walked = 0;
        foreach (Tide _ in shoal) walked++;
        var tides = new HashSet<Tide> { Tide.Low };
        tides.UnionWith(shoal);
        foreach (object _ in (System.Collections.IEnumerable)shoal) walked++;
        bool found = new List<Shoal> { shoal }.Contains(new Shoal { width = 2 }) && !new List<Shoal> { shoal }.Contains(new Shoal { width = 3 });
        var bell = new Buoy_Bell();
        ((IExposable)bell).ExposeData();
        bool reached = ((IMoored)bell).Reach(Tide.Low, out int depth), known = ((IDictionary<string, Tide>)bell).TryGetValue("bar", out Tide _);
        foreach (KeyValuePair<string, Tide> _ in bell) walked++;
        string said = $"walked {walked}, tides {tides.Count}, found {found}, rung {bell.rung}, ropes {((IMoored)bell).Ropes}, reached {reached} {depth}, known {known}";
        if (said != "walked 0, tides 1, found True, rung 1, ropes 0, reached False 0, known False") throw new InvalidOperationException(said);
        Widgets.Label(new Rect(0f, 0f, 360f, 60f), said);
    }
}

public class Window_Broken : Window { public override void DoWindowContents(Rect inRect) => throw new InvalidOperationException("a rope came loose"); }
