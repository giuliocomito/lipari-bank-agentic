---
name: review-findings-format
description: >
  Formato unico dei rilievi di code review del LipariBank. Si applica ogni volta che un
  reviewer (movement-flow, amount-compliance, api-contract, security o uno futuro) consegna i
  risultati di una review, e quando si aggregano o si confrontano rilievi di reviewer diversi.
  Non serve per scrivere o correggere codice.
user-invocable: false
---

# Formato dei rilievi di review del LipariBank

Ogni review si consegna in due parti, in quest'ordine e senza altro testo intorno. L'hook
`SubagentStop` (`.claude/hooks/findings-check.mjs`) controlla l'array JSON e rimanda indietro
il reviewer che consegna fuori formato.

## 1. Riepilogo

Il riepilogo occupa una riga sola:

`<reviewer> · <file o diff revisionato> · <N> rilievi (<C> CRITICAL, <H> HIGH, <M> MEDIUM, <L> LOW)`

## 2. Rilievi

I rilievi stanno in un blocco ```json che contiene un array. Ogni rilievo è un oggetto con i
campi seguenti, tutti obbligatori.

| campo          | contenuto                                                                     |
|----------------|-------------------------------------------------------------------------------|
| `reviewer`     | il nome del subagent che ha fatto la review                                   |
| `severity`     | `CRITICAL`, `HIGH`, `MEDIUM` o `LOW`, secondo le definizioni qui sotto        |
| `file`         | il percorso dalla radice del repository, con `/`                              |
| `line`         | il numero di riga, intero, in cui si vede il difetto                          |
| `check`        | il punto della checklist del reviewer, per esempio `"2. Concorrenza sul saldo"` |
| `finding`      | che cosa non va e quale conseguenza concreta ha, in una o due frasi           |
| `proposed_fix` | la correzione proposta, a parole o con un frammento di codice                 |
| `applied`      | sempre `false`, perché la correzione si propone e non si applica              |

Se non ci sono rilievi, l'array è vuoto (`[]`) e il riepilogo dice `0 rilievi`: è una risposta valida.

## Gravità

- `CRITICAL`: il difetto può far perdere o duplicare denaro, violare un obbligo di legge o dare
  a qualcuno l'accesso a conti o credenziali che non sono suoi, già in produzione.
- `HIGH`: è un difetto reale che si manifesta in condizioni normali, come la concorrenza, un
  retry, l'input di un client o una richiesta costruita apposta.
- `MEDIUM`: il difetto richiede condizioni particolari, oppure rende difficile ricostruire che
  cosa è successo.
- `LOW`: è un miglioramento che non cambia il comportamento.

## Regole

1. Consegna al massimo 8 rilievi, dal più grave. Un `LOW` entra solo se c'è posto.
2. Ogni rilievo indica un file e una riga che esistono; non sono ammessi rilievi generici.
3. Segnala solo i rilievi del tuo perimetro; ciò che appartiene a un altro reviewer non si segnala.
4. Usa un tono da pari a pari, senza complimenti, senza «ottimo lavoro» e senza condiscendenza.
