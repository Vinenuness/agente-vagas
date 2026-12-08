# Cria (ou recria) o atalho "Agente de Vagas" na Area de Trabalho.
#   powershell -ExecutionPolicy Bypass -File vagas\criar-atalho.ps1

$ErrorActionPreference = "Stop"
$raiz = $PSScriptRoot
$alvo = Join-Path $raiz "Abrir Agente de Vagas.bat"

if (-not (Test-Path $alvo)) { throw "Nao encontrei $alvo" }

$desktop = [Environment]::GetFolderPath("Desktop")
$atalho = Join-Path $desktop "Agente de Vagas.lnk"

$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($atalho)
$s.TargetPath = $alvo
$s.WorkingDirectory = $raiz
$s.IconLocation = "$env:SystemRoot\System32\shell32.dll,43"
$s.Description = "Busca vagas compativeis e gera curriculo adaptado"
$s.Save()

Write-Host "Atalho criado: $atalho" -ForegroundColor Green
