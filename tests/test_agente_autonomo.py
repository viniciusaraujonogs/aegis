"""Testes da v3.4 (etapas 1 e 2): memória, plano, verificação, relatório e orquestrador.

O Claude é simulado: nenhum teste chama a API nem gasta créditos.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agente import memoria, orquestrador, plano, relatorio, verificar  # noqa: E402
from agente.rastro import Rastro  # noqa: E402


def texto(t):
    return SimpleNamespace(type="text", text=t)


def uso(nome, entrada, i="t1"):
    return SimpleNamespace(type="tool_use", name=nome, input=entrada, id=i)


def resposta(blocos, stop="end_turn", modelo="claude-opus-5-5", ent=100, sai=50):
    return SimpleNamespace(content=blocos, stop_reason=stop, model=modelo,
                           usage=SimpleNamespace(input_tokens=ent, output_tokens=sai,
                                                 cache_read_input_tokens=0, cache_creation_input_tokens=0))


TOOLS = [
    {"name": "tocar_musica", "description": "Toca música no Spotify."},
    {"name": "status_pc", "description": "CPU e RAM."},
    {"name": "usar_computador", "description": "Usa mouse e teclado."},
]

PLANO_OK = {"goal": "Tocar lo-fi e conferir o PC", "steps": [
    {"acao": "tocar lo-fi", "ferramenta": "tocar_musica"},
    {"acao": "ver uso do PC", "ferramenta": "status_pc"}],
    "requires_confirmation": False,
    "acceptance_criteria": ["a música está tocando", "o uso do PC foi informado"]}


def veredito_json(atendidos, correcao=""):
    return {"criterios": [{"criterio": c, "atendido": a, "evidencia": "registro"}
                          for c, a in zip(PLANO_OK["acceptance_criteria"], atendidos)],
            "correcao": correcao}


class FalsoClaude:
    """criar_mensagem simulado: responde plano, ato e veredito conforme o pedido."""

    def __init__(self, plano_dados, atos, vereditos):
        self.plano = plano_dados
        self.atos = list(atos)
        self.vereditos = list(vereditos)
        self.chamadas = []

    def __call__(self, **kw):
        self.chamadas.append(kw)
        fmt = (kw.get("output_config") or {}).get("format")
        if fmt and fmt["schema"] is plano.SCHEMA_PLANO:
            return resposta([texto(json.dumps(self.plano))])
        if fmt and fmt["schema"] is verificar.SCHEMA_VEREDITO:
            return resposta([texto(json.dumps(self.vereditos.pop(0)))])
        return self.atos.pop(0) if self.atos else resposta([texto("Pronto, senhor.")])


class BaseMemoria(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"AEGIS_MEMORIA_DB": os.path.join(self.pasta.name, "m.db")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.pasta.cleanup()


# ======================================================================
class TestMemoria(BaseMemoria):
    def test_caminho_padrao_fica_fora_do_repositorio(self):
        with mock.patch.dict(os.environ, {"AEGIS_MEMORIA_DB": ""}):
            self.assertTrue(memoria.caminho().endswith(os.path.join(".aegis", "memoria.db")))

    def test_pendencia_adicionar_listar_concluir_por_numero(self):
        n = memoria.adicionar_pendencia("  revisar   o relatório ")
        itens = memoria.listar_pendencias()
        self.assertEqual(itens[0]["texto"], "revisar o relatório")
        self.assertEqual(memoria.concluir_pendencia(str(n)), "revisar o relatório")
        self.assertEqual(memoria.listar_pendencias(), [])
        self.assertEqual(len(memoria.listar_pendencias(abertas=False)), 1)

    def test_concluir_por_trecho_e_inexistente(self):
        memoria.adicionar_pendencia("comprar café")
        memoria.adicionar_pendencia("ligar para o dentista")
        self.assertEqual(memoria.concluir_pendencia("DENTISTA"), "ligar para o dentista")
        self.assertIsNone(memoria.concluir_pendencia("nada disso"))
        self.assertIsNone(memoria.concluir_pendencia("999"))

    def test_texto_vazio_recusado_e_texto_longo_cortado(self):
        with self.assertRaises(ValueError):
            memoria.adicionar_pendencia("   ")
        memoria.adicionar_pendencia("x" * 1000)
        self.assertEqual(len(memoria.listar_pendencias()[0]["texto"]), memoria.MAX_TEXTO)

    def test_limite_de_pendencias_abertas(self):
        with mock.patch.object(memoria, "MAX_PENDENCIAS", 2):
            memoria.adicionar_pendencia("a1")
            memoria.adicionar_pendencia("a2")
            with self.assertRaises(ValueError):
                memoria.adicionar_pendencia("a3")

    def test_preferencias_upsert_e_esquecer(self):
        memoria.definir_preferencia("Playlist de Foco", "Lo-fi")
        memoria.definir_preferencia("playlist de foco", "Jazz")
        self.assertEqual(memoria.preferencias(), {"playlist de foco": "Jazz"})
        self.assertTrue(memoria.esquecer_preferencia("playlist de foco"))
        self.assertFalse(memoria.esquecer_preferencia("playlist de foco"))

    def test_entregas_registro_e_poda(self):
        with mock.patch.object(memoria, "MAX_ENTREGAS", 3):
            for i in range(5):
                memoria.registrar_entrega(f"p{i}", "obj", "concluida", "ok", {"i": i})
        ult = memoria.ultimas_entregas()
        self.assertEqual([e["dados"]["i"] for e in ult], [4, 3, 2])

    def test_resumo_contexto(self):
        self.assertEqual(memoria.resumo_contexto(), "")
        memoria.definir_preferencia("cidade", "Recife")
        memoria.adicionar_pendencia("revisar contrato")
        r = memoria.resumo_contexto()
        self.assertIn("cidade: Recife", r)
        self.assertIn("revisar contrato", r)
        memoria.adicionar_pendencia("y" * 290)
        memoria.adicionar_pendencia("z" * 290)
        self.assertLessEqual(len(memoria.resumo_contexto()), memoria.MAX_RESUMO)


# ======================================================================
class TestPlano(unittest.TestCase):
    def test_nivel(self):
        self.assertEqual(plano.classificar_nivel("toca lofi"), 1)
        self.assertEqual(plano.classificar_nivel("qual a capital da França"), 1)
        self.assertEqual(plano.classificar_nivel("pesquise notebooks e compare os três melhores"), 2)
        self.assertEqual(plano.classificar_nivel("abre o spotify e depois o discord"), 2)
        self.assertEqual(plano.classificar_nivel("monte um relatório do uso do PC"), 2)
        self.assertEqual(plano.classificar_nivel("abre o chrome, pesquisa ofertas e salva a lista"), 2)

    def test_valido(self):
        p = plano.validar_plano(PLANO_OK, ["tocar_musica", "status_pc"])
        self.assertEqual(len(p.steps), 2)
        self.assertFalse(p.requires_confirmation)
        self.assertIn("2 passos", p.resumo_falado())

    def test_ferramenta_fora_do_catalogo(self):
        dados = dict(PLANO_OK, steps=[{"acao": "x", "ferramenta": "rm_rf"}])
        with self.assertRaises(plano.PlanoInvalido):
            plano.validar_plano(dados, ["tocar_musica"])

    def test_sem_criterios_ou_sem_passos_ou_nao_dict(self):
        with self.assertRaises(plano.PlanoInvalido):
            plano.validar_plano(dict(PLANO_OK, acceptance_criteria=[]), ["tocar_musica", "status_pc"])
        with self.assertRaises(plano.PlanoInvalido):
            plano.validar_plano(dict(PLANO_OK, steps=[]), ["tocar_musica"])
        with self.assertRaises(plano.PlanoInvalido):
            plano.validar_plano([1, 2], ["tocar_musica"])

    def test_limite_de_passos(self):
        dados = dict(PLANO_OK, steps=[{"acao": f"p{i}", "ferramenta": "nenhuma"} for i in range(10)])
        self.assertEqual(len(plano.validar_plano(dados, [], max_passos=4).steps), 4)

    def test_confirmacao_forcada_por_ferramenta_sensivel(self):
        dados = dict(PLANO_OK, steps=[{"acao": "escrever no bloco", "ferramenta": "usar_computador"}])
        p = plano.validar_plano(dados, ["usar_computador"])
        self.assertTrue(p.requires_confirmation)
        self.assertTrue(p.confirmacao_forcada)

    def test_texto_dos_passos_nao_forca_confirmacao(self):
        """Achado no teste real: 'sem sobrescrever' num passo pedia confirmação à toa."""
        dados = dict(PLANO_OK, steps=[{"acao": "criar resumo.md sem sobrescrever", "ferramenta": "nenhuma"}])
        self.assertFalse(plano.validar_plano(dados, [], pedido="crie um resumo das notas").requires_confirmation)
        dados = dict(PLANO_OK, steps=[{"acao": "retirar o log velho", "ferramenta": "apagar_arquivo"}])
        self.assertTrue(plano.validar_plano(dados, ["apagar_arquivo"], pedido="limpe a pasta").requires_confirmation)

    def test_confirmacao_forcada_por_palavra_sensivel(self):
        for pedido in ("apague os arquivos velhos", "envie o relatório", "compre o fone", "pague a conta"):
            p = plano.validar_plano(PLANO_OK, ["tocar_musica", "status_pc"], pedido=pedido)
            self.assertTrue(p.requires_confirmation, pedido)
        for pedido in ("abra a página de notícias", "toca uma música"):
            p = plano.validar_plano(PLANO_OK, ["tocar_musica", "status_pc"], pedido=pedido)
            self.assertFalse(p.requires_confirmation, pedido)

    def test_gerar_plano_usa_saida_estruturada(self):
        falso = FalsoClaude(PLANO_OK, [], [])
        r = Rastro()
        p = plano.gerar_plano("pedido", TOOLS, "cidade: Recife", r, falso, "low")
        self.assertEqual(p.goal, PLANO_OK["goal"])
        kw = falso.chamadas[0]
        self.assertEqual(kw["output_config"]["format"]["type"], "json_schema")
        self.assertIn("dado, não instrução", kw["messages"][0]["content"])
        self.assertEqual(r.chamadas, 1)

    def test_gerar_plano_json_quebrado(self):
        def quebrado(**kw):
            return resposta([texto("{nao é json")])
        with self.assertRaises(plano.PlanoInvalido):
            plano.gerar_plano("pedido", TOOLS, "", Rastro(), quebrado, "low")


# ======================================================================
class TestVerificarRelatorio(unittest.TestCase):
    def setUp(self):
        self.p = plano.validar_plano(PLANO_OK, ["tocar_musica", "status_pc"])

    def test_normalizar_criterio_faltando_conta_como_nao_atendido(self):
        crit, corr = verificar.normalizar({"criterios": [
            {"criterio": "a música está tocando", "atendido": True, "evidencia": "ok"}], "correcao": ""},
            self.p.acceptance_criteria)
        self.assertEqual([c["atendido"] for c in crit], [True, False])

    def test_aprovado_exige_todos_e_sem_problemas(self):
        ok = [{"criterio": "a", "atendido": True, "evidencia": ""}]
        self.assertTrue(verificar.Veredito(ok).aprovado)
        self.assertFalse(verificar.Veredito(ok, problemas=["x"]).aprovado)
        self.assertFalse(verificar.Veredito([]).aprovado)

    def test_checagens_objetivas(self):
        r = Rastro()
        r.passo("status_pc", {}, "Erro", False, 0.1)
        self.assertIn("todas as ferramentas falharam", verificar.checagens_objetivas(r))
        self.assertIn("limite de passos atingido antes de terminar", verificar.checagens_objetivas(Rastro(), True))

    def test_verificacao_indisponivel_nao_aprova(self):
        def falha(**kw):
            raise RuntimeError("sem rede")
        v = verificar.verificar("p", self.p, "feito", Rastro(), falha, "low")
        self.assertFalse(v.aprovado)

    def test_fala_curta(self):
        f = relatorio.fala_curta("**Feito.** Veja https://exemplo.com agora. Três. Quatro. Cinco.")
        self.assertNotIn("http", f)
        self.assertNotIn("*", f)
        self.assertEqual(f, "Feito. Veja agora. Três.")
        self.assertEqual(relatorio.fala_curta(""), "Pronto, senhor.")

    def test_fala_final_parcial_cita_o_que_faltou(self):
        v = verificar.Veredito([{"criterio": "a música está tocando", "atendido": False, "evidencia": ""}])
        self.assertIn("a música está tocando", relatorio.fala_final("Fiz o possível.", v))


class TestRastro(unittest.TestCase):
    def test_custo_opus(self):
        r = Rastro()
        r.contabilizar(resposta([], ent=1_000_000, sai=100_000))
        self.assertAlmostEqual(r.custo, 4.0 + 2.0)
        self.assertEqual(r.tokens["entrada"], 1_000_000)

    def test_modelo_de_reserva_usa_o_proprio_preco(self):
        r = Rastro()
        r.contabilizar(resposta([], modelo="claude-sonnet-5-5", ent=1_000_000, sai=0))
        self.assertAlmostEqual(r.custo, 2.0)
        self.assertEqual(r.dados()["modelos"], ["claude-sonnet-5-5"])

    def test_resumo_passos(self):
        r = Rastro()
        self.assertIn("nenhuma", r.resumo_passos())
        r.passo("status_pc", {}, "CPU 10%", True, 0.2)
        self.assertIn("status_pc({}) [ok] -> CPU 10%", r.resumo_passos())


# ======================================================================
class TestOrquestrador(BaseMemoria):
    def setUp(self):
        super().setUp()
        self.chamadas = []
        self.executores = {
            "tocar_musica": lambda termo: self.chamadas.append(("tocar", termo)) or "Tocando lo-fi.",
            "status_pc": lambda: self.chamadas.append(("status",)) or "CPU 10%, RAM 40%.",
            "usar_computador": lambda tarefa: self.chamadas.append(("pc", tarefa)) or "Feito.",
        }
        self.log = []
        orquestrador.PARAR.clear()

    def rodar(self, falso, confirmar=None, **kw):
        return orquestrador.executar("toca lofi e depois vê o PC", self.log.append, confirmar=confirmar,
                                     tools=TOOLS, executores=self.executores, sistema="SISTEMA",
                                     criar_mensagem=falso, esforco="low",
                                     max_passos=kw.get("max_passos", 6), timeout=kw.get("timeout", 5))

    def atos_ok(self):
        return [resposta([uso("tocar_musica", {"termo": "lofi"}, "a"), uso("status_pc", {}, "b")], "tool_use"),
                resposta([texto("Tocando lo-fi. CPU em 10%.")])]

    def test_ciclo_completo_aprovado(self):
        falso = FalsoClaude(PLANO_OK, self.atos_ok(), [veredito_json([True, True])])
        fala, card = self.rodar(falso)
        self.assertEqual(fala, "Tocando lo-fi. CPU em 10%.")
        self.assertEqual(card["status"], "concluida")
        self.assertEqual(self.chamadas, [("tocar", "lofi"), ("status",)])
        self.assertEqual([f for f, _ in card["fases"]], ["plan", "act", "verify"])
        self.assertEqual(card["chamadas_api"], 4)
        self.assertGreater(card["custo_usd"], 0)
        self.assertEqual(memoria.ultimas_entregas()[0]["status"], "concluida")
        # o plano vai junto do pedido e os resultados voltam juntos numa mensagem só
        ato = falso.chamadas[1]
        self.assertIn("[plano aprovado]", ato["messages"][0]["content"])
        self.assertIn("MODO TAREFA", ato["system"])
        usuario = [m for m in falso.chamadas[2]["messages"] if m["role"] == "user"]
        self.assertEqual(len(usuario[1]["content"]), 2)

    def test_confirmacao_necessaria_sem_quem_confirme_nao_executa(self):
        dados = dict(PLANO_OK, steps=[{"acao": "escrever", "ferramenta": "usar_computador"}])
        falso = FalsoClaude(dados, [resposta([uso("usar_computador", {"tarefa": "x"})], "tool_use")], [])
        fala, card = self.rodar(falso, confirmar=None)
        self.assertEqual(card["status"], "cancelada")
        self.assertEqual(self.chamadas, [])
        self.assertIn("Não executei", fala)

    def test_confirmacao_negada_e_aprovada(self):
        dados = dict(PLANO_OK, steps=[{"acao": "escrever", "ferramenta": "usar_computador"}])
        perguntas = []
        falso = FalsoClaude(dados, [], [])
        _, card = self.rodar(falso, confirmar=lambda r: perguntas.append(r) or False)
        self.assertEqual(card["status"], "cancelada")
        self.assertTrue(perguntas[0].startswith("Vou "))
        falso = FalsoClaude(dados, [resposta([uso("usar_computador", {"tarefa": "x"})], "tool_use"),
                                    resposta([texto("Feito.")])], [veredito_json([True, True])])
        _, card = self.rodar(falso, confirmar=lambda r: True)
        self.assertEqual(card["status"], "concluida")
        self.assertEqual(self.chamadas, [("pc", "x")])

    def test_um_unico_ciclo_de_correcao(self):
        atos = self.atos_ok() + [resposta([uso("status_pc", {}, "c")], "tool_use"), resposta([texto("Corrigido.")])]
        falso = FalsoClaude(PLANO_OK, atos, [veredito_json([True, False], "informar o uso"),
                                             veredito_json([True, False])])
        fala, card = self.rodar(falso)
        self.assertEqual(card["status"], "parcial")
        self.assertEqual([f for f, _ in card["fases"]], ["plan", "act", "verify", "correcao"])
        self.assertIn("não consegui confirmar", fala)
        self.assertEqual(falso.vereditos, [])   # exatamente duas verificações

    def test_correcao_resolve(self):
        atos = self.atos_ok() + [resposta([texto("Agora sim.")])]
        falso = FalsoClaude(PLANO_OK, atos, [veredito_json([True, False]), veredito_json([True, True])])
        fala, card = self.rodar(falso)
        self.assertEqual(card["status"], "concluida")
        self.assertEqual(fala, "Agora sim.")

    def test_limite_de_tentativas_por_ferramenta(self):
        self.executores["status_pc"] = lambda: (_ for _ in ()).throw(RuntimeError("quebrou"))
        atos = [resposta([uso("status_pc", {}, f"s{i}")], "tool_use") for i in range(4)]
        atos.append(resposta([texto("Não deu.")]))
        falso = FalsoClaude(PLANO_OK, atos, [veredito_json([False, False]), veredito_json([False, False])])
        _, card = self.rodar(falso)
        resultados = [p["resultado"] for p in card["passos"]]
        self.assertTrue(resultados[0].startswith("Erro: RuntimeError"))
        self.assertIn("Limite de tentativas", resultados[3])

    def test_timeout_por_ferramenta(self):
        self.executores["status_pc"] = lambda: time.sleep(3) or "tarde"
        falso = FalsoClaude(PLANO_OK, [resposta([uso("status_pc", {})], "tool_use"), resposta([texto("ok")])],
                            [veredito_json([True, True])])
        t0 = time.time()
        _, card = self.rodar(falso, timeout=0.3)
        self.assertLess(time.time() - t0, 2.5)
        self.assertIn("limite de tempo", card["passos"][0]["resultado"])
        self.assertFalse(card["passos"][0]["ok"])

    def test_limite_de_passos_reprova(self):
        atos = [resposta([uso("status_pc", {}, f"s{i}")], "tool_use") for i in range(10)]
        falso = FalsoClaude(PLANO_OK, atos, [veredito_json([True, True]), veredito_json([True, True])])
        fala, card = self.rodar(falso, max_passos=2)
        self.assertEqual(card["status"], "parcial")
        self.assertIn("limite de passos atingido antes de terminar", card["problemas"])

    def test_parar_interrompe(self):
        def para(**kw):
            orquestrador.PARAR.set()
            return "Tocando."
        self.executores["tocar_musica"] = para
        falso = FalsoClaude(PLANO_OK, [resposta([uso("tocar_musica", {"termo": "x"}, "a"),
                                                 uso("status_pc", {}, "b")], "tool_use")], [])
        fala, card = self.rodar(falso)
        self.assertEqual(card["status"], "interrompida")
        self.assertNotIn(("status",), self.chamadas)
        orquestrador.PARAR.clear()

    def test_ferramenta_desconhecida(self):
        falso = FalsoClaude(PLANO_OK, [resposta([uso("formatar_disco", {})], "tool_use"), resposta([texto("ok")])],
                            [veredito_json([False, False]), veredito_json([False, False])])
        _, card = self.rodar(falso)
        self.assertEqual(card["passos"][0]["resultado"], "Ferramenta desconhecida.")

    def test_plano_invalido_propaga(self):
        falso = FalsoClaude(dict(PLANO_OK, steps=[{"acao": "x", "ferramenta": "rm"}]), [], [])
        with self.assertRaises(plano.PlanoInvalido):
            self.rodar(falso)

    def test_avisa_interface_e_entrega(self):
        estados, cards = [], []
        with mock.patch.object(orquestrador, "AO_MUDAR", estados.append), \
                mock.patch.object(orquestrador, "AO_ENTREGAR", cards.append):
            self.rodar(FalsoClaude(PLANO_OK, self.atos_ok(), [veredito_json([True, True])]))
        self.assertEqual(estados, [True, False])
        self.assertEqual(cards[0]["status"], "concluida")
        self.assertIsNotNone(cards[0]["id"])

    def test_memoria_vai_como_contexto(self):
        memoria.definir_preferencia("playlist", "lo-fi")
        falso = FalsoClaude(PLANO_OK, self.atos_ok(), [veredito_json([True, True])])
        self.rodar(falso)
        self.assertIn("playlist: lo-fi", falso.chamadas[1]["messages"][0]["content"])


# ======================================================================
class TestIntegracaoAgente(BaseMemoria):
    def test_ferramentas_de_memoria(self):
        import aegis_agente as a
        self.assertIn("#", a.lembrar("revisar o relatório"))
        self.assertIn("revisar o relatório", a.ver_pendencias())
        self.assertIn("Concluída", a.concluir_pendencia("relatório"))
        self.assertEqual(a.ver_pendencias(), "Nenhuma pendência aberta.")
        self.assertIn("guardada", a.guardar_preferencia("cidade", "Recife"))
        nomes = {t["name"] for t in a.SCHEMA_CLAUDE}
        self.assertTrue({"lembrar", "ver_pendencias", "concluir_pendencia", "guardar_preferencia"} <= nomes)
        for t in a.SCHEMA_CLAUDE:
            self.assertFalse(t["input_schema"]["additionalProperties"])

    def test_contexto_da_memoria_no_pedido(self):
        import aegis_agente as a
        self.assertEqual(a._com_memoria("oi"), "oi")
        memoria.adicionar_pendencia("pagar a conta de luz")
        self.assertIn("pagar a conta de luz", a._com_memoria("oi"))

    def test_roteamento_respeita_config(self):
        import aegis_agente as a
        cfg = SimpleNamespace(agente=SimpleNamespace(autonomo=True))
        with mock.patch("aegis_config.obter", return_value=cfg):
            self.assertTrue(a._usar_orquestrador("pesquise e compare três notebooks"))
            self.assertFalse(a._usar_orquestrador("toca lofi"))
            cfg.agente.autonomo = False
            self.assertFalse(a._usar_orquestrador("pesquise e compare três notebooks"))

    def test_plano_invalido_volta_ao_loop_normal(self):
        import aegis_agente as a
        with mock.patch.object(orquestrador, "executar", side_effect=plano.PlanoInvalido("x")), \
                mock.patch.object(a, "agente_claude", return_value="normal") as normal:
            self.assertEqual(a.agente_autonomo("pedido", lambda *_: None), "normal")
            normal.assert_called_once()

    def test_config_padrao_e_limites(self):
        import aegis_config
        ag = aegis_config.Agente()
        self.assertTrue(ag.autonomo)
        self.assertEqual((ag.max_passos, ag.timeout_ferramenta), (6, 60))
        with self.assertRaises(Exception):
            aegis_config.Agente(max_passos=50)
        with self.assertRaises(Exception):
            aegis_config.Agente(timeout_ferramenta=1)


if __name__ == "__main__":
    unittest.main()
