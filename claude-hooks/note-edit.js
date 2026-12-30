// Claude Code hook (PostToolUse, Edit, Write and NotebookEdit): notes which session edited a file of a repository, so that
// `claims files` can say whose an uncommitted change in a shared checkout is. A note is the file's path, the session's ID and process
// number, and the time: nothing of the file, and nothing of what was said. Notes stay on this PC, in D'thorga Companion's folder beside the
// claims board, one file for each session, and are removed after seven days. The owner's choice by card, 30 Dec 2026 (SC7).
//
// Where another session noted the same file lately, it then asks the kit whether the two would clash (`clashes at-edit`), and tells this
// session once for each place (the owner's yes of 30 Dec 2026, by card: "Yes, a warning"). Every word is the kit's. It asks at most every
// three minutes, so edits stay quick, and never where nobody else was in that file.
// It never holds an edit up or takes one back: any fault in here is passed over. It cannot see an edit made by a script.

const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');
const { readInput } = require('./lib/guard.js');

const COMPANION = 'org.phobosdthorga.companion';
const KIT_PYTHON = path.resolve(__dirname, '..', 'python');
const KEPT_MS = 7 * 24 * 60 * 60 * 1000;
const LATELY_MS = 2 * 24 * 60 * 60 * 1000;
const ASK_AGAIN_MS = 3 * 60 * 1000;
const TOLD = '.told.json';                  // what a session was told already: the kit's, clashes.py

/** The notes' folder: beside the claims board. The kit's checkout_state.py reads the same. */
function folder(env = process.env, platform = process.platform) {
  if (env.PHOBOS_CLAIMS) return path.join(path.dirname(env.PHOBOS_CLAIMS), 'edit-notes');
  const home = env.HOME || env.USERPROFILE || '';
  const data = platform === 'win32' && env.LOCALAPPDATA ? env.LOCALAPPDATA
    : platform === 'darwin' ? path.join(home, 'Library', 'Application Support') : env.XDG_DATA_HOME || path.join(home, '.local', 'share');
  return path.join(data, COMPANION, 'edit-notes');
}

/** The checkout a file lies in, or null: a session's scratch files are nobody else's business. */
function checkoutOf(file) {
  for (let at = path.dirname(file), up; ; at = up) {
    if (fs.existsSync(path.join(at, '.git'))) return at;
    up = path.dirname(at);
    if (up === at) return null;
  }
}

/** Removes the notes of sessions that edited nothing for seven days, and what they were told. */
function tidy(where, now) {
  for (const name of fs.readdirSync(where)) {
    const file = path.join(where, name);
    if ((name.endsWith('.jsonl') || name.endsWith(TOLD)) && now - fs.statSync(file).mtimeMs > KEPT_MS) fs.unlinkSync(file);
  }
}

/** Writes one note, or nothing for an edit with no file, no session or no checkout. Returns where it was: { file, top, id, where }. */
function note(data, env = process.env, now = Date.now()) {
  const file = data.tool_input?.file_path ?? data.tool_input?.notebook_path;
  const id = data.session_id;
  if (typeof file !== 'string' || !/^[\w-]{1,200}$/.test(id ?? '')) return null;
  const full = path.resolve(data.cwd || '.', file);
  const top = checkoutOf(full);
  if (!top) return null;
  const where = folder(env);
  const own = path.join(where, `${id}.jsonl`);
  const first = !fs.existsSync(own);
  fs.mkdirSync(where, { recursive: true });
  const at = new Date(now).toISOString().replace(/\.\d+Z$/, '+00:00');
  const pid = Number(env.CLAUDE_PID);
  const session = { program: 'claude-code', id, ...(Number.isInteger(pid) && pid > 0 ? { pid } : {}), seen: at };
  fs.appendFileSync(own, JSON.stringify({ path: full, session, at }) + '\n');
  if (first) tidy(where, now);
  return { file: full, top, id, where };
}

/** Whether another session noted a file at the same place of a checkout in the last two days, and the kit was not asked just now. */
function worthAsking({ file, top, id, where }, now = Date.now()) {
  const told = path.join(where, `${id}${TOLD}`);
  if (fs.existsSync(told) && now - fs.statSync(told).mtimeMs < ASK_AGAIN_MS) return false;
  const plain = text => text.replaceAll('\\', '/').toLowerCase();
  const ending = '/' + plain(path.relative(top, file));
  return fs.readdirSync(where).some(name => {
    const notes = path.join(where, name);
    if (!name.endsWith('.jsonl') || name === `${id}.jsonl` || now - fs.statSync(notes).mtimeMs > LATELY_MS) return false;
    return fs.readFileSync(notes, 'utf8').split('\n').some(line => {
      try {
        const one = JSON.parse(line);
        return now - Date.parse(one.at) <= LATELY_MS && plain(one.path).endsWith(ending);
      } catch { return false; }
    });
  });
}

/** The kit's words for this session as the hook's answer, or null. run stands in for spawnSync. */
function warning(data, run = spawnSync) {
  const done = run(process.env.PHOBOS_HOOK_PYTHON || 'python', ['-m', 'phobos_modkit', 'clashes', 'at-edit'],
    { cwd: KIT_PYTHON, encoding: 'utf8', timeout: 8000, stdio: ['pipe', 'pipe', 'ignore'], input: JSON.stringify(data) });
  if (done.status !== 0 || !done.stdout) return null;
  const words = JSON.parse(done.stdout).hookSpecificOutput?.additionalContext;
  return typeof words === 'string' ? JSON.stringify({ hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext: words } }) : null;
}

if (require.main === module) {
  readInput(data => {
    const noted = note(data);
    const said = noted && worthAsking(noted) ? warning({ ...data, cwd: path.resolve(data.cwd || '.'), tool_response: undefined }) : null;
    if (said) process.stdout.write(said);
  });
}
module.exports = { folder, note, worthAsking, warning };
