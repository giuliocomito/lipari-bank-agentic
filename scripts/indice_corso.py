"""Indice delle funzionalità del corso AI Agentic e dei punti del codice in cui le ho implementate.

Ogni funzionalità ha un'etichetta. Nel codice Python e JavaScript la segno con un commento
`@corso <etichetta>`; nei file Markdown e JSON, che non ammettono o non conviene riempire di
commenti, lo script la trova con un'ancora testuale. L'indice si genera dal codice, quindi resta
allineato a ogni modifica.

Uso:
    python scripts/indice_corso.py               indice completo, giorno per giorno
    python scripts/indice_corso.py gather        solo le funzionalità che contengono «gather»
    python scripts/indice_corso.py --verifica    errore se un'etichetta è sconosciuta o non ha posizioni
"""

import re
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
ESTENSIONI = {".py", ".mjs", ".js"}
ESCLUSE = {".git", ".venv", "node_modules", "target", "__pycache__"}
ETICHETTA = re.compile(r"@corso\s+([a-z0-9-]+)")

# Etichetta -> (giorno, nome della funzionalità come la chiama il corso).
VOCABOLARIO = {
    # Giorno 1: Claude Code, subagent, skill, hook e permessi
    "settings-progetto": (1, "settings.json di progetto, condiviso con Git"),
    "permessi-deny": (1, "Permessi: regole deny"),
    "permessi-ask": (1, "Permessi: regole ask"),
    "permessi-percorsi": (1, "Permessi: sintassi dei percorsi nelle regole"),
    "hook-pretooluse": (1, "Hook PreToolUse"),
    "hook-posttooluse": (1, "Hook PostToolUse"),
    "hook-subagentstop": (1, "Hook SubagentStop"),
    "hook-matcher": (1, "Matcher degli hook"),
    "hook-stdin": (1, "Payload JSON dell'hook letto da stdin"),
    "hook-agent-type": (1, "agent_type nel payload: chi sta usando lo strumento"),
    "hook-exit-2": (1, "Exit code 2 che blocca, stderr al modello"),
    "hook-fail-closed": (1, "Presidio che blocca anche quando si guasta"),
    "hook-uscita-json": (1, "Uscita JSON dell'hook (decision e reason)"),
    "hook-stop-hook-active": (1, "stop_hook_active contro i cicli infiniti"),
    "hook-timeout": (1, "Timeout degli hook"),
    "claude-project-dir": (1, "Variabile CLAUDE_PROJECT_DIR"),
    "lista-bianca-reviewer": (1, "Allowlist degli strumenti per ruolo"),
    "git-sola-lettura": (1, "Bash ristretto a git in lettura"),
    "audit-reviewer": (1, "Audit degli strumenti usati dai reviewer"),
    "claude-md": (1, "CLAUDE.md di progetto"),
    "claude-md-import": (1, "Import @percorso nel CLAUDE.md"),
    "rules-paths": (1, "Regole in .claude/rules/ con paths"),
    "subagent": (1, "Subagent in .claude/agents/"),
    "subagent-description": (1, "description del subagent: quando parte e quando no"),
    "subagent-tools": (1, "tools del subagent come allowlist"),
    "subagent-model": (1, "model del subagent"),
    "subagent-skills": (1, "skills precaricate nel subagent"),
    "subagent-maxturns": (1, "maxTurns del subagent"),
    "skill": (1, "Skill in .claude/skills/<nome>/SKILL.md"),
    "skill-solo-modello": (1, "Skill invocabile solo dal modello (user-invocable: false)"),
    "skill-solo-utente": (1, "Skill invocabile solo dall'utente (disable-model-invocation)"),
    "skill-allowed-tools": (1, "allowed-tools della skill"),
    "skill-iniezione-comando": (1, "Iniezione dell'uscita di un comando nella skill"),
    "skill-arguments": (1, "$ARGUMENTS nella skill"),
    "formato-rilievi": (1, "Formato d'uscita condiviso dai reviewer"),
    "prova-presidi": (1, "Prove dei presidi con payload scritti a mano"),
    # Giorno 2: orchestrazione con il Claude Agent SDK
    "sdk-query": (2, "query() e async for sui messaggi"),
    "sdk-opzioni": (2, "ClaudeAgentOptions"),
    "sdk-setting-sources": (2, "setting_sources"),
    "sdk-allowed-tools": (2, "allowed_tools e disallowed_tools"),
    "sdk-permission-mode": (2, "permission_mode"),
    "sdk-max-turns": (2, "max_turns"),
    "sdk-max-budget": (2, "max_budget_usd"),
    "sdk-hooks": (2, "Hook nel codice con HookMatcher"),
    "sdk-tool-use-block": (2, "AssistantMessage e ToolUseBlock"),
    "sdk-result-message": (2, "ResultMessage: consuntivo di token, costo e turni"),
    "sdk-session-id": (2, "session_id"),
    "sdk-env": (2, "Variabili d'ambiente passate alla CLI"),
    "subagent-esplicito": (2, "Invocazione esplicita del subagent per nome"),
    "output-format": (2, "Uscita strutturata (output_format e structured_output)"),
    "validazione-rilievi": (2, "Validazione del senso dei rilievi oltre lo schema"),
    "orchestratore-worker": (2, "Orchestratore con worker"),
    "asyncio-create-task": (2, "asyncio.create_task"),
    "asyncio-gather": (2, "asyncio.gather con return_exceptions"),
    "asyncio-timeout": (2, "asyncio.timeout: tetto di tempo"),
    "tetti-budget": (2, "Tetti di costo e token che fermano la corsa"),
    "budget-worker": (2, "Budget del singolo worker"),
    "deduplica": (2, "Unione dei rilievi doppi"),
    "gravita-discordanti": (2, "Gravità discordanti dichiarate"),
    "cancello-merge": (2, "Riepilogo per gravità e cancello sul merge"),
    "report-unico": (2, "Report Markdown e JSON unico"),
    "correlation-id": (2, "Correlation ID della corsa"),
    "log-strutturato": (2, "Log strutturato JSONL con orari"),
    "opentelemetry": (2, "OpenTelemetry"),
    # Giorno 3: server MCP finbank-mcp
    "mcp-server": (3, "Server FastMCP"),
    "mcp-instructions": (3, "instructions del server"),
    "mcp-versione": (3, "Versione del server"),
    "mcp-stdio": (3, "Trasporto stdio"),
    "mcp-tool": (3, "Tool MCP"),
    "mcp-annotazioni": (3, "Annotazioni dei tool (readOnlyHint e le altre)"),
    "mcp-input-schema": (3, "Schema degli input dai type hint"),
    "mcp-output-schema": (3, "Output schema tipizzato"),
    "mcp-descrizione-tool": (3, "Descrizione del tool: quando usarlo e quando no"),
    "mcp-tetto-liste": (3, "Tetto sulle liste fissato dal server"),
    "mcp-errori-espliciti": (3, "Errori espliciti (ToolError) invece di risultati vuoti"),
    "mcp-mask-error-details": (3, "mask_error_details"),
    "mcp-campi-minimi": (3, "Campi minimi nelle risposte"),
    "mcp-resource": (3, "Resource MCP"),
    "mcp-resource-template": (3, "Resource template con parametri"),
    "mcp-resource-error": (3, "ResourceError"),
    "mcp-prompt": (3, "Prompt MCP"),
    "mcp-sola-lettura": (3, "Nessun tool che muove denaro"),
    "mcp-auth-backend": (3, "Autenticazione del server verso il backend"),
    "mcp-rinnovo-token": (3, "Rinnovo del token scaduto"),
    "mcp-audit": (3, "Audit di ogni invocazione (middleware)"),
    "mcp-rate-limiting": (3, "Rate limiting"),
    "mcp-correlation-id": (3, "Correlation id fino al backend"),
    "mcp-timeout": (3, "Timeout verso il backend"),
    "policy-aml-verifica": (3, "Policy AML: verifica sopra 10.000 EUR"),
    "mcp-json": (3, ".mcp.json alla radice del repository"),
    "reviewer-usa-mcp": (3, "Il reviewer dei movimenti usa i tool MCP"),
    "mcp-test-in-memory": (3, "Test con il client in-memory di FastMCP"),
    "mcp-impronta": (3, "Impronta di tools/list contro il rug pull"),
}

# Etichetta -> posizioni nei file senza commenti, come (file, testo da cercare nella riga).
ANCORE = {
    "settings-progetto": [(".claude/settings.json", '"$schema"')],
    "permessi-deny": [(".claude/settings.json", '"deny"')],
    "permessi-ask": [(".claude/settings.json", '"ask"')],
    "permessi-percorsi": [(".claude/settings.json", "Read(**/.env)"), (".claude/settings.json", "Edit(/.claude/hooks/**)")],
    "hook-pretooluse": [(".claude/settings.json", '"PreToolUse"')],
    "hook-posttooluse": [(".claude/settings.json", '"PostToolUse"')],
    "hook-subagentstop": [(".claude/settings.json", '"SubagentStop"')],
    "hook-matcher": [(".claude/settings.json", '"matcher"')],
    "hook-fail-closed": [(".claude/settings.json", "|| exit 2")],
    "hook-timeout": [(".claude/settings.json", '"timeout"')],
    "claude-project-dir": [(".claude/settings.json", "$CLAUDE_PROJECT_DIR")],
    "claude-md": [("CLAUDE.md", "#")],
    "claude-md-import": [("CLAUDE.md", "@.claude/")],
    "rules-paths": [(".claude/rules/importi.md", "paths:")],
    "subagent": [(".claude/agents/movement-flow-reviewer.md", "name:"), (".claude/agents/amount-compliance-reviewer.md", "name:"),
                 (".claude/agents/api-contract-reviewer.md", "name:"), (".claude/agents/security-reviewer.md", "name:")],
    "subagent-description": [(".claude/agents/movement-flow-reviewer.md", "description:")],
    "subagent-tools": [(".claude/agents/movement-flow-reviewer.md", "tools:")],
    "subagent-model": [(".claude/agents/movement-flow-reviewer.md", "model:")],
    "subagent-skills": [(".claude/agents/movement-flow-reviewer.md", "skills:")],
    "subagent-maxturns": [(".claude/agents/movement-flow-reviewer.md", "maxTurns:")],
    "skill": [(".claude/skills/review-findings-format/SKILL.md", "name:")],
    "skill-solo-modello": [(".claude/skills/review-findings-format/SKILL.md", "user-invocable:")],
    "skill-solo-utente": [(".claude/skills/prova-presidi/SKILL.md", "disable-model-invocation:")],
    "skill-allowed-tools": [(".claude/skills/review-pr/SKILL.md", "allowed-tools:")],
    "skill-iniezione-comando": [(".claude/skills/prova-presidi/SKILL.md", "!`")],
    "skill-arguments": [(".claude/skills/review-pr/SKILL.md", "$ARGUMENTS")],
    "formato-rilievi": [(".claude/skills/review-findings-format/SKILL.md", "description:")],
    "mcp-json": [(".mcp.json", '"mcpServers"')],
    "reviewer-usa-mcp": [(".claude/agents/movement-flow-reviewer.md", "mcp__finbank-mcp__")],
}


def file_da_scansionare():
    """Restituisce i file Python e JavaScript del repository, escluse le cartelle generate."""
    for percorso in sorted(RADICE.rglob("*")):
        if percorso.suffix in ESTENSIONI and not ESCLUSE.intersection(percorso.relative_to(RADICE).parts):
            yield percorso


def posizioni_da_etichette():
    """Raccoglie le posizioni dei commenti @corso nel codice, per etichetta."""
    trovate = {}
    for percorso in file_da_scansionare():
        if percorso.name == Path(__file__).name:
            continue  # il vocabolario qui sotto non è un'implementazione
        for numero, riga in enumerate(percorso.read_text(encoding="utf-8").splitlines(), start=1):
            for etichetta in ETICHETTA.findall(riga):
                trovate.setdefault(etichetta, []).append((percorso.relative_to(RADICE).as_posix(), numero))
    return trovate


def posizioni_da_ancore():
    """Cerca nei file Markdown e JSON la prima riga che contiene ciascuna ancora."""
    trovate = {}
    for etichetta, ancore in ANCORE.items():
        for nome_file, testo in ancore:
            percorso = RADICE / nome_file
            if not percorso.exists():
                continue
            for numero, riga in enumerate(percorso.read_text(encoding="utf-8").splitlines(), start=1):
                if testo in riga:
                    trovate.setdefault(etichetta, []).append((nome_file, numero))
                    break
    return trovate


def main() -> int:
    """Stampa l'indice, o con --verifica controlla che vocabolario e codice coincidano."""
    sys.stdout.reconfigure(encoding="utf-8")  # le lettere accentate restano leggibili nel terminale di Windows
    argomenti = sys.argv[1:]
    verifica = "--verifica" in argomenti
    filtro = next((a.lower() for a in argomenti if not a.startswith("--")), "")

    posizioni = posizioni_da_ancore()
    for etichetta, elenco in posizioni_da_etichette().items():
        posizioni.setdefault(etichetta, []).extend(elenco)

    sconosciute = sorted(set(posizioni) - set(VOCABOLARIO))
    senza_posizione = sorted(set(VOCABOLARIO) - set(posizioni))

    giorno_corrente = None
    for etichetta, (giorno, nome) in VOCABOLARIO.items():
        if filtro and filtro not in etichetta and filtro not in nome.lower():
            continue
        if giorno != giorno_corrente:
            print(f"\nGiorno {giorno}")
            giorno_corrente = giorno
        print(f"  {nome}  [@corso {etichetta}]")
        for nome_file, numero in posizioni.get(etichetta, []):
            print(f"      {nome_file}:{numero}")
        if etichetta not in posizioni:
            print("      (nessuna posizione)")

    if sconosciute or senza_posizione:
        print()
        if sconosciute:
            print("Etichette usate nel codice ma assenti dal vocabolario: " + ", ".join(sconosciute))
        if senza_posizione:
            print("Etichette del vocabolario senza posizioni: " + ", ".join(senza_posizione))
    return 1 if verifica and (sconosciute or senza_posizione) else 0


if __name__ == "__main__":
    sys.exit(main())
