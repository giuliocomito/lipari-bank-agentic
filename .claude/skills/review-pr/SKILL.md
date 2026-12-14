---
name: review-pr
description: Review dei file cambiati rispetto a un riferimento (default main), un reviewer per file secondo la regola di instradamento
argument-hint: "[riferimento git, es. main o HEAD~1]"
disable-model-invocation: true
allowed-tools: Bash(git diff:*), Bash(git log:*), Bash(git show:*), Agent, Task
---

Fai la review dei cambiamenti rispetto a `$ARGUMENTS` (se è vuoto, rispetto a `main`).

1. Elenca i file cambiati con `git diff --name-only $ARGUMENTS...HEAD` (o `main...HEAD`).
2. Per ogni file applica la regola di [instradamento.md](instradamento.md), che `CLAUDE.md`
   ha già caricato nel contesto, e scegli **un solo** reviewer, o nessuno se il file è
   fuori da tutti i perimetri. Scrivi la tabella file → reviewer prima di partire.
3. Lancia i reviewer scelti, ciascuno sui suoi file e sul diff di quei file.
4. Riporta i rilievi così come li hanno consegnati, nel formato della skill
   `review-findings-format`, raggruppati per reviewer. Chiudi con il conteggio per
   gravità e con l'elenco dei file che non sono andati a nessun reviewer.

Non modificare nessun file: la correzione la decide chi ha chiesto la review.
