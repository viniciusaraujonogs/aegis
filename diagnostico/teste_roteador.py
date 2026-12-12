import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import aegis_agente as motor
import aegis_acoes

def log(texto):
    print(f"  · {texto}")

print("Testando roteador local com texto puro...")

comando = "Abrir o YouTube e pesquisar por Metallica"
print(f"\nVocê: {comando}")

resposta = motor.processar(
    comando, 
    log, 
    executar_tag=aegis_acoes.executar_comando_local
)

print(f"AEGIS: {resposta}")