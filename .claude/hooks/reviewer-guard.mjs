// Hook PreToolUse con matcher "*": ogni reviewer usa solo gli strumenti del suo ruolo e, in Bash,
// solo git in lettura dentro il repository. La sessione principale e gli altri subagent passano.
import { readFileSync } from "node:fs";
import { REVIEWERS, traccia, leggiPayload } from "./reviewers.mjs";

// @corso git-sola-lettura: i soli sottocomandi e le sole opzioni ammessi, letti anche da code_review_suite.py
const GIT = JSON.parse(readFileSync(new URL("./git-in-lettura.json", import.meta.url), "utf8"));
// Soli caratteri ammessi in un comando. Virgolette, barre rovesciate e graffe restano fuori perché la shell
// le elabora dopo il controllo: --out"put" passerebbe e diventerebbe --output, che scrive un file.
const CARATTERI = /^[A-Za-z0-9 _.,:@^~=+/%-]+$/;
// Forme brevi con un numero: -5, -U3, -n5 e -L10,20.
const FORMA_BREVE = /^-(\d+|[Un]\d+|L\d+,\d+)$/;
// Percorsi assoluti o che risalgono, perché con un percorso esterno git diff passa da solo a --no-index.
const ESTERNO = /^(?:[A-Za-z]:|\/|~)|(?:^|[/:])\.\.(?:\/|$)/;

// Restituisce il motivo per cui un comando va bloccato, oppure null se è git in lettura sul repository.
function motivoComando(comando) {
  if (!CARATTERI.test(comando)) return "il comando contiene caratteri che la shell può trasformare";
  const [programma, sottocomando, ...argomenti] = comando.split(/ +/);
  if (programma !== "git" || !GIT.sottocomandi.includes(sottocomando)) return "non è un comando git in lettura";
  return argomenti.map(motivoArgomento).find((motivo) => motivo !== null) ?? null;
}

// Controlla un argomento: un'opzione deve essere nell'elenco, un percorso deve restare nel repository.
function motivoArgomento(argomento) {
  if (!argomento.startsWith("-")) return ESTERNO.test(argomento) ? `il percorso ${argomento} esce dal repository` : null;
  const [nome, valore] = argomento.split(/=(.*)/s);
  const nota = valore === undefined
    ? GIT.opzioni.includes(nome) || FORMA_BREVE.test(nome)
    : GIT.opzioni_con_valore.includes(nome);
  return nota ? null : `l'opzione ${nome} non è fra quelle ammesse`;
}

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

// @corso git-sola-lettura: Bash passa solo con sottocomandi, opzioni e caratteri dell'elenco
if (ev.tool_name === "Bash") {
  const cmd = String(ev.tool_input?.command ?? "").trim();
  const motivo = motivoComando(cmd);
  if (motivo) {
    blocca(`${ev.agent_type} può eseguire solo git diff/log/show/status/blame sul repository, non «${cmd.slice(0, 80)}»: ${motivo}`, ev);
  }
}

process.exit(0);
