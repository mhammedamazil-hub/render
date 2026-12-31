"""Landing / take-off ground damage, ballistic debris, dust, thrusters and ground glow.
Everything is real geometry with ordinary keyframes (no simulation cache to lose)."""
import math
import random
import bpy
import bmesh
from mathutils import Matrix, Vector, noise

from animation import IMPACT, LIFTOFF, N, M, sm, clamp

G = Vector((0, 0, -9.81))
TILE = (0.27, 0.215, 0.18)       # linear albedo sampled from the paving


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def obj(col, name, verts, faces, mat, alpha=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if alpha is not None:
        a = me.attributes.new("a", "FLOAT", "POINT")
        a.data.foreach_set("value", alpha)
    if mat:
        me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    return o


def show_from(o, f):
    for fr, hidden in ((1, True), (f, False)):
        o.hide_render = o.hide_viewport = hidden
        o.keyframe_insert("hide_render", frame=fr)
        o.keyframe_insert("hide_viewport", frame=fr)


def mat_new(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, m.node_tree.nodes, m.node_tree.links, m.node_tree.nodes.new("ShaderNodeOutputMaterial")


def surface_mat(name, color, rough=0.95, use_alpha=False):
    m, nd, ln, out = mat_new(name)
    b = nd.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = 0.15
    if use_alpha:
        a = nd.new("ShaderNodeAttribute")
        a.attribute_name = "a"
        ln.new(a.outputs["Fac"], b.inputs["Alpha"])
    ln.new(b.outputs[0], out.inputs["Surface"])
    return m


# ------------------------------------------------------------------ cracks
def ribbon(verts, faces, alpha, pts, widths, z):
    base = len(verts)
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        n = Vector((-d.y, d.x, 0)) * widths[i] / 2
        verts += [Vector((p.x, p.y, z)) + n, Vector((p.x, p.y, z)) - n]
        alpha += [0.92, 0.92]
    for i in range(len(pts) - 1):
        k = base + 2 * i
        faces.append((k, k + 1, k + 3, k + 2))


def crack(col, name, centre, radius, frame, seed, mats):
    rng = random.Random(seed)
    verts, faces, alpha = [], [], []
    spokes = 11
    for s in range(spokes):
        ang = math.tau * (s + rng.uniform(-0.3, 0.3)) / spokes
        length = radius * rng.uniform(0.45, 1.15)
        pts = [Vector((math.cos(ang), math.sin(ang), 0)) * 0.07]
        steps = 7
        for i in range(1, steps + 1):
            ang += rng.uniform(-0.42, 0.42)
            pts.append(pts[-1] + Vector((math.cos(ang), math.sin(ang), 0)) * (length / steps))
        ribbon(verts, faces, alpha, pts, [0.036 * (1 - i / (steps + 0.4)) + 0.003 for i in range(steps + 1)], 0.004)
        if rng.random() < 0.75:                                  # side branch
            i = rng.randint(2, 4)
            a2 = ang + rng.choice((-1, 1)) * rng.uniform(0.6, 1.3)
            br = [pts[i]]
            for _ in range(4):
                a2 += rng.uniform(-0.4, 0.4)
                br.append(br[-1] + Vector((math.cos(a2), math.sin(a2), 0)) * (length * 0.09))
            ribbon(verts, faces, alpha, br, [0.017, 0.013, 0.009, 0.006, 0.001], 0.0042)
    for ring in (0.17, 0.30):                                    # broken concentric fractures
        a = 0.0
        while a < math.tau:
            span = rng.uniform(0.35, 0.9)
            pts = [Vector((math.cos(a + span * i / 4), math.sin(a + span * i / 4), 0))
                   * radius * ring * rng.uniform(0.85, 1.15) * 1.5 for i in range(5)]
            ribbon(verts, faces, alpha, pts, [0.004, 0.016, 0.019, 0.015, 0.003], 0.0045)
            a += span + rng.uniform(0.15, 0.6)
    lines = obj(col, name + "_cracks", verts, faces, mats["crack"], alpha)

    # shallow broken crater: dark centre fading outwards
    verts, faces, alpha = [Vector((0, 0, 0.003))], [], [0.93]
    seg = 28
    jag = [rng.uniform(0.7, 1.25) for _ in range(seg)]
    for k, (r, al) in enumerate(((0.09, 0.85), (0.16, 0.6), (0.34, 0.0))):
        for i in range(seg):
            a = math.tau * i / seg
            rr = r * radius / 0.7 * (jag[i] if k < 2 else 1.0)
            verts.append(Vector((math.cos(a) * rr, math.sin(a) * rr, 0.003)))
            alpha.append(al)
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((0, 1 + i, 1 + j))
        for k in range(2):
            faces.append((1 + k * seg + i, 1 + (k + 1) * seg + i, 1 + (k + 1) * seg + j, 1 + k * seg + j))
    hole = obj(col, name + "_crater", verts, faces, mats["hole"], alpha)

    parts = [lines, hole]
    for i in range(26):                                          # lifted tile chips round the rim
        a = rng.uniform(0, math.tau)
        r = radius * rng.uniform(0.17, 0.42)
        chip = rock(col, f"{name}_chip{i:02d}", rng.uniform(0.022, 0.06), rng, mats["chip"], flat=0.35)
        chip.location = (math.cos(a) * r, math.sin(a) * r, 0.012)
        chip.rotation_euler = (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), a)
        parts.append(chip)
    root = bpy.data.objects.new(name + "_root", None)
    root.location = (centre.x, centre.y, 0)
    col.objects.link(root)
    for f, s in ((frame, 0.45), (frame + 2, 1.0)):
        root.scale = (s, s, 1)
        root.keyframe_insert("scale", frame=f)
    for p in parts:
        p.parent = root
        show_from(p, frame)


def rock(col, name, size, rng, mat, flat=0.7):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=size)
    for v in bm.verts:
        v.co *= rng.uniform(0.55, 1.4)
        v.co.z *= flat
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    return o


# ------------------------------------------------------------------ debris
def debris(col, name, centre, frame, count, speed, seed, mat):
    rng = random.Random(seed)
    for i in range(count):
        size = rng.uniform(0.008, 0.03) if i > 8 else rng.uniform(0.035, 0.055)
        o = rock(col, f"{name}_{i:03d}", size, rng, mat)
        a = rng.uniform(0, math.tau)
        hv = speed * rng.uniform(0.25, 1.0) * (0.55 if i <= 8 else 1.0)
        p = centre + Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(0.05, 0.3)
        p.z = 0.03
        v = Vector((math.cos(a) * hv, math.sin(a) * hv, rng.uniform(0.6, 3.0)))
        rot = Vector((rng.uniform(0, 6), rng.uniform(0, 6), rng.uniform(0, 6)))
        spin = Vector((rng.uniform(-14, 14), rng.uniform(-14, 14), rng.uniform(-14, 14)))
        show_from(o, frame)
        for f in range(frame, N + 1):
            o.location, o.rotation_euler = p, rot
            o.keyframe_insert("location", frame=f)
            o.keyframe_insert("rotation_euler", frame=f)
            for _ in range(4):                       # 120 Hz integration, bounce + friction
                dt = 1 / 120
                v += G * dt
                p = p + v * dt
                rot = rot + spin * dt
                if p.z < size * 0.5:
                    p.z = size * 0.5
                    v = Vector((v.x * 0.6, v.y * 0.6, -v.z * 0.28))
                    spin *= 0.55
                    if abs(v.z) < 0.35:
                        v.z = 0
                        v *= 0.8
                        spin *= 0.6
            if v.length < 0.05 and p.z <= size * 0.51:
                o.location, o.rotation_euler = p, rot
                o.keyframe_insert("location", frame=f + 1)
                o.keyframe_insert("rotation_euler", frame=f + 1)
                break


# ------------------------------------------------------------------ dust
def dust_material():
    m, nd, ln, out = mat_new("DustPuff")
    tc = nd.new("ShaderNodeTexCoord")
    info = nd.new("ShaderNodeObjectInfo")
    off = nd.new("ShaderNodeVectorMath")
    off.operation = "MULTIPLY_ADD"
    off.inputs[1].default_value = (37.0, 37.0, 37.0)
    comb = nd.new("ShaderNodeCombineXYZ")
    for i in range(3):
        ln.new(info.outputs["Random"], comb.inputs[i])
    ln.new(comb.outputs[0], off.inputs[0])
    ln.new(tc.outputs["Object"], off.inputs[2])
    nz = nd.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.6
    nz.inputs["Detail"].default_value = 5.0
    nz.inputs["Roughness"].default_value = 0.65
    ln.new(off.outputs[0], nz.inputs["Vector"])

    def math_node(op, a, b=None):
        n = nd.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                ln.new(v, n.inputs[i])
        return n.outputs[0]

    length = nd.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    ln.new(tc.outputs["Object"], length.inputs[0])
    fall = math_node("MAXIMUM", math_node("SUBTRACT", 1.0, length.outputs["Value"]), 0.0)
    fall = math_node("POWER", fall, 1.3)
    tex = math_node("MAXIMUM", math_node("MULTIPLY", math_node("SUBTRACT", nz.outputs["Fac"], 0.36), 3.6), 0.0)
    op = nd.new("ShaderNodeAttribute")
    op.attribute_type = "OBJECT"
    op.attribute_name = "opacity"
    alpha = math_node("MINIMUM", math_node("MULTIPLY", math_node("MULTIPLY", fall, tex), op.outputs["Fac"]), 1.0)
    em = nd.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.40, 0.335, 0.28, 1)
    tr = nd.new("ShaderNodeBsdfTransparent")
    mix = nd.new("ShaderNodeMixShader")
    ln.new(alpha, mix.inputs["Fac"])
    ln.new(tr.outputs[0], mix.inputs[1])
    ln.new(em.outputs[0], mix.inputs[2])
    ln.new(mix.outputs[0], out.inputs["Surface"])
    return m


def puffs(col, name, centre, frame, count, cam, mat, seed, speed, rise, life, size, opacity, spread_delay=0):
    rng = random.Random(seed)
    quad = bpy.data.meshes.get("dust_quad")
    if not quad:
        quad = bpy.data.meshes.new("dust_quad")
        quad.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
        quad.materials.append(mat)
    for i in range(count):
        o = bpy.data.objects.new(f"{name}_{i:03d}", quad)
        col.objects.link(o)
        a = math.tau * (i + rng.random()) / count * 1.0 + rng.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), 0))
        v = speed * rng.uniform(0.3, 1.0)
        start = frame + rng.randint(0, spread_delay)
        L = life * rng.uniform(0.7, 1.2)
        s0 = size * rng.uniform(0.7, 1.3)
        vz = rise * rng.uniform(0.2, 1.0)
        c = o.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = cam, "TRACK_Z", "UP_Y"
        o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
        show_from(o, start)
        for f in range(start, min(N, int(start + L)) + 1):
            t = (f - start) / 30.0
            u = (f - start) / L
            run = v * 0.33 * (1 - math.exp(-t / 0.33))       # air drag
            sc = s0 * (0.45 + 1.8 * (1 - math.exp(-t / 0.45)))
            o.location = centre + d * (0.30 + run)
            o.location.z = sc * 0.46 + vz * 0.5 * (1 - math.exp(-t / 0.5))
            o.scale = (sc, sc * 0.62, sc)
            o["opacity"] = opacity * min(1.0, 0.45 + u * 6) * max(0.0, 1 - u) ** 1.4
            for dp in ("location", "scale"):
                o.keyframe_insert(dp, frame=f)
            o.keyframe_insert('["opacity"]', frame=f)
        end = int(start + L) + 1
        if end <= N:
            o.hide_render = o.hide_viewport = True
            o.keyframe_insert("hide_render", frame=end)
            o.keyframe_insert("hide_viewport", frame=end)


# ------------------------------------------------------------------ thrusters
def additive_material(name, color, strength_prop="glow", radial=True):
    """pure additive light (transparent + emission); strength = object property."""
    m, nd, ln, out = mat_new(name)
    op = nd.new("ShaderNodeAttribute")
    op.attribute_type = "OBJECT"
    op.attribute_name = strength_prop
    a = nd.new("ShaderNodeAttribute")
    a.attribute_name = "a"
    mul = nd.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    ln.new(op.outputs["Fac"], mul.inputs[0])
    ln.new(a.outputs["Fac"], mul.inputs[1])
    em = nd.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1)
    ln.new(mul.outputs[0], em.inputs["Strength"])
    add = nd.new("ShaderNodeAddShader")
    tr = nd.new("ShaderNodeBsdfTransparent")
    ln.new(tr.outputs[0], add.inputs[0])
    ln.new(em.outputs[0], add.inputs[1])
    ln.new(add.outputs[0], out.inputs["Surface"])
    return m


def disc(col, name, radius, mat, power=2.0):
    verts, faces, alpha = [Vector()], [], [1.0]
    rings, seg = 8, 36
    for k in range(1, rings + 1):
        r = k / rings
        for i in range(seg):
            a = math.tau * i / seg
            verts.append(Vector((math.cos(a), math.sin(a), 0)) * radius * r)
            alpha.append((1 - r) ** power)
    for i in range(seg):
        j = (i + 1) % seg
        faces.append((0, 1 + i, 1 + j))
        for k in range(rings - 1):
            faces.append((1 + k * seg + i, 1 + (k + 1) * seg + i, 1 + (k + 1) * seg + j, 1 + k * seg + j))
    return obj(col, name, verts, faces, mat, alpha)


def jet_mesh(col, name, mat):
    """tapered exhaust along -Z with fading alpha."""
    verts, faces, alpha = [], [], []
    seg, rings = 14, 8
    for k in range(rings + 1):
        t = k / rings
        r = 0.045 + 0.05 * math.sin(math.pi * min(t * 1.4, 1)) * (1 - t)
        r *= (1 - 0.6 * t)
        for i in range(seg):
            a = math.tau * i / seg
            verts.append(Vector((math.cos(a) * r, math.sin(a) * r, -t)))
            alpha.append((1 - t) ** 1.7)
    for k in range(rings):
        for i in range(seg):
            j = (i + 1) % seg
            faces.append((k * seg + i, k * seg + j, (k + 1) * seg + j, (k + 1) * seg + i))
    return obj(col, name, verts, faces, mat, alpha)


def thrust_level(f, hand):
    if f < IMPACT + 2:                      # braking burn on the way down
        return (0.55 if hand else 1.0) * (1 - sm(12, IMPACT + 2, f))
    up = sm(114, 124, f) * 0.45 + sm(124, LIFTOFF + 2, f) * 0.55
    return up * (0.6 if hand else 1.0)


def thrusters(col, arm):
    sc = bpy.context.scene
    jet = additive_material("Repulsor_Jet", (0.45, 0.75, 1.0))
    core = additive_material("Repulsor_Core", (0.75, 0.9, 1.0))
    items = []
    for side in ("Left", "Right"):
        for kind in ("boot", "palm"):
            j = jet_mesh(col, f"jet_{side}_{kind}", jet)
            c = disc(col, f"core_{side}_{kind}", 0.075 if kind == "boot" else 0.055, core, 0.8)
            ld = bpy.data.lights.new(f"rep_{side}_{kind}", "POINT")
            ld.color = (0.55, 0.78, 1.0)
            ld.shadow_soft_size = 0.07
            li = bpy.data.objects.new(ld.name, ld)
            col.objects.link(li)
            items.append((side, kind, j, c, li))
    for f in range(1, N + 1):
        sc.frame_set(f)
        P = arm.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
        up = (P[M + "Spine2"].head - P[M + "Hips"].head).normalized()
        for side, kind, j, c, li in items:
            hand = kind == "palm"
            lv = thrust_level(f, hand) * (0.93 + 0.07 * noise.noise(Vector((f * 1.7, len(side), 0))))
            if hand:
                h, m = P[M + side + "Hand"].head, P[M + side + "HandMiddle1"].head
                pos = h.lerp(m, 0.6)
                d = (-up * 0.8 + (m - h).normalized() * 0.4).normalized()
            else:
                pos = P[M + side + "Foot"].head.lerp(P[M + side + "ToeBase"].head, 0.45) - up * 0.09
                d = -up
            length = (0.22 if hand else 0.42) + (0.55 if f >= LIFTOFF else 0.0) * (0.4 if hand else 1)
            ground = pos.z / max(-d.z, 0.2) if d.z < 0 else 9
            length = max(0.02, min(length * max(lv, 0.05), max(ground - 0.02, 0.02)))
            q = (-d).to_track_quat("Z", "Y")
            j.location, j.rotation_euler, j.scale = pos, q.to_euler(), (1, 1, length)
            c.location, c.rotation_euler = pos + d * 0.015, q.to_euler()
            li.location = pos + d * 0.09
            li.location.z = max(li.location.z, 0.05)
            li.data.energy = (9 if hand else 22) * lv
            j["glow"], c["glow"] = 7.0 * lv, 16.0 * lv
            for o in (j, c):
                for dp in ("location", "rotation_euler", "scale"):
                    o.keyframe_insert(dp, frame=f)
                o.keyframe_insert('["glow"]', frame=f)
                o.hide_render = o.hide_viewport = lv < 0.02
                o.keyframe_insert("hide_render", frame=f)
                o.keyframe_insert("hide_viewport", frame=f)
            li.keyframe_insert("location", frame=f)
            li.data.keyframe_insert("energy", frame=f)


def ground_glow(col, name, centre, keys):
    mat = bpy.data.materials.get("Ground_Glow") or additive_material("Ground_Glow", (0.35, 0.62, 1.0))
    o = disc(col, name, 1.5, mat, 2.4)
    o.location = (centre.x, centre.y, 0.008)
    o.visible_shadow = False
    for f, v in keys:
        o["glow"] = v
        o.keyframe_insert('["glow"]', frame=f)


def build(arm, cam):
    sc = bpy.context.scene

    def bone(f, n):
        sc.frame_set(f)
        return arm.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones[M + n].head.copy()

    knee = bone(IMPACT + 3, "LeftLeg"); knee.z = 0
    front = bone(IMPACT + 3, "RightFoot"); front.z = 0
    off = (bone(LIFTOFF - 1, "LeftFoot") + bone(LIFTOFF - 1, "RightFoot")) / 2; off.z = 0
    mats = {"crack": surface_mat("Crack_Dark", (0.012, 0.009, 0.007), 1.0, True),
            "hole": surface_mat("Crater_Shade", (0.03, 0.023, 0.018), 1.0, True),
            "chip": surface_mat("Tile_Chip", TILE),
            "debris": surface_mat("Tile_Debris", tuple(c * 0.75 for c in TILE))}
    dm = dust_material()
    dmg = collection("FX_GroundDamage")
    crack(dmg, "Landing", knee, 0.75, IMPACT, 3, mats)
    crack(dmg, "Landing_front", front, 0.38, IMPACT, 8, mats)
    crack(dmg, "Takeoff", off, 0.62, LIFTOFF, 11, mats)
    deb = collection("FX_Debris")
    debris(deb, "LandDebris", knee, IMPACT, 90, 3.0, 5, mats["debris"])
    debris(deb, "TakeoffDebris", off, LIFTOFF, 75, 3.6, 9, mats["debris"])
    dust = collection("FX_Dust")
    puffs(dust, "LandRing", knee, IMPACT, 48, cam, dm, 1, speed=4.6, rise=0.15, life=34, size=0.21, opacity=0.55)
    puffs(dust, "LandCloud", knee, IMPACT, 24, cam, dm, 2, speed=1.3, rise=0.75, life=44, size=0.27, opacity=0.30,
          spread_delay=3)
    puffs(dust, "PreLift", off, 116, 22, cam, dm, 4, speed=2.6, rise=0.05, life=16, size=0.16, opacity=0.6,
          spread_delay=8)
    puffs(dust, "LiftRing", off, LIFTOFF, 56, cam, dm, 6, speed=6.0, rise=0.2, life=30, size=0.28, opacity=0.95)
    puffs(dust, "LiftColumn", off, LIFTOFF, 22, cam, dm, 7, speed=0.8, rise=1.8, life=30, size=0.27, opacity=0.65,
          spread_delay=6)
    thr = collection("FX_Thrusters")
    thrusters(thr, arm)
    ground_glow(thr, "glow_landing", knee, [(1, 0), (9, 0.0), (15, 0.35), (IMPACT, 0.5), (IMPACT + 5, 0)])
    ground_glow(thr, "glow_takeoff", off, [(1, 0), (114, 0), (123, 0.45), (LIFTOFF + 1, 1.1),
                                           (132, 0.6), (138, 0.18), (146, 0)])
    return {"landing_contact": list(knee), "takeoff_point": list(off)}
