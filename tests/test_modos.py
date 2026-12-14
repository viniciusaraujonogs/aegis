"""
Testes dos modos de contexto (v3.4): configuração, frases, ativar/sair/desfazer, avisos,
roteamento por voz, ferramenta do agente e API do Painel.
Nada aqui abre programas, mexe no volume real, no Spotify ou na configuração do usuário.

    .venv\\Scripts\\python.exe -m unittest tests.test_modos -v
"""
import os as _os, tempfile as _tempfile
_os.environ.setdefault("AEGIS_CONFIG_DIR", _tempfile.mkdtemp(prefix="aegis-teste-"))  # nunca toca a config real

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

import aegis_config
import aegis_modos
from pydantic import ValidationError


def _modo(**kw):
    base = dict(id="teste", nome="Teste", frases=["modo teste"])
    base.update(kw)
    return base


class PastaTemporaria(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="aegis-cfg-")
        self._antes = (aegis_config.PASTA, aegis_config.ARQUIVO)
        aegis_config.PASTA = self.pasta
        aegis_config.ARQUIVO = os.path.join(self.pasta, "aegis.json")
        aegis_config._cache.update(cfg=None, mtime=None)
        self._cb = (aegis_modos.CONFIRMAR, aegis_modos.AO_MUDAR)
        aegis_modos.CONFIRMAR = aegis_modos.AO_MUDAR = None

    def tearDown(self):
        aegis_config.PASTA, aegis_config.ARQUIVO = self._antes
        aegis_config._cache.update(cfg=None, mtime=None)
        aegis_modos.CONFIRMAR, aegis_modos.AO_MUDAR = self._cb
        shutil.rmtree(self.pasta, ignore_errors=True)


# ---------------------------------------------------------------- configuração
class TestConfigModos(PastaTemporaria):
    def test_quatro_modos_de_exemplo(self):
        cfg = aegis_config.Config()
        self.assertEqual([m.id for m in cfg.modos], ["trabalho", "estudo", "foco", "jogo"])
        self.assertIn("modos", aegis_config.SECOES)

    def test_fechar_vem_desligado_em_todos(self):
        self.assertTrue(all(not m.fechar_ativo for m in aegis_config.Config().modos))

    def test_frase_de_rotina_ativa_fica_com_a_rotina(self):
        dados = {"rotinas": [{"id": "modo-jogo", "nome": "Modo jogo", "ativa": True, "frases": ["modo jogo"],
                              "acoes": [{"tipo": "falar", "texto": "Bom jogo."}]}]}
        jogo = next(m for m in aegis_config.Config(**dados).modos if m.id == "jogo")
        self.assertNotIn("modo jogo", jogo.frases)
        self.assertIn("modo gamer", jogo.frases)

    def test_lista_vazia_salva_continua_vazia(self):
        self.assertEqual(aegis_config.Config(modos=[]).modos, [])

    def test_tocar_exige_o_que_tocar(self):
        with self.assertRaises(ValidationError):
            aegis_config.Modo(**_modo(musica="tocar"))

    def test_nao_abre_e_fecha_o_mesmo_programa(self):
        with self.assertRaises(ValidationError):
            aegis_config.Modo(**_modo(abrir=["vscode"], fechar=["vscode"]))

    def test_programa_desconhecido(self):
        with self.assertRaises(ValidationError):
            aegis_config.Config(modos=[_modo(abrir=["programa-que-nao-existe"])])

    def test_frase_de_sair_e_reservada(self):
        with self.assertRaises(ValidationError):
            aegis_config.Modo(**_modo(frases=["sair do modo"]))

    def test_frase_repetida_entre_rotina_e_modo(self):
        rotina = {"id": "r", "nome": "R", "ativa": True, "frases": ["modo teste"],
                  "acoes": [{"tipo": "falar", "texto": "oi"}]}
        with self.assertRaises(ValidationError):
            aegis_config.Config(rotinas=[rotina], modos=[_modo()])

    def test_volume_menos_um_e_nao_mexe(self):
        m = aegis_config.Modo(**_modo())
        self.assertEqual((m.volume_sistema, m.volume_spotify, m.musica, m.avisos), (-1, -1, "manter", "normais"))


# ---------------------------------------------------------------- frases
class TestCasar(PastaTemporaria):
    def setUp(self):
        super().setUp()
        self.cfg = aegis_config.Config()

    def casar(self, t):
        return aegis_modos.casar(t, self.cfg)

    def test_ativar_com_e_sem_prefixo(self):
        for frase in ("modo foco", "Sócrates, modo foco", "ativa o modo foco", "entra no modo foco", "preciso de foco"):
            acao, m = self.casar(frase)
            self.assertEqual((acao, m.id), ("ativar", "foco"), frase)

    def test_sair(self):
        for frase in ("sair do modo", "sai do modo foco", "desativa o modo", "modo normal", "voltar ao normal"):
            self.assertEqual(self.casar(frase), ("sair", None), frase)

    def test_sair_de_algo_que_nao_e_modo_do_aegis(self):
        self.assertIsNone(self.casar("desativa o modo avião"))

    def test_qual_modo(self):
        self.assertEqual(self.casar("qual modo está ativo"), ("qual", None))

    def test_frase_dentro_de_pedido_maior_nao_ativa(self):
        self.assertIsNone(self.casar("explica o que é o modo foco do windows"))


# ---------------------------------------------------------------- ativar e sair
class Ambiente(PastaTemporaria):
    """Programas, volume e Spotify falsos; registra o que o modo fez."""

    def setUp(self):
        super().setUp()
        self.abertos = {"whatsapp.exe"}           # processos rodando
        self.feitos = []
        self.volume = {"v": 35}
        self.spotify = {"tocando": True, "volume": 70}
        rot = "aegis_rotinas."
        self.patches = [
            mock.patch.object(aegis_modos, "_processos_abertos", lambda: set(self.abertos)),
            mock.patch(rot + "abrir_programa", side_effect=self._abrir),
            mock.patch(rot + "fechar_programa", side_effect=lambda a, cfg=None: self.feitos.append(("fechar", a)) or "fechado"),
            mock.patch(rot + "organizar_janelas", lambda *a, **k: self.feitos.append(("janelas",))),
            mock.patch("aegis_volume.obter", lambda: self.volume["v"]),
            mock.patch("aegis_volume.definir", side_effect=lambda p: self.volume.update(v=p) or p),
            mock.patch("aegis_spotify.configurado", lambda: True),
            mock.patch("aegis_spotify.estado", lambda: dict(self.spotify)),
            mock.patch("aegis_spotify.pausar", lambda: self.feitos.append(("pausar",)) or ""),
            mock.patch("aegis_spotify.continuar", lambda: self.feitos.append(("continuar",)) or ""),
            mock.patch("aegis_spotify.volume", lambda p: self.feitos.append(("vol_spotify", p)) or ""),
            mock.patch("aegis_acoes.tocar_musica", lambda t, log=print: self.feitos.append(("tocar", t)) or "Tocando."),
            mock.patch("aegis_acoes.parar_musica", lambda: self.feitos.append(("parar",)) or "Música interrompida."),
        ]
        for p in self.patches:
            p.start()
        self.log = []

    def tearDown(self):
        for p in self.patches:
            p.stop()
        super().tearDown()

    def _abrir(self, alvo, cfg=None):
        self.feitos.append(("abrir", alvo))
        self.abertos |= aegis_modos._exes(alvo, cfg or aegis_config.obter())
        return f"Abrindo o {alvo}."

    def modo(self, **kw):
        cfg = aegis_config.Config(modos=[_modo(**kw)])
        return cfg.modos[0], cfg


class TestAtivarSair(Ambiente):
    def test_abre_so_o_que_nao_estava_aberto(self):
        m, cfg = self.modo(abrir=["vscode", "whatsapp"])
        aegis_modos.ativar(m, self.log.append, cfg)
        self.assertIn(("abrir", "vscode"), self.feitos)
        self.assertNotIn(("abrir", "whatsapp"), self.feitos)
        self.assertEqual(aegis_modos.ativo()["abertos"], ["vscode"])

    def test_fechar_desligado_nao_fecha(self):
        m, cfg = self.modo(fechar=["whatsapp"])
        aegis_modos.ativar(m, self.log.append, cfg, confirmar=lambda f: True)
        self.assertNotIn(("fechar", "whatsapp"), self.feitos)

    def test_fechar_ligado_sem_confirmacao_nao_fecha(self):
        m, cfg = self.modo(fechar=["whatsapp"], fechar_ativo=True)
        fala = aegis_modos.ativar(m, self.log.append, cfg, confirmar=lambda f: False)
        self.assertNotIn(("fechar", "whatsapp"), self.feitos)
        self.assertIn("Deixei WhatsApp aberto", fala)

    def test_fechar_ligado_com_confirmacao_fecha(self):
        perguntas = []
        m, cfg = self.modo(fechar=["whatsapp"], fechar_ativo=True)
        aegis_modos.ativar(m, self.log.append, cfg, confirmar=lambda f: perguntas.append(f) or True)
        self.assertIn(("fechar", "whatsapp"), self.feitos)
        self.assertIn("WhatsApp", perguntas[0])

    def test_sair_desfaz_volume_e_retoma_musica(self):
        m, cfg = self.modo(volume_sistema=60, musica="pausar", volume_spotify=10)
        aegis_modos.ativar(m, self.log.append, cfg)
        self.assertEqual(self.volume["v"], 60)
        self.assertIn(("pausar",), self.feitos)
        fala = aegis_modos.sair(self.log.append, cfg)
        self.assertEqual(self.volume["v"], 35)
        self.assertIn(("continuar",), self.feitos)
        self.assertEqual(self.feitos[-1], ("vol_spotify", 70))
        self.assertIsNone(aegis_modos.ativo())
        self.assertIn("encerrado", fala)

    def test_sair_para_a_musica_que_o_modo_tocou(self):
        m, cfg = self.modo(musica="tocar", termo="lofi")
        aegis_modos.ativar(m, self.log.append, cfg)
        aegis_modos.sair(self.log.append, cfg)
        self.assertIn(("tocar", "lofi"), self.feitos)
        self.assertIn(("parar",), self.feitos)

    def test_sair_so_oferece_fechar_o_que_o_modo_abriu(self):
        m, cfg = self.modo(abrir=["vscode", "whatsapp"])
        aegis_modos.ativar(m, self.log.append, cfg)
        perguntas = []
        aegis_modos.sair(self.log.append, cfg, confirmar=lambda f: perguntas.append(f) or True)
        self.assertIn(("fechar", "vscode"), self.feitos)
        self.assertNotIn(("fechar", "whatsapp"), self.feitos)

    def test_sair_sem_confirmacao_deixa_aberto(self):
        m, cfg = self.modo(abrir=["vscode"])
        aegis_modos.ativar(m, self.log.append, cfg)
        fala = aegis_modos.sair(self.log.append, cfg)   # sem CONFIRMAR ligado
        self.assertNotIn(("fechar", "vscode"), self.feitos)
        self.assertIn("Deixei", fala)

    def test_sair_sem_modo_ativo(self):
        self.assertIn("Nenhum modo", aegis_modos.sair(self.log.append))

    def test_trocar_de_modo_desfaz_o_anterior(self):
        cfg = aegis_config.Config(modos=[_modo(id="a", nome="A", frases=["modo a"], volume_sistema=80),
                                         _modo(id="b", nome="B", frases=["modo b"])])
        aegis_modos.ativar(cfg.modos[0], self.log.append, cfg)
        aegis_modos.ativar(cfg.modos[1], self.log.append, cfg)
        self.assertEqual(self.volume["v"], 35)
        self.assertEqual(aegis_modos.ativo()["id"], "b")

    def test_avisos_e_tarefas_puladas(self):
        self.assertEqual(aegis_modos.avisos(), "normais")
        m, cfg = self.modo(avisos="silenciosos")
        aegis_modos.ativar(m, self.log.append, cfg)
        self.assertEqual(aegis_modos.avisos(), "silenciosos")
        aegis_modos.registrar_pulada("Lembrete da água")
        fala = aegis_modos.sair(self.log.append, cfg)
        self.assertIn("Lembrete da água", fala)
        self.assertEqual(aegis_modos.avisos(), "normais")

    def test_estado_sobrevive_em_arquivo_e_avisa_a_interface(self):
        eventos = []
        aegis_modos.AO_MUDAR = eventos.append
        m, cfg = self.modo()
        aegis_modos.ativar(m, self.log.append, cfg)
        with open(os.path.join(self.pasta, "modo_ativo.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["id"], "teste")
        aegis_modos.sair(self.log.append, cfg)
        self.assertEqual(eventos[0]["id"], "teste")
        self.assertIsNone(eventos[-1])

    def test_falha_numa_parte_nao_impede_o_resto(self):
        m, cfg = self.modo(abrir=["vscode"], volume_sistema=50)
        with mock.patch("aegis_volume.definir", side_effect=OSError("sem áudio")):
            fala = aegis_modos.ativar(m, self.log.append, cfg)
        self.assertIn(("abrir", "vscode"), self.feitos)
        self.assertIn("falhou", fala)


# ---------------------------------------------------------------- roteamento, agente e Painel
class TestIntegracao(Ambiente):
    def test_voz_roteia_para_o_modo_sem_api(self):
        import aegis_nlu
        aegis_config.salvar(aegis_config.Config().model_dump())
        with mock.patch("aegis_claude.disponivel", side_effect=AssertionError("não deveria chamar a API")):
            fala = aegis_nlu.processar("Sócrates, modo foco", self.log.append, executar_tag=None)
            self.assertIn("Modo foco", fala)
            self.assertEqual(aegis_modos.ativo()["id"], "foco")
            fala = aegis_nlu.processar("sair do modo", self.log.append, executar_tag=None)
        self.assertIn("encerrado", fala)

    def test_ferramenta_do_agente(self):
        import aegis_agente
        aegis_config.salvar(aegis_config.Config().model_dump())
        self.assertIn("Não existe o modo", aegis_agente.modo_contexto("ativar", "modo voador"))
        self.assertIn("Bons estudos", aegis_agente.modo_contexto("ativar", "Estudo"))
        self.assertIn("Estudo", aegis_agente.modo_contexto("qual"))
        self.assertIn("modo_contexto", [t["name"] for t in aegis_agente.ferramentas_claude()])

    def test_painel_ativa_pelo_nucleo(self):
        import aegis_painel_api
        from fastapi import HTTPException
        aegis_config.salvar(aegis_config.Config().model_dump())
        nucleo = mock.Mock()
        with mock.patch.object(aegis_painel_api, "_nucleo", lambda: nucleo):
            aegis_painel_api.ativar_modo("foco")
            aegis_painel_api.sair_modo()
            with self.assertRaises(HTTPException):
                aegis_painel_api.ativar_modo("nao-existe")
        nucleo.modo.assert_any_call("ativar", "foco")
        nucleo.modo.assert_any_call("sair")
        self.assertEqual(aegis_painel_api.modo_ativo(), {"ativo": None})


if __name__ == "__main__":
    unittest.main()
