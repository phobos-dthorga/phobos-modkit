// Claude Code hook (PreToolUse, Bash and PowerShell): refuses a waiting loop a session writes itself for "PC heavy run", as in
// `until claims take "PC heavy run" --by X; do sleep 10; done; gate; claims release ...`. Such loops take turns by luck, keep the PC
// when their session closes in the middle, and were written by hand 221 times in one week. `claims run` waits in line, runs the
// command and always lets go. The owner's choice by card, 30 Dec 2026: "A guard refuses, and names the new command".
// Seen: a loop in the command itself, in a script it writes (a heredoc to a .sh or .ps1 file), and in a script file it runs.
// Let through: a loop that takes several claims without waiting, one for another thing than the heavy run, and text that only
// mentions one. Any fault in here lets the command run.

const fs = require('fs');
const path = require('path');
const { bare, guard } = require('./lib/guard.js');

const reason =
  'Blocked by the owner\'s guard: a waiting loop for "PC heavy run" written by hand. Wait in the line instead: it takes your turn in ' +
  'order, and lets go however your command ends. Run it in the background: python -m phobos_modkit claims run "PC heavy run" ' +
  '--by "<your session\'s name>" -- <command> (put a gate chained with its commit and push in a script, and run that: -- bash ' +
  'land.sh). State what must land first with --after, and what this run lands with --lands. If the kit you use has no claims run, use ' +
  'the owner\'s own phobos-modkit checkout: set PYTHONPATH to its python folder.';

const HEAVY = /heavy\s+run/i;
const ASKS = /\bclaims\s+(?:take|list)\b/;
const SLEEPS = /\b(?:sleep|start-sleep)\b/i;
const BASH_LOOP = /\b(?:until|while|for)\b(?:(?!\bdone\b)[\s\S])*\bdone\b/g;
const POWERSHELL_LOOP = /\b(?:while|for|foreach|do)\b\s*[({][\s\S]*/i;
const MAX_SCRIPT = 200000;

/** Whether some text, as a shell runs it, waits for the heavy run in a loop of its own. */
function waitsInALoop(text) {
  if (!HEAVY.test(text)) return false;
  const runs = bare(text);
  const loops = [...runs.matchAll(BASH_LOOP)].map(m => m[0]);
  const powershell = /start-sleep/i.test(runs) && runs.match(POWERSHELL_LOOP);
  if (powershell) loops.push(powershell[0]);
  return loops.some(loop => ASKS.test(loop) && SLEEPS.test(loop));
}

/** The bodies of heredocs a command writes to a script or hands to a shell. */
function scriptsWritten(command) {
  const found = [];
  for (const m of command.matchAll(/([^\n]*)<<-?\s*(['"]?)([A-Za-z_]\w*)\2([^\n]*)\n([\s\S]*?)\n[ \t]*\3(?=\r?\n|$)/g))
    if (/\.(?:sh|bash|ps1)\b/i.test(m[1] + m[4]) || /\b(?:bash|sh|pwsh)\b/.test(m[1] + m[4])) found.push(m[5]);
  return found;
}

/** The script files a command runs, with the variables it sets itself filled in. */
function scriptsRun(command, cwd) {
  const set = {};
  for (const m of command.matchAll(/(?:^|[\s;&(])([A-Za-z_]\w*)=(?:"([^"\n]*)"|'([^'\n]*)'|([^\s;&|)]+))/g)) set[m[1]] = m[2] ?? m[3] ?? m[4];
  const filled = text => text.replace(/\$\{?([A-Za-z_]\w*)\}?/g, (all, name) => set[name] ?? process.env[name] ?? all);
  const found = [];
  for (const m of command.matchAll(/(?:^|[\s;&|(])(?:bash|sh|source|\.|pwsh(?:\s+-File)?)\s+(?:"([^"\n]+\.(?:sh|bash|ps1))"|'([^'\n]+\.(?:sh|bash|ps1))'|([^\s;&|)"']+\.(?:sh|bash|ps1)))/g)) {
    let file = filled(filled(m[1] ?? m[2] ?? m[3]));
    if (process.platform === 'win32') file = file.replace(/^\/([A-Za-z])\//, '$1:/');
    found.push(path.resolve(cwd || '.', file));
  }
  return found;
}

function homeMade(command, data, read = file => (fs.statSync(file).size > MAX_SCRIPT ? '' : fs.readFileSync(file, 'utf8'))) {
  if (waitsInALoop(command) || scriptsWritten(command).some(waitsInALoop)) return true;
  return scriptsRun(command, data?.cwd).some(file => {
    try { return waitsInALoop(read(file)); } catch { return false; }        // written by this very command, or not there
  });
}

/** This guard's verdict on a shell command: its reason to refuse, or null (shell-guards.js runs it with the others). */
const judge = (command, data) => (homeMade(command, data) ? reason : null);

if (require.main === module) guard(judge);
module.exports = { judge, homeMade };
