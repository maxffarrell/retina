"""Triángulo GLB con capas sRGB, normales y metal/rugosidad de tamaño impar."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib


def png(texeles):
    def bloque(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))

    cabecera = struct.pack(">IIBBBBB", 5, 1, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", cabecera)
            + bloque(b"IDAT", zlib.compress(b"\0" + texeles)) + bloque(b"IEND", b""))


def glb():
    vistas = []
    binario = bytearray()

    def agrega(datos):
        vistas.append(dict(buffer=0, byteOffset=len(binario), byteLength=len(datos)))
        binario.extend(datos)
        binario.extend(bytes(-len(binario) % 4))

    agrega(struct.pack("<9f", -1, -1, 0, 1, -1, 0, 0, 1, 0))
    agrega(struct.pack("<6f", 0, 0, 1, 0, .5, 1))
    for rgba in ((192, 64, 32, 255), (32, 64, 192, 255), (128, 128, 255, 255), (0, 96, 48, 255)):
        agrega(png(bytes(rgba) * 5))
    material = dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),
                                             metallicRoughnessTexture=dict(index=3)),
                    emissiveTexture=dict(index=1), emissiveFactor=[1, 1, 1], normalTexture=dict(index=2))
    escena = dict(asset=dict(version="2.0"), scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)],
                  meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, TEXCOORD_0=1), material=0)])],
                  materials=[material], buffers=[dict(byteLength=len(binario))], bufferViews=vistas,
                  images=[dict(bufferView=i+2, mimeType="image/png") for i in range(4)],
                  textures=[dict(source=i) for i in range(4)],
                  accessors=[dict(bufferView=0, componentType=5126, count=3, type="VEC3",
                                  min=[-1, -1, 0], max=[1, 1, 0]),
                             dict(bufferView=1, componentType=5126, count=3, type="VEC2")])
    texto = json.dumps(escena).encode()
    texto += b" " * (-len(texto) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28 + len(texto) + len(binario), len(texto), b"JSON")
            + texto + struct.pack("<I4s", len(binario), b"BIN\0") + binario)


def comprueba(b):
    def u32(pos):
        return struct.unpack_from("<I", b, pos)[0]

    def u64(pos):
        return struct.unpack_from("<Q", b, pos)[0]

    assert u32(4) & 1024
    reloj = u64(64)
    tabla = u64(reloj + 16 + u32(reloj + 12) * 4)
    assert u32(tabla) == 3
    mapas = u64(80) + 112 * u32(12)
    ids = {u64(mapas + m * 56 + k) for m in range(u32(12)) for k in (0, 8, 16, 24, 40)}
    ids.discard(0)
    esperados = {43: [bytes((192, 64, 32, 255)) * 8, bytes((32, 64, 192, 255)) * 8],
                 37: [bytes((128, 128, 255, 0)) * 8],
                 # Los niveles de 5 y 1 texeles se redondean a palabras de 32 bits.
                 16: [b"\x60\x30" * 5 + b"\0\0" + b"\x60\x30" * 3 + b"\0\0"]}
    for k in range(3):
        w, h, borde, capas, formato, base, lista = struct.unpack_from("<6IQ", b, tabla + 8 + k * 32)
        datos = esperados.pop(formato)
        assert (w, h, borde, capas, base) == (5, 1, 0, len(datos), 0)
        for j, esperado in enumerate(datos):
            pos = u64(lista + j * 8)
            assert b[pos:pos+len(esperado)] == esperado
            ids.remove((w << 48) | (h << 32) | (j << 8) | k)
    assert not ids


def prueba(ruta, carpeta, gpu):
    escena = carpeta / "fotos.glb"
    escena.write_bytes(glb())
    for modo in ("0", "1", "2"):
        archivo = carpeta / f"fotos-{modo}.rtm"
        subprocess.run([ruta / "exporta", escena, archivo, "64", "1", "0"],
                       env=dict(os.environ, METAL_FOTOS=modo), check=True)
        b = archivo.read_bytes()
        if modo == "0":
            assert not (struct.unpack_from("<I", b, 4)[0] & 1024)
        else:
            comprueba(b)
        subprocess.run([ruta / "test_escena", archivo], check=True)
        if gpu:
            subprocess.run([ruta / "retina-metal", archivo, archivo.with_suffix(".pfm"), ruta], check=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        prueba(Path(sys.argv[1]).resolve(), Path(tmp), "--gpu" in sys.argv)
