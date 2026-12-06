namespace DThorga.EditorLink;

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Pipelines;
using System.Linq;
using System.Text.Json;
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
        this.link.Restart = this.RestartAsync;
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

    /// <summary>Companion's own Python and kit, from <c>editors/runtime.json</c> in its data folder; null when it is not there.</summary>
    internal static (string Python, string Kit, string Companion)? CompanionRuntime()
    {
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string file = Path.Combine(local, "org.phobosdthorga.companion", "editors", "runtime.json");
        try
        {
            if (!File.Exists(file) || JsonNode.Parse(File.ReadAllText(file)) is not JsonObject runtime)
            {
                return null;
            }

            if (runtime["version"]?.GetValue<int>() != 1
                || runtime["python"]?.GetValue<string>() is not string python || !File.Exists(python)
                || runtime["kit"]?.GetValue<string>() is not string kit)
            {
                return null;
            }

            return (python, kit, runtime["companion"]?.GetValue<string>() ?? "version unknown");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException or InvalidOperationException or FormatException)
        {
            return null;
        }
    }

    /// <summary>Whether a Python can import pygls: <c>python -c "import pygls"</c> exits 0 within 5 seconds.</summary>
    private static async Task<bool> HasPyglsAsync(string python, string kit)
    {
        var info = new ProcessStartInfo
        {
            FileName = python,
            Arguments = "-c \"import pygls\"",
            WorkingDirectory = kit,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        try
        {
            using Process? process = Process.Start(info);
            if (process is null)
            {
                return false;
            }

            process.StandardInput.Close();
            using var wait = new CancellationTokenSource(TimeSpan.FromSeconds(5));
            try
            {
                await process.WaitForExitAsync(wait.Token);
                return process.ExitCode == 0;
            }
            catch (OperationCanceledException)
            {
                process.Kill(entireProcessTree: true);
                return false;
            }
        }
        catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            return false;
        }
    }

    private static ProcessStartInfo ServerProcess(string python, string kit)
    {
        var info = new ProcessStartInfo
        {
            FileName = python,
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
        return info;
    }

    /// <summary>
    /// Which Python and kit start the server (docs/editors.md, "Which Python"): 1. the Python setting, with the kit found as
    /// ever; 2. else the Python on PATH, when a kit is found and that Python has pygls; 3. else D'thorga Companion's own Python
    /// and kit (runtime.json); 4. else as before, and the problem says to install Companion or set the Python setting.
    /// </summary>
    private async Task<ServerStart> PrepareAsync(JsonObject initialize)
    {
        const string InstallCompanion = " Or install D'thorga Companion, which carries everything the server needs, or set the Python "
            + "setting in Tools, Options, D'thorga Editor Link.";
        string python = await this.ReadAsync(SettingDefinitions.Python);
        string kitFolder = await this.ReadAsync(SettingDefinitions.KitFolder);
        string game = await this.ReadAsync(SettingDefinitions.Game);

        var options = new JsonObject { ["editor"] = "visualstudio" };
        if (game.Length > 0)
        {
            options["game"] = game;
        }

        string? kit = kitFolder.Length > 0 ? kitFolder : FindKit(Starts(initialize, this.link.LastFilePath));
        bool kitFound = kit is not null && Directory.Exists(Path.Combine(kit, "phobos_modkit"));

        // 1. The Python setting, with the kit as found.
        if (python.Length > 0 && kitFound)
        {
            await this.link.LogAsync($"Using the Python setting ({python}) and the kit in {kit}.");
            return new ServerStart(ServerProcess(python, kit!), options, null);
        }

        // 2. The Python on PATH, when it has pygls.
        string pathPython = OperatingSystem.IsWindows() ? "python" : "python3";
        if (python.Length == 0 && kitFound && await HasPyglsAsync(pathPython, kit!))
        {
            await this.link.LogAsync($"Using {pathPython} from PATH, which has pygls, and the kit in {kit}.");
            return new ServerStart(ServerProcess(pathPython, kit!), options, null);
        }

        // 3. D'thorga Companion's own Python and kit.
        if (python.Length == 0 && CompanionRuntime() is (string ownPython, string ownKit, string companion))
        {
            await this.link.LogAsync($"Using D'thorga Companion's own Python (Companion {companion}): {ownPython}, kit {ownKit}. "
                + (kitFound ? $"{pathPython} on PATH has no pygls." : "No kit was found in the open folder."));
            return new ServerStart(ServerProcess(ownPython, ownKit), options, null);
        }

        // 4. As before: start what there is, or say what is missing.
        if (!kitFound)
        {
            string problem = kit is null
                ? "D'thorga Editor Link found no phobos-modkit: not in this folder's external/phobos-modkit/python, nor a phobos-modkit folder "
                    + "beside it. Set Kit folder in Tools, Options, D'thorga Editor Link to the phobos-modkit python folder, then restart Visual Studio."
                : $"D'thorga Editor Link's Kit folder ({kit}) holds no phobos_modkit. Set it to phobos-modkit's python folder "
                    + "in Tools, Options, D'thorga Editor Link, then restart Visual Studio.";
            return new ServerStart(null, options, problem + InstallCompanion);
        }

        await this.link.LogAsync($"Using {pathPython} from PATH and the kit in {kit}, though that Python has no pygls and D'thorga Companion's "
            + "own Python was not found: the server will say what it needs." + InstallCompanion);
        return new ServerStart(ServerProcess(pathPython, kit!), options, null);
    }

    /// <summary>
    /// Stops the server and lets Visual Studio start it again; what it did, in words. The SDK's own way: setting
    /// <see cref="LanguageServerProvider.Enabled"/> tells Visual Studio at once (its setter syncs the state), so off then on
    /// stops the server and starts it afresh for the open files.
    /// </summary>
    private async Task<string> RestartAsync()
    {
        await this.link.LogAsync("Starting the D'thorga language server again, as asked.");
        this.Enabled = false;
        await Task.Delay(TimeSpan.FromSeconds(1));
        this.Enabled = true;
        return "The D'thorga language server is starting again. It is ready when the D'thorga: Here window shows the place again "
            + "(about 20 seconds for a large repository).";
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
