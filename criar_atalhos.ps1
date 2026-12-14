# Cria os atalhos "AEGIS" na área de trabalho e no Menu Iniciar (sem janela de terminal).
# Uso, na pasta do projeto:  powershell -ExecutionPolicy Bypass -File .\criar_atalhos.ps1
# Para remover, basta apagar os dois atalhos.
$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = Join-Path $raiz ".venv\Scripts\pythonw.exe"
$lancador = Join-Path $raiz "AEGIS.pyw"
$icone = Join-Path $raiz "web\icone.ico"
if (-not (Test-Path $pythonw)) { Write-Error "Não achei $pythonw. Crie o .venv primeiro (veja o README)."; exit 1 }

$destinos = @(
    [Environment]::GetFolderPath("Desktop"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "")
)
$shell = New-Object -ComObject WScript.Shell
foreach ($pasta in $destinos) {
    $caminho = Join-Path $pasta "AEGIS.lnk"
    $atalho = $shell.CreateShortcut($caminho)
    $atalho.TargetPath = $pythonw
    $atalho.Arguments = "`"$lancador`""
    $atalho.WorkingDirectory = $raiz
    $atalho.IconLocation = "$icone,0"
    $atalho.Description = "AEGIS OS - assistente de voz"
    $atalho.Save()
    Write-Output "Atalho criado: $caminho"
}
