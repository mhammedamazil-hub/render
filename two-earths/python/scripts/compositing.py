"""In-scene live-action composite: the graded, rotoscoped footage on a metric card standing on
the ledge (so it gets true perspective, occlusion and an alpha-shaped sun shadow), contact
shadow, and the final display grade."""
import bpy, os, json
import numpy as np
from config import *
from planetary_materials import new_mat, lin
import card_sequence

def human_card(coll, ground_z):
    """ground_z: ledge altitude (world Z) at the standing point."""
    card_dir, _ = card_sequence.ensure()
    img = bpy.data.images.load(os.path.join(card_dir, "h_0001.png"))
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
    contact_shadow(coll, o.location)
    # Blender shows magenta outside a sequence's range, so hold the first/last real frame as stills.
    holds = []
    for tag, frame in (("hold_first", 1), ("hold_last", 176)):
        still = m.copy()
        still.name = f"footage_{tag}"
        node = next(n for n in still.node_tree.nodes if n.type == "TEX_IMAGE")
        node.image = bpy.data.images.load(os.path.join(card_dir, f"h_{frame:04d}.png"))
        mesh = me.copy()
        mesh.materials[0] = still
        h_ob = bpy.data.objects.new(f"PERFORMER_{tag}", mesh)
        h_ob.location = o.location
        h_ob.visible_diffuse = False
        coll.objects.link(h_ob)
        holds.append(h_ob)
    return o, holds

def ledge_y():
    s = np.hypot(LEDGE_X, LEDGE_D)
    return float(R * np.sin(s / R) * LEDGE_D / s)

def contact_shadow(coll, loc):
    m, t = new_mat("contact_shadow")
    uv = t.n("ShaderNodeTexCoord").outputs["Object"]
    r = t.n("ShaderNodeVectorMath", {0: uv}, operation="LENGTH").outputs["Value"]
    a = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.ramp(r, 0.15, 1.0)), 0.62)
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
    c = vs.curve_mapping.curves[3]
    c.points.new(0.22, 0.19)
    c.points.new(0.72, 0.76)
    vs.curve_mapping.update()
