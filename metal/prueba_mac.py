"""Batería de imágenes Metal y tiempos del trazador por plano de Feria."""
import argparse
import csv
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time
import compara
import imagen

# Centros de benchmark/feria.py. No se importa para no exigir NumPy ni Pillow.
PLANOS = dict(ojos=20, cristal=59, pelo=95, piel=131, texturas=167, humo=203, todo=254)
TIEMPOS = re.compile(r"BLAS/TLAS inicial ([\d.]+) ms .*?exposición ([\d.]+) ms .*?GPU ([\d.]+) ms")


def ejecuta(nombre, salida, *opciones, **ajustes):
    env = {k: v for k, v in os.environ.items() if not k.startswith("METAL_") or k == "METAL_OIDN"}
    env.update({"METAL_"+k: str(v) for k, v in ajustes.items()})
    inicio = time.perf_counter()
    orden = [sys.executable, str(Path(__file__).with_name("imagen.py")), nombre, salida, *map(str, opciones)]
    r = subprocess.run(orden, env=env, text=True, stderr=subprocess.PIPE)
    duracion = time.perf_counter() - inicio
    sys.stderr.write(r.stderr)
    r.check_returncode()
    return TIEMPOS.findall(r.stderr), duracion


def comprueba(salida):
    tam, rgb = compara.lee(str(salida)+".pfm")
    if max(rgb) <= 0 or max(rgb) == min(rgb):
        raise ValueError(f"Imagen vacía o uniforme {salida}")
    with open(str(salida)+".png", "rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError(f"PNG incorrecto {salida}")
    return tam


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oidn", action="store_true", help="Añade limpieza y estabilización")
    parser.add_argument("--feria", action="store_true", help="Añade los siete planos de Feria")
    parser.add_argument("--referencias", type=Path, help="Carpeta con los PFM Vulkan de los mismos planos")
    args = parser.parse_args()
    destino = imagen.BIN / "pruebas"
    destino.mkdir(exist_ok=True)
    subprocess.run([sys.executable, str(Path(__file__).with_name("prueba_fotos.py")),
                    imagen.BIN, "--gpu"], check=True)
    for nombre, escena, ajustes in [
        ("curvas", "pelo", dict(CURVAS=1)),
        ("tubos", "pelo", dict(CURVAS=0)),
        ("causticas", "gotas", dict(CAUSTICAS=163840, REPARTO=4, CRISTAL=2)),
        ("aprendizaje", "ventana", dict(GUIA=1, RULETA=1, CACHE=16)),
        ("entrelazado", "rapido", dict(DETALLE=2, ENTRELAZAR=1)),
        ("huesos", "vela", dict(FILTRO=3)),
    ]:
        salida = destino / nombre
        mov = escena == "rapido"
        ejecuta(escena, salida, "--trozos", 2 if mov else 4, "--ancho", 512 if mov else 128, **ajustes)
        comprueba(salida)
    if args.oidn:
        salida = destino / "puntos"
        ejecuta("feria", salida, "--limpiar", "--ancho", 130, "--trozos", 2, EXACTO=1)
        comprueba(salida)
        for previos in (0, 1):
            salida = destino / f"estable-{previos}"
            ejecuta("rapido", salida, "--estabiliza", 1, "--previos", previos,
                    "--ancho", 512, "--trozos", 2, ENTRELAZAR=1, DETALLE=2)
            comprueba(salida)
        serie = destino / "secuencia"
        tiempos, _ = ejecuta("rapido", serie, "--fotograma", 0, "--hasta", 2,
                              "--estabiliza", 1, "--ancho", 128, "--trozos", 2)
        if len(tiempos) != 4:
            raise ValueError("Se volvieron a trazar los vecinos de la secuencia")
        for n in range(3):
            comprueba(serie / f"{n:05d}")
        sola = destino / "aislada"
        ejecuta("rapido", sola, "--fotograma", 2, "--estabiliza", 1, "--ancho", 128, "--trozos", 2)
        if (serie / "00002.pfm").read_bytes() != sola.with_suffix(".pfm").read_bytes():
            raise ValueError("La ventana reutilizada difiere del render aislado")
    if not args.feria and not args.referencias:
        return
    with (destino / "tiempos.csv").open("w", newline="") as f:
        tabla = csv.writer(f)
        tabla.writerow(["plano", "fotograma", "construccion_ms", "exposicion_ms", "gpu_ms", "total_4_s"])
        for nombre, n in PLANOS.items():
            salida = destino / nombre
            tiempos, total = ejecuta("feria", salida, "--fotograma", n, "--ancho", 512,
                                      "--muestras", 4, "--trozos", 4, "--repeticiones", 4,
                                      GUIA=1, RULETA=1, CACHE=16)
            if len(tiempos) != 4:
                raise ValueError("Faltan tiempos del trazador")
            medianas = [statistics.median(map(float, serie)) for serie in zip(*tiempos[1:])]
            tabla.writerow([nombre, n, *medianas, round(total, 3)])
            f.flush()
            comprueba(salida)
            if args.referencias:
                print(nombre, end=" ")
                compara.compara(args.referencias / (nombre+".pfm"), str(salida)+".pfm")


if __name__ == "__main__":
    main()
