#!/usr/bin/env python3
"""Adaptador del protocolo de herramientas/retina.mjs para el ejecutor Metal."""

from collections import OrderedDict
from contextlib import contextmanager
import fcntl
import hashlib
import json
import mmap
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile


@contextmanager
def turno():
    ruta = os.getenv("RETINA_TURNO")
    if ruta:
        with open(ruta, "a+b") as archivo:
            fcntl.flock(archivo, fcntl.LOCK_EX)
            yield
    else:
        yield


def clave(carpeta, paso, version):
    # RTM1 conserva el blanco del muestreo adaptativo en Toma y el revelado
    # detrás de la geometría. Un cambio de exposición no vuelve a lanzar rayos.
    h = version.copy()
    h.update(json.dumps(paso, sort_keys=True).encode())
    for ruta in sorted(carpeta.glob("toma.rtm*")):
        h.update(ruta.name.encode())
        with ruta.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
            grado, = struct.unpack_from("<Q", b, 56)
            if b[:4] != b"RTM1" or grado < 400 or grado + 48 > len(b):
                raise ValueError("Cabecera de instantánea incorrecta")
            with memoryview(b) as datos:
                h.update(datos[:376])
                h.update(datos[380:grado])
                h.update(datos[grado + 24:grado + 28])  # número de fotograma
                h.update(datos[grado + 44:])  # detalle y tabla de fotones
    return h.hexdigest()


class Sesion:
    def __init__(self, carpeta, binarios, motor):
        self.carpeta = carpeta
        self.binarios = binarios
        self.motor = motor
        self.cache = OrderedDict()
        self.version = hashlib.sha256()
        for ruta in sorted(binarios.glob("*.metallib")) + [binarios / "retina-metal"]:
            if ruta.exists():
                self.version.update(ruta.read_bytes())
        for k, v in sorted(os.environ.items()):
            if k.startswith("METAL_"):
                self.version.update(f"{k}={v}\0".encode())

    def envia(self, texto):
        self.motor.stdin.write(texto + "\n")
        self.motor.stdin.flush()

    def recibe(self):
        linea = self.motor.stdout.readline()
        if not linea:
            raise EOFError("Se cerró el exportador")
        return json.loads(linea)

    def guarda(self, orden):
        n = orden.get("n", 0)
        if n not in self.cache:
            raise ValueError("Falta una imagen entera de ese fotograma")
        cab, plano = self.cache[n]
        destino = Path(orden["sale"])
        tipo = zipfile.ZIP_DEFLATED if orden.get("comprime", True) else zipfile.ZIP_STORED
        with tempfile.TemporaryDirectory(dir=destino.parent) as tmp:
            copia = Path(tmp) / "guardado"
            with zipfile.ZipFile(copia, "w", compression=tipo) as z:
                z.writestr("metal.json", json.dumps(cab))
                z.write(plano, "plano.pfm")
            copia.replace(destino)
        return dict(ok=True, sale=str(destino), bytes=destino.stat().st_size)

    def recupera(self, orden):
        with zipfile.ZipFile(orden["de"]) as z:
            if z.getinfo("metal.json").file_size > 4096:
                raise ValueError("Cabecera demasiado grande")
            cab = json.loads(z.read("metal.json"))
            if not isinstance(cab, dict) or cab.get("n") != orden.get("n", 0):
                raise ValueError("El fotograma no coincide")
            peticion = {k: cab[k] for k in ("n", "instantes", "muestras", "cristal", "estabiliza", "previos")}
            if not all(type(v) is int for v in peticion.values()):
                raise ValueError("Cabecera incorrecta")
            # La clave se contrasta con la escena viva antes de abrir el plano.
            return self.captura(dict(orden="imagen", **peticion), (cab["clave"], z))

    def dibuja(self, paso, restaurar):
        tmp = self.carpeta
        firma = clave(tmp, paso, self.version)
        n = paso["n"]
        salida = tmp / "salida.pfm"
        png = tmp / "imagen.png"
        env = os.environ.copy()
        env.pop("METAL_REVELAR", None)
        env["METAL_ESTABILIZA"] = str(paso["estabiliza"])
        env["METAL_PREVIOS"] = str(paso["previos"])
        env["METAL_ULTIMO"] = str(paso["ultimo"])
        if restaurar:
            esperada, archivo = restaurar
            if firma != esperada:
                raise ValueError("El plano no corresponde a la escena o al trazador")
            with (tmp / "toma.rtm").open("rb") as f:
                f.seek(192)
                w, h = struct.unpack("<II", f.read(8))
            if archivo.getinfo("plano.pfm").file_size > w * h * 12 + 128:
                raise ValueError("Plano demasiado grande")
            with archivo.open("plano.pfm") as origen, (tmp / "anterior.pfm").open("wb") as destino:
                shutil.copyfileobj(origen, destino)
            env["METAL_REVELAR"] = str(tmp / "anterior.pfm")
        elif n in self.cache and self.cache[n][0]["clave"] == firma:
            env["METAL_REVELAR"] = str(self.cache[n][1])
        salida.unlink(missing_ok=True)
        png.unlink(missing_ok=True)
        with turno():
            r = subprocess.run([self.binarios / "retina-metal", tmp / "toma.rtm", salida,
                                self.binarios, png], env=env, capture_output=True, text=True)
        if r.returncode or not png.exists() or not salida.exists():
            raise ValueError(r.stderr.strip() or "Metal no ha generado la imagen")
        plano = tmp / f"plano-{n}.pfm"
        salida.replace(plano)
        self.cache[n] = (dict(paso, clave=firma), plano)
        self.cache.move_to_end(n)
        if len(self.cache) > 12:
            self.cache.popitem(last=False)[1][1].unlink()
        return "cache" if "METAL_REVELAR" in env else "ok"

    def captura(self, orden, restaurar=None):
        for ruta in self.carpeta.glob("toma.rtm*"):
            ruta.unlink()
        self.envia(json.dumps(orden, ensure_ascii=False))
        while True:
            respuesta = self.recibe()
            if not respuesta.get("metal"):
                return respuesta
            # El exportador espera exactamente una respuesta incluso si falla el host.
            try:
                estado = self.dibuja(respuesta, restaurar)
            except Exception as error:
                estado = "Error Metal: " + " ".join(str(error).splitlines())[:2048]
            for ruta in self.carpeta.glob("toma.rtm*"):
                ruta.unlink()
            self.envia(estado)

    def orden(self, orden):
        if not isinstance(orden, dict):
            raise ValueError("Se espera un objeto JSON")
        if orden.get("orden") == "guarda":
            return self.guarda(orden)
        if orden.get("orden") == "recupera":
            return self.recupera(orden)
        return self.captura(orden)


def main():
    args = sys.argv[1:]
    if args and args[0] == "abierta":
        args.pop(0)
    ancho = args.pop(0) if args and args[0].isdigit() else "512"
    if len(args) != 1:
        raise SystemExit("Uso: sesion [abierta] [ancho] escena")
    binarios = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, METAL_SESION=tmp)
        for k in ("METAL_INSTANTE", "METAL_VECINA", "METAL_REVELAR"):
            env.pop(k, None)
        programa = [binarios / "exporta", args[0], os.devnull, ancho, env.get("METAL_MUESTRAS", "4"), "0"]
        with subprocess.Popen(programa, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True, encoding="utf8", env=env) as motor:
            s = Sesion(Path(tmp), binarios, motor)
            print(json.dumps(s.recibe()), flush=True)
            for linea in sys.stdin:
                inicio = time.monotonic()
                try:
                    orden = json.loads(linea)
                    if isinstance(orden, dict) and orden.get("orden") == "sal":
                        break
                    respuesta = s.orden(orden)
                except (ValueError, KeyError, OSError, TypeError, zipfile.BadZipFile) as e:
                    respuesta = dict(ok=False, error=str(e))
                respuesta.setdefault("todo_ms", (time.monotonic() - inicio) * 1000)
                print(json.dumps(respuesta, ensure_ascii=False), flush=True)
            s.envia('{"orden":"sal"}')


if __name__ == "__main__":
    main()
