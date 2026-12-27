using UnityEngine;

namespace Phobos.ModKit.Preview;

/// <summary>A repository's scenes: a class of its own with this interface, in one of the files its config/screen-preview.json names.</summary>
public interface IScenes
{
    void Add(SceneList scenes);
}

/// <summary>What stands in for a game: it reads the mods' files before the first scene and puts the text settings back before every drawing.</summary>
public interface IPreviewGame
{
    void Prepare(IReadOnlyList<string> modFolders);
    /// <summary>A new game, before each scene, so none sees what another did.</summary>
    void StartOver();
    void Reset();
}

/// <summary>A screen ready to be drawn: how large it is, and what draws it with its corner at (0, 0).</summary>
public sealed record Screen(Vector2 Size, Action Draw);

public sealed class SceneList
{
    readonly List<Scene> all = new();
    public IReadOnlyList<Scene> All => all;

    /// <summary>The repository's own folder, for the Defs a scene reads.</summary>
    public string Root { get; }

    public SceneList(string root) => Root = root;

    /// <param name="key">Its name, also its picture's: lower case letters, digits and dashes.</param>
    /// <param name="title">What it shows, for a person.</param>
    /// <param name="make">Makes the screen; called when the scene is drawn, so a fault in one spoils no other.</param>
    public Scene Add(string key, string title, Func<Screen> make)
    {
        if (all.Any(s => s.Key == key)) throw new ArgumentException("two scenes are called " + key);
        var scene = new Scene(key, title, make);
        all.Add(scene);
        return scene;
    }
}

/// <summary>One picture: a screen, and what is done at it before the picture is kept. What to point at is found by its words, so a scene
/// still holds when the layout changes.</summary>
public sealed class Scene
{
    internal enum Act { Point, Click, Scroll, Away }
    internal readonly record struct Step(Act Act, string? Words, int Which, Vector2 At, float By);

    readonly List<Step> steps = new();
    internal IReadOnlyList<Step> Steps => steps;
    public string Key { get; }
    public string Title { get; }
    internal Func<Screen> Make { get; }

    internal Scene(string key, string title, Func<Screen> make) { Key = key; Title = title; Make = make; }

    Scene Then(Step step) { steps.Add(step); return this; }

    /// <summary>Points at these words; <paramref name="which"/> of them, where they stand more than once, counted from the top.</summary>
    public Scene Point(string words, int which = 1) => Then(new Step(Act.Point, words, which, default, 0f));
    public Scene Point(float x, float y) => Then(new Step(Act.Point, null, 1, new Vector2(x, y), 0f));
    public Scene Click(string words, int which = 1) => Then(new Step(Act.Click, words, which, default, 0f));
    public Scene Click(float x, float y) => Then(new Step(Act.Click, null, 1, new Vector2(x, y), 0f));
    /// <summary>Turns the wheel over these words: down by so much, or up below nought.</summary>
    public Scene Scroll(string words, float by, int which = 1) => Then(new Step(Act.Scroll, words, which, default, by));
    /// <summary>Takes the pointer off the screen.</summary>
    public Scene Away() => Then(new Step(Act.Away, null, 1, default, 0f));
}
