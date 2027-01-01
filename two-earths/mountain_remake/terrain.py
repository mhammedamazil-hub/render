"""Procedural + elevation-data geometry. Pure numpy; bpy is only used to make the mesh."""
import os

import bpy
import numpy as np

import layout as L

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
_TABLE = np.random.default_rng(11).random(1 << 16).astype(np.float32)


# ---------------------------------------------------------------- noise
def vnoise(x, y, z=0.0, seed=0):
    x, y, z = np.broadcast_arrays(np.asarray(x, np.float32), np.asarray(y, np.float32), np.asarray(z, np.float32))
    xi, yi, zi = (np.floor(a).astype(np.int64) for a in (x, y, z))
    fx, fy, fz = (a - np.floor(a) for a in (x, y, z))
    fx, fy, fz = (f * f * (3 - 2 * f) for f in (fx, fy, fz))

    def h(i, j, k):
        return _TABLE[(((i * 73856093) ^ (j * 19349663) ^ (k * 83492791)) + seed * 2654435761) & 0xFFFF]

    out = 0
    for dk, wz in ((0, 1 - fz), (1, fz)):
        a = h(xi, yi, zi + dk) * (1 - fx) + h(xi + 1, yi, zi + dk) * fx
        b = h(xi, yi + 1, zi + dk) * (1 - fx) + h(xi + 1, yi + 1, zi + dk) * fx
        out = out + (a * (1 - fy) + b * fy) * wz
    return out


def fbm(x, y, z=0.0, seed=0, octaves=4):
    """Signed fractal noise, roughly -1..1."""
    total, amp, norm = 0, 1.0, 0.0
    for o in range(octaves):
        f = 2.03 ** o
        total = total + (vnoise(x * f, y * f, z * f, seed + o * 7) * 2 - 1) * amp
        norm += amp
        amp *= 0.55
    return total / norm * 1.6


def ridged(x, y, z=0.0, seed=0, octaves=4):
    """Sharp-crested fractal noise, 0..1."""
    total, amp, norm = 0, 1.0, 0.0
    for o in range(octaves):
        f = 2.07 ** o
        n = 1 - np.abs(vnoise(x * f, y * f, z * f, seed + o * 13) * 2 - 1)
        total = total + n * n * amp
        norm += amp
        amp *= 0.52
    return total / norm


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- elevation data
_dem = {}


def dem(name):
    if name not in _dem:
        from numpy.lib.stride_tricks import sliding_window_view

        h = np.load(os.path.join(ASSETS, f"dem_{name}.npy"))
        k = 21  # high-pass: keeps gullies and spurs, drops the massif itself
        blur = h
        for ax in (0, 1):
            pad = [(k // 2, k // 2) if i == ax else (0, 0) for i in range(2)]
            blur = sliding_window_view(np.pad(blur, pad, mode="reflect"), k, axis=ax).mean(-1, dtype=np.float32)
        hp = h - blur
        _dem[name] = (h, hp / hp.std())
    return _dem[name]


def sample(a, px, py):
    n = a.shape[0] - 1
    # mirror so any coordinate stays inside the tile without seams
    px, py = (np.abs(np.mod(p, 2 * n) - n) for p in (px, py))
    x0, y0 = np.minimum(px.astype(int), n - 1), np.minimum(py.astype(int), n - 1)
    fx, fy = px - x0, py - y0
    return ((a[y0, x0] * (1 - fx) + a[y0, x0 + 1] * fx) * (1 - fy)
            + (a[y0 + 1, x0] * (1 - fx) + a[y0 + 1, x0 + 1] * fx) * fy)


def inside(u, v, poly):
    hit = np.zeros(u.shape, bool)
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if y1 != y2:
            hit ^= ((y1 > v) != (y2 > v)) & (u < (x2 - x1) * (v - y1) / (y2 - y1) + x1)
    return hit


def paint(u, v, polys, rough=7.0, seed=3):
    """Feathered polygon mask in camera space with a broken-up, natural border."""
    out = np.zeros(u.shape, np.float32)
    if not polys:
        return out
    du = fbm(u / 16, v / 16, seed=seed) * rough + fbm(u / 4, v / 4, seed=seed + 1) * rough * .35
    dv = fbm(u / 16, v / 16, seed=seed + 2) * rough + fbm(u / 4, v / 4, seed=seed + 3) * rough * .35
    for p in polys:
        out = np.maximum(out, inside(u + du, v + dv, p).astype(np.float32))
    return out


# ---------------------------------------------------------------- meshes
def grid_mesh(name, P, attrs):
    """P is (rows, cols, 3); attrs are per-vertex float (rows, cols) or colour (rows, cols, 4)."""
    rows, cols = P.shape[:2]
    idx = np.arange(rows * cols, dtype=np.int32).reshape(rows, cols)
    quads = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new(name)
    me.vertices.add(rows * cols)
    me.vertices.foreach_set("co", P.reshape(-1).astype(np.float32))
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(len(quads), dtype=np.int32) * 4)
    for key, data in attrs.items():
        if data.ndim == 3:
            at = me.attributes.new(key, "FLOAT_COLOR", "POINT")
            at.data.foreach_set("color", data.reshape(-1).astype(np.float32))
        else:
            at = me.attributes.new(key, "FLOAT", "POINT")
            at.data.foreach_set("value", data.reshape(-1).astype(np.float32))
    me.update(calc_edges=True)
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def normals(P):
    n = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))
    n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    return n


def screen(P):
    return L.CX + L.F * P[..., 0] / P[..., 1], L.HORIZON - L.F * P[..., 2] / P[..., 1]


def mountain(name, spec, index, quality=1.0):
    pts = np.array(spec["pts"], np.float32)
    du = 1.25 / quality
    u = np.arange(pts[0, 0], pts[-1, 0] + du, du, dtype=np.float32)
    near = spec["palette"] == "near"
    vc = np.interp(u, pts[:, 0], pts[:, 1])
    vc = vc + fbm(u / 11, index * 7.3, seed=index, octaves=4) * (3.4 if near else 2.6)
    D = spec["depth"] * (1 + 0.05 * fbm(u / 170, index, seed=index + 2, octaves=3))
    floor = spec["floor"]
    zc = (L.HORIZON - vc) / L.F * D
    h = np.maximum(zc - floor, 60.0)
    hm = float(np.median(h))

    nf, nb = int(420 * quality), int(50 * quality)
    tf = np.linspace(1, 0, nf, dtype=np.float32) ** 1.2          # floor -> crest
    sb = np.linspace(0, 1, nb + 1, dtype=np.float32)[1:]         # crest -> back
    t = np.concatenate([tf, np.zeros(nb)])[:, None].astype(np.float32)
    s = np.concatenate([np.zeros(nf), sb])[:, None].astype(np.float32)

    W = hm * spec["wf"]
    y = D[None] - t * W + s * hm * spec["wb"]
    x = np.broadcast_to((u[None] - L.CX) / L.F * D[None], y.shape)
    z = floor + h[None] * np.where(s > 0, 1 - s ** 1.1, 0.72 * (1 - t) ** 1.45 + 0.28 * (1 - t))

    # spurs and couloirs running down the fall line
    R = spec["rough"]
    warp = fbm(x / (hm * .5), y / (hm * .5), seed=index + 5) * .55
    spur = ridged(x / (hm * .55) + warp, t * 1.1 + warp * .4, index * 3.1, seed=index + 20)
    gully = ridged(x / (hm * .15) + warp * 2.5, t * 2.6, index * 1.7, seed=index + 31)
    z = z + (spur - .55) * hm * .30 * R * smooth(0, .22, t + s) + (gully - .55) * hm * .085 * R * R * smooth(0, .09, t + s)

    # real Alpine relief (high-passed) for dendritic drainage
    _, hp = dem("allgau")
    scale = 1024 / (hm * 7.0)
    z = z + sample(hp, x * scale + spec["dem"][0] * 1024, y * scale + spec["dem"][1] * 1024) * hm * .028 * R * smooth(0, .07, t + s)
    z = z + fbm(x / (hm * .045), y / (hm * .045), seed=index + 40, octaves=4) * hm * .013 * R * smooth(0, .02, t + s)

    P = np.stack([x, y, z], -1).astype(np.float32)
    # keep the traced skyline: nothing in front may project above the crest
    front = (s == 0)
    vsoft = np.convolve(np.pad(vc, 24, mode="edge"), np.ones(49) / 49, "valid")
    vlim = vsoft[None] + (vc - vsoft)[None] * np.exp(-t * 25) + smooth(0, .12, t) * 4
    limit = (L.HORIZON - vlim) / L.F * y
    over = np.maximum(P[..., 2] - limit, 0)
    knee = hm * .012
    soft = np.minimum(P[..., 2], limit) - knee * np.exp(-np.abs(P[..., 2] - limit) / knee) * .5 * smooth(0, .03, t)
    P[..., 2] = np.where(front, soft, P[..., 2])

    us, vs = screen(P)
    n = normals(P)
    if n[nf // 2, :, 2].mean() < 0:
        n = -n
    rock = paint(us, vs, L.ROCK.get(name, []), rough=7 if spec["depth"] < 5000 else 4, seed=index + 50)

    # push cliffs out of the slope along the view ray (screen position is unchanged)
    crag = ridged(x / (hm * .06), z / (hm * .16), y / (hm * .2), seed=index + 60)
    ledge = ridged(x / (hm * .3), z / (hm * .035), 0, seed=index + 61, octaves=3)
    push = rock * smooth(0, .03, t + s) * ((crag - .45) * hm * .08 + (ledge - .5) * hm * .012)
    k = ((P[..., 1] - push) / P[..., 1])[..., None]
    P = (P * k).astype(np.float32)
    n = normals(P)
    if n[nf // 2, :, 2].mean() < 0:
        n = -n

    # broken diagonal limestone bands between the traced cliffs
    for (u0, v0, u1, v1, amount) in L.BANDS.get(name, []):
        zone = smooth(u0 - 30, u0 + 30, us) * (1 - smooth(u1 - 30, u1 + 30, us)) * smooth(v0, v0 + 30, vs) * (1 - smooth(v1 - 30, v1 + 30, vs))
        band = ridged((us + vs * .75) / 17, (vs - us * .6) / 95, seed=index + 90, octaves=4)
        patch = fbm(us / 45, vs / 45, seed=index + 91)
        rock = np.maximum(rock, (smooth(.62, .82, band + patch * .25) * zone * amount).astype(np.float32))

    forest = paint(us, vs, L.FOREST.get(name, []), rough=13, seed=index + 70)
    scree = paint(us, vs, L.SCREE.get(name, []), rough=5, seed=index + 80)
    blur = (np.roll(P[..., 2], 5, 1) + np.roll(P[..., 2], -5, 1)) * .5
    cav = np.clip((P[..., 2] - blur) / (hm * .012), -1, 1)
    cav[:, :6] = cav[:, -6:] = 0
    slope = 1 - np.clip(n[..., 2], 0, 1)
    ob = grid_mesh(name, P, {"rock": rock, "forest": forest, "scree": scree, "cav": cav.astype(np.float32),
                             "crest": 1 - smooth(0, .5, t + s * 3) * np.ones_like(rock)})
    return ob, dict(P=P, u=us, v=vs, forest=forest, rock=rock, scree=scree, slope=slope, nf=nf)


def ceiling(quality=1.0):
    """The second Earth: an inverted massif whose lower outline is the traced edge."""
    du = 1.15 / quality
    u = np.arange(-90, 1440, du, dtype=np.float32)
    rows = int(440 * quality)
    t = np.linspace(0, 1, rows, dtype=np.float32)[:, None]
    e = np.array(L.CEILING_EDGE, np.float32)
    edge = np.interp(u, e[:, 0], e[:, 1])
    jag = fbm(u / 13, 4.2, seed=91) * 4.5 + fbm(u / 3.5, 1.2, seed=92) * 1.6
    v = -200 + (edge[None] + 200) * t + jag[None] * t ** 14          # ragged rim only
    uu = np.broadcast_to(u[None], v.shape)
    vt = -200 + (edge[None] + 200) * t                           # jitter-free v for textures
    y = 5200 + 6800 * t ** 1.5 + np.zeros_like(v)
    x = (uu - L.CX) / L.F * y
    z = (L.HORIZON - v) / L.F * y

    h, hp = dem("bernese")
    warp = fbm(x / 1700, y / 2100, seed=93) * 220
    px, py = (x + warp) / 17 + 120, (y * .9 + warp) / 17 + 300
    massif = sample(h, px, py)
    massif = (massif - np.median(massif)) / (massif.std() + 1e-6)
    detail = sample(hp, px * 2.1, py * 2.1)
    crag = ridged(x / 520 + warp / 900, y / 760, seed=94, octaves=5)
    relief = massif * 340 + detail * 28 + (crag - .55) * 520
    k = (y - relief * (1 - .65 * smooth(.9, 1, t))) / y
    P = np.stack([x * k, y * k, z * k], -1).astype(np.float32)

    z0 = (L.HORIZON - vt) / L.F * y
    n = normals(np.stack([x * k, y * k, z0 * k], -1).astype(np.float32))
    if n[..., 1].mean() > 0:
        n = -n

    # ---- surface colour, authored in display space then stored linear
    wu = uu + fbm(uu / 90, vt / 60, seed=96) * 45
    streak = fbm(wu / 95, vt / 27, seed=97, octaves=4)
    fine = fbm((wu - vt * .8) / 27, (vt + wu * .15) / 11, seed=98, octaves=4)
    flute = fbm((wu + vt * .75) / 13, vt / 55, seed=99, octaves=3)      # slanted snow flutings
    left = 1 - smooth(380, 640, uu)
    dark_core = np.exp(-(((uu - 850) / 230) ** 2 + ((vt - 55) / 125) ** 2))
    tip = np.exp(-(((uu - 718) / 120) ** 2 + ((vt - 285) / 55) ** 2))
    lip = smooth(edge[None] - 38, edge[None] - 6, vt) * (1 - .8 * smooth(900, 1060, uu))
    ledge = np.clip((sample(h, px, py + 4) - sample(h, px, py - 4)) / 90, -1, 1)
    score = (streak * .75 + fine * .55 + flute * (.08 + .26 * left + .28 * tip) + ledge * .2 + (n[..., 2] * -.10)
             + left * .30 - dark_core * .50 + smooth(820, 1100, uu) * fbm(wu / 22, vt / 10, seed=103) * .45 + tip * .42 + lip * .16 - .10)
    speck = fbm((wu - vt * .3) / 11, vt / 5.0, seed=104, octaves=3)
    score = score * .9 + speck * .36
    # vertical fluted gullies on the left face and the hanging tip
    comb = ridged((wu + vt * .28 + fbm(wu / 40, vt / 40, seed=105) * 16) / 10.5, vt / 70, seed=106, octaves=3) - .55
    fluted = np.clip(left * (1 - smooth(120, 230, vt)) + tip, 0, 1)
    score = score + comb * fluted * .5
    snow = smooth(-.03, .09, score)[..., None]

    sun = np.array([-.62, -.55, -.56], np.float32)
    sun /= np.linalg.norm(sun)
    lit = np.clip((n * sun).sum(-1), 0, 1)[..., None]
    facet = ridged((wu + vt * .9) / 34, (vt - wu * .35) / 17, seed=101) - .5
    grain = (fbm(wu / 5.0, vt / 3.4, seed=100, octaves=3) * .6 + facet * 1.1)[..., None]
    rock = np.array([66, 82, 106], np.float32) + (np.array([104, 104, 106], np.float32) - [66, 82, 106]) * np.clip(
        dark_core[..., None] * 1.1 + fbm(uu / 120, vt / 70, seed=102)[..., None] * .6, 0, 1)
    tan = smooth(.0, .45, ridged((wu - vt * .6) / 46, (vt + wu * .35) / 20, seed=107) - .55 + fbm(wu / 30, vt / 18, seed=108) * .3)
    tan = (tan * np.clip(dark_core * 1.5, 0, 1))[..., None]
    rock = rock * (1 - tan) + np.array([150, 134, 116], np.float32) * tan
    rock = rock * (.70 + .62 * lit + .30 * grain + .08 * detail[..., None].clip(-2, 2))
    blue = np.array([150, 170, 198], np.float32)
    white = np.array([240, 244, 247], np.float32)
    shade = np.clip(lit * 1.15 + .2 + grain * .3 + (comb * fluted * 1.5)[..., None], 0, 1)
    snowc = blue + (white - blue) * shade
    col = rock * (1 - snow) + snowc * snow
    haze = (.07 + .17 * smooth(60, 300, vt))[..., None] * (1 - .45 * tip[..., None])
    col = col * (1 - haze) + np.array([128, 152, 180], np.float32) * haze
    col = np.clip(col / 255, 0, 1)
    lin = np.where(col <= .04045, col / 12.92, ((col + .055) / 1.055) ** 2.4)
    rgba = np.concatenate([lin, np.ones(lin.shape[:2] + (1,))], -1)
    return grid_mesh("inverted_earth", P, {"col": rgba.astype(np.float32)})
