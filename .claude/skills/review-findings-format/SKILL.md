---
name: review-findings-format
description: >
  Formato unico dei rilievi di code review del LipariBank. Si applica ogni volta che un
  reviewer (movement-flow, amount-compliance, api-contract, security o uno futuro) consegna i
  risultati di una review, e quando si aggregano o si confrontano rilievi di reviewer
  diversi. Non serve per scrivere o correggere codice.
user-invocable: false
---

# Formato dei rilievi di review — LipariBank

Ogni review si consegna in due parti, in quest'ordine e senza altro testo intorno.
L'hook `SubagentStop` (`.claude/hooks/findings-check.mjs`) controlla l'array JSON e
rimanda indietro il reviewer che consegna fuori formato.

## 1. Riepilogo

Una riga sola:

`<reviewer> · <file o diff revisionato> · <N> rilievi (<C> CRITICAL, <H> HIGH, <M> MEDIUM, <L> LOW)`

## 2. Rilievi

Un blocco ```json con un array. Ogni rilievo è un oggetto con questi campi, tutti
obbligatori:

| campo          | contenuto                                                                     |
|----------------|-------------------------------------------------------------------------------|
| `reviewer`     | il nome del subagent che ha fatto la review                                   |
| `severity`     | `CRITICAL`, `HIGH`, `MEDIUM` o `LOW` (vedi sotto)                             |
| `file`         | percorso dalla radice del repository, con `/`                                 |
| `line`         | numero di riga (intero) dove il difetto si vede                               |
| `check`        | il punto della checklist del reviewer, es. `"2. Concorrenza sul saldo"`       |
| `finding`      | cosa non va e quale conseguenza concreta ha, in una o due frasi              |
| `proposed_fix` | la correzione proposta, a parole o con un frammento di codice                 |
| `applied`      | sempre `false`: la correzione si propone, non si applica                      |

Nessun rilievo: array vuoto `[]` e riepilogo con `0 rilievi`. È una risposta valida.

## Gravità

- **CRITICAL** — può far perdere o duplicare denaro, violare un obbligo di legge, o dare
  a qualcuno l'accesso a conti o credenziali che non sono suoi, già in produzione.
- **HIGH** — difetto reale che si manifesta in condizioni normali (concorrenza, retry,
  input di un client, una richiesta costruita apposta).
- **MEDIUM** — difetto che richiede condizioni particolari, o che rende difficile
  ricostruire cosa è successo.
- **LOW** — miglioramento che non cambia il comportamento.

## Regole

1. Al massimo **8 rilievi**, dal più grave. Un LOW entra solo se c'è posto.
2. Ogni rilievo indica un file e una riga che esistono: niente rilievi generici.
3. Solo rilievi del proprio perimetro: quello che appartiene a un altro reviewer non
   si segnala.
4. Tono da pari a pari: niente complimenti, niente «ottimo lavoro», niente condiscendenza.
