namespace DThorga.EditorLink;

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Pipelines;
using System.Linq;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility;
using Microsoft.VisualStudio.Extensibility.Editor;
using Microsoft.VisualStudio.Extensibility.LanguageServer;
using Microsoft.VisualStudio.RpcContracts.LanguageServerProvider;

/// <summary>Starts <c>python -m phobos_modkit lsp serve</c> for game data files (docs/editors.md).</summary>
[VisualStudioContribution]
internal sealed class DThorgaLanguageServerProvider : LanguageServerProvider
{
    private readonly ServerLink link;

    public DThorgaLanguageServerProvider(ExtensionCore container, VisualStudioExtensibility extensibility, ServerLink link)
        : base(container, extensibility)
    {
        this.link = link;
    }

    /// <summary>Gets Lua, which Visual Studio has no language service of its own for (only TextMate colouring).</summary>
    [VisualStudioContribution]
    public static DocumentTypeConfiguration LuaDocumentType => new("dthorga-lua")
    {
        FileExtensions = [".lua"],
        BaseDocumentType = LanguageServerBaseDocumentType,
    };

    /// <summary>
    /// Gets the files the server starts for: XML (Defs, Keyed files) and JSON through Visual Studio's own document types, so
    /// its XML and JSON editors stay; Lua through our own. C# is left out: Visual Studio's C# is Roslyn's, and Microsoft says
    /// the LSP route is not for adding to it (README).
    /// </summary>
    public override LanguageServerProviderConfiguration LanguageServerProviderConfiguration => new(
        "%DThorgaEditorLink.Server.DisplayName%",
        [
            DocumentFilter.FromDocumentType("XML"),
            DocumentFilter.FromDocumentType("JSON"),
            DocumentFilter.FromDocumentType(LuaDocumentType),
        ]);

    public override async Task<IDuplexPipe?> CreateServerConnectionAsync(CancellationToken cancellationToken)
    {
        this.link.Output ??= await this.Extensibility.Views().Output.CreateOutputChannelAsync("D'thorga Editor Link", cancellationToken);
        return this.link.Connect(this.PrepareAsync);
    }

    public override async Task OnServerInitializationResultAsync(
        ServerInitializationResult serverInitializationResult,
        LanguageServerInitializationFailureInfo? initializationFailureInfo,
        CancellationToken cancellationToken)
    {
        if (serverInitializationResult == ServerInitializationResult.Failed)
        {
            // Not again this session: the reason is in the Output window, and a restart of Visual Studio tries again.
            await this.link.LogAsync("The D'thorga language server did not start: " + initializationFailureInfo?.StatusMessage);
            this.Enabled = false;
        }

        await base.OnServerInitializationResultAsync(serverInitializationResult, initializationFailureInfo, cancellationToken);
    }

    /// <summary>Folders to look for the kit from: Visual Studio's workspace folders, then the file being edited.</summary>
    private static IEnumerable<string> Starts(JsonObject initialize, string? lastFile)
    {
        var uris = new List<string?> { initialize["rootUri"]?.GetValue<string>() };
        if (initialize["workspaceFolders"] is JsonArray folders)
        {
            uris.AddRange(folders.Select(folder => folder?["uri"]?.GetValue<string>()));
        }

        foreach (string? uri in uris)
        {
            if (uri is not null && Uri.TryCreate(uri, UriKind.Absolute, out Uri? parsed) && parsed.IsFile)
            {
                yield return parsed.LocalPath;
            }
        }

        if (initialize["rootPath"]?.GetValue<string>() is string rootPath)
        {
            yield return rootPath;
        }

        if (lastFile is not null && Path.GetDirectoryName(lastFile) is string folder)
        {
            yield return folder;
        }
    }

    /// <summary>The kit beside a folder or any folder above it: its own external/phobos-modkit, a sibling phobos-modkit, or itself.</summary>
    private static string? FindKit(IEnumerable<string> starts)
    {
        static bool HasServer(string python) => Directory.Exists(Path.Combine(python, "phobos_modkit", "lsp"));

        foreach (string start in starts)
        {
            for (DirectoryInfo? folder = new(start); folder is not null; folder = folder.Parent)
            {
                string[] candidates =
                [
                    Path.Combine(folder.FullName, "external", "phobos-modkit", "python"),
                    Path.Combine(folder.Parent?.FullName ?? folder.FullName, "phobos-modkit", "python"),
                    Path.Combine(folder.FullName, "python"),
                ];
                string? found = candidates.FirstOrDefault(HasServer);
                if (found is not null)
                {
                    return found;
                }
            }
        }

        return null;
    }

    private async Task<ServerStart> PrepareAsync(JsonObject initialize)
    {
        string python = await this.ReadAsync(SettingDefinitions.Python);
        string kitFolder = await this.ReadAsync(SettingDefinitions.KitFolder);
        string game = await this.ReadAsync(SettingDefinitions.Game);

        var options = new JsonObject { ["editor"] = "visualstudio" };
        if (game.Length > 0)
        {
            options["game"] = game;
        }

        string? kit = kitFolder.Length > 0 ? kitFolder : FindKit(Starts(initialize, this.link.LastFilePath));
        if (kit is null || !Directory.Exists(Path.Combine(kit, "phobos_modkit")))
        {
            string problem = kit is null
                ? "D'thorga Editor Link found no phobos-modkit: not in this folder's external/phobos-modkit/python, nor a phobos-modkit folder "
                    + "beside it. Set Kit folder in Tools, Options, D'thorga Editor Link to the phobos-modkit python folder, then restart Visual Studio."
                : $"D'thorga Editor Link's Kit folder ({kit}) holds no phobos_modkit. Set it to phobos-modkit's python folder "
                    + "in Tools, Options, D'thorga Editor Link, then restart Visual Studio.";
            return new ServerStart(null, options, problem);
        }

        var info = new ProcessStartInfo
        {
            FileName = python.Length > 0 ? python : "python",
            Arguments = "-m phobos_modkit lsp serve",
            WorkingDirectory = kit,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        string? existing = Environment.GetEnvironmentVariable("PYTHONPATH");
        info.Environment["PYTHONPATH"] = string.IsNullOrEmpty(existing) ? kit : kit + Path.PathSeparator + existing;
        info.Environment["PYTHONIOENCODING"] = "utf-8";
        return new ServerStart(info, options, null);
    }

    private async Task<string> ReadAsync(Microsoft.VisualStudio.Extensibility.Settings.Setting.String setting)
    {
        try
        {
            var value = await this.Extensibility.Settings().ReadEffectiveValueAsync(setting, CancellationToken.None);
            return value.ValueOrDefault(string.Empty)?.Trim() ?? string.Empty;
        }
        catch (Exception e) when (e is Microsoft.VisualStudio.Extensibility.Settings.SettingsReadException)
        {
            return string.Empty;
        }
    }
}
