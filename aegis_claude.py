"""
aegis_claude.py — Motor em nuvem (Claude) do AEGIS

Configuração por variáveis de ambiente (todas opcionais):
  AEGIS_MOTOR          auto (padrão) | claude | ollama
                       auto   -> usa o Claude se houver SDK + credencial; senão Ollama
                       claude -> sempre Claude (Ollama só como reserva em caso de erro)
                       ollama -> nunca chama a nuvem (modo 100% local)
  AEGIS_CLAUDE_MODEL   modelo (padrão claude-opus-5-5)
  AEGIS_CLAUDE_EFFORT  low (padrão) | medium | high  — "low" = respostas rápidas para voz

Credenciais (em ordem): AEGIS_ANTHROPIC_API_KEY (recomendado no Windows: só o AEGIS
usa), ANTHROPIC_API_KEY, ou um login feito com `ant auth login`.
A chave NUNCA fica no código.
"""
import os

# Variáveis de ambiente têm prioridade (uso avançado); sem elas vale o que está no Painel.
MOTOR = os.environ.get("AEGIS_MOTOR", "").strip().lower()
MODELO = os.environ.get("AEGIS_CLAUDE_MODEL", "claude-opus-5-5").strip()
ESFORCO = os.environ.get("AEGIS_CLAUDE_EFFORT", "").strip().lower()


def _agente_cfg():
    try:
        import aegis_config
        return aegis_config.obter().agente
    except Exception:
        return None


def _motor():
    if MOTOR:
        return MOTOR
    a = _agente_cfg()
    return a.motor if a else "auto"


def _esforco():
    if ESFORCO:
        return ESFORCO
    a = _agente_cfg()
    return a.esforco if a else "low"

# Modelos que aceitam o fallback automático no servidor em caso de recusa
_MODELOS_COM_FALLBACK = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1")
_BETA_FALLBACK = "server-side-fallback-2026-07-01"

_cliente = None


def sdk_instalado():
    try:
        import anthropic  # noqa: F401
        return True
    except ImportError:
        return False


def _chave_aegis():
    """Chave exclusiva do AEGIS. Usar um nome próprio (e não ANTHROPIC_API_KEY) evita que
    o Claude Code, ou outro programa, passe a usar e cobrar nessa chave sem querer."""
    return os.environ.get("AEGIS_ANTHROPIC_API_KEY", "").strip()


def _tem_credencial():
    if _chave_aegis() or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    # perfil salvo por `ant auth login`
    home = os.path.expanduser("~")
    # (a pasta pode existir sem login; o que conta é o arquivo de credencial)
    return any(os.path.isfile(os.path.join(p, "credentials", "default.json")) for p in (
        os.environ.get("ANTHROPIC_CONFIG_DIR", ""),
        os.path.join(home, ".config", "anthropic"),
        os.path.join(os.environ.get("APPDATA", home), "Anthropic"),
    ) if p)


# Erros que não se resolvem tentando de novo (sem créditos, credencial inválida):
# o Claude fica pausado até o AEGIS ser reiniciado, para não atrasar cada pedido.
_pausado = ""
_ERROS_PERMANENTES = (
    ("credit balance", "sem créditos na conta da API (compre em platform.claude.com, em Billing)"),
    ("authentication", "credencial recusada (rode `ant auth login` de novo)"),
    ("invalid x-api-key", "chave de API inválida"),
    ("permission", "a credencial não tem permissão para usar a API"),
)


def registrar_falha(erro):
    """Se o erro for permanente, pausa o Claude nesta execução. Devolve o motivo ou ''."""
    global _pausado
    texto = f"{type(erro).__name__} {erro}".lower()
    for trecho, motivo in _ERROS_PERMANENTES:
        if trecho in texto:
            _pausado = motivo
            return motivo
    return ""


def disponivel():
    """True se o AEGIS deve usar o Claude como cérebro principal."""
    if _motor() == "ollama" or not sdk_instalado() or _pausado:
        return False
    return _motor() == "claude" or _tem_credencial()


def cliente():
    global _cliente
    if _cliente is None:
        import anthropic
        # timeout curto: é um assistente de voz, ninguém espera 10 minutos
        extra = {"api_key": _chave_aegis()} if _chave_aegis() else {}
        _cliente = anthropic.Anthropic(timeout=60.0, max_retries=2, **extra)
    return _cliente


def criar_mensagem(timeout=None, **kwargs):
    """Chamada única à API com os padrões do AEGIS (esforço, cache e fallback).
    timeout (s) troca o limite só desta chamada (a pesquisa web demora mais que 60 s)."""
    params = dict(
        model=MODELO,
        max_tokens=8000,
        output_config={"effort": _esforco()},
        cache_control={"type": "ephemeral"},  # sistema + ferramentas ficam em cache
    )
    params.update(kwargs)
    c = cliente()
    if timeout:
        c = c.with_options(timeout=float(timeout))
    if MODELO in _MODELOS_COM_FALLBACK:
        r = c.beta.messages.create(betas=[_BETA_FALLBACK], fallbacks="default", **params)
    else:
        r = c.messages.create(**params)
    try:
        from agente import gastos
        gastos.registrar(r)   # custo estimado do dia (Painel > Agente > Custo e economia)
    except Exception:
        pass
    return r


def status():
    if _motor() == "ollama":
        return "MOTOR: modo local escolhido no Painel (Ollama)."
    if not sdk_instalado():
        return "MOTOR: SDK do Claude não instalado (pip install anthropic). Usando Ollama."
    if _pausado:
        return f"MOTOR: Claude pausado: {_pausado}. Usando Ollama."
    if not disponivel():
        return "MOTOR: Claude sem credencial (rode `ant auth login` ou defina AEGIS_ANTHROPIC_API_KEY). Usando Ollama."
    return f"MOTOR: Claude online ({MODELO}, esforço {_esforco()}); Ollama como reserva."
