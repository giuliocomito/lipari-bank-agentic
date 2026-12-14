"""finbank-mcp, il server MCP che espone agli agenti i dati del LipariBank in sola lettura.

Si avvia dalla radice del repository con `.venv/Scripts/python finbank-mcp/server.py` e comunica
su stdio, quindi non apre porte. Alla prima chiamata esegue il login con le credenziali di
FINBANK_USERNAME e FINBANK_PASSWORD, conserva il token in memoria e lo rinnova quando il backend
lo rifiuta con 401 o 403; il codice non contiene credenziali.

Ogni invocazione di uno strumento, anche respinta, produce una riga in .claude/logs/finbank-mcp.jsonl
con lo stesso id che il backend riceve in X-Correlation-Id. In questo modo si può dimostrare che
un agente ha letto un dato vero invece di dedurlo.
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
VERSIONE = "1.1.0"  # @corso mcp-versione

# @corso mcp-tetto-liste: numero massimo di movimenti restituiti, qualunque limite chieda il modello
MAX_MOVIMENTI = 20

# Soglie della Policy bonifici (art. 4) e della Policy AML (art. 1 e 2), in finbank-mcp/policy/.
IMPORTO_MASSIMO = Decimal("50000.00")
SOGLIA_AUDIT_RAFFORZATO = Decimal("5000.00")
SOGLIA_VERIFICA = Decimal("10000.00")

POLICY = {"bonifici": "Policy bonifici", "aml": "Policy AML"}

# @corso mcp-input-schema: i vincoli di Field diventano lo schema JSON dell'argomento
IdConto = Annotated[int, Field(gt=0, description="Id numerico del conto del LipariBank, es. 1")]

# @corso mcp-correlation-id: id dell'invocazione in corso, scritto dal middleware e letto dal client HTTP
INVOCAZIONE: ContextVar[str | None] = ContextVar("invocazione", default=None)


# @corso mcp-output-schema: FastMCP genera da questi tipi l'output schema pubblicato in tools/list.
# Le classi non hanno docstring, perché Pydantic la copierebbe nello schema come description.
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
    """Restituisce il titolo e le quattro annotazioni di un tool in sola lettura.

    Le annotazioni informano il client; la sola lettura effettiva dipende dal codice, che usa solo GET.
    """
    # @corso mcp-annotazioni
    return ToolAnnotations(title=titolo, readOnlyHint=True, destructiveHint=False,
                           idempotentHint=True, openWorldHint=False)


def registra(riga: dict) -> None:
    """Aggiunge una riga al registro di audit su file.

    Non scrive mai su stdout, che con il trasporto stdio è riservato ai messaggi del protocollo.
    """
    try:
        AUDIT.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
    except OSError:
        pass  # un guasto del registro non deve far fallire la chiamata


class RegistroAudit(Middleware):
    """Registra ogni tools/call, comprese quelle respinte dallo schema o dal limite di frequenza."""

    async def on_call_tool(self, context, call_next):
        """Assegna un id all'invocazione, la esegue e ne scrive l'esito nel registro."""
        invocazione = str(uuid.uuid4())
        # @corso mcp-correlation-id: l'id arriva al backend in X-Correlation-Id
        INVOCAZIONE.set(invocazione)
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
            else:
                # @corso mcp-mask-error-details: il client riceve un messaggio generico, il registro la causa
                esito, dettaglio = "errore_interno", f"{type(causa).__name__}: {causa}"
            raise
        except Exception as exc:
            esito, dettaglio = "errore_interno", f"{type(exc).__name__}: {exc}"
            raise
        finally:
            ctx = context.fastmcp_context
            # @corso mcp-audit: una riga per invocazione, con strumento, argomenti, esito e identità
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


# @corso mcp-rate-limiting: la specifica lo chiede al server; 5 richieste al secondo, con raffiche fino a 20
LIMITE = RateLimitingMiddleware(max_requests_per_second=5, burst_capacity=20)

# @corso mcp-server
mcp = FastMCP(
    "finbank-mcp",
    version=VERSIONE,  # @corso mcp-versione
    instructions=(  # @corso mcp-instructions
        "Dati veri del LipariBank, in sola lettura. Nessuno strumento di questo server "
        "muove denaro. Usa questi strumenti quando una review o una domanda dipende dallo "
        "stato reale dei conti, invece di dedurlo dal codice; cita le regole leggendo le "
        "resource finbank://policy/bonifici e finbank://policy/aml, o un solo articolo con "
        "finbank://policy/{documento}/articolo/{n}."
    ),
    # @corso mcp-mask-error-details: un'eccezione imprevista arriva al client senza il suo testo
    mask_error_details=True,
    # @corso mcp-audit: il registro è il middleware più esterno, quindi vede anche i rifiuti del limite
    middleware=[RegistroAudit(), LIMITE],
)


class Backend:
    """Client HTTP del LipariBank con il proprio token, che trasforma ogni guasto in un errore esplicito."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        """Crea il client HTTP; i test passano un trasporto finto (httpx.MockTransport)."""
        # @corso mcp-timeout: ogni richiesta al backend si interrompe dopo 5 secondi
        self.http = httpx.Client(base_url=BASE_URL, timeout=TIMEOUT_SECONDI, transport=transport)
        self._token: str | None = None

    @staticmethod
    def _intestazioni() -> dict:
        """Restituisce l'intestazione X-Correlation-Id con l'id dell'invocazione in corso."""
        invocazione = INVOCAZIONE.get()
        return {"X-Correlation-Id": invocazione} if invocazione else {}  # @corso mcp-correlation-id

    def _login(self) -> None:
        """Esegue il login con le credenziali dell'ambiente e conserva il token in memoria."""
        utente = os.environ.get("FINBANK_USERNAME")
        password = os.environ.get("FINBANK_PASSWORD")
        if not utente or not password:
            raise ToolError("Il server non ha credenziali verso il LipariBank: "
                            "imposta FINBANK_USERNAME e FINBANK_PASSWORD.")
        try:
            # @corso mcp-auth-backend
            r = self.http.post("/api/auth/login", headers=self._intestazioni(),
                               json={"username": utente, "password": password})
        except httpx.HTTPError as exc:
            raise ToolError(f"Il LipariBank non risponde su {BASE_URL} ({type(exc).__name__}): "
                            "nessun dato restituito.") from exc
        try:
            token = r.json().get("token") if r.status_code == 200 else None
        except ValueError:
            token = None  # risposta 200 con un corpo che non è JSON
        if not token:
            raise ToolError(f"Login del server verso il LipariBank rifiutato ({r.status_code}).")
        self._token = token

    def get(self, percorso: str, **params) -> httpx.Response:
        """Esegue una GET autenticata e ripete il login una sola volta se il token viene rifiutato."""
        for _ in (1, 2):
            if self._token is None:
                self._login()
            try:
                # @corso mcp-sola-lettura: oltre al login il server esegue soltanto richieste GET
                r = self.http.get(percorso, params=params or None,
                                  headers={"Authorization": f"Bearer {self._token}", **self._intestazioni()})
            except httpx.HTTPError as exc:
                # @corso mcp-errori-espliciti
                raise ToolError(f"Il LipariBank non risponde su {BASE_URL} ({type(exc).__name__}): "
                                "nessun dato restituito.") from exc
            # @corso mcp-rinnovo-token: senza entry point, Spring Security risponde 403 al token scaduto
            if r.status_code not in (401, 403):
                return r
            self._token = None  # il ciclo ripete il login una sola volta
        raise ToolError(f"Il LipariBank rifiuta il server anche dopo un nuovo login ({r.status_code}).")

    def conto(self, account_id: int) -> dict:
        """Legge un conto dal backend, con gli importi in decimale."""
        r = self.get(f"/api/accounts/{account_id}")
        if r.status_code == 404:
            # @corso mcp-errori-espliciti
            raise ToolError(f"Il conto {account_id} non esiste nel LipariBank.")
        if r.status_code != 200:
            raise ToolError(f"Il LipariBank ha risposto {r.status_code} leggendo il conto {account_id}: "
                            "nessun dato restituito.")
        return json_decimale(r)


def json_decimale(r: httpx.Response):
    """Legge il corpo JSON della risposta conservando gli importi in Decimal.

    Un float perderebbe la scala, e 900.00 diventerebbe 900.0.
    """
    return json.loads(r.text, parse_float=Decimal)


backend = Backend()


# Restituisce saldo, valuta e stato di un conto letti dal backend.
# @corso mcp-tool @corso mcp-descrizione-tool: la docstring è la descrizione che legge il modello
@mcp.tool(annotations=sola_lettura("Saldo di un conto"))
def get_account_balance(account_id: IdConto) -> Saldo:
    """Saldo reale e attuale di un conto del LipariBank, letto dal backend in sola lettura.

    Usalo quando una review o una domanda dipende da quanto c'è davvero su un conto:
    invece di dedurre il saldo leggendo il codice, verifica il dato vero. Non usarlo per
    sapere se un bonifico passerebbe: per quello c'è simulate_transfer_what_if. Restituisce
    solo saldo, valuta e stato del conto; un conto che non esiste è un errore esplicito.
    """
    c = backend.conto(account_id)
    # @corso mcp-campi-minimi: niente IBAN né cliente
    return {"account_id": c["id"], "balance": str(c["balance"]), "currency": c["currency"],
            "status": c["status"]}


# Restituisce gli ultimi movimenti di un conto, dal più recente, entro il tetto del server.
# @corso mcp-tool @corso mcp-descrizione-tool
@mcp.tool(annotations=sola_lettura("Ultimi movimenti di un conto"))
def list_recent_movements(
    account_id: IdConto,
    # @corso mcp-input-schema @corso mcp-tetto-liste: lo schema respinge un limit oltre il tetto
    limit: Annotated[int, Field(ge=1, le=MAX_MOVIMENTI,
                                description=f"Quanti movimenti, dal più recente: al massimo {MAX_MOVIMENTI}")] = 10,
) -> ElencoMovimenti:
    """Ultimi movimenti di un conto del LipariBank, dal più recente, in sola lettura.

    Usalo per verificare cosa è successo davvero a un conto: se un bonifico ha registrato
    sia l'uscita sia l'entrata, con quali importi e quando. Non usarlo per il saldo attuale,
    che dà get_account_balance. Restituisce al massimo 20 movimenti; per ciascuno solo tipo,
    importo, conto di controparte e istante, mai la causale scritta da terzi.
    """
    # @corso mcp-errori-espliciti: un conto inesistente produce un errore invece di una lista vuota
    backend.conto(account_id)
    r = backend.get("/api/movements", accountId=account_id)
    if r.status_code != 200:
        raise ToolError(f"Il LipariBank ha risposto {r.status_code} leggendo i movimenti del conto "
                        f"{account_id}: nessun dato restituito.")
    movimenti = json_decimale(r)
    return {
        "account_id": account_id,
        # @corso mcp-campi-minimi: la causale, testo libero scritto da terzi, non esce mai
        # @corso mcp-tetto-liste: il codice applica il tetto anche oltre lo schema
        "movimenti": [{"type": m["type"], "amount": str(m["amount"]),
                       "counterparty_account_id": m.get("counterpartyAccountId"),
                       "executed_at": m["executedAt"]} for m in movimenti[:min(limit, MAX_MOVIMENTI)]],
        "troncato": len(movimenti) > limit,
    }


# Simula un bonifico applicando la Policy bonifici e la Policy AML, senza eseguirlo.
# @corso mcp-tool @corso mcp-descrizione-tool
@mcp.tool(annotations=sola_lettura("Simulazione di un bonifico, senza eseguirlo"))
def simulate_transfer_what_if(
    from_account_id: IdConto,
    to_account_id: IdConto,
    # @corso mcp-input-schema: Decimal accetta numeri e stringhe e non perde la scala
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
        # @corso policy-aml-verifica: l'operazione è ammissibile ma attende la verifica (AML, art. 2)
        esito = "in_verifica"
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
        "denaro_mosso": False,  # @corso mcp-sola-lettura
    }


def testo_policy(documento: str) -> str:
    """Legge dal disco il testo Markdown di una policy."""
    return (QUI / "policy" / f"{documento}.md").read_text(encoding="utf-8")


# Restituisce il testo intero della Policy bonifici.
# @corso mcp-resource
@mcp.resource("finbank://policy/bonifici", name="policy-bonifici", mime_type="text/markdown",
              description="Policy bonifici del LipariBank: conti ammessi, valuta, copertura, importo, "
                          "tracciabilità. Da citare per articolo.")
def policy_bonifici() -> str:
    return testo_policy("bonifici")


# Restituisce il testo intero della Policy AML.
# @corso mcp-resource
@mcp.resource("finbank://policy/aml", name="policy-aml", mime_type="text/markdown",
              description="Policy antiriciclaggio del LipariBank: soglie di audit e di verifica, "
                          "frazionamento. Da citare per articolo.")
def policy_aml() -> str:
    return testo_policy("aml")


# Restituisce un solo articolo di una policy, preceduto dal nome e dall'URI del documento.
# @corso mcp-resource-template: il client completa {documento} e {n} nell'URI
@mcp.resource("finbank://policy/{documento}/articolo/{n}", name="policy-articolo",
              mime_type="text/markdown",
              description="Un solo articolo di una policy del LipariBank (documento: bonifici o aml), "
                          "per citarlo senza caricare l'intero regolamento.")
def policy_articolo(documento: str, n: int) -> str:
    # @corso mcp-resource-error: l'elenco è chiuso, così l'URI non diventa mai un percorso su disco
    if documento not in POLICY:
        raise ResourceError(f"La policy «{documento}» non esiste: i documenti sono {', '.join(POLICY)}.")
    sezione = re.search(rf"^## Art\. {n} —.*?(?=^## |\Z)", testo_policy(documento), re.M | re.S)
    if sezione is None:
        raise ResourceError(f"La {POLICY[documento]} non ha l'art. {n}.")  # @corso mcp-resource-error
    return f"{POLICY[documento]} (finbank://policy/{documento})\n\n{sezione.group(0).strip()}\n"


# Restituisce il testo che avvia la review di un file verificando i conti veri e citando la policy.
# @corso mcp-prompt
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
    mcp.run()  # @corso mcp-stdio: senza argomenti FastMCP usa il trasporto stdio
