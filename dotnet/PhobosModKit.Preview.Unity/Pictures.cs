using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using Phobos.ModKit.Preview;

namespace UnityEngine;

public partial class Texture : Object
{
    /// <summary>The picture itself, its first line at the top.</summary>
    public Bitmap Picture { get; protected set; } = new(1, 1, PixelFormat.Format32bppArgb);
    public virtual int width => Picture.Width;
    public virtual int height => Picture.Height;
    public FilterMode filterMode { get; set; } = FilterMode.Bilinear;
    public TextureWrapMode wrapMode { get; set; }
    public int anisoLevel { get; set; }
    public static bool operator ==(Texture? a, Texture? b) => ReferenceEquals(a, b);
    public static bool operator !=(Texture? a, Texture? b) => !ReferenceEquals(a, b);
    public override bool Equals(object? other) => ReferenceEquals(this, other);
    public override int GetHashCode() => base.GetHashCode();
}

public partial class Texture2D : Texture
{
    static readonly Texture2D white = Flat(System.Drawing.Color.White), black = Flat(System.Drawing.Color.Black);

    public Texture2D(int width, int height, TextureFormat format, bool mipChain) => Picture = new Bitmap(width, height, PixelFormat.Format32bppArgb);
    public Texture2D(int width, int height) : this(width, height, TextureFormat.RGBA32, true) { }

    /// <summary>A picture read from a file, or null when there is none.</summary>
    public static Texture2D? Read(string path)
    {
        if (!File.Exists(path)) return null;
        // Copied, so the file is not held open.
        using var from = new Bitmap(path);
        var made = new Texture2D(1, 1) { name = Path.GetFileNameWithoutExtension(path) };
        made.Picture = from.Clone(new Rectangle(0, 0, from.Width, from.Height), PixelFormat.Format32bppArgb);
        return made;
    }

    static Texture2D Flat(System.Drawing.Color colour)
    {
        var made = new Texture2D(1, 1);
        made.Picture.SetPixel(0, 0, colour);
        return made;
    }

    /// <summary>Shown where a picture is not found: a check of magenta and black, never to be mistaken for one of a mod's own.</summary>
    public static readonly Texture2D NotHere = Checked();

    static Texture2D Checked()
    {
        var made = new Texture2D(2, 2) { filterMode = FilterMode.Point };
        made.SetPixels(new[] { Color.magenta, Color.black, Color.black, Color.magenta });
        return made;
    }

    public static Texture2D whiteTexture => white;
    public static Texture2D blackTexture => black;

    public void SetPixels(Color[] colours) => SetPixels32(Array.ConvertAll(colours, c => (Color32)c));

    /// <summary>The engine counts a picture's lines from the foot, Windows from the top.</summary>
    public void SetPixels32(Color32[] colours)
    {
        int w = width, h = height;
        var line = new int[w];
        BitmapData data = Picture.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
        for (int y = 0; y < h; y++)
        {
            for (int x = 0; x < w; x++)
            {
                Color32 c = colours[y * w + x];
                line[x] = c.a << 24 | c.r << 16 | c.g << 8 | c.b;
            }
            Marshal.Copy(line, 0, data.Scan0 + (h - 1 - y) * data.Stride, w);
        }
        Picture.UnlockBits(data);
    }

    public Color32[] GetPixels32()
    {
        int w = width, h = height;
        var line = new int[w];
        var colours = new Color32[w * h];
        BitmapData data = Picture.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
        for (int y = 0; y < h; y++)
        {
            Marshal.Copy(data.Scan0 + (h - 1 - y) * data.Stride, line, 0, w);
            for (int x = 0; x < w; x++) colours[y * w + x] = new Color32((byte)(line[x] >> 16), (byte)(line[x] >> 8), (byte)line[x], (byte)(line[x] >> 24));
        }
        Picture.UnlockBits(data);
        return colours;
    }

    public Color GetPixel(int x, int y)
    {
        System.Drawing.Color c = Picture.GetPixel(Math.Clamp(x, 0, width - 1), height - 1 - Math.Clamp(y, 0, height - 1));
        return new Color32(c.R, c.G, c.B, c.A);
    }

    public void SetPixel(int x, int y, Color colour)
    {
        Color32 c = colour;
        if (x >= 0 && y >= 0 && x < width && y < height) Picture.SetPixel(x, height - 1 - y, System.Drawing.Color.FromArgb(c.a, c.r, c.g, c.b));
    }

    public void Apply() { }
    public void Apply(bool updateMipmaps) { }
    public void Apply(bool updateMipmaps, bool makeNoLongerReadable) { }
    /// <summary>There is no screen to read from.</summary>
    public void ReadPixels(Rect source, int x, int y) { }
}

public static partial class ImageConversion
{
    public static byte[] EncodeToPNG(Texture2D from)
    {
        using var into = new MemoryStream();
        from.Picture.Save(into, ImageFormat.Png);
        return into.ToArray();
    }
}

public partial class GUI
{
    public static Color color { get; set; } = Color.white;
    public static bool enabled { get; set; } = true;

    static System.Drawing.Color Of(Color c)
    {
        Color32 w = c;
        return System.Drawing.Color.FromArgb(w.a, w.r, w.g, w.b);
    }

    public static RectangleF Place(Rect r) => new(r.x, r.y, r.width, r.height);

    /// <summary>A plain area in this colour, taking <see cref="color"/> as well.</summary>
    public static void Fill(Rect at, Color with)
    {
        if (Surface.Canvas is not { } canvas || at.width <= 0f || at.height <= 0f) return;
        using var brush = new SolidBrush(Of(with * color));
        canvas.FillRectangle(brush, Place(at));
    }

    public static void Line(Vector2 from, Vector2 to, Color with, float width)
    {
        if (Surface.Canvas is not { } canvas) return;
        SmoothingMode had = canvas.SmoothingMode;
        canvas.SmoothingMode = SmoothingMode.AntiAlias;
        using var pen = new Pen(Of(with), width);
        canvas.DrawLine(pen, from.x, from.y, to.x, to.y);
        canvas.SmoothingMode = had;
    }

    public static void DrawTexture(Rect position, Texture image) => DrawTexture(position, image, ScaleMode.StretchToFill);

    public static void DrawTexture(Rect position, Texture image, ScaleMode scaleMode)
    {
        if (image is null || Surface.Canvas == null) return;
        float w = image.width, h = image.height;
        var from = new RectangleF(0f, 0f, w, h);
        if (scaleMode == ScaleMode.ScaleToFit)
        {
            float scale = Math.Min(position.width / w, position.height / h);
            position = new Rect(position.center.x - w * scale / 2f, position.center.y - h * scale / 2f, w * scale, h * scale);
        }
        else if (scaleMode == ScaleMode.ScaleAndCrop)
        {
            float scale = Math.Max(position.width / w, position.height / h);
            float cutW = position.width / scale, cutH = position.height / scale;
            from = new RectangleF((w - cutW) / 2f, (h - cutH) / 2f, cutW, cutH);
        }
        Draw(position, image, from);
        Surface.Note(DrawnKind.Picture, image.name, Place(position));
    }

    public static void DrawTexture(Rect position, Texture image, ScaleMode scaleMode, bool alphaBlend) => DrawTexture(position, image, scaleMode);

    static void Draw(Rect at, Texture image, RectangleF from)
    {
        if (Surface.Canvas is not { } canvas || at.width <= 0f || at.height <= 0f) return;
        using var tint = new ImageAttributes();
        tint.SetColorMatrix(new ColorMatrix(new[]
        {
            new[] { color.r, 0f, 0f, 0f, 0f }, new[] { 0f, color.g, 0f, 0f, 0f }, new[] { 0f, 0f, color.b, 0f, 0f }, new[] { 0f, 0f, 0f, color.a, 0f }, new[] { 0f, 0f, 0f, 0f, 1f },
        }));
        tint.SetWrapMode(WrapMode.TileFlipXY);
        canvas.InterpolationMode = image.filterMode == FilterMode.Point ? InterpolationMode.NearestNeighbor : InterpolationMode.HighQualityBicubic;
        canvas.PixelOffsetMode = PixelOffsetMode.Half;
        canvas.DrawImage(image.Picture, new[] { new PointF(at.x, at.y), new PointF(at.xMax, at.y), new PointF(at.x, at.yMax) }, from, GraphicsUnit.Pixel, tint);
        canvas.PixelOffsetMode = PixelOffsetMode.Default;
    }

    /// <summary>A part of a picture, or the picture many times over: shares of it, counted from its foot, and past 1 it repeats.</summary>
    public static void DrawTextureWithTexCoords(Rect position, Texture image, Rect texCoords)
    {
        if (image is null || Surface.Canvas is not { } canvas || position.width <= 0f || position.height <= 0f || texCoords.width == 0f || texCoords.height == 0f) return;
        float w = image.width, h = image.height;
        bool whole = texCoords.x >= 0f && texCoords.y >= 0f && texCoords.xMax <= 1.0001f && texCoords.yMax <= 1.0001f && texCoords.width > 0f && texCoords.height > 0f;
        if (whole)
        {
            Draw(position, image, new RectangleF(texCoords.x * w, (1f - texCoords.yMax) * h, texCoords.width * w, texCoords.height * h));
            return;
        }
        // Repeated: every copy that shows, cut at the edges.
        GraphicsState saved = canvas.Save();
        canvas.IntersectClip(Place(position));
        float wide = position.width / texCoords.width, tall = position.height / texCoords.height;
        for (float u = MathF.Floor(texCoords.x); u < texCoords.xMax; u++)
        {
            for (float v = MathF.Floor(texCoords.y); v < texCoords.yMax; v++)
                Draw(new Rect(position.x + (u - texCoords.x) * wide, position.yMax - (v + 1f - texCoords.y) * tall, wide, tall), image, new RectangleF(0f, 0f, w, h));
        }
        canvas.Restore(saved);
    }
}
