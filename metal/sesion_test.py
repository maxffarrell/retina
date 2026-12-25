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
    if "METAL_ZONA" in os.environ:
        apoyo = 0 if "METAL_BASE" in os.environ else 2
        assert os.environ["METAL_ZONA"] == f"0,0,34,26,{apoyo}"
        if apoyo == 0:
            assert Path(os.environ["METAL_BASE"] + ".6").stat().st_size == ancho * alto * 36
    if "METAL_PLANOS" in os.environ:
        for ruta in entrada.parent.glob("toma.rtm*.cab"):
            n, marcas = struct.unpack_from("<II", ruta.read_bytes(), 16)
            carga = bytes((n+1,)) * (ancho * alto * (56 if marcas else 36))
            anterior = os.environ.get("METAL_LEER_PLANOS")
            if anterior and Path(f"{anterior}.{n}").exists():
                assert Path(f"{anterior}.{n}").read_bytes() == carga
            else:
                Path(os.environ["METAL_PLANOS"] + f".{n}").write_bytes(carga)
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
        # Primer encuadre sin base, retoque con base, descarte de la imagen
        # parcial al guardar y renovación completa con la misma zona visible.
        zona = dict(orden="imagen", n=6, instantes=4, zona=[1, 2, 10, 15])
        peticiones = [zona, dict(orden="cambia", camara=dict(fov=30)), zona,
                      dict(orden="guarda", n=6, sale=plano), dict(zona, entera=True),
                      dict(orden="guarda", n=6, sale=plano), dict(orden="sal")]
        p = subprocess.run([tmp / "sesion", "64", "ventana"],
                           input="".join(json.dumps(o) + "\n" for o in peticiones),
                           text=True, capture_output=True, env=env, check=True, timeout=120)
        r = [json.loads(s) for s in p.stdout.splitlines()]
        assert [i for i, v in enumerate(r) if not v["ok"]] == [4], r
        for i in (1, 3):
            assert r[i]["aproximada"] and r[i]["trozos"] == 1 and r[i]["enteros"] == 0
        assert r[5]["enteros"] == 1 and not r[5]["aproximada"] and r[5]["zona"] == zona["zona"]
        prueba_crudos(tmp, env)
        print("ok   sesión (GPU simulada)")


def prueba_crudos(tmp, env):
    def ejecuta(*ordenes):
        p = subprocess.run([tmp / "sesion", "64", "ventana"], env=env,
                           input="".join(json.dumps(o) + "\n" for o in ordenes),
                           text=True, capture_output=True, check=True, timeout=120)
        return [json.loads(l) for l in p.stdout.splitlines()][1:]

    for temporal in (False, True):
        opciones = dict(n=3, instantes=2, estabiliza=int(temporal))
        directo, comprimido = str(tmp / "d.crudo"), str(tmp / "c.crudo")
        guardar = dict(orden="guarda", n=3)
        r = ejecuta(dict(orden="imagen", **opciones),
                    dict(guardar, sale=directo, comprime=False), dict(guardar, sale=comprimido))
        assert all(x["ok"] for x in r), r
        datos = Path(directo).read_bytes()
        assert struct.unpack_from("<4s5I", datos) == (b"CNDL", 1, 64, 26, 3, int(temporal))
        assert datos[144:] == b"\x04" * (64*26*(56 if temporal else 36))
        z = Path(comprimido).read_bytes()
        assert len(z) < len(datos) and struct.unpack_from("<I", z, 20)[0] == 2 + int(temporal)
        malo = tmp / "cortado.crudo"
        malo.write_bytes(z[:-1])
        abre = dict(orden="recupera", de=comprimido, **opciones)
        r = ejecuta(dict(abre, de=directo), abre, dict(abre, de=str(malo)), dict(abre, n=4),
                    dict(orden="cambia", camara=dict(fov=39)), abre)
        assert [x["ok"] for x in r] == [True, True, False, False, True, False], r
        assert r[0]["rescatados"] == r[1]["rescatados"] == 1
        salida = tmp / "ref.pfm"
        for ruta in (directo, comprimido, malo):
            p = subprocess.run([tmp / "exporta", "--extrae", ruta, salida, "64", "26", "3"],
                               env=env, capture_output=True)
            assert (p.returncode == 0) == (ruta != malo), p.stderr
            assert salida.read_bytes() == b"PF\n64 26\n-1.0\n" + datos[144:144+64*26*12]
        print("ok   CNDL", "con pasos" if temporal else "sin pasos")


if __name__ == "__main__":
    if Path(__file__).name == "retina-metal":
        simula(*map(Path, sys.argv[1:]))
    else:
        prueba(Path(sys.argv[1] if len(sys.argv) == 2 else "salida/metal"))
