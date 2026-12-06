namespace DThorga.EditorLink;

using System;
using System.Collections.Generic;
using System.Runtime.Serialization;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.UI;
using Microsoft.VisualStudio.RpcContracts.Notifications;

/// <summary>One button in a list: a label, a line under it, and what pressing it does (null: words only).</summary>
[DataContract]
internal sealed class PickRow
{
    public PickRow(string label, string detail, Func<CancellationToken, Task>? run)
    {
        this.Label = label;
        this.Detail = detail;
        this.Run = run;
    }

    [DataMember]
    public string Label { get; }

    [DataMember]
    public string Detail { get; }

    [DataMember]
    public bool HasDetail => this.Detail.Length > 0;

    [DataMember]
    public bool CanPress => this.Run is not null;

    [DataMember]
    public IAsyncCommand? Press { get; set; }

    public Func<CancellationToken, Task>? Run { get; }
}

/// <summary>What the pick dialog shows: a heading and a list of buttons.</summary>
[DataContract]
internal sealed class PickData
{
    public PickData(string heading, IReadOnlyList<PickRow> rows)
    {
        this.Heading = heading;
        this.Rows = new ObservableList<PickRow>(rows);
    }

    [DataMember]
    public string Heading { get; }

    [DataMember]
    public ObservableList<PickRow> Rows { get; }
}

/// <summary>
/// A list of buttons in a dialog, Visual Studio's stand-in for VS Code's quick pick: pressing one closes the dialog and does it.
/// The dialog's XAML is <c>PickDialog.xaml</c>.
/// </summary>
internal sealed class PickDialog : RemoteUserControl
{
    private PickDialog(PickData data)
        : base(data)
    {
    }

    /// <summary>Shows the rows; when one is pressed, closes and runs it. Returns once the dialog is closed and the row has run.</summary>
    public static async Task ShowAsync(VisualStudioExtensibility extensibility, string heading, IReadOnlyList<PickRow> rows, CancellationToken cancellationToken)
    {
        PickRow? chosen = null;
        using var close = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        foreach (PickRow row in rows)
        {
            row.Press = row.Run is null ? null : new AsyncCommand(async (_, _) =>
            {
                chosen = row;
                await close.CancelAsync();
            });
        }

        using var dialog = new PickDialog(new PickData(heading, rows));
        try
        {
            await extensibility.Shell().ShowDialogAsync(dialog, "D'thorga", DialogOption.Close, close.Token);
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            // A row was pressed: the dialog closes by its token.
        }

        if (chosen?.Run is Func<CancellationToken, Task> run)
        {
            await run(cancellationToken);
        }
    }
}
