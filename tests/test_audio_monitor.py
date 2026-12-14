"""
Testes da escolha de microfone/saída e da aba Monitor (v3.3).
Nada aqui abre microfone ou toca som de verdade: os dispositivos são simulados.

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import os as _os, tempfile as _tempfile
_os.environ.setdefault("AEGIS_CONFIG_DIR", _tempfile.mkdtemp(prefix="aegis-teste-"))  # nunca toca a config real

import os
import sys
import unittest
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

import aegis_config
import aegis_dispositivos as disp
import aegis_sistema

APIS = [{"name": "MME"}, {"name": "Windows DirectSound"}, {"name": "Windows WASAPI"}]
DISPOSITIVOS = [
    {"name": "Mapeador de som da Microsoft - Input", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0},
    {"name": "Microfone (HD Pro Webcam C920 co", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Microfone (HD Pro Webcam C920 com fio)", "hostapi": 2, "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Microfone (Headset Gamer)", "hostapi": 2, "max_input_channels": 1, "max_output_channels": 0},
    {"name": "Alto-falantes (Realtek)", "hostapi": 2, "max_input_channels": 0, "max_output_channels": 2},
]


def simular_sd():
    return mock.patch.multiple(disp.sd, query_hostapis=mock.Mock(return_value=APIS),
                               query_devices=mock.Mock(return_value=DISPOSITIVOS))


class TestDispositivos(unittest.TestCase):
    def test_lista_so_entradas_wasapi_com_nome_completo(self):
        with simular_sd():
            self.assertEqual(disp._nomes_entrada(), ["Microfone (HD Pro Webcam C920 com fio)", "Microfone (Headset Gamer)"])

    def test_resolve_wasapi_com_conversao_de_taxa(self):
        with simular_sd(), mock.patch.object(disp.sd, "WasapiSettings", return_value="wasapi") as w:
            self.assertEqual(disp.resolver_entrada("Microfone (Headset Gamer)"), (3, "wasapi"))
        w.assert_called_once_with(auto_convert=True)

    def test_padrao_quando_vazio(self):
        self.assertEqual(disp.resolver_entrada(""), (None, None))

    def test_reserva_mme_com_nome_cortado(self):
        so_mme = [d for d in DISPOSITIVOS if d["hostapi"] == 0]
        with mock.patch.multiple(disp.sd, query_hostapis=mock.Mock(return_value=APIS),
                                 query_devices=mock.Mock(return_value=so_mme)):
            self.assertEqual(disp.resolver_entrada("Microfone (HD Pro Webcam C920 com fio)"), (1, None))

    def test_microfone_sumido_usa_padrao_e_avisa(self):
        with simular_sd(), mock.patch.object(disp.sd, "RawInputStream") as stream:
            _, aviso = disp.abrir_entrada("Microfone (Webcam desplugada)", lambda *a: None)
        self.assertIsNone(stream.call_args.kwargs["device"])
        self.assertIn("não encontrado", aviso)

    def test_falha_ao_abrir_cai_no_padrao(self):
        chamadas = []

        def falso(**kw):
            chamadas.append(kw.get("device"))
            if kw.get("device") is not None:
                raise OSError("ocupado")
            return "stream"

        with simular_sd(), mock.patch.object(disp.sd, "WasapiSettings"), \
             mock.patch.object(disp.sd, "RawInputStream", side_effect=falso):
            stream, aviso = disp.abrir_entrada("Microfone (Headset Gamer)", lambda *a: None)
        self.assertEqual(chamadas, [3, None])
        self.assertEqual(stream, "stream")
        self.assertIn("padrão do Windows", aviso)

    def test_abre_em_16khz_mono(self):
        with simular_sd(), mock.patch.object(disp.sd, "WasapiSettings"), \
             mock.patch.object(disp.sd, "RawInputStream") as stream:
            disp.abrir_entrada("Microfone (Headset Gamer)", lambda *a: None)
        kw = stream.call_args.kwargs
        self.assertEqual((kw["samplerate"], kw["channels"], kw["dtype"]), (16000, 1, "int16"))

    def test_aplicar_saida_pelo_nome(self):
        player = mock.Mock()
        with mock.patch.object(disp, "_vlc_saidas", return_value=[("{id-1}", "Alto-falantes (Realtek)"),
                                                                  ("{id-2}", "Fone (USB)")]):
            self.assertTrue(disp.aplicar_saida(player, "Fone (USB)"))
            player.audio_output_device_set.assert_called_once_with(None, "{id-2}")
            self.assertFalse(disp.aplicar_saida(player, "Não existe"))
        self.assertFalse(disp.aplicar_saida(mock.Mock(), ""))  # vazio = padrão: não mexe

    def test_teste_de_microfone_classifica_nivel(self):
        import numpy as np

        def gravar(nivel):
            def abrir(nome, cb):
                cb((np.ones(1600, dtype=np.int16) * nivel).tobytes(), 1600, None, None)
                return mock.MagicMock(), ""
            return abrir

        with mock.patch.object(disp, "abrir_entrada", gravar(10)), mock.patch("time.sleep"):
            self.assertFalse(disp.testar_entrada("x", 0)["ok"])
        with mock.patch.object(disp, "abrir_entrada", gravar(1500)), mock.patch("time.sleep"):
            self.assertIn("baixo", disp.testar_entrada("x", 0)["mensagem"])
        with mock.patch.object(disp, "abrir_entrada", gravar(12000)), mock.patch("time.sleep"):
            r = disp.testar_entrada("x", 0)
        self.assertTrue(r["ok"])
        self.assertIn("bem", r["mensagem"])


class TestConfigAudio(unittest.TestCase):
    def test_secao_audio_padrao_e_validacao(self):
        cfg = aegis_config.Config()
        self.assertEqual((cfg.audio.microfone, cfg.audio.saida), ("", ""))
        self.assertIn("audio", aegis_config.SECOES)
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.Config.model_validate({"audio": {"microfone": "x" * 200}})
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.Config.model_validate({"audio": {"volume": 3}})

    def test_config_antiga_sem_audio_continua_valida(self):
        cfg = aegis_config.Config.model_validate({"versao": 1, "voz": {"velocidade": 5}})
        self.assertEqual(cfg.audio.microfone, "")


class TestNucleoTrocaMicrofone(unittest.TestCase):
    def test_laco_sai_quando_microfone_muda(self):
        import aegis_nucleo
        n = aegis_nucleo.Nucleo.__new__(aegis_nucleo.Nucleo)
        n.encerrando = False
        n.modelo_vosk = None
        n.status = mock.Mock()
        n.log = mock.Mock()
        cfg = aegis_config.Config(audio=aegis_config.Audio(microfone="Microfone (Webcam)"))
        with mock.patch.object(aegis_nucleo.vosk, "KaldiRecognizer"), \
             mock.patch.object(aegis_config, "obter", return_value=cfg):
            n._laco_escuta("Microfone (Headset)")  # escolhido mudou: tem que voltar na hora
        self.assertIn("Trocando", n.log.call_args.args[0])

    def test_fala_usa_saida_escolhida(self):
        import aegis_nucleo
        n = aegis_nucleo.Nucleo.__new__(aegis_nucleo.Nucleo)
        n.status = n.emitir = n.log = mock.Mock()
        cfg = aegis_config.Config(audio=aegis_config.Audio(saida="Fone (USB)"))
        player = mock.Mock()
        player.get_state.return_value = aegis_nucleo.vlc.State.Ended
        with mock.patch.object(aegis_config, "obter", return_value=cfg), \
             mock.patch.object(aegis_nucleo.edge_tts, "Communicate"), mock.patch.object(aegis_nucleo.asyncio, "run"), \
             mock.patch.object(aegis_nucleo.vlc, "MediaPlayer", return_value=player), mock.patch("time.sleep"), \
             mock.patch.object(aegis_nucleo.aegis_dispositivos, "aplicar_saida") as aplicar:
            n._falar_bloqueante("oi")
            aplicar.assert_called_with(player, "Fone (USB)")
            n._falar_bloqueante("oi", saida_override="")  # teste da saída padrão, antes de salvar
            aplicar.assert_called_with(player, "")


class TestSistema(unittest.TestCase):
    def test_leitura_completa(self):
        saida = mock.Mock(stdout="NVIDIA GeForce RTX 4070 Ti SUPER, 41, 17, 3072, 16376\n")
        aegis_sistema._gpu_cache.update(t=0.0, dados=None)
        with mock.patch("subprocess.run", return_value=saida):
            d = aegis_sistema.ler()
        for chave in ("cpu", "ram", "ram_usada_gb", "ram_total_gb", "cpu_nucleos", "aegis_ram_mb"):
            self.assertIn(chave, d)
        self.assertEqual(d["gpu"]["uso"], 17.0)
        self.assertEqual(d["gpu"]["vram_total_gb"], 16.0)
        self.assertTrue(0 <= d["ram"] <= 100)

    def test_sem_nvidia(self):
        aegis_sistema._gpu_cache.update(t=0.0, dados=None)
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertIsNone(aegis_sistema.ler()["gpu"])

    def test_gpu_em_cache(self):
        aegis_sistema._gpu_cache.update(t=0.0, dados=None)
        with mock.patch.object(aegis_sistema, "ler_gpu", return_value={"uso": 1}) as gpu:
            for _ in range(20):
                aegis_sistema.ler()
        self.assertEqual(gpu.call_count, 1)  # várias janelas pedindo = 1 chamada ao nvidia-smi


class TestApiAudioMonitor(unittest.TestCase):
    def setUp(self):
        from starlette.testclient import TestClient
        import aegis_web
        self.web = aegis_web
        aegis_web.ponte.nucleo = None
        self.c = TestClient(aegis_web.app)
        self.h = {"X-Aegis-Token": aegis_web.TOKEN}

    def test_rotas_exigem_token(self):
        for metodo, rota in (("get", "/api/audio/dispositivos"), ("get", "/api/sistema"),
                             ("post", "/api/audio/testar_microfone")):
            self.assertEqual(getattr(self.c, metodo)(rota).status_code, 401, rota)

    def test_lista_dispositivos(self):
        with mock.patch.object(disp, "listar_entradas", return_value=["Mic A"]), \
             mock.patch.object(disp, "listar_saidas", return_value=["Saída B"]):
            r = self.c.get("/api/audio/dispositivos", headers=self.h).json()
        self.assertEqual(r, {"entradas": ["Mic A"], "saidas": ["Saída B"]})

    def test_testar_microfone(self):
        with mock.patch.object(disp, "testar_entrada", return_value={"ok": True, "mensagem": "Captando bem.", "pico": 0.4, "medio": 0.1}):
            r = self.c.post("/api/audio/testar_microfone", headers=self.h, json={"nome": "Mic A"}).json()
        self.assertTrue(r["ok"])
        with mock.patch.object(disp, "testar_entrada", side_effect=OSError("x")):
            r = self.c.post("/api/audio/testar_microfone", headers=self.h, json={"nome": "Mic A"}).json()
        self.assertFalse(r["ok"])

    def test_testar_saida_precisa_do_nucleo(self):
        self.assertEqual(self.c.post("/api/audio/testar_saida", headers=self.h, json={"nome": ""}).status_code, 503)
        self.web.ponte.nucleo = mock.Mock()
        try:
            self.assertEqual(self.c.post("/api/audio/testar_saida", headers=self.h, json={"nome": "Fone"}).status_code, 200)
            self.web.ponte.nucleo.exemplo_saida.assert_called_once_with("Fone")
        finally:
            self.web.ponte.nucleo = None

    def test_sistema(self):
        with mock.patch.object(aegis_sistema, "ler", return_value={"cpu": 10}):
            self.assertEqual(self.c.get("/api/sistema", headers=self.h).json(), {"cpu": 10})

    def test_salvar_audio(self):
        r = self.c.put("/api/config/audio", headers=self.h, json={"microfone": "Mic A", "saida": ""})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["config"]["audio"]["microfone"], "Mic A")




class TestJanelaUnica(unittest.TestCase):
    """v3.3: orbe e Painel na mesma janela (engrenagem alarga/estreita)."""

    def test_ajustar_largura(self):
        import aegis_web
        from unittest import mock
        api = aegis_web.ApiJanelas()
        api._normal = mock.Mock(width=aegis_web.TAMANHO_NORMAL[0])
        api._normal.native.WindowState = "Normal"
        api.ajustar_largura(True)
        api._normal.resize.assert_called_with(*aegis_web.TAMANHO_COM_PAINEL)
        api.ajustar_largura(False)
        api._normal.resize.assert_called_with(*aegis_web.TAMANHO_NORMAL)
        api._normal.resize.side_effect = RuntimeError("fechando")
        api.ajustar_largura(True)  # não propaga erro

    def test_maximizada_nao_muda_de_tamanho(self):
        """v3.4: a engrenagem não tira a janela da tela cheia (nem encolhe uma janela que o usuário alargou)."""
        import aegis_web
        from unittest import mock
        api = aegis_web.ApiJanelas()
        api._normal = mock.Mock(width=1920)
        api._normal.native.WindowState = "Normal"
        api._ao_maximizar()
        api.ajustar_largura(True)
        api.ajustar_largura(False)
        api._normal.resize.assert_not_called()
        api._normal.native.WindowState = "Maximized"     # evento perdido: confere o estado real
        api._ao_restaurar()
        api.ajustar_largura(False)
        api._normal.resize.assert_not_called()
        api._normal.native.WindowState = "Normal"       # restaurada, mas já larga: só o layout muda
        api.ajustar_largura(True)
        api.ajustar_largura(False)
        api._normal.resize.assert_not_called()

    def test_index_tem_painel_embutido(self):
        import os
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(raiz, "web", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="painel-embutido"', html)
        self.assertIn('class="lado-aegis"', html)

if __name__ == "__main__":
    unittest.main()
