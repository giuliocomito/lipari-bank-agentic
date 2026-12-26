"""Code Review Suite del LipariBank: lancia i quattro reviewer in parallelo e ne riunisce
i rilievi in un report unico.

Uso, dalla radice del repository:

    .venv/Scripts/python code_review_suite.py <bersaglio> [--fail-on HIGH] [--otel]

Il bersaglio è un file, una cartella o una frase come "il commit HEAD (git show HEAD)",
e arriva ai reviewer così come è scritto.

Lo script scrive in reviews/suite/ un report Markdown per chi legge e un JSON per la
pipeline, e registra ogni evento in .claude/logs/suite-audit.jsonl.

Codici di uscita: 0 corsa completa; 2 uso sbagliato; 3 corsa interrotta da un tetto;
4 con --fail-on, almeno un rilievo della gravità indicata o di una più grave;
5 con --fail-on, almeno un reviewer che non ha consegnato.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, HookMatcher,
                              ResultMessage, ToolUseBlock, query)

# Su Windows la console usa cp1252: senza questa impostazione un print con una lettera
# accentata interrompe lo script a fine corsa, quando il report è già stato scritto.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

RADICE = Path(__file__).resolve().parent

# @corso orchestratore-worker: la divisione del lavoro in quattro worker è scritta nel codice.
# I nomi corrispondono ai file di .claude/agents/, che contengono il prompt di ciascun reviewer.
REVIEWERS = [
    ("movement-flow-reviewer", "Come si sposta il denaro"),
    ("amount-compliance-reviewer", "Le regole sul valore di un importo"),
    ("api-contract-reviewer", "Quello che vede il client"),
    ("security-reviewer", "Chi chiama, e cosa gli è permesso"),
]
GRAVITA = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]

# @corso tetti-budget: tetti della suite, che lo script fa rispettare perché nessun worker vede gli altri.
TETTO_SECONDI = 600
TETTO_COSTO = 5.00  # dollari, sulla stima del client (total_cost_usd)
TETTO_TOKEN = 3_000_000  # contati da model_usage, quindi compresi i subagent

# @corso budget-worker: tetti del singolo worker, che l'SDK fa rispettare mentre il worker lavora.
MAX_TURNI_WORKER = 15
# L'SDK controlla max_budget_usd dopo ogni risposta, quindi la stima può superarlo del costo
# di una risposta (la documentazione raccomanda di lasciare un margine). Il 10 per cento del
# tetto resta libero, in modo che quattro sforamenti insieme non superino quello della suite.
MARGINE_COSTO = 0.10


def tetto_costo_worker() -> float:
    """Calcola la quota di costo di ogni worker, lasciando libero il margine del tetto della suite."""
    return TETTO_COSTO * (1 - MARGINE_COSTO) / len(REVIEWERS)


# @corso sdk-allowed-tools: strumenti approvati senza chiedere. Con permission_mode="dontAsk"
# ogni altra chiamata che chiederebbe un permesso viene negata. StructuredOutput è lo
# strumento con cui la CLI consegna l'uscita strutturata.
STRUMENTI_APPROVATI = [
    "Agent", "Read", "Grep", "Glob", "StructuredOutput",
    "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)",
    "Bash(git status:*)", "Bash(git blame:*)",
]
# Strumenti tolti dal contesto del ciclo principale; il subagent ha i propri nel frontmatter.
STRUMENTI_VIETATI = ["Edit", "Write", "MultiEdit", "NotebookEdit"]

# @corso output-format: lo schema riprende i campi della skill review-findings-format.
TESTO = {"type": "string"}
SCHEMA_RILIEVI = {
    "type": "object",
    "properties": {"findings": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "reviewer": TESTO, "severity": {"enum": GRAVITA}, "file": TESTO,
            "line": {"type": "integer", "minimum": 1}, "check": TESTO, "finding": TESTO,
            "proposed_fix": TESTO, "applied": {"const": False},
        },
        "required": ["reviewer", "severity", "file", "line", "check", "finding",
                     "proposed_fix", "applied"],
    }}},
    "required": ["findings"],
}

# Chiavi dei token di model_usage, con i nomi usati nel report.
CHIAVI_TOKEN = {"inputTokens": "input", "outputTokens": "output",
                "cacheReadInputTokens": "cache_letti", "cacheCreationInputTokens": "cache_scritti"}

# Regola «git in sola lettura», la stessa di reviewer-guard.mjs: sottocomandi e opzioni ammessi stanno
# in un file comune, e casi-guardia.json prova le due guardie sugli stessi comandi.
GIT = json.loads((RADICE / ".claude" / "hooks" / "git-in-lettura.json").read_text(encoding="utf-8"))
# Virgolette, barre rovesciate e graffe restano fuori, perché la shell le elabora dopo il controllo.
CARATTERI = re.compile(r"[A-Za-z0-9 _.,:@^~=+/%-]+")
FORMA_BREVE = re.compile(r"-(\d+|[Un]\d+|L\d+,\d+)", re.ASCII)
ESTERNO = re.compile(r"^(?:[A-Za-z]:|/|~)|(?:^|[/:])\.\.(?:/|$)")


@dataclass
class Esito:
    """Raccoglie i rilievi, il consuntivo e l'eventuale errore di un worker."""
    nome: str
    descrizione: str
    findings: list[dict] = field(default_factory=list)
    scartati: int = 0
    token: dict[str, int] = field(default_factory=dict)
    costo: float = 0.0
    turni: int = 0
    secondi: float = 0.0
    avvio: str = ""
    fine: str = ""
    esito_sdk: str = ""
    session_id: str = ""
    negati: list = field(default_factory=list)
    errore: str | None = None


def adesso() -> str:
    """Restituisce l'ora attuale in formato ISO, al millesimo di secondo."""
    return datetime.now().isoformat(timespec="milliseconds")


class Log:
    """Registra gli eventi della corsa a video e nel file JSONL, con l'ora al millesimo."""

    def __init__(self, cid: str) -> None:
        """Prepara il registro della corsa identificata dal correlation ID."""
        self.cid = cid
        self.file = RADICE / ".claude" / "logs" / "suite-audit.jsonl"
        self.file.parent.mkdir(parents=True, exist_ok=True)

    def evento(self, reviewer: str, cosa: str, **dati) -> str:
        """Scrive un evento a video e come riga JSON, e ne restituisce l'orario."""
        ora = adesso()
        extra = " ".join(f"{k}={v}" for k, v in dati.items())
        print(f"{ora[11:]} [{self.cid[:8]}] {reviewer:<28} {cosa} {extra}".rstrip(), flush=True)
        # @corso log-strutturato: una riga JSON per evento, con orario e correlation ID
        riga = {"ts": ora, "correlation_id": self.cid, "reviewer": reviewer, "evento": cosa, **dati}
        with self.file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
        return ora


def richiesta(nome: str, bersaglio: str) -> str:
    """Compone il prompt che chiede al worker di affidare la review al proprio subagent."""
    # @corso subagent-esplicito: il worker nomina il subagent e gli passa solo il bersaglio
    return (
        f"Usa il subagent {nome} per la review di: {bersaglio}\n\n"
        "Il subagent consegna nel formato della skill review-findings-format. "
        "Consegna i suoi rilievi così come sono, senza aggiungerne né toglierne, "
        "nell'uscita strutturata, campo findings. Se nel suo perimetro non c'è niente, "
        "findings è []."
    )


def git_in_lettura(comando: str) -> bool:
    """Indica se il comando è git in sola lettura, sul repository e con sole opzioni note."""
    if not CARATTERI.fullmatch(comando):
        return False
    programma, *resto = comando.split()
    return (programma == "git" and bool(resto) and resto[0] in GIT["sottocomandi"]
            and all(map(argomento_ammesso, resto[1:])))


def argomento_ammesso(argomento: str) -> bool:
    """Controlla un argomento: un'opzione deve essere nell'elenco, un percorso deve restare nel repository."""
    if not argomento.startswith("-"):
        return not ESTERNO.search(argomento)
    nome, uguale, _ = argomento.partition("=")
    if uguale:
        return nome in GIT["opzioni_con_valore"]
    return nome in GIT["opzioni"] or FORMA_BREVE.fullmatch(nome) is not None


# @corso sdk-hooks: la callback del PreToolUse registrata in opzioni() con HookMatcher
async def guardia(dati: dict, tool_use_id: str | None, contesto: dict) -> dict:
    """Nega la scrittura e ogni comando Bash diverso da git in lettura, come reviewer-guard.mjs.
    Scatta anche per il subagent e per gli strumenti già approvati, che can_use_tool non vedrebbe."""
    comando = str(dati.get("tool_input", {}).get("command", "")).strip()
    if dati.get("tool_name") == "Bash" and git_in_lettura(comando):
        return {}
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"la suite di review non modifica nulla e in Bash esegue "
                                    f"solo git in lettura: {dati.get('tool_name')} {comando[:80]}",
    }}


def ambiente(cid: str, nome: str, otel: bool) -> dict[str, str]:
    """Prepara le variabili d'ambiente della CLI, che le trasmette anche ai propri hook."""
    # @corso correlation-id: il correlation ID arriva alla CLI e agli hook di progetto
    env = {"SUITE_CORRELATION_ID": cid, "SUITE_REVIEWER": nome}
    if otel:
        # @corso opentelemetry: la CLI esporta da sé via OTLP verso OTEL_EXPORTER_OTLP_ENDPOINT.
        # L'esportatore console è escluso, perché lo stdout della CLI porta i messaggi verso l'SDK.
        env |= {
            "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
            "CLAUDE_CODE_ENHANCED_TELEMETRY_BETA": "1",  # le tracce sono in beta
            "OTEL_TRACES_EXPORTER": "otlp", "OTEL_METRICS_EXPORTER": "otlp",
            "OTEL_LOGS_EXPORTER": "otlp", "OTEL_SERVICE_NAME": "code-review-suite",
            "OTEL_RESOURCE_ATTRIBUTES": f"suite.correlation_id={cid},suite.reviewer={nome}",
        }
    return env


def opzioni(env: dict[str, str]) -> ClaudeAgentOptions:
    """Costruisce le opzioni con cui l'SDK avvia la sessione di un worker."""
    # @corso sdk-opzioni
    return ClaudeAgentOptions(
        cwd=str(RADICE),
        # @corso sdk-setting-sources: carica solo la .claude/ del progetto (subagent, skill, hook,
        # CLAUDE.md). Con None l'SDK caricherebbe anche la ~/.claude di chi lancia la suite.
        setting_sources=["project"],
        allowed_tools=STRUMENTI_APPROVATI,  # @corso sdk-allowed-tools
        disallowed_tools=STRUMENTI_VIETATI,
        # @corso sdk-permission-mode: ciò che non è approvato viene negato senza attese
        permission_mode="dontAsk",
        # @corso sdk-hooks
        hooks={"PreToolUse": [HookMatcher(matcher="Bash|Edit|Write|MultiEdit|NotebookEdit",
                                          hooks=[guardia])]},
        output_format={"type": "json_schema", "schema": SCHEMA_RILIEVI},  # @corso output-format
        max_turns=MAX_TURNI_WORKER,  # @corso sdk-max-turns
        max_budget_usd=tetto_costo_worker(),  # @corso sdk-max-budget
        env=env,  # @corso sdk-env
    )


async def esegui(esito: Esito, bersaglio: str, log: Log, env: dict[str, str]) -> None:
    """Esegue un worker: lancia il suo reviewer e ne riempie l'Esito.
    Un errore finisce in esito.errore; la cancellazione si rilancia, perché l'orchestratore la veda."""
    esito.avvio = log.evento(esito.nome, "avvio")
    t0 = time.monotonic()
    evento = "fine"
    try:
        # @corso sdk-query: ogni worker apre una sessione e ne scorre i messaggi
        async for msg in query(prompt=richiesta(esito.nome, bersaglio), options=opzioni(env)):
            if isinstance(msg, AssistantMessage):
                for b in msg.content:
                    # @corso sdk-tool-use-block: un evento per strumento fa da battito di avanzamento
                    if isinstance(b, ToolUseBlock):
                        log.evento(esito.nome, "strumento", nome=b.name, id=b.id,
                                   subagent=msg.parent_tool_use_id is not None)
            elif isinstance(msg, ResultMessage):  # @corso sdk-result-message
                leggi_consuntivo(esito, msg)
                interpreta(esito, msg)
    except asyncio.CancelledError:
        evento = "interrotto"
        raise
    except Exception as exc:  # comprende ResultError, che l'SDK solleva dopo un esito d'errore
        esito.errore = f"{type(exc).__name__}: {exc}"
    finally:
        esito.secondi = time.monotonic() - t0
        if esito.errore and evento == "fine":
            evento = "fallito"
        # @corso sdk-session-id: il session_id di ogni worker resta nel registro
        esito.fine = log.evento(
            esito.nome, evento, session_id=esito.session_id, findings=len(esito.findings),
            negati=len(esito.negati), turni=esito.turni, token=sum(esito.token.values()),
            costo_usd=round(esito.costo, 4), secondi=round(esito.secondi, 1),
        )


def leggi_consuntivo(esito: Esito, msg: ResultMessage) -> None:
    """Copia nell'Esito il consuntivo del ResultMessage: token, costo, turni, sessione e rifiuti.
    I token vengono da model_usage, che conta anche i subagent, a differenza di usage."""
    # @corso sdk-result-message
    modelli = (msg.model_usage or {}).values()
    esito.token = {nostro: sum(int(m.get(loro) or 0) for m in modelli)
                   for loro, nostro in CHIAVI_TOKEN.items()}
    esito.costo = float(msg.total_cost_usd or 0.0)  # stima del client, non l'importo fatturato
    esito.turni = int(msg.num_turns or 0)
    esito.esito_sdk = msg.subtype or ""
    esito.session_id = msg.session_id or ""  # @corso sdk-session-id
    esito.negati = list(msg.permission_denials or [])


def interpreta(esito: Esito, msg: ResultMessage) -> None:
    """Legge i rilievi da structured_output e dichiara fallito il worker che non li consegna."""
    # @corso output-format: i rilievi arrivano già validati dallo schema. Un risultato senza
    # uscita strutturata vale come fallimento anche se il subtype è success.
    dati = msg.structured_output
    if msg.is_error or not isinstance(dati, dict) or not isinstance(dati.get("findings"), list):
        esito.errore = (f"nessuna uscita strutturata (subtype {msg.subtype}, "
                        f"terminal_reason {msg.terminal_reason}, errors {msg.errors})")
        return
    for r in dati["findings"]:
        f = normalizza(r, esito.nome)
        if f is None:
            esito.scartati += 1
        else:
            esito.findings.append(f)


def normalizza(r: object, reviewer: str) -> dict | None:
    """Uniforma un rilievo e lo scarta se non ha una gravità nota, un file e una riga positiva.
    Lo schema controlla la forma del rilievo, non il suo senso."""
    # @corso validazione-rilievi: oltre allo schema, scarta i rilievi senza senso
    if not isinstance(r, dict):
        return None
    gravita = str(r.get("severity", "")).upper()
    file = str(r.get("file", "")).replace("\\", "/").removeprefix("./").strip()
    riga = r.get("line")
    if type(riga) is not int or riga < 1 or gravita not in GRAVITA or not file:
        return None
    return {
        "reviewer": str(r.get("reviewer") or reviewer),
        "severity": gravita,
        "file": file,
        "line": riga,
        "check": str(r.get("check", "")),
        "finding": str(r.get("finding", "")),
        "proposed_fix": str(r.get("proposed_fix", "")),
    }


def identificatori(f: dict) -> set[str]:
    """Estrae i nomi di codice citati nel rilievo, per esempio queryForObject."""
    testo = f"{f['finding']} {f['proposed_fix']}"
    return {w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", testo)
            if re.search(r"[a-z][A-Z]|[A-Z][a-z]+[A-Z]", w)}


def parole(f: dict) -> set[str]:
    """Restituisce le parole di almeno quattro lettere della descrizione del rilievo."""
    return {w for w in re.findall(r"\w+", f["finding"].lower()) if len(w) >= 4}


def stesso_difetto(a: dict, b: dict) -> bool:
    """Stabilisce se due rilievi sulla stessa riga, di reviewer diversi, descrivono lo stesso difetto.
    Nel dubbio non li unisce: un doppione costa un minuto di lettura, un'unione sbagliata un difetto."""
    # @corso deduplica: sulla stessa findById possono stare un difetto di concorrenza e uno di
    # autorizzazione, che vanno tenuti separati.
    if a["reviewer"] == b["reviewer"]:
        return False
    if len(identificatori(a) & identificatori(b)) >= 2:
        return True
    pa, pb = parole(a), parole(b)
    return bool(pa | pb) and len(pa & pb) / len(pa | pb) >= 0.25


def consolida(esiti: list[Esito]) -> list[dict]:
    """Unisce i doppioni e conserva, per ogni rilievo unico, la gravità data da ciascun reviewer.
    Per il riepilogo e il cancello vale la più alta, così basta un reviewer a bloccare il merge."""
    per_riga: dict[tuple[str, int], list[dict]] = {}
    for e in esiti:
        for f in e.findings:
            per_riga.setdefault((f["file"], f["line"]), []).append(f)

    unici = []
    for (file, riga), fs in per_riga.items():
        # @corso deduplica: stesso file, stessa riga, reviewer diversi, stesso difetto
        gruppi: list[list[dict]] = []
        for f in fs:
            casa = next((g for g in gruppi if any(stesso_difetto(f, x) for x in g)), None)
            if casa is None:
                gruppi.append([f])
            else:
                casa.append(f)
        for g in gruppi:
            # @corso gravita-discordanti: si conserva la gravità di ogni reviewer
            per_reviewer: dict[str, str] = {}
            for f in g:
                prima = per_reviewer.get(f["reviewer"], "LOW")
                per_reviewer[f["reviewer"]] = min(prima, f["severity"], key=GRAVITA.index)
            unici.append({
                "file": file,
                "line": riga,
                "severity": min(per_reviewer.values(), key=GRAVITA.index),
                "severity_per_reviewer": per_reviewer,
                "discordanti": len(set(per_reviewer.values())) > 1,
                "reviewers": sorted(per_reviewer),
                "rilievi": [{k: f[k] for k in ("reviewer", "severity", "check", "finding",
                                               "proposed_fix")} for f in g],
            })
    unici.sort(key=lambda u: (GRAVITA.index(u["severity"]), u["file"], u["line"]))
    return unici


def oltre_tetto(esiti: list[Esito]) -> str | None:
    """Restituisce il motivo se la spesa o i token della suite superano il tetto, altrimenti None."""
    # @corso tetti-budget
    costo = sum(e.costo for e in esiti)
    token = sum(sum(e.token.values()) for e in esiti)
    if costo > TETTO_COSTO:
        return f"costo {costo:.2f} USD oltre il tetto di {TETTO_COSTO:.2f}"
    if token > TETTO_TOKEN:
        return f"token {token:,} oltre il tetto di {TETTO_TOKEN:,}"
    return None


async def suite(bersaglio: str, log: Log, otel: bool = False
                ) -> tuple[list[Esito], str | None, float]:
    """Avvia i worker insieme e ferma quelli ancora in corso se la corsa supera un tetto."""
    # @corso orchestratore-worker: un Esito e un task per reviewer
    esiti = [Esito(nome, descrizione) for nome, descrizione in REVIEWERS]
    # @corso asyncio-create-task: la lista compiti conserva i riferimenti ai task
    compiti = [asyncio.create_task(esegui(e, bersaglio, log, ambiente(log.cid, e.nome, otel)))
               for e in esiti]
    interruzione = None

    def controlla_tetti(_finito: asyncio.Task) -> None:
        """Controlla costo e token a ogni worker concluso e, oltre un tetto, cancella quelli in corso."""
        nonlocal interruzione
        in_corso = [t for t in compiti if not t.done()]
        motivo = oltre_tetto(esiti)
        # @corso tetti-budget: a corsa finita non resta nessuno da fermare
        if motivo and in_corso and interruzione is None:
            interruzione = motivo
            for t in in_corso:
                t.cancel()

    for t in compiti:
        t.add_done_callback(controlla_tetti)
    avvio = time.monotonic()
    try:
        async with asyncio.timeout(TETTO_SECONDI):  # @corso asyncio-timeout
            await asyncio.gather(*compiti, return_exceptions=True)  # @corso asyncio-gather
    except TimeoutError:  # gather, cancellato, cancella i worker e aspetta che si chiudano
        interruzione = f"durata oltre il tetto di {TETTO_SECONDI}s"
    if interruzione:
        log.evento("suite", "tetto superato", motivo=interruzione)

    for e, t in zip(esiti, compiti):
        if t.cancelled():
            e.errore = f"interrotto: {interruzione}"
        elif t.exception() is not None and e.errore is None:  # eccezione fuori dal try di esegui
            e.errore = f"{type(t.exception()).__name__}: {t.exception()}"
    return esiti, interruzione, time.monotonic() - avvio


def riepilogo(unici: list[dict]) -> dict[str, int]:
    """Conta i rilievi unici per gravità."""
    conteggio = {g: 0 for g in GRAVITA}  # @corso cancello-merge
    for u in unici:
        conteggio[u["severity"]] += 1
    return conteggio


def rendi_markdown(dati: dict) -> str:
    """Compone il report Markdown della corsa per chi lo legge."""
    # @corso report-unico
    c, t = dati["consumo"], dati["consumo"]["token"]
    righe = [
        f"# Code Review Suite, corsa `{dati['correlation_id']}`",
        "",
        f"**Bersaglio**: {dati['bersaglio']}  ",
        f"**Avvio**: {dati['avvio']} · **Durata**: {c['secondi']:.1f}s · "
        f"**Token, compresi i subagent**: {sum(t.values()):,} (input {t['input']:,}, "
        f"output {t['output']:,}, letti dalla cache {t['cache_letti']:,}, scritti in cache "
        f"{t['cache_scritti']:,}) · **Costo stimato dal client**: ${c['costo_usd']:.4f}",
        "",
    ]
    if dati["interruzione"]:
        righe += [f"> **Corsa interrotta**: {dati['interruzione']}. I reviewer ancora in corso "
                  "sono stati fermati e l'SDK non ha riportato il loro costo.", ""]
    if dati["avviso"]:
        righe += [f"> **Tetto superato a corsa conclusa**: {dati['avviso']}. Tutti i reviewer "
                  "avevano già finito, quindi nessuno è stato fermato e il cancello resta valido.", ""]

    r = dati["riepilogo"]
    righe += [
        "## Riepilogo per gravità",
        "",
        "Il riepilogo conta ogni rilievo con la gravità più alta fra quelle assegnate dai "
        "reviewer, che è la stessa usata dal cancello.",
        "",
        "| CRITICAL | HIGH | MEDIUM | LOW |",
        "|:-:|:-:|:-:|:-:|",
        f"| {r['CRITICAL']} | {r['HIGH']} | {r['MEDIUM']} | {r['LOW']} |",
        "",
        f"I rilievi consegnati dai reviewer sono **{dati['findings_totali']}**, "
        f"quelli che restano dopo l'unione dei doppioni sono **{len(dati['findings'])}** "
        f"e quelli con gravità discordanti sono **{sum(u['discordanti'] for u in dati['findings'])}**.",
        "",
        "## Reviewer",
        "",
        "| reviewer | stato | rilievi | negati | turni | token | costo | durata | avvio | fine | sessione |",
        "|---|---|:-:|:-:|:-:|--:|--:|--:|---|---|---|",
    ]
    for e in dati["reviewer"]:
        stato = "✓" if not e["errore"] else "✗ fallito"
        righe.append(
            f"| {e['nome']} | {stato} | {len(e['findings'])} | {len(e['negati'])} | "
            f"{e['turni']} | {sum(e['token'].values()):,} | ${e['costo']:.4f} | "
            f"{e['secondi']:.1f}s | {e['avvio'][11:]} | {e['fine'][11:]} | "
            f"`{e['session_id'][:8]}` |"
        )
    righe.append("")

    falliti = [e for e in dati["reviewer"] if e["errore"]]
    if falliti:
        righe += ["## Sezioni fallite", ""]
        righe += [f"- **{e['nome']}**: {e['errore']}" for e in falliti]
        righe.append("")

    negati = [(e["nome"], n) for e in dati["reviewer"] for n in e["negati"]]
    if negati:
        righe += ["## Strumenti negati (permission_denials)", ""]
        righe += [f"- **{nome}**: `{n.get('tool_name')}` {json.dumps(n.get('tool_input'), ensure_ascii=False)[:160]}"
                  for nome, n in negati]
        righe.append("")

    righe += ["## Rilievi", ""]
    if not dati["findings"]:
        righe += ["_I reviewer non hanno trovato rilievi._", ""]
    for u in dati["findings"]:
        if u["discordanti"]:
            # @corso gravita-discordanti: il report dichiara la gravità data da ciascun reviewer
            dettaglio = ", ".join(f"{rv}: {g}" for rv, g in sorted(u["severity_per_reviewer"].items()))
            testa = f"**[{u['severity']}]** `{u['file']}:{u['line']}`, gravità discordante ({dettaglio})"
        else:
            testa = (f"**[{u['severity']}]** `{u['file']}:{u['line']}`, "
                     f"segnalato da {', '.join(u['reviewers'])}")
        righe += [f"### {testa}", ""]
        for f in u["rilievi"]:
            righe.append(f"- _{f['reviewer']} · {f['severity']} · {f['check']}_: {f['finding']}")
            righe.append(f"  - Correzione proposta: {f['proposed_fix']}")
        righe.append("")
    return "\n".join(righe)


def main() -> int:
    """Esegue la suite dalla riga di comando, scrive il report e restituisce il codice di uscita."""
    global TETTO_SECONDI, TETTO_COSTO, TETTO_TOKEN
    parser = argparse.ArgumentParser(description="Code Review Suite del LipariBank")
    parser.add_argument("bersaglio", help="file, cartella o descrizione del cambiamento da rivedere")
    parser.add_argument("--fail-on", choices=GRAVITA,
                        help="esce con 4 se c'è almeno un rilievo di questa gravità o di una più grave, "
                             "con 5 se un reviewer non ha consegnato")
    parser.add_argument("--tetto-secondi", type=float, default=TETTO_SECONDI,
                        help=f"durata massima della suite (default {TETTO_SECONDI})")
    parser.add_argument("--tetto-costo", type=float, default=TETTO_COSTO,
                        help=f"spesa massima stimata della suite in USD (default {TETTO_COSTO})")
    parser.add_argument("--tetto-token", type=int, default=TETTO_TOKEN,
                        help=f"token massimi della suite, compresi i subagent (default {TETTO_TOKEN})")
    parser.add_argument("--otel", action="store_true",
                        help="fa esportare alla CLI tracce, metriche ed eventi OpenTelemetry via OTLP")
    args = parser.parse_args()
    TETTO_SECONDI, TETTO_COSTO, TETTO_TOKEN = args.tetto_secondi, args.tetto_costo, args.tetto_token

    cid = str(uuid.uuid4())  # @corso correlation-id: un identificativo unico per corsa
    log = Log(cid)
    avvio = adesso()
    log.evento("suite", "avvio", bersaglio=args.bersaglio, worker=len(REVIEWERS), otel=args.otel)

    esiti, interruzione, secondi = asyncio.run(suite(args.bersaglio, log, args.otel))
    unici = consolida(esiti)
    consumo = {
        "secondi": secondi,
        "token": {k: sum(e.token.get(k, 0) for e in esiti) for k in CHIAVI_TOKEN.values()},
        "costo_usd": sum(e.costo for e in esiti),
    }
    dati = {
        "correlation_id": cid,
        "bersaglio": args.bersaglio,
        "avvio": avvio,
        "interruzione": interruzione,
        "avviso": None if interruzione else oltre_tetto(esiti),
        "tetti": {"secondi": TETTO_SECONDI, "costo_usd": TETTO_COSTO, "token": TETTO_TOKEN,
                  "turni_worker": MAX_TURNI_WORKER, "costo_worker_usd": tetto_costo_worker()},
        "consumo": consumo,
        "riepilogo": riepilogo(unici),
        "findings_totali": sum(len(e.findings) for e in esiti),
        "findings": unici,
        "reviewer": [asdict(e) for e in esiti],
    }

    # @corso report-unico: lo stesso contenuto in Markdown per chi legge e in JSON per la pipeline
    cartella = RADICE / "reviews" / "suite"
    cartella.mkdir(parents=True, exist_ok=True)
    base = cartella / f"report-{datetime.now():%Y%m%d-%H%M%S}-{cid[:8]}"
    base.with_suffix(".md").write_text(rendi_markdown(dati), encoding="utf-8")
    base.with_suffix(".json").write_text(json.dumps(dati, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    log.evento("suite", "fine", secondi=round(secondi, 1), costo_usd=round(consumo["costo_usd"], 4),
               token=sum(consumo["token"].values()), findings=dati["findings_totali"],
               unici=len(unici))
    print(f"\nReport: {base.with_suffix('.md').relative_to(RADICE)}")

    if interruzione:
        return 3
    if args.fail_on:
        # @corso cancello-merge: 4 se c'è un rilievo grave quanto la soglia o di più
        soglia = GRAVITA.index(args.fail_on)
        if any(GRAVITA.index(u["severity"]) <= soglia for u in unici):
            return 4
        if any(e.errore for e in esiti):  # una sezione mancante non equivale a nessun difetto
            return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
