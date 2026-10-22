# Run trace — review MovementService (perimetro movimenti)

- Prompt: `fammi la review di src/main/java/com/lipari/bank/movement/MovementService.java`
- Subagent partiti: `movement-flow-reviewer`
- Sessione: `claude -p` sul repository, 22/10/2026

---

movement-flow-reviewer · src/main/java/com/lipari/bank/movement/MovementService.java · 5 rilievi (1 CRITICAL, 2 HIGH, 1 MEDIUM, 1 LOW)

```json
[
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "CRITICAL",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 29,
    "check": "2. Concorrenza sul saldo",
    "finding": "I due conti vengono letti con findById standard, senza lock pessimistico né @Version su Account. Due bonifici concorrenti sugli stessi conti leggono lo stesso saldo, lo decrementano entrambi e riscrivono: un aggiornamento viene perso, il saldo finale non riflette entrambe le operazioni e il denaro viene duplicato o cancellato.",
    "proposed_fix": "Aggiungere in AccountRepository findByIdForUpdate(Long id) con @Lock(LockModeType.PESSIMISTIC_WRITE). In alternativa, aggiungere @Version private Long version su Account per optimistic locking. In entrambi i casi acquisire i lock in ordine deterministico (es. min(id) prima di max(id)) per evitare deadlock.",
    "applied": false
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 24,
    "check": "5. Chi può addebitare",
    "finding": "Il service riceve fromAccountId dal client senza confrontarlo con l'utente autenticato. Chiunque abbia un token valido può addebitare il conto di un altro cliente indicandone l'accountId nel body.",
    "proposed_fix": "Passare al metodo transfer il Principal (o il customerId estratto dal JWT) e verificare che from.getCustomerId() corrisponda all'utente autenticato prima di procedere.",
    "applied": false
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 34,
    "check": "4. Stato dei conti",
    "finding": "Il metodo non verifica che from.getStatus() e to.getStatus() siano ACTIVE. Un conto CLOSED o BLOCKED può essere addebitato o accreditato senza restrizioni.",
    "proposed_fix": "Aggiungere prima della verifica del saldo: if (!\"ACTIVE\".equals(from.getStatus())) throw new IllegalStateException(\"source account is not active\"); if (!\"ACTIVE\".equals(to.getStatus())) throw new IllegalStateException(\"target account is not active\");",
    "applied": false
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 43,
    "check": "7. Ricostruibilità",
    "finding": "I movimenti TRANSFER_OUT e TRANSFER_IN non condividono nessun identificativo comune. Non esiste modo di ricondurre il TRANSFER_IN al suo TRANSFER_OUT corrispondente solo dai dati in tabella, rendendo impossibile la riconciliazione automatica.",
    "proposed_fix": "Aggiungere un campo transferId (UUID) su Movement, generarlo una sola volta prima di creare i due movimenti e salvarlo su entrambi.",
    "applied": false
  },
  {
    "reviewer": "movement-flow-reviewer",
    "severity": "LOW",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 34,
    "check": "4. Stato dei conti",
    "finding": "Non viene verificato che from.getCurrency() e to.getCurrency() coincidano. Se in futuro si ammettessero conti in valuta diversa da EUR, il trasferimento sottrarrebbe importi in valute diverse senza conversione.",
    "proposed_fix": "Aggiungere: if (!from.getCurrency().equals(to.getCurrency())) throw new IllegalArgumentException(\"currency mismatch\");",
    "applied": false
  }
]
```
