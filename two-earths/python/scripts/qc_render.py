"""Render QC stills from the built blend (CI and local).

  python scripts/qc_render.py --blend two_earths_cinematic.blend --frames 292,577 --width 960 --samples 16 --out renders/qc
"""
import argparse, os, time, resource
import bpy

ap = argparse.ArgumentParser()
ap.add_argument("--blend", required=True)
ap.add_argument("--frames", required=True)
ap.add_argument("--width", type=int, default=960)
ap.add_argument("--samples", type=int, default=16)
ap.add_argument("--out", default="renders/qc")
a = ap.parse_args()

bpy.ops.wm.open_mainfile(filepath=a.blend)
sc = bpy.context.scene
sc.render.resolution_x = a.width
sc.render.resolution_y = a.width * 9 // 16
sc.cycles.samples = a.samples
sc.render.use_motion_blur = False
sc.render.use_persistent_data = False
os.makedirs(a.out, exist_ok=True)
for f in [int(x) for x in a.frames.split(",")]:
    sc.frame_set(f)
    sc.render.filepath = os.path.join(a.out, f"f_{f:04d}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print(f"RENDERED {f} {time.time() - t:.0f}s peak_ram={peak:.0f}MB", flush=True)
