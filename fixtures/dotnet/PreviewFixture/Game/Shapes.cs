using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
namespace Verse
{
    // What the stand-ins have.
    public class Def { public string defName, label; }
    public class GraphicData { public string texPath; }
    public abstract class BuildableDef : Def { }
    public class ThingDef : BuildableDef { public GraphicData graphicData; }  // On this class, as in the game: .NET looks for a field nowhere else.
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
    /// <summary>Walked by a foreach, and handed over as something to walk: both ask for the interfaces, not only for the members.</summary>
    public struct Shoal : IEquatable<Shoal>, IEnumerable<Tide>
    {
        public int width;
        public Enumerator GetEnumerator() => default;
        IEnumerator<Tide> IEnumerable<Tide>.GetEnumerator() => default(Enumerator);
        IEnumerator IEnumerable.GetEnumerator() => default(Enumerator);
        public bool Equals(Shoal other) => width == other.width;
        public struct Enumerator : IEnumerator<Tide> { public Tide Current => default; object IEnumerator.Current => Current; public bool MoveNext() => false; public void Reset() { } public void Dispose() { } }
    }
    public interface IMoored { int Ropes { get; } bool Reach(Tide tide, out int depth); }
    public interface IExposable { void ExposeData(); }
    /// <summary>One interface the stand-ins have with a member left open, one of .NET's with more kinds of member, one that is blank itself.</summary>
    public class Buoy : IExposable, IMoored, IDictionary<string, Tide>
    {
        public virtual void ExposeData() { }
        public int Ropes => 2;
        public bool Reach(Tide tide, out int depth) { depth = 3; return true; }
        public Tide this[string key] { get => default; set { } }
        public ICollection<string> Keys => null; public ICollection<Tide> Values => null; public int Count => 0; public bool IsReadOnly => false;
        public void Add(string key, Tide value) { } public void Add(KeyValuePair<string, Tide> item) { } public void Clear() { }
        public bool Contains(KeyValuePair<string, Tide> item) => false; public bool ContainsKey(string key) => false; public void CopyTo(KeyValuePair<string, Tide>[] array, int arrayIndex) { }
        public bool Remove(string key) => false; public bool Remove(KeyValuePair<string, Tide> item) => false; public bool TryGetValue(string key, out Tide value) { value = default; return false; }
        public IEnumerator<KeyValuePair<string, Tide>> GetEnumerator() => null; IEnumerator IEnumerable.GetEnumerator() => null;
    }
    public abstract class Window_Chart : Window { protected virtual string Named(Tide tide) => ""; public static Dictionary<string, Tide> Tides() => null; }
}
