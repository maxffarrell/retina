# Experimental Apple Silicon renderer

This is a separate executable. Existing films, builds, shaders and Vulkan defaults stay unchanged. The Metal path uses Metal compute, ray queries, GPU buffer addresses and bottom/top-level acceleration structures. It requires no Vulkan driver or MoltenVK. The shader build uses SPIR-V as an intermediate format.

**Hardware validation pending.** Source translation and portable tests do not establish Metal compilation, image parity or speed.

## Build and smoke test

From the repository root on Apple Silicon, use macOS 15+, Xcode with the Metal compiler, Python 3.9+, glslang, SPIRV-Tools and SPIRV-Cross. The smoke test has no Blood dependency.

```sh
brew install glslang spirv-tools spirv-cross
bash metal/compila.sh
```

The script generates MSL in `salida/metal`, builds the host and nine runtime libraries, then renders a fixed triangle twice. It checks the emitted light, sky, vertical orientation, finite values, PNG signature and byte-for-byte repeatability of the linear PFM. The off-center samples distinguish a transformed triangle from a miss. The test uses no external assets.

To build the scene exporter, put Blood 0.0.19 on PATH. It uses the repository lockfile. The script compiles a temporary copy of the package with the POSIX memory functions enabled on macOS. It adds entry points for private film setup only in that copy.

```sh
blood pkg fetch
bash metal/prueba_exporta.sh
python3 metal/imagen.py ventana salida/ventana --ancho 256 --muestras 8
python3 metal/imagen.py feria salida/feria --fotograma 128 --ancho 512 --muestras 4 --trozos 4
```

`imagen.py` accepts the thirteen names from `cortos.ruidos`, `feria`, `vela` or a local GLB. A GLB uses its camera when present. Output is a bottom-up, linear RGB PFM at tracing resolution plus a graded sRGB PNG at output resolution. The PNG runs Retina's bloom, AgX, vignette, grain and downsampling passes. Use `--repeticiones 3` to repeat the Metal run on identical inputs. The host reports initial acceleration build time, exposure wall time and GPU dispatch time in milliseconds. Exposure includes later pose loads and rebuilds. Timings exclude export, grading and image writing.

Each shutter step normally gets a separate scene snapshot, with new transforms, materials, lights and posed vertices. The renderer retains accumulation and sampling tables between steps. Temporary disk use scales with scene size times step count. Use `--fija` to reuse the center pose and its acceleration structures for all steps. The camera can still move inside the shutter.

### Controls

`--muestras` counts samples per step. `--trozos` defaults to one. Other optional controls use environment variables.

| Variable | Effect |
| --- | --- |
| METAL_ALTO, METAL_SEMILLA | Output height and seed |
| METAL_DETALLE | Trace at 1 to 4 times the width and height |
| METAL_CRISTAL, METAL_REPARTO | Glass and adaptive sampling multipliers from 1 to 16 |
| METAL_GUIA, METAL_RULETA | Set to 1 for guiding or learned roulette with at least four steps |
| METAL_CACHE | Set to 16 for a light cache with at least two steps |
| METAL_CAUSTICAS | Photons per step for solid glass, up to 4194240 |
| METAL_EXACTO | Set to 1 for Retina's exact tracing mode |

```sh
METAL_GUIA=1 METAL_RULETA=1 METAL_REPARTO=4 METAL_CAUSTICAS=163840 \
  python3 metal/imagen.py gotas salida/gotas --trozos 8 --muestras 4
python3 metal/compara.py referencia.pfm salida/gotas.pfm
```

Compare the same frame, seed, shutter, direct texture filtering, hair geometry, sample count and resolution with denoising disabled. The comparator reports linear channel RMSE and maximum absolute error. It does not decide whether images match. Use multiple seeds and a high-sample reference to assess noise. Compare performance only on the same hardware.

## Portable checks

```sh
bash metal/compila.sh --portable
blood pkg fetch
bash metal/prueba_exporta.sh
```

The first command runs C++17 layout, relocation, malformed-input, sampling and grading schedule tests. It validates SPIR-V and generates 13 MSL variants. The second script builds the exporter and loads all noise scenes, the Fair and Vela. It also checks deterministic export, four ordered shutter steps and a photon scene. These checks work on Linux without a GPU.

## Boundaries

- The Metal-only build copy binds the acceleration structure explicitly and uses the direct texture path. A bit test replaces an equivalent GLSL specialization expression that some glslang versions miscompile. Generated shaders check their argument indices and struct sizes. Original GLSL remains the source of the sampling, material and lighting code.
- RTM1 is a temporary, little-endian memory image of the matching build. Its first 64 bytes describe the tables. The next 336 bytes match `Toma` in `shaders/comun.glsl`. The host checks ranges, mesh indices and sample settings, then relocates byte offsets to Metal GPU addresses. Only use trusted, locally generated snapshots. Embedded texture and shader data are not validated as a file interchange format.
- Hair uses Retina's triangle tube fallback. Poses are baked on the CPU. There is no native swept-curve path, Vulkan image sampler, SER, interleaved hair shutter, temporal stabilization, OIDN, live session or video integration. Incompatible feature masks across shutter steps stop the render. The exporter currently exposes selected controls and films.
- Other compute shaders translate for checking but the host does not dispatch skinning, motion vectors or temporal stabilization. No Apple hardware results or Fair performance claims are available yet.
