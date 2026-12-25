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


def claves(carpeta, paso, version):
    # RTM1 conserva el blanco del muestreo adaptativo en Toma y el revelado
    # detrás de la geometría. Un cambio de exposición no vuelve a lanzar rayos.
    ajustes = version.copy()
    ajustes.update(json.dumps({k: paso[k] for k in ("instantes", "muestras", "cristal")}, sort_keys=True).encode())
    resumen = {}
    exposiciones = {}
    for ruta in sorted(carpeta.glob("toma.rtm*")):
        if ruta.suffix == ".cab":
            continue
        sufijo = ruta.name[len("toma.rtm"):]
        n = paso["n"]
        if sufijo.startswith(".f"):
            j, _, resto = sufijo[2:].partition(".")
            n, sufijo = int(j), "." + resto if resto else ""
        h = resumen.setdefault(n, ajustes.copy())
        h.update(sufijo.encode())
        with ruta.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as b:
            grado, = struct.unpack_from("<Q", b, 56)
            if b[:4] != b"RTM1" or grado < 400 or grado + 48 > len(b):
                raise ValueError("Cabecera de instantánea incorrecta")
            with memoryview(b) as datos:
                # La mezcla temporal depende del piso de exposición de cada
                # vecino. Cambiarlo conserva los crudos pero exige mezclarlos.
                if paso["estabiliza"]:
                    exposiciones[ruta.name] = b[grado+4:grado+8].hex()
                h.update(datos[:376])
                h.update(datos[380:grado])
                h.update(datos[grado + 24:grado + 28])  # número de fotograma
                h.update(datos[grado + 44:])  # detalle y tabla de fotones
    firmas = {n: h.hexdigest() for n, h in resumen.items()}
    completa = hashlib.sha256(json.dumps([paso, firmas, exposiciones], sort_keys=True).encode()).hexdigest()
    return completa, ajustes.hexdigest(), firmas


def prepara_zona(env, tmp, paso, zona, bases, ajustes):
    """Traza el entorno dos instantes o recupéralo de una captura previa."""
    env.pop("METAL_BASE", None)
    env.pop("METAL_ZONA", None)
    if not zona:
        return False
    x0, y0, x1, y1, apoyo = zona
    n = paso["n"]
    radio = paso["estabiliza"] + paso["previos"]
    anterior = True
    for j in range(max(0, n-radio), paso["ultimo"] + 1):
        archivo = tmp / ("toma.rtm" if j == n else f"toma.rtm.f{j}")
        with archivo.open("rb") as f:
            f.seek(64)
            reloj, = struct.unpack("<Q", f.read(8))
            f.seek(192)
            w, h = struct.unpack("<II", f.read(8))
            if reloj:
                f.seek(reloj + 8)
                fases, = struct.unpack("<I", f.read(4))
                # No volver a corregir las diagonales de un entorno ya limpio.
                if fases == 2 and (radio or env.get("METAL_LIMPIAR") == "1"):
                    anterior = False
        base = tmp / f"base.{j}"
        if (j not in bases or bases[j][1] != ajustes or not base.is_file()
                or base.stat().st_size != w * h * (56 if radio else 36)):
            anterior = False
    if anterior:
        env["METAL_BASE"] = str(tmp / "base")
        apoyo = 0
    elif paso["instantes"] <= apoyo:
        return False
    env["METAL_ZONA"] = f"{x0},{y0},{x1},{y1},{apoyo}"
    return True


class Sesion:
    def __init__(self, carpeta, binarios, motor):
        self.carpeta = carpeta
        self.binarios = binarios
        self.motor = motor
        self.cache = OrderedDict()
        self.bases = OrderedDict()
        self.revision = 0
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

    def archivo(self, modo, origen, destino, cab, ajustes, firma):
        # El resumen de las instantáneas incluye también .antes y .despues.
        w, h, n, marcas = struct.unpack_from("<4I", cab, 8)
        claves = [int(ajustes[:16], 16), int(firma[:16], 16), int(firma[16:32], 16) if marcas else 0]
        r = subprocess.run([self.binarios / "exporta", "--crudo", modo, origen, destino,
                            *map(str, (w, h, n, *claves, marcas))], capture_output=True, text=True)
        if r.returncode:
            raise ValueError(r.stderr.strip() or "No se pudo procesar el crudo")

    def guarda(self, orden):
        n = orden.get("n", 0)
        if n not in self.cache:
            raise ValueError("Falta una imagen entera de ese fotograma")
        cab, plano = self.cache[n]
        if cab["revision"] != self.revision:
            raise ValueError("Se ha editado la escena. Pide la imagen entera antes de guardar")
        destino = Path(orden["sale"])
        if destino.suffix != ".rtmcache":
            if n not in self.bases or self.bases[n][0] != cab.get("firma"):
                raise ValueError("Faltan los planos enteros de ese fotograma")
            firma, ajustes, plantilla = self.bases[n]
            ruta = self.carpeta / "archivo"
            with ruta.open("wb") as f, (self.carpeta / f"base.{n}").open("rb") as entrada:
                f.write(plantilla)
                shutil.copyfileobj(entrada, f)
            try:
                self.archivo("zstd" if orden.get("comprime", True) else "directo",
                             ruta, destino, plantilla, ajustes, firma)
            finally:
                ruta.unlink(missing_ok=True)
            return dict(ok=True, sale=str(destino), bytes=destino.stat().st_size)
        tipo = zipfile.ZIP_DEFLATED if orden.get("comprime", True) else zipfile.ZIP_STORED
        with tempfile.TemporaryDirectory(dir=destino.parent) as tmp:
            copia = Path(tmp) / "guardado"
            with zipfile.ZipFile(copia, "w", compression=tipo) as z:
                z.writestr("metal.json", json.dumps(cab))
                z.write(plano, "plano.pfm")
            copia.replace(destino)
        return dict(ok=True, sale=str(destino), bytes=destino.stat().st_size)

    def recupera(self, orden):
        if Path(orden["de"]).suffix != ".rtmcache":
            n = orden.get("n", 0)
            opciones = self.cache[n][0] if n in self.cache else {}
            peticion = {"orden": "imagen", "n": n}
            for k in ("instantes", "muestras", "cristal", "estabiliza", "previos"):
                if k in orden or k in opciones:
                    peticion[k] = orden.get(k, opciones.get(k))
            return self.captura(peticion, Path(orden["de"]))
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
        zona = paso.pop("zona", None)
        firma, ajustes, firmas = claves(tmp, paso, self.version)
        n = paso["n"]
        salida = tmp / "salida.pfm"
        png = tmp / "imagen.png"
        env = os.environ.copy()
        for k in ("METAL_REVELAR", "METAL_ZONA", "METAL_BASE", "METAL_LEER_PLANOS", "METAL_PLANOS"):
            env.pop(k, None)
        for patron in ("leer.*", "nuevo.*"):
            for ruta in tmp.glob(patron):
                ruta.unlink()
        parcial = False
        plantillas = {j: (tmp / ("toma.rtm.cab" if j == n else f"toma.rtm.f{j}.cab")).read_bytes()
                      for j in firmas}
        env["METAL_ESTABILIZA"] = str(paso["estabiliza"])
        env["METAL_PREVIOS"] = str(paso["previos"])
        env["METAL_ULTIMO"] = str(paso["ultimo"])
        if isinstance(restaurar, tuple):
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
        elif (not restaurar and n in self.cache and self.cache[n][0]["clave"] == firma
              and (not paso["estabiliza"] or self.cache[n][0]["grado"] == plantillas[n][92:132].hex())):
            env["METAL_REVELAR"] = str(self.cache[n][1])
        else:
            if restaurar:
                self.archivo("abrir", restaurar, tmp / f"leer.{n}", plantillas[n], ajustes, firmas[n])
            else:
                parcial = prepara_zona(env, tmp, paso, zona, self.bases, ajustes)
            env["METAL_PLANOS"] = str(tmp / "nuevo")
            if not parcial:
                env["METAL_LEER_PLANOS"] = str(tmp / "leer")
                # Las ventanas contiguas comparten sus fotogramas sin retrazar.
                for j, huella in firmas.items():
                    if j == n and restaurar:
                        continue
                    if j in self.bases and self.bases[j][0] == huella:
                        os.link(tmp / f"base.{j}", tmp / f"leer.{j}")
        salida.unlink(missing_ok=True)
        png.unlink(missing_ok=True)
        with turno():
            r = subprocess.run([self.binarios / "retina-metal", tmp / "toma.rtm", salida,
                                self.binarios, png], env=env, capture_output=True, text=True)
        if r.returncode or not png.exists() or not salida.exists():
            raise ValueError(r.stderr.strip() or "Metal no ha generado la imagen")
        if "METAL_PLANOS" in env:
            listos = {}
            for j in firmas:
                archivo = tmp / f"nuevo.{j}"
                leido = tmp / f"leer.{j}"
                if not archivo.is_file():
                    archivo = leido
                w, h, _, marcas = struct.unpack_from("<4I", plantillas[j], 8)
                if not archivo.is_file() or archivo.stat().st_size != w*h*(56 if marcas else 36):
                    raise ValueError("Faltan los planos del trazador")
                listos[j] = archivo
            for j, archivo in listos.items():
                archivo.replace(tmp / f"base.{j}")
                self.bases[j] = (None if parcial else firmas[j], ajustes, plantillas[j])
                self.bases.move_to_end(j)
            while len(self.bases) > 12:
                viejo = self.bases.popitem(last=False)[0]
                (tmp / f"base.{viejo}").unlink()
        plano = tmp / f"plano-{n}.pfm"
        if parcial:
            if n in self.cache:
                self.cache.pop(n)[1].unlink()
            return "trozo"
        salida.replace(plano)
        if n in self.bases and self.bases[n][0] == firmas[n]:
            self.bases[n] = (firmas[n], ajustes, plantillas[n])
            self.bases.move_to_end(n)
        self.cache[n] = (dict(paso, clave=firma, firma=firmas[n], revision=self.revision,
                              grado=plantillas[n][92:132].hex()), plano)
        self.cache.move_to_end(n)
        if len(self.cache) > 12:
            self.cache.popitem(last=False)[1][1].unlink()
        return "cache" if restaurar or "METAL_REVELAR" in env else "ok"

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
        respuesta = self.captura(orden)
        if respuesta.get("ok") and orden.get("orden") in ("cambia", "deshaz"):
            self.revision += 1
        return respuesta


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
