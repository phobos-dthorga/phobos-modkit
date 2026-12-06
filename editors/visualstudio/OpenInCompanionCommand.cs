namespace DThorga.EditorLink;

using System;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Commands;

/// <summary>Open in D'thorga Companion: asks the server to open the caret's place in Companion (<c>dthorga.openInCompanion</c>).</summary>
[VisualStudioContribution]
internal sealed class OpenInCompanionCommand : Command
{
    private readonly Navigator navigator;

    public OpenInCompanionCommand(Navigator navigator)
    {
        this.navigator = navigator;
    }

    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.OpenInCompanion.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.OpenInCompanion.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.OpenWebSite, IconSettings.IconAndText),
        Placements = [CommandPlacement.KnownPlacements.ToolsMenu, CommandPlacement.VsctParent(new Guid("{d309f791-903f-11d0-9efc-00a0c911004f}"), id: 0x02B1, priority: 0x0404)],
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken)
        => this.navigator.OpenInCompanionAsync(context, cancellationToken);
}
