// SubagentStop: l'uscita di un reviewer deve rispettare la skill review-findings-format.
// Se non la rispetta, l'hook stampa {"decision":"block","reason":...}: il reviewer non si ferma
// e riceve il motivo, così riconsegna nel formato giusto. Gli altri subagent non sono toccati.
import { REVIEWERS, leggiPayload } from "./reviewers.mjs";

const CAMPI = ["reviewer", "severity", "file", "line", "check", "finding", "proposed_fix", "applied"];
const GRAVITA = new Set(["CRITICAL", "HIGH", "MEDIUM", "LOW"]);

function errori(testo, reviewer) {
  const blocco = /```json\s*([\s\S]*?)```/.exec(testo);
  if (!blocco) return ["manca il blocco ```json con l'array dei rilievi"];
  let rilievi;
  try {
    rilievi = JSON.parse(blocco[1]);
  } catch {
    return ["il blocco ```json non è JSON valido"];
  }
  if (!Array.isArray(rilievi)) return ["il blocco ```json deve contenere un array"];
  const e = [];
  if (rilievi.length > 8) e.push(`${rilievi.length} rilievi: il massimo è 8`);
  rilievi.forEach((r, i) => {
    const n = `rilievo ${i + 1}`;
    const mancanti = CAMPI.filter((c) => r?.[c] === undefined || r?.[c] === "");
    if (mancanti.length) e.push(`${n}: mancano ${mancanti.join(", ")}`);
    if (r?.severity !== undefined && !GRAVITA.has(r.severity)) e.push(`${n}: severity «${r.severity}» non ammessa`);
    if (r?.line !== undefined && !(Number.isInteger(r.line) && r.line > 0)) e.push(`${n}: line deve essere un intero positivo`);
    if (r?.applied !== undefined && r.applied !== false) e.push(`${n}: applied deve essere false`);
    if (r?.reviewer !== undefined && r.reviewer !== reviewer) e.push(`${n}: reviewer deve essere "${reviewer}"`);
  });
  return e;
}

const ev = await leggiPayload();
if (!ev || !REVIEWERS.has(ev.agent_type)) process.exit(0);
// stop_hook_active: il reviewer sta già rispondendo a un blocco di questo hook; non si insiste, per non ciclare.
if (ev.stop_hook_active) process.exit(0);

const trovati = errori(String(ev.last_assistant_message ?? ""), ev.agent_type);
if (trovati.length) {
  console.log(JSON.stringify({
    decision: "block",
    reason: `Uscita fuori dal formato della skill review-findings-format: ${trovati.slice(0, 6).join("; ")}. ` +
      "Riconsegna la riga di riepilogo e il blocco ```json con l'array dei rilievi, senza altro testo.",
  }));
}
process.exit(0);
