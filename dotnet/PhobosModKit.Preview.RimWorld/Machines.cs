using System.Collections;
using System.Globalization;
using System.Xml;
using RimWorld;
using UnityEngine;

// What a machine's comps and Defs use beside their screens: enough for them to be made, read and shown. Nothing here has an effect on a map.

namespace Verse
{
    public enum TickerType : byte { Never, Normal, Rare, Long }
    public enum DrawerType : byte { None, RealtimeOnly, MapMeshOnly, MapMeshAndRealTime }
    public enum ThingPlaceMode : byte { Direct, Near, Radius }

    public abstract partial class MapDrawLayer { }

    public static partial class Printer_Plane
    {
        public static void PrintPlane(MapDrawLayer layer, Vector3 center, Vector2 size, Material mat, float rot = 0f, bool flipUv = false, Vector2[]? uvs = null, Color32[]? colors = null,
            float topVerticesAltitudeBias = 0.01f, float uvzPayload = 0f) { }
    }

    public partial struct AcceptanceReport
    {
        string reason;
        bool accepted;
        public AcceptanceReport(string reason) { this.reason = reason; accepted = false; }
        public string Reason => reason;
        public bool Accepted => accepted;
        public static AcceptanceReport WasAccepted => new() { accepted = true, reason = "" };
        public static AcceptanceReport WasRejected => new("");
        public static implicit operator bool(AcceptanceReport report) => report.accepted;
        public static implicit operator AcceptanceReport(bool accepted) => accepted ? WasAccepted : WasRejected;
        public static implicit operator AcceptanceReport(string reason) => new(reason);
        public static implicit operator AcceptanceReport(TaggedString reason) => new(reason);
    }

    public partial struct CurvePoint { Vector2 loc; public CurvePoint(float x, float y) => loc = new Vector2(x, y); public Vector2 Loc => loc; public float x => loc.x; public float y => loc.y; }

    public partial class SimpleCurve : IEnumerable<CurvePoint>
    {
        readonly List<CurvePoint> points = new();
        public SimpleCurve() { }
        public SimpleCurve(IEnumerable<CurvePoint> points) => this.points.AddRange(points);
        public List<CurvePoint> Points => points;
        public int PointsCount => points.Count;
        public CurvePoint this[int i] { get => points[i]; set => points[i] = value; }
        public void Add(float x, float y, bool sort = true) => Add(new CurvePoint(x, y), sort);
        public void Add(CurvePoint point, bool sort = true)
        {
            points.Add(point);
            if (sort) points.Sort((a, b) => a.x.CompareTo(b.x));
        }

        public float Evaluate(float x)
        {
            if (points.Count == 0) return 0f;
            int after = points.FindIndex(p => p.x >= x);
            if (after <= 0) return (after < 0 ? points[^1] : points[0]).y;
            CurvePoint a = points[after - 1], b = points[after];
            return Mathf.Lerp(a.y, b.y, (x - a.x) / (b.x - a.x));
        }

        public IEnumerator<CurvePoint> GetEnumerator() => points.GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => points.GetEnumerator();
    }

    public partial class ThingDefCountClass
    {
        public ThingDef thingDef = null!;
        public int count;
        public ThingDefCountClass() { }
        public ThingDefCountClass(ThingDef thingDef, int count) { this.thingDef = thingDef; this.count = count; }
        public string Label => count + "x " + thingDef?.label;
        public string LabelCap => Label.CapitalizeFirst();
    }

    /// <summary>A mod's Def reads its own short forms with this.</summary>
    public static partial class ParseHelper
    {
        public static T FromString<T>(string str) => (T)FromString(str, typeof(T))!;
        public static object FromString(string str, Type itemType) => Read(itemType, str)!;
        public static float ParseFloat(string str) => float.Parse(str, CultureInfo.InvariantCulture);

        static float[] Numbers(string words, char between) => words.Replace("RGBA", "").Trim().Trim('(', ')').Split(between).Select(n => float.Parse(n, CultureInfo.InvariantCulture)).ToArray();

        /// <summary>The value this text stands for, or null for a type that is not written as one text.</summary>
        internal static object? Read(Type type, string text)
        {
            string words = text.Trim();
            type = Nullable.GetUnderlyingType(type) ?? type;
            if (type == typeof(string)) return words.Replace("\\n", "\n");
            if (type == typeof(TaggedString)) return new TaggedString(words);
            if (type == typeof(bool)) return words.Equals("true", StringComparison.OrdinalIgnoreCase);
            if (type.IsEnum) return Enum.TryParse(type, words, true, out object? one) ? one : null;
            if (type == typeof(Type)) return Phobos.ModKit.Preview.RimWorld.DefFiles.TypeOf(words);
            if (type.IsPrimitive) return Convert.ChangeType(words, type, CultureInfo.InvariantCulture);
            if (type == typeof(Vector2)) { float[] n = Numbers(words, ','); return new Vector2(n[0], n[^1]); }
            if (type == typeof(Vector3)) { float[] n = Numbers(words, ','); return new Vector3(n[0], n[1], n[2]); }
            if (type == typeof(IntVec2)) { float[] n = Numbers(words, ','); return new IntVec2((int)n[0], (int)n[^1]); }
            if (type == typeof(IntVec3)) { float[] n = Numbers(words, ','); return new IntVec3((int)n[0], (int)n[1], (int)n[2]); }
            if (type == typeof(FloatRange)) { float[] n = Numbers(words, '~'); return new FloatRange(n[0], n[^1]); }
            if (type == typeof(IntRange)) { float[] n = Numbers(words, '~'); return new IntRange((int)n[0], (int)n[^1]); }
            if (type == typeof(CurvePoint)) { float[] n = Numbers(words, ','); return new CurvePoint(n[0], n[1]); }
            if (type != typeof(Color)) return null;
            float[] c = Numbers(words, ',');
            float most = c.Any(v => v > 1f) ? 255f : 1f;
            return new Color(c[0] / most, c[1] / most, c[2] / most, c.Length > 3 ? c[3] / most : 1f);
        }
    }

    public static partial class GenTemperature { public static bool PushHeat(IntVec3 c, Map map, float energy) => true; }
    public static partial class ThingMaker { public static Thing MakeThing(ThingDef def, ThingDef? stuff = null) { var made = (Thing)Activator.CreateInstance(def.thingClass)!; made.def = def; (made as ThingWithComps)?.InitializeComps(); return made; } }
    public static partial class GenPlace { public static bool TryPlaceThing(Thing thing, IntVec3 center, Map map, ThingPlaceMode mode, Action<Thing, int>? placedAction = null, Predicate<IntVec3>? nearPlaceValidator = null, Rot4? rot = null, int squareRadius = 1) { map.listerThings.AllThings.Add(thing); thing.At = map; return true; } }

    public partial class CompProperties_HeatPusher : CompProperties { public float heatPerSecond, heatPushMaxTemperature = 99999f, heatPushMinTemperature = -99999f; public CompProperties_HeatPusher() => compClass = typeof(CompHeatPusher); }
    public partial class CompHeatPusher : ThingComp { public bool enabled = true; public CompProperties_HeatPusher Props => (CompProperties_HeatPusher)props; public virtual bool ShouldPushHeatNow => enabled; }
    public partial class CompHeatPusherPowered : CompHeatPusher { protected CompPowerTrader powerComp = null!; protected CompRefuelable refuelableComp = null!; protected CompBreakdownable breakdownableComp = null!; }

    public static partial class Scribe_Deep { public static void Look<T>(ref T target, string label, params object[] ctorArgs) { } }
    public static partial class Scribe_References { public static void Look<T>(ref T refee, string label, bool saveDestroyedThings = false) { } }
    public static partial class Scribe_Collections
    {
        public static void Look<T>(ref List<T> list, string label, LookMode lookMode = LookMode.Undefined, params object[] ctorArgs) { }
        public static void Look<K, V>(ref Dictionary<K, V> dict, string label, LookMode keyLookMode = LookMode.Undefined, LookMode valueLookMode = LookMode.Undefined) where K : notnull { }
    }

    public enum MenuOptionPriority : byte { DisabledOption, GoHere, VeryLow, Low, Default, High, AttackEnemy, RescueOrCapture, SummonThreat, InitiateSocial, UnloadCaravan }

    public partial class FloatMenuOption
    {
        public string Label { get; set; }
        public Action action;
        public bool Disabled => action == null;
        public FloatMenuOption(string label, Action action, MenuOptionPriority priority = MenuOptionPriority.Default, Action<Rect>? mouseoverGuiAction = null, Thing? revalidateClickTarget = null, float extraPartWidth = 0f,
            Func<Rect, bool>? extraPartOnGUI = null, RimWorld.Planet.WorldObject? revalidateWorldClickTarget = null, bool playSelectionSound = true, int orderInPriority = 0) { Label = label; this.action = action; }
    }

    /// <summary>A menu, drawn as a plain list in a window of its own; a scene's picture is of the window it was opened from.</summary>
    public partial class FloatMenu : Window
    {
        protected readonly List<FloatMenuOption> options;
        public FloatMenu(List<FloatMenuOption> options) => this.options = options;
        public override Vector2 InitialSize => new(300f, options.Count * 30f);
        protected override float Margin => 0f;
        public override void DoWindowContents(Rect inRect)
        {
            for (int i = 0; i < options.Count; i++)
            {
                if (Widgets.ButtonText(new Rect(0f, i * 30f, inRect.width, 30f), options[i].Label) && options[i].action is { } act) { Close(); act(); }
            }
        }
    }
}

namespace RimWorld
{
    using Verse;

    public partial class CompProperties_Breakdownable : CompProperties { public CompProperties_Breakdownable() => compClass = typeof(CompBreakdownable); }
    public partial class CompBreakdownable : ThingComp { public bool BrokenDown { get; set; } public void DoBreakdown() => BrokenDown = true; }
    public static partial class BreakdownableUtility { public static bool IsBrokenDown(this Thing t) => t.TryGetComp<CompBreakdownable>() is { BrokenDown: true }; }
    public partial class CompPowerPlant : CompPowerTrader { protected CompRefuelable refuelableComp = null!; protected CompBreakdownable breakdownableComp = null!; protected virtual float DesiredPowerOutput => -Props.PowerConsumption; public virtual void UpdateDesiredPowerOutput() => PowerOutput = DesiredPowerOutput; }

    public partial class MapMeshFlagDef : Def { public ulong mask; public static implicit operator ulong(MapMeshFlagDef def) => def.mask; }
    public static partial class MapMeshFlagDefOf { public static MapMeshFlagDef Things = new(), Buildings = new(), PowerGrid = new(); }

    public partial struct StatRequest { Thing thing; public static StatRequest For(Thing thing) => new() { thing = thing }; public Thing Thing => thing; public bool HasThing => thing != null; }
    public abstract partial class StatPart { public float priority; public StatDef parentStat = null!; public abstract void TransformValue(StatRequest req, ref float val); public abstract string ExplanationPart(StatRequest req); public virtual IEnumerable<string> ConfigErrors() => Enumerable.Empty<string>(); }

    public enum MainTabWindowAnchor : byte { Left, Right }
    public partial class MainButtonDef : Def { }

    /// <summary>A window of the bar at the foot of the game's screen.</summary>
    public abstract partial class MainTabWindow : Window
    {
        public MainButtonDef def = null!;
        protected MainTabWindow() { layer = WindowLayer.GameUI; soundAppear = null!; }
        public virtual Vector2 RequestedTabSize => new(1010f, 684f);
        public virtual MainTabWindowAnchor Anchor => MainTabWindowAnchor.Left;
        public override Vector2 InitialSize => RequestedTabSize;
    }
}

namespace RimWorld.Planet
{
    public partial class WorldObject { public virtual string Label => ""; public virtual string LabelCap => ""; public PlanetTile Tile { get; set; } }
    public abstract partial class WITab : Verse.InspectTabBase { protected WorldObject SelObject => (Verse.Find.Selector.SingleSelectedObject as WorldObject)!; }
}

namespace RimWorld
{
    using Verse;

    public partial class QuickSearchFilter
    {
        public string Text { get; set; } = "";
        public bool Active => Text.Trim().Length > 0;
        public bool Matches(string value) => !Active || value.Contains(Text.Trim(), StringComparison.OrdinalIgnoreCase);
        public bool Matches(ThingDef td) => Matches(td.label ?? "");
    }

    public partial class QuickSearchWidget
    {
        public QuickSearchFilter filter = new();
        public bool noResultsMatched;
        public Color inactiveTextColor = Color.white;
        public const float WidgetHeight = 24f, IconSize = 18f, IconMargin = 4f;

        public void OnGUI(Rect rect, Action? onFilterChange = null, Action? onClear = null)
        {
            string text = Widgets.TextField(new Rect(rect.x + IconSize + IconMargin, rect.y, rect.width - IconSize - IconMargin, rect.height), filter.Text);
            if (text == filter.Text) return;
            filter.Text = text;
            onFilterChange?.Invoke();
        }

        public void Reset() => filter.Text = "";
        public void Focus() { }
        public void Unfocus() { }
        public bool CurrentlyFocused() => false;
    }
}
