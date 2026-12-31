using Phobos.ModKit.Preview;
using UnityEngine;

namespace Verse;

public enum TooltipPriority { Default, Pawn, Ideo }

public partial struct TipSignal
{
    public string text;
    public Func<string> textGetter;
    public int uniqueId;
    public TooltipPriority priority;
    public float delay;
    TipSignal(string text, Func<string> getter, int id) { this.text = text; textGetter = getter; uniqueId = id; priority = TooltipPriority.Default; delay = 0.45f; }
    public TipSignal(string text) : this(text, null!, 0) { }
    public TipSignal(string text, int uniqueId) : this(text, null!, uniqueId) { }
    public TipSignal(string text, float delay) : this(text) => this.delay = delay;
    public TipSignal(TaggedString text) : this((string)text) { }
    public TipSignal(Func<string> textGetter, int uniqueId) : this(null!, textGetter, uniqueId) { }
    public static implicit operator TipSignal(string words) => new(words);
    public static implicit operator TipSignal(TaggedString words) => new(words);
    public string Words => text ?? textGetter?.Invoke() ?? "";
}

/// <summary>A tip is not drawn, as it follows the pointer: its words are kept with the picture's findings when the pointer is on its place.</summary>
public static partial class TooltipHandler
{
    public static void TipRegion(Rect rect, TipSignal tip)
    {
        if (Surface.PointerOn(GUI.Place(rect))) Surface.Note(DrawnKind.Tip, tip.Words, GUI.Place(rect));
    }

    public static void TipRegion(Rect rect, Func<string> textGetter, int uniqueId) => TipRegion(rect, new TipSignal(textGetter, uniqueId));
    public static void TipRegionByKey(Rect rect, string key) => TipRegion(rect, key.Translate());
    public static void ClearTooltipsFrom(Rect rect) { }
}

public static partial class Mouse
{
    public static bool IsInputBlockedNow => false;
    public static bool IsOver(Rect rect) => Surface.PointerOn(GUI.Place(rect));
}

public static partial class UI
{
    public static int screenWidth = 1920, screenHeight = 1080;
    public static Vector2 MousePositionOnUIInverted => new(Surface.Pointer.X, Surface.Pointer.Y);
    public static Vector2 MousePositionOnUI => new(Surface.Pointer.X, screenHeight - Surface.Pointer.Y);
    public static Vector2 MousePosUIInvertedUseEventIfCan => MousePositionOnUIInverted;
}

public static partial class GenUI
{
    public const float ScrollBarWidth = 16f;
    public static Rect ContractedBy(this Rect r, float margin) => new(r.x + margin, r.y + margin, r.width - 2f * margin, r.height - 2f * margin);
    public static Rect ContractedBy(this Rect r, float x, float y) => new(r.x + x, r.y + y, r.width - 2f * x, r.height - 2f * y);
    public static Rect ExpandedBy(this Rect r, float margin) => ContractedBy(r, -margin);
    public static Rect ExpandedBy(this Rect r, float x, float y) => ContractedBy(r, -x, -y);
    public static Rect Rounded(this Rect r) => new((int)r.x, (int)r.y, (int)r.width, (int)r.height);
    public static Vector2 Rounded(this Vector2 v) => new((int)v.x, (int)v.y);
    public static Rect LeftPart(this Rect r, float share) => new(r.x, r.y, r.width * share, r.height);
    public static Rect RightPart(this Rect r, float share) => new(r.x + r.width * (1f - share), r.y, r.width * share, r.height);
    public static Rect TopPart(this Rect r, float share) => new(r.x, r.y, r.width, r.height * share);
    public static Rect BottomPart(this Rect r, float share) => new(r.x, r.y + r.height * (1f - share), r.width, r.height * share);
    public static Rect LeftHalf(this Rect r) => LeftPart(r, 0.5f);
    public static Rect RightHalf(this Rect r) => RightPart(r, 0.5f);
    public static Rect TopHalf(this Rect r) => TopPart(r, 0.5f);
    public static Rect BottomHalf(this Rect r) => BottomPart(r, 0.5f);
    public static Rect LeftPartPixels(this Rect r, float wide) => new(r.x, r.y, wide, r.height);
    public static Rect RightPartPixels(this Rect r, float wide) => new(r.xMax - wide, r.y, wide, r.height);
    public static Rect TopPartPixels(this Rect r, float tall) => new(r.x, r.y, r.width, tall);
    public static Rect BottomPartPixels(this Rect r, float tall) => new(r.x, r.yMax - tall, r.width, tall);
}

/// <summary>
/// The game's own controls, drawn plainly in its colours [A: by eye]. A control does what the code asked of it (a button is clicked where a
/// scene clicks it); it does not look exactly as the game's does.
/// </summary>
public static partial class Widgets
{
    public static readonly Color WindowBGFillColor = new(0.082f, 0.098f, 0.114f), WindowBGBorderColor = new(0.38f, 0.42f, 0.45f);
    public static readonly Color MenuSectionBGFillColor = new(0.165f, 0.169f, 0.173f), MenuSectionBGBorderColor = new(0.53f, 0.53f, 0.53f);
    public static readonly Color SeparatorLabelColor = new(0.8f, 0.8f, 0.8f), SeparatorLineColor = new(0.3f, 0.3f, 0.3f);
    public static readonly Color InactiveColor = new(0.37f, 0.37f, 0.37f, 0.8f);
    static readonly Color ButtonEdge = new(0.12f, 0.10f, 0.09f), ButtonFill = new(0.36f, 0.29f, 0.22f), ButtonLit = new(0.50f, 0.42f, 0.30f), ButtonOff = new(0.23f, 0.21f, 0.20f);
    public const float CheckboxSize = 24f, RadioButtonSize = 24f, InfoCardButtonSize = 24f;
    const float BarRoom = 16f, BarWidth = 8f;

    public static void BeginGroup(Rect rect) => Surface.Push(GUI.Place(rect));
    public static void EndGroup() => Surface.Pop();

    public static void BeginScrollView(Rect outRect, ref Vector2 scrollPosition, Rect viewRect, bool showScrollbars = true)
    {
        if (Surface.Wheel != 0f && Mouse.IsOver(outRect))
        {
            scrollPosition.y += Surface.Wheel;
            Surface.Wheel = 0f;
        }
        scrollPosition.y = Mathf.Clamp(scrollPosition.y, 0f, Mathf.Max(0f, viewRect.height - outRect.height));
        scrollPosition.x = Mathf.Clamp(scrollPosition.x, 0f, Mathf.Max(0f, viewRect.width - outRect.width));
        if (showScrollbars && viewRect.height > outRect.height)
        {
            Color had = GUI.color;
            GUI.color = Color.white;
            float x = outRect.xMax - BarRoom + (BarRoom - BarWidth) / 2f, share = outRect.height / viewRect.height;
            GUI.Fill(new Rect(x, outRect.y, BarWidth, outRect.height), new Color(1f, 1f, 1f, 0.06f));
            GUI.Fill(new Rect(x, outRect.y + scrollPosition.y * share, BarWidth, outRect.height * share), new Color(1f, 1f, 1f, 0.3f));
            GUI.color = had;
        }
        Surface.Push(GUI.Place(outRect), new System.Drawing.PointF(scrollPosition.x - viewRect.x, scrollPosition.y - viewRect.y));
    }

    public static void EndScrollView() => Surface.Pop();

    public static void Label(Rect rect, string label) => Text.Draw(rect, label, DrawnKind.Text);
    public static void Label(Rect rect, TaggedString label) => Label(rect, label.Resolve());
    public static void LabelFit(Rect rect, string label) => Label(rect, label);
    public static void LabelEllipses(Rect rect, string label) => Label(rect, label.Truncate(rect.width, null));

    public static void DrawBoxSolid(Rect rect, Color color)
    {
        Color had = GUI.color;
        GUI.color = Color.white;
        GUI.Fill(rect, color);
        GUI.color = had;
    }

    public static void DrawBoxSolidWithOutline(Rect rect, Color solidColor, Color outlineColor, int outlineThickness = 1)
    {
        DrawBoxSolid(rect, solidColor);
        Color had = GUI.color;
        GUI.color = outlineColor;
        DrawBox(rect, outlineThickness);
        GUI.color = had;
    }

    public static void DrawBox(Rect rect, int thickness = 1, Texture2D? lineTexture = null)
    {
        GUI.Fill(new Rect(rect.x, rect.y, rect.width, thickness), Color.white);
        GUI.Fill(new Rect(rect.x, rect.yMax - thickness, rect.width, thickness), Color.white);
        GUI.Fill(new Rect(rect.x, rect.y + thickness, thickness, rect.height - 2f * thickness), Color.white);
        GUI.Fill(new Rect(rect.xMax - thickness, rect.y + thickness, thickness, rect.height - 2f * thickness), Color.white);
    }

    public static void DrawLine(Vector2 start, Vector2 end, Color color, float width) => GUI.Line(start, end, color, width);
    public static void DrawLineHorizontal(float x, float y, float length) => GUI.Fill(new Rect(x, y, length, 1f), Color.white);
    public static void DrawLineHorizontal(float x, float y, float length, Color color) => DrawBoxSolid(new Rect(x, y, length, 1f), color);
    public static void DrawLineVertical(float x, float y, float length) => GUI.Fill(new Rect(x, y, 1f, length), Color.white);
    public static void DrawHighlight(Rect rect) => DrawHighlight(rect, 1f);
    public static void DrawHighlight(Rect rect, float opacity) => GUI.Fill(rect, new Color(1f, 1f, 1f, 0.1f * opacity));
    public static void DrawLightHighlight(Rect rect) => GUI.Fill(rect, new Color(1f, 1f, 1f, 0.04f));
    public static void DrawAltRect(Rect rect) => GUI.Fill(rect, new Color(1f, 1f, 1f, 0.05f));
    public static void DrawHighlightSelected(Rect rect) => GUI.Fill(rect, new Color(1f, 0.94f, 0.5f, 0.18f));
    public static void DrawHighlightIfMouseover(Rect rect) { if (Mouse.IsOver(rect)) DrawHighlight(rect); }
    public static void DrawOptionBackground(Rect rect, bool selected) =>
        DrawBoxSolidWithOutline(rect, selected ? new Color(0.32f, 0.28f, 0.21f) : new Color(0.21f, 0.21f, 0.21f), MenuSectionBGBorderColor);
    public static void DrawMenuSection(Rect rect) => DrawBoxSolidWithOutline(rect, MenuSectionBGFillColor, MenuSectionBGBorderColor);
    public static void DrawWindowBackground(Rect rect) => DrawBoxSolidWithOutline(rect, WindowBGFillColor, WindowBGBorderColor);
    public static void DrawTextureFitted(Rect outerRect, Texture tex, float scale, float alpha = 1f)
    {
        Color had = GUI.color;
        GUI.color = new Color(had.r, had.g, had.b, had.a * alpha);
        Vector2 middle = outerRect.center;
        GUI.DrawTexture(new Rect(middle.x - outerRect.width * scale / 2f, middle.y - outerRect.height * scale / 2f, outerRect.width * scale, outerRect.height * scale), tex, ScaleMode.ScaleToFit);
        GUI.color = had;
    }

    static bool Button(Rect rect, string label, bool background, bool active, Color ink, TextAnchor? anchor)
    {
        if (background)
        {
            DrawBoxSolid(rect, ButtonEdge);
            DrawBoxSolid(rect.ContractedBy(1f), !active ? ButtonOff : Mouse.IsOver(rect) ? ButtonLit : ButtonFill);
        }
        using (new TextBlock(null, anchor ?? (background ? TextAnchor.MiddleCenter : TextAnchor.MiddleLeft), null, active ? ink : new Color(ink.r * 0.6f, ink.g * 0.6f, ink.b * 0.6f, ink.a)))
            Text.Draw(rect, label, background ? DrawnKind.Button : DrawnKind.Text);
        return active && Surface.Clicked(GUI.Place(rect));
    }

    public static bool ButtonText(Rect rect, string label, bool drawBackground = true, bool doMouseoverSound = true, bool active = true, TextAnchor? overrideTextAnchor = null) =>
        Button(rect, label, drawBackground, active, Color.white, overrideTextAnchor);
    public static bool ButtonText(Rect rect, string label, bool drawBackground, bool doMouseoverSound, Color textColor, bool active = true, TextAnchor? overrideTextAnchor = null) =>
        Button(rect, label, drawBackground, active, textColor, overrideTextAnchor);
    public static bool ButtonInvisible(Rect butRect, bool doMouseoverSound = true) => Surface.Clicked(GUI.Place(butRect));
    public static bool ButtonImage(Rect butRect, Texture2D tex, bool doMouseoverSound = true, string? tooltip = null) => ButtonImage(butRect, tex, Color.white, doMouseoverSound, tooltip);

    public static bool ButtonImage(Rect butRect, Texture2D tex, Color baseColor, bool doMouseoverSound = true, string? tooltip = null)
    {
        Color had = GUI.color;
        GUI.color = baseColor;
        GUI.DrawTexture(butRect, tex);
        GUI.color = had;
        if (tooltip != null) TooltipHandler.TipRegion(butRect, tooltip);
        return ButtonInvisible(butRect);
    }

    public static bool CloseButtonFor(Rect rectToClose)
    {
        var at = new Rect(rectToClose.xMax - 22f, rectToClose.y + 4f, 18f, 18f);
        Color ink = Mouse.IsOver(at) ? Color.white : new Color(0.75f, 0.75f, 0.75f);
        GUI.Line(new Vector2(at.x + 3f, at.y + 3f), new Vector2(at.xMax - 3f, at.yMax - 3f), ink, 2f);
        GUI.Line(new Vector2(at.xMax - 3f, at.y + 3f), new Vector2(at.x + 3f, at.yMax - 3f), ink, 2f);
        return ButtonInvisible(at);
    }

    static void Tick(Rect at, bool on, bool disabled)
    {
        DrawBoxSolidWithOutline(at.ContractedBy(2f), new Color(0.1f, 0.1f, 0.1f), new Color(0.6f, 0.6f, 0.6f, disabled ? 0.4f : 1f));
        Color ink = on ? new Color(0.35f, 0.8f, 0.3f, disabled ? 0.4f : 1f) : new Color(0.8f, 0.3f, 0.25f, disabled ? 0.4f : 1f);
        if (on)
        {
            GUI.Line(new Vector2(at.x + 6f, at.center.y), new Vector2(at.x + 10f, at.yMax - 7f), ink, 3f);
            GUI.Line(new Vector2(at.x + 10f, at.yMax - 7f), new Vector2(at.xMax - 5f, at.y + 6f), ink, 3f);
        }
        else
        {
            GUI.Line(new Vector2(at.x + 7f, at.y + 7f), new Vector2(at.xMax - 7f, at.yMax - 7f), ink, 3f);
            GUI.Line(new Vector2(at.xMax - 7f, at.y + 7f), new Vector2(at.x + 7f, at.yMax - 7f), ink, 3f);
        }
    }

    public static void CheckboxDraw(float x, float y, bool active, bool disabled, float size = CheckboxSize, Texture2D? texChecked = null, Texture2D? texUnchecked = null) =>
        Tick(new Rect(x, y, size, size), active, disabled);

    public static void Checkbox(Vector2 topLeft, ref bool checkOn, float size = CheckboxSize, bool disabled = false, bool paintable = false, Texture2D? texChecked = null, Texture2D? texUnchecked = null)
    {
        var at = new Rect(topLeft.x, topLeft.y, size, size);
        if (!disabled && ButtonInvisible(at)) checkOn = !checkOn;
        Tick(at, checkOn, disabled);
    }

    public static void Checkbox(float x, float y, ref bool checkOn, float size = CheckboxSize, bool disabled = false, bool paintable = false, Texture2D? texChecked = null, Texture2D? texUnchecked = null) =>
        Checkbox(new Vector2(x, y), ref checkOn, size, disabled, paintable, texChecked, texUnchecked);

    public static void CheckboxLabeled(Rect rect, string label, ref bool checkOn, bool disabled = false, Texture2D? texChecked = null, Texture2D? texUnchecked = null, bool placeCheckboxNearText = false, bool paintable = false)
    {
        using (new TextBlock(null, TextAnchor.MiddleLeft, null, disabled ? InactiveColor : null)) Label(new Rect(rect.x, rect.y, rect.width - CheckboxSize - 4f, rect.height), label);
        if (!disabled && ButtonInvisible(rect)) checkOn = !checkOn;
        Tick(new Rect(rect.xMax - CheckboxSize, rect.y + (rect.height - CheckboxSize) / 2f, CheckboxSize, CheckboxSize), checkOn, disabled);
    }

    public static bool RadioButton(Vector2 topLeft, bool chosen, bool disabled = false) => RadioButton(topLeft.x, topLeft.y, chosen, disabled);

    public static bool RadioButton(float x, float y, bool chosen, bool disabled = false)
    {
        var at = new Rect(x, y, RadioButtonSize, RadioButtonSize);
        DrawBoxSolidWithOutline(at.ContractedBy(5f), new Color(0.1f, 0.1f, 0.1f), new Color(0.6f, 0.6f, 0.6f, disabled ? 0.4f : 1f));
        if (chosen) DrawBoxSolid(at.ContractedBy(8f), new Color(0.9f, 0.9f, 0.9f, disabled ? 0.4f : 1f));
        return !disabled && ButtonInvisible(at);
    }

    public static bool RadioButtonLabeled(Rect rect, string labelText, bool chosen, bool disabled = false)
    {
        using (new TextBlock(null, TextAnchor.MiddleLeft, null, disabled ? InactiveColor : null)) Label(rect.LeftPartPixels(rect.width - RadioButtonSize), labelText);
        bool on = RadioButton(rect.xMax - RadioButtonSize, rect.y + (rect.height - RadioButtonSize) / 2f, chosen, disabled);
        return on || !disabled && ButtonInvisible(rect);
    }

    public static string TextField(Rect rect, string text)
    {
        DrawBoxSolidWithOutline(rect, new Color(0.1f, 0.1f, 0.1f), new Color(0.4f, 0.4f, 0.4f));
        using (new TextBlock(TextAnchor.MiddleLeft)) Text.Draw(rect.ContractedBy(4f, 0f), text, DrawnKind.Text);
        return text;
    }

    public static string TextArea(Rect rect, string text, bool readOnly = false)
    {
        if (!readOnly) DrawBoxSolidWithOutline(rect, new Color(0.1f, 0.1f, 0.1f), new Color(0.4f, 0.4f, 0.4f));
        Label(rect.ContractedBy(4f), text);
        return text;
    }

    public static float HorizontalSlider(Rect rect, float value, float min, float max, bool middleAlignment = false, string? label = null, string? leftAlignedLabel = null, string? rightAlignedLabel = null, float roundTo = -1f)
    {
        float share = Mathf.InverseLerp(min, max, value), y = middleAlignment ? rect.center.y : rect.yMax - 8f;
        if (label != null) using (new TextBlock(TextAnchor.UpperCenter)) Label(rect, label);
        if (leftAlignedLabel != null) using (new TextBlock(TextAnchor.UpperLeft)) Label(rect, leftAlignedLabel);
        if (rightAlignedLabel != null) using (new TextBlock(TextAnchor.UpperRight)) Label(rect, rightAlignedLabel);
        DrawBoxSolid(new Rect(rect.x + 6f, y - 1f, rect.width - 12f, 2f), new Color(0.5f, 0.5f, 0.5f));
        DrawBoxSolid(new Rect(rect.x + (rect.width - 12f) * share, y - 6f, 12f, 12f), new Color(0.75f, 0.75f, 0.75f));
        return value;
    }

    public static Rect FillableBar(Rect rect, float fillPercent) => FillableBar(rect, fillPercent, Texture2D.whiteTexture);
    public static Rect FillableBar(Rect rect, float fillPercent, Texture2D fillTex) => FillableBar(rect, fillPercent, fillTex, Texture2D.blackTexture, true);
    public static Rect FillableBar(Rect rect, float fillPercent, Texture2D fillTex, Texture2D bgTex, bool doBorder)
    {
        if (doBorder)
        {
            GUI.Fill(rect, Color.black);
            rect = rect.ContractedBy(3f);
        }
        if (bgTex != null) GUI.DrawTexture(rect, bgTex);
        rect.width *= fillPercent;
        GUI.DrawTexture(rect, fillTex);
        return rect;
    }

    public static void ThingIcon(Rect rect, ThingDef thingDef, ThingDef? stuffDef = null, ThingStyleDef? thingStyleDef = null, float scale = 1f, Color? color = null, int? graphicIndexOverride = null, float alpha = 1f)
    {
        if (thingDef.uiIcon == null) return;
        Color had = GUI.color;
        GUI.color = color ?? thingDef.uiIconColor;
        DrawTextureFitted(rect, thingDef.uiIcon, scale, alpha);
        GUI.color = had;
    }

    public static bool InfoCardButton(float x, float y, Def def) => ButtonInvisible(new Rect(x, y, InfoCardButtonSize, InfoCardButtonSize));
}
