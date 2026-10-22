# Run trace — caso difficile MovementController

- Prompt: `fammi la review di MovementController.java`
- Subagent partiti: `api-contract-reviewer`
- Sessione: `claude -p` sul repository, 22/10/2026

---

`api-contract-reviewer · src/main/java/com/lipari/bank/movement/MovementController.java · 5 rilievi (0 CRITICAL, 3 HIGH, 2 MEDIUM, 0 LOW)`

```json
[
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementController.java",
    "line": 26,
    "check": "2. Niente entity sul filo",
    "finding": "GET /api/movements restituisce List<Movement>, che è un'entity JPA. Il client riceve campi interni come accountId, counterpartyAccountId, type, executedAt esattamente come sono nel DB: qualsiasi refactoring dello schema diventa una breaking change automatica, e il contratto è vincolato alla struttura della tabella.",
    "proposed_fix": "Introdurre un MovementResponse DTO con i soli campi che il client deve vedere (es. id, type, amount, counterpartyAccountId, description, executedAt), e restituire List<MovementResponse>. Il mapping entity→DTO va fatto nel service o nel controller.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementController.java",
    "line": 26,
    "check": "6. Esposizione dei dati (IDOR)",
    "finding": "GET /api/movements?accountId=1 accetta qualunque accountId senza verificare che il conto appartenga all'utente autenticato. Alice può passare accountId=2 e leggere i movimenti di Bob. Non esiste nessuna guardia sul principal.",
    "proposed_fix": "Nel metodo listByAccount, ricavare il principal da SecurityContextHolder, risolvere gli accountId associati all'utente e lanciare 403 se accountId non è tra quelli autorizzati. In alternativa, esporre il path come /api/accounts/{id}/movements e validare l'owner dell'account nella stessa chiamata.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementController.java",
    "line": 26,
    "check": "6. Esposizione dei dati — liste paginate e limitate",
    "finding": "listByAccount restituisce l'intera storia del conto senza paginazione né limite. Su un conto attivo con migliaia di movimenti la risposta è unbounded: rischio OOM sul server e payload ingestibile per il client.",
    "proposed_fix": "Aggiungere Pageable come parametro (Spring MVC lo risolve automaticamente da ?page=0&size=20) e cambiare il tipo di ritorno in Page<MovementResponse> o ResponseEntity<List<MovementResponse>> con header X-Total-Count. Documentare i parametri nel README.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/common/GlobalExceptionHandler.java",
    "line": 14,
    "check": "4. Formato degli errori",
    "finding": "Il GlobalExceptionHandler non gestisce MethodArgumentNotValidException. Quando @Valid su TransferRequest fallisce, Spring risponde con il proprio formato di default invece del formato contrattuale {timestamp, status, error, message, correlationId}. Il client vede due formati di errore diversi a seconda del tipo di validazione.",
    "proposed_fix": "Aggiungere un @ExceptionHandler(MethodArgumentNotValidException.class) che estrae i messaggi di violazione dei constraint e li inserisce nel campo message del formato standard, restituendo 400.",
    "applied": false
  },
  {
    "reviewer": "api-contract-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/movement/MovementController.java",
    "line": 17,
    "check": "1. Compatibilità — dipendenza diretta dal repository nel controller",
    "finding": "Il controller inietta MovementRepository direttamente (riga 17) e lo chiama alla riga 27, bypassando il service layer. Qualsiasi cambio nell'implementazione della persistenza richiede modifiche al controller, aumentando il rischio di breaking change involontarie.",
    "proposed_fix": "Spostare findByAccountIdOrderByExecutedAtDesc dentro MovementService esposto come listByAccount(Long accountId, Pageable pageable). Il controller chiama solo il service, niente repository.",
    "applied": false
  }
]
```
