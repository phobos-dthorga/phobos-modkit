// Claude Code hook (PostToolUse, Edit and Write): after a session changes a repository's config/decisions.json, runs the kit's own
// reader on it (decisions check) and tells the session at once if the file would be refused. One bad card or option id (a dot, a
// capital) makes the reader refuse the whole file, and the owner's Decisions page in D'thorga Companion stalls; on 18 Dec 2026 a
// gate let one through. Since kit 1.348.0 a card whose id was answered before is refused too. Asked for by the owner, 20 Dec 2026.
// The rule stays in one place, the kit's decisions check.
// Any fault in here, or a file that is not a decisions file, says nothing.

const path = require('path');
const { spawnSync } = require('child_process');
const { afterGuard } = require('./lib/guard.js');

const KIT_PYTHON = path.resolve(__dirname, '..', 'python');
const DECISIONS = /[\\/]config[\\/]decisions\.json$/;

/** What the kit's reader says against the file, or null when it reads it (or cannot be run). run stands in for spawnSync. */
function problemOf(file, run = spawnSync) {
  if (typeof file !== 'string' || !DECISIONS.test(file)) return null;
  const root = path.dirname(path.dirname(path.resolve(file)));
  // PHOBOS_HOOK_PYTHON names another Python (the kit's tests pass their own); the owner's PC has python on the PATH.
  const done = run(process.env.PHOBOS_HOOK_PYTHON || 'python', ['-m', 'phobos_modkit', 'decisions', 'check', '--root', root],
    { cwd: KIT_PYTHON, encoding: 'utf8', timeout: 25000, stdio: ['ignore', 'pipe', 'pipe'] });
  if (done.status !== 1) return null;
  return 'The owner\'s guard checked the file just changed: the kit\'s decisions check refuses ' +
    `${file}, as the gate will, and the owner's Decisions page may stall. Put it right now. Card and option ids are lower case ` +
    `letters, digits and dashes only, and an id is never used twice. The check said:\n${(done.stdout + done.stderr).trim().slice(0, 1500)}`;
}

if (require.main === module) afterGuard(data => problemOf(data.tool_input?.file_path));
module.exports = { problemOf };
