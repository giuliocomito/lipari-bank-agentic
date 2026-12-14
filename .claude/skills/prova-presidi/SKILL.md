---
name: prova-presidi
description: Riesegue con payload scritti a mano le prove degli hook dei reviewer (guardia, audit e formato dei rilievi) e riporta l'esito di ogni caso.
disable-model-invocation: true
allowed-tools:
  - Bash(node "${CLAUDE_SKILL_DIR}/../../hooks/prova-presidi.mjs")
---

Questo è l'esito delle prove, che lo script ha prodotto prima che tu leggessi il testo:

!`node "${CLAUDE_SKILL_DIR}/../../hooks/prova-presidi.mjs"`

Riporta la tabella così com'è. Se una riga dice FALLITO, nomina il caso, il codice atteso e
quello ottenuto, e indica quale hook di `.claude/hooks/` lo produce. Non modificare nessun file.
