# Giorno 2: la Code Review Suite

## Che cosa chiede il Project Work

Il Project Work del Giorno 2 chiede di lanciare quattro reviewer in parallelo da uno script Python, invece che uno alla volta dalla sessione interattiva. Ho quindi aggiunto `.claude/agents/security-reviewer.md` e ho scritto `code_review_suite.py`, che avvia i quattro worker con `asyncio.gather`, dimostra il parallelismo con gli orari del registro e produce un report unico con i doppioni uniti, le gravità discordanti dichiarate e un riepilogo che una pipeline usa come cancello sul merge. La corsa si interrompe quando supera un tetto di tempo, costo o token. La pagina chiede anche un run reale salvato e una sezione nel README.

## Come trovare le funzionalità

Ogni punto del codice che realizza una funzionalità del corso porta un commento `@corso <etichetta>`. Dalla radice del repository, `python scripts/indice_corso.py` stampa le funzionalità giorno per giorno con file e riga, e `python scripts/indice_corso.py gather` restringe l'elenco a una parola. In VS Code basta cercare nei file (Ctrl+Maiusc+F) un testo come `@corso asyncio-gather`.

## Funzionalità del corso

| Funzionalità | Etichetta | File | Come |
|---|---|---|---|
| `query()` e `async for` | `sdk-query` | `code_review_suite.py` | Ogni worker apre una sessione e ne scorre i messaggi; il ciclo agentico resta alla CLI. |
| `ClaudeAgentOptions` | `sdk-opzioni` | `code_review_suite.py` | `opzioni` costruisce le opzioni di ogni worker, con `cwd` uguale alla cartella dello script. |
| `setting_sources` | `sdk-setting-sources` | `code_review_suite.py` | `["project"]` carica la `.claude/` del progetto e isola la corsa da `~/.claude`. |
| `allowed_tools` e `disallowed_tools` | `sdk-allowed-tools` | `code_review_suite.py` | Approvo la delega, la lettura e git in lettura, e tolgo gli strumenti di scrittura. |
| `permission_mode` | `sdk-permission-mode` | `code_review_suite.py` | Con `"dontAsk"` ogni chiamata non approvata viene negata senza attese. |
| `max_turns` | `sdk-max-turns` | `code_review_suite.py` | Il ciclo principale ha 15 turni; il `maxTurns` del reviewer sta nel suo frontmatter. |
| `max_budget_usd` | `sdk-max-budget` | `code_review_suite.py` | Ogni worker ha una quota di 1,125 dollari. |
| Hook nel codice con `HookMatcher` | `sdk-hooks` | `code_review_suite.py` | `guardia`, un hook `PreToolUse` in Python, nega la scrittura e i comandi diversi da git in lettura. |
| `AssistantMessage` e `ToolUseBlock` | `sdk-tool-use-block` | `code_review_suite.py` | Ogni strumento usato diventa un evento del registro, con l'indicazione del subagent. |
| `ResultMessage` | `sdk-result-message` | `code_review_suite.py` | `leggi_consuntivo` ne legge token, costo, turni, sessione e rifiuti. |
| `session_id` | `sdk-session-id` | `code_review_suite.py` | Il `session_id` finisce nel registro e nella colonna «sessione» del report. |
| Variabili d'ambiente della CLI | `sdk-env` | `code_review_suite.py` | `env` porta alla CLI e ai suoi hook il correlation ID e il nome del reviewer. |
| Uscita strutturata | `output-format` | `code_review_suite.py` | I rilievi arrivano validati dallo schema in `structured_output`; `normalizza` scarta quelli senza senso. |
| Orchestratore con worker | `orchestratore-worker` | `code_review_suite.py` | La divisione in quattro è scritta nel codice; ogni worker delega al proprio reviewer. |
| `asyncio.create_task` | `asyncio-create-task` | `code_review_suite.py` | La lista `compiti` conserva i riferimenti ai quattro task. |
| `asyncio.gather` | `asyncio-gather` | `code_review_suite.py` | Con `return_exceptions=True` un worker che cade non ferma gli altri. |
| `asyncio.timeout` | `asyncio-timeout` | `code_review_suite.py` | Allo scadere cancella gather, che cancella i worker e aspetta che si chiudano. |
| Tetti di costo e token | `tetti-budget` | `code_review_suite.py` | A ogni worker concluso una callback controlla la spesa e cancella i worker in corso. |
| Budget del singolo worker | `budget-worker` | `code_review_suite.py` | Le quote dei worker lasciano libero il 10 per cento del tetto della suite. |
| Unione dei doppioni | `deduplica` | `code_review_suite.py` | Unisco i rilievi con stesso file, stessa riga, reviewer diversi e stesso difetto. |
| Gravità discordanti | `gravita-discordanti` | `code_review_suite.py` | Conservo e dichiaro la gravità di ogni reviewer. |
| Riepilogo e cancello sul merge | `cancello-merge` | `code_review_suite.py` | Con `--fail-on` la corsa esce con 4 se trova rilievi gravi, con 5 se un reviewer non consegna. |
| Report Markdown e JSON | `report-unico` | `code_review_suite.py` | Gli stessi dati vanno in Markdown per chi legge e in JSON per la pipeline. |
| Correlation ID | `correlation-id` | `code_review_suite.py` | Un UUID per corsa, nel registro, nel report e nell'ambiente della CLI. |
| Registro JSONL | `log-strutturato` | `code_review_suite.py` | Una riga per evento in `.claude/logs/suite-audit.jsonl`, con l'ora al millesimo. |
| OpenTelemetry | `opentelemetry` | `code_review_suite.py` | Con `--otel` la CLI esporta tracce, metriche ed eventi via OTLP. |
| Messages API | | | Esclusa perché dovrei riscrivere il ciclo agentico che l'SDK già fornisce. |
| `ClaudeSDKClient`, `interrupt()`, `set_permission_mode()` | | | Esclusi perché una review è a colpo singolo e la cancellazione del task sostituisce `interrupt()`. |
| `model` e `system_prompt` | | | Esclusi perché modello e prompt stanno nel file `.md` del reviewer. |
| `mcp_servers`, `@tool`, `create_sdk_mcp_server` | | | Esclusi perché MCP è il tema del Giorno 3. |
| `AgentDefinition` | | | Esclusa perché duplicherebbe i subagent del Giorno 1. |
| `can_use_tool` | | | Esclusa perché non vede gli strumenti già approvati; uso un hook. |
| `SystemMessage` e `StreamEvent` | | | Esclusi perché a una corsa batch bastano i blocchi strumento. |
| Handoff e schema gerarchico | | | Esclusi perché i quattro reviewer sono indipendenti. |
| `asyncio.wait` e `TaskGroup` | | | Esclusi perché ho preferito gather con `asyncio.timeout`. |
| Compattazione e `compact_boundary` | | | Esclusa perché il ciclo principale dura due turni e il subagent ha un contesto proprio. |
| Costo dei worker interrotti | | | Escluso perché si recupererebbe solo in parte; il report dichiara che manca. |
| `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` | | | Esclusa perché i reviewer non hanno lo strumento `Agent`. |
| Pipeline a due stadi | | | Esclusa perché provarne il risparmio richiede run reali su più pull request. |
| `TRACEPARENT` dallo script | | | Escluso perché richiede `opentelemetry-sdk`, che non è installato. |
| Langfuse e Helicone | | | Esclusi perché sono servizi esterni a pagamento. |
| LangGraph e OpenCode | | | Esclusi perché richiederebbero di riscrivere i reviewer. |

## Che cosa ho corretto e che cosa ho aggiunto

Ho verificato ogni campo sulla documentazione ufficiale e sul codice di `claude-agent-sdk` 0.2.174, la versione fissata in `requirements-suite.txt`. Le prove girano senza modello, con un `query()` simulato, e si lanciano con `python -m unittest discover -s suite_tests -v`. I test sono passati da 13 a 32; quelli dei difetti B1, B2, B4 e B6 li ho committati prima delle correzioni, quando ancora fallivano (commit `30989ed`).

### gather al posto di wait

La versione consegnata attendeva i worker con un ciclo su `asyncio.wait`, che obbligava a cancellare a mano i task pendenti e non ne leggeva le eccezioni. Ho messo `asyncio.gather(..., return_exceptions=True)` dentro `asyncio.timeout`, perché secondo la documentazione di Python (https://docs.python.org/3/library/asyncio-task.html) allo scadere il timeout cancella gather, che a sua volta cancella i figli e aspetta che si chiudano. Il tetto di spesa lo controlla invece una callback registrata con `add_done_callback`.

### B1. Un worker caduto risultava pulito

Nel codice di partenza `interpreta` e il registro della fine stavano dopo il `try` di `esegui`, quindi un'eccezione sollevata lì lasciava il worker senza errore e senza rilievi. Ho spostato l'interpretazione dentro il `try`, ho aggiunto un `finally` che registra sempre la fine e, dopo gather, trasferisco in `esito.errore` ogni eccezione rimasta nel task. Con `--fail-on`, inoltre, un reviewer che non consegna fa uscire la corsa con 5.

### B2. Le quote dei worker sommavano al tetto

Il riferimento Python (https://code.claude.com/docs/en/agent-sdk/python) avverte che la stima può superare `max_budget_usd` del costo di una risposta. Con quattro quote da 1,25 dollari bastava uno sforamento per worker perché la suite dichiarasse interrotta una corsa già finita. Ho portato le quote a 1,125 dollari, il 90 per cento del tetto diviso per quattro, e lo script dichiara un'interruzione solo se resta un worker da fermare; altrimenti il report mostra un avviso.

### B3. I token del solo ciclo principale

La pagina sul conteggio dei costi (https://code.claude.com/docs/en/agent-sdk/cost-tracking) spiega che `usage` esclude i subagent, mentre `model_usage` li comprende. Poiché il lavoro vero è del subagent, `leggi_consuntivo` ora somma i token di `model_usage` in un solo dizionario. Ho alzato il tetto da 1,5 a 3 milioni, perché il precedente era tarato su circa 53.000 token per worker del solo ciclo principale, e ho aggiunto `--tetto-token`.

### B4, B5 e B7. Il parser del testo e le righe impossibili

Il codice di partenza cercava i rilievi nel testo della risposta, e un `[]` scritto prima li azzerava; il ramo che spiegava un esito d'errore non si raggiungeva mai, perché l'SDK solleva prima `ResultError`. Con l'uscita strutturata il parser e quel ramo sono diventati inutili, e li ho cancellati. `normalizza` ora scarta anche le righe non intere o non positive, come `line: true`.

### B6. Commenti superati

Secondo la pagina sui permessi (https://code.claude.com/docs/en/agent-sdk/permissions), in modalità `dontAsk` una chiamata non approvata viene negata, mentre il vecchio commento diceva che restava appesa; ho quindi impostato `permission_mode="dontAsk"`. Con `setting_sources=None`, inoltre, l'SDK installato carica tutte le fonti, perciò `["project"]` serve a isolare la corsa dalla configurazione personale di chi la lancia. Ho anche sostituito lo strumento `Task` con `Agent`, il nome attuale.

### B8 e B9. README e comando dei test

Secondo la pagina sul conteggio dei costi, `total_cost_usd` è una stima calcolata dal client, che non coincide con l'importo fatturato; ora README e report parlano di costo stimato, e il run storico dichiara che i suoi 211.948 token sono del solo ciclo principale. Poiché pytest non è installato, i test si lanciano con `unittest`.

### Uscita strutturata

Con `output_format={"type": "json_schema", "schema": ...}` la CLI aggiunge lo strumento `StructuredOutput`, valida l'oggetto e, se non è conforme, fa riprovare l'agente; il risultato arriva in `structured_output` (https://code.claude.com/docs/en/agent-sdk/structured-outputs). Ho scritto `SCHEMA_RILIEVI` con gli otto campi della skill `review-findings-format` e dichiaro fallito il worker senza uscita strutturata, anche se il sottotipo è `success`, come la pagina raccomanda.

### Permessi nel codice

Ho aggiunto `guardia`, un hook `PreToolUse` in Python con la regola di `reviewer-guard.mjs`: le due guardie leggono i comandi ammessi dallo stesso file, `.claude/hooks/git-in-lettura.json`, e si provano sugli stessi casi. Ho scelto un hook e non `can_use_tool` perché la callback non viene chiamata per gli strumenti già approvati. La pagina sugli hook (https://code.claude.com/docs/en/agent-sdk/hooks) precisa che l'hook vede anche le chiamate del subagent e che l'SDK lo affianca agli hook di progetto, con il `deny` che prevale. I rifiuti di `permission_denials` finiscono nella sezione «Strumenti negati» del report.

### Osservabilità

La pagina sull'osservabilità (https://code.claude.com/docs/en/agent-sdk/observability) spiega che l'SDK passa alla CLI le variabili di `ClaudeAgentOptions.env`, e ho usato questo canale per far arrivare il correlation ID anche agli hook di progetto. Il registro contiene ora il `session_id` di ogni worker e un evento per ogni `ToolUseBlock`. Con `--otel` la CLI esporta la propria telemetria via OTLP, con gli attributi `suite.correlation_id` e `suite.reviewer`; ho escluso l'esportatore `console`, perché scriverebbe sullo stdout che la CLI usa per parlare con l'SDK.

## Prove che devo eseguire io

Queste prove chiamano il modello e hanno un costo; le lancio da PowerShell nella cartella del repository.

1. Il run completo, che poi committo in `reviews/suite/` come run reale del rifacimento.

   ```powershell
   .venv\Scripts\python.exe code_review_suite.py src/main/java/com/lipari/bank/ --fail-on CRITICAL
   ```

   Mi aspetto quattro reviewer con ✓, la colonna «sessione» valorizzata, token ben oltre i 53.000 di ottobre, un costo per worker sotto 1,125 dollari e avvii entro pochi millisecondi nel registro. Il codice di uscita atteso è 4 se ci sono rilievi CRITICAL, altrimenti 0. Se i token si avvicinano a 750.000 per worker, alzo `TETTO_TOKEN`.

2. Il tetto di tempo.

   ```powershell
   .venv\Scripts\python.exe code_review_suite.py src/main/java/com/lipari/bank/security/ --tetto-secondi 20
   ```

   Mi aspetto il codice di uscita 3, il report con «Corsa interrotta: durata oltre il tetto di 20.0s» e quattro eventi «interrotto» nel registro.

3. La guardia. Dopo il run 1 controllo `.claude/logs/review-audit.log`. Se un reviewer ha tentato un comando vietato, il rifiuto deve comparire anche fra gli «Strumenti negati» del report; in caso contrario annoto che la CLI non riporta i rifiuti degli hook del subagent.

4. OpenTelemetry, solo con un collector OTLP già in ascolto.

   ```powershell
   $env:OTEL_EXPORTER_OTLP_ENDPOINT = "http://localhost:4318"
   $env:OTEL_EXPORTER_OTLP_PROTOCOL = "http/protobuf"
   .venv\Scripts\python.exe code_review_suite.py src/main/java/com/lipari/bank/security/ --otel
   ```

   Nel collector devono arrivare gli span `claude_code.interaction`, `claude_code.llm_request` e `claude_code.tool` con l'attributo `suite.correlation_id` della corsa.

## Domande da interrogazione

| Domanda | Risposta |
|---|---|
| Come fai partire i quattro reviewer insieme? | Creo un task per reviewer e li attendo con `asyncio.gather`; cerco `@corso asyncio-create-task` e `@corso asyncio-gather`. |
| Perché usi `return_exceptions=True`? | Perché un reviewer che cade deve diventare una sezione fallita mentre gli altri consegnano; cerco `@corso asyncio-gather`. |
| Come hai realizzato il tetto di tempo? | Con `asyncio.timeout` attorno a gather, che alla scadenza cancella i worker; cerco `@corso asyncio-timeout`. |
| Dove controlli il tetto di costo? | In una callback chiamata a ogni worker concluso, perché il costo arriva solo nel `ResultMessage` finale; cerco `@corso tetti-budget`. |
| Perché le quote dei worker non sommano al tetto della suite? | Perché l'SDK può superare `max_budget_usd` di una risposta, e il 10 per cento di margine lo assorbe; cerco `@corso budget-worker`. |
| Che differenza c'è fra `usage` e `model_usage`? | Solo `model_usage` conta anche i subagent, che fanno il lavoro vero; cerco `@corso sdk-result-message`. |
| Che cosa garantisce l'uscita strutturata? | La forma dei rilievi e non la loro verità, per cui resta `normalizza`; cerco `@corso output-format`. |
| Perché il presidio è un hook e non `can_use_tool`? | Perché la callback non vede gli strumenti già approvati, mentre l'hook scatta sempre, anche per il subagent; cerco `@corso sdk-hooks`. |
| Che cosa fai se due reviewer danno gravità diverse? | Le conservo entrambe e per il cancello uso la più alta; cerco `@corso gravita-discordanti` e `@corso cancello-merge`. |
| Come ricostruisci una corsa dopo il fatto? | Dal correlation ID, presente nel registro, nel report, nell'ambiente della CLI e in OpenTelemetry; cerco `@corso correlation-id`. |
