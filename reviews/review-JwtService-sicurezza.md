# Run trace — il quarto reviewer parte da solo

Sessione interattiva di Claude Code (estensione VS Code), 26 ottobre 2026. Richiesta
senza nominare nessun reviewer: `fammi la review di JwtService.java`. Per la regola di
`CLAUDE.md` un file di `security/` va a `security-reviewer`, ed è partito lui solo.

security-reviewer · src/main/java/com/lipari/bank/security/JwtService.java · 2 rilievi (1 CRITICAL, 0 HIGH, 1 MEDIUM, 0 LOW)

```json
[
  {
    "reviewer": "security-reviewer",
    "severity": "CRITICAL",
    "file": "src/main/java/com/lipari/bank/security/JwtService.java",
    "line": 13,
    "check": "1. Segreti",
    "finding": "La chiave di firma JWT è una costante nel sorgente, quindi committata nel repository e identica in ogni ambiente. Chiunque abbia accesso al codice può forgiare un token valido per qualsiasi username e agire come quel cliente su conti non suoi.",
    "proposed_fix": "Rimuovere la costante e leggere la chiave da variabile d'ambiente o secret manager, ad esempio @Value(\"${security.jwt.secret}\") con valore in application.yml come ${JWT_SECRET} senza default. Il segreto va decodificato (Base64) e deve essere di almeno 256 bit per HS256, con avvio fallito se manca. Ruotare la chiave attuale, da considerare compromessa.",
    "applied": false
  },
  {
    "reviewer": "security-reviewer",
    "severity": "MEDIUM",
    "file": "src/main/java/com/lipari/bank/security/JwtService.java",
    "line": 18,
    "check": "2. Token JWT",
    "finding": "SECRET.getBytes() usa il charset di default della piattaforma, quindi la chiave derivata può cambiare tra ambienti e i token risultano non verificabili o la chiave più debole del previsto. L'algoritmo non è fissato esplicitamente: dipende dalla lunghezza della chiave, e signWith/verifyWith non ne dichiarano uno.",
    "proposed_fix": "Costruire la chiave da byte decodificati (Decoders.BASE64.decode(secret)) e indicare l'algoritmo in firma con signWith(key, Jwts.SIG.HS256). In parsing mantenere verifyWith(key) con la stessa chiave, e valutare di aggiungere issuer e controllo su requireIssuer.",
    "applied": false
  }
]
```
