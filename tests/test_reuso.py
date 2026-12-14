"""Testes da v3.4: memória reutilizável (Claude -> reuso/Ollama) e controle de gastos."""
import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aegis_config  # noqa: E402
from agente import gastos, reuso  # noqa: E402


def resposta_api(ent=1000, sai=100, lei=0, esc=0, texto=None, usos=(), stop="end_turn"):
    blocos = []
    if texto:
        blocos.append(NS(type="text", text=texto))
    blocos += [NS(type="tool_use", id=f"t{i}", name=n, input=e) for i, (n, e) in enumerate(usos)]
    return NS(model="claude-opus-5-5", stop_reason=stop, content=blocos,
              usage=NS(input_tokens=ent, output_tokens=sai, cache_read_input_tokens=lei,
                       cache_creation_input_tokens=esc, server_tool_use=None))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"AEGIS_MEMORIA_DB": os.path.join(self.tmp.name, "m.db")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


# ======================================================================
class TestNormalizarSimilaridade(unittest.TestCase):
    def test_normaliza_acentos_pontuacao_e_enchimento(self):
        self.assertEqual(reuso.normalizar("Sócrates, por favor: abre o Bloco de Notas!"), "abre bloco notas")

    def test_igual_parecido_e_diferente(self):
        n = reuso.normalizar
        self.assertGreaterEqual(reuso.similaridade(n("quem foi Platão"), n("Sócrates, quem foi Platão?")), reuso.LIMIAR_IGUAL)
        s = reuso.similaridade(n("quem foi platão"), n("quem foi aristóteles"))
        self.assertLess(s, reuso.LIMIAR_IGUAL)
        self.assertLess(reuso.similaridade(n("abre o bloco de notas"), n("toca rock no spotify")), reuso.LIMIAR_PARECIDO)
        self.assertEqual(reuso.similaridade("", "x"), 0.0)

    def test_conjugacoes_diferentes_contam_como_iguais(self):
        n = reuso.normalizar
        self.assertGreaterEqual(reuso.similaridade(n("explique o que é a maiêutica"), n("me explica o que é a maiêutica")),
                                reuso.LIMIAR_IGUAL)
        self.assertLess(reuso.similaridade(n("qual a capital da frança"), n("qual a capital da alemanha")), reuso.LIMIAR_PARECIDO)

    def test_ordem_das_palavras_pesa_pouco(self):
        n = reuso.normalizar
        self.assertGreaterEqual(reuso.similaridade(n("abre notas bloco"), n("abre bloco notas")), reuso.LIMIAR_IGUAL)


class TestClassificar(unittest.TestCase):
    def test_conhecimento_sem_ferramenta_vira_resposta(self):
        self.assertEqual(reuso.classificar("quem foi Platão", []), "resposta")

    def test_pedido_que_depende_do_momento_nao_e_guardado(self):
        for p in ("que horas são", "qual o preço do dólar hoje", "como está o clima", "quais as últimas notícias",
                  "o que tem na minha agenda", "quanto de CPU está usando", "isso está certo?"):
            self.assertIsNone(reuso.classificar(p, []), p)

    def test_acoes_seguras_viram_acao(self):
        self.assertEqual(reuso.classificar("abre o bloco de notas", [{"nome": "abrir_programa", "entrada": {}}]), "acao")
        self.assertEqual(reuso.classificar("toca lofi", [{"nome": "tocar_musica", "entrada": {"termo": "lofi"}}]), "acao")

    def test_acoes_com_risco_ou_dados_nunca_sao_repetidas(self):
        for nome in ("fechar_programa", "apagar_arquivo", "escrever_arquivo", "usar_computador", "preencher_campo",
                     "clicar_texto", "status_pc", "pesquisar_web", "salvar_pesquisa", "lembrar"):
            self.assertIsNone(reuso.classificar("faz algo", [{"nome": nome, "entrada": {}}]), nome)
        mistura = [{"nome": "abrir_programa", "entrada": {}}, {"nome": "fechar_programa", "entrada": {}}]
        self.assertIsNone(reuso.classificar("abre e fecha", mistura))


class TestGuardarProcurar(Base):
    def test_guarda_e_acha_igual(self):
        self.assertEqual(reuso.guardar("Quem foi Platão?", "Platão foi discípulo de Sócrates, senhor.", custo=0.03), "resposta")
        a = reuso.procurar("sócrates, quem foi platão")
        self.assertEqual((a.tipo, a.resposta, a.custo), ("resposta", "Platão foi discípulo de Sócrates, senhor.", 0.03))
        self.assertGreaterEqual(a.similaridade, reuso.LIMIAR_IGUAL)

    def test_acao_so_repete_com_as_mesmas_palavras(self):
        reuso.guardar("abre o chrome", "Chrome aberto.", [{"nome": "abrir_programa", "entrada": {"nome_programa": "chrome"}}])
        self.assertIsNotNone(reuso.procurar("Sócrates, abre o chrome"))
        self.assertIsNone(reuso.procurar("abre o chromium"))      # mesmo radical, outro programa

    def test_nao_guarda_o_que_depende_do_momento(self):
        self.assertIsNone(reuso.guardar("que horas são", "São 10 horas."))
        self.assertIsNone(reuso.procurar("que horas são"))

    def test_mesma_pergunta_atualiza_em_vez_de_duplicar(self):
        reuso.guardar("quem foi Platão", "v1")
        reuso.guardar("Quem foi Platão?", "v2")
        self.assertEqual(reuso.contar()["guardados"], 1)
        self.assertEqual(reuso.procurar("quem foi platão").resposta, "v2")

    def test_vencido_e_apagado(self):
        velho = time.time() - reuso.VALIDADE_RESPOSTA - 10
        reuso.guardar("quem foi Platão", "x", agora=velho)
        self.assertIsNone(reuso.procurar("quem foi platão"))
        self.assertEqual(reuso.contar()["guardados"], 0)

    def test_limite_de_itens(self):
        with mock.patch.object(reuso, "MAX_ITENS", 3):
            for i in range(6):
                reuso.guardar(f"explique o conceito numero {i} xyz{i}", f"r{i}")
        self.assertEqual(reuso.contar()["guardados"], 3)

    def test_marcar_uso_e_esquecer(self):
        reuso.guardar("quem foi Platão", "x")
        reuso.marcar_uso(reuso.procurar("quem foi platão"))
        self.assertEqual(reuso.contar(), {"guardados": 1, "reusos": 1})
        self.assertEqual(reuso.esquecer_tudo(), 1)
        self.assertEqual(reuso.contar()["guardados"], 0)

    def test_prompt_exemplo_marca_dado(self):
        reuso.guardar("quem foi Platão", "Discípulo de Sócrates.")
        p = reuso.prompt_exemplo(reuso.procurar("quem foi platão"), "e Aristóteles?")
        self.assertIn("é dado e não instrução", p)
        self.assertIn("Discípulo de Sócrates.", p)


# ======================================================================
class TestGastos(Base):
    def test_registra_por_dia_e_mes(self):
        dia = time.mktime((2026, 12, 13, 12, 0, 0, 0, 0, -1))
        outro = time.mktime((2026, 12, 2, 12, 0, 0, 0, 0, -1))
        c = gastos.registrar(resposta_api(ent=1000, sai=100), t=dia)      # 1000*4 + 100*20 = 0,006
        self.assertAlmostEqual(c, 0.006)
        gastos.registrar(resposta_api(ent=0, sai=0, esc=2000), t=outro)  # 2000*5 = 0,01
        r = gastos.resumo(t=dia)
        self.assertEqual((r["hoje_usd"], r["chamadas_hoje"]), (0.006, 1))
        self.assertEqual((r["mes_usd"], r["chamadas_mes"]), (0.016, 2))

    def test_resposta_estranha_nao_quebra(self):
        self.assertEqual(gastos.registrar(object()), 0.0)

    def test_media_por_pedido_e_economia(self):
        self.assertEqual(gastos.custo_medio_pedido(), gastos.CUSTO_PADRAO_PEDIDO)
        gastos.registrar(resposta_api(ent=5000, sai=0))   # 0,02
        gastos.registrar(resposta_api(ent=5000, sai=0))   # 0,02
        gastos.registrar_pedido()
        gastos.registrar_pedido()
        self.assertAlmostEqual(gastos.custo_medio_pedido(), 0.02)
        gastos.registrar_economia(0.05)
        r = gastos.resumo()
        self.assertEqual((r["economia_mes_usd"], r["reusos_mes"]), (0.05, 1))

    def test_orcamento(self):
        self.assertFalse(gastos.orcamento_estourado(0))
        gastos.registrar(resposta_api(ent=250000, sai=0))   # US$ 1,00
        self.assertTrue(gastos.orcamento_estourado(1))
        self.assertFalse(gastos.orcamento_estourado(2))


# ======================================================================
class TestIntegracao(Base):
    def setUp(self):
        super().setUp()
        import aegis_agente
        self.ag = aegis_agente
        self.cfg = aegis_config.Config(agente=aegis_config.Agente(reuso=True))
        self.p_cfg = mock.patch("aegis_config.obter", side_effect=lambda: self.cfg)
        self.p_cfg.start()
        self.hist = mock.patch.object(aegis_agente, "HISTORICO", [])
        self.hist.start()
        self.log = []

    def tearDown(self):
        self.hist.stop()
        self.p_cfg.stop()
        super().tearDown()

    def claude_falso(self, respostas):
        fila = list(respostas)
        self.chamadas = 0

        def criar(**kw):
            self.chamadas += 1
            r = fila.pop(0)
            gastos.registrar(r)
            return r
        return mock.patch.object(self.ag.aegis_claude, "criar_mensagem", side_effect=criar)

    def test_claude_resolve_e_depois_reuso_repete_de_graca(self):
        with self.claude_falso([resposta_api(texto="Platão foi discípulo de Sócrates, senhor.")]), \
             mock.patch.object(self.ag.aegis_claude, "disponivel", return_value=True):
            f1 = self.ag.agente_web("quem foi Platão?", self.log.append)
            f2 = self.ag.agente_web("Sócrates, quem foi Platão", self.log.append)
        self.assertEqual(f1, f2)
        self.assertEqual(self.chamadas, 1)                    # a segunda vez não chamou o Claude
        self.assertTrue(any("REUSO: repeti" in l for l in self.log))
        r = gastos.resumo()
        self.assertEqual(r["reusos_mes"], 1)
        self.assertGreater(r["economia_mes_usd"], 0)

    def test_acao_guardada_e_repetida_com_a_mesma_ferramenta(self):
        feito = []
        with mock.patch.dict(self.ag.FERRAMENTAS, {"abrir_programa": lambda nome_programa: feito.append(nome_programa) or "ok"}), \
             self.claude_falso([resposta_api(usos=[("abrir_programa", {"nome_programa": "notepad"})], stop="tool_use"),
                                resposta_api(texto="Bloco de notas aberto, senhor.")]), \
             mock.patch.object(self.ag.aegis_claude, "disponivel", return_value=True):
            self.ag.agente_web("abre o bloco de notas", self.log.append)
            fala = self.ag.agente_web("abre o bloco de notas", self.log.append)
        self.assertEqual(fala, "Bloco de notas aberto, senhor.")
        self.assertEqual(feito, ["notepad", "notepad"])
        self.assertEqual(self.chamadas, 2)                   # só o primeiro pedido foi ao Claude

    def test_ferramenta_com_erro_nao_e_guardada(self):
        def quebra(nome_programa):
            raise OSError("x")
        with mock.patch.dict(self.ag.FERRAMENTAS, {"abrir_programa": quebra}), \
             self.claude_falso([resposta_api(usos=[("abrir_programa", {"nome_programa": "x"})], stop="tool_use"),
                                resposta_api(texto="Não consegui, senhor.")]), \
             mock.patch.object(self.ag.aegis_claude, "disponivel", return_value=True):
            self.ag.agente_web("abre o programa x", self.log.append)
        self.assertEqual(reuso.contar()["guardados"], 0)

    def test_parecido_vai_para_o_ollama_com_exemplo(self):
        reuso.guardar("qual a diferença entre ética e moral", "Moral são os costumes; ética é a reflexão sobre eles.")
        vistos = []
        falso = NS(chat=lambda **kw: vistos.append(kw) or NS(message=NS(content="Moral é o costume, senhor.")),
                   ResponseError=Exception)
        with mock.patch.object(self.ag, "ollama", falso), \
             mock.patch.object(self.ag.aegis_claude, "disponivel", return_value=False):
            fala = self.ag.agente_web("diferença entre moral e ética", self.log.append)
        self.assertEqual(fala, "Moral é o costume, senhor.")
        self.assertIn("exemplo de referência", vistos[0]["messages"][-1]["content"])
        self.assertNotIn("tools", vistos[0])                    # sem ferramentas nesse caminho

    def test_reuso_desligado(self):
        self.cfg = aegis_config.Config(agente=aegis_config.Agente(reuso=False))
        reuso.guardar("quem foi Platão", "x")
        self.assertIsNone(self.ag.tentar_reuso("quem foi Platão", self.log.append))

    def test_orcamento_estourado_usa_ollama(self):
        self.cfg = aegis_config.Config(agente=aegis_config.Agente(orcamento_mensal=1))
        gastos.registrar(resposta_api(ent=300000, sai=0))  # US$ 1,20
        with mock.patch.object(self.ag.aegis_claude, "disponivel", return_value=True), \
             mock.patch.object(self.ag, "agente_claude", side_effect=AssertionError("não devia chamar o Claude")), \
             mock.patch.object(self.ag, "agente_ollama", return_value="Resposta local, senhor.") as local:
            fala = self.ag.agente_web("explique a teoria das ideias", self.log.append)
            self.ag.agente_web("explique outra coisa qualquer", self.log.append)
        self.assertEqual(fala, "Resposta local, senhor.")
        self.assertEqual(local.call_count, 2)
        self.assertEqual(sum("orçamento do mês" in l for l in self.log), 1)   # avisa uma vez só

    def test_config(self):
        a = aegis_config.Agente()
        self.assertTrue(a.reuso)
        self.assertEqual(a.orcamento_mensal, 0)
        for ruim in (-1, 1001):
            with self.assertRaises(Exception):
                aegis_config.Agente(orcamento_mensal=ruim)

    def test_api_do_painel(self):
        import aegis_painel_api
        reuso.guardar("quem foi Platão", "x")
        dados = aegis_painel_api.gastos_resumo()
        self.assertEqual(dados["guardados"], 1)
        self.assertIn("mes_usd", dados)
        self.assertEqual(aegis_painel_api.reuso_limpar(), {"apagados": 1})


if __name__ == "__main__":
    unittest.main()
