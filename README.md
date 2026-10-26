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

Tre reviewer con perimetri disgiunti, una skill che dà a tutti la stessa forma d'uscita,
un hook che impedisce loro di scrivere. Tutto vive in `.claude/` e Claude Code lo carica
da solo all'apertura del repository.

### Gli artefatti

| Percorso | A cosa serve | Esempio di invocazione |
|---|---|---|
| `.claude/agents/movement-flow-reviewer.md` | Review di come il denaro si sposta: `MovementService`, `Movement`, repository, `Account`, changeset di `account`/`movement`. Domanda: *il denaro si sposta in modo corretto e consistente?* | `fammi la review di MovementService.java` |
| `.claude/agents/amount-compliance-reviewer.md` | Review delle regole sul valore di un importo: validazione, limiti, soglie AML, arrotondamento, valuta, audit regolamentare. Domanda: *questo importo rispetta le regole?* | `voglio introdurre un limite di 5.000 euro per bonifico: rivedi cosa manca` |
| `.claude/agents/api-contract-reviewer.md` | Review di quello che il LipariBank espone: controller, DTO, codici di stato, formato errori, compatibilità. Domanda: *cosa vede il client, e gli si rompe qualcosa?* | `review il contratto di TransferRequest` |
| `.claude/skills/review-findings-format/SKILL.md` | Formato unico dei rilievi: riepilogo + array JSON con `file`, `line`, `severity`, `check`, `finding`, `proposed_fix`, `applied: false`; massimo 8 rilievi. Caricata dai tre reviewer (`skills:` nel frontmatter). | automatica |
| `.claude/hooks/reviewer-guard.mjs` + `.claude/settings.json` (`PreToolUse`) | Presidio: un reviewer non può usare `Edit`/`Write`/`MultiEdit`/`NotebookEdit`, e in `Bash` può solo `git diff/log/show/status/blame`. Riconosce il reviewer dal campo `agent_type` del payload; `exit 2` blocca. | automatico |
| `.claude/hooks/review-audit.mjs` + `.claude/settings.json` (`PostToolUse`) | Traccia in `.claude/logs/review-audit.log` (ignorato da git) gli strumenti usati dai reviewer, una riga JSON per chiamata. | automatico |
| `CLAUDE.md` | La regola di instradamento, così la sessione principale delega invece di fare la review da sé. | automatico |

### La regola con cui sono separati i perimetri

Si separa per **la domanda che il reviewer si fa**, e la scelta si applica alla
**richiesta**, non al contenuto del file (quasi ogni file del LipariBank contiene un
importo, quindi l'importo da solo non sceglie niente):

1. se la richiesta chiede di una regola sul valore di un importo, o il cambiamento ne
   introduce una → `amount-compliance-reviewer`, qualunque sia il file;
2. altrimenti decide il percorso: controller, `dto/`, `GlobalExceptionHandler`, path
   pubblici → `api-contract-reviewer`; service, entity, repository, changeset →
   `movement-flow-reviewer`;
3. `pom.xml`, Docker, `application.yml`, `security/Jwt*`, filtri, test → nessuno.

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
