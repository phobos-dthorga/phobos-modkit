namespace DThorga.EditorLink;

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.Serialization;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Commands;
using Microsoft.VisualStudio.Extensibility.ToolWindows;
using Microsoft.VisualStudio.Extensibility.UI;
using Microsoft.VisualStudio.RpcContracts.RemoteUI;

/// <summary>One part of the D'thorga: Here window: a heading, a line of words, and its buttons.</summary>
[DataContract]
internal sealed class HereSection
{
    public HereSection(string title, string detail, IReadOnlyList<PickRow> rows)
    {
        this.Title = title;
        this.Detail = detail;
        this.Rows = new ObservableList<PickRow>(rows);
    }

    [DataMember]
    public string Title { get; }

    [DataMember]
    public string Detail { get; }

    [DataMember]
    public bool HasDetail => this.Detail.Length > 0;

    [DataMember]
    public ObservableList<PickRow> Rows { get; }
}

/// <summary>
/// What the D'thorga: Here window shows: the server's <c>dthorga/here</c> answer for the place the caret rested on, laid out as
/// buttons, as VS Code's side panel does (editors/vscode/src/here.ts). Nothing is worked out here but the layout.
/// </summary>
[DataContract]
internal sealed class HereData : NotifyPropertyChangedObject
{
    private static readonly TimeSpan Answer = TimeSpan.FromSeconds(20);

    private readonly ServerLink link;
    private readonly Navigator navigator;
    private string status = "Click on a Def, a key or a method in a file.";
    private ObservableList<HereSection> sections = [];
    private int asked;

    public HereData(ServerLink link, Navigator navigator)
    {
        this.link = link;
        this.navigator = navigator;
    }

    [DataMember]
    public string Status
    {
        get => this.status;
        private set => this.SetProperty(ref this.status, value);
    }

    [DataMember]
    public ObservableList<HereSection> Sections
    {
        get => this.sections;
        private set => this.SetProperty(ref this.sections, value);
    }

    /// <summary>Asks the server about a place and lays out its answer; an older answer that arrives late is dropped.</summary>
    public async Task ShowAsync(Spot? place)
    {
        int mine = Interlocked.Increment(ref this.asked);
        bool following = await this.navigator.FollowAlongAsync(CancellationToken.None);
        if (!this.link.IsReady)
        {
            this.Lay(mine, "The Editor Link is not running yet: open an XML, JSON or Lua file of a D'thorga repository, and Visual Studio starts it.", [], following);
            return;
        }

        if (place is null)
        {
            this.Lay(mine, "Open a file, then click on a Def, a key or a method.", [], following);
            return;
        }

        this.Status = $"Asking about {place.FileName}, line {place.Line + 1}…";
        JsonObject? answer = await this.link.RequestAsync("dthorga/here", place.ToJson(), Answer);
        if (mine != Volatile.Read(ref this.asked))
        {
            return;
        }

        if (answer is null)
        {
            this.Lay(mine, "The server did not answer yet: the first answer in a session takes a few seconds while it reads the repository.", [], following);
            return;
        }

        if (answer["error"] is JsonObject error)
        {
            this.Lay(mine, "The server said: " + error["message"], [], following);
            return;
        }

        this.Lay(mine, null, this.Read(answer["result"] as JsonObject, place), following);
    }

    /// <summary>Gives every row that does something its button.</summary>
    internal static void Arm(IEnumerable<HereSection> sections)
    {
        foreach (PickRow row in sections.SelectMany(section => section.Rows))
        {
            if (row.Run is Func<CancellationToken, Task> run)
            {
                row.Press = new AsyncCommand((_, ct) => run(ct));
            }
        }
    }

    private static string Plural(int count, string one) => $"{count} {one}{(count == 1 ? string.Empty : "s")}";

    private List<HereSection> Read(JsonObject? here, Spot place)
    {
        var sections = new List<HereSection>();
        if (here is null || here["outside"]?.GetValue<bool>() == true)
        {
            sections.Add(new HereSection("This file is not in a folder the Editor Link has open.", string.Empty, []));
            return sections;
        }

        string? address = here["address"]?.GetValue<string>();
        PickRow? companion = address is null ? null
            : new PickRow("Open it in D'thorga Companion", "Companion's page for it", ct => this.navigator.OpenInCompanionAsync(null, ct));

        // The thing that holds the line, and the name at the caret.
        var at = new List<PickRow>();
        if (here["thing"] is JsonObject thing)
        {
            Spot? start = Spot.FromHere(thing["at"]);
            at.Add(new PickRow(
                thing["name"]?.GetValue<string>() ?? "?",
                (thing["kind"]?.GetValue<string>() ?? string.Empty) + (start is null ? string.Empty : ": click to go to where it starts"),
                start is null ? null : ct => this.navigator.GoToAsync(start, ct)));
        }

        if (here["name"] is JsonObject name && name["text"]?.GetValue<string>() is string text && text != here["thing"]?["name"]?.GetValue<string>())
        {
            string words = name["words"]?.GetValue<string>() ?? name["kind"]?.GetValue<string>() ?? string.Empty;
            at.Add(new PickRow($"“{text}”", words, null));
        }

        if (companion is not null)
        {
            at.Add(companion);
        }

        if (at.Count == 0)
        {
            sections.Add(new HereSection("Nothing the kit knows of is at the caret", "Click on a Def, a key or a method.", []));
        }
        else
        {
            sections.Add(new HereSection($"At {place.FileName}, line {place.Line + 1}", string.Empty, at));
        }

        // Where it's declared, and the other places that name it.
        List<Spot> declared = (here["declared"] as JsonArray ?? []).Select(Spot.FromHere).OfType<Spot>().ToList();
        if (declared.Count > 0)
        {
            sections.Add(new HereSection("Where it's declared", string.Empty, declared.Select(this.PlaceRow).ToList()));
        }

        List<Spot> named = (here["named"] as JsonArray ?? []).Select(Spot.FromHere).OfType<Spot>().ToList();
        int more = here["namedMore"]?.GetValue<int>() ?? 0;
        if (named.Count > 0)
        {
            List<PickRow> rows = named.Select(this.PlaceRow).ToList();
            if (more > 0)
            {
                rows.Add(new PickRow($"… and {more} more: show them all", "Every place that names it, in a list", ct => this.navigator.ShowNamedAsync(null, ct)));
            }

            sections.Add(new HereSection($"Named in {Plural(named.Count + more, "other place")}", string.Empty, rows));
        }

        if (here["counted"]?.GetValue<string>() is string counted && counted.Length > 0)
        {
            sections.Add(new HereSection("Connections", counted, []));
        }

        // Its history: each commit opens Companion's page for it.
        if (here["history"] is JsonArray history && history.Count > 0)
        {
            var commits = history.Select(commit => new PickRow(
                $"{commit?["date"]?.GetValue<string>()}  {commit?["why"]?.GetValue<string>()}",
                (commit?["hash"]?.GetValue<string>() ?? string.Empty) + (commit?["entry"]?.GetValue<bool>() == true ? " · a changelog entry" : string.Empty)
                    + (address is null ? string.Empty : " · click: open its history in D'thorga Companion"),
                address is null ? null : ct => this.navigator.OpenInCompanionAsync(null, ct))).ToList();
            string count = history.Count + (here["historyMore"]?.GetValue<bool>() == true ? "+" : string.Empty);
            sections.Add(new HereSection($"Changed in {count} commit{(count == "1" ? string.Empty : "s")}", string.Empty, commits));
        }

        return sections;
    }

    private PickRow PlaceRow(Spot spot) => new(
        $"{spot.FileName}:{spot.Line + 1}",
        spot.Text.Length > 0 ? spot.Text : spot.Uri.LocalPath,
        ct => this.navigator.GoToAsync(spot, ct));

    private void Lay(int mine, string? status, List<HereSection> sections, bool following)
    {
        if (mine != Volatile.Read(ref this.asked))
        {
            return;
        }

        sections.Add(new HereSection("Things to do", string.Empty, this.navigator.Actions(null, following)));
        Arm(sections);
        this.Status = status ?? string.Empty;
        this.Sections = new ObservableList<HereSection>(sections);
    }
}

/// <summary>A window's content: <c>HereControl.xaml</c> (a status line and sections of buttons) bound to <see cref="HereData"/> or
/// <see cref="HandoffsData"/>.</summary>
internal sealed class HereControl : RemoteUserControl
{
    public HereControl(NotifyPropertyChangedObject data)
        : base(data)
    {
    }
}

/// <summary>The D'thorga: Here window: what the kit knows of the caret's place, every row a button. It follows the caret.</summary>
[VisualStudioContribution]
internal sealed class HereWindow : ToolWindow
{
    private readonly ServerLink link;
    private readonly Navigator navigator;
    private HereData? data;

    public HereWindow(ServerLink link, Navigator navigator)
    {
        this.link = link;
        this.navigator = navigator;
        this.Title = "D'thorga: Here";
    }

    public override ToolWindowConfiguration ToolWindowConfiguration => new()
    {
        Placement = ToolWindowPlacement.DocumentWell,
        DockDirection = Dock.Right,
        Toolbar = new ToolWindowToolbar(Toolbar),
    };

    [VisualStudioContribution]
    private static ToolbarConfiguration Toolbar => new("%DThorgaEditorLink.HereToolbar.DisplayName%")
    {
        Children =
        [
            ToolbarChild.Command<WhatToDoCommand>(),
            ToolbarChild.Command<OpenInCompanionCommand>(),
            ToolbarChild.Command<FollowAlongCommand>(),
            ToolbarChild.Command<ShowLogCommand>(),
        ],
    };

    public override Task InitializeAsync(CancellationToken cancellationToken)
    {
        this.data = new HereData(this.link, this.navigator);
        this.navigator.Settled += this.OnSettled;
        _ = this.data.ShowAsync(this.navigator.LastPlace);
        return Task.CompletedTask;
    }

    public override Task<IRemoteUserControl> GetContentAsync(CancellationToken cancellationToken)
        => Task.FromResult<IRemoteUserControl>(new HereControl(this.data!));

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            this.navigator.Settled -= this.OnSettled;
        }

        base.Dispose(disposing);
    }

    private void OnSettled(Spot place) => _ = this.data?.ShowAsync(place);
}
