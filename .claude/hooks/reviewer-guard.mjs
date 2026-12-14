// Hook PreToolUse con matcher "*": ogni reviewer usa solo gli strumenti del suo ruolo e, in Bash,
// solo git in lettura dentro il repository. La sessione principale e gli altri subagent passano.
import { REVIEWERS, traccia, leggiPayload } from "./reviewers.mjs";

// @corso git-sola-lettura: i soli sottocomandi git ammessi
const GIT_IN_LETTURA = /^git\s+(diff|log|show|status|blame)(\s|$)/;
// Operatori della shell, cioè un secondo comando, una redirezione su file o una sostituzione.
const OPERATORI = /[;&|<>`$()\n]/;
// Opzioni di git che scrivono su file, eseguono programmi o leggono file fuori dal repository.
const OPZIONI = /--output|--ext-diff|--textconv|--no-index|--contents|--ignore-revs-file|--orderfile|\s-O|^git\s+blame\b.*\s-S/;
// Percorsi assoluti o che risalgono, perché con un percorso esterno git diff passa da solo a --no-index.
const FUORI = /[A-Za-z]:[\\/]|(^|[\s=])[\\/~]|\.\.[\\/]/;

// Registra il blocco nell'audit, scrive il motivo su stderr ed esce con 2.
function blocca(motivo, ev) {
  traccia(ev, { esito: "BLOCKED", motivo });
  console.error(`Bloccato dal presidio dei reviewer: ${motivo}`);
  process.exit(2); // @corso hook-exit-2: in PreToolUse exit 2 blocca lo strumento e lo stderr arriva al modello
}

// @corso hook-pretooluse: la guardia gira prima di ogni chiamata di strumento
const ev = await leggiPayload();
// @corso hook-fail-closed: senza un payload leggibile non si sa chi agisce, quindi si blocca
if (!ev) blocca("payload dell'hook illeggibile o vuoto", null);

// @corso hook-agent-type: agent_type vale il name del subagent e manca nella sessione principale
const ammessi = REVIEWERS.get(ev.agent_type);
if (!ammessi) process.exit(0); // non è un reviewer, quindi decidono i permessi normali

// @corso lista-bianca-reviewer: uno strumento fuori dal ruolo si blocca
if (!ammessi.has(ev.tool_name)) {
  blocca(`${ev.agent_type} non può usare ${ev.tool_name}: fuori dagli strumenti del suo ruolo`, ev);
}

// @corso git-sola-lettura: Bash passa solo con git in lettura, senza operatori, opzioni pericolose o percorsi esterni
if (ev.tool_name === "Bash") {
  const cmd = String(ev.tool_input?.command ?? "").trim();
  if (!GIT_IN_LETTURA.test(cmd) || OPERATORI.test(cmd) || OPZIONI.test(cmd) || FUORI.test(cmd)) {
    blocca(`${ev.agent_type} può eseguire solo git diff/log/show/status/blame sul repository, non «${cmd.slice(0, 80)}»`, ev);
  }
}

process.exit(0);
