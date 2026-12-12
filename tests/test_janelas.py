"""v3.3: rotina põe lado a lado as janelas dos programas que abriu."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AEGIS_CONFIG_DIR", tempfile.mkdtemp(prefix="aegis-cfg-"))

import aegis_config  # noqa: E402
import aegis_janelas  # noqa: E402
import aegis_rotinas  # noqa: E402

AREA = (0, 0, 1920, 1040)


def cfg_com_discord():
    c = aegis_config.Config().model_dump()
    c["programas"] = [{"id": "discord", "nome": "Discord", "caminho": "C:\\Windows\\notepad.exe"}]
    return aegis_config.Config.model_validate(c)


class TestGrade(unittest.TestCase):
    def test_duas_metades(self):
        self.assertEqual(aegis_janelas.grade(2, AREA), [(0, 0, 960, 1040), (960, 0, 960, 1040)])

    def test_tres_colunas_cobrem_tudo(self):
        r = aegis_janelas.grade(3, AREA)
        self.assertEqual(len(r), 3)
        self.assertEqual(r[-1][0] + r[-1][2], 1920)
        self.assertTrue(all(h == 1040 for *_, h in r))

    def test_quatro_em_2x2(self):
        r = aegis_janelas.grade(4, AREA)
        self.assertEqual(r, [(0, 0, 960, 520), (960, 0, 960, 520), (0, 520, 960, 520), (960, 520, 960, 520)])

    def test_cinco_ultima_linha_mais_larga(self):
        r = aegis_janelas.grade(5, AREA)
        self.assertEqual([x[2] for x in r[3:]], [960, 960])


class TestEscolher(unittest.TestCase):
    def j(self, hwnd, exe, w, h, mini=False):
        return {"hwnd": hwnd, "exe": exe, "titulo": "x", "w": w, "h": h, "minimizada": mini}

    def test_ignora_tela_de_carregamento(self):
        js = [self.j(1, "discord.exe", 300, 340)]
        self.assertIsNone(aegis_janelas.escolher(js, ("discord.exe",)))
        js.append(self.j(2, "discord.exe", 1200, 800))
        self.assertEqual(aegis_janelas.escolher(js, ("discord.exe",)), 2)

    def test_minimizada_vale(self):
        js = [self.j(3, "whatsapp.root.exe", 160, 28, mini=True)]
        self.assertEqual(aegis_janelas.escolher(js, ("whatsapp.root.exe", "whatsapp.exe")), 3)

    def test_outro_processo_nao(self):
        self.assertIsNone(aegis_janelas.escolher([self.j(4, "chrome.exe", 1200, 800)], ("discord.exe",)))


class TestProcessos(unittest.TestCase):
    def test_catalogo_personalizado_e_jogos(self):
        cfg = cfg_com_discord()
        self.assertIn("whatsapp.root.exe", aegis_janelas.processos_de("whatsapp", cfg))
        self.assertEqual(aegis_janelas.processos_de("discord", cfg), ("notepad.exe",))
        self.assertEqual(aegis_janelas.processos_de("valorant", cfg), ())
        self.assertEqual(aegis_janelas.processos_de("inexistente", cfg), ())


class TestOrganizar(unittest.TestCase):
    def test_posiciona_quando_acha_todas(self):
        janelas = [{"hwnd": 10, "exe": "a.exe", "titulo": "A", "w": 800, "h": 600, "minimizada": False},
                   {"hwnd": 20, "exe": "b.exe", "titulo": "B", "w": 800, "h": 600, "minimizada": True}]
        with mock.patch.object(aegis_janelas, "listar_janelas", return_value=janelas), \
             mock.patch.object(aegis_janelas, "_area_trabalho", return_value=AREA), \
             mock.patch.object(aegis_janelas, "_posicionar") as pos:
            n = aegis_janelas.organizar([("a", ("a.exe",)), ("b", ("b.exe",))], espera=0, log=lambda *_: None)
        self.assertEqual(n, 2)
        pos.assert_any_call(10, 0, 0, 960, 1040)
        pos.assert_any_call(20, 960, 0, 960, 1040)

    def test_uma_so_nao_mexe(self):
        janelas = [{"hwnd": 10, "exe": "a.exe", "titulo": "A", "w": 800, "h": 600, "minimizada": False}]
        logs = []
        with mock.patch.object(aegis_janelas, "listar_janelas", return_value=janelas), \
             mock.patch.object(aegis_janelas, "_posicionar") as pos:
            n = aegis_janelas.organizar([("a", ("a.exe",)), ("b", ("b.exe",))], espera=0, log=logs.append)
        self.assertEqual(n, 0)
        pos.assert_not_called()
        self.assertTrue(any("b" in l for l in logs))


class TestRotina(unittest.TestCase):
    def rotina(self, alvos, lado=True):
        return aegis_config.Rotina(id="r", nome="R", frases=["teste"], lado_a_lado=lado,
                                   acoes=[{"tipo": "abrir_programa", "alvo": a} for a in alvos])

    def rodar(self, rotina):
        cfg = cfg_com_discord()
        with mock.patch.object(aegis_rotinas, "abrir_programa", side_effect=lambda a, c=None: f"Abrindo o {a}."), \
             mock.patch.object(aegis_janelas, "organizar_em_segundo_plano") as org:
            aegis_rotinas.executar(rotina, log=lambda *_: None, cfg=cfg)
        return org

    def test_dois_programas_organiza(self):
        org = self.rodar(self.rotina(["discord", "whatsapp"]))
        grupos = org.call_args[0][0]
        self.assertEqual([g[0] for g in grupos], ["discord", "whatsapp"])

    def test_desligado_nao_organiza(self):
        self.rodar(self.rotina(["discord", "whatsapp"], lado=False)).assert_not_called()

    def test_jogo_nao_conta(self):
        self.rodar(self.rotina(["discord", "valorant"])).assert_not_called()

    def test_config_antiga_sem_campo(self):
        r = aegis_config.Rotina.model_validate({"id": "x", "nome": "X", "frases": ["ola senhor"],
                                                "acoes": [{"tipo": "falar", "texto": "oi"}]})
        self.assertTrue(r.lado_a_lado)


if __name__ == "__main__":
    unittest.main()
