"""Instanced vegetation, boulders, grass, valley road/stream and baked falling debris + dust."""
import bpy, bmesh
import numpy as np
from config import *
from terrain_generation import fbm, vnoise, to_sphere, smooth
from mountain_landscapes import height_A, colour_A, project_ref
from planetary_materials import simple, lin
from atmosphere import ico, puff
import library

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

def surface(x, y):
    h = height_A(x, y)
    return to_sphere(x, y, h), h

def trees(coll):
    meshes = library.meshes("fir_sapling", ["fir_sapling_a", "fir_sapling_b", "fir_sapling_c"], tint=0.42, decimate=0.11, dense=3)
    # candidates: uniform in screen columns, denser near the camera
    n = 220000
    d = np.exp(rng.uniform(np.log(0.9), np.log(7.5), n))
    x = rng.uniform(-0.75, 0.78, n) * d
    h = height_A(x, d)
    gx = (height_A(x + 0.03, d) - h) / 0.03
    gy = (height_A(x, d + 0.03) - h) / 0.03
    forest = fbm(x * 1.6, d * 1.6, 5, 106) + 0.2 * (fbm(x * 30, d * 30, 3, 103) - 0.5)
    clump = vnoise(x * 11, d * 11, 400)
    keep = (((forest > 0.515) & (d > 2.6)) | ((forest > 0.55) & (d <= 2.6)) | (((clump > 0.62) & (d < 3.6)))) & (h < 1.75) & (np.hypot(gx, gy) < 1.5)
    keep &= np.hypot(x - LEDGE_X, d - LEDGE_D) > 0.16
    keep &= rng.random(n) < np.where(d < 3.6, 0.95 * smooth(clump, 0.42, 0.66), 0.8)
    idx = np.nonzero(keep)[0][rng.permutation(keep.sum())][:22000]
    pos = to_sphere(x[idx], d[idx], h[idx] - 0.003)
    sz = rng.uniform(0.032, 0.07, len(idx)) * np.where(d[idx] < 3.2, 1.35, 1.0)
    library.scatter(coll, "forest", meshes, pos, np.c_[np.zeros((len(idx), 2)), rng.uniform(0, 6.3, len(idx))],
                    np.c_[sz * 0.68, sz * 0.68, sz * rng.uniform(1.15, 1.75, len(idx))])
    print("trees", len(idx))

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
    """Scanned grass tufts and mossy rocks around the performer (true metre scale)."""
    tufts = library.meshes("grass_bermuda_01", [f"grass_bermuda_01_{n}" for n in
                           ("medium_a", "medium_b", "medium_c", "medium_e", "seedling_a", "seedling_c", "small_a",
                            "small_b", "small_c", "small_f", "medium_d", "seedling_b")], tint=0.95)
    rocks = library.meshes("rock_moss_set_01", [f"rock_moss_set_01_rock0{i}" for i in range(1, 7)], unit="width", decimate=0.35)
    h0 = height_A(np.array([LEDGE_X]), np.array([LEDGE_D]))[0]

    def place(x, y):
        r = np.hypot(x - LEDGE_X, y - LEDGE_D)
        w = smooth(r, 0.002, 0.045)
        return to_sphere(x, y, height_A(x, y) * w + h0 * (1 - w))

    def disc(n, rmin, rmax):
        r = np.sqrt(rng.uniform(rmin ** 2, rmax ** 2, n))
        a = rng.uniform(0, 2 * np.pi, n)
        return LEDGE_X + r * np.sin(a), LEDGE_D + r * np.cos(a), r

    P, Ro, S = [], [], []
    for n, rmin, rmax, lo, hi in ((9000, 0.0, 0.009, 0.05, 0.15), (7000, 0.008, 0.03, 0.1, 0.32), (2500, 0.028, 0.075, 0.25, 0.6)):
        x, y, r = disc(n, rmin, rmax)
        keep = fbm(x * 900, y * 900, 3, 640) + rng.uniform(-0.12, 0.12, n) > 0.46
        x, y = x[keep], y[keep]
        s = rng.uniform(lo, hi, len(x)) * (0.6 + 0.8 * vnoise(x * 350, y * 350, 641)) * 0.001      # metres -> km
        P.append(place(x, y)); S.append(np.c_[s, s, s])
        Ro.append(np.c_[rng.uniform(-0.15, 0.15, (len(x), 2)), rng.uniform(0, 6.3, len(x))])
    library.scatter(coll, "meadow_tufts", tufts, np.vstack(P), np.vstack(Ro), np.vstack(S))
    P, Ro, S = [], [], []
    for n, rmin, rmax, lo, hi in ((380, 0.0005, 0.012, 0.05, 0.22), (300, 0.007, 0.04, 0.2, 0.9), (90, 0.018, 0.09, 1.2, 4.5)):
        x, y, r = disc(n, rmin, rmax)
        s = rng.uniform(lo, hi, n) * 0.001
        s = np.where(r < 0.002, np.minimum(s, 0.00014), s)
        pos = place(x, y)
        pos[:, 2] -= s * 0.09
        P.append(pos); S.append(np.c_[s, s, s * rng.uniform(0.7, 1.1, n)])
        Ro.append(np.c_[rng.uniform(-0.2, 0.2, (n, 2)), rng.uniform(0, 6.3, n)])
    library.scatter(coll, "ledge_stones", rocks, np.vstack(P), np.vstack(Ro), np.vstack(S))

def ribbon(coll, name, pixels, width, mat, lift):
    pts = np.array([project_ref(px, py) for px, py in pixels])
    t = np.linspace(0, 1, len(pts))
    tt = np.linspace(0, 1, 500)
    x, y = np.interp(tt, t, pts[:, 0]), np.interp(tt, t, pts[:, 1])
    x = x + (fbm(tt * 25, tt * 7, 3, 500) - 0.5) * 0.025
    dx, dy = np.gradient(x), np.gradient(y)
    L = np.hypot(dx, dy) + 1e-9
    verts = []
    for side in (-1, 1):
        xx, yy = x - side * dy / L * width / 2, y + side * dx / L * width / 2
        verts.append(to_sphere(xx, yy, height_A(xx, yy) + lift))
    v = np.concatenate(verts)
    n = len(tt)
    faces = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], faces)
    me.materials.append(mat)
    return obj(coll, name, me, (0, 0, 0))

def valley_details(coll):
    road = simple("road", (164, 150, 122), variation=0.6, scale=400.0)
    water = simple("stream", (196, 214, 226), rough=0.25, variation=0.5)
    ribbon(coll, "road", [(445,752),(485,733),(530,716),(575,705),(615,694),(655,682),(672,668),(668,652),(690,640),(705,634)], 0.0042, road, 0.004)
    ribbon(coll, "road_r", [(935,702),(975,690),(1015,681),(1035,670),(1066,662)], 0.0035, road, 0.004)
    ribbon(coll, "stream", [(935,752),(920,728),(925,708),(955,695),(1000,686),(1060,662),(1095,645),(1120,622)], 0.0045, water, 0.004)

def debris_and_dust(coll, puff_mat):
    """Baked (keyframed) rock fall torn from the incoming surface and dust between the worlds."""
    meshes = library.meshes("rock_moss_set_01", [f"rock_moss_set_01_rock0{i}" for i in range(1, 7)], tint=0.6, unit="width", decimate=0.35)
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
        o = obj(coll, f"debris_{i}", meshes[i % 6], (x, d, z0), (s * 2, s * 1.6, s * 1.6))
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
