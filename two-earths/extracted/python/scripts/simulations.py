"""Planet choreography and the collision event.

Deterministic layer (keyframes, renders correctly on ANY frame without a cache):
  - planet trajectories, world-space clipping at the contact plane (see materials)
  - melt front sweeping across both globes, clouds stripped, shock ring in the air
  - molten interface disc, expanding ejecta volume, shock shell, dust volume, flash
Simulated layer (particle physics, needs sequential evaluation or a bake):
  - debris + embers driven by blast, turbulence and mutual-gravity force fields

Time is compressed: one screen second is roughly 3-4 minutes of real time at
these distances, which is why the bodies appear to move.
"""
from __future__ import annotations

import math

import bpy

from . import config, earth_generation, materials, utils
from .utils import lerp, remap, smooth

FLASH_PEAK_W = 1.2e5
FLASH_SETTLE_W = 1.4e4


# ------------------------------------------------------------------ choreography
def separation(frame, tl):
    """Centre-to-centre distance of the two Earths (BU) at a frame."""
    c = config
    contact_sep = 2.0 * c.EARTH_RADIUS
    if frame <= tl.sc1_end:
        return lerp(c.SEP_SC1_START, c.SEP_SC1_END, remap(frame, tl.sc1_start, tl.sc1_end))
    if frame <= tl.sc2_end:
        return lerp(c.SEP_SC1_END, c.SEP_SC2_END, remap(frame, tl.sc1_end, tl.sc2_end))
    if frame <= tl.sc3_end:
        return lerp(c.SEP_SC2_END, c.SEP_SC4_START, remap(frame, tl.sc2_end, tl.sc3_end))
    if frame <= tl.zoomout_end:
        return lerp(c.SEP_SC4_START, c.SEP_ZOOMOUT_END, remap(frame, tl.sc3_end, tl.zoomout_end))
    if frame <= tl.contact:
        return lerp(c.SEP_ZOOMOUT_END, contact_sep, remap(frame, tl.zoomout_end, tl.contact))
    t = remap(frame, tl.contact, tl.end)
    return lerp(contact_sep, c.SEP_FINAL, 1.0 - (1.0 - t) ** 2.2)      # bodies decelerate as they merge


def contact_radius(frame, tl):
    """Radius of the circle where the two spheres intersect (0 before contact)."""
    half = separation(frame, tl) * 0.5
    r = config.EARTH_RADIUS
    return math.sqrt(max(r * r - half * half, 0.0))


def animate_planets(a, b, tl):
    frames = sorted(set(list(range(1, tl.end + 1, 2)) + [tl.sc1_end, tl.sc2_end, tl.sc3_end, tl.zoomout_end,
                                                         tl.contact, tl.end]))
    for f in frames:
        half = separation(f, tl) * 0.5
        utils.key(a.root, "location", f, (-half, 0.0, 0.0))
        utils.key(b.root, "location", f, (half, 0.0, 0.0))
    utils.set_interpolation(a.root, "LINEAR")
    utils.set_interpolation(b.root, "LINEAR")


# -------------------------------------------------------------------- melt front
def animate_heat(tl):
    """Key FX_heat on every material that has it: 1 = impact point, -1 = antipode."""
    c0, end = tl.contact, tl.end
    keys = [(1, 2.0), (c0 - 1, 2.0), (c0, 1.05)]
    steps = 24
    for i in range(1, steps + 1):
        t = i / steps
        keys.append((int(round(lerp(c0, end, t))), 1.05 - 1.5 * (1.0 - (1.0 - t) ** 1.8)))
    for mat in bpy.data.materials:
        if not mat.node_tree or "FX_heat" not in mat.node_tree.nodes:
            continue
        for f, v in keys:
            utils.key_node_value(mat, "FX_heat", f, v)
        utils.set_interpolation(mat.node_tree, "LINEAR", "FX_heat")


# ------------------------------------------------------------------- impact FX
def _unit_sphere(name, coll, mat, segments=48):
    ob = bpy.data.objects.new(name, earth_generation.sphere_mesh(name + "Mesh", 1.0, segments))
    utils.link_obj(ob, coll)
    ob.data.materials.append(mat)
    utils.ray_visibility(ob, shadow=False)
    return ob


def build_impact_fx(coll, tl, flash_light):
    c0, end, s = tl.contact, tl.end, tl.sec
    r_earth = config.EARTH_RADIUS

    m_core = materials.build_molten_interface()
    m_ejecta = materials.build_ejecta_volume()
    m_dust = materials.build_dust_volume()
    m_shock = materials.build_shock_shell()

    disc = _unit_sphere("FX_MoltenInterface", coll, m_core, 64)
    ejecta = _unit_sphere("FX_EjectaCurtain", coll, m_ejecta)
    shock = _unit_sphere("FX_ShockShell", coll, m_shock, 96)
    dust = _unit_sphere("FX_DustCloud", coll, m_dust)
    dust.scale = (r_earth * 4.2, r_earth * 4.8, r_earth * 4.8)
    for vol in (ejecta, dust):
        vol.display_type = "WIRE"
    shock.display_type = "WIRE"

    for f in range(c0 - 1, end + 1, 2):
        rc = contact_radius(f, tl)
        age = max(f - c0, 0)
        # molten disc fills the intersection circle and thickens as the bodies merge
        utils.key(disc, "scale", f, (0.10 + 0.55 * remap(f, c0, end), rc * 1.05 + 0.02, rc * 1.05 + 0.02))
        # ejecta curtain: fast at first, asymptotically ~3.4 Earth radii, flattened into the contact plane
        rad = rc + 3.4 * r_earth * (1.0 - math.exp(-age / s(2.2))) + 0.05
        utils.key(ejecta, "scale", f, (rad * 0.34, rad, rad))
        t_shock = remap(f, c0, c0 + s(3.5))
        utils.key(shock, "scale", f, tuple([r_earth * (0.5 + 7.0 * t_shock)] * 3))
    for ob in (disc, ejecta, shock):
        utils.set_interpolation(ob, "LINEAR")

    def keys(mat, name, pairs, mode="BEZIER"):
        for f, v in pairs:
            utils.key_node_value(mat, name, f, v)
        utils.set_interpolation(mat.node_tree, mode, name)

    keys(m_core, "FX_core", [(c0 - 1, 0.0), (c0 + 3, 420.0), (c0 + s(2.0), 140.0), (end, 70.0)])
    keys(m_ejecta, "FX_ejecta", [(c0, 0.0), (c0 + s(0.5), 1.5), (c0 + s(3.0), 0.9), (end, 0.5)])
    keys(m_shock, "FX_shock", [(c0, 0.0), (c0 + 2, 7.0), (c0 + s(1.5), 2.0), (c0 + s(3.5), 0.0)])
    keys(m_dust, "FX_dust", [(c0 + s(0.4), 0.0), (c0 + s(4.0), 0.45), (end, 0.6)])
    for mat in (m_core, m_ejecta, m_dust):
        keys(mat, "FX_time", [(c0, 0.0), (end, 3.0)], "LINEAR")

    light = flash_light.data
    for f, w in [(c0 - 2, 0.0), (c0 + 3, FLASH_PEAK_W), (c0 + s(0.8), FLASH_PEAK_W * 0.35),
                 (c0 + s(2.5), FLASH_SETTLE_W * 1.6), (end, FLASH_SETTLE_W)]:
        utils.key(light, "energy", f, w)

    fx_objects = [disc, ejecta, shock, dust, flash_light]
    utils.key_visibility(fx_objects, [(c0 - 2, end)])
    return dict(disc=disc, ejecta=ejecta, shock=shock, dust=dust, objects=fx_objects)


# ------------------------------------------------------------------ force fields
def build_force_fields(coll, tl):
    """Blast (short outward impulse), turbulence and a mutual-gravity pull on the debris."""
    c0, s = tl.contact, tl.sec
    fields = []
    try:
        def _make_field(name, ftype, display):
            # Blender 5.x: Object.field stays None until the effector operator creates it
            bpy.ops.object.effector_add(type=ftype)
            ob = bpy.context.active_object
            ob.name = name
            ob.empty_display_type = display
            for c in list(ob.users_collection):
                c.objects.unlink(ob)
            coll.objects.link(ob)
            return ob

        blast = _make_field("FX_Field_Blast", "FORCE", "SPHERE")
        blast.field.falloff_power = 1.0
        for f, v in [(c0 - 1, 0.0), (c0, 45.0), (c0 + s(0.7), 45.0), (c0 + s(1.2), 0.0)]:
            utils.key(blast.field, "strength", f, v)

        turb = _make_field("FX_Field_Turbulence", "TURBULENCE", "CUBE")
        turb.field.strength = 3.5
        turb.field.size = 3.0
        turb.field.noise = 1.0

        grav = _make_field("FX_Field_Gravity", "FORCE", "SPHERE")
        grav.field.strength = -9.0             # attraction towards the merged body
        grav.field.falloff_power = 2.0
        grav.field.use_min_distance = True
        grav.field.distance_min = config.EARTH_RADIUS
        fields = [blast, turb, grav]
    except Exception as exc:  # noqa: BLE001
        utils.warn(f"force fields not created ({exc}); debris will fly ballistically")
    return fields


def bake_caches(scene):
    """Bake particle caches to disk (blendcache_* folder next to the .blend). Optional."""
    try:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.ptcache.bake_all(bake=True)
        utils.log("particle caches baked")
        return True
    except Exception as exc:  # noqa: BLE001
        utils.warn(f"cache bake skipped ({exc}). Render frames in order, or bake from the UI.")
        return False
