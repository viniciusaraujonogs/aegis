import time
import aegis_agente1_0 as motor

def log_console(texto):
    print(f"  · {texto}")

print("=" * 55)
print("TESTE 1.4 — Navegador Real e Perfil Persistente")
print("=" * 55)

# 1. Testando abertura de site permitido (Wikipedia)
print("\n[1] Tentando abrir um site permitido (Wikipedia)...")
resultado = motor.abrir_site("https://pt.wikipedia.org")
print(f"Resultado: {resultado}")

# 2. Testando leitura da página
print("\n[2] Lendo o conteúdo da página...")
texto_pagina = motor.ler_pagina()
print(f"Primeiros 200 caracteres da página:\n'{texto_pagina[:200]}...'\n")

# 3. Testando bloqueio de segurança (site não permitido)
print("[3] Tentando abrir um site NÃO permitido (ex: instagram.com)...")
resultado_bloqueio = motor.abrir_site("https://www.instagram.com")
print(f"Resultado: {resultado_bloqueio}")

print("\n[AGUARDANDO] O Chrome está aberto. Vá até a janela do navegador.")
print("Faça login manual no site que quiser (ex: Google, GitHub) para testar a persistência.")
print("Você tem 30 segundos...")
time.sleep(30)

print("\nFinalizando teste. O perfil foi salvo em ./aegis_chrome_profile")