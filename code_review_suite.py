"""Code Review Suite del LipariBank: i quattro reviewer in parallelo, un report solo.

Uso, dalla radice del repository:

    .venv/Scripts/python code_review_suite.py <cosa rivedere> [--fail-on HIGH] [--otel]

    <cosa rivedere> è un file, una cartella o una frase come
    "il commit HEAD (git show HEAD)": arriva così com'è ai reviewer.

Scrive in reviews/suite/ un report Markdown per chi legge e un JSON per la pipeline,
e una riga per evento in .claude/logs/suite-audit.jsonl.

Codici di uscita: 0 run completo, 3 run interrotto da un tetto, 4 il cancello
--fail-on ha trovato rilievi di quella gravità o più gravi, 5 con --fail-on almeno un
reviewer non ha consegnato, 2 uso sbagliato.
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

# Su Windows la console è cp1252: senza questo, un print con un accento fa esplodere
# lo script a fine run, quando il report è già stato scritto.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

RADICE = Path(__file__).resolve().parent

# I nomi corrispondono ai file in .claude/agents/: il prompt di ciascuno vive lì.
REVIEWERS = [
    ("movement-flow-reviewer", "Come si sposta il denaro"),
    ("amount-compliance-reviewer", "Le regole sul valore di un importo"),
    ("api-contract-reviewer", "Quello che vede il client"),
    ("security-reviewer", "Chi chiama, e cosa gli è permesso"),
]
GRAVITA = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]

# Tetti della suite: li fa rispettare questo script, perché i worker non si vedono fra loro.
TETTO_SECONDI = 600
TETTO_COSTO = 5.00  # USD, sulla stima del client (total_cost_usd)
TETTO_TOKEN = 3_000_000  # da model_usage, quindi compresi i subagent

# Tetti del singolo worker: li fa rispettare l'SDK mentre il worker gira.
MAX_TURNI_WORKER = 15
# max_budget_usd si controlla dopo ogni risposta, quindi la stima può superarlo del costo
# di una risposta («leave headroom», dice la documentazione): il 10 per cento del tetto
# resta di margine perché quattro sforamenti insieme non superino quello della suite.
MARGINE_COSTO = 0.10


def tetto_costo_worker() -> float:
    return TETTO_COSTO * (1 - MARGINE_COSTO) / len(REVIEWERS)


# Approvati senza chiedere. Con permission_mode="dontAsk" ogni altra chiamata che
# chiederebbe un permesso viene negata. StructuredOutput è lo strumento con cui la CLI
# consegna l'uscita strutturata.
STRUMENTI_APPROVATI = [
    "Agent", "Read", "Grep", "Glob", "StructuredOutput",
    "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)",
    "Bash(git status:*)", "Bash(git blame:*)",
]
# Tolti dal contesto del ciclo principale; il subagent ha i suoi nel frontmatter.
STRUMENTI_VIETATI = ["Edit", "Write", "MultiEdit", "NotebookEdit"]

# Uscita strutturata: lo schema dei sette campi della skill review-findings-format.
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

# I token di model_usage, con i nomi del report.
CHIAVI_TOKEN = {"inputTokens": "input", "outputTokens": "output",
                "cacheReadInputTokens": "cache_letti", "cacheCreationInputTokens": "cache_scritti"}

GIT_IN_LETTURA = re.compile(r"git\s+(diff|log|show|status|blame)(\s|$)")
PERICOLOSI = re.compile(r"[;&|<>`$()\n]|--output|--ext-diff|--textconv")


@dataclass
class Esito:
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
    return datetime.now().isoformat(timespec="milliseconds")


class Log:
    """Una riga a video con l'orario al millesimo, e una riga JSON per il tracciamento."""

    def __init__(self, cid: str) -> None:
        self.cid = cid
        self.file = RADICE / ".claude" / "logs" / "suite-audit.jsonl"
        self.file.parent.mkdir(parents=True, exist_ok=True)

    def evento(self, reviewer: str, cosa: str, **dati) -> str:
        ora = adesso()
        extra = " ".join(f"{k}={v}" for k, v in dati.items())
        print(f"{ora[11:]} [{self.cid[:8]}] {reviewer:<28} {cosa} {extra}".rstrip(), flush=True)
        riga = {"ts": ora, "correlation_id": self.cid, "reviewer": reviewer, "evento": cosa, **dati}
        with self.file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
        return ora


def richiesta(nome: str, bersaglio: str) -> str:
    return (
        f"Usa il subagent {nome} per la review di: {bersaglio}\n\n"
        "Il subagent consegna nel formato della skill review-findings-format. "
        "Consegna i suoi rilievi così come sono, senza aggiungerne né toglierne, "
        "nell'uscita strutturata, campo findings. Se nel suo perimetro non c'è niente, "
        "findings è []."
    )


async def guardia(dati: dict, tool_use_id: str | None, contesto: dict) -> dict:
    """PreToolUse in Python, la stessa regola di reviewer-guard.mjs: niente scrittura,
    in Bash solo git in lettura. Scatta anche per le chiamate del subagent e per quelle
    già approvate da allowed_tools, che una callback can_use_tool non vedrebbe."""
    comando = str(dati.get("tool_input", {}).get("command", "")).strip()
    if dati.get("tool_name") == "Bash" and GIT_IN_LETTURA.match(comando) \
            and not PERICOLOSI.search(comando):
        return {}
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"la suite di review non modifica nulla e in Bash esegue "
                                    f"solo git in lettura: {dati.get('tool_name')} {comando[:80]}",
    }}


def ambiente(cid: str, nome: str, otel: bool) -> dict[str, str]:
    """Variabili per il processo della CLI, e quindi anche per i suoi hook di progetto."""
    env = {"SUITE_CORRELATION_ID": cid, "SUITE_REVIEWER": nome}
    if otel:
        # La CLI esporta da sé via OTLP verso OTEL_EXPORTER_OTLP_ENDPOINT; mai "console",
        # perché lo stdout della CLI è il canale dei messaggi verso l'SDK.
        env |= {
            "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
            "CLAUDE_CODE_ENHANCED_TELEMETRY_BETA": "1",  # le tracce sono in beta
            "OTEL_TRACES_EXPORTER": "otlp", "OTEL_METRICS_EXPORTER": "otlp",
            "OTEL_LOGS_EXPORTER": "otlp", "OTEL_SERVICE_NAME": "code-review-suite",
            "OTEL_RESOURCE_ATTRIBUTES": f"suite.correlation_id={cid},suite.reviewer={nome}",
        }
    return env


def opzioni(env: dict[str, str]) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        cwd=str(RADICE),
        # Solo la .claude/ del progetto (subagent, skill, hook, CLAUDE.md). Con None l'SDK
        # caricherebbe anche ~/.claude di chi lancia la suite: qui serve a isolare la corsa.
        setting_sources=["project"],
        allowed_tools=STRUMENTI_APPROVATI,
        disallowed_tools=STRUMENTI_VIETATI,
        permission_mode="dontAsk",  # ciò che non è approvato è negato, senza attese
        hooks={"PreToolUse": [HookMatcher(matcher="Bash|Edit|Write|MultiEdit|NotebookEdit",
                                          hooks=[guardia])]},
        output_format={"type": "json_schema", "schema": SCHEMA_RILIEVI},
        max_turns=MAX_TURNI_WORKER,
        max_budget_usd=tetto_costo_worker(),
        env=env,
    )


async def esegui(esito: Esito, bersaglio: str, log: Log, env: dict[str, str]) -> None:
    """Un worker: lancia un reviewer e riempie il suo Esito. Un errore diventa esito.errore;
    la cancellazione si registra e si rilancia, altrimenti l'orchestratore non la vedrebbe."""
    esito.avvio = log.evento(esito.nome, "avvio")
    t0 = time.monotonic()
    evento = "fine"
    try:
        async for msg in query(prompt=richiesta(esito.nome, bersaglio), options=opzioni(env)):
            if isinstance(msg, AssistantMessage):
                for b in msg.content:
                    if isinstance(b, ToolUseBlock):  # il battito di avanzamento
                        log.evento(esito.nome, "strumento", nome=b.name, id=b.id,
                                   subagent=msg.parent_tool_use_id is not None)
            elif isinstance(msg, ResultMessage):
                leggi_consuntivo(esito, msg)
                interpreta(esito, msg)
    except asyncio.CancelledError:
        evento = "interrotto"
        raise
    except Exception as exc:  # anche ResultError, che l'SDK solleva dopo un esito d'errore
        esito.errore = f"{type(exc).__name__}: {exc}"
    finally:
        esito.secondi = time.monotonic() - t0
        if esito.errore and evento == "fine":
            evento = "fallito"
        esito.fine = log.evento(
            esito.nome, evento, session_id=esito.session_id, findings=len(esito.findings),
            negati=len(esito.negati), turni=esito.turni, token=sum(esito.token.values()),
            costo_usd=round(esito.costo, 4), secondi=round(esito.secondi, 1),
        )


def leggi_consuntivo(esito: Esito, msg: ResultMessage) -> None:
    """Il consuntivo del ResultMessage. model_usage conta anche i subagent, dove il
    revisore lavora davvero; usage conterebbe solo il ciclo principale."""
    modelli = (msg.model_usage or {}).values()
    esito.token = {nostro: sum(int(m.get(loro) or 0) for m in modelli)
                   for loro, nostro in CHIAVI_TOKEN.items()}
    esito.costo = float(msg.total_cost_usd or 0.0)  # stima del client, non fattura
    esito.turni = int(msg.num_turns or 0)
    esito.esito_sdk = msg.subtype or ""
    esito.session_id = msg.session_id or ""
    esito.negati = list(msg.permission_denials or [])


def interpreta(esito: Esito, msg: ResultMessage) -> None:
    """I rilievi arrivano già validati dallo schema in structured_output. Un risultato
    senza, anche se dice success, è un worker fallito."""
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
    """Lo schema controlla la forma e non il senso: un rilievo senza gravità nota, file o
    riga positiva si scarta e si conta."""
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
    """Nomi di codice citati nel rilievo (queryForObject, EmptyResultDataAccessException)."""
    testo = f"{f['finding']} {f['proposed_fix']}"
    return {w for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", testo)
            if re.search(r"[a-z][A-Z]|[A-Z][a-z]+[A-Z]", w)}


def parole(f: dict) -> set[str]:
    return {w for w in re.findall(r"\w+", f["finding"].lower()) if len(w) >= 4}


def stesso_difetto(a: dict, b: dict) -> bool:
    """Due rilievi sulla stessa riga sono un doppione solo se parlano della stessa cosa.

    Sulla stessa riga stanno spesso difetti diversi (concorrenza e autorizzazione sulla
    stessa findById), e unirli nasconderebbe un difetto e inventerebbe una discordanza.
    Nel dubbio non si unisce: un doppione costa un minuto di lettura, un'unione sbagliata
    costa un difetto perso.
    """
    if a["reviewer"] == b["reviewer"]:
        return False
    if len(identificatori(a) & identificatori(b)) >= 2:
        return True
    pa, pb = parole(a), parole(b)
    return bool(pa | pb) and len(pa & pb) / len(pa | pb) >= 0.25


def consolida(esiti: list[Esito]) -> list[dict]:
    """Unisce i doppioni: stesso file, stessa riga, reviewer diversi, stesso difetto.

    Gravità discordanti: si conservano tutte, una per reviewer, e il report lo dice.
    Per il riepilogo e per il cancello vale la più alta, così la pipeline non lascia
    passare un difetto che anche un solo reviewer ha giudicato grave.
    """
    per_riga: dict[tuple[str, int], list[dict]] = {}
    for e in esiti:
        for f in e.findings:
            per_riga.setdefault((f["file"], f["line"]), []).append(f)

    unici = []
    for (file, riga), fs in per_riga.items():
        gruppi: list[list[dict]] = []
        for f in fs:
            casa = next((g for g in gruppi if any(stesso_difetto(f, x) for x in g)), None)
            if casa is None:
                gruppi.append([f])
            else:
                casa.append(f)
        for g in gruppi:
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
    costo = sum(e.costo for e in esiti)
    token = sum(sum(e.token.values()) for e in esiti)
    if costo > TETTO_COSTO:
        return f"costo {costo:.2f} USD oltre il tetto di {TETTO_COSTO:.2f}"
    if token > TETTO_TOKEN:
        return f"token {token:,} oltre il tetto di {TETTO_TOKEN:,}"
    return None


async def suite(bersaglio: str, log: Log, otel: bool = False
                ) -> tuple[list[Esito], str | None, float]:
    """I worker insieme con asyncio.gather; un tetto superato ferma quelli ancora in corso."""
    esiti = [Esito(nome, descrizione) for nome, descrizione in REVIEWERS]
    compiti = [asyncio.create_task(esegui(e, bersaglio, log, ambiente(log.cid, e.nome, otel)))
               for e in esiti]
    interruzione = None

    def controlla_tetti(_finito: asyncio.Task) -> None:  # costo e token, a ogni worker finito
        nonlocal interruzione
        in_corso = [t for t in compiti if not t.done()]
        motivo = oltre_tetto(esiti)
        if motivo and in_corso and interruzione is None:  # a corsa finita non c'è chi fermare
            interruzione = motivo
            for t in in_corso:
                t.cancel()

    for t in compiti:
        t.add_done_callback(controlla_tetti)
    avvio = time.monotonic()
    try:
        async with asyncio.timeout(TETTO_SECONDI):  # il tempo, di continuo
            await asyncio.gather(*compiti, return_exceptions=True)
    except TimeoutError:  # gather cancellato cancella i worker e aspetta che chiudano
        interruzione = f"durata oltre il tetto di {TETTO_SECONDI}s"
    if interruzione:
        log.evento("suite", "tetto superato", motivo=interruzione)

    for e, t in zip(esiti, compiti):
        if t.cancelled():
            e.errore = f"interrotto: {interruzione}"
        elif t.exception() is not None and e.errore is None:  # caduto fuori dal try
            e.errore = f"{type(t.exception()).__name__}: {t.exception()}"
    return esiti, interruzione, time.monotonic() - avvio


def riepilogo(unici: list[dict]) -> dict[str, int]:
    conteggio = {g: 0 for g in GRAVITA}
    for u in unici:
        conteggio[u["severity"]] += 1
    return conteggio


def rendi_markdown(dati: dict) -> str:
    c, t = dati["consumo"], dati["consumo"]["token"]
    righe = [
        f"# Code Review Suite — run `{dati['correlation_id']}`",
        "",
        f"**Bersaglio**: {dati['bersaglio']}  ",
        f"**Avvio**: {dati['avvio']} · **Durata**: {c['secondi']:.1f}s · "
        f"**Token, subagent compresi**: {sum(t.values()):,} (in {t['input']:,}, "
        f"out {t['output']:,}, cache letti {t['cache_letti']:,}, cache scritti "
        f"{t['cache_scritti']:,}) · **Costo stimato dal client**: ${c['costo_usd']:.4f}",
        "",
    ]
    if dati["interruzione"]:
        righe += [f"> **Run interrotto**: {dati['interruzione']}. I reviewer ancora in corso "
                  "sono stati fermati; il loro costo non è stato riportato dall'SDK.", ""]
    if dati["avviso"]:
        righe += [f"> **Tetto superato a corsa conclusa**: {dati['avviso']}. Nessun reviewer "
                  "è stato fermato e il cancello resta valido.", ""]

    r = dati["riepilogo"]
    righe += [
        "## Riepilogo per gravità",
        "",
        "Vale la gravità più alta fra quelle date dai reviewer: è quella che usa il cancello.",
        "",
        "| CRITICAL | HIGH | MEDIUM | LOW |",
        "|:-:|:-:|:-:|:-:|",
        f"| {r['CRITICAL']} | {r['HIGH']} | {r['MEDIUM']} | {r['LOW']} |",
        "",
        f"Rilievi: **{dati['findings_totali']}** consegnati dai reviewer, "
        f"**{len(dati['findings'])}** dopo l'unione dei doppioni, "
        f"**{sum(u['discordanti'] for u in dati['findings'])}** con gravità discordante.",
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
        righe += [f"- **{e['nome']}** — {e['errore']}" for e in falliti]
        righe.append("")

    negati = [(e["nome"], n) for e in dati["reviewer"] for n in e["negati"]]
    if negati:
        righe += ["## Strumenti negati (permission_denials)", ""]
        righe += [f"- **{nome}** — `{n.get('tool_name')}` {json.dumps(n.get('tool_input'), ensure_ascii=False)[:160]}"
                  for nome, n in negati]
        righe.append("")

    righe += ["## Rilievi", ""]
    if not dati["findings"]:
        righe += ["_Nessun rilievo._", ""]
    for u in dati["findings"]:
        if u["discordanti"]:
            dettaglio = ", ".join(f"{rv}: {g}" for rv, g in sorted(u["severity_per_reviewer"].items()))
            testa = f"**[{u['severity']}]** `{u['file']}:{u['line']}` — gravità discordante ({dettaglio})"
        else:
            testa = f"**[{u['severity']}]** `{u['file']}:{u['line']}` — {', '.join(u['reviewers'])}"
        righe += [f"### {testa}", ""]
        for f in u["rilievi"]:
            righe.append(f"- _{f['reviewer']} · {f['severity']} · {f['check']}_: {f['finding']}")
            righe.append(f"  - Correzione proposta: {f['proposed_fix']}")
        righe.append("")
    return "\n".join(righe)


def main() -> int:
    global TETTO_SECONDI, TETTO_COSTO, TETTO_TOKEN
    parser = argparse.ArgumentParser(description="Code Review Suite del LipariBank")
    parser.add_argument("bersaglio", help="file, cartella o descrizione del cambiamento da rivedere")
    parser.add_argument("--fail-on", choices=GRAVITA,
                        help="esce con 4 se c'è almeno un rilievo di questa gravità o più grave, "
                             "con 5 se un reviewer non ha consegnato")
    parser.add_argument("--tetto-secondi", type=float, default=TETTO_SECONDI,
                        help=f"durata massima della suite (default {TETTO_SECONDI})")
    parser.add_argument("--tetto-costo", type=float, default=TETTO_COSTO,
                        help=f"spesa massima stimata della suite in USD (default {TETTO_COSTO})")
    parser.add_argument("--tetto-token", type=int, default=TETTO_TOKEN,
                        help=f"token massimi della suite, subagent compresi (default {TETTO_TOKEN})")
    parser.add_argument("--otel", action="store_true",
                        help="la CLI esporta tracce, metriche ed eventi OpenTelemetry via OTLP")
    args = parser.parse_args()
    TETTO_SECONDI, TETTO_COSTO, TETTO_TOKEN = args.tetto_secondi, args.tetto_costo, args.tetto_token

    cid = str(uuid.uuid4())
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
        soglia = GRAVITA.index(args.fail_on)
        if any(GRAVITA.index(u["severity"]) <= soglia for u in unici):
            return 4
        if any(e.errore for e in esiti):  # una sezione mancante non è «nessun difetto»
            return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
