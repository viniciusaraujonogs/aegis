"""
aegis_tarefas.py — Agendador de tarefas do Painel

Regras:
  - Checa a cada 15 s (custo desprezível) se alguma tarefa vence no minuto atual.
  - Cada tarefa dispara no máximo uma vez por minuto agendado (sem disparo duplo).
  - Se o PC estava desligado/suspenso no horário, a tarefa NÃO roda atrasada
    (evita o AEGIS falar ou abrir coisas de surpresa horas depois).
  - "uma_vez" é desativada depois de disparar.
  - Quem executa é o núcleo (fila de pedidos), para não disputar microfone e fala.
"""
import threading
import time
from datetime import date, datetime, timedelta

import aegis_config

INTERVALO = 15.0
DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def _chave_minuto(agora):
    return agora.strftime("%Y-%m-%d %H:%M")


def vence_agora(tarefa, agora):
    """A tarefa está agendada exatamente para este minuto?"""
    if not tarefa.ativa:
        return False
    q = tarefa.quando
    if agora.strftime("%H:%M") != q.hora:
        return False
    if q.tipo == "diario":
        return True
    if q.tipo == "semanal":
        return agora.weekday() in q.dias
    return q.data == agora.date().isoformat()


def proximo_disparo(tarefa, agora=None):
    """Próximo horário em que a tarefa vai rodar (None se não vai mais rodar)."""
    if not tarefa.ativa:
        return None
    agora = (agora or datetime.now()).replace(second=0, microsecond=0)
    h, m = map(int, tarefa.quando.hora.split(":"))
    q = tarefa.quando
    if q.tipo == "uma_vez":
        quando = datetime.combine(date.fromisoformat(q.data), datetime.min.time()).replace(hour=h, minute=m)
        return quando if quando >= agora else None
    for d in range(8):
        dia = agora + timedelta(days=d)
        quando = dia.replace(hour=h, minute=m)
        if quando < agora:
            continue
        if q.tipo == "diario" or dia.weekday() in q.dias:
            return quando
    return None


def descrever(tarefa):
    q = tarefa.quando
    if q.tipo == "diario":
        return f"todo dia às {q.hora}"
    if q.tipo == "semanal":
        return ", ".join(DIAS[d] for d in q.dias) + f" às {q.hora}"
    d = date.fromisoformat(q.data)
    return f"em {d.strftime('%d/%m/%Y')} às {q.hora}"


class Agendador:
    """Thread leve que entrega tarefas vencidas para `disparar(tarefa)`."""

    def __init__(self, disparar, relogio=datetime.now, obter=aegis_config.obter):
        self.disparar = disparar
        self.relogio = relogio
        self.obter = obter
        self.ultimos = {}            # id da tarefa -> minuto em que já disparou
        self._parar = threading.Event()
        self._thread = None

    def verificar(self):
        """Uma checagem (separada para ser testável). Devolve as tarefas disparadas."""
        agora = self.relogio()
        chave = _chave_minuto(agora)
        disparadas = []
        cfg = self.obter()
        for t in cfg.tarefas:
            if vence_agora(t, agora) and self.ultimos.get(t.id) != chave:
                self.ultimos[t.id] = chave
                disparadas.append(t)
        for t in disparadas:
            try:
                self.disparar(t)
            except Exception as e:
                print(f"[TAREFAS] falha ao disparar {t.id}: {e}")
        # "uma vez": desativa depois de disparar
        unicas = {t.id for t in disparadas if t.quando.tipo == "uma_vez"}
        if unicas:
            dados = cfg.model_dump()
            for t in dados["tarefas"]:
                if t["id"] in unicas:
                    t["ativa"] = False
            try:
                aegis_config.salvar(dados)
            except Exception as e:
                print(f"[TAREFAS] não consegui desativar tarefa única: {e}")
        return disparadas

    def _laco(self):
        while not self._parar.wait(INTERVALO):
            try:
                self.verificar()
            except Exception as e:
                print(f"[TAREFAS] erro: {e}")

    def iniciar(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._laco, daemon=True, name="aegis-tarefas")
            self._thread.start()

    def parar(self):
        self._parar.set()
