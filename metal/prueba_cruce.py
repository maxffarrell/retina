"""Comprueba CNDL con el Render real y la misma escena de prueba para Metal."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import compara
from imagen import BIN


def comprueba(carpeta):
    ruta = carpeta / "vulkan.pfm"
    tam, rgb = compara.lee(ruta)
    if tam != (259, 109) or max(rgb) == min(rgb):
        raise ValueError("Referencia Vulkan incorrecta")
    with tempfile.TemporaryDirectory() as tmp:
        salida = Path(tmp) / "extraido.pfm"
        for nombre in ("directo", "comprimido"):
            entrada = carpeta / (nombre + ".crudo")
            subprocess.run([BIN / "exporta", "--extrae", entrada, salida, "259", "109", "5"], check=True)
            if salida.read_bytes() != ruta.read_bytes():
                raise ValueError(f"El plano de luz de {nombre} difiere de Render.pfm")
            salida.unlink()
            print("ok  ", nombre, entrada.stat().st_size, "bytes")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("modo", choices=["vulkan", "metal", "verifica"])
    p.add_argument("carpeta", type=Path)
    a = p.parse_args()
    carpeta = a.carpeta.resolve()
    if a.modo == "verifica":
        comprueba(carpeta)
        return
    raiz = Path(__file__).resolve().parents[1]
    entorno = {k: v for k, v in os.environ.items() if not k.startswith("METAL_")}
    exe = BIN / "referencia"
    subprocess.run([sys.executable, raiz / "metal/exporta.py", exe, "--referencia"], check=True)
    if a.modo == "vulkan":
        carpeta.mkdir(parents=True, exist_ok=False)
        subprocess.run([exe, "vulkan", carpeta], cwd=raiz, env=entorno, check=True)
        comprueba(carpeta)
        return
    comprueba(carpeta)
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "postura.rtm"
        subprocess.run([exe, "metal", tmp], cwd=raiz, env=entorno, check=True)
        subprocess.run([BIN / "test_escena", ruta, str(ruta)+".1", str(ruta)+".2"], check=True)
        for k in (0, 1):
            salida = carpeta / f"metal-{k}.pfm"
            subprocess.run([BIN / "retina-metal", ruta, salida, BIN, salida.with_suffix(".png")],
                           env=dict(entorno, METAL_REUTILIZAR=str(k)), check=True)
        if (carpeta / "metal-0.pfm").read_bytes() != (carpeta / "metal-1.pfm").read_bytes():
            raise ValueError("La reutilización alteró el render")
        compara.compara(carpeta / "vulkan.pfm", carpeta / "metal-1.pfm")


if __name__ == "__main__":
    main()
