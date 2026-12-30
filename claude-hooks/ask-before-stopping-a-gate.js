// Claude Code hook (PreToolUse, TaskStop and KillShell): decides by itself whether a session may stop a background task that is a
// repository's gate. It asked the owner until 30 Dec 2026, and a question nobody is awake to answer holds a session for as long
// as they sleep: four of them waited 1.9 to 59.6 hours in two weeks, and three of those gates had ended by themselves meanwhile.
// The owner, that day: "Decide by itself, never ask". The file keeps its name, because the owner's settings name it.
//
//   Not a gate, or a gate still waiting its turn for the PC   stops
//   A gate that has run for less than 45 minutes              refused: let it finish, and do not ask the owner
//   A gate that has run for longer                            stops: a full gate takes under 15 minutes, so it has hung
//
// When a gate waits its turn (in the line of `claims run "PC heavy run"`, or in an older loop of `claims take`), the claims board says
// whether its turn has come, and since when. Whatever `claims run "PC heavy run"` runs counts as a gate. The command a task runs, and when, is read from the session's own transcript. Any fault in here lets it stop.

const fs = require('fs');
const path = require('path');
const { toolGuard } = require('./lib/guard.js');

const GATE = /check-all\.py|phobos_modkit\s+gate\b|\bgate\.py\b/;
const HUNG_MINUTES = 45;
const SLOT = 'pc heavy run';
const BOARD = 'org.phobosdthorga.companion/claims.json';

const reason = (command, minutes) =>
  'Refused by the owner\'s guard: this background task is a gate (' + command.replace(/\s+/g, ' ').slice(0, 120) + ') that has run for ' +
  `${minutes} min. Let it finish: you are told when it ends. Go on with work that does not need it, or end your turn. ` +
  `Do not ask the owner, who may be asleep. After ${HUNG_MINUTES} minutes it counts as hung, and this guard lets you stop it.`;

/** The shell command a background task runs and when it began (milliseconds, or null), from the session's transcript; or null. */
function taskOf(transcript, taskId) {
  if (!taskId || !/^[\w-]+$/.test(taskId)) return null;
  const lines = transcript.split('\n');
  let useId = null;
  for (const line of lines) {
    if (!line.includes(taskId) || !line.includes('"tool_result"')) continue;
    for (const c of JSON.parse(line).message?.content ?? []) {
      if (c.type !== 'tool_result') continue;
      const text = typeof c.content === 'string' ? c.content : (c.content ?? []).map(x => x.text ?? '').join(' ');
      if (new RegExp(`(?:background with ID:|to the background \\(ID:)\\s*${taskId}\\b`).test(text)) useId = c.tool_use_id;
    }
  }
  if (!useId) return null;
  for (const line of lines) {
    if (!line.includes(useId) || !line.includes('"tool_use"')) continue;
    const said = JSON.parse(line);
    for (const c of said.message?.content ?? [])
      if (c.type === 'tool_use' && c.id === useId && typeof c.input?.command === 'string')
        return { command: c.input.command, began: Date.parse(said.timestamp) || null };
  }
  return null;
}

function commandOfTask(transcript, taskId) {
  return taskOf(transcript, taskId)?.command ?? null;
}

/** The claims board's text: PHOBOS_CLAIMS, else D'thorga Companion's own folder. */
function boardText() {
  return fs.readFileSync(process.env.PHOBOS_CLAIMS || path.join(process.env.LOCALAPPDATA || '', BOARD), 'utf8');
}

const IN_LINE = /\bclaims\s+run\b/;

/** Whether a command is a gate: by its name, or by the heavy run it waits in line for. */
function isGate(command) {
  return GATE.test(command) || (IN_LINE.test(command) && command.toLowerCase().includes(SLOT));
}

/** When a gate itself began: its task's start, or, for one that waits its turn, when its turn came; 'waiting' when it has not. */
function gateBegan(task, board) {
  if (!/\bclaims\s+(?:take\b|run\b|"?\$)/.test(task.command) || !task.command.toLowerCase().includes(SLOT)) return task.began;
  let held;
  try {
    held = JSON.parse(board()).claims.find(c => String(c.what).trim().toLowerCase() === SLOT);
  } catch {
    return task.began;                               // no board to read: judged by the task's own start
  }
  if (!held) return 'waiting';
  const by = task.command.match(/--by[\s=]+(?:"([^"$]+)"|'([^']+)')/);
  const name = by && (by[1] ?? by[2]);
  if (!name) return task.began;                      // it names its session in a variable: whose turn it is cannot be told
  if (name !== held.by || (IN_LINE.test(task.command) && !held.run)) return 'waiting';
  const turn = Date.parse(held.taken);
  return turn && task.began && turn > task.began ? turn : task.began;
}

function verdict(data, read = file => fs.readFileSync(file, 'utf8'), board = boardText, now = Date.now()) {
  const taskId = data.tool_input?.task_id ?? data.tool_input?.shell_id;
  if (!data.transcript_path || !taskId) return null;
  const task = taskOf(read(data.transcript_path), taskId);
  if (!task || !isGate(task.command)) return null;
  const began = gateBegan(task, board);
  if (began === 'waiting' || !began) return null;
  const minutes = Math.floor((now - began) / 60000);
  return minutes < HUNG_MINUTES ? reason(task.command, Math.max(0, minutes)) : null;
}

if (require.main === module) toolGuard(data => verdict(data));
module.exports = { commandOfTask, verdict, HUNG_MINUTES };
