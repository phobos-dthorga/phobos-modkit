// D'thorga Editor Link for VS Code: starts the kit's language server (`python -m phobos_modkit lsp serve`), tells it where
// the cursor is so D'thorga Companion can follow along, and gives every action a button: the D'thorga side panel, a button at
// the top right of each file, the status bar, buttons on each hover card, and the right-click menu. Keys are an extra, in two
// sets (usual or easier, the `keys` setting). Everything the editor shows comes from the server (docs/editors.md).
import { spawnSync } from "child_process";
import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import * as vscode from "vscode";
import { LanguageClient, LanguageClientOptions, Middleware, ServerOptions } from "vscode-languageclient/node";
import { HANDOFF_COMMANDS, HandoffsHost, HandoffsView } from "./handoffs";
import { COMMANDS, Here, HerePanel, PanelState, Spot } from "./here";
import { NOTE_COMMANDS, NotesView } from "./notes";

const SECTION = "dthorgaEditorLink";
const FOLLOWING = "dthorga/following";
const HERE = "dthorga/here";
const STATE = "dthorga/state";
const OPEN_COMMAND = "dthorga.openInCompanion";
const MENU = `${SECTION}.menu`;
const PANEL = `${SECTION}.here`;
const HANDOFFS_VIEW = `${SECTION}.handoffs`;
const NOTES_VIEW = `${SECTION}.notes`;
const CURSOR_DELAY_MS = 500;

/** The keys of each set, as shown on buttons and in the menu. The easier set is bound in package.json (`keybindings`, under
 * `config.dthorgaEditorLink.keys == 'easier'`); the usual set is VS Code's own. The owner's choice by card, 6 Dec 2026: Alt and a
 * letter the left hand reaches, never Fn or an F-key, never three keys. */
export const KEYS: Record<"usual" | "easier", Record<string, string>> = {
  usual: {
    declared: "F12",
    named: "Shift+F12",
    back: "Alt+Left",
    outline: "Ctrl+Shift+O",
    find: "Ctrl+T",
    companion: "",
    menu: "",
  },
  easier: {
    declared: "Alt+D",
    named: "Alt+W",
    back: "Alt+B",
    outline: "Alt+X",
    find: "Alt+S",
    companion: "Alt+Q",
    menu: "Alt+A",
  },
};

let client: LanguageClient | undefined;
let log: vscode.OutputChannel;
let cursorTimer: ReturnType<typeof setTimeout> | undefined;
let status: vscode.StatusBarItem;
let panel: HerePanel;
let handoffs: HandoffsView;
let notes: NotesView;
const state: { running: boolean; state: string; words: string; here: Here | undefined; asked: number } = {
  running: false,
  state: "starting",
  words: "",
  here: undefined,
  asked: 0,
};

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

/** D'thorga Companion's own folder, as the kit's `paths.companion_data` names it. */
export function companionFolder(env = process.env, platform = process.platform, home = os.homedir()): string {
  const id = "org.phobosdthorga.companion";
  if (platform === "win32" && env.LOCALAPPDATA) {
    return path.join(env.LOCALAPPDATA, id);
  }
  if (platform === "darwin") {
    return path.join(home, "Library", "Application Support", id);
  }
  return path.join(env.XDG_DATA_HOME || path.join(home, ".local", "share"), id);
}

/** What Companion said of its own Python and kit (`editors/runtime.json`, kit 1.198.0), when its Python is still there. */
export type CompanionRuntime = { python: string; kit: string; companion?: string };

export function companionRuntime(folder: string): CompanionRuntime | undefined {
  try {
    const said = JSON.parse(fs.readFileSync(path.join(folder, "editors", "runtime.json"), "utf8"));
    if (said?.version === 1 && typeof said.python === "string" && typeof said.kit === "string" && fs.existsSync(said.python)) {
      return said;
    }
  } catch {
    // No file, or one this add-on can't read: Companion has said nothing.
  }
  return undefined;
}

/** Which Python runs the server, with which kit, and why. */
export type ServerChoice = { python: string; kit: string | undefined; why: string; companion: boolean };

/**
 * The order both add-ons follow (docs/editors.md, "Ready to install"): the Python setting; else a kit in the open folder with a
 * Python that has pygls; else D'thorga Companion's own Python and kit (that Python ignores PYTHONPATH, so its own kit is the one it
 * runs); else the plain Python, whose failure says what to install.
 */
export function chooseServer(
  configured: string,
  kit: string | undefined,
  plain: string,
  hasPygls: (python: string) => boolean,
  companion: CompanionRuntime | undefined,
): ServerChoice {
  if (configured) {
    return { python: configured, kit, why: "the Python setting names it", companion: false };
  }
  if (kit && hasPygls(plain)) {
    return { python: plain, kit, why: "it has pygls, and the open folder has the kit", companion: false };
  }
  if (companion) {
    const version = companion.companion ? ` (Companion ${companion.companion})` : "";
    return { python: companion.python, kit: companion.kit, why: `D'thorga Companion's own Python${version}`, companion: true };
  }
  return { python: plain, kit, why: "no other Python with pygls was found", companion: false };
}

function hasPygls(python: string): boolean {
  const done = spawnSync(python, ["-c", "import pygls"], { timeout: 5000, stdio: "ignore", windowsHide: true });
  return done.status === 0;
}

function settings() {
  return vscode.workspace.getConfiguration(SECTION);
}

function keySet(): "usual" | "easier" {
  return settings().get<string>("keys", "usual") === "easier" ? "easier" : "usual";
}

function keyFor(action: string): string {
  return KEYS[keySet()][action] ?? "";
}

function following(): boolean {
  return settings().get<boolean>("followAlong", true);
}

function folders(): string[] {
  return (vscode.workspace.workspaceFolders ?? []).filter((f) => f.uri.scheme === "file").map((f) => f.uri.fsPath);
}

function fileEditor(): vscode.TextEditor | undefined {
  const editor = vscode.window.activeTextEditor;
  return editor && editor.document.uri.scheme === "file" ? editor : undefined;
}

function panelState(): PanelState {
  const editor = fileEditor();
  const findings =
    editor && client?.diagnostics
      ? [...(client.diagnostics.get(editor.document.uri) ?? [])].sort((a, b) => a.range.start.line - b.range.start.line)
      : [];
  return { ...state, editor, findings, following: following(), keyFor };
}

function showStatus(): void {
  const icons: Record<string, string> = {
    starting: "sync~spin",
    reading: "sync~spin",
    ready: "check",
    failed: "warning",
    stopped: "warning",
  };
  const words: Record<string, string> = {
    starting: "starting",
    reading: "reading",
    ready: "",
    failed: "could not read",
    stopped: "not running",
  };
  const said = state.running ? state.state : state.state === "starting" ? "starting" : "stopped";
  status.text = `$(${icons[said] ?? "info"}) D'thorga${words[said] ? `: ${words[said]}` : ""}`;
  status.tooltip = `${state.words || "D'thorga Editor Link"}\nClick: what you can do here`;
  status.show();
  panel.refresh();
}

/** Buttons on our hover cards and a tooltip on each history line, added here rather than by the server, which serves every
 * editor and so never writes VS Code's command links. */
const middleware: Middleware = {
  provideHover: async (document, position, token, next) => {
    const hover = await next(document, position, token);
    if (!hover) {
      return hover;
    }
    const at = encodeURIComponent(
      JSON.stringify([{ uri: document.uri.toString(), line: position.line, character: position.character }]),
    );
    const button = (icon: string, words: string, command: string, key: string) =>
      `[$(${icon}) ${words}](command:${command}?${at} "${key ? `Click, or ${key}` : "Click"}")`;
    const buttons = new vscode.MarkdownString(
      [
        button("go-to-file", "Go to it", COMMANDS.declared, keyFor("declared")),
        button("references", "Where it's named", COMMANDS.named, keyFor("named")),
        button("link-external", "Open in Companion", COMMANDS.openInCompanion, keyFor("companion")),
      ].join(" &nbsp;·&nbsp; "),
      true,
    );
    buttons.isTrusted = { enabledCommands: [COMMANDS.declared, COMMANDS.named, COMMANDS.openInCompanion] };
    return new vscode.Hover([...hover.contents, buttons], hover.range);
  },
  resolveCodeLens: async (lens, token, next) => {
    const resolved = await next(lens, token);
    if (resolved?.command?.command) {
      resolved.command.tooltip = "Click: open it and its history in D'thorga Companion";
    }
    return resolved;
  },
};

/** What Companion saved for a session, read again: the handoffs and the screen notes. */
function readQueues(): void {
  void handoffs.refresh();
  void notes.refresh();
}

async function start(context: vscode.ExtensionContext): Promise<void> {
  state.running = false;
  state.state = "starting";
  state.words = "";
  showStatus();
  readQueues();
  const chosen = chooseServer(
    settings().get<string>("python", ""),
    findKit(folders(), settings().get<string>("kitFolder", "")),
    process.platform === "win32" ? "python" : "python3",
    hasPygls,
    companionRuntime(companionFolder()),
  );
  const kit = chosen.kit;
  if (!kit) {
    state.state = "stopped";
    state.words = "The tool kit was not found.";
    readQueues();
    log.appendLine(
      "The tool kit was not found: no external/phobos-modkit/python in the open folder, no phobos-modkit beside it, and no " +
        "D'thorga Companion on this computer. Install D'thorga Companion, which carries everything the server needs, or set " +
        "D'thorga Editor Link: Kit Folder to the folder holding phobos_modkit.",
    );
    showStatus();
    return;
  }
  const python = chosen.python;
  log.appendLine(`Using ${python}: ${chosen.why}.`);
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
    middleware,
    initializationOptions: {
      editor: "vscode",
      game: settings().get<string>("game", "") || undefined,
      // On here: the add-on decides each time whether to send the place, as the Follow along setting can change while the
      // server runs.
      followAlong: true,
    },
  };
  log.appendLine(`Starting the language server: ${python} -m phobos_modkit lsp serve (kit: ${kit})`);
  const started = new LanguageClient("dthorgaEditorLink", "D'thorga Editor Link", server, options);
  started.onNotification(STATE, (said: { state: string; words: string }) => {
    state.state = said.state;
    state.words = said.words;
    showStatus();
    if (said.state === "ready") {
      void askHere();
    }
  });
  client = started;
  try {
    await started.start();
  } catch (error) {
    log.appendLine(
      `The language server did not start: ${error}. If it says pygls is missing: install D'thorga Companion, which carries ` +
        "it, or run python -m pip install pygls==3.0.0",
    );
    void vscode.window.showWarningMessage("D'thorga Editor Link did not start: its log says why.", "Show the log").then((p) => {
      if (p) {
        log.show();
      }
    });
    client = undefined;
    state.state = "stopped";
    state.words = "The language server did not start: its log says why.";
    showStatus();
    readQueues();
    return;
  }
  state.running = true;
  if (state.state === "starting") {
    state.state = "reading";
  }
  context.subscriptions.push(started);
  showStatus();
  void askHere();
  readQueues();
}

/** Asks the server what is at the cursor, for the panel; an older answer arriving after a newer question is dropped. */
async function askHere(): Promise<void> {
  const editor = fileEditor();
  if (!client || !state.running || !editor) {
    state.here = undefined;
    panel.refresh();
    return;
  }
  const asked = ++state.asked;
  const at = editor.selection.active;
  try {
    const here = (await client.sendRequest(HERE, {
      uri: editor.document.uri.toString(),
      line: at.line,
      character: at.character,
    })) as Here;
    if (asked === state.asked) {
      state.here = here;
      panel.refresh();
    }
  } catch (error) {
    log.appendLine(`The panel's question was not answered: ${error}`);
  }
}

/** After the cursor rests: the panel asks again, and Companion is told the place when Follow along is on. */
function cursorMoved(editor: vscode.TextEditor | undefined): void {
  if (cursorTimer) {
    clearTimeout(cursorTimer);
  }
  cursorTimer = setTimeout(() => {
    void askHere();
    if (!client || !state.running || !editor || editor.document.uri.scheme !== "file" || !following()) {
      return;
    }
    const at = editor.selection.active;
    void client.sendNotification(FOLLOWING, { uri: editor.document.uri.toString(), line: at.line, character: at.character });
  }, CURSOR_DELAY_MS);
}

/** A place handed to a command by a hover button; a command run from a menu or a key gets none and acts at the cursor. */
interface At {
  uri: string;
  line: number;
  character: number;
}

function isAt(value: unknown): value is At {
  return typeof value === "object" && value !== null && typeof (value as At).uri === "string" && typeof (value as At).line === "number";
}

/** Puts the cursor at a place, showing its file, so VS Code's own commands act there. */
async function cursorTo(at: unknown): Promise<vscode.TextEditor | undefined> {
  if (!isAt(at)) {
    return vscode.window.activeTextEditor;
  }
  const document = await vscode.workspace.openTextDocument(vscode.Uri.parse(at.uri));
  const editor = await vscode.window.showTextDocument(document, { preserveFocus: false });
  const position = new vscode.Position(at.line, at.character);
  editor.selection = new vscode.Selection(position, position);
  return editor;
}

async function goTo(spot: Spot): Promise<void> {
  const document = await vscode.workspace.openTextDocument(vscode.Uri.parse(spot.uri));
  const start = new vscode.Position(spot.line, spot.character);
  const end = new vscode.Position(spot.line, Math.max(spot.character, spot.endCharacter));
  await vscode.window.showTextDocument(document, { selection: new vscode.Range(start, end) });
}

async function openInCompanion(at?: unknown): Promise<void> {
  const editor = await cursorTo(at);
  if (!client || !state.running) {
    void vscode.window.showInformationMessage("D'thorga Editor Link is not running here: its log says why.");
    return;
  }
  if (!editor || editor.document.uri.scheme !== "file") {
    void vscode.window.showInformationMessage("Open a file first: Companion opens the place the cursor is at.");
    return;
  }
  const place = editor.selection.active;
  const answer = (await client.sendRequest("workspace/executeCommand", {
    command: OPEN_COMMAND,
    arguments: [{ uri: editor.document.uri.toString(), line: place.line, character: place.character }],
  })) as { written?: boolean; message?: string } | null;
  if (answer?.written) {
    vscode.window.setStatusBarMessage("Sent to D'thorga Companion", 4000);
  }
}

async function setFollowing(on: boolean): Promise<void> {
  await settings().update("followAlong", on, vscode.ConfigurationTarget.Global);
  vscode.window.setStatusBarMessage(on ? "Follow along is on" : "Follow along is off", 3000);
  panel.refresh();
}

async function chooseKeys(): Promise<void> {
  const now = keySet();
  const sets = [
    {
      label: "Usual keys",
      set: "usual",
      description: now === "usual" ? "in use" : "",
      detail: "VS Code's own: F12, Shift+F12, Alt+Left, Ctrl+Shift+O, Ctrl+T.",
    },
    {
      label: "Easier keys",
      set: "easier",
      description: now === "easier" ? "in use" : "",
      detail:
        "Alt and a letter on the left: Alt+D declared, Alt+W named, Alt+B back, Alt+X this file, Alt+S find, " +
        "Alt+Q Companion, Alt+A the D'thorga menu. Never Fn or an F-key.",
    },
  ];
  const picked = await vscode.window.showQuickPick(sets, {
    title: "D'thorga Editor Link: which keys?",
    placeHolder: "Every key also has a button: the D'thorga panel, the hover cards, and the D'thorga button at the top right.",
  });
  if (picked && picked.set !== now) {
    await settings().update("keys", picked.set, vscode.ConfigurationTarget.Global);
    vscode.window.setStatusBarMessage(`${picked.label} in use`, 3000);
    panel.refresh();
  }
}

/** The D'thorga menu: every action, labelled, with its key in the set in use. From the button at the top right of a file, the
 * status bar, or Alt+A in the easier set. */
async function menu(): Promise<void> {
  const item = (label: string, command: string, key: string, detail?: string) => ({ label, command, description: key, detail });
  const items = [
    item("$(go-to-file) Go to where it's declared", COMMANDS.declared, keyFor("declared")),
    item("$(references) Show every place that names it", COMMANDS.named, keyFor("named")),
    item("$(arrow-left) Go back to where I was", COMMANDS.back, keyFor("back")),
    item("$(link-external) Open it in D'thorga Companion", COMMANDS.openInCompanion, keyFor("companion")),
    item("$(list-tree) List what this file holds", COMMANDS.outline, keyFor("outline")),
    item("$(search) Find a Def or method by name", COMMANDS.find, keyFor("find")),
    item("$(eye) Show the D'thorga panel", `${PANEL}.focus`, ""),
    item("$(inbox) Handoffs waiting for a session", HANDOFF_COMMANDS.pick, ""),
    item("$(note) Screen notes for a session", NOTE_COMMANDS.pick, ""),
    following()
      ? item("$(eye-closed) Turn Follow along off", COMMANDS.followOff, "", "Companion stops following where you are")
      : item("$(eye) Turn Follow along on", COMMANDS.followOn, "", "Companion's Code map follows where you are"),
    item("$(keyboard) Keys: usual or easier", COMMANDS.keys, keySet() === "easier" ? "easier in use" : "usual in use"),
    item("$(output) Show the Editor Link's log", COMMANDS.log, ""),
    item("$(debug-restart) Start the Editor Link again", COMMANDS.restart, ""),
  ];
  const picked = await vscode.window.showQuickPick(items, { title: "D'thorga: what to do here", matchOnDescription: true });
  if (picked) {
    await vscode.commands.executeCommand(picked.command);
  }
}

/** Runs one of VS Code's own commands at a place (a hover button's) or at the cursor. */
function atPlace(command: string): (at?: unknown) => Promise<void> {
  return async (at?: unknown) => {
    await cursorTo(at);
    await vscode.commands.executeCommand(command);
  };
}

export async function activate(context: vscode.ExtensionContext): Promise<void> {
  log = vscode.window.createOutputChannel("D'thorga Editor Link");
  status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  status.command = MENU;
  panel = new HerePanel(panelState);
  const host: HandoffsHost = {
    starting: () => !state.running && state.state === "starting",
    ask: () => {
      const running = client;
      return running && state.running ? <T>(method: string, params: object) => running.sendRequest<T>(method, params) : undefined;
    },
    log: (line) => log.appendLine(line),
    showLog: COMMANDS.log,
    restart: COMMANDS.restart,
  };
  handoffs = new HandoffsView(host);
  notes = new NotesView(host);
  context.subscriptions.push(
    log,
    status,
    vscode.window.registerTreeDataProvider(PANEL, panel),
    ...handoffs.register(HANDOFFS_VIEW),
    ...notes.register(NOTES_VIEW),
    vscode.commands.registerCommand(MENU, menu),
    vscode.commands.registerCommand(COMMANDS.openInCompanion, openInCompanion),
    vscode.commands.registerCommand(COMMANDS.goTo, goTo),
    vscode.commands.registerCommand(COMMANDS.declared, atPlace("editor.action.revealDefinition")),
    vscode.commands.registerCommand(COMMANDS.named, atPlace("editor.action.goToReferences")),
    vscode.commands.registerCommand(COMMANDS.back, () => vscode.commands.executeCommand("workbench.action.navigateBack")),
    vscode.commands.registerCommand(COMMANDS.outline, () => vscode.commands.executeCommand("workbench.action.gotoSymbol")),
    vscode.commands.registerCommand(COMMANDS.find, () => vscode.commands.executeCommand("workbench.action.showAllSymbols")),
    vscode.commands.registerCommand(COMMANDS.followOn, () => setFollowing(true)),
    vscode.commands.registerCommand(COMMANDS.followOff, () => setFollowing(false)),
    vscode.commands.registerCommand(COMMANDS.keys, chooseKeys),
    vscode.commands.registerCommand(COMMANDS.log, () => log.show()),
    vscode.commands.registerCommand(COMMANDS.restart, async () => {
      await client?.stop();
      client = undefined;
      await start(context);
    }),
    vscode.window.onDidChangeTextEditorSelection((e) => cursorMoved(e.textEditor)),
    vscode.window.onDidChangeActiveTextEditor((e) => cursorMoved(e)),
    vscode.languages.onDidChangeDiagnostics(() => panel.refresh()),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration(SECTION)) {
        panel.refresh();
      }
    }),
  );
  await start(context);
  cursorMoved(vscode.window.activeTextEditor);
}

export async function deactivate(): Promise<void> {
  if (cursorTimer) {
    clearTimeout(cursorTimer);
  }
  await client?.stop();
}
