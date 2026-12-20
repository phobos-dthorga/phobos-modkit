// Claude Code hook (PreToolUse, Bash and PowerShell): refuses what the owner's shared rules forbid outright: rewriting what is
// pushed (a force-push, moving or deleting a pushed tag) and skipping a repository's commit guard (--no-verify). Sessions force-
// pushed or moved a release tag three times in the owner's past transcripts. Asked for by the owner, 20 Dec 2026.
// Text that only mentions it (inside quotes, a heredoc or a here-string) is let through. Any fault in here lets the command run.

const { bare, guard } = require('./lib/guard.js');

const reasons = {
  force: 'Blocked by the owner\'s guard: the shared rules say never force-push or rewrite history. If the push was refused, ' +
    'fetch, rebase onto the remote (git rebase origin/main), run the gate again and push normally.',
  tag: 'Blocked by the owner\'s guard: a pushed tag or branch is never moved or deleted (the shared rules). Release a fixed ' +
    'version under a new tag instead. A tag that was never pushed may be deleted on its own (git tag -d NAME).',
  noVerify: 'Blocked by the owner\'s guard: --no-verify skips the repository\'s commit guard, which the shared rules never allow. ' +
    'Run the gate and chain the commit on it: gate > out.txt 2>&1 && git commit ...',
};

const GIT = /(?:^|[\s(`;&|])git((?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*)\s+(push|tag|commit|merge|rebase|cherry-pick|am)\b([^;&|\r\n]*)/g;

/** The rule a command breaks ('force', 'tag' or 'noVerify'), or null. */
function ruleBroken(command) {
  for (const m of bare(command).matchAll(GIT)) {
    const verb = m[2], args = ` ${m[3]} `;
    if (/\s--no-verify\s/.test(args) || (verb === 'commit' && /\s-[a-zA-Z]*n[a-zA-Z]*\s/.test(args))) return 'noVerify';
    if (verb === 'push') {
      if (/\s(-f|--force|--force-with-lease(=\S+)?|--force-if-includes|--mirror)\s|\s\+\S+/.test(args)) return 'force';
      if (/\s(-d|--delete)\s|\s:\S+/.test(args)) return 'tag';
    }
    if (verb === 'tag' && /\s(-f|--force)\s/.test(args)) return 'tag';
    // Deleting a tag nobody has seen yet is fine; deleting one and pushing in the same breath is moving it.
    if (verb === 'tag' && /\s(-d|--delete)\s/.test(args) && /\bgit\b[^;&|\r\n]*\spush\b/.test(bare(command))) return 'tag';
  }
  if (/\bgh\s+release\s+delete\b[^;&|\r\n]*--cleanup-tag/.test(bare(command))) return 'tag';
  return null;
}

/** This guard's verdict on a shell command: its reason to refuse, or null (shell-guards.js runs it with the others). */
const judge = command => reasons[ruleBroken(command)] ?? null;

if (require.main === module) guard(judge);
module.exports = { judge, ruleBroken };
