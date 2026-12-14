# Istruzioni per Claude Code sul LipariBank

Il LipariBank è un backend REST in Spring Boot 3.3 su Java 21, con i package `account`,
`movement`, `customer`, `security`, `web` e `common` sotto `com.lipari.bank`. Gli endpoint e
l'avvio sono descritti nel README.

## Review del codice

La regola che sceglie il reviewer è scritta una sola volta, nel file importato qui sotto, che
usa anche la skill `/review-pr`.

@.claude/skills/review-pr/instradamento.md

I rilievi si consegnano nel formato della skill `review-findings-format`. I reviewer non
modificano mai il codice, perché la correzione la decide chi ha chiesto la review.

## Regole caricate su richiesta

Le regole per scrivere codice sugli importi sono in `.claude/rules/importi.md` e si caricano
solo quando si lavora sui file di `movement/`, di `account/` e dei changeset.
