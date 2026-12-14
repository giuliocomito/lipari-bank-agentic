// PostToolUse: traccia degli strumenti usati dai reviewer, una riga JSON per chiamata.
// Registra solo i subagent reviewer e solo il bersaglio della chiamata, non il payload intero.
// Esce sempre con 0: un audit che si rompe non deve fermare la sessione.
import { REVIEWERS, traccia, leggiPayload } from "./reviewers.mjs";

const ev = await leggiPayload();
if (ev && REVIEWERS.has(ev.agent_type)) {
  const ti = ev.tool_input ?? {};
  const bersaglio = ti.file_path ?? ti.pattern ?? ti.command ?? ti.path ?? ti.uri ?? null;
  traccia(ev, {
    esito: "OK",
    bersaglio: bersaglio === null ? null : String(bersaglio).slice(0, 200),
    session: ev.session_id,
  });
}
process.exit(0);
