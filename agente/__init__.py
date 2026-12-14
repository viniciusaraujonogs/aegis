"""Agente autônomo do AEGIS (v3.4): orquestrador Plan -> Act -> Verify -> Report e memória.

Módulos:
  memoria       memória local em SQLite (pendências, preferências, entregas)
  rastro        registro de cada passo, tokens e custo estimado
  plano         nível da tarefa e plano estruturado (JSON validado)
  verificar     checagem dos critérios de aceite
  relatorio     fala curta e cartão de entrega
  orquestrador  o ciclo completo
"""
