// PostToolUse: traccia degli strumenti usati dai reviewer, una riga JSON per chiamata.
// Registra solo i subagent reviewer e solo il bersaglio della chiamata, non il payload intero.
// Non fallisce mai: un audit che si rompe non deve fermare la sessione.
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const REVIEWERS = new Set([
  "movement-flow-reviewer",
  "amount-compliance-reviewer",
  "api-contract-reviewer",
]);

try {
  let input = "";
  for await (const chunk of process.stdin) input += chunk;
  const ev = JSON.parse(input);

  if (REVIEWERS.has(ev.agent_type)) {
    const ti = ev.tool_input ?? {};
    const bersaglio = ti.file_path ?? ti.pattern ?? ti.command ?? ti.path ?? null;
    const dir = join(process.env.CLAUDE_PROJECT_DIR || ev.cwd || ".", ".claude", "logs");
    mkdirSync(dir, { recursive: true });
    appendFileSync(join(dir, "review-audit.log"), JSON.stringify({
      ts: new Date().toISOString(),
      esito: "OK",
      agent: ev.agent_type,
      tool: ev.tool_name,
      bersaglio: bersaglio === null ? null : String(bersaglio).slice(0, 200),
      session: ev.session_id,
    }) + "\n");
  }
} catch {
  // vedi intestazione
}
process.exit(0);
