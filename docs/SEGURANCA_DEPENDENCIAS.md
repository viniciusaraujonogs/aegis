---
projeto: AEGIS
versao: "2.2 → 3.2"
atualizado: 2026-12-14
tags: [aegis, documentacao, v2-2]
---

# Verificação das dependências instaladas (11/12/2026)

Tudo o que foi baixado para a nova interface e para o Claude passou por estas verificações.

## Como cada pacote foi verificado

1. **Nome exato e procedência:** consultei a página oficial de cada pacote no PyPI (pypi.org/pypi/NOME/json) e confirmei o mantenedor, o repositório e a licença. Assim um pacote com nome parecido (typosquatting) não passa.
2. **Versões com pelo menos 7 dias de publicação:** pacotes comprometidos costumam ser descobertos e retirados nos primeiros dias. Por isso não instalei as versões publicadas na véspera.
3. **Simulação antes de instalar** (`pip install --dry-run --report`): revisei a lista completa de dependências. Todas vieram de `files.pythonhosted.org`, o servidor oficial do PyPI.
4. **Comparação do ambiente antes e depois** (`pip freeze`): entraram só os 13 pacotes esperados. O `pip check` não encontrou conflitos.
5. **Leitura do código** do único pacote que executou um script de instalação (`proxy_tools`, 178 linhas, só importa `sys`): nada suspeito.

| Pacote | Versão | Mantenedor / repositório | Licença |
|---|---|---|---|
| anthropic | 2.17.0 | Anthropic, github.com/anthropics/anthropic-sdk-python | Apache-2.0 |
| fastapi | 0.165.1 | Sebastián Ramírez, github.com/fastapi/fastapi | MIT |
| uvicorn | 0.55.0 | Kludex / Tom Christie, github.com/Kludex/uvicorn | BSD-3 |
| pywebview | 6.2.1 | Roman Sirokov, github.com/r0x0r/pywebview | BSD-3 |
| starlette | 1.10.0 | Kludex, dependência do FastAPI | BSD-3 |
| pythonnet / clr_loader | 3.2.1 / 0.3.1 | github.com/pythonnet (pywebview no Windows) | MIT |
| bottle, proxy_tools | 0.13.5 / 0.1.0 | Dependências do pywebview | MIT |
| jiter, docstring-parser, opentelemetry-api, annotated-doc | — | Dependências do anthropic e do fastapi | MIT/Apache |

## Three.js (orbe 3D)

- Origem: registro oficial do npm (`registry.npmjs.org/three`), versão **0.187.0** (publicada em 30/10/2026). Os mantenedores são `mrdoob` e `mugen87`, e o repositório é github.com/mrdoob/three.js.
- A integridade **SHA-512 do arquivo baixado bate com a publicada pelo npm**.
- Os arquivos ficam em `web/vendor/` (com a licença MIT). A interface **não carrega nada da internet**.

## Ícones Tabler (Painel v3.2, baixados em 12/12/2026)

- Origem: registro oficial do npm (`registry.npmjs.org/@tabler/icons`), repositório
  github.com/tabler/tabler-icons, licença **MIT**, mantenedores `codecalm` e `bartosz-do`.
- Versão escolhida: **3.55.0** (01/12/2026). A mais nova (3.57.0) tinha só 2 dias; seguimos a
  regra de só usar versões com pelo menos 7 dias de publicadas.
- A integridade **SHA-512 do pacote baixado bate com a publicada pelo npm**
  (`sha512-ngGMQcduaI9os/6Y…NKZkg==`). O pacote foi aberto numa pasta separada e vazia.
- Só **38 ícones** foram copiados (mais 5 na v3.3, do mesmo pacote verificado: fone, atividade, alto-falante, temperatura, banco de dados; e o cadeado `lock` na v3.4, baixado do repositório oficial na tag v3.55.0, com o SHA do arquivo conferido contra o da API do GitHub), para um único arquivo `web/vendor/tabler/icones.svg`, guardando
  **apenas as formas geométricas** (path, circle, rect, line…): nenhum script ou atributo extra
  passa. Há um teste que garante que o arquivo não tem `<script>`, `onload` nem links.
- Licença MIT em `web/vendor/tabler/LICENSE`. Nada é carregado da internet.

## Observação

O pip do ambiente virtual não reconhecia os certificados do Windows. A instalação usou `--cert` com os certificados raiz exportados do próprio Windows. A verificação SSL **não foi desligada**.

## CLI `ant` (login no Claude), instalada em 11/12/2026

- **Origem:** github.com/anthropics/anthropic-cli, repositório da organização oficial `anthropics`. A release foi publicada pelo robô de releases da Anthropic (`anthropic-sdks-releaser[bot]`).
- **Versão:** 2.16.0, publicada em 03/12/2026. Ela tem mais de 7 dias; as versões 2.17 a 2.19 são mais novas que isso.
- **Integridade:** o SHA-256 do `ant_2.16.0_windows_amd64.zip` (`bb99acb7…6da8`) **bate com o `checksums.txt` da release e com o digest informado pela API do GitHub**.
- **Limitação:** o `ant.exe` **não tem assinatura digital do Windows** (Authenticode) e a release não publica atestados de build. Isso é comum em ferramentas escritas em Go. A garantia vem da origem oficial e da conferência do checksum.
- **Instalado em:** `%LOCALAPPDATA%\Programs\ant\ant.exe`. Essa pasta foi adicionada ao **PATH do seu usuário** (não ao do sistema).
- **Para desinstalar:** apague a pasta acima e remova a entrada do PATH em Configurações → Sistema → Sobre → Configurações avançadas → Variáveis de ambiente.

## Modelo Whisper large-v3-turbo (baixado em 11/12/2026)

- Origem: `huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo` (o antigo endereço
  `mobiuslabsgmbh/...`, usado pelo faster-whisper, hoje redireciona para ele). Licença MIT,
  cerca de 3,3 milhões de downloads por mês, conversão CTranslate2 do modelo da OpenAI.
- Baixado fixando o commit `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf` (não "a versão mais nova").
- `model.bin` conferido: SHA-256 `e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da`,
  igual ao publicado pelo repositório. Só arquivos de pesos e JSON: nenhum código executável.
- O AEGIS só usa a pasta `modelos/whisper-large-v3-turbo` se existir o arquivo `VERIFICADO.txt`
  (gravado depois da conferência do hash).

## Pacotes que NÃO foram instalados

Para o agente de computador estavam previstos `mss` e `pyautogui`. Não foram necessários: a captura
de tela e o mouse/teclado usam a API do próprio Windows via `ctypes` (biblioteca padrão do Python).
Menos pacotes significa menos superfície para ataques na cadeia de suprimentos.

## Certificados (yt-dlp)

O erro `CERTIFICATE_VERIFY_FAILED` do yt-dlp vinha do pacote `certifi`, que não conhece os
certificados raiz instalados no Windows (por exemplo, o do antivírus que inspeciona HTTPS). A
correção usa a opção oficial do yt-dlp `compat_opts: no-certifi`, que passa a usar o repositório
de certificados do Windows. **A verificação de certificado continua ligada.**
