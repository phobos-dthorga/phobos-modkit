using UnityEngine;

namespace Verse;

/// <summary>
/// The game's list of rows, one under another: each row asks for its place, and the list keeps how far down it has come. Settings pages are
/// built on it. A row that no longer fits starts another column, unless the list is told to keep to one.
/// </summary>
public abstract partial class Listing
{
    public const float ColumnSpacing = 17f, DefaultGap = 12f, DefaultIndent = 12f;

    public float verticalSpacing = 2f;
    public bool maxOneColumn;
    protected Rect listingRect;
    protected float curX, curY;
    float? askedWidth;
    float tallest;

    public float CurHeight => curY;
    public float MaxColumnHeightSeen => Math.Max(tallest, curY);
    public float ColumnWidth { get => askedWidth ?? listingRect.width; set => askedWidth = value; }

    public virtual void Begin(Rect rect)
    {
        listingRect = rect;
        if (askedWidth > rect.width) askedWidth = rect.width;
        curX = curY = tallest = 0f;
        Widgets.BeginGroup(rect);
    }

    public virtual void End() => Widgets.EndGroup();

    public void NewColumn()
    {
        tallest = MaxColumnHeightSeen;
        curX += ColumnWidth + ColumnSpacing;
        curY = 0f;
    }

    protected void NewColumnIfNeeded(float neededHeight)
    {
        if (!maxOneColumn && curY + neededHeight > listingRect.height) NewColumn();
    }

    public Rect GetRect(float height, float widthPct = 1f)
    {
        NewColumnIfNeeded(height);
        var row = new Rect(curX, curY, ColumnWidth * widthPct, height);
        curY += height;
        return row;
    }

    public void Gap(float gapHeight = DefaultGap) => curY += gapHeight;

    public void GapLine(float gapHeight = DefaultGap)
    {
        GUI.Fill(new Rect(curX, curY + gapHeight / 2f, ColumnWidth, 1f), new Color(1f, 1f, 1f, 0.4f));
        Gap(gapHeight);
    }

    public void Indent(float gapWidth = DefaultIndent) => curX += gapWidth;
    public void Outdent(float gapWidth = DefaultIndent) => curX -= gapWidth;
}

public partial class Listing_Standard : Listing
{
    readonly GameFont font = GameFont.Small;

    public Listing_Standard() { }
    public Listing_Standard(GameFont font) => this.font = font;

    public override void Begin(Rect rect)
    {
        base.Begin(rect);
        Text.Font = font;
    }

    public Rect Label(TaggedString label, float maxHeight = -1f, string? tooltip = null) => Row((string)label, maxHeight, tooltip == null ? default(TipSignal?) : new TipSignal(tooltip));
    public Rect Label(string label, float maxHeight = -1f, TipSignal? tipSignal = null) => Row(label, maxHeight, tipSignal);

    Rect Row(string label, float most, TipSignal? tip)
    {
        float needed = Text.CalcHeight(label, ColumnWidth);
        Rect row = GetRect(most >= 0f ? Math.Min(needed, most) : needed);
        Widgets.Label(row, label);
        if (tip is { } said) TooltipHandler.TipRegion(row, said);
        Gap(verticalSpacing);
        return row;
    }

    public void CheckboxLabeled(string label, ref bool checkOn, string? tooltip = null, float height = 0f, float labelPct = 1f)
    {
        Rect row = GetRect(height > 0f ? height : Text.CalcHeight(label, ColumnWidth * labelPct), labelPct);
        if (!string.IsNullOrEmpty(tooltip)) TooltipHandler.TipRegion(row, tooltip!);
        Widgets.CheckboxLabeled(row, label, ref checkOn);
        Gap(verticalSpacing);
    }

    public bool RadioButton(string label, bool active, float tabIn = 0f, string? tooltip = null, float? tooltipDelay = null)
    {
        Rect row = GetRect(Text.LineHeight);
        row = new Rect(row.x + tabIn, row.y, row.width - tabIn, row.height);
        if (!string.IsNullOrEmpty(tooltip)) TooltipHandler.TipRegion(row, tooltip!);
        bool chosen = Widgets.RadioButtonLabeled(row, label, active);
        Gap(verticalSpacing);
        return chosen;
    }

    public bool ButtonText(string label, string? highlightTag = null, float widthPct = 1f)
    {
        bool pressed = Widgets.ButtonText(GetRect(30f, widthPct), label);
        Gap(verticalSpacing);
        return pressed;
    }
}
