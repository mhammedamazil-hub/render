# Throne Room Confrontation: scripted Blender sequence

A 45 second (1080 frames at 24 fps) cinematic built entirely by Python in
**Blender 4.2 LTS**, using the two character models in `../assets`.

| File | Contents | Role in the scene |
|---|---|---|
| `assets/drive-file-1` | ZIP: glTF + textures, 130-bone `mixamorig` skeleton with cloak bones | Doctor Doom |
| `assets/drive-file-2` | ZIP: binary FBX + PBR maps, 65-bone `mixamorig` skeleton | Iron Man |

Neither model ships with animation. All motion is generated here. The originals
are only read; they are unpacked into `.cache/`.

## Run in Google Colab

Use **Runtime > Change runtime type > T4 GPU** (or better).
`render_on_colab.ipynb` in this folder contains these cells ready to run.

```bash
# 1. system packages
!apt-get -qq update && apt-get -qq install -y git-lfs libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libxkbcommon0 libsm6 ffmpeg

# 2. repository, including the real LFS files
!git lfs install
!git clone https://github.com/mhammedamazil-hub/Things
%cd Things
!git lfs pull
!ls -l assets          # expect about 66 MB and 166 MB, not ~130 byte pointers

# 3. Blender 4.2 LTS (ships its own Python; nothing to pip install)
!wget -q https://download.blender.org/release/Blender4.2/blender-4.2.9-linux-x64.tar.xz
!tar xf blender-4.2.9-linux-x64.tar.xz -C /content

# 4. check the scene, then look at a few full-quality stills
!/content/blender-4.2.9-linux-x64/blender -b --python-exit-code 1 -P python/main.py -- --verify --preset final --stills 90,188,476,690

# 5. full animation
!/content/blender-4.2.9-linux-x64/blender -b --python-exit-code 1 -P python/main.py -- --preset final --render-animation

# 6. encode
!ffmpeg -y -framerate 24 -i output/frames_final/frame_%04d.png -c:v libx264 -crf 17 -pix_fmt yuv420p output/sequence.mp4
```

### Long renders and disconnects
Rendering is **resumable**: finished frames are skipped. Send output to Drive so
it survives a runtime reset:

```python
from google.colab import drive; drive.mount('/content/drive')
```
then add `--output /content/drive/MyDrive/throne_render` to step 5 and use that
folder in step 6. You can also split the work with `--start 1 --end 240`.

To estimate total time, time one still from step 4 and multiply by 1080. The
scripts were not run on a GPU during development, so no Colab timing is claimed.
Use `--preset preview` first for a quick motion check.

If `git lfs pull` fails because of the repository's LFS bandwidth quota, put the
two files in `assets/` by hand (the Google Drive IDs are in
`.github/workflows/import.yml`).

## Options (after `--`)

| Flag | Meaning |
|---|---|
| `--preset test/preview/final` | 640x360 28 spp / 960x540 40 spp / 1920x1080 96 spp + motion blur |
| `--stills 90,476` | render single frames to `output/stills/` |
| `--render-animation --start N --end M` | render frames (skips existing; `--overwrite` to redo) |
| `--save-blend out/scene.blend` | save the editable scene with textures packed |
| `--verify` | automated checks; exits non-zero on failure |
| `--samples N`, `--resolution WxH` | override the preset |
| `--assets`, `--cache`, `--output` | folders (also `CGI_ASSETS`, `CGI_CACHE`, `CGI_OUTPUT`) |
| `--texture-size N` | max character texture size, default 2048, `0` = original |
| `--engine EEVEE` | optional and untested; needs working OpenGL/EGL. Cycles is the tested path |

Memory: rendering at 960x540 ran out of memory in a 2 GB development sandbox
once denoising and compositing started. A standard Colab GPU runtime has far more.

## Shot list

| Frames | Shot |
|---|---|
| 1-120 | Establishing push-in on Doom enthroned, sorcerous motes |
| 121-196 | Wall explodes (impact at 150); Iron Man punches through |
| 197-264 | Three-point landing, cracked floor, dust; he rises |
| 265-312 | Doom turns his gaze to the intruder |
| 313-384 | Two-shot arc: fist raised, a dismissive gesture from the throne |
| 385-480 | Doom stands and raises both hands; sorcery builds |
| 481-552 | Iron Man aims; repulsors charge |
| 553-648 | Both fire (560), streams collide (576) |
| 649-720 | Low-angle finale on the standoff |
| 721-1080 | Aftermath coda: the pull-out to a wide two-shot (dialogue: see `DIALOGUE.md`) |

## Modules

| Module | Responsibility |
|---|---|
| `main.py` | entry point and command line |
| `setup_scene.py` | builds everything in order |
| `config.py` | paths, timeline, staging, colours |
| `character_import.py` | unpack, identify, import, scale and repair both rigs |
| `character_rigging.py` | pose solver that works across different rest poses |
| `animation.py` | pose library and both performances |
| `environment.py` | floor, ashlar walls, columns, vaults, windows, dais, throne, braziers |
| `destruction.py` | breach wall physics, rubble, dust, landing impact |
| `effects.py` | Geometry Nodes library: bursts, sparks, swirls, beams, arcs |
| `doctor_doom_magic.py` / `ironman_repulsors.py` | the two energy styles and the collision |
| `materials.py` | procedural shaders and character texture hookup |
| `lighting.py`, `camera.py`, `compositing.py`, `render_settings.py` | look and output |
| `verify.py` | QA checks |

## Editing

Open the saved `.blend` in Blender: character motion is ordinary keyframes on
the bones and root empties, cameras are bound to timeline markers, and every
particle stream or beam is a Geometry Nodes modifier with keyframed inputs.

## Technical notes and limits

* **Destruction** is a deterministic gravity/bounce/spin integration baked to
  keyframes, not Blender's Bullet solver. Chunks do not collide with each other
  or with the characters.
* **Particles** are Geometry Nodes functions of scene time, so there are no
  caches to bake and frames can render in any order.
* **Posing:** there is no IK. Poses aim bones at directions, and each character
  root is placed so feet (or seated hips) meet their supports. Small foot drift
  is possible during transitions.
* **Cloak** is posed through its bone chains with a procedural wind term. It is
  not cloth simulation, so slight intersections with the throne can occur.
* **Rig repairs** (in memory only): Doom's eye bones and two unskinned eyeballs
  are re-attached to the head. Iron Man's FBX has no texture links, so the maps
  beside it are connected by script.
* The faces and masks are rigid; there is no facial or lip animation, and the
  sequence has no sound.

## Test renders

`../test_renders/` holds frames rendered on a CPU at 800x450, 24 samples, with
1024 px textures. The `final` preset is sharper and adds motion blur.

The character designs and names belong to their respective rights holders.
Check the licences of the source models before publishing the result.
