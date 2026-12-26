"""Genera una biblioteca fuente MSL por programa de cálculo, sin tocar shaders/."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


FUENTES = Path(__file__).resolve().parents[1] / "shaders"
RAYOS = {"trazador", "fotones", "movimiento"}


def prepara(copia):
    # Los punteros de los búferes se convierten en direcciones GPU de Metal.
    # La estructura de aceleración, en cambio, es un argumento del núcleo.
    extension = "#extension GL_EXT_ray_query : require"
    argumento = "layout(set = 0, binding = 1) uniform accelerationStructureEXT retinaAS;"
    for ruta in FUENTES.rglob("*"):
        if ruta.suffix not in {".glsl", ".comp"}:
            continue
        texto = ruta.read_text(encoding="utf-8")
        texto = texto.replace("accelerationStructureEXT(T_.acel)", "retinaAS")
        if ruta.stem in RAYOS and ruta.suffix == ".comp":
            texto = texto.replace(extension, extension + "\n" + argumento)
        if ruta.name == "texturas.glsl":
            # Dos interfaces separadas: en la directa se eliminan las nueve
            # vistas y sus muestreadores. En la otra se conservan las capas.
            texto = texto.replace("CON_IMAGENES_VK = (OPCIONES & 1024u) != 0u",
                                  "CON_IMAGENES_VK = METAL_FOTOS")
            # glslang genera un salto fuera del bloque al especializar este &&
            # global. Los dos bits juntos dan la misma condición sin el salto.
            mascara = "(1048576u | 16384u)"
            texto = texto.replace("EXACTO && (OPCIONES & 16384u) != 0u",
                                  f"(OPCIONES & {mascara}) == {mascara}")
        salida = copia / ruta.relative_to(FUENTES)
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_text(texto, encoding="utf-8")


def comprueba(nombre, msl):
    # Si cambia el reparto automático de índices, fallar antes de enlazar un
    # argumento equivocado. Cada fuente se compila como biblioteca independiente.
    firma = re.search(r"^kernel void main0\((.*)\)$", msl, re.MULTILINE)
    fotos = nombre.endswith("_fotos")
    base = nombre.removesuffix("_fotos")
    rayos = base.removesuffix("_luces") in RAYOS
    indices = ["0", "1"] if rayos else ["0"]
    if (not firma or re.findall(r"\[\[buffer\((\d+)\)\]\]", firma[1]) != indices
            or "pc [[buffer(0)]]" not in firma[1]
            or (rayos and "retinaAS [[buffer(1)]]" not in firma[1])
            or firma[1].count("[[texture(") != int(fotos)
            or firma[1].count("[[sampler(") != int(fotos)
            or (fotos and ("array<texture2d_array<float>, 9> fotos [[texture(0)]]" not in firma[1]
                           or "array<sampler, 9> fotosSmplr [[sampler(0)]]" not in firma[1]))):
        raise ValueError(f"{nombre}: argumentos de Metal incompatibles")
    if rayos or nombre == "estabiliza":
        constantes = ["0", "1"] if base in {"trazador_luces", "fotones_luces", "estabiliza"} else ["0"]
        if base in {"trazador", "trazador_luces"}:
            constantes.append("2")
        if sorted(re.findall(r"\[\[function_constant\((\d+)\)\]\]", msl)) != constantes:
            raise ValueError(f"{nombre}: constantes de especialización incompatibles")


def genera(fuente, destino, blender=False, fotos=False):
    nombre = fuente.stem + ("_luces" if blender else "") + ("_fotos" if fotos else "")
    definiciones = ["-DMETAL_FOTOS=true" if fotos else "-DMETAL_FOTOS=false"]
    if blender:
        definiciones.append("-DLUCES_BLENDER")
    spv = fuente.with_suffix(".spv")
    final = fuente.with_suffix(".opt.spv")
    subprocess.run(["glslang", "--quiet", "-V", "--target-env", "vulkan1.3",
                    f"-I{fuente.parent}", *definiciones, "-o", spv, fuente], check=True)
    subprocess.run(["spirv-opt", "--scalar-block-layout", "--eliminate-dead-branches",
                    "--eliminate-dead-functions", "--eliminate-dead-code-aggressive",
                    "--remove-unused-interface-variables", spv, "-o", final], check=True)
    subprocess.run(["spirv-val", "--target-env", "vulkan1.3", "--scalar-block-layout", final],
                   check=True)
    codigo = subprocess.check_output(["spirv-cross", final, "--msl", "--msl-version", "31000"],
                                     encoding="utf-8")
    if fuente.stem in RAYOS:
        # SPIR-V solo declara los atributos del triángulo. La misma consulta
        # recorre también las curvas lineales opacas del pelaje en Metal 3.1.
        etiqueta = "raytracing::triangle_data>"
        if etiqueta not in codigo:
            raise ValueError(f"{nombre}: ha cambiado la firma de las consultas")
        codigo = codigo.replace(etiqueta, "raytracing::triangle_data, raytracing::curve_data>")
    # El SDK de Apple también define el tipo metal::rgb9e5.
    codigo = re.sub(r"\brgb9e5\(", "retina_rgb9e5(", codigo)
    comprueba(nombre, codigo)
    # SPIRV-Cross representa la cola de longitud variable como un vector
    # de un elemento. El compilador de Apple comprueba así también el paso
    # de las tablas usadas por dirección, que no ve la reflexión de Metal.
    medidas = {}
    if fuente.stem == "trazador":
        medidas = {"P": 80, "Toma": 336, "Insts": 48, "Verts": 32, "Mats": 112,
                   "MapasDeMaterial": 56, "Humos": 96, "Luces": 72, "Faroles": 32,
                   "Lamparas": 80, "CamMovB": 80, "Vec3s": 12}
    if fuente.stem == "piel":
        medidas = {"P": 64, "Verts": 32, "Salida": 32, "Formas": 12, "Pesos": 8}
    if fuente.stem == "revelado":
        medidas = {"P": 96, "Vec3s": 12}
    if fuente.stem == "movimiento":
        medidas = {"P": 40, "Toma": 336, "Posturas": 64, "Camaras": 128, "Pasos": 20}
    if fuente.stem == "estabiliza":
        medidas = {"P": 128, "Pasos": 20, "Vec3s": 12}
    for tipo, tam in medidas.items():
        codigo += f'\nstatic_assert(sizeof({tipo}) == {tam}, "RTM1 {tipo}");\n'
    (destino / f"{nombre}.metal").write_text(codigo, encoding="utf-8")
    print(f"ok   {nombre}.metal")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path)
    destino = parser.parse_args().destino
    for programa in ("glslang", "spirv-opt", "spirv-val", "spirv-cross"):
        if not shutil.which(programa):
            parser.error(f"falta {programa} en PATH")
    destino.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as carpeta:
        copia = Path(carpeta)
        prepara(copia)
        for fuente in sorted(copia.glob("*.comp")):
            genera(fuente, destino)
            if fuente.stem in RAYOS:
                genera(fuente, destino, blender=True)
                genera(fuente, destino, fotos=True)
                genera(fuente, destino, blender=True, fotos=True)


if __name__ == "__main__":
    main()
