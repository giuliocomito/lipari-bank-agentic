// PreToolUse: i reviewer non scrivono sul codice e non eseguono comandi oltre a git in lettura.
// Il payload dell'evento arriva come JSON su stdin. Exit 2 blocca, qualunque altro codice no.
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const REVIEWERS = new Set([
  "movement-flow-reviewer",
  "amount-compliance-reviewer",
  "api-contract-reviewer",
  "security-reviewer",
]);
const GIT_IN_LETTURA = /^git\s+(diff|log|show|status|blame)(\s|$)/;
const PERICOLOSI = /[;&|<>`$()\n]|--output|--ext-diff|--textconv/;

function blocca(motivo, ev) {
  traccia({ esito: "BLOCKED", motivo, ev });
  console.error(`Bloccato dal presidio dei reviewer: ${motivo}`);
  process.exit(2);
}

function traccia({ esito, motivo, ev }) {
  try {
    const dir = join(process.env.CLAUDE_PROJECT_DIR || ev?.cwd || ".", ".claude", "logs");
    mkdirSync(dir, { recursive: true });
    appendFileSync(join(dir, "review-audit.log"), JSON.stringify({
      ts: new Date().toISOString(),
      esito,
      agent: ev?.agent_type ?? null,
      tool: ev?.tool_name ?? null,
      motivo,
    }) + "\n");
  } catch {
    // il log non deve mai decidere l'esito del presidio
  }
}

let input = "";
for await (const chunk of process.stdin) input += chunk;

let ev;
try {
  ev = JSON.parse(input);
} catch {
  // senza payload non si sa chi sta agendo: si blocca invece di lasciar passare
  blocca("payload dell'hook illeggibile", null);
}

if (!REVIEWERS.has(ev.agent_type)) process.exit(0);

if (ev.tool_name === "Bash") {
  const cmd = String(ev.tool_input?.command ?? "").trim();
  if (GIT_IN_LETTURA.test(cmd) && !PERICOLOSI.test(cmd)) process.exit(0);
  blocca(`${ev.agent_type} può eseguire solo git diff/log/show/status/blame, non «${cmd.slice(0, 80)}»`, ev);
}

blocca(`${ev.agent_type} non può usare ${ev.tool_name}: un reviewer propone, non modifica`, ev);
