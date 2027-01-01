# Two Earths, Blender 5.0 remake

    pip install bpy==5.0.1 pillow numpy          # Python 3.11
    python blender/fetch_assets.py               # DEM tiles + Poly Haven textures
    python blender/build.py --still hero.png --width 1920 --samples 48
    python blender/build.py --save two_earths.blend
    python blender/build.py --anim frames --width 960 --samples 8
    ffmpeg -framerate 24 -i frames/f_%04d.png -c:v libx264 -crf 18 -pix_fmt yuv420p shot.mp4

Files: `layout.py` (everything traced from the target, in its pixel space), `terrain.py` (mountains,
inverted range, camera-space masks), `build.py` (materials, vegetation, sky, camera, render).

Memory: a full-density 1080p render needs more than 3.8 GB (built here with 4 GB of swap added).
`--quality 0.7` lowers mesh density. The hero still uses 1.0; the shipped `.blend` and the
animation preview use 0.8.

Sheep-it: upload the packed `.blend` (Cycles, frames 1-96). No scripts or caches are needed.
It has not been test-run on Sheep-it.

Sources: AWS Terrain Tiles (elevation), Poly Haven `rock_face_03`, `aerial_grass_rock`,
`aerial_rocks_02` (CC0). The target still is only used as a tracing and colour reference; it is not
projected or used as a texture.
