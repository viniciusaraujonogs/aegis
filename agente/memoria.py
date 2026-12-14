"""Memória local do AEGIS em SQLite.

Fica em %USERPROFILE%\\.aegis\\memoria.db (fora do repositório, que é público).
AEGIS_MEMORIA_DB troca o arquivo (os testes usam uma pasta temporária).

Guarda três coisas:
  pendencias   lembretes e tarefas em aberto ("me lembre de revisar o relatório")
  preferencias pares chave -> valor que o senhor pediu para lembrar
  entregas     registro auditável de cada tarefa do agente autônomo
  reuso        pedidos já resolvidos pelo Claude, para responder de graça (agente/reuso.py)
  gastos       custo da API por dia e economia do reuso (agente/gastos.py)

Ao modelo só vai um resumo curto (resumo_contexto), nunca o banco inteiro.
"""
import json
import os
import sqlite3
import threading
import time

MAX_TEXTO = 300          # caracteres de uma pendência ou preferência
MAX_PENDENCIAS = 200     # abertas ao mesmo tempo
MAX_PREFERENCIAS = 100
MAX_ENTREGAS = 500       # as mais antigas são apagadas
MAX_RESUMO = 700         # caracteres do resumo enviado ao modelo

_trava = threading.Lock()

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS pendencias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    texto TEXT NOT NULL,
    criada REAL NOT NULL,
    concluida REAL
);
CREATE TABLE IF NOT EXISTS preferencias (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL,
    atualizada REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS reuso (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chave TEXT NOT NULL UNIQUE,
    pedido TEXT NOT NULL,
    tipo TEXT NOT NULL,
    resposta TEXT NOT NULL,
    acoes TEXT NOT NULL,
    custo REAL NOT NULL,
    criada REAL NOT NULL,
    usos INTEGER NOT NULL DEFAULT 0,
    usada REAL
);
CREATE TABLE IF NOT EXISTS gastos (
    dia TEXT NOT NULL,
    origem TEXT NOT NULL,
    chamadas INTEGER NOT NULL DEFAULT 0,
    custo REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (dia, origem)
);
CREATE TABLE IF NOT EXISTS entregas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criada REAL NOT NULL,
    pedido TEXT NOT NULL,
    objetivo TEXT NOT NULL,
    status TEXT NOT NULL,
    resumo TEXT NOT NULL,
    dados TEXT NOT NULL
);
"""


def caminho():
    alt = os.environ.get("AEGIS_MEMORIA_DB", "").strip()
    if alt:
        return alt
    return os.path.join(os.path.expanduser("~"), ".aegis", "memoria.db")


def _conectar():
    arq = caminho()
    os.makedirs(os.path.dirname(arq) or ".", exist_ok=True)
    con = sqlite3.connect(arq, timeout=5)
    con.row_factory = sqlite3.Row
    con.executescript(_ESQUEMA)
    return con


def _limpo(texto, limite=MAX_TEXTO):
    texto = " ".join(str(texto or "").split())
    if not texto:
        raise ValueError("texto vazio")
    return texto[:limite]


def _executar(func):
    with _trava:
        con = _conectar()
        try:
            with con:
                return func(con)
        finally:
            con.close()


# ---------- pendências ----------
def adicionar_pendencia(texto):
    texto = _limpo(texto)

    def f(con):
        abertas = con.execute("SELECT COUNT(*) FROM pendencias WHERE concluida IS NULL").fetchone()[0]
        if abertas >= MAX_PENDENCIAS:
            raise ValueError("limite de pendências abertas atingido")
        cur = con.execute("INSERT INTO pendencias (texto, criada) VALUES (?, ?)", (texto, time.time()))
        return cur.lastrowid
    return _executar(f)


def listar_pendencias(abertas=True, limite=20):
    filtro = "WHERE concluida IS NULL" if abertas else ""
    return _executar(lambda con: [dict(l) for l in con.execute(
        f"SELECT id, texto, criada, concluida FROM pendencias {filtro} ORDER BY id DESC LIMIT ?",
        (int(limite),))])


def concluir_pendencia(id_ou_texto):
    """Conclui pelo número ou pelo trecho do texto. Devolve o texto concluído ou None."""
    def f(con):
        linha = None
        if str(id_ou_texto).strip().isdigit():
            linha = con.execute("SELECT id, texto FROM pendencias WHERE id = ? AND concluida IS NULL",
                                (int(id_ou_texto),)).fetchone()
        if linha is None:
            trecho = f"%{str(id_ou_texto).strip().lower()}%"
            linha = con.execute("SELECT id, texto FROM pendencias WHERE concluida IS NULL "
                                "AND lower(texto) LIKE ? ORDER BY id DESC LIMIT 1", (trecho,)).fetchone()
        if linha is None:
            return None
        con.execute("UPDATE pendencias SET concluida = ? WHERE id = ?", (time.time(), linha["id"]))
        return linha["texto"]
    return _executar(f)


# ---------- preferências ----------
def definir_preferencia(chave, valor):
    chave = _limpo(chave, 60).lower()
    valor = _limpo(valor)

    def f(con):
        existe = con.execute("SELECT 1 FROM preferencias WHERE chave = ?", (chave,)).fetchone()
        total = con.execute("SELECT COUNT(*) FROM preferencias").fetchone()[0]
        if not existe and total >= MAX_PREFERENCIAS:
            raise ValueError("limite de preferências atingido")
        con.execute("INSERT INTO preferencias (chave, valor, atualizada) VALUES (?, ?, ?) "
                    "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor, atualizada = excluded.atualizada",
                    (chave, valor, time.time()))
    _executar(f)


def esquecer_preferencia(chave):
    chave = _limpo(chave, 60).lower()
    return _executar(lambda con: con.execute("DELETE FROM preferencias WHERE chave = ?", (chave,)).rowcount > 0)


def preferencias():
    return _executar(lambda con: {l["chave"]: l["valor"] for l in con.execute(
        "SELECT chave, valor FROM preferencias ORDER BY chave")})


# ---------- entregas (registro do agente autônomo) ----------
def registrar_entrega(pedido, objetivo, status, resumo, dados=None):
    def f(con):
        cur = con.execute(
            "INSERT INTO entregas (criada, pedido, objetivo, status, resumo, dados) VALUES (?, ?, ?, ?, ?, ?)",
            (time.time(), str(pedido)[:1000], str(objetivo)[:500], str(status)[:20], str(resumo)[:2000],
             json.dumps(dados or {}, ensure_ascii=False, default=str)))
        con.execute("DELETE FROM entregas WHERE id <= (SELECT MAX(id) FROM entregas) - ?", (MAX_ENTREGAS,))
        return cur.lastrowid
    return _executar(f)


def ultimas_entregas(limite=10):
    def f(con):
        saida = []
        for l in con.execute("SELECT * FROM entregas ORDER BY id DESC LIMIT ?", (int(limite),)):
            item = dict(l)
            try:
                item["dados"] = json.loads(item["dados"])
            except ValueError:
                item["dados"] = {}
            saida.append(item)
        return saida
    return _executar(f)


# ---------- resumo para o modelo ----------
def resumo_contexto(limite=MAX_RESUMO):
    """Texto curto com preferências e pendências abertas, ou "" se não houver nada."""
    try:
        prefs = preferencias()
        pend = listar_pendencias(limite=8)
    except sqlite3.Error:
        return ""
    partes = []
    if prefs:
        partes.append("Preferências do senhor: " + "; ".join(f"{k}: {v}" for k, v in prefs.items()))
    if pend:
        partes.append("Pendências abertas: " + "; ".join(f"#{p['id']} {p['texto']}" for p in pend))
    texto = " | ".join(partes)
    return texto[:limite]
