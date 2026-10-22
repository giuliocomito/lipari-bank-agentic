# Run trace — limite di 5.000 EUR (perimetro compliance importi)

- Prompt: `voglio introdurre un limite di 5.000 euro per singolo bonifico: rivedi come oggi MovementService e TransferRequest gestiscono l'importo e dimmi cosa manca`
- Subagent partiti: `amount-compliance-reviewer`
- Sessione: `claude -p` sul repository, 22/10/2026

---

`amount-compliance-reviewer` · `MovementService.java` / `TransferRequest.java` · 5 rilievi (1 CRITICAL, 2 HIGH, 1 MEDIUM, 1 LOW)

```json
[
  {
    "reviewer": "amount-compliance-reviewer",
    "severity": "CRITICAL",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 24,
    "check": "3. Limiti — limite per operazione applicato lato server",
    "finding": "transfer() non applica alcun limite massimo per singolo bonifico. Un client che bypassa il controller può eseguire un trasferimento di importo arbitrario. Il limite di 5.000 EUR richiesto non esiste né nel DTO né nel service.",
    "proposed_fix": "Aggiungere in transfer(), prima della verifica del saldo: `if (req.getAmount().compareTo(new BigDecimal(\"5000.00\")) > 0) { throw new IllegalArgumentException(\"amount exceeds per-transfer limit of EUR 5,000\"); }`. Il controllo deve stare nel service, non solo nell'annotation del DTO.",
    "applied": false
  },
  {
    "reviewer": "amount-compliance-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/dto/TransferRequest.java",
    "line": 18,
    "check": "2. Validazione dell'importo — al più due decimali (@Digits)",
    "finding": "L'unica constraint sull'importo è @DecimalMin(\"0.01\"). Manca @Digits(integer=..., fraction=2): il DTO accetta valori con più di due decimali (es. 100.001). Se il valore arriva nel service con scala > 2, le operazioni aritmetiche possono produrre risultati inattesi rispetto alla colonna DECIMAL(19,2) del DB.",
    "proposed_fix": "Aggiungere `@Digits(integer = 13, fraction = 2)` sul campo amount in TransferRequest.",
    "applied": false
  },
  {
    "reviewer": "amount-compliance-reviewer",
    "severity": "HIGH",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 24,
    "check": "6. Audit trail regolamentare — userId e correlationId persistiti",
    "finding": "La tabella movement non ha colonne user_id né correlation_id. Il service non persiste chi ha disposto l'operazione né il correlationId della richiesta HTTP: senza l'identità del disponente non è possibile ricostruire la paternità dell'operazione in sede di indagine AML.",
    "proposed_fix": "Aggiungere user_id (BIGINT NOT NULL) e correlation_id (VARCHAR(36) NOT NULL) alla tabella movement con un nuovo changeset Liquibase. In MovementService valorizzarli — da SecurityContext e header HTTP — su entrambi i movimenti (TRANSFER_OUT e TRANSFER_IN) prima del save.",
    "applied": false
  },
  {
    "reviewer": "amount-compliance-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 38,
    "check": "1. Tipo e scala — RoundingMode esplicito",
    "finding": "subtract() e add() su BigDecimal non specificano RoundingMode. Se l'importo ha scala > 2, il risultato può eccedere la scala 2 del DB e causare un'eccezione non gestita a runtime o un troncamento silenzioso via JDBC.",
    "proposed_fix": "All'inizio di transfer(), normalizzare l'importo: `BigDecimal amount = req.getAmount().setScale(2, RoundingMode.HALF_EVEN);` e usare questa variabile in tutto il metodo.",
    "applied": false
  },
  {
    "reviewer": "amount-compliance-reviewer",
    "severity": "LOW",
    "file": "src/main/java/com/lipari/bank/movement/MovementService.java",
    "line": 34,
    "check": "7. Valuta — importi di valute diverse non si sommano senza conversione",
    "finding": "Il service non verifica che i due conti abbiano la stessa valuta prima del trasferimento. Un bonifico tra un conto EUR e uno USD produrrebbe movimenti con importi numericamente identici ma in valute diverse, senza conversione.",
    "proposed_fix": "Dopo il caricamento dei due Account: `if (!from.getCurrency().equals(to.getCurrency())) { throw new IllegalArgumentException(\"currency mismatch: cross-currency transfers require explicit conversion\"); }`",
    "applied": false
  }
]
```

Il rilievo CRITICAL è il punto di partenza obbligatorio: il limite dei 5.000 EUR va messo nel service (non basta l'annotation sul DTO, che un chiamante interno può aggirare). I due HIGH sono prerequisiti pratici — senza `@Digits` e senza `setScale` il limite stesso può essere eluso con un importo a scala > 2.
