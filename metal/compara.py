"""Compara dos archivos PFM RGB lineales de Retina sin cambiar su exposición."""
from array import array
import math
from pathlib import Path
import sys


def lee(ruta):
    with Path(ruta).open("rb") as f:
        if f.readline().strip() != b"PF":
            raise ValueError("Se esperaba un PFM RGB")
        w, h = map(int, f.readline().split())
        if w <= 0 or h <= 0 or float(f.readline()) != -1:
            raise ValueError("Resolución o escala de PFM incorrecta")
        valores = array("f")
        valores.fromfile(f, w * h * 3)
        if sys.byteorder != "little":
            valores.byteswap()
        if f.read(1) or not all(map(math.isfinite, valores)):
            raise ValueError("PFM con datos sobrantes o no finitos")
        return (w, h), valores


def compara(a, b):
    tam, ref = lee(a)
    otro, prueba = lee(b)
    if tam != otro:
        raise ValueError(f"Resoluciones distintas: {tam}, {otro}")
    mse = math.fsum((x-y)**2 for x, y in zip(ref, prueba)) / len(ref)
    pico = max(abs(x-y) for x, y in zip(ref, prueba))
    print(f"{tam[0]}x{tam[1]} RMSE={math.sqrt(mse):.9g} máximo={pico:.9g}")


if __name__ == "__main__":
    compara(*sys.argv[1:])
