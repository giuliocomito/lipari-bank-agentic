---
paths:
  - "src/main/java/com/lipari/bank/movement/**"
  - "src/main/java/com/lipari/bank/account/**"
  - "src/main/resources/db/changelog/**"
---

# Come si scrive il codice che maneggia gli importi

Questa regola vale quando la sessione scrive o modifica codice sugli importi. La review resta
compito di `amount-compliance-reviewer` e di `movement-flow-reviewer`.

- Un importo è sempre un `BigDecimal` con scala 2 e `RoundingMode` esplicito. Non si usano mai
  `double`, `float` o `new BigDecimal(double)`; si parte da una stringa o da `BigDecimal.valueOf`.
- Due importi si confrontano con `compareTo` e mai con `equals`, che considera anche la scala.
- Nel database un importo è `DECIMAL(19,2)`, e nei changeset YAML il tipo va scritto fra virgolette.
- Importi di valute diverse non si sommano né si confrontano senza una conversione dichiarata.
