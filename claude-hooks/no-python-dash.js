// Claude Code hook (PreToolUse, Bash and PowerShell): Python with a lone dash as its script never runs as it was written.
// With nothing fed to it, such a Python waits for ever or is fed something never meant as a program; one such mistake filled
// C: with an 89 GB log, and another left 165 MB. Asked for by the owner, 4 Dec 2026.
// `python - </dev/null` is the worst form, not a harmless one: on Windows /dev/null is a device Python takes for a keyboard, so it
// starts its prompt and prints errors for ever (279 MB in two minutes on 30 Dec 2026, when this guard let it through for a few minutes).
//
// It mends what it can (1.387.0; the owner, 31 Dec 2026: "It's happening literally all the time"). Of the 1,003 commands refused in
// the owner's transcripts since 9 Dec 2026, about three in four held no script at all: an empty Python between two real commands, and
// the refusal threw the real ones away. In Bash:
// - one that nothing is fed to becomes `true`, and the rest of the command runs;
// - one with a heredoc has the dash changed for a -c that reads the same script and runs it. That form has no prompt to start.
// Anything else (a pipe into it, a file, PowerShell) is refused as before. What is mended still meets every other guard and the
// person's own permission rules: this only changes the words, it never says yes.
//
// Text that only mentions it (inside quotes, a heredoc or a here-string) is let through. Any fault in here lets the command run.

const { bare, guard, masked } = require('./lib/guard.js');

const reason =
  'Blocked by the owner\'s guard: Python with a lone dash as its script reads its program from standard input, and has filled the disk twice. ' +
  'With </dev/null it is worse, not safer: on Windows it prints errors for ever. If the line has no script to run, leave it out; ' +
  'otherwise write the script to a file with the Write tool, then run: python path/to/script.py </dev/null';

function isLoneDash(command) {
  // Python, then any options that take no value, then a dash by itself.
  return /(?:^|[\s;&|(`\\/])(?:python[\d.]*|py)(?:\.exe)?(?:[ \t]+-(?![cm])[A-Za-z0-9.]+)*[ \t]+-(?=$|[\s<>|;&)`])/im.test(bare(command));
}

// Python and its options, up to the dash. -c, -m, -W and -X take a value, so what follows one of them is not the script.
const PYTHON = String.raw`(?:[\w.:~/-]*/)?(?:python[\d.]*|py)(?:\.exe)?(?:[ \t]+-(?![cmWX])[A-Za-z]+)*[ \t]+`;
const FROM_NOTHING = String.raw`<[ \t]*/dev/null|<<<[ \t]*(?:""|'')`;
const OUTPUT = String.raw`(?:[12]|&)?>[ \t]*/dev/null|[12]?>&[12]`;
// A whole command by itself: where one starts, the Python, plain arguments and redirections that feed it nothing, and where it ends.
const EMPTY = new RegExp(String.raw`(^|[;\n({]|&&|\|\||\b(?:then|do|else)[ \t])([ \t]*)` +
  String.raw`(${PYTHON}-(?:[ \t]*(?:${FROM_NOTHING}|${OUTPUT})|[ \t]+[^\s;|&<>(){}]+)*)(?=[ \t]*(?:$|[;\n)}|&]))`, 'g');
// The dash of one that has a heredoc in the same command.
const HEREDOC = new RegExp(String.raw`(^|[\s;&|({])(${PYTHON})-(?=[ \t](?:[^\n;|&<]|>&|&>|<(?!<))*<<-?[ \t]*[A-Za-z_])`, 'g');
const READS_IT = `-c 'import sys; exec(compile(sys.stdin.buffer.read(), "<stdin>", "exec"))'`;

/** The command mended so that no lone dash is left in it, or null when it can't be. */
function mended(command) {
  const text = masked(command);
  const changes = [
    ...[...text.matchAll(EMPTY)].map(m => [m.index + m[1].length + m[2].length, m[3].length, 'true']),
    ...[...text.matchAll(HEREDOC)].map(m => [m.index + m[1].length + m[2].length, 1, READS_IT]),
  ].sort((a, b) => b[0] - a[0]);
  let left = command;
  for (const [at, length, words] of changes) left = left.slice(0, at) + words + left.slice(at + length);
  return changes.length && !isLoneDash(left) ? left : null;
}

/** This guard's verdict on a shell command: null, { change } with the command mended, or its reason to refuse (shell-guards.js runs it with the others). */
function judge(command, data) {
  if (!isLoneDash(command)) return null;
  const change = data?.tool_name === 'Bash' ? mended(command) : null;
  return change === null ? reason : { change };
}

if (require.main === module) guard(judge);
module.exports = { judge, isLoneDash, mended };
