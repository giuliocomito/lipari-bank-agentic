"""Code Review Suite del LipariBank: i quattro reviewer in parallelo, un report solo.

Uso, dalla radice del repository:

    .venv/Scripts/python code_review_suite.py <cosa rivedere> [--fail-on HIGH]

    <cosa rivedere> è un file, una cartella o una frase come
    "il commit HEAD (git show HEAD)": arriva così com'è ai reviewer.

Scrive in reviews/suite/ un report Markdown per chi legge e un JSON per la pipeline,
e una riga per worker in .claude/logs/suite-audit.jsonl.

Codici di uscita: 0 run completo, 3 run interrotto da un tetto, 4 il cancello
--fail-on ha trovato rilievi di quella gravità o più gravi, 2 uso sbagliato.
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

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage,
                              TextBlock, query)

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

# Tetti della suite: li fa rispettare questo script, perché i worker non si vedono fra loro.
TETTO_SECONDI = 600
TETTO_COSTO = 5.00  # USD
TETTO_TOKEN = 1_500_000

# Tetti del singolo worker: li fa rispettare l'SDK mentre il worker gira.
MAX_TURNI_WORKER = 15


def tetto_costo_worker() -> float:
    """La quota del tetto della suite: così la somma dei worker non può superarlo, anche
    se finiscono tutti nello stesso istante e il controllo sul totale arriva tardi."""
    return TETTO_COSTO / len(REVIEWERS)

GRAVITA = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]

# Il reviewer delega al subagent: senza lo strumento di delega fra quelli approvati,
# la query resta appesa ad aspettare un permesso che nessuno può dare.
STRUMENTI_APPROVATI = [
    "Agent", "Task", "Read", "Grep", "Glob",
    "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)",
    "Bash(git status:*)", "Bash(git blame:*)",
]
STRUMENTI_VIETATI = ["Edit", "Write", "MultiEdit", "NotebookEdit"]


@dataclass
class Esito:
    nome: str
    descrizione: str
    findings: list[dict] = field(default_factory=list)
    scartati: int = 0
    token_in: int = 0
    token_out: int = 0
    token_cache_letti: int = 0
    token_cache_scritti: int = 0
    costo: float = 0.0
    turni: int = 0
    secondi: float = 0.0
    avvio: str = ""
    fine: str = ""
    esito_sdk: str = ""
    errore: str | None = None

    @property
    def token(self) -> int:
        return self.token_in + self.token_out + self.token_cache_scritti + self.token_cache_letti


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
        "Riporta la sua risposta così com'è, senza aggiungere né togliere niente: "
        "la riga di riepilogo e il blocco ```json con l'array dei rilievi. "
        "Se nel suo perimetro non c'è niente, l'array è []."
    )


async def esegui(esito: Esito, bersaglio: str, log: Log) -> None:
    """Un worker: lancia un reviewer e riempie il suo Esito. Non solleva mai, salvo cancellazione."""
    esito.avvio = log.evento(esito.nome, "avvio")
    t0 = time.monotonic()
    testo: list[str] = []
    try:
        async for msg in query(
            prompt=richiesta(esito.nome, bersaglio),
            options=ClaudeAgentOptions(
                cwd=str(RADICE),
                setting_sources=["project"],  # senza, la .claude/ non viene letta
                allowed_tools=STRUMENTI_APPROVATI,
                disallowed_tools=STRUMENTI_VIETATI,
                max_turns=MAX_TURNI_WORKER,
                max_budget_usd=tetto_costo_worker(),
            ),
        ):
            if isinstance(msg, AssistantMessage) and msg.parent_tool_use_id is None:
                testo += [b.text for b in msg.content if isinstance(b, TextBlock)]
            elif isinstance(msg, ResultMessage):
                leggi_consuntivo(esito, msg)
                if msg.result:
                    testo.append(msg.result)
    except asyncio.CancelledError:
        esito.secondi = time.monotonic() - t0
        esito.fine = log.evento(esito.nome, "interrotto")
        raise
    except Exception as exc:  # un worker che cade diventa una sezione fallita
        esito.errore = f"{type(exc).__name__}: {exc}"

    esito.secondi = time.monotonic() - t0
    if esito.errore is None:
        interpreta(esito, "\n".join(testo))
    esito.fine = log.evento(
        esito.nome, "fine" if esito.errore is None else "fallito",
        findings=len(esito.findings), turni=esito.turni, token=esito.token,
        costo_usd=round(esito.costo, 4), secondi=round(esito.secondi, 1),
    )


def leggi_consuntivo(esito: Esito, msg: ResultMessage) -> None:
    """Token, costo e turni non si stimano: li riporta il ResultMessage."""
    u = msg.usage or {}
    esito.token_in = int(u.get("input_tokens", 0) or 0)
    esito.token_out = int(u.get("output_tokens", 0) or 0)
    esito.token_cache_letti = int(u.get("cache_read_input_tokens", 0) or 0)
    esito.token_cache_scritti = int(u.get("cache_creation_input_tokens", 0) or 0)
    esito.costo = float(msg.total_cost_usd or 0.0)
    esito.turni = int(msg.num_turns or 0)
    esito.esito_sdk = msg.subtype or ""


def interpreta(esito: Esito, testo: str) -> None:
    """Estrae i rilievi; se l'uscita non è interpretabile, il worker è fallito e lo dice."""
    grezzi = primo_array_json(testo)
    if grezzi is None:
        motivo = "uscita non interpretabile: nessun array JSON di rilievi"
        if esito.esito_sdk and esito.esito_sdk != "success":
            motivo += f" (l'SDK ha chiuso con {esito.esito_sdk})"
        esito.errore = f"{motivo}. Inizio della risposta: {testo.strip()[:160]!r}"
        return
    for r in grezzi:
        f = normalizza(r, esito.nome)
        if f is None:
            esito.scartati += 1
        else:
            esito.findings.append(f)


def primo_array_json(testo: str) -> list | None:
    """Il primo array JSON ben formato: prima dentro un blocco ```json, poi ovunque."""
    candidati = re.findall(r"```(?:json)?\s*(\[.*?\])\s*```", testo, flags=re.S)
    for c in candidati:
        try:
            valore = json.loads(c)
            if isinstance(valore, list):
                return valore
        except json.JSONDecodeError:
            pass
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\[", testo):
        try:
            valore, _ = decoder.raw_decode(testo, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(valore, list) and all(isinstance(x, dict) for x in valore):
            return valore
    return None


def normalizza(r: object, reviewer: str) -> dict | None:
    """Un rilievo valido ha gravità nota, file e riga. Gli altri si scartano e si contano."""
    if not isinstance(r, dict):
        return None
    gravita = str(r.get("severity", "")).upper()
    file = str(r.get("file", "")).replace("\\", "/").removeprefix("./").strip()
    try:
        riga = int(r.get("line"))
    except (TypeError, ValueError):
        return None
    if gravita not in GRAVITA or not file:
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

    gruppi: list[tuple[str, int, list[dict]]] = []
    for (file, riga), fs in per_riga.items():
        insiemi: list[list[dict]] = []
        for f in fs:
            casa = next((g for g in insiemi if any(stesso_difetto(f, x) for x in g)), None)
            if casa is None:
                insiemi.append([f])
            else:
                casa.append(f)
        gruppi += [(file, riga, g) for g in insiemi]

    unici = []
    for file, riga, fs in gruppi:
        per_reviewer: dict[str, str] = {}
        for f in fs:
            prima = per_reviewer.get(f["reviewer"])
            if prima is None or GRAVITA.index(f["severity"]) < GRAVITA.index(prima):
                per_reviewer[f["reviewer"]] = f["severity"]
        gravita = min(per_reviewer.values(), key=GRAVITA.index)
        unici.append({
            "file": file,
            "line": riga,
            "severity": gravita,
            "severity_per_reviewer": per_reviewer,
            "discordanti": len(set(per_reviewer.values())) > 1,
            "reviewers": sorted(per_reviewer),
            "rilievi": [{k: f[k] for k in ("reviewer", "severity", "check", "finding", "proposed_fix")}
                        for f in fs],
        })
    unici.sort(key=lambda u: (GRAVITA.index(u["severity"]), u["file"], u["line"]))
    return unici


async def suite(bersaglio: str, log: Log) -> tuple[list[Esito], str | None, float]:
    """Lancia i worker insieme e li ferma tutti appena un tetto della suite è superato."""
    esiti = {nome: Esito(nome, descrizione) for nome, descrizione in REVIEWERS}
    compiti = {asyncio.create_task(esegui(esiti[nome], bersaglio, log)): nome
               for nome, _ in REVIEWERS}
    avvio = time.monotonic()
    in_corso = set(compiti)
    interruzione = None

    while in_corso:
        restante = TETTO_SECONDI - (time.monotonic() - avvio)
        if restante <= 0:
            interruzione = f"durata oltre il tetto di {TETTO_SECONDI}s"
            break
        _, in_corso = await asyncio.wait(in_corso, timeout=restante,
                                         return_when=asyncio.FIRST_COMPLETED)
        costo = sum(e.costo for e in esiti.values())
        token = sum(e.token for e in esiti.values())
        if costo > TETTO_COSTO:
            interruzione = f"costo {costo:.2f} USD oltre il tetto di {TETTO_COSTO:.2f}"
            break
        if token > TETTO_TOKEN:
            interruzione = f"token {token:,} oltre il tetto di {TETTO_TOKEN:,}"
            break

    if interruzione:
        log.evento("suite", "tetto superato", motivo=interruzione)
        for t in in_corso:
            t.cancel()
        await asyncio.gather(*in_corso, return_exceptions=True)
        for t in in_corso:
            esiti[compiti[t]].errore = f"interrotto: {interruzione}"

    return list(esiti.values()), interruzione, time.monotonic() - avvio


def riepilogo(unici: list[dict]) -> dict[str, int]:
    conteggio = {g: 0 for g in GRAVITA}
    for u in unici:
        conteggio[u["severity"]] += 1
    return conteggio


def rendi_markdown(dati: dict) -> str:
    c = dati["consumo"]
    righe = [
        f"# Code Review Suite — run `{dati['correlation_id']}`",
        "",
        f"**Bersaglio**: {dati['bersaglio']}  ",
        f"**Avvio**: {dati['avvio']} · **Durata**: {c['secondi']:.1f}s · "
        f"**Token**: {c['token']:,} (in {c['token_in']:,}, out {c['token_out']:,}, "
        f"cache letti {c['token_cache_letti']:,}, cache scritti {c['token_cache_scritti']:,}) · "
        f"**Costo**: ${c['costo_usd']:.4f}",
        "",
    ]
    if dati["interruzione"]:
        righe += [f"> **Run interrotto**: {dati['interruzione']}. I reviewer ancora in corso "
                  "sono stati fermati; il loro costo non è stato riportato dall'SDK.", ""]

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
        "| reviewer | stato | rilievi | turni | token | costo | durata | avvio | fine |",
        "|---|---|:-:|:-:|--:|--:|--:|---|---|",
    ]
    for e in dati["reviewer"]:
        stato = "✓" if not e["errore"] else "✗ fallito"
        righe.append(
            f"| {e['nome']} | {stato} | {len(e['findings'])} | {e['turni']} | "
            f"{e['token_in'] + e['token_out'] + e['token_cache_letti'] + e['token_cache_scritti']:,} | "
            f"${e['costo']:.4f} | {e['secondi']:.1f}s | {e['avvio'][11:]} | {e['fine'][11:]} |"
        )
    righe.append("")

    falliti = [e for e in dati["reviewer"] if e["errore"]]
    if falliti:
        righe += ["## Sezioni fallite", ""]
        for e in falliti:
            righe.append(f"- **{e['nome']}** — {e['errore']}")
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
        righe.append(f"### {testa}")
        righe.append("")
        for f in u["rilievi"]:
            righe.append(f"- _{f['reviewer']} · {f['severity']} · {f['check']}_: {f['finding']}")
            righe.append(f"  - Correzione proposta: {f['proposed_fix']}")
        righe.append("")
    return "\n".join(righe)


def main() -> int:
    global TETTO_SECONDI, TETTO_COSTO
    parser = argparse.ArgumentParser(description="Code Review Suite del LipariBank")
    parser.add_argument("bersaglio", help="file, cartella o descrizione del cambiamento da rivedere")
    parser.add_argument("--fail-on", choices=GRAVITA,
                        help="esce con 4 se c'è almeno un rilievo di questa gravità o più grave")
    parser.add_argument("--tetto-secondi", type=float, default=TETTO_SECONDI,
                        help=f"durata massima della suite (default {TETTO_SECONDI})")
    parser.add_argument("--tetto-costo", type=float, default=TETTO_COSTO,
                        help=f"spesa massima della suite in USD (default {TETTO_COSTO})")
    args = parser.parse_args()
    TETTO_SECONDI, TETTO_COSTO = args.tetto_secondi, args.tetto_costo

    cid = str(uuid.uuid4())
    log = Log(cid)
    avvio = adesso()
    log.evento("suite", "avvio", bersaglio=args.bersaglio, worker=len(REVIEWERS))

    esiti, interruzione, secondi = asyncio.run(suite(args.bersaglio, log))
    unici = consolida(esiti)

    consumo = {
        "secondi": secondi,
        "token_in": sum(e.token_in for e in esiti),
        "token_out": sum(e.token_out for e in esiti),
        "token_cache_letti": sum(e.token_cache_letti for e in esiti),
        "token_cache_scritti": sum(e.token_cache_scritti for e in esiti),
        "token": sum(e.token for e in esiti),
        "costo_usd": sum(e.costo for e in esiti),
    }
    dati = {
        "correlation_id": cid,
        "bersaglio": args.bersaglio,
        "avvio": avvio,
        "interruzione": interruzione,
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
               token=consumo["token"], findings=dati["findings_totali"], unici=len(unici))
    print(f"\nReport: {base.with_suffix('.md').relative_to(RADICE)}")

    if interruzione:
        return 3
    if args.fail_on:
        soglia = GRAVITA.index(args.fail_on)
        if any(GRAVITA.index(u["severity"]) <= soglia for u in unici):
            return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
