# Registra o backend e o frontend do editor-carimbo para subirem
# sozinhos no login do Windows, via pasta de Inicializacao (Startup) do
# usuario atual - nao depende do Claude Code estar aberto.
#
# Usa a pasta Startup em vez do Agendador de Tarefas porque
# Register-ScheduledTask pode ser negado em ambientes com permissoes
# restritas (sandboxed); gravar na Startup so exige escrita de arquivo,
# sem API especial do Windows.
#
# Reexecutar este script sobrescreve os lancadores existentes (idempotente).

$raiz = Split-Path -Parent $PSScriptRoot
$scriptBackend = Join-Path $raiz "scripts\run-backend.ps1"
$scriptFrontend = Join-Path $raiz "scripts\run-frontend.ps1"
$pastaStartup = [Environment]::GetFolderPath("Startup")

function Criar-LancadorInvisivel {
    param(
        [string]$Nome,
        [string]$CaminhoScript
    )

    $caminhoVbs = Join-Path $pastaStartup "$Nome.vbs"
    $conteudo = "Set objShell = CreateObject(""WScript.Shell"")`r`n" +
        "objShell.Run ""powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File """"$CaminhoScript"""""", 0, False"
    Set-Content -Path $caminhoVbs -Value $conteudo -Encoding ASCII
    Write-Host "Lancador criado: $caminhoVbs"
}

Criar-LancadorInvisivel -Nome "EditorCarimbo-Backend" -CaminhoScript $scriptBackend
Criar-LancadorInvisivel -Nome "EditorCarimbo-Frontend" -CaminhoScript $scriptFrontend

Write-Host "Pronto. Backend e frontend vao subir sozinhos no proximo login."
Write-Host "Para desativar: apague os arquivos .vbs em $pastaStartup"
