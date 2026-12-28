using Phobos.ModKit.Preview;
using RimWorld;
using UnityEngine;

namespace Verse
{
    [AttributeUsage(AttributeTargets.All)] public partial class StaticConstructorOnStartup : Attribute { }
    [AttributeUsage(AttributeTargets.All)] public partial class MustTranslateAttribute : Attribute { }
    [AttributeUsage(AttributeTargets.All)] public partial class NoTranslateAttribute : Attribute { }
    [AttributeUsage(AttributeTargets.All)] public partial class UnsavedAttribute : Attribute { public UnsavedAttribute(bool allowLoading = false) { } }
    [AttributeUsage(AttributeTargets.All)] public partial class MayRequireAttribute : Attribute { public MayRequireAttribute(string id) { } }
    [AttributeUsage(AttributeTargets.All)] public partial class TranslationHandleAttribute : Attribute { public int Priority { get; set; } }
    [AttributeUsage(AttributeTargets.All)] public partial class DescriptionAttribute : Attribute { public DescriptionAttribute(string words) { } }

    public abstract partial class Editable { public virtual void ResolveReferences() { } public virtual void PostLoad() { } public virtual IEnumerable<string> ConfigErrors() => Enumerable.Empty<string>(); }
    public abstract partial class DefModExtension { public virtual IEnumerable<string> ConfigErrors() => Enumerable.Empty<string>(); public virtual void ResolveReferences(Def parentDef) { } }

    public partial class Def : Editable
    {
        public override IEnumerable<string> ConfigErrors() => Enumerable.Empty<string>();
        public string defName = "UnnamedDef";
        public string label = null!, description = null!;
        public bool ignoreConfigErrors, generated;
        public List<DefModExtension> modExtensions = null!;
        public ushort shortHash, index;
        public ModContentPack modContentPack = null!;
        public string fileName = null!;
        public virtual TaggedString LabelCap => label.NullOrEmpty() ? null! : label.CapitalizeFirst();
        public bool HasModExtension<T>() where T : DefModExtension => GetModExtension<T>() != null;
        public T GetModExtension<T>() where T : DefModExtension => modExtensions?.OfType<T>().FirstOrDefault()!;
        public override string ToString() => defName;
    }

    public partial class ModContentPack { public string Name => ""; public string PackageId => ""; }

    public static partial class DefDatabase<T> where T : Def
    {
        static readonly List<T> all = new();
        static readonly Dictionary<string, T> byName = new();
        public static List<T> AllDefsListForReading => all;
        public static IEnumerable<T> AllDefs => all;
        public static int DefCount => all.Count;
        public static void Add(T def) { all.Add(def); byName[def.defName] = def; }
        public static T GetNamedSilentFail(string defName) => byName.TryGetValue(defName, out T? def) ? def : null!;
        public static T GetNamed(string defName, bool errorOnFail = true)
        {
            T def = GetNamedSilentFail(defName);
            if (def == null && errorOnFail) Surface.Say("no " + typeof(T).Name + " named " + defName + " among the Defs this picture reads");
            return def!;
        }
    }

    public partial class GraphicData { public string texPath = null!; public Color color = Color.white; public Vector2 drawSize = Vector2.one; public ShaderTypeDef shaderType = null!; }
    public partial class ShaderTypeDef : Def { }
    public partial class ThingStyleDef : Def { }
    public partial class ThingCategoryDef : Def { }
    public partial class RecipeDef : Def { }
    public partial class SoundDef : Def { public static SoundDef Named(string name) => new() { defName = name }; }
    public partial class FleckDef : Def { }
    public partial class MessageTypeDef : Def { }
    public partial class ResearchProjectDef : Def { public float baseCost; public bool IsFinished => true; }
    public partial class StuffCategoryDef : Def { }
    public partial class JobDef : Def { }
    public partial class WorkTypeDef : Def { }
    public partial class HediffDef : Def { }
    public partial class LetterDef : Def { }
    public partial class TerrainDef : BuildableDef { }
    public partial class EffecterDef : Def { }

    public abstract partial class BuildableDef : Def
    {
        public List<StatModifier> statBases = null!;
        /// <summary>The picture its icon comes from where it names none; the game keeps the field itself on a ThingDef.</summary>
        internal virtual GraphicData Drawn => null!;
        public string uiIconPath = null!;
        public Texture2D uiIcon = null!;
        public Color uiIconColor = Color.white;
        public float uiIconAngle;
        public List<ResearchProjectDef> researchPrerequisites = null!;
        public int costStuffCount;
        public bool MadeFromStuff => costStuffCount > 0;

        public override void ResolveReferences()
        {
            base.ResolveReferences();
            string path = uiIconPath ?? Drawn?.texPath!;
            if (path == null) return;
            uiIcon = ContentFinder<Texture2D>.Get(path, false) ?? ContentFinder<Texture2D>.Get(path + "_south", false) ?? BaseContent.BadTex;
            if (Drawn != null) uiIconColor = Drawn.color;
        }
    }

    public partial class ThingDef : BuildableDef
    {
        public GraphicData graphicData = null!;
        internal override GraphicData Drawn => graphicData;
        public Type thingClass = typeof(ThingWithComps);
        public List<CompProperties> comps = new();
        public bool useHitPoints = true;
        public TickerType tickerType;
        public DrawerType drawerType = DrawerType.RealtimeOnly;
        public IntVec2 size = new(1, 1);
        public List<Type> inspectorTabs = null!;
        public List<InspectTabBase> inspectorTabsResolved = null!;
        public int stackLimit = 1;
        public List<ThingCategoryDef> thingCategories = null!;
        public RaceProperties race = null!;
        public float BaseMarketValue => statBases?.FirstOrDefault(s => s.stat?.defName == "MarketValue")?.value ?? statBases?.FirstOrDefault(s => s.stat?.defName == "WorkToMake")?.value * 0.0036f ?? 0f;
        public T GetCompProperties<T>() where T : CompProperties => comps.OfType<T>().FirstOrDefault()!;
        public bool HasComp(Type compType) => comps.Any(c => c.compClass == compType);
        public bool HasComp<T>() where T : ThingComp => comps.Any(c => typeof(T).IsAssignableFrom(c.compClass));

        public override void ResolveReferences()
        {
            base.ResolveReferences();
            foreach (CompProperties comp in comps) comp.ResolveReferences(this);
        }
    }

    public partial class RaceProperties { public bool Humanlike => false; }

    public partial class CompProperties
    {
        public Type compClass = typeof(ThingComp);
        public CompProperties() { }
        public CompProperties(Type compClass) => this.compClass = compClass;
        public virtual IEnumerable<string> ConfigErrors(ThingDef parentDef) => Enumerable.Empty<string>();
        public virtual void ResolveReferences(ThingDef parentDef) { }
        public virtual void PostLoadSpecial(ThingDef parent) { }
    }

    public static partial class BaseContent
    {
        public static readonly Texture2D BadTex = Texture2D.NotHere;
        public static readonly Texture2D WhiteTex = Texture2D.whiteTexture, BlackTex = Texture2D.blackTexture;
        public static readonly Material BadMat = new() { mainTexture = BadTex };
    }

    public static partial class ContentFinder<T> where T : class
    {
        static readonly Dictionary<string, T?> found = new();

        public static T Get(string itemPath, bool reportFailure = true)
        {
            if (!found.TryGetValue(itemPath, out T? it))
            {
                if (typeof(T) == typeof(Texture2D)) it = Content.Pictures.Select(folder => Texture2D.Read(Path.Combine(folder, itemPath + ".png"))).FirstOrDefault(p => p != null) as T;
                found[itemPath] = it;
            }
            if (it != null || !reportFailure) return it!;
            Surface.Say("no picture " + itemPath + " in the mods' own files (the game's own pictures are not read here)");
            return (BaseContent.BadTex as T)!;
        }
    }

    public partial class CachedTexture
    {
        readonly string path;
        public CachedTexture(string texPath) => path = texPath;
        public Texture2D Texture => ContentFinder<Texture2D>.Get(path);
    }

    public static partial class ShaderDatabase { public static Shader Cutout = new(), Transparent = new(), WorldOverlayTransparent = new(); }

    public static partial class MaterialPool
    {
        static readonly Dictionary<string, Material> made = new();
        static Material Of(string path) => made.TryGetValue(path, out Material? it) ? it : made[path] = new Material { mainTexture = ContentFinder<Texture2D>.Get(path) };
        public static Material MatFrom(string texPath) => Of(texPath);
        public static Material MatFrom(string texPath, Shader shader) => Of(texPath);
        public static Material MatFrom(string texPath, Shader shader, Color color) => Of(texPath);
        public static Material MatFrom(string texPath, Shader shader, Color color, int renderQueue) => Of(texPath);
    }

    /// <summary>Where the mods' own files are read from; set before a scene is drawn.</summary>
    public static partial class Content { public static readonly List<string> Pictures = new(); }
}

namespace RimWorld
{
    using Verse;

    [AttributeUsage(AttributeTargets.Class)] public partial class DefOf : Attribute { }
    public static partial class DefOfHelper { public static void EnsureInitializedInCtor(Type defOf) { } }
    public partial class StatDef : Def { }
    public partial class WorldObjectDef : Def { }
    public partial class HistoryEventDef : Def { }
    public partial class IncidentDef : Def { }
    public partial class ThoughtDef : Def { }
    public partial class SkillDef : Def { }
    public partial class FactionDef : Def { }
    public partial class StatModifier
    {
        public StatDef stat = null!;
        public float value;
        /// <summary>A stat is written as its name and its figure; its Def is made on the spot, as the game's own are not read.</summary>
        public void LoadDataFromXmlCustom(System.Xml.XmlNode node)
        {
            stat = new StatDef { defName = node.Name };
            float.TryParse(node.InnerText, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out value);
        }
    }

    public static partial class SoundDefOf { public static SoundDef Mouseover_ButtonToggle = SoundDef.Named("Mouseover_ButtonToggle"), Click = SoundDef.Named("Click"), Tick_High = SoundDef.Named("Tick_High"), Tick_Low = SoundDef.Named("Tick_Low"); }
    public static partial class MessageTypeDefOf { public static MessageTypeDef CautionInput = new(), SilentInput = new(), RejectInput = new(), NeutralEvent = new(), PositiveEvent = new(), NegativeEvent = new(), TaskCompletion = new(); }
}
