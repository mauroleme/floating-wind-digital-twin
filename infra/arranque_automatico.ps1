# Arranque automatico depois de um reboot (Windows): uma tarefa agendada "ao iniciar o sistema", com a conta
# de quem a instala. Corre o arrancar.ps1 da pasta de trabalho (<raiz>\infra\arrancar.ps1, se existir: pode
# arrancar tambem o InfluxDB e o Grafana e depois chamar o do repositorio) ou, se nao existir, o
# infra\arrancar.ps1 deste repositorio (gerador e API). Logon S4U: corre sem ninguem ter a sessao iniciada e
# sem guardar a password; so mexe em ficheiros e portas desta maquina, que e o que o S4U permite.
# <raiz> e $env:PARQUE3D_RAIZ, ou a pasta acima do repositorio (como em arrancar.ps1).
#
# Instalar e remover precisam de uma PowerShell aberta como administrador (o gatilho "ao iniciar o
# sistema" exige admin), na pasta do repositorio:
#   powershell -ExecutionPolicy Bypass -File infra\arranque_automatico.ps1 -Instalar
#   powershell -ExecutionPolicy Bypass -File infra\arranque_automatico.ps1 -Remover
# Ver se esta instalada e como correu a ultima vez (sem admin):
#   powershell -ExecutionPolicy Bypass -File infra\arranque_automatico.ps1
#
# A tarefa chama este mesmo script com -Executar, que arranca tudo e deixa o registo em
# <raiz>\infra\logs\arranque_automatico.log. Os processos ficam a correr depois de a tarefa acabar.
param([switch]$Instalar, [switch]$Remover, [switch]$Executar, [string]$Conta = "$env:COMPUTERNAME\$env:USERNAME")
$ErrorActionPreference = 'Stop'

$nome    = 'parque3d-arranque'
$app     = Split-Path $PSScriptRoot -Parent
$raiz    = if ($env:PARQUE3D_RAIZ) { $env:PARQUE3D_RAIZ } else { Split-Path $app -Parent }
$tudo    = Join-Path $raiz 'infra\arrancar.ps1'
if (-not (Test-Path $tudo)) { $tudo = Join-Path $PSScriptRoot 'arrancar.ps1' }
$logs    = Join-Path $raiz 'infra\logs'
$este    = $MyInvocation.MyCommand.Path
$ps      = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

function Test-Admin {
    $p = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if ($Executar) {
    New-Item -ItemType Directory -Force -Path $logs | Out-Null
    Start-Transcript -Path (Join-Path $logs 'arranque_automatico.log') -Append | Out-Null
    try {
        "arranque automatico: $(Get-Date -Format s), conta $env:USERDOMAIN\$env:USERNAME"
        & $tudo
    } finally { Stop-Transcript | Out-Null }
    return
}

if ($Instalar -or $Remover) {
    if (-not (Test-Admin)) {
        'Isto precisa de uma PowerShell aberta como administrador (botao direito > Executar como administrador).'
        exit 1
    }
}

if ($Remover) {
    if (Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $nome -Confirm:$false
        "tarefa '$nome' removida (os servicos que estiverem a correr continuam; parar com infra\parar.ps1)"
    } else { "nao havia tarefa '$nome'" }
    return
}

if ($Instalar) {
    if (-not (Test-Path $tudo)) { "falta $tudo"; exit 1 }
    $acao = New-ScheduledTaskAction -Execute $ps -WorkingDirectory $raiz `
        -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$este`" -Executar"
    $gatilho = New-ScheduledTaskTrigger -AtStartup
    $gatilho.Delay = 'PT1M'                      # um minuto depois do arranque, com a rede ja de pe
    $quem = New-ScheduledTaskPrincipal -UserId $Conta -LogonType S4U -RunLevel Limited
    $def = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2)
    Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho -Principal $quem -Settings $def -Force `
        -Description 'Parque eolico flutuante (demonstracao): arranca o gerador e a API depois de um reboot.' | Out-Null
    "tarefa '$nome' instalada: ao iniciar o sistema (+1 min), conta $Conta, sem guardar password"
    "para experimentar sem reiniciar: Start-ScheduledTask -TaskName $nome   (registo em $logs\arranque_automatico.log)"
    return
}

# sem argumentos: o estado
$t = Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue
if (-not $t) { "tarefa '$nome': nao instalada (instalar com -Instalar, numa PowerShell de administrador)"; return }
$i = $t | Get-ScheduledTaskInfo
"tarefa '$nome': $($t.State); conta $($t.Principal.UserId) ($($t.Principal.LogonType))"
"ultima vez: $($i.LastRunTime) com resultado $($i.LastTaskResult) (0 = bem)"
