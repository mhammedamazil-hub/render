"""TWO EARTHS - build the complete Blender project.

    blender -b -P main.py --                       build + save two_earths_cinematic.blend (preview quality)
    blender -b -P main.py -- --quality final       final sampling / mesh density
    blender -b -P main.py -- --qc                  build, save, then render all QC stills
    blender -b -P main.py -- --qc 5,6,7 --qc-res 50
    blender -b -P main.py -- --footage /path/clip.mp4 --analyze --pack --bake

This script never renders the animation. It only builds, saves, and (on request)
renders individual inspection frames.
"""
from __future__ import annotations

import argparse
import importlib
import os
import shutil
import subprocess
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from scripts import (camera_animation, compositing, config, earth_generation, lighting, materials,  # noqa: E402
                     particles, qc_render, rotoscoping, simulations, tracking, utils)

for _m in (config, utils, materials, earth_generation, lighting, simulations, camera_animation, tracking,
           rotoscoping, particles, compositing, qc_render):
    importlib.reload(_m)                 # lets you re-run from Blender's text editor while iterating


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quality", choices=sorted(config.QUALITY), default="preview")
    ap.add_argument("--footage", default=None, help="path to the live-action plate")
    ap.add_argument("--analyze", action="store_true", help="run footage_analysis.py with system python3 first")
    ap.add_argument("--qc", nargs="?", const="all", default=None, help="render QC stills: 'all' or ids '1,2,3'")
    ap.add_argument("--qc-res", type=int, default=50)
    ap.add_argument("--qc-samples", type=int, default=0)
    ap.add_argument("--pack", action="store_true", help="pack images into the .blend")
    ap.add_argument("--bake", action="store_true", help="bake particle caches to disk after saving")
    ap.add_argument("--no-save", action="store_true")
    return ap.parse_args(argv)


def enable_gpu(scene):
    if os.environ.get("TWO_EARTHS_NO_GPU"):      # headless sandbox: no driver libraries present
        utils.log("GPU probing skipped (TWO_EARTHS_NO_GPU) - Cycles will render on CPU")
        return
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = backend
            except Exception:  # noqa: BLE001
                continue
            prefs.get_devices()
            devices = [d for d in prefs.devices if d.type == backend]
            if devices:
                for d in prefs.devices:
                    d.use = d.type == backend
                scene.cycles.device = "GPU"
                utils.log(f"Cycles GPU backend: {backend} ({len(devices)} device(s))")
                return
        utils.log("no GPU backend found - Cycles will render on CPU")
    except Exception as exc:  # noqa: BLE001
        utils.warn(f"GPU setup skipped ({exc})")


def setup_render(scene, meta, clip, tl, quality):
    r = scene.render
    r.engine = "CYCLES"
    if clip is not None and clip.size[0] > 0:
        w, h = clip.size[0], clip.size[1]
    else:
        w, h = meta.get("width") or config.FALLBACK_RES[0], meta.get("height") or config.FALLBACK_RES[1]
    r.resolution_x = int(round(w * config.FINAL_RES_MULT / 2.0)) * 2
    r.resolution_y = int(round(h * config.FINAL_RES_MULT / 2.0)) * 2
    r.resolution_percentage = quality["res_pct"]
    r.fps = max(1, int(round(tl.fps)))
    r.fps_base = r.fps / tl.fps                           # keeps e.g. 29.97 exact
    scene.frame_start, scene.frame_end = 1, tl.end
    scene.frame_set(1)
    r.film_transparent = True                             # stars are a dome mesh; plate goes in via comp
    r.use_motion_blur = True
    r.motion_blur_shutter = config.MOTION_BLUR_SHUTTER
    r.use_persistent_data = True
    r.filepath = "//renders/final/frame_"
    utils.set_png_output(scene)

    cy = scene.cycles
    cy.samples = quality["samples"]
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.01
    cy.use_denoising = True
    cy.max_bounces = quality["max_bounces"]
    cy.volume_bounces = quality["volume_bounces"]
    cy.transparent_max_bounces = 24
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    for attr, val in (("volume_step_rate", 0.5), ("volume_max_steps", 512)):   # ignored where removed
        if hasattr(cy, attr):
            setattr(cy, attr, val)
    enable_gpu(scene)

    # "Standard" keeps the plate numerically intact through the comp (video in = video out).
    # The CG is exposed for it (config.SUN_STRENGTH). Do not switch to AgX/Filmic without
    # isolating the plate, or your footage will be re-tone-mapped.
    try:
        scene.view_settings.view_transform = config.VIEW_TRANSFORM
        scene.view_settings.look = "None"
    except Exception as exc:  # noqa: BLE001
        utils.warn(f"view transform not set ({exc})")
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0


def build(args):
    if args.analyze:
        py = shutil.which("python3") or shutil.which("python")
        if py:
            cmd = [py, os.path.join(HERE, "scripts", "footage_analysis.py")]
            if args.footage:
                cmd += ["--footage", args.footage]
            utils.log("running footage analysis with system Python ...")
            subprocess.run(cmd, check=False)
        else:
            utils.warn("no system python found for --analyze")

    scene = utils.reset_scene()
    meta = config.load_meta()
    footage = config.find_footage(args.footage)
    tl = config.timeline_from_meta(meta)
    quality = config.QUALITY[args.quality]
    tex = config.texture_paths()
    portrait = (meta.get("height") or 0) > (meta.get("width") or 1)
    if not meta:
        utils.warn("footage_meta.json missing: using fallback resolution/fps and default hand placement")
    if not footage:
        utils.warn("live-action footage not found (see config.FOOTAGE_CANDIDATES)")
    missing = [k for k, v in tex.items() if not v]
    if missing:
        utils.warn(f"textures missing: {missing} - run scripts/download_textures.py")

    space = fx = live = cams = clip = None
    earth_a = earth_b = dome = sun = flash = cam_space = cam_plate = None
    minis, anchors, proxies, motes, rig, mask, debris = [], [], [], [], {}, None, {}

    with utils.stage("collections + view layers", critical=True):
        space = utils.ensure_collection(scene, "SPACE")
        fx = utils.ensure_collection(scene, "SPACE_FX", space)
        live = utils.ensure_collection(scene, "LIVE_ACTION")
        cams = utils.ensure_collection(scene, "CAMERAS")
        vl_space = scene.view_layers[0]
        vl_space.name = "VL_Space"
        vl_live = scene.view_layers.new("VL_Live")
        utils.exclude_collections(vl_space, ["LIVE_ACTION"])
        utils.exclude_collections(vl_live, ["SPACE"])
        lighting.build_world(scene)

    with utils.stage("plate (live-action footage)"):
        clip = rotoscoping.load_plate(scene, meta, footage, tl)
        if clip is not None and not meta.get("frame_count"):
            # no analysis metadata: take fps and length straight from the clip
            tl = config.build_timeline(getattr(clip, "fps", 0) or tl.fps, clip.frame_duration)
            clip.frame_start = tl.sc3_start

    with utils.stage("render settings", critical=True):
        setup_render(scene, meta, clip, tl, quality)

    with utils.stage("giant Earths + star dome"):
        earth_a, earth_b = earth_generation.build_giants(space, tex, quality, tl)
        dome = earth_generation.build_star_dome(space, tex)

    with utils.stage("space lighting"):
        sun = lighting.build_space_lighting(space)
        flash = lighting.build_impact_light(fx)

    with utils.stage("planet choreography"):
        simulations.animate_planets(earth_a, earth_b, tl)

    with utils.stage("collision FX (melt front, interface, ejecta, shock, dust, flash)"):
        simulations.build_impact_fx(fx, tl, flash)
        simulations.animate_heat(tl)
        simulations.build_force_fields(fx, tl)

    with utils.stage("debris + ember particle systems"):
        debris = particles.build_debris(fx, tl, quality)

    with utils.stage("cameras"):
        cam_space = camera_animation.build_space_camera(cams, tl, portrait)
        cam_plate = camera_animation.build_plate_camera(cams, clip)
        camera_animation.bind_cameras(scene, cam_space, cam_plate, tl)

    with utils.stage("miniature Earths"):
        minis = list(earth_generation.build_minis(live, tex, tl))

    with utils.stage("hand tracking -> anchors"):
        anchors, _mode = tracking.setup(scene, live, cam_plate, minis, clip, tl)

    with utils.stage("plate-matched lighting"):
        rig = lighting.build_live_lighting(live, meta)

    with utils.stage("shadow catchers, roto mask, dust motes"):
        proxies = rotoscoping.build_shadow_proxies(live, anchors, cam_plate)
        mask = rotoscoping.create_manual_mask(tl)
        motes = particles.build_dust_motes(live, tl, rig["centre"])

    with utils.stage("per-shot render visibility"):
        space_objs = [o for e in (earth_a, earth_b) if e for o in e.objects] + [o for o in (dome, sun) if o]
        utils.key_visibility(space_objs, [(1, tl.sc2_end), (tl.sc4_start, tl.end)])
        live_objs = [o for m in minis for o in m.objects] + list(proxies) + list(motes)
        live_objs += [rig[k] for k in ("key", "rim", "dome") if rig.get(k)]
        utils.key_visibility(live_objs, [(tl.sc3_start, tl.sc3_end)])

    with utils.stage("compositing"):
        compositing.build(scene, tl, meta, clip, mask)

    scene["two_earths_quality"] = args.quality
    scene["two_earths_contact_frame"] = tl.contact
    scene.frame_set(1)

    if not args.no_save:
        with utils.stage("save .blend", critical=True):
            bpy.ops.wm.save_as_mainfile(filepath=str(config.BLEND_PATH))
            try:
                bpy.ops.file.make_paths_relative()
            except Exception as exc:  # noqa: BLE001
                utils.warn(f"paths left absolute ({exc})")
            if args.pack:
                bpy.ops.file.pack_all()
            bpy.ops.wm.save_mainfile()
            utils.log(f"saved {config.BLEND_PATH}")
        if args.bake:
            with utils.stage("bake particle caches"):
                simulations.bake_caches(scene)
                bpy.ops.wm.save_mainfile()

    if args.qc:
        with utils.stage("QC stills"):
            ids = None if args.qc == "all" else [int(x) for x in args.qc.split(",") if x.strip()]
            qc_render.render_qc(scene, tl, ids, args.qc_res, args.qc_samples or None)

    utils.log(f"timeline: SC1 1-{tl.sc1_end} | SC2 {tl.sc2_start}-{tl.sc2_end} | SC3 {tl.sc3_start}-{tl.sc3_end} | "
              f"SC4 {tl.sc4_start}-{tl.end} (contact {tl.contact}) @ {tl.fps} fps")
    return utils.print_report()


if __name__ == "__main__":
    ok = build(parse_args())
    if not ok:
        print("Build finished WITH FAILED STAGES - read the report above.", flush=True)
