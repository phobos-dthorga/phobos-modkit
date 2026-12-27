// The Handoffs view in the D'thorga side bar: the handoffs D'thorga Companion's Designs page saved for a session, each with its
// buttons (docs/editors.md, "Handoffs"). The language server reads the queue and marks one taken; this add-on never opens a
// handoff's file itself, and never sends a prompt or types one: the person does.
import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { CLAUDE_CODE, claudeCodeLink } from "./claudeLink";

const HANDOFFS = "dthorga/handoffs";
const TAKE_HANDOFF = "dthorga/takeHandoff";
const HANDOFF_RECORD = "dthorga/handoffRecord";
/** Who Mark taken says took it: the owner's card ho-ide-taken-by, a fixed name and one click. */
const TAKEN_BY = "the owner, in VS Code";
const TAKEN_SHOWN = 10;
const SETTLE_MS = 250;
const SCHEME = "dthorga-handoff";
/** The `when` key that says Claude Code is installed, for the menus. */
const HAS_CLAUDE = "dthorgaEditorLink:claudeCode";
const METHOD_NOT_FOUND = -32601;

export const HANDOFF_COMMANDS = {
  pick: "dthorgaEditorLink.handoffsPick",
  refresh: "dthorgaEditorLink.handoffsRefresh",
  read: "dthorgaEditorLink.handoffRead",
  copy: "dthorgaEditorLink.handoffCopy",
  start: "dthorgaEditorLink.handoffStart",
  record: "dthorgaEditorLink.handoffRecord",
  take: "dthorgaEditorLink.handoffTake",
};

/** One handoff as the server sends it; `give` is the prompt with its first line, telling the session to take it. */
interface Handoff {
  id: string;
  repository: string;
  slice: string;
  name: string;
  mode: "build" | "plan";
  stops: string[];
  prompt: string;
  queued: string;
  queuedBy: string;
  taken: { by: string; time: string } | null;
  give: string;
}

interface Queue {
  folder: string;
  open: number;
  handoffs: Handoff[];
  unread: { file: string; why: string }[];
}

interface Place {
  row: string;
  uri: string;
  file: string;
  line: number;
  character: number;
  endCharacter: number;
  text: string;
}

interface RecordAnswer {
  ok: boolean;
  refusal?: string;
  places?: Place[];
  records?: { file: string; uri: string }[];
  missing?: string[];
}

/** What a view of saved work needs from the rest of the add-on: a way to ask the server (undefined while it isn't running), its log, and the
 * commands that show the log and start it again. */
export interface HandoffsHost {
  starting(): boolean;
  ask(): (<T>(method: string, params: object) => Promise<T>) | undefined;
  log(line: string): void;
  showLog: string;
  restart: string;
}

/** How long ago a time was, in words. */
export function ago(time: string): string {
  const minutes = Math.floor((Date.now() - Date.parse(time)) / 60000);
  if (!Number.isFinite(minutes)) {
    return time;
  }
  if (minutes < 1) {
    return "just now";
  }
  if (minutes < 60) {
    return `${minutes} min ago`;
  }
  const hours = Math.floor(minutes / 60);
  return hours < 48 ? `${hours} h ago` : `${Math.floor(hours / 24)} days ago`;
}

function kind(h: Handoff): string {
  return h.stops.length ? `${h.mode}, with a warning` : h.mode;
}

export class Row extends vscode.TreeItem {
  children: Row[] = [];
  handoff: Handoff | undefined;

  constructor(label: string, icon: string, description = "", tooltip = "", command?: vscode.Command) {
    super(label, vscode.TreeItemCollapsibleState.None);
    this.iconPath = new vscode.ThemeIcon(icon);
    this.description = description;
    this.tooltip = tooltip || undefined;
    this.command = command;
  }

  holding(children: Row[], open: boolean): Row {
    this.children = children;
    this.collapsibleState = open ? vscode.TreeItemCollapsibleState.Expanded : vscode.TreeItemCollapsibleState.Collapsed;
    return this;
  }
}

export function claudeInstalled(): boolean {
  return vscode.extensions.getExtension(CLAUDE_CODE) !== undefined;
}

/** Opens a new Claude Code panel with a prompt in its box, never sent. False when it did not open. */
export async function openInClaude(prompt: string, log: (line: string) => void): Promise<boolean> {
  if (!claudeInstalled()) {
    return false;
  }
  try {
    return await vscode.env.openExternal(vscode.Uri.parse(claudeCodeLink(vscode.env.uriScheme, prompt), true));
  } catch (error) {
    log(`Claude Code's link did not open: ${error}`);
    return false;
  }
}

/** Watches a folder, or the one it will be made in, and calls back once it has been still for a moment. `names` says which files
 * count. One folder at a time: watching another lets the first go. */
export class FolderWatch implements vscode.Disposable {
  private watcher: fs.FSWatcher | undefined;
  private watching = "";
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly names: (name: string) => boolean,
    private readonly changed: () => void,
    private readonly log: (line: string) => void,
  ) {}

  watch(folder: string): void {
    const target = fs.existsSync(folder) ? folder : path.dirname(folder);
    if (this.watcher && this.watching === target) {
      return;
    }
    this.watcher?.close();
    this.watcher = undefined;
    this.watching = target;
    try {
      const watcher = fs.watch(target, { persistent: false }, (_event, name) => {
        if (target === folder ? !name || this.names(name) : name === path.basename(folder)) {
          this.soon();
        }
      });
      watcher.on("error", () => {
        watcher.close();
        if (this.watcher === watcher) {
          this.watcher = undefined;
          this.soon();
        }
      });
      this.watcher = watcher;
    } catch (error) {
      this.log(`${target} can't be watched, so press Look again for what is new: ${error}`);
    }
  }

  dispose(): void {
    this.watcher?.close();
    this.watcher = undefined;
    if (this.timer) {
      clearTimeout(this.timer);
    }
  }

  private soon(): void {
    if (this.timer) {
      clearTimeout(this.timer);
    }
    this.timer = setTimeout(this.changed, SETTLE_MS);
  }
}

/** What can be done with a handoff not taken, for its rows and the pick. */
function actions(): { label: string; icon: string; command: string; detail: string }[] {
  return [
    { label: "Copy", icon: "copy", command: HANDOFF_COMMANDS.copy, detail: "The prompt, to paste into a session" },
    // Left out without Claude Code: it is gear this editor lacks, and Copy does the same job.
    ...(claudeInstalled()
      ? [
          {
            label: "Start in Claude Code",
            icon: "comment-discussion",
            command: HANDOFF_COMMANDS.start,
            detail: "A new panel with the prompt filled in; you press Enter to send it",
          },
        ]
      : []),
    { label: "Open the record at its rows", icon: "book", command: HANDOFF_COMMANDS.record, detail: "The design this work follows" },
    { label: "Mark taken", icon: "check", command: HANDOFF_COMMANDS.take, detail: `Takes it off this list, as "${TAKEN_BY}"` },
  ];
}

export class HandoffsView implements vscode.TreeDataProvider<Row>, vscode.TextDocumentContentProvider, vscode.Disposable {
  private readonly changed = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this.changed.event;
  private readonly pageChanged = new vscode.EventEmitter<vscode.Uri>();
  readonly onDidChange = this.pageChanged.event;
  private queue: Queue | undefined;
  private problem = "";
  private asked = 0;
  private readonly folder: FolderWatch;

  constructor(private readonly host: HandoffsHost) {
    this.folder = new FolderWatch(
      (name) => name.endsWith(".json"),
      () => void this.refresh(),
      (line) => host.log(line),
    );
  }

  /** Registers the view, its pages and its commands. */
  register(id: string): vscode.Disposable[] {
    const view = vscode.window.createTreeView(id, { treeDataProvider: this });
    const claude = () => void vscode.commands.executeCommand("setContext", HAS_CLAUDE, claudeInstalled());
    claude();
    const on = (command: string, act: (h: Handoff) => Promise<void>) =>
      vscode.commands.registerCommand(command, async (row?: unknown) => {
        const handoff = this.find(row) ?? (await this.choose("Which handoff?"));
        if (handoff) {
          await act(handoff);
        }
      });
    return [
      this,
      view,
      view.onDidChangeVisibility((e) => e.visible && this.changed.fire()),
      vscode.workspace.registerTextDocumentContentProvider(SCHEME, this),
      vscode.extensions.onDidChange(() => {
        claude();
        this.changed.fire();
      }),
      vscode.commands.registerCommand(HANDOFF_COMMANDS.refresh, () => this.refresh()),
      vscode.commands.registerCommand(HANDOFF_COMMANDS.pick, () => this.pick()),
      on(HANDOFF_COMMANDS.read, (h) => this.read(h)),
      on(HANDOFF_COMMANDS.copy, (h) => this.copy(h)),
      on(HANDOFF_COMMANDS.start, (h) => this.start(h)),
      on(HANDOFF_COMMANDS.record, (h) => this.record(h)),
      on(HANDOFF_COMMANDS.take, (h) => this.take(h)),
    ];
  }

  dispose(): void {
    this.folder.dispose();
  }

  getTreeItem(row: Row): vscode.TreeItem {
    return row;
  }

  getChildren(row?: Row): Row[] {
    return row ? row.children : this.rows();
  }

  provideTextDocumentContent(uri: vscode.Uri): string {
    const id = path.posix.basename(uri.path, ".md");
    const handoff = this.queue?.handoffs.find((h) => h.id === id);
    if (!handoff) {
      return "This handoff is not in the queue now.";
    }
    return handoff.taken ? handoff.prompt : handoff.give;
  }

  /** Asks the server for the queue again; an older answer arriving after a newer question is dropped. */
  async refresh(): Promise<void> {
    const mine = ++this.asked;
    const ask = this.host.ask();
    if (!ask) {
      this.queue = undefined;
      this.problem = "";
      this.changed.fire();
      return;
    }
    try {
      const said = await ask<Queue>(HANDOFFS, {});
      if (mine !== this.asked) {
        return;
      }
      this.queue = said;
      this.problem = "";
      this.folder.watch(said.folder);
      for (const h of said.handoffs) {
        this.pageChanged.fire(this.page(h));
      }
    } catch (error) {
      if (mine !== this.asked) {
        return;
      }
      this.queue = undefined;
      this.problem =
        (error as { code?: number }).code === METHOD_NOT_FOUND
          ? "The tool kit in use is older than 1.306.0, so it can't read them"
          : "The handoffs could not be read: the log says why";
      this.host.log(`The handoffs were not read: ${error}`);
    }
    this.changed.fire();
  }

  private rows(): Row[] {
    const command = (title: string, id: string): vscode.Command => ({ title, command: id });
    if (this.host.starting()) {
      return [new Row("Starting the Editor Link…", "sync~spin")];
    }
    if (!this.host.ask()) {
      return [
        new Row("The Editor Link is not running", "warning"),
        new Row("Show its log, to see why", "output", "", "", command("Show the log", this.host.showLog)),
        new Row("Start it again", "debug-restart", "", "", command("Start it again", this.host.restart)),
      ];
    }
    if (this.problem) {
      return [
        new Row(this.problem, "warning", "", this.problem),
        new Row("Look again", "refresh", "", "", command("Look again", HANDOFF_COMMANDS.refresh)),
        new Row("Show the log", "output", "", "", command("Show the log", this.host.showLog)),
      ];
    }
    if (!this.queue) {
      return [new Row("Reading the handoffs…", "sync~spin")];
    }
    const waiting = this.queue.handoffs.filter((h) => !h.taken);
    const out = waiting.map((h, index) => {
      const row = this.row(h, h.mode === "plan" ? "lightbulb" : "tools", `${h.repository} · ${kind(h)} · ${ago(h.queued)}`);
      row.contextValue = "handoff";
      const buttons = actions().map(
        (a) => new Row(a.label, a.icon, "", a.detail, { title: a.label, command: a.command, arguments: [h.id] }),
      );
      return row.holding(buttons, index === 0);
    });
    if (!waiting.length) {
      const words = "Nothing queued: Hand off on D'thorga Companion's Designs page saves one here";
      out.push(new Row(words, "info", "", words));
    }
    const taken = this.queue.handoffs
      .filter((h) => h.taken)
      .sort((a, b) => Date.parse(b.taken?.time ?? "") - Date.parse(a.taken?.time ?? ""))
      .slice(0, TAKEN_SHOWN);
    if (taken.length) {
      const rows = taken.map((h) => this.row(h, "check", `${h.taken?.by} · ${ago(h.taken?.time ?? "")}`));
      out.push(new Row("Taken", "archive", `the last ${rows.length}`).holding(rows, false));
    }
    if (this.queue.unread.length) {
      const files = this.queue.unread.map((u) => new Row(u.file, "warning", u.why, u.why));
      out.push(new Row("Files that could not be read", "warning", `${files.length}`).holding(files, false));
    }
    return out;
  }

  private row(h: Handoff, icon: string, description: string): Row {
    const lines = [
      `${h.slice}: ${h.name}`,
      `In ${h.repository}, to ${h.mode}. Queued by ${h.queuedBy}, ${new Date(h.queued).toLocaleString()}.`,
      ...(h.taken ? [`Taken by ${h.taken.by}, ${new Date(h.taken.time).toLocaleString()}.`] : []),
      ...(h.stops.length ? ["Still waiting on:", ...h.stops.map((s) => `  ${s}`)] : []),
      "Click: read the prompt",
    ];
    const row = new Row(`${h.slice}: ${h.name}`, h.stops.length && !h.taken ? "warning" : icon, description, lines.join("\n"), {
      title: "Read the prompt",
      command: HANDOFF_COMMANDS.read,
      arguments: [h.id],
    });
    row.id = h.id;
    row.handoff = h;
    return row;
  }

  /** The handoff a command was given: a row (from a menu) or an id (from a button). */
  private find(given: unknown): Handoff | undefined {
    const id = typeof given === "string" ? given : given instanceof Row ? given.handoff?.id : undefined;
    return id ? this.queue?.handoffs.find((h) => h.id === id) : undefined;
  }

  private async choose(title: string): Promise<Handoff | undefined> {
    await this.refresh();
    const waiting = this.queue?.handoffs.filter((h) => !h.taken) ?? [];
    if (!waiting.length) {
      void vscode.window.showInformationMessage(
        this.queue
          ? "No handoff is waiting: Hand off on D'thorga Companion's Designs page saves one."
          : this.problem || "D'thorga Editor Link is not running here: its log says why.",
      );
      return undefined;
    }
    const items = waiting.map((h) => ({
      label: h.slice,
      description: `${h.repository} · ${kind(h)} · ${ago(h.queued)}`,
      detail: h.name,
      handoff: h,
    }));
    return (await vscode.window.showQuickPick(items, { title, matchOnDescription: true, matchOnDetail: true }))?.handoff;
  }

  /** Every handoff and what can be done with it, from the keyboard. */
  private async pick(): Promise<void> {
    const handoff = await this.choose("Handoffs waiting");
    if (!handoff) {
      return;
    }
    const items = [
      ...actions(),
      { label: "Read the prompt", icon: "open-preview", command: HANDOFF_COMMANDS.read, detail: "As a page, before you give it" },
    ].map((a) => ({ label: `$(${a.icon}) ${a.label}`, detail: a.detail, command: a.command }));
    const picked = await vscode.window.showQuickPick(items, { title: `${handoff.slice}: ${handoff.name}` });
    if (picked) {
      await vscode.commands.executeCommand(picked.command, handoff.id);
    }
  }

  private page(h: Handoff): vscode.Uri {
    return vscode.Uri.from({ scheme: SCHEME, path: `/${h.id}.md` });
  }

  private async read(h: Handoff): Promise<void> {
    await vscode.commands.executeCommand("markdown.showPreview", this.page(h));
  }

  private async copy(h: Handoff): Promise<void> {
    await vscode.env.clipboard.writeText(h.give);
    vscode.window.setStatusBarMessage(`Copied ${h.slice}'s prompt: paste it into a session, which marks it taken`, 6000);
  }

  /** Opens a new Claude Code panel with the prompt in its box. Never sends it, and falls back only to Copy. */
  private async start(h: Handoff): Promise<void> {
    if (!(await openInClaude(h.give, (line) => this.host.log(line)))) {
      const picked = await vscode.window.showWarningMessage(
        `Claude Code did not open for ${h.slice}. Copy the prompt and paste it into a session instead.`,
        "Copy",
      );
      if (picked) {
        await this.copy(h);
      }
    }
  }

  private async record(h: Handoff): Promise<void> {
    const said = await this.request<RecordAnswer>(HANDOFF_RECORD, { id: h.id });
    if (!said) {
      return;
    }
    if (!said.ok) {
      void vscode.window.showWarningMessage(said.refusal ?? "The record could not be found.");
      return;
    }
    const places = said.places ?? [];
    if (!places.length) {
      const record = said.records?.[0];
      if (record) {
        await vscode.window.showTextDocument(vscode.Uri.parse(record.uri));
        void vscode.window.showInformationMessage(`${h.slice}'s rows were not found in its record, so it opens at the top.`);
      }
      return;
    }
    let place: Place | undefined = places[0];
    if (places.length > 1) {
      const items = places.map((p) => ({ label: p.row, description: `${p.file}:${p.line + 1}`, detail: p.text, place: p }));
      place = (
        await vscode.window.showQuickPick(items, {
          title: `${h.slice}'s rows${said.missing?.length ? ` (not found: ${said.missing.join(", ")})` : ""}`,
          matchOnDetail: true,
        })
      )?.place;
    }
    if (place) {
      const selection = new vscode.Range(place.line, place.character, place.line, place.endCharacter);
      await vscode.window.showTextDocument(vscode.Uri.parse(place.uri), { selection });
    }
  }

  private async take(h: Handoff): Promise<void> {
    const said = await this.request<{ ok: boolean; refusal?: string }>(TAKE_HANDOFF, { id: h.id, by: TAKEN_BY });
    if (said && !said.ok) {
      void vscode.window.showWarningMessage(`Not marked: ${said.refusal}`);
    } else if (said) {
      vscode.window.setStatusBarMessage(`${h.slice}'s handoff is marked taken`, 4000);
    }
    await this.refresh();
  }

  private async request<T>(method: string, params: object): Promise<T | undefined> {
    const ask = this.host.ask();
    if (!ask) {
      void vscode.window.showInformationMessage("D'thorga Editor Link is not running here: its log says why.");
      return undefined;
    }
    try {
      return await ask<T>(method, params);
    } catch (error) {
      this.host.log(`${method} was not answered: ${error}`);
      void vscode.window.showWarningMessage("The Editor Link could not answer: its log says why.");
      return undefined;
    }
  }
}
