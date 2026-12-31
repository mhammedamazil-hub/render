# Armor landing / walk / take-off: Blender 5.3 VFX shot

`iron_man_vfx.blend` is a self-contained, editable shot built on your footage
(1080×1920, 30 fps, 152 frames). Built and tested with **Blender 5.3.1**.

## Open and render

1. Install Blender 5.3.x and open `iron_man_vfx.blend`. Textures, the footage, the audio and the
   environment map are packed. The Movie Clip Editor uses `assets/footage.mp4` (relative path),
   so keep the folder structure.
2. Optional but recommended: *Preferences → System → Cycles Render Devices*, choose your GPU, then
   set *Render Properties → Device* to GPU.
3. **Render → Render Animation** (Ctrl+F12). Output: `render/iron_man_vfx_*.mp4` (H.264).
   Command line: `blender -b iron_man_vfx.blend -a`
4. Audio: the compositor writes picture only. To add the original sound afterwards:
   `ffmpeg -i render/<file>.mp4 -i assets/footage_audio.wav -c:v copy -c:a aac -shortest final.mp4`

Quality settings: Cycles, 96 adaptive samples, OpenImageDenoise, motion blur (shutter 0.45),
`Standard` view transform so the footage is not re-graded.

## Timeline

| Frames | NLA strip / marker | Action |
|---|---|---|
| 1–16 | A_Descent | Drop from above with braking thrusters; legs prepare |
| 17–22 | B_Impact | Contact, compression, cracks, debris, dust |
| 23–36 | B_Landing_Hold | Left knee down, right knee ~90°, both hands on the right knee |
| 37–57 | C_GetUp | Hands leave knee, torso rises, weight shifts over the planted foot |
| 58–63 | C_Walk | Walking |
| 64–104 | C_Walk_Comm_LookAround | Right hand to helmet (64–113); head looks right, left, forward (70–107) |
| 105–111 | C_Walk_Stop | Last steps |
| 112–125 | D_Flight_Prep | Stance, arms down, repulsors charge |
| 126–137 | D_Takeoff | Lift-off, second crack, dust blast, ground light |
| 138–152 | D_Departure | Climbs away, pitching into flight |

## Scene layout

- **Character**: `Armor_Rig` and six meshes. The supplied geometry and skin weights are unchanged,
  uniformly scaled to 1.93 m. Controls are in the *Controls* bone collection:
  `CTRL_foot/hand/knee/elbow .L/.R`. Legs and arms use 2-bone IK with calibrated pole angles.
  Feet and hands copy their control's rotation. Spine, neck, head, fingers, toes and hips are keyed
  directly. Keys are dense (one per frame), so edit with an additive NLA layer, or re-run the
  scripts after changing the pose functions in `scripts/animation.py`.
- **Camera_and_Tracking**: `SolvedCamera` (keyed every frame) and the tracked point clouds. The
  clip `Footage_Tracked` holds 300 tracks, which you can see in the Movie Clip Editor.
- **Environment_Holdouts**: wall, pillar, gate and foreground-ledge proxies.
- **FX_GroundDamage / FX_Debris / FX_Dust / FX_Thrusters**: ordinary keyframed geometry and
  lights, with no simulation cache to bake.
- **Lighting**: environment stitched from your footage, a soft sun and a ground shadow catcher.
- Compositor node group `VFX_Composite`. All scripts are also embedded as Text blocks.

## Camera tracking

`scripts/camera_tracking.py` produced `assets/tracking_data.npz` and `.json`: 2,100 KLT feature
tracks, then a bundle adjustment with a ground-plane constraint.

- Solved focal length: 1557 px (about 29 mm on a 36 mm-high sensor).
- Median reprojection error: 0.86 px in the solve, 0.89 px through the Blender camera.
- Scale comes from an **assumed** camera height of 1.5 m. One video can't measure absolute scale.

**Blender's own libmv solver was tried and rejected.** It reconstructed only 49 of 152 cameras,
with a 253 px average error, because the shot is mostly a pan with very little parallax. The tracks
are still in the clip. Pressing *Solve Camera* there will **not** reproduce the camera in the scene.

## Quality assurance

`test/test_frame.png` is the single test frame (frame 27), rendered at full resolution on a
2-core CPU with 2 GB RAM: 40 samples, 256 px tiles, textures capped at 1024 px (`--lowmem`).
The saved file uses full settings. `test/qa_report.txt` has the all-frame technical checks
(regenerate with `scripts/verify_scene.py`).

## Limitations

- **Only one frame has been rendered.** The other frames were checked numerically and with skeleton
  overlays on the footage, not visually. Dust, thrusters, take-off effects and the departure have
  not been seen rendered. Preview a few frames (about 45, 84, 127, 134, 148) before a full render.
- **Models:** `drive-file-2` (the red/gold armor) is used. `drive-file-1` turned out to be a
  Doctor Doom model, so it is not used.
- **Dust** is animated camera-facing sprites, not a volumetric simulation.
- **Cracks and crater** are decals with loose chips. The paving geometry is not actually cut.
- **Repulsor light on the ground** is an additive glow decal plus point lights, because a shadow
  catcher does not show added light well.
- **Timing is tight.** The clip is about 5 s, so the walk is short and brisk.
- **Framing** near frames 50–66 is close to the top of the picture while he stands up.
- The first frame of the footage is heavily motion-blurred, so its camera pose is extrapolated.

## Rebuild from scripts (optional)

See `requirements.txt`. From `python/`:

```
export VFX_PYLIBS=$PWD/pylibs
blender -b --factory-startup --python scripts/camera_tracking.py
blender -b --factory-startup --python scripts/setup_scene.py
blender -b iron_man_vfx.blend --python scripts/verify_scene.py
```

Rights: the armor model and character design belong to their respective owners. Check that you
have permission before publishing renders.
