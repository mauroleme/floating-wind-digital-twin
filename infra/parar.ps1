# Para a API e o gerador. A API para logo (nao guarda estado). O gerador recebe um pedido de paragem
# limpa (ficheiro-sinal, o ultimo lote chega a base) e so e forcado ao fim de 20 s.
# So toca nos python.exe cuja linha de comandos e "-m api --porta <porta>" ou "-m gerador".
#
#   powershell -ExecutionPolicy Bypass -File infra\parar.ps1 [-Servico todos|gerador|api]
param([ValidateSet('todos', 'gerador', 'api')][string]$Servico = 'todos')
$app  = Split-Path $PSScriptRoot -Parent
$raiz = if ($env:PARQUE3D_RAIZ) { $env:PARQUE3D_RAIZ } else { Split-Path $app -Parent }   # como em arrancar.ps1
$sinal = Join-Path $raiz 'estado\gerador.parar'
$porta = if ($env:PARQUE3D_PORTA) { $env:PARQUE3D_PORTA } else { 8200 }

function Get-Servico($padrao) {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match $padrao }
}

if ($Servico -in 'todos', 'api') {
    $api = Get-Servico "-m api --porta $porta( |$)"
    if (-not $api) { 'api: nao estava a correr' }
    else {
        $api | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }
        "api: parada (pid $(($api | ForEach-Object ProcessId) -join ', '))"
    }
}

if ($Servico -in 'todos', 'gerador') {
    if (-not (Get-Servico '-m gerador( |$)')) { 'gerador: nao estava a correr'; return }
    New-Item -ItemType Directory -Force -Path (Split-Path $sinal) | Out-Null
    New-Item -ItemType File -Force -Path $sinal | Out-Null
    for ($i = 0; $i -lt 40 -and (Get-Servico '-m gerador( |$)'); $i++) { Start-Sleep -Milliseconds 500 }
    $resto = Get-Servico '-m gerador( |$)'
    if ($resto) {
        $resto | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -Confirm:$false -ErrorAction SilentlyContinue }
        "gerador: nao parou a bem em 20 s, parado a forca (pid $(($resto | ForEach-Object ProcessId) -join ', '))"
    } else { 'gerador: parado (paragem limpa)' }
    Remove-Item $sinal -ErrorAction SilentlyContinue
}
