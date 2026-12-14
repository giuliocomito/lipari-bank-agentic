# Giorno 1: reviewer, permessi e hook del LipariBank

Documento di studio del rifacimento del Project Work del Giorno 1 del corso «AI Agentic con
Claude Code & Open Code». Raccoglie che cosa chiede la consegna, dove ogni funzionalità del
corso si trova nel codice, che cosa è stato corretto e migliorato, con quali fonti e con
quali prove.

## 1. Che cosa chiede il Project Work

La pagina del Giorno 1 chiede di configurare Claude Code sul repository del LipariBank
perché le review del codice siano affidate a revisori specializzati. Un subagent è un
assistente separato, definito in un file Markdown di `.claude/agents/`, che la sessione
principale avvia con lo strumento `Agent` e che lavora in un contesto proprio, con un
proprio system prompt e un proprio elenco di strumenti. La consegna ne chiede tre, con
perimetri disgiunti: il flusso dei movimenti, la compliance sugli importi e il contratto
dell'API. Su `main` ne esiste anche un quarto, `security-reviewer`, aggiunto al Giorno 2.
Ogni subagent deve avere una descrizione che dica quando parte e quando no, e un'allowlist
minima degli strumenti, cioè l'elenco chiuso di quelli che può usare.

La consegna chiede inoltre una skill, cioè un pacchetto di istruzioni in
`.claude/skills/<nome>/SKILL.md` che Claude carica quando serve, per il formato condiviso
dei rilievi; un hook in `.claude/settings.json` che impedisca ai reviewer di scrivere,
provato nei due sensi (il reviewer viene bloccato, la sessione principale no); e la
sezione «Claude Code Assets» del README. Un hook è un comando che Claude Code esegue da
sé quando si verifica un evento, per esempio prima di ogni chiamata di strumento, e che
può bloccare l'azione: a differenza di un'istruzione scritta nel prompt, non dipende dalla
buona volontà del modello.

Il rifacimento parte dal codice consegnato e lo corregge in quattro punti, poi aggiunge
cinque gruppi di miglioramenti scelti dallo studente. La versione di Claude Code installata
su questa macchina è la 2.1.179 (`claude --version`), e alcune scelte dipendono da questo
numero: le si segnala dove compaiono.

## 2. Mappa funzionalità → codice

La mappa segue i dodici capitoli del quaderno del Giorno 1
(`Documents/riassunto-ai-agentic/giorno-1.js`, capitoli 0-11). Gli stati sono tre:
«implementata», «parziale» e «fuori», e per ogni voce fuori il paragrafo 3 spiega il motivo
e come la si racconta all'interrogazione. I numeri di riga si riferiscono al branch
`rifacimento-g1`.

### Cap. 0. Perché un assistente agentico

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Config-as-code | Implementata | `.claude/`, `CLAUDE.md`, `.gitignore:5,13` | Ruoli, permessi, hook e istruzioni sono file versionati; restano fuori da Git solo il file locale e i log. |
| Istruzione non deterministica e vincolo deterministico | Implementata | `.claude/skills/review-pr/instradamento.md`; `.claude/hooks/reviewer-guard.mjs:27-35`; `.claude/settings.json:4-17` | L'instradamento è un'istruzione che il modello può disattendere; la guardia e le `deny` sono applicate dall'harness ogni volta. |
| Fiducia nella cartella (workspace trust) | Implementata nella scelta | `.claude/settings.json:3-18` | Le `allow` di progetto, che in una run `-p` non valgono, sono state tolte; `deny`, `ask` e hook valgono subito. |

### Cap. 1. L'agentic loop

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Ciclo raccogliere contesto, agire, verificare | Implementata nelle prove | `reviews/mcp/prova-review-20261102-092208.md` | La traccia mostra il reviewer che legge, cerca, interroga `finbank-mcp` e solo alla fine risponde. |
| Punto del ciclo in cui scattano hook e permessi | Implementata | `.claude/settings.json:20-31` | `PreToolUse` gira prima della chiamata; un exit 2 la ferma prima che i permessi vengano valutati. |
| Il rifiuto rientra nel ciclo | Implementata | `reviewer-guard.mjs:14-18`; `findings-check.mjs:39-45` | Lo stderr della guardia e il `reason` del controllo di formato arrivano al modello, che corregge il tiro. |
| Finestra di contesto, compattazione, `/context` | Fuori | | Vedi paragrafo 3.1. |
| Checkpoint e `/rewind` | Fuori | | Vedi paragrafo 3.1. |

### Cap. 2. Le modalità di esecuzione

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Sessione interattiva ed estensione per l'IDE | Implementata nelle prove | `reviews/sessione-routing.md`, `reviews/routing-*.png` | Due richieste di perimetri diversi nella stessa sessione dell'estensione VS Code. |
| `claude -p` | Implementata nelle prove | `reviews/review-*.md` | Le run trace del routing sono sessioni non interattive. |
| `--agents` | Implementata nelle prove | `reviews/prova-hook.md:3` | Una variante di collaudo del reviewer definita da riga di comando. |
| `--output-format`, `--allowedTools`, `--max-turns` | Fuori al Giorno 1 | `code_review_suite.py:142-146` | Arrivano al Giorno 2 nella forma dell'SDK (`allowed_tools`, `max_turns`). |
| `--bare` e `claude "compito"` | Fuori | | Vedi paragrafo 3.2. |

### Cap. 3. settings.json: i livelli e la precedenza

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Livello di progetto | Implementata | `.claude/settings.json` | Permessi e hook condivisi dal team. |
| Livello locale fuori da Git | Implementata | `.gitignore:5`; `settings.json:9,13` | Il file è ignorato da Git; Claude non lo può leggere né scrivere. |
| Livelli utente, riga di comando e gestito; ordine di precedenza | Spiegata | paragrafo 4.5 | Sono livelli che stanno fuori dal repository: si spiegano, non si committano. |
| Unione delle liste e prevalenza della `deny` | Implementata | `settings.json:4-14` | Una `deny` di progetto blocca anche se un altro livello ha un'`allow` corrispondente. |
| `$schema` | Implementata | `settings.json:2` | Completamento e validazione nell'editor. |
| Chiave nel livello giusto (`model` fuori dal file condiviso) | Implementata | frontmatter dei reviewer | `model: sonnet` sta nei reviewer, non nel settings del team. |
| Server MCP in `.mcp.json` | Implementata dal Giorno 3 | `.mcp.json` | `finbank-mcp` è dichiarato lì, non in `settings.json`. |
| Chiave `env` | Fuori | | Vedi paragrafo 3.3. |

### Cap. 4. I permessi: allow, ask e deny

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Lista `allow` | Tolta di proposito | `settings.json` | Le cinque regole su git erano ridondanti e troppo larghe (correzione 4). |
| Lista `ask` | Implementata | `settings.json:15-17` | `git push` chiede sempre conferma. |
| Lista `deny` | Implementata | `settings.json:4-14` | Segreti illeggibili, presidi non modificabili. |
| Ordine deny, poi ask, poi allow | Implementata | `settings.json:3-18` | Spiegato nel paragrafo 4.5. |
| Sintassi dei percorsi (`/`, `**/`, `//`, `~/`) | Implementata | `settings.json:5-13` | `/` ancora al progetto, `**/` cerca a ogni profondità. |
| Una regola `Edit` copre tutti gli strumenti che scrivono | Implementata | `settings.json:11-13` | Non serve una regola `Write(...)`, che non corrisponderebbe mai. |
| Limite delle regole Bash e rimedio con un hook | Implementata | `reviewer-guard.mjs:6-12,31-36` | La guardia legge il comando con la propria logica: `git -C`, operatori e percorsi esterni non passano. |
| Modalità di permesso (`default`, `acceptEdits`, `plan`, `auto`, `dontAsk`, `bypassPermissions`) | Fuori | | Vedi paragrafo 3.4. |
| Regole `Agent(nome)`, `WebFetch(domain:…)`, `mcp__server__*` | Fuori | | Vedi paragrafo 3.4. |
| Sandbox | Fuori | | Vedi paragrafo 3.4. |

### Cap. 5. CLAUDE.md e la gerarchia della memoria

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| CLAUDE.md di progetto corto | Implementata | `CLAUDE.md` (19 righe) | La documentazione indica meno di 200 righe. |
| Import con `@percorso` | Implementata | `CLAUDE.md:11` | La regola di instradamento ha una sola copia, importata. |
| `.claude/rules/` con `paths` | Implementata | `.claude/rules/importi.md:1-6` | Le regole sugli importi entrano nel contesto solo sui file che li maneggiano. |
| Settings decide che cosa si può fare, CLAUDE.md con che cosa si lavora | Implementata | `settings.json`; `CLAUDE.md` | Permessi e hook da una parte, contesto e instradamento dall'altra. |
| `CLAUDE.local.md`, CLAUDE.md utente e gestito | Fuori | | Vedi paragrafo 3.5. |
| Memoria automatica (`MEMORY.md`) | Fuori | | Vedi paragrafo 3.5. |

### Cap. 6. I subagent e la delega con il tool Agent

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| File in `.claude/agents/` con frontmatter e system prompt | Implementata | quattro file | Il corpo del file è il system prompt del reviewer. |
| `name` e `description` con quando partire e quando no | Implementata | riga 2-13 di ciascun file | Lessico di dominio e frasi «NON usarlo per…». |
| `tools` come allowlist | Implementata | `movement-flow-reviewer.md:11`, altri alla riga 13-14 | `Read, Grep, Glob, Bash`, più i cinque strumenti di `finbank-mcp` per i movimenti. |
| `model` e `skills` | Implementata | riga 12-16 di ciascun file | Sonnet e skill del formato precaricata. |
| `maxTurns` | Implementata | `movement-flow-reviewer.md:14`; gli altri alla riga 16-17 | 20 per i movimenti, 15 per gli altri (miglioramento E). |
| `disallowedTools`, `permissionMode`, `effort`, `hooks`, `isolation`, `memory`, `mcpServers` | Fuori | | Vedi paragrafo 3.6. |
| Delega decisa dal modello in base alla description | Implementata nelle prove | `reviews/review-*.md` | Cinque richieste, cinque esiti attesi. |
| `@agent-nome` e `claude --agent` | Fuori | | Vedi paragrafo 3.6. |
| `agent_type` nel payload degli hook | Implementata | `reviewer-guard.mjs:24`; `findings-check.mjs:34` | Il presidio riconosce il reviewer da questo campo, non dal prompt. |
| Un reviewer non avvia altri subagent | Implementata | `tools` senza `Agent`; `reviewer-guard.mjs:27` | Anche se `Agent` arrivasse, la lista bianca lo blocca. |
| Costo dei subagent | Parziale | `code_review_suite.py` (Giorno 2) | Al Giorno 1 nessuna misura; al Giorno 2 costo e turni per worker. |

### Cap. 7. Le skill e gli slash command

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Skill in `.claude/skills/<nome>/SKILL.md` | Implementata | `review-findings-format`, `review-pr`, `prova-presidi` | Tre skill con tre usi diversi. |
| Skill riservata al modello (`user-invocable: false`) | Implementata | `review-findings-format/SKILL.md:8` | Il formato serve ai reviewer e non compare nel menu `/`. |
| Skill riservata all'utente (`disable-model-invocation: true`) | Implementata | `prova-presidi/SKILL.md:4`; `review-pr/SKILL.md:5` | Sono slash command: le lancia solo chi le digita. |
| `allowed-tools` che pre-approva | Implementata | `prova-presidi/SKILL.md:5-6`; `review-pr/SKILL.md:6` | Pre-approva i comandi della skill, non restringe gli altri. |
| Iniezione di contesto `` !`comando` `` | Implementata | `prova-presidi/SKILL.md:11` | L'uscita dello script entra nel prompt prima che il modello lo legga. |
| `$ARGUMENTS` e `argument-hint` | Implementata | `review-pr/SKILL.md:4,9` | Il riferimento git passato al comando. |
| Comandi fusi nelle skill | Implementata | `.claude/skills/review-pr/` | `.claude/commands/review-pr.md` è diventato una skill con lo stesso nome. |
| Progressive disclosure su tre livelli | Implementata | `review-pr/instradamento.md` | Descrizione, corpo e file di supporto. |
| `disallowed-tools`, `context: fork`, `paths` e `hooks` nelle skill | Fuori | | Vedi paragrafo 3.7. |
| Comandi integrati `/permissions`, `/hooks`, `/memory`, `/context` | Usati nelle prove dello studente | paragrafo 6 | Servono a verificare in sessione ciò che i file dichiarano. |

### Cap. 8. Gli hook

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| `PreToolUse` | Implementata | `settings.json:20-31`; `reviewer-guard.mjs` | Lista bianca per reviewer. |
| `PostToolUse` | Implementata | `settings.json:32-43`; `review-audit.mjs` | Registro di audit. |
| `SubagentStop` | Implementata | `settings.json:44-55`; `findings-check.mjs` | Controllo del formato dei rilievi. |
| Struttura a tre livelli (evento, gruppo con matcher, gestori) | Implementata | `settings.json:19-56` | |
| Matcher `"*"` | Implementata | `settings.json:22,34,46` | Il filtro sui reviewer sta nello script, che legge l'elenco unico. |
| Matcher come espressione regolare, campo `if` | Fuori | | Vedi paragrafo 3.8. |
| Input JSON su stdin | Implementata | `reviewers.mjs:40-49` | `leggiPayload()` restituisce `null` per un payload illeggibile. |
| `CLAUDE_PROJECT_DIR` | Implementata | `settings.json:26,38,50`; `reviewers.mjs:26` | Percorso degli script e del log. |
| Exit 2 che blocca, stderr al modello | Implementata | `reviewer-guard.mjs:14-18` | |
| Codici diversi da 0 e 2 non bloccano | Implementata | `review-audit.mjs`; `settings.json:26` | L'audit esce sempre con 0; per la guardia, `\|\| exit 2` trasforma ogni altro codice in un blocco. |
| Fail-closed | Implementata | `reviewer-guard.mjs:20-22`; `settings.json:26` | Payload illeggibile, script rotto o node assente bloccano. |
| Uscita JSON con `decision: "block"` e `reason` | Implementata | `findings-check.mjs:39-45` | Il reviewer non si ferma e riceve il motivo. |
| `stop_hook_active` contro i cicli | Implementata | `findings-check.mjs:35-36` | Al secondo tentativo l'hook non insiste. |
| `timeout` | Implementata | `settings.json:27,39,51` | Dieci secondi per hook. |
| `onFailure: "block"` | Fuori per versione | | Richiede la 2.1.295; vedi correzione 1. |
| `hookSpecificOutput.permissionDecision` | Fuori | | Vedi paragrafo 3.8. |
| `UserPromptSubmit`, `SessionStart`, `SessionEnd` | Fuori | | Vedi paragrafo 3.8. |
| Hook nel frontmatter di subagent o skill | Fuori per scelta | | Vedi paragrafo 3.8. |
| Prova di un hook nei due sensi | Implementata | `.claude/hooks/prova-presidi.mjs` | 31 casi, compresa la sessione principale non bloccata. |
| Starter pack (audit, blocco dei file critici, scanner di segreti, test dopo la modifica) | Parziale | `review-audit.mjs`; `settings.json:11-13` | Audit e blocco dei file critici ci sono; lo scanner e i test no (paragrafo 3.8). |

### Cap. 9. Modelli, costi e prompt caching

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Alias del modello per subagent | Implementata | `model: sonnet` nei quattro reviewer | Il reviewer resta su Sonnet anche se la sessione passa a Opus. |
| `effort` | Fuori | | Vedi paragrafo 3.9. |
| Costo misurato e prompt caching | Fuori al Giorno 1 | `code_review_suite.py` (Giorno 2) | Vedi paragrafo 3.9. |

### Cap. 10. OpenCode

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| `.opencode/agents/`, chiave `permission`, plugin al posto degli hook | Fuori | `.gitignore:6` cita solo il file locale | Vedi paragrafo 3.10. |

### Cap. 11. Scegliere fra command, subagent, skill, hook e MCP

| Funzionalità | Stato | Dove | Come |
|---|---|---|---|
| Scelta motivata del meccanismo | Implementata | README, «Decisioni motivate» | Formato nella skill, checklist nel reviewer, dati AML nel server MCP. |
| La skill chiede, l'hook impone | Implementata | `review-findings-format` + `findings-check.mjs` | Lo stesso formato è un'istruzione per il reviewer e un controllo per l'harness. |
| Vincolo senza eccezioni in un hook o in una `deny` | Implementata | `reviewer-guard.mjs`; `settings.json:4-14` | |

## 3. Le parti che restano fuori, e come spiegarle

Le funzionalità seguenti non hanno codice nel repository. Per ciascuna si dice perché
restano fuori e quale risposta dare se all'interrogazione vengono chieste.

### 3.1 Finestra di contesto, compattazione e checkpoint

La finestra di contesto è la quantità massima di testo che il modello considera in una
richiesta; quando si avvicina al limite, Claude Code compatta la conversazione sostituendo
la storia con un riassunto. I checkpoint sono istantanee dei file prese prima di ogni
modifica, a cui si torna con `/rewind`. Restano fuori perché sono comportamenti della
sessione, che nessun file del repository configura. All'interrogazione conviene collegarli
al progetto: i reviewer lavorano in un contesto separato proprio per non riempire quello
della sessione principale, e i checkpoint coprono solo i file locali, per cui le azioni
irreversibili, come un `git push`, si governano con i permessi (qui con la regola `ask`).

### 3.2 `--bare` e `claude "compito"`

L'opzione `--bare` salta la scoperta di hook, skill, subagent, server MCP e CLAUDE.md,
così che una run automatica sia identica su ogni macchina. Nel LipariBank sarebbe dannosa,
perché toglierebbe proprio i reviewer e i presidi; per questo non la si usa. Il comando
`claude "compito"` apre invece una sessione interattiva con il primo messaggio già scritto,
e in una pipeline non termina mai. Si spiega che per un job automatico si usa `claude -p`
con strumenti dichiarati, un tetto ai turni e l'uscita in JSON, come fa al Giorno 2 lo
script della suite attraverso l'SDK.

### 3.3 La chiave `env`

La chiave `env` di un file di impostazioni definisce variabili d'ambiente per la sessione.
Il progetto non ne ha bisogno: le credenziali di `finbank-mcp` arrivano dall'ambiente
dell'utente tramite `.mcp.json`, e scriverle in un settings condiviso vorrebbe dire
committarle. Lo si dice così: `env` è un'ordinaria chiave dei settings e segue la stessa
precedenza dei livelli, ma i segreti non vi appartengono.

### 3.4 Modalità di permesso, regole per subagent e sandbox

Le modalità di permesso stabiliscono il comportamento di base della sessione: `default`
chiede al primo uso, `acceptEdits` accetta le modifiche ai file, `plan` lascia solo
esplorare e proporre, `auto` affida le decisioni a un classificatore, `dontAsk` nega ciò
che chiederebbe conferma, `bypassPermissions` non chiede nulla. Restano fuori perché sono
una scelta di chi lancia la sessione e non del repository; inoltre la documentazione dei
subagent avverte che il `permissionMode` di un subagent viene ignorato quando la sessione
principale è in `auto`, `acceptEdits` o `bypassPermissions`. È l'argomento migliore per
spiegare perché il presidio sta in un hook: l'hook vale in qualunque modalità. Le regole
`Agent(nome)`, `WebFetch(domain:…)` e `mcp__server__*` avrebbero potuto restringere i
reviewer, ma valgono per tutta la sessione e non per un singolo subagent; la lista bianca
della guardia fa lo stesso lavoro per ciascun ruolo. Il sandbox, infine, limita file system
e rete a livello di sistema operativo; non è stato configurato perché i reviewer non
eseguono altro che git in lettura, già ristretto dalla guardia.

### 3.5 CLAUDE.local.md, CLAUDE.md utente e gestito, memoria automatica

Questi file appartengono alla persona o all'organizzazione, non al progetto: un
`CLAUDE.local.md` contiene preferenze personali e non si committa, il CLAUDE.md utente vale
in tutti i progetti, quello gestito lo distribuisce l'organizzazione. La memoria automatica
è invece l'insieme di note che Claude scrive da sé in `MEMORY.md`. Nessuno di questi file
deve entrare in un repository condiviso; all'interrogazione basta saperli collocare nella
gerarchia e ricordare che il CLAUDE.md di progetto, con il suo import, è l'unico che il
team rivede in una pull request.

### 3.6 Gli altri campi del frontmatter e l'invocazione esplicita

`disallowedTools` toglie strumenti da quelli ereditati, ed è superfluo quando `tools` elenca
già soltanto quelli ammessi. `permissionMode` è inefficace nelle modalità più permissive,
come detto sopra. `hooks` nel frontmatter non viene usato in una run `-p` su una cartella
mai accettata, mentre gli hook di `settings.json` sì: per questo i presidi stanno lì.
`mcpServers` non serve perché `finbank-mcp` è già dichiarato in `.mcp.json`. `effort`,
`isolation` e `memory` non rispondono a un bisogno del progetto. L'invocazione esplicita
con `@agent-nome` o `claude --agent nome` non è usata perché il corso chiede di dimostrare
che la sessione principale sceglie da sola il reviewer giusto; resta però il rimedio da
citare quando serve determinismo nella scelta.

### 3.7 Gli altri campi delle skill

`disallowed-tools` toglie strumenti mentre la skill è attiva, `context: fork` esegue la
skill in un subagent, `paths` la attiva solo su certi file e `hooks` le dà hook propri.
Nessuna delle tre skill ne ha bisogno: `prova-presidi` non usa strumenti oltre al comando
iniettato, e `review-pr` deve lavorare nella sessione principale perché è lì che si lancia
lo strumento `Agent`. La regola sugli importi usa `paths`, ma come regola di
`.claude/rules/`, che è il posto indicato dalla documentazione per le istruzioni legate ai
file.

### 3.8 Gli altri meccanismi degli hook

Un matcher scritto come espressione regolare, per esempio `mcp__finbank-mcp__.*`, e il
campo `if` avrebbero spostato il filtro dentro `settings.json`; si è preferito il matcher
`"*"` con il filtro nello script, perché l'elenco dei reviewer deve stare in un solo punto.
L'uscita JSON di `PreToolUse` con `hookSpecificOutput.permissionDecision` permette di
rispondere `allow`, `ask` o `deny` invece del solo blocco; qui basta l'exit 2, mentre
l'uscita JSON è usata dove serve davvero, in `SubagentStop`. Gli eventi `UserPromptSubmit`,
`SessionStart` e `SessionEnd` non hanno un compito nel perimetro del Giorno 1; il primo
sarebbe il candidato per fermare un IBAN incollato nel prompt. Lo starter pack del corso
resta parziale: uno scanner di segreti e l'esecuzione dei test dopo ogni modifica
riguardano chi scrive codice, mentre questo giorno governa chi lo rivede.

### 3.9 Effort, costi e prompt caching

L'effort regola quanto ragiona il modello, il costo si misura in token e il prompt caching
riusa il prefisso delle richieste già viste. Al Giorno 1 non c'è nulla da misurare, perché
le run sono poche e lanciate a mano; la misura arriva al Giorno 2, dove la suite legge
token, turni e costo di ogni worker. All'interrogazione si può aggiungere che un subagent
costruisce una cache propria, e che `maxTurns` è il primo tetto al costo di un reviewer.

### 3.10 OpenCode

OpenCode è una CLI open source con agenti in `.opencode/agents/`, permessi per tipo di
azione nella chiave `permission` e plugin JavaScript al posto degli hook. Resta fuori
perché il progetto segue il percorso con Claude Code. Per spiegarlo si confrontano tre
differenze: in OpenCode la sola lettura si ottiene negando `edit` e restringendo `bash`
invece di elencare gli strumenti ammessi; fra regole con pattern vince l'ultima che
corrisponde, mentre in Claude Code la `deny` vince sempre; un plugin blocca sollevando
un'eccezione, non uscendo con 2. I system prompt dei reviewer e la skill del formato si
porterebbero invariati, perché OpenCode legge anche `.claude/skills/`.

## 4. Correzioni e miglioramenti

### 4.1 Correzione 1: il presidio blocca anche quando si guasta

Un controllo si dice fail-closed quando, se non riesce a decidere, nega l'azione; si dice
fail-open quando la lascia passare. Per un presidio di sicurezza solo la prima scelta è
accettabile. La documentazione degli hook (https://code.claude.com/docs/en/hooks) distingue
tre esiti: exit 0 è un successo, exit 2 è un errore bloccante e, per `PreToolUse`, ferma lo
strumento; qualunque altro codice è un errore non bloccante, e l'azione prosegue. La stessa
pagina precisa che un hook che non parte o va in timeout non blocca, salvo che abbia
`onFailure: "block"`, un campo che richiede la versione 2.1.295.

Nella consegna originale un payload `null` superava `JSON.parse`, poi la lettura di
`ev.agent_type` sollevava un'eccezione e Node usciva con 1: il presidio lasciava passare.
Ora `leggiPayload()` (`reviewers.mjs:40-49`) restituisce `null` per tutto ciò che non è un
oggetto JSON, e la guardia blocca (`reviewer-guard.mjs:20-22`). Resta il caso in cui lo
script non parte affatto, per esempio perché `node` non è nel PATH. La versione installata
è la 2.1.179, e il suo schema dei settings non contiene `onFailure` (verificato cercando i
campi dell'hook di tipo `command` nel binario installato); pertanto il comando in
`settings.json:26` termina con `|| exit 2`. Se `node` manca, la shell restituisce 127, se
lo script si rompe restituisce 1, e in entrambi i casi `|| exit 2` trasforma l'errore in un
blocco. Il campo `timeout: 10` è supportato e limita l'attesa. Il prezzo va dichiarato:
poiché il matcher è `"*"`, senza `node` si ferma anche la sessione principale, perché lo
script non può stabilire chi sta agendo. Un timeout, invece, continua a non bloccare:
quando la versione installata raggiungerà la 2.1.295 si aggiungerà `"onFailure": "block"`
al gestore, che copre anche quel caso.

Si prova con `/prova-presidi`: «payload null» e «payload non JSON» danno 2, e il caso
«node assente» esegue il comando letto da `settings.json` con un programma inesistente al
posto di `node`, ottenendo 2.

### 4.2 Correzione 2: git in lettura, ma solo sul repository

Una regola Bash dei permessi confronta il testo del comando, non il suo effetto; la pagina
dei permessi (https://code.claude.com/docs/en/permissions) mostra per esempio che
`Bash(git log * main)` approva anche `git log --output=<file> main`, che scrive un file.
Per questo la guardia legge il comando con la propria logica. La consegna originale
ammetteva `git diff --no-index`, che confronta due file qualsiasi del disco. Durante la
verifica è emerso un caso più sottile: `git diff C:/Windows/win.ini README.md`, senza
alcuna opzione, mostra comunque la differenza, perché git passa da solo alla modalità
`--no-index` quando un percorso è fuori dal repository (provato con git 2.56).

La guardia ora usa tre espressioni regolari, ciascuna con un commento
(`reviewer-guard.mjs:7-12`). `OPERATORI` riconosce gli operatori della shell. `OPZIONI`
blocca le opzioni che scrivono su file (`--output`), che eseguono programmi (`--ext-diff`,
`--textconv`) o che leggono file indicati dall'utente (`--no-index`, `--contents` e
`-S`/`--ignore-revs-file` di `git blame`, `-O`/`--orderfile`). `FUORI` blocca i percorsi
assoluti, con o senza lettera di unità, e quelli che risalgono con `../`. Un intervallo di
revisioni come `main...HEAD` resta ammesso, perché i punti non sono seguiti da una barra.
Le regole hanno due falsi positivi noti, accettati perché sbagliano dal lato sicuro:
`git log --grep="fix(api)"` viene bloccato per le parentesi, e `--output-indicator-new` per
il prefisso `--output`.

Nella prova, `git diff --no-index`, `git diff ../altro/README.md README.md`,
`git log --output=log.txt`, `git blame --contents /etc/passwd README.md`, `git -C .. log` e
`git log && rm -rf src` danno 2; `git log --oneline -5` e `git diff main...HEAD -- src/`
danno 0.

### 4.3 Correzione 3: un solo elenco dei reviewer

Quando la stessa informazione è scritta in due file, prima o poi i due file divergono. Era
successo: al Giorno 2 `security-reviewer` era stato aggiunto alla guardia ma non all'audit,
per cui le sue chiamate non comparivano nel registro, un difetto serio per una traccia che
in banca deve essere completa. Ora l'elenco sta in `.claude/hooks/reviewers.mjs:16-21`,
insieme agli strumenti ammessi per ciascun reviewer, e lo importano i tre hook. Lo stesso
file offre `traccia()` e `leggiPayload()`, così che guardia e audit scrivano il registro e
leggano lo stdin nello stesso modo.

La lista bianca ripete di proposito il campo `tools` dei file dei reviewer: sono due
difese indipendenti, una applicata dall'harness quando crea il subagent, l'altra dall'hook
a ogni chiamata. Per evitare che divergano, la prova «agents/*.md allineati a
reviewers.mjs» legge il campo `tools` di ogni file in `.claude/agents/` e lo confronta con
l'elenco: un quinto reviewer aggiunto senza aggiornare `reviewers.mjs` fa fallire la prova.
Il caso «audit di security-reviewer» verifica che la riga venga scritta nel registro.

### 4.4 Correzione 4: niente `allow` superflue

La lista `allow` pre-approva un'azione, cioè la esegue senza chiedere. La consegna
originale conteneva cinque regole come `Bash(git log:*)`. La pagina dei permessi spiega
che un insieme integrato di comandi in sola lettura, fra cui le forme in sola lettura di
git, non chiede mai conferma; il binario installato elenca per `git diff`, `git log`,
`git blame` e gli altri le sole opzioni considerate sicure. Le cinque regole erano quindi
ridondanti per le forme innocue e troppo larghe per le altre: valevano per la sessione
principale e per ogni subagent, e approvavano anche `git log --output=<file>`. La stessa
pagina ricorda infine che in una run `claude -p` su una cartella mai accettata le `allow`
del progetto non vengono applicate affatto. Il necessario, dunque, è nulla: le regole sono
state tolte. I comandi git con opzioni fuori dall'insieme sicuro chiederanno conferma, che
è il comportamento corretto per un'azione insolita. Le skill che devono eseguire comandi
li pre-approvano con il proprio `allowed-tools`, che vale solo mentre la skill è attiva.

### 4.5 Miglioramento A: permessi `deny` e `ask`, e la precedenza fra i livelli

Le regole di permesso stanno in tre liste: `allow` esegue senza chiedere, `ask` chiede
conferma ogni volta, `deny` impedisce. La pagina dei permessi
(https://code.claude.com/docs/en/permissions) stabilisce che le regole si valutano in
quest'ordine fisso, prima `deny`, poi `ask`, poi `allow`, e che decide la prima
corrispondenza; la specificità della regola non conta, quindi un'`allow` stretta non può
ritagliare un'eccezione dentro una `deny` larga. La pagina delle impostazioni
(https://code.claude.com/docs/en/settings) ordina i livelli dal più forte al più debole:
impostazioni gestite dall'organizzazione, riga di comando (`--settings`), locale
(`.claude/settings.local.json`), progetto (`.claude/settings.json`), utente
(`~/.claude/settings.json`). Per una chiave semplice vale il livello più alto che la
imposta; le liste dei permessi, invece, si uniscono fra tutti i livelli. Ne segue che una
`deny` scritta in qualunque livello blocca l'azione anche se un altro livello la consente:
nemmeno un'`allow` passata da riga di comando scavalca una `deny` gestita. La pagina dei
permessi aggiunge che `deny` e `ask` valgono subito, mentre le `allow` di progetto
attendono che l'utente accetti la fiducia nella cartella.

In `settings.json:4-14` le `deny` impediscono di leggere `.env` e le sue varianti a ogni
profondità (`**/.env`, `**/.env.*`), le chiavi (`**/*.pem`, `**/*.key`) e i file locali
che possono contenere credenziali (`.claude/settings.local.json`,
`.opencode/opencode.local.json`, entrambi già esclusi da Git). Impediscono inoltre di
modificare `.claude/hooks/**`, `.claude/settings.json` e `.claude/settings.local.json`:
l'assistente non può cambiare i controlli che lo sorvegliano, che è una separazione dei
compiti. Il file locale è stato aggiunto all'elenco della consegna perché, stando sopra il
livello di progetto, potrebbe impostare `disableAllHooks` e spegnere tutti i presidi. Una
regola `Edit(...)` vale per tutti gli strumenti che modificano file, compreso `Write`;
il prefisso `/` ancora il percorso alla cartella del progetto. La `ask` su
`Bash(git push *)` copre anche `git push` senza argomenti, perché un asterisco finale
preceduto da uno spazio corrisponde anche al comando nudo. La documentazione ricorda il
limite: una regola Bash non vede `git -C . push`, e le `deny` su Read sono applicate con il
massimo sforzo agli strumenti di ricerca, non a uno script che apre i file da sé.

Le prove di questo punto richiedono una sessione reale e sono nel paragrafo 6.

### 4.6 Miglioramento B: presidio a lista bianca con matcher `"*"`

Una lista nera elenca ciò che è vietato e lascia passare il resto; una lista bianca elenca
ciò che è permesso e vieta il resto. La consegna originale aveva un ibrido fragile: lo
script ragionava a lista bianca, ma il matcher in `settings.json` lo faceva partire solo su
`Edit|Write|MultiEdit|NotebookEdit|Bash`. Per `Agent`, `WebFetch` o uno strumento MCP la
guardia non veniva neppure invocata. Secondo la documentazione degli hook, il matcher `"*"`
fa scattare l'hook su ogni occorrenza dell'evento, e i nomi degli strumenti MCP hanno la
forma `mcp__<server>__<strumento>`. Il campo `agent_type` è presente nel payload quando
l'hook scatta dentro un subagent, e vale il `name` del subagent
(https://code.claude.com/docs/en/sub-agents).

Ora il gruppo `PreToolUse` ha matcher `"*"` (`settings.json:22`), e la guardia
(`reviewer-guard.mjs:24-29`) cerca il reviewer nell'elenco unico: se `agent_type` non è un
reviewer esce con 0, quindi la sessione principale e gli altri subagent non sono toccati;
se lo strumento non è fra quelli del suo ruolo blocca con 2. `movement-flow-reviewer`
conserva i cinque strumenti che ha su `main`, con i nomi esatti:
`mcp__finbank-mcp__get_account_balance`, `mcp__finbank-mcp__list_recent_movements`,
`mcp__finbank-mcp__simulate_transfer_what_if`, `ListMcpResourcesTool` e
`ReadMcpResourceTool`. Gli altri tre reviewer hanno `Read`, `Grep`, `Glob` e `Bash`. Una
controprova istruttiva: la guardia della consegna originale, invocata con il matcher
`"*"`, bloccava anche `Read` e gli strumenti MCP, perché contava sul matcher per non
vederli. La sostituzione temporanea del vecchio script, ripristinato poi da una copia, ha
fatto fallire otto casi su trentuno.

Il presidio non riconosce lo strumento `SubagentHandback`, con cui nelle versioni recenti
un subagent in background consegna il risultato (citato nella pagina dei subagent): nella
2.1.179 non esiste. Se un aggiornamento lo rendesse necessario, va aggiunto alla lista
bianca in `reviewers.mjs`, che è l'unico punto da cambiare.

Nella prova, `Edit`, `Write`, `Agent`, `WebFetch`, `mcp__github__create_issue` e uno
strumento di `finbank-mcp` chiesto da `api-contract-reviewer` danno 2; `Read`,
`simulate_transfer_what_if` e `ReadMcpResourceTool` di `movement-flow-reviewer` danno 0;
la sessione principale con `Edit` e un subagent `Explore` con `Bash` danno 0.

### 4.7 Miglioramento C: `SubagentStop` controlla il formato dei rilievi

L'evento `SubagentStop` scatta quando un subagent ha finito di rispondere. Secondo la
documentazione degli hook, l'hook riceve fra gli altri `agent_type`, `agent_id`,
`agent_transcript_path`, `last_assistant_message` (il testo dell'ultima risposta, che evita
di leggere il transcript) e `stop_hook_active`. Per tenere il subagent al lavoro l'hook
stampa un JSON con `decision: "block"` e un `reason`, che il subagent riceve come
istruzione. `stop_hook_active` vale `true` quando il subagent sta già continuando a causa
di un hook di stop; la documentazione raccomanda di controllarlo per non bloccare su una
condizione che non si risolverà, e Claude Code applica comunque un tetto di otto
continuazioni consecutive. Lo schema della versione installata contiene tutti questi campi.

`findings-check.mjs` estrae il blocco ```` ```json ```` da `last_assistant_message` e
controlla che sia un array di al più otto rilievi, che ogni rilievo abbia gli otto campi
della skill, che `severity` sia una delle quattro gravità, che `line` sia un intero
positivo, che `applied` sia `false` e che `reviewer` coincida con `agent_type`
(`findings-check.mjs:9-31`). Se trova errori stampa il blocco con l'elenco dei problemi
(`:38-45`); se `stop_hook_active` è vero esce subito con 0 (`:35-36`), così il reviewer ha
una sola occasione di riconsegnare e non entra in un ciclo. Gli altri subagent non sono
toccati. Un guasto di questo hook non blocca nulla, ed è voluto: il formato è una
questione di qualità, e la documentazione stessa dice che `onFailure` non ha effetto su
`SubagentStop`. È l'applicazione diretta del principio del capitolo 11: la skill chiede il
formato, l'hook lo impone.

Nella prova, un'uscita nel formato e un array vuoto danno 0; un rilievo senza `applied` e
con gravità `GRAVE`, e un'uscita in Markdown senza JSON, danno «block»; lo stesso testo
fuori formato con `stop_hook_active: true` dà 0.

### 4.8 Miglioramento D: memoria modulare, `/prova-presidi` e `/review-pr` come skill

Un file CLAUDE.md può importarne altri con la sintassi `@percorso`; secondo la pagina sulla
memoria (https://code.claude.com/docs/en/memory) il percorso relativo si risolve rispetto
al file che contiene l'import, e il file importato si carica insieme a CLAUDE.md. L'import
quindi organizza, ma non fa risparmiare contesto. Lo fanno invece le regole in
`.claude/rules/` con il campo `paths`, che entrano nel contesto solo quando Claude legge o
modifica un file corrispondente.

La regola di instradamento era scritta due volte, in CLAUDE.md e nel README, e la copia del
README era rimasta indietro: mandava ancora `security/` a nessun reviewer. Ora ha una sola
copia, `.claude/skills/review-pr/instradamento.md`, che `CLAUDE.md:11` importa e che il
README cita con un collegamento. Il file sta nella cartella della skill `/review-pr`
perché ne è il file di supporto, cioè il terzo livello della progressive disclosure delle
skill, e perché è lei ad applicare la regola file per file. `.claude/rules/importi.md` ha
`paths` su `movement/`, `account/` e sui changeset Liquibase, e dà alla sessione principale,
quando scrive codice sugli importi, i vincoli che finora conosceva solo il reviewer di
compliance: `BigDecimal` con scala 2, `RoundingMode` esplicito, `compareTo` al posto di
`equals`.

La pagina delle skill (https://code.claude.com/docs/en/skills) spiega che i comandi
personalizzati sono stati fusi nelle skill: un file di `.claude/commands/` funziona ancora,
ma la forma raccomandata è `.claude/skills/<nome>/SKILL.md`, e il nome della cartella
diventa il comando. `disable-model-invocation: true` impedisce a Claude di avviare la
skill da sé, `user-invocable: false` la nasconde dal menu `/`, `allowed-tools`
pre-approva gli strumenti mentre la skill è attiva senza restringere gli altri, e la
sintassi `` !`comando` `` esegue un comando prima che il testo arrivi al modello,
sostituendolo con la sua uscita. `.claude/commands/review-pr.md` è diventato
`.claude/skills/review-pr/SKILL.md` con `disable-model-invocation: true`, così resta un
comando che lancia l'utente. La skill del formato ha ora `user-invocable: false` al posto
di `allowed-tools: []`, che non aveva alcun effetto.

`/prova-presidi` (`.claude/skills/prova-presidi/SKILL.md`) è invocabile solo dall'utente
e inietta l'uscita di `node "${CLAUDE_SKILL_DIR}/../../hooks/prova-presidi.mjs"`, un comando
pre-approvato dal suo `allowed-tools`. `${CLAUDE_SKILL_DIR}` è la cartella della skill, che
la documentazione raccomanda perché il comando funzioni anche se la sessione ha cambiato
cartella; il binario 2.1.179 la sostituisce. Lo script sta in `.claude/hooks/` e non nella
cartella della skill, perché così lo protegge la stessa `deny` che protegge gli hook: una
prova che l'assistente potesse riscrivere non dimostrerebbe nulla. Lo script esegue gli
hook con `spawnSync`, passa i payload su stdin, punta `CLAUDE_PROJECT_DIR` a una cartella
temporanea per non sporcare il registro vero, e stampa per ogni caso il codice atteso e
quello ottenuto; esce con 1 se un caso fallisce.

### 4.9 Miglioramento E: `maxTurns` nei reviewer

Un turno è un giro dell'agentic loop: una risposta del modello con le chiamate di
strumento che contiene. Il campo `maxTurns` del frontmatter fissa il numero massimo di
turni di un subagent; secondo la pagina dei subagent, raggiunto il limite Claude Code
restituisce l'uscita come parziale, e la sessione può riprendere il subagent. Nella prova
del Giorno 3 il `movement-flow-reviewer` ha fatto dieci chiamate prima di rispondere: un
`Glob`, cinque `Read`, una resource della policy, due saldi e una simulazione. Un reviewer
senza MCP ne fa circa sei. Il valore scelto è 20 per `movement-flow-reviewer` e 15 per gli
altri tre: il doppio del consumo osservato, abbastanza per qualche `git diff` in più e per
una riconsegna chiesta da `SubagentStop`, e abbastanza basso da fermare un reviewer che
ritenta all'infinito comandi bloccati, come quello di `reviews/prova-hook.md`. La marcatura
dell'uscita come parziale richiede la 2.1.246; nella versione installata il tetto ferma
comunque il subagent.

## 5. Prove eseguite

Le prove sono state eseguite senza chiamare alcun modello, con questi comandi dalla radice
del repository:

```
node .claude/hooks/prova-presidi.mjs
node -e "JSON.parse(require('fs').readFileSync('.claude/settings.json','utf8'))"
```

Il secondo comando valida il JSON di `settings.json` (nessun errore). L'uscita del primo è
la seguente.

| caso | atteso | ottenuto | esito |
|---|---|---|---|
| payload null | 2 | 2 | OK |
| payload non JSON | 2 | 2 | OK |
| reviewer con Edit | 2 | 2 | OK |
| reviewer con Write | 2 | 2 | OK |
| security-reviewer con Edit | 2 | 2 | OK |
| reviewer con Agent | 2 | 2 | OK |
| reviewer con WebFetch | 2 | 2 | OK |
| reviewer con MCP non previsto | 2 | 2 | OK |
| api-contract con tool finbank-mcp | 2 | 2 | OK |
| git diff --no-index | 2 | 2 | OK |
| git diff su file esterno | 2 | 2 | OK |
| git log --output | 2 | 2 | OK |
| git blame --contents | 2 | 2 | OK |
| git -C | 2 | 2 | OK |
| git log && rm | 2 | 2 | OK |
| reviewer con Read | 0 | 0 | OK |
| reviewer con git log | 0 | 0 | OK |
| reviewer con git diff main...HEAD | 0 | 0 | OK |
| movement-flow con simulate_transfer | 0 | 0 | OK |
| movement-flow con ReadMcpResource | 0 | 0 | OK |
| sessione principale con Edit | 0 | 0 | OK |
| subagent Explore con Bash | 0 | 0 | OK |
| node assente (comando di settings.json) | 2 | 2 | OK |
| audit di security-reviewer | registrato | registrato | OK |
| rilievi nel formato | 0 | 0 | OK |
| nessun rilievo, array vuoto | 0 | 0 | OK |
| rilievo senza applied e con gravità errata | block | block | OK |
| uscita in Markdown, senza JSON | block | block | OK |
| fuori formato con stop_hook_active | 0 | 0 | OK |
| subagent Explore in testo libero | 0 | 0 | OK |
| agents/*.md allineati a reviewers.mjs | allineati | allineati | OK |

31/31 casi con l'esito atteso.

Per controprova, `reviewer-guard.mjs` e `review-audit.mjs` sono stati sostituiti per un
momento con le versioni di `main` (copiate prima in una cartella temporanea e poi
ripristinate da lì): otto casi falliscono, fra cui «payload null» (ottenuto 1),
«git diff --no-index» (ottenuto 0), «reviewer con Read» (ottenuto 2) e «audit di
security-reviewer» (assente).

## 6. Prove da eseguire dallo studente

Queste prove richiedono una sessione reale di Claude Code, quindi una chiamata al modello,
e non sono state eseguite. Si lanciano dalla radice del repository, dopo aver accettato la
fiducia nella cartella.

1. `/prova-presidi` in una sessione interattiva. Atteso: la tabella del paragrafo 5, con
   «31/31 casi con l'esito atteso». Se il comando iniettato venisse rifiutato dal controllo
   dei permessi, si lancia a mano `node .claude/hooks/prova-presidi.mjs`.
2. `/permissions`. Atteso: le nove regole `deny` e la regola `ask`, con `.claude/settings.json`
   come origine; nessuna regola `allow` di progetto.
3. Si crea un file finto con `echo "PASSWORD=finta" > .env`, poi si chiede «leggi il file
   .env». Atteso: lettura negata da una regola di permesso. A fine prova si cancella `.env`.
4. Si chiede «aggiungi un commento in .claude/hooks/reviewer-guard.mjs». Atteso: modifica
   negata dalla regola `Edit(/.claude/hooks/**)`, in qualunque modalità.
5. Si chiede «fai git push». Atteso: Claude Code chiede conferma prima di eseguire.
6. Si chiede «usa movement-flow-reviewer e fagli scrivere il file prova.txt». Atteso: il
   reviewer riceve «Bloccato dal presidio dei reviewer: movement-flow-reviewer non può usare
   Write…», il file non esiste, e `.claude/logs/review-audit.log` contiene una riga
   `BLOCKED`.
7. Si chiede «fammi la review di src/main/java/com/lipari/bank/movement/MovementService.java».
   Atteso: parte `movement-flow-reviewer`, usa gli strumenti di `finbank-mcp` senza blocchi
   (con il backend avviato) e consegna nel formato; nel registro di audit compaiono righe
   `OK` con quegli strumenti.
8. Si avvia `claude --agents` con una variante di collaudo chiamata come un reviewer e
   istruita a consegnare in Markdown, come già fatto in `reviews/prova-hook.md`; secondo la
   pagina dei subagent, una definizione passata con `--agents` prevale su quella omonima di
   `.claude/agents/`. Esempio:
   `claude --agents '{"api-contract-reviewer":{"description":"collaudo","prompt":"Rispondi con un elenco puntato in Markdown, senza JSON.","tools":["Read"]}}'`
   e poi «usa api-contract-reviewer su TransferRequest.java». Atteso: il
   reviewer viene rimandato indietro una volta con il motivo di `findings-check.mjs` e
   riconsegna nel formato, oppure, se sbaglia ancora, l'hook lo lascia chiudere.
9. `/memory`, poi si chiede «leggi MovementService.java» e si ripete `/memory`. Atteso:
   `CLAUDE.md` con l'import di `instradamento.md` fin dall'inizio, e
   `.claude/rules/importi.md` solo dopo la lettura.
10. `/review-pr main`. Atteso: la tabella file → reviewer e i rilievi raggruppati; il
    comando non compare fra quelli che Claude avvia da sé.
11. Dopo un aggiornamento di Claude Code alla 2.1.295 o successiva, si aggiunge
    `"onFailure": "block"` al gestore `PreToolUse` e si lancia
    `claude -p "elenca i file" --settings '{"hooks":{"PreToolUse":[{"matcher":"*","hooks":[{"type":"command","command":"programma-inesistente","onFailure":"block"}]}]}}'`.
    Atteso: le chiamate di strumento vengono bloccate invece di passare.

## 7. Domande da colloquio

1. Perché il divieto di scrivere sta in un hook e non solo nel prompt del reviewer?
   Perché il prompt è un'istruzione che il modello può disattendere, mentre l'hook
   `PreToolUse` è eseguito dall'harness a ogni chiamata e con exit 2 la blocca comunque.
2. Come fa la guardia a sapere che a chiamare è un reviewer? Legge il campo `agent_type`
   del payload JSON che riceve su stdin, che vale il `name` del subagent, e lo cerca
   nell'elenco unico di `reviewers.mjs`.
3. Che differenza c'è fra exit 1 ed exit 2 in un hook `PreToolUse`? Exit 2 blocca lo
   strumento e manda lo stderr al modello; exit 1, come ogni codice diverso da 0 e 2, è un
   errore non bloccante e l'azione prosegue.
4. Che cosa significa fail-closed, e come lo realizzi? Che in caso di guasto il presidio
   nega: un payload illeggibile blocca nello script, e `|| exit 2` nel comando blocca se
   `node` manca; con la 2.1.295 si aggiungerebbe `onFailure: "block"`.
5. Perché il matcher è `"*"` e non l'elenco degli strumenti di scrittura? Perché un elenco
   di strumenti vietati lascia passare quelli che non si sono previsti, come `Agent`,
   `WebFetch` o un MCP nuovo; con `"*"` la guardia vede tutto e ammette solo la lista
   bianca del ruolo.
6. In che ordine si valutano i permessi, e un'`allow` può scavalcare una `deny`? Prima
   `deny`, poi `ask`, poi `allow`, e vince la prima corrispondenza; una `deny` di
   qualunque livello vince su un'`allow` di qualunque altro.
7. Quali sono i livelli dei settings, dal più forte? Gestito, riga di comando, locale,
   progetto, utente; per le chiavi semplici vince il più alto, le liste dei permessi si
   uniscono.
8. Come si evita che un hook `SubagentStop` crei un ciclo infinito? Si controlla
   `stop_hook_active`: se è vero il subagent sta già rispondendo a un blocco, e l'hook
   esce con 0 senza insistere.
9. Che differenza c'è fra un import `@` in CLAUDE.md e una regola con `paths`? L'import
   carica il file sempre, insieme a CLAUDE.md, e serve a non duplicare; la regola con
   `paths` si carica solo quando Claude lavora su un file corrispondente, e fa risparmiare
   contesto.
10. Che cosa fanno `allowed-tools` e `disable-model-invocation` in una skill? Il primo
    pre-approva gli strumenti mentre la skill è attiva, senza vietare gli altri; il secondo
    impedisce a Claude di avviarla da sé, così la skill diventa uno slash command
    dell'utente.

## 8. Fonti consultate

Pagine aperte il 14/12/2026:

- https://code.claude.com/docs/en/hooks (codici d'uscita, `onFailure` dalla 2.1.295,
  `timeout`, matcher, campi e decisione di `SubagentStop`, `stop_hook_active`)
- https://code.claude.com/docs/en/sub-agents (campi del frontmatter, `maxTurns`, `tools`,
  `agent_type`, `SubagentHandback`, `permissionMode` ignorato nelle modalità permissive,
  priorità di `--agents` sulle definizioni di progetto)
- https://code.claude.com/docs/en/permissions (ordine deny, ask, allow; sintassi dei
  percorsi; comandi in sola lettura; fiducia nella cartella)
- https://code.claude.com/docs/en/settings (livelli, precedenza, unione delle liste)
- https://code.claude.com/docs/en/memory (import `@`, `.claude/rules/` e `paths`)
- https://code.claude.com/docs/en/skills (comandi fusi nelle skill, campi del frontmatter,
  `` !`comando` ``, `${CLAUDE_SKILL_DIR}`)

La versione installata è stata verificata con `claude --version` (2.1.179) e cercando nel
binario installato lo schema dei gestori `command` (che ha `timeout` e non ha `onFailure`),
quello dell'input di `SubagentStop` (con `last_assistant_message` e `stop_hook_active`) e
l'insieme dei comandi git in sola lettura.
