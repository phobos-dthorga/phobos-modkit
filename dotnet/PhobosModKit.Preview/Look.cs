using System.Drawing;

namespace Phobos.ModKit.Preview;

/// <summary>Something in a picture a person would call wrong: words cut, or words over other words or over a button.</summary>
public sealed record Finding(string Kind, string Words, string Other, int X, int Y);

/// <summary>Looks a drawn screen over. It measures; it does not judge how a screen looks.</summary>
public static class Look
{
    /// <summary>How far two texts may run into each other before it counts [A: the air round letters, and letters set a little wider than the game's].</summary>
    const float Across = 3f, Down = 4f;
    /// <summary>Two copies of the same words this near are one text with a shadow or an edge.</summary>
    const float Shadow = 3f;

    public static List<Finding> Over(IReadOnlyList<Drawn> seen)
    {
        var found = new List<Finding>();
        List<Drawn> texts = seen.Where(d => d.Kind is DrawnKind.Text or DrawnKind.Button && d.Words.Trim().Length > 0 && d.Shown is { Width: > 0f, Height: > 0f }).ToList();
        foreach (Drawn text in texts)
        {
            if (!text.Fits) Add(found, "no room", text, "");
        }
        for (int i = 0; i < texts.Count; i++)
        {
            for (int j = i + 1; j < texts.Count; j++)
            {
                Drawn a = texts[i], b = texts[j];
                if (a.Words == b.Words && Math.Abs(a.Ink.X - b.Ink.X) < Shadow && Math.Abs(a.Ink.Y - b.Ink.Y) < Shadow) continue;
                if (Meet(a.Shown, b.Shown)) Add(found, "over other words", a, b.Words);
                else if (a.Kind != b.Kind)
                {
                    (Drawn button, Drawn words) = a.Kind == DrawnKind.Button ? (a, b) : (b, a);
                    if (Meet(RectangleF.Intersect(button.Place, button.Seen), words.Shown)) Add(found, "over a button", words, button.Words);
                }
            }
        }
        return found;
    }

    static bool Meet(RectangleF a, RectangleF b)
    {
        RectangleF both = RectangleF.Intersect(a, b);
        return both.Width > Across && both.Height > Down;
    }

    static void Add(List<Finding> found, string kind, Drawn it, string other) => found.Add(new Finding(kind, it.Words, other, (int)it.Ink.X, (int)it.Ink.Y));
}
