"""Master build script: produces ../iron_man_vfx.blend

    blender -b --factory-startup --python setup_scene.py
(run camera_tracking.py first if assets/tracking_data.npz is missing)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.environ.get("VFX_PYLIBS"):
    sys.path.append(os.environ["VFX_PYLIBS"])
ROOT = os.path.dirname(HERE)

import bpy
import character_rig
import animation
import camera_setup
import impact_effects
import render_setup
import compositing

SCRIPTS = ["setup_scene.py", "camera_tracking.py", "camera_setup.py", "character_rig.py",
           "animation.py", "impact_effects.py", "compositing.py", "render_setup.py", "plate_planes.py", "verify_scene.py"]


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "VFX_Shot"
    render_setup.settings()

    char = collection("Character")
    arm, meshes = character_rig.build_character()
    for o in [arm] + meshes:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        char.objects.link(o)
    animation.animate(arm)

    cam_col = collection("Camera_and_Tracking")
    cam = camera_setup.build_camera(cam_col)
    camera_setup.build_clip(cam)
    import plate_planes
    plate_planes.build(cam, collection("Plate_Background"))
    camera_setup.build_point_cloud(cam_col)
    camera_setup.environment_proxies(collection("Environment_Holdouts"))

    info = impact_effects.build(arm, cam)
    render_setup.lighting(collection("Lighting"))
    compositing.build()
    render_setup.output_settings()

    for s in SCRIPTS:
        t = bpy.data.texts.new(s)            # in-memory copy: no external file path
        with open(os.path.join(HERE, s), encoding="utf-8") as fh:
            t.from_string(fh.read())
    for k, v in info.items():
        sc[k] = v

    sc.frame_set(1)
    bpy.ops.file.pack_all()
    for img in bpy.data.images:
        if img.source in {"FILE", "MOVIE"} and not img.packed_file and img.filepath:
            try:
                img.pack()
            except Exception as ex:
                print("could not pack", img.name, ex)
    out = os.path.join(ROOT, "iron_man_vfx.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print("SAVED", out, info)


main()
