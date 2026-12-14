"""
aegis_rotinas.py — Rotinas configuráveis (sequências de ações disparadas por frases)

As rotinas vêm do Painel (config/aegis.json). Só ações do catálogo fechado são executadas.
"""
import difflib
import os
import subprocess
import time
import webbrowser

import aegis_config

# palavras que podem vir antes da frase da rotina ("ativa o modo jogo", "executa modo jogo")
_PREFIXOS = ("ativa o ", "ativar o ", "ativa a ", "ativar a ", "ativa ", "ativar ", "executa ",
             "executar ", "inicia ", "iniciar ", "liga o ", "liga ", "rotina ", "o ", "a ")
_PARECIDO = 0.86


def _sem_prefixo(t):
    mudou = True
    while mudou:
        mudou = False
        for p in _PREFIXOS:
            if t.startswith(p) and len(t) > len(p) + 2:
                t, mudou = t[len(p):], True
    return t


def casar(texto, cfg=None):
    """Devolve a rotina ativa cuja frase corresponde ao texto falado, ou None.

    Casa só frases quase exatas (tolera erro de transcrição): uma frase de rotina dentro de
    um pedido maior ("explica o que é o modo jogo do Windows") NÃO dispara a rotina.
    """
    cfg = cfg or aegis_config.obter()
    t = aegis_config.normalizar(texto)
    for w in ("socrates", "aegis"):
        if t.startswith(w + " "):
            t = t[len(w) + 1:]
    t = _sem_prefixo(t)
    if not t:
        return None
    melhor, nota = None, 0.0
    for r in cfg.rotinas:
        if not r.ativa:
            continue
        for f in r.frases:
            n = 1.0 if t == f else difflib.SequenceMatcher(None, t, f).ratio()
            if n > nota:
                melhor, nota = r, n
    return melhor if nota >= _PARECIDO else None


def _programa_personalizado(alvo, cfg):
    return next((p for p in cfg.programas if p.id == alvo), None)


def abrir_programa(alvo, cfg=None):
    """Catálogo fixo do AEGIS ou programa cadastrado no Painel (só .exe existente, sem shell)."""
    import aegis_acoes
    cfg = cfg or aegis_config.obter()
    if alvo in aegis_acoes.PROGRAMAS:
        return aegis_acoes.abrir_programa(alvo)
    p = _programa_personalizado(alvo, cfg)
    if not p:
        return f"Não conheço o programa {alvo}."
    if not os.path.isfile(p.caminho):
        return f"Não encontrei o {p.nome} em {p.caminho}."
    subprocess.Popen([p.caminho], cwd=os.path.dirname(p.caminho), close_fds=True)
    return f"Abrindo o {p.nome}."


def fechar_programa(alvo, cfg=None):
    import aegis_acoes
    cfg = cfg or aegis_config.obter()
    p = _programa_personalizado(alvo, cfg)
    if not p:
        return aegis_acoes.fechar_programa(alvo)
    r = subprocess.run(["taskkill", "/F", "/IM", os.path.basename(p.caminho)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"{p.nome} fechado." if r.returncode == 0 else f"{p.nome} não parece estar aberto."


# ações cujo resultado o AEGIS fala no fim da rotina (na ordem em que aparecem)
FALADAS = ("falar", "clima", "noticias", "sugestao")


def executar_acao(a, log=print, cfg=None, parar=None, cidade=""):
    """Executa uma ação do catálogo. Devolve o texto do resultado.

    cidade: a da ação "Falar o clima" da mesma rotina (a sugestão leva o clima em conta).
    """
    import aegis_acoes
    t = a.tipo
    if t in ("clima", "noticias", "sugestao"):
        import aegis_informacoes
        if t == "clima":
            return aegis_informacoes.falar_clima(a.termo)
        if t == "noticias":
            return aegis_informacoes.falar_noticias()
        return aegis_informacoes.falar_sugestao(cidade)
    if t == "abrir_programa":
        return abrir_programa(a.alvo, cfg)
    if t == "fechar_programa":
        return fechar_programa(a.alvo, cfg)
    if t == "tocar_musica":
        return aegis_acoes.tocar_musica(a.termo, log)
    if t == "tocar_navegador":
        return aegis_acoes.tocar_no_navegador(a.termo, log)
    if t == "volume":
        return aegis_acoes.controlar_musica("volume", a.valor)
    if t in ("pausar_musica", "continuar_musica", "proxima_musica"):
        return aegis_acoes.controlar_musica({"pausar_musica": "pausar", "continuar_musica": "continuar",
                                             "proxima_musica": "proxima"}[t])
    if t == "parar_musica":
        return aegis_acoes.parar_musica()
    if t == "falar":
        return a.texto
    if t == "bloquear_tela":
        return aegis_acoes.bloquear_tela()
    if t == "abrir_site":
        webbrowser.open(a.url)
        return "Site aberto."
    if t == "esperar":
        fim = time.time() + a.segundos
        while time.time() < fim:
            if parar and parar():
                break
            time.sleep(0.1)
        return ""
    raise ValueError(f"ação desconhecida: {t}")


def organizar_janelas(alvos, cfg, log=print):
    """2+ programas abertos pela rotina (jogos não contam): janelas lado a lado, em segundo plano."""
    import aegis_janelas
    grupos, vistos = [], set()
    for alvo in alvos:
        procs = aegis_janelas.processos_de(alvo, cfg)
        if procs and alvo not in vistos:
            vistos.add(alvo)
            grupos.append((alvo, procs))
    if len(grupos) < 2:
        return False
    aegis_janelas.organizar_em_segundo_plano(grupos, log)
    return True


def executar(rotina, log=print, cfg=None):
    """Executa as ações em ordem. Uma ação que falha não impede as seguintes.

    Devolve a frase a ser falada: as ações "falar" da rotina ou um resumo curto.
    """
    cfg = cfg or aegis_config.obter()
    log(f"ROTINA: {rotina.nome} ({len(rotina.acoes)} ações)")
    falas, falhas, abertos = [], 0, []
    cidade = next((a.termo for a in rotina.acoes if a.tipo == "clima"), "")
    for a in rotina.acoes:
        try:
            res = executar_acao(a, log, cfg, cidade=cidade)
            log(f"ROTINA: {a.tipo} -> {res}" if res else f"ROTINA: {a.tipo}")
            if a.tipo in FALADAS and res:
                falas.append(res)
            elif a.tipo == "abrir_programa" and res.startswith("Abrindo"):
                abertos.append(a.alvo)
        except Exception as e:
            falhas += 1
            log(f"ROTINA: {a.tipo} falhou: {type(e).__name__}: {e}")
    if rotina.lado_a_lado:
        organizar_janelas(abertos, cfg, log)
    if falas:
        fala = " ".join(falas)
    else:
        fala = f"Rotina {rotina.nome} executada, senhor."
    if falhas:
        fala += " Uma ação falhou." if falhas == 1 else f" {falhas} ações falharam."
    return fala
