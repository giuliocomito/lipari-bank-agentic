# LipariBank — il progetto su cui lavori

Backend REST Spring Boot 3.3 su Java 21, con i tre concetti minimi di una banca: `Customer`, `Account`, `Movement`. Gira, ha un database vero e un'autenticazione vera, ed è la codebase che i tuoi agent leggeranno, recensiranno e interrogheranno per tre giorni.

Il bootcamp **non insegna Spring e non ti chiede di scrivere Java**. Questo progetto è il bersaglio: quello che scrivi tu sta in `.claude/`, in `.opencode/` e negli script che orchestrano gli agent. Il LipariBank è ciò su cui li fai lavorare.

Se arrivi dal Bootcamp Microservizi del catalogo Lipari e hai il tuo LipariBank Multi-Service, usa quello: è più ricco e va benissimo. Questo serve a chi arriva senza un progetto banking in mano, e nessuna giornata dà per scontato che tu abbia l'uno o l'altro.

---

## Farlo partire

Serve Docker. Maven no: il progetto porta il **wrapper**, che al primo uso scarica da sé la versione giusta.

```bash
docker compose up -d          # MySQL 8 sulla 3306, con volume persistente
./mvnw spring-boot:run           # l'applicazione sulla 8080
```

Liquibase crea lo schema e i dati di esempio al primo avvio: due clienti, due conti con saldo, due utenti.

Verifica che risponda:

```bash
curl -s localhost:8080/actuator/health
# → {"status":"UP"}
```

### Autenticarsi e fare un bonifico

Tutto ciò che non è `/api/auth/**` o `/actuator/**` vuole un token.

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

Il secondo utente è `bob` / `bob123`, e i due conti di partenza hanno 1000,00 e 500,00 euro.

### Gli endpoint, tutti quelli che ci sono

| Metodo e percorso | Cosa fa | Token |
|---|---|:-:|
| `POST /api/auth/login` | restituisce un JWT dato username e password | no |
| `POST /api/movements/transfer` | trasferisce fra due conti e registra i movimenti | sì |
| `GET /api/movements?accountId=1` | i movimenti di un conto, dal più recente | sì |
| `GET /api/accounts/{id}` | un conto | sì |
| `GET /api/accounts/with-movements` | tutti i conti, ciascuno con i suoi movimenti | sì |
| `GET /actuator/health` | stato dell'applicazione | no |

---

## Com'è fatto

```
progetto-di-partenza/
├── pom.xml
├── Dockerfile
├── docker-compose.yml
├── .gitignore
└── src/
    ├── main/
    │   ├── java/com/lipari/bank/
    │   │   ├── LipariBankApplication.java
    │   │   ├── common/
    │   │   │   ├── CorrelationIdFilter.java      un id di correlazione nell'MDC dei log
    │   │   │   └── GlobalExceptionHandler.java   @RestControllerAdvice
    │   │   ├── customer/       Customer, CustomerRepository
    │   │   ├── account/        Account (saldo in BigDecimal), Repository, Controller
    │   │   ├── movement/       Movement, Repository, Service, Controller, dto/
    │   │   ├── security/       SecurityConfig, JwtFilter, JwtService
    │   │   └── web/            AuthController
    │   └── resources/
    │       ├── application.yml
    │       └── db/changelog/   lo schema e i dati di esempio, in Liquibase
    └── test/
        └── java/com/lipari/bank/TransferIT.java  il caso felice del bonifico
```

Diciannove classi Java, due changeset Liquibase. Il cuore è `MovementService.transfer()`: è il metodo transazionale che sposta il denaro, ed è il posto da cui conviene partire a leggere.

---

## Il repository git

Il progetto arriva come cartella, non come repository, e il `.gitignore` c'è già. Inizializzalo prima di cominciare, perché ogni giornata ti chiede di lavorare per commit:

```bash
git init
git add -A
git commit -m "LipariBank: punto di partenza del bootcamp"
```

---

## Cosa non è

Non è un sistema production-grade, e non pretende di esserlo: non ha circuit breaker, né retry, né audit trail completo, né multi-valuta. Non è multi-servizio: c'è un solo Spring service, che non parla con nessun altro. E non è pronto per un cluster: niente profili per ambiente, niente telemetria, niente probe pensate per la produzione.

Soprattutto: **non è un'architettura modello.** È un backend scritto come lo scrive una squadra sotto scadenza, con le scorciatoie che una squadra sotto scadenza prende. È esattamente per questo che serve: i tuoi reviewer avranno qualcosa di vero da trovare, e quello che troveranno non te l'ha suggerito nessuno.

Per la stessa ragione, se lo riusi fuori dal bootcamp trattalo come codice da recensire, non come codice da mostrare.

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

Con un solo comando faccio partire i quattro reviewer insieme sullo stesso bersaglio. Lo
script unisce i doppioni, dichiara le gravità discordanti, interrompe la corsa se supera un
tetto e consegna un report unico con i token consumati e il costo stimato.

```bash
py -3 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-suite.txt
.venv/Scripts/python code_review_suite.py src/main/java/com/lipari/bank/ --fail-on CRITICAL
```

Il report finisce in `reviews/suite/report-<data>-<correlation id>.md` per chi legge e nel
`.json` omonimo per la pipeline; ogni avvio, strumento usato e fine di un worker diventa una
riga di `.claude/logs/suite-audit.jsonl`. Lo script esce con `0` se la corsa è completa, con
`3` se un tetto l'ha interrotta, con `4` se il cancello `--fail-on` trova rilievi della gravità
indicata o di una più grave e con `5` se, con `--fail-on`, un reviewer non ha consegnato. I
tetti si cambiano con `--tetto-secondi`, `--tetto-costo` e `--tetto-token`, mentre `--otel` fa
esportare alla CLI la telemetria OpenTelemetry verso `OTEL_EXPORTER_OTLP_ENDPOINT`. Il punto del
codice di ogni funzionalità lo indica `python scripts/indice_corso.py`.

### I quattro reviewer

| reviewer | la domanda che si fa |
|---|---|
| `movement-flow-reviewer` | il denaro si sposta in modo corretto e consistente? |
| `amount-compliance-reviewer` | questo importo rispetta le regole? |
| `api-contract-reviewer` | che cosa vede il client, e gli si rompe qualcosa? |
| `security-reviewer` (nuovo) | chi sta chiamando, e il sistema glielo dovrebbe permettere? |

### L'orchestratore, `code_review_suite.py`

Lo script crea un task per worker e li attende insieme con `asyncio.gather`, quindi la corsa
dura quanto il worker più lento. Un worker che solleva un'eccezione, o che chiude senza
`structured_output`, diventa una sezione fallita, mentre gli altri consegnano. I rilievi
arrivano come uscita strutturata, validata dalla CLI con lo schema JSON passato in
`output_format`.

Ogni worker ha `max_turns=15` e un `max_budget_usd` di 1,125 dollari, un quarto del 90 per
cento del tetto della suite; il margine serve perché l'SDK può superare la quota del costo di
una risposta. La suite ha 600 secondi, 5 dollari e 3 milioni di token. Lo script controlla il
tempo con `asyncio.timeout` e costo e token a ogni worker concluso; oltre un tetto cancella i
worker ancora in corso ed esce con `3`. Il costo è la stima che l'SDK calcola con il proprio listino, e i token vengono da
`model_usage`, che a differenza di `usage` comprende i subagent.

I reviewer non possono scrivere, perché `Edit`, `Write`, `MultiEdit` e `NotebookEdit` sono
vietati, in Bash passano solo `git diff/log/show/status/blame`, `permission_mode="dontAsk"` nega ciò che non
è approvato e un hook `PreToolUse` in Python ripete la regola di `reviewer-guard`, che resta
attivo grazie a `setting_sources=["project"]`. I rifiuti finiscono nel report. Il correlation ID
arriva alla CLI e ai suoi hook come `SUITE_CORRELATION_ID`, e il registro annota il `session_id`
di ogni worker. I test in `suite_tests/` sostituiscono `query()` con messaggi scritti a mano
(`.venv/Scripts/python -m unittest discover -s suite_tests -v`).

### La regola di riconciliazione

Quando due reviewer danno gravità diverse allo stesso difetto, le conservo entrambe e per il
cancello uso la più alta. In questo modo la persona che legge vede il disaccordo, e la pipeline
può bloccare il merge senza interpretare; scegliere per competenza richiederebbe invece una
mappa fra materie e reviewer che il perimetro per domanda non dà.

Considero doppioni due rilievi con lo stesso file, la stessa riga, reviewer diversi e lo stesso
difetto. Il primo run li univa sul solo file e riga, passando da 27 a 21 rilievi, ma 4 dei 5
gruppi contenevano difetti diversi, come la concorrenza sul saldo e l'autorizzazione sulla
stessa `findById`. Ora due rilievi descrivono lo stesso difetto se condividono almeno due
identificatori di codice o hanno un testo molto simile; nel dubbio non li unisco, perché un
doppione costa un minuto di lettura, mentre un'unione sbagliata fa perdere un difetto.

### Perché quattro e non sei

Le quattro domande coprono denaro, regole, contratto e accesso. Un quinto reviewer aumenta in
modo lineare spesa, durata e doppioni, quindi lo aggiungerei solo se trovasse, sulle stesse pull
request, rilievi che nessuno dei quattro trova.

### Dove si può rompere

Se un file di `.claude/agents/` viene rinominato, il worker non consegna l'uscita strutturata e
finisce fra le sezioni fallite; lo stesso accade quando la CLI esaurisce i tentativi di
correggere un'uscita non conforme (`error_max_structured_output_retries`). Un tetto superato
interrompe la corsa con `3` e il report elenca i worker fermati. Lo script lavora sempre dalla
propria cartella, quindi trova la `.claude/` da qualunque cartella lo si lanci.

### Il run

Run `75658988` del 26 ottobre 2026 su `src/main/java/com/lipari/bank/`
([report](reviews/suite/report-20261026-154316-75658988.md)):

| reviewer | avvio | fine | rilievi | token | costo |
|---|---|---|:-:|--:|--:|
| movement-flow | 15:42:08.093 | 15:42:51.751 | 5 | 52.353 | $0,149 |
| amount-compliance | 15:42:08.123 | 15:42:51.174 | 6 | 52.735 | $0,186 |
| api-contract | 15:42:08.125 | 15:43:16.054 | 8 | 53.815 | $0,218 |
| security | 15:42:08.126 | 15:43:02.775 | 8 | 53.045 | $0,187 |

I quattro worker partono entro 33 ms l'uno dall'altro e la corsa dura 68,0 secondi, contro i
circa 209 che servirebbero in sequenza. I 211.948 token sono del solo ciclo principale, perché
allora leggevo `usage`; il costo stimato è di 0,74 dollari. I 27 rilievi diventano 26 dopo
l'unione dell'unico doppione (`AuthController:25`), senza discordanze: 7 CRITICAL, 12 HIGH e 7
MEDIUM. Con `--fail-on CRITICAL` il cancello ha chiuso con `4`. Il run precede la correzione
delle quote dei worker, allora di 1,50 dollari, ma il più caro è costato 0,218 dollari.

Il run precedente (`6bbb1de0`, [report](reviews/suite/report-20261026-154000-6bbb1de0.md)) usava
la regola dei doppioni sbagliata e ha richiesto 66,6 secondi e 1,43 dollari, con la cache vuota.

Ho provato i tetti con il run `9307a981` sul commit `720ba56`, il punto di partenza del
LipariBank, lanciato con `--tetto-secondi 20`
([report](reviews/suite/report-20261026-170326-9307a981.md)). I worker partono alle 17:03:01, il
tetto scatta alle 17:03:21.056 e alle 17:03:26.144 risultano tutti interrotti, senza processi
della CLI rimasti attivi; lo script esce con `3`. Il costo dei worker interrotti manca, perché
l'SDK lo riporta solo nel `ResultMessage`, che un worker fermato non consegna.

Anche in sessione il quarto reviewer parte da solo: la richiesta `fammi la review di
JwtService.java`, che non lo nomina, è andata a `security-reviewer`
([traccia](reviews/review-JwtService-sicurezza.md)).

### Cosa ho cambiato dell'ereditato di Gino, e perché

| Ereditato | Cambiato in | Perché |
|---|---|---|
| `for` con `await`, un reviewer dopo l'altro | un task per worker, attesi insieme | quattro minuti dove ne basta uno |
| `REVIEWERS = ["code-reviewer"]` | i quattro reviewer per perimetro | il reviewer unico non esiste più dal Giorno 1 |
| `Edit` fra gli strumenti | `Edit` e `Write` vietati, Bash solo con git in lettura | una review non modifica ciò che esamina |
| nessun `max_turns` | `max_turns=15` e `max_budget_usd` per worker | senza tetto la durata dipende dal caso |
| nessun costo nel report | token, turni e costo dal `ResultMessage` | senza consuntivo non so che spesa aspettarmi |
| testo libero messo in fila | rilievi validati da uno schema JSON, doppioni uniti, gravità discordanti dichiarate | una pipeline non poteva usare il report, e lo stesso difetto compariva due volte |
| nessun tetto sulla suite | tempo, costo e token che interrompono la corsa | un tetto che si limita ad avvisare non contiene la spesa |
| `CORRELATION_ID = "review-local"` fisso | un UUID per corsa | con molte corse al giorno è l'unico modo di ricostruirne una |
| `cwd="."` | la cartella dello script | lanciato da un'altra cartella non trovava la `.claude/` |

### Rifacimento dopo il checkpoint

Le ragioni e le prove di ogni modifica sono in [docs/giorno-2.md](docs/giorno-2.md).

- `asyncio.gather` dentro `asyncio.timeout` sostituisce il ciclo con `asyncio.wait`, perché
  regge tetto di tempo e cancellazione con meno codice.
- Un worker che cadeva fuori dal `try` risultava pulito; ora è una sezione fallita e, con
  `--fail-on`, la corsa esce con `5`.
- Le quote dei worker sommavano al tetto della suite; ora ne lasciano libero il 10 per cento.
- L'uscita strutturata sostituisce il parser del testo, che un `[]` poteva azzerare.
- I token vengono da `model_usage`, quindi comprendono i subagent, e si limitano con
  `--tetto-token`.
- `permission_mode="dontAsk"`, l'hook `PreToolUse` in Python e `permission_denials` nel report
  rendono espliciti i permessi, e i commenti seguono la documentazione attuale.
- Il correlation ID arriva alla CLI, il registro annota `session_id` e strumenti, e `--otel`
  attiva la telemetria.
- `normalizza` scarta le righe non intere o non positive.

### Cosa ha cambiato il quarto reviewer nell'impianto del Giorno 1

Nella skill del formato ho esteso CRITICAL e HIGH all'accesso a conti o credenziali altrui,
perché altrimenti la sicurezza non avrebbe saputo come classificare un IDOR. La titolarità del
conto, che stava nelle checklist dei movimenti e del contratto, ora appartiene alla sicurezza, e
gli altri due reviewer la elencano fra le cose che non li riguardano. Ho aggiunto
`security-reviewer` a `reviewer-guard.mjs`, perché sarebbe stato l'unico reviewer senza presidio
sulla scrittura. Nel `CLAUDE.md`, infine, `security/` ha un reviewer, e i segreti in
configurazione vanno alla sicurezza se la richiesta ne parla.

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
