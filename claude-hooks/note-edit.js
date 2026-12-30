// Claude Code hook (PostToolUse, Edit, Write and NotebookEdit): notes which session edited a file of a repository, so that
// `claims files` can say whose an uncommitted change in a shared checkout is. A note is the file's path, the session's ID and process
// number, and the time: nothing of the file, and nothing of what was said. Notes stay on this PC, in D'thorga Companion's folder beside the
// claims board, one file for each session, and are removed after seven days. The owner's choice by card, 30 Dec 2026 (SC7).
// It says nothing and never holds an edit up: any fault in here is passed over. It cannot see an edit made by a script.

const fs = require('fs');
const path = require('path');
const { readInput } = require('./lib/guard.js');

const COMPANION = 'org.phobosdthorga.companion';
const KEPT_MS = 7 * 24 * 60 * 60 * 1000;

/** The notes' folder: beside the claims board. The kit's checkout_state.py reads the same. */
function folder(env = process.env, platform = process.platform) {
  if (env.PHOBOS_CLAIMS) return path.join(path.dirname(env.PHOBOS_CLAIMS), 'edit-notes');
  const home = env.HOME || env.USERPROFILE || '';
  const data = platform === 'win32' && env.LOCALAPPDATA ? env.LOCALAPPDATA
    : platform === 'darwin' ? path.join(home, 'Library', 'Application Support') : env.XDG_DATA_HOME || path.join(home, '.local', 'share');
  return path.join(data, COMPANION, 'edit-notes');
}

/** Whether a file lies in a git checkout: a session's scratch files are nobody else's business. */
function inCheckout(file) {
  for (let at = path.dirname(file), up; ; at = up) {
    if (fs.existsSync(path.join(at, '.git'))) return true;
    up = path.dirname(at);
    if (up === at) return false;
  }
}

/** Removes the notes of sessions that edited nothing for seven days. */
function tidy(where, now) {
  for (const name of fs.readdirSync(where)) {
    const file = path.join(where, name);
    if (name.endsWith('.jsonl') && now - fs.statSync(file).mtimeMs > KEPT_MS) fs.unlinkSync(file);
  }
}

/** Writes one note, or nothing for an edit with no file, no session or no checkout. */
function note(data, env = process.env, now = Date.now()) {
  const file = data.tool_input?.file_path ?? data.tool_input?.notebook_path;
  const id = data.session_id;
  if (typeof file !== 'string' || !/^[\w-]{1,200}$/.test(id ?? '')) return;
  const full = path.resolve(data.cwd || '.', file);
  if (!inCheckout(full)) return;
  const where = folder(env);
  const own = path.join(where, `${id}.jsonl`);
  const first = !fs.existsSync(own);
  fs.mkdirSync(where, { recursive: true });
  const at = new Date(now).toISOString().replace(/\.\d+Z$/, '+00:00');
  const pid = Number(env.CLAUDE_PID);
  const session = { program: 'claude-code', id, ...(Number.isInteger(pid) && pid > 0 ? { pid } : {}), seen: at };
  fs.appendFileSync(own, JSON.stringify({ path: full, session, at }) + '\n');
  if (first) tidy(where, now);
}

if (require.main === module) readInput(data => note(data));
module.exports = { folder, note };
