"""
aegis_modos.py — Modos de contexto (v3.4): Trabalho, Estudo, Foco, Jogo...

"Sócrates, modo foco" arruma o PC de uma vez; "Sócrates, sair do modo" desfaz.
Ativar e sair rodam localmente (zero tokens). O que um modo pode fazer:
  - abrir programas do catálogo (e pôr as janelas lado a lado);
  - fechar programas que atrapalham: DESLIGADO por padrão e, quando ligado, só com
    confirmação por voz (silêncio = não fecha);
  - volume do Windows, música e volume do Spotify;
  - avisos do AEGIS: normais, discretos (sem "Sim, senhor?" e lembretes só na tela) ou
    silenciosos (também pula as tarefas agendadas; ao sair, conta quais foram puladas).

Sair do modo desfaz o que dá para desfazer: volume do Windows e do Spotify, música
(para a que o modo tocou, retoma a que ele pausou) e, com confirmação por voz, fecha só
os programas que o próprio modo abriu, nunca os que já estavam abertos.
O modo ativo fica em config/modo_ativo.json (sobrevive a reiniciar o AEGIS).
"""
import difflib
import json
import os
import re
import threading
import time

import aegis_config

CONFIRMAR = None   # callback(frase) -> bool; o núcleo liga a confirmação por voz
AO_MUDAR = None    # callback(estado | None) para a interface mostrar o modo ativo

_trava = threading.RLock()
_PARECIDO = 0.86
_PREFIXOS = ("socrates ", "aegis ", "entrar no ", "entra no ", "entrar em ", "entra em ", "coloca no ",
             "colocar no ", "muda para o ", "mudar para o ", "muda pro ", "mudar pro ", "ativa o ",
             "ativar o ", "ativa ", "ativar ", "liga o ", "inicia o ", "iniciar o ", "o ")
_SAIR = re.compile(r"^(?:(?:sair|sai|saia|desativa|desativar|desliga|desligar|encerra|encerrar|termina|"
                   r"terminar|finaliza|finalizar|fim)(?: d[oa]| o| com o)? modo(?: (?P<nome>\w+))?"
                   r"|modo normal|volta(?:r)? (?:ao|pro|para o) normal)$")
_QUAL = re.compile(r"^(?:(?:qual|que) (?:e o )?modo(?: (?:esta|ta))?(?: ativo| ligado)?"
                   r"|em que modo (?:eu )?(?:estou|to|esta))$")


# ------------------------------------------------------------------ estado (arquivo)
def _arquivo():
    return os.path.join(aegis_config.PASTA, "modo_ativo.json")


def ativo():
    """Estado do modo ativo (dict) ou None."""
    with _trava:
        try:
            with open(_arquivo(), encoding="utf-8") as f:
                e = json.load(f)
            return e if isinstance(e, dict) and e.get("id") else None
        except (OSError, ValueError):
            return None


def _gravar(estado):
    os.makedirs(aegis_config.PASTA, exist_ok=True)
    tmp = _arquivo() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _arquivo())


def _apagar():
    try:
        os.remove(_arquivo())
    except OSError:
        pass


def _avisar_mudanca(estado):
    if AO_MUDAR:
        try:
            AO_MUDAR(estado)
        except Exception:
            pass


def avisos():
    """Nível de avisos em vigor: 'normais', 'discretos' ou 'silenciosos'."""
    e = ativo()
    return e.get("avisos", "normais") if e else "normais"


def registrar_pulada(nome):
    """Tarefa agendada que o modo silencioso pulou (contada ao sair)."""
    with _trava:
        e = ativo()
        if e:
            e.setdefault("puladas", []).append(nome)
            _gravar(e)


# ------------------------------------------------------------------ frases
def _limpar(texto):
    t = aegis_config.normalizar(texto)
    mudou = True
    while mudou:
        mudou = False
        for p in _PREFIXOS:
            if t.startswith(p) and len(t) > len(p) + 2:
                t, mudou = t[len(p):], True
    return t


def _nomes_de(modo):
    return {aegis_config.normalizar(modo.nome), modo.id.replace("-", " ")}


def casar(texto, cfg=None):
    """("ativar", modo) | ("sair", None) | ("qual", None) | None.

    Frase quase exata, como as rotinas: "explica o modo foco do Windows" não ativa nada, e
    "desativa o modo avião" não é "sair do modo" (avião não é um modo do AEGIS).
    """
    cfg = cfg or aegis_config.obter()
    t = _limpar(texto)
    if not t:
        return None
    m = _SAIR.match(t)
    if m:
        nome = m.groupdict().get("nome")
        if not nome or any(nome in _nomes_de(x) for x in cfg.modos):
            return ("sair", None)
        return None
    if _QUAL.match(t):
        return ("qual", None)
    melhor, nota = None, 0.0
    for modo in cfg.modos:
        for f in modo.frases:
            n = 1.0 if t == f else difflib.SequenceMatcher(None, t, f).ratio()
            if n > nota:
                melhor, nota = modo, n
    return ("ativar", melhor) if nota >= _PARECIDO else None


# ------------------------------------------------------------------ programas
def _nome(alvo, cfg):
    import aegis_acoes
    if alvo in aegis_acoes.PROGRAMAS:
        return aegis_acoes.PROGRAMAS[alvo][0]
    p = next((p for p in cfg.programas if p.id == alvo), None)
    return p.nome if p else alvo


def _exes(alvo, cfg):
    import aegis_acoes
    if alvo in aegis_acoes.PROCESSOS:
        return {e.lower() for e in aegis_acoes.PROCESSOS[alvo]}
    p = next((p for p in cfg.programas if p.id == alvo), None)
    return {os.path.basename(p.caminho).lower()} if p else set()


def _processos_abertos():
    import psutil
    nomes = set()
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"]:
                nomes.add(p.info["name"].lower())
        except Exception:
            pass
    return nomes


def _juntar(nomes):
    nomes = list(nomes)
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


def _fechar_com_confirmacao(alvos, cfg, log, confirmar, pergunta, recusa):
    """Fecha `alvos` só se a voz confirmar. Devolve a frase para o usuário ("" se fechou)."""
    import aegis_rotinas
    nomes = _juntar(_nome(a, cfg) for a in alvos)
    if not confirmar:
        log(f"MODO: sem confirmação por voz; {nomes} continua(m) aberto(s).")
        return recusa.format(nomes=nomes)
    if not confirmar(pergunta.format(nomes=nomes)):
        log(f"MODO: fechar {nomes} NÃO autorizado.")
        return recusa.format(nomes=nomes)
    for a in alvos:
        try:
            log(f"MODO: {aegis_rotinas.fechar_programa(a, cfg)}")
        except Exception as e:
            log(f"MODO: falha ao fechar {a}: {type(e).__name__}: {e}")
    return ""


# ------------------------------------------------------------------ ativar e sair
def ativar(modo, log=print, cfg=None, confirmar=None):
    """Aplica o modo e guarda o que é preciso para desfazer. Devolve a frase a falar."""
    import aegis_acoes
    import aegis_rotinas
    import aegis_spotify
    cfg = cfg or aegis_config.obter()
    confirmar = confirmar if confirmar is not None else CONFIRMAR
    with _trava:
        anterior = ativo()
        if anterior:
            log(f"MODO: saindo de {anterior['nome']} antes de entrar em {modo.nome}")
            sair(log, cfg, confirmar=False, falar=False)
        log(f"MODO: ativando {modo.nome}")
        estado = {"id": modo.id, "nome": modo.nome, "desde": time.strftime("%Y-%m-%dT%H:%M:%S"),
                  "avisos": modo.avisos, "abertos": [], "volume_sistema_antes": None,
                  "spotify_volume_antes": None, "musica_iniciada": False, "musica_pausada": False,
                  "puladas": []}
        notas, falhas = [], 0
        abertos_agora = _processos_abertos()

        # 1) fechar o que atrapalha (desligado por padrão; ligado, confirma por voz)
        if modo.fechar_ativo and modo.fechar:
            rodando = [a for a in modo.fechar if _exes(a, cfg) & abertos_agora]
            if rodando:
                nota = _fechar_com_confirmacao(
                    rodando, cfg, log, confirmar, "Para o modo " + modo.nome + ", fecho {nomes}?",
                    "Deixei {nomes} aberto.")
                if nota:
                    notas.append(nota)

        # 2) abrir programas (só os que ainda não estão abertos contam como "do modo")
        for alvo in modo.abrir:
            if _exes(alvo, cfg) & abertos_agora:
                log(f"MODO: {_nome(alvo, cfg)} já estava aberto")
                continue
            try:
                res = aegis_rotinas.abrir_programa(alvo, cfg)
                log(f"MODO: {res}")
                if res.startswith("Abrindo"):
                    estado["abertos"].append(alvo)
                else:
                    notas.append(res)
            except Exception as e:
                falhas += 1
                log(f"MODO: falha ao abrir {alvo}: {type(e).__name__}: {e}")
        if modo.lado_a_lado and modo.abrir:
            try:
                aegis_rotinas.organizar_janelas(modo.abrir, cfg, log)
            except Exception as e:
                log(f"MODO: janelas lado a lado falharam: {e}")

        # 3) volume do Windows
        if modo.volume_sistema >= 0:
            try:
                import aegis_volume
                estado["volume_sistema_antes"] = aegis_volume.obter()
                aegis_volume.definir(modo.volume_sistema)
                log(f"MODO: volume do Windows {estado['volume_sistema_antes']}% -> {modo.volume_sistema}%")
            except Exception as e:
                falhas += 1
                log(f"MODO: volume do Windows falhou: {type(e).__name__}: {e}")

        # 4) Spotify
        if modo.musica != "manter" or modo.volume_spotify >= 0:
            if not aegis_spotify.configurado():
                log("MODO: Spotify sem API conectada; música e volume do Spotify ficam como estão.")
            else:
                try:
                    antes = aegis_spotify.estado() or {}
                    if modo.volume_spotify >= 0:
                        estado["spotify_volume_antes"] = antes.get("volume")
                    if modo.musica == "pausar" and antes.get("tocando"):
                        aegis_spotify.pausar()
                        estado["musica_pausada"] = True
                        log("MODO: música pausada")
                    if modo.musica == "tocar":
                        log(f"MODO: {aegis_acoes.tocar_musica(modo.termo, log)}")
                        estado["musica_iniciada"] = True
                    if modo.volume_spotify >= 0:
                        aegis_spotify.volume(modo.volume_spotify)
                        log(f"MODO: volume do Spotify -> {modo.volume_spotify}%")
                except Exception as e:
                    falhas += 1
                    log(f"MODO: Spotify falhou: {type(e).__name__}: {e}")

        _gravar(estado)
    _avisar_mudanca(estado)
    fala = modo.fala or f"Modo {modo.nome} ativado, senhor."
    if notas:
        fala += " " + " ".join(notas)
    if falhas:
        fala += " Uma parte falhou; detalhes no registro." if falhas == 1 else \
            f" {falhas} partes falharam; detalhes no registro."
    return fala


def sair(log=print, cfg=None, confirmar=None, falar=True):
    """Desfaz o modo ativo. confirmar=False: não pergunta nada (troca de modo)."""
    import aegis_acoes
    import aegis_spotify
    cfg = cfg or aegis_config.obter()
    if confirmar is None:
        confirmar = CONFIRMAR
    with _trava:
        e = ativo()
        if not e:
            return "Nenhum modo está ativo, senhor."
        log(f"MODO: saindo de {e['nome']}")
        notas = []
        # música e Spotify
        try:
            if e.get("musica_iniciada"):
                log(f"MODO: {aegis_acoes.parar_musica()}")
            elif e.get("musica_pausada") and aegis_spotify.configurado():
                aegis_spotify.continuar()
                log("MODO: retomando a música que estava tocando")
            if e.get("spotify_volume_antes") is not None and aegis_spotify.configurado():
                aegis_spotify.volume(e["spotify_volume_antes"])
        except Exception as erro:
            log(f"MODO: Spotify ao sair: {type(erro).__name__}: {erro}")
        # volume do Windows
        if e.get("volume_sistema_antes") is not None:
            try:
                import aegis_volume
                aegis_volume.definir(e["volume_sistema_antes"])
                log(f"MODO: volume do Windows de volta a {e['volume_sistema_antes']}%")
            except Exception as erro:
                log(f"MODO: volume do Windows ao sair: {erro}")
        # programas que o próprio modo abriu e ainda estão abertos
        abertos_agora = _processos_abertos()
        do_modo = [a for a in e.get("abertos", []) if _exes(a, cfg) & abertos_agora]
        if do_modo and confirmar is not False:
            nota = _fechar_com_confirmacao(do_modo, cfg, log, confirmar,
                                           "Fecho {nomes}, que o modo abriu?", "Deixei {nomes} aberto.")
            if nota:
                notas.append(nota)
        puladas = e.get("puladas") or []
        _apagar()
    _avisar_mudanca(None)
    if not falar:
        return ""
    fala = f"Modo {e['nome']} encerrado, senhor."
    if notas:
        fala += " " + " ".join(notas)
    if puladas:
        n = len(puladas)
        fala += (f" Enquanto isso, pulei a tarefa agendada {puladas[0]}." if n == 1 else
                 f" Enquanto isso, pulei {n} tarefas agendadas: {_juntar(puladas[:5])}.")
    return fala


def descrever(cfg=None):
    e = ativo()
    if not e:
        return "Nenhum modo está ativo, senhor."
    desde = e.get("desde", "")[11:16]
    return f"O modo {e['nome']} está ativo" + (f" desde as {desde}" if desde else "") + ", senhor."


def executar(acao, modo=None, log=print, cfg=None):
    """Ponto único para voz, Painel e agente."""
    if acao == "ativar":
        return ativar(modo, log, cfg)
    if acao == "sair":
        return sair(log, cfg)
    return descrever(cfg)
