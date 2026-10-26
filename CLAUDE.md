# LipariBank — istruzioni per Claude Code

Backend REST Spring Boot 3.3 su Java 21 (`com.lipari.bank`): `account`, `movement`,
`customer`, `security`, `web`, `common`. Il README descrive endpoint e avvio.

## Review del codice

Le review passano dai reviewer in `.claude/agents/`, mai dalla sessione principale.
Per ogni richiesta ne parte **uno solo**, scelto con questa regola, che si applica
alla **richiesta** e non al contenuto del file (quasi ogni file del LipariBank contiene
un importo: questo da solo non sceglie niente):

1. **La richiesta parla di una regola sul valore di un importo**, o il cambiamento ne
   introduce o modifica una (limiti, soglie, arrotondamento, AML, valuta, audit
   regolamentare) → `amount-compliance-reviewer`, qualunque sia il file.
   Se la richiesta nomina il contratto, l'API o un DTO, la regola 1 non scatta.
2. Altrimenti decide **dove sta il file**:
   - `*Controller.java`, `movement/dto/`, `GlobalExceptionHandler`, endpoint nel
     README → `api-contract-reviewer`
   - `MovementService`, `Movement`, `MovementRepository`, `Account`,
     `AccountRepository`, changeset Liquibase di `account`/`movement` →
     `movement-flow-reviewer`
   - `security/` (`JwtService`, `JwtFilter`, `SecurityConfig`), oppure una richiesta
     che parla di autenticazione, autorizzazione, token o segreti →
     `security-reviewer`. `AuthController` resta al contratto, salvo che la richiesta
     parli del login come controllo di sicurezza.
3. File fuori da tutti e quattro i perimetri (`pom.xml`, `Dockerfile`,
   `docker-compose.yml`, `application.yml`, `CorrelationIdFilter`, test): **nessun
   reviewer**, a meno che la richiesta parli di segreti in configurazione (allora
   `security-reviewer`).
   Dillo, e se l'utente vuole comunque un parere rispondi tu, senza subagent.

Non serve cercare il file prima di scegliere: la scelta dipende dalla richiesta e dal
percorso, e il reviewer il file lo trova da sé. Alla fine riporta all'utente i rilievi
del reviewer così come li ha consegnati.

I rilievi si consegnano nel formato della skill `review-findings-format`, e i reviewer
non modificano mai il codice: la correzione la decide chi ha chiesto la review.
