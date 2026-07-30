# Mantem o backend (uvicorn) rodando de forma persistente: reinicia
# sozinho se o processo cair, sem depender de uma sessao do Claude Code
# aberta. Pensado para rodar via Tarefa Agendada do Windows (ver
# install-autostart.ps1), nao interativamente.

$raiz = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $raiz "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
$logDir = Join-Path $raiz "logs"

New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir "backend.log"

Set-Location $backend

while ($true) {
    "$(Get-Date -Format o) iniciando backend..." | Add-Content -Path $logFile
    & $python -m uvicorn app.main:app --port 8000 *>> $logFile
    "$(Get-Date -Format o) backend caiu (codigo de saida $LASTEXITCODE), reiniciando em 3s..." | Add-Content -Path $logFile
    Start-Sleep -Seconds 3
}
