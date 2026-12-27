using System.Collections.Generic;
using UnityEngine;
namespace Verse
{
    // What the stand-ins have.
    public class Def { public string defName, label; }
    public static class DefDatabase<T> where T : Def { public static T GetNamed(string defName, bool errorOnFail = true) => null; }
    public interface IWindowDrawing { }
    public abstract class Window { protected Window(IWindowDrawing customWindowDrawing = null) { } public virtual Vector2 InitialSize => default; public abstract void DoWindowContents(Rect inRect); }
    public static class Widgets { public static bool ButtonText(Rect rect, string label, bool drawBackground = true, bool doMouseoverSound = true, bool active = true, UnityEngine.TextAnchor? overrideTextAnchor = null) => false; public static void Label(Rect rect, string label) { } }
    public struct TaggedString { public static implicit operator string(TaggedString it) => ""; }
    public static class Translator { public static TaggedString Translate(this string key) => default; }

    // What they do not.
    public enum Tide : byte { Low = 1, High = 4 }
    public class Harbour<T> where T : Def
    {
        public static int ships;
        public class Berth { public T def; public Tide tide = Tide.High; public virtual int Depth(ref int from, params string[] of) => 9; }
        public static Berth Find(List<T> all) => null;
    }
    public abstract class Window_Chart : Window { protected virtual string Named(Tide tide) => ""; public static Dictionary<string, Tide> Tides() => null; }
}
