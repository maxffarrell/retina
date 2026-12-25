"""Pruebas de cámara, entrelazado y posturas a ambos lados del fotograma."""
from pathlib import Path
import os
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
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


if __name__ == "__main__":
    imagen.BIN = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as carpeta:
        prueba(Path(carpeta))
