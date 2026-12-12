import os
import time
import sounddevice as sd
from scipy.io.wavfile import write
from faster_whisper import WhisperModel
import asyncio
import edge_tts
import vlc

# Configurações de Áudio
fs = 44100
duration = 4
arquivo_audio = "teste_voz.wav"
modelo_vosk_path = "vosk-model-small-pt-0.3"

def falar(texto):
    print(f"🤖 AEGIS: {texto}")
    async def _falar():
        arquivo_temp = "resposta_voz.mp3"
        await edge_tts.Communicate(texto, "pt-BR-AntonioNeural").save(arquivo_temp)
        p = vlc.MediaPlayer(arquivo_temp)
        p.play()
        time.sleep(0.2)
        while p.get_state() not in [vlc.State.Ended, vlc.State.Error]:
            time.sleep(0.1)
        try: os.remove(arquivo_temp)
        except: pass
    
    # Roda o loop assíncrono para o áudio
    asyncio.run(_falar())

def main():
    print("=" * 55)
    print("TESTE 1.7 — Voz Offline (Faster-Whisper + Edge-TTS)")
    print("=" * 55)
    
    # Verifica se o Vosk está baixado
    if not os.path.exists(modelo_vosk_path):
        print(f"❌ ERRO: A pasta '{modelo_vosk_path}' não foi encontrada.")
        print("Baixe o modelo no site do Vosk e descompacte na pasta C:\\aegis")
        return

    # Carrega o Whisper (vai baixar o modelo na primeira vez, aguarde)
    print("⏳ Carregando modelo Faster-Whisper (isso pode demorar na 1ª vez)...")
    # Usando o modelo 'small' com int8 para ser rápido na CPU (sua 4070 nem vai suar)
    modelo_whisper = WhisperModel("small", device="cpu", compute_type="int8")
    print("✅ Modelo carregado!")

    print("\n🎤 Fale algo agora (você tem 4 segundos)...")
    time.sleep(1)
    
    # Gravando
    audio_data = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype="int16")
    sd.wait()
    write(arquivo_audio, fs, audio_data)
    
    print("⏳ Transcrevendo...")
    inicio = time.perf_counter()
    
    # Transcrevendo com Whisper
    segments, info = modelo_whisper.transcribe(arquivo_audio, beam_size=5, language="pt")
    texto_transcrito = "".join([segment.text for segment in segments]).strip()
    
    fim = time.perf_counter()
    print(f"Você disse: '{texto_transcrito}' (Tempo: {fim - inicio:.2f}s)\n")
    
    # Responde falando
    if texto_transcrito:
        falar(f"Eu ouvi você dizer: {texto_transcrito}")
    else:
        falar("Não consegui ouvir nada, senhor.")
        
    # Limpeza
    if os.path.exists(arquivo_audio):
        os.remove(arquivo_audio)

if __name__ == "__main__":
    main()