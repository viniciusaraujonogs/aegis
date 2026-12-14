"""
aegis_config.py — Configuração do AEGIS editável pelo Painel (sem mexer no código)

Arquivo: config/aegis.json (criado com valores padrão na primeira execução).

Garantias:
  - Tudo é validado (pydantic) antes de salvar: um valor errado nunca chega ao núcleo.
  - Gravação atômica (arquivo temporário + troca) e cópia .bak da versão anterior:
    queda de energia no meio da gravação não corrompe a configuração.
  - Se o arquivo estiver corrompido ou inválido, o AEGIS usa o .bak ou os padrões e avisa.
  - Leitura barata: a configuração fica em memória e só é relida quando o arquivo muda.
  - Rotinas só usam ações de um CATÁLOGO FECHADO (nada de comandos livres).
"""
import json
import os
import re
import threading
import unicodedata
from datetime import date
from typing import List, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

RAIZ = os.path.dirname(os.path.abspath(__file__))
PASTA = os.environ.get("AEGIS_CONFIG_DIR") or os.path.join(RAIZ, "config")  # testes usam pasta temporária
ARQUIVO = os.path.join(PASTA, "aegis.json")
VERSAO = 1

_RE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def normalizar(texto):
    """minúsculas, sem acentos e sem pontuação (mesma regra do entendimento de comandos)."""
    t = unicodedata.normalize("NFD", (texto or "").lower().strip())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def gerar_id(nome, existentes=()):
    base = re.sub(r"[^a-z0-9]+", "-", normalizar(nome)).strip("-")[:32] or "item"
    novo, n = base, 2
    while novo in existentes:
        novo, n = f"{base}-{n}", n + 1
    return novo


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ------------------------------------------------------------------ catálogo de ações
TIPOS_ACAO = ("abrir_programa", "fechar_programa", "tocar_musica", "tocar_navegador", "volume",
              "pausar_musica", "continuar_musica", "proxima_musica", "parar_musica", "falar",
              "abrir_site", "esperar", "clima", "noticias", "sugestao", "bloquear_tela")

CATALOGO_ACOES = [
    # tipo, rótulo, ícone, campo que a ação usa ("" = nenhum)
    {"tipo": "abrir_programa", "rotulo": "Abrir programa", "icone": "rocket", "campo": "alvo"},
    {"tipo": "fechar_programa", "rotulo": "Fechar programa", "icone": "square-x", "campo": "alvo"},
    {"tipo": "tocar_musica", "rotulo": "Tocar no Spotify", "icone": "music", "campo": "termo"},
    {"tipo": "tocar_navegador", "rotulo": "Tocar no YouTube (Chrome)", "icone": "brand-chrome", "campo": "termo"},
    {"tipo": "volume", "rotulo": "Volume do Spotify", "icone": "volume", "campo": "valor"},
    {"tipo": "pausar_musica", "rotulo": "Pausar música", "icone": "player-pause", "campo": ""},
    {"tipo": "continuar_musica", "rotulo": "Continuar música", "icone": "player-play", "campo": ""},
    {"tipo": "proxima_musica", "rotulo": "Próxima música", "icone": "player-skip-forward", "campo": ""},
    {"tipo": "parar_musica", "rotulo": "Parar música", "icone": "player-stop", "campo": ""},
    {"tipo": "falar", "rotulo": "Falar uma frase", "icone": "message", "campo": "texto"},
    {"tipo": "abrir_site", "rotulo": "Abrir site", "icone": "world", "campo": "url"},
    {"tipo": "esperar", "rotulo": "Esperar", "icone": "hourglass", "campo": "segundos"},
    # v3.3: informações faladas (Open-Meteo e G1; sem chave de API)
    {"tipo": "clima", "rotulo": "Falar o clima", "icone": "temperature", "campo": "cidade"},
    {"tipo": "noticias", "rotulo": "Falar as notícias (G1)", "icone": "info-circle", "campo": ""},
    {"tipo": "sugestao", "rotulo": "Sugestão do momento", "icone": "bolt", "campo": ""},
    # v3.4: o mesmo que Win+L (a música e a voz continuam tocando com a tela bloqueada)
    {"tipo": "bloquear_tela", "rotulo": "Bloquear a tela (Win+L)", "icone": "lock", "campo": ""},
]


class Acao(_Base):
    tipo: Literal[TIPOS_ACAO]
    alvo: str = Field("", max_length=40)
    termo: str = Field("", max_length=120)
    valor: int = Field(50, ge=0, le=100)
    texto: str = Field("", max_length=300)
    url: str = Field("", max_length=300)
    segundos: float = Field(1.0, ge=0.5, le=60)

    @model_validator(mode="after")
    def _campos(self):
        t = self.tipo
        if t in ("abrir_programa", "fechar_programa") and not self.alvo:
            raise ValueError("escolha o programa")
        if t in ("tocar_musica", "tocar_navegador") and not self.termo:
            raise ValueError("diga o que tocar")
        if t == "clima" and len(self.termo.strip()) < 2:
            raise ValueError("escreva a cidade do clima")
        if t == "falar" and not self.texto:
            raise ValueError("escreva a frase")
        if t == "abrir_site" and not re.match(r"^https://[^\s/$.?#][^\s]*$", self.url):
            raise ValueError("o site precisa começar com https://")
        return self


class Rotina(_Base):
    id: str
    nome: str = Field(min_length=1, max_length=60)
    ativa: bool = True
    frases: List[str] = Field(min_length=1, max_length=10)
    acoes: List[Acao] = Field(min_length=1, max_length=20)
    lado_a_lado: bool = True  # v3.3: janelas que a rotina abriu ficam lado a lado

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not _RE_ID.match(v):
            raise ValueError("id inválido (use letras minúsculas, números e hífen)")
        return v

    @field_validator("frases")
    @classmethod
    def _frases(cls, v):
        limpas = []
        for f in v:
            n = normalizar(f)
            if len(n) < 3 or len(n) > 60:
                raise ValueError(f"frase '{f}' deve ter entre 3 e 60 letras")
            if n not in limpas:
                limpas.append(n)
        return limpas


class Quando(_Base):
    tipo: Literal["uma_vez", "diario", "semanal"]
    hora: str
    dias: List[int] = Field(default_factory=list)  # 0 = segunda ... 6 = domingo
    data: str = ""                                  # AAAA-MM-DD, para "uma_vez"

    @model_validator(mode="after")
    def _validar(self):
        if not _RE_HORA.match(self.hora):
            raise ValueError("hora no formato HH:MM")
        if self.tipo == "semanal":
            if not self.dias or any(d not in range(7) for d in self.dias):
                raise ValueError("escolha pelo menos um dia da semana")
            self.dias = sorted(set(self.dias))
        if self.tipo == "uma_vez":
            try:
                date.fromisoformat(self.data)
            except ValueError:
                raise ValueError("data no formato AAAA-MM-DD")
        return self


class Tarefa(_Base):
    id: str
    nome: str = Field(min_length=1, max_length=60)
    ativa: bool = True
    rotina: str = ""                          # executa uma rotina...
    falar: str = Field("", max_length=300)    # ...ou só fala um aviso
    quando: Quando

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not _RE_ID.match(v):
            raise ValueError("id inválido")
        return v

    @model_validator(mode="after")
    def _algo(self):
        if not self.rotina and not self.falar:
            raise ValueError("escolha uma rotina ou escreva um aviso")
        return self


# ------------------------------------------------------------------ modos de contexto (v3.4)
ICONES_MODO = ("briefcase", "book", "target", "device-gamepad-2", "bolt", "music", "brain", "device-desktop")
# frases fixas para sair do modo (nenhum modo ou rotina pode usá-las)
FRASES_SAIR = ("sair do modo", "modo normal", "voltar ao normal")


def _frases_limpas(v):
    limpas = []
    for f in v:
        n = normalizar(f)
        if len(n) < 3 or len(n) > 60:
            raise ValueError(f"frase '{f}' deve ter entre 3 e 60 letras")
        if n not in limpas:
            limpas.append(n)
    return limpas


class Modo(_Base):
    """Perfil de ambiente: "Sócrates, modo foco" arruma o PC; "sair do modo" desfaz."""
    id: str
    nome: str = Field(min_length=1, max_length=30)
    icone: Literal[ICONES_MODO] = "bolt"
    frases: List[str] = Field(min_length=1, max_length=10)
    abrir: List[str] = Field(default_factory=list, max_length=8)     # programas do catálogo
    lado_a_lado: bool = True
    fechar: List[str] = Field(default_factory=list, max_length=8)
    fechar_ativo: bool = False        # desligado por padrão; ligado, confirma por voz antes
    volume_sistema: int = Field(-1, ge=-1, le=100)    # -1 = não mexe
    musica: Literal["manter", "tocar", "pausar"] = "manter"
    termo: str = Field("", max_length=120)
    volume_spotify: int = Field(-1, ge=-1, le=100)    # -1 = não mexe
    avisos: Literal["normais", "discretos", "silenciosos"] = "normais"
    fala: str = Field("", max_length=200)             # vazio = "Modo X ativado, senhor."

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not _RE_ID.match(v):
            raise ValueError("id inválido (use letras minúsculas, números e hífen)")
        return v

    @field_validator("frases")
    @classmethod
    def _frases(cls, v):
        limpas = _frases_limpas(v)
        for f in limpas:
            if f in FRASES_SAIR:
                raise ValueError(f"'{f}' é a frase para sair do modo")
        return limpas

    @model_validator(mode="after")
    def _coerente(self):
        if self.musica == "tocar" and not self.termo:
            raise ValueError("diga o que tocar no Spotify")
        repetidos = set(self.abrir) & set(self.fechar)
        if repetidos:
            raise ValueError(f"o modo abre e fecha o mesmo programa: {', '.join(sorted(repetidos))}")
        return self


def modos_padrao(frases_ocupadas=()):
    """Os 4 modos de exemplo. Frases já usadas por rotinas ativas ficam de fora."""
    ocupadas = {normalizar(f) for f in frases_ocupadas}
    exemplos = [
        dict(id="trabalho", nome="Trabalho", icone="briefcase", frases=["modo trabalho", "vamos trabalhar"],
             abrir=["vscode"], musica="tocar", termo="lofi para concentrar", volume_spotify=25,
             fala="Ambiente de trabalho pronto, senhor."),
        dict(id="estudo", nome="Estudo", icone="book", frases=["modo estudo", "hora de estudar"],
             abrir=["chrome"], musica="tocar", termo="música clássica para estudar", volume_spotify=20,
             avisos="discretos", fala="Bons estudos, senhor."),
        dict(id="foco", nome="Foco", icone="target", frases=["modo foco", "preciso de foco"],
             fechar=["whatsapp"], musica="pausar", avisos="silenciosos",
             fala="Modo foco. Fico em silêncio até o senhor me chamar."),
        dict(id="jogo", nome="Jogo", icone="device-gamepad-2", frases=["modo jogo", "modo gamer", "vamos jogar"],
             abrir=["valorant"], lado_a_lado=False, fechar=["vscode", "chrome"], volume_sistema=60,
             musica="pausar", avisos="silenciosos", fala="Bom jogo, senhor."),
    ]
    modos = []
    for e in exemplos:
        e["frases"] = [f for f in e["frases"] if f not in ocupadas]
        if e["frases"]:
            modos.append(Modo(**e))
    return modos


class Programa(_Base):
    id: str
    nome: str = Field(min_length=1, max_length=40)
    caminho: str = Field(min_length=4, max_length=260)

    @field_validator("id")
    @classmethod
    def _id(cls, v):
        if not _RE_ID.match(v):
            raise ValueError("id inválido")
        return v

    @field_validator("caminho")
    @classmethod
    def _exe(cls, v):
        if not v.lower().endswith(".exe"):
            raise ValueError("escolha um arquivo .exe")
        return v


class Ativacao(_Base):
    palavras: List[str] = Field(min_length=1, max_length=8)

    @field_validator("palavras")
    @classmethod
    def _palavras(cls, v):
        limpas = []
        for p in v:
            p = " ".join(p.lower().split())
            if not 3 <= len(p) <= 30:
                raise ValueError(f"'{p}' deve ter entre 3 e 30 letras")
            if p not in limpas:
                limpas.append(p)
        return limpas


class Voz(_Base):
    voz: str = Field("pt-BR-AntonioNeural", pattern=r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")
    velocidade: int = Field(0, ge=-50, le=50)          # % em relação ao normal
    sensibilidade: int = Field(350, ge=100, le=3000)   # RMS mínimo para contar como voz


class Audio(_Base):
    """Dispositivos pelo NOME que o Windows mostra; vazio = padrão do Windows."""
    microfone: str = Field("", max_length=160)
    saida: str = Field("", max_length=160)


# Pastas que nunca podem ser workspace do agente (nem nada dentro delas).
PASTAS_PROIBIDAS = ("c:\\windows", "c:\\program files", "c:\\program files (x86)",
                    "c:\\programdata", "c:\\$recycle.bin", "c:\\system volume information")


class Agente(_Base):
    motor: Literal["auto", "claude", "ollama"] = "auto"
    esforco: Literal["low", "medium", "high"] = "low"
    computador: bool = True
    max_turnos: int = Field(25, ge=5, le=40)
    autonomo: bool = True                                   # tarefas de vários passos usam o orquestrador
    max_passos: int = Field(6, ge=2, le=12)                 # chamadas ao modelo na fase Act
    timeout_ferramenta: int = Field(60, ge=10, le=300)      # segundos por ferramenta
    pastas: List[str] = Field(default_factory=list, max_length=10)  # workspaces autorizados
    pesquisa: bool = True                                   # pesquisa web (custa por busca)
    max_buscas: int = Field(5, ge=1, le=10)                 # buscas por pesquisa (US$ 0,01 cada)
    pasta_pesquisas: str = Field("", max_length=260)        # vazio = Documentos\AEGIS\Pesquisas
    reuso: bool = True                                      # repete de graça o que o Claude já resolveu
    orcamento_mensal: float = Field(0, ge=0, le=1000)       # US$ por mês; 0 = sem limite

    @field_validator("pasta_pesquisas")
    @classmethod
    def _pasta_pesquisas(cls, v):
        v = (v or "").strip().rstrip("\\/")
        if not v:
            return ""
        return cls._pastas([v])[0]

    @field_validator("pastas")
    @classmethod
    def _pastas(cls, v):
        vistas, saida = set(), []
        for p in v:
            p = (p or "").strip().rstrip("\\/")
            if not p:
                continue
            if len(p) > 260:
                raise ValueError("caminho de pasta muito longo")
            if not re.match(r"^[A-Za-z]:[\\/]", p + "\\"):
                raise ValueError(f"use o caminho completo da pasta, com a letra do disco: {p}")
            if re.fullmatch(r"[A-Za-z]:", p):
                raise ValueError(f"não autorize um disco inteiro: {p}")
            baixo = p.lower().replace("/", "\\")
            for proibida in PASTAS_PROIBIDAS:
                if baixo == proibida or baixo.startswith(proibida + "\\"):
                    raise ValueError(f"pasta do sistema não pode ser workspace: {p}")
            if baixo not in vistas:
                vistas.add(baixo)
                saida.append(p)
        return saida


class Config(_Base):
    versao: int = VERSAO
    ativacao: Ativacao = Ativacao(palavras=["sócrates", "socrates", "so crates"])
    voz: Voz = Voz()
    audio: Audio = Audio()
    agente: Agente = Agente()
    programas: List[Programa] = Field(default_factory=list, max_length=50)
    rotinas: List[Rotina] = Field(default_factory=list, max_length=50)
    tarefas: List[Tarefa] = Field(default_factory=list, max_length=50)
    modos: List[Modo] = Field(default_factory=list, max_length=12)

    @model_validator(mode="before")
    @classmethod
    def _modos_de_exemplo(cls, dados):
        """Configuração sem a seção "modos" (nova ou de antes da v3.4) ganha os 4 exemplos.
        Uma lista vazia salva pelo usuário continua vazia."""
        if isinstance(dados, dict) and "modos" not in dados:
            ocupadas = []
            for r in dados.get("rotinas") or []:
                ativa = r.ativa if isinstance(r, Rotina) else (r.get("ativa", True) if isinstance(r, dict) else False)
                frases = r.frases if isinstance(r, Rotina) else (r.get("frases", []) if isinstance(r, dict) else [])
                if ativa:
                    ocupadas += list(frases)
            dados = {**dados, "modos": modos_padrao(ocupadas)}
        return dados

    @model_validator(mode="after")
    def _coerencia(self):
        import aegis_acoes  # catálogo fixo de programas
        for nome, lista in (("programa", self.programas), ("rotina", self.rotinas), ("tarefa", self.tarefas)):
            ids = [x.id for x in lista]
            repetidos = {i for i in ids if ids.count(i) > 1}
            if repetidos:
                raise ValueError(f"{nome} com id repetido: {', '.join(sorted(repetidos))}")
        fixos = set(aegis_acoes.PROGRAMAS)
        for p in self.programas:
            if p.id in fixos:
                raise ValueError(f"'{p.id}' já é um programa do AEGIS")
        conhecidos = fixos | {p.id for p in self.programas}
        frases = {}
        for r in self.rotinas:
            for a in r.acoes:
                if a.tipo in ("abrir_programa", "fechar_programa") and a.alvo not in conhecidos:
                    raise ValueError(f"rotina '{r.nome}': programa '{a.alvo}' não existe")
            for f in r.frases:
                if f in frases and r.ativa and frases[f] != r.nome:
                    raise ValueError(f"a frase '{f}' já é usada pela rotina '{frases[f]}'")
                if r.ativa:
                    frases[f] = r.nome
        ids = [m.id for m in self.modos]
        if len(ids) != len(set(ids)):
            raise ValueError("modo com id repetido")
        for m in self.modos:
            for alvo in m.abrir + m.fechar:
                if alvo not in conhecidos:
                    raise ValueError(f"modo '{m.nome}': programa '{alvo}' não existe")
            for f in m.frases:
                if f in frases and frases[f] != m.nome:
                    dono = frases[f]
                    raise ValueError(f"a frase '{f}' já é usada por '{dono}'")
                frases[f] = m.nome
        for f in FRASES_SAIR:
            if f in frases:
                raise ValueError(f"'{f}' é a frase para sair do modo")
        rotinas = {r.id for r in self.rotinas}
        for t in self.tarefas:
            if t.rotina and t.rotina not in rotinas:
                raise ValueError(f"tarefa '{t.nome}': rotina '{t.rotina}' não existe")
        return self


def padrao():
    """Configuração inicial. Desde a v3.4 os exemplos são os 4 modos de contexto (Trabalho,
    Estudo, Foco, Jogo), que substituem as antigas rotinas de exemplo "Modo jogo" e
    "Modo trabalho" (as mesmas frases, em dobro, dariam conflito)."""
    return Config()


# ------------------------------------------------------------------ leitura e gravação
_trava = threading.RLock()
_cache = {"cfg": None, "mtime": None}
_observadores = []
AVISOS = []  # mensagens para a interface (ex.: "arquivo corrompido, usando backup")


def ao_mudar(funcao):
    """Registra uma função(cfg) chamada sempre que a configuração for salva."""
    _observadores.append(funcao)


def _ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return Config.model_validate(json.load(f))


def _gravar_atomico(cfg):
    os.makedirs(PASTA, exist_ok=True)
    tmp = ARQUIVO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg.model_dump(), f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(ARQUIVO):
        try:
            os.replace(ARQUIVO, ARQUIVO + ".bak")
        except OSError:
            pass
    os.replace(tmp, ARQUIVO)


def obter():
    """Configuração atual (relida só se o arquivo mudou). Nunca lança exceção."""
    with _trava:
        try:
            mtime = os.path.getmtime(ARQUIVO)
        except OSError:
            mtime = None
        if _cache["cfg"] is not None and mtime == _cache["mtime"]:
            return _cache["cfg"]
        if mtime is None:
            cfg = padrao()
            try:
                _gravar_atomico(cfg)
                mtime = os.path.getmtime(ARQUIVO)
            except OSError as e:
                AVISOS.append(f"Não consegui criar {ARQUIVO}: {e}")
        else:
            try:
                cfg = _ler(ARQUIVO)
            except (OSError, ValueError, ValidationError) as e:
                AVISOS.append(f"Configuração inválida ({type(e).__name__}); usando a cópia de segurança.")
                try:
                    cfg = _ler(ARQUIVO + ".bak")
                except Exception:
                    AVISOS.append("Cópia de segurança indisponível; usando os padrões.")
                    cfg = padrao()
        _cache.update(cfg=cfg, mtime=mtime)
        return cfg


def salvar(dados):
    """Valida e grava a configuração inteira (dict ou Config). Lança ValidationError se inválida."""
    cfg = dados if isinstance(dados, Config) else Config.model_validate(dados)
    with _trava:
        _gravar_atomico(cfg)
        _cache.update(cfg=cfg, mtime=os.path.getmtime(ARQUIVO))
    for f in list(_observadores):
        try:
            f(cfg)
        except Exception as e:
            print(f"[CONFIG] observador falhou: {e}")
    return cfg


SECOES = ("ativacao", "voz", "audio", "agente", "programas", "rotinas", "tarefas", "modos")


def atualizar_secao(secao, valor):
    """Troca uma seção inteira, validando a configuração completa (coerência entre seções)."""
    if secao not in SECOES:
        raise KeyError(secao)
    dados = obter().model_dump()
    dados[secao] = valor
    return salvar(dados)


def erros_legiveis(erro):
    """Converte um ValidationError em [{campo, mensagem}] para mostrar na interface."""
    saida = []
    for e in erro.errors():
        campo = ".".join(str(p) for p in e.get("loc", ()))
        msg = e.get("msg", "valor inválido").replace("Value error, ", "")
        saida.append({"campo": campo, "mensagem": msg})
    return saida
