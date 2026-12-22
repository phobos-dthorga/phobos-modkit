// Odd but valid C#, written for tests/test_odd_csharp.py: shapes that a reader working by names or by text can go round on for ever,
// or lose its place in. Every one compiles. When a reader trips over a new shape, add the smallest example of it here.
using System;
using System.Collections.Generic;

namespace Sample.Odd
{
    // A generic class built on its plain namesake: one name for both once the type parameters are gone.
    public class Net
    {
        public virtual void Tick() { }
    }

    public class Net<T> : Net
    {
        public override void Tick() => base.Tick();
        public virtual void Carry(T load) { }
    }

    public class Net<T, TNext> : Net<T> where TNext : Net<T>
    {
        public override void Carry(T load) { }
    }

    public class Works : Net<int, Net<int>>
    {
        public override void Tick() { }
        public override void Carry(int load) => Tick();
        public override string ToString() => nameof(Net<int>);
    }

    // The other way about: the plain one built on its generic namesake, so by name it is its own base. A class below it, overriding
    // something neither of them declares, sent the connections reader round for ever (22 Dec 2026).
    public abstract class Ring<T>
    {
        public abstract T Next();
    }

    public class Ring : Ring<Ring>
    {
        public override Ring Next() => this;
    }

    public class Band : Ring
    {
        public override string ToString() => "band";
    }

    // Built on a type made with itself.
    public abstract class Node<TSelf> where TSelf : Node<TSelf>
    {
        public virtual TSelf Self() => (TSelf)this;
    }

    public sealed class Leaf : Node<Leaf>, IComparable<Leaf>, IOdd<IOdd<Leaf>>
    {
        public override Leaf Self() => this;
        int IComparable<Leaf>.CompareTo(Leaf other) => 0;
        void IOdd.Go() { }
        IOdd<Leaf> IOdd<IOdd<Leaf>>.Make() => null;
    }

    public interface IOdd
    {
        void Go();
    }

    public interface IOdd<out T> : IOdd
    {
        T Make();
    }

    // Nested types built on the type that holds them, and namesakes at several depths.
    public class Shell
    {
        public virtual void Open() { }

        public class Inner : Shell
        {
            public override void Open() { }

            public class Shell : Inner
            {
                public override void Open() => base.Open();

                public new class Inner : Shell
                {
                    public override void Open() { }
                }
            }
        }
    }

    // One type in two parts, calling itself and its other part.
    public partial class Halves
    {
        public int Down(int n) => n <= 0 ? 0 : Up(n - 1);
    }

    public partial class Halves
    {
        public int Up(int n) => n <= 0 ? 0 : Down(n - 1);
    }

    public record struct Pair(int Left, int Right);

    public record Base(string Name);

    public record Derived(string Name, Base Inside) : Base(Name);

    // Names that are words of the language, and names outside ASCII.
    public class @class
    {
        public int @while { get; set; }
        public int Übergröße => @while;
    }

    public static class Texts
    {
        public const string Quotes = "a \" b { // not a comment";
        public const string Path = @"c:\ends\in\a\slash\";
        public const string Doubled = @"say ""}"" twice";
        public const char Quote = '"';
        public const char Brace = '{';
        public const char Escaped = '\'';
        public const string Raw = """
            { "json": "with } and \" in it" } /* still text */
            """;

        public static string Nested(bool on, int[] of) =>
            $"{(on ? $"{of[0]:D3}{{{(of.Length > 1 ? "}" : "{")}}}" : @"no\")}";

        public static string RawHoles(int n) => $$"""{ "n": {{n}}, "s": "{n}" }""";
    }

    public static class Shapes
    {
        [Obsolete("brackets ] and [ in an attribute"), System.Diagnostics.Conditional("NEVER")]
        public static void Marked([System.Runtime.InteropServices.Optional] int[] many) { }

        public static bool operator_like<T>(T a, T b) where T : IComparable<T> => a.CompareTo(b) < 0 && b.CompareTo(a) > 0;

        public static Func<Func<int, int>, Func<int, int>> Curry => f => x => f(f(x));

        public static string Sorted((int a, (string b, int[] c) d) t) => t switch
        {
            { a: > 0 and < 9, d: { b: { Length: > 1 }, c: [_, .., 3] } } => "one",
            (_, (null, _)) => "two",
            _ => throw new InvalidOperationException()
        };

        public static IEnumerable<int> Steps(int upTo)
        {
            int Twice(int n)
            {
                return Again(n);
                int Again(int m) => m * 2;
            }
            again:
            for (int i = 0; ; i++)
            {
                if (i > upTo) yield break;
                if (i == 1) goto next;
                yield return Twice(i);
                next: ;
            }
#pragma warning disable CS0162
            goto again;
#pragma warning restore CS0162
        }

#if NEVER_DEFINED
        this is not C#: { { { " '
#else
        public static void Kept() { { { } } }
#endif
    }
}
