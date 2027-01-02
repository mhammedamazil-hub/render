"""In-scene live-action composite: the graded, rotoscoped footage on a metric card standing on
the ledge (so it gets true perspective, occlusion and an alpha-shaped sun shadow), contact
shadow, and the final display grade."""
import bpy, os, json
import numpy as np
from config import *
from planetary_materials import new_mat, lin

def human_card(coll, ground_z):
    """ground_z: ledge altitude (world Z) at the standing point."""
    img = bpy.data.images.load(os.path.join(GEN, "human_card/h_0001.png"))
    img.source = "SEQUENCE"
    m, t = new_mat("live_action_footage")
    tex = t.n("ShaderNodeTexImage", image=img, extension="CLIP")
    tex.image_user.frame_duration = 176
    tex.image_user.frame_start = SHOT["human"]
    tex.image_user.use_auto_refresh = True
    e = t.n("ShaderNodeEmission", {"Color": tex.outputs["Color"], "Strength": 1.0})
    clear = t.n("ShaderNodeBsdfTransparent")
    mix = t.n("ShaderNodeMixShader", {0: tex.outputs["Alpha"], 1: clear.outputs[0], 2: e.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": mix.outputs[0]})
    w, h = CARD_W / 2, CARD_H
    zb = -(1280 - CARD_CONTACT) / 1280 * h
    me = bpy.data.meshes.new("footage_card")
    me.from_pydata([(-w, 0, zb), (w, 0, zb), (w, 0, zb + h), (-w, 0, zb + h)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = c
    me.materials.append(m)
    o = bpy.data.objects.new("PERFORMER_footage", me)
    o.location = (LEDGE_X, ledge_y(), ground_z + 0.00002)
    o.visible_diffuse = False
    coll.objects.link(o)
    o.visible_shadow = False
    contact_shadow(coll, o.location)
    # Blender shows magenta outside a sequence's range, so hold the first/last real frame as stills.
    holds = []
    for tag, frame in (("hold_first", 1), ("hold_last", 176)):
        still = m.copy()
        still.name = f"footage_{tag}"
        node = next(n for n in still.node_tree.nodes if n.type == "TEX_IMAGE")
        node.image = bpy.data.images.load(os.path.join(GEN, f"human_card/h_{frame:04d}.png"))
        mesh = me.copy()
        mesh.materials[0] = still
        h_ob = bpy.data.objects.new(f"PERFORMER_{tag}", mesh)
        h_ob.location = o.location
        h_ob.visible_diffuse = False
        coll.objects.link(h_ob)
        holds.append(h_ob)
    # A camera-invisible copy turned to face the sun casts a full-width silhouette shadow.
    az = np.arctan2(-0.40, -0.66)
    for src in [o] + holds:
        sh = src.copy()
        sh.name = src.name + "_shadow"
        sh.visible_camera = False
        sh.visible_shadow = True
        sh.visible_glossy = False
        sh.visible_transmission = False
        sh.rotation_euler = (0, 0, az + np.pi / 2)
        sh.location = (o.location[0], o.location[1], o.location[2] + 0.00004)
        coll.objects.link(sh)
        holds.append(sh) if src is not o else None
        if src is o:
            body_shadow = sh
    return o, holds, body_shadow

def ledge_y():
    s = np.hypot(LEDGE_X, LEDGE_D)
    return float(R * np.sin(s / R) * LEDGE_D / s)

def contact_shadow(coll, loc):
    m, t = new_mat("contact_shadow")
    uv = t.n("ShaderNodeTexCoord").outputs["Object"]
    r = t.n("ShaderNodeVectorMath", {0: uv}, operation="LENGTH").outputs["Value"]
    a = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.ramp(r, 0.15, 1.0)), 0.72)
    dark = t.n("ShaderNodeEmission", {"Color": (0.004, 0.005, 0.006, 1)})
    clear = t.n("ShaderNodeBsdfTransparent")
    mix = t.n("ShaderNodeMixShader", {0: a, 1: clear.outputs[0], 2: dark.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": mix.outputs[0]})
    me = bpy.data.meshes.new("shadow_disc")
    k = np.linspace(0, 2 * np.pi, 32, endpoint=False)
    me.from_pydata([(np.cos(v), np.sin(v), 0) for v in k], [], [tuple(range(32))])
    me.materials.append(m)
    o = bpy.data.objects.new("contact_shadow", me)
    o.location = (loc[0] + 0.00004, loc[1], loc[2] + 0.00006)
    o.scale = (0.00048, 0.0003, 1)
    o.visible_shadow = False
    o.visible_diffuse = False
    coll.objects.link(o)
    return o

def display_grade(scene):
    vs = scene.view_settings
    vs.view_transform = "Standard"
    vs.use_curve_mapping = True
    vs.exposure = 0.0
    c = vs.curve_mapping.curves[3]
    c.points.new(0.18, 0.145)
    c.points.new(0.5, 0.515)
    c.points.new(0.8, 0.825)
    vs.curve_mapping.update()


def shot_dust(coll, puff_mat, origin):
    """Atmosphere around the performer: drifting motes, ground dust as he is forced down,
    and grit lifting toward the incoming Earth. All keyframed, no simulation cache."""
    from atmosphere import ico, puff
    import library
    rng = np.random.default_rng(31)
    ox, oy, oz = origin
    mesh = ico("shot_dust_mesh", 3)
    mesh.materials.append(puff_mat)
    start, end = SHOT["human"] - 10, SHOT["pull"] + 60
    objs = []
    for i in range(300):                        # motes catching the sun
        p = np.array([rng.uniform(-0.0028, 0.0028), rng.uniform(-0.0035, 0.002), rng.uniform(0.00005, 0.0025)])
        s = rng.uniform(1.5e-6, 5e-6)
        o = puff(coll, mesh, f"mote_{i}", p + origin, (s, s, s), (0.95, 0.86, 0.70, rng.uniform(0.5, 0.9)))
        drift = np.array([rng.uniform(1, 5) * 1e-6, 0, rng.uniform(-0.5, 2.5) * 1e-6])
        for f in (start, end):
            o.location = p + origin + drift * (f - start)
            o.keyframe_insert("location", frame=f)
        objs.append(o)
    for i in range(70):                         # dust kicked up at feet and knee
        born = SHOT["human"] + int(rng.uniform(0, 70) if i < 14 else rng.uniform(55, 130))
        a = rng.uniform(0, 2 * np.pi)
        base = np.array([np.cos(a) * rng.uniform(0.0002, 0.0007), np.sin(a) * rng.uniform(0.0001, 0.0005), 0.00008])
        s = rng.uniform(0.00012, 0.00038)
        o = puff(coll, mesh, f"ground_dust_{i}", base + origin, (s, s, s * 0.55), (0.55, 0.49, 0.40, 0.0))
        for k, al, grow in ((0, 0.0, 0.5), (10, 0.15, 0.8), (60, 0.07, 1.6), (120, 0.0, 2.2)):
            o.color = (0.55, 0.49, 0.40, al)
            o.location = base * np.array([1 + k * 0.012, 1 + k * 0.012, 1 + k * 0.01]) + origin
            o.scale = (s * grow, s * grow, s * 0.55 * grow)
            for path in ("color", "location", "scale"):
                o.keyframe_insert(path, frame=born + k)
        objs.append(o)
    grit = library.meshes("rock_moss_set_01", ["rock_moss_set_01_rock03", "rock_moss_set_01_rock04"], tint=0.9, unit="width", decimate=0.1)
    for i in range(130):                        # pebbles torn loose by the incoming planet's gravity
        x = rng.uniform(-0.004, 0.0045)
        y = rng.uniform(-0.0012, 0.006)
        if abs(x) < 0.0007 and y < 0.001:
            x += 0.0012 * (1 if x >= 0 else -1)
        born = SHOT["human"] + int(rng.uniform(15, 130))
        s = rng.uniform(0.000015, 0.00006)
        o = bpy.data.objects.new(f"grit_{i}", grit[i % 2])
        o.scale = (s, s, s)
        coll.objects.link(o)
        v = rng.uniform(0.6, 1.8) * 1e-5
        spin = rng.uniform(-0.05, 0.05, 3)
        for f in range(born, end + 1, 12):
            k = f - born
            o.location = (ox + x, oy + y, oz + 0.00001 + v * k * min(k / 40, 1))
            o.rotation_euler = tuple(spin * k)
            o.keyframe_insert("location", frame=f)
            o.keyframe_insert("rotation_euler", frame=f)
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=1)
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=born)
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=end)
        objs.append(o)
    return objs
