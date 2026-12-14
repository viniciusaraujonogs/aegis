"""
aegis_nucleo.py — Núcleo do AEGIS sem interface gráfica

Tudo o que não é tela: microfone, palavra de ativação, transcrição, cérebro e fala.
Qualquer interface (Tk antiga, web nova) só precisa:
  1) passar uma função `emitir(evento: dict)`, que recebe os eventos abaixo;
  2) chamar iniciar(), forcar_escuta(), comando_texto(), parar_musica() e encerrar().

Eventos emitidos (sempre dicts com a chave "tipo"):
  {"tipo": "status", "estado": "iniciando" | "dormindo" | "ouvindo" | "pensando" | "falando"}
  {"tipo": "log",    "texto": str, "nivel": "info" | "ok" | "aviso" | "erro" | "sistema" | "detalhe"}
  {"tipo": "voce",   "texto": str}        # o que o usuário disse/digitou
  {"tipo": "fala",   "texto": str}        # o que o AEGIS vai falar
  {"tipo": "nivel",  "valor": 0.0..1.0}   # volume do microfone (~15x por segundo)

A emissão é chamada a partir de threads de trabalho: a interface é responsável
por levar o evento para a sua própria thread (fila, loop asyncio etc.).
"""
import os
import re
import time
import json
import glob
import site
import queue
import asyncio
import threading


def _registrar_dlls_nvidia():
    """Se cuBLAS/cuDNN vieram por pip (nvidia-cublas-cu12, nvidia-cudnn-cu12), registra as
    pastas 'bin' no Windows para o CTranslate2 achar as DLLs. Não faz nada se não existirem."""
    if os.name != "nt":
        return
    bases = list(site.getsitepackages()) + [site.getusersitepackages()]
    for base in bases:
        for pasta in glob.glob(os.path.join(base, "nvidia", "*", "bin")):
            try:
                os.add_dll_directory(pasta)
            except Exception:
                pass
            os.environ["PATH"] = pasta + os.pathsep + os.environ.get("PATH", "")


_registrar_dlls_nvidia()

import numpy as np

from faster_whisper import WhisperModel
import vosk
import edge_tts
import vlc

try:
    import winsound
except ImportError:  # fora do Windows
    winsound = None

import aegis_agente as motor
import aegis_acoes
import aegis_nlu
import aegis_audio
import aegis_ssl
import aegis_config
import aegis_dispositivos
import aegis_tarefas

aegis_ssl.preparar()  # downloads confiam também nos certificados do Windows

# ---------- Configurações ----------
VOSK_MODEL_PATH = "vosk-model-small-pt-0.3"
WAKE_WORDS = ["sócrates", "socrates", "so crates"]  # só o padrão inicial: as palavras vêm do Painel (config/aegis.json)
# Modelo de transcrição: o large-v3-turbo (pasta local, baixado e conferido por SHA-256)
# é bem mais preciso que o small. Se a pasta não existir, usa o small.
PASTA_TURBO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelos", "whisper-large-v3-turbo")
MODELO_WHISPER = os.getenv("AEGIS_WHISPER") or (
    PASTA_TURBO if os.path.exists(os.path.join(PASTA_TURBO, "VERIFICADO.txt")) else "small")
MODELO_WHISPER_CPU = "small"  # na CPU o turbo é lento demais; o small responde rápido
VOZ = "pt-BR-AntonioNeural"  # padrão inicial; a voz em uso vem do Painel
PROMPT_VOCAB = ("Sócrates, toca uma música no Spotify. Abre o Chrome e pesquisa no YouTube. "
                "Pausa, próxima música, volume. Fecha o WhatsApp. Status da GPU e da CPU. "
                "Abre o VS Code, Valorant, League of Legends, Cyberpunk. Claude, AEGIS.")
# Captura: mais folga no começo (não corta a 1ª sílaba) e nas pausas no meio da frase
CAPTURA = dict(espera_fala=6.0, silencio_fim=1.2, max_total=15.0, pre_roll=5)
# sensibilidade do microfone (RMS mínimo para considerar voz): ajustável no Painel > Voz
MAX_ENCADEADAS = 3      # máximo de respostas seguidas na conversa contínua
ALUCINACOES = ("amara.org", "legendas pela", "obrigado por assistir")
RMS_MAXIMO = 6000.0     # RMS que corresponde a nível 1.0 no visual


def aprovou(resposta):
    """'sim', 'pode', 'confirmo'... e nenhuma negação. Na dúvida, não."""
    if re.search(r"\b(nao|negativo|cancela|cancelar|para|pare|espera)\b", resposta):
        return False
    return bool(re.search(r"\b(sim|pode|confirmo|confirma|autorizo|claro|positivo|manda|vai)\b", resposta))



def _saudacao():
    """Fala de abertura, na voz da persona (Sócrates, a voz do AEGIS)."""
    from agente import persona
    return persona.SAUDACAO


class Nucleo:
    def __init__(self, emitir):
        self._emitir = emitir
        self.encerrando = False
        self.pronto = False
        self.estado = "iniciando"
        self.modelo_whisper = None
        self.modelo_vosk = None
        self.fila_audio = queue.Queue()   # blocos de áudio do microfone
        self.pedidos = queue.Queue()      # pedidos da interface para a thread de áudio
        self.ruido = 150.0                # estimativa do ruído de fundo (RMS)
        self._ultimo_nivel = 0.0

    # ==========================================================
    # EMISSÃO DE EVENTOS
    # ==========================================================
    def emitir(self, **evento):
        try:
            self._emitir(evento)
        except Exception as e:
            print(f"[NÚCLEO] erro ao emitir {evento.get('tipo')}: {e}")

    def log(self, texto, nivel="info"):
        self.emitir(tipo="log", texto=texto, nivel=nivel)

    def status(self, estado):
        self.estado = estado
        self.emitir(tipo="status", estado=estado)

    # ==========================================================
    # API PÚBLICA (pode ser chamada de qualquer thread)
    # ==========================================================
    def iniciar(self):
        threading.Thread(target=self._carregar_sistemas, daemon=True, name="aegis-audio").start()

    def forcar_escuta(self):
        self.pedidos.put(("forcar",))

    def comando_texto(self, texto):
        texto = (texto or "").strip()
        if texto:
            self.pedidos.put(("texto", texto))

    def parar_musica(self):
        res = aegis_acoes.parar_musica()
        self.log(res, "aviso")
        return res

    def falar(self, texto):
        self.pedidos.put(("falar", texto))

    def testar_rotina(self, rotina_id):
        self.pedidos.put(("rotina", rotina_id))

    def modo(self, acao, modo_id=""):
        """Painel: ativar/sair de um modo (roda na thread de áudio, com confirmação por voz)."""
        self.pedidos.put(("modo", acao, modo_id))

    def _executar_modo(self, acao, modo_id):
        import aegis_modos
        m = next((x for x in aegis_config.obter().modos if x.id == modo_id), None)
        if acao == "ativar" and not m:
            self.log(f"Modo '{modo_id}' não existe.", "aviso")
            return
        self.emitir(tipo="voce", texto=f"(modo) {m.nome if acao == 'ativar' else 'sair do modo'}")
        self.status("pensando")
        fala = aegis_modos.executar(acao, m, lambda x: self.log(x, "detalhe"))
        self._falar_bloqueante(fala)

    def exemplo_voz(self, voz):
        """voz: aegis_config.Voz (ainda não salva) para ouvir antes de salvar."""
        self.pedidos.put(("exemplo_voz", "Olá, senhor. Esta é a minha voz com essa configuração.", voz))

    def exemplo_saida(self, nome):
        self.pedidos.put(("exemplo_saida", "Teste de som, senhor. Esta é a saída escolhida.", nome))

    def _executar_rotina(self, rotina_id):
        import aegis_rotinas
        r = next((x for x in aegis_config.obter().rotinas if x.id == rotina_id), None)
        if not r:
            self.log(f"Rotina '{rotina_id}' não existe.", "aviso")
            return
        self.emitir(tipo="voce", texto=f"(rotina) {r.nome}")
        self.status("pensando")
        fala = aegis_rotinas.executar(r, lambda x: self.log(x, "detalhe"))
        self._falar_bloqueante(fala)

    def _executar_tarefa(self, tarefa_id):
        t = next((x for x in aegis_config.obter().tarefas if x.id == tarefa_id), None)
        if not t:
            return
        import aegis_modos
        avisos = aegis_modos.avisos()
        if avisos == "silenciosos":
            aegis_modos.registrar_pulada(t.nome)
            self.log(f"Tarefa agendada pulada pelo modo ativo: {t.nome}", "aviso")
            return
        self.log(f"Tarefa agendada: {t.nome}", "sistema")
        if t.falar and avisos == "discretos":
            # modo discreto: o lembrete aparece na tela, sem voz
            self.log(f"Lembrete: {t.falar}", "aviso")
            if t.rotina:
                self._executar_rotina(t.rotina)
            return
        if t.rotina:
            self._executar_rotina(t.rotina)
        if t.falar:
            self.emitir(tipo="voce", texto=f"(tarefa) {t.nome}")
            self._falar_bloqueante(t.falar)

    def parar_agente(self):
        """Interrompe o agente de computador imediatamente (chamado pela interface)."""
        from agente import orquestrador
        orquestrador.PARAR.set()
        try:
            import aegis_computador
            aegis_computador.parar.set()
        except Exception:
            pass
        self.log("Agente: parada solicitada.", "aviso")

    def encerrar(self):
        self.encerrando = True
        try:
            aegis_acoes.parar_musica()
        except Exception:
            pass

    # ==========================================================
    # INICIALIZAÇÃO
    # ==========================================================
    def _carregar_sistemas(self):
        try:
            self.log("Inicializando AEGIS OS...", "sistema")
            self.status("iniciando")

            if not os.path.exists(VOSK_MODEL_PATH):
                self.log("ERRO: Modelo Vosk não encontrado.", "erro")
                return
            vosk.SetLogLevel(-1)
            self.modelo_vosk = vosk.Model(VOSK_MODEL_PATH)

            self.log("Carregando modelo de voz (Whisper)...", "sistema")
            self.modelo_whisper = self._carregar_whisper()

            self.log(motor.verificar_motor(), "detalhe")
            threading.Thread(target=motor.aquecer, daemon=True).start()
            self._ligar_agente_computador()
            self.agendador = aegis_tarefas.Agendador(lambda t: self.pedidos.put(("tarefa", t.id)))
            self.agendador.iniciar()
            for aviso in aegis_config.AVISOS:
                self.log(aviso, "aviso")

            self.pronto = True
            self.log("Sistemas prontos!", "ok")
            self.emitir(tipo="fala", texto=_saudacao())
            self.loop_audio()
        except Exception as e:
            self.log(f"Erro ao iniciar: {type(e).__name__}: {e}", "erro")

    def _ligar_agente_computador(self):
        from agente import orquestrador
        from agente import workspace
        import aegis_modos
        motor.CONFIRMAR = self._confirmar_por_voz
        workspace.CONFIRMAR = self._confirmar_por_voz
        aegis_modos.CONFIRMAR = self._confirmar_por_voz
        aegis_modos.AO_MUDAR = lambda e: self.emitir(
            tipo="modo", modo=({"id": e["id"], "nome": e["nome"]} if e else None))
        orquestrador.AO_MUDAR = lambda ativo: self.emitir(tipo="agente", ativo=bool(ativo))
        try:
            import aegis_computador
        except Exception as e:  # fora do Windows, por exemplo
            self.log(f"Agente de computador indisponível: {e}", "aviso")
            return
        aegis_computador.CONFIRMAR = self._confirmar_por_voz
        aegis_computador.LOG = lambda x: self.log(x, "detalhe")
        aegis_computador.AO_MUDAR = lambda ativo: self.emitir(tipo="agente", ativo=bool(ativo))

    def _confirmar_por_voz(self, acao):
        """Pergunta por voz se o agente pode executar uma ação sensível. Silêncio = não."""
        self._falar_bloqueante(f"Confirma, senhor? {acao}. Diga sim ou não.")
        self.status("ouvindo")
        if winsound:
            try:
                winsound.Beep(1500, 150)
            except Exception:
                pass
        self._esvaziar_fila()
        captura = dict(CAPTURA, espera_fala=8.0, max_total=6.0)
        audio = aegis_audio.coletar_fala(self._obter_bloco, self._limiar(), **captura)
        self.status("pensando")
        if audio is None:
            self.log("Sem resposta: ação NÃO autorizada.", "aviso")
            return False
        resposta = aegis_nlu.normalizar(self._transcrever(audio))
        self.emitir(tipo="voce", texto=f"(confirmação) {resposta}")
        return aprovou(resposta)

    def _carregar_whisper(self):
        """Tenta GPU; se faltar biblioteca CUDA, cai para CPU."""
        try:
            m = WhisperModel(MODELO_WHISPER, device="cuda", compute_type="float16")
            segs, _ = m.transcribe(np.zeros(16000, dtype=np.float32), language="pt")
            list(segs)  # força o uso real (erros de CUDA só aparecem aqui)
            nome = os.path.basename(str(MODELO_WHISPER).rstrip("/\\"))
            self.log(f"Whisper {nome} rodando na GPU (CUDA).", "ok")
            return m
        except Exception as e:
            self.log(f"CUDA indisponível: {type(e).__name__}: {e}", "aviso")
            self.log("Whisper na CPU (funciona, só um pouco mais lento).", "aviso")
            return WhisperModel(MODELO_WHISPER_CPU, device="cpu", compute_type="int8")

    # ==========================================================
    # THREAD DE ÁUDIO (única dona do microfone)
    # ==========================================================
    def _esvaziar_fila(self):
        try:
            while True:
                self.fila_audio.get_nowait()
        except queue.Empty:
            pass

    def _obter_bloco(self, timeout):
        try:
            bloco = self.fila_audio.get(timeout=timeout)
        except queue.Empty:
            return None
        self._publicar_nivel(bloco)
        return bloco

    def _publicar_nivel(self, bloco):
        agora = time.time()
        if agora - self._ultimo_nivel < 0.066:  # ~15 por segundo
            return
        self._ultimo_nivel = agora
        valor = min(1.0, aegis_audio.rms(bloco) / RMS_MAXIMO)
        self.emitir(tipo="nivel", valor=round(valor, 3))

    def _limiar(self):
        return max(aegis_config.obter().voz.sensibilidade, self.ruido * 3.0)

    def loop_audio(self):
        def cb(indata, frames, tempo, status):
            self.fila_audio.put(bytes(indata))

        primeira = True
        while not self.encerrando:
            # (re)abre o microfone escolhido no Painel; troca de microfone não exige reiniciar
            escolhido = aegis_config.obter().audio.microfone
            if not primeira:
                aegis_dispositivos.reler_dispositivos()  # enxerga microfone recém-plugado
            primeira = False
            try:
                stream, aviso = aegis_dispositivos.abrir_entrada(escolhido, cb)
            except Exception as e:
                self.log(f"Não consegui abrir nenhum microfone: {type(e).__name__}: {e}", "erro")
                time.sleep(3)
                continue
            if aviso:
                self.log(aviso, "aviso")  # já diz que caiu no padrão do Windows
            else:
                self.log(f"Microfone: {escolhido or 'padrão do Windows'}", "sistema")
            with stream:
                self._esvaziar_fila()
                self._laco_escuta(escolhido)

    def _laco_escuta(self, escolhido):
        """Escuta até encerrar ou até o microfone escolhido no Painel mudar."""
        rec = vosk.KaldiRecognizer(self.modelo_vosk, aegis_audio.TAXA)
        self.status("dormindo")

        while not self.encerrando:
            if aegis_config.obter().audio.microfone != escolhido:
                self.log("Trocando de microfone…", "sistema")
                return
            try:
                # 1) Pedidos vindos da interface
                try:
                    pedido = self.pedidos.get_nowait()
                except queue.Empty:
                    pedido = None
                if pedido:
                    if pedido[0] == "forcar":
                        self.log("Escuta forçada pela interface.", "sistema")
                        self._conversa(saudar=False)
                    elif pedido[0] == "texto":
                        self._responder(pedido[1])
                    elif pedido[0] == "falar":
                        self._falar_bloqueante(pedido[1])
                    elif pedido[0] == "exemplo_voz":
                        self._falar_bloqueante(pedido[1], voz_override=pedido[2])
                    elif pedido[0] == "exemplo_saida":
                        self._falar_bloqueante(pedido[1], saida_override=pedido[2])
                    elif pedido[0] == "rotina":
                        self._executar_rotina(pedido[1])
                    elif pedido[0] == "tarefa":
                        self._executar_tarefa(pedido[1])
                    elif pedido[0] == "modo":
                        self._executar_modo(pedido[1], pedido[2])
                    self._voltar_a_dormir(rec)
                    continue

                # 2) Escuta passiva pela palavra de ativação
                data = self._obter_bloco(0.2)
                if data is None:
                    continue
                r = aegis_audio.rms(data)
                if r < max(self.ruido * 2.0, 100.0):  # só aprende com ruído, não com voz
                    self.ruido = 0.98 * self.ruido + 0.02 * r

                if rec.AcceptWaveform(data):
                    texto = json.loads(rec.Result()).get("text", "")
                else:
                    texto = json.loads(rec.PartialResult()).get("partial", "")

                if self._tem_ativacao(texto):
                    self.log("Palavra de ativação detectada!", "ok")
                    self._conversa(saudar=True)
                    self._voltar_a_dormir(rec)

            except Exception as e:  # a escuta nunca morre
                self.log(f"Erro no ciclo de áudio: {type(e).__name__}: {e}", "erro")
                self._voltar_a_dormir(rec)
                time.sleep(0.5)

    @staticmethod
    def _tem_ativacao(texto):
        """Palavras de ativação vêm do Painel; comparação sem acentos ("sócrates" = "socrates")."""
        t = " " + aegis_config.normalizar(texto) + " "
        return any(f" {aegis_config.normalizar(p)} " in t for p in aegis_config.obter().ativacao.palavras)

    def validar_ativacao(self, palavra):
        """Verifica se o Vosk conhece todas as palavras (senão a ativação nunca dispararia)."""
        p = " ".join(palavra.lower().split())
        if len(p) < 3:
            return False, "Muito curta."
        comuns = {"sim", "nao", "não", "ok", "oi", "ola", "olá", "ei", "vai", "para", "isso"}
        if p in comuns:
            return False, "Palavra comum demais: dispararia sem querer."
        if self.modelo_vosk is None:
            return None, "Reconhecedor ainda carregando; não deu para conferir."
        faltando = [w for w in p.split() if self.modelo_vosk.vosk_model_find_word(w) < 0]
        if faltando:
            return False, "O reconhecedor não conhece: " + ", ".join(faltando) + ". Tente outra grafia."
        return True, "Palavra reconhecida."

    def _voltar_a_dormir(self, rec):
        self._esvaziar_fila()
        rec.Reset()
        # descarta só cliques repetidos de "ouvir" acumulados durante a conversa; comandos
        # digitados, tarefas agendadas e testes do Painel não se perdem (ordem preservada)
        guardados = []
        try:
            while True:
                pedido = self.pedidos.get_nowait()
                if pedido[0] != "forcar":
                    guardados.append(pedido)
        except queue.Empty:
            pass
        for pedido in guardados:
            self.pedidos.put(pedido)
        self.status("dormindo")

    # ---------- uma conversa por voz (pode encadear respostas) ----------
    def _conversa(self, saudar=True):
        import aegis_modos
        if saudar and aegis_modos.avisos() == "normais":  # modos discretos/silenciosos: só o bipe
            self._falar_bloqueante("Sim, senhor?")

        for _ in range(MAX_ENCADEADAS):
            self.status("ouvindo")
            if winsound:
                try:
                    winsound.Beep(2000, 150)
                except Exception:
                    pass
            self._esvaziar_fila()  # descarta o próprio bipe/eco

            audio = aegis_audio.coletar_fala(self._obter_bloco, self._limiar(), **CAPTURA)
            if audio is None:
                self.log(f"Nenhum comando identificado (limiar {self._limiar():.0f}).", "aviso")
                return

            self.status("pensando")
            t0 = time.time()
            comando = self._transcrever(audio)
            t1 = time.time()

            if len(comando) < 3 or any(a in comando.lower() for a in ALUCINACOES):
                self.log("Nenhum comando identificado.", "aviso")
                return
            self.log(f"(transcrição {t1 - t0:.1f}s)", "detalhe")

            fala = self._responder(comando)
            if not self._espera_resposta(fala):
                return
            self.log("Aguardando resposta contínua...", "sistema")

    # ---------- cérebro: comum a voz e texto ----------
    def _responder(self, comando):
        self.emitir(tipo="voce", texto=comando)
        self.status("pensando")
        t0 = time.time()
        try:
            fala = aegis_nlu.processar(
                comando,
                log=lambda x: self.log(x, "detalhe"),
                executar_tag=aegis_acoes.executar_comando_local,
                agente_web=lambda t: motor.agente_web(t, lambda x: self.log(x, "detalhe")),
                site_permitido=motor._dominio_permitido,
            )
        except Exception as e:
            self.log(f"Erro ao processar: {type(e).__name__}: {e}", "erro")
            fala = "Ocorreu um erro ao processar o comando, senhor."
        self.log(f"(cérebro {time.time() - t0:.1f}s)", "detalhe")
        fala = fala or "Pronto, senhor."
        self._falar_bloqueante(fala)
        return fala

    @staticmethod
    def _espera_resposta(fala):
        t = fala.lower().strip()
        return t.endswith("?") or "deseja" in t or "gostaria" in t

    def _transcrever(self, audio):
        audio = aegis_audio.normalizar(audio)
        segs, _ = self.modelo_whisper.transcribe(
            audio, language="pt", beam_size=5, vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=700, speech_pad_ms=400),
            condition_on_previous_text=False, initial_prompt=PROMPT_VOCAB,
            no_speech_threshold=0.6, log_prob_threshold=-1.0)
        return " ".join(s.text.strip() for s in segs).strip()

    # ---------- fala (bloqueante, na thread de áudio) ----------
    def _falar_bloqueante(self, texto, voz_override=None, saida_override=None):
        arquivo = "resposta_gui.mp3"
        self.status("falando")
        self.emitir(tipo="fala", texto=texto)
        try:
            v = voz_override or aegis_config.obter().voz
            asyncio.run(edge_tts.Communicate(texto, v.voz, rate=f"{v.velocidade:+d}%").save(arquivo))
            p = vlc.MediaPlayer(arquivo)
            p.play()
            aegis_dispositivos.aplicar_saida(
                p, aegis_config.obter().audio.saida if saida_override is None else saida_override)
            time.sleep(0.3)
            limite = time.time() + 90
            while p.get_state() not in (vlc.State.Ended, vlc.State.Error) and time.time() < limite:
                time.sleep(0.1)
            p.stop()
            p.release()
        except Exception as e:
            self.log(f"Erro no áudio: {type(e).__name__}: {e}", "erro")
        finally:
            if os.path.exists(arquivo):
                try:
                    os.remove(arquivo)
                except Exception:
                    pass
