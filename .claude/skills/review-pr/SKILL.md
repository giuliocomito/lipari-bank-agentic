---
name: review-pr
description: Review dei file cambiati rispetto a un riferimento git (main se non è indicato), con un reviewer per file scelto dalla regola di instradamento
argument-hint: "[riferimento git, es. main o HEAD~1]"
disable-model-invocation: true
allowed-tools: Bash(git diff:*), Bash(git log:*), Bash(git show:*), Agent, Task
---

Fai la review dei cambiamenti rispetto a `$ARGUMENTS`, oppure rispetto a `main` se l'argomento è vuoto.

1. Elenca i file cambiati con `git diff --name-only $ARGUMENTS...HEAD`, oppure con `main...HEAD`.
2. Per ogni file applica la regola di [instradamento.md](instradamento.md), che `CLAUDE.md` ha
   già caricato nel contesto, e scegli un solo reviewer, oppure nessuno se il file è fuori da
   tutti i perimetri. Prima di lanciare i reviewer scrivi la tabella che associa ogni file al
   suo reviewer.
3. Lancia i reviewer scelti, ciascuno sui suoi file e sul diff di quei file.
4. Riporta i rilievi così come li hanno consegnati, nel formato della skill
   `review-findings-format`, raggruppati per reviewer. Chiudi con il conteggio per gravità e con
   l'elenco dei file che non sono andati a nessun reviewer.

Non modificare nessun file, perché la correzione la decide chi ha chiesto la review.
