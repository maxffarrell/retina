#!/usr/bin/env python3
"""Prueba el protocolo y la caché con Blood real y un sustituto de la GPU."""

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib


def simula(entrada, pfm, directorio, png):
    # Respuesta mínima del proceso nativo. Nunca se instala en salida/metal.
    datos = entrada.read_bytes()
    ancho, alto, _, muestras = struct.unpack_from("<4I", datos, 192)
    grado, = struct.unpack_from("<Q", datos, 56)
    detalle, = struct.unpack_from("<I", datos, grado + 44)
    assert ancho == 64 and alto == 26 and detalle == 1 and muestras == 4
    if int(os.environ["METAL_ESTABILIZA"]):
        for sufijo in ("", ".f2", ".f4"):
            for paso in ("", ".1", ".1.antes", ".1.despues"):
                assert Path(str(entrada) + sufijo + paso).is_file()
    if "METAL_REVELAR" in os.environ:
        shutil.copyfile(os.environ["METAL_REVELAR"], pfm)
    else:
        pfm.write_bytes(b"PF\n64 26\n-1.0\n" + bytes(ancho * alto * 12))

    def bloque(nombre, contenido):
        return (struct.pack(">I", len(contenido)) + nombre + contenido
                + struct.pack(">I", zlib.crc32(nombre + contenido)))

    color = bytes((datos[grado + 5], 20, 40, 255))
    pixeles = (b"\0" + color * ancho) * alto
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 6, 0, 0, 0))
                    + bloque(b"IDAT", zlib.compress(pixeles)) + bloque(b"IEND", b""))


def prueba(b):
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for nombre in ("sesion", "exporta"):
            shutil.copy(b / nombre, tmp)
        host = tmp / "retina-metal"
        shutil.copy(__file__, host)
        host.chmod(0o755)
        foto = str(tmp / "foto.png")
        plano = str(tmp / "toma.rtmcache")
        ordenes = [
            dict(orden="lista"),
            dict(orden="cambia", camara=dict(fov=25)),
            dict(orden="cambia", camara=dict(fov=40, error=1)),
            dict(orden="mira"),
            dict(orden="imagen", n=3, sale=foto, zona=[1, 2, 10, 15], amplia=3),
            dict(orden="guarda", n=3, sale=plano),
            dict(orden="cambia", revelado=dict(exposicion=2.1)),
            dict(orden="imagen", n=3),
            dict(orden="deshaz"),
            dict(orden="recupera", n=3, de=plano),
            dict(orden="cambia", camara=dict(fov=25)),
            dict(orden="recupera", n=3, de=plano),
            dict(orden="tira", n=2, cuantos=3),
            dict(orden="imagen", n=3, instantes=2, estabiliza=1),
            dict(orden="sal"),
        ]
        env = {k: v for k, v in os.environ.items() if not k.startswith("METAL_")}
        p = subprocess.run([tmp / "sesion", "abierta", "64", "ventana"],
                           input="".join(json.dumps(o) + "\n" for o in ordenes),
                           text=True, capture_output=True, env=env, check=True, timeout=120)
        r = [json.loads(s) for s in p.stdout.splitlines()]
        assert len(r) == len(ordenes) and r[0]["listo"]
        assert [i for i, v in enumerate(r) if not v["ok"]] == [3, 10], r
        assert r[4]["camara"]["fov"] == 25 and r[5]["enteros"] == 1
        assert struct.unpack_from(">II", Path(foto).read_bytes(), 16) == (27, 39)
        assert r[8]["rescatados"] == 1 and r[8]["cambia"]["maximo"] > 0
        assert r[9]["quitados"] == 2 and r[12]["rescatados"] == 1
        assert r[13]["temblor"] == 0 and r[14]["enteros"] == 1
        print("ok   sesión (GPU simulada)")


if __name__ == "__main__":
    if Path(__file__).name == "retina-metal":
        simula(*map(Path, sys.argv[1:]))
    else:
        prueba(Path(sys.argv[1] if len(sys.argv) == 2 else "salida/metal"))
