// Claude Code hook (PreToolUse, Bash and PowerShell): every shell guard in one process, so a command waits for one start of
// Node.js rather than one per guard (about 100 ms each on the owner's PC, 20 Dec 2026). Refuses with the first guard's reason.
// A guard that faults is passed over, so the others still judge. Adding a shell guard: export judge from it and list it here.

const { guard } = require('./lib/guard.js');

const GUARDS = ['./no-python-dash.js', './no-commit-on-pipe.js', './no-shared-checkout.js', './no-history-rewrite.js',
  './no-home-made-line.js'];

/** The first refusal any shell guard gives a command, { change } when one mended it and the rest let that through, or null. */
function judgeAll(command, data) {
  let now = command;
  for (const file of GUARDS) {
    try {
      const reason = require(file).judge(now, data);
      if (reason?.change) now = reason.change;
      else if (reason) return reason;
    } catch { /* this guard faulted: let the others judge */ }
  }
  return now === command ? null : { change: now };
}

if (require.main === module) guard(judgeAll);
module.exports = { judgeAll, GUARDS };
