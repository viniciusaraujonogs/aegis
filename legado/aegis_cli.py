"""
aegis_cli.py — AEGIS em modo headless (Fase 1.1)
"""
import os
import json
import threading

import aegis_agente1_0 as motor
import aegis_acoes

MEMORY_FILE = "aegis_memory_cli.json"

_gemini_chat = None

def gemini_fallback(texto):
    global _gemini_chat
    if not os.environ.get("GEMINI_API_KEY"):
        raise RuntimeError("sem GEMINI_API_KEY")
    if _gemini_chat is None:
        from google import genai
        from google.genai import types
        _gemini_chat = genai.Client().chats.create(
            model="gemini-2.5-flash",
            config=types.GenerateContentConfig(system_instruction=(
                "Você é o AEGIS, assistente pessoal do Vinícius. Responda de forma muito curta. "
                "Para abrir programas, inclua no início da resposta uma tag: "
                "RUN:vscode, RUN:browser, RUN:valorant, RUN:lol, RUN:cyberpunk, RUN:whatsapp "
                "ou RUN:play_[musica] para tocar música."
            )),
        )
    return _gemini_chat.send_message(texto).text

def carregar_memoria():
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                dados = json.load(f)
            return [m for m in dados if m.get("role") in ("user", "assistant")]
        except Exception:
            return []
    return []

def salvar_memoria():
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(motor.HISTORICO[-100:], f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[ERRO] Falha ao salvar memória: {e}")

def log_console(texto):
    print(f"  · {texto}")

def main():
    motor.HISTORICO.extend(carregar_memoria())

    print("=" * 55)
    print(f"AEGIS CLI — {motor.MODELO_LOCAL}")
    print("=" * 55)
    print(motor.verificar_motor())
    print("Digite 'sair' para encerrar.\n")

    threading.Thread(target=motor.aquecer, daemon=True).start()

    if os.environ.get("GEMINI_API_KEY"):
        print("MOTOR: Gemini disponível como reserva.\n")

    while True:
        try:
            entrada = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrando...")
            break

        if not entrada:
            continue
        if entrada.lower() in ("sair", "exit", "quit"):
            break

        try:
            fala = motor.processar(
                entrada,
                log_console,
                executar_tag=aegis_acoes.executar_comando_local,
                fallback_gemini=gemini_fallback,
            )
        except Exception as e:
            fala = f"Erro no processamento: {e}"

        print(f"AEGIS: {fala}\n")
        salvar_memoria()

if __name__ == "__main__":
    main()
