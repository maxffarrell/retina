# Metal live sessions

Build the Metal host and use Blood 0.0.23 to prepare a separate session launcher. The existing Vulkan executables and Node client stay unchanged.

```sh
bash metal/compila.sh
blood pkg fetch
python3 metal/exporta.py salida/metal/exporta --sesion
node herramientas/retina.mjs open metal width=256 exe=salida/metal/sesion vela
node herramientas/retina.mjs list session=metal
node herramientas/retina.mjs look session=metal material=wax
node herramientas/retina.mjs set session=metal material.wax.roughness=0.2
node herramientas/retina.mjs render session=metal frame=30 object=candle full=true out=vela.png
node herramientas/retina.mjs save session=metal frame=30 out=vela.crudo
node herramientas/retina.mjs set session=metal grade.exposure=1.5
node herramientas/retina.mjs load session=metal frame=30 from=vela.crudo
node herramientas/retina.mjs strip session=metal frame=30 count=3 out=tira.png
node herramientas/retina.mjs undo session=metal
node herramientas/retina.mjs close session=metal
```

The name after `open` is the session name. The last positional argument selects the film, noise scene or GLB. The default width is 512. The launcher reads `METAL_MUESTRAS` (default 4), `METAL_TROZOS` (default 1) and the export controls in [README.md](README.md). The JSON commands can override samples, steps and glass samples. Draft quality uses four steps with two samples each. Both test and final use the session settings. Set `stabilize=1` explicitly for the temporal pass, which requires OIDN. The optional `previos` adds neighbors before denoising. The combined radius cannot exceed four.

The scene stays loaded in Blood. Edits are applied after animation at every shutter step. The Metal process rebuilds GPU state on each fresh render. The session remembers up to twelve linear frames on disk and up to twelve graded images in memory for comparisons. A grade-only edit reuses the linear frame and runs the Metal grading pass again. A new strip includes the project's flicker measurements. The existing Node client handles the ten-minute idle timeout.

Object and region edits trace only the selected area plus a 24-pixel margin at tracing resolution. The region includes the old and new object positions across the temporal window. Adaptive sampling rounds outward to complete 2×2 blocks. Without reusable raw planes, the first two shutter steps cover the frame to supply context for denoising and bloom. Shorter renders then cover the full frame. With a cached frame, the exterior may still contain earlier shadows or reflections. Partial renders report `approximate: true`. Use `full=true` to refresh the frame before saving.

### Raw frames

Save uses Retina's CNDL v1 format and Blood's original codec, checksum and atomic writer. Each file contains the camera, grade, radiance, albedo and normals, plus motion for stabilized frames. The uncompressed payload takes 36 bytes per tracing pixel or 56 with motion. Zstd compression is enabled when it saves space. Set `comprime` to false in JSON for direct storage. The legacy `.rtmcache` extension selects a ZIP containing a graded-frame input PFM and metadata.

Load validates the current renderer and scene before installing raw planes. In a new session, match the original dimensions and sampling options. The JSON `recupera` command accepts `instantes`, `muestras`, `cristal`, `estabiliza` and `previos`. Missing temporal neighbors are traced. Each session keeps up to twelve sets of raw planes on disk and reuses matching frames between temporal windows. Temporary pose snapshots also consume disk space.

The live cache key includes the renderer binaries, so Metal and Vulkan captures cannot substitute for one another in an editable session. For a read-only comparison, extract the linear RGB plane from either backend. Supply the tracing width, tracing height and frame number to bound and verify the input. This example uses 512 × 214 at detail 1, frame 30.

```sh
salida/metal/exporta --extrae vela.crudo vela.pfm 512 214 30
```

## Portable protocol test

```sh
python3 metal/exporta.py salida/metal/exporta --sesion
python3 metal/sesion_test.py
```

This uses the real Blood exporter with a temporary stand-in for the GPU process. It checks atomic edits, region zoom, cache reuse and invalidation, direct and compressed CNDL round trips, corrupt input, PFM extraction, strips, shutter poses and neighbor exports. It exercises JSON lines directly. The Node socket and actual Metal rendering require separate runtime tests.

For a direct session without a socket, pass Spanish JSON lines on standard input.

```sh
printf '%s\n' '{"orden":"lista"}' '{"orden":"mira","material":"cera"}' '{"orden":"sal"}' | salida/metal/sesion 128 vela
```
