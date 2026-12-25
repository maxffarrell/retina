"""Exporta los instantes de un fotograma y ejecuta el trazador de Metal."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("escena")
    parser.add_argument("salida", type=Path, help="Ruta sin extensión para PFM y PNG")
    parser.add_argument("--ancho", type=int, default=128)
    parser.add_argument("--muestras", type=int, default=4)
    parser.add_argument("--fotograma", type=int, default=3)
    parser.add_argument("--trozos", type=int, default=1)
    parser.add_argument("--fija", action="store_true", help="Una sola postura para todos los instantes")
    parser.add_argument("--repeticiones", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.trozos <= 4096 or args.repeticiones < 1:
        parser.error("Cantidad de instantes o repeticiones no válida")
    ruta = Path(__file__).resolve().parents[1] / "salida" / "metal"
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, METAL_TROZOS=str(args.trozos))
    env.pop("METAL_INSTANTE", None)
    with tempfile.TemporaryDirectory() as tmp:
        entrada = Path(tmp) / "toma.rtm"
        for i in range(1 if args.fija else args.trozos):
            if not args.fija and args.trozos > 1:
                env["METAL_INSTANTE"] = str(i)
            nombre = f"{entrada}.{i}" if i else entrada
            subprocess.run([ruta / "exporta", args.escena, nombre, str(args.ancho),
                            str(args.muestras), str(args.fotograma)], env=env, check=True)
        for _ in range(args.repeticiones):
            subprocess.run([ruta / "retina-metal", entrada, f"{args.salida}.pfm",
                            ruta, f"{args.salida}.png"], check=True)


if __name__ == "__main__":
    main()
