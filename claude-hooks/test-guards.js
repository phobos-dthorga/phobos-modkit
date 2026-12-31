// Tests for the owner's command guards: node test-guards.js prints each case that went wrong and exits 1 if any did.
const { isLoneDash, judge: dash, mended } = require('./no-python-dash.js');
const { judgeAll } = require('./shell-guards.js');
const { pipedIntoGit } = require('./no-commit-on-pipe.js');
const { trapOf, discardsFiles, inOwnWorktree } = require('./no-shared-checkout.js');
const { ruleBroken } = require('./no-history-rewrite.js');
const { homeMade } = require('./no-home-made-line.js');
const { commandOfTask, verdict } = require('./ask-before-stopping-a-gate.js');
const { problemOf: pathProblem, distance } = require('./paths-as-written.js');
const { problemOf: decisionsProblem } = require('./check-decisions-file.js');

let failed = 0;
function expect(name, got, want, command) {
  if (got !== want) { failed++; console.log(`FAIL ${name}: wanted ${want} for: ${command}`); }
}

for (const [c, want] of [
  ['python - <<EOF\nprint(1)\nEOF', true],
  ['cat x.py | python -', true],
  ['python script.py </dev/null', false],
  ['echo "python -"', false],
  // On Windows this one loops for ever, printing errors: never let it through.
  ['python - </dev/null', true],
  ['cd x; python - </dev/null 2>/dev/null; grep -n a b', true],
]) expect('lone dash', isLoneDash(c), want, c);

// What it mends, and what the command becomes; null where it still refuses.
const READS = `-c 'import sys; exec(compile(sys.stdin.buffer.read(), "<stdin>", "exec"))'`;
for (const [c, want] of [
  ['cd "D:/a b" && python - 2>/dev/null </dev/null; grep -n "python -" a.md', 'cd "D:/a b" && true; grep -n "python -" a.md'],
  ['ls\npython - </dev/null 2>/dev/null\nls', 'ls\ntrue\nls'],
  ['python -', 'true'],
  ['python -I - >/dev/null 2>&1 </dev/null & wait', 'true & wait'],
  ['python - --version </dev/null 2>/dev/null; ls', 'true; ls'],
  ['for l in a b; do python - "$l" </dev/null; done', 'for l in a b; do true; done'],
  ['python - <<<"" 2>/dev/null || true', 'true || true'],
  ["python - 2>/dev/null; cat > a.py <<'EOF'\npython - </dev/null\nEOF", "true; cat > a.py <<'EOF'\npython - </dev/null\nEOF"],
  ["x=1; python - one 2>&1 <<'EOF' && ls\nprint(1)\nEOF", `x=1; python ${READS} one 2>&1 <<'EOF' && ls\nprint(1)\nEOF`],
  ['python -I - <<EOF\nprint(1)\nEOF\npython - </dev/null', `python -I ${READS} <<EOF\nprint(1)\nEOF\ntrue`],
  ['cat x.py | python -', null],
  ['cat x.py | python - 2>/dev/null; ls', null],
  ['python - < x.py', null],
  ['python - <<< "print(1)"', null],
  ['python - </dev/null; cat x.py | python -', null],
]) expect('mended', mended(c), want, c);
expect('mended', typeof dash('python - 2>$null; ls', { tool_name: 'PowerShell' }), 'string', 'PowerShell is refused');
expect('mended', judgeAll('python - </dev/null; ls', { tool_name: 'Bash' }).change, 'true; ls', 'through every guard');
expect('mended', typeof judgeAll('python - </dev/null; git stash', { tool_name: 'Bash', cwd: 'D:/repo' }), 'string', 'another guard still refuses');
expect('mended', judgeAll('ls', { tool_name: 'Bash' }), null, 'nothing to say');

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

for (const [c, want] of [
  ['git stash', 'stash'],
  ['git stash -u -q && git checkout -q --detach origin/main', 'stash'],
  ['git stash push -m x -- a.txt', 'stash'],
  ['git stash list', null],
  ['git stash pop', null],
  ['git reset --hard origin/main', 'wipe'],
  ['git reset -q --mixed abc123', null],
  ['git clean -fdq -e .local', 'wipe'],
  ['git clean -n', null],
  ['git add -A', 'sweep'],
  ['git add . && git commit -m x', 'sweep'],
  ['git add -u', 'sweep'],
  ['git add -- src/a.cs docs/b.md', null],
  ['git add -A src tests', 'sweep'],
  ['git commit -am "x"', 'sweep'],
  ['git commit -a -m x', 'sweep'],
  ['git commit -q -F msg.txt -- a b', null],
  ['git commit --amend --no-edit', null],
  ['git checkout -- a', 'discard'],
  ['git commit -m "git add -A then git stash"', null],
]) expect('shared checkout trap', trapOf(c), want, c);
expect('own tree', inOwnWorktree('cd /c/Users/phobo/AppData/Local/Temp/x.wiki && git add -A', {}), true, 'temp clone');
expect('own tree', inOwnWorktree('cd "$USERPROFILE/AppData/Local/Temp/w" && git add -A', {}), true, 'temp clone by variable');

for (const [c, want] of [
  ['git push --force origin main', 'force'],
  ['git push -f', 'force'],
  ['git push --force-with-lease', 'force'],
  ['git push origin +main', 'force'],
  ['git push -q origin main', null],
  ['git push origin HEAD:main', null],
  ['git push origin v1.2.0', null],
  ['git push origin :refs/tags/v1.0.0', 'tag'],
  ['git push --delete origin v1.0.0', 'tag'],
  ['git tag -f v1.0.0', 'tag'],
  ['git tag -d v1.10.0 && git tag v1.10.0 && git push origin v1.10.0', 'tag'],
  ['git tag -d v9.9.9-mistake', null],
  ['gh release delete v1.9.0 --yes --cleanup-tag', 'tag'],
  ['git commit --no-verify -m x', 'noVerify'],
  ['git commit -n -m x', 'noVerify'],
  ['git push --no-verify', 'noVerify'],
  ['git commit -m "never --no-verify"', null],
  ['git tag v1.0.0 && git push origin v1.0.0', null],
]) expect('history', ruleBroken(c), want, c);

const files_ = { 'D:/s/gates.sh': 'B="x"\nuntil python -m phobos_modkit claims take "PC heavy run" --by "$B" >/dev/null; do sleep 10; done\npython check-all.py' };
const readScript = file => { const f = file.replace(/\\/g, '/').replace(/^.*(?=D:\/s\/)/, ''); if (!(f in files_)) throw new Error('none'); return files_[f]; };
for (const [c, want] of [
  ['until python -m phobos_modkit claims take "PC heavy run" --by "a"; do sleep 10; done; python scripts/check-all.py', true],
  ['while ! python -m phobos_modkit claims take "PC heavy run" --by a >/dev/null 2>&1; do sleep 15; done && gate', true],
  ['for i in $(seq 90); do if python -m phobos_modkit claims take "PC heavy run" --by a; then break; fi; sleep 20; done', true],
  ['S="PC heavy run"; until python -m phobos_modkit claims take "$S" --by a; do sleep 5; done', true],
  ['until ! python -m phobos_modkit claims list | grep -q "PC heavy run"; do sleep 5; done', true],
  ['cat > /tmp/g.sh <<EOF\nuntil claims take "PC heavy run" --by a; do sleep 9; done\nEOF', true],
  ['while (-not $ok) { python -m phobos_modkit claims take "PC heavy run" --by a; $ok = $?; Start-Sleep 10 }', true],
  ['S=D:/s; bash $S/gates.sh', true],
  ['bash "D:/s/gates.sh"', true],
  ['bash D:/s/other.sh', false],
  ['python -m phobos_modkit claims run "PC heavy run" --by a -- bash land.sh', false],
  ['python -m phobos_modkit claims take "PC heavy run" --by a && gate; python -m phobos_modkit claims release "PC heavy run" --by a', false],
  ['for c in "row 1" "PC heavy run"; do python -m phobos_modkit claims take "$c" --by a; done', false],
  ['until python -m phobos_modkit claims take "config/x.json" --by a; do sleep 10; done', false],
  ['until curl -s localhost; do sleep 1; done; python -m phobos_modkit claims take "PC heavy run" --by a', false],
  ['git commit -m "until claims take PC heavy run; do sleep 10; done"', false],
  ['git commit -F - <<EOF\nuntil claims take "PC heavy run"; do sleep 10; done\nEOF', false],
]) expect('home-made line', homeMade(c, { cwd: '.' }, readScript), want, c);

const transcript = [
  { timestamp: '2026-12-30T01:00:00.000Z', message: { content: [{ type: 'tool_use', id: 'u1', name: 'Bash', input: { command: 'python scripts/check-all.py > g.txt 2>&1 && git commit -m x' } }] } },
  { message: { content: [{ type: 'tool_result', tool_use_id: 'u1', content: 'Command running in background with ID: bgate1. Output is being written to: x' }] } },
  { message: { content: [{ type: 'tool_use', id: 'u2', name: 'Bash', input: { command: 'npm run dev' } }] } },
  { message: { content: [{ type: 'tool_result', tool_use_id: 'u2', content: [{ type: 'text', text: 'Command was moved to the background (ID: bdev2) so that' }] }] } },
  { timestamp: '2026-12-30T01:00:00.000Z', message: { content: [{ type: 'tool_use', id: 'u3', name: 'Bash', input: { command: 'until python -m phobos_modkit claims take "PC heavy run" --by "session a"; do sleep 15; done; python scripts/check-all.py' } }] } },
  { message: { content: [{ type: 'tool_result', tool_use_id: 'u3', content: 'Command running in background with ID: bwait3. Output is' }] } },
  { timestamp: '2026-12-30T01:00:00.000Z', message: { content: [{ type: 'tool_use', id: 'u4', name: 'Bash', input: { command: 'python -m phobos_modkit claims run "PC heavy run" --by "session a" -- bash land.sh' } }] } },
  { message: { content: [{ type: 'tool_result', tool_use_id: 'u4', content: 'Command running in background with ID: bline4. Output is' }] } },
].map(r => JSON.stringify(r)).join('\n');
expect('task command', commandOfTask(transcript, 'bgate1'), 'python scripts/check-all.py > g.txt 2>&1 && git commit -m x', 'gate');
expect('task command', commandOfTask(transcript, 'bdev2'), 'npm run dev', 'dev server');
expect('task command', commandOfTask(transcript, 'nosuch'), null, 'unknown');
const at = time => Date.parse(`2026-12-30T${time}:00Z`);
const board = (...claims) => () => JSON.stringify({ format: 1, claims });
const slot = (by, taken) => ({ what: 'PC heavy run', by, taken: `2026-12-30T${taken}:00+00:00` });
const run = (by, taken) => ({ ...slot(by, taken), run: { id: 'x' } });
const noBoard = () => { throw new Error('no board'); };
// It decides, and never asks: a string refuses, null lets it stop.
for (const [task, claims, time, want, what] of [
  [{ task_id: 'bgate1' }, noBoard, '01:10', 'string', 'a young gate runs on'],
  [{ shell_id: 'bgate1' }, noBoard, '01:44', 'string', 'by KillShell too'],
  [{ task_id: 'bgate1' }, noBoard, '01:45', 'object', 'a hung gate stops'],
  [{ task_id: 'bdev2' }, noBoard, '01:10', 'object', 'a dev server stops'],
  [{ task_id: 'nosuch' }, noBoard, '01:10', 'object', 'an unknown task stops'],
  [{ task_id: 'bwait3' }, board(), '01:10', 'object', 'one waiting for a free slot stops'],
  [{ task_id: 'bwait3' }, board(slot('session b', '00:50')), '01:10', 'object', 'one waiting behind another stops'],
  [{ task_id: 'bwait3' }, board(slot('session a', '02:00')), '02:10', 'string', 'its turn came ten minutes ago: runs on'],
  [{ task_id: 'bwait3' }, board(slot('session a', '02:00')), '02:46', 'object', 'its turn came long ago: hung'],
  [{ task_id: 'bwait3' }, noBoard, '01:10', 'string', 'no board to read: its own start'],
  [{ task_id: 'bline4' }, board(run('session b', '00:50')), '01:10', 'object', 'one in the line stops'],
  [{ task_id: 'bline4' }, board(run('session a', '02:00')), '02:10', 'string', 'a run that has its turn goes on, whatever its script is called'],
  [{ task_id: 'bline4' }, board(run('session a', '02:00')), '02:46', 'object', 'a run past 45 minutes: hung'],
]) expect('stop a gate', typeof verdict({ transcript_path: 't', tool_input: task }, () => transcript, claims, at(time)), want, what);

// A stand-in tree: D:/Sync/CloudStation Drive/Google Drive/GitHub/repo/a.txt
const dirs = new Set(['D:/', 'D:/Sync', 'D:/Sync/CloudStation Drive', 'D:/Sync/CloudStation Drive/Google Drive',
  'D:/Sync/CloudStation Drive/Google Drive/GitHub', 'D:/Sync/CloudStation Drive/Google Drive/GitHub/repo']);
const files = new Set(['D:/Sync/CloudStation Drive/Google Drive/GitHub/repo/a.txt']);
const fsx = {
  existsSync: p => dirs.has(p.replace(/\\/g, '/')) || files.has(p.replace(/\\/g, '/')),
  readdirSync: p => [...dirs].filter(d => d !== p && d.startsWith(p.endsWith('/') ? p : p + '/') &&
    !d.slice((p.endsWith('/') ? p : p + '/').length).includes('/')).map(d => ({ name: d.split('/').pop(), isDirectory: () => true })),
};
const base = 'D:/Sync/CloudStation Drive';
for (const [tool, p, want] of [
  ['Read', `${base}/Google Drive/GitHub/repo/a.txt`, null],
  ['Read', `/d/Sync/CloudStation Drive/Google Drive/GitHub/repo/a.txt`, null],
  ['Read', `${base}/Google Guide/GitHub/repo/a.txt`, `${base}/Google Drive/GitHub/repo/a.txt`],
  ['Grep', `${base}/Google Guide/GitHub/repo`, `${base}/Google Drive/GitHub/repo`],
  ['Read', `D:\\Sync\\CloudStation Drive\\Google Guide\\GitHub\\repo\\a.txt`, `D:\\Sync\\CloudStation Drive\\Google Drive\\GitHub\\repo\\a.txt`],
  ['Write', `${base}/Google Guide/GitHub/repo/new.txt`, `${base}/Google Drive/GitHub/repo/new.txt`],
  ['Read', `${base}/Google Drive/GitHub/repo/missing.txt`, null],
  ['Write', `${base}/Google Drive/GitHub/repo/new-folder/new.txt`, null],
  ['Write', `${base}/Google Drive/GitHub/rep/new.txt`, null],
  ['Read', `${base}/Elsewhere/x/a.txt`, null],
  ['Read', 'relative/a.txt', null],
]) {
  const said = pathProblem(tool, p, fsx);
  const got = said === null ? null : (said.match(/Did you mean: (.*)$/) || [, said])[1];
  expect(`path ${tool}`, got, want, p);
}
const escaped = pathProblem('Read', '/d/Sync/CloudStation\\ Drive/Google\\ Drive/x', fsx);
expect('path escaped', escaped?.endsWith('/d/Sync/CloudStation Drive/Google Drive/x'), true, 'escaped spaces');
expect('distance', distance('Google Guide', 'Google Drive'), 3, 'Guide/Drive');
const parens = pathProblem('Grep', '/c/Program\\ Files\\ \\(x86\\)/Steam', fsx);
expect('path escaped', parens?.endsWith('/c/Program Files (x86)/Steam'), true, 'escaped brackets');
const worktrees = new Set(['K:/', 'K:/wt', 'K:/wt/fa-s4']);
const wtfs = { existsSync: p => worktrees.has(p), readdirSync: () => [{ name: 'fa-s4', isDirectory: () => true }] };
expect('path short name', pathProblem('Read', 'K:/wt/fa-s5/src/a.cs', wtfs), null, 'sibling worktree left alone');

const ran = [];
const fake = status => (cmd, args, opts) => { ran.push(args.join(' ')); return { status, stdout: 'Refused: id "x1.5"', stderr: '' }; };
expect('decisions', decisionsProblem('D:/r/config/decisions.json', fake(1))?.includes('x1.5'), true, 'refused file');
expect('decisions', decisionsProblem('D:/r/config/decisions.json', fake(0)), null, 'good file');
expect('decisions', decisionsProblem('D:/r/config/other.json', fake(1)), null, 'other file');
expect('decisions', ran[0]?.endsWith('--root ' + require('path').resolve('D:/r')), true, 'root is the repository');

// The words are the kit's (tests/test_away.py); here only that nothing but a refusal is ever passed on.
const { answerTo } = require('./while-away.js');
const kit = (said, status = 0) => () => ({ status, stdout: said && JSON.stringify({ hookSpecificOutput: said }) });
const no = { hookEventName: 'PermissionRequest', decision: { behavior: 'deny', message: 'm' } };
expect('while away', answerTo({}, kit(no)), JSON.stringify({ hookSpecificOutput: no }), 'a refusal');
expect('while away', answerTo({}, kit('')), null, 'nothing to say');
expect('while away', answerTo({}, kit(no, 1)), null, 'a fault');
expect('while away', answerTo({}, kit({ decision: { behavior: 'allow' } })), null, 'never a yes');
expect('while away', answerTo({}, kit({ permissionDecision: 'allow' })), null, 'never a yes');

// What is told is the kit's (tests/test_claude_hooks.py runs both); here only when it is asked at all.
const { worthAsking, warning } = require('./note-edit.js');
{
  const fs = require('fs'), os = require('os'), path = require('path');
  const where = fs.mkdtempSync(path.join(os.tmpdir(), 'notes-'));
  const now = Date.now(), at = new Date(now - 60000).toISOString();
  const mine = { file: path.resolve('/r/tree/src/a.txt'), top: path.resolve('/r/tree'), id: 'me', where };
  const wrote = (who, file, when = at) => fs.writeFileSync(path.join(where, `${who}.jsonl`), JSON.stringify({ path: path.resolve(file), at: when }) + '\n{ cut');
  wrote('me', '/r/tree/src/a.txt');
  expect('clash', worthAsking(mine, now), false, 'nobody else was there');
  wrote('other', '/r/main/src/b.txt');
  expect('clash', worthAsking(mine, now), false, 'another file');
  wrote('other', '/r/main/src/a.txt', new Date(now - 3 * 86400000).toISOString());
  expect('clash', worthAsking(mine, now), false, 'days ago');
  wrote('other', '/r/main/src/a.txt');
  expect('clash', worthAsking(mine, now), true, 'the same file elsewhere');
  fs.writeFileSync(path.join(where, 'me.told.json'), '[]');
  expect('clash', worthAsking(mine, now), false, 'asked just now');
  expect('clash', worthAsking(mine, now + 4 * 60000), true, 'some minutes later');
  fs.rmSync(where, { recursive: true });
  expect('clash', warning({}, kit({ additionalContext: 'w' })), JSON.stringify({ hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext: 'w' } }), 'words');
  expect('clash', warning({}, kit({ permissionDecision: 'deny' })), null, 'nothing but words');
  expect('clash', warning({}, kit({ additionalContext: 'w' }, 1)), null, 'a fault');
}

console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
