"""Test della Code Review Suite che non chiamano il modello: query() è sostituita
da un generatore che restituisce messaggi costruiti a mano.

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
    return json.loads(RILIEVO % (reviewer, gravita))


def consuntivo(**campi):
    """Un ResultMessage di successo; i campi passati sostituiscono quelli predefiniti."""
    base = dict(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False,
                num_turns=1, session_id="s", total_cost_usd=0.01, result="",
                structured_output={"findings": []})
    return ResultMessage(**{**base, **campi})


def risposta(findings=(), costo: float = 0.01, attesa: float = 0.0):
    """Un finto query(): aspetta, poi restituisce l'uscita strutturata e il consuntivo."""
    async def finto_query(prompt, options):
        await asyncio.sleep(attesa)
        yield consuntivo(total_cost_usd=costo, structured_output={"findings": list(findings)})
    return finto_query


def esito_con(nome: str, *rilievi: dict) -> suite.Esito:
    e = suite.Esito(nome, "")
    suite.interpreta(e, consuntivo(structured_output={"findings": list(rilievi)}))
    return e


def flag_cli(opzioni: ClaudeAgentOptions) -> list[str]:
    """Gli argomenti con cui l'SDK lancerebbe la CLI, senza lanciarla."""
    opzioni.cli_path = "claude"
    return SubprocessCLITransport(prompt="x", options=opzioni)._build_command()


class UscitaStrutturata(unittest.TestCase):
    def test_i_rilievi_si_leggono_da_structured_output(self):
        e = esito_con("r", rilievo("r", "HIGH"))
        self.assertEqual((len(e.findings), e.findings[0]["severity"], e.errore), (1, "HIGH", None))

    def test_success_senza_structured_output_fa_fallire_il_worker(self):
        e = suite.Esito("r", "d")
        suite.interpreta(e, consuntivo(structured_output=None, result="Non ho trovato niente."))
        self.assertIn("nessuna uscita strutturata", e.errore)

    def test_rilievo_senza_riga_viene_scartato_e_contato(self):
        e = esito_con("r", {"severity": "HIGH", "file": "a.java"})
        self.assertEqual((e.findings, e.scartati, e.errore), ([], 1, None))

    def test_lo_schema_passa_alla_cli_con_le_gravita_ammesse(self):
        o = suite.opzioni({})
        self.assertEqual(o.output_format["type"], "json_schema")
        voce = o.output_format["schema"]["properties"]["findings"]["items"]
        self.assertEqual(voce["properties"]["severity"]["enum"], suite.GRAVITA)
        comando = flag_cli(o)
        self.assertEqual(json.loads(comando[comando.index("--json-schema") + 1]),
                         suite.SCHEMA_RILIEVI)


class Consolidamento(unittest.TestCase):
    def test_stesso_difetto_da_due_reviewer_compare_una_volta(self):
        unici = suite.consolida([esito_con("a", rilievo("a", "HIGH")),
                                 esito_con("b", rilievo("b", "HIGH"))])
        self.assertEqual(len(unici), 1)
        self.assertEqual(unici[0]["reviewers"], ["a", "b"])
        self.assertFalse(unici[0]["discordanti"])

    def test_gravita_discordanti_conservate_e_vale_la_piu_alta(self):
        u = suite.consolida([esito_con("a", rilievo("a", "MEDIUM")),
                             esito_con("b", rilievo("b", "CRITICAL"))])[0]
        self.assertTrue(u["discordanti"])
        self.assertEqual(u["severity"], "CRITICAL")
        self.assertEqual(u["severity_per_reviewer"], {"a": "MEDIUM", "b": "CRITICAL"})
        self.assertEqual(len(u["rilievi"]), 2)

    def test_difetti_diversi_sulla_stessa_riga_restano_separati(self):
        # Il caso del primo run vero: concorrenza e autorizzazione sulla stessa findById.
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
    """Log e report in una cartella temporanea, query() sostituita da un generatore finto."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = mock.patch.object(suite, "RADICE", Path(self.tmp.name))
        self.radice.start()

    def tearDown(self):
        self.radice.stop()
        self.tmp.cleanup()

    def lancia(self, finto_query, otel=False):
        with mock.patch.object(suite, "query", finto_query):
            return asyncio.run(suite.suite("bersaglio", suite.Log("test"), otel))

    def righe_log(self) -> list[dict]:
        testo = (Path(self.tmp.name) / ".claude" / "logs" / "suite-audit.jsonl").read_text("utf-8")
        return [json.loads(r) for r in testo.splitlines()]


class Tetti(ConQueryFinto):
    def test_i_worker_partono_insieme(self):
        esiti, interruzione, secondi = self.lancia(risposta(attesa=0.5))
        self.assertIsNone(interruzione)
        self.assertLess(secondi, 1.5, "in sequenza sarebbero almeno 2 secondi")
        self.assertTrue(all(e.errore is None for e in esiti))
        # Il parallelismo si legge dagli orari: tutti partono prima che uno finisca.
        self.assertLess(max(e.avvio for e in esiti), min(e.fine for e in esiti))

    def test_il_tetto_di_tempo_ferma_i_worker(self):
        with mock.patch.object(suite, "TETTO_SECONDI", 0.3):
            esiti, interruzione, secondi = self.lancia(risposta(attesa=5))
        self.assertIn("durata", interruzione)
        self.assertLess(secondi, 2)
        self.assertTrue(all(e.errore.startswith("interrotto") for e in esiti))
        self.assertEqual([r["evento"] for r in self.righe_log()].count("interrotto"), 4)

    def test_il_tetto_di_costo_ferma_quelli_ancora_in_corso(self):
        async def finto_query(prompt, options):
            await asyncio.sleep(5 if "security" in prompt else 0.05)
            yield consuntivo(total_cost_usd=2.0)
        esiti, interruzione, secondi = self.lancia(finto_query)
        self.assertIn("costo", interruzione)
        self.assertLess(secondi, 2)
        fermato = next(e for e in esiti if e.nome == "security-reviewer")
        self.assertTrue(fermato.errore.startswith("interrotto"))

    def test_il_tetto_sui_token_conta_i_subagent_e_ferma_i_lenti(self):
        async def finto_query(prompt, options):
            await asyncio.sleep(5 if "security" in prompt else 0.05)
            # usage (solo ciclo principale) è piccolo; model_usage comprende il subagent
            yield consuntivo(usage={"input_tokens": 10},
                             model_usage={"claude-sonnet": {"inputTokens": 400, "outputTokens": 100,
                                                            "cacheReadInputTokens": 500}})
        with mock.patch.object(suite, "TETTO_TOKEN", 2000):
            esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIn("token", interruzione)
        fermato = next(e for e in esiti if e.nome == "security-reviewer")
        self.assertTrue(fermato.errore.startswith("interrotto"))

    def test_i_tetti_dei_worker_sommati_lasciano_un_margine(self):
        visti = []

        async def finto_query(prompt, options):
            visti.append(options.max_budget_usd)
            yield consuntivo()
        self.lancia(finto_query)
        self.assertEqual(len(visti), len(suite.REVIEWERS))
        self.assertAlmostEqual(sum(visti), suite.TETTO_COSTO * (1 - suite.MARGINE_COSTO))

    def test_un_worker_che_cade_non_ferma_gli_altri(self):
        async def finto_query(prompt, options):
            if "security" in prompt:
                raise RuntimeError("CLI non trovata")
            yield consuntivo()
        esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIsNone(interruzione)
        caduto = [e for e in esiti if e.errore]
        self.assertEqual([e.nome for e in caduto], ["security-reviewer"])
        self.assertIn("CLI non trovata", caduto[0].errore)


class DifettiRiprodotti(ConQueryFinto):
    """Un test per difetto della mappa: fallisce sul codice di partenza, passa dopo."""

    def test_b1_eccezione_fuori_dal_try_rende_il_worker_fallito(self):
        with mock.patch.object(suite, "interpreta", side_effect=ValueError("rotto")):
            esiti, interruzione, _ = self.lancia(risposta())
        self.assertTrue(all(e.errore and "rotto" in e.errore for e in esiti))
        self.assertTrue(all(e.fine for e in esiti))

    def test_b1_anche_il_log_che_cade_rende_il_worker_fallito(self):
        originale = suite.Log.evento

        def evento(log, reviewer, cosa, **dati):
            if cosa == "fine":
                raise OSError("suite-audit.jsonl bloccato da un altro processo")
            return originale(log, reviewer, cosa, **dati)
        with mock.patch.object(suite.Log, "evento", evento):
            esiti, _, _ = self.lancia(risposta())
        self.assertTrue(all(e.errore and "OSError" in e.errore for e in esiti))

    def test_b2_sforamento_di_una_risposta_non_interrompe_una_corsa_finita(self):
        async def finto_query(prompt, options):
            # ogni worker supera la propria quota del 2 per cento, come permette l'SDK
            yield consuntivo(total_cost_usd=options.max_budget_usd * 1.02)
        esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIsNone(interruzione)
        self.assertTrue(all(e.errore is None for e in esiti))

    def test_b2_tetto_superato_a_corsa_finita_non_ferma_nessuno(self):
        esiti, interruzione, _ = self.lancia(risposta(costo=2.0))
        self.assertIsNone(interruzione)
        self.assertIn("costo", suite.oltre_tetto(esiti))
        self.assertTrue(all(e.errore is None for e in esiti))

    def test_b4_un_array_vuoto_nel_testo_non_azzera_i_rilievi(self):
        r = RILIEVO % ("r", "HIGH")

        async def finto_query(prompt, options):
            yield consuntivo(result="Ho controllato [] niente\n[" + r + "]",
                             structured_output={"findings": [json.loads(r)]})
        esiti, _, _ = self.lancia(finto_query)
        self.assertTrue(all(len(e.findings) == 1 for e in esiti))

    def test_b5_righe_impossibili_vengono_scartate(self):
        for riga in (True, -5, 0, "10"):
            self.assertIsNone(suite.normalizza({**rilievo("r", "HIGH"), "line": riga}, "r"), riga)

    def test_b6_le_opzioni_dicono_cio_che_dicono_i_commenti(self):
        visti = []

        async def finto_query(prompt, options):
            visti.append(options)
            yield consuntivo()
        self.lancia(finto_query)
        # Con setting_sources=None la CLI non riceve il flag e carica tutte le fonti:
        # ["project"] serve a isolare la corsa da ~/.claude, non ad accendere .claude/.
        self.assertFalse(any(a.startswith("--setting-sources") for a in flag_cli(ClaudeAgentOptions())))
        comando = flag_cli(visti[0])
        self.assertIn("--setting-sources=project", comando)
        # Ciò che non è approvato viene negato: dontAsk lo rende esplicito.
        self.assertEqual(comando[comando.index("--permission-mode") + 1], "dontAsk")


class Guardrail(unittest.TestCase):
    def decisione(self, strumento, **ingresso):
        uscita = asyncio.run(suite.guardia({"tool_name": strumento, "tool_input": ingresso}, None, {}))
        return uscita.get("hookSpecificOutput", {}).get("permissionDecision")

    def test_la_guardia_nega_scrittura_e_comandi_non_git(self):
        self.assertEqual(self.decisione("Bash", command="git diff; rm -rf src"), "deny")
        self.assertEqual(self.decisione("Bash", command="curl http://x"), "deny")
        self.assertEqual(self.decisione("Write", file_path="src/A.java"), "deny")

    def test_la_guardia_lascia_passare_git_in_lettura(self):
        self.assertIsNone(self.decisione("Bash", command="git log -5"))

    def test_le_opzioni_portano_hook_e_permission_mode(self):
        o = suite.opzioni({})
        self.assertEqual(o.permission_mode, "dontAsk")
        (matcher,) = o.hooks["PreToolUse"]
        self.assertIn("Write", matcher.matcher)
        self.assertIs(matcher.hooks[0], suite.guardia)


class Osservabilita(ConQueryFinto):
    def test_il_correlation_id_arriva_alla_cli(self):
        visti = []

        async def finto_query(prompt, options):
            visti.append(options.env)
            yield consuntivo()
        self.lancia(finto_query)
        self.assertTrue(all(env["SUITE_CORRELATION_ID"] == "test" for env in visti))
        self.assertNotIn("CLAUDE_CODE_ENABLE_TELEMETRY", visti[0])

    def test_otel_accende_la_telemetria_della_cli(self):
        visti = []

        async def finto_query(prompt, options):
            visti.append(options.env)
            yield consuntivo()
        self.lancia(finto_query, otel=True)
        env = visti[0]
        self.assertEqual(env["CLAUDE_CODE_ENABLE_TELEMETRY"], "1")
        self.assertEqual(env["OTEL_TRACES_EXPORTER"], "otlp")
        self.assertIn("suite.correlation_id=test", env["OTEL_RESOURCE_ATTRIBUTES"])
        self.assertNotIn("console", env.values())

    def test_ogni_strumento_usato_e_la_sessione_finiscono_nel_log(self):
        async def finto_query(prompt, options):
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
        e = suite.Esito("r", "d")
        suite.leggi_consuntivo(e, consuntivo(model_usage={
            "opus": {"inputTokens": 10, "outputTokens": 5, "cacheReadInputTokens": 100},
            "sonnet": {"inputTokens": 20, "outputTokens": 7, "cacheCreationInputTokens": 50}}))
        self.assertEqual(e.token, {"input": 30, "output": 12, "cache_letti": 100,
                                   "cache_scritti": 50})


class RigaDiComando(ConQueryFinto):
    """La corsa completa da main(), con il query finto iniettato: nessuna chiamata al modello."""

    def corsa(self, finto_query, *argomenti):
        with mock.patch.object(suite, "query", finto_query), \
                mock.patch.object(sys, "argv", ["code_review_suite.py", "src/", *argomenti]), \
                mock.patch.multiple(suite, TETTO_SECONDI=600, TETTO_COSTO=5.0, TETTO_TOKEN=3_000_000):
            codice = suite.main()
        (report,) = (Path(self.tmp.name) / "reviews" / "suite").glob("*.json")
        return codice, json.loads(report.read_text("utf-8")), report.with_suffix(".md").read_text("utf-8")

    def test_corsa_completa_con_cancello(self):
        async def finto_query(prompt, options):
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
        async def finto_query(prompt, options):
            await asyncio.sleep(5 if "security" in prompt else 0.05)
            yield consuntivo(model_usage={"m": {"inputTokens": 50}})
        codice, dati, _ = self.corsa(finto_query, "--tetto-token", "100")
        self.assertEqual(codice, 3)
        self.assertEqual(dati["tetti"]["token"], 100)

    def test_un_reviewer_che_non_consegna_blocca_il_cancello(self):
        async def finto_query(prompt, options):
            yield consuntivo(structured_output=None if "security" in prompt else {"findings": []})
        codice, dati, _ = self.corsa(finto_query, "--fail-on", "CRITICAL")
        self.assertEqual(codice, 5)

    def test_help(self):
        uscita = subprocess.run([sys.executable, str(Path(suite.__file__)), "--help"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(uscita.returncode, 0)
        self.assertIn("--tetto-token", uscita.stdout)
        self.assertIn("--otel", uscita.stdout)


if __name__ == "__main__":
    unittest.main()
