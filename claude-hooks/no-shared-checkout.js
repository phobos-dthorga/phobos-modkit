// Claude Code hook (PreToolUse, Bash and PowerShell): refuses git checkout or git restore of files, which throws away every
// session's uncommitted changes to them, not just the caller's. Several sessions share the owner's checkouts; on 17 and 18 Dec 2026
// such a command wiped another session's work. Asked for by the owner, 20 Dec 2026.
// Refused: git checkout with "--", ".", -f or --force; git restore, unless it only unstages (--staged without --worktree).
// Let through: switching or making a branch (git checkout main, git checkout -b x), and any command run in a worktree or clone of
// its own (a path holding "worktrees", as .claude/worktrees does, or any path on K:), where nobody else's work can be.
// Text that only mentions it (inside quotes, a heredoc or a here-string) is let through. Any fault in here lets the command run.

const { bare, guard } = require('./lib/bare.js');

const reason =
  'Blocked by the owner\'s guard: git checkout or git restore of files throws away every session\'s uncommitted changes to them, ' +
  'and several sessions share this checkout. Reverse only your own lines (by Edit or a script), after reading git diff; ' +
  'git restore --staged FILE to unstage is fine. In a worktree or clone of your own (on K:, or a path with "worktrees" in it), cd there first.';

const GIT = /(?:^|[\s(`;&|])git((?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*)\s+(checkout|restore)\b([^;&|\r\n]*)/g;

function discardsFiles(command) {
  const text = bare(command);
  for (const m of text.matchAll(GIT)) {
    const args = ` ${m[3]} `;
    if (m[2] === 'checkout') {
      if (/\s--\s|\s\.\s|\s-f\s|\s--force\s/.test(args)) return true;
    } else {
      const unstageOnly = /\s(--staged|-S)\s/.test(args) && !/\s(--worktree|-W)\s/.test(args);
      if (!unstageOnly) return true;
    }
  }
  return false;
}

// K: holds only agents' own clones, caches and staging (the owner's rule, 19 Nov 2026), so nobody else's work is there.
const OWN = /worktrees[\\/]|(?:^|[\s"'=])\/?[Kk]:?[\\/]/;

function inOwnWorktree(command, data) {
  return OWN.test(command) || OWN.test(` ${data?.cwd ?? ''}`);
}

if (require.main === module)
  guard((command, data) => (discardsFiles(command) && !inOwnWorktree(command, data) ? reason : null));
module.exports = { discardsFiles, inOwnWorktree };
