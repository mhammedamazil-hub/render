# TWO EARTHS — SheepIt render-farm upload

## Upload this zip as one SheepIt project

Upload `two_earths_sheepit.zip` (2,048 MB project limit — this package is ~70 MB).

Contents (keep this structure — the .blend uses relative paths):

```
two_earths_cinematic.blend          <- select this file on upload
ef2ccc18-ceda-49f1-8046-b1ed31d76e2d.mp4   <- the plate (360x640, 220 frames)
assets/textures/                    <- Earth day/night/clouds/normal/specular + star map
assets/generated_assets/            <- mattes/ (person, hands, fingers, front_fingers),
                                       grain/, footage_meta.json, hand_tracks.json,
                                       plate_env_blur.png, plate_reference.png,
                                       analysis_report.md
```

## Render settings baked into the .blend

- Blender 5.0 file (built with `bpy` 5.0.1; SheepIt carries a 5.0 binary).
  If you prefer, open it in Blender 5.2 locally and Save As — SheepIt also
  carries 5.2. The pipeline code targets the 5.x API either way.
- Cycles, 360x640 @ 100%, 128 samples (adaptive, denoised), Standard view
  transform, motion blur on, full compositor graph enabled.
- Frames 1-878 (29.3 s at the plate's 29.91667 fps; scene fps 30 with a
  1.00278 base to keep 29.97 timing exact).
- Particle caches (collision debris + embers) are **baked into the .blend**,
  so frames render correctly in any order on any machine.
- Timeline: SC1 space approach 1-239 · SC2 dive 240-299 · SC3 plate/hands
  300-519 · SC4 zoom-out + collision 520-878 (contact at frame 669).

## Splitting the animation across projects (recommended)

878 frames is a lot for one SheepIt project. SheepIt renders the scene's
frame range, so make chunk copies first: open the .blend, set
`frame_start`/`frame_end`, Save As a new name/path, re-zip with the same
folder structure, and upload each chunk as its own project, e.g.:

- part1: 1-240 (space approach + dive start)
- part2: 241-519 (dive + plate shot)
- part3: 520-878 (zoom-out + collision)

Keep the chunk .blend file name the same inside each zip if you can; the
embedded particle caches are per absolute frame, so any range works.

## Known limitations of THIS build (read before spending points)

- The plate in this package is the 360x640 proxy clip that was supplied.
  Output resolution follows the plate. For a full-quality final, re-run
  `scripts/footage_analysis.py` on your original phone footage (1080x1920
  class), rebuild with `main.py -- --quality farm --bake`, and consider
  `FINAL_RES_MULT = 2` in `scripts/config.py`.
- Hand tracking here comes from a Pose-wrist fallback
  (`scripts/pose_hand_tracks.py`): MediaPipe Hands found no palms in the
  360x640 plate, so the miniature Earths follow wrist positions with a
  grasp offset. Check QC frames 5-7 in `python/renders/scene_03/` and refine
  with the layout tool in `index.html` or the clip-editor tracks in the
  .blend before committing farm time to the plate section.
- Earth textures in this package are the 4k NASA-derived maps from the
  three.js repository (Solar System Scope was unreachable from the build
  machine), saved under the pipeline's expected filenames. Dropping real
  8k Solar System Scope maps in with the same names is a drop-in upgrade.
  Keep the CC BY 4.0 / NASA attribution in your video credits.
- The atmosphere is a true Cycles volume; collision frames are the most
  expensive. 128 samples at 360x640 is the farm compromise preset
  (`farm` in `scripts/config.py`); raise `samples` there and rebuild if
  you have points to spare.

Build notes / fixes applied while producing this file are in
`python/scripts/` — notably spherical UV generation in
`earth_generation.sphere_mesh` (Blender 5.0's `create_uvsphere` no longer
emits a UV layer) and the shadow-catcher body card depth in
`rotoscoping.py` (it must sit behind the hands, not between lens and hands).
