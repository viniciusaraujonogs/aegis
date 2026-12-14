"""
aegis_web.py — Interface estilo J.A.R.V.I.S. do AEGIS (v3.0)

    .venv\\Scripts\\python.exe aegis_web.py              # janela nativa (pywebview)
    .venv\\Scripts\\python.exe aegis_web.py --navegador  # abre no navegador padrão
    .venv\\Scripts\\python.exe aegis_web.py --sem-nucleo # só a interface (teste visual, sem microfone)

Arquitetura:
    aegis_nucleo (microfone, cérebro, fala)  --eventos-->  FastAPI /ws  -->  web/ (HTML + Three.js)
    web/  --{acao: ouvir | texto | parar_musica}-->  /ws  -->  aegis_nucleo

Segurança: o servidor escuta só em 127.0.0.1 e o WebSocket exige um token aleatório
gerado a cada execução (outro site aberto no navegador não consegue mandar comandos).
"""
import os
import sys
import json
import time
import asyncio
import secrets
import argparse
import threading
import subprocess
import webbrowser
from collections import deque
from contextlib import asynccontextmanager

import psutil
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

RAIZ = os.path.dirname(os.path.abspath(__file__))
PASTA_WEB = os.path.join(RAIZ, "web")
HOST = "127.0.0.1"
PORTA = int(os.environ.get("AEGIS_PORTA", "8765"))
TOKEN = os.environ.get("AEGIS_TOKEN") or secrets.token_urlsafe(24)
MAX_HISTORICO = 300


class Ponte:
    """Leva eventos das threads do núcleo para os clientes WebSocket (loop asyncio)."""

    def __init__(self):
        self.loop = None
        self.clientes = set()
        self.historico = deque(maxlen=MAX_HISTORICO)  # quem conecta depois recebe o passado
        self.estado = "iniciando"
        self.nucleo = None

    def emitir(self, evento):  # chamado de qualquer thread
        evento.setdefault("t", time.time())
        if evento.get("tipo") == "status":
            self.estado = evento["estado"]
        if evento.get("tipo") in ("log", "voce", "fala"):
            self.historico.append(evento)
        if evento.get("tipo") == "agente" and JANELAS._normal:
            # durante o agente de computador a janela vira o orbe mini (não atrapalha a tela)
            threading.Thread(target=JANELAS.mini if evento.get("ativo") else JANELAS.normal,
                             daemon=True).start()
        if self.loop:
            self.loop.call_soon_threadsafe(asyncio.ensure_future, self._enviar_todos(evento))

    async def _enviar_todos(self, evento):
        texto = json.dumps(evento, ensure_ascii=False)
        for ws in list(self.clientes):
            try:
                await ws.send_text(texto)
            except Exception:
                self.clientes.discard(ws)


ponte = Ponte()


# ---------------------------------------------------------------- app
@asynccontextmanager
async def ciclo_de_vida(app):
    ponte.loop = asyncio.get_running_loop()
    if ponte.nucleo:
        ponte.nucleo.iniciar()
    yield
    if ponte.nucleo:
        ponte.nucleo.encerrar()


app = FastAPI(lifespan=ciclo_de_vida, docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/")
async def index():
    return FileResponse(os.path.join(PASTA_WEB, "index.html"))


@app.middleware("http")
async def sem_cache(request, call_next):
    """Arquivos locais mudam a cada versão: o navegador sempre revalida (ETag), nunca usa cópia velha."""
    resposta = await call_next(request)
    resposta.headers["Cache-Control"] = "no-cache"
    return resposta


@app.get("/painel")
async def painel():
    return FileResponse(os.path.join(PASTA_WEB, "painel.html"))


app.mount("/static", StaticFiles(directory=PASTA_WEB), name="static")

# ---------------------------------------------------------------- painel de configuração
import aegis_config  # noqa: E402
import aegis_painel_api  # noqa: E402

aegis_painel_api.contexto.update(
    token=TOKEN, origens=(f"http://{HOST}:{PORTA}", f"http://localhost:{PORTA}"),
    nucleo=lambda: ponte.nucleo)
app.include_router(aegis_painel_api.api)
# janelas abertas recebem a configuração nova na hora (ex.: o chip do motor)
aegis_config.ao_mudar(lambda cfg: ponte.emitir({"tipo": "config", "motor": _descricao_motor(),
                                                "ativacao": _palavra_ativacao()}))


def _origem_permitida(ws):
    origem = ws.headers.get("origin")
    return origem in (None, f"http://{HOST}:{PORTA}", f"http://localhost:{PORTA}")


def _modo_ativo():
    import aegis_modos
    e = aegis_modos.ativo()
    return {"id": e["id"], "nome": e["nome"]} if e else None


@app.websocket("/ws")
async def websocket(ws: WebSocket):
    if ws.query_params.get("token") != TOKEN or not _origem_permitida(ws):
        await ws.close(code=1008)
        return
    await ws.accept()
    ponte.clientes.add(ws)
    await ws.send_text(json.dumps({
        "tipo": "inicial", "estado": ponte.estado, "historico": list(ponte.historico),
        "motor": _descricao_motor(), "nucleo": ponte.nucleo is not None,
        "ativacao": _palavra_ativacao(), "modo": _modo_ativo(),
    }, ensure_ascii=False))
    try:
        while True:
            try:
                msg = json.loads(await ws.receive_text())
            except json.JSONDecodeError:
                continue
            await asyncio.to_thread(_tratar_comando, msg)
    except WebSocketDisconnect:
        pass
    finally:
        ponte.clientes.discard(ws)


def _palavra_ativacao():
    p = aegis_config.obter().ativacao.palavras[0]
    return p[:1].upper() + p[1:]


def _descricao_motor():
    import aegis_claude
    if aegis_claude.disponivel():
        return {"nome": "Claude", "modelo": aegis_claude.MODELO, "local": False}
    return {"nome": "Ollama", "modelo": "qwen3:8b", "local": True}


def _tratar_comando(msg):
    acao = msg.get("acao")
    n = ponte.nucleo
    if n is None:
        ponte.emitir({"tipo": "log", "nivel": "aviso", "texto": "Núcleo desligado (modo --sem-nucleo)."})
        return
    if acao == "ouvir":
        n.forcar_escuta()
    elif acao == "texto":
        n.comando_texto(str(msg.get("texto", ""))[:500])
    elif acao == "parar_musica":
        n.falar(n.parar_musica())
    elif acao == "parar_agente":
        n.parar_agente()


# ---------------------------------------------------------------- execução
def _rodar_servidor():
    config = uvicorn.Config(app, host=HOST, port=PORTA, log_level="warning")
    uvicorn.Server(config).run()


def _esperar_servidor(timeout=15):
    import socket
    limite = time.time() + timeout
    while time.time() < limite:
        try:
            with socket.create_connection((HOST, PORTA), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.2)
    return False


TAMANHO_NORMAL = (496, 680)       # trilho de seções + orbe e comandos
TAMANHO_COM_PAINEL = (1340, 760)  # orbe + Painel lado a lado (padrão)
TAMANHO_MINI = 132


class ApiJanelas:
    """Funções que o JavaScript chama via window.pywebview.api (só na janela nativa)."""

    def __init__(self):
        self._normal = None
        self._mini = None
        self._maximizada = False   # atualizado pelos eventos da janela (maximizar/restaurar)
        self._alargou = False      # a engrenagem alargou a janela e deve devolver o tamanho

    def _ao_maximizar(self):
        self._maximizada = True
        self._alargou = False

    def _ao_restaurar(self):
        self._maximizada = False

    def _esta_maximizada(self):
        if self._maximizada:
            return True
        try:   # Windows (WinForms): confere o estado real, caso algum evento tenha se perdido
            return str(self._normal.native.WindowState) == "Maximized"
        except Exception:
            return False

    def mini(self):
        self._normal.hide()
        self._mini.show()

    def normal(self):
        self._mini.hide()
        self._normal.show()
        self._normal.restore()

    def ajustar_largura(self, com_painel):
        """Engrenagem: alarga a janela para o Painel ao lado, ou volta ao tamanho compacto.

        Maximizada (ou já larga o bastante) a janela fica como está: só o layout muda. Antes,
        o resize tirava a janela da tela cheia a cada clique na engrenagem.
        """
        try:
            if self._esta_maximizada():
                return
            if com_painel:
                if self._normal.width >= TAMANHO_COM_PAINEL[0]:
                    return
                self._normal.resize(*TAMANHO_COM_PAINEL)
                self._alargou = True
            elif self._alargou:
                self._normal.resize(*TAMANHO_NORMAL)
                self._alargou = False
        except Exception:
            pass  # fechando: o layout se ajusta sozinho

    def escolher_exe(self):
        """Seletor de arquivo nativo para cadastrar um programa (.exe)."""
        import webview
        r = self._normal.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False,
                                      file_types=("Programas (*.exe)",))
        return r[0] if r else ""

    def escolher_pasta(self):
        """Seletor de pasta nativo para autorizar um workspace do agente."""
        import webview
        r = self._normal.create_file_dialog(webview.FileDialog.FOLDER, allow_multiple=False)
        return r[0] if r else ""


JANELAS = ApiJanelas()


def _abrir_janelas(url):
    import webview

    api = JANELAS
    api._normal = webview.create_window(
        "AEGIS OS", url, width=TAMANHO_COM_PAINEL[0], height=TAMANHO_COM_PAINEL[1],
        min_size=(360, 520), background_color="#05070d", js_api=api)
    api._alargou = True   # nasce no tamanho com Painel; pode voltar ao compacto se ele estiver fechado

    # janela mini: sem borda, sempre por cima, centralizada no topo da tela
    try:
        largura_tela = webview.screens[0].width
    except Exception:
        largura_tela = 1920
    api._mini = webview.create_window(
        "AEGIS mini", url + "&modo=mini", width=TAMANHO_MINI, height=TAMANHO_MINI,
        x=(largura_tela - TAMANHO_MINI) // 2, y=6, frameless=True, easy_drag=True,
        on_top=True, resizable=False, hidden=True, background_color="#05070d", js_api=api)

    # fechar a janela principal encerra o AEGIS (a mini, escondida, não segura o processo)
    api._normal.events.closed += lambda: os._exit(0)
    api._normal.events.maximized += api._ao_maximizar
    api._normal.events.restored += api._ao_restaurar
    webview.start()


def main():
    os.chdir(RAIZ)  # modelos e arquivos temporários são relativos à pasta do projeto
    p = argparse.ArgumentParser(description="AEGIS OS — interface web")
    p.add_argument("--navegador", action="store_true", help="abrir no navegador padrão em vez da janela nativa")
    p.add_argument("--sem-nucleo", action="store_true", help="não iniciar microfone/cérebro (teste visual)")
    p.add_argument("--so-servidor", action="store_true", help="só sobe o servidor e mostra o endereço")
    args = p.parse_args()

    if not args.sem_nucleo:
        from aegis_nucleo import Nucleo
        ponte.nucleo = Nucleo(ponte.emitir)

    threading.Thread(target=_rodar_servidor, daemon=True, name="aegis-servidor").start()
    if not _esperar_servidor():
        print("Erro: o servidor não subiu na porta", PORTA)
        sys.exit(1)

    url = f"http://{HOST}:{PORTA}/?token={TOKEN}"
    if args.navegador or args.so_servidor:
        if args.navegador:
            webbrowser.open(url)
        print(f"AEGIS rodando em {url}  (Ctrl+C para sair)", flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    else:
        _abrir_janelas(url)

    if ponte.nucleo:
        ponte.nucleo.encerrar()
    os._exit(0)


if __name__ == "__main__":
    main()
