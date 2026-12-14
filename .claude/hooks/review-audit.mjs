// Hook PostToolUse: registra gli strumenti usati dai reviewer, una riga JSON per chiamata.
// Del payload conserva solo il bersaglio ed esce sempre con 0, perché un audit guasto non deve fermare la sessione.
import { REVIEWERS, traccia, leggiPayload } from "./reviewers.mjs";

// @corso hook-posttooluse: l'audit gira dopo ogni chiamata di strumento riuscita
const ev = await leggiPayload();
// @corso hook-agent-type: si registrano solo le chiamate dei reviewer
if (ev && REVIEWERS.has(ev.agent_type)) {
  const ti = ev.tool_input ?? {};
  const bersaglio = ti.file_path ?? ti.pattern ?? ti.command ?? ti.path ?? ti.uri ?? null;
  // @corso audit-reviewer: chi ha usato quale strumento, su quale bersaglio e in quale sessione
  traccia(ev, {
    esito: "OK",
    bersaglio: bersaglio === null ? null : String(bersaglio).slice(0, 200),
    session: ev.session_id,
  });
}
process.exit(0);
