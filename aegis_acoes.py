"""
aegis_acoes.py — Ações locais do AEGIS (sem GUI, sem voz)
"""
import os
import time
import subprocess
import threading
import urllib.parse
import webbrowser

import psutil
import vlc
import yt_dlp

import aegis_spotify

CAMINHO_RIOT = r"C:\Riot Games\Riot Client\RiotClientServices.exe"

# Variável global para controlar o player de música
_vlc_player = None
_geracao = 0  # incrementa a cada play/stop; permite cancelar um download em andamento

def responder_status_pc():
    cpu = psutil.cpu_percent(interval=0.3)
    ram = psutil.virtual_memory().percent
    return f"A CPU está em {cpu:.0f} por cento e a memória RAM em {ram:.0f} por cento, senhor."

def status_gpu():
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True
        )
        info = result.stdout.strip().split(",")
        if len(info) >= 5:
            return f"GPU {info[0].strip()}: {info[1].strip()} graus, {info[2].strip()} por cento de uso, {info[3].strip()} de {info[4].strip()} megabytes de VRAM usados."
    except Exception:
        pass
    return "Não foi possível ler os dados da placa de vídeo."

# processos de cada programa da lista permitida (fechar e "já está aberto?")
PROCESSOS = {
    "chrome": ["chrome.exe"],
    "navegador": ["chrome.exe"],
    "youtube": ["chrome.exe"],
    "vscode": ["Code.exe"],
    "valorant": ["VALORANT-Win64-Shipping.exe", "VALORANT.exe"],
    "lol": ["LeagueClient.exe", "League of Legends.exe"],
    "cyberpunk": ["Cyberpunk2077.exe"],
    "whatsapp": ["WhatsApp.exe", "WhatsApp.Root.exe"],
    "spotify": ["Spotify.exe"],
}


def fechar_programa(nome_programa):
    """Fecha somente programas da lista permitida (nunca um nome arbitrário)."""
    mapa = PROCESSOS
    nomes = {"vscode": "VS Code", "whatsapp": "WhatsApp", "lol": "League of Legends",
             "chrome": "O navegador", "navegador": "O navegador", "youtube": "O navegador",
             "valorant": "Valorant", "cyberpunk": "Cyberpunk", "spotify": "Spotify"}
    chave = nome_programa.lower().strip()
    if chave not in mapa:
        import aegis_rotinas  # programas cadastrados no Painel
        if aegis_rotinas._programa_personalizado(chave, aegis_rotinas.aegis_config.obter()):
            return aegis_rotinas.fechar_programa(chave)
        return f"Não tenho permissão para fechar {nome_programa}."
    bonito = nomes.get(chave, nome_programa.capitalize())

    fechou = False
    for exe in mapa[chave]:
        r = subprocess.run(["taskkill", "/F", "/IM", exe],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        fechou = fechou or r.returncode == 0
    if fechou:
        return f"{bonito} fechado." if chave not in ("chrome", "navegador", "youtube") else "Navegador fechado."
    return f"{bonito} não parece estar aberto." if chave not in ("chrome", "navegador", "youtube") else "O navegador não parece estar aberto."

PROGRAMAS = {
    # chave: (nome falado, comando)
    "vscode":    ("VS Code", "code"),
    "chrome":    ("navegador", "start chrome"),
    "whatsapp":  ("WhatsApp", "start whatsapp://"),
    "spotify":   ("Spotify", "start spotify:"),
    "valorant":  ("Valorant", f'"{CAMINHO_RIOT}" --launch-product=valorant --launch-patchline=live'),
    "lol":       ("League of Legends", f'"{CAMINHO_RIOT}" --launch-product=league_of_legends --launch-patchline=live'),
    "cyberpunk": ("Cyberpunk 2077", "start steam://run/1091500"),
}


def bloquear_tela():
    """Bloqueia a sessão do Windows, como Win+L. Não desliga nem encerra nada."""
    import ctypes
    if not ctypes.windll.user32.LockWorkStation():
        raise OSError("o Windows recusou o bloqueio da tela")
    return "Tela bloqueada."


def abrir_programa(nome_programa):
    """Abre somente programas da lista permitida (nunca um comando arbitrário)."""
    chave = nome_programa.lower().strip()
    if chave not in PROGRAMAS:
        import aegis_rotinas  # programas cadastrados no Painel
        if aegis_rotinas._programa_personalizado(chave, aegis_rotinas.aegis_config.obter()):
            return aegis_rotinas.abrir_programa(chave)
        return f"Não tenho permissão para abrir {nome_programa}."
    nome, comando = PROGRAMAS[chave]
    try:
        subprocess.Popen(comando, shell=True)
        return f"Abrindo o {nome}."
    except Exception as e:
        return f"Erro ao abrir o {nome}: {e}"


def tocar_musica(termo, log=print):
    """Toca no aplicativo do Spotify do PC (padrão). Sem a API configurada, abre a busca do Spotify."""
    termo = termo.strip()
    if not termo:
        return "Qual música o senhor quer ouvir?"
    if aegis_spotify.configurado():
        try:
            if aegis_spotify.eh_curtidas(termo):
                aleatorio = aegis_spotify.pede_aleatorio(termo)
                log(f"MÍDIA: Spotify -> Curtidas{' (aleatório)' if aleatorio else ''}")
                return aegis_spotify.tocar_curtidas(aleatorio)
            log(f"MÍDIA: Spotify -> '{termo}'")
            return aegis_spotify.tocar(termo)
        except Exception as e:
            log(f"MÍDIA: falha no Spotify: {e}")
            return f"Não consegui tocar no Spotify: {e}"
    log("MÍDIA: Spotify sem API configurada; abrindo a busca.")
    return abrir_spotify(termo) + " Para eu dar o play sozinho, conecte a API do Spotify."


def primeiro_video(termo):
    """Id do primeiro vídeo do YouTube para o termo (só consulta, não baixa nada)."""
    opts = {"quiet": True, "extract_flat": True, "noplaylist": True, "compat_opts": {"no-certifi"}}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch1:{termo}", download=False)
    entradas = info.get("entries") or []
    return entradas[0]["id"] if entradas else None


def tocar_no_navegador(termo, log=print):
    """Abre o Chrome já tocando o primeiro resultado do YouTube."""
    termo = termo.strip()
    if not termo:
        return abrir_youtube("")
    try:
        vid = primeiro_video(termo)
    except Exception as e:
        log(f"MÍDIA: busca no YouTube falhou: {e}")
        vid = None
    if vid:
        url = f"https://www.youtube.com/watch?v={urllib.parse.quote(vid)}"
    else:
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(termo)
    subprocess.Popen(["cmd", "/c", "start", "", "chrome", url])
    return f"Tocando {termo} no YouTube, no navegador."


def controlar_musica(acao, valor=None):
    """Controle do Spotify: pausar, continuar, proxima, anterior, volume, tocando."""
    if not aegis_spotify.configurado():
        return "Conecte a API do Spotify para eu controlar a música."
    funcoes = {"pausar": aegis_spotify.pausar, "continuar": aegis_spotify.continuar,
               "proxima": aegis_spotify.proxima, "anterior": aegis_spotify.anterior,
               "tocando": aegis_spotify.tocando_agora}
    try:
        if acao == "volume":
            return aegis_spotify.volume(valor if valor is not None else 50)
        if acao in funcoes:
            return funcoes[acao]()
    except Exception as e:
        return f"Não consegui controlar o Spotify: {e}"
    return "Não conheço esse controle de música."


def pesquisar_imagem(termo):
    query = urllib.parse.quote(termo)
    url = f"https://www.google.com/search?tbm=isch&q={query}"
    try:
        webbrowser.open(url)
        return f"Pesquisando imagens de '{termo}' no navegador."
    except Exception as e:
        return f"Erro ao abrir pesquisa de imagem: {e}"

def abrir_spotify(termo):
    try:
        subprocess.Popen(f'start spotify:search:{termo}', shell=True)
        return f"Abrindo o Spotify e buscando por {termo}."
    except Exception as e:
        return f"Erro ao abrir o Spotify: {e}"

def abrir_youtube(termo):
    try:
        if not termo.strip():
            webbrowser.open("https://www.youtube.com")
            return "Abrindo o YouTube."
        query = urllib.parse.quote(termo)
        url = f"https://www.youtube.com/results?search_query={query}"
        webbrowser.open(url)
        return f"Abrindo o YouTube e buscando por {termo}."
    except Exception as e:
        return f"Erro ao abrir o YouTube: {e}"

def parar_musica():
    global _vlc_player, _geracao
    _geracao += 1  # cancela qualquer música que ainda esteja sendo baixada
    parou = False
    if _vlc_player:
        try:
            _vlc_player.stop()
            _vlc_player = None
            parou = True
        except Exception:
            pass
    if aegis_spotify.configurado():
        try:
            aegis_spotify.pausar()
            parou = True
        except Exception:
            pass
    return "Música interrompida." if parou else "Não há música tocando no momento."

def tocar_musica_background(termo_busca, log):
    global _vlc_player, _geracao
    _geracao += 1
    minha_geracao = _geracao
    base = "musica_aegis"
    for ext in (".webm", ".m4a", ".mp3"):
        if os.path.exists(base + ext):
            try:
                os.remove(base + ext)
            except Exception:
                pass

    log(f"MÍDIA: Procurando '{termo_busca}'...")
    opts = {"format": "bestaudio/best", "outtmpl": base + ".%(ext)s",
            "noplaylist": True, "quiet": True, "noprogress": True,
            "compat_opts": {"no-certifi"}}  # usa os certificados do Windows (verificação continua ligada)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{termo_busca}", download=True)
            arquivo = f"{base}.{info['entries'][0]['ext']}"

        if minha_geracao != _geracao:
            log("MÍDIA: Reprodução cancelada.")
            return

        if os.path.exists(arquivo):
            log("MÍDIA: Reproduzindo...")
            
            # Para a música anterior, se houver
            if _vlc_player:
                try:
                    _vlc_player.stop()
                except Exception:
                    pass
            
            # Inicia a nova música
            _vlc_player = vlc.MediaPlayer(arquivo)
            _vlc_player.play()
            import aegis_dispositivos  # alto-falante escolhido no Painel
            aegis_dispositivos.aplicar_saida(_vlc_player, aegis_dispositivos.saida_escolhida())
            
    except Exception as e:
        log(f"Erro no streaming: {e}")

def executar_comando_local(resposta, log):
    """Interpreta tags RUN: no texto, executa a ação e devolve só a fala."""
    texto = resposta

    if "RUN:parar_musica" in resposta:
        texto = resposta.replace("RUN:parar_musica", parar_musica()).strip()
    elif "RUN:spotify_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:spotify_" in p][0]
        termo = tag.replace("RUN:spotify_", "").replace("_", " ").strip()
        texto = resposta.replace(tag, abrir_spotify(termo)).strip()
    elif "RUN:youtube_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:youtube_" in p][0]
        termo = tag.replace("RUN:youtube_", "").replace("_", " ").strip()
        texto = resposta.replace(tag, abrir_youtube(termo)).strip()
    elif "RUN:navegador_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:navegador_" in p][0]
        termo = tag.replace("RUN:navegador_", "").replace("_", " ").strip()
        texto = tocar_no_navegador(termo, log)
    elif "RUN:play_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:play_" in p][0]
        termo = tag.replace("RUN:play_", "").replace("_", " ").strip()
        texto = tocar_musica(termo, log)
    elif "RUN:musica_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:musica_" in p][0]
        partes = tag.replace("RUN:musica_", "").split("_")
        valor = int(partes[1]) if len(partes) > 1 and partes[1].isdigit() else None
        texto = controlar_musica(partes[0], valor)
    elif "RUN:status_pc" in resposta:
        texto = resposta.replace("RUN:status_pc", responder_status_pc()).strip()
    elif "RUN:status_gpu" in resposta:
        texto = resposta.replace("RUN:status_gpu", status_gpu()).strip()
    elif "RUN:fechar_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:fechar_" in p][0]
        nome = tag.replace("RUN:fechar_", "").replace("_", " ").strip()
        log(f"SISTEMA: Fechando {nome}...")
        texto = resposta.replace(tag, fechar_programa(nome)).strip()
    elif "RUN:pesquisar_imagem_" in resposta:
        tag = [p for p in resposta.split(" ") if "RUN:pesquisar_imagem_" in p][0]
        termo = tag.replace("RUN:pesquisar_imagem_", "").replace("_", " ").strip()
        texto = resposta.replace(tag, pesquisar_imagem(termo)).strip()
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