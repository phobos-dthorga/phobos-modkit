namespace DThorga.EditorLink;

using System;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Editor;

/// <summary>
/// Follow along: when the caret has stayed still for half a second, sends <c>dthorga/following</c> with the place, so
/// D'thorga Companion can show it, and tells the D'thorga: Here window (through <see cref="Navigator"/>). Listens in every text
/// file, C# included, though the server starts only for its own files.
/// </summary>
[VisualStudioContribution]
internal sealed class FollowAlong : ExtensionPart, ITextViewOpenClosedListener, ITextViewChangedListener
{
    private static readonly TimeSpan Settle = TimeSpan.FromMilliseconds(500);

    private readonly ServerLink link;
    private readonly Navigator navigator;
    private CancellationTokenSource? waiting;

    public FollowAlong(Extension extension, VisualStudioExtensibility extensibility, ServerLink link, Navigator navigator)
        : base(extension, extensibility)
    {
        this.link = link;
        this.navigator = navigator;
    }

    public TextViewExtensionConfiguration TextViewExtensionConfiguration => new()
    {
        AppliesTo = [DocumentFilter.FromDocumentType(DocumentType.KnownValues.Text)],
    };

    /// <summary>The place of a view's caret, as LSP counts it (0-based line and character).</summary>
    internal static JsonObject Place(ITextViewSnapshot view) => Navigator.PlaceOf(view).ToJson();

    public Task TextViewOpenedAsync(ITextViewSnapshot textView, CancellationToken cancellationToken)
    {
        this.link.LastFilePath = textView.FilePath;
        return this.FollowAsync(textView);
    }

    public Task TextViewClosedAsync(ITextViewSnapshot textView, CancellationToken cancellationToken) => Task.CompletedTask;

    public Task TextViewChangedAsync(TextViewChangedArgs args, CancellationToken cancellationToken) => this.FollowAsync(args.AfterTextView);

    protected override void Dispose(bool isDisposing)
    {
        if (isDisposing)
        {
            this.waiting?.Cancel();
        }

        base.Dispose(isDisposing);
    }

    private async Task FollowAsync(ITextViewSnapshot view)
    {
        Spot place = Navigator.PlaceOf(view);
        this.navigator.LastPlace = place;
        var mine = new CancellationTokenSource();
        CancellationTokenSource? before = Interlocked.Exchange(ref this.waiting, mine);
        if (before is not null)
        {
            await before.CancelAsync();
        }

        _ = this.SendWhenSettledAsync(place, mine.Token);
    }

    private async Task SendWhenSettledAsync(Spot place, CancellationToken cancellationToken)
    {
        try
        {
            await Task.Delay(Settle, cancellationToken);
            this.navigator.RaiseSettled(place);
            if (!this.link.IsReady)
            {
                return;
            }

            var followAlong = await this.Extensibility.Settings().ReadEffectiveValueAsync(SettingDefinitions.FollowAlong, cancellationToken);
            if (followAlong.ValueOrDefault(true))
            {
                await this.link.NotifyAsync("dthorga/following", place.ToJson());
            }
        }
        catch (OperationCanceledException)
        {
            // The caret moved again first.
        }
        catch (Microsoft.VisualStudio.Extensibility.Settings.SettingsReadException e)
        {
            await this.link.LogAsync("Follow along could not read its setting: " + e.Message);
        }
    }
}
