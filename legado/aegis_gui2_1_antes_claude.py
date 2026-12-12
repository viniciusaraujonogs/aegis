"""
aegis_gui.py — Interface do AEGIS (v2.1: arquitetura sem travamentos)

O que mudou em relação à versão anterior:
  - UMA thread de áudio com máquina de estados (dormindo -> conversa) e UMA
    única captura de microfone. Acabou a disputa entre threads/streams.
  - Threads de trabalho NUNCA mexem em widgets: mandam eventos por uma fila
    e a thread principal os aplica (self.ui / _pump_ui).
  - Fim de fala por silêncio (aegis_audio) no lugar de 5s fixos.
  - Whisper tenta a GPU (CUDA) e cai para CPU se faltar biblioteca.
  - Qualquer erro é capturado: a escuta nunca morre silenciosamente.
  - Fila de áudio é esvaziada enquanto o AEGIS fala (sem eco, sem atraso).
"""
import os
import sys
import time
import json
import queue
import asyncio
import threading
import subprocess



def _registrar_dlls_nvidia():
    """Se cuBLAS/cuDNN vieram por pip (nvidia-cublas-cu12, nvidia-cudnn-cu12), registra as
    pastas 'bin' no Windows para o CTranslate2 achar as DLLs. Não faz nada se não existirem."""
    if os.name != "nt":
        return
    import glob
    import site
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
import customtkinter as ctk
import sounddevice as sd
from faster_whisper import WhisperModel
import vosk
import edge_tts
import vlc
import winsound

import aegis_agente as motor          # cérebro antigo: só usado em tarefa_web
import aegis_acoes
import aegis_nlu
import aegis_audio

# ---------- Configurações ----------
VOSK_MODEL_PATH = "vosk-model-small-pt-0.3"
WAKE_WORDS = ["sócrates", "socrates", "so crates"]
MODELO_WHISPER = "small"
VOZ = "pt-BR-AntonioNeural"
PROMPT_VOCAB = ("Comandos para o assistente Sócrates: abrir chrome, fechar whatsapp, "
                "tocar música, pesquisar no YouTube, status da GPU, parar a música, "
                "Valorant, VS Code, League of Legends, Cyberpunk.")
LIMIAR_MIN = 350        # RMS mínimo para considerar voz (ajuste se o mic for fraco/forte)
MAX_ENCADEADAS = 3      # máximo de respostas seguidas na conversa contínua

# ---------- Tema ----------
BG_COR = "#1a1c29"
PANEL_COR = "#23273a"
BORDA_COR = "#3b4259"
TEXTO_COR = "#e2e8f0"
DESTAQUE = "#00ffcc"
ALERTA = "#ff3366"
SUCESSO = "#33ff99"
AMARELO = "#f59e0b"
AZUL = "#3b82f6"
CINZA = "#94a3b8"

TEXTOS_MIC = {
    "ouvindo": "🔴 [OUVINDO COMANDO...]",
    "pensando": "🟡 [PROCESSANDO...]",
    "falando": "🔵 [FALANDO...]",
    "dormindo": "🎤 MICROFONE ATIVO (Aguardando 'Sócrates')",
}
ALUCINACOES = ("amara.org", "legendas pela", "obrigado por assistir")


class AegisGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("AEGIS OS — Terminal de Comando")
        self.geometry("950x650")
        self.configure(fg_color=BG_COR)

        # Estado compartilhado
        self.encerrando = False
        self.modelo_whisper = None
        self.modelo_vosk = None
        self.fila_audio = queue.Queue()   # blocos de áudio do microfone
        self.pedidos = queue.Queue()      # pedidos da UI para a thread de áudio
        self.ui_q = queue.Queue()         # eventos das threads para a UI
        self.ruido = 150.0                # estimativa do ruído de fundo (RMS)
        self._tw_id = 0                   # controle do efeito de digitação

        self.setup_ui()
        self.protocol("WM_DELETE_WINDOW", self.encerrar)
        self.after(30, self._pump_ui)
        threading.Thread(target=self._carregar_sistemas, daemon=True).start()

    # ==========================================================
    # PONTE THREAD -> UI (única forma de threads tocarem na interface)
    # ==========================================================
    def ui(self, fn, *args):
        self.ui_q.put((fn, args))

    def _pump_ui(self):
        try:
            while True:
                fn, args = self.ui_q.get_nowait()
                try:
                    fn(*args)
                except Exception as e:
                    print(f"[UI] erro: {e}")
        except queue.Empty:
            pass
        if not self.encerrando:
            self.after(30, self._pump_ui)

    # Atalhos seguros para qualquer thread
    def log(self, texto, cor=TEXTO_COR):
        self.ui(self._add_log, texto, cor)

    def status(self, chave, cor=SUCESSO):
        self.ui(self._set_mic_status, chave, cor)

    def mostrar_fala(self, texto):
        self.ui(self._typewriter, texto)

    # ==========================================================
    # CONSTRUÇÃO DA INTERFACE
    # ==========================================================
    def setup_ui(self):
        self.fonte_titulo = ctk.CTkFont(family="Consolas", size=20, weight="bold")
        self.fonte_texto = ctk.CTkFont(family="Consolas", size=14)
        self.fonte_log = ctk.CTkFont(family="Consolas", size=12)

        self.frame_log = ctk.CTkFrame(self, fg_color=PANEL_COR, border_color=BORDA_COR,
                                      border_width=2, corner_radius=0)
        self.frame_log.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        ctk.CTkLabel(self.frame_log, text="[ HISTÓRICO DE AÇÕES ]", font=self.fonte_titulo,
                     text_color=DESTAQUE).pack(pady=10)
        self.caixa_log = ctk.CTkTextbox(self.frame_log, fg_color=BG_COR, text_color=TEXTO_COR,
                                        font=self.fonte_log, wrap="word")
        self.caixa_log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.caixa_log.configure(state="disabled")

        self.frame_principal = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_principal.pack(side="right", fill="both", expand=True, padx=10, pady=10)

        self.lbl_mic = ctk.CTkLabel(self.frame_principal, text=TEXTOS_MIC["pensando"],
                                    font=self.fonte_texto, text_color=AMARELO)
        self.lbl_mic.pack(fill="x", pady=(0, 10))

        self.frame_botoes = ctk.CTkFrame(self.frame_principal, fg_color="transparent")
        self.frame_botoes.pack(fill="x", side="bottom", pady=(10, 0))
        for texto, cor_fundo, cor_texto, hover, cmd in (
            ("🗣️ OUVIR AGORA", DESTAQUE, BG_COR, "#00ccaa", self.forcar_escuta),
            ("⏹️ PARAR MÚSICA", ALERTA, TEXTO_COR, "#cc0033", self.parar_musica_manual),
            ("🔄 REINICIAR", BORDA_COR, TEXTO_COR, "#2a2e45", self.reiniciar_programa),
        ):
            ctk.CTkButton(self.frame_botoes, text=texto, font=self.fonte_texto, fg_color=cor_fundo,
                          text_color=cor_texto, hover_color=hover, corner_radius=0, height=45,
                          command=cmd).pack(side="left", expand=True, padx=5)

        self.frame_fala = ctk.CTkFrame(self.frame_principal, fg_color=PANEL_COR,
                                       border_color=DESTAQUE, border_width=2, corner_radius=10)
        self.frame_fala.pack(fill="both", expand=True, pady=10)
        self.caixa_fala = ctk.CTkTextbox(self.frame_fala, fg_color=PANEL_COR, text_color=TEXTO_COR,
                                         font=self.fonte_texto, wrap="word")
        self.caixa_fala.pack(fill="both", expand=True, padx=5, pady=5)
        self.caixa_fala.insert("0.0", "Inicializando sistemas...")
        self.caixa_fala.configure(state="disabled")

        self.frame_avatar = ctk.CTkFrame(self.frame_principal, fg_color=PANEL_COR,
                                         border_color=BORDA_COR, border_width=2,
                                         corner_radius=15, height=120)
        self.frame_avatar.pack(fill="x", pady=(0, 10))
        self.frame_avatar.pack_propagate(False)
        ctk.CTkLabel(self.frame_avatar, text="[ SÓCRATES ]",
                     font=ctk.CTkFont(family="Consolas", size=35, weight="bold"),
                     text_color=DESTAQUE).pack(expand=True)

    # ---- métodos que só rodam na thread principal (chamados via self.ui) ----
    def _add_log(self, texto, cor=TEXTO_COR):
        self.caixa_log.configure(state="normal")
        try:
            self.caixa_log.tag_config(cor, foreground=cor)
            self.caixa_log.insert("end", f"> {texto}\n", cor)
        except Exception:
            self.caixa_log.insert("end", f"> {texto}\n")
        self.caixa_log.see("end")
        self.caixa_log.configure(state="disabled")

    def _set_mic_status(self, chave, cor):
        self.lbl_mic.configure(text=TEXTOS_MIC.get(chave, chave), text_color=cor)

    def _typewriter(self, texto):
        """Digitação animada. O contador cancela animações antigas se chegar texto novo."""
        self._tw_id += 1
        meu_id = self._tw_id
        self.caixa_fala.configure(state="normal")
        self.caixa_fala.delete("0.0", "end")
        passo = max(1, len(texto) // 120)

        def animar(i):
            if meu_id != self._tw_id:
                return
            self.caixa_fala.delete("0.0", "end")
            self.caixa_fala.insert("0.0", texto[:i])
            if i < len(texto):
                self.after(25, lambda: animar(i + passo))
            else:
                self.caixa_fala.configure(state="disabled")

        animar(passo)

    # ==========================================================
    # BOTÕES (thread principal; só enfileiram pedidos)
    # ==========================================================
    def forcar_escuta(self):
        self.pedidos.put(("forcar",))

    def parar_musica_manual(self):
        res = aegis_acoes.parar_musica()
        self._add_log(res, ALERTA)
        self.pedidos.put(("falar", res))

    def reiniciar_programa(self):
        self._add_log("Reiniciando o sistema...", ALERTA)
        subprocess.Popen([sys.executable] + sys.argv)
        self.encerrar()

    def encerrar(self):
        self.encerrando = True
        try:
            aegis_acoes.parar_musica()
        except Exception:
            pass
        try:
            self.destroy()
        finally:
            os._exit(0)

    # ==========================================================
    # INICIALIZAÇÃO (thread de trabalho)
    # ==========================================================
    def _carregar_sistemas(self):
        try:
            self.log("Inicializando AEGIS OS...", DESTAQUE)
            self.status("pensando", AMARELO)

            if not os.path.exists(VOSK_MODEL_PATH):
                self.log("ERRO: Modelo Vosk não encontrado.", ALERTA)
                return
            vosk.SetLogLevel(-1)
            self.modelo_vosk = vosk.Model(VOSK_MODEL_PATH)

            self.log("Carregando modelo de voz (Whisper)...", DESTAQUE)
            self.modelo_whisper = self._carregar_whisper()

            self.log(motor.verificar_motor() if hasattr(motor, "verificar_motor") else "Motor local pronto.", CINZA)
            if hasattr(motor, "aquecer"):
                threading.Thread(target=motor.aquecer, daemon=True).start()

            self.log("Sistemas prontos!", SUCESSO)
            self.mostrar_fala("Sistemas online. Como posso ajudar, senhor?")
            self.loop_audio()
        except Exception as e:
            self.log(f"Erro ao iniciar: {e}", ALERTA)

    def _carregar_whisper(self):
        """Tenta GPU; se faltar biblioteca CUDA, cai para CPU."""
        try:
            m = WhisperModel(MODELO_WHISPER, device="cuda", compute_type="float16")
            segs, _ = m.transcribe(np.zeros(16000, dtype=np.float32), language="pt")
            list(segs)  # força o uso real (erros de CUDA só aparecem aqui)
            self.log("Whisper rodando na GPU (CUDA).", SUCESSO)
            return m
        except Exception as e:
            self.log(f"CUDA indisponível: {type(e).__name__}: {e}", AMARELO)
            self.log("Whisper na CPU (funciona, só um pouco mais lento).", AMARELO)
            return WhisperModel(MODELO_WHISPER, device="cpu", compute_type="int8")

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
            return self.fila_audio.get(timeout=timeout)
        except queue.Empty:
            return None

    def _limiar(self):
        return max(LIMIAR_MIN, self.ruido * 3.0)

    def loop_audio(self):
        def cb(indata, frames, tempo, status):
            self.fila_audio.put(bytes(indata))

        with sd.RawInputStream(samplerate=aegis_audio.TAXA, blocksize=1600,
                               dtype="int16", channels=1, callback=cb):
            rec = vosk.KaldiRecognizer(self.modelo_vosk, aegis_audio.TAXA)
            self.status("dormindo", SUCESSO)

            while not self.encerrando:
                try:
                    # 1) Pedidos vindos dos botões
                    try:
                        pedido = self.pedidos.get_nowait()
                    except queue.Empty:
                        pedido = None
                    if pedido:
                        if pedido[0] == "forcar":
                            self.log("Escuta forçada pelo botão.", DESTAQUE)
                            self._conversa(saudar=False)
                        elif pedido[0] == "falar":
                            self._falar_bloqueante(pedido[1])
                        self._voltar_a_dormir(rec)
                        continue

                    # 2) Escuta passiva pelo wake word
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

                    if any(w in texto for w in WAKE_WORDS):
                        self.log("Wake Word detectada!", SUCESSO)
                        self._conversa(saudar=True)
                        self._voltar_a_dormir(rec)

                except Exception as e:  # a escuta nunca morre
                    self.log(f"Erro no ciclo de áudio: {type(e).__name__}: {e}", ALERTA)
                    self._voltar_a_dormir(rec)
                    time.sleep(0.5)

    def _voltar_a_dormir(self, rec):
        self._esvaziar_fila()
        rec.Reset()
        try:  # descarta pedidos acumulados durante a conversa
            while True:
                self.pedidos.get_nowait()
        except queue.Empty:
            pass
        self.status("dormindo", SUCESSO)

    # ---------- uma conversa (pode encadear respostas) ----------
    def _conversa(self, saudar=True):
        if saudar:
            self._falar_bloqueante("Sim, senhor?")

        for _ in range(MAX_ENCADEADAS):
            self.status("ouvindo", ALERTA)
            try:
                winsound.Beep(2000, 150)
            except Exception:
                pass
            self._esvaziar_fila()  # descarta o próprio bipe/eco

            audio = aegis_audio.coletar_fala(self._obter_bloco, self._limiar())
            if audio is None:
                self.log(f"Nenhum comando identificado (limiar {self._limiar():.0f}).", ALERTA)
                return

            self.status("pensando", AMARELO)
            t0 = time.time()
            comando = self._transcrever(audio)
            t1 = time.time()

            if len(comando) < 3 or any(a in comando.lower() for a in ALUCINACOES):
                self.log("Nenhum comando identificado.", ALERTA)
                return
            self.log(f"Você: {comando}", TEXTO_COR)

            try:
                fala = aegis_nlu.processar(
                    comando,
                    log=lambda x: self.log(x, CINZA),
                    executar_tag=aegis_acoes.executar_comando_local,
                    agente_web=lambda t: motor.processar(
                        t, lambda x: self.log(x, CINZA), aegis_acoes.executar_comando_local),
                    site_permitido=getattr(motor, "_dominio_permitido", lambda u: False),
                )
            except Exception as e:
                self.log(f"Erro ao processar: {type(e).__name__}: {e}", ALERTA)
                fala = "Ocorreu um erro ao processar o comando, senhor."
            t2 = time.time()

            self.log(f"(transcrição {t1 - t0:.1f}s · cérebro {t2 - t1:.1f}s)", CINZA)
            self.log(f"AEGIS: {fala}", DESTAQUE)
            self._falar_bloqueante(fala)

            if not self._espera_resposta(fala):
                return
            self.log("Aguardando resposta contínua...", DESTAQUE)

    @staticmethod
    def _espera_resposta(fala):
        t = fala.lower().strip()
        return t.endswith("?") or "deseja" in t or "gostaria" in t

    def _transcrever(self, audio):
        segs, _ = self.modelo_whisper.transcribe(
            audio, language="pt", beam_size=5, vad_filter=True,
            condition_on_previous_text=False, initial_prompt=PROMPT_VOCAB)
        return " ".join(s.text.strip() for s in segs).strip()

    # ---------- fala (bloqueante, na thread de áudio) ----------
    def _falar_bloqueante(self, texto):
        arquivo = "resposta_gui.mp3"
        self.status("falando", AZUL)
        self.mostrar_fala(texto)
        try:
            asyncio.run(edge_tts.Communicate(texto, VOZ).save(arquivo))
            p = vlc.MediaPlayer(arquivo)
            p.play()
            time.sleep(0.3)
            limite = time.time() + 90
            while p.get_state() not in (vlc.State.Ended, vlc.State.Error) and time.time() < limite:
                time.sleep(0.1)
            p.stop()
            p.release()
        except Exception as e:
            self.log(f"Erro no áudio: {type(e).__name__}: {e}", ALERTA)
        finally:
            if os.path.exists(arquivo):
                try:
                    os.remove(arquivo)
                except Exception:
                    pass


if __name__ == "__main__":
    app = AegisGUI()
    app.mainloop()