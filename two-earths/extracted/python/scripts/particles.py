"""Particles.

Collision debris + embers: real particle systems (Newtonian physics, force
fields from simulations.py). They need sequential evaluation or a cache bake.
Dust motes for the live-action shot: deterministic drifting sheets of tiny
spheres (no cache, any frame renders correctly), defocused by the plate camera.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

from . import config, materials, simulations, utils


def _rock_mesh(name, seed):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    for v in bm.verts:
        n = noise.noise(v.co * 1.7 + Vector((seed * 13.1, 0.0, 0.0)))
        v.co *= 0.85 + 0.38 * n
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _source(name, mesh, coll, mat):
    ob = bpy.data.objects.new(name, mesh)
    utils.link_obj(ob, coll)
    ob.data.materials.append(mat)
    ob.location = (0.0, 0.0, -900.0)
    ob.hide_render = True                 # instances still render; the source itself does not
    return ob


def _configure(psys, count, tl, seed, size, speed, speed_rand, lifetime, life_rand, instance):
    st = psys.settings
    c0 = tl.contact
    psys.seed = seed
    st.count = int(count)
    st.frame_start = c0
    st.frame_end = c0 + tl.sec(2.6)
    st.lifetime = lifetime
    st.lifetime_random = life_rand
    st.emit_from = "FACE"
    st.distribution = "RAND"
    st.physics_type = "NEWTON"
    st.normal_factor = speed
    st.factor_random = speed_rand
    st.tangent_factor = 0.3
    st.mass = 1.0
    st.drag_factor = 0.0
    st.effector_weights.gravity = 0.0     # no global gravity in space; forces come from the fields
    st.particle_size = size
    st.size_random = 0.92
    st.render_type = "OBJECT"
    st.instance_object = instance
    st.use_rotations = True
    st.rotation_factor_random = 1.0
    st.phase_factor_random = 2.0
    st.angular_velocity_mode = "RAND"
    st.angular_velocity_factor = 1.6
    st.display_method = "DOT"
    st.display_percentage = 20
    return st


def build_debris(coll, tl, quality):
    """Ring emitter riding the growing contact circle; throws rock and embers radially."""
    c0 = tl.contact
    mesh = bpy.data.meshes.new("FX_DebrisEmitterMesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=1.0, radius2=1.0, depth=0.5)
    bm.to_mesh(mesh)
    bm.free()
    emitter = bpy.data.objects.new("FX_DebrisEmitter", mesh)
    utils.link_obj(emitter, coll)
    emitter.rotation_euler = (0.0, math.radians(90.0), 0.0)   # ring axis along X: normals radial in the contact plane
    emitter.show_instancer_for_render = False
    emitter.display_type = "WIRE"
    for f in range(c0 - 1, c0 + tl.sec(2.6) + 2, 2):
        rc = max(simulations.contact_radius(f, tl), 0.05)
        utils.key(emitter, "scale", f, (rc, rc, 1.0))
    utils.set_interpolation(emitter, "LINEAR")

    rock = _source("FX_RockSource", _rock_mesh("FX_RockMesh", 1), coll, materials.build_debris_rock())
    ember_mesh = bpy.data.meshes.new("FX_EmberMesh")
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    bm.to_mesh(ember_mesh)
    bm.free()
    ember = _source("FX_EmberSource", ember_mesh, coll, materials.build_ember())

    life = (tl.end - c0) + tl.sec(1.0)
    rocks = emitter.modifiers.new("Debris", "PARTICLE_SYSTEM").particle_system
    _configure(rocks, quality["debris"], tl, 11, 0.07, 2.6, 2.4, life, 0.2, rock)
    embers = emitter.modifiers.new("Embers", "PARTICLE_SYSTEM").particle_system
    _configure(embers, quality["embers"], tl, 23, 0.016, 4.2, 4.0, tl.sec(4.5), 0.6, ember)
    return dict(emitter=emitter, sources=[rock, ember])


def build_dust_motes(coll, tl, centre):
    """Fine floating dust between lens and subject. Three sheets drift at different rates."""
    rng = random.Random(4)
    mat = materials.build_dust_mote()
    sheets = []
    per_sheet = max(config.DUST_MOTE_COUNT // 3, 1)
    for s_idx in range(3):
        mesh = bpy.data.meshes.new(f"LIVE_DustSheet{s_idx}Mesh")
        bm = bmesh.new()
        for _ in range(per_sheet):
            pos = Vector((rng.uniform(-0.8, 0.8), rng.uniform(-0.75, 0.35), rng.uniform(-0.6, 0.6)))
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rng.uniform(0.0004, 0.0012),
                                       matrix=Matrix.Translation(pos))
        bm.to_mesh(mesh)
        bm.free()
        ob = bpy.data.objects.new(f"LIVE_DustSheet{s_idx}", mesh)
        utils.link_obj(ob, coll)
        ob.data.materials.append(mat)
        utils.ray_visibility(ob, shadow=False)
        drift = Vector((rng.uniform(-0.03, 0.03), rng.uniform(-0.01, 0.01), rng.uniform(0.01, 0.045)))
        seconds = tl.plate_frames / tl.fps
        utils.key(ob, "location", tl.sc3_start, tuple(Vector(centre) - drift * seconds * 0.5))
        utils.key(ob, "location", tl.sc3_end, tuple(Vector(centre) + drift * seconds * 0.5))
        utils.key(ob, "rotation_euler", tl.sc3_start, (0.0, 0.0, 0.0))
        utils.key(ob, "rotation_euler", tl.sc3_end,
                  (math.radians(rng.uniform(-3, 3)), math.radians(rng.uniform(-3, 3)), math.radians(rng.uniform(-6, 6))))
        utils.set_interpolation(ob, "LINEAR")
        sheets.append(ob)
    return sheets
