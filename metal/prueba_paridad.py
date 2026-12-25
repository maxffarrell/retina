"""Verifica la comparación con imágenes sintéticas, sin ejecutar una GPU."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from PIL import Image
import paridad


def simula(cmd, env, **kwargs):
    if "FERIA_CAMINO" in env:
        assert env["FERIA_CAMINO"] == "calculo" and env["FERIA_SEMILLA"] == "17"
        assert cmd[2:5] == ["64", "4", "4"] and cmd[6:] == ["0", "8"]
        assert env["FERIA_CRUDO"] == "1"
        inicio, fin = map(int, cmd[1].split("-"))
        carpeta = Path(cmd[5])
        motor = "vulkan"
    else:
        assert env["METAL_SEMILLA"] == "17" and env["METAL_CRISTAL"] == "8"
        assert env["METAL_GUIA"] == env["METAL_RULETA"] == "1"
        assert "--limpiar" not in cmd
        inicio = int(cmd[cmd.index("--fotograma")+1])
        fin = int(cmd[cmd.index("--hasta")+1])
        carpeta = Path(cmd[3])
        motor = "metal"
    assert fin - inicio == 4
    for n in range(inicio, fin+1):
        # Un impulso de seis unidades produce diferencias de 6, -12 y 6.
        valor = 6 if motor == "metal" and n == inicio + 2 else 0
        Image.new("RGB", (64, 26), (valor,)*3).save(paridad.foto(carpeta, motor, n))


def rechaza(v, m):
    try:
        paridad.compara(v, m)
    except ValueError:
        return
    raise AssertionError("Se aceptó una referencia incompatible")


def prueba(tmp):
    a = dict(ancho=64, trozos=4, muestras=4, cristal=8, semilla=17, limpiar=False, radio=0, curvas=False)
    v, m = tmp / "vk", tmp / "metal"
    with patch.object(paridad.subprocess, "run", simula):
        paridad.corre("vulkan", v, a)
        paridad.corre("metal", m, a)
    res = paridad.compara(v, m)
    assert len(res) == 7
    for r in res.values():
        assert r["error_centro"] == r["p999_centro"] == r["error_peor"] == 6
        assert r["error_medio"] == 1.2 and r["temblor_vulkan"] == 0
        assert abs(r["temblor_metal"] - 8 / 6**.5) < 1e-6
    ficha = m / "feria.json"
    original = ficha.read_text()
    for clave in ("ajustes", "fuente"):
        datos = json.loads(original)
        datos[clave] = None
        ficha.write_text(json.dumps(datos))
        rechaza(v, m)
    ficha.write_text(original)
    paridad.foto(m, "metal", 20).write_bytes(b"")
    rechaza(v, m)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as carpeta:
        prueba(Path(carpeta))
    print("ok   comparación de Feria")
