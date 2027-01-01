"""TWO EARTHS - incursion shot, built entirely with bpy (Blender 5.0).

    python blender/build.py --still public/renders/hero.png --width 1920 --samples 64
    python blender/build.py --save two_earths.blend
    python blender/build.py --anim /tmp/frames --width 640 --samples 8
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout as L  # noqa: E402
import terrain as T  # noqa: E402

FRAMES = 96


def lin(rgb):
    """sRGB 0-255 -> linear RGBA."""
    c = [v / 255 for v in rgb]
    return tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c) + (1.0,)


# ---------------------------------------------------------------- node helpers
class Tree:
    def __init__(self, tree):
        tree.nodes.clear()
        self.t = tree

    def node(self, kind, inputs=(), **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        for key, val in inputs:
            sock = n.inputs[key]
            if isinstance(val, bpy.types.NodeSocket):
                self.t.links.new(val, sock)
            else:
                sock.default_value = val
        return n

    def math(self, op, a, b=0.5, clamp=False):
        return self.node("ShaderNodeMath", [(0, a), (1, b)], operation=op, use_clamp=clamp).outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        n = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        for i, val in ((0, fac), (6, a), (7, b)):
            if isinstance(val, bpy.types.NodeSocket):
                self.t.links.new(val, n.inputs[i])
            else:
                n.inputs[i].default_value = val
        return n.outputs[2]

    def smooth(self, lo, hi, x):
        return self.node("ShaderNodeMapRange", [(0, x), (1, lo), (2, hi)], interpolation_type="SMOOTHSTEP").outputs[0]

    def noise(self, vec, scale, detail=5.0, rough=.6):
        return self.node("ShaderNodeTexNoise", [("Vector", vec), ("Scale", scale), ("Detail", detail),
                                                ("Roughness", rough)]).outputs["Fac"]

    def scaled(self, vec, s):
        return self.node("ShaderNodeVectorMath", [(0, vec), (1, s)], operation="MULTIPLY").outputs[0]

    def attr(self, name, out="Fac"):
        return self.node("ShaderNodeAttribute", attribute_name=name).outputs[out]

    def box(self, img, vec, metres):
        n = self.node("ShaderNodeTexImage", [("Vector", self.scaled(vec, (1 / metres,) * 3))],
                      image=img, projection="BOX", projection_blend=.25)
        return self.node("ShaderNodeRGBToBW", [(0, n.outputs["Color"])]).outputs[0]


HAZE = lin((122, 154, 188))


def hazed(g, shader, pos, length=21000.0):
    dist = g.node("ShaderNodeVectorMath", [(0, pos)], operation="LENGTH").outputs["Value"]
    d = g.math("MAXIMUM", g.math("SUBTRACT", dist, 550.0), 0.0)
    fac = g.math("SUBTRACT", 1.0, g.math("POWER", math.e, g.math("DIVIDE", d, -length)))
    em = g.node("ShaderNodeEmission", [("Color", HAZE)]).outputs[0]
    return g.node("ShaderNodeMixShader", [(0, fac), (1, shader), (2, em)]).outputs[0]


def load(key):
    img = bpy.data.images.load(os.path.join(T.ASSETS, f"tex_{key}.jpg"), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    return img


PALETTES = {  # grass a/b/dry, rock a/b, snow amount
    "near": dict(g1=(72, 108, 38), g2=(112, 142, 52), dry=(132, 132, 74), r1=(118, 112, 98), r2=(178, 172, 156), snow=0.0, slope=.24),
    "mid": dict(g1=(68, 112, 44), g2=(122, 158, 60), dry=(128, 130, 72), r1=(152, 147, 136), r2=(228, 220, 202), snow=0.0, slope=.34),
    "brown": dict(g1=(54, 86, 42), g2=(96, 122, 56), dry=(122, 118, 76), r1=(140, 112, 100), r2=(232, 200, 176), snow=.4, slope=.36),
    "far": dict(g1=(62, 104, 50), g2=(104, 140, 62), dry=(110, 116, 72), r1=(112, 114, 106), r2=(164, 162, 150), snow=0.0, slope=.36),
    "snow": dict(g1=(60, 82, 62), g2=(84, 104, 78), dry=(104, 108, 96), r1=(100, 106, 116), r2=(160, 164, 170), snow=1.0, slope=.36),
}


def terrain_material(kind, crest_z, height):
    p = PALETTES[kind]
    mat = bpy.data.materials.new(f"ground_{kind}_{int(crest_z)}")
    g = Tree(mat.node_tree)
    geo = g.node("ShaderNodeNewGeometry")
    pos = g.scaled(geo.outputs["Position"], (1000.0,) * 3)   # shot world is km; the material was authored in metres
    sep = g.node("ShaderNodeSeparateXYZ", [(0, pos)]).outputs
    nz = g.node("ShaderNodeSeparateXYZ", [(0, geo.outputs["True Normal"])]).outputs["Z"]
    grass_tex, rock_tex, scree_tex = load("grass"), load("rock"), load("scree")
    unit = height / 700

    big = g.noise(pos, 1 / (190 * unit), 5)
    mid = g.noise(pos, 1 / (48 * unit), 6, .68)
    fine = g.noise(pos, 1 / (7 * unit), 4, .7)
    grass = g.mix(g.smooth(.40, .62, big), lin(p["g1"]), lin(p["g2"]))
    grass = g.mix(g.smooth(.52, .70, mid), grass, lin(p["dry"]))
    grass = g.mix(g.smooth(.56, .62, g.noise(pos, 1 / (30 * unit), 8, .72)), grass, lin((34, 56, 30)))  # dwarf pine, alder
    gt = g.box(grass_tex, pos, 85 * unit)
    grass = g.mix(1.0, grass, g.node("ShaderNodeCombineColor", [(i, g.math("ADD", g.math("MULTIPLY", gt, 1.5), .45)) for i in range(3)]).outputs[0], "MULTIPLY")
    grass = g.mix(g.smooth(.35, .75, fine), g.mix(.5, grass, (0, 0, 0, 1)), g.mix(.22, grass, lin((190, 200, 110))))

    # rock: texture value + inclined strata + vertical water streaks
    warp = g.math("MULTIPLY", g.noise(pos, 1 / (140 * unit), 3), 90 * unit)
    strata_z = g.math("ADD", g.math("ADD", sep["Z"], g.math("MULTIPLY", sep["X"], .42)), warp)
    strata = g.noise(g.node("ShaderNodeCombineXYZ", [(2, strata_z)]).outputs[0], 1 / (14 * unit), 4, .7)
    streak = g.noise(g.scaled(pos, (1 / (13 * unit), 1 / (30 * unit), 1 / (150 * unit))), 1.0, 5, .65)
    rt = g.box(rock_tex, pos, 120 * unit)
    rock = g.mix(g.smooth(.36, .66, g.math("ADD", g.math("MULTIPLY", strata, .25), g.math("MULTIPLY", streak, .75))),
                 lin(p["r1"]), lin(p["r2"]))
    val = g.math("MULTIPLY_ADD", g.math("POWER", rt, .8), 2.1)
    rock = g.mix(1.0, rock, g.node("ShaderNodeCombineColor", [(i, val) for i in range(3)]).outputs[0], "MULTIPLY")
    rock = g.mix(g.smooth(.57, .66, streak), rock, g.mix(.55, rock, (0.02, 0.022, 0.025, 1)))
    rock = g.mix(g.smooth(.60, .68, mid), rock, g.mix(.4, grass, rock))

    steep = g.smooth(p["slope"] + .08, p["slope"] - .08, g.math("ADD", nz, g.math("MULTIPLY", g.math("SUBTRACT", mid, .5), .9)))
    painted = g.smooth(.30, .70, g.math("ADD", g.attr("rock"), g.math("MULTIPLY", g.math("SUBTRACT", fine, .5), 1.7)))
    painted = g.math("MULTIPLY", painted, g.smooth(.37, .52, g.math("ADD", g.math("MULTIPLY", streak, .5), g.math("MULTIPLY", mid, .5))))
    factor = g.math("MAXIMUM", painted, g.math("MULTIPLY", steep, g.smooth(.44, .60, streak)), True)
    col = g.mix(factor, grass, rock)
    fleck = g.math("MULTIPLY", g.smooth(.66, .72, g.noise(pos, 1 / (3.4 * unit), 2, .5)), g.smooth(.50, .62, mid))
    col = g.mix(g.math("MULTIPLY", fleck, .7), col, lin((176, 172, 158)))        # loose stones in the turf

    sc = g.math("MULTIPLY_ADD", g.box(scree_tex, pos, 45 * unit), 2.0)
    scree = g.mix(1.0, lin((168, 162, 150)), g.node("ShaderNodeCombineColor", [(i, sc) for i in range(3)]).outputs[0], "MULTIPLY")
    col = g.mix(g.smooth(.3, .7, g.math("ADD", g.attr("scree"), g.math("MULTIPLY", g.math("SUBTRACT", mid, .5), 1.4))), col, scree)
    col = g.mix(g.smooth(.35, .75, g.math("ADD", g.attr("forest"), g.math("MULTIPLY", g.math("SUBTRACT", mid, .5), 1.5))),
                col, g.mix(g.smooth(.4, .65, fine), lin((24, 40, 26)), lin((48, 68, 36))))

    # gullies darker, ribs lighter
    cav = g.attr("cav")
    col = g.mix(g.math("MULTIPLY", g.smooth(0.0, -.8, cav), .55), col, (0.012, 0.018, 0.02, 1))
    col = g.mix(g.math("MULTIPLY", g.smooth(.1, .9, cav), .16), col, lin((205, 205, 170)))

    if p["snow"] > 0:
        drift = g.noise(g.scaled(pos, (1 / (60 * unit), 1 / (90 * unit), 1 / (190 * unit))), 1.0, 7, .7)
        high = g.smooth(crest_z - height * (.62 if p["snow"] >= 1 else .22), crest_z - height * .04, sep["Z"])
        amount = g.math("ADD", g.math("MULTIPLY", high, .34 if p["snow"] >= 1 else .10), drift)
        amount = g.math("ADD", amount, g.math("MULTIPLY", g.math("SUBTRACT", nz, .6), .18))
        if p["snow"] < 1:  # narrow snow gullies
            amount = g.math("ADD", g.math("MULTIPLY", high, .12), g.noise(g.scaled(pos, (1 / (14 * unit), 1 / (40 * unit), 1 / (150 * unit))), 1.0, 5, .65))
        sn = g.smooth(.67, .71, amount) if p["snow"] >= 1 else g.smooth(.69, .72, amount)
        col = g.mix(sn, col, lin((238, 242, 248)))

    bump = g.node("ShaderNodeBump", [("Height", g.math("ADD", g.math("MULTIPLY", rt, 1.0), g.math("MULTIPLY", fine, .8))),
                                     ("Distance", 7.0 * unit), ("Strength", g.math("ADD", g.math("MULTIPLY", factor, .65), .25))])
    bsdf = g.node("ShaderNodeBsdfDiffuse", [("Color", col), ("Normal", bump.outputs[0])]).outputs[0]
    g.node("ShaderNodeOutputMaterial", [("Surface", hazed(g, bsdf, pos))])
    return mat


def flat_material(name, colour, rough=False, haze=True):
    mat = bpy.data.materials.new(name)
    g = Tree(mat.node_tree)
    pos = g.scaled(g.node("ShaderNodeNewGeometry").outputs["Position"], (1000.0,) * 3)
    col = colour
    if rough:  # per-tree variation
        rnd = g.node("ShaderNodeObjectInfo").outputs["Random"]
        col = g.mix(rnd, lin((16, 32, 22)), lin((46, 66, 32)))
        col = g.mix(g.smooth(.4, .7, g.noise(pos, .8, 3)), col, g.mix(.5, col, (0, 0, 0, 1)))
    s = g.node("ShaderNodeBsdfDiffuse", [("Color", col)]).outputs[0]
    g.node("ShaderNodeOutputMaterial", [("Surface", hazed(g, s, pos) if haze else s)])
    return mat


# ---------------------------------------------------------------- vegetation
def conifer(seed, mat):
    """Unit-height spruce: drooping, ragged whorls of boughs around a trunk."""
    rng = np.random.default_rng(seed)
    verts, faces = [], []

    def tri(a, b, c):
        n = len(verts)
        verts.extend([a, b, c])
        faces.append((n, n + 1, n + 2))

    tiers = 15
    for i in range(tiers):
        f = i / (tiers - 1)
        zc = .08 + .84 * f
        radius = .21 * (1 - f) ** .85 + .018
        boughs = 9
        for b in range(boughs):
            a = (b + rng.random() * .7 + i * .37) * 2 * math.pi / boughs
            r = radius * (.7 + .6 * rng.random())
            w = 2 * math.pi / boughs * .75
            tip = (math.cos(a) * r, math.sin(a) * r, zc - .045 * (1 - f) - .01)
            lft = (math.cos(a - w) * r * .35, math.sin(a - w) * r * .35, zc + .02)
            rgt = (math.cos(a + w) * r * .35, math.sin(a + w) * r * .35, zc + .02)
            top = (0, 0, zc + .085)
            tri(lft, tip, top)
            tri(tip, rgt, top)
    for a in range(5):
        p, q = a * 2 * math.pi / 5, (a + 1) * 2 * math.pi / 5
        tri((math.cos(p) * .022, math.sin(p) * .022, -.04), (math.cos(q) * .022, math.sin(q) * .022, -.04), (0, 0, 1.0))
    me = bpy.data.meshes.new(f"conifer{seed}")
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    return me


def plant(coll, mesh, pos, height, rng, width=1.0):
    ob = bpy.data.objects.new("tree", mesh)
    ob.location = pos
    w = height * width * (.85 + .35 * rng.random())
    ob.scale = (w, w, height)
    ob.rotation_euler.z = rng.random() * 6.28
    coll.objects.link(ob)


def vegetate(name, spec, data, meshes, coll, rng, quality):
    P, nf = data["P"], data["nf"]
    front = P[:nf]
    u, v = data["u"][:nf], data["v"][:nf]
    # screen-space area of each vertex's cell -> even coverage in the picture
    du = np.gradient(u, axis=1), np.gradient(u, axis=0)
    dv = np.gradient(v, axis=1), np.gradient(v, axis=0)
    area = np.abs(du[0] * dv[1] - du[1] * dv[0])
    vis = (u > -20) & (u < L.W + 20) & (v < L.H + 20) & (v > 0)
    d = spec["depth"]
    px = float(np.clip(L.F * 21 / d, 3.2, 17))          # tree height in pixels
    forest = data["forest"][:nf]
    clump = T.fbm(u / 26, v / 18, seed=len(name), octaves=4)

    def scatter(weight, per_px, hscale):
        w = (weight * area * vis).ravel()
        total = w.sum()
        count = int(total * per_px)
        if count <= 0:
            return
        ids = rng.choice(w.size, count, p=w / total)
        pts = front.reshape(-1, 3)[ids]
        for p in pts:
            hh = px * hscale * (.6 + .7 * rng.random()) * p[1] / L.F
            jitter = rng.normal(0, 1.0, 2) * p[1] / L.F * 1.2
            plant(coll, meshes[rng.integers(len(meshes))], (p[0] + jitter[0], p[1], p[2] - hh * .08), float(hh), rng, 1.15)

    scatter(forest * T.smooth(-.35, .15, clump), 5.0 / px ** 2 * min(1.0, quality + .2), 1.0)
    sparse = (1 - forest) * (1 - data["rock"][:nf] * .6) * (1 - data["scree"][:nf]) * T.smooth(.18, .45, clump)
    sparse *= T.smooth(.0, .25, data["slope"][:nf]) * (v > np.interp(u, *zip(*spec["pts"])) + 14)
    if name != "snow":
        scatter(sparse, .55 / px ** 2, .85)
        if name in ("right_big", "far_right", "left_green"):
            dots = (1 - forest) * T.smooth(.0, .35, T.fbm(u / 38, v / 30, seed=len(name) + 7))
            dots *= (v > np.interp(u, *zip(*spec["pts"])) + 20) * (1 + 1.5 * (u > 1130))
            scatter(dots, 1.3 / px ** 2, 1.05)


def bvh_of(P):
    """Ray-cast proxy from every second row/column of a layer grid (keeps memory low)."""
    G = P[::2, ::2]
    rows, cols = G.shape[:2]
    idx = np.arange(rows * cols).reshape(rows, cols)
    quads = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    return BVHTree.FromPolygons(G.reshape(-1, 3).tolist(), quads.tolist())


def cast(bvh, u, v):
    d = Vector(((u - L.CX) / L.F, 1.0, (L.HORIZON - v) / L.F)).normalized()
    hit = bvh.ray_cast(Vector((0, 0, 0)), d)
    return hit[0]


def hero_trees(bvhs, meshes, coll, rng):
    for layer, u, v, hpx, count, spread in L.TREE_CLUSTERS:
        for i in range(count):
            uu = u + (rng.random() - .5) * 2 * spread
            vv = v + (rng.random() - .35) * spread * .55
            hit = None
            for drop in range(0, 60, 3):  # slide down until the ray meets the slope
                hit = cast(bvhs[layer], uu, vv + drop)
                if hit is not None:
                    break
            if hit is None:
                continue
            h = hpx * (1.0 if i == 0 else .45 + .6 * rng.random()) * hit.y / L.F
            plant(coll, meshes[rng.integers(len(meshes))], (hit.x, hit.y - 2, hit.z - h * .06), h, rng, .92)


def boulders(bvhs, coll, rng, mat):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1)
    for vert in bm.verts:
        vert.co *= .7 + .6 * rng.random()
    me = bpy.data.meshes.new("boulder")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for layer, polys in L.SCREE.items():
        for poly in polys + L.ROCK.get(layer, []):
            p = np.array(poly)
            lo, hi = p.min(0), p.max(0)
            for _ in range(int((hi - lo).prod() / 20)):
                u, v = lo + rng.random(2) * (hi - lo)
                if not T.inside(np.array([u]), np.array([v]), poly)[0]:
                    continue
                hit = cast(bvhs[layer], u, v)
                if hit is None or layer not in ("fg_center", "fg_right", "fg_left"):
                    continue
                s = (.6 + 2.0 * rng.random() ** 3) * hit.y / L.F
                ob = bpy.data.objects.new("rock", me)
                ob.location = hit
                ob.scale = (s, s, s * .65)
                ob.rotation_euler = tuple(rng.random(3) * 6.28)
                coll.objects.link(ob)


def ribbons(bvhs):
    for i, (layer, colour, width, path) in enumerate(L.RIBBONS):
        pts = np.array(path, float)
        seg = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
        s = np.arange(0, seg[-1], 1.5)
        u = np.interp(s, seg, pts[:, 0]) + T.fbm(s / 9, i * 3.3, seed=5) * 2.2
        v = np.interp(s, seg, pts[:, 1]) + T.fbm(s / 7, i * 5.1, seed=6) * 1.4
        verts, faces = [], []
        last = None
        for k in range(len(s)):
            a = k / max(len(s) - 1, 1)
            du, dv = np.gradient(u)[k], np.gradient(v)[k]
            n = math.hypot(du, dv) + 1e-6
            w = width * .5 * (.55 + .45 * math.sin(a * math.pi) + .3 * float(T.fbm(s[k] / 6, 2.0, seed=8)))
            pair = []
            for side in (-1, 1):
                hit = cast(bvhs[layer], u[k] - dv / n * w * side, v[k] + du / n * w * side)
                if hit is None:
                    break
                pair.append(hit * .9965)
            if len(pair) < 2 or (last and abs(pair[0].y - last) > 60):
                last = None
                continue
            m = len(verts)
            verts.extend(pair)
            if last:
                faces.append((m - 2, m - 1, m + 1, m))
            last = pair[0].y
        me = bpy.data.meshes.new("ribbon")
        me.from_pydata(verts, [], faces)
        c = tuple(int(x * 255) for x in colour)
        me.materials.append(flat_material(f"ribbon{i}", lin(c)))
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("path_or_stream", me))


# ---------------------------------------------------------------- sky
SKY_RECT = (-300, -100, 1644, 756)


def cloud_image(name, clouds, grey, scale=1.6):
    u0, v0, u1, v1 = SKY_RECT
    w, h = int((u1 - u0) * scale), int((v1 - v0) * scale)
    u = u0 + (np.arange(w, dtype=np.float32) + .5) / scale
    v = v0 + (np.arange(h, dtype=np.float32) + .5) / scale
    u, v = np.meshgrid(u, v)
    rgb = np.zeros((h, w, 3), np.float32)
    alpha = np.zeros((h, w), np.float32)
    puff = T.fbm(u / 44, v / 24, seed=201, octaves=4)
    fine = T.fbm(u / 9, v / 7.5, seed=202, octaves=4)
    wx, wy = T.fbm(u / 55, v / 30, seed=203) * 11, T.fbm(u / 55, v / 30, seed=204) * 6
    for cu, cv, hw, hh, dens in clouds:
        du = (u + wx - cu) / hw
        dv = (v + wy - cv) / (hh * np.where(v + wy < cv, .92, .45))
        body = 1 - np.sqrt(du * du + dv * dv) + puff * (.85 if grey else .2) + fine * (.3 if grey else .06)
        a = T.smooth(-.02, .55 if grey else .36, body) * dens * (1 - T.smooth(1.25, 1.6, np.abs(du)))
        if grey:
            shade = np.clip(.5 + puff * .55 + fine * .25, 0, 1)[..., None]
            c = np.array([112, 117, 126], np.float32) * (1 - shade) + np.array([188, 190, 194], np.float32) * shade
            a = a * .93
        else:
            lift = np.clip(.62 - (v - cv) / (hh * 1.5) + puff * .35 + fine * .22, 0, 1)[..., None]
            c = np.array([158, 172, 192], np.float32) * (1 - lift) + np.array([230, 230, 227], np.float32) * lift
        m = (a > alpha)[..., None]
        rgb = np.where(m, c, rgb)
        alpha = np.maximum(alpha, a)
    img = bpy.data.images.new(name, w, h, alpha=True)
    rgba = np.dstack([rgb / 255, alpha]).astype(np.float32)[::-1]
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


def screen_uv(g, direction):
    """Direction -> texture coordinate of the painted sky rectangle."""
    sep = g.node("ShaderNodeSeparateXYZ", [(0, direction)]).outputs
    y = g.math("MAXIMUM", sep["Y"], .05)
    u = g.math("ADD", g.math("MULTIPLY", g.math("DIVIDE", sep["X"], y), L.F), L.CX)
    v = g.math("SUBTRACT", L.HORIZON, g.math("MULTIPLY", g.math("DIVIDE", sep["Z"], y), L.F))
    u0, v0, u1, v1 = SKY_RECT
    tu = g.math("DIVIDE", g.math("SUBTRACT", u, u0), u1 - u0)
    tv = g.math("SUBTRACT", 1.0, g.math("DIVIDE", g.math("SUBTRACT", v, v0), v1 - v0))
    return g.node("ShaderNodeCombineXYZ", [(0, tu), (1, tv)]).outputs[0], v


def world():
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    g = Tree(w.node_tree)
    d = g.node("ShaderNodeTexCoord").outputs["Generated"]
    uv, v = screen_uv(g, d)
    ramp = g.node("ShaderNodeValToRGB", [(0, g.math("DIVIDE", g.math("ADD", v, 100.0), 700.0, True))])
    stops = [(-100, (88, 112, 140)), (180, (108, 138, 170)), (270, (111, 141, 175)), (340, (119, 151, 185)),
             (410, (134, 167, 199)), (480, (159, 188, 212)), (600, (172, 196, 215))]
    els = ramp.color_ramp.elements
    while len(els) < len(stops):
        els.new(.5)
    for e, (sv, c) in zip(els, stops):
        e.position, e.color = (sv + 100) / 700, lin(c)
    cloud = g.node("ShaderNodeTexImage", [("Vector", uv)], image=cloud_image("cumulus", L.CLOUDS, False), extension="CLIP")
    cirrus = g.noise(g.scaled(d, (2.0, 2.0, 11.0)), 2.2, 8, .68)
    col = g.mix(g.math("MULTIPLY", g.smooth(.52, .8, cirrus), .22), ramp.outputs[0], lin((196, 210, 228)))
    col = g.mix(cloud.outputs["Alpha"], col, cloud.outputs["Color"])
    cam = g.node("ShaderNodeLightPath").outputs["Is Camera Ray"]
    strength = g.math("ADD", g.math("MULTIPLY", cam, .38), .62)
    bg = g.node("ShaderNodeBackground", [("Color", col), ("Strength", strength)])
    g.node("ShaderNodeOutputWorld", [("Surface", bg.outputs[0])])


def emission_material(name, build):
    mat = bpy.data.materials.new(name)
    g = Tree(mat.node_tree)
    g.node("ShaderNodeOutputMaterial", [("Surface", build(g))])
    return mat


def camera_only(ob):
    for attr in ("visible_diffuse", "visible_glossy", "visible_shadow", "visible_transmission", "visible_volume_scatter"):
        setattr(ob, attr, False)


def overcast():
    u0, v0, u1, v1 = SKY_RECT
    y = 3000.0
    corners = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
    me = bpy.data.meshes.new("overcast")
    me.from_pydata([((u - L.CX) / L.F * y, y, (L.HORIZON - v) / L.F * y) for u, v in corners], [], [(0, 1, 2, 3)])
    uvs = me.uv_layers.new()
    for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uvs.data[i].uv = c
    img = cloud_image("overcast", L.OVERCAST, True)

    def build(g):
        tex = g.node("ShaderNodeTexImage", image=img, extension="CLIP")
        em = g.node("ShaderNodeEmission", [("Color", tex.outputs["Color"])]).outputs[0]
        tr = g.node("ShaderNodeBsdfTransparent").outputs[0]
        return g.node("ShaderNodeMixShader", [(0, tex.outputs["Alpha"]), (1, tr), (2, em)]).outputs[0]

    me.materials.append(emission_material("overcast", build))
    ob = bpy.data.objects.new("overcast", me)
    bpy.context.scene.collection.objects.link(ob)
    camera_only(ob)
    return ob


# ---------------------------------------------------------------- assembly
def build(quality=1.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    rng = np.random.default_rng(2027)
    veg = bpy.data.collections.new("vegetation")
    scene.collection.children.link(veg)
    tree_mat = flat_material("needles", (0, 0, 0, 1), rough=True)
    meshes = [conifer(i, tree_mat) for i in range(4)]

    bvhs = {}
    for index, (name, spec) in enumerate(L.LAYERS.items()):
        ob, data = T.mountain(name, spec, index + 1, quality)
        crest_z = (L.HORIZON - min(p[1] for p in spec["pts"])) / L.F * spec["depth"]
        ob.data.materials.append(terrain_material(spec["palette"], crest_z, crest_z - spec["floor"]))
        vegetate(name, spec, data, meshes, veg, rng, quality)
        if name in ("center", "left_green", "right_big", "fg_left", "fg_center", "fg_right"):
            bvhs[name] = bvh_of(data["P"])
        del data
        print("layer", name, len(veg.objects), "trees so far", flush=True)
    hero_trees(bvhs, meshes, veg, rng)
    boulders(bvhs, veg, rng, flat_material("boulder", lin((168, 163, 150))))
    ribbons(bvhs)

    earth = T.ceiling(quality)

    def col_emit(g):
        return g.node("ShaderNodeEmission", [("Color", g.attr("col", "Color"))]).outputs[0]

    earth.data.materials.append(emission_material("inverted_earth", col_emit))
    camera_only(earth)
    cloud = overcast()
    world()

    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy, sun.color, sun.angle = 5.2, (1.0, .94, .85), math.radians(.8)
    so = bpy.data.objects.new("sun", sun)
    so.rotation_euler = Vector((-.74, -.30, .56)).normalized().to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(so)

    cam = bpy.data.cameras.new("cam")
    cam.sensor_width, cam.lens = 36.0, L.F * 36.0 / L.W
    cam.shift_y = (L.HORIZON - L.H / 2) / L.W
    cam.clip_end = 60000
    co = bpy.data.objects.new("cam", cam)
    co.rotation_euler = (math.radians(90), 0, 0)
    scene.collection.objects.link(co)
    scene.camera = co

    # animation: slow push over the ridge while the second Earth closes in. Frame 1 = the reference.
    scene.frame_start, scene.frame_end, scene.render.fps = 1, FRAMES, 24
    for f in range(1, FRAMES + 1, 5):
        a = (f - 1) / (FRAMES - 1)
        e = a * a * (3 - 2 * a)
        co.location = (14 * e, 150 * e, 16 * e)
        co.keyframe_insert("location", frame=f)
        for ob in (earth, cloud):
            ob.location = (0, 0, (-750 if ob is earth else -60) * e)
            ob.keyframe_insert("location", frame=f)
    scene.frame_set(1)

    scene.render.engine = "CYCLES"
    c = scene.cycles
    c.device = "CPU"
    c.use_adaptive_sampling, c.adaptive_threshold = True, .02
    c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
    c.max_bounces, c.diffuse_bounces, c.transparent_max_bounces = 4, 2, 8
    scene.render.use_persistent_data = False
    scene.render.filter_size = 1.15
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.0
    return scene


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--still")
    ap.add_argument("--save")
    ap.add_argument("--anim")
    ap.add_argument("--frames", default=f"1:{FRAMES}:1")
    ap.add_argument("--width", type=int, default=1344)
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--quality", type=float, default=1.0, help="mesh density")
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])

    scene = build(a.quality)
    scene.render.resolution_x = a.width
    scene.render.resolution_y = round(a.width * L.H / L.W / 2) * 2
    scene.cycles.samples = a.samples
    if a.save:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.save), compress=True)
    if a.anim:
        scene.render.use_persistent_data = True
    if a.still:
        scene.render.filepath = os.path.abspath(a.still)
        bpy.ops.render.render(write_still=True)
    if a.anim:
        first, last, step = map(int, a.frames.split(":"))
        for f in range(first, last + 1, step):
            scene.frame_set(f)
            scene.render.filepath = os.path.join(os.path.abspath(a.anim), f"f_{f:04d}.png")
            bpy.ops.render.render(write_still=True)
            print("frame", f, flush=True)


if __name__ == "__main__":
    main()
