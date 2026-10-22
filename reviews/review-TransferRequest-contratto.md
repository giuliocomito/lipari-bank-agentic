# Run trace — review contratto TransferRequest (perimetro contratto API)

- Prompt: `review il contratto di TransferRequest`
- Subagent partiti: `api-contract-reviewer`
- Sessione: `claude -p` sul repository, 22/10/2026

---

api-contract-reviewer · src/main/java/com/lipari/bank/movement/dto/TransferRequest.java · 6 rilievi (0 CRITICAL, 3 HIGH, 2 MEDIUM, 1 LOW)

```json
[
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementController.java",
    "line": 26,
    "check": "2. Niente entity sul filo",
    "finding": "GET /api/movements restituisce direttamente List<Movement>, entity JPA annotata con @Entity/@Column. Il contratto espone lo schema del DB (account_id, counterparty_account_id, type come stringa libera) e qualsiasi rinomina di colonna diventa una breaking change per il client.",
    "proposed_fix": "Introdurre un MovementResponse DTO con i soli campi che il client deve vedere (id, accountId, type, amount, counterpartyAccountId, description, executedAt) e restituire List<MovementResponse>.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/account/AccountController.java",
    "line": 19,
    "check": "2. Niente entity sul filo",
    "finding": "GET /api/accounts/{id} restituisce Account (entity JPA) e GET /api/accounts/with-movements restituisce AccountWithMovements che incapsula sia Account sia List<Movement>. Ogni campo interno del DB (versione ottimistica futura, lazy collection, campi tecnici) sarà automaticamente serializzato e diventerà parte del contratto.",
    "proposed_fix": "Creare AccountResponse e AccountWithMovementsResponse DTO separati, proiettando solo i campi pubblici, riutilizzando MovementResponse per i movimenti annidati.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementController.java",
    "line": 26,
    "check": "6. Esposizione dei dati — IDOR e paginazione",
    "finding": "GET /api/movements?accountId=1 accetta qualunque accountId senza verificare che il conto appartenga all'utente autenticato. Un utente autenticato come alice può leggere i movimenti del conto di bob passando accountId=2. La lista non è paginata: su un conto con anni di storia restituisce tutti i movimenti in un colpo solo.",
    "proposed_fix": "Aggiungere un controllo di ownership (confrontare il customerId del conto con il principal corrente) e restituire Page<MovementResponse> con parametri page e size, applicando un limite massimo (es. 100 elementi).",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/common/GlobalExceptionHandler.java",
    "line": 19,
    "check": "4. Formato degli errori — codici di stato",
    "finding": "Il handler di RuntimeException generico restituisce 500 per qualsiasi eccezione non catturata, incluse quelle che Spring lancia per errori del client (MethodArgumentTypeMismatchException, HttpMessageNotReadableException). Il client riceve 500 quando il difetto è suo, rendendo impossibile distinguere errori di input da errori di sistema.",
    "proposed_fix": "Aggiungere handler espliciti per MethodArgumentTypeMismatchException, HttpMessageNotReadableException e MissingServletRequestParameterException che restituiscano 400 con il formato standard {timestamp, status, error, message, correlationId}.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/common/GlobalExceptionHandler.java",
    "line": 14,
    "check": "4. Formato degli errori — validazione @Valid",
    "finding": "Non esiste un handler per MethodArgumentNotValidException. Quando @Valid su TransferRequest fallisce, Spring restituisce il suo formato di default (errors[] con struttura interna dei BindingResult) invece del formato contrattuale {timestamp, status, error, message, correlationId}.",
    "proposed_fix": "Aggiungere @ExceptionHandler(MethodArgumentNotValidException.class) che concateni i defaultMessage dei field error nel campo message del formato standard, restituendo 400.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "LOW",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 30,
    "check": "3. Codici di stato — 404 per risorsa assente",
    "finding": "Quando fromAccountId o toAccountId non esistono, il service lancia IllegalArgumentException che il GlobalExceptionHandler trasforma in 400. Un account non trovato è semanticamente 404, non un input non valido: il client non sa se l'id era sintatticamente sbagliato o semplicemente inesistente.",
    "proposed_fix": "Introdurre un'eccezione dedicata (es. ResourceNotFoundException) gestita con 404 nel GlobalExceptionHandler, distinta da IllegalArgumentException che rimane per input logicamente errati (fromAccountId == toAccountId, fondi insufficienti).",
    "applied": false
  }
]
```
