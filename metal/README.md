# Experimental Apple Silicon renderer

This is a separate executable. Existing films, builds, shaders and Vulkan defaults stay unchanged. The Metal path uses Metal compute, ray queries, GPU buffer addresses and bottom/top-level acceleration structures. It requires no Vulkan driver or MoltenVK. The shader build uses SPIR-V as an intermediate format.

**Hardware validation pending.** Source translation and portable tests do not establish Metal compilation, image parity or speed.

## Build and smoke test

From the repository root on Apple Silicon, use macOS 15+, Xcode with the Metal compiler, Python 3.9+, glslang, SPIRV-Tools and SPIRV-Cross. The smoke test has no Blood dependency.

```sh
brew install glslang spirv-tools spirv-cross
bash metal/compila.sh
```

The script generates MSL in `salida/metal`, builds the host and 19 runtime libraries, then renders a fixed triangle twice. It checks the emitted light, sky, vertical orientation, finite values, PNG signature and byte-for-byte repeatability of the linear PFM. The off-center samples distinguish a transformed triangle from a miss. It also compares the three linear planes, PFM and PNG byte for byte between batched and one-tile submissions. The test uses no external assets.

To build the scene exporter, put Blood 0.0.23 on PATH. It uses the repository lockfile. The script compiles a temporary copy of the package with the POSIX memory functions enabled on macOS. It adds entry points for private film setup only in that copy.

```sh
blood pkg fetch
bash metal/prueba_exporta.sh
python3 metal/imagen.py ventana salida/ventana --ancho 256 --muestras 8
python3 metal/imagen.py feria salida/feria --fotograma 128 --ancho 512 --muestras 4 --trozos 4
```

`imagen.py` accepts the thirteen names from `cortos.ruidos`, `feria`, `vela` or a local GLB. A GLB uses its camera when present. Output is a bottom-up, linear RGB PFM at tracing resolution plus a graded sRGB PNG at output resolution. The PNG runs Retina's bloom, AgX, vignette, grain and downsampling passes. Use `--repeticiones 3` to repeat the Metal run on identical inputs. The host reuses identical mesh geometry between shutter steps after skinning. If the instances and their transforms are unchanged as well, it also reuses the top-level structure. The host reports initial acceleration build time, exposure wall time and GPU dispatch time in milliseconds. Exposure includes later pose loads and rebuilds. Timings exclude export, grading and image writing. When tiles do not use adaptive queues or shared learning/cache, the host submits up to eight tile encoders together without changing per-tile work. Adaptive and feedback phases retain their synchronization.

Each shutter step normally gets a separate scene snapshot, with new transforms, materials, lights and posed vertices. The renderer retains accumulation and sampling tables between steps. Temporary disk use scales with scene size times step count. Use `--fija` to reuse the center pose and its acceleration structures for all steps. The camera can still move inside the shutter.

### Animation, denoising and live editing

```sh
python3 metal/imagen.py rapido salida/secuencia --fotograma 0 --hasta 6 --trozos 4 --video salida/rapido.mp4
python3 metal/imagen.py vela salida/vela --fotograma 30 --limpiar --estabiliza 2 --previos 1
```

The first command writes numbered PFM/PNG pairs and uses FFmpeg for 24 fps H.264 when requested. It refuses to overwrite the video. The second needs an Open Image Denoise 2 build with Metal enabled. Set `METAL_OIDN` to the full dylib path if the library is outside the loader search path and Homebrew prefix. The denoiser shares the Metal command queue and image buffer. With cleaning enabled, the PFM contains the filtered result.

`--estabiliza` enables cleaning and combines that many neighbors on each side after denoising. `--previos` adds neighbors before denoising. Stabilization is off by default. With stabilization enabled, the CLI follows Retina's automatic choice of one pre-denoising neighbor per side in normal mode and zero in exact mode. The combined radius cannot exceed four. Pass `--previos 0` to disable the first stage. The exporter samples the neighboring poses at the same shutter phase, extrapolates across cuts and records shot IDs for the temporal pass. In a sequence, adjacent outputs reuse snapshots, unfiltered image planes and motion data in a temporary directory. Frames leave the cache as the window advances. Repetitions for timing still retrace each frame.

The [live session](SESSION.md) supports the existing Node client and JSON protocol. It retains a Blood scene and caches linear frames for regrading. The launcher runs a separate Metal process per render.

### Controls

`--muestras` counts samples per step. `--trozos` defaults to one. High sample counts use Retina’s equal-size batches, which can round the requested count up. For example, 257 samples at 1920 × 802 with adaptation off become 20 passes of 13. Other optional controls use environment variables.

| Variable | Effect |
| --- | --- |
| METAL_ALTO, METAL_SEMILLA, METAL_SEMILLA_FIJA | Output height, seed and whether to reuse the same seed across frames |
| METAL_FOTOS | 0 for direct filtering (default), 1 for Metal texture arrays with direct fallback, 2 to require arrays where applicable |
| METAL_CURVAS | 1 for linear round curves with spherical caps, 0 for triangle tubes (default) |
| METAL_ENTRELAZAR | 1 to let Retina detect fast motion at detail 2 and select two or four shutter phases |
| METAL_OBTURADOR | Shutter percentage, default 50 |
| METAL_FILTRO | 0 original, 1 box, 2 Gaussian, 3 Blackman-Harris |
| METAL_REBOTES, METAL_REBOTES_HUMO, METAL_BUSCA_CIELO | Bounce limits and sky importance sampling |
| METAL_DETALLE | Trace at 1 to 4 times the width and height |
| METAL_CRISTAL, METAL_REPARTO | Glass and adaptive sampling multipliers from 1 to 16 |
| METAL_GUIA, METAL_RULETA | Set to 1 for guiding or learned roulette with at least four steps |
| METAL_CACHE | Light cache cell size in pixels, for example 16. Requires at least two steps. Zero disables it |
| METAL_REUTILIZAR | Set to 0 to rebuild all acceleration structures at each pose |
| METAL_AGRUPAR_LOSAS, METAL_ENVIOS | Set the former to 0 for one tracer submission per tile (diagnostic baseline); set the latter to print the tracer submission count |
| METAL_TOPE, METAL_FALLO, METAL_ANCHO_FILTRO | Bounced light limit, adaptive error target and pixel filter width. Defaults are 100, 0.03 and 1.5 |
| METAL_CAUSTICAS | Photons per step for solid glass, up to 4194240 |
| METAL_EXACTO | Set to 1 for Retina's exact tracing mode. With cleaning enabled and roulette disabled, this also runs both isolated highlight passes before denoising |

```sh
METAL_GUIA=1 METAL_RULETA=1 METAL_REPARTO=4 METAL_CAUSTICAS=163840 \
  python3 metal/imagen.py gotas salida/gotas --trozos 8 --muestras 4
python3 metal/compara.py referencia.pfm salida/gotas.pfm
```

A [live session](SESSION.md) saves and restores Retina CNDL captures with direct or Zstd storage. Metal and Vulkan validate different renderer keys. To extract a reference from either backend without loading it as editable state, supply the tracing dimensions and frame number.

```sh
salida/metal/exporta --extrae f30.crudo referencia.pfm 512 214 30
```

Compare the same frame, seed, shutter, direct texture filtering, hair geometry, sample count and resolution with denoising disabled. The comparator reports linear channel RMSE and maximum absolute error. It does not decide whether images match. Use multiple seeds and a high-sample reference to assess noise. Compare performance only on the same hardware.

## Portable checks

```sh
bash metal/compila.sh --portable
blood pkg fetch
bash metal/prueba_exporta.sh
```

The portable build runs C++17 tests for layout, relocation, error handling, scheduling, texture storage, camera cuts, denoiser calls and PFM loading. It validates SPIR-V and generates 19 MSL variants. The export tests cover all 13 noise scenes, the Fair, Vela, a generated textured GLB, animated poses, high sample counts and a photon scene. A stand-in GPU executable tests the live protocol. No GPU is required for these checks.

## Mac validation

After the native build and exporter checks, run the hardware tests from the repository root.

```sh
python3 metal/prueba_mac.py --feria --oidn
```

Omit `--oidn` if Open Image Denoise is unavailable. The suite exercises native textures, both hair paths, caustics, adaptive sampling, interleaved shutter and deformed meshes. The optional tests cover isolated highlights, both temporal cleaning orders and a sequence compared to an independently traced frame. `--feria` runs each of the seven Fair centers four times at width 512, four shutter steps, four samples per step and no denoising. The CSV at `salida/metal/pruebas/tiempos.csv` reports the median of runs 2–4 for each timing and the full wall time including export and all four runs. Each run opens a new process. Supply `--referencias DIR` with matching linear PFM files named `ojos.pfm`, `cristal.pfm`, `pelo.pfm`, `piel.pfm`, `texturas.pfm`, `humo.pfm` and `todo.pfm` to print errors. These diagnostics complement the upstream Fair benchmark.

## Paired Vulkan and Metal checks

Use the same source revision on both systems, with the Vulkan Fair executable and shaders built on one and the Metal host and exporter on the other. Run each command from the repository root with a fresh output directory. The comparison command needs NumPy and Pillow and reads both directories.

```sh
python3 metal/paridad.py vulkan salida/feria-vk
python3 metal/paridad.py metal salida/feria-metal
python3 metal/paridad.py compara salida/feria-vk salida/feria-metal
```

Run `python3 metal/prueba_paridad.py` to verify the comparison with synthetic frames, including a known brightness pulse and mismatched inputs.

The two runs trace five consecutive frames around each of seven shot centers at width 512, four shutter steps, four samples per step, glass multiplier eight and seed zero. They use guiding, roulette, automatic texture selection and a 16-pixel cache. Vulkan uses its compute path and selects the hair representation on the device. If it uses swept spheres, add `--curvas` to both commands to record that choice and enable curves on Metal. The script cannot detect that device choice. Add `--limpiar --radio 3` on both systems for stabilized output. Use `--semilla` to repeat with another seed.

Each run records logs, wall time per five-frame strip, shared source and settings, and PNG checksums in the output directory. The comparison rejects differing settings, mismatched sources and modified images. It reports mean absolute RGB error and the 99.9th percentile at the center, mean and worst frame-average errors over the strip, and each renderer's flicker using the second difference from `benchmark/feria.py`. Units are 8-bit display values. Different GPUs and process lifetimes make the wall times unsuitable for a backend speed ratio. These metrics have no built-in pass threshold.

### Linear reference and raw frames

The cross-check uses the project scene in `motor.comprueba_guardado`. It has animated bones, an alpha cutout, camera motion and an emitter. It renders frame 5 at 259 × 109 with three shutter steps, two samples each and no denoising. After the exporter tests, run the first command with Vulkan and the compiled shaders. Copy the new output directory to the Mac for the last command. The middle command only needs the exporter and the reference files.

```sh
python3 metal/prueba_cruce.py vulkan salida/cruce-vulkan
python3 metal/prueba_cruce.py verifica salida/cruce-vulkan
python3 metal/prueba_cruce.py metal salida/cruce-vulkan
```

The Vulkan run saves the native PFM, PNG and two CNDL files. Verification requires both extracted linear images to match the original PFM byte for byte. The Metal run generates its own snapshots from the same scene, checks that geometry reuse preserves every output bit and reports the linear error against Vulkan. It builds the test entry point in a temporary copy of the Blood package.

## Boundaries

- Only the Metal build copy binds the acceleration structure explicitly, declares curve query support and specializes direct or array sampling. A bit test replaces an equivalent GLSL specialization expression that some glslang versions miscompile. Original GLSL remains the source of the sampling, skinning, lighting and image processing code.
- RTM1 is a little-endian memory image for one build. Its first 64 bytes describe the tables. The next 336 match `Toma` in `shaders/comun.glsl`. The unused acceleration address points to the shutter plan, texture table reference and skinning commands. Re-export with the matching executable after updates. Only use trusted local snapshots. Range checks do not validate all embedded shader data.
- The executable uses compute ray queries. It does not expose Vulkan ray-generation pipelines, SER or Vulkan driver caches. The exporter exposes selected controls and films. Material and lamp changes can select new pipeline variants between poses. Sampling buffers and the shutter schedule must remain compatible. GPU resources do not persist across separate host launches.
- Apple compiler acceptance, Metal validation, curve intersections, OIDN buffer sharing, image agreement, flicker and GPU timings still require Apple hardware. Running the portable tests alone establishes none of these.
