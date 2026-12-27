namespace DThorga.EditorLink;

using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Globalization;
using System.IO;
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

/// <summary>One handoff as the server sends it; <c>Give</c> is the prompt with its first line, telling the session to take it.</summary>
internal sealed record Handoff(
    string Id, string Repository, string Slice, string Name, string Mode, string[] Stops, string Give, string Queued, string? TakenBy, string? TakenAt)
{
    public static Handoff? From(JsonNode? node)
    {
        if (node is null || Text(node, "id") is not { Length: > 0 } id)
        {
            return null;
        }

        return new Handoff(
            id,
            Text(node, "repository"),
            Text(node, "slice"),
            Text(node, "name"),
            Text(node, "mode"),
            (node["stops"] as JsonArray ?? []).Select(stop => stop?.GetValue<string>() ?? string.Empty).ToArray(),
            Text(node, "give"),
            Text(node, "queued"),
            node["taken"]?["by"]?.GetValue<string>(),
            node["taken"]?["time"]?.GetValue<string>());
    }

    private static string Text(JsonNode node, string key) => node[key]?.GetValue<string>() ?? string.Empty;
}

/// <summary>
/// What the D'thorga: Handoffs window shows (docs/editors.md, "Handoffs"): the handoffs D'thorga Companion's Designs page saved
/// for a session, each with its buttons. The language server reads the queue and marks one taken; this only watches its folder.
/// Nothing here sends a prompt or types one. Since kit 1.340.0 the open screen notes follow the handoffs, each with Copy and Read.
/// </summary>
[DataContract]
internal sealed class HandoffsData : NotifyPropertyChangedObject, IDisposable
{
    /// <summary>Who Mark taken says took it: the owner's card ho-ide-taken-by, a fixed name and one click.</summary>
    private const string TakenBy = "the owner, in Visual Studio";
    private const int TakenShown = 10;
    private const int MethodNotFound = -32601;
    private static readonly TimeSpan Answer = TimeSpan.FromSeconds(20);
    private static readonly TimeSpan Settle = TimeSpan.FromMilliseconds(250);

    private readonly ServerLink link;
    private readonly Navigator navigator;
    private readonly object watchLock = new();
    private string status = "Reading the handoffs…";
    private ObservableList<HereSection> sections = [];
    private FileSystemWatcher? watcher;
    private string watching = string.Empty;
    private int asked;
    private int changes;
    private bool disposed;

    public HandoffsData(ServerLink link, Navigator navigator)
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

    /// <summary>Asks the server for the queue and lays it out; an older answer that arrives late is dropped.</summary>
    public async Task ShowAsync()
    {
        int mine = Interlocked.Increment(ref this.asked);
        if (!this.link.IsReady)
        {
            this.Lay(mine, "The Editor Link is not running yet: open an XML, JSON or Lua file of a D'thorga repository, and Visual Studio starts it.", []);
            return;
        }

        JsonObject? answer;
        try
        {
            answer = await this.link.RequestAsync("dthorga/handoffs", new JsonObject(), Answer);
        }
        catch (Exception e) when (e is OperationCanceledException or IOException or ObjectDisposedException)
        {
            answer = null;
        }

        if (answer?["result"] is JsonObject queue)
        {
            List<HereSection> notes = await this.NotesAsync();
            this.Watch(queue["folder"]?.GetValue<string>());
            this.Lay(mine, string.Empty, [.. this.Read(queue), .. notes]);
        }
        else if (answer?["error"] is JsonObject error)
        {
            await this.link.LogAsync($"dthorga/handoffs: the server said {error["message"]}");
            this.Lay(
                mine,
                error["code"]?.GetValue<int>() == MethodNotFound
                    ? "The tool kit in use is older than 1.306.0, so it can't read the handoffs."
                    : "The handoffs could not be read: the log says why.",
                []);
        }
        else
        {
            this.Lay(mine, "The server did not answer: press Look for handoffs again.", []);
        }
    }

    public void Dispose()
    {
        lock (this.watchLock)
        {
            this.disposed = true;
            this.watcher?.Dispose();
            this.watcher = null;
        }
    }

    /// <summary>How long ago a time was, in words.</summary>
    private static string Ago(string? time)
    {
        if (!DateTimeOffset.TryParse(time, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out DateTimeOffset then))
        {
            return time ?? string.Empty;
        }

        TimeSpan since = DateTimeOffset.UtcNow - then;
        return since.TotalMinutes < 1 ? "just now"
            : since.TotalHours < 1 ? $"{(int)since.TotalMinutes} min ago"
            : since.TotalHours < 48 ? $"{(int)since.TotalHours} h ago"
            : $"{(int)since.TotalDays} days ago";
    }

    /// <summary>The open screen notes, each with its buttons; none from a kit older than 1.340.0, or when they can't be read.</summary>
    private async Task<List<HereSection>> NotesAsync()
    {
        JsonObject? answer;
        try
        {
            answer = await this.link.RequestAsync("dthorga/notes", new JsonObject(), Answer);
        }
        catch (Exception e) when (e is OperationCanceledException or IOException or ObjectDisposedException)
        {
            return [];
        }

        var sections = new List<HereSection>();
        foreach (JsonNode note in (answer?["result"]?["notes"] as JsonArray ?? []).OfType<JsonNode>())
        {
            string id = note["id"]?.GetValue<string>() ?? string.Empty;
            string give = note["give"]?.GetValue<string>() ?? string.Empty;
            string words = string.Join(' ', (note["words"]?.GetValue<string>() ?? string.Empty).Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
            string page = note["page"]?.GetValue<string>() ?? string.Empty;
            string detail = $"{page} · {Ago(note["time"]?.GetValue<string>())}";
            if (note["mayChange"] is JsonObject mark)
            {
                detail += $"\nMay change, in {mark["repository"]}: " + string.Join(", ", (mark["files"] as JsonArray ?? []).Select(file => file?.GetValue<string>()));
            }

            sections.Add(new HereSection($"Screen note: {(words.Length > 0 ? words : page)}", detail,
            [
                new("Copy", "The note as words for a session, to paste into one", ct => this.CopyTextAsync("the note", "paste it into a session.", give, ct)),
                new("Read the note", "What a session is given, as a Markdown file", ct => this.ReadTextAsync("note-" + id, give, ct)),
            ]));
        }

        return sections;
    }

    private List<HereSection> Read(JsonObject queue)
    {
        List<Handoff> all = (queue["handoffs"] as JsonArray ?? []).Select(Handoff.From).OfType<Handoff>().ToList();
        var sections = new List<HereSection>();
        foreach (Handoff handoff in all.Where(h => h.TakenBy is null))
        {
            string detail = $"{handoff.Repository} · {handoff.Mode}{(handoff.Stops.Length > 0 ? ", with a warning" : string.Empty)} · {Ago(handoff.Queued)}";
            if (handoff.Stops.Length > 0)
            {
                detail += "\nStill waiting on: " + string.Join("; ", handoff.Stops);
            }

            sections.Add(new HereSection($"{handoff.Slice}: {handoff.Name}", detail,
            [
                new("Copy", "The prompt, to paste into a session, which then marks it taken", ct => this.CopyAsync(handoff, ct)),
                new("Read the prompt", "As a Markdown file, before you give it", ct => this.ReadPromptAsync(handoff, ct)),
                new("Open the record at its rows", "The design this work follows", ct => this.OpenRecordAsync(handoff, ct)),
                new("Mark taken", $"Takes it off this list, as \"{TakenBy}\"", ct => this.TakeAsync(handoff, ct)),
            ]));
        }

        if (sections.Count == 0)
        {
            sections.Add(new HereSection("Nothing queued", "Hand off on D'thorga Companion's Designs page saves one here.", []));
        }

        List<PickRow> taken = all.Where(h => h.TakenBy is not null)
            .OrderByDescending(h => h.TakenAt, StringComparer.Ordinal)
            .Take(TakenShown)
            .Select(h => new PickRow($"{h.Slice}: {h.Name}", $"{h.TakenBy} · {Ago(h.TakenAt)}", null))
            .ToList();
        if (taken.Count > 0)
        {
            sections.Add(new HereSection("Taken", string.Empty,
            [
                new($"Show the last {taken.Count} taken", "Each, and who took it", ct => PickDialog.ShowAsync(this.navigator.Extensibility, "Handoffs taken", taken, ct)),
            ]));
        }

        if (queue["unread"] is JsonArray { Count: > 0 } unread)
        {
            sections.Add(new HereSection("Files that could not be read", string.Empty, unread.Select(file => new PickRow(
                file?["file"]?.GetValue<string>() ?? "?", file?["why"]?.GetValue<string>() ?? string.Empty, null)).ToList()));
        }

        return sections;
    }

    private Task CopyAsync(Handoff handoff, CancellationToken cancellationToken)
        => this.CopyTextAsync($"{handoff.Slice}'s prompt", "paste it into a session, which marks it taken.", handoff.Give, cancellationToken);

    private async Task CopyTextAsync(string what, string then, string text, CancellationToken cancellationToken)
    {
        try
        {
            await Clipboard.SetTextAsync(text, cancellationToken);
            this.Status = $"Copied {what}: {then}";
        }
        catch (Win32Exception e)
        {
            this.Status = $"Not copied, as another program is using the clipboard ({e.Message}). Try again, or use Read.";
        }
    }

    /// <summary>Opens the prompt as a read-only Markdown file in the temporary folder: Visual Studio's editor needs a file.</summary>
    private Task ReadPromptAsync(Handoff handoff, CancellationToken cancellationToken)
        => this.ReadTextAsync(handoff.Id, handoff.Give, cancellationToken);

    private async Task ReadTextAsync(string name, string text, CancellationToken cancellationToken)
    {
        string file = Path.Combine(Path.GetTempPath(), "dthorga-handoffs", name + ".md");
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(file)!);
            if (File.Exists(file))
            {
                File.SetAttributes(file, FileAttributes.Normal);
            }

            await File.WriteAllTextAsync(file, text, cancellationToken);
            File.SetAttributes(file, FileAttributes.ReadOnly);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            this.Status = "It could not be opened: " + e.Message;
            return;
        }

        await this.navigator.GoToAsync(new Spot(new Uri(file), 0, 0), cancellationToken);
    }

    private async Task OpenRecordAsync(Handoff handoff, CancellationToken cancellationToken)
    {
        JsonNode? said = await this.navigator.AskAsync("dthorga/handoffRecord", new JsonObject { ["id"] = handoff.Id }, cancellationToken);
        if (said is null)
        {
            return;
        }

        if (said["ok"]?.GetValue<bool>() != true)
        {
            this.Status = said["refusal"]?.GetValue<string>() ?? "The record could not be found.";
            return;
        }

        var places = (said["places"] as JsonArray ?? []).Select(place => (Row: place?["row"]?.GetValue<string>() ?? "?", Spot: Spot.FromHere(place)))
            .Where(place => place.Spot is not null).ToList();
        if (places.Count == 1)
        {
            await this.navigator.GoToAsync(places[0].Spot!, cancellationToken);
        }
        else if (places.Count > 1)
        {
            var rows = places.Select(place => new PickRow(
                $"{place.Row}  {place.Spot!.FileName}:{place.Spot.Line + 1}", place.Spot.Text, ct => this.navigator.GoToAsync(place.Spot, ct))).ToList();
            await PickDialog.ShowAsync(this.navigator.Extensibility, $"{handoff.Slice}'s rows", rows, cancellationToken);
        }
        else if (said["records"]?[0]?["uri"]?.GetValue<string>() is string uri)
        {
            this.Status = $"{handoff.Slice}'s rows were not found in its record, so it opens at the top.";
            await this.navigator.GoToAsync(new Spot(new Uri(uri), 0, 0), cancellationToken);
        }
    }

    private async Task TakeAsync(Handoff handoff, CancellationToken cancellationToken)
    {
        var parameters = new JsonObject { ["id"] = handoff.Id, ["by"] = TakenBy };
        JsonNode? said = await this.navigator.AskAsync("dthorga/takeHandoff", parameters, cancellationToken);
        await this.ShowAsync();
        if (said is not null)
        {
            this.Status = said["ok"]?.GetValue<bool>() == true
                ? $"{handoff.Slice}'s handoff is marked taken."
                : "Not marked: " + said["refusal"]?.GetValue<string>();
        }
    }

    /// <summary>Watches the queue's folder, or the folder it will be made in, and asks again when a handoff's file changes.</summary>
    private void Watch(string? folder)
    {
        if (string.IsNullOrEmpty(folder))
        {
            return;
        }

        bool there = Directory.Exists(folder);
        string? target = there ? folder : Path.GetDirectoryName(folder);
        lock (this.watchLock)
        {
            if (this.disposed || target is null || (this.watcher is not null && this.watching == target))
            {
                return;
            }

            this.watcher?.Dispose();
            this.watcher = null;
            this.watching = target;
            try
            {
                var made = new FileSystemWatcher(target, there ? "*.json" : Path.GetFileName(folder))
                {
                    NotifyFilter = NotifyFilters.FileName | NotifyFilters.DirectoryName | NotifyFilters.LastWrite,
                };
                made.Created += this.OnChanged;
                made.Changed += this.OnChanged;
                made.Renamed += this.OnChanged;
                made.Deleted += this.OnChanged;
                made.EnableRaisingEvents = true;
                this.watcher = made;
            }
            catch (Exception e) when (e is ArgumentException or IOException)
            {
                _ = this.link.LogAsync($"{target} can't be watched, so press Look for handoffs again for new ones: {e.Message}");
            }
        }
    }

    private void OnChanged(object sender, FileSystemEventArgs e) => _ = this.SoonAsync(Interlocked.Increment(ref this.changes));

    /// <summary>Asks again once the folder has been still for a moment: saving one file raises several events.</summary>
    private async Task SoonAsync(int change)
    {
        await Task.Delay(Settle);
        if (change == Volatile.Read(ref this.changes) && !this.disposed)
        {
            await this.ShowAsync();
        }
    }

    private void Lay(int mine, string status, List<HereSection> sections)
    {
        if (mine != Volatile.Read(ref this.asked))
        {
            return;
        }

        sections.Add(new HereSection("Things to do", string.Empty,
        [
            new("Look for handoffs again", "This list follows the queue by itself; press if one is missing", _ => this.ShowAsync()),
            new("Show the Editor Link's log", "What the Editor Link and its server said", this.navigator.ShowLogAsync),
        ]));
        HereData.Arm(sections);
        this.Status = status;
        this.Sections = new ObservableList<HereSection>(sections);
    }
}

/// <summary>The D'thorga: Handoffs window: the handoffs waiting for a session, every action a button.</summary>
[VisualStudioContribution]
internal sealed class HandoffsWindow : ToolWindow
{
    private readonly ServerLink link;
    private readonly Navigator navigator;
    private HandoffsData? data;

    public HandoffsWindow(ServerLink link, Navigator navigator)
    {
        this.link = link;
        this.navigator = navigator;
        this.Title = "D'thorga: Handoffs";
    }

    public override ToolWindowConfiguration ToolWindowConfiguration => new()
    {
        Placement = ToolWindowPlacement.DocumentWell,
        DockDirection = Dock.Right,
    };

    public override Task InitializeAsync(CancellationToken cancellationToken)
    {
        this.data = new HandoffsData(this.link, this.navigator);
        this.link.BecameReady += this.OnReady;
        _ = this.data.ShowAsync();
        return Task.CompletedTask;
    }

    public override Task<IRemoteUserControl> GetContentAsync(CancellationToken cancellationToken)
        => Task.FromResult<IRemoteUserControl>(new HereControl(this.data!));

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            this.link.BecameReady -= this.OnReady;
            this.data?.Dispose();
        }

        base.Dispose(disposing);
    }

    private void OnReady() => _ = this.data?.ShowAsync();
}

/// <summary>Show the D'thorga: Handoffs window.</summary>
[VisualStudioContribution]
internal sealed class ShowHandoffsCommand(Navigator navigator) : Command
{
    public override CommandConfiguration CommandConfiguration => new("%DThorgaEditorLink.ShowHandoffs.DisplayName%")
    {
        TooltipText = "%DThorgaEditorLink.ShowHandoffs.Tooltip%",
        Icon = new(ImageMoniker.KnownValues.TaskList, IconSettings.IconAndText),
        Placements = [CommandPlacement.KnownPlacements.ViewOtherWindowsMenu],
    };

    public override Task ExecuteCommandAsync(IClientContext context, CancellationToken cancellationToken) => navigator.ShowHandoffsAsync(cancellationToken);
}
