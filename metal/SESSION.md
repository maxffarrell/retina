# Metal live sessions

Build the Metal host and use Blood 0.0.19 to prepare a separate session launcher. The existing Vulkan executables and Node client stay unchanged.

```sh
bash metal/compila.sh
blood pkg fetch
python3 metal/exporta.py salida/metal/exporta --sesion
node herramientas/retina.mjs open metal width=256 exe=salida/metal/sesion vela
node herramientas/retina.mjs list session=metal
node herramientas/retina.mjs look session=metal material=wax
node herramientas/retina.mjs set session=metal material.wax.roughness=0.2
node herramientas/retina.mjs render session=metal frame=30 object=candle out=vela.png
node herramientas/retina.mjs save session=metal frame=30 out=vela.rtmcache
node herramientas/retina.mjs set session=metal grade.exposure=1.5
node herramientas/retina.mjs load session=metal frame=30 from=vela.rtmcache
node herramientas/retina.mjs strip session=metal frame=30 count=3 out=tira.png
node herramientas/retina.mjs undo session=metal
node herramientas/retina.mjs close session=metal
```

The name after `open` is the session name. The last positional argument selects the film, noise scene or GLB. The default width is 512. The launcher reads `METAL_MUESTRAS` (default 4), `METAL_TROZOS` (default 1) and the export controls in [README.md](README.md). The JSON commands can override samples, steps and glass samples. Draft quality uses four steps with two samples each. Both test and final use the session settings. Set `stabilize=1` explicitly for the temporal pass, which requires OIDN. The optional `previos` adds neighbors before denoising. The combined radius cannot exceed four.

The scene stays loaded in Blood. Edits are applied after animation at every shutter step. The Metal process rebuilds GPU state on each fresh render. Object and region selections crop the full result, so indirect effects stay current but cropping saves no tracing time. The session remembers up to twelve linear frames on disk and up to twelve graded images in memory for comparisons. A grade-only edit reuses the linear frame and runs the Metal grading pass again. A new strip includes the project's flicker measurements. The existing Node client handles the ten-minute idle timeout.

Save writes the most recent cached linear frame for that number. Load checks the version, sampling settings and current scene before regrading. The Metal cache stores a PFM and metadata in a ZIP file. It is separate from Vulkan's multi-plane `.crudo` format. The launcher creates transient snapshots for all poses and temporal neighbors. Large shutter counts can require substantial disk space.

## Portable protocol test

```sh
python3 metal/exporta.py salida/metal/exporta --sesion
python3 metal/sesion_test.py
```

This uses the real Blood exporter with a temporary stand-in for the GPU process. It checks atomic edits, region zoom, cache reuse and invalidation, save/load, strips, shutter poses and neighbor exports. It exercises JSON lines directly. The Node socket and actual Metal rendering require separate runtime tests.

For a direct session without a socket, pass Spanish JSON lines on standard input.

```sh
printf '%s\n' '{"orden":"lista"}' '{"orden":"mira","material":"cera"}' '{"orden":"sal"}' | salida/metal/sesion 128 vela
```
