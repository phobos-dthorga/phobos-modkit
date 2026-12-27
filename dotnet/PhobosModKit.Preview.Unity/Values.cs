namespace UnityEngine;

public partial struct Vector2 : IEquatable<Vector2>
{
    public float x, y;
    public Vector2(float x, float y) { this.x = x; this.y = y; }
    public static Vector2 zero => default;
    public static Vector2 one => new(1f, 1f);
    public static Vector2 up => new(0f, 1f);
    public static Vector2 right => new(1f, 0f);
    public float magnitude => MathF.Sqrt(x * x + y * y);
    public float sqrMagnitude => x * x + y * y;
    public Vector2 normalized => magnitude > 1e-5f ? this / magnitude : zero;
    public static float Distance(Vector2 a, Vector2 b) => (a - b).magnitude;
    public static float Dot(Vector2 a, Vector2 b) => a.x * b.x + a.y * b.y;
    public static Vector2 Lerp(Vector2 a, Vector2 b, float t) => a + (b - a) * Mathf.Clamp01(t);
    public static Vector2 operator +(Vector2 a, Vector2 b) => new(a.x + b.x, a.y + b.y);
    public static Vector2 operator -(Vector2 a, Vector2 b) => new(a.x - b.x, a.y - b.y);
    public static Vector2 operator -(Vector2 a) => new(-a.x, -a.y);
    public static Vector2 operator *(Vector2 a, float f) => new(a.x * f, a.y * f);
    public static Vector2 operator *(float f, Vector2 a) => a * f;
    public static Vector2 operator /(Vector2 a, float f) => new(a.x / f, a.y / f);
    public static bool operator ==(Vector2 a, Vector2 b) => a.Equals(b);
    public static bool operator !=(Vector2 a, Vector2 b) => !a.Equals(b);
    public static implicit operator Vector2(Vector3 v) => new(v.x, v.y);
    public static implicit operator Vector3(Vector2 v) => new(v.x, v.y, 0f);
    public bool Equals(Vector2 other) => x == other.x && y == other.y;
    public override bool Equals(object? other) => other is Vector2 v && Equals(v);
    public override int GetHashCode() => HashCode.Combine(x, y);
    public override string ToString() => $"({x:F2}, {y:F2})";
}

public partial struct Vector3 : IEquatable<Vector3>
{
    public float x, y, z;
    public Vector3(float x, float y, float z) { this.x = x; this.y = y; this.z = z; }
    public Vector3(float x, float y) : this(x, y, 0f) { }
    public static Vector3 zero => default;
    public static Vector3 one => new(1f, 1f, 1f);
    public static Vector3 up => new(0f, 1f, 0f);
    public static Vector3 right => new(1f, 0f, 0f);
    public static Vector3 forward => new(0f, 0f, 1f);
    public float magnitude => MathF.Sqrt(x * x + y * y + z * z);
    public float sqrMagnitude => x * x + y * y + z * z;
    public Vector3 normalized => magnitude > 1e-5f ? this / magnitude : zero;
    public static float Dot(Vector3 a, Vector3 b) => a.x * b.x + a.y * b.y + a.z * b.z;
    public static Vector3 Cross(Vector3 a, Vector3 b) => new(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
    public static float Angle(Vector3 a, Vector3 b)
    {
        float size = MathF.Sqrt(a.sqrMagnitude * b.sqrMagnitude);
        return size < 1e-15f ? 0f : MathF.Acos(Math.Clamp(Dot(a, b) / size, -1f, 1f)) * Mathf.Rad2Deg;
    }
    public static Vector3 Lerp(Vector3 a, Vector3 b, float t) => a + (b - a) * Mathf.Clamp01(t);
    public static Vector3 Slerp(Vector3 a, Vector3 b, float t)
    {
        t = Mathf.Clamp01(t);
        float angle = Angle(a, b) * Mathf.Deg2Rad, sine = MathF.Sin(angle);
        if (sine < 1e-5f) return Lerp(a, b, t);
        Vector3 way = a.normalized * (MathF.Sin((1f - t) * angle) / sine) + b.normalized * (MathF.Sin(t * angle) / sine);
        return way * (a.magnitude + (b.magnitude - a.magnitude) * t);
    }
    public static Vector3 operator +(Vector3 a, Vector3 b) => new(a.x + b.x, a.y + b.y, a.z + b.z);
    public static Vector3 operator -(Vector3 a, Vector3 b) => new(a.x - b.x, a.y - b.y, a.z - b.z);
    public static Vector3 operator -(Vector3 a) => new(-a.x, -a.y, -a.z);
    public static Vector3 operator *(Vector3 a, float f) => new(a.x * f, a.y * f, a.z * f);
    public static Vector3 operator *(float f, Vector3 a) => a * f;
    public static Vector3 operator /(Vector3 a, float f) => new(a.x / f, a.y / f, a.z / f);
    public static bool operator ==(Vector3 a, Vector3 b) => a.Equals(b);
    public static bool operator !=(Vector3 a, Vector3 b) => !a.Equals(b);
    public bool Equals(Vector3 other) => x == other.x && y == other.y && z == other.z;
    public override bool Equals(object? other) => other is Vector3 v && Equals(v);
    public override int GetHashCode() => HashCode.Combine(x, y, z);
    public override string ToString() => $"({x:F2}, {y:F2}, {z:F2})";
}

public partial struct Quaternion
{
    public float x, y, z, w;
    public Quaternion(float x, float y, float z, float w) { this.x = x; this.y = y; this.z = z; this.w = w; }
    public static Quaternion identity => new(0f, 0f, 0f, 1f);
    public static Quaternion AngleAxis(float angle, Vector3 axis)
    {
        float half = angle * Mathf.Deg2Rad / 2f;
        Vector3 v = axis.normalized * MathF.Sin(half);
        return new Quaternion(v.x, v.y, v.z, MathF.Cos(half));
    }
    public static Vector3 operator *(Quaternion q, Vector3 v)
    {
        var u = new Vector3(q.x, q.y, q.z);
        return u * (2f * Vector3.Dot(u, v)) + v * (q.w * q.w - Vector3.Dot(u, u)) + Vector3.Cross(u, v) * (2f * q.w);
    }
}

public partial struct Rect : IEquatable<Rect>
{
    float left, top, wide, tall;
    public Rect(float x, float y, float width, float height) { left = x; top = y; wide = width; tall = height; }
    public Rect(Vector2 position, Vector2 size) : this(position.x, position.y, size.x, size.y) { }
    public static Rect zero => default;
    public float x { readonly get => left; set => left = value; }
    public float y { readonly get => top; set => top = value; }
    public float width { readonly get => wide; set => wide = value; }
    public float height { readonly get => tall; set => tall = value; }
    public float xMin { readonly get => left; set { wide = xMax - value; left = value; } }
    public float yMin { readonly get => top; set { tall = yMax - value; top = value; } }
    public float xMax { readonly get => left + wide; set => wide = value - left; }
    public float yMax { readonly get => top + tall; set => tall = value - top; }
    public Vector2 position { readonly get => new(left, top); set { left = value.x; top = value.y; } }
    public Vector2 size { readonly get => new(wide, tall); set { wide = value.x; tall = value.y; } }
    public Vector2 center { readonly get => new(left + wide / 2f, top + tall / 2f); set { left = value.x - wide / 2f; top = value.y - tall / 2f; } }
    public Vector2 min { readonly get => new(left, top); set { xMin = value.x; yMin = value.y; } }
    public Vector2 max { readonly get => new(xMax, yMax); set { xMax = value.x; yMax = value.y; } }
    public readonly bool Contains(Vector2 p) => p.x >= left && p.x < xMax && p.y >= top && p.y < yMax;
    public readonly bool Contains(Vector3 p) => Contains(new Vector2(p.x, p.y));
    public readonly bool Overlaps(Rect other) => other.xMax > left && other.x < xMax && other.yMax > top && other.y < yMax;
    public static bool operator ==(Rect a, Rect b) => a.Equals(b);
    public static bool operator !=(Rect a, Rect b) => !a.Equals(b);
    public readonly bool Equals(Rect other) => left == other.left && top == other.top && wide == other.wide && tall == other.tall;
    public override readonly bool Equals(object? other) => other is Rect r && Equals(r);
    public override readonly int GetHashCode() => HashCode.Combine(left, top, wide, tall);
    public override readonly string ToString() => $"(x:{left:F2}, y:{top:F2}, width:{wide:F2}, height:{tall:F2})";
}

public partial struct Color : IEquatable<Color>
{
    public float r, g, b, a;
    public Color(float r, float g, float b, float a) { this.r = r; this.g = g; this.b = b; this.a = a; }
    public Color(float r, float g, float b) : this(r, g, b, 1f) { }
    public static Color white => new(1f, 1f, 1f);
    public static Color black => new(0f, 0f, 0f);
    public static Color clear => new(0f, 0f, 0f, 0f);
    public static Color red => new(1f, 0f, 0f);
    public static Color green => new(0f, 1f, 0f);
    public static Color blue => new(0f, 0f, 1f);
    public static Color yellow => new(1f, 0.92f, 0.016f);
    public static Color cyan => new(0f, 1f, 1f);
    public static Color magenta => new(1f, 0f, 1f);
    public static Color gray => new(0.5f, 0.5f, 0.5f);
    public static Color grey => gray;
    public static Color Lerp(Color a, Color b, float t)
    {
        t = Mathf.Clamp01(t);
        return new Color(a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t, a.a + (b.a - a.a) * t);
    }
    public static Color operator *(Color a, Color b) => new(a.r * b.r, a.g * b.g, a.b * b.b, a.a * b.a);
    public static Color operator *(Color a, float f) => new(a.r * f, a.g * f, a.b * f, a.a * f);
    public static Color operator +(Color a, Color b) => new(a.r + b.r, a.g + b.g, a.b + b.b, a.a + b.a);
    public static bool operator ==(Color a, Color b) => a.Equals(b);
    public static bool operator !=(Color a, Color b) => !a.Equals(b);
    public bool Equals(Color other) => r == other.r && g == other.g && b == other.b && a == other.a;
    public override bool Equals(object? other) => other is Color c && Equals(c);
    public override int GetHashCode() => HashCode.Combine(r, g, b, a);
    public override string ToString() => $"RGBA({r:F3}, {g:F3}, {b:F3}, {a:F3})";
}

public partial struct Color32
{
    public byte r, g, b, a;
    public Color32(byte r, byte g, byte b, byte a) { this.r = r; this.g = g; this.b = b; this.a = a; }
    static byte Whole(float share) => (byte)MathF.Round(Mathf.Clamp01(share) * 255f);
    public static implicit operator Color32(Color c) => new(Whole(c.r), Whole(c.g), Whole(c.b), Whole(c.a));
    public static implicit operator Color(Color32 c) => new(c.r / 255f, c.g / 255f, c.b / 255f, c.a / 255f);
}

public partial struct Mathf
{
    public const float PI = MathF.PI, Deg2Rad = MathF.PI / 180f, Rad2Deg = 180f / MathF.PI, Infinity = float.PositiveInfinity, Epsilon = 1.401298E-45f;
    public static float Abs(float f) => MathF.Abs(f);
    public static int Abs(int i) => Math.Abs(i);
    public static float Max(float a, float b) => a > b ? a : b;
    public static int Max(int a, int b) => a > b ? a : b;
    public static float Max(params float[] all) => all.Length == 0 ? 0f : all.Max();
    public static int Max(params int[] all) => all.Length == 0 ? 0 : all.Max();
    public static float Min(float a, float b) => a < b ? a : b;
    public static int Min(int a, int b) => a < b ? a : b;
    public static float Min(params float[] all) => all.Length == 0 ? 0f : all.Min();
    public static int Min(params int[] all) => all.Length == 0 ? 0 : all.Min();
    // Written out: Math.Clamp refuses a least above the most, which the engine takes.
    public static float Clamp(float v, float least, float most) => v < least ? least : v > most ? most : v;
    public static int Clamp(int v, int least, int most) => v < least ? least : v > most ? most : v;
    public static float Clamp01(float v) => v < 0f ? 0f : v > 1f ? 1f : v;
    public static float Lerp(float a, float b, float t) => a + (b - a) * Clamp01(t);
    public static float LerpUnclamped(float a, float b, float t) => a + (b - a) * t;
    public static float InverseLerp(float a, float b, float v) => a != b ? Clamp01((v - a) / (b - a)) : 0f;
    public static float MoveTowards(float now, float target, float most) => MathF.Abs(target - now) <= most ? target : now + MathF.Sign(target - now) * most;
    public static float Round(float f) => MathF.Round(f);
    public static int RoundToInt(float f) => (int)MathF.Round(f);
    public static float Floor(float f) => MathF.Floor(f);
    public static int FloorToInt(float f) => (int)MathF.Floor(f);
    public static float Ceil(float f) => MathF.Ceiling(f);
    public static int CeilToInt(float f) => (int)MathF.Ceiling(f);
    public static float Sign(float f) => f >= 0f ? 1f : -1f;
    public static float Sqrt(float f) => MathF.Sqrt(f);
    public static float Pow(float f, float p) => MathF.Pow(f, p);
    public static float Exp(float f) => MathF.Exp(f);
    public static float Log(float f) => MathF.Log(f);
    public static float Log10(float f) => MathF.Log10(f);
    public static float Sin(float f) => MathF.Sin(f);
    public static float Cos(float f) => MathF.Cos(f);
    public static float Tan(float f) => MathF.Tan(f);
    public static float Asin(float f) => MathF.Asin(f);
    public static float Acos(float f) => MathF.Acos(f);
    public static float Atan(float f) => MathF.Atan(f);
    public static float Atan2(float y, float x) => MathF.Atan2(y, x);
    public static float Repeat(float t, float length) => Clamp(t - MathF.Floor(t / length) * length, 0f, length);
    public static float PingPong(float t, float length) { t = Repeat(t, length * 2f); return length - MathF.Abs(t - length); }
    public static bool Approximately(float a, float b) => MathF.Abs(b - a) < MathF.Max(1E-06f * MathF.Max(MathF.Abs(a), MathF.Abs(b)), Epsilon * 8f);
}
