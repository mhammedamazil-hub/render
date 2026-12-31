"""The breached wall: individually simulated masonry, dust and grit.

The motion is a deterministic rigid-body style integration (gravity, spin,
floor bounce, friction) baked to ordinary keyframes: identical on every
machine and editable afterwards.
"""
import math
import random

import bmesh
import bpy
from mathutils import Euler, Vector

import config
import effects
import materials
import utils

FY = config.ROOM_FRONT_Y
IMPACT = config.IMPACT


def _block_mesh(name, size, mat, rng, rough):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    for v in bm.verts:
        v.co += Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))) * rough
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(0.025, min(size) * 0.12), segments=1, affect="EDGES")
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    return me


def _place(name, me, loc):
    o = bpy.data.objects.new(name, me)
    o.location = loc
    return utils.link(o, "BreachWall")


def _simulate(obj, pos, vel, spin, rest_z, start, rng):
    dt = 1.0 / config.FPS / 4
    rot = Vector((0, 0, 0))
    obj.location = pos
    obj.rotation_euler = (0, 0, 0)
    for frame in (1, start):
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_euler", frame=frame)
    resting = 0
    for frame in range(start + 1, min(config.FRAME_END, start + 110)):
        for _ in range(4):
            vel.z -= 9.81 * dt
            vel *= 1.0 - 0.12 * dt
            pos = pos + vel * dt
            rot += spin * dt
            if pos.z < rest_z:
                pos.z = rest_z
                if vel.z < -0.9:
                    vel.z = -vel.z * rng.uniform(0.18, 0.32)
                    spin *= 0.6
                else:
                    vel.z = 0.0
                vel.x *= 0.975
                vel.y *= 0.975
                spin *= 0.95
        obj.location = pos
        obj.rotation_euler = Euler(rot)
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_euler", frame=frame)
        resting = resting + 1 if (pos.z <= rest_z + 0.01 and vel.length < 0.12) else 0
        if resting > 6:
            break


def _split(rng):
    if rng.random() < 0.55:
        k = rng.uniform(0.35, 0.65)
        return [(0.0, k), (k, 1.0)]
    return [(0.0, 1.0)]


def wall(wall_mat):
    rng = random.Random(41)
    W, H = config.ROOM_HALF_W, config.ROOM_H
    c = config.BREACH_CENTER
    bw, bh, depth = 0.92, 0.50, 0.55
    moving = 0
    row, z = 0, 0.0
    while z < H:
        x = -W - (row % 2) * bw / 2
        while x < W:
            cx, cz = x + bw / 2, z + bh / 2
            x += bw
            d = math.hypot(cx - c.x, (cz - c.z) * 0.95)
            limit = config.BREACH_RADIUS * (1.0 + rng.uniform(-0.16, 0.16))
            if d < limit:
                # fracture into two or three irregular chunks
                cuts = [0.0] + sorted(rng.uniform(0.3, 0.7) for _ in range(1 if d > 1.2 else 2)) + [1.0]
                for a, b, lo_z, hi_z in [(a, b, z0, z1) for a, b in zip(cuts, cuts[1:])
                                         for z0, z1 in _split(rng)]:
                    w = max(0.12, (b - a) * bw - 0.008)
                    px = cx - bw / 2 + (a + b) / 2 * bw
                    me = _block_mesh("Chunk", (w, depth * rng.uniform(0.35, 0.9), (hi_z - lo_z) * bh - 0.008), wall_mat, rng, 0.05)
                    pz = z + (lo_z + hi_z) / 2 * bh
                    o = _place("Chunk", me, (px, FY, pz))
                    power = max(0.0, 1.0 - d / (config.BREACH_RADIUS * 1.2))
                    radial = Vector((px - c.x, 0, pz - c.z))
                    radial = radial.normalized() if radial.length > 0.05 else Vector((0, 0, 1))
                    vel = Vector((0, 2.0 + 5.0 * power + rng.uniform(-1.0, 1.5), 0))
                    vel += radial * rng.uniform(1.8, 4.8)
                    vel.z += rng.uniform(-0.5, 2.0)
                    spin = Vector((rng.uniform(-9, 9), rng.uniform(-9, 9), rng.uniform(-9, 9)))
                    start = IMPACT - 1 + int(d * 1.2)
                    if abs(px) < 1.6:
                        vel.x += math.copysign(rng.uniform(1.0, 2.6), px or 1.0)
                    _simulate(o, Vector((px, FY, pz)), vel, spin, min(w, (hi_z - lo_z) * bh) * 0.5, start, rng)
                    moving += 1
            else:
                me = _block_mesh("Block", (bw - 0.012, depth, bh - 0.012), wall_mat, rng, 0.008)
                o = _place("Block", me, (cx, FY, cz))
                if d < limit + 0.75:     # loosened stones around the hole
                    o.keyframe_insert("rotation_euler", frame=IMPACT)
                    o.keyframe_insert("location", frame=IMPACT)
                    o.rotation_euler = (rng.uniform(-0.09, 0.09), rng.uniform(-0.09, 0.09), rng.uniform(-0.14, 0.14))
                    o.location.y += rng.uniform(-0.05, 0.22)
                    o.keyframe_insert("rotation_euler", frame=IMPACT + 8)
                    o.keyframe_insert("location", frame=IMPACT + 8)
        z += bh
        row += 1
    print(f"[destruction] {moving} masonry chunks animated, impact frame {IMPACT}")
    return moving


def exterior():
    """Storm night seen through the hole."""
    sky = materials.emission("BreachSky", (0.16, 0.26, 0.40), 1.1)
    utils.box("ExteriorSky", (40, 0.2, 24), (0, FY - 14, 8), sky, "Exterior")
    rock = materials.stone("Ruins", (0.004, 0.004, 0.005), (0.02, 0.02, 0.022), scale=0.8)
    rng = random.Random(5)
    for i in range(22):
        x = -14 + i * 1.35 + rng.uniform(-0.4, 0.4)
        h = rng.uniform(1.0, 5.5)
        utils.box("Skyline", (rng.uniform(0.6, 1.3), 0.8, h), (x, FY - 11 + rng.uniform(-1, 1), h / 2), rock, "Exterior")
        if i % 3 == 0:
            utils.cylinder("SkySpire", 0.5, 2.2, (x, FY - 11, h + 1.1), rock, "Exterior", 6, radius_top=0.0, smooth=False)


def _dust_cloud(name, centre, start, size0, size1, density, drift, fade=130):
    mat = materials.smoke(name, (0.42, 0.38, 0.33), density)
    ball = utils.icosphere(name, 1.0, centre, mat, "VFX", 2)
    ball.visible_shadow = False
    utils.show_between(ball, start, min(config.FRAME_END, start + fade))
    c = Vector(centre)
    d = Vector(drift)
    for frame, s, k in ((start, 0.1, 0.0), (start + 10, 0.65, 0.55), (start + 36, 0.9, 1.0), (start + fade, 1.0, 1.3)):
        ball.location = c + d * k
        ball.scale = Vector(size0).lerp(Vector(size1), s)
        ball.keyframe_insert("location", frame=frame)
        ball.keyframe_insert("scale", frame=frame)
    socket = mat.node_tree.nodes["Density"].inputs[1]
    for frame, val in ((start, density), (start + 24, density * 0.7), (start + fade, 0.0)):
        socket.default_value = val
        socket.keyframe_insert("default_value", frame=frame)


def dust_and_debris(wall_mat):
    grit = materials.stone("Grit", (0.05, 0.045, 0.04), (0.2, 0.17, 0.14), scale=6.0, bump=0.1)
    spark = materials.emission("ImpactSpark", (1.0, 0.55, 0.18), 30.0)
    c = config.BREACH_CENTER + Vector((0, 0.2, 0))
    effects.burst("BreachRubble", c, grit, 650, IMPACT, 4.0, (2.0, 13.0), (0.015, 0.085),
                  bias=(0, 1.1, 0.1), jitter=(1.6, 0.2, 1.6), drag=0.9, seed=11, delay=0.15)
    effects.burst("BreachGrit", c, grit, 1400, IMPACT, 3.5, (1.0, 9.0), (0.004, 0.02),
                  bias=(0, 0.8, 0.1), jitter=(2.0, 0.3, 2.0), drag=2.2, gravity=5.0, seed=21, delay=0.3)
    effects.burst("BreachSparks", c, spark, 130, IMPACT, 1.1, (6.0, 18.0), (0.004, 0.012),
                  bias=(0, 1.0, 0.1), jitter=(0.5, 0.1, 0.5), drag=2.0, stretch=9.0, seed=31)
    _dust_cloud("DustBreach", (0, FY + 0.9, 2.6), IMPACT, (0.8, 0.6, 0.8), (4.6, 3.2, 3.2), 1.1, (0, 1.4, -0.7))
    _dust_cloud("DustFloor", (0, FY + 2.2, 0.4), IMPACT + 12, (0.8, 0.8, 0.3), (5.5, 4.0, 1.1), 0.9, (0, 1.2, 0))

    # landing impact
    land = config.IRONMAN_STAND + Vector((0, 0, 0.08))
    f = config.TOUCHDOWN
    effects.burst("LandGrit", land, grit, 420, f, 1.6, (2.0, 7.0), (0.008, 0.04),
                  bias=(0, 0, 0.35), jitter=(0.35, 0.35, 0.02), drag=2.4, seed=51, delay=0.05)
    _dust_cloud("DustLand", (land.x, land.y, 0.15), f, (0.4, 0.4, 0.12), (3.0, 3.0, 0.75), 1.3, (0, 0, 0.1), fade=80)
    # cracked floor under the landing
    crack = materials.emission("LandCrack", (0.0, 0.0, 0.0), 0.0)
    rng = random.Random(9)
    for i in range(11):
        a = i * math.tau / 11 + rng.uniform(-0.2, 0.2)
        p = Vector((land.x, land.y, 0.028))
        pts = [p.copy()]
        for _ in range(4):
            a += rng.uniform(-0.45, 0.45)
            p += Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(0.08, 0.20)
            pts.append(p.copy())
        o = utils.curve_object("Crack", pts, 0.008, crack, "VFX", resolution=1)
        for k, point in enumerate(o.data.splines[0].points):
            point.radius = 1.0 - k / len(pts)
        utils.show_between(o, f, config.FRAME_END)


def build(wall_mat):
    n = wall(wall_mat)
    exterior()
    dust_and_debris(wall_mat)
    return n
