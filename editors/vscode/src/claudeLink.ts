// The link that opens a new Claude Code panel with a prompt in its input box, not sent (docs/editors.md, "Handoffs"). It is Claude
// Code's own (`/open?prompt=`, read in its extension 2.1.353 and 2.1.354), not a promise of theirs. Nothing here needs VS Code, so
// tests/test_lsp.py runs it with Node on the longest prompt a handoff gives.

export const CLAUDE_CODE = "anthropic.claude-code";

/**
 * The link for a prompt; `scheme` is the editor's own (`vscode`, `vscode-insiders`). Never with `session=`: a session already open
 * would not take the prompt.
 *
 * VS Code decodes the link once, and Claude Code decodes what it gets once more, after ending the prompt at `&session=` or
 * `&windowId=`. So the few places its second reading would change (a `%41`, those two words) are encoded a second time; everything
 * else is encoded once, so a version that reads the link only once would still show the prompt almost untouched.
 */
export function claudeCodeLink(scheme: string, prompt: string): string {
  const kept = prompt.replace(/%(?=[0-9a-f]{2})/gi, "%25").replace(/&(?=(?:session|windowId)=)/g, "%26");
  return `${scheme}://${CLAUDE_CODE}/open?prompt=${encodeURIComponent(kept)}`;
}
