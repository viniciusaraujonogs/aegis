"""Gastos com a API do Claude, por dia, e a economia feita pelo reuso (v3.4).

Cada resposta da API passa por registrar() (ligado em aegis_claude.criar_mensagem).
O orçamento mensal (Painel > Agente) faz o AEGIS usar só o Ollama quando estoura.
Os valores são estimativas pela tabela de preços de agente/rastro.py: a fatura da
Anthropic é a referência.
"""
import time

from agente import memoria
from agente.rastro import uso_de

CUSTO_PADRAO_PEDIDO = 0.02   # US$ por pedido ao Claude, até haver histórico para a média


def _dia(t=None):
    return time.strftime("%Y-%m-%d", time.localtime(t or time.time()))


def _somar(origem, custo, chamadas=1, t=None):
    def f(con):
        con.execute(
            "INSERT INTO gastos (dia, origem, chamadas, custo) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(dia, origem) DO UPDATE SET chamadas = chamadas + excluded.chamadas, "
            "custo = custo + excluded.custo",
            (_dia(t), origem, int(chamadas), float(custo)),
        )
    memoria._executar(f)


def registrar(resposta, t=None):
    """Soma o custo estimado de uma resposta da API ao dia de hoje. Nunca levanta erro."""
    try:
        _, _, custo = uso_de(resposta)
        _somar("claude", custo, 1, t)
        return custo
    except Exception:
        return 0.0


def registrar_pedido(t=None):
    """Conta um pedido que foi ao Claude (para a média de custo por pedido)."""
    try:
        _somar("pedidos", 0.0, 1, t)
    except Exception:
        pass


def registrar_economia(valor, t=None):
    try:
        _somar("economia", max(0.0, float(valor)), 1, t)
    except Exception:
        pass


def _total(origem, prefixo):
    def f(con):
        r = con.execute("SELECT COALESCE(SUM(chamadas), 0) AS n, COALESCE(SUM(custo), 0) AS c "
                        "FROM gastos WHERE origem = ? AND dia LIKE ?", (origem, prefixo + "%")).fetchone()
        return int(r["n"]), float(r["c"])
    return memoria._executar(f)


def custo_medio_pedido():
    """Média dos últimos 30 dias de custo por pedido ao Claude (padrão se não há histórico)."""
    limite = _dia(time.time() - 30 * 86400)

    def f(con):
        g = con.execute("SELECT COALESCE(SUM(custo), 0) FROM gastos WHERE origem = 'claude' AND dia >= ?",
                        (limite,)).fetchone()[0]
        n = con.execute("SELECT COALESCE(SUM(chamadas), 0) FROM gastos WHERE origem = 'pedidos' AND dia >= ?",
                        (limite,)).fetchone()[0]
        return (g / n) if n else CUSTO_PADRAO_PEDIDO
    try:
        return memoria._executar(f)
    except Exception:
        return CUSTO_PADRAO_PEDIDO


def resumo(t=None):
    hoje, mes = _dia(t), _dia(t)[:7]
    ch_hoje, c_hoje = _total("claude", hoje)
    ch_mes, c_mes = _total("claude", mes)
    reusos, eco = _total("economia", mes)
    return {
        "hoje_usd": round(c_hoje, 4), "chamadas_hoje": ch_hoje,
        "mes_usd": round(c_mes, 4), "chamadas_mes": ch_mes,
        "economia_mes_usd": round(eco, 4), "reusos_mes": reusos,
        "custo_medio_pedido": round(custo_medio_pedido(), 4),
    }


def orcamento_estourado(orcamento, t=None):
    """True se há orçamento mensal (> 0) e o gasto do mês já chegou nele."""
    if not orcamento or orcamento <= 0:
        return False
    try:
        return _total("claude", _dia(t)[:7])[1] >= float(orcamento)
    except Exception:
        return False
