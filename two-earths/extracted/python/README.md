# TWO EARTHS — Blender 5.2 VFX pipeline

Two giant Earths close on each other → the camera dives into one → your footage,
holding two miniature Earths → pull back out → the giants collide.

## Status — read this first

**These scripts were written but not executed.** The environment they were
authored in had no Blender, no Python runtime, no git, no FFmpeg and no access
to `/mnt/data/1000010751.mp4`. That means, plainly:

| Asked for | State |
|---|---|
| Python pipeline (`main.py` + `scripts/`) | Written, complete, **untested** |
| `two_earths_cinematic.blend` | **Not included** — `main.py` builds and saves it on your machine |
| QC test frames in `renders/` | **None rendered** — `--qc` renders them on your machine |
| Footage analysis | **Not done** — `footage_analysis.py` does it on your machine |
| Iterative look development | **Not done** — the loop is described below; it needs real renders |
| "Skills" discovery | Nothing was discovered or used; no such tooling was reachable |

What was actually checked: the repository's public file listing (root
`ef2ccc18-…mp4`, `assets/20261230_181547.mp4`, two untyped files
`assets/drive-file-1` and `-2`, three `.glb` files, four zips, no `python/`
folder; no file contents were opened), the official Blender 5.0 / 5.1 / 5.2
release notes for API changes, and the texture source URLs. The code targets the 5.x API (compositor node groups,
layered Actions, options-as-sockets, `media_type`). Blender 5.3 was not checked.

Expect to fix a few errors on first run. Every build stage is isolated: one
failing stage is reported and the rest still build, so you see exactly where.

## Install and run

```bash
git clone https://github.com/mhammedamazil-hub/Things.git
# copy this python/ folder into Things/
cd Things/python

pip install -r requirements.txt                 # system Python: OpenCV, NumPy, MediaPipe
python3 scripts/download_textures.py            # 8k Earth maps -> assets/textures/
python3 scripts/footage_analysis.py --footage /mnt/data/1000010751.mp4
#   -> read assets/generated_assets/analysis_report.md and look at the mattes

blender -b -P main.py -- --quality preview      # builds + saves two_earths_cinematic.blend
blender -b -P main.py -- --quality preview --qc # same, then renders the QC stills
```

Single QC frames from the saved project (fast iteration):

```bash
blender -b two_earths_cinematic.blend -P scripts/qc_render.py -- --ids 5,6,7 --res 50 --samples 64
```

When the stills hold up: `blender -b -P main.py -- --quality final --bake`, open
the `.blend`, and render the animation yourself (frames go to `renders/final/`).
Nothing in this project renders the full animation for you.

Optional flags: `--footage PATH`, `--analyze` (runs the analysis first),
`--pack` (embed images in the .blend), `--bake` (particle caches to disk).
Optional super-resolution: `footage_analysis.py --upscale` if
`realesrgan-ncnn-vulkan` is on your PATH (plain SR, no face restoration).

## The eleven QC frames

| # | Beat | Folder |
|---|---|---|
| 1 | First Earth approaching | `renders/scene_01` |
| 2 | Both Earths close | `renders/scene_01` |
| 3 | Zoom into the Earth | `renders/scene_02` |
| 4 | Transition into the footage | `renders/scene_02` |
| 5 | Holding the first Earth (full-res crop) | `renders/scene_03` |
| 6 | Holding both Earths | `renders/scene_03` |
| 7 | Hand / planet integration (full-res crop) | `renders/scene_03` |
| 8 | Zoom-out transition | `renders/scene_04` |
| 9 | Two Earths approaching again | `renders/scene_04` |
| 10 | Final collision | `renders/scene_04` |
| 11 | Collision aftermath | `renders/scene_04` |

## Look-development loop (what to check, which knob to turn)

All knobs are in `scripts/config.py`. Change, rebuild, re-render the one frame.

| If you see… | Adjust |
|---|---|
| Earths too dark / clipped clouds | `SUN_STRENGTH` |
| Atmosphere invisible or cartoon-thick | `ATMO_EXAGGERATION` (1 = real scale) |
| Volume render too slow or noisy | `ATMO_MODE = "SHELL"`, or more samples |
| Miniatures the wrong size | `EARTH_RADIUS_M`, `PLATE_FOCAL_MM`, `PALM_REAL_M` |
| Miniatures off the hands | `EARTH_SCREEN_OFFSET_PALMS`, `EARTH_DEPTH_BIAS_M`, or the layout tool |
| Jittery miniatures | lower `TRACK_SMOOTH` / `DEPTH_SMOOTH` |
| Wrong fingers in front | `OCCLUSION_MATTE`, then draw fixes in mask `ROTO_Manual_Holdout` |
| CG sharper / cleaner than plate | `cg_soften_px` in `footage_meta.json`, grain factor in `compositing.py` |
| Light direction wrong on miniatures | move `LIVE_Key` / `LIVE_Rim` in the .blend |
| Shadow on your body in the wrong place | move or disable `CATCH_*` objects |
| Collision too slow / small | `SEP_FINAL`, `SC4_COLLISION_SECONDS`, FX keys in `simulations.py` |
| Transition reads as a fade | `VEIL_*_FRAMES`, `PLATE_PUSH_SCALE`, `DIVE_END_ALT` |

## Things that need your eyes (known weak points)

- **Finger occlusion is a heuristic.** `front_fingers` uses MediaPipe's relative
  depth to guess which fingers curl towards the lens. It will be wrong on some
  frames. The compositor already has a manual roto mask wired in for fixes.
- **Depth comes from apparent palm size** and assumes a 26 mm-equivalent lens.
  If your phone used another lens, set `PLATE_FOCAL_MM`.
- **Hand placement is inferred, not seen.** The Earth is centred on the grasp
  centroid. If your hands are posed differently, use the layout tool in
  `index.html` and export `manual_layout.json` into `assets/generated_assets/`.
- **Rotated phone video:** the analysis writes an upright PNG plate when the file
  carries rotation metadata, and the build uses that sequence.
- **Particles** (debris, embers) have no cache until you bake. Sequential
  rendering works; random single frames need `--bake` (creates a `blendcache_*`
  folder next to the .blend — keep it with the file). `qc_render.py` steps
  through the frames to compensate.
- **The dive** ends 60 km above the surface, just above the cloud shell; 8k maps
  go soft well before that. Motion blur and the veil are meant to cover it, and
  the veil is a 2D comp element, so judge QC frames 3 and 4 critically. For a
  longer look at the surface, use NASA 21600×10800 maps.
- **The collision is art-directed**, not an SPH hydrodynamics solve: analytic
  trajectories, contact-plane clipping, a travelling melt front, volumes and a
  particle simulation with force fields. Time is compressed about 200×.
- **View transform is Standard** on purpose so your plate is not re-tone-mapped.

## Layout

```
python/
├── main.py                      build + save (+ optional QC stills)
├── requirements.txt             system-Python deps for footage_analysis.py
├── scripts/
│   ├── config.py                every tunable, paths, timeline, QC frame list
│   ├── utils.py                 5.x-safe helpers (fcurves, sockets, stages)
│   ├── footage_analysis.py      SYSTEM Python: probe, mattes, hand tracks, grain
│   ├── download_textures.py     fetch the Earth maps
│   ├── earth_generation.py      Earth rigs (giants, miniatures), star dome
│   ├── materials.py             surface, clouds, Rayleigh/Mie volume, collision FX
│   ├── lighting.py              sun, impact flash, plate-matched rig
│   ├── camera_animation.py      space camera path, plate camera, markers, shake
│   ├── tracking.py              hand tracks -> 3D anchors, Movie Clip markers
│   ├── rotoscoping.py           plate, matte sequences, roto mask, shadow catchers
│   ├── particles.py             debris + embers, dust motes
│   ├── simulations.py           choreography, melt front, impact FX, force fields
│   ├── compositing.py           full comp graph and transitions
│   └── qc_render.py             single-frame QC renders
├── assets/textures/             downloaded maps
├── assets/generated_assets/     analysis output (meta, tracks, mattes, grain)
└── renders/scene_01 … scene_04  QC stills
```

Other repository assets (`eye_of_agamotto.glb`, the Iron Man models, the zips)
are not used by this project.

## Credits

Earth maps: Solar System Scope, CC BY 4.0, based on NASA Blue Marble imagery.
Keep that attribution wherever you publish the video.
