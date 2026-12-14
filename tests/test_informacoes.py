"""v3.3: ações de rotina de clima, notícias e sugestão (sem rede nos testes)."""
import json
import os
import random
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AEGIS_CONFIG_DIR", tempfile.mkdtemp(prefix="aegis-cfg-"))

import aegis_config  # noqa: E402
import aegis_informacoes as inf  # noqa: E402
import aegis_rotinas  # noqa: E402

GEO = {"results": [
    {"name": "São José dos Campos", "admin1": "São Paulo", "latitude": -23.2, "longitude": -45.9},
    {"name": "São José", "admin1": "Santa Catarina", "latitude": -27.6, "longitude": -48.6}]}
PREV = {"current": {"temperature_2m": 32.9, "apparent_temperature": 37.0, "weather_code": 0},
        "daily": {"temperature_2m_max": [33.0], "temperature_2m_min": [25.0],
                  "precipitation_probability_max": [90]}}
RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Assista aos telejornais da TV Verdes Mares</title></item>
<item><title>  Senado aprova   projeto X. </title></item>
<item><title>Outra notícia</title></item></channel></rss>"""


def falso_baixar(url):
    if "geocoding" in url:
        return json.dumps(GEO).encode()
    if "forecast" in url:
        return json.dumps(PREV).encode()
    return RSS.encode()


class Base(unittest.TestCase):
    def setUp(self):
        inf._cache.clear()
        inf._recentes.clear()
        p = mock.patch.object(inf, "_baixar", side_effect=falso_baixar)
        self.baixar = p.start()
        self.addCleanup(p.stop)


class TestClima(Base):
    def test_escolhe_estado_certo(self):
        for entrada in ("São José, Santa Catarina", "São José SC", "são josé - sc"):
            self.assertEqual(inf.localizar(entrada)[1], "Santa Catarina", entrada)

    def test_frase(self):
        f = inf.falar_clima("São José, SC")
        self.assertIn("Em São José, agora faz 33 graus, céu limpo, com sensação de 37", f)
        self.assertIn("Máxima de 33 e mínima de 25, com 90% de chance de chuva", f)

    def test_cache_evita_nova_consulta(self):
        inf.falar_clima("São José, SC")
        n = self.baixar.call_count
        inf.falar_clima("São José, SC")
        self.assertEqual(self.baixar.call_count, n)

    def test_sem_internet(self):
        self.baixar.side_effect = OSError("rede")
        self.assertIn("sem internet", inf.falar_clima("São José"))

    def test_cidade_inexistente(self):
        self.baixar.side_effect = lambda u: b'{"results": []}'
        self.assertIn("não achei a cidade", inf.falar_clima("Xyzabc"))


class TestNoticias(Base):
    def test_pula_assista_e_nao_repete(self):
        f = inf.falar_noticias()
        self.assertNotIn("Assista", f)
        self.assertIn("Na política: Senado aprova projeto X.", f)
        # a mesma manchete em outras seções não se repete: vem a seguinte
        self.assertIn("Na economia: Outra notícia.", f)
        self.assertEqual(f.count("Senado"), 1)

    def test_fora_do_ar(self):
        self.baixar.side_effect = OSError("rede")
        self.assertIn("Não consegui buscar as notícias", inf.falar_noticias())


class TestCompactado(unittest.TestCase):
    def test_gzip_inesperado(self):
        import gzip
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = gzip.compress(RSS.encode())
        with mock.patch("urllib.request.urlopen", return_value=resp):
            self.assertIn("Senado aprova projeto X", inf._manchetes_rss(inf._baixar("https://exemplo")))


class TestSugestao(Base):
    def test_combina_com_hora_e_clima(self):
        manha = datetime(2026, 12, 12, 9)
        quente_chuva = {"temp": 33, "chuva": 90, "codigo": 0}
        permitidas = inf._SUGESTOES["manha"] + inf._SUGESTOES["calor"] + inf._SUGESTOES["chuva"]
        for _ in range(20):
            self.assertIn(inf.sugestao(manha, quente_chuva), permitidas)

    def test_nao_repete_as_ultimas(self):
        noite = datetime(2026, 12, 12, 21)
        vistas = [inf.sugestao(noite, None, random.Random(i)) for i in range(4)]
        self.assertEqual(len(set(vistas[:3])), 3)
        self.assertEqual(len(set(vistas[1:4])), 3)

    def test_sem_internet_ainda_sugere(self):
        self.baixar.side_effect = OSError("rede")
        self.assertTrue(inf.falar_sugestao("São José").startswith("Sugestão: "))


class TestRotina(Base):
    def test_falas_na_ordem(self):
        r = aegis_config.Rotina(id="bv", nome="Boas vindas", frases=["bom dia"], acoes=[
            {"tipo": "falar", "texto": "Boas vindas, senhor."},
            {"tipo": "clima", "termo": "São José, SC"},
            {"tipo": "noticias"}, {"tipo": "sugestao"}])
        fala = aegis_rotinas.executar(r, log=lambda *_: None, cfg=aegis_config.Config())
        i = [fala.index(x) for x in ("Boas vindas", "Em São José", "principais notícias", "Sugestão:")]
        self.assertEqual(i, sorted(i))

    def test_clima_exige_cidade(self):
        with self.assertRaises(Exception):
            aegis_config.Acao(tipo="clima", termo="")

    def test_catalogo(self):
        tipos = {a["tipo"]: a for a in aegis_config.CATALOGO_ACOES}
        self.assertEqual(tipos["clima"]["campo"], "cidade")
        self.assertIn("noticias", tipos)
        self.assertIn("sugestao", tipos)

    def test_bloquear_tela(self):
        """A ação chama o bloqueio do Windows (Win+L) e não exige nenhum campo."""
        import aegis_acoes
        self.assertEqual({a["tipo"]: a for a in aegis_config.CATALOGO_ACOES}["bloquear_tela"]["campo"], "")
        r = aegis_config.Rotina(id="dormir", nome="Hora de dormir", frases=["hora de dormir"], acoes=[
            {"tipo": "falar", "texto": "Boa noite, senhor."}, {"tipo": "bloquear_tela"}])
        user32 = mock.Mock()
        user32.LockWorkStation.return_value = 1
        with mock.patch("ctypes.windll", mock.Mock(user32=user32)):
            fala = aegis_rotinas.executar(r, log=lambda *_: None, cfg=aegis_config.Config())
            self.assertEqual(aegis_acoes.bloquear_tela(), "Tela bloqueada.")
        self.assertEqual(user32.LockWorkStation.call_count, 2)
        self.assertEqual(fala, "Boa noite, senhor.")      # o bloqueio não vira fala
        user32.LockWorkStation.return_value = 0               # o Windows recusou
        with mock.patch("ctypes.windll", mock.Mock(user32=user32)):
            with self.assertRaises(OSError):
                aegis_acoes.bloquear_tela()


if __name__ == "__main__":
    unittest.main()
