"""
aegis_nlu.py — Entendimento de comandos do AEGIS (determinístico primeiro, IA depois)

Camadas:
  1) normalizar()          -> tira acentos/pontuação, corrige erros típicos do Whisper
  2) interpretar_comando() -> regras com gramática "verbo + alvo" (sem IA, 0 ms)
  3) com Claude disponível -> o pedido vai direto ao agente (aegis_agente.agente_web)
     sem Claude            -> classificar_llm(): Ollama com SAÍDA ESTRUTURADA (JSON com enum)
  4) executar()            -> traduz a intenção para as suas tags RUN:... já existentes

O LLM NÃO escolhe ferramenta livremente: ele só classifica em uma lista fechada
e o código valida o resultado. Conversa livre e tarefas web multi-etapa são os
únicos casos em que ele "solta" (conversa / tarefa_web).

Teste sem GPU:  python aegis_nlu.py
"""
import re
import json
import difflib
import unicodedata
from dataclasses import dataclass

WAKE_WORDS = ("socrates", "aegis")
MODELO_LOCAL = "qwen3:8b"

# ==========================================
# CATÁLOGO FECHADO DE PROGRAMAS
# ==========================================
# tag = o que o seu ejecutar_comando_local já entende em RUN:<tag>
APPS = {
    "chrome":    {"nome": "navegador",         "tag": "browser",   "aliases": ["chrome", "navegador", "browser", "google", "youtube"]},
    "whatsapp":  {"nome": "WhatsApp",          "tag": "whatsapp",  "aliases": ["whatsapp", "zap"]},
    "vscode":    {"nome": "VS Code",           "tag": "vscode",    "aliases": ["vscode", "code", "editor"]},
    "valorant":  {"nome": "Valorant",          "tag": "valorant",  "aliases": ["valorant"]},
    "lol":       {"nome": "League of Legends", "tag": "lol",       "aliases": ["lol", "league"]},
    "cyberpunk": {"nome": "Cyberpunk",         "tag": "cyberpunk", "aliases": ["cyberpunk"]},
}
_ALIAS = {a: k for k, d in APPS.items() for a in d["aliases"]}

# Variações que o Whisper costuma gerar -> forma canônica
CORRECOES = {
    r"you tube": "youtube", r"u tube": "youtube", r"yutube": "youtube",
    r"iutube": "youtube", r"yotube": "youtube",
    r"whats app": "whatsapp", r"watsapp": "whatsapp", r"zapzap": "whatsapp",
    r"vs code": "vscode", r"visual studio code": "vscode", r"visual studio": "vscode",
    r"league of legends": "lol", r"liga das lendas": "lol",
    r"cyber punk": "cyberpunk", r"google chrome": "chrome", r"crome": "chrome",
}

FILLER_INICIO = re.compile(
    r"^(?:(?:por favor|pode|poderia|consegue|voce|vc|quero que|quero|queria|"
    r"gostaria de|preciso que|me|ai|entao|agora)\s+)+"
)
STOP_BORDA = {"o", "a", "os", "as", "um", "uma", "no", "na", "pelo", "pela", "por",
              "de", "do", "da", "para", "pra", "me", "la", "ai", "favor", "mim",
              "musica", "video", "videos", "clipe", "e"}

PARAR_V = {"para", "pare", "parar", "pausa", "pause", "pausar", "interrompe", "interrompa",
           "interromper", "desliga", "desligue", "desligar", "cancela", "cancele",
           "cancelar", "silencia", "silencie", "silenciar"}
TOCAR_V = {"toca", "toque", "tocar", "coloca", "coloque", "colocar", "reproduz",
           "reproduza", "reproduzir", "bota", "bote", "botar", "ouvir"}
ABRIR_S = ("abr", "inici", "execut", "lanc", "lig", "rod")
FECHAR_S = ("fech", "encerr", "finaliz")
PESQ_S = ("pesquis", "busc", "procur", "most", "ach")


@dataclass
class Intent:
    acao: str
    alvo: str = ""
    termo: str = ""
    origem: str = "regex"


# ==========================================
# 1. NORMALIZAÇÃO
# ==========================================
def normalizar(texto):
    t = unicodedata.normalize("NFD", texto.lower().strip())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    for errado, certo in CORRECOES.items():
        t = re.sub(rf"\b{errado}\b", certo, t)
    t = re.sub(rf"^(?:{'|'.join(WAKE_WORDS)})\s+", "", t)
    return t


def _verbo(tok):
    if tok in PARAR_V:
        return "parar"
    if tok in TOCAR_V:
        return "tocar"
    if tok.startswith(ABRIR_S):
        return "abrir"
    if tok.startswith(FECHAR_S):
        return "fechar"
    if tok.startswith(PESQ_S):
        return "pesquisar"
    return ""


def _limpar_bordas(texto):
    toks = texto.split()
    while toks and toks[0] in STOP_BORDA:
        toks.pop(0)
    while toks and toks[-1] in STOP_BORDA:
        toks.pop()
    return " ".join(toks)


def _apps_em(texto):
    achados = []
    for tok in texto.split():
        chave = _ALIAS.get(tok)
        if not chave and len(tok) >= 5:  # tolera erro de transcrição (valorante, cyberpank)
            m = difflib.get_close_matches(tok, _ALIAS.keys(), n=1, cutoff=0.8)
            chave = _ALIAS[m[0]] if m else None
        if chave and chave not in achados:
            achados.append(chave)
    return achados


# ==========================================
# 2. ROTEADOR DETERMINÍSTICO
# ==========================================
_SPLIT = re.compile(
    r"\s+(?:e\s+)?(?:depois|em seguida)\s+"
    r"|\s+e\s+(?=(?:abr|fech|toc|pesquis|paus|inici|lanc)\w*\b)"
)


def _interpretar_parte(parte):
    parte = FILLER_INICIO.sub("", parte).strip()
    if not parte:
        return None
    toks = parte.split()
    verbo, resto = _verbo(toks[0]), " ".join(toks[1:])

    # Status do hardware
    if re.search(r"\b(status|temperatura|uso|como esta|quanto)\b", parte):
        if re.search(r"\b(gpu|placa de video|placa)\b", parte):
            return [Intent("status_gpu")]
        if re.search(r"\b(pc|computador|hardware|cpu|ram|memoria|maquina)\b", parte):
            return [Intent("status_pc")]

    # Controles do Spotify (próxima, anterior, continuar, volume)
    if re.search(r"\b(proxima|pula|pular|passa|avanca)\b.*\b(musica|faixa)\b|\bproxima musica\b", parte):
        return [Intent("controle_musica", alvo="proxima")]
    if re.search(r"\b(musica|faixa) anterior\b|\bvolta (a )?(musica|faixa)\b", parte):
        return [Intent("controle_musica", alvo="anterior")]
    if re.search(r"\b(continua|continuar|retoma|retomar|despausa|despausar)\b.*\b(musica|som)\b", parte):
        return [Intent("controle_musica", alvo="continuar")]
    m = re.search(r"\bvolume\b\D*(\d{1,3})\b", parte)
    if m:
        return [Intent("controle_musica", alvo="volume", termo=m.group(1))]
    if re.search(r"\b(que|qual) musica (e essa|esta tocando|ta tocando)\b", parte):
        return [Intent("controle_musica", alvo="tocando")]

    # Parar música
    if verbo == "parar" and re.search(r"\b(musica|som|audio|player|tocando|tocar|video)\b", resto):
        return [Intent("parar_musica")]

    # Imagem / foto / mapa
    m = re.search(r"\b(imagem|imagens|foto|fotos|figura|figuras|mapa|mapas)\b", parte)
    if m and verbo in ("pesquisar", "abrir"):
        t = re.sub(r"\b(imagem|imagens|foto|fotos|figura|figuras)\b", " ", resto)
        termo = _limpar_bordas(t)
        if termo:
            return [Intent("pesquisar_imagem", termo=termo)]

    # Tocar no navegador (YouTube no Chrome já tocando): "toca X no navegador / no chrome / no youtube"
    NAVEG = r"\b(?:no|pelo|pro|na)?\s*(?:navegador|chrome|browser|youtube)\b"
    if verbo == "tocar" and re.search(NAVEG, resto):
        termo = _limpar_bordas(re.sub(NAVEG, " ", resto))
        if termo:
            return [Intent("tocar_navegador", termo=termo)]

    # YouTube (qualquer verbo, exceto fechar)
    if "youtube" in toks and verbo != "fechar":
        t = re.sub(r"\b(?:no|pelo|pro|do|de|na)?\s*youtube\b", " ", resto)
        return [Intent("abrir_youtube", termo=_limpar_bordas(t))]

    # Tocar música (sem YouTube): termo no fim
    if verbo == "tocar":
        termo = _limpar_bordas(re.sub(r"\b(?:no|pelo|na)?\s*spotify\b", " ", resto))
        if termo:
            return [Intent("tocar_musica", termo=termo)]
        return [Intent("perguntar", termo="Qual música o senhor quer ouvir?")]

    # Fechar / abrir programa (somente do catálogo fechado)
    if verbo in ("fechar", "abrir"):
        apps = _apps_em(resto)
        if apps:
            acao = "fechar_programa" if verbo == "fechar" else "abrir_app"
            return [Intent(acao, alvo=a) for a in apps]

    return None


def interpretar_comando(texto):
    """Devolve lista de Intent ou None (se qualquer parte não for entendida)."""
    t = normalizar(texto)
    if not t:
        return None
    intents = []
    for parte in _SPLIT.split(t):
        r = _interpretar_parte(parte)
        if r is None:
            return None
        intents.extend(r)
    return intents or None


# ==========================================
# 3. CLASSIFICADOR LLM (saída estruturada)
# ==========================================
ACOES = ["abrir_app", "fechar_programa", "abrir_youtube", "pesquisar_imagem", "tocar_musica",
         "parar_musica", "status_pc", "status_gpu", "abrir_site", "tarefa_web", "conversa"]

SCHEMA_NLU = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ACOES},
        "alvo": {"type": "string"},
        "termo": {"type": "string"},
        "resposta": {"type": "string"},
    },
    "required": ["acao", "alvo", "termo", "resposta"],
}

PROMPT_NLU = (
    "Você classifica pedidos de voz do Vinícius para o assistente AEGIS. "
    "Responda SOMENTE com o JSON pedido. Idioma: português do Brasil, sem palavras em inglês.\n"
    "Campos: acao (uma da lista), alvo (nome do programa ou URL, senão vazio), "
    "termo (texto de busca, senão vazio), resposta (só para acao=conversa: no máximo 2 frases, "
    "na voz de Sócrates, a voz do AEGIS: calmo, humilde, direto, tratando o usuário por senhor; "
    "não invente citações).\n"
    f"Programas válidos para alvo: {', '.join(APPS)}.\n"
    "Regras:\n"
    "- YouTube (pesquisar/abrir/tocar) = abrir_youtube. Nunca abrir_site.\n"
    "- Fechar YouTube ou site = fechar_programa com alvo chrome.\n"
    "- Imagem, foto ou mapa = pesquisar_imagem.\n"
    "- Perguntas e bate-papo = conversa. Tarefa que exige navegar em várias páginas = tarefa_web.\n"
    "Exemplos:\n"
    "'coloca um lofi no youtube' -> {acao: abrir_youtube, termo: lofi}\n"
    "'fecha o youtube' -> {acao: fechar_programa, alvo: chrome}\n"
    "'quero ver fotos de cachorro' -> {acao: pesquisar_imagem, termo: cachorro}\n"
    "'abre o github' -> {acao: abrir_site, alvo: github.com}\n"
    "'quanto é 7 vezes 8' -> {acao: conversa, resposta: 7 vezes 8 é 56.}\n"
    "'entra no meu email e me diz o último assunto' -> {acao: tarefa_web}"
)


def classificar_llm(texto, site_permitido=lambda url: True):
    """Classifica com saída estruturada. Valida tudo; na dúvida, vira 'perguntar'."""
    import ollama
    msgs = [{"role": "system", "content": PROMPT_NLU}, {"role": "user", "content": texto}]
    kw = dict(model=MODELO_LOCAL, messages=msgs, format=SCHEMA_NLU,
              options={"temperature": 0, "num_ctx": 2048}, keep_alive="10m")
    try:
        r = ollama.chat(think=False, **kw)
    except (TypeError, ollama.ResponseError):
        r = ollama.chat(**kw)

    try:
        d = json.loads(r.message.content)
    except Exception:
        return Intent("perguntar", termo="Não entendi, senhor. Pode repetir?", origem="llm")

    acao, alvo, termo = d.get("acao"), (d.get("alvo") or "").lower(), (d.get("termo") or "").strip()
    if acao not in ACOES:
        return Intent("conversa", termo=d.get("resposta") or "Não entendi, senhor.", origem="llm")

    if acao in ("abrir_app", "fechar_programa"):
        apps = _apps_em(normalizar(alvo))
        if not apps:
            return Intent("perguntar", termo="Qual programa, senhor?", origem="llm")
        return Intent(acao, alvo=apps[0], origem="llm")
    if acao in ("abrir_youtube", "pesquisar_imagem", "tocar_musica") and not termo and acao != "abrir_youtube":
        return Intent("perguntar", termo="O que devo pesquisar, senhor?", origem="llm")
    if acao == "abrir_site":
        url = alvo if alvo.startswith("http") else "https://" + alvo
        if not alvo or not site_permitido(url):
            return Intent("perguntar", termo="Esse site não está na lista permitida, senhor.", origem="llm")
        return Intent(acao, alvo=url, origem="llm")
    if acao == "conversa":
        return Intent(acao, termo=d.get("resposta") or "Pois não, senhor?", origem="llm")
    return Intent(acao, alvo=alvo, termo=termo, origem="llm")


# ==========================================
# 4. EXECUÇÃO (usa as tags RUN: reais do aegis_acoes.py)
# ==========================================
# IMPORTANTE: tags que o aegis_acoes SUBSTITUI pelo resultado da função
# (parar_musica, youtube_, fechar_, status_, pesquisar_imagem_) vão SOZINHAS,
# sem texto depois, senão a fala sai duplicada.
def executar(intent, log, executar_tag, extras=None, agente_web=None, texto=""):
    """extras: dict acao -> função(intent) -> fala (opcional, sobrescreve o padrão)."""
    extras = extras or {}
    a = intent.acao
    t = intent.termo.replace(" ", "_")

    if a in extras:
        return extras[a](intent)
    if a == "abrir_app":
        d = APPS[intent.alvo]
        return executar_tag(f"RUN:{d['tag']} Abrindo o {d['nome']}.", log)
    if a == "fechar_programa":
        return executar_tag(f"RUN:fechar_{intent.alvo}", log)
    if a == "abrir_youtube":
        return executar_tag(f"RUN:youtube_{t}", log)
    if a == "tocar_musica":
        return executar_tag(f"RUN:play_{t} Tocando agora.", log)
    if a == "tocar_navegador":
        return executar_tag(f"RUN:navegador_{t}", log)
    if a == "controle_musica":
        return executar_tag(f"RUN:musica_{intent.alvo}" + (f"_{intent.termo}" if intent.termo else ""), log)
    if a == "parar_musica":
        return executar_tag("RUN:parar_musica", log)
    if a == "pesquisar_imagem":
        return executar_tag(f"RUN:pesquisar_imagem_{t}", log)
    if a == "status_pc":
        return executar_tag("RUN:status_pc", log)
    if a == "status_gpu":
        return executar_tag("RUN:status_gpu", log)
    if a in ("perguntar", "conversa"):
        return intent.termo
    if a == "tarefa_web" and agente_web:
        return agente_web(texto)
    return "Ainda não sei fazer isso, senhor."


def _programa_cadastrado(texto):
    """'abre o discord' / 'fecha o discord' para programas cadastrados no Painel."""
    import aegis_config
    t = normalizar(texto)
    toks = t.split()
    if not toks:
        return None
    verbo = _verbo(toks[0])
    if verbo not in ("abrir", "fechar"):
        return None
    resto = " " + " ".join(toks[1:]) + " "
    for p in aegis_config.obter().programas:
        nomes = {aegis_config.normalizar(p.nome), p.id.replace("-", " ")}
        if any(f" {n} " in resto for n in nomes if n):
            return verbo, p.id
    return None


def processar(texto, log, executar_tag, extras=None, agente_web=None, site_permitido=lambda u: True):
    # 1) Rotinas do Painel têm prioridade (frase quase exata)
    import aegis_rotinas
    rotina = aegis_rotinas.casar(texto)
    if rotina:
        log(f"NLU[rotina]: {rotina.id}")
        return aegis_rotinas.executar(rotina, log)
    # 1b) Modos de contexto (v3.4): ativar, sair, qual está ativo (local, sem API)
    import aegis_modos
    modo = aegis_modos.casar(texto)
    if modo:
        acao, m = modo
        log(f"NLU[modo]: {acao}{' ' + m.id if m else ''}")
        return aegis_modos.executar(acao, m, log)
    # 2) Programas cadastrados no Painel
    prog = _programa_cadastrado(texto)
    if prog:
        verbo, pid = prog
        log(f"NLU[painel]: {verbo}_programa alvo='{pid}'")
        return aegis_rotinas.abrir_programa(pid) if verbo == "abrir" else aegis_rotinas.fechar_programa(pid)
    intents = interpretar_comando(texto)
    if intents is None:
        # Com o Claude disponível, o agente (que tem todas as ferramentas) resolve direto:
        # uma chamada em vez de "classificar + agir".
        import aegis_claude
        if agente_web and aegis_claude.disponivel():
            log("NLU[claude]: pedido aberto -> agente")
            return agente_web(texto)
        intents = [classificar_llm(texto, site_permitido)]
    falas = []
    for i in intents:
        log(f"NLU[{i.origem}]: {i.acao} alvo='{i.alvo}' termo='{i.termo}'")
        falas.append(executar(i, log, executar_tag, extras, agente_web, texto))
    return " ".join(f for f in falas if f)


# ==========================================
# AUTOTESTE (só o roteador, sem GPU)
# ==========================================
CASOS = [
    ("abre o chrome", [("abrir_app", "chrome", "")]),
    ("Sócrates, abra o Google Chrome por favor", [("abrir_app", "chrome", "")]),
    ("pode abrir o valorante", [("abrir_app", "valorant", "")]),
    ("abre o watsapp", [("abrir_app", "whatsapp", "")]),
    ("fecha o whatsapp", [("fechar_programa", "whatsapp", "")]),
    ("fecha o youtube", [("fechar_programa", "chrome", "")]),
    ("encerra o vs code", [("fechar_programa", "vscode", "")]),
    ("pare a música", [("parar_musica", "", "")]),
    ("pausa a música", [("parar_musica", "", "")]),
    ("desliga o som", [("parar_musica", "", "")]),
    ("para de tocar", [("parar_musica", "", "")]),
    ("pesquisa gatos no youtube", [("abrir_youtube", "", "gatos")]),
    ("toca lofi no you tube", [("tocar_navegador", "", "lofi")]),
    ("quero ouvir rock e roll no youtube", [("tocar_navegador", "", "rock e roll")]),
    ("pesquisa vídeos de receita de bolo no youtube", [("abrir_youtube", "", "receita de bolo")]),
    ("abre o youtube", [("abrir_youtube", "", "")]),
    ("toca despacito", [("tocar_musica", "", "despacito")]),
    ("toca coldplay no spotify", [("tocar_musica", "", "coldplay")]),
    ("toca lofi no navegador", [("tocar_navegador", "", "lofi")]),
    ("coloca linkin park no chrome", [("tocar_navegador", "", "linkin park")]),
    ("próxima música", [("controle_musica", "proxima", "")]),
    ("pula essa música", [("controle_musica", "proxima", "")]),
    ("volta a música", [("controle_musica", "anterior", "")]),
    ("continua a música", [("controle_musica", "continuar", "")]),
    ("coloca o volume em 40", [("controle_musica", "volume", "40")]),
    ("toca a música numb por favor", [("tocar_musica", "", "numb")]),
    ("toca música", [("perguntar", "", "Qual música o senhor quer ouvir?")]),
    ("pesquisa imagem de gatos", [("pesquisar_imagem", "", "gatos")]),
    ("mostre um mapa de fortaleza", [("pesquisar_imagem", "", "mapa de fortaleza")]),
    ("status do pc", [("status_pc", "", "")]),
    ("temperatura da gpu", [("status_gpu", "", "")]),
    ("abre o chrome e fecha o whatsapp", [("abrir_app", "chrome", ""), ("fechar_programa", "whatsapp", "")]),
    ("fecha o chrome e o whatsapp", [("fechar_programa", "chrome", ""), ("fechar_programa", "whatsapp", "")]),
    ("abre o github", None),
    ("qual a capital da frança", None),
    ("quem foi einstein", None),
]


def autoteste():
    ok = 0
    for frase, esperado in CASOS:
        r = interpretar_comando(frase)
        obtido = None if r is None else [(i.acao, i.alvo, i.termo) for i in r]
        passou = obtido == esperado
        ok += passou
        print(("OK  " if passou else "FALHA"), frase, "->", obtido, "" if passou else f"(esperado {esperado})")
    print(f"\n{ok}/{len(CASOS)} casos corretos")
    return ok == len(CASOS)


if __name__ == "__main__":
    autoteste()