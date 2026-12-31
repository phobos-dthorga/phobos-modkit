# Claude hooks: the owner's guards for agent sessions

Small Claude Code hooks that stop a tool call before it runs when it repeats a mistake that has cost real work, and say the way
round. They are the hard edge of the traps list, [rules/traps.md](../rules/traps.md), which every session reads as it starts.

## Read this first (gotchas)

- **The owner's own Claude settings run these from this checkout** (`~/.claude/settings.json`), so a change here is live in every
  session on the owner's PC as soon as it is saved, before any commit. **Run `node claude-hooks/test-guards.js` before saving a
  change**, and keep each guard able to load at every moment.
- **A fault in a guard lets the tool run**: bad input, an exception or a missing file never blocks a session. In
  `shell-guards.js` a faulting guard is passed over and the others still judge.
- **Nothing is said to an agent program whose hooks we do not know** (1.381.0). GitHub Copilot CLI reads a repository's `.claude/settings.json`,
  and Grok Build's window reads your own `~/.claude/settings.json` too, by default. `readInput` in `lib/guard.js` lets a hook go on only where its
  input's `session_id` is the one in `CLAUDE_CODE_SESSION_ID`.
- **Silence is not "no" everywhere.** Here it lets things go their usual way; **in JetBrains Junie a permission hook that says nothing approves**.
  So a program gets `hookSession` in `agent-programs.json` only once somebody has read what its silence means.
- **Text that only mentions a trap is let through**: quoted arguments, commit messages, heredoc bodies and PowerShell here-strings
  (`lib/guard.js`, shared by every guard).
- **A tree of a session's own is let through** by the shared-checkout guard: a path under a `worktrees` folder, anything on K:
  (agents' own clones, caches and staging, by the owner's rule of 19 Nov 2026) and temporary folders.
- **The shell guards run in one process**, `shell-guards.js`: one start of Node.js per command, about 100 ms, rather than one per
  guard. Each guard file still runs alone, for its tests.
- Needs Node.js on the PATH. `tests/test_claude_hooks.py` runs the case list and each guard as a session runs it, in the gate and
  on GitHub.

## The guards

| Guard | Runs | Stops | Lets through | Since |
| --- | --- | --- | --- | --- |
| `no-python-dash.js` | Before a shell command | Python with a lone dash as its script, which reads its program from standard input and twice filled the disk. **In Bash it mends what it can, and the command runs** ([below](#a-guard-that-mends)); a pipe or a file into it, and PowerShell, are refused | `python file.py </dev/null` | Owner, 4 Dec 2026; mends since 31 Dec 2026 |
| `no-commit-on-pipe.js` | Before a shell command | A `git commit`, `push` or `tag` chained after a pipe that hides a command doing real work (`gate \| tail && git commit`): `&&` sees only the pipe's last command | Pipes that only show something (`git status \| head`, `grep`, `awk`); `pipefail`; output written to a file | Owner, 20 Dec 2026 |
| `no-shared-checkout.js` | Before a shell command | In a shared checkout: `git checkout -- FILE`, `checkout .`, `checkout -f`, `git restore FILE` (throw changes away); `git stash` (hides everyone's changes); `reset --hard`, `clean -f` (throw everything away); `git add -A`, `.`, `-u`, `commit -a` (sweep others' work into a commit) | Switching or making a branch; `restore --staged`; `stash list`, `pop`, `apply`; named paths; a tree of a session's own | Owner, 20 Dec 2026 |
| `no-history-rewrite.js` | Before a shell command | A force-push (`-f`, `--force`, `--force-with-lease`, `+ref`); moving or deleting a pushed tag (`tag -f`, `push --delete`, `push :ref`, `tag -d` then push, `gh release delete --cleanup-tag`); `--no-verify` | Ordinary pushes and new tags; deleting a tag that was never pushed | Owner, 20 Dec 2026 |
| `no-home-made-line.js` | Before a shell command | A waiting loop written by hand for "PC heavy run" (`until claims take ...; do sleep`), in the command, in a script it writes or in a script it runs; it names [`claims run`](../docs/claims-line.md), which waits in order and always lets go | `claims run`; a loop that takes several claims without waiting; a loop for another thing | Owner, 30 Dec 2026 |
| `ask-before-stopping-a-gate.js` | Before TaskStop or KillShell | A background task that is a gate and has run for less than 45 minutes: let it finish. **It never asks the owner** (30 Dec 2026: such a question once waited 59.6 hours while they slept) | Every other task; a gate still waiting its turn for the PC; a gate that has run longer, which has hung | Owner, 20 Dec 2026; decides by itself since 30 Dec 2026 |
| `paths-as-written.js` | Before Read, Edit, Write, NotebookEdit, Grep or Glob | A shell-escaped path (`Google\ Drive`), and a near-miss folder name (`Google Guide` beside `Google Drive`: 6 letters or more, at most 3 off), naming the right path | Paths that exist; a new file; a new folder Write makes for its file; short names such as sibling worktrees | Owner, 20 Dec 2026 |
| `check-decisions-file.js` | After Edit or Write | Tells the session at once when the kit's own decisions reader would refuse the `config/decisions.json` it just changed (a dotted or capital id stalls the owner's Decisions page) | Every other file | Owner, 20 Dec 2026 |
| `note-edit.js` | After Edit, Write or NotebookEdit | Nothing. It writes a note of the file's path, the session and the time beside the claims board, for [`claims files`](../docs/claims.md#whose-each-changed-file-is): nothing of the file; kept seven days, on this PC. **Where another session noted the same file in the last two days, it asks [`clashes`](../docs/clashes.md#when-a-session-hears-of-it) whether the two would clash, and tells this session once** | Files in no git checkout; files nobody else was in; a second question within three minutes | Owner, 30 Dec 2026, both by card |
| `while-away.js` | Before a question card or a plan, and at every request for permission | While the owner is away: turns a card back to the Decisions page, and answers a permission no. **It has no yes to give** ([away](../docs/away.md), with its settings) | Everything while they are at the PC | Owner, 30 Dec 2026 |

`shell-guards.js` runs the first five. Before each guard was switched on, it was run over the owner's past tool calls (53,548
commands and 52,981 file paths, 20 Dec 2026) and narrowed until what it stopped was a real case of its trap.

## Setting them up

In `~/.claude/settings.json`, with the path to this checkout as `<kit>`:

```json
{"hooks": {
"PreToolUse": [
  {"matcher": "Bash|PowerShell", "hooks": [
    {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/shell-guards.js"], "timeout": 10}]},
  {"matcher": "TaskStop|KillShell", "hooks": [
    {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/ask-before-stopping-a-gate.js"], "timeout": 10}]},
  {"matcher": "Read|Edit|Write|NotebookEdit|Grep|Glob", "hooks": [
    {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/paths-as-written.js"], "timeout": 10}]}
],
"PostToolUse": [
  {"matcher": "Edit|Write", "hooks": [
    {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/check-decisions-file.js"], "timeout": 30}]},
  {"matcher": "Edit|Write|NotebookEdit", "hooks": [
    {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/note-edit.js"], "timeout": 10}]}
]
}}
```

Hooks already in the file stay: join these to them, event by event. What a session is told as it starts, and what is turned back while you are
away, need no guard: `python -m phobos_modkit sessions setup` prints those lines.

The traps list is printed by a SessionStart hook in the same file: `python "<kit>/python" rules traps --session-start`. **Write a start-up hook as
one plain command, as that is**: `cd ... && ... || true` is an error in PowerShell, which other programs run hooks with.

## A guard that mends

`no-python-dash.js` changes the command rather than refusing it, where that is safe (1.387.0; the owner, 31 Dec 2026: "It's happening literally all
the time"). It had refused 1,003 commands since 9 December, about three in four of them for an empty Python between two real commands.

| Written | What runs |
| --- | --- |
| `ls; python - 2>/dev/null </dev/null; git log` | `ls; true; git log` |
| `python - <<'EOF'` and its script | The same script, read by `python -c`, which has no prompt to start |

- **The session's record shows the command as written, not as run.** Look here when the two seem to differ.
- **A change goes with no decision, never with "allow"**, so the other guards and the person's own permission rules judge what will run. Tried on Claude
  Code 2.1.358, in its default and auto modes.
- **In auto mode, a call sent in the same answer can lose its approval** ("another call in this response was changed after auto mode reviewed it"). Seen
  once on 31 Dec 2026, and in none of four batches tried for it. Nothing is lost: that call is sent again by itself.
- **Only one hook may change a command**: Claude Code's pages do not say what happens when two do.

A guard mends when what was meant is plain and the mended form cannot do the harm. It returns `{ change: command }`; every other guard then
judges the new command.

## Adding a guard

**A guard never asks**: it refuses or lets through. A question waits for ever while the owner sleeps, and holds up every call sent with
it (the owner, 30 Dec 2026: "Decide by itself, never ask").

A guard is for a trap that costs real work when it happens and keeps happening although `rules/traps.md` names it. Write it as
`no-<trap>.js`. A shell guard exports `judge(command, input)` (a reason, or null) and is listed in `shell-guards.js`; any other
uses `toolGuard`, `afterGuard` or `readInput` from `lib/guard.js`, never standard input by itself. Add cases to `test-guards.js` (stopped and let through), replay it over
past tool calls before switching it on, add a row above, and add it to the settings.
