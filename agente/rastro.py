"""Registro de uma tarefa do agente: passos, tokens e custo estimado.

O custo é uma ESTIMATIVA a partir da tabela abaixo (US$ por milhão de tokens, preços
públicos da API em 2026-11). A fatura real da Anthropic é a referência.
"""
import time

# modelo -> (entrada, saída, leitura de cache, escrita de cache)
PRECOS = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-fable-5-2": (8.00, 40.00, 0.20, 10.00),
    "claude-opus-5": (5.00, 25.00, 0.50, 6.25),
    "claude-opus-4-8": (5.00, 25.00, 0.50, 6.25),
}
PRECO_PADRAO = PRECOS["claude-opus-5-5"]
PRECO_BUSCA = 0.01  # por busca web (US$ 10 por mil)

MAX_RESULTADO = 300  # caracteres de cada resultado guardados no rastro


def _preco(modelo):
    for nome, preco in PRECOS.items():
        if str(modelo or "").startswith(nome):
            return preco
    return PRECO_PADRAO


def uso_de(resposta):
    """(tokens, buscas, custo em US$) de uma resposta da API, tolerante a campos ausentes."""
    uso = getattr(resposta, "usage", None)
    if uso is None:
        return {"entrada": 0, "saida": 0, "cache_leitura": 0, "cache_escrita": 0}, 0, 0.0
    tok = {
        "entrada": getattr(uso, "input_tokens", 0) or 0,
        "saida": getattr(uso, "output_tokens", 0) or 0,
        "cache_leitura": getattr(uso, "cache_read_input_tokens", 0) or 0,
        "cache_escrita": getattr(uso, "cache_creation_input_tokens", 0) or 0,
    }
    p_ent, p_sai, p_lei, p_esc = _preco(getattr(resposta, "model", ""))
    custo = (tok["entrada"] * p_ent + tok["saida"] * p_sai + tok["cache_leitura"] * p_lei
             + tok["cache_escrita"] * p_esc) / 1_000_000
    servidor = getattr(uso, "server_tool_use", None)
    buscas = (getattr(servidor, "web_search_requests", 0) or 0) if servidor is not None else 0
    return tok, buscas, custo + buscas * PRECO_BUSCA


class Rastro:
    def __init__(self):
        self.inicio = time.time()
        self.passos = []          # chamadas de ferramenta
        self.fases = []           # (fase, segundos)
        self.chamadas = 0         # chamadas à API
        self.modelos = set()
        self.tokens = {"entrada": 0, "saida": 0, "cache_leitura": 0, "cache_escrita": 0}
        self.custo = 0.0
        self.buscas = 0           # buscas web (US$ 0,01 cada)

    # ---------- tokens ----------
    def contabilizar(self, resposta):
        """Soma o usage de uma resposta da API (tolerante a campos ausentes)."""
        self.chamadas += 1
        modelo = getattr(resposta, "model", "") or ""
        if modelo:
            self.modelos.add(modelo)
        if getattr(resposta, "usage", None) is None:
            return
        tok, buscas, custo = uso_de(resposta)
        for k, v in tok.items():
            self.tokens[k] += v
        self.buscas += buscas
        self.custo += custo

    # ---------- passos ----------
    def passo(self, ferramenta, entrada, resultado, ok, segundos):
        self.passos.append({
            "ferramenta": ferramenta,
            "entrada": entrada,
            "resultado": str(resultado)[:MAX_RESULTADO],
            "ok": bool(ok),
            "segundos": round(segundos, 2),
        })

    def fase(self, nome, inicio):
        self.fases.append((nome, round(time.time() - inicio, 2)))

    @property
    def falhas(self):
        return sum(1 for p in self.passos if not p["ok"])

    @property
    def duracao(self):
        return round(time.time() - self.inicio, 1)

    def resumo_passos(self, limite=12):
        """Texto compacto dos passos, para o verificador e o histórico."""
        linhas = []
        for i, p in enumerate(self.passos[-limite:], 1):
            marca = "ok" if p["ok"] else "ERRO"
            linhas.append(f"{i}. {p['ferramenta']}({p['entrada']}) [{marca}] -> {p['resultado']}")
        return "\n".join(linhas) or "(nenhuma ferramenta usada)"

    def dados(self):
        return {
            "passos": self.passos,
            "fases": self.fases,
            "chamadas_api": self.chamadas,
            "modelos": sorted(self.modelos),
            "tokens": dict(self.tokens),
            "buscas_web": self.buscas,
            "custo_usd": round(self.custo, 4),
            "duracao_s": self.duracao,
        }
