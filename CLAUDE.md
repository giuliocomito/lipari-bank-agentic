# LipariBank — istruzioni per Claude Code

Backend REST Spring Boot 3.3 su Java 21 (`com.lipari.bank`): `account`, `movement`,
`customer`, `security`, `web`, `common`. Il README descrive endpoint e avvio.

## Review del codice

La regola che sceglie il reviewer è scritta una volta sola, nel file importato qui sotto,
che usa anche la skill `/review-pr`:

@.claude/skills/review-pr/instradamento.md

I rilievi si consegnano nel formato della skill `review-findings-format`, e i reviewer
non modificano mai il codice: la correzione la decide chi ha chiesto la review.

## Regole caricate su richiesta

Le regole per scrivere codice sugli importi stanno in `.claude/rules/importi.md` e si
caricano solo quando si lavora sui file di `movement/`, `account/` e dei changeset.
