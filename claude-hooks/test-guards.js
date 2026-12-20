// Tests for the owner's command guards: node test-guards.js prints each case that went wrong and exits 1 if any did.
const { isLoneDash } = require('./no-python-dash.js');
const { pipedIntoGit } = require('./no-commit-on-pipe.js');
const { discardsFiles, inOwnWorktree } = require('./no-shared-checkout.js');

let failed = 0;
function expect(name, got, want, command) {
  if (got !== want) { failed++; console.log(`FAIL ${name}: wanted ${want} for: ${command}`); }
}

for (const [c, want] of [
  ['python - <<EOF\nprint(1)\nEOF', true],
  ['cat x.py | python -', true],
  ['python script.py </dev/null', false],
  ['echo "python -"', false],
]) expect('lone dash', isLoneDash(c), want, c);

for (const [c, want] of [
  ['python scripts/check-all.py 2>&1 | tail -2 && git add a && git commit -m x', true],
  ['python -m phobos_modkit claims take "x" --by y | tail -1 && git commit -m x', true],
  ['gate | tail && git push', true],
  ['cd x && check-all.py | Select-Object -Last 3 && git -C repo commit -m x', true],
  ['python scripts/check-all.py > out.txt 2>&1 && git commit -m x; tail out.txt', false],
  ['python scripts/check-all.py && git commit -m "a | b"', false],
  ['git log --oneline | head -3', false],
  ['git commit -m x && git log | head', false],
  ['set -o pipefail; gate | tail && git commit -m x', false],
  ['gate || echo failed | tee log && git status', false],
  ['git commit -F - <<EOF\nfix a | b\nEOF', false],
  ['a | b; git commit -m x', false],
  ['git rebase origin/main 2>&1 | tail -1 && python scripts/check-all.py > g.txt 2>&1 && git push', true],
  ['cargo build 2>&1 | tail -3 && git commit -m x', true],
  ['git status -sb | head -3 && git tag v1.0.0 && git push -q origin v1.0.0', false],
  ['git diff --cached --stat | tail -1 && python scripts/check-all.py > g.txt 2>&1 && git commit -q -m x', false],
  ['P=$(git status --short | grep -v x | cut -c4-) && git add -- $P && git commit -m x', false],
  ['X=$(python gate.py | tail -1) && git commit -m x', true],
  ['git add -- $(git status --short | awk x) && gate > g.txt && git commit -m x', false],
  ['mapfile -t P < <(tr -d x < f.txt | sort) && git commit -m x -- "${P[@]}"', false],
  ['git commit -F msg.txt 2>&1 | tail -2 && git tag v1 && git push origin v1', true],
  ['python -m phobos_modkit decisions list --root . | tail -3 && git commit -m x', true],
  ['git push 2>&1 | tail -2 && git tag v1 && git push origin v1', true],
]) expect('commit on pipe', pipedIntoGit(c), want, c);

for (const [c, want] of [
  ['git checkout -- config/decisions.json', true],
  ['git checkout HEAD~1 -- src/a.cs', true],
  ['git checkout .', true],
  ['git checkout -f main', true],
  ['git restore config/decisions.json', true],
  ['git restore --source=HEAD a.txt', true],
  ['git restore --staged --worktree a.txt', true],
  ['git -C "D:/x" checkout -- a', true],
  ['cd repo && git checkout -- a && git status', true],
  ['git checkout main', false],
  ['git checkout -b new-branch', false],
  ['git restore --staged a.txt', false],
  ['git commit -m "git checkout -- a"', false],
  ['git status', false],
]) expect('shared checkout', discardsFiles(c), want, c);

expect('own worktree', inOwnWorktree('git -C K:/phobos-rimworld/worktrees/x checkout -- a', {}), true, 'K worktree');
expect('own worktree', inOwnWorktree('git checkout -- a', { cwd: 'D:/repo/.claude/worktrees/abc' }), true, 'claude worktree');
expect('own worktree', inOwnWorktree('git checkout -- a', { cwd: 'D:/repo' }), false, 'shared checkout');
expect('own worktree', inOwnWorktree('cd K:/phobos-companion-199 && git checkout -q v0.198.0 -- src', {}), true, 'K clone');
expect('own worktree', inOwnWorktree('cd /k/scratch && git checkout -- a', {}), true, 'K clone, bash path');
expect('own worktree', inOwnWorktree('git checkout -- a', { cwd: 'K:\\phobos-rimworld\\x' }), true, 'K cwd');
expect('own worktree', inOwnWorktree('cd "d:/Kits/repo" && git checkout -- a', {}), false, 'D path with a K folder');

console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
