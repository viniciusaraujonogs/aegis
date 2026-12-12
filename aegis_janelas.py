"""
aegis_janelas.py — Organiza lado a lado as janelas que uma rotina abriu (v3.3)

Só mexe em janelas dos programas que a própria rotina abriu (identificadas pelo nome do
processo, ex.: Discord.exe, WhatsApp.Root.exe). Nada é fechado nem clicado: as janelas só são
restauradas (se minimizadas/maximizadas) e posicionadas na área de trabalho do monitor.

Usa a API do Windows via ctypes (sem dependências novas).
"""
import ctypes
import ctypes.wintypes as w
import math
import os
import threading
import time

import psutil

# processos que formam a janela principal de cada programa do catálogo fixo
PROCESSOS = {
    "vscode": ("code.exe",),
    "chrome": ("chrome.exe",),
    "whatsapp": ("whatsapp.root.exe", "whatsapp.exe"),
    "spotify": ("spotify.exe",),
}
# jogos abrem em tela cheia: nunca entram na divisão de tela
NAO_ORGANIZAR = {"valorant", "lol", "cyberpunk"}

# janela pequena demais é tela de carregamento (ex.: o "Atualizando…" do Discord)
_MIN_W, _MIN_H = 420, 320

_SW_RESTORE = 9
_SWP_NOACTIVATE = 0x0010
_DWMWA_EXTENDED_FRAME_BOUNDS, _DWMWA_CLOAKED = 9, 14
_GWL_EXSTYLE, _WS_EX_TOOLWINDOW = -20, 0x00000080
_MONITOR_DEFAULTTOPRIMARY = 1


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD)]


def _user32():
    return ctypes.windll.user32


def processos_de(alvo, cfg):
    """Nomes de processo (minúsculos) da janela do programa `alvo`, ou () se não organizável."""
    if alvo in NAO_ORGANIZAR:
        return ()
    if alvo in PROCESSOS:
        return PROCESSOS[alvo]
    p = next((p for p in cfg.programas if p.id == alvo), None)
    return (os.path.basename(p.caminho).lower(),) if p else ()


def listar_janelas():
    """Janelas de topo visíveis: [{hwnd, exe, titulo, w, h, minimizada}]."""
    u, dwm = _user32(), ctypes.windll.dwmapi
    achadas = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(h, _):
        if not u.IsWindowVisible(h) or u.GetWindow(h, 4):  # 4 = GW_OWNER (diálogos/popups)
            return True
        if u.GetWindowLongW(h, _GWL_EXSTYLE) & _WS_EX_TOOLWINDOW:
            return True
        n = u.GetWindowTextLengthW(h)
        if not n:
            return True
        oculta = ctypes.c_int(0)  # janelas "camufladas" (outra área de trabalho, apps suspensos)
        dwm.DwmGetWindowAttribute(h, _DWMWA_CLOAKED, ctypes.byref(oculta), 4)
        if oculta.value:
            return True
        pid = w.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        try:
            exe = psutil.Process(pid.value).name().lower()
        except Exception:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        r = w.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        achadas.append({"hwnd": h, "exe": exe, "titulo": buf.value, "w": r.right - r.left,
                        "h": r.bottom - r.top, "minimizada": bool(u.IsIconic(h))})
        return True

    u.EnumWindows(cada, 0)
    return achadas


def escolher(janelas, processos):
    """A janela principal de um programa: a maior do processo (minimizada também vale)."""
    cand = [j for j in janelas if j["exe"] in processos
            and (j["minimizada"] or (j["w"] >= _MIN_W and j["h"] >= _MIN_H))]
    if not cand:
        return None
    return max(cand, key=lambda j: (not j["minimizada"], j["w"] * j["h"]))["hwnd"]


def grade(n, area):
    """Retângulos (x, y, w, h) para n janelas: até 3 em colunas; 4 = 2×2; mais = colunas×2 linhas."""
    x0, y0, x1, y1 = area
    largura, altura = x1 - x0, y1 - y0
    linhas = 1 if n <= 3 else 2
    colunas = math.ceil(n / linhas)
    rets = []
    for i in range(n):
        lin, col = divmod(i, colunas)
        # a última linha com menos janelas usa a largura toda
        nesta = colunas if lin < linhas - 1 else n - colunas * (linhas - 1)
        cw = largura // nesta
        lh = altura // linhas
        x = x0 + col * cw
        rets.append((x, y0 + lin * lh, (x1 - x) if col == nesta - 1 else cw,
                     (y1 - (y0 + lin * lh)) if lin == linhas - 1 else lh))
    return rets


def _area_trabalho(hwnd):
    """Área útil (sem a barra de tarefas) do monitor onde está a janela."""
    u = _user32()
    u.MonitorFromWindow.restype = w.HANDLE
    mon = u.MonitorFromWindow(hwnd, _MONITOR_DEFAULTTOPRIMARY)
    info = _MONITORINFO()
    info.cbSize = ctypes.sizeof(_MONITORINFO)
    u.GetMonitorInfoW(mon, ctypes.byref(info))
    r = info.rcWork
    return r.left, r.top, r.right, r.bottom


def _posicionar(hwnd, x, y, larg, alt):
    """Move a janela compensando a borda invisível do Windows 10/11 (sem frestas entre janelas)."""
    u = _user32()
    u.ShowWindow(hwnd, _SW_RESTORE)
    externo, visivel = w.RECT(), w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(externo))
    dl = dt = dr = db = 0
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, _DWMWA_EXTENDED_FRAME_BOUNDS,
                                                  ctypes.byref(visivel), ctypes.sizeof(visivel)) == 0:
        dl, dt = visivel.left - externo.left, visivel.top - externo.top
        dr, db = externo.right - visivel.right, externo.bottom - visivel.bottom
    # HWND_TOP (0): traz para a frente das outras janelas, sem roubar o foco do teclado
    u.SetWindowPos(hwnd, None, x - dl, y - dt, larg + dl + dr, alt + dt + db, _SWP_NOACTIVATE)


def organizar(grupos, espera=20.0, log=print, intervalo=0.5):
    """Espera a janela de cada programa aparecer (até `espera` s) e as põe lado a lado.

    grupos: [(nome, processos)] na ordem da rotina. Devolve quantas janelas foram organizadas.
    """
    fim = time.time() + espera
    achadas = {}
    while True:
        janelas = listar_janelas()
        for nome, procs in grupos:
            h = escolher(janelas, procs)
            if h:
                achadas[nome] = h
        if len(achadas) == len(grupos) or time.time() >= fim:
            break
        time.sleep(intervalo)
    hwnds = [achadas[n] for n, _ in grupos if n in achadas]
    faltaram = [n for n, _ in grupos if n not in achadas]
    if faltaram:
        log(f"JANELAS: não achei a janela de {', '.join(faltaram)} a tempo.")
    if len(hwnds) < 2:
        return 0
    area = _area_trabalho(hwnds[0])
    for h, (x, y, larg, alt) in zip(hwnds, grade(len(hwnds), area)):
        try:
            _posicionar(h, x, y, larg, alt)
        except Exception as e:
            log(f"JANELAS: falha ao posicionar: {e}")
    log(f"JANELAS: {len(hwnds)} janelas lado a lado.")
    return len(hwnds)


def organizar_em_segundo_plano(grupos, log=print):
    """Não atrasa a fala da rotina: espera as janelas numa thread própria."""
    threading.Thread(target=organizar, args=(grupos,), kwargs={"log": log},
                     daemon=True, name="aegis-janelas").start()
