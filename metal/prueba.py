"""Una fuente triangular sobre un cielo constante. No necesita Blood ni archivos externos."""

import math
import os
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


def prueba_geometria(carpeta, gpu):
    # Primera postura, sólo luz, traslación rígida, deformación de un vértice.
    archivos = []
    datos = escena() + bytes(8)
    struct.pack_into("<Q", datos, 40, len(datos))
    struct.pack_into("<I", datos, 64 + 164, 4)
    for i in range(4):
        struct.pack_into("<I", datos, 64 + 328, i+1)
        if i == 1:
            struct.pack_into("<f", datos, 520 + 16, 2)
        if i == 2:
            struct.pack_into("<f", datos, 400 + 12, .4)
        if i == 3:
            struct.pack_into("<f", datos, 640 + 64, -.5)
        archivo = carpeta / ("postura.rtm" + (f".{i}" if i else ""))
        archivo.write_bytes(datos)
        archivos.append(archivo)
    subprocess.run([carpeta / "test_escena", *archivos], check=True)
    if not gpu:
        return
    imagen = carpeta / "postura.pfm"
    orden = [carpeta / "retina-metal", archivos[0], imagen, carpeta]
    subprocess.run(orden, check=True, env=dict(os.environ, METAL_REUTILIZAR="0"))
    referencia = imagen.read_bytes()
    r = subprocess.run(orden, check=True, env=dict(os.environ, METAL_REUTILIZAR="1"),
                       stderr=subprocess.PIPE)
    if b"BLAS 2 | TLAS 1" not in r.stderr or imagen.read_bytes() != referencia:
        raise ValueError(f"Reutilización de geometría incorrecta: {r.stderr!r}")


def prueba_losas(carpeta):
    # Dos trozos de diez losas: lote completo, cola parcial y última fila.
    archivo = carpeta / "losas.rtm"
    datos = escena()
    struct.pack_into("<II", datos, 64 + 128, 320, 256)
    struct.pack_into("<I", datos, 64 + 140, 30)
    archivo.write_bytes(datos)
    resultados = []
    for modo, esperado in (("0", 20), ("1", 4)):
        pfm = carpeta / f"losas-{modo}.pfm"
        png = carpeta / f"losas-{modo}.png"
        planos = carpeta / f"losas-planos-{modo}"
        r = subprocess.run([carpeta / "retina-metal", archivo, pfm, carpeta, png], check=True,
                           env=dict(os.environ, METAL_AGRUPAR_LOSAS=modo, METAL_ENVIOS="1",
                                    METAL_PLANOS=str(planos)),
                           stderr=subprocess.PIPE)
        if f"Envíos del trazador: {esperado}\n".encode() not in r.stderr:
            raise ValueError(f"Cantidad de envíos incorrecta: {r.stderr!r}")
        resultados.append((pfm.read_bytes(), png.read_bytes(), Path(str(planos)+".0").read_bytes()))
    if resultados[0] != resultados[1]:
        raise ValueError("Agrupar losas cambió el PFM, el PNG o los planos")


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
    prueba_geometria(carpeta, "--gpu" in sys.argv)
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
        # La región no empieza en (0,0). El PFM se escribe de abajo arriba.
        base = carpeta / "fondo"
        Path(str(base)+".0").write_bytes(bytes(32*24*36))
        parcial = carpeta / "parcial.pfm"
        env = dict(os.environ, METAL_BASE=str(base), METAL_ZONA="5,3,24,13,0")
        subprocess.run([orden[0], archivo, parcial, carpeta], env=env, check=True)
        real = parcial.read_bytes()
        esperado = bytearray(primera)
        for y in range(24):
            for x in range(32):
                if not (5 <= x < 24 and 3 <= y < 13):
                    i = len(esperado) - ((y+1)*32-x)*12
                    esperado[i:i+12] = bytes(12)
        if real != esperado:
            raise ValueError("El recorte trazado no coincide con la imagen entera")
        prueba_losas(carpeta)
        print("ok   Metal")
