"""Loads the shot's plate as a JPEG image sequence and packs it into the .blend.

Blender cannot pack a movie file, so the workflow extracts assets/footage.mp4 to
assets/plate/frame_NNNN.jpg first (ffmpeg). Those frames are loaded as one sequence
image datablock and packed, so the .blend carries the video with it."""
import glob
import os
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLATE_DIR = os.path.join(ROOT, "assets", "plate")
N_FRAMES = 152


def load_plate_sequence(name):
    files = sorted(glob.glob(os.path.join(PLATE_DIR, "frame_*.jpg")))
    if len(files) != N_FRAMES:
        raise RuntimeError(f"plate has {len(files)} frames, expected {N_FRAMES}")
    img = bpy.data.images.load(files[0], check_existing=False)
    img.name = name
    img.source = "SEQUENCE"
    img.use_view_as_render = False
    img.pack()
    packed = len(getattr(img, "packed_files", []) or []) or (1 if img.packed_file else 0)
    print(f"PLATE {name}: source={img.source} frames={N_FRAMES} packed_entries={packed}")
    if packed < N_FRAMES:
        raise RuntimeError(f"only {packed} of {N_FRAMES} plate frames were packed")
    return img
