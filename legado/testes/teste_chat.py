import time
import ollama

MODELO = "qwen3:8b"
SISTEMA = (
    "Você é o AEGIS, assistente pessoal do Vinícius. Responda em português, de forma curta e direta. "
    "Não use blocos de código na resposta a menos que seja estritamente necessário."
)

historico = [{"role": "system", "content": SISTEMA}]

print("=" * 55)
print(f"TESTE 1.2 — Conversa e Latência ({MODELO})")
print("=" * 55)
print("Digite 'sair' para encerrar.\n")

# "Aquece" o modelo na memória RAM/VRAM antes de começar a medir
print("Carregando o modelo na memória (aquecimento)...")
try:
    ollama.chat(model=MODELO, messages=[{"role": "user", "content": "ok"}], keep_alive="10m")
    print("Modelo pronto!\n")
except Exception as e:
    print(f"Erro ao carregar o modelo: {e}")
    exit(1)

while True:
    texto = input("Você: ").strip()
    if not texto:
        continue
    if texto.lower() in ("sair", "exit", "quit"):
        break

    historico.append({"role": "user", "content": texto})

    print("...", end="\r") # Feedback visual enquanto a IA pensa
    inicio = time.perf_counter()
    
    try:
        # Tenta usar think=False (específico do Qwen3 para respostas mais rápidas)
        try:
            resposta = ollama.chat(model=MODELO, messages=historico, keep_alive="10m", think=False).message.content
        except Exception:
            # Fallback caso a versão do Ollama não suporte o parâmetro think
            resposta = ollama.chat(model=MODELO, messages=historico, keep_alive="10m").message.content
            
        fim = time.perf_counter()
        tempo = fim - inicio
        
        print(f"  (Latência: {tempo:.2f}s)    ")
        print(f"AEGIS: {resposta}\n")
        
        historico.append({"role": "assistant", "content": resposta})
        
    except Exception as e:
        print(f"\n[ERRO] Falha na comunicação com o Ollama: {e}\n")
        historico.pop() # Remove a pergunta não respondida do histórico