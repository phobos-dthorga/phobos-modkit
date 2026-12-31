// Shared by the owner's guards for agent sessions (claude-hooks/): reading a hook's input and answering it, and judging
// what runs rather than what is only text: a commit message, a heredoc or a quoted argument never trips a guard.

const fs = require('fs');
const path = require('path');

/** The command with quoted text, heredoc bodies, here-strings and comments replaced by TEXT. */
function bare(command) {
  return command
    // Here-strings of PowerShell.
    .replace(/@'\r?\n[\s\S]*?\r?\n'@/g, ' TEXT ')
    .replace(/@"\r?\n[\s\S]*?\r?\n"@/g, ' TEXT ')
    // The body of a heredoc; the rest of its first line is still command.
    .replace(/(<<-?\s*(['"]?)([A-Za-z_]\w*)\2[^\n]*)\n[\s\S]*?\n[ \t]*\3(?=\r?\n|$)/g, '$1\n')
    // A quoted path to Python is the program itself; any other quoted text is an argument.
    .replace(/"([^"\n]*[\\/])?(python[\d.]*|py)(\.exe)?"/gi, ' python ')
    .replace(/'([^'\n]*[\\/])?(python[\d.]*|py)(\.exe)?'/gi, ' python ')
    .replace(/'[^']*'/g, ' TEXT ')
    .replace(/"(?:\\[\s\S]|[^"\\])*"/g, ' TEXT ')
    // Comments.
    .replace(/(^|\s)#[^\n]*/g, '$1');
}

const blank = text => text.replace(/[^\n]/g, 'T');

/**
 * A Bash command with its heredoc bodies, comments and quoted text blanked out, every character keeping its place: what is found in it can be
 * changed in the command itself. An empty pair of quotes stays as it is.
 */
function masked(command) {
  return command
    .replace(/(<<-?[ \t]*(['"]?)([A-Za-z_]\w*)\2[^\n]*\n)([\s\S]*?\n)?([ \t]*\3)(?=\r?\n|$)/g,
      (_, first, quote, word, body = '', end) => first + blank(body) + blank(end))
    .replace(/'[^']+'/g, blank)
    .replace(/"(?:\\[\s\S]|[^"\\])+"/g, blank)
    .replace(/(^|\s)(#[^\n]*)/g, (_, before, note) => before + blank(note));
}

// The agent programs whose hooks ours know, by the kit's own table: a second copy here would drift.
const PROGRAMS = path.resolve(__dirname, '..', '..', 'python', 'phobos_modkit', 'agent-programs.json');

/**
 * The row of the agent program this hook runs in, or null for one whose hooks we do not know. GitHub Copilot CLI and Grok Build read Claude
 * Code's hook files too, with tools, answers and rules of their own. One started from a Claude Code terminal holds Claude Code's variables,
 * so the ID in the hook's input must be the variable's own. As agent_programs.py's asking().
 *
 * WHAT SILENCE MEANS IS EACH PROGRAM'S OWN. Here it lets things go their usual way. In JetBrains Junie a permission hook that says nothing
 * APPROVES. So never give a program hookSession in the table before reading what its silence means.
 */
function programOf(data, env = process.env) {
  for (const program of JSON.parse(fs.readFileSync(PROGRAMS, 'utf8')).programs) {
    const id = (env[program.session] ?? '').trim();
    if (program.hookSession && id && data?.[program.hookSession] === id) return program;
  }
  return null;
}

/**
 * Reads the hook's input as JSON and hands it to then(data). Any fault, in the input or in then, lets the tool run, and nothing at all is said
 * to an agent program whose hooks we do not know.
 */
function readInput(then) {
  let input = '';
  process.stdin.on('data', part => (input += part));
  process.stdin.on('end', () => {
    try {
      const data = JSON.parse(input);
      if (programOf(data)) then(data);
    } catch { /* let it run */ }
  });
}

/**
 * Before a tool runs: judge(input) returns null to let it run, a reason to refuse it, { ask: reason } to ask the owner, or { input } to have it
 * run with that input instead. A changed input goes with no decision, so it meets the person's own permission rules as any other would (tried on
 * Claude Code 2.1.358, 31 Dec 2026). Never send "allow" with it: that would skip them.
 */
function toolGuard(judge) {
  readInput(data => {
    const verdict = judge(data);
    if (!verdict) return;
    if (verdict.input) {
      process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'PreToolUse', updatedInput: verdict.input } }));
      return;
    }
    const ask = typeof verdict === 'object';
    process.stdout.write(JSON.stringify({
      hookSpecificOutput: {
        hookEventName: 'PreToolUse', permissionDecision: ask ? 'ask' : 'deny',
        permissionDecisionReason: ask ? verdict.ask : verdict,
      },
    }));
  });
}

/** Before a shell command runs: judge(command, input) returns a reason to refuse it, { change: command } to run that instead, or null. */
function guard(judge) {
  toolGuard(data => {
    const command = data.tool_input?.command;
    const verdict = typeof command === 'string' ? judge(command, data) : null;
    return verdict?.change ? { input: { ...data.tool_input, command: verdict.change } } : verdict;
  });
}

/** After a tool ran: judge(input) returns a problem to tell the session at once, or null. */
function afterGuard(judge) {
  readInput(data => {
    const problem = judge(data);
    if (problem) process.stdout.write(JSON.stringify({ decision: 'block', reason: problem }));
  });
}

// Paths that belong to one session alone, where nobody else's work can be: worktrees, anything on K: (the owner's rule of
// 19 Nov 2026 puts only agents' own clones, caches and staging there) and temporary folders.
const OWN = /worktrees[\\/]|(?:^|[\s"'=])\/?[Kk]:?[\\/]|AppData[\\/]Local[\\/]Temp[\\/]|\$(?:env:)?TEMP\b|\$TMP\b|(?:^|[\s"'=])\/tmp\//i;

/** Whether a command runs, or the session stands, in a tree of its own. */
function inOwnTree(command, data) {
  return OWN.test(command) || OWN.test(` ${data?.cwd ?? ''}`);
}

module.exports = { bare, masked, programOf, guard, toolGuard, afterGuard, readInput, inOwnTree };
