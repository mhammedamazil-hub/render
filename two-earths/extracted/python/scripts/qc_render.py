"""Render the QC stills - one or more single frames per major beat. NEVER an animation.

From a built project:
    blender -b two_earths_cinematic.blend -P scripts/qc_render.py -- --ids 1,2,3 --res 50 --samples 64
    blender -b two_earths_cinematic.blend -P scripts/qc_render.py --            (all eleven)

Stills land in renders/scene_0X/qc_NN_<name>_fFFFF.png. Open them and LOOK at
them: a render that finishes is not the same thing as a shot that works.
"""
from __future__ import annotations

import os
import sys

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(_HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))

from scripts import config, utils  # noqa: E402


def _advance(scene, frame, tl):
    """Particles have no baked cache by default: walk up to the frame so they simulate."""
    if frame > tl.contact - 2:
        for f in range(tl.contact - 2, frame):
            scene.frame_set(f)
    scene.frame_set(frame)


def _crop_border(scene, cam, anchor_name, half=0.2):
    from bpy_extras.object_utils import world_to_camera_view
    anchor = bpy.data.objects.get(anchor_name)
    if anchor is None or cam is None:
        return False
    bpy.context.view_layer.update()
    co = world_to_camera_view(scene, cam, anchor.matrix_world.translation)
    r = scene.render
    aspect = r.resolution_x / r.resolution_y
    hx, hy = (half, half * aspect) if aspect < 1 else (half / aspect, half)
    r.border_min_x, r.border_max_x = utils.clamp(co.x - hx), utils.clamp(co.x + hx)
    r.border_min_y, r.border_max_y = utils.clamp(co.y - hy), utils.clamp(co.y + hy)
    r.use_border = True
    r.use_crop_to_border = True
    return True


def render_qc(scene, tl, ids=None, res_pct=None, samples=None):
    r = scene.render
    keep = dict(filepath=r.filepath, pct=r.resolution_percentage, samples=scene.cycles.samples,
                border=r.use_border, crop=r.use_crop_to_border, frame=scene.frame_current)
    utils.set_png_output(scene)
    cam_space, cam_plate = bpy.data.objects.get("CAM_Space"), bpy.data.objects.get("CAM_Plate")
    done = []
    for q in config.qc_frames(tl):
        if ids and q["id"] not in ids:
            continue
        frame = int(utils.clamp(q["frame"], 1, tl.end))
        _advance(scene, frame, tl)
        cam = cam_plate if tl.sc3_start <= frame <= tl.sc3_end else cam_space
        if cam is not None:
            scene.camera = cam
        r.use_border = False
        r.use_crop_to_border = False
        r.resolution_percentage = res_pct or keep["pct"]
        if samples:
            scene.cycles.samples = samples
        if q.get("crop") and _crop_border(scene, cam, f"ANCHOR_Earth{q['crop']}"):
            r.resolution_percentage = 100               # detail crops are always full resolution
        out_dir = config.RENDERS / q["dir"]
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"qc_{q['id']:02d}_{q['name']}_f{frame:04d}.png"
        r.filepath = str(path)
        utils.log(f"QC {q['id']:02d} {q['name']} @ frame {frame} -> {path}")
        bpy.ops.render.render(write_still=True)
        done.append(str(path))
    r.filepath, r.resolution_percentage = keep["filepath"], keep["pct"]
    scene.cycles.samples = keep["samples"]
    r.use_border, r.use_crop_to_border = keep["border"], keep["crop"]
    scene.frame_set(keep["frame"])
    utils.log(f"{len(done)} QC still(s) written. Inspect them before trusting the shot.")
    return done


def _main():
    import argparse
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="", help="comma separated QC ids (default: all)")
    ap.add_argument("--res", type=int, default=50, help="resolution percentage")
    ap.add_argument("--samples", type=int, default=0)
    args = ap.parse_args(argv)
    scene = bpy.context.scene
    tl = config.timeline_from_meta()
    if tl.end != scene.frame_end:
        utils.warn(f"timeline from footage_meta.json ends at {tl.end} but the scene ends at "
                   f"{scene.frame_end}: rebuild with main.py so QC frame numbers line up")
    ids = [int(x) for x in args.ids.split(",") if x.strip()]
    render_qc(scene, tl, ids or None, args.res, args.samples or None)


if __name__ == "__main__":
    _main()
