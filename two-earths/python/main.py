"""TWO EARTHS: PLANETARY INCURSION - builds the complete editable scene.

  blender -b --factory-startup --python main.py            # writes two_earths_cinematic.blend

Surfaces come from the Drive terrain code (scripts/drive_terrain via scripts/drive_surface.py).
Prerequisites: python scripts/drive_terrain/fetch_assets.py, scripts/card_sequence.py (human card).
Set QUALITY (mesh density, default 0.8) to lower it for local smoke tests.
"""
import os, sys, time
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))

from config import *
import planetary_materials as pm
import drive_surface as ds
import globes
import atmosphere, particles, compositing, lighting, camera_animation, destruction, realism

QUALITY = float(os.environ.get("QUALITY", "0.8"))


VALLEY = (300, 1000)   # frames when the camera is down in the valley


def hide_between(o, a, b):
    for f, hidden in [(1, False), (a, True), (b, False)]:
        o.hide_render = o.hide_viewport = hidden
        o.keyframe_insert("hide_render", frame=f)
        o.keyframe_insert("hide_viewport", frame=f)


def collection(name, scene):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def main():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.name = "TwoEarths"
    coll_a = collection("WORLD_A_lower", sc)
    coll_b = collection("WORLD_B_incoming", sc)
    veg = bpy.data.collections.new("A_vegetation"); coll_a.children.link(veg)
    det = bpy.data.collections.new("A_ledge_detail"); coll_a.children.link(det)
    sky = bpy.data.collections.new("A_clouds"); coll_a.children.link(sky)
    fx = bpy.data.collections.new("A_debris_dust"); coll_a.children.link(fx)
    live = bpy.data.collections.new("A_live_action"); coll_a.children.link(live)
    impact = bpy.data.collections.new("A_impact_fx"); coll_a.children.link(impact)

    mat_a = pm.planet_surface("earth_A_surface", 0)
    mat_b = pm.planet_surface("earth_B_surface", 1, haze_len=75.0)

    # ---- the upper planet's mover: the camera's gap moves it; the hanging range and its globe ride on it
    planet_b = bpy.data.objects.new("EARTH_B_mover", None)
    coll_b.objects.link(planet_b)

    # ---- camera rig from the performer's ledge (Drive layout)
    ledge = ds.ledge_point()
    ground_z = float(ledge[2])
    rig = camera_animation.Rig(ground_z, compositing.ledge_y())

    # ---- both surfaces from the Drive terrain code
    print("surfaces ...", flush=True)
    surf = ds.build(coll_a, coll_b, quality=QUALITY)

    # ---- globes for the space views (the valley surface sits on the lower one's floor)
    a = globes.build("EARTH_A", (0.0, 0.0, R + ds.GROUND_KM), colour=(0.16, 0.26, 0.12))
    coll_a.objects.link(a)
    b = globes.build("EARTH_B", (0.0, 0.0, R), parent=planet_b, upper=True, colour=(0.45, 0.5, 0.58))
    coll_b.objects.link(b)
    a.data.materials.append(mat_a)
    b.data.materials.append(mat_b)
    for o in (a, b):
        o.visible_diffuse = False
    # the globes are only for the space views; in the valley they would fill the sky
    for o in (a, b):
        hide_between(o, VALLEY[0], VALLEY[1])

    atmosphere.world()
    puff_mat = atmosphere.puff_material()
    clouds = atmosphere.clouds(sky, puff_mat)
    shells = atmosphere.shells((coll_a, coll_b), (a, b))
    print("vegetation and details ...", flush=True)
    particles.ledge_detail(det, ledge)
    particles.debris_and_dust(fx, puff_mat)
    card, (hold_in, hold_out) = compositing.human_card(live, ground_z)
    lighting.build(sc, coll_a, coll_b)
    realism.aerosol((coll_a, coll_b))
    camera_animation.build(sc, rig, planet_b, pm.globals_group())

    # ---- visibility windows
    for o in clouds:
        destruction.show_between(o, 226, 850)
    end = SHOT["human"] + 176
    destruction.show_between(hold_in, 490, SHOT["human"])
    destruction.show_between(card, SHOT["human"], end)
    destruction.show_between(hold_out, end, 800)
    destruction.show_between(live.objects["contact_shadow"], 490, 800)
    print("destruction ...", flush=True)
    intact_a = [a] + [s for s in shells if s.name.startswith("A_")]
    intact_b = [b] + [s for s in shells if s.name.startswith("B_")]
    destruction.build(coll_a, coll_b, mat_a, mat_b, intact_a, intact_b, puff_mat, impact)
    realism.spark_emitter(impact, SHOT["impact"])
    realism.dust_motes(fx, (LEDGE_X, compositing.ledge_y() - HCAM_DIST, ground_z + 0.0009))
    setup_render(sc)
    realism.finish(sc)
    for name, f in SHOT.items():
        sc.timeline_markers.new(name, frame=f)
    sc.frame_set(SHOT["arrive"])
    path = os.path.join(HERE, "two_earths_cinematic.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    print("saved", path, f"{time.time() - t0:.0f}s", flush=True)


def setup_render(sc):
    sc.render.engine = "CYCLES"
    sc.unit_settings.system = "METRIC"
    sc.frame_start, sc.frame_end = 1, FRAME_END
    sc.render.fps = FPS
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    c = sc.cycles
    c.device = "CPU"
    c.samples = 96
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.015
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.max_bounces = 5
    c.diffuse_bounces = 2
    c.glossy_bounces = 2
    c.transparent_max_bounces = 40
    c.sample_clamp_indirect = 8
    c.seed = 5
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.4
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = "//renders/frames/f_"


if __name__ == "__main__":
    main()
