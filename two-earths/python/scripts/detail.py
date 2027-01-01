"""High-polygon vegetation and rock geometry.

conifer_hi: a spruce built from a tapered trunk, whorled branch tiers, each branch carrying sub-branches
and needle fronds (thousands of triangles per tree, all procedurally seeded).
rock_hi: a boulder with fractal displacement and a flattened, fractured silhouette.
"""
import bpy
import numpy as np
from terrain_generation import fbm, vnoise

def _tube(verts, faces, centre, axis_pts, radii, sides, rng):
    base = len(verts)
    n = len(axis_pts)
    for k in range(n):
        c = axis_pts[k]
        for s in range(sides):
            a = 2 * np.pi * s / sides
            verts.append((c[0] + radii[k] * np.cos(a), c[1] + radii[k] * np.sin(a), c[2]))
    for k in range(n - 1):
        for s in range(sides):
            a0 = base + k * sides + s
            a1 = base + k * sides + (s + 1) % sides
            faces.append((a0, a1, a1 + sides, a0 + sides))
    return base

def _ribbon(verts, faces, pts, widths, rng):
    """Triangle-strip frond along a curve, each segment a quad with a little twist."""
    base = len(verts)
    for k, p in enumerate(pts):
        d = pts[min(k + 1, len(pts) - 1)] - pts[max(k - 1, 0)]
        d = d / (np.linalg.norm(d) + 1e-9)
        side = np.cross(d, [0, 0, 1.0])
        side /= np.linalg.norm(side) + 1e-9
        w = widths[k] * (1 + 0.15 * rng.uniform(-1, 1))
        verts.append(tuple(p - side * w))
        verts.append(tuple(p + side * w))
    for k in range(len(pts) - 1):
        a, b = base + 2 * k, base + 2 * k + 1
        c, d = base + 2 * k + 3, base + 2 * k + 2
        faces.append((a, b, c, d))
    return base

def conifer_hi(name, mat, seed, tiers=16):
    rng = np.random.default_rng(seed)
    verts, faces = [], []
    # trunk: 8-sided taper
    z = np.linspace(0.0, 0.92, 12)
    _tube(verts, faces, (0, 0, 0), [(0, 0, v) for v in z], np.linspace(0.028, 0.006, 12), 8, rng)
    for t in range(tiers):
        frac = t / tiers
        zt = 0.08 + frac * 0.84
        reach = 0.27 * (1 - frac) ** 0.85 + 0.03
        nb = 9 + int(6 * (1 - frac))
        for b in range(nb):
            a = 2 * np.pi * (b + 0.5 * (t % 2)) / nb + rng.uniform(-0.12, 0.12)
            droop = rng.uniform(0.18, 0.38)
            L = reach * rng.uniform(0.8, 1.08)
            k = np.linspace(0, 1, 9)
            # primary branch spine, arcing down then tipping up
            rr = L * k
            zz = zt - droop * L * k ** 2 + 0.04 * L * np.sin(np.pi * k)
            spine = np.stack([rr * np.cos(a), rr * np.sin(a), zz], 1)
            _ribbon(verts, faces, spine, np.linspace(0.026, 0.006, 9) * (0.8 + 0.4 * frac), rng)
            # sub-branches (needle sprays) on the primary
            for j in range(3):
                kk = rng.uniform(0.25, 0.9)
                p0 = spine[int(kk * 8)]
                sa = a + rng.choice([-1, 1]) * rng.uniform(0.55, 1.1)
                sl = L * rng.uniform(0.35, 0.55) * (1 - kk)
                s = np.linspace(0, 1, 6)
                sp = np.stack([p0[0] + sl * s * np.cos(sa), p0[1] + sl * s * np.sin(sa),
                               p0[2] - 0.35 * sl * s ** 2], 1)
                _ribbon(verts, faces, sp, np.linspace(0.012, 0.002, 6), rng)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    me.materials.append(mat)
    return me

def rock_hi(name, mat, seed, subdiv=4):
    bm_verts = None
    me = bpy.data.meshes.new(name)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    co = np.array([v.co for v in bm.verts])
    rng = np.random.default_rng(seed)
    # fractal displacement: large facets + fine grain, then a flattened, fractured silhouette
    lg = fbm(co[:, 0] * 1.6 + seed, co[:, 1] * 1.6 + co[:, 2], 5, seed)
    fine = vnoise(co[:, 0] * 9 + seed, co[:, 1] * 9 + co[:, 2] * 7, seed + 3)
    k = 1 + 0.55 * (lg - 0.5) + 0.12 * (fine - 0.5)
    k *= rng.uniform(0.95, 1.05, len(co))
    for v, s in zip(bm.verts, k):
        v.co = v.co * float(s)
        v.co.z *= 0.72
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    me.materials.append(mat)
    return me
