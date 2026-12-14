"""
aegis_spotify.py — Controle do Spotify pela API oficial (Web API)

Toca de verdade no aplicativo do Spotify do PC (precisa de conta Premium).

Configuração (uma vez):
  1. Crie um app em https://developer.spotify.com/dashboard
     - Redirect URI:  http://127.0.0.1:8888/callback
     - API usada:     Web API
  2. Copie o "Client ID" e grave na variável de ambiente do Windows
     AEGIS_SPOTIFY_CLIENT_ID (o Client ID não é segredo; NÃO há client secret,
     usamos o fluxo PKCE).
  3. Rode:  .venv\\Scripts\\python.exe aegis_spotify.py login
     e autorize no navegador (o login é feito por você no site do Spotify).

O token fica em %USERPROFILE%\\.aegis\\spotify_token.json (só neste PC).
Permissões pedidas: ler e controlar a reprodução. Nada de playlists, perfil ou e-mail.
"""
import base64
import difflib
import re
import hashlib
import http.server
import json
import os
import random
import secrets
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

def _variavel_usuario(nome):
    """Lê a variável do processo; se faltar, a variável de usuário salva no Windows.

    Terminais abertos antes de a variável ser criada não a recebem, e o AEGIS achava que o
    Spotify não estava conectado. O Client ID não é segredo (o login usa PKCE).
    """
    valor = os.getenv(nome, "").strip()
    if valor or os.name != "nt":
        return valor
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as chave:
            return str(winreg.QueryValueEx(chave, nome)[0]).strip()
    except OSError:
        return ""


CLIENT_ID = _variavel_usuario("AEGIS_SPOTIFY_CLIENT_ID")
REDIRECT = "http://127.0.0.1:8888/callback"
# user-library-read: ler a lista de Curtidas (só leitura; o AEGIS não curte nem remove nada)
ESCOPOS = "user-read-playback-state user-modify-playback-state user-library-read"
# Fora do AppData de propósito: arquivos criados em AppData\Local por apps empacotados (como o
# terminal do app do Claude) vão para uma cópia privada que o AEGIS aberto pelo usuário não enxerga.
PASTA = os.path.join(os.path.expanduser("~"), ".aegis")
ARQ_TOKEN = os.path.join(PASTA, "spotify_token.json")
_ARQ_ANTIGO = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "aegis", "spotify_token.json")


def _migrar_token():
    """Traz o token do local antigo (até a v3.2.1) para a pasta nova, uma vez."""
    if os.path.exists(ARQ_TOKEN) or not os.path.exists(_ARQ_ANTIGO):
        return
    try:
        os.makedirs(PASTA, exist_ok=True)
        with open(_ARQ_ANTIGO, encoding="utf-8") as f:
            dados = f.read()
        json.loads(dados)  # só copia se for um token válido
        with open(ARQ_TOKEN, "w", encoding="utf-8") as f:
            f.write(dados)
    except (OSError, ValueError):
        pass


_migrar_token()
API = "https://api.spotify.com/v1"
CONTAS = "https://accounts.spotify.com"

_CTX = ssl.create_default_context()  # no Windows já inclui os certificados do sistema
_trava = threading.Lock()


class ErroSpotify(Exception):
    pass


# ------------------------------------------------------------------ token
def configurado():
    return bool(CLIENT_ID) and os.path.exists(ARQ_TOKEN)


def _ler_token():
    try:
        with open(ARQ_TOKEN, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _gravar_token(dados):
    os.makedirs(PASTA, exist_ok=True)
    antigo = _ler_token() or {}
    dados.setdefault("refresh_token", antigo.get("refresh_token"))
    dados["expira_em"] = time.time() + int(dados.get("expires_in", 3600)) - 60
    with open(ARQ_TOKEN, "w", encoding="utf-8") as f:
        json.dump(dados, f)
    return dados


def _post_form(url, campos):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(campos).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15, context=_CTX) as r:
        return json.load(r)


def _token_valido():
    with _trava:
        tok = _ler_token()
        if not tok or not tok.get("refresh_token"):
            raise ErroSpotify("Spotify não conectado. Rode: aegis_spotify.py login")
        if time.time() < tok.get("expira_em", 0):
            return tok["access_token"]
        novo = _post_form(CONTAS + "/api/token", {
            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": CLIENT_ID})
        return _gravar_token(novo)["access_token"]


def login():
    """Fluxo PKCE: abre o navegador, você autoriza, o código volta para 127.0.0.1:8888."""
    if not CLIENT_ID:
        print("Defina AEGIS_SPOTIFY_CLIENT_ID antes (veja o topo deste arquivo).")
        return False
    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    estado = secrets.token_urlsafe(16)
    url = CONTAS + "/authorize?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID, "response_type": "code", "redirect_uri": REDIRECT, "scope": ESCOPOS,
        "code_challenge_method": "S256", "code_challenge": desafio, "state": estado,
        "show_dialog": "true"})  # sempre mostra a tela, com a opção de trocar de conta
    resultado = {}

    class Retorno(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == estado and "code" in q:
                resultado["code"] = q["code"][0]
                msg = "AEGIS conectado ao Spotify. Pode fechar esta aba."
            else:
                msg = "Autorização recusada ou inválida."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(msg.encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 8888), Retorno)
    srv.timeout = 180
    print("Abrindo o navegador para autorizar o AEGIS no Spotify...")
    webbrowser.open(url)
    srv.handle_request()
    srv.server_close()
    if "code" not in resultado:
        print("Não autorizado.")
        return False
    _gravar_token(_post_form(CONTAS + "/api/token", {
        "grant_type": "authorization_code", "code": resultado["code"], "redirect_uri": REDIRECT,
        "client_id": CLIENT_ID, "code_verifier": verificador}))
    print("Pronto! Token salvo em", ARQ_TOKEN)
    return True


# ------------------------------------------------------------------ API
def _api(metodo, caminho, corpo=None, consulta=None):
    url = API + caminho + ("?" + urllib.parse.urlencode(consulta) if consulta else "")
    dados = json.dumps(corpo).encode() if corpo is not None else (b"" if metodo in ("PUT", "POST") else None)
    req = urllib.request.Request(url, data=dados, method=metodo, headers={
        "Authorization": "Bearer " + _token_valido(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15, context=_CTX) as r:
            txt = r.read()
            try:
                return json.loads(txt) if txt else None
            except ValueError:  # alguns comandos (next, pause) devolvem só um código em texto
                return None
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", "ignore")[:200]
        if e.code == 403 and "PREMIUM" in detalhe.upper():
            raise ErroSpotify("O controle do Spotify exige conta Premium.")
        if e.code == 404:
            raise ErroSpotify("Nenhum Spotify ativo encontrado.")
        raise ErroSpotify(f"Spotify respondeu {e.code}: {detalhe}")


def _dispositivo():
    """Devolve o id do Spotify deste PC; abre o aplicativo se precisar."""
    def procurar():
        devs = (_api("GET", "/me/player/devices") or {}).get("devices", [])
        pcs = [d for d in devs if d.get("type") == "Computer"]
        escolha = next((d for d in pcs if d.get("is_active")), None) or (pcs[0] if pcs else None) \
            or next((d for d in devs if d.get("is_active")), None)
        return escolha["id"] if escolha else None

    dev = procurar()
    if dev:
        return dev
    subprocess.Popen("start spotify:", shell=True)
    for _ in range(20):  # até ~10 s para o app abrir e aparecer na conta
        time.sleep(0.5)
        dev = procurar()
        if dev:
            return dev
    raise ErroSpotify("O Spotify não apareceu. Abra o aplicativo e tente de novo.")


_IGNORAR = {"do", "da", "de", "dos", "das", "o", "a", "the", "by", "no", "na", "spotify", "musica", "música"}


def _palavras(texto):
    return [p for p in re.findall(r"\w+", texto.lower()) if p not in _IGNORAR]


def _pontuar(termo, faixa):
    """Quanto o que foi falado combina com 'nome + artistas' (tolera erro de transcrição)."""
    alvo = _palavras(faixa.get("name", "") + " " + " ".join(a["name"] for a in faixa.get("artists", [])))
    if not alvo:
        return 0.0
    return sum(max(difflib.SequenceMatcher(None, p, a).ratio() for a in alvo) for p in _palavras(termo))


def buscar(termo):
    # com limit=1 a busca do Spotify às vezes devolve um resultado estranho; pedimos 5 e escolhemos
    r = _api("GET", "/search", consulta={"q": termo, "type": "track", "limit": 5})
    itens = (r or {}).get("tracks", {}).get("items", [])
    if not itens:
        return None
    return max(enumerate(itens), key=lambda par: _pontuar(termo, par[1]) - 0.05 * par[0])[1]


def tocar(termo):
    faixa = buscar(termo)
    if not faixa:
        return f"Não encontrei {termo} no Spotify."
    dev = _dispositivo()
    album = (faixa.get("album") or {}).get("uri")
    # toca dentro do álbum: assim "próxima" e "anterior" têm para onde ir
    corpo = {"context_uri": album, "offset": {"uri": faixa["uri"]}} if album else {"uris": [faixa["uri"]]}
    _api("PUT", "/me/player/play", corpo, {"device_id": dev})
    artista = ", ".join(a["name"] for a in faixa.get("artists", [])[:2])
    return f"Tocando {faixa['name']}, de {artista}, no Spotify."


# ------------------------------------------------------------------ curtidas
_RE_CURTIDAS = re.compile(r"\b(curtidas?|que eu curti|favoritas|liked songs|minha biblioteca)\b")
_RE_ALEATORIO = re.compile(r"\b(aleatori\w*|embaralh\w*|misturad\w*|shuffle)\b")
MAX_CURTIDAS = 200


def _sem_acento(texto):
    import unicodedata
    t = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def eh_curtidas(termo):
    """"minhas curtidas", "músicas curtidas", "as que eu curti", "minhas favoritas"…"""
    return bool(_RE_CURTIDAS.search(_sem_acento(termo)))


def pede_aleatorio(termo):
    return bool(_RE_ALEATORIO.search(_sem_acento(termo)))


def tem_escopo(escopo):
    return escopo in ((_ler_token() or {}).get("scope") or "").split()


def tocar_curtidas(aleatorio=False):
    """Toca a lista de Curtidas: em ordem (mais recentes primeiro) ou embaralhada."""
    if not tem_escopo("user-library-read"):
        raise ErroSpotify("falta permissão para ler suas Curtidas. Refaça o login uma vez: "
                          ".venv\\Scripts\\python.exe aegis_spotify.py login")
    paginas = MAX_CURTIDAS // 50 if aleatorio else 1
    uris = []
    for i in range(paginas):
        r = _api("GET", "/me/tracks", consulta={"limit": 50, "offset": i * 50}) or {}
        itens = r.get("items", [])
        uris += [it["track"]["uri"] for it in itens if (it.get("track") or {}).get("uri")]
        if not r.get("next"):
            break
    if not uris:
        return "Sua lista de Curtidas está vazia, senhor."
    if aleatorio:
        random.shuffle(uris)
    dev = _dispositivo()
    _api("PUT", "/me/player/play", {"uris": uris}, {"device_id": dev})
    jeito = "em ordem aleatória" if aleatorio else "começando pelas mais recentes"
    return f"Tocando suas Curtidas no Spotify, {jeito}."


def pausar():
    _api("PUT", "/me/player/pause")
    return "Música pausada."


def continuar():
    _api("PUT", "/me/player/play", consulta={"device_id": _dispositivo()})
    return "Continuando a música."


def proxima():
    _api("POST", "/me/player/next")
    return "Próxima música."


def anterior():
    _api("POST", "/me/player/previous")
    return "Música anterior."


def volume(porcento):
    p = max(0, min(100, int(porcento)))
    _api("PUT", "/me/player/volume", consulta={"volume_percent": p})
    return f"Volume em {p} por cento."


def estado():
    """{"tocando": bool, "volume": int|None} do player, ou None sem player ativo (modos usam
    para desfazer: voltar o volume e retomar a música que estava tocando)."""
    r = _api("GET", "/me/player")
    if not r:
        return None
    return {"tocando": bool(r.get("is_playing")), "volume": (r.get("device") or {}).get("volume_percent")}


def tocando_agora():
    r = _api("GET", "/me/player/currently-playing")
    if not r or not r.get("item"):
        return "Nada tocando no Spotify agora."
    it = r["item"]
    return f"Está tocando {it['name']}, de {', '.join(a['name'] for a in it['artists'][:2])}."


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "login":
        login()
    elif len(sys.argv) > 1 and sys.argv[1] == "curtidas":
        print(tocar_curtidas(aleatorio="aleatorio" in sys.argv[2:]))
    elif len(sys.argv) > 2 and sys.argv[1] == "tocar":
        print(tocar(" ".join(sys.argv[2:])))
    else:
        print(__doc__)
