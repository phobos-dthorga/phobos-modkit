using System.Globalization;
using System.Text;
using Phobos.ModKit.Preview;
using RimWorld;
using UnityEngine;

namespace Verse;

public partial struct TaggedString
{
    readonly string rawText;
    public static TaggedString Empty = new("");
    public TaggedString(string text) => rawText = text ?? "";
    public string RawText => rawText ?? "";
    public int Length => RawText.Length;
    public int StrippedLength => Length;
    public char this[int i] => RawText[i];
    public string Resolve() => RawText;
    public bool NullOrEmpty() => RawText.Length == 0;
    public TaggedString CapitalizeFirst() => RawText.CapitalizeFirst();
    public TaggedString EndWithPeriod() => RawText.EndsWith('.') ? this : RawText + ".";
    public TaggedString ToLower() => RawText.ToLower();
    public TaggedString Trim() => RawText.Trim();
    public TaggedString Replace(string from, string to) => RawText.Replace(from, to);
    public static TaggedString operator +(TaggedString a, TaggedString b) => a.RawText + b.RawText;
    public static TaggedString operator +(string a, TaggedString b) => a + b.RawText;
    public static TaggedString operator +(TaggedString a, string b) => a.RawText + b;
    public static implicit operator string(TaggedString it) => it.RawText;
    public static implicit operator TaggedString(string it) => new(it);
    public override string ToString() => RawText;
}

public partial struct NamedArgument
{
    public object arg;
    public string label;
    public NamedArgument(object arg, string label) { this.arg = arg; this.label = label; }
    public static implicit operator NamedArgument(int v) => new(v, null!);
    public static implicit operator NamedArgument(float v) => new(v, null!);
    public static implicit operator NamedArgument(double v) => new(v, null!);
    public static implicit operator NamedArgument(long v) => new(v, null!);
    public static implicit operator NamedArgument(string v) => new(v, null!);
    public static implicit operator NamedArgument(TaggedString v) => new(v, null!);
    public static implicit operator NamedArgument(Def v) => new(v, null!);
    public static implicit operator NamedArgument(Thing v) => new(v, null!);
    public static implicit operator NamedArgument(Faction v) => new(v, null!);
    public override string ToString() => arg switch
    {
        null => "", Def def => def.label, Entity thing => thing.LabelShort, IFormattable f => f.ToString(null, CultureInfo.InvariantCulture), _ => arg.ToString() ?? "",
    };
}

public static partial class NamedArgumentUtility { public static NamedArgument Named(this object arg, string label) => new(arg, label); }

public static partial class Translator
{
    /// <summary>The language keys read from the mods' own files.</summary>
    public static readonly Dictionary<string, string> Keys = new();

    public static bool CanTranslate(this string key) => Keys.ContainsKey(key);

    public static bool TryTranslate(this string key, out TaggedString result)
    {
        bool has = Keys.TryGetValue(key, out string? words);
        result = has ? words! : key;
        return has;
    }

    public static TaggedString Translate(this string key)
    {
        if (Keys.TryGetValue(key, out string? words)) return words;
        Surface.Say("no words for the key " + key + " (one of the game's own keys has none here)");
        return key;
    }

    public static string TranslateSimple(this string key) => Translate(key);
}

public static partial class TranslatorFormattedStringExtensions
{
    static TaggedString Fill(string key, params NamedArgument[] all)
    {
        string words = Translator.Translate(key);
        for (int i = 0; i < all.Length; i++) words = words.Replace("{" + (all[i].label ?? i.ToString()) + "}", all[i].ToString()).Replace("{" + i + "}", all[i].ToString());
        return words;
    }

    public static TaggedString Translate(this string key, NamedArgument a) => Fill(key, a);
    public static TaggedString Translate(this string key, NamedArgument a, NamedArgument b) => Fill(key, a, b);
    public static TaggedString Translate(this string key, NamedArgument a, NamedArgument b, NamedArgument c) => Fill(key, a, b, c);
    public static TaggedString Translate(this string key, NamedArgument a, NamedArgument b, NamedArgument c, NamedArgument d) => Fill(key, a, b, c, d);
    public static TaggedString Translate(this string key, NamedArgument a, NamedArgument b, NamedArgument c, NamedArgument d, NamedArgument e) => Fill(key, a, b, c, d, e);
    public static TaggedString Translate(this string key, NamedArgument a, NamedArgument b, NamedArgument c, NamedArgument d, NamedArgument e, NamedArgument f) => Fill(key, a, b, c, d, e, f);
    public static TaggedString Translate(this string key, NamedArgument a, NamedArgument b, NamedArgument c, NamedArgument d, NamedArgument e, NamedArgument f, NamedArgument g) => Fill(key, a, b, c, d, e, f, g);
    public static TaggedString Translate(this string key, NamedArgument a, NamedArgument b, NamedArgument c, NamedArgument d, NamedArgument e, NamedArgument f, NamedArgument g, NamedArgument h) => Fill(key, a, b, c, d, e, f, g, h);
    public static TaggedString Translate(this string key, params NamedArgument[] all) => Fill(key, all);
}

public static partial class ColoredText
{
    // Colour inside a text is not drawn here: the words are.
    public static string Colorize(this string words, Color colour) => words;
    public static string Colorize(this TaggedString words, Color colour) => words.RawText;
}

public static partial class GenText
{
    static string N(float value, string format) => value.ToString(format, CultureInfo.InvariantCulture);
    public static bool NullOrEmpty(this string? words) => string.IsNullOrEmpty(words);
    public static string CapitalizeFirst(this string words) => string.IsNullOrEmpty(words) || char.IsUpper(words[0]) ? words : char.ToUpper(words[0]) + words[1..];
    public static string UncapitalizeFirst(this string words) => string.IsNullOrEmpty(words) ? words : char.ToLower(words[0]) + words[1..];

    /// <summary>A share as a percentage, with a figure more the smaller it is.</summary>
    public static string ToStringPercent(this float share)
    {
        float hundredths = share * 100f, size = Mathf.Abs(hundredths);
        return N(hundredths, size < 1f ? "0.##" : size < 10f ? "0.#" : "0") + "%";
    }

    public static string ToStringPercent(this float share, string format) => N(share * 100f, format) + "%";
    public static string ToStringTemperature(this float celsius, string format) => N(celsius, format) + "C";
    public static string ToStringTemperatureOffset(this float celsius, string format) => N(celsius, format) + "C";
    public static string ToStringDecimalIfSmall(this float value) => N(value, Mathf.Abs(value) < 1f ? "0.##" : Mathf.Abs(value) < 10f ? "0.#" : "0");
    public static string ToStringMoney(this float value, string? format = null) => "$" + N(value, format ?? (value < 10f ? "F2" : "F0"));

    public static string ToCommaList(this IEnumerable<string> items, bool useAnd, bool emptyIfNone)
    {
        List<string> all = items.ToList();
        if (all.Count == 0) return emptyIfNone ? "" : "none";
        return useAnd && all.Count > 1 ? string.Join(", ", all.Take(all.Count - 1)) + " and " + all[^1] : string.Join(", ", all);
    }

    public static string Truncate(this string words, float width, Dictionary<string, string>? cache)
    {
        if (Text.CalcSize(words).x <= width) return words;
        while (words.Length > 0 && Text.CalcSize(words + "...").x > width) words = words[..^1];
        return words + "...";
    }

    public static StringBuilder AppendInNewLine(this StringBuilder into, string words)
    {
        if (into.Length > 0) into.AppendLine();
        return into.Append(words);
    }
}
