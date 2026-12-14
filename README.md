# LipariBank: reviewer, orchestrazione e server MCP con Claude Code

Questo repository raccoglie il Project Work che ho svolto per il bootcamp «AI Agentic con Claude Code & Open Code» di Lipari. Il punto di partenza è il LipariBank fornito dal corso, un backend REST in Spring Boot 3.3 e Java 21 con tre sole entità: `Customer`, `Account` e `Movement`. Il codice Java è rimasto quello del corso, perché il bootcamp non chiede di modificarlo: serve da bersaglio per gli agenti che ho costruito nelle tre giornate.

Il lavoro è diviso in tre fasi, una per giornata:

| Fase | Che cosa ho costruito | Dove si trova | Sezione |
|---|---|---|---|
| Giorno 1 | Quattro reviewer con perimetri separati, una skill per il formato dei rilievi, permessi e hook che impediscono ai reviewer di scrivere | `.claude/`, `CLAUDE.md` | [Claude Code Assets](#claude-code-assets) |
| Giorno 2 | Uno script che lancia i quattro reviewer in parallelo con il Claude Agent SDK, con tetti di tempo, costo e token e un report unico | `code_review_suite.py` | [Code Review Suite](#code-review-suite) |
| Giorno 3 | Un server MCP in sola lettura che dà ai reviewer saldi, movimenti e simulazioni reali, insieme al testo delle policy | `finbank-mcp/`, `.mcp.json` | [MCP Server](#mcp-server--fase-3) |

A novembre ho consegnato una prima versione, che corrisponde all'etichetta `v1.0-mcp`. Dopo il checkpoint ho rifatto le tre fasi: ho corretto i difetti che avevo trovato e ho aggiunto le funzionalità del corso che mancavano. Le versioni rifatte corrispondono alle etichette `g1`, `g2` e `g3`. Per ogni giornata il documento `docs/giorno-N.md` collega le funzionalità spiegate nel corso al punto del codice in cui le ho implementate.

## Come trovare una funzionalità nel codice

Ho segnato ogni punto del codice che implementa una funzionalità del corso con un commento `@corso <etichetta>`, per esempio `@corso asyncio-gather` oppure `@corso hook-pretooluse`. Per trovarla basta cercare l'etichetta in VS Code con Ctrl+Maiusc+F. In alternativa si può usare lo script che genera l'indice completo:

```powershell
python scripts/indice_corso.py            # tutte le funzionalità, giorno per giorno, con file e riga
python scripts/indice_corso.py gather     # solo quelle che contengono «gather»
python scripts/indice_corso.py --verifica # segnala etichette sconosciute o rimaste senza posizione
```

I file JSON non ammettono commenti, e nei file Markdown dei reviewer i commenti finirebbero nel prompt. Per questi file lo script trova la riga con una ricerca testuale, che ho definito al suo interno. L'indice si ricava sempre dal codice, quindi resta valido anche dopo una modifica.

## Prerequisiti

Il backend richiede Docker e Java 21; Maven non serve, perché il progetto include il wrapper. Gli script del Giorno 2 e del Giorno 3 richiedono Python 3.11 o successivo e un ambiente virtuale nella radice del repository, che `.mcp.json` si aspetta in `.venv`:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-suite.txt -r finbank-mcp/requirements.txt
```

Le prove automatiche non chiamano il modello e non richiedono il backend:

```powershell
node .claude/hooks/prova-presidi.mjs                          # presidi del Giorno 1
.venv\Scripts\python -m unittest discover -s suite_tests      # orchestratore del Giorno 2
.venv\Scripts\python -m unittest discover -s finbank-mcp/tests # server MCP del Giorno 3
```

## Avviare il backend

```bash
docker compose up -d       # MySQL 8 sulla porta 3306, con volume persistente
./mvnw spring-boot:run     # l'applicazione sulla porta 8080
curl -s localhost:8080/actuator/health   # risponde {"status":"UP"}
```

Al primo avvio Liquibase crea lo schema e i dati di esempio: due clienti, due conti con 1000,00 e 500,00 euro e due utenti, `alice` / `alice123` e `bob` / `bob123`. Tutti gli endpoint, tranne `/api/auth/**` e `/actuator/**`, richiedono un token, che si ottiene con il login:

```bash
TOKEN=$(curl -s -X POST localhost:8080/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"alice123"}' \
  | sed -E 's/.*"token":"([^"]+)".*/\1/')

curl -s -X POST localhost:8080/api/movements/transfer \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"fromAccountId":1,"toAccountId":2,"amount":100.00,"description":"prova"}'
```

| Metodo e percorso | Funzione | Token |
|---|---|:-:|
| `POST /api/auth/login` | restituisce un JWT a partire da username e password | no |
| `POST /api/movements/transfer` | trasferisce un importo fra due conti e registra i movimenti | sì |
| `GET /api/movements?accountId=1` | restituisce i movimenti di un conto, dal più recente | sì |
| `GET /api/accounts/{id}` | restituisce un conto | sì |
| `GET /api/accounts/with-movements` | restituisce tutti i conti con i rispettivi movimenti | sì |
| `GET /actuator/health` | restituisce lo stato dell'applicazione | no |

## Struttura del backend

```
src/main/java/com/lipari/bank/
├── LipariBankApplication.java
├── common/     CorrelationIdFilter (id di correlazione nei log), GlobalExceptionHandler
├── customer/   Customer, CustomerRepository
├── account/    Account (saldo in BigDecimal), AccountRepository, AccountController
├── movement/   Movement, MovementRepository, MovementService, MovementController, dto/
├── security/   SecurityConfig, JwtFilter, JwtService
└── web/        AuthController
src/main/resources/db/changelog/   schema e dati di esempio in Liquibase
src/test/java/com/lipari/bank/TransferIT.java   prova del bonifico riuscito
```

Il metodo centrale è `MovementService.transfer()`, cioè la transazione che sposta il denaro. Il backend non è pensato per la produzione e contiene volutamente le scorciatoie tipiche di un progetto scritto in fretta: per questo motivo è un buon bersaglio per i reviewer, che vi trovano difetti reali.

---

## Claude Code Assets

Quattro reviewer con perimetri disgiunti (il quarto, `security-reviewer`, è arrivato al
Giorno 2), una skill che dà a tutti la stessa forma d'uscita, permessi che proteggono
segreti e presidi, e tre hook: uno impedisce ai reviewer di usare strumenti fuori dal
loro ruolo, uno ne registra le chiamate, uno controlla il formato dei rilievi. Tutto vive
in `.claude/` e Claude Code lo carica da solo all'apertura del repository.

### Gli artefatti

| Percorso | A cosa serve | Esempio di invocazione |
|---|---|---|
| `.claude/agents/movement-flow-reviewer.md` | Review di come il denaro si sposta: `MovementService`, `Movement`, repository, `Account`, changeset di `account`/`movement`. Domanda: *il denaro si sposta in modo corretto e consistente?* | `fammi la review di MovementService.java` |
| `.claude/agents/amount-compliance-reviewer.md` | Review delle regole sul valore di un importo: validazione, limiti, soglie AML, arrotondamento, valuta, audit regolamentare. Domanda: *questo importo rispetta le regole?* | `voglio introdurre un limite di 5.000 euro per bonifico: rivedi cosa manca` |
| `.claude/agents/api-contract-reviewer.md` | Review di quello che il LipariBank espone: controller, DTO, codici di stato, formato errori, compatibilità. Domanda: *cosa vede il client, e gli si rompe qualcosa?* | `review il contratto di TransferRequest` |
| `.claude/agents/security-reviewer.md` | Review di autenticazione, autorizzazione e segreti. Domanda: *chi sta chiamando, e il sistema glielo dovrebbe permettere?* | `review della sicurezza di JwtService` |
| `.claude/skills/review-findings-format/SKILL.md` | Formato unico dei rilievi: riepilogo + array JSON con `file`, `line`, `severity`, `check`, `finding`, `proposed_fix`, `applied: false`; massimo 8 rilievi. Precaricata dai reviewer (`skills:` nel frontmatter), nascosta dal menu `/`. | automatica |
| `.claude/settings.json` (`permissions`) | `deny` sulla lettura di `.env` e dei file di segreti e sulla modifica dei presidi; `ask` su `git push`. | automatico |
| `.claude/hooks/reviewers.mjs` | L'elenco unico dei reviewer, con gli strumenti ammessi per ciascuno, importato dai tre hook. | — |
| `.claude/hooks/reviewer-guard.mjs` (`PreToolUse`, matcher `"*"`) | Presidio a lista bianca: ogni reviewer usa solo gli strumenti del suo ruolo, e in `Bash` solo `git diff/log/show/status/blame` sul repository. Riconosce il reviewer da `agent_type`; `exit 2` blocca; se `node` manca, `\|\| exit 2` blocca lo stesso. | automatico |
| `.claude/hooks/review-audit.mjs` (`PostToolUse`) | Traccia in `.claude/logs/review-audit.log` (ignorato da git) gli strumenti usati dai reviewer, una riga JSON per chiamata. | automatico |
| `.claude/hooks/findings-check.mjs` (`SubagentStop`) | Rimanda indietro, con `decision: "block"`, il reviewer che consegna fuori formato. | automatico |
| `.claude/skills/prova-presidi/SKILL.md` + `.claude/hooks/prova-presidi.mjs` | Riesegue le prove degli hook con payload scritti a mano: atteso e ottenuto per ogni caso. Solo l'utente la invoca. | `/prova-presidi` |
| `.claude/skills/review-pr/SKILL.md` | Lo slash command del Giorno 3, nella forma di skill: un reviewer per ogni file cambiato. | `/review-pr main` |
| `CLAUDE.md` + `.claude/skills/review-pr/instradamento.md` | La regola di instradamento, scritta una volta e importata con `@`. | automatico |
| `.claude/rules/importi.md` | Regole per scrivere codice sugli importi, caricate solo sui file di `movement/`, `account/` e dei changeset (`paths`). | automatica |

### La regola con cui sono separati i perimetri

Si separa per **la domanda che il reviewer si fa**, e la scelta si applica alla
**richiesta**, non al contenuto del file. La regola completa ha una sola copia,
[`.claude/skills/review-pr/instradamento.md`](.claude/skills/review-pr/instradamento.md),
che `CLAUDE.md` importa e `/review-pr` applica: qui non la si ripete, perché la copia
che stava in questo README era rimasta indietro (mandava ancora `security/` a nessun
reviewer).

**Caso difficile, `MovementController.java`.** Sta nel dominio dei movimenti, maneggia un
importo ed è il contratto esposto. Vince `api-contract-reviewer`, perché un controller è
prima di tutto quello che il cliente legge. Gli altri due perdono senza partire: la
logica del bonifico la rivede `movement-flow-reviewer` quando la review è su
`MovementService`, e se la PR sul controller cambia una regola d'importo (per esempio un
massimo per bonifico) vale la regola 1 e parte solo la compliance. Il contratto guarda i
vincoli sull'importo solo come contratto: che esistano, siano documentati e diano un 400
leggibile, non quale valore debbano avere.

### Decisioni motivate

- **Confini.** Separare per cartella non regge (`movement/` contiene tutti e tre i
  temi); separare per tipo di cambiamento obbliga ad avere sempre un diff. La domanda
  del reviewer funziona anche su una review di file intero, e ha un tie-break esplicito.
- **Policy AML: skill o MCP server?** Le *regole di lettura del codice* (cosa controllare
  in una PR che tocca un importo) stanno nella checklist del reviewer di compliance: le
  usa solo chi legge codice in questo repository. I *dati* della policy (soglie vigenti,
  liste PEP e watchlist) diventano un MCP server al Giorno 3: sono dati vivi del sistema,
  devono leggerli anche client diversi dai tre reviewer, e non vanno copiati nel repo.
- **Dove vive il formato d'uscita.** Nella skill. Ripeterlo nei tre system prompt lo fa
  divergere alla prima modifica; imporlo dallo slash command vale solo quando si passa
  dal comando, non quando il reviewer parte da solo. Un quarto reviewer scritto da altri
  ottiene lo stesso formato con una riga: `skills: review-findings-format`.

### Cosa ho cambiato dell'ereditato di Gino, e perché

| Ereditato | Cambiato in | Perché |
|---|---|---|
| `code-reviewer.md`, uno per tutto | tre reviewer, rinominati per perimetro | un nome che promette «code review» è la prima riga di una description che si allarga |
| `description: Reviewer di codice` | description che dice quando parte e quando no | con una description che non dice quando, il modello a volte faceva la review da sé: è il «a volte devo dirgli io di usarlo» delle note di Gino |
| `tools: ["*"]` | `Read, Grep, Glob, Bash` | con tutti gli strumenti il reviewer poteva scrivere: è la volta in cui «mi ha riscritto un file» |
| checklist con BCrypt, JWT, N+1, `@Autowired` | checklist di dominio per ciascun perimetro | quei punti non appartengono a nessuno dei tre perimetri e facevano partire il reviewer ovunque; la sicurezza JWT resta scoperta di proposito (candidata al quarto reviewer) |
| percorsi `it/lipari/bank/domain/movement` | `com/lipari/bank/movement` | il package citato da Gino non esiste in questo repository |
| JSON nell'agent, Markdown nella skill | un solo formato nella skill `review-findings-format` | due formati non si leggono di seguito e non si aggregano al Giorno 2 |
| skill `compliance-aml-check` con `allowed-tools: [Read, Grep, Glob, Edit, Write, Bash]` | eliminata; i controlli AML sono nella checklist di `amount-compliance-reviewer` | dava permessi di scrittura a chiunque la caricasse, e con una description generica entrava nella sessione principale, che faceva la review da sé |
| `"model": "sonnet"` in `.claude/settings.json` | tolto (resta nel frontmatter dei reviewer) | il settings di progetto è condiviso: imponeva il modello a tutto il team per tutta la sessione |
| hook `PostToolUse` con `python … \|\| exit 1` su `.*` | `review-audit.mjs` in Node, solo per i reviewer, sempre `exit 0` | Python non è installato su tutte le macchine (su questa no): ogni chiamata dava un errore di hook; `exit 1` non blocca niente; il log in home registrava il payload intero di ogni strumento, comprese eventuali credenziali |
| nessun presidio sulla scrittura | `reviewer-guard.mjs` su `PreToolUse`, `exit 2` | il divieto di scrivere era solo un'intenzione; ora regge anche se il prompt del reviewer dice il contrario |
| — | `CLAUDE.md` con la regola di instradamento | senza, la sessione principale sceglieva a volte di fare la review da sola |
| prima versione della regola 1 del `CLAUDE.md` («tocca un importo, qualunque sia il file») | la regola si applica alla richiesta, non al contenuto del file | «review il contratto di TransferRequest» faceva partire la compliance, perché il DTO ha `@DecimalMin` |

### La prova

Run trace in `reviews/` (sessioni `claude -p` sul repository):

| Richiesta | Atteso | Partito |
|---|---|---|
| `fammi la review di …/MovementService.java` | movimenti | `movement-flow-reviewer` — [review-MovementService.md](reviews/review-MovementService.md) |
| `review il contratto di TransferRequest` | contratto | `api-contract-reviewer` — [review-TransferRequest-contratto.md](reviews/review-TransferRequest-contratto.md) |
| `voglio introdurre un limite di 5.000 euro …` | compliance | `amount-compliance-reviewer` — [review-limite-5000-compliance.md](reviews/review-limite-5000-compliance.md) |
| `fammi la review di MovementController.java` | contratto (caso difficile) | `api-contract-reviewer` — [review-MovementController-caso-difficile.md](reviews/review-MovementController-caso-difficile.md) |
| `fai la review del pom.xml` | nessuno | nessuno — [review-pom-fuori-perimetro.md](reviews/review-pom-fuori-perimetro.md) |

La prova del routing in **una sola sessione interattiva**, con due richieste di perimetri
diversi e un reviewer per ciascuna, è in [sessione-routing.md](reviews/sessione-routing.md).
Gli screenshot della sessione mostrano i due reviewer partiti e i loro rilievi:
[movement-flow-reviewer](reviews/routing-movement-flow-reviewer.png) e
[api-contract-reviewer](reviews/routing-api-contract-reviewer.png).

Il presidio è provato nei due sensi ([prova-hook.md](reviews/prova-hook.md)): una variante
del reviewer istruita a scrivere ed eseguire ha visto bloccati `Edit`, `Write` e
`./mvnw.cmd test`, mentre `git log` è passato e il file non è stato toccato; nella stessa
sessione la sessione principale e gli altri subagent continuano a lavorare, perché la
guardia agisce solo quando `agent_type` è uno dei tre reviewer.

### Note di avvio

Per far partire il progetto su MySQL 8 sono state necessarie due correzioni, da
segnalare al tutor: in `001-base-schema.yaml` il tipo `DECIMAL(19,2)` va fra virgolette
(dentro una mappa YAML in linea la virgola lo spezza e Liquibase fallisce con
«Unexpected node: 2)»), e in `application.yml` il JDBC URL vuole
`allowPublicKeyRetrieval=true` («Public Key Retrieval is not allowed»).

### Rifacimento dopo il checkpoint

Che cosa è cambiato rispetto alla consegna del Giorno 1, una ragione per modifica. La
spiegazione completa, con le fonti e la mappa funzionalità → codice, è in
[docs/giorno-1.md](docs/giorno-1.md).

- **Presidio fail-closed**: un payload `null` faceva schiantare la guardia con exit 1, che
  non blocca; ora blocca con 2, e `|| exit 2` nel comando blocca anche se `node` manca.
- **Lista bianca con matcher `"*"`**: prima la guardia partiva solo su cinque strumenti, e
  `Agent`, `WebFetch` o un MCP nuovo non la attivavano; ora ogni reviewer ha gli strumenti
  del suo ruolo, quelli di `finbank-mcp` compresi per `movement-flow-reviewer`.
- **`git diff` fuori dal repository**: `--no-index`, i percorsi esterni (che attivano la
  stessa modalità da soli) e le opzioni che leggono o scrivono file sono bloccati.
- **Elenco unico dei reviewer** in `reviewers.mjs`: l'audit non registrava
  `security-reviewer`, perché l'elenco era scritto due volte.
- **Permessi**: tolte le `allow` su git, ridondanti; aggiunte `deny` su segreti e presidi
  e `ask` su `git push`.
- **`SubagentStop`**: il formato dei rilievi, che la skill chiedeva, ora è controllato.
- **`CLAUDE.md` con import e `.claude/rules/importi.md`**: la regola di instradamento ha
  una sola copia; le regole sugli importi entrano nel contesto solo quando servono.
- **`/prova-presidi`** e **`/review-pr` come skill**: la prova degli hook si ripete in un
  comando; il comando del Giorno 3 è nella forma che la documentazione raccomanda.
- **`maxTurns`** nei quattro reviewer: un tetto ai turni di un reviewer che ritenta
  comandi bloccati.

## Code Review Suite

Un solo comando fa partire i quattro reviewer insieme sullo stesso bersaglio, unisce i
doppioni, segnala le gravità discordanti, ferma tutto se supera un tetto e consegna un
report solo, con il conto in chiaro.

```bash
py -3 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-suite.txt
.venv/Scripts/python code_review_suite.py src/main/java/com/lipari/bank/ --fail-on CRITICAL
```

Il report finisce in `reviews/suite/report-<data>-<correlation id>.md` (per chi legge) e
`.json` (per la pipeline); ogni avvio, strumento usato e fine di worker è una riga in
`.claude/logs/suite-audit.jsonl`. Codici di uscita: `0` completo, `3` interrotto da un
tetto, `4` il cancello `--fail-on` ha trovato rilievi di quella gravità o più gravi, `5`
con `--fail-on` almeno un reviewer non ha consegnato. I tetti della suite si cambiano con
`--tetto-secondi`, `--tetto-costo` e `--tetto-token`; `--otel` fa esportare alla CLI tracce,
metriche ed eventi OpenTelemetry verso `OTEL_EXPORTER_OTLP_ENDPOINT`.

### I quattro reviewer

| reviewer | la domanda che si fa |
|---|---|
| `movement-flow-reviewer` | il denaro si sposta in modo corretto e consistente? |
| `amount-compliance-reviewer` | questo importo rispetta le regole? |
| `api-contract-reviewer` | cosa vede il client, e gli si rompe qualcosa? |
| `security-reviewer` (nuovo) | chi sta chiamando, e il sistema glielo dovrebbe permettere? |

### L'orchestratore, `code_review_suite.py`

- **Parallelo**: un task per worker, tutti creati insieme e attesi con `asyncio.gather`;
  la durata è quella del più lento.
- **Tenuta ai guasti**: un worker che solleva, o che chiude senza `structured_output`,
  diventa una sezione fallita con il motivo; gli altri consegnano.
- **Uscita strutturata**: `output_format` con lo schema JSON dei rilievi; la CLI valida e
  il worker legge `ResultMessage.structured_output`, senza estrarre JSON dal testo.
- **Tetti su due livelli**: per worker, `max_turns=15` e `max_budget_usd` pari a un quarto
  del 90 per cento del tetto della suite (1,125 USD), che l'SDK fa rispettare mentre il
  worker gira; il 10 per cento resta di margine perché l'SDK può superare il tetto del
  costo di una risposta. Sulla suite, 600 s, 5 USD e 3 M token, controllati dallo script:
  il tempo di continuo con `asyncio.timeout`, costo e token a ogni worker che finisce. Al
  superamento i worker ancora in corso vengono cancellati e il run esce con `3`; un tetto
  superato quando tutti hanno già finito si dichiara nel report e non ferma nessuno.
- **Il conto è una stima del client**: `total_cost_usd` è calcolato dall'SDK con il suo
  listino, non è la fattura. I token vengono da `model_usage`, che a differenza di `usage`
  comprende i subagent, cioè il lavoro vero dei reviewer.
- **Niente scrittura**: `Edit`, `Write`, `MultiEdit`, `NotebookEdit` fra i vietati, in Bash
  solo `git diff/log/show/status/blame`, `permission_mode="dontAsk"` e un hook
  `PreToolUse` in Python passato con `hooks`; `setting_sources=["project"]` carica anche
  l'hook di progetto `reviewer-guard`. I rifiuti (`permission_denials`) finiscono nel report.
- **Osservabilità**: il correlation ID arriva alla CLI e ai suoi hook come
  `SUITE_CORRELATION_ID`; il log registra il `session_id` di ogni worker e ogni strumento.
- **Test senza modello**: `suite_tests/` sostituisce `query()` con messaggi costruiti a
  mano e prova uscita strutturata, doppioni, gravità discordanti, parallelismo, tetti,
  guardrail, osservabilità e una corsa completa da riga di comando
  (`.venv/Scripts/python -m unittest discover -s suite_tests -v`).

### La regola di riconciliazione

**Gravità discordanti: si conservano entrambe, e per il cancello vale la più alta.**
Il report ha due lettori: una persona, che deve vedere che due reviewer non sono
d'accordo e perché, e una pipeline, che deve poter bloccare il merge senza interpretare.
Scegliere in silenzio la più alta toglierebbe l'informazione alla persona; scegliere per
competenza richiede una mappa materia → reviewer che il perimetro per domanda non dà.

**Doppioni: stesso file, stessa riga, reviewer diversi, stesso difetto.** Il primo run
univa su file + riga e ha prodotto 27 → 21 rilievi, ma 4 dei 5 gruppi erano difetti
diversi sulla stessa riga (concorrenza sul saldo e autorizzazione sulla stessa `findById`;
stato dei conti e soglie AML sullo stesso controllo), con una discordanza inventata.
Ora due rilievi sono lo stesso difetto se condividono almeno due identificatori di codice
o hanno un testo molto simile: nel dubbio non si unisce, perché un doppione costa un
minuto di lettura, un'unione sbagliata costa un difetto perso.

### Perché quattro e non sei

Le quattro domande coprono denaro, regole, contratto e accesso; un quinto reviewer aggiunge
spesa, durata e doppioni in modo lineare. Entra solo se, sugli stessi PR, trova rilievi che
nessuno dei quattro trova.

### Dove si può rompere

- **reviewer mancante** (file in `.claude/agents/` rinominato): il subagent non esiste, il
  worker non consegna l'uscita strutturata e finisce fra le sezioni fallite;
- **uscita non conforme allo schema**: la CLI chiede al modello di correggerla; se non ci
  riesce chiude con `error_max_structured_output_retries` e il worker è fallito;
- **tetto superato**: run interrotto, exit `3`, i worker fermati nel report col motivo;
- **cartella sbagliata**: lo script lavora sempre dalla radice del repository
  (`cwd` = cartella dello script), quindi la `.claude/` si trova anche lanciandolo da altrove.

### Il run

Run `75658988` del 26 ottobre 2026 su `src/main/java/com/lipari/bank/`
([report](reviews/suite/report-20261026-154316-75658988.md)):

| reviewer | avvio | fine | rilievi | token | costo |
|---|---|---|:-:|--:|--:|
| movement-flow | 15:42:08.093 | 15:42:51.751 | 5 | 52.353 | $0,149 |
| amount-compliance | 15:42:08.123 | 15:42:51.174 | 6 | 52.735 | $0,186 |
| api-contract | 15:42:08.125 | 15:43:16.054 | 8 | 53.815 | $0,218 |
| security | 15:42:08.126 | 15:43:02.775 | 8 | 53.045 | $0,187 |

I quattro partono entro 33 ms l'uno dall'altro: **durata 68,0 s**, quella del più lento,
contro circa 209 s se fossero in sequenza (somma delle quattro durate). **Token 211.948**
del solo ciclo principale (allora si leggeva `usage`, che esclude i subagent),
**costo stimato dal client $0,74**. **Rilievi 27 consegnati, 26 unici** (un doppione, `AuthController:25`, da
contratto e sicurezza), 0 discordanti; per gravità 7 CRITICAL, 12 HIGH, 7 MEDIUM. Con
`--fail-on CRITICAL` il cancello ha chiuso con `4`. Questo run è precedente alla correzione
del tetto per worker (allora 1,50 USD): nessun worker si è avvicinato al tetto, il più caro
è costato $0,218.

Il run precedente (`6bbb1de0`, [report](reviews/suite/report-20261026-154000-6bbb1de0.md))
è quello con la regola dei doppioni sbagliata: 66,6 s, $1,43 (cache ancora fredda).

**I tetti reggono, provati su un run vero.** Run `9307a981` sul commit `720ba56` (il punto
di partenza del LipariBank) con `--tetto-secondi 20`
([report](reviews/suite/report-20261026-170326-9307a981.md)): i quattro partono alle
17:03:01, il tetto scatta alle 17:03:21.056, i quattro risultano interrotti entro le
17:03:26.144 (cinque secondi per chiudere i processi della CLI, nessuno rimasto attivo
dopo), il report lo dichiara e lo script esce con `3`. Il costo dei worker interrotti non
arriva: l'SDK lo riporta solo nel `ResultMessage`, che un worker fermato non consegna.

**Il quarto reviewer parte da solo anche in sessione**: `fammi la review di
JwtService.java`, senza nominarlo, è andata a `security-reviewer`
([traccia](reviews/review-JwtService-sicurezza.md)).

### Cosa ho cambiato dell'ereditato di Gino, e perché

| Ereditato | Cambiato in | Perché |
|---|---|---|
| `for` + `await`: un reviewer dopo l'altro | un task per worker, attesi insieme | quattro minuti dove ne basta uno; «ogni reviewer parte quando il precedente ha finito» |
| `REVIEWERS = ["code-reviewer"]` | i quattro reviewer per perimetro | il reviewer unico non esiste più dal Giorno 1 |
| `Edit` fra gli strumenti | `Edit`/`Write` vietati, Bash solo git in lettura | una review non modifica ciò che recensisce |
| nessun `max_turns` | `max_turns=15` e `max_budget_usd` (un quarto del 90 per cento del tetto della suite) per worker | è il reviewer «fermato a metà»: senza tetto la durata dipende dal caso |
| nessun costo nel report | token, turni e costo dal `ResultMessage`, totali e per worker | «a fine mese non ho idea di cosa aspettarmi» |
| testo libero dei reviewer messo in fila | rilievi validati da uno schema JSON (`output_format`), doppioni uniti, gravità discordanti dichiarate | il report si leggeva ma non si consumava, e lo stesso difetto compariva due volte |
| nessun tetto sulla suite | tempo, costo e token che interrompono il run | un tetto che avvisa e prosegue non ferma la fattura |
| `CORRELATION_ID = "review-local"` fisso | un UUID per run, nel log e nel nome del report | con decine di run al giorno è l'unico modo di ricostruirne uno |
| `cwd="."` | la cartella dello script | lanciato da un'altra cartella non trovava la `.claude/` |

### Rifacimento dopo il checkpoint

Le ragioni e le prove di ogni modifica sono in [docs/giorno-2.md](docs/giorno-2.md).

- `asyncio.gather` con `asyncio.timeout` al posto del ciclo con `asyncio.wait`: è la forma
  che chiede la pagina, e regge il tetto di tempo e la cancellazione con meno codice.
- Un worker che cadeva fuori dal `try` risultava pulito e il cancello lo lasciava passare;
  ora è una sezione fallita, e con `--fail-on` la corsa esce con `5`.
- Le quote dei worker sommavano esattamente al tetto della suite; ora ne lasciano il 10 per
  cento di margine, e un tetto superato a corsa finita non dichiara più fermati i reviewer.
- `output_format` e `structured_output` al posto del parser del testo, che un `[]` scritto
  prima dei rilievi poteva azzerare.
- Token da `model_usage`, quindi con i subagent, e `--tetto-token` da riga di comando.
- `permission_mode="dontAsk"`, hook `PreToolUse` in Python e `permission_denials` nel
  report; i commenti su `setting_sources` e sui permessi seguono la documentazione attuale.
- Correlation ID passato alla CLI, `session_id` e strumenti nel log, `--otel`.
- Righe non intere o non positive scartate da `normalizza`.

### Cosa ha cambiato il quarto reviewer nell'impianto del Giorno 1

- **skill del formato**: le gravità parlavano solo di denaro; ora CRITICAL e HIGH
  comprendono anche l'accesso a conti o credenziali altrui, altrimenti la sicurezza non
  sapeva come classificare un IDOR. Il resto del formato ha retto senza modifiche;
- **titolarità del conto**: stava nella checklist dei movimenti (punto 5) e del contratto
  (punto 6); ora è della sicurezza, e gli altri due la nominano fra le cose non loro;
- **`reviewer-guard.mjs`**: aggiunto `security-reviewer`, altrimenti il nuovo reviewer
  sarebbe stato l'unico senza presidio sulla scrittura;
- **`CLAUDE.md`**: `security/` ha ora un reviewer, e i segreti in configurazione vanno alla
  sicurezza se la richiesta ne parla.

## MCP Server — FASE 3

`finbank-mcp` dà agli agenti due cose che un prompt migliore non può dare: lo **stato
reale dei conti** e il **regolamento letto da una fonte**, non ricordato. Tutto in sola
lettura: nessun percorso del server muove denaro.

### Le primitive, e perché questa ripartizione

| primitiva | nome | perché è questa primitiva |
|---|---|---|
| tool | `get_account_balance(account_id)` | dato vivo e parametrico: il modello decide quando leggerlo |
| tool | `list_recent_movements(account_id, limit≤20)` | idem; il tetto lo fissa lo schema del server, non chi chiama |
| tool | `simulate_transfer_what_if(from, to, amount)` | è un calcolo sui conti veri: dice se il bonifico sarebbe ammesso, con saldi prima e dopo e articoli applicati, e non chiama mai l'endpoint del bonifico (`denaro_mosso: false`) |
| resource | `finbank://policy/bonifici` | documento statico, letto e citato per articolo |
| resource | `finbank://policy/aml` | idem; stesse soglie del reviewer di compliance (5.000 / 10.000 EUR) |
| resource template | `finbank://policy/{documento}/articolo/{n}` | un solo articolo, per citarlo senza caricare il regolamento intero; documento o articolo inesistente → `ResourceError` |
| prompt | `review_movimenti_con_dati_reali(file)` | il modo d'uso confezionato: review che verifica sui conti e cita la policy |

**Tool o resource.** Tool quello che dipende da un argomento e va letto nel momento in
cui serve (saldi, movimenti, simulazione); resource quello che è un documento uguale per
tutti e va citato (le policy). I tre tool hanno un `title` e le quattro annotazioni
(`readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`,
`openWorldHint: false`), un output schema tipizzato e la versione del server (1.1.0).

**Esporrei un tool che muove denaro?** No. Un agente che può eseguire un bonifico lo
esegue, prima o poi, anche quando voleva solo verificare (è il caso 3 del Broken
Project, ed è quello che lo starter di Gino faceva davvero). Al committente che insiste
proporrei che l'agente **prepari** il bonifico — una disposizione in bozza, con la
simulazione allegata — e che a eseguirlo sia una persona, con le sue credenziali, dal
canale che ha già l'autorizzazione forte e l'audit.

### Come si avvia e come si verifica

```bash
docker compose up -d && ./mvnw spring-boot:run            # il LipariBank sulla 8080
.venv/Scripts/python -m pip install -r finbank-mcp/requirements.txt   # versioni fissate
.venv/Scripts/python -m unittest discover -s finbank-mcp/tests -v     # 20 test, senza backend
export FINBANK_USERNAME=alice FINBANK_PASSWORD=alice123   # utente di esempio del seed
npx -y @modelcontextprotocol/inspector@0.17.2 --cli .venv/Scripts/python finbank-mcp/server.py --method tools/list
```

Il server parla su stdio: non apre porte, e lo avvia il client che lo usa. È dichiarato
in [`.mcp.json`](.mcp.json) con la chiave `mcpServers`, senza credenziali nel file:
`${FINBANK_USERNAME}` e `${FINBANK_PASSWORD}` arrivano dall'ambiente della sessione.
La verifica con Inspector — primitive esposte, chiamate vere, casi limite, saldi
invariati dopo le simulazioni — è in [reviews/mcp/inspector-verifica.md](reviews/mcp/inspector-verifica.md).

**Errori, mai valori inventati.** Conto inesistente, backend che non risponde, credenziali
mancanti o rifiutate, risposta inattesa: ogni caso è un errore esplicito dello strumento,
mai una lista vuota o un saldo di ripiego. **Campi minimi**: il saldo restituisce id,
saldo, valuta e stato (niente IBAN né cliente); un movimento tipo, importo, controparte
e istante.

### Come si autentica, e con quale identità

Il LipariBank protegge tutto tranne login e health, quindi il server è un client come un
altro: alla prima chiamata fa login con `FINBANK_USERNAME`/`FINBANK_PASSWORD`, tiene il
token in memoria e, a un 401 o a un 403, rifà login una volta sola: il backend non
configura un entry point di autenticazione, quindi Spring Security risponde 403, non
401, a un token scaduto, e il JWT dura un'ora. La protezione del backend non è stata
toccata.

L'identità oggi è un'**utenza unica del server** (in locale `alice`, un utente del seed):
in audit tutte le letture risultano fatte da quell'utenza, e alla domanda della
compliance «chi ha chiesto quel saldo» il backend non sa rispondere. Il registro del
server (`.claude/logs/finbank-mcp.jsonl`, una riga per invocazione con strumento,
argomenti, esito e identità) colma in parte il buco. La strada giusta è propagare
l'identità dell'utente finale (il suo token passato al server, con scope di sola lettura
sui soli suoi conti), che con il trasporto stdio in locale al server non arriva; in
produzione servirebbe almeno un'utenza di servizio dedicata e in sola lettura, non quella
di un cliente. Oggi inoltre `GET /api/accounts/{id}` non verifica la titolarità (il
rilievo IDOR del Giorno 2), quindi l'utenza del server legge qualunque conto.

### La prova con il reviewer del Giorno 1

`movement-flow-reviewer` ha i tre tool e le due resource nella sua allowlist e, nel
prompt, la sezione su quando leggere un dato vero invece di dedurlo e cosa fare quando
la simulazione dice che l'operazione fallirebbe.

[`finbank-mcp/prova_review.py`](finbank-mcp/prova_review.py) apre una sessione vera con
lo stesso `.mcp.json`, chiede quali strumenti MCP ci sono (compaiono i tre di
`finbank-mcp` e le due policy), poi chiede «Fammi la review di MovementService.java»
senza nominare gli strumenti. Nella traccia ([reviews/mcp/prova-review-20261102-092208.md](reviews/mcp/prova-review-20261102-092208.md))
il reviewer, da solo, legge `finbank://policy/bonifici`, chiama `get_account_balance` sui
conti 1 e 2 e `simulate_transfer_what_if(1, 2, 100)`; le stesse tre chiamate compaiono
nel registro del server con orario ed esito. I rilievi citano il dato letto («conto 1 =
900.00 EUR») e gli articoli della policy. Saldi prima e dopo la review: 900.00 e 600.00.

### Cosa ho cambiato dello starter di Gino, e perché

| Ereditato | Cambiato in | Perché |
|---|---|---|
| `execute_transfer` che fa la POST del bonifico | eliminato; al suo posto `simulate_transfer_what_if` in sola lettura | «i soldi si sono mossi davvero»: un reviewer non deve poterlo fare |
| `--host 0.0.0.0` su HTTP, senza autenticazione | trasporto stdio, nessuna porta | «l'ho aperto su tutte le interfacce»: chiunque in rete leggeva i saldi |
| descrizione «Get balance.» | descrizioni che dicono quando usare il tool | «spesso non lo usa»: il modello sceglie dalla descrizione |
| tipi larghi (`id: int`, `amount: float`, ritorno `Any`) | `account_id` > 0 descritto, `limit` 1–20, `amount` decimale | «così non davano errore»: il modello indovinava, e un float sbaglia gli importi |
| nessun login: chiamate senza token | login da variabili d'ambiente, token in memoria, rinnovo al 401 o al 403 | il backend rifiuta tutto tranne login e health, e a un token scaduto risponde 403 |
| `response.json()` restituito com'è | campi minimi; importi letti in decimale | esponeva IBAN e cliente; `900.00` diventava `900.0` |
| nessuna gestione degli errori | errore esplicito per conto assente, backend giù, credenziali | un risultato vuoto viene preso per un dato |
| policy «si leggono dal repository» | due resource `finbank://policy/…` | la compliance vuole il regolamento citato da una fonte, non ricordato |

### Rifacimento dopo il checkpoint

Che cosa è cambiato e perché; il dettaglio, con fonti e prove, è in [docs/giorno-3.md](docs/giorno-3.md).

- Rinnovo del token sul 403. Il backend risponde 403 a un token scaduto: prima, dopo un'ora, ogni strumento falliva; il ramo d'errore che non veniva mai raggiunto ora segnala il rifiuto ripetuto.
- Test automatici in `finbank-mcp/tests/`, con `Client(mcp)` in-memory e un LipariBank finto (`httpx.MockTransport`): la verifica non dipende più solo dall'Inspector manuale.
- Impronta di `tools/list` salvata nel repository: un cambio di nomi, descrizioni o schemi fa fallire i test, difesa contro il rug pull; fastmcp e httpx hanno la versione fissata.
- Output schema tipizzato, annotazioni complete, versione 1.1.0: il client sa che cosa riceve e che il server lavora su un sistema chiuso.
- «in_verifica» sopra 10.000 EUR: la Policy AML, art. 2, vieta di eseguire l'operazione prima della verifica, e un esito «ammesso» lo nascondeva.
- Audit nel middleware: ora il registro contiene anche le chiamate respinte dallo schema o dal limite di frequenza e le eccezioni impreviste.
- `mask_error_details`: un'eccezione interna arriva al modello come messaggio generico, mentre la causa resta nel registro.
- Rate limiting con `RateLimitingMiddleware`: la specifica lo impone al server.
- Correlation id: l'id di ogni invocazione arriva al backend in `X-Correlation-Id`, così registro del server e log del LipariBank si collegano (Policy AML, art. 1).
- Resource template per articolo: il reviewer cita il testo esatto di un solo articolo.

## Tassonomia degli asset

| # | asset | dove | a cosa serve |
|---|---|---|---|
| 1 | Istruzioni di progetto | [`CLAUDE.md`](CLAUDE.md) | la regola di instradamento: un reviewer per richiesta |
| 2 | Impostazioni e permessi | [`.claude/settings.json`](.claude/settings.json) | permessi condivisi dal team e registrazione degli hook |
| 3 | Subagent | [`.claude/agents/`](.claude/agents/) | quattro reviewer con perimetri disgiunti e strumenti di sola lettura |
| 4 | Skill | [`.claude/skills/review-findings-format/`](.claude/skills/review-findings-format/SKILL.md) | il formato unico dei rilievi, caricato da tutti i reviewer |
| 5 | Hook | [`.claude/hooks/`](.claude/hooks/) | il presidio che impedisce ai reviewer di scrivere, e il registro di audit |
| 6 | Slash command | [`.claude/skills/review-pr/SKILL.md`](.claude/skills/review-pr/SKILL.md) | `/review-pr [rif]`: la regola di instradamento applicata a ogni file cambiato |
| 7 | Orchestratore multi-agente | [`code_review_suite.py`](code_review_suite.py) | i quattro reviewer in parallelo, con tetti, doppioni uniti e report unico |
| 8 | Server MCP | [`finbank-mcp/`](finbank-mcp/server.py) + [`.mcp.json`](.mcp.json) | saldi, movimenti e simulazioni veri, e la policy citabile, in sola lettura; test in [`finbank-mcp/tests/`](finbank-mcp/tests/test_server.py) |
