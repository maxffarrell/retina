# Turno para la gráfica: ejecuta una orden cuando nadie más la está usando.
#   ./gpu.ps1 './salida/cortos.comprueba.exe'
# Úsalo siempre que lances un render o midas tiempos: dos a la vez falsean las medidas de los dos.
param([Parameter(Mandatory)][string]$Orden, [int]$EsperaMax = 1800)
. "$PSScriptRoot\entorno.ps1"
New-Item -ItemType Directory -Force "$RetinaTurno\salida" | Out-Null
# Si alguien está usando el PC para otra cosa, aquí no se lanza nada: `salida\pc_ocupado.txt` lleva desde qué hora. Usa Colab.
function Test-Ocupado { $f = "$RetinaTurno\salida\pc_ocupado.txt"; (Test-Path $f) -and (Get-Date) -ge [datetime](Get-Content $f -TotalCount 1) }
$t = [Diagnostics.Stopwatch]::StartNew(); $cerrojo = $null
# Por orden de llegada: cada uno deja su papeleta en salida\gpu.cola, que Windows borra sola si el programa muere
$cola = "$RetinaTurno\salida\gpu.cola"; New-Item -ItemType Directory -Force $cola | Out-Null
$yo = '{0:d15}_{1}' -f [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds(), $PID
$papeleta = [IO.File]::Create("$cola\$yo", 1, [IO.FileOptions]::DeleteOnClose)
while (-not $cerrojo) {
  if (Test-Ocupado) { throw 'Alguien está usando la gráfica (salida\pc_ocupado.txt): hazlo en Colab, herramientas\colab\LEEME.md' }
  $antes = [IO.Directory]::GetFiles($cola) | ForEach-Object { Split-Path -Leaf $_ } | Sort-Object | Select-Object -First 1
  if ($antes -and $antes -lt $yo) { Start-Sleep -Milliseconds 200; if ($t.Elapsed.TotalSeconds -gt $EsperaMax) { throw 'La gráfica sigue ocupada' }; continue }
  try { $cerrojo = [IO.File]::Open("$RetinaTurno\salida\gpu.turno", 'OpenOrCreate', 'ReadWrite', 'None') }
  catch { if ($t.Elapsed.TotalSeconds -gt $EsperaMax) { throw 'La gráfica sigue ocupada' }; Start-Sleep -Milliseconds 200 }
}
$papeleta.Close()
# El banco conserva cada ejecutable junto a su propia carpeta de shaders. Si
# se pide un turno desde esa copia, cambiar aquí de carpeta probaría otra rama.
try {
  $desde = $PSScriptRoot
  if ($PWD.Path -ne $PSScriptRoot) {
    $arbol = [System.Management.Automation.Language.Parser]::ParseInput($Orden, [ref]$null, [ref]$null)
    $primera = $arbol.Find({ param($nodo) $nodo -is [System.Management.Automation.Language.CommandAst] }, $false)
    $programa = if ($primera) { $primera.GetCommandName() }
    if ($programa -and (Test-Path -LiteralPath $programa -PathType Leaf)) {
      $desde = $PWD.Path
    } else {
      Write-Warning "El turno se pidió desde $($PWD.Path). Ejecutando en $PSScriptRoot, con sus shaders."
    }
  }
  Push-Location -LiteralPath $desde
  try { Invoke-Expression $Orden; $c = $LASTEXITCODE } finally { Pop-Location }
} finally { $cerrojo.Close() }
# Si detrás viene otra orden de la misma tanda, deja pasar antes a quien estuviera esperando
Start-Sleep -Milliseconds 700
exit $c
