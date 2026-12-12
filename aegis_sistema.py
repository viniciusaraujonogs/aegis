"""
aegis_sistema.py — Leitura de CPU, RAM e GPU para a aba Monitor do Painel

Barato de propósito: só roda enquanto a aba está aberta, e a GPU (nvidia-smi, ~100 ms) é lida no
máximo a cada 1,5 s, mesmo que várias janelas peçam ao mesmo tempo.
"""
import os
import subprocess
import threading
import time

import psutil

_trava = threading.Lock()
_gpu_cache = {"t": 0.0, "dados": None}
_processo = psutil.Process(os.getpid())
psutil.cpu_percent(None)  # a 1ª leitura do psutil é sempre 0: descarta aqui


def ler_gpu():
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        nome, temp, uso, usada, total = [x.strip() for x in r.stdout.strip().split("\n")[0].split(",")]
        usada, total = float(usada), float(total)
        return {"nome": nome, "temp": float(temp), "uso": float(uso),
                "vram_usada_gb": round(usada / 1024, 1), "vram_total_gb": round(total / 1024, 1),
                "vram": round(usada / total * 100, 1)}
    except Exception:
        return None  # sem NVIDIA / driver: a aba mostra "GPU indisponível"


def _gpu():
    with _trava:
        if time.time() - _gpu_cache["t"] > 1.5:
            _gpu_cache.update(t=time.time(), dados=ler_gpu())
        return _gpu_cache["dados"]


def ler():
    mem = psutil.virtual_memory()
    try:
        freq = psutil.cpu_freq()
        ghz = round(freq.current / 1000, 2) if freq else None
    except Exception:
        ghz = None
    return {
        "cpu": psutil.cpu_percent(None),
        "cpu_nucleos": psutil.cpu_count(logical=True),
        "cpu_ghz": ghz,
        "ram": mem.percent,
        "ram_usada_gb": round((mem.total - mem.available) / 1024 ** 3, 1),
        "ram_total_gb": round(mem.total / 1024 ** 3, 1),
        "gpu": _gpu(),
        "aegis_ram_mb": round(_processo.memory_info().rss / 1024 ** 2),
        "hora": time.time(),
    }
