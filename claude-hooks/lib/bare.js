// Shared by the owner's command guards (PreToolUse, Bash and PowerShell): the command with everything that is only text taken
// out, so a guard judges what runs, never what a commit message, a heredoc or a quoted argument merely mentions.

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

/** Reads the hook's input, and denies with the reason when judge(command, input) returns one. Any fault lets the command run. */
function guard(judge) {
  let input = '';
  process.stdin.on('data', part => (input += part));
  process.stdin.on('end', () => {
    try {
      const data = JSON.parse(input);
      const command = data.tool_input?.command;
      const reason = typeof command === 'string' ? judge(command, data) : null;
      if (reason)
        process.stdout.write(JSON.stringify({
          hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: reason },
        }));
    } catch { /* let it run */ }
  });
}

module.exports = { bare, guard };
