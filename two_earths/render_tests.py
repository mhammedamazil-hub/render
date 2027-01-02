"""Render selected QC frames only (never the animation).
  blender -b two_earths_cinematic.blend --python render_tests.py -- --frames 1,288 --width 960 --samples 24
"""
import bpy, sys, os, argparse, time, resource

argv = sys.argv[sys.argv.index("--") + 1:]
ap = argparse.ArgumentParser()
ap.add_argument("--frames", required=True, help="frame or frame:relative/output.png, comma separated")
ap.add_argument("--width", type=int, default=960)
ap.add_argument("--samples", type=int, default=24)
ap.add_argument("--out", default="renders/test_frames")
a = ap.parse_args(argv)
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y = a.width, a.width * 9 // 16
sc.cycles.samples = a.samples
sc.render.use_persistent_data = False
sc.render.use_motion_blur = False
base = os.path.dirname(bpy.data.filepath)
for item in a.frames.split(","):
    f, _, name = item.partition(":")
    sc.frame_set(int(f))
    sc.render.filepath = os.path.join(base, a.out, name or f"f_{int(f):04d}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print(f"RENDERED {f} {time.time() - t:.0f}s peak_ram={peak:.0f}MB", flush=True)
