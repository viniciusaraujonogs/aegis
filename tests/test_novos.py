"""
Testes das funções da v3.1: música (Spotify / navegador), confirmação por voz,
normalização do microfone e agente de computador.
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import os as _os, tempfile as _tempfile
_os.environ.setdefault("AEGIS_CONFIG_DIR", _tempfile.mkdtemp(prefix="aegis-teste-"))  # nunca toca a config real

import os
import sys
import zlib
import struct
import unittest
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import aegis_acoes
import aegis_agente
import aegis_audio
import aegis_nlu
import aegis_spotify
import aegis_computador as comp
from aegis_nucleo import aprovou


def _intents(texto):
    return [(i.acao, i.alvo, i.termo) for i in (aegis_nlu.interpretar_comando(texto) or [])]


class TestRotasDeMusica(unittest.TestCase):
    def test_tocar_vai_para_spotify(self):
        self.assertEqual(_intents("toca coldplay"), [("tocar_musica", "", "coldplay")])
        self.assertEqual(_intents("toca coldplay no spotify"), [("tocar_musica", "", "coldplay")])

    def test_navegador_chrome_youtube(self):
        for frase in ("toca lofi no navegador", "toca lofi no chrome", "toca lofi no youtube"):
            self.assertEqual(_intents(frase), [("tocar_navegador", "", "lofi")], frase)

    def test_pesquisar_no_youtube_continua_sendo_busca(self):
        self.assertEqual(_intents("pesquisa gatos no youtube"), [("abrir_youtube", "", "gatos")])

    def test_controles(self):
        self.assertEqual(_intents("próxima música"), [("controle_musica", "proxima", "")])
        self.assertEqual(_intents("volta a música"), [("controle_musica", "anterior", "")])
        self.assertEqual(_intents("continua a música"), [("controle_musica", "continuar", "")])
        self.assertEqual(_intents("volume 30"), [("controle_musica", "volume", "30")])

    def test_tags_executam_funcoes_certas(self):
        with mock.patch.object(aegis_acoes, "controlar_musica", return_value="ok") as c:
            aegis_acoes.executar_comando_local("RUN:musica_volume_40", print)
            c.assert_called_once_with("volume", 40)
        with mock.patch.object(aegis_acoes, "tocar_no_navegador", return_value="ok") as n:
            aegis_acoes.executar_comando_local("RUN:navegador_linkin_park", print)
            n.assert_called_once()
            self.assertEqual(n.call_args[0][0], "linkin park")


class TestAcoesDeMusica(unittest.TestCase):
    def test_sem_api_abre_busca_do_spotify(self):
        with mock.patch.object(aegis_spotify, "configurado", return_value=False), \
             mock.patch.object(aegis_acoes, "abrir_spotify", return_value="Abrindo.") as a:
            fala = aegis_acoes.tocar_musica("numb", log=lambda *_: None)
        a.assert_called_once_with("numb")
        self.assertIn("API do Spotify", fala)

    def test_com_api_toca_de_verdade(self):
        with mock.patch.object(aegis_spotify, "configurado", return_value=True), \
             mock.patch.object(aegis_spotify, "tocar", return_value="Tocando Numb.") as t:
            self.assertEqual(aegis_acoes.tocar_musica("numb", log=lambda *_: None), "Tocando Numb.")
        t.assert_called_once_with("numb")

    def test_erro_do_spotify_vira_fala(self):
        with mock.patch.object(aegis_spotify, "configurado", return_value=True), \
             mock.patch.object(aegis_spotify, "tocar", side_effect=aegis_spotify.ErroSpotify("sem Premium")):
            self.assertIn("sem Premium", aegis_acoes.tocar_musica("x", log=lambda *_: None))

    def test_navegador_abre_chrome_no_video(self):
        with mock.patch.object(aegis_acoes, "primeiro_video", return_value="abc123"), \
             mock.patch.object(aegis_acoes.subprocess, "Popen") as p:
            aegis_acoes.tocar_no_navegador("lofi", log=lambda *_: None)
        cmd = p.call_args[0][0]
        self.assertIn("chrome", cmd)
        self.assertIn("https://www.youtube.com/watch?v=abc123", cmd)
        self.assertIsInstance(cmd, list)  # sem shell: o termo nunca vira comando

    def test_spotify_tocar_escolhe_o_pc(self):
        respostas = {
            ("GET", "/search"): {"tracks": {"items": [{"uri": "spotify:track:1", "name": "Numb",
                                                        "artists": [{"name": "Linkin Park"}]}]}},
            ("GET", "/me/player/devices"): {"devices": [
                {"id": "cel", "type": "Smartphone", "is_active": True},
                {"id": "pc", "type": "Computer", "is_active": False}]},
        }
        chamadas = []

        def falso(metodo, caminho, corpo=None, consulta=None):
            chamadas.append((metodo, caminho, corpo, consulta))
            return respostas.get((metodo, caminho))

        with mock.patch.object(aegis_spotify, "_api", side_effect=falso):
            fala = aegis_spotify.tocar("numb")
        self.assertIn("Numb", fala)
        self.assertIn(("PUT", "/me/player/play", {"uris": ["spotify:track:1"]}, {"device_id": "pc"}), chamadas)


class TestSpotifyBusca(unittest.TestCase):
    def test_escolhe_o_que_combina_mesmo_com_erro_de_transcricao(self):
        itens = [{"name": "Autumn", "artists": [{"name": "Couch"}]},
                 {"name": "Numb", "artists": [{"name": "Linkin Park"}]}]
        with mock.patch.object(aegis_spotify, "_api", return_value={"tracks": {"items": itens}}) as api:
            self.assertEqual(aegis_spotify.buscar("numb do lincoln park")["name"], "Numb")
        self.assertEqual(api.call_args[1]["consulta"]["limit"], 5)

    def test_toca_dentro_do_album(self):
        faixa = {"uri": "spotify:track:1", "name": "Numb", "artists": [{"name": "LP"}],
                 "album": {"uri": "spotify:album:9"}}
        with mock.patch.object(aegis_spotify, "buscar", return_value=faixa), \
             mock.patch.object(aegis_spotify, "_dispositivo", return_value="pc"), \
             mock.patch.object(aegis_spotify, "_api") as api:
            aegis_spotify.tocar("numb")
        api.assert_called_once_with("PUT", "/me/player/play",
                                    {"context_uri": "spotify:album:9", "offset": {"uri": "spotify:track:1"}},
                                    {"device_id": "pc"})


class TestConfirmacaoPorVoz(unittest.TestCase):
    def test_respostas(self):
        for sim in ("sim", "pode", "sim pode mandar", "confirmo"):
            self.assertTrue(aprovou(sim), sim)
        for nao in ("nao", "nao pode", "sim nao espera", "", "talvez", "cancela"):
            self.assertFalse(aprovou(nao), nao)


class TestNormalizacao(unittest.TestCase):
    def test_mic_fraco_ganha_volume_com_limite(self):
        fraco = np.full(100, 0.01, np.float32)
        out = aegis_audio.normalizar(fraco)
        self.assertAlmostEqual(float(out.max()), 0.08, places=5)  # ganho máximo 8x

    def test_mic_forte_fica_igual(self):
        forte = np.full(100, 0.9, np.float32)
        self.assertIs(aegis_audio.normalizar(forte), forte)

    def test_silencio(self):
        z = np.zeros(10, np.float32)
        self.assertIs(aegis_audio.normalizar(z), z)


def _decodificar_png(dados):
    """Decodifica o PNG RGB com filtro Up gerado por comp.png."""
    assert dados[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", dados[16:24])
    pos, idat = 8, b""
    while pos < len(dados):
        n = struct.unpack(">I", dados[pos:pos + 4])[0]
        tipo = dados[pos + 4:pos + 8]
        if tipo == b"IDAT":
            idat += dados[pos + 8:pos + 8 + n]
        pos += 12 + n
    linhas = np.frombuffer(zlib.decompress(idat), np.uint8).reshape(h, w * 3 + 1)
    assert (linhas[:, 0] == 2).all()
    img = np.cumsum(linhas[:, 1:].astype(np.int64), axis=0) % 256
    return img.astype(np.uint8).reshape(h, w, 3)


class TestComputadorBasico(unittest.TestCase):
    def test_png_sem_perda(self):
        img = np.random.default_rng(0).integers(0, 256, (7, 5, 3), dtype=np.uint8)
        self.assertTrue((_decodificar_png(comp.png(img)) == img).all())

    def test_png_quantizado(self):
        img = np.full((4, 4, 3), 0b10110111, np.uint8)
        self.assertTrue((_decodificar_png(comp.png(img, 3)) == 0b10110000).all())

    def test_redimensionar(self):
        img = np.zeros((1080, 1920, 3), np.uint8)
        img[:, 960:] = 255
        r = comp.redimensionar(img, 1280, 720)
        self.assertEqual(r.shape, (720, 1280, 3))
        self.assertEqual(int(r[0, 0, 0]), 0)
        self.assertEqual(int(r[0, -1, 0]), 255)

    def test_escala_de_coordenadas(self):
        with mock.patch.object(comp, "tamanho_tela", return_value=(1920, 1080)):
            t = comp.Tela()
        self.assertEqual((t.w, t.h), (1280, 720))
        self.assertEqual(t.real((640, 360)), (960, 540))
        self.assertEqual(t.real((5000, -3)), (1919, 0))

    def test_atalhos(self):
        self.assertEqual(comp._combo("ctrl+s"), [0x11, ord("S")])
        self.assertEqual(comp._combo("Return"), [0x0D])
        for proibido in ("super+l", "win+L", "ctrl+shift+Escape"):
            with self.assertRaises(PermissionError):
                comp._combo(proibido)
        with self.assertRaises(ValueError):
            comp._combo("tecla_que_nao_existe")


def _uso(id_, nome, entrada=None, conjunto="computer"):
    return NS(type="tool_use", id=id_, name=nome, input=entrada or {}, toolset_name=conjunto)


def _resp(*blocos, stop="tool_use"):
    return NS(stop_reason=stop, content=list(blocos))


class TestComputadorAgente(unittest.TestCase):
    def setUp(self):
        self.pedidos = []
        p = [mock.patch.object(comp, "tamanho_tela", return_value=(1920, 1080)),
             mock.patch.object(comp.Tela, "captura", return_value={"type": "image", "source": "x"}),
             mock.patch.object(comp, "cursor", return_value=(500, 500)),
             mock.patch.object(comp, "_verificar_parada")]
        for x in p:
            x.start()
            self.addCleanup(x.stop)

    def _rodar(self, respostas, confirmar=lambda a: False, acoes=None):
        fila = list(respostas)

        def criar(**kw):
            # copia a lista: o agente continua anexando mensagens depois desta chamada
            self.pedidos.append(dict(kw, messages=list(kw["messages"])))
            return fila.pop(0)
        with mock.patch.object(comp.aegis_claude, "criar_mensagem", side_effect=criar), \
             mock.patch.object(comp, "executar_acao", side_effect=acoes or comp.executar_acao):
            return comp.executar_tarefa("abre o bloco de notas", log=lambda *_: None, confirmar=confirmar)

    def test_ferramentas_e_resultado_da_captura(self):
        fala = self._rodar([_resp(_uso("t1", "screenshot")),
                            _resp(NS(type="text", text="Pronto, senhor."), stop="end_turn")])
        self.assertEqual(fala, "Pronto, senhor.")
        self.assertEqual(self.pedidos[0]["tools"][0], {"type": "computer_toolset_20260801"})
        res = self.pedidos[1]["messages"][-1]["content"][0]
        self.assertEqual(res["toolset_name"], "computer")
        self.assertEqual(res["tool_use_id"], "t1")
        self.assertEqual(res["content"][0]["type"], "image")

    def test_falha_no_lote_pula_o_resto(self):
        def acoes(nome, entrada, tela):
            if nome == "left_click":
                raise RuntimeError("falhou")
            return [{"type": "text", "text": "OK"}]
        self._rodar([_resp(_uso("a", "left_click", {"coordinate": [1, 1]}), _uso("b", "type", {"text": "oi"})),
                     _resp(NS(type="text", text="ok"), stop="end_turn")], acoes=acoes)
        a, b = self.pedidos[1]["messages"][-1]["content"]
        self.assertTrue(a["is_error"])
        self.assertTrue(b["is_error"])
        self.assertEqual(b["content"], "Not executed: an earlier computer action in this turn failed.")
        self.assertEqual(b["toolset_name"], "computer")

    def test_confirmacao_negada(self):
        pedidos_confirmacao = []
        self._rodar([_resp(_uso("c", "pedir_confirmacao", {"acao": "enviar o e-mail"}, conjunto=None)),
                     _resp(NS(type="text", text="Cancelado."), stop="end_turn")],
                    confirmar=lambda a: pedidos_confirmacao.append(a) or False)
        res = self.pedidos[1]["messages"][-1]["content"][0]
        self.assertEqual(res["content"], "negado")
        self.assertNotIn("toolset_name", res)
        self.assertEqual(pedidos_confirmacao, ["enviar o e-mail"])

    def test_parada_interrompe(self):
        with mock.patch.object(comp, "_verificar_parada", side_effect=comp.Abortado("ESC")):
            fala = self._rodar([])
        self.assertIn("interrompida", fala)

    def test_avisa_interface(self):
        estados = []
        with mock.patch.object(comp, "AO_MUDAR", estados.append):
            self._rodar([_resp(NS(type="text", text="ok"), stop="end_turn")])
        self.assertEqual(estados, [True, False])


class TestSchemaClaude(unittest.TestCase):
    def test_ferramentas_novas(self):
        nomes_claude = {t["name"] for t in aegis_agente.SCHEMA_CLAUDE}
        nomes_local = {t["function"]["name"] for t in aegis_agente.SCHEMA_FERRAMENTAS}
        for n in ("tocar_no_navegador", "controlar_musica", "usar_computador"):
            self.assertIn(n, nomes_claude)
            self.assertIn(n, aegis_agente.FERRAMENTAS)
        self.assertNotIn("usar_computador", nomes_local)  # o modelo local não vê a tela
        for t in aegis_agente.SCHEMA_CLAUDE:
            self.assertFalse(t["input_schema"]["additionalProperties"])


if __name__ == "__main__":
    unittest.main()


class TestClientIdSpotify(unittest.TestCase):
    def test_le_variavel_de_usuario_quando_falta_no_processo(self):
        import aegis_spotify
        with mock.patch.dict(os.environ, {"AEGIS_SPOTIFY_CLIENT_ID": ""}), \
             mock.patch("winreg.QueryValueEx", return_value=("abc123", 1)), \
             mock.patch("winreg.OpenKey", mock.mock_open()):
            self.assertEqual(aegis_spotify._variavel_usuario("AEGIS_SPOTIFY_CLIENT_ID"), "abc123")

    def test_processo_tem_prioridade(self):
        import aegis_spotify
        with mock.patch.dict(os.environ, {"AEGIS_SPOTIFY_CLIENT_ID": "do-processo"}):
            self.assertEqual(aegis_spotify._variavel_usuario("AEGIS_SPOTIFY_CLIENT_ID"), "do-processo")


class TestCurtidasSpotify(unittest.TestCase):
    def setUp(self):
        import aegis_spotify
        self.s = aegis_spotify
        self.tok = {"scope": "user-read-playback-state user-modify-playback-state user-library-read",
                    "refresh_token": "x", "access_token": "y", "expira_em": 9e12}

    def test_reconhece_pedidos(self):
        for f in ("minhas curtidas", "músicas que eu curti", "minhas favoritas", "Liked Songs"):
            self.assertTrue(self.s.eh_curtidas(f), f)
        for f in ("numb do linkin park", "evidências", "curtindo a vida"):
            self.assertFalse(self.s.eh_curtidas(f), f)
        self.assertTrue(self.s.pede_aleatorio("minhas curtidas no aleatório"))
        self.assertTrue(self.s.pede_aleatorio("curtidas embaralhadas"))
        self.assertFalse(self.s.pede_aleatorio("minhas curtidas"))

    def test_sem_permissao_pede_novo_login(self):
        sem = dict(self.tok, scope="user-read-playback-state user-modify-playback-state")
        with mock.patch.object(self.s, "_ler_token", return_value=sem), mock.patch.object(self.s, "_api") as api:
            with self.assertRaises(self.s.ErroSpotify) as ctx:
                self.s.tocar_curtidas()
        api.assert_not_called()
        self.assertIn("login", str(ctx.exception))

    def _paginas(self, total):
        def api(metodo, caminho, corpo=None, consulta=None):
            if caminho == "/me/tracks":
                ini = consulta["offset"]
                itens = [{"track": {"uri": f"spotify:track:{n}"}} for n in range(ini, min(ini + 50, total))]
                return {"items": itens, "next": "mais" if ini + 50 < total else None}
            return None
        return api

    def test_em_ordem_toca_as_mais_recentes(self):
        api = mock.Mock(side_effect=self._paginas(120))
        with mock.patch.object(self.s, "_ler_token", return_value=self.tok), \
             mock.patch.object(self.s, "_api", api), mock.patch.object(self.s, "_dispositivo", return_value="pc"):
            res = self.s.tocar_curtidas()
        play = [c for c in api.call_args_list if c.args[1] == "/me/player/play"][0]
        self.assertEqual(play.args[2]["uris"][:2], ["spotify:track:0", "spotify:track:1"])
        self.assertEqual(len(play.args[2]["uris"]), 50)  # só a primeira página
        self.assertEqual(play.args[3], {"device_id": "pc"})
        self.assertIn("mais recentes", res)

    def test_aleatorio_busca_mais_e_embaralha(self):
        api = mock.Mock(side_effect=self._paginas(120))
        with mock.patch.object(self.s, "_ler_token", return_value=self.tok), \
             mock.patch.object(self.s, "_api", api), mock.patch.object(self.s, "_dispositivo", return_value="pc"), \
             mock.patch("random.shuffle", side_effect=lambda l: l.reverse()):
            res = self.s.tocar_curtidas(aleatorio=True)
        uris = [c for c in api.call_args_list if c.args[1] == "/me/player/play"][0].args[2]["uris"]
        self.assertEqual(len(uris), 120)                 # parou quando acabaram as páginas
        self.assertEqual(uris[0], "spotify:track:119")   # embaralhado
        self.assertIn("aleatória", res)

    def test_lista_vazia(self):
        with mock.patch.object(self.s, "_ler_token", return_value=self.tok), \
             mock.patch.object(self.s, "_api", side_effect=self._paginas(0)):
            self.assertIn("vazia", self.s.tocar_curtidas())

    def test_acao_tocar_musica_desvia_para_curtidas(self):
        import aegis_acoes
        with mock.patch.object(aegis_acoes.aegis_spotify, "configurado", return_value=True), \
             mock.patch.object(aegis_acoes.aegis_spotify, "tocar_curtidas", return_value="ok") as cur, \
             mock.patch.object(aegis_acoes.aegis_spotify, "tocar") as tocar:
            aegis_acoes.tocar_musica("minhas curtidas no aleatório", log=lambda *_: None)
        cur.assert_called_once_with(True)
        tocar.assert_not_called()


class TestLocalTokenSpotify(unittest.TestCase):
    def test_token_fora_do_appdata(self):
        import aegis_spotify
        self.assertNotIn("appdata", aegis_spotify.ARQ_TOKEN.lower())

    def test_migra_token_antigo_uma_vez(self):
        import json, shutil, tempfile, aegis_spotify as s
        tmp = tempfile.mkdtemp()
        try:
            antigo = os.path.join(tmp, "antigo.json")
            with open(antigo, "w", encoding="utf-8") as f:
                json.dump({"refresh_token": "r"}, f)
            novo = os.path.join(tmp, "novo", "spotify_token.json")
            with mock.patch.object(s, "_ARQ_ANTIGO", antigo), mock.patch.object(s, "ARQ_TOKEN", novo), \
                 mock.patch.object(s, "PASTA", os.path.dirname(novo)):
                s._migrar_token()
                with open(novo, encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["refresh_token"], "r")
                with open(antigo, "w", encoding="utf-8") as f:
                    json.dump({"refresh_token": "outro"}, f)
                s._migrar_token()  # já existe: não sobrescreve
                with open(novo, encoding="utf-8") as f:
                    self.assertEqual(json.load(f)["refresh_token"], "r")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
