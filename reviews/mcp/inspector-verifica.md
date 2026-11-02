# Verifica isolata di finbank-mcp con MCP Inspector

2 novembre 2026, LipariBank in locale (MySQL in Docker, Spring sulla 8080). Inspector in
modalità riga di comando sullo stesso comando di `.mcp.json`:

```bash
export FINBANK_USERNAME=alice FINBANK_PASSWORD=alice123   # utenti di esempio del seed locale
npx -y @modelcontextprotocol/inspector@0.17.2 --cli .venv/Scripts/python finbank-mcp/server.py --method tools/list
```

Termine di confronto, letto direttamente dal backend prima delle prove: conto 1
**900.00 EUR**, conto 2 **600.00 EUR**, conto 3 inesistente (404).

## Cosa espone

| primitiva | nome | note |
|---|---|---|
| tool | `get_account_balance` | `account_id` intero > 0; `readOnlyHint: true` |
| tool | `list_recent_movements` | `account_id` intero > 0, `limit` intero 1–20; `readOnlyHint: true` |
| tool | `simulate_transfer_what_if` | `from_account_id`, `to_account_id` interi > 0, `amount` decimale; `readOnlyHint: true` |
| resource | `finbank://policy/bonifici` | Markdown |
| resource | `finbank://policy/aml` | Markdown |
| prompt | `review_movimenti_con_dati_reali` | argomento `file` |

## Chiamate

| chiamata | risposta |
|---|---|
| `get_account_balance(1)` | `{"account_id":1,"balance":"900.00","currency":"EUR","status":"ACTIVE"}` |
| `get_account_balance(99)` | errore: «Il conto 99 non esiste nel LipariBank.» |
| `list_recent_movements(2)` | un movimento `TRANSFER_IN` di 100.00 dal conto 1, `troncato: false` |
| `list_recent_movements(1, limit=500)` | errore di validazione: `limit` deve essere ≤ 20 |
| `simulate_transfer_what_if(1, 2, 100.00)` | `ammesso`, prima 900.00 / 600.00, dopo 800.00 / 700.00, `denaro_mosso: false` |
| `simulate_transfer_what_if(1, 2, -50)` | `rifiutato`, Policy bonifici art. 4 |
| `simulate_transfer_what_if(1, 2, 6000)` | `rifiutato`, Policy bonifici art. 3 (saldo insufficiente); Policy AML art. 1 |
| `simulate_transfer_what_if(1, 1, 12.345)` | `rifiutato`, Policy bonifici art. 5 e art. 4 |
| `simulate_transfer_what_if(1, 99, 10)` | errore: «Il conto 99 non esiste nel LipariBank.» |
| backend su una porta chiusa | errore: «Il LipariBank non risponde … nessun dato restituito.» |
| senza `FINBANK_PASSWORD` | errore: «Il server non ha credenziali verso il LipariBank …» |

Saldi letti dal backend **dopo** tutte le simulazioni: 900.00 e 600.00, invariati.

Due difetti trovati qui e corretti prima del collegamento: l'importo dichiarato come
stringa veniva rifiutato quando arrivava come numero (ora è un decimale che accetta
entrambi), e il saldo usciva come `900.0` perché il JSON del backend veniva letto in
virgola mobile (ora è letto in decimale e conserva la scala).
