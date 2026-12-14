"""
Testes automáticos do AEGIS — rodam sem microfone, sem GPU e SEM gastar API
(o Claude é simulado). Rode na raiz do projeto:

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import os as _os, tempfile as _tempfile
_os.environ.setdefault("AEGIS_CONFIG_DIR", _tempfile.mkdtemp(prefix="aegis-teste-"))  # nunca toca a config real
# nem a memória real: sem isto os testes do agente somavam gastos falsos em ~/.aegis/memoria.db
_os.environ.setdefault("AEGIS_MEMORIA_DB", _os.path.join(_tempfile.mkdtemp(prefix="aegis-memoria-"), "m.db"))

import os
import sys
import io
import contextlib
import unittest
from types import SimpleNamespace as NS
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

import aegis_claude
import aegis_agente
import aegis_nlu
import aegis_audio
import aegis_acoes


def texto(t):
    return NS(type="text", text=t)


def uso(id_, nome, entrada):
    return NS(type="tool_use", id=id_, name=nome, input=entrada)


def resposta(stop, *blocos):
    return NS(stop_reason=stop, content=list(blocos))


class Silencio(unittest.TestCase):
    def quieto(self, fn, *a, **kw):
        with contextlib.redirect_stdout(io.StringIO()):
            return fn(*a, **kw)


# ---------------------------------------------------------------- regras locais
class TestRegrasLocais(Silencio):
    def test_nlu_autoteste(self):
        self.assertTrue(self.quieto(aegis_nlu.autoteste))

    def test_audio_autoteste(self):
        self.assertTrue(self.quieto(aegis_audio.autoteste) in (True, None))


# ---------------------------------------------------------------- segurança das ferramentas
class TestSeguranca(unittest.TestCase):
    def test_nao_preenche_senha_nem_cartao(self):
        for rotulo in ("Senha", "Número do cartão", "CPF", "CVV"):
            self.assertIn("sensível", aegis_agente.preencher_campo(rotulo, "123"))

    def test_nao_clica_em_comprar(self):
        self.assertIn("sensível", aegis_agente.clicar_texto("Comprar agora"))

    def test_sites_bloqueados(self):
        self.assertIn("Bloqueado", aegis_agente.abrir_site("https://www.instagram.com"))

    def test_so_abre_programas_da_lista(self):
        self.assertIn("permissão", aegis_acoes.abrir_programa("cmd"))
        self.assertIn("permissão", aegis_acoes.fechar_programa("explorer"))


# ---------------------------------------------------------------- schema do Claude
class TestSchemaClaude(unittest.TestCase):
    def test_todas_as_ferramentas_convertidas(self):
        nomes = {t["name"] for t in aegis_agente.SCHEMA_CLAUDE}
        self.assertEqual(nomes, set(aegis_agente.FERRAMENTAS))

    def test_schema_strict_valido(self):
        for t in aegis_agente.SCHEMA_CLAUDE:
            s = t["input_schema"]
            self.assertTrue(t["strict"])
            self.assertFalse(s["additionalProperties"])
            self.assertEqual(set(s["required"]), set(s["properties"]), t["name"])


# ---------------------------------------------------------------- configuração do motor
class TestMotor(unittest.TestCase):
    def test_testes_nao_gravam_na_memoria_real(self):
        from agente import memoria
        real = os.path.join(os.path.expanduser("~"), ".aegis", "memoria.db")
        self.assertNotEqual(os.path.normcase(os.path.abspath(memoria.caminho())), os.path.normcase(real))

    def test_modo_ollama_nunca_usa_nuvem(self):
        with mock.patch.object(aegis_claude, "MOTOR", "ollama"):
            self.assertFalse(aegis_claude.disponivel())

    def test_sem_sdk_cai_para_ollama(self):
        with mock.patch.object(aegis_claude, "sdk_instalado", return_value=False):
            self.assertFalse(aegis_claude.disponivel())

    def test_chave_exclusiva_do_aegis(self):
        with mock.patch.dict(os.environ, {"AEGIS_ANTHROPIC_API_KEY": "sk-teste"}, clear=False),              mock.patch.object(aegis_claude, "MOTOR", "auto"),              mock.patch.object(aegis_claude, "_cliente", None):
            self.assertTrue(aegis_claude.disponivel())
            with mock.patch("anthropic.Anthropic") as classe:
                aegis_claude.cliente()
            self.assertEqual(classe.call_args.kwargs["api_key"], "sk-teste")

    def test_parametros_da_chamada(self):
        falso = mock.MagicMock()
        with mock.patch.object(aegis_claude, "cliente", return_value=falso), \
             mock.patch.object(aegis_claude, "MODELO", "claude-opus-5-5"):
            aegis_claude.criar_mensagem(messages=[{"role": "user", "content": "oi"}])
        kw = falso.beta.messages.create.call_args.kwargs
        self.assertEqual(kw["model"], "claude-opus-5-5")
        self.assertEqual(kw["fallbacks"], "default")
        self.assertIn("server-side-fallback-2026-07-01", kw["betas"])
        self.assertEqual(kw["output_config"], {"effort": aegis_claude._esforco()})
        self.assertNotIn("thinking", kw)  # Opus 5.5: thinking sempre ligado, controlado pelo esforço
        self.assertNotIn("tool_choice", kw)  # forçar ferramenta dá 400 no Opus 5.5

    def test_modelo_sem_fallback_usa_endpoint_normal(self):
        falso = mock.MagicMock()
        with mock.patch.object(aegis_claude, "cliente", return_value=falso), \
             mock.patch.object(aegis_claude, "MODELO", "claude-haiku-5-5"):
            aegis_claude.criar_mensagem(messages=[])
        falso.messages.create.assert_called_once()
        falso.beta.messages.create.assert_not_called()


# ---------------------------------------------------------------- laço do agente Claude
class TestAgenteClaude(unittest.TestCase):
    def setUp(self):
        aegis_agente.HISTORICO.clear()
        self.logs = []

    def rodar(self, respostas, ferramentas=None):
        chamadas = []

        def falso(**kw):
            chamadas.append([dict(m) for m in kw["messages"]])
            return respostas.pop(0)

        with mock.patch.object(aegis_claude, "criar_mensagem", side_effect=falso), \
             mock.patch.dict(aegis_agente.FERRAMENTAS, ferramentas or {}):
            fala = aegis_agente.agente_claude("teste", self.logs.append)
        return fala, chamadas

    def test_executa_ferramenta_e_devolve_resultado(self):
        executado = []
        fala, chamadas = self.rodar(
            [resposta("tool_use", texto("Vou verificar."), uso("t1", "status_gpu", {})),
             resposta("end_turn", texto("A GPU está a 50 graus, senhor."))],
            {"status_gpu": lambda: executado.append(1) or "GPU 50 graus"})
        self.assertEqual(fala, "A GPU está a 50 graus, senhor.")
        self.assertEqual(executado, [1])
        ultimo = chamadas[1][-1]
        self.assertEqual(ultimo["role"], "user")
        self.assertEqual(ultimo["content"][0]["tool_use_id"], "t1")
        self.assertEqual(ultimo["content"][0]["content"], "GPU 50 graus")
        self.assertEqual(len(aegis_agente.HISTORICO), 2)

    def test_varias_ferramentas_voltam_numa_so_mensagem(self):
        _, chamadas = self.rodar(
            [resposta("tool_use", uso("a", "status_pc", {}), uso("b", "status_gpu", {})),
             resposta("end_turn", texto("Pronto."))],
            {"status_pc": lambda: "cpu", "status_gpu": lambda: "gpu"})
        ids = [r["tool_use_id"] for r in chamadas[1][-1]["content"]]
        self.assertEqual(ids, ["a", "b"])

    def test_erro_na_ferramenta_vira_is_error(self):
        def quebra():
            raise RuntimeError("sem nvidia-smi")
        _, chamadas = self.rodar(
            [resposta("tool_use", uso("x", "status_gpu", {})),
             resposta("end_turn", texto("Não consegui ler a GPU."))],
            {"status_gpu": quebra})
        self.assertTrue(chamadas[1][-1]["content"][0]["is_error"])

    def test_historico_guarda_registro_das_ferramentas(self):
        self.rodar([resposta("tool_use", uso("t1", "status_gpu", {})),
                    resposta("end_turn", texto("43 graus, senhor."))],
                   {"status_gpu": lambda: "GPU 43 graus"})
        memoria = aegis_agente.HISTORICO[-1]["content"]
        self.assertIn("status_gpu", memoria)
        self.assertIn("GPU 43 graus", memoria)
        self.assertTrue(memoria.endswith("43 graus, senhor."))

    def test_registro_copiado_nao_e_falado(self):
        fala, _ = self.rodar([resposta("end_turn", texto("[registro automático: x() -> y]\nTudo certo."))])
        self.assertEqual(fala, "Tudo certo.")

    def test_recusa(self):
        fala, _ = self.rodar([resposta("refusal")])
        self.assertIn("Não posso", fala)

    def test_limite_de_passos(self):
        infinito = [resposta("tool_use", uso(str(i), "status_pc", {})) for i in range(20)]
        fala, chamadas = self.rodar(infinito, {"status_pc": lambda: "ok"})
        self.assertEqual(len(chamadas), aegis_agente.MAX_PASSOS_CLAUDE)
        self.assertIn("limite", fala)


# ---------------------------------------------------------------- roteamento ponta a ponta
class TestRoteamento(unittest.TestCase):
    def test_sem_creditos_pausa_o_claude(self):
        erro = RuntimeError("400 Your credit balance is too low to access the Anthropic API.")
        with mock.patch.object(aegis_claude, "_pausado", ""),              mock.patch.object(aegis_claude, "_tem_credencial", return_value=True),              mock.patch.object(aegis_agente, "agente_claude", side_effect=erro) as claude,              mock.patch.object(aegis_agente, "agente_ollama", return_value="local"):
            logs = []
            self.assertEqual(aegis_agente.agente_web("oi", logs.append), "local")
            self.assertEqual(aegis_agente.agente_web("oi de novo", logs.append), "local")
            self.assertEqual(claude.call_count, 1)  # não insiste a cada pedido
            self.assertIn("créditos", aegis_claude.status())

    def test_erro_de_rede_nao_pausa(self):
        with mock.patch.object(aegis_claude, "_pausado", ""):
            self.assertEqual(aegis_claude.registrar_falha(ConnectionError("timeout")), "")
            self.assertEqual(aegis_claude._pausado, "")

    def test_claude_falha_cai_para_ollama(self):
        with mock.patch.object(aegis_claude, "disponivel", return_value=True), \
             mock.patch.object(aegis_agente, "agente_claude", side_effect=ConnectionError("offline")), \
             mock.patch.object(aegis_agente, "agente_ollama", return_value="resposta local"):
            logs = []
            self.assertEqual(aegis_agente.agente_web("oi", logs.append), "resposta local")
            self.assertTrue(any("Claude indisponível" in l for l in logs))

    def test_pedido_aberto_vai_direto_ao_agente(self):
        agente = mock.MagicMock(return_value="Paris, senhor.")
        with mock.patch.object(aegis_claude, "disponivel", return_value=True), \
             mock.patch.object(aegis_nlu, "classificar_llm") as classificador:
            fala = aegis_nlu.processar("qual a capital da frança", lambda *_: None,
                                       aegis_acoes.executar_comando_local, agente_web=agente)
        self.assertEqual(fala, "Paris, senhor.")
        classificador.assert_not_called()

    def test_comando_simples_nao_chama_ia(self):
        agente = mock.MagicMock()
        with mock.patch.object(aegis_claude, "disponivel", return_value=True), \
             mock.patch.object(aegis_acoes, "responder_status_pc", return_value="CPU 10%"):
            fala = aegis_nlu.processar("status do pc", lambda *_: None,
                                       aegis_acoes.executar_comando_local, agente_web=agente)
        self.assertIn("CPU 10%", fala)
        agente.assert_not_called()

    def test_sem_claude_usa_classificador_local(self):
        with mock.patch.object(aegis_claude, "disponivel", return_value=False), \
             mock.patch.object(aegis_nlu, "classificar_llm",
                               return_value=aegis_nlu.Intent("conversa", termo="Olá, senhor.")):
            fala = aegis_nlu.processar("me conta uma piada", lambda *_: None,
                                       aegis_acoes.executar_comando_local, agente_web=mock.MagicMock())
        self.assertEqual(fala, "Olá, senhor.")


if __name__ == "__main__":
    unittest.main()
