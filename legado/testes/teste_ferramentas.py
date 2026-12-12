import ollama
import json

MODELO = "qwen3:8b"

# 1. Definindo as ferramentas (Falsas por enquanto)
def fake_abrir_programa(nome_programa: str):
    return f"[SIMULAÇÃO] O programa '{nome_programa}' foi aberto com sucesso."

def fake_obter_clima(cidade: str):
    return f"[SIMULAÇÃO] O clima em {cidade} está ensolarado e 28 graus."

# 2. O Schema que ensina o modelo como usar as ferramentas
FERRAMENTAS = [
    {
        "type": "function",
        "function": {
            "name": "fake_abrir_programa",
            "description": "Abre um programa ou aplicativo no computador do usuário.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nome_programa": {"type": "string", "description": "O nome do programa (ex: chrome, vscode, valorant)"}
                },
                "required": ["nome_programa"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "fake_obter_clima",
            "description": "Consulta a previsão do tempo para uma cidade específica.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cidade": {"type": "string", "description": "O nome da cidade (ex: São Paulo, Caucaia)"}
                },
                "required": ["cidade"]
            }
        }
    }
]

FUNCOES_REAIS = {
    "fake_abrir_programa": fake_abrir_programa,
    "fake_obter_clima": fake_obter_clima
}

SISTEMA = (
    "Você é o AEGIS. Responda de forma curta. "
    "Sempre que o usuário pedir para abrir algo ou ver o clima, "
    "use as ferramentas disponíveis em vez de inventar a resposta."
)

# 3. Lista de 10 pedidos para testar (a nossa bateria de testes)
TESTES = [
    "Abre o chrome para mim",
    "Qual a previsão do tempo para Caucaia hoje?",
    "Queria jogar, abre o valorant",
    "Como está o clima em São Paulo?",
    "Abre o VS Code que preciso codar",
    "Me diz o clima no Rio de Janeiro",
    "Tô precisando dar uma olhada no código, abre o vscode aí",
    "Vai chover em Caucaia?",
    "Quem é você?", # Teste sem ferramenta (a IA deve responder normal)
    "Abre o WhatsApp"
]

def testar_pedido(pedido):
    print(f"\nUsuário: {pedido}")
    msgs = [{"role": "system", "content": SISTEMA}, {"role": "user", "content": pedido}]
    
    try:
        # think=False para agilizar a decisão de usar a ferramenta
        resposta = ollama.chat(model=MODELO, messages=msgs, tools=FERRAMENTAS, think=False)
        msg = resposta.message
        
        if msg.tool_calls:
            for call in msg.tool_calls:
                nome = call.function.name
                args = call.function.arguments
                print(f"  🔧 O modelo escolheu a ferramenta: {nome}")
                print(f"  📦 Com os argumentos: {args}")
                
                # Executando a função real (simulada)
                func = FUNCOES_REAIS.get(nome)
                if func:
                    resultado = func(**args)
                    print(f"  ✅ Resultado: {resultado}")
                else:
                    print("  ❌ Erro: Ferramenta desconhecida.")
        else:
            print(f"  💬 O modelo não usou ferramenta. Respondeu: {msg.content}")

    except Exception as e:
        print(f"  ❌ Erro na chamada: {e}")

# Roda a bateria
print("=" * 55)
print(f"TESTE 1.3 — Bateria de Ferramentas ({len(TESTES)} pedidos)")
print("=" * 55)

for i, t in enumerate(TESTES, 1):
    print(f"\n--- Teste {i}/{len(TESTES)} ---")
    testar_pedido(t)