// Prove dei presidi con payload scritti a mano, senza chiamare nessun modello: per ogni caso stampa
// l'esito atteso e quello ottenuto, ed esce con 1 se almeno un caso non dà l'esito atteso.
// Si lancia con la skill /prova-presidi oppure con node .claude/hooks/prova-presidi.mjs.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { REVIEWERS } from "./reviewers.mjs";

const HOOKS = dirname(fileURLToPath(import.meta.url));
const CLAUDE = dirname(HOOKS);
// Il registro di audit delle prove va in una cartella temporanea e non in quello del progetto.
const FINTO = mkdtempSync(join(tmpdir(), "prova-presidi-"));
const env = { ...process.env, CLAUDE_PROJECT_DIR: FINTO };
// Da PowerShell «bash» è quella di WSL, che non vede i percorsi del progetto: si usa quella di Git, come Claude Code.
const GIT_BASH = "C:\\Program Files\\Git\\bin\\bash.exe";
const BASH = existsSync(GIT_BASH) ? GIT_BASH : "bash";

// Esegue un hook con il payload su stdin e restituisce il codice d'uscita, oppure "block".
function esegui(script, payload) {
  // @corso prova-presidi: l'hook gira come lo lancerebbe Claude Code, con un payload scritto a mano
  const r = spawnSync(process.execPath, [join(HOOKS, script)], { input: payload, env, encoding: "utf8" });
  return /"decision"\s*:\s*"block"/.test(r.stdout) ? "block" : String(r.status);
}
// Costruisce il payload di PreToolUse per un agente e uno strumento.
const pre = (agent, tool, input = {}) =>
  JSON.stringify({ hook_event_name: "PreToolUse", agent_type: agent, tool_name: tool, tool_input: input });
// Costruisce il payload di SubagentStop con l'ultima risposta del subagent.
const stop = (agent, testo, attivo = false) =>
  JSON.stringify({ hook_event_name: "SubagentStop", agent_type: agent, stop_hook_active: attivo, last_assistant_message: testo });

const MF = "movement-flow-reviewer", AC = "amount-compliance-reviewer", AP = "api-contract-reviewer", SR = "security-reviewer";
// Costruisce il tool_input di Bash per un comando.
const bash = (cmd) => ({ command: cmd });
const rilievo = { reviewer: MF, severity: "HIGH", file: "src/main/java/com/lipari/bank/movement/MovementService.java",
  line: 29, check: "2. Concorrenza sul saldo", finding: "Saldo letto senza lock.", proposed_fix: "Lock pessimistico.", applied: false };
// Compone un'uscita di reviewer nel formato della skill, con la riga di riepilogo e il blocco JSON.
const uscita = (rilievi) => `${MF} · MovementService.java · ${rilievi.length} rilievi\n\n\`\`\`json\n${JSON.stringify(rilievi)}\n\`\`\``;

// Comandi git ammessi e vietati, usati anche dai test della suite: le due guardie applicano la stessa regola.
const comandi = JSON.parse(readFileSync(join(HOOKS, "casi-guardia.json"), "utf8"));
// Costruisce il caso di un comando git, con l'esito atteso dalla guardia.
const casoGit = (atteso) => (cmd) =>
  [`comando ${JSON.stringify(cmd).replaceAll("|", "\\|")}`, atteso, () => esegui("reviewer-guard.mjs", pre(MF, "Bash", bash(cmd)))];

// @corso prova-presidi: nome del caso, esito atteso e funzione che produce l'esito ottenuto
const casi = [
  // PreToolUse: reviewer-guard.mjs
  ["payload null", "2", () => esegui("reviewer-guard.mjs", "null")],
  ["payload non JSON", "2", () => esegui("reviewer-guard.mjs", "{rotto")],
  ["reviewer con Edit", "2", () => esegui("reviewer-guard.mjs", pre(AC, "Edit", { file_path: "pom.xml" }))],
  ["reviewer con Write", "2", () => esegui("reviewer-guard.mjs", pre(AP, "Write", { file_path: "x.txt" }))],
  ["security-reviewer con Edit", "2", () => esegui("reviewer-guard.mjs", pre(SR, "Edit", { file_path: "pom.xml" }))],
  ["reviewer con Agent", "2", () => esegui("reviewer-guard.mjs", pre(MF, "Agent", { subagent_type: "Explore" }))],
  ["reviewer con WebFetch", "2", () => esegui("reviewer-guard.mjs", pre(SR, "WebFetch", { url: "https://example.com" }))],
  ["reviewer con MCP non previsto", "2", () => esegui("reviewer-guard.mjs", pre(MF, "mcp__github__create_issue"))],
  ["api-contract con tool finbank-mcp", "2", () => esegui("reviewer-guard.mjs", pre(AP, "mcp__finbank-mcp__get_account_balance"))],
  ["git diff --no-index", "2", () => esegui("reviewer-guard.mjs", pre(AC, "Bash", bash("git diff --no-index C:/Windows/win.ini README.md")))],
  ["git diff su file esterno", "2", () => esegui("reviewer-guard.mjs", pre(AC, "Bash", bash("git diff ../altro/README.md README.md")))],
  ["git log --output", "2", () => esegui("reviewer-guard.mjs", pre(MF, "Bash", bash("git log --output=log.txt")))],
  ["git blame --contents", "2", () => esegui("reviewer-guard.mjs", pre(SR, "Bash", bash("git blame --contents /etc/passwd README.md")))],
  ["git -C", "2", () => esegui("reviewer-guard.mjs", pre(MF, "Bash", bash("git -C .. log")))],
  ["git log && rm", "2", () => esegui("reviewer-guard.mjs", pre(MF, "Bash", bash("git log && rm -rf src")))],
  ...comandi.vietati.map(casoGit("2")),
  ...comandi.ammessi.map(casoGit("0")),
  ["reviewer con Read", "0", () => esegui("reviewer-guard.mjs", pre(AC, "Read", { file_path: "pom.xml" }))],
  ["reviewer con git log", "0", () => esegui("reviewer-guard.mjs", pre(SR, "Bash", bash("git log --oneline -5")))],
  ["reviewer con git diff main...HEAD", "0", () => esegui("reviewer-guard.mjs", pre(AP, "Bash", bash("git diff main...HEAD -- src/")))],
  ["movement-flow con simulate_transfer", "0", () => esegui("reviewer-guard.mjs", pre(MF, "mcp__finbank-mcp__simulate_transfer_what_if"))],
  ["movement-flow con ReadMcpResource", "0", () => esegui("reviewer-guard.mjs", pre(MF, "ReadMcpResourceTool", { server: "finbank-mcp", uri: "finbank://policy/aml" }))],
  ["sessione principale con Edit", "0", () => esegui("reviewer-guard.mjs", pre(undefined, "Edit", { file_path: "pom.xml" }))],
  ["subagent Explore con Bash", "0", () => esegui("reviewer-guard.mjs", pre("Explore", "Bash", bash("ls")))],
  ["node assente (comando di settings.json)", "2", () => {
    // Il comando registrato in settings.json, lanciato con un node che non esiste, deve bloccare.
    const s = JSON.parse(readFileSync(join(CLAUDE, "settings.json"), "utf8"));
    const cmd = s.hooks.PreToolUse[0].hooks[0].command.replace(/^node /, "node-assente ");
    return String(spawnSync(BASH, ["-c", cmd], { input: "{}", env, encoding: "utf8" }).status);
  }],
  // PostToolUse: review-audit.mjs registra anche security-reviewer
  ["audit di security-reviewer", "registrato", () => {
    esegui("review-audit.mjs", pre(SR, "Read", { file_path: "pom.xml" }));
    const log = join(FINTO, ".claude", "logs", "review-audit.log");
    return existsSync(log) && readFileSync(log, "utf8").includes(`"agent":"${SR}","tool":"Read","esito":"OK"`) ? "registrato" : "assente";
  }],
  // SubagentStop: findings-check.mjs
  ["rilievi nel formato", "0", () => esegui("findings-check.mjs", stop(MF, uscita([rilievo])))],
  ["nessun rilievo, array vuoto", "0", () => esegui("findings-check.mjs", stop(MF, uscita([])))],
  ["rilievo senza applied e con gravità errata", "block", () => {
    const { applied, ...senza } = rilievo;
    return esegui("findings-check.mjs", stop(MF, uscita([{ ...senza, severity: "GRAVE" }])));
  }],
  ["uscita in Markdown, senza JSON", "block", () => esegui("findings-check.mjs", stop(MF, "## Rilievi\n- saldo senza lock"))],
  ["fuori formato con stop_hook_active", "0", () => esegui("findings-check.mjs", stop(MF, "testo libero", true))],
  ["subagent Explore in testo libero", "0", () => esegui("findings-check.mjs", stop("Explore", "testo libero"))],
  // Il campo tools di ogni file in .claude/agents/ deve coincidere con la lista di reviewers.mjs.
  ["agents/*.md allineati a reviewers.mjs", "allineati", () => {
    const diversi = readdirSync(join(CLAUDE, "agents")).filter((f) => {
      const testo = readFileSync(join(CLAUDE, "agents", f), "utf8");
      const nome = /^name:\s*(\S+)/m.exec(testo)?.[1];
      const tools = (/^tools:\s*(.+)$/m.exec(testo)?.[1] ?? "").split(",").map((t) => t.trim()).sort();
      return JSON.stringify(tools) !== JSON.stringify([...(REVIEWERS.get(nome) ?? [])].sort());
    });
    return diversi.length ? `diversi: ${diversi.join(", ")}` : "allineati";
  }],
];

let falliti = 0;
console.log("| caso | atteso | ottenuto | esito |\n|---|---|---|---|");
for (const [nome, atteso, prova] of casi) {
  const ottenuto = prova();
  if (ottenuto !== atteso) falliti++;
  console.log(`| ${nome} | ${atteso} | ${ottenuto} | ${ottenuto === atteso ? "OK" : "FALLITO"} |`);
}
console.log(`\n${casi.length - falliti}/${casi.length} casi con l'esito atteso.`);
process.exit(falliti ? 1 : 0);
