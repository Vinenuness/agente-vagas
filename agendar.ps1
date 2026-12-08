# Agenda o agente de vagas no Agendador de Tarefas do Windows.
#
#   powershell -ExecutionPolicy Bypass -File vagas/agendar.ps1
#   powershell -ExecutionPolicy Bypass -File vagas\agendar.ps1 -Hora 07:30 -SegundaHora 19:00
#   powershell -ExecutionPolicy Bypass -File vagas/agendar.ps1 -Remover
#
# Roda o agente uma vez em cada horario: busca, pontua, gera curriculos e
# atualiza o painel. Nao faz login nem candidatura em nenhum site.

param(
    [string]$Hora = "08:00",
    [string]$SegundaHora = "18:00",
    [int]$IntervaloHoras = 0,
    [switch]$Remover
)

$ErrorActionPreference = "Stop"
$Tarefa = "AgenteVagas"
$pasta = $PSScriptRoot

if ($Remover) {
    Unregister-ScheduledTask -TaskName $Tarefa -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Tarefa '$Tarefa' removida." -ForegroundColor Yellow
    exit 0
}

$script = Join-Path $pasta "agente_vagas.py"
if (-not (Test-Path $script)) { throw "Nao encontrei $script" }

# python.exe (console) com janela oculta: pythonw.exe nao entrega stdout, e sem
# stdout o redirecionamento para o log fica vazio.
$py = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source }
if (-not $py) { throw "Python nao encontrado no PATH." }

# Saida vai para resultados\agente.log (sem isso, falha em tarefa agendada fica invisivel)
$pastaResultados = Join-Path $pasta "resultados"
New-Item -ItemType Directory -Force -Path $pastaResultados | Out-Null
$log = Join-Path $pastaResultados "agente.log"

# Com o .exe instalado, ele mesmo grava resultados\agente.log (modo --cli).
# Sem o .exe, chama o .py pelo python e redireciona a saida.
$exe = Join-Path $pasta "AgenteVagas.exe"
if (Test-Path $exe) {
    $acao = New-ScheduledTaskAction -Execute $exe -Argument "--cli --min 65" -WorkingDirectory $pasta
} else {
    $comando = "& '$py' '$script' --min 65 2>&1 | Out-File -FilePath '$log' -Append -Encoding utf8"
    $acao = New-ScheduledTaskAction -Execute "powershell.exe" `
        -Argument "-NoProfile -WindowStyle Hidden -Command `"$comando`"" `
        -WorkingDirectory $pasta
}
if ($IntervaloHoras -gt 0) {
    # busca de X em X horas, comecando agora
    $gatilhos = @(
        (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
            -RepetitionInterval (New-TimeSpan -Hours $IntervaloHoras))
    )
} else {
    $gatilhos = @(
        (New-ScheduledTaskTrigger -Daily -At $Hora),
        (New-ScheduledTaskTrigger -Daily -At $SegundaHora)
    )
}
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)

Register-ScheduledTask -TaskName $Tarefa -Action $acao -Trigger $gatilhos -Settings $config `
    -Description "Busca vagas >= 65% de compatibilidade e gera curriculos adaptados" -Force | Out-Null

if ($IntervaloHoras -gt 0) {
    Write-Host "OK: tarefa '$Tarefa' agendada a cada $IntervaloHoras hora(s)." -ForegroundColor Green
} else {
    Write-Host "OK: tarefa '$Tarefa' agendada para $Hora e $SegundaHora, todos os dias." -ForegroundColor Green
}
Write-Host "Log de cada execucao: vagas\resultados\agente.log"
Write-Host "Para remover: powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Remover"
