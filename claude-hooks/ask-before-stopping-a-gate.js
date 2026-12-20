// Claude Code hook (PreToolUse, TaskStop and KillShell): asks the owner before a session stops a background task that is a
// repository's gate. A stopped gate cannot release its build lock, so every later gate, the session's own and other sessions',
// waits 15 minutes for it and fails (24 Nov 2026, and after power cuts since). Sessions stopped a running gate 13 times in the
// owner's past transcripts. Asked for by the owner, 20 Dec 2026. It asks rather than refuses, because a gate can truly hang.
// The command a task runs is found in the session's own transcript. Any fault in here, or a task that is not a gate, lets it stop.

const fs = require('fs');
const { toolGuard } = require('./lib/guard.js');

const GATE = /check-all\.py|phobos_modkit\s+gate\b|\bgate\.py\b/;

const reason = command =>
  'The owner\'s guard asks: this background task is a gate (' + command.replace(/\s+/g, ' ').slice(0, 120) + '). A stopped gate ' +
  'leaves its build lock, and every session\'s next gate waits 15 minutes and fails. Let it finish unless it has truly hung. ' +
  'If it is stopped, remove its lock in K:/phobos-modkit/cache/locks once its pid is gone, and tell the other sessions.';

/** The shell command a background task runs, read from the session's transcript, or null. */
function commandOfTask(transcript, taskId) {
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
    for (const c of JSON.parse(line).message?.content ?? [])
      if (c.type === 'tool_use' && c.id === useId && typeof c.input?.command === 'string') return c.input.command;
  }
  return null;
}

function verdict(data, read = path => fs.readFileSync(path, 'utf8')) {
  const taskId = data.tool_input?.task_id ?? data.tool_input?.shell_id;
  if (!data.transcript_path || !taskId) return null;
  const command = commandOfTask(read(data.transcript_path), taskId);
  return command && GATE.test(command) ? { ask: reason(command) } : null;
}

if (require.main === module) toolGuard(data => verdict(data));
module.exports = { commandOfTask, verdict };
