// D'thorga Editor Link for VS Code: starts the kit's language server (`python -m phobos_modkit lsp serve`) and tells it where
// the cursor is, so D'thorga Companion can follow along. Everything the editor shows comes from the server (docs/editors.md).
import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { LanguageClient, LanguageClientOptions, ServerOptions } from "vscode-languageclient/node";

const SECTION = "dthorgaEditorLink";
const FOLLOWING = "dthorga/following";
const OPEN_COMMAND = "dthorga.openInCompanion";
const FOLLOW_DELAY_MS = 500;

let client: LanguageClient | undefined;
let log: vscode.OutputChannel;
let followTimer: ReturnType<typeof setTimeout> | undefined;

/** Where the kit is: the setting, else the open folder's pinned copy, else one beside the folder, else the kit itself. */
export function findKit(folders: string[], configured: string): string | undefined {
  const candidates: string[] = [];
  if (configured) {
    candidates.push(configured);
  }
  for (const folder of folders) {
    candidates.push(path.join(folder, "external", "phobos-modkit", "python"));
    candidates.push(path.join(folder, "python"));
    candidates.push(path.join(path.dirname(folder), "phobos-modkit", "python"));
  }
  return candidates.find((c) => fs.existsSync(path.join(c, "phobos_modkit", "lsp_cli.py")));
}

function settings() {
  return vscode.workspace.getConfiguration(SECTION);
}

function folders(): string[] {
  return (vscode.workspace.workspaceFolders ?? []).filter((f) => f.uri.scheme === "file").map((f) => f.uri.fsPath);
}

async function start(context: vscode.ExtensionContext): Promise<void> {
  const kit = findKit(folders(), settings().get<string>("kitFolder", ""));
  if (!kit) {
    log.appendLine(
      "The tool kit was not found: no external/phobos-modkit/python in the open folder, and no phobos-modkit beside it. " +
        "Set D'thorga Editor Link: Kit Folder to the folder holding phobos_modkit.",
    );
    return;
  }
  const python = settings().get<string>("python", "") || (process.platform === "win32" ? "python" : "python3");
  const pythonPath = [kit, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter);
  const server: ServerOptions = {
    command: python,
    args: ["-m", "phobos_modkit", "lsp", "serve"],
    options: { cwd: kit, env: { ...process.env, PYTHONPATH: pythonPath, PYTHONIOENCODING: "utf-8" } },
  };
  const files = ["xml", "csharp", "lua", "json", "jsonc"].map((language) => ({ scheme: "file", language }));
  const options: LanguageClientOptions = {
    documentSelector: files,
    outputChannel: log,
    initializationOptions: {
      editor: "vscode",
      game: settings().get<string>("game", "") || undefined,
      followAlong: settings().get<boolean>("followAlong", true),
    },
  };
  log.appendLine(`Starting the language server: ${python} -m phobos_modkit lsp serve (kit: ${kit})`);
  client = new LanguageClient("dthorgaEditorLink", "D'thorga Editor Link", server, options);
  try {
    await client.start();
  } catch (error) {
    log.appendLine(`The language server did not start: ${error}. If it says pygls is missing: python -m pip install pygls==3.0.0`);
    void vscode.window.showWarningMessage("D'thorga Editor Link did not start: its log says why.", "Show the log").then((p) => {
      if (p) {
        log.show();
      }
    });
    client = undefined;
    return;
  }
  context.subscriptions.push(client);
}

function follow(editor: vscode.TextEditor | undefined): void {
  if (!client || !editor || editor.document.uri.scheme !== "file" || !settings().get<boolean>("followAlong", true)) {
    return;
  }
  if (followTimer) {
    clearTimeout(followTimer);
  }
  followTimer = setTimeout(() => {
    const at = editor.selection.active;
    void client?.sendNotification(FOLLOWING, {
      uri: editor.document.uri.toString(),
      line: at.line,
      character: at.character,
    });
  }, FOLLOW_DELAY_MS);
}

async function openInCompanion(): Promise<void> {
  const editor = vscode.window.activeTextEditor;
  if (!client) {
    void vscode.window.showInformationMessage("D'thorga Editor Link is not running here: its log says why.");
    return;
  }
  if (!editor || editor.document.uri.scheme !== "file") {
    void vscode.window.showInformationMessage("Open a file first: Companion opens the place the cursor is at.");
    return;
  }
  const at = editor.selection.active;
  const answer = (await client.sendRequest("workspace/executeCommand", {
    command: OPEN_COMMAND,
    arguments: [{ uri: editor.document.uri.toString(), line: at.line, character: at.character }],
  })) as { written?: boolean; message?: string } | null;
  if (answer?.written) {
    vscode.window.setStatusBarMessage("Sent to D'thorga Companion", 4000);
  }
}

export async function activate(context: vscode.ExtensionContext): Promise<void> {
  log = vscode.window.createOutputChannel("D'thorga Editor Link");
  context.subscriptions.push(
    log,
    vscode.commands.registerCommand(`${SECTION}.openInCompanion`, openInCompanion),
    vscode.commands.registerCommand(`${SECTION}.showLog`, () => log.show()),
    vscode.commands.registerCommand(`${SECTION}.restart`, async () => {
      await client?.stop();
      client = undefined;
      await start(context);
    }),
    vscode.window.onDidChangeTextEditorSelection((e) => follow(e.textEditor)),
    vscode.window.onDidChangeActiveTextEditor((e) => follow(e)),
  );
  await start(context);
  follow(vscode.window.activeTextEditor);
}

export async function deactivate(): Promise<void> {
  if (followTimer) {
    clearTimeout(followTimer);
  }
  await client?.stop();
}
