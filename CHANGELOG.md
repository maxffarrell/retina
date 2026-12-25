# Changelog

What changes for someone who uses Retina. The format is [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/). While the version starts with 0, a minor version (0.1 to 0.2) can change scenes, settings or files in a way that breaks yours. When that happens, it is listed here.

There is no version yet: the first one will be 0.1.0. The [`fair-glb`](https://github.com/BenGFly/retina/releases/tag/fair-glb) release only holds three example scenes.

## [Unreleased]

Everything since the first upload (`3a0cee8`, 23 December 2026). How much each thing gains, and what it costs, is in the [README](README.md#noise).

### Added

- An experimental [Apple Silicon Metal renderer](metal/README.md) with a separate build and executable.
- You can now [recreate the three shots in Blender, run Cycles and check both seed tables](benchmark/SHOTS.md). The Retina run will be reproducible when the CLI ships with 0.1.
- Fine fur: `detalle: 2` keeps strands thinner than a pixel. It more than doubles the memory. Off by default.
- Tracing through the Vulkan ray tracing pipeline, on cards that have it. It can reorder the rays (shader execution reordering) where the card does that.
- Neighbour frames can be merged before denoising too (`previos`).
- A light cache for rays that bounce on matte surfaces. It is an approximation. `cache: 0` turns it off.
- Caustics through solid glass and water, with photons: `causticas: 163840`. Off by default.
- An object can be hidden from the camera and still show in reflections and cast shadows (`en_camara: false`), or stop blocking direct light (`da_sombra: false`). Both are on by default and can change during the film, or in a live session.
- Images can be read the way Blender reads them (`Textura.texeles`): only the original picture, with color blended before it is turned into light, and with 16 or 32 bits per channel. With `exacto: true`, a normal map read that way is also lit as in Cycles. Nothing changes unless you ask for it.
- Lamps can follow the light settings of Blender: a disc that always faces the lit point, linear or constant falloff, smoothing up close, a limit of bounces, no shadow, no multiple importance, or visible to the camera. A glowing card can shine from one side only, or take its colors from the direction of the reflection or of the viewer. For these scenes, load the GPU programs with `Shaders.lee_para("shaders", e.luces_blender())`. The rest use the same programs as before.
- Window glass that reflects by angle and side, as a Fresnel node between Transparent and Glossy in Blender: `Material.reflejo_fresnel` is the color of the reflection. Without it, thin glass stays as it was.
- `Glb.abre_con_mapas` opens a GLB and ignores vertex colors in the materials you name, for exporters that bake them into an image.
- `exacto: true` turns every approximation off.
- GLB: lights and more materials are read, and a scene can be saved as GLB.
- Compiled GPU programs are kept on disk, so a scene opens faster the second time. `RETINA_CACHE_TUBERIAS=0` turns it off.
- Thirteen small scenes to measure noise, in [`src/cortos/ruidos`](src/cortos/ruidos).
- [`cortos.carga`](src/cortos/carga.blood) measures how long a GLB takes to open, and [`benchmark/carga.py`](benchmark/carga.py) compares two versions.
- Checks on every pull request, a pull request template and this file.
- `Render.cuenta` says how many submissions the last frame took to trace, and how long the longest one kept the graphics card busy, in milliseconds.
- `Render.avisos` warns about a camera angle under 2 degrees: `fov` is in degrees and `giro` in radians.

### Changed

- The automatic path now traces with plain rays, and reorders them only on cards that also announce linear swept spheres, which arrived with the RTX 50 series. On a cloud L4, the RTX 40 generation, reordering took 1.2 to 4.2 times as long. The picture is the same. `camino: .Ser` in `Ajustes` still turns reordering on.
- Heavy frames are traced in several short submissions instead of one per shutter step. Each one aims at half a second at most, because Windows resets the graphics driver when one takes about two. It applies above 2,097,152 samples per step (width × height × `muestras`). Splitting the picture does not change a single bit. When `muestras` is above 16, the samples also go in equal rounds. Brightness and noise stay the same, but some pixels change slightly, and raw frames saved before are traced again. If they cannot be shared out evenly, a few more are traced and `Render.avisos` says so: 257 become 260. Heavy frames take about 3 % longer.
- With `exacto: true`, Retina gives neighbouring frames less weight when a glossy surface moves or turns. This reduces smearing on highlights. It misses motion confined to the reflected object and skips shadow-casting glass with transmission above 0.5. Normal mode keeps the previous weights.
- Scenes open faster, above all GLB files with many meshes or large textures. On a cloud T4, opening Blender's Classroom again went from 2.6 to 0.6 seconds, and a chess set with 33 textures from 8.2 to 3.9. The pictures are identical. Compiled programs are 13 to 39 % larger.
- **Breaks films written in code:** `Render.nuevo`, `Glb.lee` and `Glb.abre` now need `std.tasks.Tasks`. In your `main`, change `provide { std.Unsafe }` to `provide { std.Unsafe, std.tasks.PoolTasks }`. If you call `Glb.lee` or `Glb.abre` outside that block, wrap the call and its `catch` in `provide { std.tasks.PoolTasks } { … }`. Your own functions that call any of these must add `std.tasks.Tasks` to their `needs`.
- Fast objects leave fewer repeated edges and their shadows follow them more closely.
- With `detalle: 2` and 2–15 shutter steps, fast fur and moving parts can use more poses with the same rays. When fur triggers the change, it applies only around the moving fur. Set `entrelazar: false` to turn it off.
- The limit for bright bounced light goes from 12 to 100, and bounces from 6 to 12. Reflections and light through glass are brighter, with some more grain of their own.
- Better choice of lamps when there are many.
- Glossy, varnished and layered surfaces have less noise with the same rays. With `exacto: true`, 7 to 8 % less error after denoising in the same time.
- With `exacto: true`, more light paths go on after two bounces. With the change above, 9 to 12 % less error in the same time, but the same samples take 12 % longer.
- With `exacto: true`, fewer stray dots after denoising. A path that finds a lot of light by chance leaves one bright pixel, and the denoiser kept some of them as if they were detail. When such a pixel stands alone, it is lowered before denoising. Groups of them, as in a caustic, are left as they are. Pictures with `limpiar: false` do not change, and neither does normal mode. `vuelca` and `guarda_crudo` give the light after this step, so in exact mode a frame saved with `limpiar` on does not open with it off.
- Smoke has less noise and is faster.
- Denoiser guides take less time.
- Textures are Vulkan images, filtered by the hardware.
- With `exacto: true`, a coat hides as much of what is under it as in Cycles, and it has its own bumps: `Material.mapa_normal_barniz` and `escala_normal_barniz`. A normal map read the way Blender reads it no longer moves the coat too. To keep that, put the same map in both. Coated surfaces come out about 1 % darker under an even sky.
- With `exacto: true`, light inside a material (`translucido`) follows Cycles 5.2: it bends when it goes in, and a color keeps its tone inside. These materials come out 3 % darker without bumps, and up to 8 % darker with strong bumps read the way Blender reads them.
- With `exacto: true`, rough plastic and glass follow Cycles more closely and small lamps cast exact shadows. `Render.nuevo` now defaults to zero neighbours before denoising in exact mode and one per side in normal mode. Explicit `previos` values still apply.
- The engine is split into small modules, listed in [AGENTS.md](AGENTS.md).
- The comparison with Cycles in the README measures both engines against the same reference. The first speed table did not, and is gone.
- Compiling Retina now needs Blood 0.0.23. The version before, 0.0.19, has no download for Windows. The [README](README.md#run-it) lists every step on Windows, and LLVM and the Vulkan SDK can now be installed in the usual place instead of in `.tools`. Blood's `math` package rounds a few operations differently: in 2 of our 19 test scenes, some pixels change by 1 level out of 255.

### Fixed

- Rooms of very rough metal filled with bright dots, and denoising removed them together with part of the light. A GLB saved without materials looks like that, because the default in that format is rough white metal. Such a room now takes longer to trace, because light that used to be cut short goes on to the last bounce. Metals with a roughness of 0.55 or less, and materials without metal, do not change.
- Large or offset triangles could cast shadows on themselves and leave dark bands in glass. On a tilted white floor two kilometres across, direct sunlight now gives the expected brightness of 1.00, up from 0.43.
- Smoke behind a lamp no longer dims the lamp in mirrors, metal and glass. Only the smoke and mist between the lamp and the surface count now. In our test scene the reflected lamp lost up to 73 % of its light.
- The sun seen through glass or in a reflection was too dim: the limit for bright bounced light (`tope`) also cut real glints. When `sol_en_cristal` makes the disc wide, that limit is now up to three times higher for the sun. In `cristal`, one of the thirteen noise scenes, error goes from 7.1 to 5.2. A few of its glints now come out too strong.
- Rough gold, copper and other colored metals were too bright and too pale, up to 20 % seen from the side. The light that bounces several times inside the surface now takes on the color of the metal each time, as in Cycles.
- Neighbouring frames could leave a faint trace of fur on the background after the fur moved away.
- When fur passes in front of the background and the light changes at the same moment, a flash from a neighbouring frame no longer stays on that background.
- A program that opened several renders kept the GPU memory of every one. Write `defer r.cierra()` after `Render.nuevo` to give it back. If the graphics card cannot be opened or the scene fails to load, nothing is kept.
- After waiting 20 seconds for the graphics card, Retina gave up and could free memory the card was still using. Now it lets the card finish before reporting the error, and the same render can try the frame again. If the card cannot be waited for at all, nothing is freed and the render stops with the first error.
- On a mesh with several materials, a face that the animation made see-through kept its shadow, and one that it turned into wax did not let light in. It happened when no material of that mesh was like that when the scene opened.
- The sun of a sky photo was lost.
- Bright dots next to lamps in view, left by merging neighbour frames before denoising.
- Changing only `semilla` on an open `Render` returned the picture of the previous seed. Now it traces again.
- With `detalle: 2`, dark bands grew along the edges of fur that moved fast in front of a plain sky. With extreme acceleration the error is 0.5 % higher.
- With `estabiliza`, single dots flashed for one frame along moving edges, above all in grass. Those pixels now follow the outline of whatever is in front. Thin moving edges leave a slightly stronger trail, and a frame takes up to 1.8 % longer. `exacto: true` is unchanged.
- With `estabiliza`, dark gaps next to sunlit slats, such as a window blind, came out grey, because merging neighbours let in light from the slats. In Blender's Classroom the extra light in the gaps goes from 10.0 to 2.7 levels out of 255, and along the slats from 15.2 to 9.7. A frame takes up to 0.5 ms longer at 1920 x 800 on an L4. It does not apply with `detalle: 2`, and `exacto: true` is unchanged.
- A live session (`herramientas/retina.mjs`) opened from a working copy inside another Retina folder takes turns on the graphics card with everything else there, and finds its tools. It used to look only in its own folder.
- The same frame could come out slightly different each time when the light cache was nearly full. The cache now grows with the picture and the samples: from 19 MB to 75 MB at 1920 x 1080 with `detalle: 2`, and to 302 MB at 4K.
- A seed (`semilla`) of 65536 or more stopped the program. Now every 32-bit seed works and gives its own noise. Smaller seeds give the same picture as before, byte for byte.
- A live session given a frame number over 32 bits traced another frame without saying so, and `strip` close to that limit closed the session. Now it answers with an error, and the last frame it accepts is 10,000,000. Asking for more samples per pixel than the tracer can count is also an error, not a crash.
- A matte material without metal (`ior: 1.0`, or no specular in a GLB) still reflected light at grazing angles unless `exacto` was on, so scenes full of matte surfaces came out too bright. Now it does not. Other materials do not change.
- A cut no longer leaves a mark on the frames next to it. When the shutter was still open as the next shot began, the last frame of a shot was smeared from one camera to the other. That happens with `obturador: 1.0`, or when a cut does not fall on a whole frame. With `estabiliza`, frames next to a cut also came out slightly different depending on the other shot, and different again if you went back to them. Now they are the same, byte for byte, whatever is on the other side. `toma` is what tells Retina that a new shot starts.

[Unreleased]: https://github.com/BenGFly/retina/compare/3a0cee8...main
