"""
aegis_dispositivos.py — Microfone e saída de som escolhidos no Painel

- Entradas são abertas pelo WASAPI em modo COMPARTILHADO, com conversão automática para 16 kHz:
  o mesmo microfone pode estar em uso no Discord sem conflito, e qualquer microfone serve
  (webcam, headset, USB) mesmo que a taxa nativa dele seja 44,1/48 kHz.
- A escolha é guardada pelo NOME (os números dos dispositivos mudam quando algo é plugado).
- Se o dispositivo escolhido sumir (webcam desplugada), o AEGIS usa o padrão do Windows e avisa.
- Saída: a fala do AEGIS (e o player antigo) tocam pelo VLC, que aceita escolher o alto-falante.
  O Spotify usa a saída configurada no próprio aplicativo do Spotify.
"""
import json
import subprocess
import sys
import time

import numpy as np
import sounddevice as sd

import os

TAXA = 16000
_PASTA = os.path.dirname(os.path.abspath(__file__))
_MME_MAX = 31  # o MME corta os nomes em 31 caracteres


def _apis():
    return {i: a["name"] for i, a in enumerate(sd.query_hostapis())}


def _dispositivos(api_desejada, entrada=True):
    apis = _apis()
    canal = "max_input_channels" if entrada else "max_output_channels"
    saida = []
    for i, d in enumerate(sd.query_devices()):
        if d[canal] > 0 and api_desejada in apis.get(d["hostapi"], ""):
            saida.append((i, d["name"]))
    return saida


def _nomes_entrada():
    nomes = [n for _, n in _dispositivos("WASAPI")] or [n for _, n in _dispositivos("MME")
                                                       if "Mapeador" not in n and "Mapper" not in n]
    return sorted(dict.fromkeys(nomes))


def listar_entradas():
    """Nomes dos microfones como o Windows mostra (WASAPI; MME se não houver WASAPI).

    Lido num processo separado: o PortAudio só enxerga um microfone plugado depois de reiniciado,
    e reiniciá-lo aqui derrubaria o microfone que o AEGIS está usando.
    """
    try:
        r = subprocess.run([sys.executable, "-I", "-c",
                            "import json, aegis_dispositivos as d; print(json.dumps(d._nomes_entrada()))"],
                           capture_output=True, text=True, timeout=15, cwd=_PASTA,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return _nomes_entrada()


def reler_dispositivos():
    """Reinicia o PortAudio. Só chamar com NENHUM stream aberto (o núcleo faz isso ao trocar)."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        pass


def resolver_entrada(nome):
    """Devolve (índice, extra_settings) para abrir o microfone; (None, None) = padrão do Windows."""
    if not nome:
        return None, None
    for i, n in _dispositivos("WASAPI"):
        if n == nome:
            return i, sd.WasapiSettings(auto_convert=True)
    for i, n in _dispositivos("MME"):  # reserva: nome cortado em 31 caracteres
        if nome.startswith(n) or n.startswith(nome[:_MME_MAX]):
            return i, None
    return None, None


def abrir_entrada(nome, callback, blocksize=1600):
    """Abre o microfone escolhido. Devolve (stream, aviso). Nunca deixa o AEGIS sem microfone."""
    indice, extra = resolver_entrada(nome)
    aviso = ""
    if nome and indice is None:
        aviso = (f"Microfone “{nome}” não encontrado (desplugado?); usando o padrão do Windows. "
                 "Se acabou de plugar, salve a escolha de novo: o AEGIS relê os dispositivos.")
    try:
        stream = sd.RawInputStream(device=indice, samplerate=TAXA, blocksize=blocksize, dtype="int16",
                                   channels=1, callback=callback, extra_settings=extra)
    except Exception as e:
        if indice is None:
            raise
        aviso = f"Não consegui abrir “{nome}” ({type(e).__name__}); usando o padrão do Windows."
        stream = sd.RawInputStream(samplerate=TAXA, blocksize=blocksize, dtype="int16",
                                   channels=1, callback=callback)
    return stream, aviso


def testar_entrada(nome, segundos=2.0):
    """Grava alguns segundos do microfone e devolve o nível (0 a 1) para o Painel mostrar."""
    blocos = []
    stream, aviso = abrir_entrada(nome, lambda i, f, t, s: blocos.append(bytes(i)))
    with stream:
        time.sleep(segundos)
    audio = np.frombuffer(b"".join(blocos), dtype=np.int16).astype(np.float32)
    if not audio.size:
        return {"ok": False, "mensagem": "O microfone não enviou som.", "pico": 0, "medio": 0}
    pico = float(np.abs(audio).max()) / 32768
    medio = float(np.sqrt(np.mean(audio ** 2))) / 32768
    if pico < 0.01:
        msg = "Quase nenhum som. O microfone pode estar mudo ou desligado no Windows."
    elif pico < 0.08:
        msg = "Captando, mas baixo. Fale mais perto ou aumente o volume do microfone no Windows."
    else:
        msg = "Captando bem."
    return {"ok": pico >= 0.01, "mensagem": (aviso + " " + msg).strip(),
            "pico": round(pico, 3), "medio": round(medio, 4)}


# ------------------------------------------------------------------ saída (VLC)
def _vlc_saidas():
    import vlc
    p = vlc.MediaPlayer()
    lista = p.audio_output_device_enum()
    saida, d = [], lista
    while d:
        ident = d.contents.device.decode("utf-8", "replace") if d.contents.device else ""
        desc = d.contents.description.decode("utf-8", "replace") if d.contents.description else ""
        if ident:
            saida.append((ident, desc))
        d = d.contents.next
    if lista:
        vlc.libvlc_audio_output_device_list_release(lista)
    p.release()
    return saida


def listar_saidas():
    try:
        return sorted(dict.fromkeys(desc for _, desc in _vlc_saidas()))
    except Exception:
        return [n for _, n in _dispositivos("WASAPI", entrada=False)]


def aplicar_saida(player, nome):
    """Direciona um vlc.MediaPlayer para a saída escolhida (sem escolha = padrão do Windows)."""
    if not nome:
        return False
    try:
        for ident, desc in _vlc_saidas():
            if desc == nome:
                player.audio_output_device_set(None, ident)
                return True
    except Exception:
        pass
    return False


def saida_escolhida():
    try:
        import aegis_config
        return aegis_config.obter().audio.saida
    except Exception:
        return ""
