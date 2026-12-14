"""
aegis_painel_api.py — API REST do Painel de configuração (usada por web/painel.js)

Segurança (mesma linha do WebSocket):
  - toda rota /api exige o token da sessão no cabeçalho X-Aegis-Token;
  - pedidos vindos de outro site (cabeçalho Origin diferente) são recusados;
  - os dados são validados por aegis_config antes de qualquer gravação.
"""
import asyncio
import os
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

import aegis_config
import aegis_tarefas

# preenchido pelo aegis_web ao montar a aplicação
contexto = {"token": "", "origens": (), "nucleo": lambda: None}

VOZES_RESERVA = [
    {"id": "pt-BR-AntonioNeural", "nome": "Antonio (masculina)"},
    {"id": "pt-BR-FranciscaNeural", "nome": "Francisca (feminina)"},
    {"id": "pt-BR-ThalitaMultilingualNeural", "nome": "Thalita (feminina, multilíngue)"},
    {"id": "pt-PT-DuarteNeural", "nome": "Duarte (masculina, Portugal)"},
    {"id": "pt-PT-RaquelNeural", "nome": "Raquel (feminina, Portugal)"},
]
_cache_vozes = []


def autenticar(request: Request):
    token = request.headers.get("x-aegis-token", "")
    if not secrets.compare_digest(token, contexto["token"]):
        raise HTTPException(401, "token inválido")
    origem = request.headers.get("origin")
    if origem is not None and origem not in contexto["origens"]:
        raise HTTPException(403, "origem não permitida")


api = APIRouter(prefix="/api", dependencies=[Depends(autenticar)])


def _erro_validacao(e):
    return JSONResponse(status_code=422, content={"erros": aegis_config.erros_legiveis(e)})


@api.get("/config")
def ler_config():
    return {"config": aegis_config.obter().model_dump(), "avisos": list(aegis_config.AVISOS)}


@api.put("/config/{secao}")
async def salvar_secao(secao: str, request: Request):
    if secao not in aegis_config.SECOES:
        raise HTTPException(404, "seção desconhecida")
    try:
        valor = await request.json()
    except ValueError:
        raise HTTPException(400, "JSON inválido")
    try:
        cfg = await asyncio.to_thread(aegis_config.atualizar_secao, secao, valor)
    except ValidationError as e:
        return _erro_validacao(e)
    except ValueError as e:  # erro de coerência levantado fora do pydantic
        return JSONResponse(status_code=422, content={"erros": [{"campo": secao, "mensagem": str(e)}]})
    return {"config": cfg.model_dump()}


@api.get("/catalogo")
def catalogo():
    import aegis_acoes
    return {
        "acoes": aegis_config.CATALOGO_ACOES,
        "programas_fixos": [{"id": k, "nome": v[0]} for k, v in aegis_acoes.PROGRAMAS.items()],
        "dias": list(aegis_tarefas.DIAS),
    }


@api.get("/vozes")
async def vozes():
    global _cache_vozes
    if not _cache_vozes:
        try:
            import edge_tts
            todas = await asyncio.wait_for(edge_tts.list_voices(), timeout=8)
            _cache_vozes = [{"id": v["ShortName"], "nome": f"{v['ShortName'].split('-')[2].replace('Neural', '')} "
                             f"({'feminina' if v.get('Gender') == 'Female' else 'masculina'}, {v['Locale']})"}
                            for v in todas if v.get("Locale", "").startswith("pt-")]
        except Exception:
            return {"vozes": VOZES_RESERVA, "offline": True}
    return {"vozes": _cache_vozes or VOZES_RESERVA, "offline": False}


@api.get("/tarefas/proximos")
def proximos():
    agora = datetime.now()
    saida = {}
    for t in aegis_config.obter().tarefas:
        p = aegis_tarefas.proximo_disparo(t, agora)
        saida[t.id] = {"descricao": aegis_tarefas.descrever(t),
                       "proximo": p.strftime("%d/%m %H:%M") if p else None}
    return saida


def _nucleo():
    n = contexto["nucleo"]()
    if n is None:
        raise HTTPException(503, "núcleo desligado (modo --sem-nucleo)")
    return n


@api.post("/rotinas/{rotina_id}/testar")
def testar_rotina(rotina_id: str):
    if not any(r.id == rotina_id for r in aegis_config.obter().rotinas):
        raise HTTPException(404, "rotina não encontrada (salve antes de testar)")
    _nucleo().testar_rotina(rotina_id)
    return {"ok": True}


@api.get("/modos/ativo")
def modo_ativo():
    import aegis_modos
    return {"ativo": aegis_modos.ativo()}


@api.post("/modos/{modo_id}/ativar")
def ativar_modo(modo_id: str):
    if not any(m.id == modo_id for m in aegis_config.obter().modos):
        raise HTTPException(404, "modo não encontrado (salve antes de ativar)")
    _nucleo().modo("ativar", modo_id)
    return {"ok": True}


@api.post("/modos/sair")
def sair_modo():
    _nucleo().modo("sair")
    return {"ok": True}


@api.post("/voz/exemplo")
async def exemplo_voz(request: Request):
    try:
        voz = aegis_config.Voz.model_validate(await request.json())
    except ValidationError as e:
        return _erro_validacao(e)
    _nucleo().exemplo_voz(voz)
    return {"ok": True}


class _Palavra(BaseModel):
    palavra: str = Field(min_length=1, max_length=30)


@api.post("/ativacao/validar")
def validar_ativacao(dados: _Palavra):
    n = contexto["nucleo"]()
    if n is None:
        return {"ok": None, "mensagem": "Núcleo desligado: não deu para conferir no reconhecedor."}
    ok, msg = n.validar_ativacao(dados.palavra)
    return {"ok": ok, "mensagem": msg}


# ---------------------------------------------------------------- áudio e sistema
@api.get("/audio/dispositivos")
async def dispositivos_audio():
    import aegis_dispositivos
    entradas, saidas = await asyncio.gather(asyncio.to_thread(aegis_dispositivos.listar_entradas),
                                            asyncio.to_thread(aegis_dispositivos.listar_saidas))
    return {"entradas": entradas, "saidas": saidas}


class _Microfone(BaseModel):
    nome: str = Field("", max_length=160)


@api.post("/audio/testar_microfone")
async def testar_microfone(dados: _Microfone):
    import aegis_dispositivos
    try:
        return await asyncio.to_thread(aegis_dispositivos.testar_entrada, dados.nome, 2.0)
    except Exception as e:
        return {"ok": False, "mensagem": f"Não consegui abrir o microfone: {type(e).__name__}.", "pico": 0, "medio": 0}


@api.post("/audio/testar_saida")
def testar_saida(dados: _Microfone):
    """Toca a frase de exemplo no alto-falante escolhido (ainda não salvo)."""
    n = _nucleo()
    n.exemplo_saida(dados.nome)
    return {"ok": True}


@api.get("/gastos")
def gastos_resumo():
    from agente import gastos, reuso
    return {**gastos.resumo(), **reuso.contar()}


@api.post("/reuso/limpar")
def reuso_limpar():
    from agente import reuso
    return {"apagados": reuso.esquecer_tudo()}


@api.get("/sistema")
async def sistema():
    import aegis_sistema
    return await asyncio.to_thread(aegis_sistema.ler)


class _Caminho(BaseModel):
    caminho: str = Field(min_length=4, max_length=260)


@api.post("/programas/validar")
def validar_programa(dados: _Caminho):
    c = dados.caminho.strip().strip('"')
    if not c.lower().endswith(".exe"):
        return {"ok": False, "mensagem": "Escolha um arquivo .exe."}
    if not os.path.isfile(c):
        return {"ok": False, "mensagem": "Arquivo não encontrado."}
    nome = os.path.splitext(os.path.basename(c))[0]
    return {"ok": True, "mensagem": "Programa encontrado.", "caminho": c, "nome_sugerido": nome}
