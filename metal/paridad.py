"""Compara las imágenes de los dos ejecutables de Feria, incluso en equipos distintos."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

from prueba_mac import PLANOS

RAIZ = Path(__file__).resolve().parents[1]


def fuente():
    # La misma referencia también en un checkout de Windows con CRLF.
    h = hashlib.sha256()
    archivos = [RAIZ / "package.lock"]
    for carpeta, tipos in (("src", {".blood"}), ("shaders", {".glsl", ".comp"})):
        archivos.extend(sorted(p for p in (RAIZ / carpeta).rglob("*") if p.suffix in tipos))
    for p in archivos:
        h.update(p.relative_to(RAIZ).as_posix().encode() + b"\0")
        h.update(p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def orden(motor, carpeta, centro, a):
    inicio, fin = centro - 2, centro + 2
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("METAL_", "FERIA_")) and k not in ("SIN_GUIA", "SIN_RULETA")}
    if motor == "vulkan":
        exe = RAIZ / "salida" / ("cortos.feria.exe" if os.name == "nt" else "cortos.feria")
        env.update(FERIA_CAMINO="calculo", FERIA_SEMILLA=str(a["semilla"]))
        if not a["limpiar"]:
            env["FERIA_CRUDO"] = "1"
        return [exe, f"{inicio}-{fin}", a["ancho"], a["trozos"], a["muestras"],
                carpeta, a["radio"], a["cristal"]], env
    if "METAL_OIDN" in os.environ:
        env["METAL_OIDN"] = os.environ["METAL_OIDN"]
    env.update(METAL_SEMILLA=str(a["semilla"]), METAL_CACHE="16", METAL_GUIA="1",
               METAL_RULETA="1", METAL_CRISTAL=str(a["cristal"]), METAL_FOTOS="1",
               METAL_CURVAS=str(int(a["curvas"])), METAL_ENTRELAZAR="1")
    cmd = [sys.executable, RAIZ / "metal" / "imagen.py", "feria", carpeta,
           "--fotograma", inicio, "--hasta", fin, "--ancho", a["ancho"],
           "--trozos", a["trozos"], "--muestras", a["muestras"], "--estabiliza", a["radio"]]
    if a["limpiar"]:
        cmd.append("--limpiar")
    return cmd, env


def foto(carpeta, motor, n):
    return carpeta / f"{n + (10000 if motor == 'vulkan' else 0):05d}.png"


def corre(motor, carpeta, ajustes):
    carpeta.mkdir(parents=True, exist_ok=False)
    ficha = dict(motor=motor, maquina=platform.machine(), ajustes=ajustes,
                 fuente=fuente(), segundos={}, imagenes={})
    for nombre, centro in PLANOS.items():
        cmd, env = orden(motor, carpeta, centro, ajustes)
        inicio = time.monotonic()
        with (carpeta / (nombre + ".log")).open("wb") as log:
            subprocess.run(list(map(str, cmd)), cwd=RAIZ, env=env, check=True,
                           stdout=log, stderr=subprocess.STDOUT)
        ficha["segundos"][nombre] = time.monotonic() - inicio
        for n in range(centro-2, centro+3):
            datos = foto(carpeta, motor, n).read_bytes()
            if not datos.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError(f"Falta la imagen {n}")
            ficha["imagenes"][str(n)] = hashlib.sha256(datos).hexdigest()
        print(nombre, round(ficha["segundos"][nombre], 3), "s", flush=True)
    (carpeta / "feria.json").write_text(json.dumps(ficha, indent=2), encoding="utf8")


def compara(vulkan, metal):
    import numpy as np
    from PIL import Image
    fichas = [json.loads((p / "feria.json").read_text(encoding="utf8")) for p in (vulkan, metal)]
    if [f["motor"] for f in fichas] != ["vulkan", "metal"]:
        raise ValueError("Se espera primero Vulkan y después Metal")
    for clave in ("fuente", "ajustes"):
        if fichas[0][clave] != fichas[1][clave]:
            raise ValueError(f"No coinciden los datos de {clave}")

    def lee(i, n):
        f = fichas[i]
        ruta = foto((vulkan, metal)[i], f["motor"], n)
        if hashlib.sha256(ruta.read_bytes()).hexdigest() != f["imagenes"][str(n)]:
            raise ValueError(f"Imagen modificada: {ruta}")
        with Image.open(ruta) as im:
            if im.width != f["ajustes"]["ancho"] or im.format != "PNG":
                raise ValueError(f"Imagen inesperada: {ruta}")
            return np.asarray(im.convert("RGB"), dtype=np.float32)

    resultados = {}
    for nombre, centro in PLANOS.items():
        temblor = [[], []]
        anteriores = []
        errores = []
        for n in range(centro-2, centro+3):
            par = [lee(i, n) for i in range(2)]
            if par[0].shape != par[1].shape or (anteriores and anteriores[0][0].shape != par[0].shape):
                raise ValueError(f"Resoluciones distintas en {nombre}")
            e = np.abs(par[0] - par[1])
            errores.append(float(e.mean()))
            if n == centro:
                p999 = float(np.percentile(e, 99.9))
            if len(anteriores) == 2:
                for i in range(2):
                    d = anteriores[0][i] - 2 * anteriores[1][i] + par[i]
                    temblor[i].append(float(np.abs(d).mean()) / math.sqrt(6))
                anteriores.pop(0)
            anteriores.append(par)
        resultados[nombre] = dict(error_centro=errores[2], p999_centro=p999,
                                   error_medio=sum(errores)/5, error_peor=max(errores),
                                   temblor_vulkan=sum(temblor[0])/3, temblor_metal=sum(temblor[1])/3)
    return resultados


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="modo", required=True)
    for motor in ("metal", "vulkan"):
        q = sub.add_parser(motor)
        q.add_argument("carpeta", type=Path)
        q.add_argument("--ancho", type=int, default=512)
        q.add_argument("--trozos", type=int, default=4)
        q.add_argument("--muestras", type=int, default=4)
        q.add_argument("--cristal", type=int, default=8)
        q.add_argument("--semilla", type=int, default=0)
        q.add_argument("--limpiar", action="store_true")
        q.add_argument("--radio", type=int, choices=range(5), default=0)
        q.add_argument("--curvas", action="store_true", help="Vulkan usa hebras nativas en esta GPU")
    q = sub.add_parser("compara")
    q.add_argument("vulkan", type=Path)
    q.add_argument("metal", type=Path)
    a = p.parse_args()
    if a.modo == "compara":
        print(json.dumps(compara(a.vulkan, a.metal), indent=2))
        return
    if a.radio and not a.limpiar:
        p.error("--radio requiere --limpiar")
    if not (32 <= a.ancho <= 8192 and 1 <= a.trozos <= 4096 and 1 <= a.muestras <= 65536
            and 1 <= a.cristal <= 16 and 0 <= a.semilla <= 0xffffffff):
        p.error("Ajustes fuera de rango")
    corre(a.modo, a.carpeta.resolve(), {k: v for k, v in vars(a).items() if k not in ("modo", "carpeta")})


if __name__ == "__main__":
    main()
