"""
aegis_acoes.py — Ações locais do AEGIS (sem GUI, sem voz)
"""
import os
import time
import subprocess
import threading

import psutil
import vlc
import yt_dlp

CAMINHO_RIOT = r"C:\Riot Games\Riot Client\RiotClientServices.exe"

def responder_status_pc():
    cpu = psutil.cpu_percent(interval=0.3)
    ram = psutil.virtual_memory().percent
    return f"A CPU está em {cpu:.0f} por cento e a memória RAM em {ram:.0f} por cento, senhor."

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
        "noplaylist": True, "quiet": True, "noprogress": True}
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
    elif "RUN:status_pc" in resposta:
        texto = resposta.replace("RUN:status_pc", responder_status_pc()).strip()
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