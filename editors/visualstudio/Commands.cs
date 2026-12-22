namespace DThorga.EditorLink;

using System;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Commands;

/// <summary>
/// Where the buttons go (docs/editors.md, "Buttons in Visual Studio"): the D'thorga toolbar (View, Toolbars, D'thorga), a
/// D'thorga menu under Extensions, and the editor's right-click menu: Visual Studio's main menu set
/// (guidSHLMainMenu, d309f791-...), group 0x02B1 (IDG_VS_CODEWIN_NAVIGATETOLOCATION, vsshlids.h), beside Go To Definition. No keyboard shortcuts: the owner chose easier keys for
/// Companion and VS Code only.
/// </summary>
internal static class Places
{
    [VisualStudioContribution]
    public static ToolbarConfiguration Toolbar => new("%DThorgaEditorLink.Toolbar.DisplayName%")
    {
        Children =
        [
            ToolbarChild.Command<WhatToDoCommand>(),
            ToolbarChild.Command<ShowHereCommand>(),
            ToolbarChild.Command<ShowHandoffsCommand>(),
            ToolbarChild.Separator,
            ToolbarChild.Command<GoToDeclarationCommand>(),
            ToolbarChild.Command<ShowNamedCommand>(),
            ToolbarChild.Command<GoBackCommand>(),
            ToolbarChild.Command<OpenInCompanionCommand>(),
            ToolbarChild.Separator,
            ToolbarChild.Command<ListFileCommand>(),
            ToolbarChild.Command<FindByNameCommand>(),
            ToolbarChild.Command<FollowAlongCommand>(),
        ],
    };

    [VisualStudioContribution]
    public static MenuConfiguration Menu => new("%DThorgaEditorLink.Menu.DisplayName%")
    {
        Placements = [CommandPlacement.KnownPlacements.ExtensionsMenu],
        Children =
        [
            MenuChild.Command<WhatToDoCommand>(),
            MenuChild.Command<ShowHereCommand>(),
            MenuChild.Command<ShowHandoffsCommand>(),
            MenuChild.Separator,
            MenuChild.Command<GoToDeclarationCommand>(),
            MenuChild.Command<ShowNamedCommand>(),
            MenuChild.Command<GoBackCommand>(),
            MenuChild.Command<OpenInCompanionCommand>(),
            MenuChild.Command<ListFileCommand>(),
            MenuChild.Command<FindByNameCommand>(),
            MenuChild.Separator,
            MenuChild.Command<FollowAlongCommand>(),
            MenuChild.Command<ShowLogCommand>(),
            MenuChild.Command<RestartCommand>(),
        ],
    };
}

/// <summary>What to do here: every action as one list of labelled buttons.</summary>
[VisualStudioContribution]
internal sealed class WhatToDoCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.WhatToDo.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.WhatToDo.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.NavigateMenu, IconSettings.IconAndText),
        Placements = [CommandPlacement.VsctParent(new Guid("{d309f791-903f-11d0-9efc-00a0c911004f}"), id: 0x02B1, priority: 0x0400)],
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.WhatToDoAsync(context, cancellationToken);
}

/// <summary>Go to where it's declared, from the server's <c>textDocument/definition</c>.</summary>
[VisualStudioContribution]
internal sealed class GoToDeclarationCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.GoToDeclaration.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.GoToDeclaration.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.GoToDefinition, IconSettings.IconAndText),
        Placements = [CommandPlacement.VsctParent(new Guid("{d309f791-903f-11d0-9efc-00a0c911004f}"), id: 0x02B1, priority: 0x0401)],
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.GoToDeclarationAsync(context, cancellationToken);
}

/// <summary>Show every place that names it, from the server's <c>textDocument/references</c>.</summary>
[VisualStudioContribution]
internal sealed class ShowNamedCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.ShowNamed.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.ShowNamed.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.ShowReferencedElements, IconSettings.IconAndText),
        Placements = [CommandPlacement.VsctParent(new Guid("{d309f791-903f-11d0-9efc-00a0c911004f}"), id: 0x02B1, priority: 0x0402)],
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.ShowNamedAsync(context, cancellationToken);
}

/// <summary>Go back to where I was: undoes the last jump a D'thorga button made.</summary>
[VisualStudioContribution]
internal sealed class GoBackCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.GoBack.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.GoBack.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.Backwards, IconSettings.IconAndText),
        Placements = [CommandPlacement.VsctParent(new Guid("{d309f791-903f-11d0-9efc-00a0c911004f}"), id: 0x02B1, priority: 0x0403)],
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.GoBackAsync(cancellationToken);
}

/// <summary>List what this file holds, from the server's <c>textDocument/documentSymbol</c>.</summary>
[VisualStudioContribution]
internal sealed class ListFileCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.ListFile.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.ListFile.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.DocumentOutline, IconSettings.IconAndText),
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.ListFileAsync(context, cancellationToken);
}

/// <summary>Find a Def or method by name, from the server's <c>workspace/symbol</c>.</summary>
[VisualStudioContribution]
internal sealed class FindByNameCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.FindByName.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.FindByName.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.Search, IconSettings.IconAndText),
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.FindByNameAsync(cancellationToken);
}

/// <summary>Turn Follow along on or off (the Follow along setting).</summary>
[VisualStudioContribution]
internal sealed class FollowAlongCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.FollowAlong.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.FollowAlong.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.Visible, IconSettings.IconAndText),
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.ToggleFollowAlongAsync(cancellationToken);
}

/// <summary>Show the Editor Link's log: its last lines in a dialog (Visual Studio offers no way to bring the Output pane forward).</summary>
[VisualStudioContribution]
internal sealed class ShowLogCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.ShowLog.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.ShowLog.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.Output, IconSettings.IconAndText),
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.ShowLogAsync(cancellationToken);
}

/// <summary>Start the Editor Link again: stops the server and lets Visual Studio start it afresh.</summary>
[VisualStudioContribution]
internal sealed class RestartCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.Restart.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.Restart.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.Restart, IconSettings.IconAndText),
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.RestartAsync(cancellationToken);
}

/// <summary>Show the D'thorga: Here window.</summary>
[VisualStudioContribution]
internal sealed class ShowHereCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.ShowHere.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.ShowHere.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.ToolWindow, IconSettings.IconAndText),
        Placements = [CommandPlacement.KnownPlacements.ViewOtherWindowsMenu],
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.ShowHereAsync(cancellationToken);
}
