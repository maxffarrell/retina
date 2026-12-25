"""Pruebas de cámara, entrelazado y posturas a ambos lados del fotograma."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import imagen


def prueba(tmp):
    args = SimpleNamespace(escena="rapido", fija=False, trozos=2, estabiliza=1, ancho=512, muestras=1)
    env = {k: v for k, v in os.environ.items() if not k.startswith("METAL_")}
    env.update(METAL_TROZOS="2", METAL_DETALLE="2", METAL_ENTRELAZAR="1")
    centro = tmp / "mov.rtm"
    imagen.exporta(args, centro, 3, env)
    assert imagen.plan(centro) == (2, 2)
    archivos = [centro] + [tmp / f"mov.rtm.{k}" for k in range(1, 4)]
    subprocess.run([imagen.BIN/"test_escena", *archivos], check=True)
    for i, archivo in enumerate(archivos):
        with archivo.open("rb") as f:
            f.seek(64+168)
            t, = struct.unpack("<f", f.read(4))
            assert abs(t - (3+(i+.5)*.5/4)/24) < 1e-6
    assert (tmp/"mov.rtm.2.antes").is_file() and (tmp/"mov.rtm.2.despues").is_file()
    assert not (tmp/"mov.rtm.1.antes").exists()
    # El primer fotograma no retrocede a un tiempo negativo.
    args.fija = True
    imagen.exporta(args, tmp/"inicio", 0, env)
    assert (tmp/"inicio").read_bytes() == (tmp/"inicio.antes").read_bytes()
    assert (tmp/"inicio").read_bytes() != (tmp/"inicio.despues").read_bytes()

    # El bit de caché cambia de uso en modo exacto. Con ruleta no se
    # comparte la memoria aunque no haya bastantes pasos para aprender.
    for exacto, limpiar, ruleta, puntos in [(1, 0, 0, False), (1, 1, 0, True),
                                            (1, 1, 1, False), (0, 1, 0, False)]:
        foto = tmp / "puntos.rtm"
        opciones = dict(env, METAL_EXACTO=str(exacto), METAL_LIMPIAR=str(limpiar),
                        METAL_RULETA=str(ruleta), METAL_DETALLE="1")
        subprocess.run([imagen.BIN/"exporta", "feria", foto, "128", "1", "3"], env=opciones, check=True)
        with foto.open("rb") as f:
            cab = f.read(64)
        assert bool(struct.unpack_from("<I", cab, 4)[0] & (1 << 26)) == puntos
        assert struct.unpack_from("<I", cab, 52)[0] & 4  # metal rugoso

    foto = tmp / "ajustes.rtm"
    subprocess.run([imagen.BIN/"exporta", "ventana", foto, "128", "1", "3"],
                   env=dict(env, METAL_CACHE="7", METAL_TOPE="15.5", METAL_FALLO="0.125",
                            METAL_FILTRO="2", METAL_ANCHO_FILTRO="1.75"), check=True)
    subprocess.run([imagen.BIN/"test_escena", foto], check=True)
    with foto.open("rb") as f:
        cab = f.read(400)
        assert struct.unpack_from("<f", cab, 64+156)[0] == 15.5
        assert struct.unpack_from("<f", cab, 64+316)[0] == .125
        assert struct.unpack_from("<I", cab, 4)[0] & (1 << 26)
        f.seek(struct.unpack_from("<Q", cab, 64)[0] + 20)
        assert struct.unpack("<I", f.read(4))[0] == 7

    # Las 257 muestras se redondean con las reglas de motor/losas.blood.
    alta = tmp / "alta.rtm"
    subprocess.run([imagen.BIN/"exporta", "ventana", alta, "1920", "257", "3"],
                   env=dict(env, METAL_TROZOS="1", METAL_DETALLE="1", METAL_FILTRO="3"), check=True)
    with alta.open("rb") as f:
        cab = f.read(400)
        def u32(k):
            return struct.unpack_from("<I", cab, 64+k)[0]
        assert (u32(140), u32(164), u32(332)) == (13, 20, 19)
    subprocess.run([imagen.BIN/"test_escena", alta], check=True)


def ventana(tmp):
    assert [imagen.previos_auto(i, False) for i in range(5)] == [0, 1, 1, 1, 0]
    assert not any(imagen.previos_auto(i, True) for i in range(5))
    # Tres centros con radio uno en el borde inicial. Cuatro fotogramas
    # distintos y ocho usos, con una sola exportación y trazado de cada uno.
    args = SimpleNamespace(fotograma=0, hasta=2, salida=tmp/"salida", estabiliza=1,
                           previos=0, repeticiones=1)
    exportados, trazados = [], []

    def exporta(args, ruta, j, env):
        exportados.append(j)
        ruta.write_text(str(j))
        Path(f"{ruta}.1.antes").touch()

    def ejecuta(orden, env, check):
        entrada = orden[1]
        n = int(entrada.read_text())
        for j in range(max(0, n-1), n+2):
            archivo = entrada if j == n else Path(f"{entrada}.f{j}")
            assert int(archivo.read_text()) == j and Path(f"{archivo}.1.antes").exists()
            if not Path(env["METAL_LEER_PLANOS"] + "." + str(j)).exists():
                trazados.append(j)
                Path(env["METAL_PLANOS"] + "." + str(j)).touch()
        assert len(list(tmp.glob("crudo.*"))) <= 3

    with patch.object(imagen, "exporta", exporta), patch.object(subprocess, "run", ejecuta):
        imagen.secuencia(args, {}, 2, 6, tmp)
    assert exportados == trazados == [0, 1, 2, 3]


if __name__ == "__main__":
    imagen.BIN = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as carpeta:
        prueba(Path(carpeta))
        ventana(Path(carpeta))
