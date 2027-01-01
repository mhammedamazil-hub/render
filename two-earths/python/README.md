# TWO EARTHS: PLANETARY INCURSION

Blender **5.2.6 LTS** · Cycles · 24 fps · 1344 frames (56 s) · 1920×1080.
The full animation has **not** been rendered. `renders/` holds QC frames only (640×360 / 8 samples; reference frame 960×540 / 16).

## Rendering on SheepIt
1. Upload `earth_incursion_sheepit.zip` (`two_earths_cinematic.blend` is at its root).
2. Blender 5.2, Cycles, **CPU or GPU**, frames 1–1344, PNG output. Already saved in the file: 1920×1080, 96 samples,
   adaptive threshold 0.015, OpenImageDenoise, motion blur 0.4, transparent bounces 40.
3. Peak RAM measured here was about **1.8 GB** at 640–960 px; 1080p will need more (not measured). Prefer machines with 4 GB+ free.
4. Render a few test frames first (1, 292, 577, 696, 1180). No scripts, drivers, add-ons or simulation caches are needed:
   all motion is keyframed, so frames are independent.

## Timeline
| Frames | Shot |
|---|---|
| 1–288 | Two Earths, horizontal; forward travel with a 90° physical roll into the upper/lower composition |
| 289–456 | Reference composition, then the worlds close; dust and falling rock |
| 457–576 | Push to the crest of the right-hand mountain |
| 577–720 | **6 s live action**, source 0.00–6.00 s at true speed, camera locked |
| 721–752 | Source 6.00–7.33 s overlaps the start of the pullback (last frame then held) |
| 721–936 | Retrace through the valley and out to orbit |
| 937–1055 | Both Earths, final approach |
| 1056–1344 | Impact and break-up |

Between 490 and 576 the performer is a still of the first footage frame.

## Rebuild / edit
    python scripts/segmentation.py --model rvm_mobilenetv3_fp32.onnx   # github.com/PeterL1n/RobustVideoMatting releases v1.0.0
    python scripts/tracking.py && python scripts/rotoscoping.py         # needs numpy, opencv, onnxruntime
    blender -b --factory-startup --python main.py
    blender -b two_earths_cinematic.blend --python render_tests.py -- --out renders --frames 292:x.png

`scripts/`: `config` (scale, timing) · `reference_reconstruction` (your photo's skylines as depth polylines) ·
`terrain_generation`, `mountain_landscapes` · `planetary_materials` · `atmosphere` · `particles` · `compositing` ·
`lighting` · `camera_animation` · `destruction` · `segmentation`, `rotoscoping`, `tracking`.
1 unit = 1 km; both planets have radius 6371 km. `camera_track.csv` lists camera and planet gap per frame.

## Footage and sources
- Only the two MP4s in `mhammedamazil-hub/Things` were read, to identify the right one. `ef2ccc18-…mp4`
  (7.35 s, 360×640, 29.92 fps) is the performance and is `assets/original_footage.mp4`.
  `assets/20261230_181547.mp4` is an empty courtyard: inspected, deleted, unused. Nothing else was opened.
- All geometry and materials are procedural. No image textures, downloaded models or photo projection.
- Footage processing: matting, edge clean-up, 2× Lanczos upscale, sharpening, exposure/colour grade, subtle rim light.
  No part of the performer is generated or repainted.

## Skills
No `blender-skills` skill, or any other agent skill, was available in the build environment (`/usr/bin/skill` there is
the Linux process utility). None was used or claimed.

## Build machine
2 CPU cores, 2 GB RAM (about 1.8 GB process cap), no GPU, Debian 12. Blender 5.2.6 (Python 3.13); system Python 3.11.

## Known limitations (what is not yet at film quality)
- **Terrain realism:** reads as good CG, not a photograph. Foreground meadows are too smooth, trees are simple
  low-poly conifers, and there is no erosion simulation or rock strata geometry.
- **Reference match:** skylines and layout are close. The inverted range is busier, with less of the photo's large snowfields.
  Steep faces there and on the hanging massif show vertical smearing.
- **Performer:** source is 360×640, dim and soft, so he looks softer and darker than the CG. Hair/hand edges are soft.
  Cast shadow is weak; a contact shadow carries the grounding. The footage has no sun, so lighting match is approximate.
- **Hand contact** is forced perspective: the massif is 1.4 km away. Its height follows the top of his matte.
- **"Curved" incoming Earth:** from the surface it reads as a hanging landscape, not a visible curve.
- **Cheats:** one sun per world (light linking); aerial haze is shader-based, not volumetric; clouds and dust are soft
  geometry puffs; intact planets swap to pre-fractured shards at frame 1056 (clouds linger 34 frames).
- **Destruction** is keyframed, not a rigid-body or fluid simulation. Shards are fairly uniform and do not deform.
- **Planet gap** is a few km from the reference shot onward, so from orbit the Earths look nearly touching during the reveal.
- Motion between test frames has not been watched as video; check for flicker or popping with a low-res pass.
