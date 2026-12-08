# Instalador do Agente de Vagas (nao precisa de administrador).
#
#   Duplo clique em instalar.bat
#   ou: powershell -ExecutionPolicy Bypass -File instalar.ps1
#
# Opcoes:
#   -Destino "D:\Apps\AgenteVagas"   instala em outra pasta
#   -SemAtalho                       instala sem criar atalhos
#   -IniciarComWindows               coloca o app na inicializacao do usuario

param(
    [string]$Destino = (Join-Path $env:LOCALAPPDATA "AgenteVagas"),
    [switch]$SemAtalho,
    [switch]$IniciarComWindows
)

$ErrorActionPreference = "Stop"
$origem = $PSScriptRoot

if (-not (Test-Path $Destino)) { New-Item -ItemType Directory -Force -Path $Destino | Out-Null }

# --- app: prefere o .exe (nao exige Python instalado) ---
$exe = Join-Path $origem "AgenteVagas.exe"
if (Test-Path $exe) {
    Copy-Item $exe $Destino -Force
    foreach ($f in @("agendar.ps1", "README.md", "perfil.exemplo.json")) {
        $caminho = Join-Path $origem $f
        if (Test-Path $caminho) { Copy-Item $caminho $Destino -Force }
    }
    $alvo = Join-Path $Destino "AgenteVagas.exe"
    $modo = "executavel"
} else {
    # modo fonte: precisa de Python 3.8+ com tkinter no PC
    foreach ($f in @("agente_vagas.py", "app_vagas.py", "Abrir Agente de Vagas.bat",
                     "perfil.exemplo.json", "agendar.ps1", "README.md")) {
        $caminho = Join-Path $origem $f
        if (Test-Path $caminho) { Copy-Item $caminho $Destino -Force }
    }
    $alvo = Join-Path $Destino "Abrir Agente de Vagas.bat"
    $modo = "codigo-fonte (requer Python)"
}

if (Test-Path (Join-Path $origem "exemplos")) {
    Copy-Item (Join-Path $origem "exemplos") $Destino -Recurse -Force
}

# --- perfil: nunca sobrescreve o que ja existe no destino ---
$perfilDestino = Join-Path $Destino "perfil.json"
$perfilOrigem = Join-Path $origem "perfil.json"
if (-not (Test-Path $perfilDestino) -and (Test-Path $perfilOrigem)) {
    Copy-Item $perfilOrigem $perfilDestino -Force
    Write-Host "Perfil pessoal copiado do instalador." -ForegroundColor Green
} elseif (-not (Test-Path $perfilDestino)) {
    Copy-Item (Join-Path $origem "perfil.exemplo.json") $perfilDestino -Force
    Write-Host "Perfil de exemplo criado - edite antes de buscar vagas." -ForegroundColor Yellow
}

# --- atalhos ---
if (-not $SemAtalho) {
    $ws = New-Object -ComObject WScript.Shell
    $locais = @(
        [Environment]::GetFolderPath("Desktop"),
        (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs")
    )
    foreach ($pasta in $locais) {
        if (-not (Test-Path $pasta)) { continue }
        $lnk = Join-Path $pasta "Agente de Vagas.lnk"
        $s = $ws.CreateShortcut($lnk)
        $s.TargetPath = $alvo
        $s.WorkingDirectory = $Destino
        $s.IconLocation = "$env:SystemRoot\System32\shell32.dll,43"
        $s.Description = "Busca vagas compativeis e gera curriculo adaptado"
        $s.Save()
    }
    Write-Host "Atalhos criados (Area de Trabalho e Menu Iniciar)."
}

# --- iniciar com o Windows ---
if ($IniciarComWindows) {
    $reg = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    Set-ItemProperty -Path $reg -Name "AgenteVagasApp" -Value "`"$alvo`""
    Write-Host "App adicionado a inicializacao do Windows."
}

Write-Host ""
Write-Host "Instalado em: $Destino  ($modo)" -ForegroundColor Green
Write-Host "Dados (perfil, resultados, curriculos) ficam nessa mesma pasta."
Write-Host "Busca automatica: abra o app e clique em 'Busca a cada 4h'."
