#!/bin/bash
# Desde la raíz o cualquier otro directorio. No instala ni modifica el motor.
set -eu
cd "$(dirname "$0")/.."
out=salida/metal
mkdir -p "$out"
for prueba in planos zona escena muestreo pasos texturas revelar geometria; do
    "${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror "metal/test_$prueba.cpp" -o "$out/test_$prueba"
done
"$out/test_geometria"
"$out/test_zona"
"$out/test_muestreo"
"$out/test_texturas"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
"$out/test_revelar" "$tmp/prueba.pfm"
"$out/test_planos" "$tmp/planos"
"$out/test_pasos"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror metal/temporal_test.cpp -o "$out/test_temporal"
"$out/test_temporal"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror -shared -fPIC metal/limpia_simulada.cpp -o "$out/limpia_simulada.so"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Werror metal/test_limpia.cpp -ldl -o "$out/test_limpia"
"$out/test_limpia" "$out/limpia_simulada.so"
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
for nombre in piel trazador trazador_luces revelado guia cache ruleta reparte fotones fotones_luces movimiento movimiento_luces estabiliza \
              trazador_fotos trazador_luces_fotos fotones_fotos fotones_luces_fotos movimiento_fotos movimiento_luces_fotos; do
    xcrun -sdk macosx metal -std=metal3.1 -fno-fast-math -c "$out/$nombre.metal" -o "$out/$nombre.air"
    xcrun -sdk macosx metallib "$out/$nombre.air" -o "$out/$nombre.metallib"
done
python3 metal/prueba.py "$out" --gpu
