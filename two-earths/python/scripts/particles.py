"""Instanced vegetation, boulders, grass, valley road/stream and baked falling debris + dust."""
import bpy, bmesh
import numpy as np
from config import *
from noise import fbm, vnoise, smooth
from planetary_materials import simple, lin
from atmosphere import ico, puff

rng = np.random.default_rng(12)

def obj(coll, name, mesh, loc, scale=(1, 1, 1), rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, mesh)
    o.location, o.scale, o.rotation_euler = loc, scale, rot
    coll.objects.link(o)
    return o

def conifer(name, mat, seed):
    """Unit-height spruce with ragged, drooping branch tiers."""
    r = np.random.default_rng(seed)
    verts, faces = [], []
    tiers, seg = 9, 11
    for t in range(tiers):
        z = 0.08 + t / tiers * 0.86
        rad = 0.24 * (1 - t / tiers) ** 0.8 + 0.025
        base = len(verts)
        for i in range(seg):
            a = 2 * np.pi * (i + 0.5 * (t % 2)) / seg
            k = rad * (1.0 if i % 2 == 0 else 0.55) * r.uniform(0.8, 1.2)
            verts.append((k * np.cos(a), k * np.sin(a), z - 0.035 * (i % 2 == 0)))
        verts.append((0, 0, z + 0.17))
        faces += [(base + i, base + (i + 1) % seg, base + seg) for i in range(seg)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    return me

def boulder_mesh(name, mat, seed):
    me = ico(name, 3)
    co = np.array([v.co for v in me.vertices])
    k = 1 + 0.9 * (fbm(co[:, 0] * 1.7 + seed, co[:, 1] * 1.7 + co[:, 2] * 1.3, 4, seed) - 0.5)
    k = k * np.random.default_rng(seed).uniform(0.9, 1.1, len(co))
    for v, s in zip(me.vertices, k):
        v.co *= float(s)
    for p in me.polygons:
        p.use_smooth = False
    me.materials.append(mat)
    return me

def ledge_detail(coll, centre):
    rock = simple("ledge_rock", (134, 126, 114), variation=0.8, scale=2500.0)
    grass = simple("ledge_grass", (112, 132, 48), variation=0.9, scale=400.0)
    import detail
    rocks = [detail.rock_hi(f"boulder_{i}", rock, 40 + i, subdiv=4) for i in range(5)]
    tuft_v, tuft_f = [], []
    for i in range(16):
        a, l = rng.uniform(0, 6.3), rng.uniform(0.5, 1.0)
        ox, oy = rng.uniform(-0.3, 0.3, 2)
        b = len(tuft_v)
        tuft_v += [(ox - 0.06, oy, 0), (ox + 0.06, oy, 0), (ox + 0.35 * np.cos(a), oy + 0.35 * np.sin(a), l)]
        tuft_f.append((b, b + 1, b + 2))
    tuft = bpy.data.meshes.new("tuft")
    tuft.from_pydata(tuft_v, [], tuft_f)
    tuft.materials.append(grass)
    def place(n, rmin, rmax):
        r = np.sqrt(rng.uniform(rmin ** 2, rmax ** 2, n))
        a = rng.uniform(0, 2 * np.pi, n)
        x, y = LEDGE_X + r * np.sin(a), LEDGE_D + r * np.cos(a)
        return np.stack([x, y, np.full(n, float(centre[2]))], -1)
    for j, p in enumerate(place(3200, 0.0006, 0.022)):
        s = rng.uniform(0.00006, 0.00019)
        obj(coll, f"tuft_{j}", tuft, p, (s, s, s * 0.9), (0, 0, rng.uniform(0, 6.3)))
    for j, p in enumerate(place(700, 0.0016, 0.05)):
        s = rng.uniform(0.00005, 0.00022) * (3.5 if j % 45 == 0 else 1)
        obj(coll, f"stone_{j}", rocks[j % 5], p, (s * 1.4, s, s * 0.65), tuple(rng.uniform(-0.4, 3, 3)))

def debris_and_dust(coll, puff_mat):
    """Baked (keyframed) rock fall torn from the incoming surface and dust between the worlds."""
    rock = simple("debris_rock", (92, 82, 74), variation=0.8, scale=8.0)
    meshes = [boulder_mesh(f"debris_{i}", rock, 70 + i) for i in range(6)]
    for i in range(420):
        start = int(rng.uniform(370, 690))
        near = i < 90
        if near:   # pieces drifting past the camera on the push-in
            d = rng.uniform(0.8, 5.0)
            x = rng.uniform(-0.15, 0.75) * d
            if abs(x - LEDGE_X) < 0.25:
                x += 0.6
            z0 = rng.uniform(1.8, 3.4)
            s = rng.uniform(0.004, 0.016)
        else:
            d = rng.uniform(7, 24)
            x = rng.uniform(-0.62, 0.62) * d
            z0 = rng.uniform(3.5, 7.5)
            s = rng.uniform(0.02, 0.11) * (2.2 if i % 31 == 0 else 1)
        o = obj(coll, f"debris_{i}", meshes[i % 6], (x, d, z0), (s, s * 0.8, s * 0.65))
        vx, vz = rng.uniform(-0.002, 0.002), -rng.uniform(0.003, 0.011) * (0.4 if near else 1)
        spin = rng.uniform(-0.08, 0.08, 3)
        o.hide_render = o.hide_viewport = True
        o.keyframe_insert("hide_render", frame=1); o.keyframe_insert("hide_viewport", frame=1)
        o.hide_render = o.hide_viewport = False
        o.keyframe_insert("hide_render", frame=start); o.keyframe_insert("hide_viewport", frame=start)
        o.hide_render = o.hide_viewport = True
        o.keyframe_insert("hide_render", frame=860); o.keyframe_insert("hide_viewport", frame=860)
        for f in list(range(start, 860, 40)) + [860]:
            k = f - start
            o.location = (x + vx * k, d, max(z0 + vz * k, 0.2))
            o.rotation_euler = tuple(spin * k)
            o.keyframe_insert("location", frame=f)
            o.keyframe_insert("rotation_euler", frame=f)
    mesh = ico("dust_mesh", 3)
    mesh.materials.append(puff_mat)
    for i in range(110):
        d = rng.uniform(8, 27)
        x = rng.uniform(-0.6, 0.6) * d
        z = rng.uniform(2.0, 4.6)
        s = rng.uniform(0.35, 1.2)
        o = puff(coll, mesh, f"dust_{i}", (x, d, z), (s * 1.8, s * 1.4, s * 0.55), (*lin((178, 176, 178))[:3], 0.0))
        for f, a in ((1, 0.0), (390, 0.0), (480, 0.18), (720, 0.24), (860, 0.18), (900, 0.0)):
            o.color = (*lin((178, 176, 178))[:3], a)
            o.keyframe_insert("color", frame=f)
        for f, k in ((390, 1.0), (860, 2.0)):
            o.scale = (s * 1.8 * k, s * 1.4 * k, s * 0.55 * k)
            o.keyframe_insert("scale", frame=f)
