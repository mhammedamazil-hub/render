# render

## Iron Man vs Doctor Doom — Blender (bpy) project

The uploaded `ironmandoom.zip.md` was a ZIP archive with a `.md` extension.
It has been converted to `ironmandoom.zip` and unzipped into
[`iron-man-vs-doctor-doom/`](iron-man-vs-doctor-doom/README.md):

- `iron-man-vs-doctor-doom/python/` — 18 Blender Python scripts (3,261 lines,
  all syntax-checked) that build and render the 1080-frame (45 s) throne-room scene.
- `iron-man-vs-doctor-doom/assets/` — character models. The real files live
  in Google Drive (`victor-von-doom.zip` ~66 MB, `iron-man-mark-85-rigged.zip`
  ~166 MB); GitHub `mhammedamazil-hub/Things` holds only LFS pointers.
  See `assets/README.md` for the exact Drive IDs and download commands.
- `iron-man-vs-doctor-doom/test_renders/` — 6 reference stills.
- `iron-man-vs-doctor-doom/frontend/` — React/Vite render browser.

To run the scene, download the models into `assets/` (one command:
`python3 iron-man-vs-doctor-doom/assets/download_models.py`) and follow
`iron-man-vs-doctor-doom/python/README.md` (Colab + Blender 4.2 LTS).
