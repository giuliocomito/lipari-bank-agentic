// Elenco unico dei reviewer, che importano reviewer-guard.mjs, review-audit.mjs e findings-check.mjs.
// Gli strumenti di ogni reviewer coincidono con il campo `tools` del suo file in .claude/agents/,
// e prova-presidi.mjs controlla che restino allineati.
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const LETTURA = ["Read", "Grep", "Glob", "Bash"]; // la guardia restringe Bash a git in lettura
const FINBANK = [
  "mcp__finbank-mcp__get_account_balance",
  "mcp__finbank-mcp__list_recent_movements",
  "mcp__finbank-mcp__simulate_transfer_what_if",
  "ListMcpResourcesTool",
  "ReadMcpResourceTool",
];

// @corso lista-bianca-reviewer: per ogni reviewer, gli strumenti ammessi dal suo ruolo
export const REVIEWERS = new Map([
  ["movement-flow-reviewer", new Set([...LETTURA, ...FINBANK])],
  ["amount-compliance-reviewer", new Set(LETTURA)],
  ["api-contract-reviewer", new Set(LETTURA)],
  ["security-reviewer", new Set(LETTURA)],
]);

// Aggiunge una riga JSON al registro di audit senza mai sollevare eccezioni.
// Il registro non deve decidere l'esito di un presidio, quindi un errore di scrittura si ignora.
export function traccia(ev, campi) {
  try {
    // @corso claude-project-dir: il registro sta nella cartella del progetto
    const dir = join(process.env.CLAUDE_PROJECT_DIR || ev?.cwd || ".", ".claude", "logs");
    mkdirSync(dir, { recursive: true });
    // @corso audit-reviewer: una riga JSON per chiamata, con ora, reviewer e strumento
    appendFileSync(join(dir, "review-audit.log"), JSON.stringify({
      ts: new Date().toISOString(),
      agent: ev?.agent_type ?? null,
      tool: ev?.tool_name ?? null,
      ...campi,
    }) + "\n");
  } catch {
    // un registro che non si scrive non ferma la sessione
  }
}

// Legge il payload dell'hook da stdin e restituisce null se manca o non è un oggetto JSON.
export async function leggiPayload() {
  let input = "";
  // @corso hook-stdin: Claude Code passa il payload JSON sullo standard input
  for await (const chunk of process.stdin) input += chunk;
  try {
    const ev = JSON.parse(input);
    return ev && typeof ev === "object" && !Array.isArray(ev) ? ev : null;
  } catch {
    return null;
  }
}
