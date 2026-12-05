namespace DThorga.EditorLink;

using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Settings;

/// <summary>The four settings every D'thorga add-on has (docs/editors.md): Tools, Options, D'thorga Editor Link.</summary>
internal static class SettingDefinitions
{
    [VisualStudioContribution]
    internal static SettingCategory Category { get; } = new("dthorgaEditorLink", "%DThorgaEditorLink.Settings.Category.DisplayName%")
    {
        Description = "%DThorgaEditorLink.Settings.Category.Description%",
    };

    [VisualStudioContribution]
    internal static Setting.String Python { get; } = new("python", "%DThorgaEditorLink.Settings.Python.DisplayName%", Category, defaultValue: string.Empty)
    {
        Description = "%DThorgaEditorLink.Settings.Python.Description%",
    };

    [VisualStudioContribution]
    internal static Setting.String KitFolder { get; } = new("kitFolder", "%DThorgaEditorLink.Settings.KitFolder.DisplayName%", Category, defaultValue: string.Empty)
    {
        Description = "%DThorgaEditorLink.Settings.KitFolder.Description%",
    };

    [VisualStudioContribution]
    internal static Setting.String Game { get; } = new("game", "%DThorgaEditorLink.Settings.Game.DisplayName%", Category, defaultValue: string.Empty)
    {
        Description = "%DThorgaEditorLink.Settings.Game.Description%",
    };

    [VisualStudioContribution]
    internal static Setting.Boolean FollowAlong { get; } = new("followAlong", "%DThorgaEditorLink.Settings.FollowAlong.DisplayName%", Category, defaultValue: true)
    {
        Description = "%DThorgaEditorLink.Settings.FollowAlong.Description%",
    };
}
