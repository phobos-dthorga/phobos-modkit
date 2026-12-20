// Claude Code hook (PreToolUse, Bash and PowerShell): refuses a git commit, push or tag chained after a pipe, as in
// `check-all.py | tail -2 && git commit`. The && sees only the last command of the pipe (tail), so a failed gate's commit has gone
// through (17 Nov 2026), and a refused claim was hidden the same way (18 Dec 2026). Asked for by the owner, 20 Dec 2026.
// Text that only mentions it (inside quotes, a heredoc or a here-string) is let through, as is a command that sets pipefail.
// Any fault in here lets the command run.

const { bare, guard } = require('./lib/guard.js');

const reason =
  'Blocked by the owner\'s guard: a git commit, push or tag is chained after a pipe, and && sees only the pipe\'s last command ' +
  '(tail), so a failed gate or a refused claim would still commit. Write the output to a file and chain on the command itself: ' +
  'gate > out.txt 2>&1 && git commit ...; then read out.txt.';

const GIT_WRITE = /(?:^|[\s(`])git(?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+(?:commit|push|tag)\b/;
const PIPE = /(?<!\|)\|(?![|&])|\|&/;

// In a | b | c, && sees only c: a and b fail unseen. That matters only when they do real work (a gate, a claim, a rebase, a
// build); a command that only shows something (git status, grep, head) may fail unseen. Found by replaying the owner's 53,530
// past commands on 20 Dec 2026, where most pipes before a commit were of that harmless kind.
const SHOWS_ONLY = new Set(['cat', 'echo', 'printf', 'grep', 'egrep', 'rg', 'ls', 'wc', 'head', 'tail', 'sed', 'awk', 'cut',
  'sort', 'uniq', 'tr', 'od', 'find', 'xxd', 'get-content', 'select-string', 'get-childitem', 'select-object', 'out-string']);
const GIT_SHOWS_ONLY = /^(status|log|diff|show|ls-remote|ls-files|rev-parse|rev-list|branch|describe|tag\s+(-l|--list|--sort)|config\s+--get|remote\s+-v|blame|shortlog|cat-file)\b/;

/** Whether a command whose failure a pipe hides only shows something. */
function showsOnly(segment) {
  let s = segment;
  // In X=$(a | b), git add $(a | b) or < <(a | b), the hidden command is a, after the last opening.
  const inner = Math.max(s.lastIndexOf('$('), s.lastIndexOf('<('));
  if (inner >= 0) s = s.slice(inner + 2);
  s = s.trim().replace(/^\(+/, '');
  while (/^[A-Za-z_]\w*=\S*\s/.test(s)) s = s.replace(/^[A-Za-z_]\w*=\S*\s+/, '');   // VAR=value prefixes
  const word = (s.match(/^[^\s]+/) || [''])[0].replace(/^.*[\\/]/, '').replace(/\.exe$/i, '').toLowerCase();
  if (word === 'git') return GIT_SHOWS_ONLY.test(s.replace(/^git(\s+-[Cc]\s+\S+|\s+--no-pager|\s+-c\s+\S+)*\s+/, ''));
  return SHOWS_ONLY.has(word);
}

function pipedIntoGit(command) {
  const text = bare(command);
  if (/\bpipefail\b/.test(text)) return false;
  for (const statement of text.split(/;|\r?\n/)) {
    const parts = statement.split(/&&|\|\|/);
    const at = parts.findLastIndex(p => GIT_WRITE.test(p));
    if (at <= 0) continue;
    for (const part of parts.slice(0, at)) {
      const hidden = part.split(PIPE).slice(0, -1);
      if (hidden.some(seg => !showsOnly(seg))) return true;
    }
  }
  return false;
}

/** This guard's verdict on a shell command: its reason to refuse, or null (shell-guards.js runs it with the others). */
const judge = command => (pipedIntoGit(command) ? reason : null);

if (require.main === module) guard(judge);
module.exports = { judge, pipedIntoGit, showsOnly };
