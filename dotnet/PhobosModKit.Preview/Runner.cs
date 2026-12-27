using System.Drawing;
using System.Drawing.Imaging;
using System.Reflection;
using System.Text.Json;
using UnityEngine;
using Event = UnityEngine.Event;
using EventType = UnityEngine.EventType;

namespace Phobos.ModKit.Preview;

/// <summary>What one run is asked for, as the tool writes it.</summary>
public sealed record Order(string Root, string Out, float Scale, bool List, string[] Mods, string[] Assemblies, string[] Scenes);

public sealed record Drawing(string Key, string Title, string? File, int Width, int Height, List<Finding> Findings, List<string> Said, List<string> Blanks, List<string> Tips, string? Failed);

/// <summary>Draws a repository's scenes: for each, the screen as it opens, each thing done at it, and the picture once all has come to rest.</summary>
public static class Runner
{
    /// <summary>Drawings between one thing done and the next, so what moves has stopped [A: over half a second].</summary>
    const int Settle = 14;
    /// <summary>How much of the game is seen round a screen, in its picture.</summary>
    const int Edge = 10;
    static readonly System.Drawing.Color Behind = System.Drawing.Color.FromArgb(52, 60, 50);

    /// <summary>The arguments are the order's file and the answer's.</summary>
    public static int Run(string[] args, IPreviewGame game, Assembly scenes)
    {
        Order order = JsonSerializer.Deserialize<Order>(File.ReadAllText(args[0]))!;
        foreach (string name in order.Assemblies) Assembly.Load(name);
        var list = new SceneList(order.Root);
        game.Prepare(order.Mods);
        foreach (Type type in scenes.GetTypes().Where(t => typeof(IScenes).IsAssignableFrom(t) && !t.IsAbstract).OrderBy(t => t.FullName, StringComparer.Ordinal))
            ((IScenes)Activator.CreateInstance(type)!).Add(list);
        List<string> atStart = new(Surface.Said);
        var drawn = new List<Drawing>();
        foreach (Scene scene in list.All)
        {
            if (order.Scenes.Length > 0 && !order.Scenes.Contains(scene.Key)) continue;
            if (order.List) drawn.Add(new Drawing(scene.Key, scene.Title, null, 0, 0, new(), new(), new(), new(), null));
            else drawn.Add(Draw(scene, order, game));
        }
        File.WriteAllText(args[1], JsonSerializer.Serialize(new { said = atStart, scenes = drawn }));
        return 0;
    }

    static Drawing Draw(Scene scene, Order order, IPreviewGame game)
    {
        Surface.Said.Clear();
        Surface.Blanks.Clear();
        Surface.Seen.Clear();
        Surface.Pointer = Surface.Away;
        Surface.Clicking = false;
        UnityEngine.Time.StartOver();
        game.StartOver();
        Bitmap? picture = null;
        try
        {
            Screen screen = scene.Make();
            int wide = (int)screen.Size.x + 2 * Edge, tall = (int)screen.Size.y + 2 * Edge;
            picture = new Bitmap((int)(wide * order.Scale), (int)(tall * order.Scale), PixelFormat.Format32bppArgb);
            Rest(screen, game, picture, order.Scale);
            foreach (Scene.Step step in scene.Steps)
            {
                Do(step, screen, game);
                Rest(screen, game, picture, order.Scale);
            }
            string file = scene.Key + ".png";
            picture.Save(Path.Combine(order.Out, file), ImageFormat.Png);
            List<string> tips = Surface.Seen.Where(d => d.Kind == DrawnKind.Tip).Select(d => d.Words).Distinct().ToList();
            return new Drawing(scene.Key, scene.Title, file, picture.Width, picture.Height, Look.Over(Surface.Seen), new(Surface.Said), new(Surface.Blanks), tips, null);
        }
        catch (Exception e)
        {
            while (e is TargetInvocationException or TypeInitializationException && e.InnerException != null) e = e.InnerException;
            string words = e is MissingMethodException or MissingFieldException or TypeLoadException or FileNotFoundException
                ? "the stand-ins do not have what it asks for: " + e.Message : e.GetType().Name + ": " + e.Message;
            return new Drawing(scene.Key, scene.Title, null, 0, 0, new(), new(Surface.Said), new(Surface.Blanks), new(), words + At(e));
        }
        finally
        {
            picture?.Dispose();
        }
    }

    /// <summary>The first line of ours a fault came through.</summary>
    static string At(Exception e) => e.StackTrace?.Split('\n').FirstOrDefault(l => !l.Contains("Phobos.ModKit.Preview") && !l.Contains(" System.")) is { } line ? " (" + line.Trim() + ")" : "";

    static void Rest(Screen screen, IPreviewGame game, Bitmap picture, float scale)
    {
        for (int i = 0; i < Settle; i++)
        {
            Pass(screen, game, EventType.Layout, null);
            using System.Drawing.Graphics canvas = System.Drawing.Graphics.FromImage(picture);
            canvas.Clear(Behind);
            canvas.ScaleTransform(scale, scale);
            Pass(screen, game, EventType.Repaint, canvas);
            UnityEngine.Time.Drawn();
        }
    }

    static void Pass(Screen screen, IPreviewGame game, EventType type, System.Drawing.Graphics? canvas)
    {
        game.Reset();
        Event.current.type = type;
        Surface.Begin(canvas);
        Surface.Push(new RectangleF(Edge, Edge, screen.Size.x, screen.Size.y));
        screen.Draw();
        Surface.Pop();
    }

    static void Do(Scene.Step step, Screen screen, IPreviewGame game)
    {
        if (step.Act == Scene.Act.Away)
        {
            Surface.Pointer = Surface.Away;
            return;
        }
        Surface.Pointer = step.Words is { } words ? Find(words, step.Which) : new PointF(step.At.x + Edge, step.At.y + Edge);
        if (step.Act == Scene.Act.Click)
        {
            // A button answers when the mouse button comes up; what looks for the press itself reads the event.
            Pass(screen, game, EventType.MouseDown, null);
            Surface.Clicking = true;
            Pass(screen, game, EventType.MouseUp, null);
            Surface.Clicking = false;
        }
        else if (step.Act == Scene.Act.Scroll)
        {
            Surface.Wheel = step.By;
            Pass(screen, game, EventType.ScrollWheel, null);
            Surface.Wheel = 0f;
        }
    }

    static PointF Find(string words, int which)
    {
        List<Drawn> all = Surface.Seen.Where(d => d.Kind is DrawnKind.Text or DrawnKind.Button && d.Shown is { Width: > 0f, Height: > 0f }).ToList();
        List<Drawn> hits = all.Where(d => d.Words == words).ToList();
        if (hits.Count == 0) hits = all.Where(d => d.Words.Contains(words, StringComparison.OrdinalIgnoreCase)).ToList();
        // The same words drawn twice for a shadow count once.
        hits = hits.OrderBy(d => MathF.Round(d.Ink.Y / 4f)).ThenBy(d => d.Ink.X).ToList();
        if (hits.Count < which)
            throw new InvalidOperationException((hits.Count == 0 ? "nothing on the screen says \"" + words + "\"" : "only " + hits.Count + " places say \"" + words + "\"")
                + "; it says: " + string.Join(" | ", all.Select(d => d.Words).Distinct().Take(40)));
        RectangleF at = hits[which - 1].Shown;
        return new PointF(at.X + at.Width / 2f, at.Y + at.Height / 2f);
    }
}
