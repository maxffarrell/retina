"""Una fuente triangular sobre un cielo constante. No necesita Blood ni archivos externos."""

import math
from pathlib import Path
import struct
import subprocess
import sys


def escena():
    datos = bytearray(768)

    def pon(pos, formato, *valores):
        struct.pack_into("<" + formato, datos, pos, *valores)

    # RTM1, Toma, una instancia, tamaños, Inst, Mat, tres vértices y tres índices.
    pon(0, "4sIIIQQIIQ", b"RTM1", 1 << 20, 1, 1, 400, 464, 0, 1, len(datos))
    pon(64 + 8, "QQ", 472, 520)
    pon(64 + 80, "11f", 1, 0, 0, 2, 0, 1, 0, .5, 0, 0, -1)
    pon(64 + 128, "7IfIIfI", 32, 24, 0, 4, 77, 0, 0, 10, 0, 2, 0, 1)
    pon(64 + 176, "4f", 0, 1, 0, .999)
    for pos in (208, 224, 240):
        pon(64 + pos, "3f", .125, .25, .5)
    pon(64 + 220, "f", 1)
    pon(64 + 300, "fIIff", .999, 1, 1, .18, .1)
    pon(400, "12fIIQ", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, -2, 0xff000000, 1 << 24, 0)
    pon(464, "II", 3, 1)
    pon(472, "QQQQIiQ", 640, 640, 736, 0, 0, -1, 0)
    pon(520 + 12, "4f", .6, 4, 2, 1)
    pon(520 + 64, "f", 1)
    pon(520 + 92, "f", 1)
    for i, (x, y) in enumerate([(-.8, -.7), (.8, -.7), (0, .7)]):
        pon(640 + i * 32, "8f", x, y, 0, 0, 0, 0, 1, 0)
    pon(736, "III", 0, 1, 2)
    return datos


def comprueba(pfm):
    cab = b"PF\n32 24\n-1.0\n"
    if not pfm.startswith(cab):
        raise ValueError("Cabecera PFM incorrecta")
    valores = struct.unpack_from("<2304f", pfm, len(cab))
    if not all(math.isfinite(x) for x in valores):
        raise ValueError("Píxel no finito")
    for x, y, esperado in [(16, 12, (4, 2, 1)), (0, 0, (.125, .25, .5)),
                           (11, 6, (4, 2, 1)), (11, 18, (.125, .25, .5))]:
        k = 3 * (y * 32 + x)
        pixel = valores[k:k+3]
        if max(abs(a-b) for a, b in zip(pixel, esperado)) > .001:
            raise ValueError(f"Píxel {x},{y}: {pixel}, se esperaba {esperado}")


if __name__ == "__main__":
    carpeta = Path(sys.argv[1]).resolve()
    archivo = carpeta / "triangulo.rtm"
    archivo.write_bytes(escena())
    subprocess.run([carpeta / "test_escena", archivo], check=True)
    if "--gpu" in sys.argv:
        imagen = carpeta / "triangulo.pfm"
        png = carpeta / "triangulo.png"
        orden = [carpeta / "retina-metal", archivo, imagen, carpeta, png]
        subprocess.run(orden, check=True)
        primera = imagen.read_bytes()
        comprueba(primera)
        if not png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Falta el PNG revelado")
        subprocess.run(orden, check=True)
        if imagen.read_bytes() != primera:
            raise ValueError("Cambió la imagen al repetir la misma semilla")
        print("ok   Metal")
