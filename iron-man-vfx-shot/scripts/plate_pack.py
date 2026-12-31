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

    def count(i):
        pf = getattr(i, "packed_files", None)
        n = len(pf) if pf is not None else 0
        return n or (1 if i.packed_file else 0)

    # Python's Image.pack() only packed one frame of the sequence in testing, so try the
    # operators that pack every frame, and report the count after each attempt.
    attempts = []
    try:
        with bpy.context.temp_override(edit_image=img, id=img):
            bpy.ops.image.pack()
        attempts.append(("image.pack operator", count(img)))
    except Exception as ex:
        attempts.append(("image.pack operator failed: " + str(ex)[:120], count(img)))
    if count(img) < N_FRAMES:
        try:
            bpy.ops.file.pack_all()
            attempts.append(("file.pack_all", count(img)))
        except Exception as ex:
            attempts.append(("file.pack_all failed: " + str(ex)[:120], count(img)))
    packed = count(img)
    print(f"PLATE {name}: source={img.source} frames={N_FRAMES} attempts={attempts}")
    if packed < N_FRAMES:
        raise RuntimeError(f"only {packed} of {N_FRAMES} plate frames were packed: {attempts}")
    return img
