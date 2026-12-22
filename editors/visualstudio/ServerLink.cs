namespace DThorga.EditorLink;

using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Pipelines;
using System.Text;
using System.Text.Json.Nodes;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.VisualStudio.Extensibility.Documents;
using Nerdbank.Streams;

/// <summary>What the provider needs to start the server, worked out once Visual Studio's <c>initialize</c> has arrived.</summary>
internal sealed record ServerStart(ProcessStartInfo? Info, JsonObject InitializationOptions, string? Problem);

/// <summary>
/// Sits between Visual Studio's LSP client and the server process, passing every message through whole.
/// VisualStudio.Extensibility has no API for sending a message of our own to the server, so this is how
/// <c>dthorga/following</c> and <c>workspace/executeCommand</c> reach it: they are written between Visual Studio's
/// messages, and the answers to our own requests (ids starting <c>dthorga-</c>) are kept back from Visual Studio.
/// </summary>
internal sealed class ServerLink : IDisposable
{
    private const string OwnIdPrefix = "dthorga-";
    private const int LogKept = 300;

    private readonly SemaphoreSlim toServerLock = new(1, 1);
    private readonly SemaphoreSlim toEditorLock = new(1, 1);
    private readonly ConcurrentDictionary<string, TaskCompletionSource<JsonObject>> pending = new();
    private readonly ConcurrentQueue<string> logLines = new();
    private Process? process;
    private Stream? toServer;
    private Stream? toEditor;
    private int nextId;
    private volatile bool ready;

    /// <summary>Gets or sets the Output window pane, once the provider has made it.</summary>
    public OutputChannel? Output { get; set; }

    /// <summary>Gets or sets the file of the last text view opened, a place to look for the kit from.</summary>
    public string? LastFilePath { get; set; }

    /// <summary>Gets a value indicating whether the server has been started and told <c>initialized</c>.</summary>
    public bool IsReady => this.ready;

    /// <summary>Raised once the server has been told <c>initialized</c>, each time it starts.</summary>
    public event Action? BecameReady;

    /// <summary>Gets or sets how to start the server again: set by the provider, run by Start the Editor Link again.</summary>
    public Func<Task<string>>? Restart { get; set; }

    /// <summary>Gets the last lines of the log, oldest first, for the log button (the Output pane cannot be brought forward).</summary>
    public string[] RecentLog => this.logLines.ToArray();

    /// <summary>Makes the pipe Visual Studio talks through. The server starts when Visual Studio's <c>initialize</c> arrives.</summary>
    public IDuplexPipe Connect(Func<JsonObject, Task<ServerStart>> prepare)
    {
        this.Stop();
        (Stream editorSide, Stream ourSide) = FullDuplexStream.CreatePair();
        this.toEditor = ourSide;
        _ = Task.Run(() => this.PumpFromEditorAsync(new BufferedStream(ourSide), ourSide, prepare));
        return new DuplexPipe(editorSide.UsePipeReader(), editorSide.UsePipeWriter());
    }

    /// <summary>Sends a notification of our own; false when the server is not running yet.</summary>
    public async Task<bool> NotifyAsync(string method, JsonNode parameters)
    {
        if (!this.ready || this.toServer is null)
        {
            return false;
        }

        var message = new JsonObject { ["jsonrpc"] = "2.0", ["method"] = method, ["params"] = parameters };
        await this.WriteFrameAsync(this.toServer, Encoding.UTF8.GetBytes(message.ToJsonString()), this.toServerLock);
        return true;
    }

    /// <summary>Sends a request of our own and waits for its answer; null when the server is not running or did not answer.</summary>
    public async Task<JsonObject?> RequestAsync(string method, JsonNode parameters, TimeSpan timeout)
    {
        if (!this.ready || this.toServer is null)
        {
            return null;
        }

        string id = OwnIdPrefix + Interlocked.Increment(ref this.nextId).ToString(CultureInfo.InvariantCulture);
        var answer = new TaskCompletionSource<JsonObject>(TaskCreationOptions.RunContinuationsAsynchronously);
        this.pending[id] = answer;
        var message = new JsonObject { ["jsonrpc"] = "2.0", ["id"] = id, ["method"] = method, ["params"] = parameters };
        await this.WriteFrameAsync(this.toServer, Encoding.UTF8.GetBytes(message.ToJsonString()), this.toServerLock);
        Task done = await Task.WhenAny(answer.Task, Task.Delay(timeout));
        this.pending.TryRemove(id, out _);
        return done == answer.Task ? await answer.Task : null;
    }

    public async Task LogAsync(string line)
    {
        this.logLines.Enqueue(DateTime.Now.ToString("HH:mm:ss", CultureInfo.InvariantCulture) + "  " + line);
        while (this.logLines.Count > LogKept && this.logLines.TryDequeue(out _))
        {
        }

        if (this.Output is not null)
        {
            await this.Output.WriteLineAsync(line);
        }
    }

    public void Dispose() => this.Stop();

    private static async Task<byte[]?> ReadFrameAsync(Stream stream)
    {
        // LSP framing: headers, a blank line, then Content-Length bytes of JSON.
        int length = -1;
        while (true)
        {
            string? line = await ReadHeaderLineAsync(stream);
            if (line is null)
            {
                return null;
            }

            if (line.Length == 0)
            {
                if (length >= 0)
                {
                    break;
                }

                continue;
            }

            int colon = line.IndexOf(':', StringComparison.Ordinal);
            if (colon > 0 && line[..colon].Trim().Equals("Content-Length", StringComparison.OrdinalIgnoreCase))
            {
                length = int.Parse(line[(colon + 1)..].Trim(), CultureInfo.InvariantCulture);
            }
        }

        var body = new byte[length];
        await stream.ReadExactlyAsync(body);
        return body;
    }

    private static async Task<string?> ReadHeaderLineAsync(Stream stream)
    {
        var line = new StringBuilder();
        var one = new byte[1];
        while (await stream.ReadAsync(one) == 1)
        {
            if (one[0] == (byte)'\n')
            {
                return line.ToString().TrimEnd('\r');
            }

            line.Append((char)one[0]);
        }

        return null;
    }

    private static bool Mentions(byte[] body, string text) => body.AsSpan().IndexOf(Encoding.UTF8.GetBytes(text)) >= 0;

    private async Task WriteFrameAsync(Stream stream, byte[] body, SemaphoreSlim writeLock)
    {
        byte[] header = Encoding.ASCII.GetBytes($"Content-Length: {body.Length}\r\n\r\n");
        await writeLock.WaitAsync();
        try
        {
            await stream.WriteAsync(header);
            await stream.WriteAsync(body);
            await stream.FlushAsync();
        }
        finally
        {
            writeLock.Release();
        }
    }

    private async Task PumpFromEditorAsync(Stream fromEditor, Stream editorEnd, Func<JsonObject, Task<ServerStart>> prepare)
    {
        try
        {
            byte[]? body;
            while ((body = await ReadFrameAsync(fromEditor)) is not null)
            {
                bool starting = false;
                if (this.process is null)
                {
                    body = await this.StartOnInitializeAsync(body, editorEnd, prepare);
                    if (body is null)
                    {
                        continue;
                    }
                }
                else if (!this.ready && Mentions(body, "\"initialized\""))
                {
                    starting = true;
                }

                await this.WriteFrameAsync(this.toServer!, body, this.toServerLock);
                if (starting)
                {
                    // After the message itself, so a request of ours never reaches the server before it.
                    this.ready = true;
                    this.BecameReady?.Invoke();
                }
            }
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException)
        {
            await this.LogAsync($"The link to Visual Studio closed: {e.Message}");
        }
        finally
        {
            this.Stop();
        }
    }

    /// <summary>Starts the server on Visual Studio's <c>initialize</c>, adding our options; null when it cannot start.</summary>
    private async Task<byte[]?> StartOnInitializeAsync(byte[] body, Stream editorEnd, Func<JsonObject, Task<ServerStart>> prepare)
    {
        var message = JsonNode.Parse(body) as JsonObject;
        JsonNode? id = message?["id"]?.DeepClone();
        if (message?["method"]?.GetValue<string>() != "initialize")
        {
            // Nothing is running to answer: say so to a request, and drop a notification.
            if (id is not null)
            {
                await this.AnswerErrorAsync(editorEnd, id, "The D'thorga language server is not running.");
            }

            return null;
        }

        var parameters = message["params"] as JsonObject ?? new JsonObject();
        await this.LogAsync("Visual Studio's LSP client offers: " + (parameters["capabilities"]?.ToJsonString() ?? "{}"));
        ServerStart start = await prepare(parameters);
        if (start.Info is null)
        {
            await this.LogAsync(start.Problem ?? "The D'thorga language server could not be started.");
            await this.AnswerErrorAsync(editorEnd, id!, start.Problem ?? "The D'thorga language server could not be started.");
            return null;
        }

        var options = parameters["initializationOptions"] as JsonObject ?? new JsonObject();
        foreach ((string key, JsonNode? value) in start.InitializationOptions)
        {
            options[key] = value?.DeepClone();
        }

        parameters["initializationOptions"] = options;
        message["params"] = parameters;

        try
        {
            this.process = Process.Start(start.Info) ?? throw new InvalidOperationException("no process");
        }
        catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            string problem = $"Could not run {start.Info.FileName}: {e.Message}. Set the Python to run in Tools, Options, D'thorga Editor Link.";
            await this.LogAsync(problem);
            await this.AnswerErrorAsync(editorEnd, id!, problem);
            return null;
        }

        await this.LogAsync($"Started {start.Info.FileName} {start.Info.Arguments} (PYTHONPATH={start.Info.Environment["PYTHONPATH"]}).");
        this.toServer = this.process.StandardInput.BaseStream;
        Process running = this.process;
        _ = Task.Run(() => this.PumpFromServerAsync(running, new BufferedStream(running.StandardOutput.BaseStream), editorEnd));
        return Encoding.UTF8.GetBytes(message.ToJsonString());
    }

    private async Task AnswerErrorAsync(Stream editorEnd, JsonNode id, string text)
    {
        var answer = new JsonObject
        {
            ["jsonrpc"] = "2.0",
            ["id"] = id.DeepClone(),
            ["error"] = new JsonObject { ["code"] = -32603, ["message"] = text },
        };
        await this.WriteFrameAsync(editorEnd, Encoding.UTF8.GetBytes(answer.ToJsonString()), this.toEditorLock);
    }

    private async Task PumpFromServerAsync(Process running, Stream fromServer, Stream editorEnd)
    {
        Task errors = this.PumpServerErrorsAsync(running);
        try
        {
            byte[]? body;
            while ((body = await ReadFrameAsync(fromServer)) is not null)
            {
                // An answer to one of our own requests stays here; everything else goes to Visual Studio.
                if (!this.pending.IsEmpty && Mentions(body, "\"" + OwnIdPrefix)
                    && JsonNode.Parse(body) is JsonObject answer && answer["method"] is null
                    && answer["id"] is JsonValue idValue && idValue.TryGetValue(out string? id)
                    && id is not null && this.pending.TryRemove(id, out TaskCompletionSource<JsonObject>? waiting))
                {
                    waiting.TrySetResult(answer);
                    continue;
                }

                await this.WriteFrameAsync(editorEnd, body, this.toEditorLock);
            }
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException or EndOfStreamException)
        {
            await this.LogAsync($"The link to the server closed: {e.Message}");
        }

        // The server's last words (such as "needs pygls") go to the Output window before the link is torn down.
        await Task.WhenAny(errors, Task.Delay(TimeSpan.FromSeconds(2)));
        await this.LogAsync(running.HasExited
            ? $"The D'thorga language server stopped (exit code {running.ExitCode})."
            : "The D'thorga language server closed its output.");
        if (ReferenceEquals(running, this.process))
        {
            // Visual Studio learns the server is gone when its pipe ends.
            this.Stop();
        }
    }

    private async Task PumpServerErrorsAsync(Process running)
    {
        try
        {
            string? line;
            while ((line = await running.StandardError.ReadLineAsync()) is not null)
            {
                await this.LogAsync("server: " + line);
            }
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException)
        {
            // The server has gone; its stopping is logged by the output pump.
        }
    }

    private void Stop()
    {
        this.ready = false;
        Process? running = Interlocked.Exchange(ref this.process, null);
        if (running is not null)
        {
            try
            {
                if (!running.HasExited)
                {
                    running.Kill(entireProcessTree: true);
                }
            }
            catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception)
            {
                // Already gone.
            }

            running.Dispose();
        }

        this.toServer = null;
        Interlocked.Exchange(ref this.toEditor, null)?.Dispose();
        foreach (TaskCompletionSource<JsonObject> waiting in this.pending.Values)
        {
            waiting.TrySetCanceled();
        }

        this.pending.Clear();
    }
}
