"""finbank-mcp: il LipariBank esposto agli agenti, in sola lettura.

Avvio, dalla radice del repository (trasporto stdio: nessuna porta aperta):

    .venv/Scripts/python finbank-mcp/server.py

Il server è un client del LipariBank come un altro: fa login alla prima chiamata con le
credenziali in FINBANK_USERNAME e FINBANK_PASSWORD, tiene il token in memoria e lo rinnova
quando il backend lo rifiuta (401 o 403). Nessuna credenziale sta nel codice.

Ogni invocazione di uno strumento, anche respinta, è una riga in .claude/logs/finbank-mcp.jsonl,
con lo stesso id che il backend riceve in X-Correlation-Id: è la prova che un agente ha letto
un dato vero invece di dedurlo.
"""

import json
import os
import re
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal, TypedDict

import httpx
from fastmcp import FastMCP
from fastmcp.exceptions import ResourceError, ToolError, ValidationError
from fastmcp.server.middleware import Middleware
from fastmcp.server.middleware.rate_limiting import RateLimitError, RateLimitingMiddleware
from mcp.types import ToolAnnotations
from pydantic import Field

QUI = Path(__file__).resolve().parent
RADICE = QUI.parent
BASE_URL = os.environ.get("FINBANK_BASE_URL", "http://localhost:8080")
TIMEOUT_SECONDI = 5.0
AUDIT = RADICE / ".claude" / "logs" / "finbank-mcp.jsonl"
VERSIONE = "1.1.0"

# Il tetto lo decide il server, non chi chiama.
MAX_MOVIMENTI = 20

# Policy bonifici, art. 4; Policy AML, art. 1 e 2 (finbank-mcp/policy/).
IMPORTO_MASSIMO = Decimal("50000.00")
SOGLIA_AUDIT_RAFFORZATO = Decimal("5000.00")
SOGLIA_VERIFICA = Decimal("10000.00")

POLICY = {"bonifici": "Policy bonifici", "aml": "Policy AML"}

IdConto = Annotated[int, Field(gt=0, description="Id numerico del conto del LipariBank, es. 1")]

# L'id dell'invocazione in corso: lo scrive il middleware di audit, lo legge il client HTTP.
INVOCAZIONE: ContextVar[str | None] = ContextVar("invocazione", default=None)


# Output schema: FastMCP lo genera da questi tipi e lo pubblica in tools/list.
class Saldo(TypedDict):
    account_id: int
    balance: str
    currency: str
    status: str


class Movimento(TypedDict):
    type: str
    amount: str
    counterparty_account_id: int | None
    executed_at: str


class ElencoMovimenti(TypedDict):
    account_id: int
    movimenti: list[Movimento]
    troncato: bool


class Regola(TypedDict):
    regola: str
    dettaglio: str


Saldi = TypedDict("Saldi", {"from": str, "to": str})


class EsitoSimulazione(TypedDict):
    esito: Literal["ammesso", "rifiutato", "in_verifica"]
    motivi: list[Regola]
    aml: list[Regola]
    prima: Saldi
    dopo: Saldi
    valuta: str
    denaro_mosso: Literal[False]


def sola_lettura(titolo: str) -> ToolAnnotations:
    """Le quattro annotazioni più il titolo: sono indicazioni per il client, non garanzie."""
    return ToolAnnotations(title=titolo, readOnlyHint=True, destructiveHint=False,
                           idempotentHint=True, openWorldHint=False)


def registra(riga: dict) -> None:
    """Una riga per invocazione. Mai su stdout: con il trasporto stdio è il canale del protocollo."""
    try:
        AUDIT.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
    except OSError:
        pass  # il registro non deve mai decidere l'esito della chiamata


class RegistroAudit(Middleware):
    """Audit di ogni tools/call, comprese quelle respinte dallo schema o dal limite di frequenza."""

    async def on_call_tool(self, context, call_next):
        invocazione = str(uuid.uuid4())
        INVOCAZIONE.set(invocazione)  # correlation id: arriva al backend in X-Correlation-Id
        inizio = time.monotonic()
        esito, dettaglio = "ok", ""
        try:
            return await call_next(context)
        except ValidationError as exc:
            esito, dettaglio = "rifiutato_schema", str(exc)
            raise
        except RateLimitError as exc:
            esito, dettaglio = "rifiutato_frequenza", str(exc)
            raise
        except ToolError as exc:
            causa = exc.__cause__
            if causa is None or isinstance(causa, ToolError):
                esito, dettaglio = "errore", str(exc)
            else:  # eccezione imprevista: il client riceve il messaggio mascherato, il registro la causa
                esito, dettaglio = "errore_interno", f"{type(causa).__name__}: {causa}"
            raise
        except Exception as exc:
            esito, dettaglio = "errore_interno", f"{type(exc).__name__}: {exc}"
            raise
        finally:
            ctx = context.fastmcp_context
            registra({
                "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "invocazione": invocazione,
                "request_id": ctx.request_id if ctx and ctx.request_context else None,
                "strumento": context.message.name,
                "argomenti": context.message.arguments,
                "esito": esito,
                "ms": round((time.monotonic() - inizio) * 1000),
                "identita_backend": os.environ.get("FINBANK_USERNAME"),
                "dettaglio": dettaglio,
            })


# Rate limiting (obbligo del server nella specifica): 5 richieste al secondo, raffiche fino a 20.
LIMITE = RateLimitingMiddleware(max_requests_per_second=5, burst_capacity=20)

mcp = FastMCP(
    "finbank-mcp",
    version=VERSIONE,
    instructions=(
        "Dati veri del LipariBank, in sola lettura. Nessuno strumento di questo server "
        "muove denaro. Usa questi strumenti quando una review o una domanda dipende dallo "
        "stato reale dei conti, invece di dedurlo dal codice; cita le regole leggendo le "
        "resource finbank://policy/bonifici e finbank://policy/aml, o un solo articolo con "
        "finbank://policy/{documento}/articolo/{n}."
    ),
    mask_error_details=True,  # un'eccezione imprevista arriva al client senza il suo testo
    middleware=[RegistroAudit(), LIMITE],  # l'audit è il più esterno: vede anche i rifiuti del limite
)


class Backend:
    """Client del LipariBank con il proprio token. Ogni guasto diventa un errore esplicito."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        # transport serve ai test, che passano un backend finto (httpx.MockTransport)
        self.http = httpx.Client(base_url=BASE_URL, timeout=TIMEOUT_SECONDI, transport=transport)
        self._token: str | None = None

    @staticmethod
    def _intestazioni() -> dict:
        invocazione = INVOCAZIONE.get()
        return {"X-Correlation-Id": invocazione} if invocazione else {}

    def _login(self) -> None:
        utente = os.environ.get("FINBANK_USERNAME")
        password = os.environ.get("FINBANK_PASSWORD")
        if not utente or not password:
            raise ToolError("Il server non ha credenziali verso il LipariBank: "
                            "imposta FINBANK_USERNAME e FINBANK_PASSWORD.")
        try:
            r = self.http.post("/api/auth/login", headers=self._intestazioni(),
                               json={"username": utente, "password": password})
        except httpx.HTTPError as exc:
            raise ToolError(f"Il LipariBank non risponde su {BASE_URL} ({type(exc).__name__}): "
                            "nessun dato restituito.") from exc
        try:
            token = r.json().get("token") if r.status_code == 200 else None
        except ValueError:
            token = None  # 200 con un corpo che non è JSON
        if not token:
            raise ToolError(f"Login del server verso il LipariBank rifiutato ({r.status_code}).")
        self._token = token

    def get(self, percorso: str, **params) -> httpx.Response:
        for _ in (1, 2):
            if self._token is None:
                self._login()
            try:
                r = self.http.get(percorso, params=params or None,
                                  headers={"Authorization": f"Bearer {self._token}", **self._intestazioni()})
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


@mcp.tool(annotations=sola_lettura("Saldo di un conto"))
def get_account_balance(account_id: IdConto) -> Saldo:
    """Saldo reale e attuale di un conto del LipariBank, letto dal backend in sola lettura.

    Usalo quando una review o una domanda dipende da quanto c'è davvero su un conto:
    invece di dedurre il saldo leggendo il codice, verifica il dato vero. Non usarlo per
    sapere se un bonifico passerebbe: per quello c'è simulate_transfer_what_if. Restituisce
    solo saldo, valuta e stato del conto; un conto che non esiste è un errore esplicito.
    """
    c = backend.conto(account_id)
    return {"account_id": c["id"], "balance": str(c["balance"]), "currency": c["currency"],
            "status": c["status"]}


@mcp.tool(annotations=sola_lettura("Ultimi movimenti di un conto"))
def list_recent_movements(
    account_id: IdConto,
    limit: Annotated[int, Field(ge=1, le=MAX_MOVIMENTI,
                                description=f"Quanti movimenti, dal più recente: al massimo {MAX_MOVIMENTI}")] = 10,
) -> ElencoMovimenti:
    """Ultimi movimenti di un conto del LipariBank, dal più recente, in sola lettura.

    Usalo per verificare cosa è successo davvero a un conto: se un bonifico ha registrato
    sia l'uscita sia l'entrata, con quali importi e quando. Non usarlo per il saldo attuale,
    che dà get_account_balance. Restituisce al massimo 20 movimenti; per ciascuno solo tipo,
    importo, conto di controparte e istante, mai la causale scritta da terzi.
    """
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


@mcp.tool(annotations=sola_lettura("Simulazione di un bonifico, senza eseguirlo"))
def simulate_transfer_what_if(
    from_account_id: IdConto,
    to_account_id: IdConto,
    amount: Annotated[Decimal, Field(description="Importo in EUR con al più due decimali, es. 100.00")],
) -> EsitoSimulazione:
    """Simula un bonifico fra due conti del LipariBank SENZA muovere denaro.

    Legge i due conti in sola lettura e dice se il bonifico sarebbe ammesso, rifiutato o
    sospeso per la verifica antiriciclaggio («in_verifica», sopra 10.000 EUR) secondo la
    Policy bonifici e la Policy AML, con i saldi prima e dopo e gli articoli applicati.
    Usalo in una review che tocca i movimenti per verificare cosa succederebbe davvero ai
    conti. Non usarlo per eseguire un bonifico: non chiama mai l'endpoint che li esegue,
    e «denaro_mosso» è sempre false.
    """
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
    if importo > SOGLIA_AUDIT_RAFFORZATO:
        aml.append({"regola": "Policy AML, art. 1", "dettaglio": "da registrare nell'audit rafforzato"})
    if importo > SOGLIA_VERIFICA:
        aml.append({"regola": "Policy AML, art. 2",
                    "dettaglio": "segnalata per verifica: non si esegue finché la verifica non è chiusa"})

    if motivi:
        esito = "rifiutato"
    elif importo > SOGLIA_VERIFICA:
        esito = "in_verifica"  # Policy AML, art. 2: ammissibile, ma non eseguita subito
    else:
        esito = "ammesso"
    eseguito = esito == "ammesso"
    return {
        "esito": esito,
        "motivi": motivi,
        "aml": aml,
        "prima": {"from": str(saldo_da), "to": str(saldo_a)},
        "dopo": {"from": str(saldo_da - importo if eseguito else saldo_da),
                 "to": str(saldo_a + importo if eseguito else saldo_a)},
        "valuta": da["currency"],
        "denaro_mosso": False,
    }


def testo_policy(documento: str) -> str:
    return (QUI / "policy" / f"{documento}.md").read_text(encoding="utf-8")


@mcp.resource("finbank://policy/bonifici", name="policy-bonifici", mime_type="text/markdown",
              description="Policy bonifici del LipariBank: conti ammessi, valuta, copertura, importo, "
                          "tracciabilità. Da citare per articolo.")
def policy_bonifici() -> str:
    return testo_policy("bonifici")


@mcp.resource("finbank://policy/aml", name="policy-aml", mime_type="text/markdown",
              description="Policy antiriciclaggio del LipariBank: soglie di audit e di verifica, "
                          "frazionamento. Da citare per articolo.")
def policy_aml() -> str:
    return testo_policy("aml")


# Resource template: il client completa {documento} e {n} nell'URI.
@mcp.resource("finbank://policy/{documento}/articolo/{n}", name="policy-articolo",
              mime_type="text/markdown",
              description="Un solo articolo di una policy del LipariBank (documento: bonifici o aml), "
                          "per citarlo senza caricare l'intero regolamento.")
def policy_articolo(documento: str, n: int) -> str:
    if documento not in POLICY:  # lista chiusa: l'URI non diventa mai un percorso su disco
        raise ResourceError(f"La policy «{documento}» non esiste: i documenti sono {', '.join(POLICY)}.")
    sezione = re.search(rf"^## Art\. {n} —.*?(?=^## |\Z)", testo_policy(documento), re.M | re.S)
    if sezione is None:
        raise ResourceError(f"La {POLICY[documento]} non ha l'art. {n}.")
    return f"{POLICY[documento]} (finbank://policy/{documento})\n\n{sezione.group(0).strip()}\n"


@mcp.prompt(name="review_movimenti_con_dati_reali",
            description="Review di un file dei movimenti che verifica sui conti veri e cita la policy.")
def review_movimenti_con_dati_reali(file: str) -> str:
    """Il modo d'uso del server, confezionato come comando con la barra.

    Args:
        file: Percorso del file da rivedere, dalla radice del repository
    """
    return (
        f"Fai la review di {file} con movement-flow-reviewer. Dove il giudizio dipende dallo "
        "stato dei conti, non dedurlo dal codice: leggi i saldi con get_account_balance, i "
        "movimenti con list_recent_movements, e prova l'operazione con "
        "simulate_transfer_what_if. Cita le regole per articolo leggendo le resource "
        "finbank://policy/bonifici e finbank://policy/aml, non a memoria."
    )


if __name__ == "__main__":
    mcp.run()
