"""
aegis_audio.py — Captura de comando por voz com detecção de fim de fala

Substitui a gravação fixa de 5 segundos: grava a partir do momento em que
você começa a falar e para ~0.9s depois de você terminar.
Não depende de microfone nem de interface, então é testável sozinho:  python aegis_audio.py
"""
from collections import deque

import numpy as np

TAXA = 16000          # Hz (mono, int16)
PASSO_ESPERA = 0.3    # s que cada "obter_bloco" espera antes de devolver None


def rms(bloco_bytes):
    pcm = np.frombuffer(bloco_bytes, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(pcm ** 2))) if pcm.size else 0.0


def coletar_fala(obter_bloco, limiar, espera_fala=5.0, silencio_fim=0.9,
                 max_total=12.0, pre_roll=3):
    """
    obter_bloco(timeout) -> bytes (int16 mono 16 kHz) ou None se nada chegou.
    limiar: RMS acima do qual o bloco conta como voz.
    Devolve um array float32 em [-1, 1] pronto para o Whisper, ou None se
    ninguém falou dentro de `espera_fala` segundos.
    O tempo é contado pela duração dos blocos (determinístico e testável).
    """
    pre = deque(maxlen=pre_roll)   # guarda o começo da palavra, antes de passar do limiar
    blocos, falou, silencio, decorrido = [], False, 0.0, 0.0

    while decorrido < max_total:
        if not falou and decorrido >= espera_fala:
            return None
        b = obter_bloco(PASSO_ESPERA)
        if b is None:
            decorrido += PASSO_ESPERA
            continue
        dur = len(b) / 2 / TAXA
        decorrido += dur

        if rms(b) > limiar:
            if not falou:
                blocos.extend(pre)
                falou = True
            blocos.append(b)
            silencio = 0.0
        elif falou:
            blocos.append(b)
            silencio += dur
            if silencio >= silencio_fim:
                break
        else:
            pre.append(b)

    if not falou:
        return None
    pcm = np.frombuffer(b"".join(blocos), dtype=np.int16).astype(np.float32)
    return pcm / 32768.0


def normalizar(audio, alvo=0.7, ganho_max=8.0):
    """Ajusta o volume de um microfone fraco para um pico ~alvo (sem estourar, ganho limitado)."""
    if audio is None or not len(audio):
        return audio
    pico = float(np.max(np.abs(audio)))
    if pico <= 0:
        return audio
    ganho = min(ganho_max, alvo / pico)
    if ganho <= 1.0:
        return audio
    return (audio * ganho).astype(np.float32)


# ==========================================
# AUTOTESTE com áudio sintético
# ==========================================
def _bloco(amplitude, dur=0.1):
    n = int(TAXA * dur)
    ruido = np.random.randint(-amplitude, amplitude + 1, n).astype(np.int16)
    return ruido.tobytes()


def _fonte(sequencia):
    it = iter(sequencia)
    return lambda timeout: next(it, None)


def autoteste():
    np.random.seed(0)
    ok = True

    # 1) 0.5s de silêncio + 1.0s de fala + silêncio longo -> corta ~0.9s depois da fala
    seq = [_bloco(20)] * 5 + [_bloco(3000)] * 10 + [_bloco(20)] * 30
    audio = coletar_fala(_fonte(seq), limiar=400)
    dur = None if audio is None else len(audio) / TAXA
    r1 = audio is not None and 1.8 <= dur <= 2.4
    print("OK  " if r1 else "FALHA", f"fala + silêncio: duração={dur}s (esperado ~1.0 fala + 0.9 silêncio + pré-roll 0.3)")
    ok &= r1

    # 2) só silêncio -> None depois de espera_fala
    audio = coletar_fala(_fonte([_bloco(20)] * 200), limiar=400, espera_fala=3.0)
    r2 = audio is None
    print("OK  " if r2 else "FALHA", "só silêncio -> None")
    ok &= r2

    # 3) fala contínua sem parar -> corta em max_total
    audio = coletar_fala(_fonte([_bloco(3000)] * 500), limiar=400, max_total=4.0)
    r3 = audio is not None and abs(len(audio) / TAXA - 4.0) < 0.3
    print("OK  " if r3 else "FALHA", f"fala contínua -> corta em ~4s (obtido {len(audio) / TAXA:.1f}s)")
    ok &= r3

    # 4) pausa curta no meio da frase (0.4s) NÃO deve encerrar
    seq = [_bloco(3000)] * 5 + [_bloco(20)] * 4 + [_bloco(3000)] * 5 + [_bloco(20)] * 30
    audio = coletar_fala(_fonte(seq), limiar=400)
    r4 = audio is not None and len(audio) / TAXA >= 1.8
    print("OK  " if r4 else "FALHA", f"pausa curta no meio não corta (duração={len(audio) / TAXA:.1f}s)")
    ok &= r4

    print("\nTUDO OK" if ok else "\nHÁ FALHAS")
    return ok


if __name__ == "__main__":
    autoteste()