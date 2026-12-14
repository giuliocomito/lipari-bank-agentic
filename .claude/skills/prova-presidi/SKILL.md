---
name: prova-presidi
description: Riesegue con payload scritti a mano le prove degli hook dei reviewer (guardia, audit, formato dei rilievi) e riporta l'esito di ogni caso.
disable-model-invocation: true
allowed-tools:
  - Bash(node "${CLAUDE_SKILL_DIR}/../../hooks/prova-presidi.mjs")
---

Esito delle prove, prodotto dallo script prima che tu legga questo testo:

!`node "${CLAUDE_SKILL_DIR}/../../hooks/prova-presidi.mjs"`

Riporta la tabella così com'è. Se una riga dice FALLITO, nomina il caso, il codice
atteso e quello ottenuto, e indica quale hook in `.claude/hooks/` lo produce. Non
modificare nessun file.
