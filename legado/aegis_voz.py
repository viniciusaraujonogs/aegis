import os
import json
import time
import queue
import sounddevice as sd
from scipy.io.wavfile import write
from faster_whisper import WhisperModel
import vosk
import asyncio
import edge_tts
import vlc

import aegis_agente1_0 as motor
import aegis_acoes

# Configurações
VOSK_MODEL_PATH = "vosk-model-small-pt-0.3"
# O Vosk pode transcrever "Icarus" de formas diferentes dependendo da pronúncia.
# Vamos aceitar as variações mais comuns em português.
WAKE_WORDS = ["sócrates", "socrates", "so crates", "só crates"]

def falar(texto):
    print(f"🤖 AEGIS: {texto}")
    async def _falar():
        arquivo_temp = "resposta_voz.mp3"
        try:
            await edge_tts.Communicate(texto, "pt-BR-AntonioNeural").save(arquivo_temp)
            p = vlc.MediaPlayer(arquivo_temp)
            p.play()
            time.sleep(0.2)
            while p.get_state() not in [vlc.State.Ended, vlc.State.Error]:
                time.sleep(0.1)
        except Exception as e:
            print(f"Erro no áudio: {e}")
        finally:
            if os.path.exists(arquivo_temp):
                try: os.remove(arquivo_temp)
                except: pass
                
    try:
        asyncio.run(_falar())
    except asyncio.exceptions.CancelledError:
        pass # Ignora o erro se o áudio for cancelado
    except Exception as e:
        print(f"Erro ao executar áudio: {e}")

def gravar_comando():
    print("🎤 [Ouvindo Comando...]")
    fs = 44100
    duration = 5 # 5 segundos para o comando
    arquivo = "comando_temp.wav"
    
    audio_data = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype="int16")
    sd.wait()
    write(arquivo, fs, audio_data)
    
    print("⏳ Transcrevendo...")
    segments, _ = modelo_whisper.transcribe(arquivo, beam_size=5, language="pt")
    texto = "".join([seg.text for seg in segments]).strip()
    
    if os.path.exists(arquivo):
        os.remove(arquivo)
    return texto

# --- INICIALIZAÇÃO ---
print("=" * 55)
print("AEGIS OS — MÓDULO DE VOZ (WAKE WORD: 'Sócrates')")
print("=" * 55)

# Carrega Vosk
if not os.path.exists(VOSK_MODEL_PATH):
    print(f"❌ Erro: Pasta do Vosk '{VOSK_MODEL_PATH}' não encontrada.")
    exit(1)

vosk.SetLogLevel(-1) # Desliga os logs chatos do Vosk
model_vosk = vosk.Model(VOSK_MODEL_PATH)

# Carrega Whisper
print("⏳ Carregando Faster-Whisper...")
modelo_whisper = WhisperModel("small", device="cpu", compute_type="int8")

print("✅ Sistemas prontos. Diga 'Sócrates' para acordar o assistente.\n")

# Fila para capturar o áudio do microfone
q = queue.Queue()

def callback(indata, frames, time, status):
    q.put(bytes(indata))

# --- LOOP PRINCIPAL (Ouvindo a Wake Word) ---
with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype='int16', channels=1, callback=callback):
    rec = vosk.KaldiRecognizer(model_vosk, 16000)
    
    while True:
        data = q.get()
        if rec.AcceptWaveform(data):
            result = json.loads(rec.Result())
            texto_ouvido = result.get("text", "").lower()
            
            if any(wake_word in texto_ouvido for wake_word in WAKE_WORDS):
                print(f"\n[Wake Word detectada!]")
                falar("Sim, senhor?")
                
                # Inicia o ciclo de conversa
                continuar_conversando = True
                
                while continuar_conversando:
                    comando = gravar_comando()
                    
                    if len(comando) < 3:
                        falar("Não consegui ouvir o comando.")
                        continuar_conversando = False
                        break
                    
                    print(f"Você: {comando}")
                    
                    fala_final = motor.processar(
                        comando,
                        log=lambda x: print(f"  · {x}"),
                        executar_tag=aegis_acoes.executar_comando_local
                    )
                    
                    falar(fala_final)
                    
                    # AQUI ESTÁ A MÁGICA DA CONVERSA CONTÍNUA
                    # Se a resposta terminar com "?", ou tiver palavras de confirmação, ele continua ouvindo
                    texto_limpo = fala_final.lower().strip()
                    if texto_limpo.endswith("?") or "deseja" in texto_limpo or "posso" in texto_limpo or "gostaria" in texto_limpo:
                        print("\n🎤 [Aguardando resposta...]")
                        # O loop `while continuar_conversando` vai girar de novo e gravar!
                    else:
                        continuar_conversando = False # Encerra a conversa e volta a dormir

                # Limpa o buffer do microfone para não ouvir o próprio áudio
                while not q.empty():
                    q.get()
                print("\n[Dormindo... Diga 'Sócrates' para acordar.]")