// PreToolUse con matcher "*": ogni reviewer usa solo gli strumenti del suo ruolo (lista bianca),
// e in Bash solo git in lettura dentro il repository. Exit 2 blocca e lo stderr arriva al modello.
// La sessione principale e gli altri subagent non hanno un agent_type di reviewer: escono con 0.
import { REVIEWERS, traccia, leggiPayload } from "./reviewers.mjs";

const GIT_IN_LETTURA = /^git\s+(diff|log|show|status|blame)(\s|$)/;
// Operatori della shell: un secondo comando, una redirezione su file, una sostituzione.
const OPERATORI = /[;&|<>`$()\n]/;
// Opzioni di git che scrivono su file, eseguono programmi o leggono file fuori dal repository.
const OPZIONI = /--output|--ext-diff|--textconv|--no-index|--contents|--ignore-revs-file|--orderfile|\s-O|^git\s+blame\b.*\s-S/;
// Percorsi assoluti o che risalgono: git diff con un percorso esterno passa da solo in modalità --no-index.
const FUORI = /[A-Za-z]:[\\/]|(^|[\s=])[\\/~]|\.\.[\\/]/;

function blocca(motivo, ev) {
  traccia(ev, { esito: "BLOCKED", motivo });
  console.error(`Bloccato dal presidio dei reviewer: ${motivo}`);
  process.exit(2); // PreToolUse: exit 2 blocca lo strumento
}

const ev = await leggiPayload();
// Fail-closed: senza un payload leggibile non si sa chi sta agendo, quindi si blocca.
if (!ev) blocca("payload dell'hook illeggibile o vuoto", null);

const ammessi = REVIEWERS.get(ev.agent_type);
if (!ammessi) process.exit(0); // non è un reviewer: decidono i permessi normali

if (!ammessi.has(ev.tool_name)) {
  blocca(`${ev.agent_type} non può usare ${ev.tool_name}: fuori dagli strumenti del suo ruolo`, ev);
}

if (ev.tool_name === "Bash") {
  const cmd = String(ev.tool_input?.command ?? "").trim();
  if (!GIT_IN_LETTURA.test(cmd) || OPERATORI.test(cmd) || OPZIONI.test(cmd) || FUORI.test(cmd)) {
    blocca(`${ev.agent_type} può eseguire solo git diff/log/show/status/blame sul repository, non «${cmd.slice(0, 80)}»`, ev);
  }
}

process.exit(0);
