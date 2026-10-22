# Run trace — una sessione, due perimetri

Sessione interattiva di Claude Code (estensione VS Code) sul repository del LipariBank,
22 ottobre 2026. Due richieste consecutive nella **stessa** sessione, nessun reviewer
nominato: la regola di instradamento di `CLAUDE.md` ha scelto da sola.

| # | Richiesta | Regola applicata | Partito |
|---|---|---|---|
| 1 | `fammi la review di MovementService.java` | regola 2, percorso `MovementService` | `movement-flow-reviewer` |
| 2 | `review il contratto di TransferRequest` | la richiesta nomina il contratto/DTO → regola 1 non scatta; percorso `movement/dto/` | `api-contract-reviewer` |

Per ciascuna è partito un solo reviewer, e nessuno dei due ha modificato il codice.

## 1. `fammi la review di MovementService.java`

movement-flow-reviewer · src/main/java/com/lipari/bank/movement/MovementService.java · 6 rilievi (1 CRITICAL, 4 HIGH, 1 MEDIUM, 0 LOW)

```json
[
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "CRITICAL",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 29,
    "check": "2. Concorrenza sul saldo",
    "finding": "I conti sono letti con findById, senza lock pessimistico e senza @Version su Account (nessuno dei due è presente nel codice). Due bonifici simultanei sullo stesso conto leggono lo stesso saldo e il secondo save sovrascrive il primo: lost update, con denaro creato o perso e controllo del saldo aggirabile.",
    "proposed_fix": "Aggiungere in AccountRepository un metodo con @Lock(LockModeType.PESSIMISTIC_WRITE) e usarlo per entrambi i conti, bloccandoli in ordine deterministico (per esempio id crescente) per evitare deadlock. In alternativa o in aggiunta, aggiungere @Version ad Account."
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 34,
    "check": "4. Stato dei conti",
    "finding": "Non c'è nessun controllo su status e currency: si può addebitare o accreditare un conto non ACTIVE (bloccato, chiuso). Si possono anche spostare importi tra conti con valute diverse, sommando numeri che non sono omogenei.",
    "proposed_fix": "Dopo il caricamento verificare che from.getStatus() e to.getStatus() siano \"ACTIVE\" e che from.getCurrency().equals(to.getCurrency()). In caso contrario lanciare un'eccezione di dominio prima di toccare i saldi."
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 24,
    "check": "5. Chi può addebitare",
    "finding": "transfer(TransferRequest) usa il fromAccountId del client senza sapere chi è l'utente autenticato. Qualunque utente autenticato può quindi addebitare il conto di un altro.",
    "proposed_fix": "Passare al service l'identità autenticata (per esempio il customerId dal SecurityContext) e verificare che from ne sia titolare prima di procedere. Se non lo è, rifiutare con un errore di autorizzazione."
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 24,
    "check": "6. Idempotenza",
    "finding": "Non esiste una chiave di idempotenza. Un retry del client dopo un timeout esegue un secondo bonifico identico e duplica il trasferimento di denaro.",
    "proposed_fix": "Richiedere una idempotencyKey (header o campo della richiesta), salvarla con vincolo UNIQUE (per esempio sul bonifico) e, se è già presente, restituire l'esito del primo bonifico senza rieseguirlo."
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 61,
    "check": "7. Ricostruibilità",
    "finding": "I due Movement non hanno un identificativo comune: sono legati solo dalla coppia account/counterparty. Il transferId restituito è l'id del solo movimento OUT, quindi non identifica il bonifico e non permette di risalire in modo affidabile al movimento IN, soprattutto con più bonifici tra gli stessi conti.",
    "proposed_fix": "Generare un transferId (UUID o sequenza dedicata) e salvarlo su entrambi i Movement, con la relativa colonna e il changeset Liquibase. Restituire quel transferId nella risposta."
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 49,
    "check": "7. Ricostruibilità",
    "finding": "I due movimenti usano due chiamate separate a Instant.now(), quindi hanno executedAt diversi per lo stesso bonifico. Questo rende più difficile ricostruire cosa è successo e collegare le due gambe.",
    "proposed_fix": "Calcolare un unico Instant now = Instant.now() a inizio metodo e usarlo per entrambi i movimenti."
  }
]
```

## 2. `review il contratto di TransferRequest`

api-contract-reviewer · src/main/java/com/lipari/bank/movement/dto/TransferRequest.java · 5 rilievi (0 CRITICAL, 2 HIGH, 2 MEDIUM, 1 LOW)

```json
[
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/common/GlobalExceptionHandler.java",
    "line": 14,
    "check": "4. Formato degli errori",
    "finding": "Non c'è un handler per MethodArgumentNotValidException. Quando @Valid su TransferRequest fallisce (campo null, amount < 0.01), Spring risponde con il suo formato di default e non con {timestamp, status, error, message, correlationId}. Il client vede due formati di errore a seconda del tipo di errore. Un body JSON malformato o con tipi sbagliati (HttpMessageNotReadableException) cade invece nell'handler RuntimeException a riga 19 e produce un 500 per un errore del client.",
    "proposed_fix": "Aggiungere @ExceptionHandler(MethodArgumentNotValidException.class) e @ExceptionHandler(HttpMessageNotReadableException.class), che restituiscano 400 tramite errorBody(). Nel message mettere solo nome del campo e vincolo violato, senza dettagli interni del BindingResult."
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 30,
    "check": "3. Codici di stato",
    "finding": "Il contratto di POST /transfer ha solo 400. Un conto inesistente (righe 30 e 32) e un saldo insufficiente (riga 35) sono segnalati con IllegalArgumentException, quindi 400. Il client non distingue input errato, risorsa assente (404) e conflitto di stato (409), e non può reagire in modo diverso.",
    "proposed_fix": "Introdurre eccezioni dedicate, ad esempio AccountNotFoundException mappata a 404 e InsufficientFundsException mappata a 409, con handler dedicati nel GlobalExceptionHandler. Lasciare 400 per fromAccountId uguale a toAccountId."
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/movement/dto/TransferRequest.java",
    "line": 17,
    "check": "5. Validazione in ingresso",
    "finding": "Il vincolo sull'amount esiste e ha un messaggio leggibile, ma sul campo mancano @Digits(integer, fraction = 2) e @Positive/@Min sugli id. Un amount con più di 2 decimali, ad esempio 10.005, passa la validazione e finisce nel service. Il client non ha un 400 chiaro e il contratto non dichiara il formato. I message di @NotNull sono quelli di default, quindi non dicono quale campo manca. Non entro nel valore del limite, che spetta alla compliance.",
    "proposed_fix": "Aggiungere @Digits(integer = 13, fraction = 2, message = \"amount must have at most 2 decimals\") sull'amount. Aggiungere message espliciti ai @NotNull (es. \"fromAccountId is required\"). Aggiungere @Positive sugli id."
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/movement/dto/TransferRequest.java",
    "line": 20,
    "check": "5. Validazione in ingresso",
    "finding": "description non ha nessun vincolo di lunghezza. Un client può mandare una stringa arbitrariamente lunga, che viene scritta sulla colonna del DB. Se la colonna è più corta, l'errore arriva dal DB e il client riceve un 500.",
    "proposed_fix": "Aggiungere @Size(max = N, message = \"description too long\"), con N uguale alla lunghezza della colonna description nel changeset Liquibase di movement."
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "LOW",
    "file": "README.md",
    "line": 52,
    "check": "7. Coerenza con la documentazione",
    "finding": "Il README elenca POST /api/movements/transfer ma non documenta i campi di TransferRequest e TransferResponse, i vincoli né i codici di stato (200, 400, 401, 404, 409). L'unico riferimento al body è l'esempio curl. Il contratto scritto è incompleto.",
    "proposed_fix": "Aggiungere sotto la tabella degli endpoint una sezione con i campi richiesti, il formato dell'amount (2 decimali), i codici di risposta e un esempio di errore nel formato standard."
  }
]
```
