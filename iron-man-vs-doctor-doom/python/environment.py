"""The throne room: floor, walls, gothic architecture, dais, throne, dressing.

The breach wall (facing the throne) is built by destruction.py.
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector

import config
import materials
import utils
from utils import box, cylinder, curve_object

W, BY, FY, H = config.ROOM_HALF_W, config.ROOM_BACK_Y, config.ROOM_FRONT_Y, config.ROOM_H


def mats():
    return dict(
        wall=materials.stone("StoneWall", (0.022, 0.022, 0.026), (0.12, 0.115, 0.11), scale=1.3),
        trim=materials.stone("StoneTrim", (0.035, 0.034, 0.036), (0.17, 0.155, 0.14), scale=2.2),
        floor=materials.stone("FloorStone", (0.008, 0.009, 0.010), (0.075, 0.072, 0.07),
                              rough=(0.10, 0.42), scale=0.9, bump=0.18),
        obsidian=materials.stone("Obsidian", (0.004, 0.005, 0.005), (0.035, 0.042, 0.038),
                                 rough=(0.14, 0.40), scale=2.0, bump=0.2),
        iron=materials.metal("DarkIron", (0.11, 0.11, 0.12), 0.42),
        gold=materials.metal("AgedGold", (0.62, 0.40, 0.11), 0.30),
        carpet=materials.cloth("Carpet", (0.008, 0.085, 0.035)),
        banner=materials.cloth("Banner", (0.006, 0.10, 0.04)),
    )


# ------------------------------------------------------------------- floor ---
def floor(m):
    rng = random.Random(7)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.012, segments=1, affect="EDGES")
    tile = bpy.data.meshes.new("FloorTile")
    bm.to_mesh(tile)
    bm.free()
    tile.materials.append(m["floor"])
    size = 1.5
    y = FY - 0.75 + size / 2
    row = 0
    while y < BY:
        x = -W + (row % 2) * size / 2
        while x <= W:
            o = bpy.data.objects.new("Tile", tile)   # linked duplicates
            o.location = (x, y, -0.10 + rng.uniform(-0.006, 0.006))
            o.scale = (size - 0.025, size - 0.025, 0.2)
            utils.link(o, "Floor")
            x += size
        y += size
        row += 1
    box("SubFloor", (W * 2 + 4, BY - FY + 20, 0.2), (0, (BY + FY) / 2 - 8, -0.32), m["obsidian"])
    # carpet runner up to the dais, gold edged
    box("Carpet", (2.6, 14.6, 0.02), (0, -1.0, 0.012), m["carpet"])
    for sx in (-1.36, 1.36):
        box("CarpetTrim", (0.09, 14.6, 0.028), (sx, -1.0, 0.016), m["gold"])


# ------------------------------------------------------------------- walls ---
def _stone_course(m, name, axis, fixed, lo, hi, z_max, depth, openings=()):
    """A wall of individual ashlar blocks. axis='y' runs along Y at x=fixed."""
    rng = random.Random(len(name) * 977 + int(fixed * 13))
    meshes = []
    for i in range(3):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co += Vector((rng.uniform(-0.012, 0.012), rng.uniform(-0.012, 0.012),
                            rng.uniform(-0.012, 0.012)))
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.022, segments=1, affect="EDGES")
        me = bpy.data.meshes.new(f"{name}_blk{i}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m["wall"])
        meshes.append(me)
    bh, bw = 0.62, 1.35
    row = 0
    z = 0.0
    while z < z_max:
        u = lo - (row % 2) * bw / 2
        while u < hi:
            a, b = max(u, lo), min(u + bw * rng.uniform(0.96, 1.04), hi)
            u += bw
            if b - a < 0.12:
                continue
            cu, cz = (a + b) / 2, z + bh / 2
            if any(abs(cu - ou) < ow / 2 and oz0 < cz < oz1 for ou, ow, oz0, oz1 in openings):
                continue
            o = bpy.data.objects.new(name, rng.choice(meshes))
            off = rng.uniform(-0.018, 0.018)
            if axis == "y":
                o.location = (fixed + off, cu, cz)
                o.scale = (depth, b - a - 0.015, bh - 0.015)
            else:
                o.location = (cu, fixed + off, cz)
                o.scale = (b - a - 0.015, depth, bh - 0.015)
            utils.link(o, "Walls")
        z += bh
        row += 1


def pointed_arch(name, centre, half_span, spring_z, radius_k, thickness, mat, axis="x", col="Set"):
    """Two circular arcs meeting in a point (classic gothic profile)."""
    R = half_span * radius_k
    cx = R - half_span
    top = math.acos(cx / R)
    pts2d = []
    n = 14
    for i in range(n + 1):
        a = top * i / n
        pts2d.append((cx - R * math.cos(a), spring_z + R * math.sin(a)))
    pts2d += [(-u, z) for u, z in reversed(pts2d[:-1])]
    cen = Vector(centre)
    pts = [cen + (Vector((u, 0, z)) if axis == "x" else Vector((0, u, z))) for u, z in pts2d]
    return curve_object(name, pts, thickness, mat, col, resolution=1), pts


WINDOW_YS = (-4.0, 0.5, 5.0, 9.5)
COLUMN_YS = (-6.25, -1.75, 2.75, 7.25, 11.75)


def walls(m):
    openings = [(y, 1.7, 3.1, 8.6) for y in WINDOW_YS]
    for sx in (-1, 1):
        _stone_course(m, f"SideWall{'L' if sx < 0 else 'R'}", "y", sx * (W + 0.2), FY, BY, H, 0.5, openings)
    _stone_course(m, "BackWall", "x", BY + 0.2, -W, W, H, 0.5)

    # lancet windows: recess, tracery, night glow and arch heads
    night = materials.emission("NightSky", (0.10, 0.22, 0.42), 1.6)
    for sx in (-1, 1):
        for y in WINDOW_YS:
            box("WindowSky", (0.05, 1.9, 6.0), (sx * (W + 0.75), y, 5.85), night, "Windows")
            for dy in (-0.42, 0.0, 0.42):
                box("Mullion", (0.09, 0.07, 5.5), (sx * (W + 0.05), y + dy, 5.85), m["iron"], "Windows")
            for z in (4.4, 6.0, 7.6):
                box("Transom", (0.09, 1.7, 0.07), (sx * (W + 0.05), y, z), m["iron"], "Windows")
            pointed_arch("WinArch", (sx * (W - 0.08), y, 0), 0.92, 7.45, 1.7, 0.13, m["trim"], "y")
            for dy in (-0.95, 0.95):
                cylinder("WinJamb", 0.11, 4.5, (sx * (W - 0.08), y + dy, 5.2), m["trim"])
            box("Sill", (0.35, 2.3, 0.18), (sx * (W - 0.08), y, 3.0), m["trim"], bevel=0.04)


def _column(m, x, y):
    box("Plinth", (1.25, 1.25, 0.45), (x, y, 0.225), m["trim"], bevel=0.08)
    cylinder("Base", 0.56, 0.3, (x, y, 0.6), m["trim"], radius_top=0.44)
    cylinder("Shaft", 0.34, 7.2, (x, y, 4.35), m["wall"], segments=20)
    for k in range(8):                                   # clustered colonettes
        a = k * math.tau / 8 + math.pi / 8
        cylinder("Colonette", 0.095, 7.2, (x + math.cos(a) * 0.37, y + math.sin(a) * 0.37, 4.35),
                 m["trim"], segments=10)
    for z, r in ((3.6, 0.5), (7.95, 0.52)):
        cylinder("Ring", r, 0.14, (x, y, z), m["trim"], segments=24)
    cylinder("Capital", 0.45, 0.45, (x, y, 8.22), m["trim"], radius_top=0.68, segments=12)
    box("Abacus", (1.3, 1.3, 0.2), (x, y, 8.55), m["trim"], bevel=0.05)


def architecture(m):
    cx = 6.3
    for y in COLUMN_YS:
        for sx in (-1, 1):
            _column(m, sx * cx, y)
        # transverse vault rib + diagonal ribs
        pointed_arch("Rib", (0, y, 0), cx, 8.6, 1.35, 0.20, m["trim"], "x", "Vault")
    for i in range(len(COLUMN_YS) - 1):
        y0, y1 = COLUMN_YS[i], COLUMN_YS[i + 1]
        for sx in (-1, 1):
            pointed_arch("Arcade", (sx * cx, (y0 + y1) / 2, 0), (y1 - y0) / 2, 8.6, 1.5, 0.16,
                         m["trim"], "y", "Vault")
        for a, b in (((-cx, y0), (cx, y1)), ((cx, y0), (-cx, y1))):
            pts = []
            for k in range(25):
                t = k / 24
                pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
                            8.6 + math.sin(math.pi * t) ** 0.7 * 4.2))
            curve_object("Diagonal", pts, 0.10, m["trim"], "Vault", resolution=1)
    box("Ceiling", (W * 2 + 1, BY - FY + 1, 0.3), (0, (BY + FY) / 2, H + 0.4), m["obsidian"])
    for sx in (-1, 1):
        box("Cornice", (0.5, BY - FY, 0.35), (sx * (W - 0.1), (BY + FY) / 2, 9.4), m["trim"], bevel=0.08)


# -------------------------------------------------------- back wall feature ---
def rose_window(m):
    c = Vector((0, BY - 0.12, 8.4))
    glow = materials.emission("RoseGlow", (0.015, 0.30, 0.09), 1.3)
    cylinder("RoseGlass", 2.3, 0.05, c + Vector((0, 0.03, 0)), glow, "Windows", 48,
             rotation=(math.pi / 2, 0, 0))

    def ring(r, t):
        pts = [c + Vector((math.cos(a) * r, -0.06, math.sin(a) * r))
               for a in (i * math.tau / 64 for i in range(65))]
        curve_object("RoseRing", pts, t, m["iron"], "Windows", resolution=2)

    ring(2.35, 0.19)
    ring(1.45, 0.08)
    ring(0.55, 0.09)
    for k in range(12):
        a = k * math.tau / 12
        d = Vector((math.cos(a), 0, math.sin(a)))
        curve_object("RoseSpoke", [c + d * 0.55 + Vector((0, -0.06, 0)), c + d * 2.3 + Vector((0, -0.06, 0))],
                     0.055, m["iron"], "Windows")
        petal = c + Vector((math.cos(a + math.pi / 12), 0, math.sin(a + math.pi / 12))) * 1.85
        pts = [petal + Vector((math.cos(b) * 0.34, -0.06, math.sin(b) * 0.34))
               for b in (i * math.tau / 24 for i in range(25))]
        curve_object("Petal", pts, 0.04, m["iron"], "Windows", resolution=1)


def banners(m):
    for x in (-5.0, -3.4, 3.4, 5.0):
        bm = bmesh.new()
        nx, nz = 12, 30
        width, height = 1.15, 6.2
        grid = []
        for j in range(nz + 1):
            v = j / nz
            row = []
            for i in range(nx + 1):
                u = i / nx - 0.5
                tail = 0.45 * (1 - abs(u) * 2) if j == 0 else 0.0
                fold = math.sin(u * 19 + x) * 0.07 * (1 - v * 0.6)
                row.append(bm.verts.new((u * width, fold, v * height - tail)))
            grid.append(row)
        for j in range(nz):
            for i in range(nx):
                bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
        utils.mesh_object("Banner", bm, m["banner"], "Dressing", (x, BY - 0.35, 2.6), smooth=True)
        cylinder("BannerRod", 0.05, 1.5, (x, BY - 0.35, 8.85), m["gold"], "Dressing", rotation=(0, math.pi / 2, 0))
        for sx in (-0.52, 0.52):
            box("BannerEdge", (0.04, 0.03, 6.0), (x + sx, BY - 0.46, 5.7), m["gold"], "Dressing")


# ------------------------------------------------------------ dais & throne ---
def dais(m):
    """Three broad steps; the top platform surface is config.DAIS_H."""
    h = config.DAIS_H / 3
    for i in range(3):
        w = 7.0 - i * 1.0
        y0 = config.THRONE_Y - 3.0 + i * 0.5
        depth = BY - y0
        z = h * i + h / 2
        box(f"Step{i}", (w, depth, h), (0, y0 + depth / 2, z), m["obsidian"], "Dais", bevel=0.04)
        box(f"Nosing{i}", (w, 0.05, 0.045), (0, y0 - 0.005, h * (i + 1) - 0.045), m["gold"], "Dais")
    box("DaisRunner", (2.4, 2.9, 0.012), (0, config.THRONE_Y - 0.7, config.DAIS_H + 0.006), m["carpet"], "Dais")


def _spire(m, x, y, z, height, r, mat):
    cylinder("Spire", r, height, (x, y, z + height / 2), mat, "Throne", 6, radius_top=0.004, smooth=False)
    utils.icosphere("Finial", r * 0.45, (x, y, z + height), m["gold"], "Throne", 1)


def throne(m):
    y = config.THRONE_Y
    base = config.DAIS_H
    seat = base + config.SEAT_H
    ob, iron, gold = m["obsidian"], m["iron"], m["gold"]
    green = materials.emission("ThroneRune", config.MAGIC_COLOR, 2.5)
    box("SeatBlock", (1.55, 1.05, config.SEAT_H - 0.12), (0, y + 0.12, base + (config.SEAT_H - 0.12) / 2), ob, "Throne", 0.05)
    box("SeatSlab", (1.72, 1.12, 0.12), (0, y + 0.10, seat - 0.06), iron, "Throne", 0.03)
    for sx in (-1, 1):
        x = sx * 0.72
        box("ArmSupport", (0.20, 0.18, 0.40), (x, y - 0.38, seat + 0.18), ob, "Throne", 0.03)
        box("ArmRest", (0.28, 1.10, 0.11), (x, y + 0.02, seat + 0.42), iron, "Throne", 0.03)
        utils.icosphere("ArmKnob", 0.11, (x, y - 0.56, seat + 0.43), gold, "Throne", 2)
        box("SidePanel", (0.10, 0.85, 0.34), (x, y + 0.14, seat + 0.17), ob, "Throne", 0.02)
        box("BackPost", (0.26, 0.30, 3.1), (sx * 0.92, y + 0.62, base + 1.55), ob, "Throne", 0.04)
        _spire(m, sx * 0.92, y + 0.62, base + 3.1, 1.25, 0.19, iron)
        box("OuterPost", (0.20, 0.24, 2.1), (sx * 1.35, y + 0.72, base + 1.05), ob, "Throne", 0.03)
        _spire(m, sx * 1.35, y + 0.72, base + 2.1, 0.95, 0.14, iron)
        curve_object("Buttress", [(sx * 1.35, y + 0.72, base + 1.9), (sx * 1.12, y + 0.66, base + 2.15),
                                  (sx * 0.95, y + 0.62, base + 2.65)], 0.05, iron, "Throne")
        curve_object("PostInlay", [(sx * 0.92, y + 0.46, base + 0.3), (sx * 0.92, y + 0.46, base + 2.9)],
                     0.012, green, "Throne")
    # tall pointed back with gold ribs and glowing inlay
    bm = bmesh.new()
    outline = [(-0.8, 0), (0.8, 0), (0.8, 2.25), (0.45, 2.95), (0, 3.55), (-0.45, 2.95), (-0.8, 2.25)]
    front = [bm.verts.new((x, -0.09, z)) for x, z in outline]
    backv = [bm.verts.new((x, 0.09, z)) for x, z in outline]
    bm.faces.new(front)
    bm.faces.new(list(reversed(backv)))
    n = len(outline)
    for i in range(n):
        bm.faces.new((front[i], backv[i], backv[(i + 1) % n], front[(i + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    utils.mesh_object("ThroneBack", bm, ob, "Throne", (0, y + 0.66, seat - 0.1))
    rim = [(x, y + 0.56, seat - 0.1 + z) for x, z in outline[1:] + outline[:1]]
    curve_object("BackRim", rim, 0.045, gold, "Throne")
    for dx in (-0.45, 0.0, 0.45):
        curve_object("BackRib", [(dx, y + 0.56, seat + 0.1), (dx, y + 0.56, seat + 2.2),
                                 (dx * 0.35, y + 0.56, seat + 2.9)], 0.022, iron, "Throne")
    for dx in (-0.23, 0.23):
        curve_object("BackRune", [(dx, y + 0.565, seat + 0.9), (dx, y + 0.565, seat + 2.3),
                                  (0, y + 0.565, seat + 2.75)], 0.009, green, "Throne")
    _spire(m, 0, y + 0.66, seat + 3.4, 0.9, 0.12, gold)


def braziers(m):
    """Green fire bowls; returns their flame positions for light and embers."""
    flame = materials.glow("BrazierFlame", config.MAGIC_COLOR, 2.2, edge=2.4, flicker=7.5)
    core = materials.emission("BrazierCore", (0.12, 1.0, 0.2), 3.0)
    spots = []
    for x, y, z in ((-2.9, 6.4, 0.30), (2.9, 6.4, 0.30), (-5.1, 0.6, 0.0), (5.1, 0.6, 0.0),
                    (-5.1, -4.4, 0.0), (5.1, -4.4, 0.0)):
        cylinder("BrazierFoot", 0.32, 0.12, (x, y, z + 0.06), m["iron"], "Dressing", 8, smooth=False)
        cylinder("BrazierStem", 0.07, 1.15, (x, y, z + 0.66), m["iron"], "Dressing", 8)
        cylinder("BrazierBowl", 0.18, 0.3, (x, y, z + 1.32), m["iron"], "Dressing", 10, radius_top=0.40, smooth=False)
        for k in range(5):
            a = k * math.tau / 5
            curve_object("Prong", [(x + 0.36 * math.cos(a), y + 0.36 * math.sin(a), z + 1.45),
                                   (x + 0.46 * math.cos(a), y + 0.46 * math.sin(a), z + 1.68),
                                   (x + 0.34 * math.cos(a), y + 0.34 * math.sin(a), z + 1.86)],
                         0.022, m["iron"], "Dressing")
        utils.icosphere("Coals", 0.2, (x, y, z + 1.44), core, "Dressing", 2).scale = (1.3, 1.3, 0.35)
        for k, (r, hh, dx) in enumerate(((0.25, 0.85, 0.0), (0.15, 0.6, 0.12), (0.13, 0.5, -0.13))):
            f = cylinder("Flame", r, hh, (x + dx, y - dx * 0.4, z + 1.45 + hh / 2), flame, "Dressing", 12,
                         radius_top=0.01)
            for p in f.data.polygons:
                p.use_smooth = True
            f.visible_shadow = False
            for frame in range(1, config.FRAME_END + 1, 3):
                s = 1.0 + 0.22 * math.sin(frame * 1.3 + k * 2.1 + x * 3 + y) + 0.12 * math.sin(frame * 2.9 + x)
                f.scale = (1.0, 1.0, s)
                f.keyframe_insert("scale", frame=frame)
        spots.append(Vector((x, y, z + 1.75)))
    return spots


def build():
    m = mats()
    floor(m)
    walls(m)
    architecture(m)
    rose_window(m)
    banners(m)
    dais(m)
    throne(m)
    return m, braziers(m)
