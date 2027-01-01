"""Height fields, surface classification and mesh creation for both planetary surfaces."""
import bpy
import numpy as np
from config import *
from terrain_generation import fbm, ridged, vnoise, smooth, polar_xy, to_sphere
from reference_reconstruction import LOWER, UPPER, ridge_field

CEIL = 9.0  # upper-world base altitude in the reference frame

def height_A(x, y, fine=True):
    s = np.hypot(x, y)
    floor = 0.32 + 0.3 * (fbm(x * 0.6, y * 0.6, 4, 3) - 0.5)
    h, crest = floor.copy(), np.zeros_like(floor)
    for i, spec in enumerate(LOWER):
        v, c = ridge_field(x, y, spec)
        # spurs and gullies run down-slope; they fade out at the crest so the skyline stays true
        spur = ridged(x * (2.2 / spec[2]) + 0.25 * fbm(x, y, 3, 5), y * (0.8 / spec[2]), 4, 40 + i) - 0.5
        fore = spec[0].startswith("fore")
        if fore:  # rounded alpine meadows, not crags
            v = v * (1 + 0.14 * (fbm(x * 3.1, y * 3.1, 4, 45 + i) - 0.5) * (1 - c ** 4)) + 0.07 * (fbm(x * 5, y * 5, 3, 46) - 0.5) * c
        else:
            v = v * (1 + 0.42 * spur * (1 - c ** 4))
        take = v > h
        crest = np.where(take, c, crest)
        h = np.maximum(h, v)
    # terrain outside the photographed wedge: eroded ranges all around
    wedge = smooth(y, 0.3, 1.6) * (1 - smooth(np.abs(x) - 0.75 * y, 0, 3)) * (1 - smooth(y, 31, 42))
    other = 0.25 + 2.0 * ridged(x / 7.0, y / 7.0, 6, 11) * smooth(s, 2.5, 9) * (1 - smooth(s, 120, 420))
    other = np.where((y > 30) & (np.abs(x) < 0.8 * y), other * 0.45, other)
    h = h * wedge + other * (1 - wedge)
    rough = ridged(x * 1.7, y * 1.7, 6, 23) - 0.45
    meadow = 1 - smooth(y, 2.6, 4.2) * 1.0
    meadow = np.where(s < 6, meadow, 0)
    h = h + rough * (1 - 0.93 * meadow) * (0.05 + 0.2 * smooth(h, 0.7, 2.2)) * (1 - 0.65 * crest ** 3 * wedge)
    h = h + (fbm(x * 9, y * 9, 4, 8) - 0.5) * 0.035
    return h * (1 - smooth(s, 250, 900))

def hang_B(x, y, coarse=True):
    """Depth of the inverted terrain below the upper world's base surface."""
    s = np.hypot(x, y)
    h = 0.25 + 0.9 * ridged(x / 5.0 + 3, y / 5.0, 6, 61) * smooth(s, 2, 8)
    for i, spec in enumerate(UPPER):
        v, c = ridge_field(x, y, spec, ceiling=CEIL)
        wx, wy = fbm(x * 0.4, y * 0.4, 4, 9) - 0.5, fbm(x * 0.4, y * 0.4, 4, 10) - 0.5
        spur = ridged((0.8 * x + 0.6 * y) * 0.75 + 2.4 * wx, (0.8 * y - 0.6 * x) * 0.36 + 2.4 * wy, 6, 80 + i) - 0.5
        v = v * (1 + 0.45 * spur * (1 - c ** 5))
        h = np.maximum(h, v)
    h = h + (ridged(x * 1.1 + y * 0.5, y * 0.9 - x * 0.4, 7, 71) - 0.45) * 0.34
    # the massif that comes down onto the performer's hands
    tx, ty = LEDGE_X, LEDGE_D - HCAM_DIST + TIP_DIST
    r = np.hypot((x - tx) * 0.8, y - ty)
    cone = TIP_HANG * np.clip(1 - r / 2.4, 0, 1) ** 1.3
    cone = cone * (1 + 0.5 * (ridged(x * 2.1, y * 2.1, 5, 91) - 0.5) * smooth(r, 0.02, 0.7))
    h = np.maximum(h, cone)
    h = np.where(r < 0.5, np.minimum(h, TIP_HANG - 0.35 * r), h)
    h = h - 0.06 * (1 - smooth(r, 1.0, 1.2)) * coarse   # room for the hi-res massif patch
    return h * (1 - smooth(s, 250, 900))

def _lin(c):
    return (np.array(c, np.float32) / 255.0) ** 2.2

def _mix(a, b, t):
    return a + (b - a) * t[..., None]

def colour_A(x, y, h, slope):
    n1, n2, n3 = fbm(x * 1.3, y * 1.3, 5, 101), fbm(x * 6, y * 6, 4, 102), fbm(x * 30, y * 30, 3, 103)
    col = _mix(_lin((56, 92, 22)), _lin((138, 166, 40)), smooth(n1 + 0.35 * (n2 - 0.5), 0.35, 0.68))
    col = _mix(col, _lin((112, 106, 58)), smooth(n3, 0.6, 0.85) * 0.5)
    rock = _mix(_lin((78, 72, 68)), _lin((142, 132, 120)), smooth(ridged(x * 5, y * 1.5, 4, 104), 0.25, 0.7))
    central = np.exp(-(((x - 0.25) / 1.5) ** 2 + ((y - 9.3) / 2.0) ** 2))
    rk = smooth(slope + 0.9 * (n2 - 0.5), 0.85, 1.3) * 0.75 + smooth(h + 0.9 * (n1 - 0.5), 1.9, 2.4)
    rk = np.clip(rk + smooth(central * smooth(h, 1.0, 1.8) + 0.5 * (n2 - 0.5), 0.15, 0.55), 0, 1)
    meadow = (1 - smooth(y, 3.0, 4.6)) * (np.hypot(x, y) < 7)
    rk = rk * (1 - meadow * (1 - 0.35 * smooth(n2 * slope, 0.75, 1.0)))
    col = _mix(col, _mix(_lin((78, 112, 26)), _lin((156, 176, 46)), smooth(0.5 * n1 + 0.5 * n2, 0.36, 0.64)), meadow * 0.85)
    col = _mix(col, rock, rk)
    scree = smooth(ridged(x * 7, y * 1.1, 3, 105), 0.72, 0.9) * rk
    col = _mix(col, _lin((178, 168, 152)), scree * 0.8)
    forest = smooth(fbm(x * 1.6, y * 1.6, 5, 106) + 0.2 * (n3 - 0.5), 0.5, 0.57) * (1 - smooth(h, 1.45, 1.9)) * (1 - rk)
    col = _mix(col, _lin((24, 45, 26)) * (0.6 + 0.8 * n3)[..., None], forest * np.where(y < 3.2, 0.45, 0.93))
    massif = smooth(y, 18, 23) * (1 - smooth(y, 36, 44)) * (x > -2) * (x < 14)
    snow = smooth(h + 1.4 * (n2 - 0.5) - 0.35 * smooth(slope, 1.0, 1.8), 2.55, 2.75)
    snow = np.maximum(snow, massif * smooth(h + 1.6 * (ridged(x * 2, y * 2, 4, 107) - 0.5), 1.8, 2.2))
    col = _mix(col, _lin((232, 238, 246)), np.clip(snow, 0, 1))
    gully = smooth(ridged(x * 9, y * 2.2, 4, 108), 0.7, 0.86) * smooth(h, 1.45, 2.0) * rk
    col = _mix(col, _lin((226, 232, 240)), gully * 0.85)
    return col, forest

def colour_B(x, y, h, slope):
    wx, wy = fbm(x * 0.7, y * 0.7, 4, 206) - 0.5, fbm(x * 0.7, y * 0.7, 4, 207) - 0.5
    u, v = 0.8 * x + 0.6 * y + 2.2 * wx + 2.6 * h, 0.8 * y - 0.6 * x + 2.2 * wy + 5.5 * h
    n1, n2 = fbm(u * 0.28, v * 0.28, 6, 201), ridged(u * 0.9, v * 0.5, 6, 202)
    n3 = ridged(u * 3.0, v * 1.5, 5, 204)
    rock = _mix(_lin((38, 42, 50)), _lin((108, 104, 100)), smooth(n2, 0.2, 0.75))
    cover = n1 * 0.9 + 0.08 * np.clip(-x / 6, -1, 1) + 0.35 * (n2 - 0.4) + 0.4 * (n3 - 0.45) + 0.18 * smooth(h, 0.7, 1.8) - 0.12 * smooth(slope, 1.4, 2.6)
    col = _mix(rock, _lin((228, 234, 243)), smooth(cover, 0.49, 0.53))
    px = REF_W / 2 + REF_F * x / np.maximum(y, 1)
    brown = np.exp(-(((px - 900) / 230) ** 2)) * (1 - smooth(y, 21, 25)) * smooth(y, 8, 14)
    bc = _mix(_lin((45, 37, 33)), _lin((110, 94, 78)), smooth(n2, 0.25, 0.7))
    col = _mix(col, bc, np.clip(brown * 1.2 - 0.6 * smooth(n2, 0.7, 0.9), 0, 1))
    return col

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

def grid_faces(nr, na, flip):
    i = np.arange(nr - 1)[:, None]
    j = np.arange(na)[None, :]
    a = i * na + j
    b = i * na + (j + 1) % na
    c = (i + 1) * na + (j + 1) % na
    d = (i + 1) * na + j
    q = np.stack([a, b, c, d] if flip else [a, d, c, b], axis=-1).reshape(-1, 4)
    pole = nr * na
    j = np.arange(na)
    t = np.stack([np.full(na, pole), (j + 1) % na, j] if flip else [np.full(na, pole), j, (j + 1) % na], axis=-1)
    # orientation: lower world faces +Z, upper world faces -Z
    idx = np.concatenate([q.ravel(), t.ravel()])
    ls = np.concatenate([np.arange(len(q)) * 4, len(q) * 4 + np.arange(na) * 3])
    return idx, ls

def build_planet(name, upper):
    rr, aa, x, y = polar_xy(*((500, 90, (13.0, 31.0), 0.0036) if upper else (520, 100, (1.4, 12.0), 0.0085)))
    if upper:
        h = hang_B(x, y)
    else:
        h = height_A(x, y)
        near = np.hypot(x - LEDGE_X, y - LEDGE_D)
        h = h - 0.012 * (1 - smooth(near, 0.05, 0.12))   # make room for the hi-res ledge patch
    dr = np.gradient(h, axis=0) / np.gradient(rr, axis=0)
    da = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (rr * (np.mod(np.roll(aa, -1, 1) - np.roll(aa, 1, 1), 2 * np.pi)))
    slope = np.where(rr < 100, np.hypot(dr, da), 0)
    if upper:
        col = colour_B(x, y, h, slope)
        fade = smooth(y - 0.06 * np.abs(x), 25.6, 28.5) * (y > 0) * (np.abs(x) < 2.2 * y + 5)
    else:
        col, _ = colour_A(x, y, h, slope)
        fade = np.zeros_like(h)
    local = 1 - smooth(rr, 150, 600)
    sign = -1.0 if upper else 1.0
    pos = to_sphere(x, y, h).reshape(-1, 3)
    pole_h = float((hang_B if upper else height_A)(np.array([0.0]), np.array([0.0]))[0])
    pos = np.vstack([pos, [0, 0, pole_h]])
    flat = lambda v, p: np.concatenate([v.reshape(-1), [p]])
    pp = pos + np.array([0, 0, R])                       # planet-centred coords for global shading
    pos = pos * np.array([1, 1, sign])
    idx, ls = grid_faces(x.shape[0], x.shape[1], flip=upper)
    rgba = np.vstack([np.c_[col.reshape(-1, 3), np.ones(col.size // 3)], [*col[0, 0], 1]])
    me = make_mesh(name, pos, idx, ls, {
        "col": ("FLOAT_COLOR", rgba), "local": ("FLOAT", flat(local, 1.0)),
        "fade": ("FLOAT", flat(fade, 0.0)), "pp": ("FLOAT_VECTOR", pp)})
    ob = bpy.data.objects.new(name, me)
    return ob

def project_ref(px, py):
    """First intersection of a reference-photo pixel ray with the lower terrain."""
    d = np.linspace(0.4, 14, 2500)
    x = (px - REF_W / 2) / REF_F * d
    z = CAM0[2] + (REF_HY - py) / REF_F * d
    h = height_A(x, d) - d * d / (2 * R)
    hit = np.argmax(h >= z)
    if h[hit] < z[hit]:
        hit = len(d) - 1
    return float(x[hit]), float(d[hit])

def build_ledge():
    """Metre-scale patch of the same mountain crest, centred on the performer."""
    r = np.concatenate([[0.0], np.geomspace(0.00008, 0.13, 230)])
    a = np.linspace(0, 2 * np.pi, 420, endpoint=False)
    rr, aa = np.meshgrid(r[1:], a, indexing="ij")
    x, y = LEDGE_X + rr * np.sin(aa), LEDGE_D + rr * np.cos(aa)
    base = height_A(x, y)
    h0 = float(height_A(np.array([LEDGE_X]), np.array([LEDGE_D]))[0])
    mx, my = x * 1000, y * 1000                                       # metres
    rocks = (ridged(mx / 2.6, my / 2.6, 6, 301) - 0.45) * 0.0007 + (fbm(mx * 2, my * 2, 4, 302) - 0.5) * 0.00012
    flat = 1 - smooth(rr, 0.0011, 0.0045)
    h = base * smooth(rr, 0.002, 0.045) + h0 * (1 - smooth(rr, 0.002, 0.045))
    h = h + rocks * (1 - flat) + (fbm(mx * 3, my * 3, 4, 303) - 0.5) * 0.00006 * flat - 0.014 * smooth(rr, 0.09, 0.13)
    n1, n2, n3 = fbm(mx / 3, my / 3, 5, 304), fbm(mx * 2.5, my * 2.5, 4, 305), vnoise(mx * 11, my * 11, 306)
    col = _mix(_lin((78, 100, 34)), _lin((134, 138, 66)), smooth(n2, 0.3, 0.7))
    stone = _mix(_lin((92, 86, 78)), _lin((158, 150, 136)), smooth(n3 * 0.5 + n2 * 0.5, 0.3, 0.7))
    col = _mix(col, stone, smooth(n1 + 0.3 * (n2 - 0.5), 0.47, 0.56))
    col = col * (0.7 + 0.6 * n3)[..., None]
    pos = to_sphere(x, y, h).reshape(-1, 3)
    centre = to_sphere(np.array([LEDGE_X]), np.array([LEDGE_D]), np.array([h0]))[0]
    pos = np.vstack([pos, centre])
    idx, ls = grid_faces(x.shape[0], x.shape[1], flip=False)
    # this patch is centred away from the planet pole, so azimuth runs the same way as the main grid
    n = len(pos)
    rgba = np.vstack([np.c_[col.reshape(-1, 3), np.ones(col.size // 3)], [*col[0, 0], 1]])
    me = make_mesh("A_ledge", pos, idx, ls, {
        "col": ("FLOAT_COLOR", rgba), "local": ("FLOAT", np.ones(n)), "fade": ("FLOAT", np.zeros(n)),
        "pp": ("FLOAT_VECTOR", pos + np.array([0, 0, R]))})
    return bpy.data.objects.new("A_ledge", me), centre


def build_incoming_peak():
    """Metre-to-decametre rock detail on the massif of the incoming Earth above the performer."""
    tx, ty = LEDGE_X, LEDGE_D - HCAM_DIST + TIP_DIST
    r = np.geomspace(0.004, 1.2, 300)
    a = np.linspace(0, 2 * np.pi, 540, endpoint=False)
    rr, aa = np.meshgrid(r, a, indexing="ij")
    x, y = tx + rr * np.sin(aa), ty + rr * np.cos(aa)
    base = hang_B(x, y, coarse=False)
    warp = fbm(x * 5, y * 5, 4, 401) - 0.5
    crag = ridged(x * 6 + 2 * warp, y * 6 - 2 * warp, 7, 402) - 0.45
    gully = ridged(aa / (2 * np.pi) * 38 + 3 * warp, rr * 2.5, 5, 403) - 0.45
    amp = smooth(rr, 0.0, 0.35) * (1 - smooth(rr, 0.9, 1.2))
    h = base + (0.13 * crag + 0.1 * gully) * amp + 0.04 * crag * (1 - smooth(rr, 0.9, 1.2))
    h = h - 0.09 * smooth(rr, 1.05, 1.2)
    pos = to_sphere(x, y, h).reshape(-1, 3)
    tip = to_sphere(np.array([tx]), np.array([ty]), np.array([float(hang_B(np.array([tx]), np.array([ty]), False)[0])]))[0]
    pos = np.vstack([pos, tip])
    n1 = ridged(x * 5 + 2 * warp, y * 5 + h * 7, 6, 404)
    n2 = fbm(x * 22, y * 22 + h * 30, 4, 405)
    rock = _mix(_lin((44, 44, 48)), _lin((128, 116, 104)), smooth(n2, 0.25, 0.75))
    snow = smooth(gully * -0.6 + n1 * 0.7 + 0.5 * (n2 - 0.5), 0.42, 0.52)
    col = _mix(rock, _lin((222, 229, 240)), snow)
    idx, ls = grid_faces(x.shape[0], x.shape[1], flip=True)
    n = len(pos)
    pp = pos + np.array([0, 0, R])
    rgba = np.vstack([np.c_[col.reshape(-1, 3), np.ones(col.size // 3)], [*col[0, 0], 1]])
    me = make_mesh("B_incoming_massif", pos * np.array([1, 1, -1]), idx, ls, {
        "col": ("FLOAT_COLOR", rgba), "local": ("FLOAT", np.ones(n)), "fade": ("FLOAT", np.zeros(n)),
        "pp": ("FLOAT_VECTOR", pp)})
    return bpy.data.objects.new("B_incoming_massif", me)
