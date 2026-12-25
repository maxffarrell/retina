#!/usr/bin/env python3
"""Compila el exportador sin tocar el paquete del motor ni sus programas."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("salida", type=Path, help="Ejecutable de salida")
    parser.add_argument("--sesion", action="store_true", help="Prepara también el ejecutable de sesión")
    parser.add_argument("--referencia", action="store_true", help="Compila la prueba cruzada de CNDL")
    args = parser.parse_args()
    if args.referencia and args.sesion:
        parser.error("--referencia y --sesion requieren ejecutables distintos")
    if args.sesion and args.salida.name != "exporta":
        parser.error("--sesion requiere que el ejecutable se llame exporta")
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    metal = Path(__file__).resolve().parent
    raiz = metal.parent
    with tempfile.TemporaryDirectory() as ruta:
        paquete = Path(ruta)
        shutil.copy(raiz / "package.lock", paquete)
        # Los servicios de memoria de linux.c usan llamadas POSIX también en macOS.
        texto = (raiz / "package.blood").read_text(encoding="utf8")
        marca = "        linux: Link"
        if texto.count(marca) != 1:
            raise ValueError("Ha cambiado la sección ffi de package.blood")
        mac = '        macos: Link { c_sources: ["src/motor/linux.c"] }'
        (paquete / "package.blood").write_text(texto.replace(marca, mac + "\n" + marca), encoding="utf8")
        src = paquete / "src"
        shutil.copytree(raiz / "src", src)
        shutil.copy(metal / "exporta.blood", src / "motor")
        shutil.copy(metal / "fotos.blood", src / "motor")
        shutil.copy(metal / "sesion.blood", src / "motor")
        shutil.copy(metal / "crudo.blood", src / "motor")
        # Las funciones de montaje de cada corto son privadas de su espacio.
        for corto in ["feria", "ruidos", "carga", "vela"]:
            with (src / "cortos" / (corto + ".blood")).open("a", encoding="utf8") as f:
                f.write("\n" + (metal / (corto + ".blood")).read_text(encoding="utf8"))
        shutil.copy(metal / "instantanea.blood", src)
        entrada = "instantanea.main"
        if args.referencia:
            prueba = src / "motor" / "comprueba_guardado.blood"
            base, marca, _ = prueba.read_text(encoding="utf8").rpartition("pub fn main()")
            if not marca:
                raise ValueError("Falta la entrada de comprueba_guardado")
            prueba.write_text(base + (metal / "referencia.blood").read_text(encoding="utf8"), encoding="utf8")
            entrada = "motor.comprueba_guardado.main"
        subprocess.run(["blood", "--all-errors", "build", entrada, "-o",
                        str(args.salida.resolve())], cwd=paquete, check=True)
    if args.sesion:
        lanzador = args.salida.with_name("sesion")
        shutil.copy(metal / "sesion.py", lanzador)
        lanzador.chmod(0o755)


if __name__ == "__main__":
    main()
