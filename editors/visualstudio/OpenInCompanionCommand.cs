namespace DThorga.EditorLink;

using System;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Commands;
using Microsoft.VisualStudio.Extensibility.Shell;

/// <summary>Tools, Open in D'thorga Companion: asks the server to open the caret's place in Companion (<c>dthorga.openInCompanion</c>).</summary>
[VisualStudioContribution]
internal sealed class OpenInCompanionCommand : Command
{
    private readonly ServerLink link;

    public OpenInCompanionCommand(ServerLink link)
    {
        this.link = link;
    }

    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.OpenInCompanion.DisplayName%")
    {
        Placements = [CommandPlacement.KnownPlacements.ToolsMenu],
        VisibleWhen = ActivationConstraint.ClientContext(ClientContextKey.Shell.ActiveEditorContentType, ".+"),
    };

    public override async Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken)
    {
        using var view = await context.GetActiveTextViewAsync(cancellationToken);
        string? problem = null;
        if (view is null)
        {
            problem = "Open in D'thorga Companion needs a file open in the editor.";
        }
        else if (!this.link.IsReady)
        {
            problem = "The D'thorga language server is not running: open an XML, JSON or Lua file of a D'thorga repository first. "
                + "The Output window's D'thorga Editor Link pane says why, if it did not start.";
        }
        else
        {
            var parameters = new JsonObject
            {
                ["command"] = "dthorga.openInCompanion",
                ["arguments"] = new JsonArray(FollowAlong.Place(view)),
            };
            JsonObject? answer = await this.link.RequestAsync("workspace/executeCommand", parameters, TimeSpan.FromSeconds(10));
            if (answer is null)
            {
                problem = "The D'thorga language server did not answer within 10 seconds.";
            }
            else if (answer["error"] is JsonObject error)
            {
                problem = "The D'thorga language server said: " + error["message"];
            }
        }

        if (problem is not null)
        {
            await this.link.LogAsync(problem);
            await this.Extensibility.Shell().ShowPromptAsync(problem, PromptOptions.OK, cancellationToken);
        }
    }
}
