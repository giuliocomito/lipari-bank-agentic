// Elenco unico dei reviewer, condiviso da reviewer-guard.mjs, review-audit.mjs e findings-check.mjs.
// Per ogni reviewer, la lista bianca degli strumenti del suo ruolo: gli stessi del campo `tools`
// del suo file in .claude/agents/ (prova-presidi.mjs controlla che restino allineati).
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const LETTURA = ["Read", "Grep", "Glob", "Bash"]; // Bash solo per git in lettura: lo restringe la guardia
const FINBANK = [
  "mcp__finbank-mcp__get_account_balance",
  "mcp__finbank-mcp__list_recent_movements",
  "mcp__finbank-mcp__simulate_transfer_what_if",
  "ListMcpResourcesTool",
  "ReadMcpResourceTool",
];

export const REVIEWERS = new Map([
  ["movement-flow-reviewer", new Set([...LETTURA, ...FINBANK])],
  ["amount-compliance-reviewer", new Set(LETTURA)],
  ["api-contract-reviewer", new Set(LETTURA)],
  ["security-reviewer", new Set(LETTURA)],
]);

// Una riga JSON nel registro di audit. Non solleva mai: il log non decide l'esito di un presidio.
export function traccia(ev, campi) {
  try {
    const dir = join(process.env.CLAUDE_PROJECT_DIR || ev?.cwd || ".", ".claude", "logs");
    mkdirSync(dir, { recursive: true });
    appendFileSync(join(dir, "review-audit.log"), JSON.stringify({
      ts: new Date().toISOString(),
      agent: ev?.agent_type ?? null,
      tool: ev?.tool_name ?? null,
      ...campi,
    }) + "\n");
  } catch {
    // vedi sopra
  }
}

// Legge il payload dell'hook da stdin. Restituisce null se manca o non è un oggetto JSON.
export async function leggiPayload() {
  let input = "";
  for await (const chunk of process.stdin) input += chunk;
  try {
    const ev = JSON.parse(input);
    return ev && typeof ev === "object" && !Array.isArray(ev) ? ev : null;
  } catch {
    return null;
  }
}
