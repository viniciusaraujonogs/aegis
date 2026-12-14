"""Fase Report: fala curta para a voz e cartão de entrega para o Painel."""
import re

MAX_FRASES = 3
MAX_FALA = 320


def fala_curta(texto, max_frases=MAX_FRASES):
    """Até três frases, sem markdown nem URLs (vai para a síntese de voz)."""
    t = re.sub(r"https?://\S+", "", texto or "")
    t = re.sub(r"[*_#`>|]+", " ", t)
    t = " ".join(t.split())
    frases = re.split(r"(?<=[.!?])\s+", t)
    curta = " ".join(f for f in frases[:max_frases] if f)
    if len(curta) > MAX_FALA:
        curta = curta[:MAX_FALA].rsplit(" ", 1)[0] + "..."
    return curta or "Pronto, senhor."


def fala_final(resposta, veredito, cancelada=False):
    if cancelada:
        return "Tudo bem, senhor. Não executei nada."
    base = fala_curta(resposta, 2)
    if veredito.aprovado:
        return base
    pendentes = [c["criterio"] for c in veredito.criterios if not c["atendido"]]
    if pendentes:
        return fala_curta(f"{base} Mas não consegui confirmar: {pendentes[0]}.", 3)
    return fala_curta(f"{base} Mas a tarefa ficou incompleta, senhor.", 3)


def cartao(pedido, plano, veredito, rastro, status, resposta):
    """Dicionário para o Painel (cartão 'Entregas') e para o registro na memória."""
    d = rastro.dados()
    return {
        "pedido": pedido,
        "objetivo": plano.goal if plano else "",
        "status": status,                         # concluida | parcial | cancelada | falhou
        "resposta": resposta,
        "plano": plano.como_dict() if plano else None,
        "checklist": veredito.criterios if veredito else [],
        "problemas": veredito.problemas if veredito else [],
        "passos": d["passos"],
        "fases": d["fases"],
        "duracao_s": d["duracao_s"],
        "modelos": d["modelos"],
        "tokens": d["tokens"],
        "buscas_web": d["buscas_web"],
        "custo_usd": d["custo_usd"],
        "chamadas_api": d["chamadas_api"],
    }
