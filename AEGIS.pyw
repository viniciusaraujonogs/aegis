"""Abre o AEGIS sem janela de terminal (duplo clique, atalho da área de trabalho ou do Menu Iniciar).

O .pyw roda no pythonw.exe do .venv: não aparece console. O que o AEGIS escreveria no terminal
vai para logs\\aegis.log (a execução anterior fica em logs\\aegis.anterior.log). Esses arquivos
ficam só no PC (estão no .gitignore), porque registram os pedidos feitos ao assistente.
"""
import ctypes
import os
import socket
import sys
import traceback

RAIZ = os.path.dirname(os.path.abspath(__file__))
PASTA_LOGS = os.path.join(RAIZ, "logs")
LOG = os.path.join(PASTA_LOGS, "aegis.log")


def _aviso(texto, erro=False):
    icone = 0x10 if erro else 0x40   # MB_ICONERROR / MB_ICONINFORMATION
    ctypes.windll.user32.MessageBoxW(None, texto, "AEGIS", icone)


def _ja_aberto():
    porta = int(os.environ.get("AEGIS_PORTA", "8765"))
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=0.5):
            return True
    except OSError:
        return False


def _abrir_log():
    os.makedirs(PASTA_LOGS, exist_ok=True)
    if os.path.exists(LOG):
        os.replace(LOG, os.path.join(PASTA_LOGS, "aegis.anterior.log"))
    arq = open(LOG, "w", encoding="utf-8", buffering=1, errors="replace")
    sys.stdout = sys.stderr = arq
    return arq


def principal():
    if _ja_aberto():
        _aviso("O AEGIS já está aberto.\n\nProcure a janela dele (ou o orbe no modo mini) na barra de tarefas.")
        return
    os.chdir(RAIZ)
    sys.path.insert(0, RAIZ)
    _abrir_log()
    sys.argv = [os.path.join(RAIZ, "aegis_web.py")]
    try:
        import aegis_web
        aegis_web.main()
    except SystemExit as e:
        if e.code not in (0, None):
            _aviso(f"O AEGIS não conseguiu abrir.\n\nDetalhes em:\n{LOG}", erro=True)
    except Exception:
        traceback.print_exc()
        _aviso(f"O AEGIS encontrou um erro ao abrir.\n\nDetalhes em:\n{LOG}", erro=True)


if __name__ == "__main__":
    principal()
