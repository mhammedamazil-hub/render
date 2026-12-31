"""Builds the complete scene from an empty Blender file."""
import time

import bpy

import animation
import camera
import character_import
import compositing
import config
import destruction
import doctor_doom_magic
import environment
import ironman_repulsors
import lighting
import materials


def build_scene():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    materials.reset_cache()
    scene = bpy.context.scene
    scene.render.fps = config.FPS
    scene.frame_start, scene.frame_end = config.FRAME_START, config.FRAME_END

    def step(msg):
        print(f"[build {time.time() - t0:6.1f}s] {msg}", flush=True)

    step("importing characters")
    doom, iron = character_import.import_characters()
    step("building throne room")
    mats, braziers = environment.build()
    step("breach wall and destruction")
    destruction.build(mats["wall"])
    step("lighting and atmosphere")
    lighting.build(braziers)
    step("character animation")
    doom_poser, iron_poser = animation.animate(doom, iron)
    lighting.character_lights(doom, iron)
    step("energy clash")
    clash = ironman_repulsors.build_clash()
    step("Doctor Doom magic")
    doctor_doom_magic.build(doom_poser, clash)
    step("Iron Man repulsors")
    ironman_repulsors.build(iron_poser, clash)
    step("cameras and compositing")
    camera.build()
    compositing.build()
    scene.frame_set(1)
    step("scene ready")
    return {"doom": doom, "ironman": iron, "doom_poser": doom_poser, "iron_poser": iron_poser}
