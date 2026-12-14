"""finbank-mcp: il LipariBank esposto agli agenti, in sola lettura.

Avvio, dalla radice del repository (trasporto stdio: nessuna porta aperta):

    .venv/Scripts/python finbank-mcp/server.py

Il server è un client del LipariBank come un altro: fa login all'avvio della prima
chiamata con le credenziali in FINBANK_USERNAME e FINBANK_PASSWORD, tiene il token in
memoria e lo rinnova quando il backend lo rifiuta (401 o 403). Nessuna credenziale sta nel codice.

Ogni invocazione è una riga in .claude/logs/finbank-mcp.jsonl: è la prova che un agente
ha letto un dato vero invece di dedurlo.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import httpx
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

QUI = Path(__file__).resolve().parent
RADICE = QUI.parent
BASE_URL = os.environ.get("FINBANK_BASE_URL", "http://localhost:8080")
TIMEOUT_SECONDI = 5.0
AUDIT = RADICE / ".claude" / "logs" / "finbank-mcp.jsonl"

# Il tetto lo decide il server, non chi chiama.
MAX_MOVIMENTI = 20

# Policy bonifici, art. 4; Policy AML, art. 1 e 2 (finbank-mcp/policy/).
IMPORTO_MASSIMO = Decimal("50000.00")
SOGLIA_AUDIT_RAFFORZATO = Decimal("5000.00")
SOGLIA_VERIFICA = Decimal("10000.00")

IdConto = Annotated[int, Field(gt=0, description="Id numerico del conto del LipariBank, es. 1")]

mcp = FastMCP(
    "finbank-mcp",
    instructions=(
        "Dati veri del LipariBank, in sola lettura. Nessuno strumento di questo server "
        "muove denaro. Usa questi strumenti quando una review o una domanda dipende dallo "
        "stato reale dei conti, invece di dedurlo dal codice; cita le regole leggendo le "
        "resource finbank://policy/bonifici e finbank://policy/aml."
    ),
)


def registra(strumento: str, argomenti: dict, esito: str, inizio: float, dettaglio: str = "") -> None:
    """Una riga per invocazione. Mai su stdout: con il trasporto stdio è il canale del protocollo."""
    try:
        AUDIT.parent.mkdir(parents=True, exist_ok=True)
        riga = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "invocazione": str(uuid.uuid4()),
            "strumento": strumento,
            "argomenti": argomenti,
            "esito": esito,
            "ms": round((time.monotonic() - inizio) * 1000),
            "identita_backend": os.environ.get("FINBANK_USERNAME"),
            "dettaglio": dettaglio,
        }
        with AUDIT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
    except OSError:
        pass  # il registro non deve mai decidere l'esito della chiamata


class Backend:
    """Client del LipariBank con il proprio token. Ogni guasto diventa un errore esplicito."""

    def __init__(self) -> None:
        self._token: str | None = None

    def _login(self) -> None:
        utente = os.environ.get("FINBANK_USERNAME")
        password = os.environ.get("FINBANK_PASSWORD")
        if not utente or not password:
            raise ToolError("Il server non ha credenziali verso il LipariBank: "
                            "imposta FINBANK_USERNAME e FINBANK_PASSWORD.")
        try:
            r = httpx.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT_SECONDI,
                           json={"username": utente, "password": password})
        except httpx.HTTPError as exc:
            raise ToolError(f"Il LipariBank non risponde su {BASE_URL} ({type(exc).__name__}): "
                            "nessun dato restituito.") from exc
        if r.status_code != 200 or "token" not in r.json():
            raise ToolError(f"Login del server verso il LipariBank rifiutato ({r.status_code}).")
        self._token = r.json()["token"]

    def get(self, percorso: str, **params) -> httpx.Response:
        for _ in (1, 2):
            if self._token is None:
                self._login()
            try:
                r = httpx.get(f"{BASE_URL}{percorso}", params=params or None, timeout=TIMEOUT_SECONDI,
                              headers={"Authorization": f"Bearer {self._token}"})
            except httpx.HTTPError as exc:
                raise ToolError(f"Il LipariBank non risponde su {BASE_URL} ({type(exc).__name__}): "
                                "nessun dato restituito.") from exc
            # Spring Security senza entry point risponde 403, non 401, a un token scaduto (dura un'ora)
            if r.status_code not in (401, 403):
                return r
            self._token = None  # un nuovo login, una volta sola
        raise ToolError(f"Il LipariBank rifiuta il server anche dopo un nuovo login ({r.status_code}).")

    def conto(self, account_id: int) -> dict:
        r = self.get(f"/api/accounts/{account_id}")
        if r.status_code == 404:
            raise ToolError(f"Il conto {account_id} non esiste nel LipariBank.")
        if r.status_code != 200:
            raise ToolError(f"Il LipariBank ha risposto {r.status_code} leggendo il conto {account_id}: "
                            "nessun dato restituito.")
        return json_decimale(r)


def json_decimale(r: httpx.Response):
    """Gli importi restano decimali: un float perderebbe la scala (900.00 diventerebbe 900.0)."""
    return json.loads(r.text, parse_float=Decimal)


backend = Backend()


def eseguito(strumento: str, argomenti: dict):
    """Esegue il corpo di uno strumento e registra l'esito, anche quando è un errore."""
    def decoratore(corpo):
        inizio = time.monotonic()
        try:
            risultato = corpo()
        except ToolError as exc:
            registra(strumento, argomenti, "errore", inizio, str(exc))
            raise
        registra(strumento, argomenti, "ok", inizio)
        return risultato
    return decoratore


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
def get_account_balance(account_id: IdConto) -> dict:
    """Saldo reale e attuale di un conto del LipariBank, letto dal backend in sola lettura.

    Usalo quando una review o una domanda dipende da quanto c'è davvero su un conto:
    invece di dedurre il saldo leggendo il codice, verifica il dato vero. Restituisce
    solo saldo, valuta e stato del conto; un conto che non esiste è un errore esplicito.
    """
    @eseguito("get_account_balance", {"account_id": account_id})
    def corpo():
        c = backend.conto(account_id)
        return {"account_id": c["id"], "balance": str(c["balance"]), "currency": c["currency"],
                "status": c["status"]}
    return corpo


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
def list_recent_movements(
    account_id: IdConto,
    limit: Annotated[int, Field(ge=1, le=MAX_MOVIMENTI,
                                description=f"Quanti movimenti, dal più recente: al massimo {MAX_MOVIMENTI}")] = 10,
) -> dict:
    """Ultimi movimenti di un conto del LipariBank, dal più recente, in sola lettura.

    Usalo per verificare cosa è successo davvero a un conto: se un bonifico ha registrato
    sia l'uscita sia l'entrata, con quali importi e quando. Restituisce al massimo
    20 movimenti; per ciascuno solo tipo, importo, conto di controparte e istante.
    """
    @eseguito("list_recent_movements", {"account_id": account_id, "limit": limit})
    def corpo():
        backend.conto(account_id)  # un conto inesistente è un errore, non una lista vuota
        r = backend.get("/api/movements", accountId=account_id)
        if r.status_code != 200:
            raise ToolError(f"Il LipariBank ha risposto {r.status_code} leggendo i movimenti del conto "
                            f"{account_id}: nessun dato restituito.")
        movimenti = json_decimale(r)
        return {
            "account_id": account_id,
            "movimenti": [{"type": m["type"], "amount": str(m["amount"]),
                           "counterparty_account_id": m.get("counterpartyAccountId"),
                           "executed_at": m["executedAt"]} for m in movimenti[:min(limit, MAX_MOVIMENTI)]],
            "troncato": len(movimenti) > limit,
        }
    return corpo


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
def simulate_transfer_what_if(
    from_account_id: IdConto,
    to_account_id: IdConto,
    amount: Annotated[Decimal, Field(description="Importo in EUR con al più due decimali, es. 100.00")],
) -> dict:
    """Simula un bonifico fra due conti del LipariBank SENZA muovere denaro.

    Legge i due conti in sola lettura e dice se il bonifico sarebbe ammesso secondo la
    Policy bonifici e la Policy AML, con i saldi prima e dopo e gli articoli applicati.
    Usalo in una review che tocca i movimenti per verificare cosa succederebbe davvero ai
    conti. Non chiama mai l'endpoint che esegue i bonifici: «denaro_mosso» è sempre false.
    """
    argomenti = {"from_account_id": from_account_id, "to_account_id": to_account_id, "amount": str(amount)}

    @eseguito("simulate_transfer_what_if", argomenti)
    def corpo():
        importo = amount
        da = backend.conto(from_account_id)
        a = backend.conto(to_account_id)
        saldo_da, saldo_a = da["balance"], a["balance"]

        motivi = []
        if from_account_id == to_account_id:
            motivi.append({"regola": "Policy bonifici, art. 5", "dettaglio": "i due conti coincidono"})
        if importo <= 0 or importo.as_tuple().exponent < -2 or importo > IMPORTO_MASSIMO:
            motivi.append({"regola": "Policy bonifici, art. 4",
                           "dettaglio": f"l'importo {importo} non è maggiore di zero con al più due "
                                        f"decimali entro {IMPORTO_MASSIMO} EUR"})
        for conto in (da, a):
            if conto["status"] != "ACTIVE":
                motivi.append({"regola": "Policy bonifici, art. 1",
                               "dettaglio": f"il conto {conto['id']} è {conto['status']}"})
        if da["currency"] != a["currency"]:
            motivi.append({"regola": "Policy bonifici, art. 2",
                           "dettaglio": f"valute diverse: {da['currency']} e {a['currency']}"})
        if importo > saldo_da:
            motivi.append({"regola": "Policy bonifici, art. 3",
                           "dettaglio": f"saldo {saldo_da} insufficiente per {importo}"})

        aml = []
        if importo > SOGLIA_VERIFICA:
            aml.append({"regola": "Policy AML, art. 2",
                        "dettaglio": "da segnalare per verifica prima dell'esecuzione"})
        elif importo > SOGLIA_AUDIT_RAFFORZATO:
            aml.append({"regola": "Policy AML, art. 1", "dettaglio": "da registrare nell'audit rafforzato"})

        ammesso = not motivi
        return {
            "esito": "ammesso" if ammesso else "rifiutato",
            "motivi": motivi,
            "aml": aml,
            "prima": {"from": str(saldo_da), "to": str(saldo_a)},
            "dopo": {"from": str(saldo_da - importo if ammesso else saldo_da),
                     "to": str(saldo_a + importo if ammesso else saldo_a)},
            "valuta": da["currency"],
            "denaro_mosso": False,
        }
    return corpo


@mcp.resource("finbank://policy/bonifici", name="policy-bonifici", mime_type="text/markdown",
              description="Policy bonifici del LipariBank: conti ammessi, valuta, copertura, importo, "
                          "tracciabilità. Da citare per articolo.")
def policy_bonifici() -> str:
    return (QUI / "policy" / "bonifici.md").read_text(encoding="utf-8")


@mcp.resource("finbank://policy/aml", name="policy-aml", mime_type="text/markdown",
              description="Policy antiriciclaggio del LipariBank: soglie di audit e di verifica, "
                          "frazionamento. Da citare per articolo.")
def policy_aml() -> str:
    return (QUI / "policy" / "aml.md").read_text(encoding="utf-8")


@mcp.prompt(name="review_movimenti_con_dati_reali",
            description="Review di un file dei movimenti che verifica sui conti veri e cita la policy.")
def review_movimenti_con_dati_reali(file: str) -> str:
    return (
        f"Fai la review di {file} con movement-flow-reviewer. Dove il giudizio dipende dallo "
        "stato dei conti, non dedurlo dal codice: leggi i saldi con get_account_balance, i "
        "movimenti con list_recent_movements, e prova l'operazione con "
        "simulate_transfer_what_if. Cita le regole per articolo leggendo le resource "
        "finbank://policy/bonifici e finbank://policy/aml, non a memoria."
    )


if __name__ == "__main__":
    mcp.run()
