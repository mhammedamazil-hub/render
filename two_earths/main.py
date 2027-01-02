"""TWO EARTHS: PLANETARY INCURSION - builds the complete editable scene.

  blender -b --factory-startup --python main.py            # writes two_earths_cinematic.blend

Prerequisites (already generated and included): scripts/segmentation.py -> scripts/tracking.py
-> scripts/rotoscoping.py. No frames are rendered here.
"""
import os, sys, time
import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))

from config import *
import planetary_materials as pm
import mountain_landscapes as ml
import atmosphere, particles, compositing, lighting, camera_animation, destruction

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
    mat_b = pm.planet_surface("earth_B_surface", 1, haze_len=58.0)
    print("terrain A ...")
    a = ml.build_planet("EARTH_A", upper=False)
    a.data.materials.append(mat_a)
    coll_a.objects.link(a)
    print("terrain B ...")
    b = ml.build_planet("EARTH_B", upper=True)
    b.data.materials.append(mat_b)
    coll_b.objects.link(b)
    massif = ml.build_incoming_peak()
    massif.data.materials.append(mat_b)
    massif.parent = b
    massif.visible_diffuse = False
    coll_b.objects.link(massif)
    ledge, centre = ml.build_ledge()
    ledge.data.materials.append(mat_a)
    det.objects.link(ledge)
    for o in (a, b):
        o.visible_diffuse = False

    atmosphere.world()
    puff_mat = atmosphere.puff_material()
    clouds = atmosphere.clouds(sky, puff_mat)
    shells = atmosphere.shells((coll_a, coll_b), (a, b))
    print("vegetation and details ...")
    particles.trees(veg)
    particles.ledge_detail(det, centre)
    particles.valley_details(det)
    particles.debris_and_dust(fx, puff_mat)
    ground_z = float(centre[2])
    card, (hold_in, hold_out, sh_in, sh_out), card_shadow = compositing.human_card(live, ground_z)
    for o in compositing.shot_dust(coll_a.children["A_debris_dust"], puff_mat, np.array(card.location)):
        if not o.name.startswith("grit"):
            destruction.show_between(o, SHOT["human"] - 10, SHOT["pull"] + 60)

    rig = camera_animation.Rig(ground_z, compositing.ledge_y())
    lighting.build(sc, coll_a, coll_b)
    camera_animation.build(sc, rig, b, pm.globals_group())

    # ---- visibility windows
    for o in clouds:
        destruction.show_between(o, 226, 850)
    end = SHOT["human"] + 176
    destruction.show_between(hold_in, 490, SHOT["human"])
    destruction.show_between(card, SHOT["human"], end)
    destruction.show_between(hold_out, end, 800)
    destruction.show_between(sh_in, 490, SHOT["human"])
    destruction.show_between(card_shadow, SHOT["human"], end)
    destruction.show_between(sh_out, end, 800)
    destruction.show_between(live.objects["contact_shadow"], 490, 800)
    print("destruction ...")
    intact_a = [a, ledge] + [s for s in shells if s.name.startswith("A_")]
    intact_b = [b, massif] + [s for s in shells if s.name.startswith("B_")]
    destruction.build(coll_a, coll_b, mat_a, mat_b, intact_a, intact_b, puff_mat, impact)
    setup_render(sc)
    compositing.display_grade(sc)
    for name, f in SHOT.items():
        sc.timeline_markers.new(name, frame=f)
    # Haze is an emission term: without this Cycles treats every terrain triangle as a lamp (1.5M emitters).
    for m in bpy.data.materials:
        m.cycles.emission_sampling = "NONE"
    sc.world.cycles.sampling_method = "MANUAL"
    sc.world.cycles.sample_map_resolution = 1024
    sc.frame_set(SHOT["arrive"])
    path = os.path.join(HERE, "two_earths_cinematic.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    print("saved", path, f"{time.time() - t0:.0f}s")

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
