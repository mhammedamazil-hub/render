"""Entry point.

    blender -b --python-exit-code 1 -P python/main.py -- [options]

Without a render option the scene is only built (and optionally saved).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

import camera
import config
import render_settings
import setup_scene


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Throne room confrontation - scene builder and renderer")
    p.add_argument("--assets", help="folder holding drive-file-1 and drive-file-2")
    p.add_argument("--cache", help="folder for extracted assets")
    p.add_argument("--output", help="folder for renders")
    p.add_argument("--preset", choices=list(render_settings.PRESETS), default="final")
    p.add_argument("--engine", choices=["CYCLES", "EEVEE"], default="CYCLES")
    p.add_argument("--samples", type=int)
    p.add_argument("--resolution", help="WIDTHxHEIGHT")
    p.add_argument("--texture-size", type=int, default=2048, help="max character texture size (0 = original)")
    p.add_argument("--save-blend", metavar="FILE", help="save the editable .blend")
    p.add_argument("--render-animation", action="store_true", help="render the frame sequence (resumable)")
    p.add_argument("--start", type=int, default=config.FRAME_START)
    p.add_argument("--end", type=int, default=config.FRAME_END)
    p.add_argument("--overwrite", action="store_true", help="re-render frames that already exist")
    p.add_argument("--stills", help="comma separated frame numbers to render as test images")
    p.add_argument("--verify", action="store_true", help="run the automated scene checks")
    return p.parse_args(argv)


def render_frame(frame, path):
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.camera = camera.camera_for_frame(frame)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main():
    args = parse_args()
    for key in ("assets", "cache", "output"):
        if getattr(args, key):
            config.PATHS[key] = os.path.abspath(getattr(args, key))
    config.OPTIONS["texture_size"] = args.texture_size

    handles = setup_scene.build_scene()
    resolution = tuple(int(v) for v in args.resolution.lower().split("x")) if args.resolution else None
    render_settings.apply(args.preset, args.engine, args.samples, resolution)

    if args.verify:
        import verify
        if not verify.run(handles):
            raise SystemExit(1)

    if args.save_blend:
        path = os.path.abspath(args.save_blend)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Self-contained file for render farms (SheepIt): every image packed,
        # every path relative, so nothing points at this Colab disk.
        bpy.ops.file.pack_all()
        bpy.ops.file.make_paths_relative()
        unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file]
        if unpacked:
            raise SystemExit(f"[main] not packed, refusing to save: {unpacked[:5]}")
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
        size_mb = os.path.getsize(path) / 2**20
        print(f"[main] saved {path} ({size_mb:.0f} MB)")
        if size_mb > 2048:
            print("[main] WARNING: over SheepIt's 2,048 MB project limit; lower --texture-size")

    out = config.PATHS["output"]
    if args.stills:
        os.makedirs(os.path.join(out, "stills"), exist_ok=True)
        for f in (int(v) for v in args.stills.split(",")):
            render_frame(f, os.path.join(out, "stills", f"frame_{f:04d}.png"))
            print(f"[main] still {f} done", flush=True)

    if args.render_animation:
        frames = os.path.join(out, f"frames_{args.preset}")
        os.makedirs(frames, exist_ok=True)
        for f in range(args.start, args.end + 1):
            final = os.path.join(frames, f"frame_{f:04d}.png")
            if os.path.exists(final) and not args.overwrite:
                continue
            tmp = os.path.join(frames, f"_partial_{f:04d}.png")
            render_frame(f, tmp)
            os.replace(tmp, final)          # never leaves half-written frames
            print(f"[main] rendered {f}/{args.end}", flush=True)
        print("[main] frames are in", frames)


if __name__ == "__main__":
    main()
