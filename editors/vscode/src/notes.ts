// The Notes view in the D'thorga side bar: the screen notes the person left in D'thorga Companion (Something's off, Ask a session),
// each with its buttons (docs/editors.md, "Screen notes"). The language server reads them; this add-on never opens a note's file
// itself, never marks one dealt with, and never sends a prompt or types one: the person does.
import * as vscode from "vscode";
import { ago, claudeInstalled, FolderWatch, HandoffsHost, openInClaude, Row } from "./handoffs";

const NOTES = "dthorga/notes";
const SCHEME = "dthorga-note";
const METHOD_NOT_FOUND = -32601;

export const NOTE_COMMANDS = {
  refresh: "dthorgaEditorLink.notesRefresh",
  pick: "dthorgaEditorLink.notesPick",
  read: "dthorgaEditorLink.noteRead",
  copy: "dthorgaEditorLink.noteCopy",
  start: "dthorgaEditorLink.noteStart",
  picture: "dthorgaEditorLink.notePicture",
};

/** One open note as the server sends it; `give` is what a session is given. */
interface Note {
  id: string;
  time: string;
  game: string;
  page: string;
  words: string;
  kind: "off" | "question";
  mayChange: { repository: string; files: string[] } | null;
  picture: string | null;
  give: string;
}

interface Notes {
  folder: string;
  open: number;
  notes: Note[];
}

class NoteRow extends Row {
  note: Note | undefined;
}

function title(note: Note): string {
  const words = note.words.replace(/\s+/g, " ").trim();
  return words || `${note.page}: no words, see its picture`;
}

function kind(note: Note): string {
  const said = note.kind === "question" ? "question" : "something's off";
  return note.mayChange ? `${said}, may change ${note.mayChange.repository}` : said;
}

/** What can be done with a note, for its rows and the pick. */
function actions(note: Note): { label: string; icon: string; command: string; detail: string }[] {
  return [
    { label: "Copy", icon: "copy", command: NOTE_COMMANDS.copy, detail: "The note as words for a session, to paste into one" },
    // Left out without Claude Code: it is gear this editor lacks, and Copy does the same job.
    ...(claudeInstalled()
      ? [
          {
            label: "Start in Claude Code",
            icon: "comment-discussion",
            command: NOTE_COMMANDS.start,
            detail: "A new panel with the note filled in; you press Enter to send it",
          },
        ]
      : []),
    // Left out where the note kept none.
    ...(note.picture
      ? [{ label: "Look at its picture", icon: "file-media", command: NOTE_COMMANDS.picture, detail: "The page as it was" }]
      : []),
  ];
}

export class NotesView implements vscode.TreeDataProvider<Row>, vscode.TextDocumentContentProvider, vscode.Disposable {
  private readonly changed = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this.changed.event;
  private said: Notes | undefined;
  private problem = "";
  private asked = 0;
  private readonly folder: FolderWatch;

  constructor(private readonly host: HandoffsHost) {
    // A note is a folder of its own, moved into place whole; its answer lands inside it, so any change counts.
    this.folder = new FolderWatch(
      () => true,
      () => void this.refresh(),
      (line) => host.log(line),
    );
  }

  /** Registers the view, its pages and its commands. */
  register(id: string): vscode.Disposable[] {
    const on = (command: string, act: (note: Note) => Promise<void>) =>
      vscode.commands.registerCommand(command, async (row?: unknown) => {
        const note = this.find(row) ?? (await this.choose());
        if (note) {
          await act(note);
        }
      });
    return [
      this,
      vscode.window.registerTreeDataProvider(id, this),
      vscode.workspace.registerTextDocumentContentProvider(SCHEME, this),
      vscode.extensions.onDidChange(() => this.changed.fire()),
      vscode.commands.registerCommand(NOTE_COMMANDS.refresh, () => this.refresh()),
      vscode.commands.registerCommand(NOTE_COMMANDS.pick, () => this.pick()),
      on(NOTE_COMMANDS.read, (note) => this.read(note)),
      on(NOTE_COMMANDS.copy, (note) => this.copy(note)),
      on(NOTE_COMMANDS.start, (note) => this.start(note)),
      on(NOTE_COMMANDS.picture, (note) => this.picture(note)),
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
    const id = uri.path.replace(/^\//, "").replace(/\.md$/, "");
    return this.said?.notes.find((note) => note.id === id)?.give ?? "This note is dealt with, or no longer there.";
  }

  /** Asks the server for the notes again; an older answer arriving after a newer question is dropped. */
  async refresh(): Promise<void> {
    const mine = ++this.asked;
    const ask = this.host.ask();
    this.problem = "";
    if (!ask) {
      this.said = undefined;
      this.changed.fire();
      return;
    }
    try {
      const said = await ask<Notes>(NOTES, {});
      if (mine !== this.asked) {
        return;
      }
      this.said = said;
      this.folder.watch(said.folder);
    } catch (error) {
      if (mine !== this.asked) {
        return;
      }
      this.said = undefined;
      this.problem =
        (error as { code?: number }).code === METHOD_NOT_FOUND
          ? "The tool kit in use is older than 1.340.0, so it can't read them"
          : "The notes could not be read: the log says why";
      this.host.log(`The screen notes were not read: ${error}`);
    }
    this.changed.fire();
  }

  private rows(): Row[] {
    const command = (label: string, id: string): vscode.Command => ({ title: label, command: id });
    if (this.host.starting()) {
      return [new Row("Starting the Editor Link…", "sync~spin")];
    }
    if (!this.host.ask()) {
      return [
        new Row("The Editor Link is not running", "warning"),
        new Row("Show its log, to see why", "output", "", "", command("Show the log", this.host.showLog)),
      ];
    }
    if (this.problem) {
      return [
        new Row(this.problem, "warning", "", this.problem),
        new Row("Look again", "refresh", "", "", command("Look again", NOTE_COMMANDS.refresh)),
      ];
    }
    if (!this.said) {
      return [new Row("Reading the notes…", "sync~spin")];
    }
    if (!this.said.notes.length) {
      const words = "No open notes: Something's off or Ask a session, on any page of D'thorga Companion, leaves one here";
      return [new Row(words, "info", "", words)];
    }
    return this.said.notes.map((note, index) => {
      const lines = [
        title(note),
        `On ${note.page}${note.game ? ` (${note.game})` : ""}, ${new Date(note.time).toLocaleString()}.`,
        ...(note.mayChange ? [`May change, in ${note.mayChange.repository}:`, ...note.mayChange.files.map((f) => `  ${f}`)] : []),
        "Click: read what a session is given",
      ];
      const icon = note.mayChange ? "edit" : note.kind === "question" ? "question" : "note";
      const row = new NoteRow(title(note), icon, `${note.page} · ${kind(note)} · ${ago(note.time)}`, lines.join("\n"), {
        title: "Read the note",
        command: NOTE_COMMANDS.read,
        arguments: [note.id],
      });
      row.id = note.id;
      row.note = note;
      const buttons = actions(note).map(
        (a) => new Row(a.label, a.icon, "", a.detail, { title: a.label, command: a.command, arguments: [note.id] }),
      );
      return row.holding(buttons, index === 0);
    });
  }

  /** The note a command was given: a row (from a menu) or an id (from a button). */
  private find(given: unknown): Note | undefined {
    const id = typeof given === "string" ? given : given instanceof NoteRow ? given.note?.id : undefined;
    return id ? this.said?.notes.find((note) => note.id === id) : undefined;
  }

  private async choose(): Promise<Note | undefined> {
    await this.refresh();
    const open = this.said?.notes ?? [];
    if (!open.length) {
      void vscode.window.showInformationMessage(
        this.said ? "No note is open." : this.problem || "D'thorga Editor Link is not running here: its log says why.",
      );
      return undefined;
    }
    const items = open.map((note) => ({ label: title(note), description: `${note.page} · ${kind(note)} · ${ago(note.time)}`, note }));
    return (await vscode.window.showQuickPick(items, { title: "Which note?", matchOnDescription: true }))?.note;
  }

  /** Every open note and what can be done with it, from the keyboard. */
  private async pick(): Promise<void> {
    const note = await this.choose();
    if (!note) {
      return;
    }
    const items = [
      ...actions(note),
      { label: "Read the note", icon: "open-preview", command: NOTE_COMMANDS.read, detail: "What a session is given, as a page" },
    ].map((a) => ({ label: `$(${a.icon}) ${a.label}`, detail: a.detail, command: a.command }));
    const picked = await vscode.window.showQuickPick(items, { title: title(note) });
    if (picked) {
      await vscode.commands.executeCommand(picked.command, note.id);
    }
  }

  private async read(note: Note): Promise<void> {
    await vscode.commands.executeCommand("markdown.showPreview", vscode.Uri.from({ scheme: SCHEME, path: `/${note.id}.md` }));
  }

  private async copy(note: Note): Promise<void> {
    await vscode.env.clipboard.writeText(note.give);
    vscode.window.setStatusBarMessage("Copied the note: paste it into a session", 6000);
  }

  /** Opens a new Claude Code panel with the note in its box. Never sends it, and falls back only to Copy. */
  private async start(note: Note): Promise<void> {
    if (!(await openInClaude(note.give, (line) => this.host.log(line)))) {
      const picked = await vscode.window.showWarningMessage(
        "Claude Code did not open for this note. Copy it and paste it into a session instead.",
        "Copy",
      );
      if (picked) {
        await this.copy(note);
      }
    }
  }

  private async picture(note: Note): Promise<void> {
    if (note.picture) {
      await vscode.commands.executeCommand("vscode.open", vscode.Uri.file(note.picture));
    }
  }
}
