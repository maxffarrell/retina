# Prepara la consola para trabajar con Retina:  . .\entorno.ps1
# Blood y OIDN viven dentro de .tools. LLVM y el SDK de Vulkan, también ahí o instalados en el sistema.
$Retina = $PSScriptRoot
# Una rama de trabajo no lleva herramientas: usa las del Retina que la contiene
$RetinaRaiz = $Retina; while (-not (Test-Path "$RetinaRaiz\.tools\blood")) { $RetinaRaiz = Split-Path $RetinaRaiz; if (!$RetinaRaiz) { throw 'No encuentro .tools\blood. See "Run it" in README.md' } }
# La gráfica es una sola: el turno es el del Retina de más afuera, aunque esta rama lleve sus propias herramientas
$RetinaTurno = $RetinaRaiz; for ($fuera = Split-Path $RetinaRaiz; $fuera; $fuera = Split-Path $fuera) { if (Test-Path "$fuera\.tools\blood") { $RetinaTurno = $fuera } }
$T = Join-Path $RetinaRaiz '.tools'
$env:PATH = "$T\blood\bin;$T\llvm\bin;$T\vksdk\Bin;$T\oidn\bin;$env:PATH"
# Si no están en .tools, sin estas dos Blood y Vulkan los buscan donde los deja su instalador
if (Test-Path "$T\llvm\bin\clang.exe") { $env:BLOOD_CC = "$T\llvm\bin\clang.exe" }
if (Test-Path "$T\vksdk\Bin") { $env:VK_LAYER_PATH = "$T\vksdk\Bin" }
