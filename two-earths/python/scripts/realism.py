"""Photographic finishing pass.

- Aerosol volume: one bounded Principled Volume lit by both suns, so sun shafts ("volumetric light") and
  aerial haze are ray-traced in Cycles instead of being faked with shader colour.
- Water: the valley stream gets a refractive, Fresnel-driven water BSDF with ripple bump and depth absorption.
- Impact sparks: a particle system (instanced emissive embers) fired from the contact plane.
- Finish: AgX view transform and a compositor chain: bloom (Glare), lift/gamma/gain colour grade, and a
  gentle vignette.
Everything is deterministic and keyframe-free, so frames stay independent on SheepIt.
"""
import bpy, bmesh
import numpy as np
from mathutils import Vector
from config import *
from planetary_materials import NT, new_mat, lin

def _box(name, loc, scale):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.location, o.scale = loc, scale
    return o

def aerosol(colls):
    """Large bounded haze volume. Linked into both world collections so both suns light it."""
    o = _box("AEROSOL_VOLUME", (0, 30, 6), (60, 70, 26))
    m, t = new_mat("aerosol_volume")
    pos = t.n("ShaderNodeTexCoord").outputs["Object"]
    dens_noise = t.noise(pos, 0.12, 4.0, 0.55)
    density = t.math("MULTIPLY", t.math("ADD", 0.6, t.math("MULTIPLY", dens_noise, 0.9)), 0.012)
    pv = t.n("ShaderNodeVolumePrincipled", {"Color": (0.74, 0.84, 1.0, 1.0), "Density": density,
                                            "Anisotropy": 0.45})
    t.n("ShaderNodeOutputMaterial", {"Volume": pv.outputs[0]})
    o.data.materials.append(m)
    o.visible_shadow = False
    for c in colls:
        c.objects.link(o)
    return o

def water_material():
    m, t = new_mat("stream_water")
    pos = t.n("ShaderNodeNewGeometry").outputs["Position"]
    ripple = t.noise(pos, 650.0, 6.0, 0.55)
    bump = t.n("ShaderNodeBump", {"Height": ripple, "Distance": 0.0015, "Strength": 0.25})
    tint = t.n("ShaderNodeVectorMath", {0: lin((28, 78, 70))[:3], 1: (1, 1, 1)}, operation="MULTIPLY").outputs[0]
    bsdf = t.n("ShaderNodeBsdfPrincipled", {
        "Base Color": tint, "Roughness": 0.02, "IOR": 1.333, "Transmission Weight": 1.0,
        "Normal": bump.outputs[0], "Specular IOR Level": 0.6})
    t.n("ShaderNodeOutputMaterial", {"Surface": bsdf.outputs[0]})
    return m

def spark_emitter(coll_fx, impact_frame):
    """Emissive embers fired from the contact plane by a particle system."""
    hidden = bpy.data.collections.new("FX_templates")
    coll_fx.children.link(hidden)
    hidden.hide_render = True
    # template instance: a tiny emissive sphere, never rendered directly
    tmesh = bpy.data.meshes.new("ember_mesh")
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0); bm.to_mesh(tmesh); bm.free()
    m, t = new_mat("ember_emission")
    e = t.n("ShaderNodeEmission", {"Color": (1.0, 0.45, 0.12, 1.0), "Strength": 60.0})
    t.n("ShaderNodeOutputMaterial", {"Surface": e.outputs[0]})
    tmesh.materials.append(m)
    ember = bpy.data.objects.new("ember_template", tmesh)
    ember.scale = (0.03, 0.03, 0.03)
    hidden.objects.link(ember)
    ember.hide_render = True
    # emitter: invisible to every ray type, fires particles from its faces
    src = bpy.data.meshes.new("ember_emitter")
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=3, radius=70.0); bm.to_mesh(src); bm.free()
    em = bpy.data.objects.new("EMBER_EMITTER", src)
    for a in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission",
              "visible_volume_scatter", "visible_shadow"):
        setattr(em, a, False)
    coll_fx.objects.link(em)
    ps = bpy.data.particles.new("impact_embers")
    ps.type = "EMITTER"
    ps.count = 900
    ps.frame_start, ps.frame_end = impact_frame - 6, impact_frame + 90
    ps.lifetime = 120
    ps.lifetime_random = 0.4
    ps.normal_factor = 2.6           # km per frame, scaled by the sphere normal (outward)
    ps.factor_random = 0.7
    ps.physics_type = "NEWTON"
    ps.render_type = "OBJECT"
    ps.instance_object = ember
    ps.particle_size = 1.0
    ps.use_dead = False
    ps.effector_weights.gravity = 0.0
    mod = em.modifiers.new("impact_embers", "PARTICLE_SYSTEM")
    mod.particle_system.settings = ps
    return em

def finish(scene):
    """AgX display transform + bloom + colour grade, built as a compositing node group."""
    vs = scene.view_settings
    vs.view_transform = "AgX"
    vs.look = "None"
    tree = bpy.data.node_groups.new("TwoEarths_Post", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    t = NT(tree)
    rlayers = t.n("CompositorNodeRLayers")
    grp_out = t.n("NodeGroupOutput")
    glare = t.n("CompositorNodeGlare")
    glare.inputs["Type"].default_value = "Bloom"
    glare.inputs["Highlights Threshold"].default_value = 1.0
    glare.inputs["Strength"].default_value = 0.12
    cb = t.n("CompositorNodeColorBalance")
    cb.inputs["Color Lift"].default_value = (0.985, 0.99, 1.02, 1.0)   # cool shadows
    cb.inputs["Color Gamma"].default_value = (1.0, 1.0, 1.0, 1.0)
    cb.inputs["Color Gain"].default_value = (1.03, 1.0, 0.965, 1.0)    # warm highlights
    tree.links.new(rlayers.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], cb.inputs["Image"])
    tree.links.new(cb.outputs["Image"], grp_out.inputs[0])
    scene.compositing_node_group = tree
    return tree

def dust_motes(coll_fx, anchor):
    """Fine airborne dust drifting through the valley light during the live shot (particle system)."""
    hidden = bpy.data.collections.get("FX_templates") or bpy.data.collections.new("FX_templates")
    if hidden.name not in [c.name for c in coll_fx.children]:
        coll_fx.children.link(hidden)
    hidden.hide_render = True
    tmesh = bpy.data.meshes.new("mote_mesh")
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0); bm.to_mesh(tmesh); bm.free()
    m, t = new_mat("dust_mote")
    bsdf = t.n("ShaderNodeBsdfDiffuse", {"Color": lin((200, 192, 176))})
    t.n("ShaderNodeOutputMaterial", {"Surface": bsdf.outputs[0]})
    tmesh.materials.append(m)
    mote = bpy.data.objects.new("dust_mote_template", tmesh)
    mote.scale = (0.00013,) * 3
    hidden.objects.link(mote)
    src = bpy.data.meshes.new("dust_emitter")
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.05); bm.to_mesh(src); bm.free()
    em = bpy.data.objects.new("DUST_EMITTER", src)
    em.location = anchor
    for a in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission",
              "visible_volume_scatter", "visible_shadow"):
        setattr(em, a, False)
    coll_fx.objects.link(em)
    ps = bpy.data.particles.new("valley_dust")
    ps.type = "EMITTER"
    ps.count = 1400
    ps.frame_start, ps.frame_end = 560, 760
    ps.lifetime = 300
    ps.lifetime_random = 0.5
    ps.normal_factor = 0.000004      # km per frame
    ps.factor_random = 0.8
    ps.brownian_factor = 0.000006
    ps.physics_type = "NEWTON"
    ps.render_type = "OBJECT"
    ps.instance_object = mote
    ps.effector_weights.gravity = 0.0
    mod = em.modifiers.new("valley_dust", "PARTICLE_SYSTEM")
    mod.particle_system.settings = ps
    return em
