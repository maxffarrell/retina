"""Exporta el obturador y las posturas vecinas y ejecuta el trazador Metal."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


BIN = Path(__file__).resolve().parents[1] / "salida" / "metal"


def plan(entrada):
    # La dirección de aceleración de Vulkan queda libre para esta tabla.
    with entrada.open("rb") as f:
        f.seek(64)
        f.seek(struct.unpack("<Q", f.read(8))[0] + 8)
        fases, celdas = struct.unpack("<II", f.read(8))
    if fases not in (1, 2, 4) or (celdas and fases == 1):
        raise ValueError("Número de posturas incorrecto")
    return fases, fases + int(bool(celdas))


def exporta(args, entrada, n, env):
    pasos = 1 if args.fija else args.trozos

    def toma(i, vecina=0):
        entorno = env.copy()
        if pasos > 1:
            entorno["METAL_INSTANTE"] = str(i)
        nombre = f"{entrada}.{i}" if i else str(entrada)
        if vecina:
            entorno["METAL_VECINA"] = str(vecina)
            nombre += ".antes" if vecina < 0 else ".despues"
        subprocess.run([BIN / "exporta", args.escena, nombre, str(args.ancho),
                        str(args.muestras), str(n)], env=entorno, check=True)

    toma(0)
    fases, turnos = plan(entrada)
    for i in range(1, pasos * turnos):
        toma(i)
    if args.estabiliza:
        k = pasos * fases // 2
        centros = [k // fases * turnos + k % fases]
        if turnos > fases:
            centros.append(pasos // 2 * turnos + fases)
        for i in centros:
            toma(i, -1)
            toma(i, 1)


def codifica(carpeta, primero, cantidad, video):
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-framerate", "24",
                    "-start_number", str(primero), "-i", str(carpeta / "%05d.png"),
                    "-frames:v", str(cantidad), "-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-movflags", "+faststart", video], check=True)


def secuencia(args, env, fin, ultimo, tmp):
    margen = args.estabiliza + args.previos
    # Las repeticiones del banco de pruebas deben trazar de nuevo.
    if margen and args.fotograma < fin and args.repeticiones == 1:
        env = dict(env, METAL_PLANOS=str(tmp / "crudo"), METAL_LEER_PLANOS=str(tmp / "crudo"))
    for n in range(args.fotograma, fin+1):
        salida = args.salida if args.hasta is None else args.salida / f"{n:05d}"
        salida.parent.mkdir(parents=True, exist_ok=True)
        # Una carpeta por fotograma conserva las posturas durante su ventana.
        # Los enlaces sólo viven hasta que acaba el proceso de este centro.
        with tempfile.TemporaryDirectory(dir=tmp) as turno:
            entrada = Path(turno) / "toma.rtm"
            for j in range(max(0, n-margen), min(ultimo, n+margen)+1):
                carpeta = tmp / str(j)
                if not carpeta.exists():
                    carpeta.mkdir()
                    exporta(args, carpeta / "toma", j, env)
                nombre = entrada if j == n else Path(f"{entrada}.f{j}")
                for archivo in carpeta.iterdir():
                    Path(str(nombre) + archivo.name[len("toma"):]).symlink_to(archivo)
            for _ in range(args.repeticiones):
                subprocess.run([BIN / "retina-metal", entrada, f"{salida}.pfm",
                                BIN, f"{salida}.png"], env=env, check=True)
        if n >= margen:
            shutil.rmtree(tmp / str(n-margen))
            (tmp / f"crudo.{n-margen}").unlink(missing_ok=True)


def previos_auto(radio, exacto):
    # previos_de y prepara_estable limitan la suma de ambos radios a cuatro.
    return int(0 < radio < 4 and not exacto)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("escena")
    parser.add_argument("salida", type=Path, help="Ruta sin extensión o carpeta con --hasta")
    parser.add_argument("--ancho", type=int, default=128)
    parser.add_argument("--muestras", type=int, default=4)
    parser.add_argument("--fotograma", type=int, default=3)
    parser.add_argument("--hasta", type=int, help="Último fotograma incluido")
    parser.add_argument("--video", type=Path, help="Codificar también la secuencia con ffmpeg")
    parser.add_argument("--trozos", type=int, default=1)
    parser.add_argument("--fija", action="store_true", help="Una sola postura para todos los instantes")
    parser.add_argument("--repeticiones", type=int, default=1)
    parser.add_argument("--limpiar", action="store_true", help="Open Image Denoise 2")
    parser.add_argument("--estabiliza", type=int, default=0)
    parser.add_argument("--previos", type=int)
    args = parser.parse_args()
    if args.previos is None:
        args.previos = previos_auto(args.estabiliza, os.environ.get("METAL_EXACTO") == "1")
    if not 1 <= args.trozos <= 4096 or args.repeticiones < 1:
        parser.error("Cantidad de instantes o repeticiones no válida")
    margen = args.estabiliza + args.previos
    if min(args.estabiliza, args.previos) < 0 or margen > 4 or (args.previos and not args.estabiliza):
        parser.error("Se admiten hasta cuatro vecinos por lado, con previos solo al estabilizar")
    ultimo = (10000000 if args.escena.endswith(".glb") else
              {"feria": 287, "vela": 371}.get(args.escena, 6))
    fin = args.fotograma if args.hasta is None else args.hasta
    if not 0 <= args.fotograma <= fin <= ultimo or (args.video and args.hasta is None):
        parser.error("Intervalo no válido o falta --hasta para el vídeo")
    env = dict(os.environ, METAL_TROZOS=str(args.trozos), METAL_ULTIMO=str(ultimo),
               METAL_ESTABILIZA=str(args.estabiliza), METAL_PREVIOS=str(args.previos))
    for nombre in ("METAL_INSTANTE", "METAL_VECINA", "METAL_SESION", "METAL_REVELAR"):
        env.pop(nombre, None)
    if args.limpiar or margen:
        env["METAL_LIMPIAR"] = "1"
    for clave in ("METAL_BASE", "METAL_ZONA", "METAL_PLANOS", "METAL_LEER_PLANOS"):
        env.pop(clave, None)
    with tempfile.TemporaryDirectory() as tmp:
        secuencia(args, env, fin, ultimo, Path(tmp))
    if args.video:
        codifica(args.salida, args.fotograma, fin-args.fotograma+1, args.video)


if __name__ == "__main__":
    main()
