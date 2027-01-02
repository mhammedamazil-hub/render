# render

## Two Earths — photorealistic Blender sequence (SheepIt-ready)

`two_earths/` contains the complete, rebuilt scene from `work.zip` (Google Drive):

| File | What |
|---|---|
| `two_earths/two_earths_cinematic.blend` | The scene: 1920×1080, Cycles CPU, 96 samples adaptive + OIDN, PNG frames 1–1344 @ 24 fps, motion blur, all paths relative |
| `two_earths/earth_incursion_sheepit.zip` | SheepIt upload (85 MB, generated locally — rebuild anytime with `python3 two_earths/scripts/package.py`): blend at zip root + `assets/` |
| `two_earths/renders/test_frames/` | QC stills (frames 292 / 577 / 696) rendered from the final blend |
| `two_earths/scripts/` | Original build workflow (`main.py` + modules) plus the sandbox rebuild helpers (see `two_earths/README.md` → "Rebuild notes") |

**To render on SheepIt:** upload `earth_incursion_sheepit.zip` at
<https://www.sheepit-renderfarm.com> (blend at the zip root; frames 1–1344 are
already set in the file). Test-render a few frames first (1, 292, 577, 696, 1180).

**GitHub workflow:** `.github/workflows/sheepit-render.yml` runs SheepIt *client*
nodes (4 workers × 5 h) to earn render points — it does not render this scene;
scene upload is the separate step above. Dispatch it manually from the Actions
tab only if you want to run client nodes.

Assets that couldn't be fetched in the sandbox (Poly Haven CC0 scans/models,
RVM-matted performer) were regenerated procedurally / with MediaPipe — details
and how to swap the real files back in are in `two_earths/README.md`.
