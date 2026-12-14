"""
Testes do Painel de configuração (v3.2): configuração, rotinas, tarefas, ativação e API.
Nada aqui toca microfone, Spotify, programas reais ou a configuração do usuário.

    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""
import os as _os, tempfile as _tempfile
_os.environ.setdefault("AEGIS_CONFIG_DIR", _tempfile.mkdtemp(prefix="aegis-teste-"))  # nunca toca a config real

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

import aegis_config
import aegis_rotinas
import aegis_tarefas


class PastaTemporaria(unittest.TestCase):
    """Cada teste usa uma pasta de configuração própria e vazia."""

    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="aegis-cfg-")
        self._antes = (aegis_config.PASTA, aegis_config.ARQUIVO)
        aegis_config.PASTA = self.pasta
        aegis_config.ARQUIVO = os.path.join(self.pasta, "aegis.json")
        aegis_config._cache.update(cfg=None, mtime=None)
        aegis_config.AVISOS.clear()
        # estes testes são de rotinas: sem os modos de exemplo (v3.4), que usam "modo jogo"
        self._sem_modos = mock.patch.object(aegis_config, "modos_padrao", lambda *a: [])
        self._sem_modos.start()

    def tearDown(self):
        self._sem_modos.stop()
        aegis_config.PASTA, aegis_config.ARQUIVO = self._antes
        aegis_config._cache.update(cfg=None, mtime=None)
        aegis_config.AVISOS.clear()
        shutil.rmtree(self.pasta, ignore_errors=True)

    @staticmethod
    def rotina(**kw):
        base = {"id": "modo-jogo", "nome": "Modo jogo", "ativa": True, "frases": ["modo jogo"],
                "acoes": [{"tipo": "falar", "texto": "Bom jogo."}]}
        base.update(kw)
        return base


# ---------------------------------------------------------------- configuração
class TestConfig(PastaTemporaria):
    def test_cria_padrao_na_primeira_vez(self):
        cfg = aegis_config.obter()
        self.assertTrue(os.path.exists(aegis_config.ARQUIVO))
        self.assertIn("sócrates", cfg.ativacao.palavras)
        self.assertEqual(cfg.voz.voz, "pt-BR-AntonioNeural")
        self.assertTrue(all(not r.ativa for r in cfg.rotinas), "exemplos começam desligados")

    def test_salvar_e_reler(self):
        aegis_config.atualizar_secao("voz", {"voz": "pt-BR-FranciscaNeural", "velocidade": 10, "sensibilidade": 500})
        aegis_config._cache.update(cfg=None, mtime=None)  # força leitura do disco
        self.assertEqual(aegis_config.obter().voz.velocidade, 10)

    def test_gravacao_guarda_backup(self):
        aegis_config.obter()
        aegis_config.atualizar_secao("agente", {"motor": "ollama", "esforco": "low", "computador": True, "max_turnos": 25})
        self.assertTrue(os.path.exists(aegis_config.ARQUIVO + ".bak"))
        self.assertFalse(os.path.exists(aegis_config.ARQUIVO + ".tmp"))

    def test_arquivo_corrompido_usa_backup(self):
        aegis_config.obter()
        aegis_config.atualizar_secao("voz", {"voz": "pt-BR-AntonioNeural", "velocidade": 20, "sensibilidade": 350})
        aegis_config.atualizar_secao("voz", {"voz": "pt-BR-AntonioNeural", "velocidade": 30, "sensibilidade": 350})
        with open(aegis_config.ARQUIVO, "w", encoding="utf-8") as f:
            f.write("{ quebrado")
        aegis_config._cache.update(cfg=None, mtime=None)
        cfg = aegis_config.obter()
        self.assertEqual(cfg.voz.velocidade, 20)  # versão anterior, do .bak
        self.assertTrue(aegis_config.AVISOS)

    def test_corrompido_sem_backup_usa_padrao(self):
        os.makedirs(self.pasta, exist_ok=True)
        with open(aegis_config.ARQUIVO, "w", encoding="utf-8") as f:
            json.dump({"versao": 1, "voz": {"velocidade": 999}}, f)
        cfg = aegis_config.obter()
        self.assertEqual(cfg.voz.velocidade, 0)

    def test_valor_invalido_nao_grava(self):
        aegis_config.obter()
        with open(aegis_config.ARQUIVO, encoding="utf-8") as f:
            antes = f.read()
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("voz", {"voz": "pt-BR-AntonioNeural", "velocidade": 500, "sensibilidade": 350})
        with open(aegis_config.ARQUIVO, encoding="utf-8") as f:
            self.assertEqual(f.read(), antes)

    def test_campo_desconhecido_rejeitado(self):
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("agente", {"motor": "auto", "comando_livre": "del C:\\"})

    def test_acao_fora_do_catalogo_rejeitada(self):
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("rotinas", [self.rotina(acoes=[{"tipo": "executar_comando", "texto": "x"}])])

    def test_site_precisa_https(self):
        for url in ("http://exemplo.com", "javascript:alert(1)", "file:///C:/x", "https://"):
            with self.assertRaises(aegis_config.ValidationError, msg=url):
                aegis_config.atualizar_secao("rotinas", [self.rotina(acoes=[{"tipo": "abrir_site", "url": url}])])
        aegis_config.atualizar_secao("rotinas", [self.rotina(acoes=[{"tipo": "abrir_site", "url": "https://github.com"}])])

    def test_programa_da_rotina_precisa_existir(self):
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("rotinas", [self.rotina(acoes=[{"tipo": "abrir_programa", "alvo": "inexistente"}])])
        aegis_config.atualizar_secao("rotinas", [self.rotina(acoes=[{"tipo": "abrir_programa", "alvo": "chrome"}])])

    def test_frase_repetida_entre_rotinas_ativas(self):
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("rotinas", [self.rotina(), self.rotina(id="outra", nome="Outra")])
        # se uma delas está pausada, pode
        aegis_config.atualizar_secao("rotinas", [self.rotina(), self.rotina(id="outra", nome="Outra", ativa=False)])

    def test_frases_normalizadas(self):
        cfg = aegis_config.atualizar_secao("rotinas", [self.rotina(frases=["Modo Jogo!", "modo jogo"])])
        self.assertEqual(cfg.rotinas[0].frases, ["modo jogo"])

    def test_tarefa_com_rotina_inexistente(self):
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("tarefas", [{"id": "t", "nome": "T", "rotina": "nao-existe",
                                                      "quando": {"tipo": "diario", "hora": "08:00"}}])

    def test_tarefa_horario_e_dias(self):
        ruins = [{"tipo": "diario", "hora": "25:00"}, {"tipo": "semanal", "hora": "08:00", "dias": []},
                 {"tipo": "semanal", "hora": "08:00", "dias": [7]}, {"tipo": "uma_vez", "hora": "08:00", "data": "31/12/2026"}]
        for q in ruins:
            with self.assertRaises(aegis_config.ValidationError, msg=q):
                aegis_config.atualizar_secao("tarefas", [{"id": "t", "nome": "T", "falar": "oi", "quando": q}])

    def test_programa_personalizado_so_exe_e_sem_conflito(self):
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("programas", [{"id": "x", "nome": "X", "caminho": "C:\\x.bat"}])
        with self.assertRaises(aegis_config.ValidationError):  # id de programa fixo
            aegis_config.atualizar_secao("programas", [{"id": "chrome", "nome": "Chrome", "caminho": "C:\\c.exe"}])

    def test_ativacao_precisa_de_uma_palavra(self):
        with self.assertRaises(aegis_config.ValidationError):
            aegis_config.atualizar_secao("ativacao", {"palavras": []})

    def test_secao_desconhecida(self):
        with self.assertRaises(KeyError):
            aegis_config.atualizar_secao("versao", 2)

    def test_observador_avisado(self):
        chamado = []
        aegis_config.ao_mudar(chamado.append)
        try:
            aegis_config.atualizar_secao("voz", {"voz": "pt-BR-AntonioNeural", "velocidade": 5, "sensibilidade": 350})
            self.assertEqual(chamado[-1].voz.velocidade, 5)
        finally:
            aegis_config._observadores.remove(chamado.append)

    def test_cache_evita_reler_disco(self):
        aegis_config.obter()
        with mock.patch.object(aegis_config, "_ler", side_effect=AssertionError("releu")):
            for _ in range(100):
                aegis_config.obter()

    def test_erros_legiveis(self):
        try:
            aegis_config.Config.model_validate({"voz": {"velocidade": 999}})
        except aegis_config.ValidationError as e:
            erros = aegis_config.erros_legiveis(e)
        self.assertEqual(erros[0]["campo"], "voz.velocidade")
        self.assertTrue(erros[0]["mensagem"])

    def test_gerar_id(self):
        self.assertEqual(aegis_config.gerar_id("Modo Música!"), "modo-musica")
        self.assertEqual(aegis_config.gerar_id("Modo jogo", ["modo-jogo"]), "modo-jogo-2")


# ---------------------------------------------------------------- rotinas
class TestRotinas(PastaTemporaria):
    def setUp(self):
        super().setUp()
        self.cfg = aegis_config.atualizar_secao("rotinas", [
            self.rotina(frases=["modo jogo", "hora de jogar"]),
            self.rotina(id="pausada", nome="Pausada", ativa=False, frases=["modo cinema"]),
        ])

    def test_casa_frase_exata_e_com_prefixos(self):
        for t in ("modo jogo", "Sócrates, modo jogo", "ativa o modo jogo", "executa modo jogo", "Hora de jogar!"):
            self.assertIsNotNone(aegis_rotinas.casar(t, self.cfg), t)

    def test_tolera_erro_de_transcricao(self):
        self.assertIsNotNone(aegis_rotinas.casar("modo jogos", self.cfg))

    def test_nao_casa_pedido_maior(self):
        for t in ("explica o que é o modo jogo do windows", "abre o chrome", "modo", ""):
            self.assertIsNone(aegis_rotinas.casar(t, self.cfg), t)

    def test_rotina_pausada_nao_casa(self):
        self.assertIsNone(aegis_rotinas.casar("modo cinema", self.cfg))

    def test_executa_em_ordem_e_continua_apos_falha(self):
        r = aegis_config.Rotina(id="r", nome="R", frases=["teste rotina"], acoes=[
            aegis_config.Acao(tipo="abrir_programa", alvo="chrome"),
            aegis_config.Acao(tipo="volume", valor=30),
            aegis_config.Acao(tipo="falar", texto="Pronto."),
        ])
        ordem = []
        with mock.patch("aegis_acoes.abrir_programa", side_effect=lambda a: ordem.append(("abrir", a)) or "ok"), \
             mock.patch("aegis_acoes.controlar_musica", side_effect=RuntimeError("sem spotify")):
            fala = aegis_rotinas.executar(r, log=lambda *_: None, cfg=self.cfg)
        self.assertEqual(ordem, [("abrir", "chrome")])
        self.assertIn("Pronto.", fala)
        self.assertIn("falhou", fala)

    def test_esperar_respeita_parada(self):
        a = aegis_config.Acao(tipo="esperar", segundos=30)
        t0 = time.time()
        aegis_rotinas.executar_acao(a, parar=lambda: True)
        self.assertLess(time.time() - t0, 1)

    def test_programa_personalizado_sem_shell(self):
        exe = os.path.join(self.pasta, "App.exe")
        open(exe, "wb").close()
        cfg = aegis_config.atualizar_secao("programas", [{"id": "app", "nome": "App", "caminho": exe}])
        with mock.patch("subprocess.Popen") as popen:
            res = aegis_rotinas.abrir_programa("app", cfg)
        self.assertIn("App", res)
        args, kw = popen.call_args
        self.assertEqual(args[0], [exe])
        self.assertFalse(kw.get("shell", False))

    def test_programa_personalizado_ausente(self):
        cfg = aegis_config.atualizar_secao("programas", [{"id": "app", "nome": "App", "caminho": "C:\\nao\\existe.exe"}])
        with mock.patch("subprocess.Popen") as popen:
            res = aegis_rotinas.abrir_programa("app", cfg)
        popen.assert_not_called()
        self.assertIn("Não encontrei", res)

    def test_fechar_personalizado_pelo_nome_do_exe(self):
        cfg = aegis_config.atualizar_secao("programas", [{"id": "app", "nome": "App", "caminho": "C:\\x\\Meu App.exe"}])
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)) as run:
            aegis_rotinas.fechar_programa("app", cfg)
        self.assertEqual(run.call_args[0][0], ["taskkill", "/F", "/IM", "Meu App.exe"])

    def test_nlu_prioriza_rotina(self):
        import aegis_nlu
        aegis_config.atualizar_secao("rotinas", [self.rotina(frases=["modo jogo"])])
        with mock.patch.object(aegis_rotinas, "executar", return_value="Bom jogo.") as ex:
            res = aegis_nlu.processar("modo jogo", lambda *_: None, lambda *_: None)
        ex.assert_called_once()
        self.assertEqual(res, "Bom jogo.")

    def test_nlu_abre_programa_cadastrado(self):
        import aegis_nlu
        exe = os.path.join(self.pasta, "Discord.exe")
        open(exe, "wb").close()
        aegis_config.atualizar_secao("programas", [{"id": "discord", "nome": "Discord", "caminho": exe}])
        with mock.patch("subprocess.Popen") as popen:
            aegis_nlu.processar("abre o discord", lambda *_: None, lambda *_: None)
        self.assertEqual(popen.call_args[0][0], [exe])


# ---------------------------------------------------------------- tarefas
class TestTarefas(PastaTemporaria):
    def tarefa(self, quando, **kw):
        base = {"id": "t", "nome": "T", "falar": "Água, senhor.", "quando": quando}
        base.update(kw)
        return aegis_config.atualizar_secao("tarefas", [base]).tarefas[0]

    def test_diario(self):
        t = self.tarefa({"tipo": "diario", "hora": "08:30"})
        self.assertTrue(aegis_tarefas.vence_agora(t, datetime(2026, 12, 14, 8, 30, 40)))
        self.assertFalse(aegis_tarefas.vence_agora(t, datetime(2026, 12, 14, 8, 31)))

    def test_semanal(self):
        t = self.tarefa({"tipo": "semanal", "hora": "08:30", "dias": [0, 4]})  # seg e sex
        self.assertTrue(aegis_tarefas.vence_agora(t, datetime(2026, 12, 14, 8, 30)))   # segunda
        self.assertFalse(aegis_tarefas.vence_agora(t, datetime(2026, 12, 15, 8, 30)))  # terça

    def test_uma_vez_dispara_e_desativa(self):
        self.tarefa({"tipo": "uma_vez", "hora": "09:00", "data": "2026-12-20"})
        disparos = []
        ag = aegis_tarefas.Agendador(disparos.append, relogio=lambda: datetime(2026, 12, 20, 9, 0, 5))
        ag.verificar()
        self.assertEqual(len(disparos), 1)
        self.assertFalse(aegis_config.obter().tarefas[0].ativa)

    def test_sem_disparo_duplo_no_mesmo_minuto(self):
        self.tarefa({"tipo": "diario", "hora": "08:30"})
        disparos = []
        hora = [datetime(2026, 12, 14, 8, 30, 0)]
        ag = aegis_tarefas.Agendador(disparos.append, relogio=lambda: hora[0])
        for s in (0, 15, 30, 45):
            hora[0] = datetime(2026, 12, 14, 8, 30, s)
            ag.verificar()
        self.assertEqual(len(disparos), 1)
        hora[0] = datetime(2026, 12, 15, 8, 30, 0)  # dia seguinte dispara de novo
        ag.verificar()
        self.assertEqual(len(disparos), 2)

    def test_nao_roda_atrasada(self):
        self.tarefa({"tipo": "diario", "hora": "08:30"})
        disparos = []
        ag = aegis_tarefas.Agendador(disparos.append, relogio=lambda: datetime(2026, 12, 14, 11, 0))
        ag.verificar()
        self.assertEqual(disparos, [])

    def test_pausada_nao_dispara(self):
        self.tarefa({"tipo": "diario", "hora": "08:30"}, ativa=False)
        disparos = []
        aegis_tarefas.Agendador(disparos.append, relogio=lambda: datetime(2026, 12, 14, 8, 30)).verificar()
        self.assertEqual(disparos, [])

    def test_proximo_disparo_e_descricao(self):
        t = self.tarefa({"tipo": "semanal", "hora": "08:30", "dias": [0]})
        p = aegis_tarefas.proximo_disparo(t, datetime(2026, 12, 15, 10, 0))  # terça
        self.assertEqual(p, datetime(2026, 12, 21, 8, 30))                   # próxima segunda
        self.assertEqual(aegis_tarefas.descrever(t), "seg às 08:30")
        u = self.tarefa({"tipo": "uma_vez", "hora": "09:00", "data": "2026-01-01"})
        self.assertIsNone(aegis_tarefas.proximo_disparo(u, datetime(2026, 12, 15)))

    def test_falha_ao_disparar_nao_derruba(self):
        self.tarefa({"tipo": "diario", "hora": "08:30"})
        ag = aegis_tarefas.Agendador(mock.Mock(side_effect=RuntimeError("x")), relogio=lambda: datetime(2026, 12, 14, 8, 30))
        ag.verificar()  # não lança

    def test_custo_da_checagem(self):
        """50 tarefas checadas 1000 vezes em bem menos de 1 s (o agendador roda a cada 15 s)."""
        aegis_config.atualizar_secao("tarefas", [
            {"id": f"t{i}", "nome": f"T{i}", "falar": "x", "quando": {"tipo": "semanal", "hora": "03:00", "dias": [6]}}
            for i in range(50)])
        ag = aegis_tarefas.Agendador(lambda t: None, relogio=lambda: datetime(2026, 12, 14, 8, 30))
        t0 = time.perf_counter()
        for _ in range(1000):
            ag.verificar()
        self.assertLess(time.perf_counter() - t0, 1.0)


# ---------------------------------------------------------------- núcleo
class TestNucleoConfig(PastaTemporaria):
    def setUp(self):
        super().setUp()
        import aegis_nucleo
        self.n = aegis_nucleo.Nucleo.__new__(aegis_nucleo.Nucleo)
        self.n.modelo_vosk = None

    def test_palavras_de_ativacao_da_config(self):
        aegis_config.atualizar_secao("ativacao", {"palavras": ["jarvis", "sócrates"]})
        self.assertTrue(self.n._tem_ativacao("ei jarvis"))
        self.assertTrue(self.n._tem_ativacao("socrates abre o chrome"))  # sem acento também
        self.assertFalse(self.n._tem_ativacao("jarvisson"))              # só palavra inteira
        self.assertFalse(self.n._tem_ativacao("bom dia"))

    def test_validar_ativacao(self):
        self.assertEqual(self.n.validar_ativacao("ok")[0], False)
        self.assertIsNone(self.n.validar_ativacao("jarvis")[0])  # reconhecedor ainda não carregado
        self.n.modelo_vosk = mock.Mock(vosk_model_find_word=lambda w: -1 if w == "xyzw" else 10)
        self.assertTrue(self.n.validar_ativacao("jarvis")[0])
        ok, msg = self.n.validar_ativacao("ei xyzw")
        self.assertFalse(ok)
        self.assertIn("xyzw", msg)

    def test_limiar_vem_da_sensibilidade(self):
        aegis_config.atualizar_secao("voz", {"voz": "pt-BR-AntonioNeural", "velocidade": 0, "sensibilidade": 900})
        self.n.ruido = 10
        self.assertEqual(self.n._limiar(), 900)


# ---------------------------------------------------------------- Claude
class TestFerramentasClaude(PastaTemporaria):
    def test_programas_cadastrados_e_agente_desligado(self):
        import aegis_agente
        aegis_config.atualizar_secao("programas", [{"id": "discord", "nome": "Discord", "caminho": "C:\\d\\Discord.exe"}])
        nomes = {t["name"]: t for t in aegis_agente.ferramentas_claude()}
        self.assertIn("discord", nomes["abrir_programa"]["input_schema"]["properties"]["nome_programa"]["enum"])
        self.assertIn("usar_computador", nomes)
        # o schema original não é alterado
        original = next(t for t in aegis_agente.SCHEMA_CLAUDE if t["name"] == "abrir_programa")
        self.assertNotIn("discord", original["input_schema"]["properties"]["nome_programa"]["enum"])
        aegis_config.atualizar_secao("agente", {"motor": "auto", "esforco": "low", "computador": False, "max_turnos": 25})
        self.assertNotIn("usar_computador", {t["name"] for t in aegis_agente.ferramentas_claude()})

    def test_motor_e_esforco_da_config_com_prioridade_do_ambiente(self):
        import aegis_claude
        aegis_config.atualizar_secao("agente", {"motor": "ollama", "esforco": "high", "computador": True, "max_turnos": 25})
        with mock.patch.object(aegis_claude, "MOTOR", ""), mock.patch.object(aegis_claude, "ESFORCO", ""):
            self.assertEqual(aegis_claude._motor(), "ollama")
            self.assertEqual(aegis_claude._esforco(), "high")
            self.assertFalse(aegis_claude.disponivel())
        with mock.patch.object(aegis_claude, "MOTOR", "claude"):
            self.assertEqual(aegis_claude._motor(), "claude")


# ---------------------------------------------------------------- API REST
class TestApiPainel(PastaTemporaria):
    def setUp(self):
        super().setUp()
        from starlette.testclient import TestClient
        import aegis_web
        self.web = aegis_web
        aegis_web.ponte.nucleo = None
        self.c = TestClient(aegis_web.app)
        self.h = {"X-Aegis-Token": aegis_web.TOKEN}

    def test_sem_token_401(self):
        self.assertEqual(self.c.get("/api/config").status_code, 401)
        self.assertEqual(self.c.get("/api/config", headers={"X-Aegis-Token": "errado"}).status_code, 401)

    def test_origem_estranha_403(self):
        r = self.c.put("/api/config/voz", headers={**self.h, "Origin": "https://site-malicioso.com"},
                       json={"voz": "pt-BR-AntonioNeural", "velocidade": 0, "sensibilidade": 350})
        self.assertEqual(r.status_code, 403)

    def test_ler_e_salvar(self):
        r = self.c.get("/api/config", headers=self.h)
        self.assertEqual(r.status_code, 200)
        self.assertIn("rotinas", r.json()["config"])
        r = self.c.put("/api/config/ativacao", headers=self.h, json={"palavras": ["jarvis"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(aegis_config.obter().ativacao.palavras, ["jarvis"])

    def test_salvar_invalido_422_legivel(self):
        r = self.c.put("/api/config/voz", headers=self.h, json={"voz": "x", "velocidade": 999, "sensibilidade": 350})
        self.assertEqual(r.status_code, 422)
        campos = {e["campo"] for e in r.json()["erros"]}
        self.assertTrue({"voz.voz", "voz.velocidade"} <= campos)

    def test_secao_desconhecida_404(self):
        self.assertEqual(self.c.put("/api/config/versao", headers=self.h, json=2).status_code, 404)

    def test_catalogo(self):
        r = self.c.get("/api/catalogo", headers=self.h).json()
        self.assertEqual({a["tipo"] for a in r["acoes"]}, set(aegis_config.TIPOS_ACAO))
        self.assertTrue(any(p["id"] == "chrome" for p in r["programas_fixos"]))

    def test_validar_programa(self):
        exe = os.path.join(self.pasta, "Teste.exe")
        open(exe, "wb").close()
        r = self.c.post("/api/programas/validar", headers=self.h, json={"caminho": f'"{exe}"'}).json()
        self.assertTrue(r["ok"])
        self.assertEqual(r["nome_sugerido"], "Teste")
        self.assertFalse(self.c.post("/api/programas/validar", headers=self.h, json={"caminho": "C:\\x.bat"}).json()["ok"])
        self.assertFalse(self.c.post("/api/programas/validar", headers=self.h, json={"caminho": "C:\\nao\\ha.exe"}).json()["ok"])

    def test_sem_nucleo_503_ao_testar(self):
        aegis_config.atualizar_secao("rotinas", [self.rotina()])
        self.assertEqual(self.c.post("/api/rotinas/modo-jogo/testar", headers=self.h).status_code, 503)

    def test_testar_rotina_vai_para_o_nucleo(self):
        aegis_config.atualizar_secao("rotinas", [self.rotina()])
        self.web.ponte.nucleo = mock.Mock()
        try:
            self.assertEqual(self.c.post("/api/rotinas/modo-jogo/testar", headers=self.h).status_code, 200)
            self.web.ponte.nucleo.testar_rotina.assert_called_once_with("modo-jogo")
            self.assertEqual(self.c.post("/api/rotinas/nao-existe/testar", headers=self.h).status_code, 404)
        finally:
            self.web.ponte.nucleo = None

    def test_proximos(self):
        aegis_config.atualizar_secao("tarefas", [{"id": "t", "nome": "T", "falar": "x",
                                                  "quando": {"tipo": "diario", "hora": "08:00"}}])
        r = self.c.get("/api/tarefas/proximos", headers=self.h).json()
        self.assertEqual(r["t"]["descricao"], "todo dia às 08:00")

    def test_painel_html_servido(self):
        r = self.c.get("/painel")
        self.assertEqual(r.status_code, 200)
        self.assertIn("painel.js", r.text)
        self.assertEqual(self.c.get("/static/vendor/tabler/icones.svg").status_code, 200)

    def test_sprite_sem_script(self):
        with open(os.path.join(RAIZ, "web", "vendor", "tabler", "icones.svg"), encoding="utf-8") as f:
            conteudo = f.read().lower()
        for proibido in ("<script", "onload", "javascript:", "href="):
            self.assertNotIn(proibido, conteudo)


if __name__ == "__main__":
    unittest.main()
