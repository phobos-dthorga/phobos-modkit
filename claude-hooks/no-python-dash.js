// Claude Code hook (PreToolUse, Bash and PowerShell): refuses a command that runs Python with a lone dash as its script.
// With nothing piped to it, such a Python waits for ever or is fed something never meant as a program; one such mistake filled
// C: with an 89 GB log, and another left 165 MB. Asked for by the owner, 4 Dec 2026.
// `python - </dev/null` is the worst form, not a harmless one: on Windows /dev/null is a device Python takes for a keyboard, so it
// starts its prompt and prints errors for ever (279 MB in two minutes on 30 Dec 2026, when this guard let it through for a few minutes).
// Text that only mentions it (inside quotes, a heredoc or a here-string) is let through. Any fault in here lets the command run.

const { bare, guard } = require('./lib/guard.js');

const reason =
  'Blocked by the owner\'s guard: Python with a lone dash as its script reads its program from standard input, and has filled the disk twice. ' +
  'With </dev/null it is worse, not safer: on Windows it prints errors for ever. If the line has no script to run, leave it out; ' +
  'otherwise write the script to a file with the Write tool, then run: python path/to/script.py </dev/null';

function isLoneDash(command) {
  // Python, then any options that take no value, then a dash by itself.
  return /(?:^|[\s;&|(`\\/])(?:python[\d.]*|py)(?:\.exe)?(?:[ \t]+-(?![cm])[A-Za-z0-9.]+)*[ \t]+-(?=$|[\s<>|;&)`])/im.test(bare(command));
}

/** This guard's verdict on a shell command: its reason to refuse, or null (shell-guards.js runs it with the others). */
const judge = command => (isLoneDash(command) ? reason : null);

if (require.main === module) guard(judge);
module.exports = { judge, isLoneDash };
