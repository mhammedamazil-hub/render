"""Planet break-up: each Earth is pre-fractured into thick crust shards with molten walls over a
molten core. All motion is baked to keyframes (no live solver, no cache files)."""
import bpy, bmesh
import numpy as np
from config import *


def make_mesh(name, verts, faces_idx, loop_start, attrs):
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.astype(np.float32).ravel())
    me.loops.add(len(faces_idx))
    me.loops.foreach_set("vertex_index", faces_idx.astype(np.int32))
    me.polygons.add(len(loop_start))
    me.polygons.foreach_set("loop_start", loop_start.astype(np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(loop_start), bool))
    me.update(calc_edges=True)
    for nm, (kind, data) in attrs.items():
        a = me.attributes.new(nm, kind, "POINT")
        a.data.foreach_set({"FLOAT": "value", "FLOAT_COLOR": "color", "FLOAT_VECTOR": "vector"}[kind],
                           data.astype(np.float32).ravel())
    return me
from atmosphere import ico, puff
from planetary_materials import lin, lava
from particles import boulder_mesh
from planetary_materials import simple

rng = np.random.default_rng(99)
I = SHOT["impact"]

def show_between(o, a, b=None):
    for f, hidden in [(1, a > 1), (a, False)] + ([(b, True)] if b else []):
        o.hide_render = o.hide_viewport = hidden
        o.keyframe_insert("hide_render", frame=f)
        o.keyframe_insert("hide_viewport", frame=f)

def unit_sphere():
    me = ico("frag_src", 6, 1.0)
    v = np.array([p.co for p in me.vertices], np.float64)
    f = np.array([list(p.vertices) for p in me.polygons])
    bpy.data.meshes.remove(me)
    return v, f

def shards(coll, planet_index, crust_mat, molten, z_centre_at_impact):
    V, F = unit_sphere()
    sign = 1 if planet_index == 0 else -1          # contact pole direction
    pole = np.array([0, 0, sign])
    seeds = rng.normal(size=(150, 3))
    seeds[:70] = pole * 1.4 + rng.normal(size=(70, 3)) * 0.75   # finer rubble around the contact
    seeds /= np.linalg.norm(seeds, axis=1)[:, None]
    cent = V[F].mean(1)
    cent /= np.linalg.norm(cent, axis=1)[:, None]
    # jagged fracture lines: perturb lookup directions before the nearest-seed test
    warp = np.stack([np.sin(cent @ k * 23 + p) for k, p in ((np.array([1, .3, .2]), 0), (np.array([.2, 1, -.4]), 2), (np.array([-.3, .2, 1]), 4))], 1)
    warp += 0.5 * np.stack([np.sin(cent @ k * 61 + p) for k, p in ((np.array([.5, -1, .3]), 1), (np.array([1, .6, -.5]), 3), (np.array([.1, .4, 1]), 5))], 1)
    label = np.argmax((cent + 0.045 * warp) @ seeds.T, axis=1)
    out = []
    centre = np.array([0, 0, z_centre_at_impact])
    for s in range(len(seeds)):
        faces = F[label == s]
        if len(faces) < 3:
            continue
        ids, local = np.unique(faces, return_inverse=True)
        local = local.reshape(-1, 3)
        n = len(ids)
        depth = R * rng.uniform(0.14, 0.34)
        outer = V[ids] * R
        inner = V[ids] * (R - depth)
        edges = {}
        for tri in local:
            for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                edges[(a, b)] = True
        walls = [(b, a, a + n, b + n) for (a, b) in edges if (b, a) not in edges]
        verts = np.vstack([outer, inner])
        idx = np.concatenate([local.ravel(), (local[:, ::-1] + n).ravel(), np.array(walls).ravel()])
        nt = len(local)
        ls = np.concatenate([np.arange(2 * nt) * 3, 6 * nt + np.arange(len(walls)) * 4])
        origin = outer.mean(0) - V[ids].mean(0) * depth / 2
        me = make_mesh(f"shard_{planet_index}_{s}", verts - origin, idx, ls, {
            "pp": ("FLOAT_VECTOR", verts), "local": ("FLOAT", np.zeros(2 * n)),
            "fade": ("FLOAT", np.zeros(2 * n)), "col": ("FLOAT_COLOR", np.ones((2 * n, 4)))})
        me.materials.append(crust_mat)
        me.materials.append(molten)
        mi = np.zeros(len(ls), np.int32)
        mi[nt:] = 1
        me.polygons.foreach_set("material_index", mi)
        me.polygons.foreach_set("use_smooth", np.arange(len(ls)) < nt)
        o = bpy.data.objects.new(me.name, me)
        coll.objects.link(o)
        animate_shard(o, origin, centre, pole)
        out.append(o)
    return out

def animate_shard(o, origin, centre, pole):
    u = origin / np.linalg.norm(origin)
    ang = np.arccos(np.clip(u @ pole, -1, 1))        # 0 at the contact point
    delay = ang / np.pi * 120 + rng.uniform(0, 10)
    lateral = u - pole * (u @ pole)
    lateral /= np.linalg.norm(lateral) + 1e-9
    close = np.exp(-(ang / 0.9) ** 2)
    vel = u * (13 + 18 * rng.random()) + lateral * 46 * close - pole * 5 * close + rng.normal(0, 3.5, 3)
    spin = rng.normal(0, 0.0045, 3)
    show_between(o, I)
    for f in [I] + list(range(I + 8, FRAME_END + 1, 16)) + [FRAME_END]:
        t = f - I
        # the planets keep driving into each other, then momentum is spent
        drive = -pole * 1300.0 * (1 - np.exp(-t / 110.0))
        k = max(t - delay, 0.0)
        k = k * k / (k + 35.0)
        o.location = centre + origin + drive * (1 - 0.35 * close) + vel * k
        o.rotation_euler = tuple(spin * k)
        o.keyframe_insert("location", frame=f)
        o.keyframe_insert("rotation_euler", frame=f)

def build(coll_a, coll_b, mat_a, mat_b, intact_a, intact_b, puff_mat, coll_fx):
    molten = lava()
    shards(coll_a, 0, mat_a, molten, -R)
    shards(coll_b, 1, mat_b, molten, R)
    for o in intact_a + intact_b:
        shell = o.name.endswith(("_clouds", "_limb"))
        show_between(o, 1, I + 34 if shell else I)
    core_me = ico("core", 6, R * 0.6)
    core_me.materials.append(molten)
    for i, (coll, z, sg) in enumerate(((coll_a, -R, 1), (coll_b, R, -1))):
        o = bpy.data.objects.new(f"core_{i}", core_me)
        coll.objects.link(o)
        show_between(o, I)
        for f in range(I, FRAME_END + 1, 24):
            t = (f - I) / (FRAME_END - I)
            o.location = (0, 0, z - sg * 1500 * (1 - np.exp(-(f - I) / 110)))
            s = 1 - 0.45 * t
            o.scale = (s * (1 + 0.4 * t), s * (1 + 0.4 * t), s * (1 - 0.2 * t))
            o.keyframe_insert("location", frame=f); o.keyframe_insert("scale", frame=f)
    # ejecta curtain of boulders from the contact plane
    rock = simple("ejecta_rock", (84, 66, 54), variation=0.9, scale=0.01)
    meshes = [boulder_mesh(f"ejecta_{i}", rock, 200 + i) for i in range(6)]
    for i in range(1300):
        a = rng.uniform(0, 2 * np.pi)
        d = np.array([np.cos(a), np.sin(a), rng.normal(0, 0.28)])
        speed = rng.gamma(3.0, 9.0)
        start = I + int(rng.uniform(0, 45))
        s = rng.uniform(25, 120) * (2.5 if i % 97 == 0 else 1)
        o = bpy.data.objects.new(f"ejecta_{i}", meshes[i % 6])
        o.scale = (s, s * 0.75, s * 0.6)
        coll_fx.objects.link(o)
        show_between(o, start)
        r0 = rng.uniform(100, 1800)
        for f in list(range(start, FRAME_END, 36)) + [FRAME_END]:
            t = f - start
            o.location = d * (r0 + speed * t * 1.5)
            o.rotation_euler = (t * 0.02, a, t * 0.013)
            o.keyframe_insert("location", frame=f); o.keyframe_insert("rotation_euler", frame=f)
    # dust/vapour clouds and the incandescent contact flash
    mesh = ico("ejecta_dust_mesh", 4)
    mesh.materials.append(puff_mat)
    for i in range(240):
        hot = i < 55
        a = rng.uniform(0, 2 * np.pi)
        d = np.array([np.cos(a), np.sin(a), rng.normal(0, 0.32)])
        start = I - 6 + int(rng.uniform(0, 50))
        reach = rng.uniform(1500, 5500) if hot else rng.uniform(4000, 15000)
        size = rng.uniform(350, 900) if hot else rng.uniform(800, 2100)
        col = lin((255, 150, 62)) if hot else lin((150, 120, 100) if i % 3 else (104, 88, 80))
        peak = 0.75 if hot else 0.42
        o = puff(coll_fx, mesh, f"impact_cloud_{i}", (0, 0, 0), (1, 1, 1), (*col[:3], 0))
        show_between(o, start)
        for k, (dt, al) in enumerate(((0, 0.0), (10, peak), (70, peak * 0.85), (150, peak * 0.65), (FRAME_END - start, peak * (0.2 if hot else 0.55)))):
            prog = 1 - np.exp(-dt / 120.0)
            o.location = d * (200 + reach * prog)
            o.scale = (size * (0.25 + prog),) * 3
            o.color = (*col[:3], al)
            for path in ("location", "scale", "color"):
                o.keyframe_insert(path, frame=start + dt)
    # atmosphere shock halo just before contact
    for i in range(70):
        a = i / 70 * 2 * np.pi
        o = puff(coll_fx, mesh, f"precontact_{i}", (700 * np.cos(a), 700 * np.sin(a), 0), (420, 420, 90), (*lin((214, 190, 172))[:3], 0))
        show_between(o, I - 110, I + 60)
        for f, al, r in ((I - 110, 0.0, 300), (I, 0.5, 900), (I + 60, 0.0, 3600)):
            o.location = (r * np.cos(a), r * np.sin(a), 0)
            o.color = (*lin((214, 190, 172))[:3], al)
            o.keyframe_insert("location", frame=f); o.keyframe_insert("color", frame=f)
