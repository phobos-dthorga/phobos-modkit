using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;

namespace Phobos.ModKit.Preview;

/// <summary>What one drawn thing was, kept so a picture can be looked over by the tool as well as by a person.</summary>
/// <param name="Kind">What it is.</param>
/// <param name="Words">Its text, or a picture's name.</param>
/// <param name="Place">Where the code put it, on the whole picture.</param>
/// <param name="Ink">Where its text really lies: narrower than its place, or wider when it does not fit.</param>
/// <param name="Seen">The part of the picture it may draw in: a scroll view or a group cuts what lies outside.</param>
/// <param name="Fits">Whether its text has room where the code put it.</param>
public sealed record Drawn(DrawnKind Kind, string Words, RectangleF Place, RectangleF Ink, RectangleF Seen, bool Fits)
{
    /// <summary>The part of its text that shows.</summary>
    public RectangleF Shown => RectangleF.Intersect(Ink, Seen);
}

public enum DrawnKind { Text, Button, Picture, Tip }

/// <summary>
/// The picture being drawn on, and what stands in for a screen while it is: the pointer, a click, the groups and scroll views in force, and
/// everything drawn so far. The stand-ins for the engine and the game draw through it, and a scene is run through it; nothing else does.
/// </summary>
public static class Surface
{
    static readonly Bitmap Rule = new(4, 4);
    static readonly Graphics Measure = Graphics.FromImage(Rule);

    static Surface() => Measure.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;

    /// <summary>What is drawn on now; a pass that only lays out or clicks draws on nothing.</summary>
    public static Graphics? Canvas { get; private set; }
    public static Graphics Ruler => Measure;
    public static List<Drawn> Seen { get; } = new();
    /// <summary>What the code said while it drew: the game's errors and warnings, and what the stand-ins do not have.</summary>
    public static List<string> Said { get; } = new();

    /// <summary>The pointer, on the whole picture; far off it when nothing is pointed at.</summary>
    public static PointF Pointer { get; set; } = Away;
    public static PointF Away => new(-10000f, -10000f);
    /// <summary>True for the one pass in which the mouse button comes up.</summary>
    public static bool Clicking { get; set; }
    /// <summary>How far the wheel turns in this pass; the scroll view the pointer is on takes it.</summary>
    public static float Wheel { get; set; }
    public static int Width { get; set; } = 1920;
    public static int Height { get; set; } = 1080;

    readonly record struct Frame(PointF Origin, RectangleF Clip, GraphicsState? Saved);
    static readonly Stack<Frame> Frames = new();

    /// <summary>Where (0, 0) lies now, on the whole picture.</summary>
    public static PointF Origin => Frames.Count > 0 ? Frames.Peek().Origin : PointF.Empty;
    public static RectangleF Clip => Frames.Count > 0 ? Frames.Peek().Clip : new RectangleF(0, 0, Width, Height);

    /// <summary>Starts a pass: on a canvas to draw, on none to lay out or to click.</summary>
    public static void Begin(Graphics? canvas)
    {
        Canvas = canvas;
        Frames.Clear();
        if (canvas != null) Seen.Clear();
    }

    /// <summary>A group or a scroll view begins: what follows is drawn from its corner, moved by <paramref name="scrolled"/>, and cut at its edges.</summary>
    public static void Push(RectangleF at, PointF scrolled = default)
    {
        PointF from = Origin;
        var place = new RectangleF(from.X + at.X, from.Y + at.Y, at.Width, at.Height);
        RectangleF clip = RectangleF.Intersect(Clip, place);
        GraphicsState? saved = Canvas?.Save();
        Canvas?.IntersectClip(at);
        Canvas?.TranslateTransform(at.X - scrolled.X, at.Y - scrolled.Y);
        Frames.Push(new Frame(new PointF(place.X - scrolled.X, place.Y - scrolled.Y), clip, saved));
    }

    public static void Pop()
    {
        if (Frames.Count == 0) return;
        Frame frame = Frames.Pop();
        if (frame.Saved != null) Canvas?.Restore(frame.Saved);
    }

    public static RectangleF Whole(RectangleF at) => new(Origin.X + at.X, Origin.Y + at.Y, at.Width, at.Height);

    public static PointF PointerHere => new(Pointer.X - Origin.X, Pointer.Y - Origin.Y);

    /// <summary>Whether the pointer is on this place and nothing cuts it off there.</summary>
    public static bool PointerOn(RectangleF at) => Clip.Contains(Pointer) && Whole(at).Contains(Pointer);

    /// <summary>Whether this place is clicked in this pass. The first to ask has the click, as in the engine.</summary>
    public static bool Clicked(RectangleF at)
    {
        if (!Clicking || !PointerOn(at)) return false;
        Clicking = false;
        return true;
    }

    public static void Note(DrawnKind kind, string words, RectangleF at, RectangleF? ink = null, bool fits = true)
    {
        if (Canvas == null) return;
        RectangleF place = Whole(at);
        Seen.Add(new Drawn(kind, words, place, ink is { } i ? Whole(i) : place, Clip, fits));
    }

    /// <summary>The blanks the code came to while it drew, each once: what the stand-ins only pretend to have.</summary>
    public static List<string> Blanks { get; } = new();

    public static void Blank(string member)
    {
        if (!Blanks.Contains(member)) Blanks.Add(member);
    }

    public static void Say(string words)
    {
        if (!Said.Contains(words)) Said.Add(words);
    }
}
