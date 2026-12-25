#!/bin/bash
# Solo escenas del proyecto. Ejecuta después de compila.sh.
set -eu
cd "$(dirname "$0")/.."
out=salida/metal
python3 metal/exporta.py "$out/exporta" --sesion
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for escena in cielo_sol cristal fino gotas hojas humo luces metal oscuro pelo piel rapido ventana feria vela; do
    "$out/exporta" "$escena" "$tmp/$escena.rtm" 128 4 3
    "$out/test_escena" "$tmp/$escena.rtm"
done
"$out/exporta" ventana "$tmp/otra.rtm" 128 4 3
cmp "$tmp/ventana.rtm" "$tmp/otra.rtm"
for k in 0 1 2 3; do
    METAL_TROZOS=4 METAL_INSTANTE=$k "$out/exporta" rapido "$tmp/paso$k.rtm" 64 1 3
done
"$out/test_escena" "$tmp"/paso*.rtm
METAL_TROZOS=8 METAL_CRISTAL=2 METAL_REPARTO=4 METAL_DETALLE=2 METAL_GUIA=1 METAL_RULETA=1 \
    METAL_CACHE=16 METAL_CAUSTICAS=163840 "$out/exporta" gotas "$tmp/causticas.rtm" 128 4 3
"$out/test_escena" "$tmp/causticas.rtm"
METAL_CURVAS=1 "$out/exporta" pelo "$tmp/curvas.rtm" 128 4 3
"$out/test_escena" "$tmp/curvas.rtm"
python3 metal/prueba_fotos.py "$out"
python3 metal/sesion_test.py "$out"
python3 metal/prueba_serie.py "$out"
