# Arranca o gerador e a API (com as paginas) como processos do utilizador, escondidos (Windows).
# O InfluxDB (e o Grafana, se houver) tem de estar a correr antes.
#
#   powershell -ExecutionPolicy Bypass -File infra\arrancar.ps1 [-Servico todos|gerador|api] [-PreencherHoras 6]
#
# Pasta de trabalho: $env:PARQUE3D_RAIZ, ou a pasta acima do repositorio. La ficam o estado do gerador
# (estado\), as credenciais (segredos\credenciais.env) e os registos (infra\logs\); o valor passa aos processos.
# Python: $env:PARQUE3D_PYTHON, ou o .venv da pasta de trabalho, ou o .venv do repositorio, ou o python do PATH.
# A API escuta em 0.0.0.0:8200 (a rede toda; $env:PARQUE3D_ANFITRIAO e $env:PARQUE3D_PORTA mudam-no).
param([ValidateSet('todos', 'gerador', 'api')][string]$Servico = 'todos', [double]$PreencherHoras = 6)
$ErrorActionPreference = 'Stop'

$app  = Split-Path $PSScriptRoot -Parent
$raiz = if ($env:PARQUE3D_RAIZ) { $env:PARQUE3D_RAIZ } else { Split-Path $app -Parent }
$env:PARQUE3D_RAIZ = $raiz
$py = $env:PARQUE3D_PYTHON
foreach ($c in @((Join-Path $raiz '.venv\Scripts\python.exe'), (Join-Path $app '.venv\Scripts\python.exe'))) {
    if (-not $py -and (Test-Path $c)) { $py = $c }
}
if (-not $py) { $py = (Get-Command python -ErrorAction Stop).Source }
$logs = Join-Path $raiz 'infra\logs'
$porta = if ($env:PARQUE3D_PORTA) { $env:PARQUE3D_PORTA } else { 8200 }
$anfitriao = if ($env:PARQUE3D_ANFITRIAO) { $env:PARQUE3D_ANFITRIAO } else { '0.0.0.0' }
New-Item -ItemType Directory -Force -Path $logs | Out-Null

# o python.exe de um .venv pode lancar outro com a mesma linha de comandos: procura-se pelos argumentos
function Get-Servico($padrao) {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match $padrao }
}

if ($Servico -in 'todos', 'gerador') {
    $ativos = Get-Servico '-m gerador( |$)'
    if ($ativos) { "gerador: ja estava a correr (pid $(($ativos | ForEach-Object ProcessId) -join ', '))" }
    else {
        $a = @('-m', 'gerador', '--preencher-horas', $PreencherHoras.ToString([Globalization.CultureInfo]::InvariantCulture))
        $p = Start-Process -FilePath $py -ArgumentList $a -WorkingDirectory $app -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput "$logs\gerador.out.log" -RedirectStandardError "$logs\gerador.err.log"
        "gerador: arrancado (pid $($p.Id)), preenche ate $PreencherHoras h; log em $logs\gerador.out.log"
    }
}

if ($Servico -in 'todos', 'api') {
    # so a API de servico (nesta porta); as dos testes usam outras portas e nao contam
    $ativos = Get-Servico "-m api --porta $porta( |$)"
    if ($ativos) { "api: ja estava a correr (pid $(($ativos | ForEach-Object ProcessId) -join ', '))" }
    else {
        $a = @('-m', 'api', '--porta', "$porta", '--anfitriao', $anfitriao)
        $p = Start-Process -FilePath $py -ArgumentList $a -WorkingDirectory $app -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput "$logs\api.out.log" -RedirectStandardError "$logs\api.err.log"
        "api: arrancada (pid $($p.Id)) em http://${anfitriao}:$porta/; log em $logs\api.err.log"
    }
}
