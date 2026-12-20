// Claude Code hook (PreToolUse, Read, Edit, Write, NotebookEdit, Grep and Glob): refuses a path the file tools cannot use, and
// names the right one. The file tools take a path as it is, so a shell-escaped space ("Google\ Drive") is part of the name, and a
// folder name retyped from memory ("Google Guide" for "Google Drive") leads nowhere, or for Write makes a stray folder tree. The
// owner's past transcripts held 64 of the first and 80 of the second. Asked for by the owner, 20 Dec 2026.
// A near miss is a missing folder whose parent holds exactly one folder of a close name. A new file, or a new folder made by Write
// with only its file below it, is never judged. Any fault in here lets the tool run.

const fs = require('fs');
const { toolGuard } = require('./lib/guard.js');

// A near miss: a name of at least MIN_NAME letters, at most MAX_OFF letters (and a quarter of its length) from one folder beside
// it. Chosen by replaying the owner's past paths on 20 Dec 2026: every "Google Guide" is caught, and short worktree names are not.
const MIN_NAME = 6;
const MAX_OFF = 3;

const FIELDS = { Read: 'file_path', Edit: 'file_path', Write: 'file_path', NotebookEdit: 'notebook_path', Grep: 'path', Glob: 'path' };

/** Edit distance between two names, ignoring case. */
function distance(a, b) {
  a = a.toLowerCase(); b = b.toLowerCase();
  let row = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++)
      next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    row = next;
  }
  return row[b.length];
}

/** A Git Bash path (/d/x) as Windows reads it (D:/x); others unchanged. */
function windowsPath(p) {
  return process.platform === 'win32' ? p.replace(/^\/([a-zA-Z])(?=\/)/, (_, d) => `${d.toUpperCase()}:`) : p;
}

/** The reason a path cannot be what was meant, with the right one, or null. fsx stands in for fs in the case list. */
function problemOf(tool, given, fsx = fs) {
  if (typeof given !== 'string' || !given) return null;
  if (/\\ /.test(given))
    return 'Blocked by the owner\'s guard: the file tools take a path as it is, so "\\ " is part of the name. Write spaces plainly, ' +
      `as in: ${given.includes('/') ? given.replace(/\\([ ()&'"])/g, '$1') : given.replace(/\\ /g, ' ')}`;
  const full = windowsPath(given);
  if (fsx.existsSync(full)) return null;
  const parts = full.split(/[\\/]+/);
  const absolute = /^([a-zA-Z]:|)$/.test(parts[0]);
  if (!absolute) return null;
  // The last part a tool may rightly name before it exists: Read, Edit, NotebookEdit, Grep and Glob need every folder; Write
  // may make one new folder for its file.
  const judged = tool === 'Write' ? parts.length - 3 : parts.length - 2;
  const upTo = k => (k === 0 ? `${parts[0]}/` : parts.slice(0, k + 1).join('/'));   // the path down to part k
  let at = 1;                                                                     // the first part that does not exist
  while (at < parts.length && fsx.existsSync(upTo(at))) at++;
  if (at > judged || at >= parts.length) return null;
  const parent = upTo(at - 1);
  const name = parts[at];
  // Short names are left alone: sibling worktrees such as fa-s4 and fa-s5 are one letter apart, and either may be meant.
  if (name.length < MIN_NAME) return null;
  const near = fsx.readdirSync(parent, { withFileTypes: true })
    .filter(e => e.isDirectory() && e.name !== name && distance(e.name, name) <= Math.min(MAX_OFF, Math.floor(name.length / 4)))
    .map(e => e.name);
  if (near.length !== 1) return null;
  const right = [...parts.slice(0, at), near[0], ...parts.slice(at + 1)].join(given.includes('\\') && !given.includes('/') ? '\\' : '/');
  return `Blocked by the owner's guard: there is no folder "${name}" in ${parent}; it holds "${near[0]}". Copy paths rather than ` +
    `retyping them. Did you mean: ${right}`;
}

if (require.main === module)
  toolGuard(data => {
    const field = FIELDS[data.tool_name];
    return field ? problemOf(data.tool_name, data.tool_input?.[field]) : null;
  });
module.exports = { problemOf, distance };
