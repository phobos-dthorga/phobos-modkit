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
        Widgets.Label(new Rect(0f, 80f, 300f, 30f), "pressed " + pressed);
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

public class Window_Broken : Window { public override void DoWindowContents(Rect inRect) => throw new InvalidOperationException("a rope came loose"); }
