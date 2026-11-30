import type { Block } from "./api";

/**
 * A published questions page as [question, answer] pairs (owner, 2026-11-30: every word from
 * the control panel): each heading is a question, and the paragraphs and lists under it are its
 * answer. Notes (the editor's guidance) are left out, and so is a question with no answer.
 */
export function faqFrom(blocks: Block[]): [string, string][] {
  const out: [string, string][] = [];
  for (const block of blocks) {
    if (block.type === "heading" && block.text?.trim()) {
      out.push([block.text.trim(), ""]);
      continue;
    }
    const last = out[out.length - 1];
    if (!last) continue;
    const text =
      block.type === "paragraph"
        ? (block.text ?? "")
        : block.type === "list"
          ? (block.items ?? []).map((item) => `• ${item}`).join("\n")
          : "";
    if (text.trim()) last[1] = last[1] ? `${last[1]}\n${text.trim()}` : text.trim();
  }
  return out.filter(([, answer]) => answer);
}
