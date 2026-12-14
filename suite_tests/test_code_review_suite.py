"""Test della Code Review Suite che non chiamano il modello: query() è sostituita
da un generatore che restituisce messaggi registrati.

    .venv/Scripts/python -m unittest discover -s suite_tests -v
"""

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import code_review_suite as suite  # noqa: E402
from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock  # noqa: E402

RILIEVO = ('{"reviewer": "%s", "severity": "%s", "file": "src/A.java", "line": 10, '
           '"check": "x", "finding": "Il saldo viene letto senza lock pessimistico", '
           '"proposed_fix": "p", "applied": false}')


def risposta(testo: str, costo: float = 0.01, attesa: float = 0.0):
    """Un finto query(): aspetta, poi restituisce un testo e il consuntivo."""
    async def finto_query(prompt, options):
        await asyncio.sleep(attesa)
        yield AssistantMessage(content=[TextBlock(text=testo)], model="finto")
        yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False,
                            num_turns=3, session_id="s", total_cost_usd=costo,
                            usage={"input_tokens": 100, "output_tokens": 20})
    return finto_query


class LetturaDelJson(unittest.TestCase):
    def test_blocco_json_dopo_una_frase_di_cortesia(self):
        testo = "Ecco i rilievi:\n```json\n[" + RILIEVO % ("r", "HIGH") + "]\n```"
        self.assertEqual(len(suite.primo_array_json(testo)), 1)

    def test_array_senza_blocco_markdown(self):
        testo = "riepilogo · 1 rilievo\n[" + RILIEVO % ("r", "LOW") + "]"
        self.assertEqual(suite.primo_array_json(testo)[0]["severity"], "LOW")

    def test_uscita_non_interpretabile_fa_fallire_il_worker(self):
        e = suite.Esito("r", "d")
        suite.interpreta(e, "Non ho trovato niente di rilevante.")
        self.assertIn("non interpretabile", e.errore)

    def test_rilievo_senza_riga_viene_scartato_e_contato(self):
        e = suite.Esito("r", "d")
        suite.interpreta(e, '[{"severity": "HIGH", "file": "a.java"}]')
        self.assertEqual((e.findings, e.scartati, e.errore), ([], 1, None))


class Consolidamento(unittest.TestCase):
    def test_stesso_difetto_da_due_reviewer_compare_una_volta(self):
        a, b = suite.Esito("a", ""), suite.Esito("b", "")
        suite.interpreta(a, "[" + RILIEVO % ("a", "HIGH") + "]")
        suite.interpreta(b, "[" + RILIEVO % ("b", "HIGH") + "]")
        unici = suite.consolida([a, b])
        self.assertEqual(len(unici), 1)
        self.assertEqual(unici[0]["reviewers"], ["a", "b"])
        self.assertFalse(unici[0]["discordanti"])

    def test_gravita_discordanti_conservate_e_vale_la_piu_alta(self):
        a, b = suite.Esito("a", ""), suite.Esito("b", "")
        suite.interpreta(a, "[" + RILIEVO % ("a", "MEDIUM") + "]")
        suite.interpreta(b, "[" + RILIEVO % ("b", "CRITICAL") + "]")
        u = suite.consolida([a, b])[0]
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
        ea, eb = suite.Esito("a", ""), suite.Esito("b", "")
        ea.findings, eb.findings = [a], [b]
        unici = suite.consolida([ea, eb])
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
        ea, eb = suite.Esito("a", ""), suite.Esito("b", "")
        ea.findings, eb.findings = [a], [b]
        unici = suite.consolida([ea, eb])
        self.assertEqual(len(unici), 1)
        self.assertTrue(unici[0]["discordanti"])
        self.assertEqual(unici[0]["severity"], "HIGH")


class ConQueryFinto(unittest.TestCase):
    """Log in una cartella temporanea e query() sostituita da un generatore finto."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.radice = mock.patch.object(suite, "RADICE", Path(self.tmp.name))
        self.radice.start()

    def tearDown(self):
        self.radice.stop()
        self.tmp.cleanup()

    def lancia(self, finto_query):
        with mock.patch.object(suite, "query", finto_query):
            return asyncio.run(suite.suite("bersaglio", suite.Log("test")))


class Tetti(ConQueryFinto):

    def test_i_worker_partono_insieme(self):
        esiti, interruzione, secondi = self.lancia(risposta("[]", attesa=0.5))
        self.assertIsNone(interruzione)
        self.assertLess(secondi, 1.5, "in sequenza sarebbero almeno 2 secondi")
        self.assertTrue(all(e.errore is None for e in esiti))

    def test_il_tetto_di_tempo_ferma_i_worker(self):
        with mock.patch.object(suite, "TETTO_SECONDI", 0.3):
            esiti, interruzione, secondi = self.lancia(risposta("[]", attesa=5))
        self.assertIn("durata", interruzione)
        self.assertLess(secondi, 2)
        self.assertTrue(all(e.errore.startswith("interrotto") for e in esiti))

    def test_il_tetto_di_costo_ferma_quelli_ancora_in_corso(self):
        async def finto_query(prompt, options):
            lento = "security" in prompt
            await asyncio.sleep(5 if lento else 0.05)
            yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1,
                                is_error=False, num_turns=1, session_id="s",
                                total_cost_usd=2.0, result="[]")
        esiti, interruzione, secondi = self.lancia(finto_query)
        self.assertIn("costo", interruzione)
        self.assertLess(secondi, 2)
        fermato = next(e for e in esiti if e.nome == "security-reviewer")
        self.assertTrue(fermato.errore.startswith("interrotto"))

    def test_i_tetti_dei_worker_sommati_non_superano_quello_della_suite(self):
        visti = []

        async def finto_query(prompt, options):
            visti.append(options.max_budget_usd)
            yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1,
                                is_error=False, num_turns=1, session_id="s",
                                total_cost_usd=0.01, result="[]")
        self.lancia(finto_query)
        self.assertEqual(len(visti), len(suite.REVIEWERS))
        self.assertLessEqual(sum(visti), suite.TETTO_COSTO)

    def test_un_worker_che_cade_non_ferma_gli_altri(self):
        async def finto_query(prompt, options):
            if "security" in prompt:
                raise RuntimeError("CLI non trovata")
            yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1,
                                is_error=False, num_turns=1, session_id="s",
                                total_cost_usd=0.01, result="[]")
        esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIsNone(interruzione)
        caduto = [e for e in esiti if e.errore]
        self.assertEqual([e.nome for e in caduto], ["security-reviewer"])
        self.assertIn("CLI non trovata", caduto[0].errore)


def consuntivo(**campi):
    """Un ResultMessage di successo; i campi passati sostituiscono quelli predefiniti."""
    base = dict(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False,
                num_turns=1, session_id="s", total_cost_usd=0.01, result="",
                structured_output={"findings": []})
    return ResultMessage(**{**base, **campi})


class DifettiRiprodotti(ConQueryFinto):
    """Un test per difetto della mappa: fallisce sul codice di partenza, passa dopo."""

    def test_b1_eccezione_fuori_dal_try_rende_il_worker_fallito(self):
        async def finto_query(prompt, options):
            yield consuntivo()
        with mock.patch.object(suite, "interpreta", side_effect=ValueError("rotto")):
            esiti, interruzione, _ = self.lancia(finto_query)
        self.assertTrue(all(e.errore and "rotto" in e.errore for e in esiti))
        self.assertTrue(all(e.fine for e in esiti))

    def test_b2_sforamento_di_una_risposta_non_interrompe_una_corsa_finita(self):
        async def finto_query(prompt, options):
            # ogni worker supera la propria quota del 2 per cento, come permette l'SDK
            yield consuntivo(total_cost_usd=options.max_budget_usd * 1.02)
        esiti, interruzione, _ = self.lancia(finto_query)
        self.assertIsNone(interruzione)
        self.assertTrue(all(e.errore is None for e in esiti))

    def test_b4_un_array_vuoto_nel_testo_non_azzera_i_rilievi(self):
        rilievo = RILIEVO % ("r", "HIGH")
        async def finto_query(prompt, options):
            yield consuntivo(result="Ho controllato [] niente\n[" + rilievo + "]",
                             structured_output={"findings": [__import__("json").loads(rilievo)]})
        esiti, _, _ = self.lancia(finto_query)
        self.assertTrue(all(len(e.findings) == 1 for e in esiti))

    def test_b6_le_opzioni_dicono_cio_che_dicono_i_commenti(self):
        from claude_agent_sdk import ClaudeAgentOptions
        from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
        visti = []

        async def finto_query(prompt, options):
            visti.append(options)
            yield consuntivo()
        self.lancia(finto_query)

        def flag(opzioni):
            opzioni.cli_path = "claude"
            return SubprocessCLITransport(prompt="x", options=opzioni)._build_command()
        # Con setting_sources=None la CLI non riceve il flag e carica tutte le fonti:
        # ["project"] serve a isolare la corsa da ~/.claude, non ad accendere .claude/.
        self.assertFalse(any(a.startswith("--setting-sources") for a in flag(ClaudeAgentOptions())))
        comando = flag(visti[0])
        self.assertIn("--setting-sources=project", comando)
        # Ciò che non è approvato viene negato: dontAsk lo rende esplicito.
        self.assertEqual(comando[comando.index("--permission-mode") + 1], "dontAsk")


if __name__ == "__main__":
    unittest.main()
