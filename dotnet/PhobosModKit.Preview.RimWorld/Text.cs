using System.Drawing;
using System.Drawing.Text;
using Phobos.ModKit.Preview;
using UnityEngine;
using Color = UnityEngine.Color;
using DrawFont = System.Drawing.Font;

namespace Verse;

public enum GameFont : byte { Tiny, Small, Medium }

/// <summary>
/// The game's three sizes of letter, set with the Windows fonts nearest to them [A: chosen by eye against pictures of the game]. Words run a
/// little wider or narrower than in the game, so a text that only just fits here may not fit there.
/// </summary>
public static partial class Text
{
    static readonly DrawFont[] plain = { Of("Calibri", 13.2f), Of("Arial", 14f), Of("Arial", 19.5f) };
    static readonly DrawFont[] bold = { Of("Calibri", 13.2f, true), Of("Arial", 14f, true), Of("Arial", 19.5f, true) };
    static readonly float[] lines = { 18f, 22f, 30f };
    /// <summary>The tiny letters' lines stand closer when there are several.</summary>
    const float TinyLeading = 0.86f;
    static readonly StringFormat Set = new(StringFormat.GenericTypographic) { FormatFlags = StringFormatFlags.MeasureTrailingSpaces | StringFormatFlags.NoClip };

    static DrawFont Of(string name, float pixels, bool heavy = false) => new(name, pixels, heavy ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel);

    public static GameFont Font { get; set; } = GameFont.Small;
    public static TextAnchor Anchor { get; set; }
    public static bool WordWrap { get; set; } = true;
    public static bool TinyFontSupported => true;
    public static float LineHeight => lines[(int)Font];
    public static float SpaceBetweenLines => 0f;
    public static float LineHeightOf(GameFont font) => lines[(int)font];

    public static void StartOver()
    {
        Font = GameFont.Small;
        Anchor = TextAnchor.UpperLeft;
        WordWrap = true;
        UnityEngine.GUI.color = Color.white;
    }

    /// <summary>The words without their marks, and whether they are heavy: a text is taken as all heavy or none.</summary>
    static (string Words, bool Heavy) Plain(string words)
    {
        bool heavy = words.StartsWith("<b>", StringComparison.Ordinal);
        return (System.Text.RegularExpressions.Regex.Replace(words, "</?(b|i|size|color)(=[^>]*)?>", ""), heavy);
    }

    static float Wide(string line, bool heavy) => Surface.Ruler.MeasureString(line, (heavy ? bold : plain)[(int)Font], 100000, Set).Width;

    static List<string> Lines(string words, bool heavy, float width)
    {
        var made = new List<string>();
        foreach (string part in words.Replace("\r", "").Split('\n'))
        {
            string line = "";
            foreach (string word in part.Split(' '))
            {
                string longer = line.Length == 0 ? word : line + " " + word;
                if (WordWrap && line.Length > 0 && Wide(longer, heavy) > width)
                {
                    made.Add(line);
                    line = word;
                }
                else line = longer;
            }
            made.Add(line);
        }
        return made;
    }

    static float Tall(int count) => count * LineHeight * (count > 1 && Font == GameFont.Tiny ? TinyLeading : 1f);

    public static Vector2 CalcSize(string text)
    {
        (string words, bool heavy) = Plain(text ?? "");
        string[] all = words.Split('\n');
        return new Vector2(MathF.Ceiling(all.Max(line => Wide(line, heavy))), Tall(all.Length));
    }

    public static float CalcHeight(string text, float width)
    {
        (string words, bool heavy) = Plain(text ?? "");
        int count = Lines(words, heavy, width).Count;
        return Tall(count) + (count > 1 && Font == GameFont.Tiny ? 3f : 0f);
    }

    /// <summary>Draws the words, and notes whether they had room.</summary>
    public static void Draw(Rect at, string text, DrawnKind kind)
    {
        if (Surface.Canvas is not { } canvas || string.IsNullOrEmpty(text)) return;
        (string words, bool heavy) = Plain(text);
        List<string> all = Lines(words, heavy, at.width);
        DrawFont font = (heavy ? bold : plain)[(int)Font];
        float step = Tall(all.Count) / all.Count, tall = Tall(all.Count), widest = 0f, left = float.MaxValue;
        int down = (int)Anchor / 3, across = (int)Anchor % 3;
        float y = down == 0 ? at.y : down == 1 ? at.y + (at.height - tall) / 2f : at.yMax - tall, first = y;
        Color32 ink = UnityEngine.GUI.color;
        using var brush = new SolidBrush(System.Drawing.Color.FromArgb(ink.a, ink.r, ink.g, ink.b));
        canvas.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        float letter = font.GetHeight(Surface.Ruler);
        foreach (string line in all)
        {
            float wide = Wide(line, heavy), x = across == 0 ? at.x : across == 1 ? at.x + (at.width - wide) / 2f : at.xMax - wide;
            canvas.DrawString(line, font, brush, x, y + (step - letter) / 2f, Set);
            widest = Math.Max(widest, wide);
            left = Math.Min(left, x);
            y += step;
        }
        // The letters themselves stand inside their line: what matters is whether they are cut, not whether the line's air is.
        float air = (step - letter) / 2f;
        bool fits = widest <= at.width + 1.5f && tall - 2f * air <= at.height + 1.5f;
        Surface.Note(kind, words, UnityEngine.GUI.Place(at), new RectangleF(left, first + Math.Max(0f, air), widest, tall - 2f * Math.Max(0f, air)), fits);
    }
}

public partial struct TextBlock : IDisposable
{
    readonly GameFont oldFont;
    readonly TextAnchor oldAnchor;
    readonly bool oldWordWrap;
    readonly Color oldColor;

    public TextBlock(GameFont? font, TextAnchor? anchor, bool? wordWrap, Color? color)
    {
        oldFont = Text.Font;
        oldAnchor = Text.Anchor;
        oldWordWrap = Text.WordWrap;
        oldColor = UnityEngine.GUI.color;
        if (font is { } f) Text.Font = f;
        if (anchor is { } a) Text.Anchor = a;
        if (wordWrap is { } w) Text.WordWrap = w;
        if (color is { } c) UnityEngine.GUI.color = c;
    }

    public TextBlock(GameFont? font, TextAnchor? anchor, Color? color) : this(font, anchor, null, color) { }
    public TextBlock(GameFont? font, TextAnchor? anchor, bool? wordWrap) : this(font, anchor, wordWrap, null) { }
    public TextBlock(GameFont font, TextAnchor anchor) : this(font, anchor, null, null) { }
    public TextBlock(GameFont font, Color color) : this(font, null, null, color) { }
    public TextBlock(GameFont font) : this(font, null, null, null) { }
    public TextBlock(TextAnchor anchor, Color color) : this(null, anchor, null, color) { }
    public TextBlock(TextAnchor anchor) : this(null, anchor, null, null) { }
    public TextBlock(Color color) : this(null, null, null, color) { }
    public TextBlock(bool newWordWrap) : this(null, null, newWordWrap, null) { }
    public static TextBlock Default() => new(GameFont.Small, TextAnchor.UpperLeft, true, Color.white);

    public void Dispose()
    {
        Text.Font = oldFont;
        Text.Anchor = oldAnchor;
        Text.WordWrap = oldWordWrap;
        UnityEngine.GUI.color = oldColor;
    }
}
