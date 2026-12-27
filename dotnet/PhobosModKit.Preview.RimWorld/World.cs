using Phobos.ModKit.Preview;
using RimWorld;
using RimWorld.Planet;
using UnityEngine;

namespace Verse
{
    public partial interface IExposable { void ExposeData(); }
    public enum LoadSaveMode : byte { Inactive, Saving, LoadingVars, ResolvingCrossRefs, PostLoadInit }
    public enum LookMode : byte { Undefined, Value, Deep, Reference, Def, LocalTargetInfo, TargetInfo, GlobalTargetInfo, BodyPart }
    public enum ProgramState : byte { Entry, MapInitializing, Playing }
    public enum DestroyMode : byte { Vanish, WillReplace, KillFinalize, KillFinalizeLeavingsOnly, Deconstruct, FailConstruction, Cancel, Refund, QuestLogic }
    public enum ThingRequestGroup : byte { Undefined }
    public enum WindowLayer : byte { GameUI, Dialog, SubSuper, Super }

    public partial struct IntVec3 : IEquatable<IntVec3>
    {
        public int x, y, z;
        public IntVec3(int x, int y, int z) { this.x = x; this.y = y; this.z = z; }
        public static IntVec3 Zero = default;
        public static IntVec3 Invalid = new(-1000, -1000, -1000);
        public bool IsValid => y >= 0;
        public static bool operator ==(IntVec3 a, IntVec3 b) => a.Equals(b);
        public static bool operator !=(IntVec3 a, IntVec3 b) => !a.Equals(b);
        public bool Equals(IntVec3 o) => x == o.x && y == o.y && z == o.z;
        public override bool Equals(object? o) => o is IntVec3 v && Equals(v);
        public override int GetHashCode() => HashCode.Combine(x, y, z);
    }

    public partial struct IntVec2 { public int x, z; public IntVec2(int x, int z) { this.x = x; this.z = z; } }
    public partial struct Rot4 { byte way; public Rot4(int way) => this.way = (byte)way; public int AsInt => way; public static Rot4 North = new(0), East = new(1), South = new(2), West = new(3); }
    public partial struct FloatRange { public float min, max; public FloatRange(float min, float max) { this.min = min; this.max = max; } }
    public partial struct IntRange { public int min, max; public IntRange(int min, int max) { this.min = min; this.max = max; } }
    public partial struct TargetInfo { public TargetInfo(IntVec3 cell, Map map, bool allowNullMap = false) { } public TargetInfo(Thing thing) { } public static implicit operator TargetInfo(Thing thing) => new(thing); }
    public partial class LookTargets { public LookTargets() { } public static implicit operator LookTargets(Thing t) => new(); public static implicit operator LookTargets(TargetInfo t) => new(); }

    public abstract partial class Entity
    {
        public abstract string LabelCap { get; }
        public abstract string Label { get; }
        public virtual string LabelShort => LabelCap;
        public virtual string LabelShortCap => LabelShort.CapitalizeFirst();
    }

    public partial class Thing : Entity
    {
        static int nextId = 1;
        public ThingDef def = null!;
        public int thingIDNumber = nextId++;
        public int stackCount = 1;
        /// <summary>Where a scene stands it; a scene sets these.</summary>
        public Map? At;
        public float RoomTemperature = 21f;
        public override string Label => def.label;
        public override string LabelCap => Label.CapitalizeFirst();
        public virtual string LabelNoCount => def.label;
        public virtual string LabelCapNoCount => LabelNoCount.CapitalizeFirst();
        public override string LabelShort => LabelNoCount;
        public virtual Faction Faction => Faction.OfPlayer;
        public bool Spawned => At != null;
        public bool Destroyed => false;
        public Map Map => At!;
        public Map MapHeld => At!;
        public IntVec3 Position { get; set; }
        public IntVec3 PositionHeld => Position;
        public Rot4 Rotation { get; set; }
        public virtual Vector3 DrawPos => new(Position.x + 0.5f, 0f, Position.z + 0.5f);
        public ThingDef Stuff => null!;
        public float AmbientTemperature => RoomTemperature;
        public virtual int HitPoints { get; set; } = 100;
        public int MaxHitPoints => 100;
    }

    public partial class ThingWithComps : Thing
    {
        readonly List<ThingComp> comps = new();
        public List<ThingComp> AllComps => comps;
        public T GetComp<T>() where T : ThingComp => comps.OfType<T>().FirstOrDefault()!;
        public T TryGetComp<T>() where T : ThingComp => GetComp<T>();
        public void InitializeComps()
        {
            foreach (CompProperties props in def.comps)
            {
                var comp = (ThingComp)Activator.CreateInstance(props.compClass)!;
                comp.parent = this;
                comps.Add(comp);
                comp.Initialize(props);
            }
        }
        public void BroadcastCompSignal(string signal) { foreach (ThingComp comp in comps) comp.ReceiveCompSignal(signal); }
    }

    public partial class Building : ThingWithComps { }
    public partial class Pawn : ThingWithComps { }

    public abstract partial class SectionLayer : MapDrawLayer { }
    public partial interface IThingHolder { }

    public abstract partial class ThingComp
    {
        public ThingWithComps parent = null!;
        public CompProperties props = null!;
        public virtual void Initialize(CompProperties props) => this.props = props;
        public virtual void ReceiveCompSignal(string signal) { }
        public virtual void PostExposeData() { }
        public virtual void PostSpawnSetup(bool respawningAfterLoad) { }
        public virtual void PostDeSpawn(Map map, DestroyMode mode = DestroyMode.Vanish) { }
        public virtual void PostDestroy(DestroyMode mode, Map previousMap) { }
        public virtual void PostPostMake() { }
        public virtual void CompTick() { }
        public virtual void CompTickRare() { }
        public virtual void CompTickLong() { }
        public virtual bool DontDrawParent() => false;
        public virtual void PostDraw() { }
        public virtual void PostPrintOnto(SectionLayer layer) { }
        public virtual string CompInspectStringExtra() => null!;
        public virtual string TransformLabel(string label) => label;
        public virtual IEnumerable<Gizmo> CompGetGizmosExtra() => Enumerable.Empty<Gizmo>();
    }

    public static partial class ThingCompUtility { public static T TryGetComp<T>(this Thing thing) where T : ThingComp => (thing as ThingWithComps)?.GetComp<T>()!; }

    public partial class ListerThings
    {
        readonly List<Thing> all = new();
        public List<Thing> AllThings => all;
        /// <summary>Whatever a scene laid on the map: a scene lays only what its screen should list, so the group asked for is not looked at.</summary>
        public List<Thing> ThingsInGroup(ThingRequestGroup group) => all;
        public List<Thing> ThingsOfDef(ThingDef def) => all.Where(t => t.def == def).ToList();
    }

    public partial class MapDrawer { public void MapMeshDirty(IntVec3 cell, ulong flags) { } }
    public partial class ResourceCounter { }

    public partial class Map
    {
        public ListerThings listerThings = new();
        public MapDrawer mapDrawer = new();
        public int uniqueID;
        public bool IsPlayerHome => true;
        public PlanetTile Tile => new(0);
        readonly List<object> parts = new();
        public T GetComponent<T>() where T : MapComponent
        {
            T? had = parts.OfType<T>().FirstOrDefault();
            if (had == null) parts.Add(had = (T)Activator.CreateInstance(typeof(T), this)!);
            return had;
        }
    }

    public abstract partial class MapComponent
    {
        public Map map;
        protected MapComponent(Map map) => this.map = map;
        public virtual void MapComponentUpdate() { } public virtual void MapComponentTick() { } public virtual void MapComponentOnGUI() { }
        public virtual void ExposeData() { } public virtual void FinalizeInit() { } public virtual void MapGenerated() { } public virtual void MapRemoved() { }
    }

    public abstract partial class GameComponent
    {
        public virtual void GameComponentUpdate() { } public virtual void GameComponentTick() { } public virtual void GameComponentOnGUI() { }
        public virtual void ExposeData() { } public virtual void FinalizeInit() { } public virtual void StartedNewGame() { } public virtual void LoadedGame() { }
    }

    public partial class TickManager { public int TicksGame { get; set; } = 5_000_000; public int TicksAbs => TicksGame; public bool Paused => true; }

    public partial class Game
    {
        public TickManager tickManager = new();
        readonly List<GameComponent> parts = new();
        public T GetComponent<T>() where T : GameComponent
        {
            T? had = parts.OfType<T>().FirstOrDefault();
            if (had != null) return had;
            object made = typeof(T).GetConstructor(new[] { typeof(Game) }) is { } takesGame ? takesGame.Invoke(new object[] { this }) : Activator.CreateInstance(typeof(T))!;
            parts.Add(had = (T)made);
            return had;
        }
    }

    public static partial class Current { public static Game Game { get; set; } = new(); public static ProgramState ProgramState => ProgramState.Playing; }

    public static partial class Find
    {
        static Map home = new();
        /// <summary>A new game with one empty home map, the pointer on nothing.</summary>
        internal static void StartOver()
        {
            Current.Game = new Game();
            home = new Map();
            Maps.Clear();
            Maps.Add(home);
            foreach (Window left in windows.Windows.ToList()) windows.TryRemove(left, false);
            selector.SingleSelectedObject = null;
        }
        static readonly WindowStack windows = new();
        static readonly Selector selector = new();
        public static TickManager TickManager => Current.Game.tickManager;
        public static WindowStack WindowStack => windows;
        public static Selector Selector => selector;
        public static Map AnyPlayerHomeMap => home;
        public static Map CurrentMap => home;
        public static List<Map> Maps { get; } = new() { home };
    }

    public static partial class Prefs { public static bool DevMode { get; set; } public static float UIScale => 1f; public static bool ShowRealtimeClock => false; }
    public static partial class DebugSettings { public static bool godMode; }
    public static partial class RealTime { public static float LastRealTime => Time.realtimeSinceStartup; public static float deltaTime = 0.05f; public static int frameCount; }
    public static partial class GenTicks { public const int TicksPerRealSecond = 60, TickRareInterval = 250, TickLongInterval = 2000; public static int TicksGame => Find.TickManager.TicksGame; public static int TicksAbs => TicksGame; }
    public static partial class Gen { public static int HashCombineInt(int seed, int value) => (int)(seed ^ value + 2654435769u + (seed << 6) + (seed >> 2)); public static bool IsHashIntervalTick(this Thing t, int interval) => false; }
    public static partial class GenCollection
    {
        public static bool Any<T>(this List<T> list, Predicate<T> predicate) => list.Exists(predicate);
        public static bool NullOrEmpty<T>(this IList<T> list) => list == null || list.Count == 0;
        public static int Count<T>(this List<T> list, Predicate<T> predicate) => list.FindAll(predicate).Count;
        public static T FirstOrDefault<T>(this List<T> list, Predicate<T> predicate) => list.Find(predicate)!;
        public static T FirstOrFallback<T>(this IEnumerable<T> source, Func<T, bool> predicate, T fallback = default!) => source.Where(predicate).DefaultIfEmpty(fallback).First();
        public static T MaxByWithFallback<T, K>(this IEnumerable<T> source, Func<T, K> selector, T fallback = default!) => source.DefaultIfEmpty(fallback).MaxBy(selector)!;
        public static bool ListsEqual<T>(List<T> a, List<T> b) where T : class => a.SequenceEqual(b);
        public static int RemoveAll<K, V>(this Dictionary<K, V> dictionary, Predicate<KeyValuePair<K, V>> predicate) where K : notnull
        {
            List<K> gone = dictionary.Where(p => predicate(p)).Select(p => p.Key).ToList();
            foreach (K key in gone) dictionary.Remove(key);
            return gone.Count;
        }
    }

    public static partial class GenTypes { public static Type? GetTypeInAnyAssembly(string typeName, string? namespaceIfAmbiguous = null) => Phobos.ModKit.Preview.RimWorld.DefFiles.TypeOf(typeName); }

    public static partial class Log
    {
        public static void Message(string words) { }
        public static void Warning(string words)
        {
            // Our own logger says once that the engine's log is not where it was. It never is here, so that is no news.
            if (!words.Contains("engine's log categories", StringComparison.Ordinal)) Surface.Say("warning: " + words);
        }

        public static void Error(string words) => Surface.Say("error: " + words);
        public static void ErrorOnce(string words, int key) => Error(words);
        public static void WarningOnce(string words, int key) => Warning(words);
        public static void ResetMessageCount() { }
    }

    public static partial class Messages { public static void Message(string text, LookTargets lookTargets, MessageTypeDef def, bool historical = true) { } public static void Message(string text, MessageTypeDef def, bool historical = true) { } }
    public static partial class LongEventHandler { public static bool AnyEventNowOrWaiting => false; public static void ExecuteWhenFinished(Action action) => action(); }
    public static partial class ModsConfig { public static bool IsActive(string packageId) => false; public static bool RoyaltyActive => true; public static bool IdeologyActive => true; public static bool BiotechActive => true; public static bool AnomalyActive => true; public static bool OdysseyActive => true; }
    public static partial class LoadedModManager { public static List<ModContentPack> RunningModsListForReading { get; } = new(); }

    public abstract partial class Mod
    {
        ModSettings? settings;
        protected Mod(ModContentPack content) => Content = content;
        public ModContentPack Content { get; }
        public T GetSettings<T>() where T : ModSettings, new() => (T)(settings ??= new T());
        public virtual void WriteSettings() { }
        public virtual void DoSettingsWindowContents(Rect inRect) { }
        public virtual string SettingsCategory() => "";
    }

    public abstract partial class ModSettings : IExposable { public virtual void ExposeData() { } public void Write() { } }

    // ---- Nothing is saved or read here: a screen's own state starts new for every picture ----
    public static partial class Scribe { public static LoadSaveMode mode = LoadSaveMode.Inactive; }
    public static partial class Scribe_Values { public static void Look<T>(ref T value, string label, T defaultValue = default!, bool forceSave = false) { } }
    public static partial class Scribe_Defs { public static void Look<T>(ref T value, string label) where T : Def, new() { } }

    public abstract partial class Gizmo { }
    public abstract partial class Command : Gizmo { public string defaultLabel = null!, defaultDesc = null!; public Texture icon = null!; }
    public partial class Command_Action : Command { public Action action = null!; }
    public partial class Command_Toggle : Command { public Func<bool> isActive = null!; public Action toggleAction = null!; }

    // ---- Windows and tabs ----

    public partial interface IWindowDrawing { }

    public abstract partial class Window
    {
        public const float StandardMargin = 18f;
        public Rect windowRect;
        public WindowLayer layer = WindowLayer.Dialog;
        public string optionalTitle = null!;
        public bool doCloseX, doCloseButton, closeOnAccept = true, closeOnCancel = true, closeOnClickedOutside, forcePause, preventCameraMotion = true, doWindowBackground = true;
        public bool onlyOneOfTypeAllowed = true, absorbInputAroundWindow, resizeable, draggable, drawShadow = true, focusWhenOpened = true;
        public SoundDef soundAppear = null!, soundClose = null!, soundAmbient = null!;
        protected Window(IWindowDrawing? customWindowDrawing = null) { }
        public virtual Vector2 InitialSize => new(500f, 500f);
        protected virtual float Margin => StandardMargin;
        public virtual bool IsDebug => false;
        public bool IsOpen => Find.WindowStack.IsOpen(this);
        public virtual void PreOpen() => SetInitialSizeAndPosition();
        public virtual void PostOpen() { }
        public virtual void PreClose() { }
        public virtual void PostClose() { }
        public virtual void WindowUpdate() { }
        public virtual void ExtraOnGUI() { }
        public abstract void DoWindowContents(Rect inRect);
        public virtual void Close(bool doCloseSound = true) => Find.WindowStack.TryRemove(this, doCloseSound);

        protected virtual void SetInitialSizeAndPosition()
        {
            Vector2 size = InitialSize;
            windowRect = new Rect((UI.screenWidth - size.x) / 2f, (UI.screenHeight - size.y) / 2f, size.x, size.y).Rounded();
        }

        /// <summary>Draws the whole window with its corner at (0, 0): its frame, its close mark, then what the mod draws.</summary>
        internal void Paint()
        {
            Rect at = new(0f, 0f, windowRect.width, windowRect.height);
            if (doWindowBackground) Widgets.DrawWindowBackground(at);
            // The mark is asked first, so it has the click, and what the window draws lies under it.
            if (doCloseX && Widgets.CloseButtonFor(at)) Close();
            Rect inside = at.ContractedBy(Margin);
            Widgets.BeginGroup(inside);
            DoWindowContents(new Rect(0f, 0f, inside.width, inside.height));
            Widgets.EndGroup();
        }
    }

    public partial class WindowStack
    {
        readonly List<Window> open = new();
        public IList<Window> Windows => open;
        public bool IsOpen(Window window) => open.Contains(window);
        public bool IsOpen<T>() => open.OfType<T>().Any();
        public T WindowOfType<T>() where T : class => open.OfType<T>().FirstOrDefault()!;
        public Window GetWindowAt(Vector2 at) => open.LastOrDefault(w => w.windowRect.Contains(at))!;
        public void Add(Window window) { window.PreOpen(); open.Add(window); window.PostOpen(); }
        public bool TryRemove(Type windowType, bool doCloseSound = true) => open.FirstOrDefault(w => w.GetType() == windowType) is { } it && TryRemove(it, doCloseSound);
        public bool TryRemove(Window window, bool doCloseSound = true)
        {
            if (!open.Contains(window)) return false;
            window.PreClose();
            open.Remove(window);
            window.PostClose();
            return true;
        }
    }

    public abstract partial class InspectTabBase
    {
        public string labelKey = null!, tutorTag = null!;
        protected Vector2 size;
        /// <summary>The top of the inspect pane on a tall screen: a tab has all the height it asks for.</summary>
        protected virtual float PaneTopY => UI.screenHeight - 165f;
        protected virtual bool StillValid => true;
        public virtual bool IsVisible => true;
        public virtual bool Hidden => false;
        protected virtual void UpdateSize() { }
        protected abstract void FillTab();
        protected virtual void CloseTab() { }
        protected virtual void ExtraOnGUI() { }
        public virtual void OnOpen() { }
        public virtual void TabUpdate() { }
        public virtual void TabTick() { }

        internal Vector2 Sized() { UpdateSize(); return size; }

        internal void Paint()
        {
            Widgets.DrawWindowBackground(new Rect(0f, 0f, size.x, size.y));
            if (Widgets.CloseButtonFor(new Rect(0f, 0f, size.x, size.y))) CloseTab();
            FillTab();
        }
    }
}

namespace RimWorld
{
    using Verse;

    public partial class Faction { static readonly Faction player = new() { IsPlayer = true }; public static Faction OfPlayer => player; public static Faction OfPlayerSilentFail => player; public bool IsPlayer { get; private init; } public string Name { get; set; } = ""; }
    public static partial class ForbidUtility { public static bool IsForbidden(this Thing t, Faction faction) => false; }

    public partial class Selector { public object? SingleSelectedObject { get; set; } public Thing SingleSelectedThing => (SingleSelectedObject as Thing)!; public List<object> SelectedObjectsListForReading => SingleSelectedObject is { } it ? new() { it } : new(); }

    public abstract partial class ITab : InspectTabBase
    {
        protected object SelObject => Find.Selector.SingleSelectedObject!;
        protected Thing SelThing => (SelObject as Thing)!;
        protected Pawn SelPawn => (SelObject as Pawn)!;
    }

    public static partial class GenLocalDate { public static int HourOfDay(Thing thing) => Find.TickManager.TicksGame / GenDate.TicksPerHour % 24; }
    public static partial class GenDate
    {
        public const int TicksPerHour = 2500, TicksPerDay = 60000, TicksPerQuadrum = 900000, TicksPerYear = 3600000;
        public static string ToStringTicksToPeriod(this int numTicks, bool allowSeconds = true, bool shortForm = false, bool canUseDecimals = true, bool allowYears = true, bool canUseDecimalsShortForm = false)
        {
            float days = numTicks / (float)TicksPerDay, hours = numTicks / (float)TicksPerHour;
            string N(float value, string unit) => value.ToString(canUseDecimals ? "0.#" : "0", System.Globalization.CultureInfo.InvariantCulture) + " " + unit + (Mathf.Abs(value - 1f) < 0.05f ? "" : "s");
            return days >= 1f ? N(days, "day") : hours >= 1f ? N(hours, "hour") : N(numTicks / 60f, "second");
        }
    }

    public partial class PowerNet { }
    public partial class CompProperties_Power : CompProperties { public float basePowerConsumption; public bool shortCircuitInRain; public float PowerConsumption => basePowerConsumption; public CompProperties_Power() => compClass = typeof(CompPowerTrader); }
    public abstract partial class CompPower : ThingComp { public PowerNet PowerNet => null!; public CompProperties_Power Props => (CompProperties_Power)props; }
    /// <summary>On, unless a scene says otherwise.</summary>
    public partial class CompPowerTrader : CompPower { public bool PowerOn { get; set; } = true; public float PowerOutput { get; set; } }
    public partial class CompProperties_Flickable : CompProperties { public CompProperties_Flickable() => compClass = typeof(CompFlickable); }
    public partial class CompFlickable : ThingComp { public bool SwitchIsOn { get; set; } = true; }
    public partial class CompProperties_Refuelable : CompProperties { public float fuelCapacity = 2f, fuelConsumptionRate = 1f; public CompProperties_Refuelable() => compClass = typeof(CompRefuelable); }
    public partial class CompRefuelable : ThingComp { public CompProperties_Refuelable Props => (CompProperties_Refuelable)props; public float Fuel { get; set; } public void ConsumeFuel(float amount) => Fuel = Mathf.Max(0f, Fuel - amount); }
}

namespace RimWorld.Planet
{
    public partial struct PlanetTile : IEquatable<PlanetTile>
    {
        public int tileId, layerId;
        public static readonly PlanetTile Invalid = new(-1);
        public PlanetTile(int tileId) { this.tileId = tileId; layerId = 0; }
        public PlanetTile(int tileId, int layerId) { this.tileId = tileId; this.layerId = layerId; }
        public bool Valid => tileId >= 0;
        public static implicit operator PlanetTile(int tile) => new(tile);
        public static implicit operator int(PlanetTile tile) => tile.tileId;
        public static bool operator ==(PlanetTile a, PlanetTile b) => a.Equals(b);
        public static bool operator !=(PlanetTile a, PlanetTile b) => !a.Equals(b);
        public bool Equals(PlanetTile o) => tileId == o.tileId && layerId == o.layerId;
        public override bool Equals(object? o) => o is PlanetTile t && Equals(t);
        public override int GetHashCode() => HashCode.Combine(tileId, layerId);
    }
}

namespace Verse.Sound
{
    public partial struct SoundInfo { public static implicit operator SoundInfo(TargetInfo t) => default; }
    public static partial class SoundStarter { public static void PlayOneShot(this SoundDef def, SoundInfo info) { } public static void PlayOneShotOnCamera(this SoundDef def, Verse.Map? onlyThisMap = null) { } }
    public static partial class MouseoverSounds { public static void DoRegion(UnityEngine.Rect rect) { } }
}
