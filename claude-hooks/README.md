# Claude hooks: the owner's guards for agent sessions

Small Claude Code hooks that refuse a command before it runs when it repeats a mistake that has cost real work, and say the way
round. They are the hard edge of the traps list, [rules/traps.md](../rules/traps.md), which every session reads as it starts.

## Read this first (gotchas)

- **The owner's own Claude settings run these from this checkout** (`~/.claude/settings.json`, PreToolUse on Bash and
  PowerShell), so a change here is live in every session on the owner's PC as soon as it is saved, before any commit. **Run
  `node claude-hooks/test-guards.js` before saving a change**, and keep each guard able to load at every moment.
- **A fault in a guard lets the command run**: bad input, an exception or a missing file never blocks a session.
- **Text that only mentions a trap is let through**: quoted arguments, commit messages, heredoc bodies and PowerShell here-strings
  (`lib/bare.js`, shared by every guard).
- Needs Node.js on the PATH. `tests/test_claude_hooks.py` runs the case list and each guard as a session runs it, in the gate and
  on GitHub.

## The guards

| Guard | Refuses | Lets through | Since |
| --- | --- | --- | --- |
| `no-python-dash.js` | Python with a lone dash as its script (`python -`, `python - <<EOF`), which reads its program from standard input and twice filled the disk | `python file.py </dev/null` | Owner, 4 Dec 2026 |
| `no-commit-on-pipe.js` | A `git commit`, `push` or `tag` chained after a pipe that hides a command doing real work (`gate \| tail && git commit`): `&&` sees only the pipe's last command | Pipes that only show something (`git status \| head`, `grep`, `awk`); `pipefail`; output written to a file | Owner, 20 Dec 2026 |
| `no-shared-checkout.js` | `git checkout -- FILE`, `git checkout REV -- FILE`, `git checkout .`, `git checkout -f`, `git restore FILE`, which throw away every session's uncommitted changes to the file | Switching or making a branch; `git restore --staged`; anything on K: or under a `worktrees` folder | Owner, 20 Dec 2026 |

Before each guard was switched on, it was run over the owner's 53,548 past commands (20 Dec 2026) and narrowed until every
command it would have refused was a real case of its trap.

## Setting them up

In `~/.claude/settings.json`, one entry per guard under `hooks.PreToolUse`, with the path to this checkout:

```json
{"matcher": "Bash|PowerShell", "hooks": [
  {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/no-python-dash.js"], "timeout": 10},
  {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/no-commit-on-pipe.js"], "timeout": 10},
  {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/no-shared-checkout.js"], "timeout": 10}
]}
```

The traps list is printed by a SessionStart hook in the same file: `cat "<kit>/rules/traps.md" 2>/dev/null || true`.

## Adding a guard

A guard is for a trap that costs real work when it happens and keeps happening although `rules/traps.md` names it. Write it as
`no-<trap>.js` with `guard(judge)` from `lib/bare.js`, export its judge, add cases to `test-guards.js` (refused and let through),
replay it over past commands before switching it on, add a row above, and add its entry to the settings.
