// Claude Code hook (PreToolUse, Bash and PowerShell): refuses a command that runs Python with a lone dash as its script.
// With nothing piped to it, such a Python waits for ever or is fed something never meant as a program; one such mistake filled
// C: with an 89 GB log, and another left 165 MB. Asked for by the owner, 4 Dec 2026.
// Text that only mentions it (inside quotes, a heredoc or a here-string) is let through. Any fault in here lets the command run.
// So is `python - </dev/null` with no other input: it reads an empty program and ends at once, so it can neither wait nor be fed.
// It was 593 of 869 refusals in ten days (30 Dec 2026), each one cancelling the whole command around a line that does nothing.

const { bare, guard } = require('./lib/guard.js');

const reason =
  'Blocked by the owner\'s guard: Python with a lone dash as its script reads its program from standard input, and has filled the disk twice. ' +
  'Write the script to a file with the Write tool, then run: python path/to/script.py </dev/null';

// Python, then any options that take no value, then a dash by itself.
const DASH = /(?:^|[\s;&|(`\\/])(?:python[\d.]*|py)(?:\.exe)?(?:[ \t]+-(?![cm])[A-Za-z0-9.]+)*[ \t]+-(?=$|[\s<>|;&)`])/.source;
// The rest of one command with no other input in it: a second `<` (a heredoc, a file) or a continued line ends the match.
const REST = /(?:>&|>(?!&)|[^\n;&|<>\\])*/.source;
const EMPTY_INPUT = `${REST}${/<[ \t]*\/dev\/null(?=$|[\s;&|)])/.source}${REST}${/(?:$|[\n;|]|&(?!>))/.source}`;
const LONE_DASH = new RegExp(`${DASH}(?!${EMPTY_INPUT})`, 'im');

function isLoneDash(command) {
  return LONE_DASH.test(bare(command));
}

/** This guard's verdict on a shell command: its reason to refuse, or null (shell-guards.js runs it with the others). */
const judge = command => (isLoneDash(command) ? reason : null);

if (require.main === module) guard(judge);
module.exports = { judge, isLoneDash };
