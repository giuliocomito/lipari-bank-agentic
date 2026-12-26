"""Prove della Code Review Suite senza chiamate al modello, con query() sostituita da un
generatore di messaggi scritti a mano.

    .venv/Scripts/python -m unittest discover -s suite_tests -v
"""

import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import code_review_suite as suite  # noqa: E402
from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage,  # noqa: E402
                              ToolUseBlock)
from claude_agent_sdk._internal.transport.subprocess_cli import (  # noqa: E402
    SubprocessCLITransport)

RILIEVO = ('{"reviewer": "%s", "severity": "%s", "file": "src/A.java", "line": 10, '
           '"check": "x", "finding": "Il saldo viene letto senza lock pessimistico", '
           '"proposed_fix": "p", "applied": false}')


def rilievo(reviewer: str, gravita: str) -> dict:
    """Costruisce un rilievo valido del reviewer indicato, con la gravità data."""
    return json.loads(RILIEVO % (reviewer, gravita))


def consuntivo(**campi):
    """Costruisce un ResultMessage di successo, in cui i campi passati sostituiscono i predefiniti."""
    base = dict(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False,
                num_turns=1, session_id="s", total_cost_usd=0.01, result="",
                structured_output={"findings": []})
    return ResultMessage(**{**base, **campi})


def risposta(findings=(), costo: float = 0.01, attesa: float = 0.0):
    """Restituisce un query() simulato che attende e poi consegna i rilievi e il consuntivo."""
    async def finto_query(prompt, options):
        """Attende il tempo indicato e consegna i rilievi con il consuntivo."""
        await asyncio.sleep(attesa)
        yield consuntivo(total_cost_usd=costo, structured_output={"findings": list(findings)})
    return finto_query


def esito_con(nome: str, *rilievi: dict) -> suite.Esito:
    """Costruisce l'Esito di un reviewer a partire dai rilievi della sua uscita strutturata."""
    e = suite.Esito(nome, "")
    suite.interpreta(e, consuntivo(structured_output={"findings": list(rilievi)}))
    return e


def flag_cli(opzioni: ClaudeAgentOptions) -> list[str]:
    """Restituisce gli argomenti con cui l'SDK lancerebbe la CLI, senza lanciarla."""
    opzioni.cli_path = "claude"
    return SubprocessCLITransport(prompt="x", options=opzioni)._build_command()


class UscitaStrutturata(unittest.TestCase):
    def test_i_rilievi_si_leggono_da_structured_output(self):
        """Verifica che i rilievi si leggano da structured_output."""
        e = esito_con("r", rilievo("r", "HIGH"))
        self.assertEqual((len(e.findings), e.findings[0]["severity"], e.errore), (1, "HIGH", None))

    def test_success_senza_structured_output_fa_fallire_il_worker(self):
        """Verifica che un esito success senza structured_output faccia fallire il worker."""
        e = suite.Esito("r", "d")
        suite.interpreta(e, consuntivo(structured_output=None, result="Non ho trovato niente."))
        self.assertIn("nessuna uscita strutturata", e.errore)

    def test_rilievo_senza_riga_viene_scartato_e_contato(self):
        """Verifica che un rilievo senza riga venga scartato e contato."""
        e = esito_con("r", {"severity": "HIGH", "file": "a.java"})
        self.assertEqual((e.findings, e.scartati, e.errore), ([], 1, None))

    def test_lo_schema_passa_alla_cli_con_le_gravita_ammesse(self):
        """Verifica che lo schema, con le gravità ammesse, arrivi alla CLI come --json-schema."""
        o = suite.opzioni({})
        self.assertEqual(o.output_format["type"], "json_schema")
        voce = o.output_format["schema"]["properties"]["findings"]["items"]
        self.assertEqual(voce["properties"]["severity"]["enum"], suite.GRAVITA)
        comando = flag_cli(o)
        self.assertEqual(json.loads(comando[comando.index("--json-schema") + 1]),
                         suite.SCHEMA_RILIEVI)


class Consolidamento(unittest.TestCase):
    def test_stesso_difetto_da_due_reviewer_compare_una_volta(self):
        """Verifica che lo stesso difetto segnalato da due reviewer compaia una volta sola."""
        unici = suite.consolida([esito_con("a", rilievo("a", "HIGH")),
                                 esito_con("b", rilievo("b", "HIGH"))])
        self.assertEqual(len(unici), 1)
        self.assertEqual(unici[0]["reviewers"], ["a", "b"])
        self.assertFalse(unici[0]["discordanti"])

    def test_gravita_discordanti_conservate_e_vale_la_piu_alta(self):
        """Verifica che le gravità discordanti si conservino e che valga la più alta."""
        u = suite.consolida([esito_con("a", rilievo("a", "MEDIUM")),
                             esito_con("b", rilievo("b", "CRITICAL"))])[0]
        self.assertTrue(u["discordanti"])
        self.assertEqual(u["severity"], "CRITICAL")
        self.assertEqual(u["severity_per_reviewer"], {"a": "MEDIUM", "b": "CRITICAL"})
        self.assertEqual(len(u["rilievi"]), 2)

    def test_difetti_diversi_sulla_stessa_riga_restano_separati(self):
        """Verifica che due difetti diversi sulla stessa riga restino separati."""
        # È il caso del primo run reale: concorrenza e autorizzazione sulla stessa findById.
        a = {"reviewer": "movement-flow-reviewer", "severity": "CRITICAL", "file": "S.java",
             "line": 29, "check": "2", "proposed_fix": "Aggiungere findByIdForUpdate con @Lock",
             "finding": "I conti sono letti senza lock pessimistico: due bonifici simultanei "
                        "leggono lo stesso saldo e uno sovrascrive l'altro."}
        b = {"reviewer": "security-reviewer", "severity": "CRITICAL", "file": "S.java",
             "line": 29, "check": "4", "proposed_fix": "Verificare la titolarità del conto",
             "finding": "Il conto di partenza arriva dal body e nessuno verifica che l'utente "
                        "autenticato ne sia titolare."}
        unici = suite.consolida([esito_con("a", a), esito_con("b", b)])
        self.assertEqual(len(unici), 2)
        self.assertFalse(any(u["discordanti"] for u in unici))

    def test_stesso_difetto_con_parole_diverse_si_riconosce_dagli_identificatori(self):
        """Verifica che lo stesso difetto, descritto con altre parole, si riconosca dagli identificatori."""
        a = {"reviewer": "api-contract-reviewer", "severity": "HIGH", "file": "A.java",
             "line": 25, "check": "3", "proposed_fix": "Mappare a 401",
             "finding": "queryForObject lancia EmptyResultDataAccessException e il client "
                        "riceve un 500 invece del 401 del contratto."}
        b = {"reviewer": "security-reviewer", "severity": "MEDIUM", "file": "A.java",
             "line": 25, "check": "3", "proposed_fix": "Risposta uniforme",
             "finding": "Con uno username inesistente queryForObject solleva "
                        "EmptyResultDataAccessException: la risposta diversa rivela chi esiste."}
        unici = suite.consolida([esito_con("a", a), esito_con("b", b)])
        self.assertEqual(len(unici), 1)
        self.assertTrue(unici[0]["discordanti"])
        self.assertEqual(unici[0]["severity"], "HIGH")


class ConQueryFinto(unittest.TestCase):
    """Base delle prove che eseguono la suite con query() simulato, in una cartella temporanea."""

    def setUp(self):
        """Devia RADICE su una cartella temporanea."""
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = mock.patch.object(suite, "RADICE", Path(self.tmp.name))
        self.radice.start()

    def tearDown(self):
        """Ripristina RADICE e cancella la cartella temporanea."""
        self.radice.stop()
        self.tmp.cleanup()

    def lancia(self, finto_query, otel=False):
        """Esegue la suite con il query() simulato indicato."""
        with mock.patch.object(suite, "query", finto_query):
            return asyncio.run(suite.suite("bersaglio", suite.Log("test"), otel))

    def righe_log(self) -> list[dict]:
        """Restituisce le righe del registro JSONL della corsa."""
        testo = (Path(self.tmp.name) / ".claude" / "logs" / "suite-audit.jsonl").read_text("utf-8")
        return [json.loads(r) for r in testo.splitlines()]


class Tetti(ConQueryFinto):
    def test_i_worker_partono_insieme(self):
        """Verifica che i quattro worker partano insieme e non in sequenza."""
        esiti, interruzione, secondi = self.lancia(risposta(attesa=0.5))
        self.assertIsNone(interruzione)
        self.assertLess(secondi, 1.5, "in sequenza sarebbero almeno 2 secondi")
        self.assertTrue(all(e.errore is None for e in esiti))
        # Il parallelismo si legge dagli orari, perché tutti partono prima che uno finisca.
        self.assertLess(max(e.avvio for e in esiti), min(e.fine for e in esiti))

    def test_il_tetto_di_tempo_ferma_i_worker(self):
        """Verifica che il tetto di tempo interrompa tutti i worker."""
        with mock.patch.object(suite, "TETTO_SECONDI", 0.3):
            esiti, interruzione, secondi = self.lancia(risposta(attesa=5))
        self.assertIn("durata", interruzione)
        self.assertLess(secondi, 2)
        self.assertTrue(all(e.errore.startswith("interrotto") for e in esiti))
        self.assertEqual([r["evento"] for r in self.righe_log()].count("interrotto"), 4)

    def test_il_tetto_di_costo_ferma_quelli_ancora_in_corso(self):
        """Verifica che il tetto di costo fermi i worker ancora in corso."""
        async def finto_query(prompt, options):
            """Fa attendere il security-reviewer e fa costare 2 dollari a ogni worker."""
            await asyncio.sleep(5 if "security" in prompt else 0.05)
            yield consuntivo(total_cost_usd=2.0)
        esiti, interruzione, secondi = self.lancia(finto_query)
        self.assertIn("costo", interruzione)
        self.assertLess(secondi, 2)
        fermato = next(e for e in esiti if e.nome == "security-reviewer")
        self.assertTrue(fermato.errore.startswith("interrotto"))

    def test_il_tetto_sui_token_conta_i_subagent_e_ferma_i_lenti(self):
        """Verifica che il tetto sui token conti i subagent e fermi i worker più lenti."""
        async def finto_query(prompt, options):
            """Fa attendere il security-reviewer e riporta in model_usage i token del subagent."""
            await asyncio.sleep(5 if "security" in prompt else 0.05)
            # usage, che conta solo il ciclo principale, è piccolo; model_usage comprende il subagent
            yield consuntivo(usage={"input_tokens": 10},
                             model_usage={"claude-sonnet": {"inputTokens": 400, "outputTokens": 100,
                                                            "cacheReadInputTokens": 500}})
        with mock.patch.object(suite, "TETTO_TOKEN", 2000):
            esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIn("token", interruzione)
        fermato = next(e for e in esiti if e.nome == "security-reviewer")
        self.assertTrue(fermato.errore.startswith("interrotto"))

    def test_i_tetti_dei_worker_sommati_lasciano_un_margine(self):
        """Verifica che le quote dei worker, sommate, lascino il margine sul tetto della suite."""
        visti = []

        async def finto_query(prompt, options):
            """Annota la quota di costo ricevuta da ogni worker."""
            visti.append(options.max_budget_usd)
            yield consuntivo()
        self.lancia(finto_query)
        self.assertEqual(len(visti), len(suite.REVIEWERS))
        self.assertAlmostEqual(sum(visti), suite.TETTO_COSTO * (1 - suite.MARGINE_COSTO))

    def test_un_worker_che_cade_non_ferma_gli_altri(self):
        """Verifica che un worker che solleva un'eccezione non fermi gli altri."""
        async def finto_query(prompt, options):
            """Fa sollevare un errore al solo security-reviewer."""
            if "security" in prompt:
                raise RuntimeError("CLI non trovata")
            yield consuntivo()
        esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIsNone(interruzione)
        caduto = [e for e in esiti if e.errore]
        self.assertEqual([e.nome for e in caduto], ["security-reviewer"])
        self.assertIn("CLI non trovata", caduto[0].errore)


class DifettiRiprodotti(ConQueryFinto):
    """Riproduce i difetti della mappa; ogni prova falliva sul codice di partenza."""

    def test_b1_eccezione_fuori_dal_try_rende_il_worker_fallito(self):
        """Verifica che un'eccezione fuori dal try di esegui renda fallito il worker."""
        with mock.patch.object(suite, "interpreta", side_effect=ValueError("rotto")):
            esiti, interruzione, _ = self.lancia(risposta())
        self.assertTrue(all(e.errore and "rotto" in e.errore for e in esiti))
        self.assertTrue(all(e.fine for e in esiti))

    def test_b1_anche_il_log_che_cade_rende_il_worker_fallito(self):
        """Verifica che anche un errore nel registro della fine renda fallito il worker."""
        originale = suite.Log.evento

        def evento(log, reviewer, cosa, **dati):
            """Fa fallire la scrittura dell'evento di fine e lascia passare gli altri."""
            if cosa == "fine":
                raise OSError("suite-audit.jsonl bloccato da un altro processo")
            return originale(log, reviewer, cosa, **dati)
        with mock.patch.object(suite.Log, "evento", evento):
            esiti, _, _ = self.lancia(risposta())
        self.assertTrue(all(e.errore and "OSError" in e.errore for e in esiti))

    def test_b2_sforamento_di_una_risposta_non_interrompe_una_corsa_finita(self):
        """Verifica che lo sforamento di una risposta non interrompa una corsa già finita."""
        async def finto_query(prompt, options):
            """Fa superare a ogni worker la propria quota del 2 per cento, come l'SDK permette."""
            yield consuntivo(total_cost_usd=options.max_budget_usd * 1.02)
        esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIsNone(interruzione)
        self.assertTrue(all(e.errore is None for e in esiti))

    def test_b2_tetto_superato_a_corsa_finita_non_ferma_nessuno(self):
        """Verifica che un tetto superato a corsa finita produca un avviso e non fermi nessuno."""
        esiti, interruzione, _ = self.lancia(risposta(costo=2.0))
        self.assertIsNone(interruzione)
        self.assertIn("costo", suite.oltre_tetto(esiti))
        self.assertTrue(all(e.errore is None for e in esiti))

    def test_b4_un_array_vuoto_nel_testo_non_azzera_i_rilievi(self):
        """Verifica che un array vuoto nel testo della risposta non azzeri i rilievi."""
        r = RILIEVO % ("r", "HIGH")

        async def finto_query(prompt, options):
            """Consegna un testo con un array vuoto e un'uscita strutturata con un rilievo."""
            yield consuntivo(result="Ho controllato [] niente\n[" + r + "]",
                             structured_output={"findings": [json.loads(r)]})
        esiti, _, _ = self.lancia(finto_query)
        self.assertTrue(all(len(e.findings) == 1 for e in esiti))

    def test_b5_righe_impossibili_vengono_scartate(self):
        """Verifica che le righe non intere o non positive vengano scartate."""
        for riga in (True, -5, 0, "10"):
            self.assertIsNone(suite.normalizza({**rilievo("r", "HIGH"), "line": riga}, "r"), riga)

    def test_b6_le_opzioni_dicono_cio_che_dicono_i_commenti(self):
        """Verifica che le opzioni passate alla CLI corrispondano a ciò che dicono i commenti."""
        visti = []

        async def finto_query(prompt, options):
            """Annota le opzioni ricevute da ogni worker."""
            visti.append(options)
            yield consuntivo()
        self.lancia(finto_query)
        # Con setting_sources=None la CLI non riceve il flag e carica tutte le fonti, quindi
        # ["project"] serve a isolare la corsa da ~/.claude e non a caricare la .claude/ del progetto.
        self.assertFalse(any(a.startswith("--setting-sources") for a in flag_cli(ClaudeAgentOptions())))
        comando = flag_cli(visti[0])
        self.assertIn("--setting-sources=project", comando)
        # Con dontAsk ciò che non è approvato viene negato in modo esplicito.
        self.assertEqual(comando[comando.index("--permission-mode") + 1], "dontAsk")


class Guardrail(unittest.TestCase):
    def decisione(self, strumento, **ingresso):
        """Restituisce la decisione della guardia per lo strumento e l'input indicati."""
        uscita = asyncio.run(suite.guardia({"tool_name": strumento, "tool_input": ingresso}, None, {}))
        return uscita.get("hookSpecificOutput", {}).get("permissionDecision")

    def test_la_guardia_nega_scrittura_e_comandi_non_git(self):
        """Verifica che la guardia neghi la scrittura e i comandi diversi da git."""
        self.assertEqual(self.decisione("Bash", command="git diff; rm -rf src"), "deny")
        self.assertEqual(self.decisione("Bash", command="curl http://x"), "deny")
        self.assertEqual(self.decisione("Write", file_path="src/A.java"), "deny")

    def test_la_guardia_lascia_passare_git_in_lettura(self):
        """Verifica che la guardia lasci passare git in lettura."""
        self.assertIsNone(self.decisione("Bash", command="git log -5"))

    def test_stessa_regola_dell_hook_javascript(self):
        """Verifica la regola su git con gli stessi comandi usati da prova-presidi.mjs."""
        casi = json.loads((suite.RADICE / ".claude/hooks/casi-guardia.json").read_text(encoding="utf-8"))
        for comando in casi["ammessi"]:
            self.assertIsNone(self.decisione("Bash", command=comando), comando)
        for comando in casi["vietati"]:
            self.assertEqual(self.decisione("Bash", command=comando), "deny", comando)

    def test_le_opzioni_portano_hook_e_permission_mode(self):
        """Verifica che le opzioni registrino la guardia come hook e impostino dontAsk."""
        o = suite.opzioni({})
        self.assertEqual(o.permission_mode, "dontAsk")
        (matcher,) = o.hooks["PreToolUse"]
        self.assertIn("Write", matcher.matcher)
        self.assertIs(matcher.hooks[0], suite.guardia)


class Osservabilita(ConQueryFinto):
    def test_il_correlation_id_arriva_alla_cli(self):
        """Verifica che il correlation ID arrivi alla CLI e che la telemetria resti spenta."""
        visti = []

        async def finto_query(prompt, options):
            """Annota l'ambiente ricevuto da ogni worker."""
            visti.append(options.env)
            yield consuntivo()
        self.lancia(finto_query)
        self.assertTrue(all(env["SUITE_CORRELATION_ID"] == "test" for env in visti))
        self.assertNotIn("CLAUDE_CODE_ENABLE_TELEMETRY", visti[0])

    def test_otel_accende_la_telemetria_della_cli(self):
        """Verifica che --otel accenda la telemetria della CLI senza l'esportatore console."""
        visti = []

        async def finto_query(prompt, options):
            """Annota l'ambiente ricevuto da ogni worker."""
            visti.append(options.env)
            yield consuntivo()
        self.lancia(finto_query, otel=True)
        env = visti[0]
        self.assertEqual(env["CLAUDE_CODE_ENABLE_TELEMETRY"], "1")
        self.assertEqual(env["OTEL_TRACES_EXPORTER"], "otlp")
        self.assertIn("suite.correlation_id=test", env["OTEL_RESOURCE_ATTRIBUTES"])
        self.assertNotIn("console", env.values())

    def test_ogni_strumento_usato_e_la_sessione_finiscono_nel_log(self):
        """Verifica che ogni strumento usato e il session_id finiscano nel registro."""
        async def finto_query(prompt, options):
            """Consegna uno strumento del ciclo principale, uno del subagent e il session_id."""
            yield AssistantMessage(content=[ToolUseBlock(id="t1", name="Agent", input={})],
                                   model="finto")
            yield AssistantMessage(content=[ToolUseBlock(id="t2", name="Read", input={})],
                                   model="finto", parent_tool_use_id="t1")
            yield consuntivo(session_id="s-123")
        self.lancia(finto_query)
        righe = self.righe_log()
        strumenti = [(r["nome"], r["subagent"]) for r in righe if r["evento"] == "strumento"]
        self.assertEqual(strumenti.count(("Agent", False)), 4)
        self.assertEqual(strumenti.count(("Read", True)), 4)
        self.assertTrue(all(r["session_id"] == "s-123" for r in righe if r["evento"] == "fine"
                            and r["reviewer"] != "suite"))

    def test_model_usage_somma_i_modelli(self):
        """Verifica che i token di model_usage si sommino su tutti i modelli."""
        e = suite.Esito("r", "d")
        suite.leggi_consuntivo(e, consuntivo(model_usage={
            "opus": {"inputTokens": 10, "outputTokens": 5, "cacheReadInputTokens": 100},
            "sonnet": {"inputTokens": 20, "outputTokens": 7, "cacheCreationInputTokens": 50}}))
        self.assertEqual(e.token, {"input": 30, "output": 12, "cache_letti": 100,
                                   "cache_scritti": 50})


class RigaDiComando(ConQueryFinto):
    """Esegue la corsa completa da main() con il query() simulato, senza chiamare il modello."""

    def corsa(self, finto_query, *argomenti):
        """Esegue main() con gli argomenti dati e restituisce il codice di uscita e il report."""
        with mock.patch.object(suite, "query", finto_query), \
                mock.patch.object(sys, "argv", ["code_review_suite.py", "src/", *argomenti]), \
                mock.patch.multiple(suite, TETTO_SECONDI=600, TETTO_COSTO=5.0, TETTO_TOKEN=3_000_000):
            codice = suite.main()
        (report,) = (Path(self.tmp.name) / "reviews" / "suite").glob("*.json")
        return codice, json.loads(report.read_text("utf-8")), report.with_suffix(".md").read_text("utf-8")

    def test_corsa_completa_con_cancello(self):
        """Verifica che con --fail-on HIGH la corsa esca con 4 ed elenchi gli strumenti negati."""
        async def finto_query(prompt, options):
            """Consegna un rilievo HIGH per worker e un rifiuto di Bash fra i permission_denials."""
            nome = prompt.split()[3]
            yield consuntivo(structured_output={"findings": [rilievo(nome, "HIGH")]},
                             permission_denials=[{"tool_name": "Bash", "tool_use_id": "t9",
                                                  "tool_input": {"command": "rm -rf src"}}])
        codice, dati, md = self.corsa(finto_query, "--fail-on", "HIGH")
        self.assertEqual(codice, 4)
        self.assertEqual((dati["findings_totali"], len(dati["findings"])), (4, 1))
        self.assertEqual(dati["riepilogo"]["HIGH"], 1)
        self.assertEqual(dati["reviewer"][0]["negati"][0]["tool_name"], "Bash")
        self.assertIn("Strumenti negati", md)

    def test_tetto_token_da_riga_di_comando(self):
        """Verifica che --tetto-token interrompa la corsa e la faccia uscire con 3."""
        async def finto_query(prompt, options):
            """Fa attendere il security-reviewer e riporta 50 token per worker."""
            await asyncio.sleep(5 if "security" in prompt else 0.05)
            yield consuntivo(model_usage={"m": {"inputTokens": 50}})
        codice, dati, _ = self.corsa(finto_query, "--tetto-token", "100")
        self.assertEqual(codice, 3)
        self.assertEqual(dati["tetti"]["token"], 100)

    def test_un_reviewer_che_non_consegna_blocca_il_cancello(self):
        """Verifica che un reviewer che non consegna faccia uscire la corsa con 5."""
        async def finto_query(prompt, options):
            """Fa chiudere il security-reviewer senza uscita strutturata."""
            yield consuntivo(structured_output=None if "security" in prompt else {"findings": []})
        codice, dati, _ = self.corsa(finto_query, "--fail-on", "CRITICAL")
        self.assertEqual(codice, 5)

    def test_help(self):
        """Verifica che l'aiuto della riga di comando elenchi --tetto-token e --otel."""
        uscita = subprocess.run([sys.executable, str(Path(suite.__file__)), "--help"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(uscita.returncode, 0)
        self.assertIn("--tetto-token", uscita.stdout)
        self.assertIn("--otel", uscita.stdout)


if __name__ == "__main__":
    unittest.main()
