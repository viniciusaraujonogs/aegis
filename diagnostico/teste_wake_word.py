import os
import json
import queue
import sounddevice as sd
import vosk

VOSK_MODEL_PATH = "vosk-model-small-pt-0.3"
vosk.SetLogLevel(-1)
model = vosk.Model(VOSK_MODEL_PATH)

q = queue.Queue()
def callback(indata, frames, time, status):
    q.put(bytes(indata))

print("=" * 55)
print("CALIBRADOR DE WAKE WORD — Fale as palavras no microfone")
print("=" * 55)

with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype='int16', channels=1, callback=callback):
    rec = vosk.KaldiRecognizer(model, 16000)
    
    while True:
        data = q.get()
        if rec.AcceptWaveform(data):
            result = json.loads(rec.Result())
            texto = result.get("text", "").lower()
            if texto:
                print(f"Ouvi: '{texto}'")