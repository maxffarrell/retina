# Pasa en la gráfica todas las comprobaciones ya compiladas, o las que se digan, y resume. Cada una espera su turno.
#   ./pruebas.ps1            todas
#   ./pruebas.ps1 pelo alfa  solo esas
# Hay que compilarlas antes con c.ps1. El detalle de cada una queda en salida/registros.
param([Parameter(ValueFromRemainingArguments)][string[]]$cuales)
$todas = [ordered]@{
  comprueba = './salida/cortos.comprueba.exe'
  texturas = './salida/motor.comprueba_texturas.exe'
  vulkan = './salida/motor.comprueba_texturas.exe vulkan'
  directo = './salida/motor.comprueba_texturas.exe directo'
  alfa = './salida/motor.comprueba_alfa.exe'
  luces = './salida/motor.comprueba_luces.exe'
  estable = './salida/motor.comprueba_estable.exe'
  corte = './salida/motor.comprueba_corte.exe'
  reflejos = './salida/motor.comprueba_reflejos.exe validar'
  pelo = './salida/motor.comprueba_pelo.exe'
  reparto = './salida/motor.comprueba_reparto.exe'
  muestreo = './salida/motor.comprueba_muestreo.exe'
  puntos = './salida/motor.comprueba_puntos.exe'
  guia = './salida/motor.comprueba_guia.exe'
  cache = './salida/motor.comprueba_cache.exe'
  guarda = './salida/motor.comprueba_guardado.exe escribe salida/registros/guardado'
  recupera = './salida/motor.comprueba_guardado.exe lee salida/registros/guardado'   # en otro proceso, después de guarda
  validar = './salida/cortos.prueba.exe validar'
  cierre = './salida/motor.comprueba_cierre.exe'
  vela = './salida/cortos.vela.exe 270 272 1 640 4 2 salida/registros/vela 3 8 validar'
}
if (!$cuales) { $cuales = $todas.Keys }
$sale = "$PSScriptRoot\salida\registros"; New-Item -ItemType Directory -Force $sale | Out-Null; $mal = 0
foreach ($c in $cuales) {
  if (!$todas[$c]) { "no hay ninguna prueba llamada $c. Hay: $($todas.Keys -join ', ')"; $mal++; continue }
  $r = & pwsh -NoProfile -File "$PSScriptRoot\gpu.ps1" $todas[$c] 2>&1; $f = $LASTEXITCODE; $r | Set-Content "$sale\$c.log"
  $avisa = @($r -match 'VUID-|Validation Error')
  if ($f -or $avisa) { $mal++; "MAL $c (fin $f, $($avisa.Count) avisos de Vulkan)"; $avisa | Select-Object -First 2; $r | Select-Object -Last 6 } else { "bien $c" }
}
exit $mal
