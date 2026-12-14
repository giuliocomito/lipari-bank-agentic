# Giorno 2: la Code Review Suite, rifatta dopo il checkpoint

## Che cosa chiede la pagina del Project Work

La pagina del Giorno 2 chiede di passare da un revisore lanciato a mano dalla sessione interattiva a quattro revisori lanciati da uno script Python, in parallelo, sullo stesso bersaglio. I requisiti sono sei. Serve un quarto reviewer, che nel repository è `.claude/agents/security-reviewer.md`. Serve uno script, `code_review_suite.py`, lanciabile da riga di comando, che avvii i quattro worker con `asyncio.gather` e dimostri il parallelismo con gli orari registrati nel log. Serve un report Markdown unico, con i rilievi deduplicati, le gravità discordanti dichiarate e un riepilogo per gravità che una pipeline possa usare come cancello sul merge. Serve un budget su token, tempo e costo che interrompa la corsa quando si supera un tetto. Serve infine un run reale salvato e una sezione «Code Review Suite» nel README.

Il rifacimento parte dal codice consegnato, corregge i difetti trovati nella mappa di partenza e aggiunge quattro funzionalità del corso che mancavano: l'uscita strutturata, il conteggio dei token che comprende i subagent, i permessi scritti nel codice e l'osservabilità collegata alla CLI. Tutte le prove di questo documento si eseguono senza chiamare il modello, con un `query` finto che restituisce messaggi costruiti a mano. Il run reale resta allo studente, con il comando indicato in fondo.

## Ambiente e fonti

Le verifiche usano l'interprete `C:\Users\Giulio Comito\Documents\progetto-di-partenza\.venv\Scripts\python.exe` (Python 3.14), con `claude-agent-sdk` 0.2.174, la versione fissata in `requirements-suite.txt`, e la CLI 2.1.310 inclusa nel pacchetto. Ogni campo usato è stato controllato due volte: sulla documentazione ufficiale e sul codice installato in `site-packages/claude_agent_sdk`, in particolare `types.py` (le classi `ClaudeAgentOptions`, `ResultMessage`, `HookMatcher`, `ModelUsage`) e `_internal/transport/subprocess_cli.py` (la costruzione della riga di comando della CLI e dell'ambiente del processo).

Pagine aperte e lette per questo lavoro:

- https://code.claude.com/docs/en/agent-sdk/structured-outputs
- https://code.claude.com/docs/en/agent-sdk/cost-tracking
- https://code.claude.com/docs/en/agent-sdk/hooks
- https://code.claude.com/docs/en/agent-sdk/permissions
- https://code.claude.com/docs/en/agent-sdk/observability
- https://code.claude.com/docs/en/agent-sdk/python
- https://docs.python.org/3/library/asyncio-task.html

## Mappa funzionalità → codice

I numeri di riga si riferiscono a `code_review_suite.py` dopo il rifacimento (554 righe), salvo dove è indicato un altro file. Le funzionalità seguono i dodici capitoli del quaderno del Giorno 2.

| Funzionalità (capitolo) | Stato | Dove | Come |
|---|---|---|---|
| Ciclo agentico affidato all'SDK (1) | implementata | `esegui`, righe 206-235 | Lo script non gestisce `tool_use` né `tool_result`: la CLI avviata dall'SDK legge i file, esegue `git` e delega al subagent. |
| Messages API, primo livello (2) | assente | | Il ciclo agentico andrebbe riscritto a mano; vedi «Le parti che restano fuori». |
| `query()` e `async for` (2) | implementata | riga 213 | Ogni worker apre una sessione nuova e ne scorre i messaggi come generatore asincrono. |
| `ClaudeSDKClient`, `interrupt()`, `set_permission_mode()` (2) | assente | | La corsa è a colpo singolo; al posto di `interrupt()` si cancella il task (riga 380 e riga 386). |
| `session_id` (2) | implementata | righe 247 e 232, colonna «sessione» del report | Il `session_id` di ogni worker finisce nel log e nel report, quindi la sessione si può ritrovare. `resume` resta inutilizzato. |
| `cwd` (3) | implementata | riga 190 | La cartella dello script: la `.claude/` si trova anche lanciando da altrove. |
| `setting_sources=["project"]` (3) | implementata | riga 193 | Carica subagent, skill, hook e `CLAUDE.md` del progetto e isola la corsa da `~/.claude`. |
| `allowed_tools` (3) | implementata | righe 73-77 | Approva `Agent`, `Read`, `Grep`, `Glob`, `StructuredOutput` e cinque comandi git in lettura. |
| `disallowed_tools` (3) | implementata | riga 79 | Toglie gli strumenti di scrittura dal contesto del ciclo principale. |
| `permission_mode` (3) | implementata | riga 196 | `"dontAsk"`: ogni chiamata non approvata viene negata. |
| `model` e `system_prompt` (3) | assente | | Il modello del revisore sta nel frontmatter (`model: sonnet`), il suo prompt nel corpo del file `.md`. Il ciclo principale del worker si limita a delegare. |
| `max_turns` (4) | implementata | righe 59 e 200 | 15 turni per il ciclo principale. Il `maxTurns` del subagent, cioè il tetto sul lavoro del revisore, va nel frontmatter dei reviewer, che un altro rifacimento sta aggiornando. |
| `max_budget_usd` (4) | implementata | righe 63-67 e 201 | Quota del 90 per cento del tetto della suite, divisa per quattro. |
| `mcp_servers`, `@tool`, `create_sdk_mcp_server` (4) | assente | | La suite non usa server MCP: è il tema del Giorno 3. |
| `agents` con `AgentDefinition` (4) | assente | | I subagent sono i file di `.claude/agents/`, caricati da `setting_sources`. |
| Invocazione esplicita del subagent (4) | implementata | riga 148 | «Usa il subagent {nome}». |
| `can_use_tool` (4) | assente | | Non verrebbe chiamata per gli strumenti già approvati; il presidio è un hook. |
| `hooks` con `HookMatcher` (4) | implementata | righe 156-169 e 197-198 | `guardia`, un hook `PreToolUse` in Python che nega la scrittura e i comandi diversi da git in lettura. |
| `AssistantMessage`, `ToolUseBlock` (5) | implementata | righe 214-218 | Un evento di log per ogni strumento, con l'indicazione se lo usa il subagent. |
| `parent_tool_use_id` (5) | implementata | riga 218 | Distingue gli strumenti del subagent da quelli del ciclo principale. |
| `ResultMessage` (5) | implementata | `leggi_consuntivo`, righe 238-248 | Legge `model_usage`, `total_cost_usd`, `num_turns`, `subtype`, `session_id`, `permission_denials`. |
| `ResultError` (5) | implementata | riga 225 | L'eccezione che l'SDK solleva dopo un esito d'errore diventa `esito.errore`; il consuntivo è già stato letto. |
| `SystemMessage`, `StreamEvent` (5, 9) | assente | | Non servono a una corsa batch; `compact_boundary` è discusso al capitolo 9. |
| Orchestratore con worker (6) | implementata | `suite`, righe 365-398, e `REVIEWERS` | La divisione in quattro è scritta nel codice, non decisa da un modello. |
| Agents-as-tools (6) | implementata | righe 73 e 148 | Il worker delega al revisore con lo strumento `Agent`. |
| Handoff e schema gerarchico (6) | assente | | Non richiesti: i revisori sono indipendenti. |
| `create_task` con i riferimenti conservati (7) | implementata | riga 369 | La lista `compiti` conserva i task. |
| `asyncio.gather(..., return_exceptions=True)` (7) | implementata | riga 387 | Attende i quattro worker; un worker caduto non ferma gli altri. |
| `asyncio.timeout` (7) | implementata | riga 386 | Il tetto di tempo: alla scadenza cancella gather, che cancella i worker. |
| Controllo a ogni worker concluso (7) | implementata | righe 373-383 | `add_done_callback` controlla costo e token e cancella i worker ancora in corso. |
| `asyncio.wait`, `TaskGroup` (7) | assenti | | Vedi «gather o wait». |
| Guasto isolato e `CancelledError` rilanciata (7) | implementata | righe 222-235 e 393-397 | Errore nel worker o fuori dal suo `try`, cancellazione registrata e rilanciata. |
| Parallelismo dimostrato dagli orari (7) | implementata | `Log.evento`, righe 136-143; colonne avvio e fine del report | Ogni evento ha l'ora al millesimo; un test verifica che tutti partano prima che uno finisca. |
| `output_format` e `structured_output` (8) | implementata | righe 83-96, 199, 251-264 | Lo schema dei rilievi passa alla CLI con `--json-schema`; i rilievi arrivano validati. |
| Validazione del senso dei rilievi (8) | implementata | `normalizza`, righe 267-285 | Scarta e conta i rilievi senza gravità nota, file o riga positiva. |
| Doppioni (8) | implementata | `stesso_difetto` e `consolida`, righe 299-352 | Stesso file, stessa riga, reviewer diversi, stesso difetto. |
| Gravità discordanti (8) | implementata | `consolida`, righe 336-349 | Si conservano tutte; per il cancello vale la più alta. |
| Riepilogo per gravità e cancello (8) | implementata | `riepilogo` e righe 542-550 | `--fail-on` esce con 4; con un reviewer che non consegna esce con 5. |
| Budget su due livelli (9) | implementata | righe 54-67, 200-201, 355-398 | Per worker l'SDK, per la suite lo script. |
| Tetto sui token (9) | implementata | righe 56, 355-362, 497 | Somma `model_usage`, subagent compresi; `--tetto-token`. |
| Prompt caching nel consuntivo (9) | implementata | `CHIAVI_TOKEN`, riga 99, e intestazione del report | Token letti e scritti in cache, separati. |
| Compattazione e `compact_boundary` (9) | assente | | Una review dura due turni del ciclo principale: la finestra non si satura. |
| Costo dei worker interrotti (9) | assente | | Il report lo dichiara; vedi «Le parti che restano fuori». |
| Anti-pattern: delega in ciclo, revisore che scrive, uscita libera, nessun tetto (10) | implementata | frontmatter dei reviewer senza `Agent`; righe 79, 156-169, 196, 199, 200-201 | Ogni anti-pattern ha un presidio nel codice. |
| Fuga di contesto (10) | implementata | `richiesta`, righe 146-153 | Al revisore passano solo il suo nome e il bersaglio. |
| `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` (10) | assente | | I revisori non hanno lo strumento `Agent`, quindi non possono delegare. |
| Pipeline a due stadi (10) | assente | | Vedi «Le parti che restano fuori». |
| Correlation ID (11) | implementata | righe 504, 174 e 139-140 | UUID della corsa nel log, nel report e nel processo della CLI come `SUITE_CORRELATION_ID`. |
| Log strutturato JSONL (11) | implementata | `Log`, righe 128-143 | Una riga per evento in `.claude/logs/suite-audit.jsonl`. |
| OpenTelemetry (11) | implementata su richiesta | `ambiente`, righe 172-185; `--otel`, riga 499 | La CLI esporta via OTLP, con correlation ID e reviewer fra gli attributi di risorsa. |
| `TRACEPARENT` dall'applicazione (11) | assente | | Richiede `opentelemetry-sdk`, non installato. |
| Langfuse e Helicone (11) | assente | | Servizi esterni a pagamento. |
| LangGraph e OpenCode (12) | assente | | Percorsi alternativi del corso; vedi «Le parti che restano fuori». |

## gather o wait: la scelta per l'attesa dei worker

Un task, in `asyncio`, è una coroutine che l'event loop esegue in modo concorrente con le altre; `asyncio.create_task` lo crea e lo avvia. Per far lavorare insieme i quattro revisori bastano quattro task, ma l'orchestratore deve anche saperli attendere, fermarli allo scadere del tempo e fermarli quando la spesa supera il tetto.

La documentazione di Python descrive tre comportamenti di `gather` che contano qui. Con `return_exceptions=True` le eccezioni dei task diventano risultati e non interrompono l'attesa; se un task figlio viene cancellato, gather non viene cancellato; se invece si cancella gather, vengono cancellati tutti i figli non ancora conclusi, e gather termina solo quando hanno finito di chiudersi. La stessa pagina spiega che `asyncio.timeout` cancella il task corrente alla scadenza e trasforma la cancellazione in `TimeoutError`. Mettendo gather dentro `asyncio.timeout` (righe 385-389) si ottiene quindi il tetto di tempo con la cancellazione dei worker, senza un ciclo scritto a mano: allo scadere il timeout cancella l'attesa, gather cancella i quattro worker, ciascuno registra «interrotto» e rilancia la cancellazione, e solo allora lo script prosegue. Il test `test_il_tetto_di_tempo_ferma_i_worker` lo verifica contando quattro eventi «interrotto» nel log.

Gather da solo sarebbe insufficiente in due punti. Il primo è il tempo: gather non ha un parametro di timeout, e senza `asyncio.timeout` aspetterebbe il worker più lento senza limite. Il secondo è il costo: gather restituisce i risultati solo quando tutti hanno finito, mentre il tetto di spesa va controllato ogni volta che un worker consegna il suo consuntivo, per fermare quelli ancora in corso. Questo punto di controllo lo fornisce `add_done_callback` (righe 373-383), che l'event loop chiama a ogni task concluso. La versione precedente usava un ciclo con `asyncio.wait(return_when=FIRST_COMPLETED)`, che ottiene lo stesso risultato ma richiede di ricalcolare a ogni giro il tempo restante e di cancellare e attendere a mano i pendenti; inoltre `wait` non legge le eccezioni dei task, ed è da lì che nasceva il difetto B1. La forma con gather ha la stessa lunghezza, usa lo strumento che la pagina nomina e raccoglie da sé ogni eccezione.

## Le correzioni

### B1. Un worker che cadeva fuori dal `try` risultava pulito

Il concetto del corso è la tenuta ai guasti: un worker che fallisce deve diventare una sezione «non completata» del report, mentre gli altri consegnano. Nel codice di partenza le chiamate a `interpreta` e al log finale stavano dopo il blocco `try` di `esegui`. Un'eccezione sollevata lì, per esempio un `OSError` sul file JSONL bloccato da un altro processo, terminava il task senza che `asyncio.wait` la leggesse mai; l'`Esito` restava con `errore=None` e zero rilievi, il report mostrava il revisore come riuscito e il cancello `--fail-on` lasciava passare la corsa. Era il difetto più grave, perché produceva un falso «nessun difetto».

La correzione ha due parti. In `esegui` l'interpretazione del risultato è dentro il `try`, e un blocco `finally` (riga 227) registra sempre la fine del worker. In `suite`, dopo gather, ogni task che si è chiuso con un'eccezione non ancora registrata la trasferisce in `esito.errore` (righe 393-397), così anche un guasto nel `finally` stesso viene visto. Poiché un reviewer che non consegna lascia un buco nella review, con `--fail-on` la corsa ora esce con il codice 5 (riga 549): una sezione mancante non vale come «nessun rilievo».

Le prove sono tre test. `test_b1_eccezione_fuori_dal_try_rende_il_worker_fallito` sostituisce `interpreta` con una funzione che solleva `ValueError` e si aspetta quattro worker falliti con la fine registrata; sul codice di partenza falliva con `errore=None`. `test_b1_anche_il_log_che_cade_rende_il_worker_fallito` fa sollevare `OSError` al log della fine. `test_un_reviewer_che_non_consegna_blocca_il_cancello` lancia `main()` e si aspetta il codice 5.

### B2. Le quote dei worker sommavano esattamente al tetto

Il budget si imposta su due livelli: per ogni worker lo fa rispettare l'SDK con `max_budget_usd`, per la suite lo fa rispettare lo script, perché i worker non si vedono fra loro. La documentazione del riferimento Python avverte che la stima del costo può superare `max_budget_usd` e raccomanda di lasciare un margine. Con quattro quote da 1,25 dollari, la somma coincideva con il tetto di 5 dollari della suite: bastava che ogni worker sforasse di una risposta perché lo script dichiarasse interrotta una corsa già finita, scrivesse nel report che i reviewer in corso erano stati fermati (falso) e uscisse con 3, scavalcando il cancello.

La correzione agisce su due fronti. Le quote sono il 90 per cento del tetto diviso per quattro, cioè 1,125 dollari (righe 63-67). Il margine di 0,50 dollari copre quattro sforamenti di una risposta ciascuno: una risposta del revisore con un contesto di qualche decina di migliaia di token costa pochi centesimi, quindi il margine è largo anche con un modello più caro. Inoltre lo script dichiara un'interruzione solo se c'è ancora un worker da fermare (riga 377); un tetto superato quando tutti hanno finito diventa un avviso nel report, «Tetto superato a corsa conclusa», e il cancello resta valido.

`test_b2_sforamento_di_una_risposta_non_interrompe_una_corsa_finita` fa spendere a ogni worker il 102 per cento della propria quota: sul codice di partenza otteneva «costo 5.10 USD oltre il tetto di 5.00», ora nessuna interruzione. `test_b2_tetto_superato_a_corsa_finita_non_ferma_nessuno` verifica l'avviso e `test_i_tetti_dei_worker_sommati_lasciano_un_margine` la somma delle quote.

### B3. Il tetto sui token misurava solo il ciclo principale

Il campo `usage` del `ResultMessage` conta soltanto il ciclo principale; la pagina sul conteggio dei costi lo dice in una tabella: `usage` esclude i subagent, mentre `total_cost_usd` e `model_usage` li comprendono. Nella suite il ciclo principale si limita a delegare, e il lavoro vero lo fa il revisore, cioè il subagent: il tetto sui token misurava quindi la parte meno significativa. Ora `leggi_consuntivo` somma i token di `model_usage` su tutti i modelli usati (righe 238-248), con le chiavi `inputTokens`, `outputTokens`, `cacheReadInputTokens` e `cacheCreationInputTokens` che il pacchetto installato dichiara nel tipo `ModelUsage`. Il tetto predefinito passa da 1,5 a 3 milioni, perché il valore precedente era stato tarato su circa 53.000 token per worker del solo ciclo principale, e il conto completo è necessariamente più alto; va ricalibrato dopo il primo run reale. Le prove sono `test_model_usage_somma_i_modelli` e `test_il_tetto_sui_token_conta_i_subagent_e_ferma_i_lenti`, in cui `usage` è minuscolo e `model_usage` supera il tetto.

### B4 e B7. Il parser del testo

Il codice di partenza cercava l'array dei rilievi nel testo della risposta: prima un blocco ```` ```json ````, poi qualunque `[`. Se il testo conteneva un `[]` prima dei rilievi, la funzione restituiva la lista vuota e il worker risultava pulito. Il ramo che spiegava un esito d'errore dell'SDK, inoltre, non si raggiungeva mai, perché con un sottotipo d'errore l'SDK solleva `ResultError` prima. Entrambi i difetti spariscono con l'uscita strutturata, descritta più avanti: la funzione `primo_array_json` è stata cancellata. `test_b4_un_array_vuoto_nel_testo_non_azzera_i_rilievi` passa un testo con `[]` e l'uscita strutturata con un rilievo: sul codice di partenza contava zero rilievi, ora uno.

### B5. Righe impossibili

Uno schema controlla la forma di un dato e non può controllarne il senso; per questo `normalizza` resta anche con l'uscita strutturata. Accettava però `line: true`, che Python converte in 1, e righe negative. Ora una riga deve essere un intero positivo (riga 275). Lo prova `test_b5_righe_impossibili_vengono_scartate`.

### B6. Commenti superati

Due commenti ripetevano il materiale del corso invece della documentazione attuale. Il primo diceva che, senza lo strumento di delega fra gli approvati, la query «resta appesa» in attesa di un permesso. La pagina sui permessi descrive invece una valutazione in sei passi (hook, regole di divieto, regole di richiesta, modalità, regole di approvazione, callback) e precisa che in modalità `dontAsk` ogni chiamata che chiederebbe un permesso viene negata. Il codice ora imposta `permission_mode="dontAsk"` (riga 196) e il commento lo dice. Il secondo commento diceva che senza `setting_sources` la cartella `.claude/` non viene letta; il codice dell'SDK installato dice il contrario, perché con il valore `None` non passa alcun flag e la CLI carica tutte le fonti. `["project"]` serve dunque a isolare la corsa dalla configurazione personale di chi la lancia (riga 191). `test_b6_le_opzioni_dicono_cio_che_dicono_i_commenti` costruisce, senza avviarla, la riga di comando con cui l'SDK lancerebbe la CLI e verifica entrambe le affermazioni; sul codice di partenza falliva perché `--permission-mode` mancava.

### B8 e B9. README e comando dei test

Il README presentava il costo come certo («Il conto non si stima») e il totale dei token come completo. La pagina sul conteggio dei costi avverte che `total_cost_usd` e `costUSD` sono stime calcolate dal client con un listino incluso nel pacchetto, utili per un budget approssimato e non per la fatturazione. La sezione del README e il report ora parlano di costo stimato dal client e di token con i subagent, e il run storico dichiara che i suoi 211.948 token sono del solo ciclo principale. Quanto al comando dei test, pytest non è installato nella venv: README, test e questo documento usano `python -m unittest discover -s suite_tests -v`.

## I miglioramenti

### A. Uscita strutturata

Un agente restituisce di norma testo libero, che va bene per una persona e male per un programma. L'uscita strutturata chiede all'agente di consegnare un oggetto conforme a uno schema JSON, cioè a una descrizione formale dei campi ammessi e dei loro tipi. La pagina sulle uscite strutturate spiega che in Python si passa l'opzione `output_format={"type": "json_schema", "schema": ...}`, che la CLI aggiunge alla sessione uno strumento chiamato `StructuredOutput` con cui l'agente consegna la risposta, che lo schema è validato secondo JSON Schema draft-07 e che, se l'oggetto non è conforme, l'agente viene invitato a riprovare; il risultato arriva nel campo `structured_output` del `ResultMessage`. Se i tentativi si esauriscono, il sottotipo è `error_max_structured_output_retries`. La pagina raccomanda anche di trattare come fallimento un risultato con `is_error` vero o senza `structured_output`, anche se il sottotipo è `success`.

Nel codice lo schema `SCHEMA_RILIEVI` (righe 83-96) riprende gli otto campi della skill `review-findings-format`, con la gravità limitata ai quattro valori ammessi e la riga intera e positiva. `opzioni` lo passa alla CLI (riga 199), che lo riceve come `--json-schema`; `StructuredOutput` è fra gli strumenti approvati perché con `dontAsk` nulla resti in attesa di un permesso. `interpreta` (righe 251-264) legge `structured_output` e dichiara fallito il worker se manca. Il prompt della richiesta chiede di consegnare i rilievi del subagent nell'uscita strutturata. Le prove sono `test_i_rilievi_si_leggono_da_structured_output`, `test_success_senza_structured_output_fa_fallire_il_worker` e `test_lo_schema_passa_alla_cli_con_le_gravita_ammesse`, che controlla l'`enum` delle gravità e lo schema effettivamente scritto nella riga di comando della CLI.

### B. Budget corretto

Il miglioramento raccoglie le correzioni B2 e B3 e aggiunge l'opzione `--tetto-token` (riga 497), che si affianca a `--tetto-secondi` e `--tetto-costo`. Il consumo totale del report è un dizionario con i quattro tipi di token, sommato su tutti i worker, al posto dei quattro campi separati e della proprietà che li ricomponeva. `test_tetto_token_da_riga_di_comando` lancia `main()` con `--tetto-token 100`: i tre worker veloci superano il tetto, il quarto viene fermato e la corsa esce con 3.

### C. Permessi nel codice

Il corso presenta tre strumenti per decidere che cosa un agente può fare: le regole di approvazione e di divieto (`allowed_tools`, `disallowed_tools`), la modalità dei permessi (`permission_mode`) e il codice dell'applicazione, cioè gli hook e la callback `can_use_tool`. Un hook `PreToolUse` è una funzione che la CLI chiama prima di eseguire uno strumento e che può negarlo. La pagina sugli hook mostra come passarlo in Python: `hooks={"PreToolUse": [HookMatcher(matcher=..., hooks=[callback])]}`, con una callback asincrona che riceve i dati dell'evento, l'identificativo della chiamata e un contesto, e che nega restituendo `hookSpecificOutput` con `permissionDecision: "deny"` e un motivo. La stessa pagina precisa che `agent_id` e `agent_type` sono valorizzati quando l'hook scatta dentro un subagent, quindi la callback vede anche le chiamate del revisore. La pagina sui permessi spiega perché qui serve un hook e non `can_use_tool`: gli strumenti già approvati da una regola non arrivano mai alla callback, mentre un hook scatta per tutti, e un suo `deny` vale in ogni modalità.

`guardia` (righe 156-169) applica in Python la regola di `reviewer-guard.mjs`: in Bash solo `git diff`, `log`, `show`, `status` e `blame`, senza caratteri che concatenino comandi, e nessuno strumento di scrittura. `opzioni` la registra per gli strumenti `Bash|Edit|Write|MultiEdit|NotebookEdit` (righe 197-198) e imposta `permission_mode="dontAsk"`. `leggi_consuntivo` copia `permission_denials` nell'`Esito` (riga 248), il report ne conta i rifiuti per worker e li elenca in una sezione propria.

Il rapporto con l'hook di progetto è il seguente. `setting_sources=["project"]` carica `.claude/settings.json`, quindi anche `reviewer-guard.mjs` e `review-audit.mjs` restano attivi nella corsa; la pagina sugli hook dice che l'SDK raccoglie sia le callback passate in `options.hooks` sia gli hook a comando dei file di impostazioni delle fonti abilitate. I due presìdi convivono e, quando le decisioni divergono, il `deny` prevale su ogni altra decisione. L'hook di progetto resta necessario per le sessioni interattive, dove lo script Python non c'è; l'hook in Python protegge la corsa anche se qualcuno modifica o rinomina il file di progetto, ed è codice che si prova con un test in pochi millisecondi. Un altro rifacimento sta aggiornando gli hook di `.claude/` e il `maxTurns` dei reviewer, che questo lavoro non tocca.

Le prove sono `test_la_guardia_nega_scrittura_e_comandi_non_git`, `test_la_guardia_lascia_passare_git_in_lettura`, `test_le_opzioni_portano_hook_e_permission_mode` e `test_corsa_completa_con_cancello`, in cui un `permission_denials` finto compare nel JSON e nel Markdown del report. Resta da verificare nel run reale se la CLI riporta in `permission_denials` anche i rifiuti decisi dagli hook e quelli avvenuti dentro il subagent.

### D. Osservabilità

L'osservabilità è la capacità di ricostruire che cosa è successo in una corsa a partire dai dati che essa lascia. Il presupposto è il correlation ID, un identificativo unico della corsa scritto in ogni traccia. Prima del rifacimento il correlation ID stava nel log e nel nome del report, ma non arrivava alla CLI, quindi il log degli hook di progetto non si poteva collegare alla corsa. La pagina sull'osservabilità spiega che l'SDK passa al processo della CLI le variabili di `ClaudeAgentOptions.env`, unite a quelle ereditate; `ambiente` (righe 172-185) vi aggiunge `SUITE_CORRELATION_ID` e `SUITE_REVIEWER`, che anche gli hook di progetto ricevono, perché sono processi figli della CLI.

Il log registra inoltre il `session_id` di ogni worker alla fine (riga 232) e un evento per ogni `ToolUseBlock` (righe 214-218), con il nome dello strumento, l'identificativo del blocco e l'indicazione se a usarlo è il subagent, riconoscibile da `parent_tool_use_id`. Si ottiene così il battito di avanzamento di cui parla il capitolo 5: dal log si vede quando ciascun revisore delega e quali file legge.

Per OpenTelemetry la stessa pagina chiarisce che l'SDK non produce telemetria propria: la produce la CLI, che esporta da sé tracce, metriche ed eventi quando trova `CLAUDE_CODE_ENABLE_TELEMETRY=1` e un esportatore per ciascun segnale; le tracce, in beta, richiedono anche `CLAUDE_CODE_ENHANCED_TELEMETRY_BETA=1`. L'esportatore `console` è vietato, perché scriverebbe sullo stdout che la CLI usa per i messaggi verso l'SDK. Con `--otel` lo script passa queste variabili con esportatore `otlp`, il nome del servizio e gli attributi di risorsa `suite.correlation_id` e `suite.reviewer`, così ogni span e ogni metrica si filtra per corsa e per revisore; l'indirizzo del collector si imposta nella shell con `OTEL_EXPORTER_OTLP_ENDPOINT`. Non è stato installato nulla, perché non serve: `opentelemetry-api` da sola non basta a far nascere uno span attivo nello script, e senza uno span attivo l'SDK non inietta `TRACEPARENT`, come si legge in `subprocess_cli.py`. Collegare la traccia della CLI a una traccia dello script richiederebbe `opentelemetry-sdk`, che non c'è.

Le prove sono `test_il_correlation_id_arriva_alla_cli`, `test_otel_accende_la_telemetria_della_cli` (che controlla anche l'assenza di `console`) e `test_ogni_strumento_usato_e_la_sessione_finiscono_nel_log`, che legge le righe JSONL prodotte da un `AssistantMessage` del ciclo principale, da uno del subagent e da un `ResultMessage` con `session_id`.

## La semplificazione

Il nucleo da spiegare all'interrogazione è fatto di `esegui` (30 righe), `suite` (34) e `consolida` (38), cioè 102 righe; con le funzioni che essi chiamano direttamente (`opzioni`, `leggi_consuntivo`, `interpreta`, `normalizza`, `stesso_difetto`, `oltre_tetto`) si arriva a 184. Nel codice di partenza le stesse tre funzioni erano 115 righe, con un parser del testo da 19 righe e quattro campi di token ricomposti in tre punti diversi. Il file complessivo è passato da 493 a 554 righe perché contiene quattro funzionalità nuove (schema, guardia, ambiente per la CLI, opzioni esplicite); ciò che si è tolto è `primo_array_json`, il ramo morto di `interpreta`, il ciclo con `asyncio.wait`, i quattro campi dei token e lo strumento `Task`, che la CLI attuale chiama `Agent`. `rendi_markdown` è rimasta nello stesso file, perché un modulo nuovo non rientrava fra i file da toccare: è pura formattazione e non fa parte del nucleo.

## Le parti che restano fuori

Ogni capitolo del quaderno ha una parte che il codice non realizza. Per ciascuna conviene saper dire perché manca e come la si spiegherebbe.

La Messages API (capitolo 2) è il primo livello: una richiesta HTTP con i messaggi e le definizioni degli strumenti, a cui il modello risponde eventualmente con un blocco `tool_use` che il programma deve eseguire e restituire. Usarla qui vorrebbe dire riscrivere il ciclo agentico, la lettura dei file e la delega ai subagent, cioè ciò che l'SDK fornisce già. All'interrogazione la si spiega come il livello sotto `query()`, utile quando si vuole il controllo completo di ogni turno. Allo stesso capitolo appartiene `ClaudeSDKClient`, la sessione con più scambi, `interrupt()` e `set_permission_mode()`: una review è un compito a colpo singolo, e la cancellazione del task sostituisce `interrupt()`.

I server MCP nel codice (capitolo 4), con `mcp_servers`, `@tool` e `create_sdk_mcp_server`, servono quando l'agente deve chiamare strumenti propri; i revisori leggono solo file e `git`, e MCP è il tema del Giorno 3. `AgentDefinition` permetterebbe di definire i subagent nel codice invece che nei file `.md`, ma duplicherebbe il Giorno 1, che la suite riusa senza modifiche.

`SystemMessage` e `StreamEvent` (capitolo 5) servono a chi mostra l'avanzamento in tempo reale o vuole il testo carattere per carattere; per una corsa batch bastano i blocchi strumento. Handoff e schema gerarchico (capitolo 6) servono quando un agente deve passare il controllo a un altro o coordinare più livelli; i quattro revisori sono indipendenti, quindi basta l'orchestratore con worker.

Al capitolo 9 restano fuori la gestione della compattazione e il recupero del costo dei worker interrotti. La compattazione riassume la parte vecchia della conversazione quando la finestra si riempie; il ciclo principale di un worker dura due turni e il subagent lavora in un contesto proprio, quindi il problema non si presenta. Il costo dei worker interrotti si potrebbe ricostruire sommando `AssistantMessage.usage` una volta per `message_id`, ma la pagina sul conteggio dei costi avverte che così si recuperano solo i token di input e di cache del ciclo principale, e né i subagent né il costo in dollari: il numero sarebbe parziale proprio dove conta. Il report dichiara quindi che il costo dei worker fermati non è stato riportato.

La pipeline a due stadi (capitolo 10) mette davanti alla revisione un triage con un modello economico, che decide quali pull request meritano il secondo stadio. Si realizzerebbe con una prima `query` con un modello piccolo e `max_turns=1`, ma dimostrarne il risparmio richiede run reali a pagamento su più pull request. All'interrogazione si porta il conto: con un triage da 0,005 dollari, una revisione da 0,18 e il 40 per cento delle pull request che passa, il costo medio è 0,005 + 0,40 × 0,18 ≈ 0,077 dollari, con un risparmio di circa il 57 per cento; la pipeline conviene finché la quota che passa resta sotto 1 − c1/c2, e va misurata anche sui difetti gravi che il triage lascia cadere.

Fra gli strumenti di osservabilità (capitolo 11) restano fuori Langfuse e Helicone, piattaforme esterne con un abbonamento, e la propagazione di `TRACEPARENT` dallo script, che richiede `opentelemetry-sdk`. Si spiegano come il secondo e il terzo livello del capitolo: Langfuse riceve gli span OpenTelemetry e li mostra come un albero di chiamate, Helicone registra le richieste facendo da proxy, e `TRACEPARENT` rende lo span della CLI figlio di quello dell'applicazione. Manca anche il tasso di esiti con errore come numero; il report elenca le sezioni fallite e il JSON permette di calcolarlo.

LangGraph e OpenCode (capitolo 12) sono percorsi alternativi. LangGraph descrive un agente come un grafo di nodi e stati, con esecuzione durevole e più fornitori di modelli, e richiederebbe di riscrivere i revisori, che oggi la suite riusa grazie a `setting_sources`. OpenCode rifà il Giorno 2 lanciando `opencode run --agent <revisore> --format json` come sottoprocesso e sommando token e costo degli eventi `step_finish`; non ha un equivalente di `max_budget_usd`, quindi il tetto di spesa dovrebbe farlo rispettare lo script terminando il processo. All'interrogazione la domanda tipica è se a un cliente con LangChain in produzione convenga passare all'SDK: si risponde con le domande da fare (quanto codice dipende da LangChain, quanti fornitori si usano, quanto pesano i flussi lunghi), con i compromessi e con un pilota misurabile.

## Prove eseguite

Tutte le prove sono state lanciate dalla cartella `C:\Users\Giulio Comito\Documents\lipari-bank-agentic-wt\g2` con l'interprete della venv indicata sopra.

- `python -m unittest discover -s suite_tests -v`: 32 test, tutti superati, in circa tre secondi. Prima del rifacimento i test erano 13; i quattro test di riproduzione dei difetti B1, B2, B4 e B6 sono stati scritti e committati prima delle correzioni e fallivano tutti sul codice di partenza (commit `30989ed`).
- `python code_review_suite.py --help`: stampa le opzioni, comprese `--tetto-token` e `--otel` (lo verifica anche `test_help`).
- Una corsa completa di `main()` con un `query` finto iniettato e la radice deviata su una cartella temporanea: report Markdown e JSON scritti, log JSONL con gli eventi «strumento», codice di uscita 4 con `--fail-on HIGH`. Gli stessi passi sono automatizzati in `RigaDiComando.test_corsa_completa_con_cancello`.

## Prove da eseguire dallo studente

Queste prove chiamano il modello e costano denaro: vanno lanciate a mano, da PowerShell, nella cartella del repository.

1. Il run completo.

   ```powershell
   & "C:\Users\Giulio Comito\Documents\progetto-di-partenza\.venv\Scripts\python.exe" code_review_suite.py src/main/java/com/lipari/bank/ --fail-on CRITICAL
   ```

   Nel report `reviews/suite/report-<data>-<id>.md` si controllano quattro reviewer con ✓, la colonna «sessione» valorizzata, la colonna «token» con valori molto più alti dei circa 53.000 del run di ottobre (ora comprendono i subagent), il costo stimato per worker sotto 1,125 dollari, nessuna sezione fallita e, se compare, la sezione «Strumenti negati». Nel log `.claude/logs/suite-audit.jsonl` si filtrano le righe del correlation ID: gli eventi «avvio» dei quattro worker devono cadere entro pochi millisecondi, ogni worker deve avere un evento «strumento» con `nome=Agent` e `subagent=false`, e la riga «fine» deve riportare il `session_id`. Se compaiono eventi `Read` o `Grep` con `subagent=true`, la CLI inoltra anche i blocchi strumento del subagent. Il codice di uscita atteso è 4 se ci sono rilievi CRITICAL, altrimenti 0. Se la colonna dei token si avvicina a 750.000 per worker, conviene alzare `TETTO_TOKEN`. Il report e il JSON vanno poi committati in `reviews/suite/` come run reale del rifacimento.

2. Il tetto di tempo con gather.

   ```powershell
   & "C:\Users\Giulio Comito\Documents\progetto-di-partenza\.venv\Scripts\python.exe" code_review_suite.py src/main/java/com/lipari/bank/security/ --tetto-secondi 20
   ```

   Il risultato atteso è il codice di uscita 3 (`$LASTEXITCODE`), il report con «Run interrotto: durata oltre il tetto di 20.0s» e quattro eventi «interrotto» nel log, prima dell'evento «tetto superato» della suite.

3. La guardia sul campo. Dopo il run 1, in `.claude/logs/review-audit.log` le righe scritte durante la corsa mostrano gli strumenti dei revisori; se un revisore ha tentato un comando vietato, il rifiuto compare sia lì sia nella sezione «Strumenti negati» del report. Se la sezione non compare mai nemmeno a fronte di un `BLOCKED` nel log di progetto, la CLI non riporta in `permission_denials` i rifiuti degli hook del subagent, e lo si annota. Nella versione di `review-audit.mjs` presente su questo branch l'elenco dei revisori non comprende `security-reviewer`, quindi i suoi strumenti non compaiono in quel log; la correzione spetta al rifacimento degli hook.

4. OpenTelemetry, facoltativo, solo con un collector OTLP già in ascolto.

   ```powershell
   $env:OTEL_EXPORTER_OTLP_ENDPOINT = "http://localhost:4318"
   $env:OTEL_EXPORTER_OTLP_PROTOCOL = "http/protobuf"
   & "C:\Users\Giulio Comito\Documents\progetto-di-partenza\.venv\Scripts\python.exe" code_review_suite.py src/main/java/com/lipari/bank/security/ --otel
   ```

   Nel collector devono arrivare span `claude_code.interaction`, `claude_code.llm_request` e `claude_code.tool` con l'attributo di risorsa `suite.correlation_id` uguale al correlation ID stampato dallo script.

## Dieci domande da colloquio

| Domanda | Risposta breve |
|---|---|
| Perché la suite usa `asyncio.gather` con `return_exceptions=True`? | Perché un revisore che solleva deve diventare una sezione fallita mentre gli altri consegnano; con `False` la prima eccezione arriverebbe al chiamante e gli altri continuerebbero a girare senza che nessuno ne raccolga i risultati. |
| Come si ottiene il tetto di tempo con gather? | Con `asyncio.timeout` attorno a gather: alla scadenza cancella l'attesa, gather cancella i worker e aspetta che si chiudano, e lo script riceve `TimeoutError`. |
| Dove si controlla il tetto di costo, e perché lì? | In una callback registrata con `add_done_callback`, a ogni worker concluso, perché il costo arriva solo nel `ResultMessage` finale di ciascun worker. |
| Perché le quote dei worker non sommano al tetto della suite? | Perché `max_budget_usd` può essere superato del costo di una risposta; il 10 per cento di margine assorbe quattro sforamenti. |
| Che differenza c'è fra `usage` e `model_usage`? | `usage` conta solo il ciclo principale, `model_usage` anche i subagent, divisi per modello; nella suite il lavoro vero è del subagent. |
| Il costo nel report è quello fatturato? | No: `total_cost_usd` è una stima calcolata dal client con il listino del pacchetto, utile per il budget e non per la fatturazione. |
| Che cosa garantisce `output_format`, e che cosa no? | Garantisce che i rilievi abbiano la forma dello schema, perché la CLI valida e fa riprovare il modello; non garantisce che file e riga siano veri, per questo resta `normalizza`. |
| Perché il presidio sulla scrittura è un hook e non `can_use_tool`? | Perché la callback non viene chiamata per gli strumenti già approvati, mentre un hook `PreToolUse` scatta per ogni chiamata, anche del subagent, e il suo `deny` prevale. |
| A che cosa serve `setting_sources=["project"]` se il valore predefinito carica già la `.claude/`? | A isolare la corsa: con `None` la CLI caricherebbe anche la configurazione personale di chi la lancia. |
| Come si ricostruisce una corsa dopo il fatto? | Dal correlation ID, che sta nel log JSONL, nel nome del report, nell'ambiente della CLI e negli attributi OpenTelemetry; dal log si leggono orari, strumenti usati e `session_id` di ogni worker. |
