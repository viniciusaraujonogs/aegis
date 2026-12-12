"""
aegis_informacoes.py — Clima, principais notícias e uma sugestão do momento (v3.3)

Ações de rotina "Falar o clima", "Falar as notícias" e "Sugestão do momento".

Fontes (gratuitas, sem chave de API; só leitura):
    Clima:    Open-Meteo (geocoding-api.open-meteo.com + api.open-meteo.com)
    Notícias: RSS público do G1 (manchete mais recente de cada seção)
Só o nome da cidade vai para o Open-Meteo; nada do usuário vai para o G1.
"""
import json
import random
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

_UA = {"User-Agent": "AEGIS/3.3 (assistente pessoal)"}
_TIMEOUT = 8
_CACHE_S = 600  # 10 min: chamar a rotina várias vezes não repete as consultas
_trava = threading.Lock()
_cache = {}

# seções do G1: a mais recente de cada uma (mistura assuntos em vez de 3 notícias iguais)
SECOES_G1 = (("Na política", "politica"), ("Na economia", "economia"), ("No mundo", "mundo"),
             ("No Ceará", "ce/ceara"))
_IGNORAR = ("assista", "vídeo", "video", "veja ", "ao vivo", "podcast", "quiz")

_UF = {"ac": "acre", "al": "alagoas", "ap": "amapa", "am": "amazonas", "ba": "bahia", "ce": "ceara",
       "df": "distrito federal", "es": "espirito santo", "go": "goias", "ma": "maranhao",
       "mt": "mato grosso", "ms": "mato grosso do sul", "mg": "minas gerais", "pa": "para",
       "pb": "paraiba", "pr": "parana", "pe": "pernambuco", "pi": "piaui", "rj": "rio de janeiro",
       "rn": "rio grande do norte", "rs": "rio grande do sul", "ro": "rondonia", "rr": "roraima",
       "sc": "santa catarina", "sp": "sao paulo", "se": "sergipe", "to": "tocantins"}

# códigos WMO do Open-Meteo -> descrição falada
_TEMPO = {0: "céu limpo", 1: "céu quase limpo", 2: "parcialmente nublado", 3: "nublado",
          45: "neblina", 48: "neblina", 51: "garoa fraca", 53: "garoa", 55: "garoa forte",
          61: "chuva fraca", 63: "chuva", 65: "chuva forte", 66: "chuva congelante", 67: "chuva congelante",
          71: "neve fraca", 73: "neve", 75: "neve forte", 80: "pancadas de chuva fracas",
          81: "pancadas de chuva", 82: "pancadas de chuva fortes", 95: "trovoadas",
          96: "trovoadas com granizo", 99: "trovoadas com granizo"}


def _sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn").strip()


def _baixar(url):
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
        dados = r.read(2_000_000)  # limite: um feed RSS nunca passa disso
    if dados[:2] == b"\x1f\x8b":
        # o G1 às vezes responde compactado mesmo sem pedirmos; descompacta com teto de 8 MB
        d = zlib.decompressobj(wbits=31)
        dados = d.decompress(dados, 8_000_000)
        if d.unconsumed_tail:
            raise ValueError("resposta grande demais")
    return dados


def _em_cache(chave, gerar):
    with _trava:
        item = _cache.get(chave)
        if item and time.time() - item[0] < _CACHE_S:
            return item[1]
    valor = gerar()
    with _trava:
        _cache[chave] = (time.time(), valor)
    return valor


# ------------------------------------------------------------------ clima
def localizar(cidade):
    """'São José, Santa Catarina' ou 'São José SC' -> (nome, estado, lat, lon). Levanta ValueError se não achar."""
    partes = [p.strip() for p in cidade.replace(" - ", ",").split(",") if p.strip()]
    if not partes:
        raise ValueError("cidade vazia")
    nome, estado = partes[0], (partes[1] if len(partes) > 1 else "")
    if not estado and " " in nome and _sem_acento(nome.rsplit(" ", 1)[1]) in _UF:
        nome, estado = nome.rsplit(" ", 1)
    estado = _sem_acento(estado)
    estado = _UF.get(estado, estado)
    q = urllib.parse.urlencode({"name": nome, "count": 10, "language": "pt", "countryCode": "BR"})
    dados = json.loads(_baixar(f"https://geocoding-api.open-meteo.com/v1/search?{q}"))
    res = dados.get("results") or []
    if estado:
        res = [r for r in res if _sem_acento(r.get("admin1", "")).startswith(estado)] or res
    if not res:
        raise ValueError(f"não achei a cidade {cidade}")
    r = res[0]
    return r["name"], r.get("admin1", ""), r["latitude"], r["longitude"]


def ler_clima(cidade):
    """Dados do clima de agora e do dia (com cache de 10 min)."""
    def gerar():
        nome, estado, lat, lon = localizar(cidade)
        q = urllib.parse.urlencode({
            "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 1,
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max"})
        d = json.loads(_baixar(f"https://api.open-meteo.com/v1/forecast?{q}"))
        c, dia = d["current"], d["daily"]
        return {"cidade": nome, "estado": estado, "temp": c["temperature_2m"],
                "sensacao": c.get("apparent_temperature"), "codigo": c.get("weather_code", -1),
                "maxima": dia["temperature_2m_max"][0], "minima": dia["temperature_2m_min"][0],
                "chuva": dia.get("precipitation_probability_max", [None])[0]}
    return _em_cache(("clima", _sem_acento(cidade)), gerar)


def frase_clima(d):
    t = round(d["temp"])
    partes = [f"Em {d['cidade']}, agora faz {t} graus"]
    if d["codigo"] in _TEMPO:
        partes[0] += f", {_TEMPO[d['codigo']]}"
    if d.get("sensacao") is not None and abs(d["sensacao"] - d["temp"]) >= 2:
        partes[0] += f", com sensação de {round(d['sensacao'])}"
    frase = partes[0] + f". Máxima de {round(d['maxima'])} e mínima de {round(d['minima'])}"
    if d.get("chuva") is not None:
        frase += f", com {d['chuva']}% de chance de chuva" if d["chuva"] >= 10 else ", sem previsão de chuva"
    return frase + "."


def falar_clima(cidade):
    try:
        return frase_clima(ler_clima(cidade))
    except ValueError as e:
        return f"Não consegui ver o clima: {e}."
    except Exception:
        return "Não consegui ver o clima agora, senhor. Talvez esteja sem internet."


# ------------------------------------------------------------------ notícias
def _manchetes_rss(xml_bytes, quantas=5):
    raiz = ET.fromstring(xml_bytes)
    titulos = []
    for item in raiz.iter("item"):
        t = " ".join((item.findtext("title") or "").split())
        if t and not any(_sem_acento(t).startswith(_sem_acento(p)) for p in _IGNORAR):
            titulos.append(t.rstrip(". "))
        if len(titulos) >= quantas:
            break
    return titulos


def ler_noticias():
    """Uma manchete recente de cada seção do G1, sem repetir (cache de 10 min)."""
    def secao(caminho):
        for tentativa in range(2):  # uma nova tentativa se o G1 demorar/falhar
            try:
                return _manchetes_rss(_baixar(f"https://g1.globo.com/rss/g1/{caminho}/"))
            except Exception:
                if tentativa:
                    return []  # uma seção fora do ar não derruba as outras

    def gerar():
        # as seções são buscadas ao mesmo tempo; a ordem da fala continua a de SECOES_G1
        with ThreadPoolExecutor(max_workers=len(SECOES_G1)) as ex:
            listas = list(ex.map(secao, [c for _, c in SECOES_G1]))
        vistas, saida = set(), []
        for (rotulo, _), titulos in zip(SECOES_G1, listas):
            for t in titulos:
                if t not in vistas:
                    vistas.add(t)
                    saida.append((rotulo, t))
                    break
        return saida
    return _em_cache(("noticias",), gerar)


def falar_noticias():
    try:
        itens = ler_noticias()
    except Exception:
        itens = []
    if not itens:
        return "Não consegui buscar as notícias agora, senhor."
    corpo = " ".join(f"{r}: {t}." for r, t in itens)
    return f"As principais notícias do G1. {corpo}"


# ------------------------------------------------------------------ sugestão do momento
_SUGESTOES = {
    "madrugada": ["Já é tarde, senhor. Que tal descansar um pouco?",
                  "Um copo de água e uma pausa para os olhos cairiam bem agora.",
                  "Se for continuar, diminua o brilho da tela para descansar a vista."],
    "manha": ["Que tal começar com um café e uma lista das três tarefas do dia?",
              "Um alongamento rápido de dois minutos antes de sentar?",
              "Beba um copo de água para acordar o corpo.",
              "Que tal uma playlist animada para começar o dia?",
              "Abra as janelas e deixe entrar um pouco de luz natural."],
    "tarde": ["Hora de uma pausa curta: levante, alongue e volte em cinco minutos.",
              "Que tal um lanche leve para manter a energia?",
              "Uma música instrumental pode ajudar na concentração agora.",
              "Revise o que já foi feito hoje; dá uma boa sensação de progresso.",
              "Já bebeu água nas últimas horas, senhor?"],
    "noite": ["Que tal uma partida rápida com os amigos no Discord?",
              "Um filme ou um episódio de série para relaxar?",
              "Uma boa hora para ler alguns capítulos de um livro.",
              "Que tal deixar a mesa organizada para amanhã?",
              "Diminua as luzes e coloque algo calmo para tocar."],
    "calor": ["Está quente: mantenha uma garrafa de água por perto.",
              "Com esse calor, um suco gelado cairia bem."],
    "chuva": ["Há boa chance de chuva hoje; se for sair, leve o guarda-chuva.",
              "Dia de chuva combina com um café e uma playlist tranquila."],
    "sol": ["O tempo está bom; que tal uma caminhada curta para respirar ar fresco?"],
}
_recentes = []


def _periodo(hora):
    return "madrugada" if hora < 5 else "manha" if hora < 12 else "tarde" if hora < 18 else "noite"


def sugestao(agora=None, clima=None, sorteio=random):
    """Sorteia uma sugestão que combina com a hora e o clima, sem repetir as últimas três."""
    agora = agora or datetime.now()
    grupos = [_periodo(agora.hour)]
    if clima:
        if clima.get("temp", 0) >= 30:
            grupos.append("calor")
        if (clima.get("chuva") or 0) >= 60:
            grupos.append("chuva")
        elif clima.get("codigo") in (0, 1) and 6 <= agora.hour < 17 and clima.get("temp", 0) < 32:
            grupos.append("sol")
    opcoes = [s for g in grupos for s in _SUGESTOES[g]]
    novas = [s for s in opcoes if s not in _recentes] or opcoes
    escolha = sorteio.choice(novas)
    _recentes.append(escolha)
    del _recentes[:-3]
    return escolha


def falar_sugestao(cidade=""):
    """Usa o clima já consultado (cache) se houver uma cidade; sem internet, só pela hora."""
    clima = None
    if cidade:
        try:
            clima = ler_clima(cidade)
        except Exception:
            clima = None
    return "Sugestão: " + sugestao(clima=clima)
