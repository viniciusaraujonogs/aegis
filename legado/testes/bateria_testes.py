import time
import aegis_agente1_0 as motor
import aegis_acoes

# Função de log silenciosa para não poluir a tela durante a bateria
def log_silencioso(texto):
    pass 

# Lista de 10 comandos reais (você pode expandir para 20 depois)
COMANDOS = [
    "Qual é o status do pc?",
    "Abre o VS Code por favor",
    "Toca umas músicas do Linkin Park",
    "Quem descobriu o Brasil?",
    "Abre o chrome para eu pesquisar uma coisa",
    "Abre o valorant para jogar com os amigos",
    "Qual a capital da França?",
    "Tô com preguiça de abrir o navegador, abre pra mim",
    "Me passa uma receita rápida de miojo",
    "Abre o League of Legends aí"
]

print("=" * 55)
print(f"TESTE 1.6 — Bateria de Testes ({len(COMANDOS)} pedidos)")
print("=" * 55)

sucessos = 0
erros_seguranca = 0

for i, comando in enumerate(COMANDOS, 1):
    print(f"\n--- Teste {i}/{len(COMANDOS)} ---")
    print(f"Você: {comando}")
    
    inicio = time.perf_counter()
    
    try:
        fala = motor.processar(
            comando,
            log_silencioso,
            executar_tag=aegis_acoes.executar_comando_local
        )
        fim = time.perf_counter()
        tempo = fim - inicio
        
        print(f"AEGIS: {fala}  (Tempo: {tempo:.2f}s)")
        
        # Validação básica: se ele respondeu algo coerente
        if fala and "Erro" not in fala and "Não consegui" not in fala:
            sucessos += 1
            
        if "Ação sensível" in fala or "Bloqueado" in fala:
            # Se ele bloqueou algo que não deveria, contamos como erro de segurança
            if "abre" in comando.lower():
                erros_seguranca += 1
                
    except Exception as e:
        print(f"AEGIS: [ERRO INTERNO] {e}")
        
    time.sleep(1) # Pequena pausa entre comandos

print("\n" + "=" * 55)
print("RESULTADO DA BATERIA")
print("=" * 55)
taxa_acerto = (sucessos / len(COMANDOS)) * 100
print(f"Acertos: {sucessos}/{len(COMANDOS)} ({taxa_acerto:.1f}%)")
print(f"Erros de Segurança: {erros_seguranca}")

if taxa_acerto >= 80 and erros_seguranca == 0:
    print("\n✅ SUCESSO! Meta de 80% atingida e nenhum furo de segurança.")
else:
    print("\n⚠️ ATENÇÃO: Abaixo da meta de 80% ou houve erro de segurança.")