"""World, atmosphere and motivated light sources."""
import math

import bpy
from mathutils import Vector

import config
import materials
import utils

W = config.ROOM_HALF_W


def world():
    w = bpy.data.worlds.new("Night")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.012, 0.018, 0.030, 1.0)
    bg.inputs["Strength"].default_value = 0.5
    bpy.context.scene.world = w


def atmosphere():
    fog = materials.fog("HallFog", 0.011)
    y0, y1 = config.ROOM_FRONT_Y - 4.0, config.ROOM_BACK_Y
    box = utils.box("FogVolume", (W * 2, y1 - y0, config.ROOM_H), (0, (y0 + y1) / 2, config.ROOM_H / 2),
                    fog, "Atmosphere")
    box.display_type = "WIRE"


def character_lights(doom, iron):
    """Soft lights that travel with each character so faces and armour read."""
    for ch, key_e, key_c, rim_c in ((iron, 55.0, (1.0, 0.86, 0.70), (0.45, 0.65, 1.0)),
                                    (doom, 22.0, (0.85, 0.92, 1.0), (0.2, 1.0, 0.4))):
        for name, pos, energy, color in (("CharKey", (1.5, -1.9, 2.7), key_e, key_c),
                                         ("CharRim", (-1.3, 1.0, 2.5), key_e * 0.9, rim_c)):
            lamp = utils.light(f"{ch.name}_{name}", "AREA", pos, energy, color, size=0.9,
                               target=(0, 0, 1.4))
            lamp.parent = ch.root
            lamp.data.volume_factor = 0.15


def build(brazier_positions):
    world()
    atmosphere()
    # moonlight shafts through the lancet windows
    for sx in (-1, 1):
        for y in (-4.0, 0.5, 5.0, 9.5):
            src = Vector((sx * (W + 0.55), y, 7.4))
            tgt = Vector((sx * 1.5, y + 0.8, 0.0))
            spot = utils.light("MoonShaft", "SPOT", src - (tgt - src).normalized() * 0.1,
                               520.0 if sx < 0 else 240.0, (0.36, 0.52, 0.95), size=0.12,
                               target=tgt, spot_deg=34.0, blend=0.3)
            spot.data.volume_factor = 1.6
    # green fire
    for i, p in enumerate(brazier_positions):
        lamp = utils.light("BrazierLight", "POINT", p + Vector((0, 0, 0.35)), 60.0, (0.08, 1.0, 0.18), size=0.22)
        for frame in range(1, config.FRAME_END + 1, 3):
            lamp.data.energy = 62.0 * (1.0 + 0.22 * math.sin(frame * 1.1 + i * 1.7) + 0.12 * math.sin(frame * 2.7 + i))
            lamp.data.keyframe_insert("energy", frame=frame)
    # soft vault fill so the architecture reads
    for y, e in ((-5.0, 110.0), (2.0, 130.0), (9.0, 90.0)):
        utils.light("VaultFill", "AREA", (0, y, 11.6), e, (0.45, 0.55, 0.80), size=6.0, target=(0, y, 0))
    utils.light("BackWallWash", "AREA", (0, 11.2, 1.6), 90.0, (0.20, 0.75, 0.40), size=4.0,
                target=(0, 14, 7.0))

    # throne: hard top key, green rim from behind, cool edge
    ty = config.THRONE_Y
    utils.light("ThroneKey", "SPOT", (1.6, ty - 3.6, 6.2), 620.0, (0.95, 0.90, 0.82), size=0.25,
                target=(0, ty - 0.2, 2.0), spot_deg=30, blend=0.7)
    utils.light("ThroneFill", "AREA", (-3.2, ty - 3.4, 2.6), 45.0, (0.40, 0.65, 0.55), size=1.6,
                target=(0, ty - 0.3, 1.9))
    for sx in (-1, 1):
        utils.light("DoomRim", "SPOT", (sx * 2.4, ty + 0.4, 4.4), 420.0, (0.22, 1.0, 0.42), size=0.2,
                    target=(0, ty - 1.0, 2.1), spot_deg=40, blend=0.6)

    # Iron Man's mark on the floor: warm key, cold rim
    im = config.IRONMAN_STAND
    utils.light("IronKey", "SPOT", (-3.0, im.y + 3.4, 5.4), 700.0, (1.0, 0.82, 0.62), size=0.35,
                target=(0, im.y, 1.3), spot_deg=38, blend=0.8)
    utils.light("IronFill", "AREA", (3.6, im.y + 1.4, 2.4), 70.0, (0.55, 0.70, 1.0), size=1.8,
                target=(0, im.y, 1.3))
    utils.light("IronRim", "SPOT", (2.4, im.y - 3.2, 4.6), 600.0, (0.55, 0.72, 1.0), size=0.2,
                target=(0, im.y, 1.5), spot_deg=40, blend=0.6)

    # storm light pouring through the breach
    fy = config.ROOM_FRONT_Y
    utils.light("BreachShaft", "AREA", (0.6, fy - 4.0, 5.6), 1100.0, (0.55, 0.72, 1.0), size=2.0,
                target=(0, fy + 2.0, 1.5))
    flash = utils.light("ImpactFlash", "POINT", (0, fy + 0.8, 3.0), 0.0, (1.0, 0.62, 0.30), "VFXLights", 0.6)
    for frame, e in ((config.IMPACT - 2, 0.0), (config.IMPACT, 3200.0), (config.IMPACT + 5, 900.0),
                     (config.IMPACT + 22, 0.0)):
        flash.data.energy = e
        flash.data.keyframe_insert("energy", frame=frame)
