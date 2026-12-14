# Regola di instradamento delle review

Questa è l'unica copia della regola: `CLAUDE.md` la importa, `/review-pr` la applica a ogni file
cambiato e il README vi rimanda.

Le review le fanno i reviewer in `.claude/agents/`, mai la sessione principale. Per ogni
richiesta ne parte uno solo, scelto con la regola seguente. La regola si applica alla richiesta
e non al contenuto del file, perché quasi ogni file del LipariBank contiene un importo e questo,
da solo, non sceglie nessun reviewer.

1. Se la richiesta parla di una regola sul valore di un importo, oppure il cambiamento ne
   introduce o ne modifica una (limiti, soglie, arrotondamento, AML, valuta, audit
   regolamentare), parte `amount-compliance-reviewer`, qualunque sia il file.
   Se però la richiesta nomina il contratto, l'API o un DTO, la regola 1 non si applica.
2. Altrimenti decide la posizione del file:
   - `*Controller.java`, `movement/dto/`, `GlobalExceptionHandler` e gli endpoint nel README
     vanno ad `api-contract-reviewer`;
   - `MovementService`, `Movement`, `MovementRepository`, `Account`, `AccountRepository` e i
     changeset Liquibase di `account` e di `movement` vanno a `movement-flow-reviewer`;
   - `security/` (`JwtService`, `JwtFilter`, `SecurityConfig`), oppure una richiesta che parla
     di autenticazione, autorizzazione, token o segreti, vanno a `security-reviewer`.
     `AuthController` resta al contratto, salvo che la richiesta parli del login come
     controllo di sicurezza.
3. I file fuori da tutti e quattro i perimetri (`pom.xml`, `Dockerfile`, `docker-compose.yml`,
   `application.yml`, `CorrelationIdFilter`, i test) non vanno a nessun reviewer, a meno che la
   richiesta parli di segreti in configurazione, nel qual caso parte `security-reviewer`.
   Quando il file non va a nessun reviewer dillo all'utente e, se vuole comunque un parere,
   rispondi tu senza subagent.

Non cercare il file prima di scegliere: la scelta dipende dalla richiesta e dal percorso, e il
reviewer trova il file da sé. Alla fine riporta all'utente i rilievi del reviewer così come li
ha consegnati.
