using System.Collections;
using Phobos.ModKit.Preview;

namespace UnityEngine;

// The numbers are the engine's own: a mod's assembly holds them as numbers, not as names.
public enum EventType { MouseDown = 0, MouseUp = 1, MouseMove = 2, MouseDrag = 3, KeyDown = 4, KeyUp = 5, ScrollWheel = 6, Repaint = 7, Layout = 8, DragUpdated = 9, DragPerform = 10, Ignore = 11, Used = 12, ValidateCommand = 13, ExecuteCommand = 14, DragExited = 15, ContextClick = 16 }
public enum KeyCode { None = 0, Return = 13, Escape = 27, Space = 32, UpArrow = 273, DownArrow = 274, RightArrow = 275, LeftArrow = 276 }
public enum TextAnchor { UpperLeft, UpperCenter, UpperRight, MiddleLeft, MiddleCenter, MiddleRight, LowerLeft, LowerCenter, LowerRight }
public enum FilterMode { Point, Bilinear, Trilinear }
public enum TextureWrapMode { Repeat, Clamp, Mirror, MirrorOnce }
public enum ScaleMode { StretchToFill, ScaleAndCrop, ScaleToFit }
public enum TextureFormat { Alpha8 = 1, RGB24 = 3, RGBA32 = 4, ARGB32 = 5 }

public partial class Object
{
    public string name { get; set; } = "";
    public static void Destroy(Object it) { }
    public static void DestroyImmediate(Object it) { }
    public static implicit operator bool(Object? it) => it is not null;
    public static bool operator ==(Object? a, Object? b) => ReferenceEquals(a, b);
    public static bool operator !=(Object? a, Object? b) => !ReferenceEquals(a, b);
    public override bool Equals(object? other) => ReferenceEquals(this, other);
    public override int GetHashCode() => System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(this);
}

public partial class Component : Object { }
public partial class Behaviour : Component { }
public partial class YieldInstruction { }
public partial class Coroutine : YieldInstruction { }
public partial class WaitForEndOfFrame : YieldInstruction { }
/// <summary>Nothing runs between two pictures: a coroutine started here never goes on.</summary>
public partial class MonoBehaviour : Behaviour { public Coroutine StartCoroutine(IEnumerator routine) => new(); }
public partial class GameObject : Object { }

public partial class Shader : Object { }

public partial class Material : Object
{
    public Material() { }
    public Material(Material from) { mainTexture = from.mainTexture; color = from.color; }
    public Texture mainTexture { get; set; } = null!;
    public Color color { get; set; } = Color.white;
    public Shader shader { get; set; } = new();
    public int renderQueue { get; set; }
}

public partial class Event
{
    static readonly Event only = new();
    public static Event current => only;
    public EventType type { get; set; } = EventType.Repaint;
    public EventType rawType => type;
    public Vector2 mousePosition { get { var p = Surface.PointerHere; return new Vector2(p.X, p.Y); } }
    public Vector2 delta => Vector2.zero;
    public int button => 0;
    public int clickCount => 1;
    public bool alt => false;
    public bool shift => false;
    public bool control => false;
    public bool command => false;
    public bool isKey => false;
    public bool isMouse => type is EventType.MouseDown or EventType.MouseUp;
    public KeyCode keyCode => KeyCode.None;
    public char character => '\0';
    public void Use()
    {
        if (type is EventType.Repaint or EventType.Layout) return;
        type = EventType.Used;
        Surface.Clicking = false;
    }
}

public partial class Input
{
    public static bool GetMouseButton(int button) => false;
    public static bool GetMouseButtonDown(int button) => false;
    public static bool GetMouseButtonUp(int button) => false;
    public static bool GetKey(KeyCode key) => false;
    public static bool GetKeyDown(KeyCode key) => false;
    public static Vector3 mousePosition => new(Surface.Pointer.X, Surface.Height - Surface.Pointer.Y, 0f);
}

/// <summary>Time as a scene is drawn: it moves on by itself between one drawing and the next, so what eases or refreshes has come to rest.</summary>
public partial class Time
{
    /// <summary>What one drawing stands for [A]: long enough that a screen that reads its figures twice a second has read them.</summary>
    const int FramesADrawing = 31;
    const float SecondsADrawing = 0.05f;
    public static int frameCount { get; private set; } = 1;
    public static float realtimeSinceStartup { get; private set; } = 1f;
    public static float unscaledTime => realtimeSinceStartup;
    public static float time => realtimeSinceStartup;
    public static float unscaledDeltaTime => SecondsADrawing;
    public static float deltaTime => SecondsADrawing;
    public static float timeScale => 0f;
    /// <summary>Back to the first moment, so a scene is the same whatever was drawn before it.</summary>
    public static void StartOver() { frameCount = 1; realtimeSinceStartup = 1f; }
    public static void Drawn() { frameCount += FramesADrawing; realtimeSinceStartup += SecondsADrawing; }
}

public partial class Screen
{
    public static int width => Surface.Width;
    public static int height => Surface.Height;
}

public partial class GUIUtility
{
    public static int keyboardControl { get; set; }
    public static int hotControl { get; set; }
}

public partial interface ILogger { bool logEnabled { get; set; } }

public partial class Debug
{
    sealed class Quiet : ILogger { public bool logEnabled { get; set; } = true; }
    static readonly Quiet logger = new();
    public static ILogger unityLogger => logger;
    public static void Log(object words) { }
    public static void LogWarning(object words) => Surface.Say("warning: " + words);
    public static void LogError(object words) => Surface.Say("error: " + words);
}
