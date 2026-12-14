# Giorno 3: il server MCP finbank-mcp

## Che cosa chiede il Project Work

Il Project Work del Giorno 3 chiede di scrivere `finbank-mcp/server.py`, un server MCP (Model Context Protocol, il protocollo che collega un'applicazione di intelligenza artificiale a strumenti e dati esterni) con tre tool, due resource e un prompt sopra il backend LipariBank. Il server va verificato con MCP Inspector, dichiarato in `.mcp.json` alla radice del repository e provato con il reviewer dei movimenti del Giorno 1, che deve usarne i tool di propria iniziativa. La pagina fissa inoltre alcune regole: nessun tool muove denaro, il tetto sulle liste lo stabilisce il server, un guasto produce un errore esplicito, le risposte contengono i campi minimi e il server si autentica verso il backend con un'identità dichiarata. Il README deve contenere la sezione «MCP Server — FASE 3» e la tassonomia degli otto asset del bootcamp.

## Come trovare le funzionalità

Ogni punto del codice che realizza una funzionalità del corso porta un commento `@corso <etichetta>`. Dalla radice del repository `python scripts/indice_corso.py` stampa l'indice completo con file e righe, `python scripts/indice_corso.py mcp` lo restringe alle voci che contengono la parola indicata e `python scripts/indice_corso.py --verifica` segnala le etichette sconosciute o senza posizione. In VS Code apro la ricerca nei file con Ctrl+Maiusc+F e cerco, per esempio, `@corso mcp-audit`.

## Le funzionalità del corso

Quando la colonna File indica soltanto un nome, il file si trova in `finbank-mcp/`.

| Funzionalità | Etichetta | File | Come |
|---|---|---|---|
| Server FastMCP | `mcp-server` | `server.py` | Creo il server con nome, versione, istruzioni, mascheramento degli errori e due middleware. |
| `instructions` del server | `mcp-instructions` | `server.py` | Il testo dichiara la sola lettura e indica le resource da cui citare le regole. |
| Versione del server | `mcp-versione` | `server.py` | Dichiaro la 1.1.0, mentre prima `serverInfo.version` riportava la versione di FastMCP. |
| Trasporto stdio | `mcp-stdio` | `server.py` | `mcp.run()` usa stdio, quindi il server non apre porte e il registro non scrive su stdout. |
| Tool MCP | `mcp-tool` | `server.py` | `get_account_balance`, `list_recent_movements` e `simulate_transfer_what_if`. |
| Annotazioni dei tool | `mcp-annotazioni` | `server.py` | `sola_lettura` imposta titolo e quattro annotazioni, con `openWorldHint=False` perché il backend è un sistema chiuso. |
| Schema degli input | `mcp-input-schema` | `server.py` | `Annotated` e `Field` diventano vincoli dello schema, e `Decimal` accetta numeri e stringhe. |
| Output schema tipizzato | `mcp-output-schema` | `server.py` | Dai `TypedDict` FastMCP genera lo schema; `esito` è un `enum` di tre valori. |
| Descrizione del tool | `mcp-descrizione-tool` | `server.py` | Ogni docstring dice quando usare il tool, quando non usarlo e quale usare al suo posto. |
| Tetto sulle liste | `mcp-tetto-liste` | `server.py` | Lo schema accetta `limit` da 1 a 20 e il codice applica comunque il tetto, segnalando `troncato`. |
| Errori espliciti | `mcp-errori-espliciti` | `server.py` | Un conto inesistente o un backend spento producono un `ToolError` invece di un risultato vuoto. |
| `mask_error_details` | `mcp-mask-error-details` | `server.py` | Un'eccezione imprevista arriva al client con un messaggio generico, e il registro ne conserva la causa. |
| Campi minimi | `mcp-campi-minimi` | `server.py` | Il saldo omette IBAN e cliente, i movimenti omettono la causale. |
| Resource | `mcp-resource` | `server.py`, `policy/` | `finbank://policy/bonifici` e `finbank://policy/aml`, in `text/markdown`. |
| Resource template | `mcp-resource-template` | `server.py` | `finbank://policy/{documento}/articolo/{n}` restituisce un solo articolo. |
| `ResourceError` | `mcp-resource-error` | `server.py` | Un documento fuori elenco o un articolo inesistente producono un errore leggibile. |
| Prompt | `mcp-prompt` | `server.py` | `review_movimenti_con_dati_reali(file)` avvia una review che verifica i conti veri e cita la policy. |
| Nessun tool che muove denaro | `mcp-sola-lettura` | `server.py` | Oltre al login il server esegue solo `GET`, e `denaro_mosso` è sempre falso. |
| Autenticazione verso il backend | `mcp-auth-backend` | `server.py` | Il login usa le credenziali dell'ambiente e tiene il token in memoria. |
| Rinnovo del token scaduto | `mcp-rinnovo-token` | `server.py` | Al primo 401 o 403 il server ripete il login una sola volta. |
| Audit di ogni invocazione | `mcp-audit` | `server.py` | Il middleware `RegistroAudit` scrive una riga per ogni `tools/call`, anche respinta. |
| Rate limiting | `mcp-rate-limiting` | `server.py` | 5 richieste al secondo, con raffiche fino a 20. |
| Correlation id fino al backend | `mcp-correlation-id` | `server.py` | L'id dell'invocazione passa per una `ContextVar` e arriva al backend in `X-Correlation-Id`. |
| Timeout verso il backend | `mcp-timeout` | `server.py` | Ogni richiesta HTTP si interrompe dopo 5 secondi; il tool non ha un timeout proprio. |
| Policy AML, verifica sopra 10.000 EUR | `policy-aml-verifica` | `server.py` | L'esito diventa `in_verifica` e i saldi finali restano quelli di partenza. |
| `.mcp.json` alla radice | `mcp-json` | `.mcp.json`, `prova_review.py` | Il file dichiara il server con scope project e le credenziali come `${VAR}`. |
| Il reviewer usa i tool MCP | `reviewer-usa-mcp` | `.claude/agents/movement-flow-reviewer.md`, `prova_review.py` | Il reviewer ha i tool nell'allowlist, e la prova chiede la review senza nominarli. |
| Test con il client in-memory | `mcp-test-in-memory` | `tests/test_server.py` | `Client(mcp)` e `httpx.MockTransport` eseguono venti test senza backend. |
| Impronta di `tools/list` | `mcp-impronta` | `tests/test_server.py`, `tests/impronta_tools_list.json` | Il test confronta `tools/list` con l'impronta salvata. |
| Capability ed epoche | nessuna | FastMCP 4.1.4 | Con il client predefinito il server negozia `2026-07-28`, con `mode="legacy"` la `2025-11-25`. |
| Sampling | nessuna | nessuno | Escluso perché deprecato, rimosso da FastMCP 4 e inadatto a un calcolo di policy, che deve essere deterministico. |
| Roots | nessuna | nessuno | Escluse perché il server ricava cartella e backend da `__file__` e da `FINBANK_BASE_URL`. |
| Elicitation e MRTR | nessuna | nessuno | Esclusa perché un server in sola lettura non ha decisioni da far confermare. |
| Logging verso il client | nessuna | nessuno | Escluso perché deprecato; il server scrive su file e FastMCP su stderr. |
| Streamable HTTP | nessuna | nessuno | Escluso perché il server è locale e stdio non apre porte. |
| OAuth 2.1 | nessuna | nessuno | Escluso perché su stdio la specifica chiede le credenziali dall'ambiente. |
| Vincoli incrociati con Pydantic | nessuna | nessuno | Due conti uguali sono un rifiuto motivato dall'art. 5 della Policy bonifici, che un errore di validazione non spiegherebbe. |
| Confused deputy | nessuna | `README.md` | Dichiarato senza mitigazione, perché l'utenza del server legge qualunque conto (il rilievo IDOR del Giorno 2) e la correzione spetta al backend. |

## Che cosa ho corretto e che cosa ho aggiunto

### Il rinnovo del token sul 403

Il server ottiene un JWT (JSON Web Token, un token firmato con identità e scadenza) che dura un'ora (`JwtService.EXPIRATION_MS`), ma il codice originale rifaceva il login solo su un 401. Il backend risponde invece 403, perché `SecurityConfig` non configura un `authenticationEntryPoint` e Spring Security ricorre a `Http403ForbiddenEntryPoint`; l'ho verificato con `javap` su `ExceptionHandlingConfigurer.createDefaultEntryPoint` nel jar `spring-security-config-6.3.3`, portato da Spring Boot 3.3.4. Dopo un'ora, quindi, ogni strumento falliva. Ho corretto `Backend.get` in modo che il primo 401 o 403 provochi un solo nuovo login; se anche il secondo tentativo è rifiutato, il server solleva un `ToolError`, in un ramo che prima non veniva mai raggiunto. Trattare il 403 come token scaduto è sicuro, in quanto il backend non ha regole di autorizzazione per ruolo. Lo provano `test_token_scaduto_con_403_rinnovato_una_volta` e `test_token_rifiutato_anche_dopo_il_nuovo_login`, che falliscono entrambi se rimetto la condizione `!= 401`.

### Il login con una risposta illeggibile

Ho intercettato il `ValueError` che `r.json()` solleva quando un 200 contiene un corpo diverso da JSON, per esempio la pagina d'errore di un proxy, e il caso diventa il consueto «Login del server verso il LipariBank rifiutato».

### La soglia di verifica della Policy AML

L'art. 2 della Policy AML stabilisce che un'operazione superiore a 10.000,00 EUR non viene eseguita finché la verifica non è chiusa, mentre la simulazione rispondeva `ammesso` e mostrava i saldi finali come se il bonifico fosse partito. Ora l'esito è `in_verifica`, i saldi finali coincidono con quelli di partenza e la lista `aml` cita gli art. 1 e 2. Poiché la policy dice «superiore», 10.000,00 EUR esatti restano ammessi; `test_sopra_diecimila_euro_in_verifica` prova entrambi i casi.

### I test in-memory e l'impronta di `tools/list`

Ho scritto venti test con `unittest`, perché pytest non è installato. Passando l'oggetto `FastMCP` a `Client`, client e server dialogano nello stesso processo (https://gofastmcp.com/patterns/testing), e `httpx.MockTransport` passa ogni richiesta HTTP a una funzione invece di aprire una connessione (https://www.python-httpx.org/advanced/transports/); per questo `Backend` accetta un parametro `transport`. Il backend finto include nei movimenti una causale con un'istruzione malevola, così che il test sui campi minimi abbia qualcosa da escludere. Il test dell'impronta difende dal rug pull, cioè dal server che cambia la descrizione di un tool dopo l'approvazione dell'utente, confrontando nomi, descrizioni, schemi e annotazioni con `tests/impronta_tools_list.json`. Per accettare una modifica voluta rilancio il test con `AGGIORNA_IMPRONTA=1` e committo il file. Per la stessa ragione, come suggerisce Invariant Labs, `requirements.txt` fissa `fastmcp==4.1.4` e `httpx==0.28.1`.

### Output schema, annotazioni e versione

La specifica dei tool (https://modelcontextprotocol.io/specification/2026-07-28/server/tools) prevede un `outputSchema` facoltativo, a cui il server deve conformare i risultati. Ho sostituito il `dict` generico con un `TypedDict` per ogni tool, da cui FastMCP genera lo schema (https://gofastmcp.com/servers/tools). In FastMCP un tool senza annotazioni appare distruttivo e aperto verso sistemi esterni, perciò `sola_lettura` le imposta tutte; poiché la specifica chiede al client di considerarle inaffidabili, la sola lettura effettiva resta garantita dal codice. Ho infine dichiarato la versione 1.1.0 (https://gofastmcp.com/servers/server), dato che nomi e argomenti sono invariati e il valore `in_verifica` corregge un esito.

### Audit nel middleware, errori mascherati e rate limiting

Un middleware avvolge l'elaborazione di ogni richiesta; in FastMCP si scrive con `on_call_tool(context, call_next)` e il primo aggiunto è il più esterno (https://gofastmcp.com/servers/middleware). Il registro originale era un decoratore sul corpo dei tool e non vedeva le chiamate respinte dallo schema né le eccezioni diverse da `ToolError`. `RegistroAudit` le vede tutte e scrive gli esiti `ok`, `errore`, `rifiutato_schema`, `rifiutato_frequenza` ed `errore_interno`. Con `mask_error_details=True` un'eccezione imprevista arriva al modello come messaggio generico, e il middleware ricava la causa vera da `__cause__`. La specifica impone al server il rate limiting, e `RateLimitingMiddleware` usa un secchio di 20 gettoni che si ricarica a 5 al secondo, e la richiesta in eccesso riceve un errore di protocollo (codice -32000). Ho messo il limitatore dopo il registro, che così vede anche i rifiuti.

### Correlation id fino al backend

Il correlation id accompagna un'operazione attraverso più sistemi, in modo da ricollegarne i log. Il backend lo legge già da `X-Correlation-Id` con `CorrelationIdFilter`. Ora il middleware genera l'id e lo memorizza in una `ContextVar`, che il client HTTP invia a ogni richiesta, login compreso. Il valore raggiunge anche i tool sincroni, perché FastMCP li esegue con `anyio.to_thread.run_sync`, che copia il contesto nel thread. Il passo successivo sarebbe propagare `traceparent` in `_meta` (SEP-414, https://modelcontextprotocol.io/specification/2026-07-28/changelog).

### Resource template, descrizioni e prompt

Il template `finbank://policy/{documento}/articolo/{n}` restituisce un solo articolo preceduto dal nome e dall'URI della policy (https://gofastmcp.com/servers/resources). Confronto `documento` con un elenco chiuso, così un valore come `..` non diventa un percorso su disco. Il modello lo legge con `ReadMcpResourceTool`, già nell'allowlist del reviewer. Ho poi aggiunto alle docstring dei tool la parte su quando non usarli e ho descritto l'argomento del prompt nella sezione `Args`, perché `Annotated[str, Field(...)]` avrebbe accodato un testo automatico in inglese (`fastmcp/prompts/function_prompt.py`).

### Che cosa ho lasciato com'era

Il token è condiviso fra i thread senza lock, e due prime chiamate contemporanee producono soltanto un login in più. `.mcp.json` usa `.venv/Scripts/python`, che esiste solo su Windows, dove il progetto gira. Il frazionamento dell'art. 3 della Policy AML appartiene al backend che esegue i bonifici, e l'utenza di servizio richiede un intervento sul backend. Per le parti escluse ho seguito il registro delle deprecazioni (https://modelcontextprotocol.io/specification/2026-07-28/deprecated), secondo cui roots, sampling e logging verso il client sono deprecati con SEP-2577 e possono sparire dalla prima revisione pubblicata dal 28 luglio 2027. La pagina sull'autorizzazione (https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) chiede ai server su stdio di prendere le credenziali dall'ambiente, mentre su HTTP servirebbero la validazione di `Origin` e il bind su 127.0.0.1 (https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http). La rimozione di `ctx.sample()` è descritta in https://gofastmcp.com/development/v4-notes.

## Prove che devo ancora eseguire

Queste prove richiedono il backend Java o una sessione a pagamento. Ho già eseguito i venti test e l'avvio del server su stdio come processo figlio, fino all'errore «Il server non ha credenziali».

1. Controllo che il backend risponda 403 a un token inventato; anche un 401 andrebbe bene, perché il codice tratta i due codici allo stesso modo.

   ```bash
   docker compose up -d && ./mvnw spring-boot:run
   curl -i -H "Authorization: Bearer non-valido" http://localhost:8080/api/accounts/1
   ```

2. Verifico il server con MCP Inspector da Git Bash, dopo `export FINBANK_USERNAME=alice FINBANK_PASSWORD=alice123`. Mi aspetto le annotazioni e l'`outputSchema` in `tools/list`, l'esito `rifiutato` per l'art. 3 con gli art. 1 e 2 AML nella simulazione da 12.000 EUR, un errore di validazione per `limit=500` e l'errore «La Policy AML non ha l'art. 9». Se la 0.17.2 rifiutasse un'opzione di https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector/cli, tolgo `@0.17.2`.

   ```bash
   I="npx -y @modelcontextprotocol/inspector@0.17.2 --cli .venv/Scripts/python finbank-mcp/server.py"
   $I --method tools/list
   $I --method tools/call --tool-name simulate_transfer_what_if --tool-arg from_account_id=1 --tool-arg to_account_id=2 --tool-arg amount=12000
   $I --method tools/call --tool-name list_recent_movements --tool-arg account_id=1 --tool-arg limit=500
   $I --method resources/templates/list
   $I --method resources/read --uri finbank://policy/aml/articolo/2
   $I --method resources/read --uri finbank://policy/aml/articolo/9
   $I --method prompts/get --prompt-name review_movimenti_con_dati_reali --prompt-args file=src/main/java/com/lipari/bank/movement/MovementService.java
   ```

3. Avvio il backend con il log di Spring MVC a DEBUG, copio il campo `invocazione` dell'ultima simulazione da `.claude/logs/finbank-mcp.jsonl` e lo cerco nella console, dove le righe di `GET /api/accounts/1` e `GET /api/accounts/2` devono riportarlo fra parentesi quadre.

   ```bash
   ./mvnw spring-boot:run -Dspring-boot.run.arguments=--logging.level.org.springframework.web=DEBUG
   ```

4. Ripeto la prova del reviewer. Nella nuova traccia in `reviews/mcp/` il reviewer deve chiamare da solo almeno un tool di `finbank-mcp`, e le stesse chiamate devono comparire nel registro con esito `ok`. In alternativa, in una sessione `claude`, lancio `/mcp__finbank-mcp__review_movimenti_con_dati_reali src/main/java/com/lipari/bank/movement/MovementService.java`.

   ```bash
   .venv/Scripts/python finbank-mcp/prova_review.py
   ```

## Dieci domande da interrogazione

1. Perché il server rinnova il token anche su un 403?
   Il backend non configura un entry point di autenticazione, quindi Spring Security risponde 403 al token scaduto dopo un'ora. Cerco `@corso mcp-rinnovo-token`.

2. Che differenza c'è fra un errore con `isError` e un errore di protocollo?
   Il primo è un risultato che descrive un fallimento, come un conto inesistente, e il modello lo legge per correggersi; il secondo è un errore JSON-RPC sulla richiesta, come una chiamata oltre il limite di frequenza. Cerco `@corso mcp-errori-espliciti` e `@corso mcp-rate-limiting`.

3. Perché i messaggi di `ToolError` restano visibili con `mask_error_details`?
   Il mascheramento riguarda le eccezioni impreviste, mentre i `ToolError` sono scritti apposta per il modello. Cerco `@corso mcp-mask-error-details`.

4. Perché l'audit sta in un middleware?
   Una chiamata respinta dallo schema non arriva al corpo del tool, mentre il middleware avvolge l'intera chiamata. Cerco `@corso mcp-audit`.

5. Come arriva il correlation id al backend?
   Il middleware lo mette in una `ContextVar` e il client HTTP lo invia in `X-Correlation-Id`. Cerco `@corso mcp-correlation-id`.

6. A che cosa serve l'impronta di `tools/list`?
   Difende dal rug pull, perché ogni cambio dell'interfaccia fa fallire i test finché non aggiorno di proposito il file. Cerco `@corso mcp-impronta`.

7. Basta `readOnlyHint` a garantire la sola lettura?
   No, perché il client deve considerare le annotazioni inaffidabili; la garanzia sta nel codice, che usa solo `GET`. Cerco `@corso mcp-annotazioni` e `@corso mcp-sola-lettura`.

8. Perché una simulazione da 12.000 euro risponde `in_verifica`?
   La Policy AML, art. 2, vieta di eseguire un'operazione sopra 10.000 euro prima della verifica. Cerco `@corso policy-aml-verifica`.

9. Perché il server non implementa OAuth 2.1?
   Usa stdio, per cui la specifica chiede le credenziali dall'ambiente; OAuth servirebbe con Streamable HTTP. Cerco `@corso mcp-auth-backend` e `@corso mcp-stdio`.

10. Come impedisco che il modello chieda troppi movimenti?
    Lo schema accetta `limit` da 1 a 20, e il codice applica comunque il tetto e segnala con `troncato` che ne esistono altri. Cerco `@corso mcp-tetto-liste`.
