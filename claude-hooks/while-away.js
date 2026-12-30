// Claude Code hook (PreToolUse for AskUserQuestion and ExitPlanMode; PermissionRequest for every tool): while the owner is away, a
// question card or a plan is turned back with words, and a request for permission is answered no, so no session waits all night for a
// press. The owner, 30 Dec 2026: "infinitely waiting for the end-user to do something yet I'm asleep. What can we do about that?"
// Whether they are away, and every word, is the kit's `away judge` (python/phobos_modkit/away.py). It has no yes to give, and an answer
// that is not a refusal is passed over here too. Any fault in here lets the card or the request reach the owner as it always did.

const path = require('path');
const { spawnSync } = require('child_process');
const { readInput } = require('./lib/guard.js');

const KIT_PYTHON = path.resolve(__dirname, '..', 'python');

/** The kit's answer as text to pass on, or null. run stands in for spawnSync. */
function answerTo(data, run = spawnSync) {
  // PHOBOS_HOOK_PYTHON names another Python (the kit's tests pass their own); the owner's PC has python on the PATH.
  const done = run(process.env.PHOBOS_HOOK_PYTHON || 'python', ['-m', 'phobos_modkit', 'away', 'judge'],
    { cwd: KIT_PYTHON, encoding: 'utf8', timeout: 12000, stdio: ['pipe', 'pipe', 'ignore'], input: JSON.stringify(data) });
  if (done.status !== 0 || !done.stdout) return null;
  const said = JSON.parse(done.stdout).hookSpecificOutput;
  const refused = said?.permissionDecision === 'deny' || said?.decision?.behavior === 'deny';
  return refused ? JSON.stringify({ hookSpecificOutput: said }) : null;
}

if (require.main === module) {
  readInput(data => {
    const answer = answerTo(data);
    if (answer) process.stdout.write(answer);
  });
}
module.exports = { answerTo };
