# Mantem o frontend (Vite) rodando de forma persistente: reinicia
# sozinho se o processo cair. Pensado para rodar via Tarefa Agendada do
# Windows (ver install-autostart.ps1), nao interativamente.
#
# node/npm nao estao no PATH padrao desta maquina (instalados via
# winget no meio de uma sessao anterior) - por isso o PATH e ajustado
# na mao aqui, igual ja era feito em .claude/launch.json.

$raiz = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $raiz "frontend"
$logDir = Join-Path $raiz "logs"

New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir "frontend.log"

$env:PATH = "C:\Program Files\nodejs;" + $env:PATH
Set-Location $frontend

while ($true) {
    "$(Get-Date -Format o) iniciando frontend..." | Add-Content -Path $logFile
    & npm run dev *>> $logFile
    "$(Get-Date -Format o) frontend caiu (codigo de saida $LASTEXITCODE), reiniciando em 3s..." | Add-Content -Path $logFile
    Start-Sleep -Seconds 3
}
