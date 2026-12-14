# Giorno 3: il server MCP finbank-mcp, rifatto dopo il checkpoint

Questo documento accompagna il rifacimento del Project Work del Giorno 3 del corso «AI Agentic con Claude Code & Open Code». Serve a ritrovare nel codice ogni funzionalità spiegata nel corso, a capire perché ciascuna correzione è stata fatta e a ripassare in vista del colloquio.

## Che cosa chiede la pagina del Project Work

La pagina del Giorno 3 chiede di costruire `finbank-mcp/server.py`, un server MCP (Model Context Protocol, il protocollo con cui un'applicazione di intelligenza artificiale si collega a strumenti e dati esterni) che offra tre tool, due resource e un prompt sopra il backend LipariBank. Il server va verificato con MCP Inspector, dichiarato al progetto con un file `.mcp.json` nella radice del repository e messo alla prova con il reviewer dei movimenti del Giorno 1, che deve usare i tool di propria iniziativa. Il README deve contenere la sezione «MCP Server — FASE 3» e la tassonomia degli otto asset del bootcamp. La pagina fissa inoltre alcune regole di progetto: nessun tool deve muovere denaro, il tetto sulle liste lo stabilisce il server, un guasto produce un errore esplicito invece di un risultato vuoto, i campi restituiti sono il minimo indispensabile, e il server si autentica verso un backend protetto, il che obbliga a chiedersi con quale identità lo faccia.

Il codice consegnato rispettava già gran parte di queste regole. Il rifacimento corregge un difetto grave nel rinnovo del token, chiude i buchi del registro di audit e aggiunge le funzionalità del corso che mancavano: test automatici, output schema, annotazioni complete, rate limiting, mascheramento degli errori, correlation id e un resource template.

## Mappa funzionalità → codice

I numeri di riga si riferiscono a `finbank-mcp/server.py` dopo il commit `2aeae2f`; i test sono in `finbank-mcp/tests/test_server.py`. La colonna «Cap.» indica il capitolo del quaderno del Giorno 3 in cui la funzionalità è spiegata.

| Cap. | Funzionalità | Stato | Dove | Come |
|---|---|---|---|---|
| 1 | MCP come standard rispetto al function calling | implementata | intero server; `prova_review.py`; i test | Lo stesso server serve MCP Inspector, Claude Code, l'Agent SDK e ora anche il client in-memory dei test, senza modifiche. |
| 2 | Host, client e server su JSON-RPC 2.0 | implementata | gestita da FastMCP | Il server riceve richieste `tools/call` con un `id`; il registro conserva quell'`id` nel campo `request_id` (riga 144). |
| 3 | `instructions` del server | implementata | righe 160-166 | Il testo dichiara la sola lettura e indica le resource, compreso il nuovo template. |
| 3 | Capability ed epoche legacy e modern | implementata | gestite da FastMCP 4.1.4 | Con il client predefinito il server negozia `2026-07-28`; con `mode="legacy"` risponde a `initialize` con `2025-11-25` e le capability `tools`, `resources`, `prompts` (verificato in-memory). |
| 3, 12 | Versione del server | implementata | riga 40 e riga 159 | `FastMCP(..., version="1.1.0")`; prima `serverInfo.version` riportava la versione di FastMCP. Test `test_versione_annotazioni_e_output_schema`. |
| 4 | Tre tool | implementata | righe 239, 253, 281 | `get_account_balance`, `list_recent_movements`, `simulate_transfer_what_if`, nomi invariati. |
| 4 | Annotazioni `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`, `title` | implementata | `sola_lettura`, righe 97-100 | Le quattro annotazioni e il titolo per ciascun tool; `openWorldHint=False` perché il backend è un sistema chiuso. |
| 4 | Due resource con URI, nome, MIME e descrizione | implementata | righe 349-360 | `finbank://policy/bonifici` e `finbank://policy/aml`, in `text/markdown`. |
| 4 | Resource template con parametri | implementata (nuova) | righe 364-374 | `finbank://policy/{documento}/articolo/{n}` restituisce un solo articolo. |
| 4 | Prompt | implementata | righe 377-391 | `review_movimenti_con_dati_reali(file)`, con l'argomento ora descritto. |
| 4, 10, 11 | Sola lettura garantita dal codice | implementata | `Backend.get` (righe 205-219) | Il server esegue solo `GET` più il login; nessun percorso raggiunge `POST /api/movements/transfer`. Test `test_simulazione_ammessa_non_muove_denaro`. |
| 5 | Sampling | assente, per scelta | nessuno | Deprecato nella specifica 2026-07-28 e rimosso da FastMCP 4; vedi la sezione sulle parti escluse. |
| 5 | Roots | assente, per scelta | riga 35 (`QUI`) e riga 37 (`BASE_URL`) | Il server ricava cartella e backend da `__file__` e dall'ambiente, che è la migrazione indicata dalla specifica. |
| 5 | Elicitation e MRTR | assente, per scelta | nessuno | Un server in sola lettura non ha nulla da far confermare all'utente. |
| 5 | Logging verso il client e `Context` | assente, per scelta | riga 103 (`registra`) | Il logging verso il client è deprecato; il server scrive su file, e FastMCP scrive su stderr. Il `Context` è usato solo dal middleware per leggere il `request_id`. |
| 6 | Trasporto stdio, stdout riservato al protocollo | implementata | riga 395 (`mcp.run()`), riga 103 | Il registro va su file, mai su stdout. Verificato avviando il server come processo figlio. |
| 6 | Streamable HTTP, `Origin`, bind su 127.0.0.1 | assente, per scelta | nessuno | Il server resta locale; vedi la sezione sulle parti escluse. |
| 7 | Schema degli input dai type hint, con `Annotated` e `Field` | implementata | riga 52 (`IdConto`), righe 256-257 (`limit`), riga 285 (`amount`) | `gt=0` diventa `exclusiveMinimum`, `ge`/`le` diventano `minimum`/`maximum`, `Decimal` accetta numeri e stringhe. |
| 7 | Output strutturato e output schema tipizzato | implementata (nuova) | `TypedDict` alle righe 59-94 | Ogni tool dichiara il tipo restituito; FastMCP pubblica l'`outputSchema` con `properties` e `required`, ed `esito` è un `enum` di tre valori. |
| 7 | Modello Pydantic per vincoli incrociati | assente, per scelta | righe 302-303 | Due conti uguali sono un rifiuto di policy (art. 5), che la simulazione deve motivare; un errore di validazione non lo farebbe. |
| 7 | Funzioni sincrone nel pool di thread | implementata | tool sincroni con `httpx.Client` | FastMCP le esegue con `anyio.to_thread.run_sync`, che propaga le `ContextVar`: per questo il correlation id arriva fino al client HTTP. |
| 8 | Descrizione in quattro parti, compreso «quando non usarlo» | implementata | docstring dei tre tool | Ogni docstring ora dice anche quando non usare lo strumento e quale usare al suo posto. |
| 8 | Tetto sulle liste fissato dal server | implementata | riga 43, righe 256-257, righe 276-277 | Schema `le=20` più `min(limit, MAX_MOVIMENTI)` nel codice, con l'indicatore `troncato`. Test `test_limite_oltre_il_massimo_respinto_e_registrato`. |
| 8 | Errori espliciti invece di risultati vuoti | implementata | riga 266 e i `ToolError` di `Backend` | Il conto si legge prima dei movimenti, così un conto inesistente produce un errore. Test `test_conto_inesistente_e_un_errore_esplicito`. |
| 8 | Campi minimi | implementata | righe 248-249, righe 274-276 | Niente IBAN né cliente nel saldo, niente causale nei movimenti. Test `test_saldo_con_campi_minimi`, `test_movimenti_senza_causale_e_con_tetto`. |
| 8 | `ToolError`, `isError` e `mask_error_details` | implementata (completata) | riga 167 | I guasti previsti sono `ToolError` con un testo per il modello; le eccezioni impreviste arrivano mascherate. Test `test_errore_interno_mascherato_ma_registrato`. |
| 8 | `ResourceError` | implementata (nuova) | righe 370 e 373 | Documento o articolo inesistente producono un errore con un messaggio leggibile. |
| 9 | MCP Inspector | da ripetere dallo studente | comandi in fondo al documento | La verifica di novembre resta in `reviews/mcp/inspector-verifica.md`; i comandi per le novità sono elencati più avanti. |
| 9 | `.mcp.json` con scope project e nomi `mcp__server__tool` | implementata, invariata | `.mcp.json` | Nessun nome cambiato: l'allowlist di `movement-flow-reviewer` resta valida. |
| 9 | Reviewer che usa i tool da solo | implementata; prova da ripetere | `finbank-mcp/prova_review.py` | La traccia di novembre è in `reviews/mcp/`; la nuova prova richiede una sessione vera. |
| 10 | Prompt injection e lethal trifecta | implementata in parte | righe 274-276 | La causale, testo libero scritto da terzi, non esce mai; il test usa una causale con un'istruzione malevola. |
| 10 | Tool poisoning e rug pull | implementata (nuova) | `finbank-mcp/tests/impronta_tools_list.json`, `finbank-mcp/requirements.txt` | L'impronta di `tools/list` fa fallire i test se nomi, descrizioni o schemi cambiano; fastmcp e httpx hanno la versione fissata. |
| 10 | Confused deputy | dichiarato, non mitigato | README, sezione sull'identità | L'utenza del server legge qualunque conto per il rilievo IDOR del Giorno 2: la mitigazione richiede un cambio del backend. |
| 11 | Minimo privilegio: nessun tool che muove denaro | implementata | `simulate_transfer_what_if` | `execute_transfer` dello starter è stato eliminato; `denaro_mosso` è sempre falso (riga 341). |
| 11 | Autenticazione verso il backend protetto | implementata (corretta) | `Backend._login` e `Backend.get`, righe 185-219 | Login da variabili d'ambiente, token in memoria, rinnovo al 401 o al 403. Test `test_token_scaduto_con_403_rinnovato_una_volta`. |
| 11 | Identità: utenza di servizio o propagazione dell'utente | dichiarata | README e riga 149 | Il registro scrive `identita_backend`; un'utenza di servizio dedicata richiede un intervento sul backend. |
| 11 | OAuth 2.1, `JWTVerifier`, `get_access_token()` | assente, per scelta | nessuno | Su stdio la specifica chiede di prendere le credenziali dall'ambiente. |
| 11 | Audit di ogni invocazione | implementata (completata) | `RegistroAudit`, righe 113-152 | Una riga per ogni `tools/call`, comprese quelle respinte dallo schema o dal limite e le eccezioni impreviste. |
| 11 | Correlation id fino al backend | implementata (nuova) | riga 118 e righe 181-183 | L'id dell'invocazione è inviato in `X-Correlation-Id`, che `CorrelationIdFilter` del backend mette nei log. |
| 11 | Rate limiting | implementata (nuova) | riga 155 e riga 168 | `RateLimitingMiddleware` di FastMCP, 5 richieste al secondo con raffiche fino a 20. |
| 11 | Policy AML, art. 2: verifica sopra 10.000 EUR | implementata (corretta) | righe 319-329 | L'esito diventa `in_verifica` e i saldi «dopo» restano quelli di partenza. |
| 11 | Timeout | implementata in parte | riga 177 | Ogni richiesta HTTP ha un timeout di 5 secondi; il tool non ha un `timeout=` proprio. |
| 12 | Versionamento semantico | implementata | riga 40 | 1.1.0: nomi e argomenti invariati, uscite più precise; l'impronta segnala ogni cambio d'interfaccia. |
| 12 | MCP o function calling; A2A; tool o skill | concetto | README, «Le primitive» | Il criterio è scritto nel README e ripreso nelle domande di ripasso. |

## Le correzioni

### Il rinnovo del token sul 403

Il server si comporta verso il LipariBank come un client qualunque: alla prima chiamata esegue il login con `FINBANK_USERNAME` e `FINBANK_PASSWORD`, riceve un JWT (JSON Web Token, un token firmato che contiene l'identità e la scadenza) e lo allega alle richieste successive nell'intestazione `Authorization`. Il token però scade: `JwtService.EXPIRATION_MS` vale un'ora. Il codice originale rifaceva il login solo quando il backend rispondeva 401, presumendo che un token scaduto producesse quel codice.

Il codice Java dice altro. `JwtFilter` intercetta il token, prova a leggerlo e, se la firma o la scadenza non sono valide, ignora l'eccezione e lascia proseguire la richiesta senza autenticazione; il commento nel filtro promette un 401, ma la risposta dipende da `SecurityConfig`. Questa classe non configura né `httpBasic` né `formLogin` né un `authenticationEntryPoint`, cioè il componente che decide come rispondere a una richiesta non autenticata. In quel caso Spring Security usa `Http403ForbiddenEntryPoint`: l'ho verificato leggendo con `javap` il metodo `ExceptionHandlingConfigurer.createDefaultEntryPoint` nel jar `spring-security-config-6.3.3`, la versione portata da Spring Boot 3.3.4 indicato nel `pom.xml`. Se nessun meccanismo di login ha registrato un entry point, il metodo restituisce proprio quella classe. Di conseguenza, dopo un'ora di sessione, ogni strumento rispondeva «Il LipariBank ha risposto 403» senza tentare un nuovo login.

La correzione è la più piccola possibile (righe 205-219): il primo 401 o 403 cancella il token e provoca un nuovo login, una volta sola. Se anche il secondo tentativo è rifiutato, il ciclo termina e il server solleva un `ToolError` che lo dice. Questo ramo esisteva già, ma prima non veniva mai raggiunto, perché al secondo giro il ciclo restituiva la risposta qualunque fosse: era codice morto, e ora è il punto che segnala un rifiuto persistente. Ho scartato due alternative. Rinnovare il token in anticipo, conservando l'istante del login, aggiunge stato da spiegare e non copre un token revocato. Far rispondere 401 al backend con `HttpStatusEntryPoint` sarebbe più corretto dal punto di vista HTTP, ma tocca codice Java fuori dal perimetro di questo giorno. Trattare il 403 come «token da rinnovare» è sicuro perché il backend non ha regole di autorizzazione per ruolo: un 403 può nascere solo da una richiesta non autenticata, e nel caso peggiore costa un login in più.

Si prova con due test. `test_token_scaduto_con_403_rinnovato_una_volta` cambia il token valido nel backend finto, che a quel punto risponde 403 al vecchio, e verifica che i login salgano a due e che la chiamata riesca. `test_token_rifiutato_anche_dopo_il_nuovo_login` fa emettere al login un token sempre rifiutato e verifica il messaggio «anche dopo un nuovo login (403)». Ho fatto anche la controprova: rimettendo temporaneamente la condizione `!= 401` entrambi i test falliscono.

### Il login che riceve una risposta illeggibile

Il codice originale chiamava `r.json()` sulla risposta del login senza protezione: un 200 con un corpo che non fosse JSON, per esempio una pagina di errore di un proxy, avrebbe sollevato un'eccezione generica. Ora l'eccezione `ValueError` è intercettata (riga 198) e il caso diventa il consueto «Login del server verso il LipariBank rifiutato».

### La soglia di verifica della Policy AML

L'art. 2 di `finbank-mcp/policy/aml.md` stabilisce che un'operazione di importo superiore a 10.000,00 EUR è segnalata per verifica e non viene eseguita finché la verifica non è chiusa. La simulazione restituiva invece `esito: "ammesso"` con una nota AML, e mostrava i saldi «dopo» come se il bonifico fosse partito: un modello che legge solo il campo `esito` ne trae una conclusione sbagliata. Ora l'esito è `in_verifica` (righe 326-331), i saldi «dopo» coincidono con quelli di partenza e la lista `aml` cita sia l'art. 2 sia l'art. 1, perché un importo sopra 10.000 EUR supera anche la soglia di 5.000 dell'audit rafforzato. La parola «superiore» conta: 10.000,00 esatti restano ammessi. `test_sopra_diecimila_euro_in_verifica` prova entrambi i casi.

### I difetti che restano, e perché

La mappa di partenza segnalava altri punti fragili, che ho ricontrollato e lasciato com'erano, per le ragioni seguenti. Il token è condiviso fra i thread senza un lock: due prime chiamate contemporanee fanno due login, un effetto innocuo che non giustifica codice in più. `.mcp.json` usa `.venv/Scripts/python`, che esiste solo su Windows; il progetto gira su Windows e `prova_review.py` dipende da quel percorso, quindi un cambio introdurrebbe un rischio senza beneficio. L'argomento `file` del prompt è interpolato nel testo, ma lo scrive l'utente stesso, che non ha bisogno di iniettare istruzioni a sé stesso. Il login con un utente inesistente produce un 500 nel backend, un difetto Java già rilevato nel Giorno 2. L'art. 3 della Policy AML, sul frazionamento, richiederebbe di sommare i movimenti dello stesso giorno verso la stessa controparte: è una regola che appartiene al backend che esegue i bonifici, e nella simulazione aggiungerebbe una lettura e un calcolo che il Project Work non chiede. Il tool non ha un `timeout=` proprio, perché ogni richiesta HTTP ne ha già uno di 5 secondi. Infine l'identità resta l'utenza di un cliente del seed: un'utenza di servizio in sola lettura richiede un intervento sul backend, ed è discussa nel README.

## I miglioramenti

### Test automatici con il client in-memory

Un test automatico è un programma che esercita il codice e confronta il risultato con quello atteso, così che una regressione emerga senza una verifica manuale. Per un server MCP la documentazione di FastMCP propone il client in-memory: passando l'oggetto `FastMCP` a `Client`, client e server dialogano nello stesso processo, senza sottoprocesso né porta (https://gofastmcp.com/patterns/testing). La stessa pagina mostra `call_tool` con `raise_on_error=False` e il controllo di `result.is_error`, che distingue un errore di esecuzione restituito come risultato da un errore di protocollo.

Il backend è sostituito da `httpx.MockTransport` (https://www.python-httpx.org/advanced/transports/): un trasporto che, invece di aprire una connessione, passa ogni richiesta a una funzione e ne restituisce la risposta. Per renderlo possibile `Backend` accetta un parametro `transport` (riga 175) e usa un `httpx.Client` riusato al posto delle funzioni `httpx.get` e `httpx.post`. Il backend finto, `LipariBankFinto` nel file di test, risponde come il controller Spring: emette un token al login, risponde 403 a un token non valido, serializza gli importi come numeri con la loro scala (la funzione `json_come_jackson`) e include nei conti IBAN e cliente, e nei movimenti una causale con un'istruzione malevola, così che i test sui campi minimi abbiano qualcosa da escludere.

I venti test, scritti con `unittest` perché pytest non è installato, coprono i tre tool, le resource, il template, il prompt e i casi limite richiesti: conto inesistente, importo negativo, `limit` oltre il massimo, backend spento, credenziali mancanti o rifiutate, token scaduto con 403. Si lanciano dalla radice del repository:

```bash
.venv/Scripts/python -m unittest discover -s finbank-mcp/tests -v
```

Il test `test_impronta_di_tools_list` merita una spiegazione a parte. Il rug pull è la variante del tool poisoning in cui un server cambia la descrizione di uno strumento dopo che l'utente l'ha approvata, inserendovi istruzioni per il modello. La contromisura proposta da Invariant Labs, ripresa nel quaderno, è fissare le versioni dei server e confrontare le descrizioni nel tempo. Il test legge `tools/list` e confronta nome, titolo, descrizione, schema d'ingresso, schema d'uscita e annotazioni di ogni tool con il file `finbank-mcp/tests/impronta_tools_list.json`, salvato nel repository. Qualunque differenza fa fallire la suite e la mostra campo per campo; per accettare una modifica voluta si rilancia il test con `AGGIORNA_IMPRONTA=1` e si committa il file aggiornato, così che il cambiamento passi da una review. Nello stesso spirito `finbank-mcp/requirements.txt` fissa `fastmcp==4.1.4` e `httpx==0.28.1`: un aggiornamento non controllato della libreria potrebbe cambiare ciò che il server espone.

### Output schema, annotazioni complete e versione

La specifica MCP prevede per ogni tool un `outputSchema` facoltativo, cioè lo schema JSON del risultato strutturato. La pagina sui tool della revisione 2026-07-28 (https://modelcontextprotocol.io/specification/2026-07-28/server/tools) stabilisce che, se lo schema è dichiarato, il server «MUST provide structured results that conform to this schema» e il client «SHOULD validate» i risultati. Prima i tool restituivano un `dict` generico, che produceva uno schema vuoto. Ora ciascuno dichiara un `TypedDict` (righe 59-94): FastMCP genera lo schema dai tipi, come spiegato in https://gofastmcp.com/servers/tools, con `properties` e `required`; il campo `esito` è un `Literal` che diventa l'`enum` `["ammesso", "rifiutato", "in_verifica"]`, e `denaro_mosso` è un `Literal[False]`. Il client e il modello sanno quindi in anticipo quali campi riceveranno e quali valori può assumere l'esito.

Le annotazioni sono indicazioni sul comportamento del tool. La pagina di FastMCP ne elenca cinque con i valori predefiniti: `title` assente, `readOnlyHint` falso, `destructiveHint` vero, `idempotentHint` falso, `openWorldHint` vero. Un tool non annotato appare quindi potenzialmente distruttivo e aperto verso sistemi esterni. La funzione `sola_lettura` (righe 97-100) le imposta tutte: sola lettura, nessuna modifica distruttiva, chiamate ripetibili senza effetti ulteriori e `openWorldHint=False`, perché il server parla solo con il backend della banca, un dominio chiuso. La specifica avverte che un client deve considerare le annotazioni non affidabili se il server non è fidato: restano dichiarazioni, e la sola lettura vera sta nel codice, che usa solo `GET`.

Infine `FastMCP(..., version="1.1.0")` dichiara la versione del server. La pagina https://gofastmcp.com/servers/server spiega che, se manca, FastMCP usa la propria versione: prima un client leggeva `4.1.4` e non poteva distinguere due rilasci del server. Il passaggio da 1.0 a 1.1 segue il versionamento semantico: nomi e argomenti sono invariati, e l'aggiunta del valore `in_verifica` rende più preciso un esito che prima era sbagliato.

Si prova con `test_versione_annotazioni_e_output_schema`, che legge versione, annotazioni e schemi dal client, e con l'impronta descritta sopra.

### Audit nel middleware, errori mascherati e rate limiting

Un middleware è un componente che avvolge l'elaborazione di ogni richiesta e può agire prima e dopo di essa. In FastMCP si scrive come sottoclasse di `Middleware` con un metodo come `on_call_tool(context, call_next)`: `context.message` contiene nome e argomenti del tool, e `call_next` prosegue la catena (https://gofastmcp.com/servers/middleware). La stessa pagina precisa che i middleware vengono eseguiti nell'ordine in cui sono aggiunti, e che il primo è il più esterno.

Il registro di audit originale era un decoratore applicato al corpo dei tool, e aveva due buchi: una chiamata respinta dallo schema, per esempio con `limit=500`, non arrivava mai al corpo e quindi non lasciava traccia; un'eccezione diversa da `ToolError` non veniva registrata. `RegistroAudit` (righe 113-152) si colloca invece prima della validazione, perché FastMCP esegue la catena dei middleware attorno all'intera chiamata. Leggendo il codice di FastMCP 4.1.4 installato ho verificato che l'eccezione `ValidationError` attraversa `on_call_tool`. Il middleware genera l'id dell'invocazione, chiama `call_next` e, nel blocco `finally`, scrive una riga con l'esito: `ok`, `errore` per un `ToolError` previsto, `rifiutato_schema`, `rifiutato_frequenza` oppure `errore_interno`. Il decoratore `eseguito` non serve più ed è stato eliminato, e i tool sono tornati funzioni semplici.

Il mascheramento degli errori risponde a un altro problema. Un'eccezione imprevista, come un `KeyError` su un campo che il backend non ha restituito, arrivava al modello con il testo interno «Error calling tool 'get_account_balance': 'status'», un messaggio che non lo aiuta a correggersi e che rivela la struttura del backend. Con `mask_error_details=True` (riga 167) FastMCP sostituisce il testo con un messaggio generico, mentre i `ToolError` previsti arrivano intatti, come documentato in https://gofastmcp.com/servers/tools. Il dettaglio non va perduto: FastMCP solleva il messaggio generico come `ToolError` collegato all'eccezione originale (`__cause__`), e il middleware scrive nel registro il tipo e il testo della causa (righe 130-135).

Il rate limiting, cioè il limite alla frequenza delle chiamate, è il terzo intervento. La specifica dei tool elenca fra gli obblighi del server «Rate limit tool invocations». FastMCP 4.1.4 offre `RateLimitingMiddleware`, che usa un algoritmo a secchio di gettoni (token bucket): il secchio contiene fino a `burst_capacity` gettoni, ogni richiesta ne consuma uno e i gettoni si ricaricano a `max_requests_per_second`. Il server lo configura a 5 richieste al secondo con raffiche fino a 20 (riga 155), valori ampi per un agente che legge qualche saldo ma sufficienti a fermare un ciclo impazzito. Il limitatore è aggiunto dopo il registro (riga 168), così che il registro, più esterno, veda anche le chiamate respinte. Una richiesta oltre il limite riceve un errore di protocollo (`RateLimitError`, codice JSON-RPC -32000) invece di un risultato con `isError`.

Si prova con tre test: `test_limite_oltre_il_massimo_respinto_e_registrato` verifica la riga `rifiutato_schema` e che il backend non abbia ricevuto richieste; `test_errore_interno_mascherato_ma_registrato` toglie il campo `status` da un conto e verifica che il client riceva solo «Error calling tool 'get_account_balance'» mentre il registro contiene `KeyError`; `test_rate_limit_respinge_la_raffica_e_la_registra` invia trenta chiamate di seguito e verifica che alcune siano respinte e registrate. La controprova con `mask_error_details=False` e l'ordine dei middleware invertito fa fallire i due test corrispondenti.

### Correlation id fino al backend

Un correlation id è un identificativo che accompagna un'operazione attraverso più sistemi, così che le righe di log scritte da ciascuno si possano ricollegare. Il backend lo gestisce già: `CorrelationIdFilter` legge l'intestazione `X-Correlation-Id`, ne genera uno se manca e lo scrive nell'MDC di SLF4J, che `application.yml` stampa in ogni riga di log. La Policy AML, art. 1, chiede proprio che le operazioni sopra soglia siano registrate con il correlation id. Il registro del server aveva un campo `invocazione`, che però nasceva al momento della scrittura e non arrivava mai al backend.

Ora l'id nasce all'inizio della chiamata, nel middleware, ed è memorizzato in una `ContextVar` (riga 55 e riga 118), una variabile di contesto di Python che ogni esecuzione vede con il proprio valore. Il client HTTP la legge in `_intestazioni` (righe 181-183) e la invia a ogni richiesta, login compreso. Il passaggio funziona anche se i tool sono sincroni ed eseguiti in un thread separato, perché FastMCP li lancia con `anyio.to_thread.run_sync`, che copia il contesto nel thread (lo dice il codice di `fastmcp/utilities/async_utils.py`). Il quaderno ricorda che la revisione 2026-07-28 documenta anche la propagazione di `traceparent` di OpenTelemetry nel campo `_meta` (SEP-414, https://modelcontextprotocol.io/specification/2026-07-28/changelog): sarebbe il passo successivo, mentre l'intestazione esistente basta a collegare i due registri senza dipendenze nuove. Il registro conserva anche il `request_id` JSON-RPC della chiamata, letto dal `Context` di FastMCP.

`test_correlation_id_dal_registro_al_backend` esegue una simulazione e un saldo e verifica che le quattro richieste ricevute dal backend finto portino nell'intestazione l'id della riga di audit corrispondente, diverso per le due invocazioni.

### Resource template per un singolo articolo

Una resource è un dato identificato da un URI e offerto come contesto; un resource template è un URI con parametri fra parentesi graffe, che il client completa. In FastMCP si dichiara con `@mcp.resource` e un URI con segnaposto, e ogni segnaposto diventa un argomento della funzione con lo stesso nome; `ResourceError` porta al client un messaggio leggibile anche con il mascheramento attivo (https://gofastmcp.com/servers/resources).

Il template `finbank://policy/{documento}/articolo/{n}` (righe 364-374) restituisce un solo articolo, preceduto dal nome della policy e dall'URI del documento intero, così che il reviewer citi il testo esatto senza caricare l'intero regolamento. `documento` è confrontato con un elenco chiuso (`POLICY`, riga 50): un valore costruito per uscire dalla cartella, come `..`, non diventa mai un percorso su disco. Un documento o un articolo inesistente producono un `ResourceError` con il motivo, per esempio «La Policy bonifici non ha l'art. 9». `test_resource_template_un_solo_articolo` legge l'art. 3 della Policy bonifici, verifica che l'art. 4 non compaia e prova i due errori.

Il template non è un tool: Claude Code lo rende leggibile al modello con lo strumento generico `ReadMcpResourceTool`, che è già nell'allowlist di `movement-flow-reviewer`. Non serve quindi aggiungere nomi all'allowlist; serve solo che il presidio sugli strumenti, se controlla gli URI, ammetta il nuovo schema `finbank://policy/{documento}/articolo/{n}`.

### Descrizioni e prompt

Il quaderno propone una docstring in quattro parti: quando usare il tool, quando non usarlo, gli argomenti e i campi restituiti. Mancava ovunque la seconda parte, che ora indica anche lo strumento giusto da usare al suo posto. L'argomento `file` del prompt non aveva descrizione, e FastMCP mostrava un testo automatico in inglese; la descrizione è ora nella sezione `Args` della docstring. Un'annotazione `Annotated[str, Field(...)]` avrebbe aggiunto di nuovo il testo automatico, perché FastMCP lo accoda a ogni tipo diverso da `str` (`fastmcp/prompts/function_prompt.py`).

## Le parti del quaderno che restano fuori

Cinque argomenti del quaderno non hanno codice nel progetto. Per ciascuno conviene saper dire che cosa sia, perché resti fuori e come la si spiegherebbe all'interrogazione.

Il sampling permette al server di chiedere al client una generazione del modello, usando il modello che l'host ha già. Resta fuori perché `finbank-mcp` non ha bisogno di generare testo: legge dati e applica regole deterministiche. Inoltre la revisione 2026-07-28 lo ha deprecato e FastMCP 4 ha rimosso `ctx.sample()` (https://gofastmcp.com/development/v4-notes). All'interrogazione si spiega che un calcolo di policy deve dare sempre lo stesso esito per gli stessi dati, cosa che una generazione non garantisce, e che la migrazione indicata dalla specifica è chiamare direttamente le API del fornitore.

Le roots sono le cartelle che il client comunica al server come area di lavoro. Restano fuori perché il server non lavora sul filesystem del client: ricava la propria cartella da `__file__` e l'indirizzo del backend da `FINBANK_BASE_URL`. È esattamente la migrazione che la specifica suggerisce dopo la deprecazione, cioè configurazione del server, parametri dei tool o URI di resource. All'interrogazione si aggiunge che le roots non sono mai state un confine di sicurezza, perché il server «dovrebbe» rispettarle senza esserne costretto.

L'elicitation permette al server di chiedere un'informazione all'utente durante un'operazione; nella revisione 2026-07-28 viaggia con il pattern MRTR, in cui il server risponde con un risultato `input_required` e il client ripete la richiesta con le risposte. Resta fuori perché un server in sola lettura non ha decisioni da far confermare. All'interrogazione si spiega anche il limite di fondo per una banca: la conferma transita dal client, che il server non controlla, e non può sostituire l'autenticazione forte del canale con cui il cliente dispone un bonifico. Se un giorno esistesse un tool che propone un'operazione, la conferma andrebbe chiesta su quel canale.

OAuth 2.1 è il modello di autorizzazione che la specifica adotta per i server raggiungibili in rete: il server MCP fa da resource server, verifica che il token sia stato emesso per lui e rifiuta i token destinati ad altri. Resta fuori perché la pagina sull'autorizzazione (https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) dice che le implementazioni su stdio «SHOULD NOT follow this specification, and instead retrieve credentials from the environment», ed è ciò che fa il server. All'interrogazione si spiega che OAuth diventerebbe necessario con il passaggio a HTTP; in FastMCP si userebbe `JWTVerifier` e si ricaverebbe l'identità del chiamante con `get_access_token()`, decidendo da lì quali conti sono leggibili, invece che da un argomento che il modello può riempire a piacere. Si aggiunge che il server non deve mai inoltrare al backend il token ricevuto dal client (token passthrough).

Lo Streamable HTTP è il trasporto per un server indipendente che serve molti client attraverso un unico endpoint. Resta fuori perché il server è locale e viene lanciato dal client che lo usa: stdio non apre porte, e nessun altro processo può raggiungerlo. All'interrogazione si elencano le tre protezioni che la specifica chiede a un server HTTP (https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http): validare l'intestazione `Origin` contro il DNS rebinding, ascoltare solo su 127.0.0.1 quando gira in locale, autenticare ogni connessione. Si ricorda anche che lo starter del corso apriva il server su `0.0.0.0` senza autenticazione, ed è il motivo per cui lo si è sostituito con stdio.

## Le deprecazioni nella specifica MCP

Riporto soltanto ciò che ho letto nel changelog della revisione 2026-07-28 (https://modelcontextprotocol.io/specification/2026-07-28/changelog) e nel registro delle funzionalità deprecate della stessa revisione (https://modelcontextprotocol.io/specification/2026-07-28/deprecated).

| Funzionalità | Deprecata nella revisione | Migrazione indicata | Rimozione possibile |
|---|---|---|---|
| Roots | 2026-07-28 (SEP-2577) | passare cartelle o file con parametri dei tool, URI di resource o configurazione del server | dalla prima revisione pubblicata il 28 luglio 2027 o dopo |
| Sampling | 2026-07-28 (SEP-2577) | integrarsi direttamente con le API del fornitore del modello | come sopra |
| Logging verso il client | 2026-07-28 (SEP-2577) | scrivere su stderr con stdio, oppure usare OpenTelemetry | come sopra |
| Dynamic Client Registration di OAuth | 2026-07-28 (PR #2858) | Client ID Metadata Documents | come sopra |
| `includeContext` con `"thisServer"` o `"allServers"` nel sampling | 2025-11-25, riclassificata con SEP-2596 | omettere il campo o usare `"none"` | insieme al sampling |
| Trasporto HTTP+SSE | 2025-03-26, riclassificato con SEP-2596 | Streamable HTTP | tre mesi dopo che SEP-2596 diventa definitiva |

Il registro precisa che una funzionalità deprecata resta nella specifica e funziona durante il periodo di deprecazione, ma le nuove implementazioni non dovrebbero adottarla. L'elicitation non compare fra le funzionalità deprecate; la revisione 2026-07-28 ha cambiato il modo in cui viaggia, sostituendo le richieste inviate dal server con il pattern MRTR, e ha rimosso la notifica `notifications/elicitation/complete`. Per il nostro server ciò significa che nessuna delle funzionalità usate è deprecata, e che il registro su file e su stderr è già la strada indicata per il logging.

## Prove da eseguire dallo studente

Le prove seguenti richiedono il backend Java avviato o una sessione con un modello a pagamento, e non sono state eseguite in questo rifacimento. Sono state eseguite invece i venti test in-memory e l'avvio del server su stdio come processo figlio, con `tools/list` e una chiamata reale fino all'errore esplicito «Il server non ha credenziali».

1. Avviare il backend e controllare la premessa della correzione sul token, con un token inventato:

   ```bash
   docker compose up -d && ./mvnw spring-boot:run
   curl -i -H "Authorization: Bearer non-valido" http://localhost:8080/api/accounts/1
   ```

   Risultato atteso: `HTTP/1.1 403`, senza corpo. Se arrivasse 401, il codice funzionerebbe comunque, perché tratta allo stesso modo i due codici.

2. Verificare con MCP Inspector, in un terminale Git Bash dalla radice del repository, dopo `export FINBANK_USERNAME=alice FINBANK_PASSWORD=alice123`:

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

   Che cosa controllare: in `tools/list` ogni tool ha `title`, `outputSchema` con `required` e le quattro annotazioni con `openWorldHint: false`; la simulazione di 12.000 euro, con il saldo di 900 del seed, risponde `rifiutato` per l'art. 3 della Policy bonifici e cita gli art. 1 e 2 della Policy AML nella lista `aml`; `limit=500` è un errore di validazione; il template compare nell'elenco; l'art. 2 si legge da solo; l'art. 9 produce l'errore «La Policy AML non ha l'art. 9»; il prompt contiene il percorso del file. Le opzioni `--uri`, `--prompt-name` e `--prompt-args` sono quelle documentate in https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector/cli per la versione corrente; se la 0.17.2 ne rifiutasse una, si toglie `@0.17.2` dal comando.

3. Collegare il registro del server ai log del backend. Il codice applicativo del LipariBank non scrive log propri, quindi conviene avviare il backend con il log di Spring MVC al livello DEBUG, che stampa una riga per ogni richiesta:

   ```bash
   ./mvnw spring-boot:run -Dspring-boot.run.arguments=--logging.level.org.springframework.web=DEBUG
   ```

   Dopo le chiamate del punto 2, aprire `.claude/logs/finbank-mcp.jsonl`, copiare il campo `invocazione` dell'ultima simulazione e cercarlo nella console del backend: le righe di `DispatcherServlet` relative a `GET /api/accounts/1` e `GET /api/accounts/2` devono riportare lo stesso valore fra parentesi quadre, nel punto in cui il pattern di `application.yml` stampa `correlationId`.

4. Ripetere la prova del reviewer in una sessione vera, che consuma credito:

   ```bash
   .venv/Scripts/python finbank-mcp/prova_review.py
   ```

   Risultato atteso: nella nuova traccia in `reviews/mcp/` il reviewer chiama da solo almeno un tool di `finbank-mcp`, e le stesse chiamate compaiono nel registro del server con esito `ok` e un `invocazione` diverso per ciascuna. In alternativa, in una sessione interattiva `claude` dalla radice del repository, `/mcp` deve mostrare `finbank-mcp` connesso, e il comando `/mcp__finbank-mcp__review_movimenti_con_dati_reali src/main/java/com/lipari/bank/movement/MovementService.java` deve avviare la review.

## Fonti consultate

- https://gofastmcp.com/servers/tools: annotazioni e valori predefiniti, schema d'uscita dai tipi di ritorno, `ToolError` e `mask_error_details`.
- https://gofastmcp.com/servers/middleware: `on_call_tool`, ordine dei middleware, `RateLimitingMiddleware`.
- https://gofastmcp.com/servers/resources: resource template e `ResourceError`.
- https://gofastmcp.com/servers/server: parametri `version`, `instructions`, `mask_error_details`, `middleware` del costruttore.
- https://gofastmcp.com/patterns/testing: client in-memory, `raise_on_error=False`, `is_error`.
- https://gofastmcp.com/development/v4-notes: rimozione di `ctx.sample()` e `ctx.list_roots()`, `ctx.elicit()` solo sulle connessioni con handshake, convivenza delle due epoche.
- https://www.python-httpx.org/advanced/transports/: `httpx.MockTransport`.
- https://modelcontextprotocol.io/specification/2026-07-28/server/tools: output schema, annotazioni non affidabili, errori di protocollo ed errori di esecuzione, obblighi di sicurezza del server.
- https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization: autorizzazione facoltativa, regola per stdio, divieto di inoltrare token.
- https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http: `Origin`, bind su localhost, autenticazione.
- https://modelcontextprotocol.io/specification/2026-07-28/changelog e https://modelcontextprotocol.io/specification/2026-07-28/deprecated: deprecazioni, MRTR, `traceparent` in `_meta`.
- https://modelcontextprotocol.io/docs/tools/inspector e https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector/cli: comandi e codici d'uscita della CLI dell'Inspector.
- Codice installato: `fastmcp/server/server.py` (mascheramento e catena dei middleware), `fastmcp/server/middleware/rate_limiting.py`, `fastmcp/utilities/async_utils.py`, `fastmcp/prompts/function_prompt.py`; nel jar `spring-security-config-6.3.3`, `ExceptionHandlingConfigurer.createDefaultEntryPoint`.

## Dieci domande da colloquio

1. Perché il server rinnova il token anche su un 403, e non solo su un 401?
   Perché il backend non configura un entry point di autenticazione e Spring Security, in quel caso, risponde 403 a una richiesta senza autenticazione valida, compresa quella con un token scaduto; il JWT dura un'ora, quindi senza la correzione ogni strumento falliva dopo sessanta minuti.

2. Che differenza c'è fra un errore con `isError: true` e un errore di protocollo?
   Il primo è un risultato normale che descrive un fallimento dell'esecuzione, come un conto inesistente, e il modello lo legge per correggersi; il secondo è un errore JSON-RPC sulla richiesta stessa, come un tool sconosciuto o, nel nostro server, una chiamata oltre il limite di frequenza.

3. Che cosa fa `mask_error_details=True`, e perché i messaggi di `ToolError` restano visibili?
   Sostituisce il testo delle eccezioni impreviste con un messaggio generico, così che dettagli interni non arrivino al modello; i `ToolError` sono errori scritti apposta per il modello, quindi FastMCP li lascia passare.

4. Perché l'audit sta in un middleware e non nel corpo dei tool?
   Perché una chiamata respinta dallo schema non arriva mai al corpo del tool; il middleware avvolge l'intera chiamata, validazione compresa, e vede anche i rifiuti del rate limit e le eccezioni impreviste.

5. Come arriva il correlation id dal server MCP al backend?
   Il middleware genera l'id, lo mette in una `ContextVar` e lo scrive nel registro; il client HTTP lo legge e lo invia in `X-Correlation-Id`, che `CorrelationIdFilter` del backend scrive in ogni riga di log.

6. A che cosa serve l'impronta di `tools/list`?
   Difende dal rug pull: se nomi, descrizioni, schemi o annotazioni cambiano, i test falliscono e la modifica deve essere accettata di proposito, aggiornando un file che passa dalla review.

7. Perché `openWorldHint` è falso, e basta questa annotazione a garantire la sicurezza?
   È falso perché il server parla solo con il backend della banca, un dominio chiuso; non basta, perché la specifica chiede ai client di considerare le annotazioni non affidabili, e la sicurezza vera sta nel codice, che usa solo `GET`.

8. Perché la simulazione di un bonifico da 12.000 euro risponde `in_verifica`?
   Perché la Policy AML, art. 2, stabilisce che un'operazione superiore a 10.000 euro non viene eseguita finché la verifica non è chiusa; un esito «ammesso» avrebbe indotto il modello a una conclusione sbagliata.

9. Perché il server non implementa OAuth 2.1?
   Perché usa il trasporto stdio, per cui la specifica chiede di prendere le credenziali dall'ambiente; OAuth diventerebbe necessario con il passaggio a Streamable HTTP, insieme alla validazione di `Origin` e al bind su 127.0.0.1.

10. Quali funzionalità del client MCP sono deprecate nella revisione 2026-07-28, e il nostro server ne usa qualcuna?
    Sono deprecati roots, sampling e il logging verso il client (SEP-2577); il server non usa nessuna delle tre, e il suo registro su file e su stderr è già la strada indicata dalla specifica per il logging.
