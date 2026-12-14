"""Prova di finbank-mcp in una sessione vera, che consuma credito.

    .venv/Scripts/python finbank-mcp/prova_review.py

Lo script chiede prima quali strumenti MCP sono disponibili, poi una review di MovementService.java
senza nominare gli strumenti, e registra ogni chiamata a strumento della sessione e del reviewer.
Il server è dichiarato in .mcp.json e le credenziali arrivano dall'ambiente (FINBANK_USERNAME,
FINBANK_PASSWORD). La traccia viene salvata in reviews/mcp/.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage,
                              TextBlock, ToolUseBlock, query)

try:
    sys.stdout.reconfigure(encoding="utf-8")  # la console di Windows non usa UTF-8 in modo predefinito
except (AttributeError, ValueError):
    pass

RADICE = Path(__file__).resolve().parent.parent
AUDIT = RADICE / ".claude" / "logs" / "finbank-mcp.jsonl"
STRUMENTI_MCP = ["mcp__finbank-mcp__get_account_balance", "mcp__finbank-mcp__list_recent_movements",
                 "mcp__finbank-mcp__simulate_transfer_what_if", "ListMcpResourcesTool",
                 "ReadMcpResourceTool"]


def server_da_mcp_json() -> dict:
    """Legge i server dichiarati in .mcp.json, con le ${VAR} risolte dall'ambiente."""
    def espandi(valore: str) -> str:
        """Sostituisce ogni ${NOME} o ${NOME:-predefinito} con il valore dell'ambiente."""
        def sostituisci(m):
            """Restituisce il valore della variabile, o quello predefinito se manca."""
            nome, _, predefinito = m.group(1).partition(":-")
            return os.environ.get(nome, predefinito)
        return re.sub(r"\$\{([^}]+)\}", sostituisci, valore)

    # @corso mcp-json: lo stesso file che usa la sessione interattiva
    dati = json.loads((RADICE / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    for cfg in dati.values():
        cfg["command"] = str(RADICE / cfg["command"])
        cfg["args"] = [str(RADICE / a) if a.endswith(".py") else a for a in cfg.get("args", [])]
        cfg["env"] = {k: espandi(v) for k, v in cfg.get("env", {}).items()}
    return dati


async def sessione(prompt: str) -> dict:
    """Esegue una sessione con il server MCP e raccoglie testo, chiamate a strumento, costo e turni."""
    testo, chiamate, costo, turni = [], [], 0.0, 0
    async for msg in query(prompt=prompt, options=ClaudeAgentOptions(
        cwd=str(RADICE),
        setting_sources=["project"],
        mcp_servers=server_da_mcp_json(),
        allowed_tools=["Agent", "Task", "Read", "Grep", "Glob", "Bash(git diff:*)",
                       "Bash(git log:*)", "Bash(git show:*)", *STRUMENTI_MCP],
        disallowed_tools=["Edit", "Write", "MultiEdit", "NotebookEdit"],
        max_turns=25,
        max_budget_usd=2.0,
    )):
        if isinstance(msg, AssistantMessage):
            for b in msg.content:
                if isinstance(b, ToolUseBlock):
                    # @corso reviewer-usa-mcp: parent_tool_use_id indica una chiamata fatta dal subagent
                    chiamate.append({"chi": "reviewer" if msg.parent_tool_use_id else "sessione",
                                     "strumento": b.name, "argomenti": b.input})
                elif isinstance(b, TextBlock) and msg.parent_tool_use_id is None:
                    testo.append(b.text)
        elif isinstance(msg, ResultMessage):
            costo, turni = msg.total_cost_usd or 0.0, msg.num_turns
    return {"testo": "\n".join(testo), "chiamate": chiamate, "costo": costo, "turni": turni}


def righe_audit() -> list[dict]:
    """Legge le righe del registro di audit del server."""
    if not AUDIT.exists():
        return []
    return [json.loads(r) for r in AUDIT.read_text(encoding="utf-8").splitlines() if r.strip()]


async def main() -> None:
    """Esegue le due sessioni e scrive la traccia con le chiamate viste dalla sessione e dal server."""
    inizio = datetime.now()
    prima = len(righe_audit())

    elenco = await sessione("Quali strumenti MCP hai a disposizione? Elencali per nome, con una riga "
                            "su cosa fa ciascuno. Non usarli.")
    # @corso reviewer-usa-mcp: la richiesta non nomina gli strumenti, che il reviewer deve scegliere da solo
    review = await sessione("Fammi la review di src/main/java/com/lipari/bank/movement/MovementService.java")

    nuove = righe_audit()[prima:]
    cartella = RADICE / "reviews" / "mcp"
    cartella.mkdir(parents=True, exist_ok=True)
    out = cartella / f"prova-review-{inizio:%Y%m%d-%H%M%S}.md"

    md = [f"# Prova di finbank-mcp — {inizio:%d/%m/%Y %H:%M}", "",
          "## 1. «Quali strumenti MCP hai a disposizione?»", "", elenco["testo"].strip(), "",
          "## 2. «Fammi la review di …/MovementService.java»", "",
          "### Chiamate a strumento registrate dalla sessione", "",
          "| chi | strumento | argomenti |", "|---|---|---|"]
    for c in review["chiamate"]:
        md.append(f"| {c['chi']} | `{c['strumento']}` | `{json.dumps(c['argomenti'], ensure_ascii=False)[:160]}` |")
    md += ["", "### Le stesse chiamate viste dal server (`.claude/logs/finbank-mcp.jsonl`)", "",
           "| ora (UTC) | strumento | argomenti | esito |", "|---|---|---|---|"]
    for r in nuove:
        md.append(f"| {r['ts'][11:23]} | `{r['strumento']}` | `{json.dumps(r['argomenti'])}` | {r['esito']} |")
    md += ["", "### Risposta della review", "", review["testo"].strip(), "",
           f"_Costo: elenco ${elenco['costo']:.4f}, review ${review['costo']:.4f}; "
           f"turni della review: {review['turni']}._", ""]
    testo = "\n".join(md)
    for radice in (json.dumps(str(RADICE) + os.sep)[1:-1], str(RADICE) + os.sep):
        testo = testo.replace(radice, "")  # la traccia va nel repository senza i percorsi della macchina
    out.write_text(testo, encoding="utf-8")

    usati = sorted({c["strumento"] for c in review["chiamate"] if c["strumento"].startswith("mcp__")})
    print(f"Traccia: {out.relative_to(RADICE)}")
    print(f"Strumenti MCP usati nella review: {usati or 'nessuno'}")
    print(f"Righe nuove nel registro del server: {len(nuove)}")


if __name__ == "__main__":
    asyncio.run(main())
