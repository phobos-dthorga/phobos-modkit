namespace DThorga.EditorLink;

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Editor;
using Microsoft.VisualStudio.Extensibility.Shell;
using Microsoft.VisualStudio.RpcContracts.OpenDocument;
using Range = Microsoft.VisualStudio.RpcContracts.Utilities.Range;

/// <summary>A place in a file, as LSP counts it: line and character from 0.</summary>
internal sealed record Spot(Uri Uri, int Line, int Character, int EndCharacter = -1, string Text = "")
{
    public string FileName => Path.GetFileName(this.Uri.LocalPath);

    public JsonObject ToJson() => new() { ["uri"] = this.Uri.AbsoluteUri, ["line"] = this.Line, ["character"] = this.Character };

    /// <summary>A place from the server's <c>{uri, line, character, endCharacter, text}</c>, or null.</summary>
    public static Spot? FromHere(JsonNode? node)
    {
        if (node?["uri"]?.GetValue<string>() is not string uri || !Uri.TryCreate(uri, UriKind.Absolute, out Uri? parsed))
        {
            return null;
        }

        return new Spot(
            parsed,
            node["line"]?.GetValue<int>() ?? 0,
            node["character"]?.GetValue<int>() ?? 0,
            node["endCharacter"]?.GetValue<int>() ?? -1,
            node["text"]?.GetValue<string>() ?? string.Empty);
    }

    /// <summary>A place from an LSP <c>Location</c> or <c>LocationLink</c>, or null.</summary>
    public static Spot? FromLocation(JsonNode? node)
    {
        string? uri = node?["uri"]?.GetValue<string>() ?? node?["targetUri"]?.GetValue<string>();
        JsonNode? range = node?["range"] ?? node?["targetSelectionRange"] ?? node?["targetRange"];
        if (uri is null || !Uri.TryCreate(uri, UriKind.Absolute, out Uri? parsed))
        {
            return null;
        }

        return new Spot(
            parsed,
            range?["start"]?["line"]?.GetValue<int>() ?? 0,
            range?["start"]?["character"]?.GetValue<int>() ?? 0,
            range?["end"]?["line"]?.GetValue<int>() == range?["start"]?["line"]?.GetValue<int>() ? range?["end"]?["character"]?.GetValue<int>() ?? -1 : -1);
    }
}

/// <summary>
/// Every action the buttons run, in one place (docs/editors.md, "Buttons in Visual Studio"). VisualStudio.Extensibility (17.14)
/// has no way to run one of Visual Studio's own commands from an out-of-process extension, so going to a declaration, listing
/// every place, the file's outline and finding by name ask the language server (<c>textDocument/definition</c>,
/// <c>textDocument/references</c>, <c>textDocument/documentSymbol</c>, <c>workspace/symbol</c>) and open the place themselves.
/// </summary>
internal sealed class Navigator
{
    private const int BackKept = 50;
    private static readonly TimeSpan Answer = TimeSpan.FromSeconds(15);

    private readonly ServerLink link;
    private readonly VisualStudioExtensibility extensibility;
    private readonly object backLock = new();
    private readonly List<Spot> back = [];

    public Navigator(ServerLink link, VisualStudioExtensibility extensibility)
    {
        this.link = link;
        this.extensibility = extensibility;
    }

    /// <summary>Gets Visual Studio, for a window's own dialogs.</summary>
    public VisualStudioExtensibility Extensibility => this.extensibility;

    /// <summary>Raised when the caret has rested for half a second (FollowAlong), for the D'thorga: Here window.</summary>
    public event Action<Spot>? Settled;

    /// <summary>Gets or sets the caret's last place in any text view, kept by FollowAlong.</summary>
    public Spot? LastPlace { get; set; }

    internal static Spot PlaceOf(ITextViewSnapshot view)
    {
        TextPosition caret = view.Selection.InsertionPosition;
        int line = view.Document.GetLineNumberFromPosition(caret.Offset);
        int character = caret.Offset - view.Document.Lines[line].Text.Start.Offset;
        return new Spot(view.Uri, line, character);
    }

    public void RaiseSettled(Spot place) => this.Settled?.Invoke(place);

    /// <summary>The caret's place: the active text view's when there is one, else the last place the caret rested.</summary>
    public async Task<Spot?> CaretAsync(IClientContext? context, CancellationToken cancellationToken)
    {
        if (context is not null)
        {
            using ITextViewSnapshot? view = await context.GetActiveTextViewAsync(cancellationToken);
            if (view is not null)
            {
                return PlaceOf(view);
            }
        }

        return this.LastPlace;
    }

    /// <summary>Opens a file at a place, remembering where the caret was so Go back can return there.</summary>
    public async Task GoToAsync(Spot spot, CancellationToken cancellationToken, bool remember = true)
    {
        if (remember && this.LastPlace is Spot from && from != spot)
        {
            lock (this.backLock)
            {
                this.back.Add(from);
                if (this.back.Count > BackKept)
                {
                    this.back.RemoveAt(0);
                }
            }
        }

        int end = spot.EndCharacter >= spot.Character ? spot.EndCharacter : spot.Character;
        var range = new Range(spot.Line, spot.Character, spot.Line, end);
        var options = new OpenDocumentOptions(selection: range, ensureVisible: range, ensureVisibleOptions: null, isPreview: false, activate: true, logicalView: null, projectId: null, editorType: null);
        await this.extensibility.Documents().OpenTextDocumentAsync(spot.Uri, options, cancellationToken);
    }

    public async Task GoBackAsync(CancellationToken cancellationToken)
    {
        Spot? to = null;
        lock (this.backLock)
        {
            if (this.back.Count > 0)
            {
                to = this.back[^1];
                this.back.RemoveAt(this.back.Count - 1);
            }
        }

        if (to is null)
        {
            await this.SayAsync(
                "There is nowhere to go back to yet: Go back returns from a jump made with a D'thorga button. "
                + "Visual Studio's own View, Navigate Backward goes back from its own jumps.",
                cancellationToken);
            return;
        }

        await this.GoToAsync(to, cancellationToken, remember: false);
    }

    public async Task GoToDeclarationAsync(IClientContext? context, CancellationToken cancellationToken)
    {
        if (await this.ReadyPlaceAsync(context, cancellationToken) is not Spot place)
        {
            return;
        }

        JsonNode? answer = await this.AskAsync("textDocument/definition", Position(place), cancellationToken);
        List<Spot> found = Locations(answer);
        if (found.Count == 0)
        {
            await this.SayAsync("The kit knows no declaration for what is at the caret. Click on a Def's name, a translation key, a class "
                + "named in a Def, or a DefOf field, then try again.", cancellationToken);
            return;
        }

        await this.GoOrPickAsync(found, "Where it's declared", cancellationToken);
    }

    public async Task ShowNamedAsync(IClientContext? context, CancellationToken cancellationToken)
    {
        if (await this.ReadyPlaceAsync(context, cancellationToken) is not Spot place)
        {
            return;
        }

        JsonObject parameters = Position(place);
        parameters["context"] = new JsonObject { ["includeDeclaration"] = true };
        List<Spot> found = Locations(await this.AskAsync("textDocument/references", parameters, cancellationToken));
        if (found.Count == 0)
        {
            await this.SayAsync("The kit knows no place that names what is at the caret.", cancellationToken);
            return;
        }

        await this.PickPlaceAsync(found, $"Every place that names it ({found.Count})", cancellationToken);
    }

    public async Task ListFileAsync(IClientContext? context, CancellationToken cancellationToken)
    {
        if (await this.ReadyPlaceAsync(context, cancellationToken) is not Spot place)
        {
            return;
        }

        var parameters = new JsonObject { ["textDocument"] = new JsonObject { ["uri"] = place.Uri.AbsoluteUri } };
        JsonNode? answer = await this.AskAsync("textDocument/documentSymbol", parameters, cancellationToken);
        var rows = new List<PickRow>();
        if (answer is JsonArray symbols)
        {
            foreach (JsonNode? symbol in symbols)
            {
                AddSymbol(rows, symbol, place.Uri, 0, this, cancellationToken);
            }
        }

        if (rows.Count == 0)
        {
            await this.SayAsync("The kit lists what a Def file or a data file holds. For C# and other code, Visual Studio's own "
                + "Edit, Go To, Go To Member lists a file's members.", cancellationToken);
            return;
        }

        await PickDialog.ShowAsync(this.extensibility, $"What {place.FileName} holds", rows, cancellationToken);
    }

    public async Task FindByNameAsync(CancellationToken cancellationToken)
    {
        if (!await this.EnsureReadyAsync(cancellationToken))
        {
            return;
        }

        string? query = await this.extensibility.Shell().ShowPromptAsync(
            "Find a Def or method by name: type part of its name.", InputPromptOptions.Default with { Title = "D'thorga: find by name" }, cancellationToken);
        if (string.IsNullOrWhiteSpace(query))
        {
            return;
        }

        JsonNode? answer = await this.AskAsync("workspace/symbol", new JsonObject { ["query"] = query.Trim() }, cancellationToken);
        var rows = new List<PickRow>();
        if (answer is JsonArray symbols)
        {
            foreach (JsonNode? symbol in symbols.Take(200))
            {
                if (Spot.FromLocation(symbol?["location"]) is Spot spot)
                {
                    rows.Add(new PickRow(
                        symbol?["name"]?.GetValue<string>() ?? "?",
                        $"{spot.FileName}:{spot.Line + 1}  {symbol?["containerName"]?.GetValue<string>()}",
                        ct => this.GoToAsync(spot, ct)));
                }
            }
        }

        if (rows.Count == 0)
        {
            await this.SayAsync($"Nothing the kit knows of is named like \"{query.Trim()}\".", cancellationToken);
            return;
        }

        await PickDialog.ShowAsync(this.extensibility, $"Named like \"{query.Trim()}\" ({rows.Count})", rows, cancellationToken);
    }

    public async Task OpenInCompanionAsync(IClientContext? context, CancellationToken cancellationToken)
    {
        if (await this.ReadyPlaceAsync(context, cancellationToken) is not Spot place)
        {
            return;
        }

        var parameters = new JsonObject
        {
            ["command"] = "dthorga.openInCompanion",
            ["arguments"] = new JsonArray(place.ToJson()),
        };
        JsonObject? answer = await this.link.RequestAsync("workspace/executeCommand", parameters, TimeSpan.FromSeconds(10));
        if (answer is null)
        {
            await this.SayAsync("The D'thorga language server did not answer within 10 seconds.", cancellationToken);
        }
        else if (answer["error"] is JsonObject error)
        {
            await this.SayAsync("The D'thorga language server said: " + error["message"], cancellationToken);
        }
    }

    public async Task<bool> FollowAlongAsync(CancellationToken cancellationToken)
    {
        try
        {
            var value = await this.extensibility.Settings().ReadEffectiveValueAsync(SettingDefinitions.FollowAlong, cancellationToken);
            return value.ValueOrDefault(true);
        }
        catch (Microsoft.VisualStudio.Extensibility.Settings.SettingsReadException)
        {
            return true;
        }
    }

    public async Task ToggleFollowAlongAsync(CancellationToken cancellationToken)
    {
        bool now = !await this.FollowAlongAsync(cancellationToken);
        await this.extensibility.Settings().WriteAsync(
            batch => batch.WriteSetting(SettingDefinitions.FollowAlong, now),
            now ? "Turn D'thorga Follow along on" : "Turn D'thorga Follow along off",
            cancellationToken);
        await this.link.LogAsync(now ? "Follow along is on." : "Follow along is off.");
        await this.SayAsync(now
            ? "Follow along is on: D'thorga Companion shows the place the caret rests on."
            : "Follow along is off: D'thorga Companion no longer follows the caret.", cancellationToken);
    }

    public async Task ShowLogAsync(CancellationToken cancellationToken)
    {
        string[] lines = this.link.RecentLog;
        var rows = lines.Reverse().Select(line => new PickRow(line, string.Empty, null)).ToList();
        if (rows.Count == 0)
        {
            rows.Add(new PickRow("Nothing logged yet: the Editor Link starts with the first XML, JSON or Lua file opened.", string.Empty, null));
        }

        await PickDialog.ShowAsync(
            this.extensibility,
            "The Editor Link's log, newest first. The whole log is in View, Output, \"D'thorga Editor Link\".",
            rows,
            cancellationToken);
    }

    public async Task RestartAsync(CancellationToken cancellationToken)
    {
        if (this.link.Restart is not Func<Task<string>> restart)
        {
            await this.SayAsync("The Editor Link has not started yet in this session: open an XML, JSON or Lua file of a D'thorga "
                + "repository, and Visual Studio starts it.", cancellationToken);
            return;
        }

        await this.SayAsync(await restart(), cancellationToken);
    }

    public async Task ShowHereAsync(CancellationToken cancellationToken)
        => await this.extensibility.Shell().ShowToolWindowAsync<HereWindow>(activate: true, cancellationToken);

    public async Task ShowHandoffsAsync(CancellationToken cancellationToken)
        => await this.extensibility.Shell().ShowToolWindowAsync<HandoffsWindow>(activate: true, cancellationToken);

    /// <summary>The "What to do here" menu: every action, labelled, as one list of buttons.</summary>
    public async Task WhatToDoAsync(IClientContext? context, CancellationToken cancellationToken)
    {
        bool following = await this.FollowAlongAsync(cancellationToken);
        await PickDialog.ShowAsync(this.extensibility, "What to do here", this.Actions(context, following), cancellationToken);
    }

    /// <summary>Every action as a row, for the menu and the D'thorga: Here window.</summary>
    public List<PickRow> Actions(IClientContext? context, bool following) =>
    [
        new("Go to where it's declared", "Jump to the Def, key or class the name at the caret stands for", ct => this.GoToDeclarationAsync(context, ct)),
        new("Show every place that names it", "A list of every file and line, each a button", ct => this.ShowNamedAsync(context, ct)),
        new("Go back to where I was", "Back from the last jump made with a D'thorga button", this.GoBackAsync),
        new("Open in D'thorga Companion", "Companion's page for the thing at the caret", ct => this.OpenInCompanionAsync(context, ct)),
        new("List what this file holds", "The Defs and keys in this file, each a button", ct => this.ListFileAsync(context, ct)),
        new("Find a Def or method by name", "Type part of a name, then pick", this.FindByNameAsync),
        new("Show the D'thorga: Here window", "What the kit knows of the caret's place, all buttons", this.ShowHereAsync),
        new("Show the D'thorga: Handoffs window", "Work saved in Companion for a session to take", this.ShowHandoffsAsync),
        following
            ? new("Follow along is on: turn it off", "Companion stops following the caret", this.ToggleFollowAlongAsync)
            : new("Follow along is off: turn it on", "Companion shows the place the caret rests on", this.ToggleFollowAlongAsync),
        new("Show the Editor Link's log", "What the Editor Link and its server said", this.ShowLogAsync),
        new("Start the Editor Link again", "Stop the server and start it afresh", this.RestartAsync),
    ];

    /// <summary>Asks the server a question of our own; null when it is not running or did not answer.</summary>
    public async Task<JsonNode?> AskAsync(string method, JsonObject parameters, CancellationToken cancellationToken)
    {
        JsonObject? answer = await this.link.RequestAsync(method, parameters, Answer);
        if (answer is null)
        {
            await this.SayAsync("The D'thorga language server did not answer within 15 seconds. The first answer in a session can take "
                + "longer while it reads the repository: try again in a moment.", cancellationToken);
            return null;
        }

        if (answer["error"] is JsonObject error)
        {
            await this.link.LogAsync($"{method}: the server said {error["message"]}");
            return null;
        }

        return answer["result"];
    }

    public async Task SayAsync(string words, CancellationToken cancellationToken)
    {
        await this.link.LogAsync(words);
        await this.extensibility.Shell().ShowPromptAsync(words, PromptOptions.OK with { Title = "D'thorga Editor Link" }, cancellationToken);
    }

    private static JsonObject Position(Spot place) => new()
    {
        ["textDocument"] = new JsonObject { ["uri"] = place.Uri.AbsoluteUri },
        ["position"] = new JsonObject { ["line"] = place.Line, ["character"] = place.Character },
    };

    private static List<Spot> Locations(JsonNode? answer)
    {
        var found = new List<Spot>();
        if (answer is JsonArray many)
        {
            found.AddRange(many.Select(Spot.FromLocation).OfType<Spot>());
        }
        else if (Spot.FromLocation(answer) is Spot one)
        {
            found.Add(one);
        }

        return found;
    }

    private static void AddSymbol(List<PickRow> rows, JsonNode? symbol, Uri uri, int depth, Navigator navigator, CancellationToken cancellationToken)
    {
        if (symbol is null || rows.Count >= 500)
        {
            return;
        }

        // A DocumentSymbol (selectionRange, children) or a SymbolInformation (location).
        Spot? spot = symbol["selectionRange"] is JsonNode selection
            ? Spot.FromLocation(new JsonObject { ["uri"] = uri.AbsoluteUri, ["range"] = selection.DeepClone() })
            : Spot.FromLocation(symbol["location"]);
        if (spot is not null)
        {
            string indent = new(' ', depth * 4);
            rows.Add(new PickRow(
                indent + (symbol["name"]?.GetValue<string>() ?? "?"),
                $"{indent}line {spot.Line + 1}  {symbol["detail"]?.GetValue<string>()}",
                ct => navigator.GoToAsync(spot, ct)));
        }

        if (symbol["children"] is JsonArray children)
        {
            foreach (JsonNode? child in children)
            {
                AddSymbol(rows, child, uri, depth + 1, navigator, cancellationToken);
            }
        }
    }

    private async Task<bool> EnsureReadyAsync(CancellationToken cancellationToken)
    {
        if (this.link.IsReady)
        {
            return true;
        }

        await this.SayAsync("The D'thorga language server is not running: open an XML, JSON or Lua file of a D'thorga repository first, "
            + "and Visual Studio starts it. The log button says why, if it did not start.", cancellationToken);
        return false;
    }

    private async Task<Spot?> ReadyPlaceAsync(IClientContext? context, CancellationToken cancellationToken)
    {
        if (!await this.EnsureReadyAsync(cancellationToken))
        {
            return null;
        }

        Spot? place = await this.CaretAsync(context, cancellationToken);
        if (place is null)
        {
            await this.SayAsync("Open a file and click on a Def, a key or a method first.", cancellationToken);
        }

        return place;
    }

    private async Task GoOrPickAsync(List<Spot> found, string heading, CancellationToken cancellationToken)
    {
        if (found.Count == 1)
        {
            await this.GoToAsync(found[0], cancellationToken);
            return;
        }

        await this.PickPlaceAsync(found, heading, cancellationToken);
    }

    private async Task PickPlaceAsync(List<Spot> found, string heading, CancellationToken cancellationToken)
    {
        var rows = found.Take(500).Select(spot => new PickRow(
            $"{spot.FileName}:{spot.Line + 1}",
            spot.Uri.LocalPath,
            ct => this.GoToAsync(spot, ct))).ToList();
        await PickDialog.ShowAsync(this.extensibility, heading, rows, cancellationToken);
    }
}
