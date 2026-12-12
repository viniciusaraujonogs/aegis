"""
AEGIS OS — Build 2.0 (motor local)

Mudanças em relação à 1.x:
  - Motor: Ollama (local, custo zero) no lugar do Gemini
  - Roteador local: comandos simples sem IA (instantâneo)
  - Agente de navegador via Playwright com perfil persistente
  - Gemini virou fallback OPCIONAL (só se GEMINI_API_KEY existir)
  - "status do pc" respondido localmente, sem IA
  - Memória própria: aegis_memory_v2.json
  - Verificação do Ollama e pré-carregamento do modelo na inicialização

Arquivos necessários na mesma pasta: aegis_v2_0.py + aegis_agente.py
"""
import os
import json
import asyncio
import threading
import time
import subprocess
import winsound

import numpy as np
import sounddevice as sd
from scipy.io.wavfile import write
import speech_recognition as sr
import edge_tts
import vlc
import psutil
import yt_dlp
import customtkinter as ctk

import aegis_agente1_0 as motor

VERSAO = "2.0"
MEMORY_FILE = "aegis_memory_v2.json"
VOZ_AEGIS = "pt-BR-AntonioNeural"
WAKE_WORD = "aegis"
CAMINHO_RIOT = r"C:\Riot Games\Riot Client\RiotClientServices.exe"


# ==========================================
# 1. MEMÓRIA LOCAL
# ==========================================
def carregar_memoria():
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                dados = json.load(f)
            return [m for m in dados if m.get("role") in ("user", "assistant")]
        except Exception:
            return []
    return []


def salvar_memoria():
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(motor.HISTORICO[-100:], f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Erro ao salvar memória local: {e}")


motor.HISTORICO.extend(carregar_memoria())


# ==========================================
# 2. GEMINI OPCIONAL (fallback)
# ==========================================
_gemini_chat = None


def gemini_fallback(texto):
    """Só funciona se GEMINI_API_KEY estiver definida. Carregado sob demanda."""
    global _gemini_chat
    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("sem GEMINI_API_KEY")
    if _gemini_chat is None:
        from google import genai
        from google.genai import types
        _gemini_chat = genai.Client().chats.create(
            model="gemini-2.5-flash",
            config=types.GenerateContentConfig(system_instruction=(
                "Você é o AEGIS, assistente pessoal do Vinícius. Responda de forma muito curta. "
                "Para abrir programas, inclua no início da resposta uma tag: "
                "RUN:vscode, RUN:browser, RUN:valorant, RUN:lol, RUN:cyberpunk, RUN:whatsapp "
                "ou RUN:play_[musica] para tocar música."
            )),
        )
    return _gemini_chat.send_message(texto).text


# ==========================================
# 3. VOZ (Edge-TTS + VLC)
# ==========================================
async_loop = asyncio.new_event_loop()


def _start_async_loop(loop):
    asyncio.set_event_loop(loop)
    loop.run_forever()


threading.Thread(target=_start_async_loop, args=(async_loop,), daemon=True).start()


async def _falar_async(texto, callback_status, status_final):
    arquivo_temp = "resposta_aegis.mp3"
    try:
        await edge_tts.Communicate(texto, VOZ_AEGIS).save(arquivo_temp)
        callback_status("Falando...")
        p = vlc.MediaPlayer(arquivo_temp)
        p.play()
        time.sleep(0.2)
        while p.get_state() not in [vlc.State.Ended, vlc.State.Error]:
            time.sleep(0.1)
    except Exception as e:
        print(f"Erro no áudio: {e}")
    finally:
        if os.path.exists(arquivo_temp):
            try:
                os.remove(arquivo_temp)
            except Exception:
                pass
        callback_status(status_final)


def falar(texto, callback_status, status_final="Aguardando Palavra-Chave..."):
    return asyncio.run_coroutine_threadsafe(
        _falar_async(texto, callback_status, status_final), async_loop
    )


# ==========================================
# 4. AUTOMAÇÃO LOCAL (tags RUN:)
# ==========================================
def tocar_musica_background(termo_busca, log):
    base = "musica_aegis"
    for ext in (".webm", ".m4a", ".mp3"):
        if os.path.exists(base + ext):
            try:
                os.remove(base + ext)
            except Exception:
                pass

    log(f"MÍDIA: Procurando '{termo_busca}'...")
    opts = {"format": "bestaudio/best", "outtmpl": base + ".%(ext)s",
            "noplaylist": True, "quiet": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{termo_busca}", download=True)
            arquivo = f"{base}.{info['entries'][0]['ext']}"

        if os.path.exists(arquivo):
            log("MÍDIA: Reproduzindo...")

            def player_thread():
                player = vlc.MediaPlayer(arquivo)
                player.play()
                while player.get_state() not in [vlc.State.Ended, vlc.State.Error]:
                    time.sleep(1)

            threading.Thread(target=player_thread, daemon=True).start()
    except Exception as e:
        log(f"Erro no streaming: {e}")


def executar_comando_local(resposta, log):
    """Interpreta tags RUN: no texto, executa a ação e devolve só a fala."""
    texto = resposta

    if "RUN:play_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:play_" in p][0]
        termo = tag.replace("RUN:play_", "").replace("_", " ").strip()
        threading.Thread(target=tocar_musica_background, args=(termo, log), daemon=True).start()
        texto = resposta.replace(tag, "").strip()
    elif "RUN:vscode" in resposta:
        log("SISTEMA: Abrindo VS Code...")
        subprocess.Popen("code", shell=True)
        texto = resposta.replace("RUN:vscode", "").strip()
    elif "RUN:browser" in resposta:
        log("SISTEMA: Abrindo navegador...")
        subprocess.Popen("start chrome", shell=True)
        texto = resposta.replace("RUN:browser", "").strip()
    elif "RUN:valorant" in resposta:
        log("SISTEMA: Iniciando Valorant...")
        subprocess.Popen(f'"{CAMINHO_RIOT}" --launch-product=valorant --launch-patchline=live', shell=True)
        texto = resposta.replace("RUN:valorant", "").strip()
    elif "RUN:lol" in resposta:
        log("SISTEMA: Iniciando League of Legends...")
        subprocess.Popen(f'"{CAMINHO_RIOT}" --launch-product=league_of_legends --launch-patchline=live', shell=True)
        texto = resposta.replace("RUN:lol", "").strip()
    elif "RUN:cyberpunk" in resposta:
        log("SISTEMA: Iniciando Cyberpunk 2077 via Steam...")
        subprocess.Popen("start steam://run/1091500", shell=True)
        texto = resposta.replace("RUN:cyberpunk", "").strip()
    elif "RUN:whatsapp" in resposta:
        log("SISTEMA: Abrindo WhatsApp...")
        subprocess.Popen("start whatsapp://", shell=True)
        texto = resposta.replace("RUN:whatsapp", "").strip()

    return texto


def responder_status_pc():
    cpu = psutil.cpu_percent(interval=0.3)
    ram = psutil.virtual_memory().percent
    return f"A CPU está em {cpu:.0f} por cento e a memória RAM em {ram:.0f} por cento, senhor."


# ==========================================
# 5. INTERFACE
# ==========================================
class AegisGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"AEGIS OS - v{VERSAO} Local Engine")
        self.geometry("500x650")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        ctk.CTkLabel(self, text="AEGIS OS", font=ctk.CTkFont(family="Helvetica", size=24, weight="bold"),
                     text_color="#00d4ff").pack(pady=20)

        self.status_label = ctk.CTkLabel(self, text="Status: Inicializando...",
                                         font=ctk.CTkFont(size=16, weight="bold"), text_color="#f59e0b")
        self.status_label.pack(pady=5)

        ctk.CTkLabel(self, text="CAPTAÇÃO DO MICROFONE:", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color="#64748b").pack(pady=(10, 0))
        self.vu_bar = ctk.CTkProgressBar(self, width=420, height=12, progress_color="#00d4ff", fg_color="#1e293b")
        self.vu_bar.set(0.0)
        self.vu_bar.pack(pady=(0, 10))

        self.console_box = ctk.CTkTextbox(self, width=420, height=260, font=ctk.CTkFont(size=14))
        self.console_box.pack(pady=15)
        self.console_box.configure(state="disabled")

        ctk.CTkLabel(self, text=f"Motor: Ollama · {motor.MODELO_LOCAL}",
                     font=ctk.CTkFont(size=14, weight="bold"), text_color="#64748b").pack(pady=15)
        ctk.CTkLabel(self, text="Desenvolvido por Vinícius Souza", text_color="#64748b",
                     font=ctk.CTkFont(size=12)).pack(side="bottom", pady=15)

        self.aegis_falando = False
        self.after(1000, self.iniciar)
        threading.Thread(target=self.loop_vu, daemon=True).start()

    # ---------- UI helpers ----------
    def atualizar_status(self, status):
        cores = {"Aguardando Palavra-Chave...": "#10b981", "[Ouvindo Comando...]": "#ef4444",
                 "Falando...": "#3b82f6", "[Processando...]": "#f59e0b"}
        self.status_label.configure(text=f"Status: {status}", text_color=cores.get(status, "#ffffff"))

        if status == "[Ouvindo Comando...]":
            self.vu_bar.configure(progress_color="#ef4444")
            threading.Thread(target=lambda: winsound.Beep(2000, 150), daemon=True).start()
        elif status == "Falando...":
            self.vu_bar.configure(progress_color="#3b82f6")
            self.aegis_falando = True
        elif status == "Aguardando Palavra-Chave...":
            self.vu_bar.configure(progress_color="#00d4ff")
            self.aegis_falando = False

    def log_console(self, texto):
        self.console_box.configure(state="normal")
        self.console_box.insert("end", f"{texto}\n")
        self.console_box.see("end")
        self.console_box.configure(state="disabled")

    def loop_vu(self):
        def callback(indata, frames, tempo, status):
            progresso = min(np.linalg.norm(indata) * 10 / 100, 1.0)
            try:
                self.after(1, lambda: self.vu_bar.set(progresso))
            except Exception:
                pass

        with sd.InputStream(callback=callback, channels=1, blocksize=1024):
            while True:
                time.sleep(0.1)

    # ---------- inicialização ----------
    def iniciar(self):
        self.atualizar_status("Aguardando Palavra-Chave...")
        self.log_console(f"AEGIS OS v{VERSAO} iniciado.")
        self.log_console(motor.verificar_motor())
        threading.Thread(target=motor.aquecer, daemon=True).start()
        if os.environ.get("GEMINI_API_KEY"):
            self.log_console("MOTOR: Gemini disponível como reserva.")
        falar("Aegis dois ponto zero online, senhor.", self.atualizar_status)
        threading.Thread(target=self.loop_escuta_passiva, daemon=True).start()

    # ---------- escuta ----------
    def loop_escuta_passiva(self):
        recognizer = sr.Recognizer()
        fs, duracao_bloco, arquivo = 44100, 1.5, "temp_monitor.wav"

        while True:
            if self.aegis_falando:
                time.sleep(1)
                continue
            try:
                audio_data = sd.rec(int(duracao_bloco * fs), samplerate=fs, channels=1, dtype="int16")
                sd.wait()
                write(arquivo, fs, audio_data)

                with sr.AudioFile(arquivo) as source:
                    recognizer.adjust_for_ambient_noise(source, duration=0.2)
                    audio = recognizer.record(source)

                texto = recognizer.recognize_google(audio, language="pt-BR").lower()

                if WAKE_WORD in texto:
                    self.log_console("\n[AEGIS]: Palavra-chave identificada.")
                    futuro = falar("Sim, senhor?", self.atualizar_status, status_final="Falando...")
                    futuro.result()
                    self.atualizar_status("[Ouvindo Comando...]")
                    self.processo_conversa()
            except sr.UnknownValueError:
                continue
            except Exception as e:
                print(f"Erro no monitor: {e}")
                continue
            finally:
                if os.path.exists(arquivo):
                    try:
                        os.remove(arquivo)
                    except Exception:
                        pass

    def processo_conversa(self):
        duracao, fs, arquivo = 4, 44100, "temp_comando.wav"
        audio_data = sd.rec(int(duracao * fs), samplerate=fs, channels=1, dtype="int16")
        sd.wait()

        self.atualizar_status("[Processando...]")
        write(arquivo, fs, audio_data)

        recognizer = sr.Recognizer()
        with sr.AudioFile(arquivo) as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.4)
            audio = recognizer.record(source)

        try:
            comando = recognizer.recognize_google(audio, language="pt-BR").strip()

            if len(comando) <= 2:
                self.log_console("AEGIS: Ruído ignorado.")
                self.atualizar_status("Aguardando Palavra-Chave...")
                return

            self.log_console(f"Você: {comando}")
            baixo = comando.lower()

            # Resposta local direta (sem IA)
            if "status do pc" in baixo or "uso de hardware" in baixo:
                fala = responder_status_pc()
            else:
                fala = motor.processar(comando, self.log_console, executar_comando_local,
                                       fallback_gemini=gemini_fallback)

            self.log_console(f"Aegis: {fala}")
            salvar_memoria()
            falar(fala, self.atualizar_status)

        except sr.UnknownValueError:
            self.log_console("AEGIS: Sem sinal de voz capturado.")
            self.atualizar_status("Aguardando Palavra-Chave...")
        except Exception as e:
            self.log_console(f"Erro de processamento: {e}")
            self.atualizar_status("Aguardando Palavra-Chave...")
        finally:
            if os.path.exists(arquivo):
                try:
                    os.remove(arquivo)
                except Exception:
                    pass


if __name__ == "__main__":
    app = AegisGUI()
    app.mainloop()
