"""Lighting: one physically motivated sun for space, an impact flash light,
and a plate-matched rig for the miniature Earths (direction, colour and level
taken from footage_meta.json when it exists).
"""
from __future__ import annotations

import math

import bpy
from mathutils import Vector

from . import config, earth_generation, materials, utils


def build_world(scene):
    """Pure black world. Stars live on a dome mesh so each view layer controls them."""
    world = bpy.data.worlds.new("World_Black")
    try:
        world.use_nodes = True
    except Exception:  # noqa: BLE001
        pass
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    bg.inputs["Strength"].default_value = 0.0
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    scene.world = world
    return world


def _aim(obj, direction):
    obj.rotation_euler = Vector(direction).normalized().to_track_quat("-Z", "Y").to_euler()


def build_space_lighting(coll):
    light = bpy.data.lights.new("SUN_Key", "SUN")
    light.energy = config.SUN_STRENGTH
    light.angle = math.radians(config.SUN_ANGLE_DEG)
    light.color = (1.0, 0.975, 0.94)
    sun = bpy.data.objects.new("SUN_Key", light)
    utils.link_obj(sun, coll)
    to_sun = Vector(config.unit(config.SUN_TO))
    sun.location = to_sun * 400.0
    _aim(sun, -to_sun)
    return sun


def build_impact_light(coll):
    """Point light at the contact point; its energy is keyed in simulations.py."""
    light = bpy.data.lights.new("FX_ImpactFlash", "POINT")
    light.energy = 0.0
    light.color = (1.0, 0.72, 0.45)
    light.shadow_soft_size = 1.5
    ob = bpy.data.objects.new("FX_ImpactFlash", light)
    utils.link_obj(ob, coll)
    ob.location = (0.0, -0.4, 0.0)
    return ob


def build_live_lighting(coll, meta):
    """Key + rim + image-based fill for the miniature Earths."""
    lighting = (meta or {}).get("lighting", {})
    key_dir = lighting.get("key_dir_screen") or [-0.35, 0.55]
    wb = lighting.get("white_balance_rgb") or [1.0, 1.0, 1.0]
    peak = max(wb) or 1.0
    color = tuple(c / peak for c in wb)
    level = utils.clamp((lighting.get("mean_linear_luminance") or 0.18) / 0.18, 0.25, 4.0)

    origin = Vector(config.LIVE_ORIGIN)
    centre = origin + Vector((0.0, 0.9, 0.0))          # subject sits ~0.9 m down the lens axis (+Y)

    # the plate camera looks along +Y, so screen-right = +X and screen-up = +Z
    kx = utils.clamp(key_dir[0] * 2.0, -1.0, 1.0)
    kz = utils.clamp(key_dir[1] * 2.0, -1.0, 1.0)
    key_data = bpy.data.lights.new("LIVE_Key", "AREA")
    key_data.shape = "DISK"
    key_data.size = 0.7
    key_data.energy = 160.0 * level
    key_data.color = color
    key = bpy.data.objects.new("LIVE_Key", key_data)
    utils.link_obj(key, coll)
    key.location = centre + Vector((kx * 1.3, -0.75, kz * 1.3 + 0.15))
    _aim(key, centre - key.location)

    rim_data = bpy.data.lights.new("LIVE_Rim", "AREA")
    rim_data.size = 0.5
    rim_data.energy = 40.0 * level
    rim_data.color = color
    rim = bpy.data.objects.new("LIVE_Rim", rim_data)
    utils.link_obj(rim, coll)
    rim.location = centre + Vector((-kx * 1.1, 0.9, 0.5))
    _aim(rim, centre - rim.location)

    env_path = str(config.PLATE_ENV) if config.PLATE_ENV.is_file() else None
    grey = [0.18 * c for c in color]
    dome_mat = materials.build_env_dome("LIVE_EnvDomeMat", env_path, 1.0 * level if env_path else 1.0, grey)
    dome = bpy.data.objects.new("LIVE_EnvDome", earth_generation.sphere_mesh("LIVE_EnvDomeMesh", 6.0, 32))
    utils.link_obj(dome, coll)
    dome.location = centre
    dome.data.materials.append(dome_mat)
    utils.ray_visibility(dome, camera=False, shadow=False)
    dome.display_type = "WIRE"
    dome.hide_select = True
    if not env_path:
        utils.warn("plate_env_blur.png missing - neutral grey environment used for the miniatures")
    return dict(key=key, rim=rim, dome=dome, centre=centre)
