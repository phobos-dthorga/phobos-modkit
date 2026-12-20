// Claude Code hook (PreToolUse, Bash and PowerShell): refuses git commands that throw away, hide or sweep up other sessions'
// uncommitted work in a checkout several sessions share. On 17 and 18 Dec 2026 a checkout of a file wiped another session's work.
// Asked for by the owner, 20 Dec 2026 ("add the two guards", then "guards for the other repeated traps too").
// Refused, each with its own way round:
//   git checkout with "--", ".", -f or --force; git restore, unless it only unstages   (throws changes away)
//   git stash, push or save                                                          (hides everyone's changes)
//   git reset --hard; git clean -f                                                    (throws everything away)
//   git add -A, --all, ., -u or --update; git commit -a or --all                      (sweeps others' work into your commit)
// Let through: switching or making a branch, git restore --staged, git stash list, show, pop or apply, named paths, and any
// command in a tree of its own (lib/guard.js: worktrees, K:, temporary folders).
// Text that only mentions it (inside quotes, a heredoc or a here-string) is let through. Any fault in here lets the command run.

const { bare, guard, inOwnTree } = require('./lib/guard.js');

const OWN_TREE = 'In a worktree or clone of your own (on K:, in a temporary folder, or a path with "worktrees" in it), cd there first.';
const reasons = {
  discard: 'Blocked by the owner\'s guard: git checkout or git restore of files throws away every session\'s uncommitted changes ' +
    'to them, and several sessions share this checkout. Reverse only your own lines (by Edit or a script), after reading git diff; ' +
    `git restore --staged FILE to unstage is fine. ${OWN_TREE}`,
  stash: 'Blocked by the owner\'s guard: git stash takes every session\'s uncommitted changes out of this shared checkout, not ' +
    `just yours. Copy your own files aside to the scratchpad instead, or work in a worktree of your own. ${OWN_TREE}`,
  wipe: 'Blocked by the owner\'s guard: git reset --hard and git clean -f throw away every session\'s uncommitted work in this ' +
    `shared checkout. To move the branch without touching files, git reset --mixed REV (after checking each file). ${OWN_TREE}`,
  sweep: 'Blocked by the owner\'s guard: git add -A, ., -u or git commit -a sweeps other sessions\' work in this shared checkout ' +
    `into your commit. Name your own paths: git add -- path1 path2, then git commit -m ... -- path1 path2. ${OWN_TREE}`,
};

const GIT = /(?:^|[\s(`;&|])git((?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*)\s+(checkout|restore|stash|reset|clean|add|commit)\b([^;&|\r\n]*)/g;
const STASH_SAFE = /^\s*(list|show|pop|apply|drop|clear|branch|create|store)\b/;

/** The trap a command falls into in a shared checkout ('discard', 'stash', 'wipe' or 'sweep'), or null. */
function trapOf(command) {
  for (const m of bare(command).matchAll(GIT)) {
    const verb = m[2], args = ` ${m[3]} `;
    if (verb === 'checkout' && /\s--\s|\s\.\s|\s-f\s|\s--force\s/.test(args)) return 'discard';
    if (verb === 'restore' && !(/\s(--staged|-S)\s/.test(args) && !/\s(--worktree|-W)\s/.test(args))) return 'discard';
    if (verb === 'stash' && !STASH_SAFE.test(m[3])) return 'stash';
    if (verb === 'reset' && /\s--hard\s/.test(args)) return 'wipe';
    if (verb === 'clean' && /\s-[a-zA-Z]*f[a-zA-Z]*\s|\s--force\s/.test(args)) return 'wipe';
    if (verb === 'add' && /\s(-A|--all|\.|-u|--update)\s/.test(args)) return 'sweep';
    if (verb === 'commit' && /\s(--all|-[a-zA-Z]*a[a-zA-Z]*)\s/.test(args)) return 'sweep';
  }
  return null;
}

/** Whether a command throws away files: the first trap this guard knew, kept for the case list. */
function discardsFiles(command) {
  return trapOf(command) === 'discard';
}

/** This guard's verdict on a shell command: its reason to refuse, or null (shell-guards.js runs it with the others). */
function judge(command, data) {
  const trap = trapOf(command);
  return trap && !inOwnTree(command, data) ? reasons[trap] : null;
}

if (require.main === module) guard(judge);
module.exports = { judge, trapOf, discardsFiles, inOwnWorktree: inOwnTree };
