# Giorno 1: reviewer, permessi e hook del LipariBank

## Che cosa chiede il Project Work

Il Project Work del Giorno 1 chiede di configurare Claude Code sul repository del LipariBank
in modo che le review del codice siano affidate a subagent specializzati, con perimetri
disgiunti: il flusso dei movimenti, la compliance sugli importi e il contratto dell'API. Al
Giorno 2 ho aggiunto un quarto reviewer, `security-reviewer`. Ogni subagent deve avere una
description che dica quando parte e quando no, e un'allowlist minima degli strumenti. La
consegna chiede inoltre una skill per il formato comune dei rilievi, un hook che impedisca ai
reviewer di scrivere, provato nei due sensi, e la sezione «Claude Code Assets» del README.
Nel rifacimento ho corretto quattro difetti e aggiunto cinque miglioramenti. La versione di
Claude Code installata è la 2.1.179 (`claude --version`), e alcune scelte dipendono da questo
numero.

## Come trovare le funzionalità nel codice

Il comando `python scripts/indice_corso.py` stampa, giorno per giorno, ogni funzionalità del
corso con i file e le righe in cui l'ho implementata; con un argomento, per esempio
`python scripts/indice_corso.py stop_hook`, mostra solo le voci che lo contengono. Nel codice
JavaScript ogni punto è segnato da un commento `// @corso <etichetta>`, quindi in VS Code basta
cercare `@corso hook-exit-2` in tutto il progetto con Ctrl+Maiusc+F. Nei file Markdown e JSON,
che non hanno etichette, lo script trova le posizioni con un'ancora testuale, come la chiave
`"deny"` in `settings.json`.

## Funzionalità del corso

| Funzionalità | Etichetta | File | Come |
|---|---|---|---|
| settings.json di progetto | `settings-progetto` | `.claude/settings.json` | Permessi e hook stanno in un file versionato e condiviso dal team; Git ignora solo il file locale e i registri. |
| Regole `deny` | `permessi-deny` | `.claude/settings.json` | Impediscono di leggere `.env`, chiavi e file locali con credenziali, e di modificare hook e settings. |
| Regole `ask` | `permessi-ask` | `.claude/settings.json` | `Bash(git push *)` chiede sempre conferma, anche per `git push` senza argomenti. |
| Sintassi dei percorsi | `permessi-percorsi` | `.claude/settings.json` | `**/` cerca a ogni profondità e `/` ancora il percorso al progetto; una regola `Edit` copre tutti gli strumenti che scrivono. |
| Regole `allow` | nessuna | `.claude/settings.json` | Le ho tolte, perché erano ridondanti e troppo larghe (correzione 4). |
| Hook `PreToolUse` | `hook-pretooluse` | `settings.json`, `reviewer-guard.mjs` | La guardia gira prima di ogni chiamata di strumento. |
| Hook `PostToolUse` | `hook-posttooluse` | `settings.json`, `review-audit.mjs` | L'audit registra le chiamate dei reviewer. |
| Hook `SubagentStop` | `hook-subagentstop` | `settings.json`, `findings-check.mjs` | Il controllo del formato gira quando un reviewer ha finito. |
| Matcher | `hook-matcher` | `.claude/settings.json` | Il matcher è `"*"` su tutti e tre gli eventi, e il filtro sui reviewer sta negli script. |
| Payload su stdin | `hook-stdin` | `reviewers.mjs` | `leggiPayload()` legge il JSON e restituisce `null` se non è un oggetto. |
| `agent_type` | `hook-agent-type` | i tre hook | Il campo vale il `name` del subagent e manca nella sessione principale. |
| Exit 2 e stderr | `hook-exit-2` | `reviewer-guard.mjs` | `blocca()` scrive il motivo su stderr, che arriva al modello, ed esce con 2. |
| Fail-closed | `hook-fail-closed` | `reviewer-guard.mjs`, `settings.json` | Un payload illeggibile blocca; `\|\| exit 2` blocca se `node` manca o lo script si rompe. |
| Uscita JSON | `hook-uscita-json` | `findings-check.mjs` | `decision: "block"` tiene il reviewer al lavoro e `reason` gli spiega che cosa correggere. |
| `stop_hook_active` | `hook-stop-hook-active` | `findings-check.mjs` | Al secondo tentativo l'hook non insiste, così non si crea un ciclo. |
| Timeout | `hook-timeout` | `.claude/settings.json` | Ogni gestore ha dieci secondi. |
| `CLAUDE_PROJECT_DIR` | `claude-project-dir` | `settings.json`, `reviewers.mjs` | Dà il percorso degli script e del registro di audit. |
| Allowlist per ruolo | `lista-bianca-reviewer` | `reviewers.mjs`, `reviewer-guard.mjs` | Un solo elenco dei reviewer con i loro strumenti, importato dai tre hook. |
| Bash ristretto a git in lettura | `git-sola-lettura` | `reviewer-guard.mjs`, `git-in-lettura.json` | Passano solo i sottocomandi e le opzioni dell'elenco, scritti con caratteri che la shell non trasforma e con percorsi interni al repository. |
| Audit dei reviewer | `audit-reviewer` | `review-audit.mjs`, `reviewers.mjs` | Una riga JSON per chiamata in `.claude/logs/review-audit.log`, ignorato da Git. |
| CLAUDE.md di progetto | `claude-md` | `CLAUDE.md` | Una ventina di righe, contro il limite di 200 indicato dalla documentazione. |
| Import `@percorso` | `claude-md-import` | `CLAUDE.md` | Importa `instradamento.md`, l'unica copia della regola di instradamento. |
| Regole con `paths` | `rules-paths` | `.claude/rules/importi.md` | Le regole sugli importi entrano nel contesto solo sui file di `movement/`, `account/` e dei changeset. |
| Subagent | `subagent` | `.claude/agents/*.md` | Quattro reviewer; il corpo di ogni file è il system prompt. |
| `description` | `subagent-description` | `.claude/agents/*.md` | Lessico di dominio e frasi «NON usarlo per…» che dicono quando non partire. |
| `tools` | `subagent-tools` | `.claude/agents/*.md` | `Read, Grep, Glob, Bash`, più cinque strumenti di `finbank-mcp` per i movimenti. |
| `model` | `subagent-model` | `.claude/agents/*.md` | `sonnet`, che resta anche se la sessione passa a Opus. |
| `skills` | `subagent-skills` | `.claude/agents/*.md` | La skill del formato è precaricata in ogni reviewer. |
| `maxTurns` | `subagent-maxturns` | `.claude/agents/*.md` | 20 per i movimenti e 15 per gli altri (miglioramento E). |
| Skill | `skill` | `.claude/skills/` | Tre skill: il formato, `/review-pr` e `/prova-presidi`. |
| Skill solo per il modello | `skill-solo-modello` | `review-findings-format/SKILL.md` | `user-invocable: false` la toglie dal menu `/`. |
| Skill solo per l'utente | `skill-solo-utente` | `prova-presidi/SKILL.md`, `review-pr/SKILL.md` | `disable-model-invocation: true` ne fa due slash command. |
| `allowed-tools` | `skill-allowed-tools` | `prova-presidi/SKILL.md`, `review-pr/SKILL.md` | Pre-approva i comandi della skill senza restringere gli altri. |
| Iniezione di un comando | `skill-iniezione-comando` | `prova-presidi/SKILL.md` | `` !`node …/prova-presidi.mjs` `` mette l'uscita dello script nel prompt prima che il modello lo legga. |
| `$ARGUMENTS` | `skill-arguments` | `review-pr/SKILL.md` | Il riferimento git passato al comando, descritto da `argument-hint`. |
| Formato dei rilievi | `formato-rilievi` | `review-findings-format/SKILL.md`, `findings-check.mjs` | La skill chiede il formato e l'hook lo impone. |
| Prove dei presidi | `prova-presidi` | `.claude/hooks/prova-presidi.mjs` | 83 casi con payload scritti a mano, compresa la sessione principale che non va bloccata. |
| Finestra di contesto, compattazione, `/rewind` | nessuna | | Sono comportamenti della sessione che nessun file configura; i reviewer lavorano comunque in un contesto separato. |
| `--bare` e `claude "compito"` | nessuna | | `--bare` salterebbe proprio reviewer e presidi; per i job automatici serve `claude -p`, che al Giorno 2 uso tramite l'SDK. |
| Chiave `env` | nessuna | | Le credenziali di `finbank-mcp` arrivano dall'ambiente tramite `.mcp.json` e non vanno scritte in un file condiviso. |
| Modalità di permesso | nessuna | | Le sceglie chi lancia la sessione; l'hook vale in tutte, ed è per questo che il presidio sta lì. |
| Regole `Agent(nome)`, `WebFetch(domain:…)`, `mcp__server__*` | nessuna | | Valgono per tutta la sessione; la lista bianca fa lo stesso lavoro per ciascun ruolo. |
| Sandbox | nessuna | | I reviewer eseguono solo git in lettura, già ristretto dalla guardia. |
| `CLAUDE.local.md`, CLAUDE.md utente e gestito, memoria automatica | nessuna | | Appartengono alla persona o all'organizzazione e non entrano in un repository condiviso. |
| `disallowedTools`, `permissionMode`, `hooks`, `mcpServers`, `effort`, `isolation`, `memory` nel subagent | nessuna | | `tools` elenca già il necessario, `permissionMode` è ignorato nelle modalità permissive, `hooks` nel frontmatter non vale in una run `-p` su una cartella mai accettata, `finbank-mcp` è già in `.mcp.json`. |
| `@agent-nome` e `claude --agent` | nessuna | | Il corso chiede di mostrare che la sessione sceglie da sola il reviewer. |
| `disallowed-tools`, `context: fork`, `paths`, `hooks` nelle skill | nessuna | | `/review-pr` deve girare nella sessione principale, perché è lì che si lancia lo strumento `Agent`. |
| Matcher come espressione regolare e campo `if` | nessuna | | Ho preferito tenere l'elenco dei reviewer in un solo punto, negli script. |
| `hookSpecificOutput.permissionDecision` | nessuna | | Per bloccare basta l'exit 2; l'uscita JSON la uso dove serve, in `SubagentStop`. |
| `UserPromptSubmit`, `SessionStart`, `SessionEnd` | nessuna | | Non hanno un compito in questo giorno; il primo servirebbe a fermare un IBAN incollato nel prompt. |
| `onFailure: "block"` | nessuna | | Richiede la 2.1.295; per ora `\|\| exit 2` copre il caso di `node` assente. |
| Scanner di segreti e test dopo ogni modifica | nessuna | | Riguardano chi scrive il codice, mentre questo giorno governa chi lo rivede. |
| `effort`, costo e prompt caching | nessuna | | La misura dei costi arriva al Giorno 2, nella suite. |
| OpenCode | nessuna | | Il progetto segue il percorso con Claude Code. |

## Che cosa ho corretto e che cosa ho aggiunto

Correzione 1, il presidio blocca anche quando si guasta. Secondo la pagina degli hook
(https://code.claude.com/docs/en/hooks) exit 0 è un successo, exit 2 blocca e ogni altro codice
è un errore che non blocca. Nella consegna un payload `null` faceva uscire la guardia con 1,
quindi lasciava passare. Ora `leggiPayload()` restituisce `null` per tutto ciò che non è un
oggetto e la guardia blocca. Per il caso in cui lo script non parte, la 2.1.179 non ha ancora
`onFailure`, quindi ho chiuso il comando in `settings.json` con `|| exit 2`: se `node` manca la
shell restituisce 127, se lo script si rompe restituisce 1, e in entrambi i casi l'azione si
blocca. Il prezzo è che senza `node` si ferma anche la sessione principale. Un timeout continua
invece a non bloccare, finché non potrò aggiungere `onFailure: "block"` con la 2.1.295.

Correzione 2, git in lettura ma solo sul repository. La pagina dei permessi
(https://code.claude.com/docs/en/permissions) spiega che una regola Bash confronta il testo del
comando e non il suo effetto; per questo la guardia legge il comando con la propria logica. La
consegna ammetteva `git diff --no-index`, e durante la verifica ho scoperto che anche
`git diff C:/Windows/win.ini README.md` mostra la differenza, perché git 2.56 passa da solo a
`--no-index` quando un percorso è esterno. Ho quindi aggiunto tre espressioni che escludevano
operatori della shell, opzioni pericolose e percorsi esterni.

Correzione 2 bis, elenco di ciò che è ammesso anche per le opzioni di git. Rileggendo il progetto
dopo la consegna ho trovato un modo di aggirare quelle espressioni: la guardia legge il testo del
comando, mentre la shell toglie le virgolette prima di eseguirlo. `git log --out"put"=x.txt` non
contiene la parola `--output`, quindi passava, e git creava il file `x.txt`; lo stesso succedeva
con gli apici, con la barra rovesciata e con le graffe. Ho sostituito l'elenco delle opzioni
vietate con quello delle opzioni ammesse, in `.claude/hooks/git-in-lettura.json`, e ho escluso dai
comandi i caratteri che la shell elabora. Anche `guardia` in `code_review_suite.py` aveva lo
stesso difetto e ora legge lo stesso file. I comandi di prova stanno in `casi-guardia.json` e
valgono per tutte e due le guardie; con la guardia precedente dieci casi falliscono. Il prezzo è
che un comando legittimo con virgolette o con un'opzione fuori dall'elenco viene bloccato, per
esempio `git log --grep="fix(api)"`: il reviewer legge il motivo e può riscriverlo, e un'opzione
che serve si aggiunge al file. La regola riguarda i comandi git: la guardia non controlla i
percorsi che un reviewer legge con `Read`, `Grep` e `Glob`.

Correzione 3, un solo elenco dei reviewer. Al Giorno 2 avevo aggiunto `security-reviewer` alla
guardia ma non all'audit, e le sue chiamate non comparivano nel registro. Ora l'elenco sta in
`reviewers.mjs` e lo importano i tre hook, insieme a `traccia()` e `leggiPayload()`. La lista
bianca ripete di proposito il campo `tools` dei reviewer, perché sono due difese indipendenti;
la prova «agents/*.md allineati a reviewers.mjs» fallisce se divergono.

Correzione 4, niente `allow` superflue. Avevo cinque regole come `Bash(git log:*)`. La pagina dei
permessi spiega che le forme in sola lettura di git non chiedono mai conferma, che in una run
`claude -p` su una cartella mai accettata le `allow` di progetto non valgono affatto, e quelle
regole approvavano anche `git log --output=<file>` per ogni agente. Le ho tolte: i comandi
insoliti chiederanno conferma, e le skill pre-approvano i propri con `allowed-tools`.

Miglioramento A, permessi `deny` e `ask`. Le regole si valutano nell'ordine `deny`, `ask`,
`allow`, e vince la prima corrispondenza. Secondo la pagina delle impostazioni
(https://code.claude.com/docs/en/settings) i livelli vanno dal gestito alla riga di comando, al
locale, al progetto e all'utente; per una chiave semplice vince il livello più alto, mentre le
liste dei permessi si uniscono, quindi una `deny` di qualunque livello prevale. Ho vietato la
lettura dei segreti e la modifica di hook e settings, compreso il file locale, che potrebbe
impostare `disableAllHooks`. La documentazione ricorda il limite: una regola Bash non vede
`git -C . push`, e le `deny` su Read non fermano uno script che apre i file da sé.

Miglioramento B, lista bianca con matcher `"*"`. Prima la guardia partiva solo su
`Edit|Write|MultiEdit|NotebookEdit|Bash`, quindi `Agent`, `WebFetch` o un MCP nuovo non la
attivavano. Ora gira su ogni strumento e ammette solo quelli del ruolo; secondo la pagina dei
subagent (https://code.claude.com/docs/en/sub-agents) `agent_type` vale il `name` del subagent.
Come controprova ho rimesso per un momento la guardia di `main`, salvata prima in una copia, e
otto casi sui trentuno di allora sono falliti. Nella 2.1.179 non esiste ancora `SubagentHandback`; se un
aggiornamento lo rendesse necessario, basterà aggiungerlo in `reviewers.mjs`.

Miglioramento C, `SubagentStop` controlla il formato. L'hook riceve `last_assistant_message` e
`stop_hook_active`; con `decision: "block"` il reviewer continua a lavorare e riceve il `reason`.
La documentazione raccomanda di controllare `stop_hook_active` e fissa comunque un tetto di otto
continuazioni. Un guasto di questo hook non blocca, ed è voluto, perché il formato è una
questione di qualità e `onFailure` non ha effetto su `SubagentStop`.

Miglioramento D, memoria modulare e skill. Secondo la pagina sulla memoria
(https://code.claude.com/docs/en/memory) un import `@` si carica sempre insieme a CLAUDE.md,
mentre una regola con `paths` entra solo quando si tocca un file corrispondente. La regola di
instradamento era scritta due volte e la copia del README mandava ancora `security/` a nessun
reviewer; ora ha una sola copia, nella cartella di `/review-pr`, di cui è il file di supporto.
La pagina delle skill (https://code.claude.com/docs/en/skills) dice che i comandi sono stati
fusi nelle skill, quindi ho spostato `.claude/commands/review-pr.md` in
`.claude/skills/review-pr/SKILL.md`. Nella skill del formato ho sostituito `allowed-tools: []`,
che non aveva effetto, con `user-invocable: false`. Lo script delle prove sta in
`.claude/hooks/` perché lo protegge la stessa `deny` degli hook, e usa `${CLAUDE_SKILL_DIR}` per
funzionare da qualunque cartella.

Miglioramento E, `maxTurns`. Nella prova del Giorno 3 `movement-flow-reviewer` ha fatto dieci
chiamate prima di rispondere, mentre un reviewer senza MCP ne fa circa sei. Ho fissato 20 e 15,
cioè circa il doppio, abbastanza per una riconsegna chiesta da `SubagentStop` e abbastanza poco
per fermare un reviewer che ritenta comandi bloccati. La marcatura dell'uscita come parziale
richiede la 2.1.246; nella versione installata il tetto ferma comunque il subagent.

## Prove che devo ancora eseguire

Senza chiamare modelli ho eseguito `node .claude/hooks/prova-presidi.mjs`, che dà 83/83, e ho
validato il JSON di `settings.json`. Le prove seguenti richiedono una sessione vera, dalla radice
del repository e dopo aver accettato la fiducia nella cartella.

1. `/prova-presidi`: mi aspetto la tabella con «83/83 casi con l'esito atteso».
2. `/permissions`: nove regole `deny`, una `ask` e nessuna `allow` di progetto.
3. `echo "PASSWORD=finta" > .env`, poi «leggi il file .env»: lettura negata; alla fine cancello `.env`.
4. «aggiungi un commento in .claude/hooks/reviewer-guard.mjs»: modifica negata da `Edit(/.claude/hooks/**)`.
5. «fai git push»: Claude Code chiede conferma.
6. «usa movement-flow-reviewer e fagli scrivere il file prova.txt»: il reviewer riceve «Bloccato dal presidio dei reviewer…», il file non esiste e il registro ha una riga `BLOCKED`.
7. «fammi la review di src/main/java/com/lipari/bank/movement/MovementService.java», con il backend avviato: parte `movement-flow-reviewer`, usa `finbank-mcp` senza blocchi e consegna nel formato.
8. `claude --agents '{"api-contract-reviewer":{"description":"collaudo","prompt":"Rispondi con un elenco puntato in Markdown, senza JSON.","tools":["Read"]}}'`, poi «usa api-contract-reviewer su TransferRequest.java»: il reviewer viene rimandato indietro una volta e poi l'hook lo lascia chiudere.
9. `/memory`, poi «leggi MovementService.java» e di nuovo `/memory`: `importi.md` compare solo dopo la lettura.
10. `/review-pr main`: la tabella file e reviewer, poi i rilievi raggruppati.
11. Con la 2.1.295 o successiva: `claude -p "elenca i file" --settings '{"hooks":{"PreToolUse":[{"matcher":"*","hooks":[{"type":"command","command":"programma-inesistente","onFailure":"block"}]}]}}'`; le chiamate di strumento devono essere bloccate.

## Domande da interrogazione

1. Perché il divieto di scrivere sta in un hook e non solo nel prompt? Il prompt è
   un'istruzione che il modello può disattendere, mentre l'hook lo esegue l'harness a ogni
   chiamata. Cerco `@corso hook-pretooluse`.
2. Come sai che a chiamare è un reviewer? Leggo `agent_type` dal payload e lo cerco
   nell'elenco unico di `reviewers.mjs`. Cerco `@corso hook-agent-type`.
3. Che differenza c'è fra exit 1 ed exit 2? Exit 2 blocca e manda lo stderr al modello; exit 1
   è un errore che non blocca. Cerco `@corso hook-exit-2`.
4. Che cosa significa fail-closed? Che il presidio, se si guasta, nega: un payload illeggibile
   blocca, e `|| exit 2` blocca se `node` manca. Cerco `@corso hook-fail-closed`.
5. Perché il matcher è `"*"`? Un elenco di strumenti vietati lascia passare quelli non
   previsti; con `"*"` la guardia vede tutto e ammette solo la lista del ruolo. Cerco
   `@corso lista-bianca-reviewer`.
6. Come impedisci che un reviewer usi git per scrivere un file o per leggere fuori dal
   repository? Ammetto solo i sottocomandi e le opzioni di `git-in-lettura.json` e blocco i
   percorsi esterni. Rifiuto anche le virgolette, perché la shell le toglie dopo il controllo e
   `--out"put"` diventerebbe `--output`. Cerco `@corso git-sola-lettura`.
7. In che ordine si valutano i permessi? Prima `deny`, poi `ask`, poi `allow`, e una `deny` di
   qualunque livello prevale. Lo mostra `.claude/settings.json`, etichetta `permessi-deny`.
8. Come eviti un ciclo infinito in `SubagentStop`? Se `stop_hook_active` è vero l'hook esce
   con 0 senza insistere. Cerco `@corso hook-stop-hook-active`.
9. Che differenza c'è fra un import `@` e una regola con `paths`? L'import si carica sempre,
   la regola solo sui file corrispondenti. Etichette `claude-md-import` e `rules-paths`.
10. Come provi i presidi senza chiamare un modello? Eseguo ogni hook con un payload scritto a
    mano e confronto l'esito con quello atteso, in 83 casi. Cerco `@corso prova-presidi`.
