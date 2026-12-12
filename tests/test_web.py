"""
Testes da interface web e do núcleo — sem microfone, sem janela, sem API.

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import os as _os, tempfile as _tempfile
_os.environ.setdefault("AEGIS_CONFIG_DIR", _tempfile.mkdtemp(prefix="aegis-teste-"))  # nunca toca a config real

import os
import sys
import queue
import unittest
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import aegis_web
import aegis_nucleo


class TestServidorWeb(unittest.TestCase):
    def setUp(self):
        aegis_web.ponte.nucleo = None
        self.cliente = TestClient(aegis_web.app)
        self.cliente.__enter__()

    def tearDown(self):
        self.cliente.__exit__(None, None, None)

    def test_pagina_e_arquivos(self):
        self.assertEqual(self.cliente.get("/").status_code, 200)
        for arq in ("app.js", "orbe.js", "estilo.css", "vendor/three.module.js", "vendor/three.core.js"):
            self.assertEqual(self.cliente.get(f"/static/{arq}").status_code, 200, arq)

    def test_documentacao_automatica_desligada(self):
        self.assertEqual(self.cliente.get("/docs").status_code, 404)
        self.assertEqual(self.cliente.get("/openapi.json").status_code, 404)

    def test_websocket_com_token_recebe_estado_inicial(self):
        with self.cliente.websocket_connect(f"/ws?token={aegis_web.TOKEN}") as ws:
            ev = ws.receive_json()
        self.assertEqual(ev["tipo"], "inicial")
        self.assertIn(ev["motor"]["nome"], ("Claude", "Ollama"))

    def test_websocket_sem_token_e_recusado(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.cliente.websocket_connect("/ws?token=errado") as ws:
                ws.receive_json()

    def test_websocket_de_outro_site_e_recusado(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.cliente.websocket_connect(f"/ws?token={aegis_web.TOKEN}",
                                                headers={"origin": "https://site-malicioso.com"}) as ws:
                ws.receive_json()

    def test_comandos_chegam_ao_nucleo(self):
        falso = mock.MagicMock()
        aegis_web.ponte.nucleo = falso
        aegis_web._tratar_comando({"acao": "ouvir"})
        aegis_web._tratar_comando({"acao": "texto", "texto": "x" * 2000})
        falso.forcar_escuta.assert_called_once()
        self.assertEqual(len(falso.comando_texto.call_args.args[0]), 500)  # limite de tamanho
        aegis_web._tratar_comando({"acao": "parar_agente"})
        falso.parar_agente.assert_called_once()

    def test_historico_guarda_conversa(self):
        aegis_web.ponte.historico.clear()
        aegis_web.ponte.emitir({"tipo": "fala", "texto": "Olá, senhor."})
        aegis_web.ponte.emitir({"tipo": "nivel", "valor": 0.3})  # volume não vai pro histórico
        self.assertEqual([e["tipo"] for e in aegis_web.ponte.historico], ["fala"])


class TestNucleo(unittest.TestCase):
    def setUp(self):
        self.eventos = []
        self.n = aegis_nucleo.Nucleo(self.eventos.append)

    def test_responder_emite_voce_pensando_e_fala(self):
        with mock.patch.object(aegis_nucleo.aegis_nlu, "processar", return_value="Pronto, senhor."), \
             mock.patch.object(self.n, "_falar_bloqueante") as falar:
            fala = self.n._responder("status do pc")
        self.assertEqual(fala, "Pronto, senhor.")
        tipos = [(e["tipo"], e.get("estado") or e.get("texto")) for e in self.eventos if e["tipo"] != "log"]
        self.assertEqual(tipos[:2], [("voce", "status do pc"), ("status", "pensando")])
        falar.assert_called_once_with("Pronto, senhor.")

    def test_erro_no_cerebro_nao_derruba(self):
        with mock.patch.object(aegis_nucleo.aegis_nlu, "processar", side_effect=RuntimeError("x")), \
             mock.patch.object(self.n, "_falar_bloqueante"):
            fala = self.n._responder("algo")
        self.assertIn("erro", fala)

    def test_comando_digitado_nao_se_perde_ao_dormir(self):
        self.n.pedidos.put(("forcar",))
        self.n.pedidos.put(("texto", "abre o chrome"))
        self.n._voltar_a_dormir(mock.MagicMock())
        self.assertEqual(self.n.pedidos.get_nowait(), ("texto", "abre o chrome"))

    def test_nivel_do_microfone_limitado(self):
        import numpy as np
        alto = (np.ones(1600, dtype=np.int16) * 30000).tobytes()
        self.n._ultimo_nivel = 0
        self.n._publicar_nivel(alto)
        niveis = [e["valor"] for e in self.eventos if e["tipo"] == "nivel"]
        self.assertEqual(niveis, [1.0])

    def test_texto_vazio_ignorado(self):
        self.n.comando_texto("   ")
        self.assertRaises(queue.Empty, self.n.pedidos.get_nowait)


if __name__ == "__main__":
    unittest.main()
