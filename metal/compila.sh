#!/bin/bash
# Desde la raíz o cualquier otro directorio. No instala ni modifica el motor.
set -eu
cd "$(dirname "$0")/.."
out=salida/metal
mkdir -p "$out"
for prueba in escena muestreo pasos; do
    "${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror "metal/test_$prueba.cpp" -o "$out/test_$prueba"
done
"$out/test_muestreo"
"$out/test_pasos"
python3 metal/prueba.py "$out"
python3 metal/genera.py "$out"
if [ "${1:-}" = "--portable" ]; then exit 0; fi
if [ "$(uname -sm)" != "Darwin arm64" ]; then
    echo "El ejecutor necesita macOS en Apple Silicon" >&2
    exit 1
fi
xcrun -sdk macosx clang++ -arch arm64 -std=c++17 -O2 -fobjc-arc -mmacosx-version-min=14.0 \
    metal/retina.mm -framework Foundation -framework Metal -framework CoreGraphics -framework ImageIO \
    -o "$out/retina-metal"
for nombre in trazador trazador_luces revelado guia cache ruleta reparte fotones fotones_luces; do
    xcrun -sdk macosx metal -std=metal3.1 -fno-fast-math -c "$out/$nombre.metal" -o "$out/$nombre.air"
    xcrun -sdk macosx metallib "$out/$nombre.air" -o "$out/$nombre.metallib"
done
python3 metal/prueba.py "$out" --gpu
