// The D'thorga side panel ("Here"): what the kit knows of the place the cursor is at, every row a button. It asks the server's
// `dthorga/here` and lays out what comes back; nothing here works anything out (docs/editors.md, "Buttons for everything").
import * as path from "path";
import * as vscode from "vscode";

/** A place as the server sends it: positions from 0, `text` the line itself, trimmed. */
export interface Spot {
  uri: string;
  file: string;
  line: number;
  character: number;
  endCharacter: number;
  text: string;
}

export interface Commit {
  hash: string;
  date: string;
  why: string;
  entry: boolean;
}

/** The server's answer to `dthorga/here`. */
export interface Here {
  outside?: boolean;
  repository?: string;
  ready?: boolean;
  thing?: { id: string; name: string; kind: string; file?: string; line?: number; at?: Spot } | null;
  name?: { text: string; kind?: string; words?: string } | null;
  declared?: Spot[];
  named?: Spot[];
  namedMore?: number;
  history?: Commit[];
  historyMore?: boolean;
  counted?: string;
  address?: string | null;
}

/** What the panel needs from the rest of the add-on. */
export interface PanelState {
  running: boolean;
  state: string; // "starting", "reading", "ready", "failed", "stopped"
  words: string;
  editor: vscode.TextEditor | undefined;
  here: Here | undefined;
  findings: vscode.Diagnostic[];
  following: boolean;
  keyFor(action: string): string;
}

/** The commands the rows run (registered in extension.ts). */
export const COMMANDS = {
  goTo: "dthorgaEditorLink.goTo",
  openInCompanion: "dthorgaEditorLink.openInCompanion",
  declared: "dthorgaEditorLink.goToDeclaration",
  named: "dthorgaEditorLink.showWhereNamed",
  outline: "dthorgaEditorLink.showOutline",
  find: "dthorgaEditorLink.findByName",
  back: "dthorgaEditorLink.goBack",
  followOn: "dthorgaEditorLink.followAlongOn",
  followOff: "dthorgaEditorLink.followAlongOff",
  log: "dthorgaEditorLink.showLog",
  restart: "dthorgaEditorLink.restart",
  keys: "dthorgaEditorLink.chooseKeys",
};

const KIND_ICONS: Record<string, string> = {
  class: "symbol-class",
  struct: "symbol-struct",
  interface: "symbol-interface",
  enum: "symbol-enum",
  method: "symbol-method",
  function: "symbol-function",
  field: "symbol-field",
  property: "symbol-property",
  def: "symbol-structure",
  "abstract def": "symbol-structure",
  "parent def": "symbol-structure",
  "translation key": "symbol-string",
};

class Row extends vscode.TreeItem {
  children: Row[] = [];

  constructor(label: string, icon?: string, command?: vscode.Command, open = false) {
    super(label, vscode.TreeItemCollapsibleState.None);
    if (icon) {
      this.iconPath = new vscode.ThemeIcon(icon);
    }
    if (command) {
      this.command = command;
    }
    this.collapsibleState = open ? vscode.TreeItemCollapsibleState.Expanded : vscode.TreeItemCollapsibleState.None;
  }

  holding(children: Row[], open = true): Row {
    this.children = children;
    this.collapsibleState = children.length
      ? open
        ? vscode.TreeItemCollapsibleState.Expanded
        : vscode.TreeItemCollapsibleState.Collapsed
      : vscode.TreeItemCollapsibleState.None;
    return this;
  }

  saying(description?: string, tooltip?: string): Row {
    if (description) {
      this.description = description;
    }
    if (tooltip) {
      this.tooltip = tooltip;
    }
    return this;
  }
}

function spotRow(spot: Spot, root: string | undefined): Row {
  const where = root ? path.relative(root, vscode.Uri.parse(spot.uri).fsPath) : spot.file;
  return new Row(`${path.basename(spot.file)}:${spot.line + 1}`, "go-to-file", {
    title: "Go there",
    command: COMMANDS.goTo,
    arguments: [spot],
  }).saying(spot.text || where, `Click: go to ${where}, line ${spot.line + 1}`);
}

function action(label: string, icon: string, command: string, key: string, args: unknown[] = []): Row {
  return new Row(label, icon, { title: label, command, arguments: args }).saying(key, key ? `Click, or ${key}` : "Click");
}

/** The rows, from the state: worked out each time the panel is drawn, so it never shows something stale. */
export function rows(s: PanelState): Row[] {
  const out: Row[] = [];
  if (!s.running) {
    out.push(
      new Row(s.state === "starting" ? "Starting the Editor Link…" : "The Editor Link is not running", "warning"),
      action("Show its log, to see why", "output", COMMANDS.log, ""),
      action("Start it again", "debug-restart", COMMANDS.restart, ""),
    );
    return out;
  }
  if (s.state === "reading") {
    out.push(new Row(s.words || "Reading how the folder fits together…", "sync~spin").saying("about 20 s the first time"));
  } else if (s.state === "failed") {
    out.push(new Row("The folder could not be read", "warning").saying(s.words, s.words));
  }
  const root = s.editor ? vscode.workspace.getWorkspaceFolder(s.editor.document.uri)?.uri.fsPath : undefined;
  const here = s.here;
  if (!s.editor) {
    out.push(new Row("Open a file, then click on a Def, a key or a method", "info"));
  } else if (here?.outside) {
    out.push(new Row("This file is not in a folder the Editor Link has open", "info"));
  } else if (here && !here.thing && !here.name) {
    out.push(new Row("Nothing the kit knows of is at the cursor", "info").saying("click on a Def, a key or a method"));
  }
  if (here?.thing) {
    const thing = here.thing;
    out.push(
      new Row(
        thing.name,
        KIND_ICONS[thing.kind] ?? "symbol-misc",
        thing.at ? { title: "Go to where it starts", command: COMMANDS.goTo, arguments: [thing.at] } : undefined,
      ).saying(thing.kind, `${thing.kind} ${thing.name}. Click: go to where it starts.${here.counted ? `\n${here.counted}` : ""}`),
    );
  }
  if (here?.name && here.name.text !== here.thing?.name) {
    out.push(new Row(`“${here.name.text}”`, "symbol-key").saying(here.name.words || here.name.kind || "", "The name at the cursor"));
  }
  if (here?.address) {
    out.push(action("Open it in D'thorga Companion", "link-external", COMMANDS.openInCompanion, s.keyFor("companion")));
  }
  if (here?.declared?.length) {
    out.push(new Row("Where it's declared", "symbol-namespace").holding(here.declared.map((d) => spotRow(d, root))));
  }
  if (here?.named?.length) {
    const more = here.namedMore ?? 0;
    const named = here.named.map((d) => spotRow(d, root));
    if (more) {
      named.push(action(`… and ${more} more: show them all`, "references", COMMANDS.named, s.keyFor("named")));
    }
    out.push(
      new Row(`Named in ${here.named.length + more} other place${here.named.length + more === 1 ? "" : "s"}`, "references").holding(
        named,
        here.named.length <= 12,
      ),
    );
  }
  if (here?.counted) {
    out.push(new Row("Connections", "type-hierarchy").saying(here.counted, here.counted));
  }
  if (here?.history?.length) {
    const open = here.address
      ? { title: "Open its history in D'thorga Companion", command: COMMANDS.openInCompanion, arguments: [] as unknown[] }
      : undefined;
    const commits = here.history.map((c) =>
      new Row(c.date, c.entry ? "notebook" : "git-commit", open).saying(
        c.why,
        `${c.date} · ${c.hash}\n${c.why}${open ? "\nClick: open its history in D'thorga Companion" : ""}`,
      ),
    );
    const count = `${here.history.length}${here.historyMore ? "+" : ""}`;
    out.push(new Row(`Changed in ${count} commit${count === "1" ? "" : "s"}`, "history").holding(commits, false));
  }
  if (s.findings.length) {
    const found = s.findings.map((d) =>
      new Row(d.message.split("\n")[0], d.severity === vscode.DiagnosticSeverity.Warning ? "warning" : "lightbulb", {
        title: "Go there",
        command: COMMANDS.goTo,
        arguments: [
          {
            uri: s.editor?.document.uri.toString() ?? "",
            file: "",
            line: d.range.start.line,
            character: d.range.start.character,
            endCharacter: d.range.end.character,
            text: "",
          } satisfies Spot,
        ],
      }).saying(`line ${d.range.start.line + 1}`, `${d.source ?? "kit"}: ${d.message}\nClick: go to line ${d.range.start.line + 1}`),
    );
    out.push(new Row(`The kit's findings in this file (${s.findings.length})`, "checklist").holding(found, found.length <= 8));
  }
  const things: Row[] = [
    action("Go to where it's declared", "go-to-file", COMMANDS.declared, s.keyFor("declared")),
    action("Show every place that names it", "references", COMMANDS.named, s.keyFor("named")),
    action("Go back to where I was", "arrow-left", COMMANDS.back, s.keyFor("back")),
    action("List what this file holds", "list-tree", COMMANDS.outline, s.keyFor("outline")),
    action("Find a Def or method by name", "search", COMMANDS.find, s.keyFor("find")),
    s.following
      ? action("Follow along is on: turn it off", "eye", COMMANDS.followOff, "")
      : action("Follow along is off: turn it on", "eye-closed", COMMANDS.followOn, ""),
    action("Keys: usual or easier", "keyboard", COMMANDS.keys, ""),
    action("Show the Editor Link's log", "output", COMMANDS.log, ""),
    action("Start the Editor Link again", "debug-restart", COMMANDS.restart, ""),
  ];
  out.push(new Row("Things to do", "tools").holding(things));
  return out;
}

/** The panel's data source: VS Code asks it for rows whenever `refresh` fires. */
export class HerePanel implements vscode.TreeDataProvider<Row> {
  private readonly changed = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this.changed.event;

  constructor(private readonly state: () => PanelState) {}

  refresh(): void {
    this.changed.fire();
  }

  getTreeItem(row: Row): vscode.TreeItem {
    return row;
  }

  getChildren(row?: Row): Row[] {
    return row ? row.children : rows(this.state());
  }
}
