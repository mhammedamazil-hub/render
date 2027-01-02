"""Sky/space world, soft 3D cloud puffs, orbital cloud deck and atmospheric limb shells."""
import os
import bpy, bmesh
import numpy as np
from config import *
from planetary_materials import new_mat, lin, HAZE, PH
from reference_reconstruction import px_to_world

rng = np.random.default_rng(7)

def world():
    w = bpy.data.worlds.new("sky_and_space")
    bpy.context.scene.world = w
    w.use_nodes = True
    from planetary_materials import NT
    t = NT(w.node_tree)
    glob = t.glob()
    d = t.n("ShaderNodeTexCoord").outputs["Generated"]
    up = t.n("ShaderNodeSeparateXYZ", {0: d}).outputs["Z"]
    # gradient sampled from the reference photograph, plus faint high cirrus
    sky = t.mix(t.ramp(up, -0.01, 0.07), lin((180, 199, 214)), lin((137, 174, 206)))
    sky = t.mix(t.ramp(up, 0.07, 0.17), sky, lin((108, 146, 186)))
    sky = t.mix(t.ramp(up, 0.17, 0.6), sky, lin((72, 110, 160)))
    wisps = t.n("ShaderNodeVectorMath", {0: d, 1: (3.0, 3.0, 22.0)}, operation="MULTIPLY").outputs[0]
    sky = t.mix(t.math("MULTIPLY", t.ramp(t.noise(wisps, 2.2, 11.0, 0.72), 0.5, 0.82), 0.4), sky, lin((198, 210, 226)))
    # stars
    vor = t.n("ShaderNodeTexVoronoi", {"Vector": d, "Scale": 520.0}).outputs["Distance"]
    star = t.math("MULTIPLY", t.math("SUBTRACT", 1.0, t.ramp(vor, 0.03, 0.12)),
                  t.math("POWER", t.noise(d, 90.0, 2.0), 6.0))
    star = t.math("MULTIPLY", star, 34.0)
    space = t.n("ShaderNodeCombineXYZ", {0: star, 1: star, 2: t.math("MULTIPLY", star, 1.15)}).outputs[0]
    col = t.mix(glob["atmo"], space, sky)
    # camera rays see the graded sky; all lighting rays use a real captured sky (CC0 HDRI)
    img = bpy.data.images.load(os.path.join(PH, "sky.hdr"), check_existing=True)
    hdr = t.n("ShaderNodeTexEnvironment", {"Vector": d}, image=img).outputs["Color"]
    hdr = t.n("ShaderNodeVectorMath", {0: hdr, 1: (3.0, 3.0, 3.0)}, operation="MINIMUM").outputs[0]   # the sun lamps supply the sun
    amb = t.mix(glob["atmo"], (0.012, 0.015, 0.025, 1.0), t.scale_col(hdr, 0.85))
    cam = t.n("ShaderNodeLightPath").outputs["Is Camera Ray"]
    col = t.mix(cam, amb, col)
    bg = t.n("ShaderNodeBackground", {"Color": col, "Strength": 1.0})
    t.n("ShaderNodeOutputWorld", {"Surface": bg.outputs[0]})

def puff_material():
    """Soft cloud/dust particle: object colour gives tint and opacity (keyframeable per object)."""
    m, t = new_mat("soft_puff")
    info = t.n("ShaderNodeObjectInfo")
    geo = t.n("ShaderNodeNewGeometry")
    coord = t.n("ShaderNodeTexCoord").outputs["Object"]
    off = t.n("ShaderNodeCombineXYZ", {0: t.math("MULTIPLY", info.outputs["Random"], 37.0)}).outputs[0]
    p = t.n("ShaderNodeVectorMath", {0: coord, 1: off}, operation="ADD").outputs[0]
    n = t.noise(p, 2.1, 7.0, 0.68)
    facing = t.n("ShaderNodeLayerWeight", {"Blend": 0.5}).outputs["Facing"]
    core = t.math("POWER", t.math("SUBTRACT", 1.0, facing), 1.5)
    alpha = t.math("MULTIPLY", t.math("MULTIPLY", core, t.ramp(n, 0.38, 0.7)), 1.5, True)
    alpha = t.math("MULTIPLY", alpha, info.outputs["Alpha"])
    alpha = t.math("MULTIPLY", alpha, t.math("SUBTRACT", 1.0, geo.outputs["Backfacing"]))
    nz = t.n("ShaderNodeSeparateXYZ", {0: geo.outputs["Normal"]}).outputs["Z"]
    shade = t.math("ADD", 0.72, t.math("ADD", t.math("MULTIPLY", nz, 0.24), t.math("MULTIPLY", t.math("SUBTRACT", n, 0.5), 0.7)))
    col = t.n("ShaderNodeVectorMath", {0: info.outputs["Color"], 3: shade}, operation="SCALE").outputs[0]
    e = t.n("ShaderNodeEmission", {"Color": col})
    clear = t.n("ShaderNodeBsdfTransparent")
    mix = t.n("ShaderNodeMixShader", {0: alpha, 1: clear.outputs[0], 2: e.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": mix.outputs[0]})
    return m

def ico(name, sub, radius=1.0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=radius)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me

def puff(coll, mesh, name, loc, scale, rgba):
    o = bpy.data.objects.new(name, mesh)
    o.location = loc
    o.scale = scale
    o.color = rgba
    o.visible_shadow = False
    o.visible_diffuse = False
    coll.objects.link(o)
    return o

def sprite_material(i):
    """Pre-lit ray-marched cumulus; object colour = tint, object alpha = opacity."""
    m, t = new_mat(f"cumulus_{i}")
    img = bpy.data.images.load(os.path.join(GEN, f"clouds/cloud_{i}.png"))
    tex = t.n("ShaderNodeTexImage", image=img, extension="CLIP")
    info = t.n("ShaderNodeObjectInfo")
    col = t.n("ShaderNodeVectorMath", {0: tex.outputs["Color"], 1: info.outputs["Color"]}, operation="MULTIPLY").outputs[0]
    e = t.n("ShaderNodeEmission", {"Color": col})
    clear = t.n("ShaderNodeBsdfTransparent")
    mix = t.n("ShaderNodeMixShader", {0: t.math("MULTIPLY", tex.outputs["Alpha"], info.outputs["Alpha"]), 1: clear.outputs[0], 2: e.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": mix.outputs[0]})
    return m

def clouds(coll, mat):
    mats = [sprite_material(i) for i in range(6)]
    planes = []
    for i, m in enumerate(mats):
        me = bpy.data.meshes.new(f"cloud_card_{i}")
        me.from_pydata([(-0.5, 0, -0.36), (0.5, 0, -0.36), (0.5, 0, 0.64), (-0.5, 0, 0.64)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new()
        for k, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
            uv.data[k].uv = c
        me.materials.append(m)
        planes.append(me)
    objs = []
    # (px, py, depth_km, width_px, height_px, grey, opacity, puffs) measured from the reference
    spec = [(12,422,40,50,22,0,0.9,10), (125,455,36,130,44,0,0.95,34), (215,468,35,90,30,0,0.9,20),
            (262,418,42,40,16,0,0.8,7), (352,478,38,55,16,0,0.8,9), (425,442,34,150,50,0,0.95,40),
            (505,425,36,110,62,0,0.95,34), (605,428,33,140,48,0,0.95,36), (737,428,40,36,10,0,0.8,5),
            (795,455,37,75,26,0,0.85,14), (1130,415,30,150,52,0,0.95,40), (1245,400,28,190,60,0,0.95,48),
            (25,478,38,80,20,0,0.8,10),
            # grey overcast hugging the top corners of the inverted world
            (60,25,12.5,340,80,1,0.95,60), (230,45,13,250,60,1,0.85,36), (430,5,13,220,36,1,0.75,24),
            (1170,25,12.5,340,80,1,0.95,60), (1320,60,12,180,70,1,0.85,24), (1060,75,15,160,36,1,0.6,16),
            (650,65,16,150,30,1,0.5,12), (560,300,22,250,18,1,0.25,16), (1010,312,23,260,20,1,0.25,16)]
    for ci, (px, py, d, wpx, hpx, grey, op, n) in enumerate(spec):
        for k in range(3 if grey else 1):
            c = np.array(px_to_world(px + (k - 1 if grey else 0) * wpx * 0.28, py + (0 if grey else hpx * 0.25) + k * 4, d + k * 0.15))
            c[2] -= d * d / (2 * R)
            w, h = wpx / REF_F * d * 1.28, hpx / REF_F * d * 1.55
            tint = (0.40, 0.43, 0.49) if grey else (0.93, 0.93, 0.94)
            o = puff(coll, planes[(ci * 2 + k) % 6], f"cloud_{ci}_{k}", c, (w, 1, h), (*tint, op * (0.72 if grey else 0.97)))
            o["grey"] = grey
            objs.append(o)
    return objs

def _shell(name, radius, mat, coll):
    me = ico(name, 6, radius)
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    o.visible_shadow = False
    o.visible_diffuse = False
    coll.objects.link(o)
    return o

def shells(coll_for, planets):
    m, t = new_mat("limb_atmosphere")
    glob = t.glob()
    geo = t.n("ShaderNodeNewGeometry")
    facing = t.n("ShaderNodeLayerWeight", {"Blend": 0.5}).outputs["Facing"]
    rim = t.math("ADD", 0.04, t.math("MULTIPLY", t.math("POWER", facing, 5.0), 0.85))
    rim = t.math("MULTIPLY", rim, t.math("SUBTRACT", 1.0, t.ramp(facing, 0.93, 1.0)))
    rim = t.math("MULTIPLY", rim, t.math("SUBTRACT", 1.0, glob["near_view"]))
    rim = t.math("MULTIPLY", rim, t.math("SUBTRACT", 1.0, geo.outputs["Backfacing"]))
    # day side only
    dot = t.n("ShaderNodeVectorMath", {0: geo.outputs["Normal"], 1: (-0.72, -0.52, 0.0)}, operation="DOT_PRODUCT").outputs["Value"]
    rim = t.math("MULTIPLY", rim, t.ramp(dot, -0.25, 0.55))
    e = t.n("ShaderNodeEmission", {"Color": lin((92, 160, 255)), "Strength": 1.4})
    clear = t.n("ShaderNodeBsdfTransparent")
    mix = t.n("ShaderNodeMixShader", {0: rim, 1: clear.outputs[0], 2: e.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": mix.outputs[0]})

    c, t = new_mat("orbital_clouds")
    glob = t.glob()
    geo = t.n("ShaderNodeNewGeometry")
    p = t.n("ShaderNodeTexCoord").outputs["Object"]
    warp = t.n("ShaderNodeTexNoise", {"Vector": p, "Scale": 1 / 2400.0, "Detail": 5.0}).outputs["Color"]
    p2 = t.n("ShaderNodeVectorMath", {0: p, 1: t.n("ShaderNodeVectorMath", {0: warp, 3: 900.0}, operation="SCALE").outputs[0]}, operation="ADD").outputs[0]
    cov = t.ramp(t.noise(p2, 1 / 1900.0, 12.0, 0.66), 0.5, 0.68)
    alpha = t.math("MULTIPLY", cov, t.math("SUBTRACT", 1.0, glob["near_view"]))
    alpha = t.math("MULTIPLY", alpha, t.math("SUBTRACT", 1.0, geo.outputs["Backfacing"]))
    bsdf = t.n("ShaderNodeBsdfDiffuse", {"Color": lin((240, 243, 248))})
    clear = t.n("ShaderNodeBsdfTransparent")
    mix = t.n("ShaderNodeMixShader", {0: alpha, 1: clear.outputs[0], 2: bsdf.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": mix.outputs[0]})

    out = []
    for i, pl in enumerate(planets):
        zc = -R if i == 0 else R
        for nm, rad, mat in (("clouds", R + 14, c), ("limb", R + 75, m)):
            o = _shell(f"{'AB'[i]}_{nm}", rad, mat, coll_for[i])
            o.parent = pl
            o.location = (0, 0, zc)
            o.rotation_euler = (i * 1.7 + 0.4, i * 0.9, i * 2.1)
            out.append(o)
    return out
