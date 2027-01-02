"""Node materials. A shared node group holds the keyframed view state (no drivers, no scripts),
so SheepIt machines evaluate any frame independently."""
import bpy
import os
from config import R, ROOT

PH = os.path.join(ROOT, "assets/polyhaven")
_MEAN = {}

def tex_image(name):
    return bpy.data.images.load(os.path.join(PH, "tex", name + "_diff.jpg"), check_existing=True)

def mean_lum(img):
    """Mean linear luminance, used to turn a scan into a neutral detail multiplier."""
    if img.name not in _MEAN:
        import numpy as np
        a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
        img.pixels.foreach_get(a)
        rgb = a.reshape(-1, 4)[::7, :3] ** 2.2
        _MEAN[img.name] = float((rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)).mean())
    return _MEAN[img.name]

def lin(c):
    return tuple((v / 255.0) ** 2.2 for v in c) + (1.0,)

HAZE = lin((138, 164, 192))

def globals_group():
    g = bpy.data.node_groups.get("GLOBALS")
    if g:
        return g
    g = bpy.data.node_groups.new("GLOBALS", "ShaderNodeTree")
    out = g.nodes.new("NodeGroupOutput")
    for name in ("near_view", "atmo"):
        g.interface.new_socket(name, in_out="OUTPUT", socket_type="NodeSocketFloat")
        v = g.nodes.new("ShaderNodeValue")
        v.name = name
        g.links.new(v.outputs[0], out.inputs[name])
    return g

class NT:
    """Tiny node-tree builder."""
    def __init__(self, tree):
        self.t = tree
        tree.nodes.clear()

    def n(self, kind, inputs=None, **props):
        node = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(node, k, v)
        for k, v in (inputs or {}).items():
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, node.inputs[k])
            else:
                node.inputs[k].default_value = v
        return node

    def math(self, op, a, b=0.0, clamp=False):
        return self.n("ShaderNodeMath", {0: a, 1: b}, operation=op, use_clamp=clamp).outputs[0]

    def mix(self, fac, a, b):
        node = self.n("ShaderNodeMix", data_type="RGBA")
        for i, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, node.inputs[i])
            else:
                node.inputs[i].default_value = v
        return node.outputs[2]

    def noise(self, vec, scale, detail=6.0, rough=0.6):
        return self.n("ShaderNodeTexNoise", {"Vector": vec, "Scale": scale, "Detail": detail,
                                             "Roughness": rough}).outputs["Fac"]

    def ramp(self, fac, a, b):
        return self.n("ShaderNodeMapRange", {0: fac, 1: a, 2: b}, interpolation_type="SMOOTHSTEP").outputs[0]

    def attr(self, name, out="Fac"):
        return self.n("ShaderNodeAttribute", attribute_name=name).outputs[out]

    def scan(self, name, coord, tile, rot=0.0):
        """Box (tri-planar) projected scan -> detail value with mean 1. `tile` is the repeat size in km."""
        img = tex_image(name)
        v = self.n("ShaderNodeMapping", {"Vector": coord, "Rotation": (rot, rot * 0.7, rot * 1.3),
                                         "Scale": (1 / tile,) * 3}).outputs[0]
        node = self.n("ShaderNodeTexImage", {"Vector": v}, image=img, projection="BOX", projection_blend=0.35)
        lum = self.n("ShaderNodeRGBToBW", {0: node.outputs["Color"]}).outputs[0]
        return self.math("MULTIPLY", lum, 1.0 / mean_lum(img))

    def scale_col(self, col, k):
        return self.n("ShaderNodeVectorMath", {0: col, 3: k}, operation="SCALE").outputs[0]

    def glob(self):
        node = self.n("ShaderNodeGroup")
        node.node_tree = globals_group()
        return node.outputs

def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, NT(m.node_tree)

def planet_surface(name, seed, haze_len=44.0, emissive_core=False):
    m, t = new_mat(name)
    glob = t.glob()
    pp = t.n("ShaderNodeVectorMath", {0: t.n("ShaderNodeTexCoord").outputs["Object"], 1: (0.0, 0.0, R)}, operation="ADD").outputs[0]
    p = t.n("ShaderNodeVectorMath", {0: pp, 1: (seed * 3100.0, seed * 1700.0, 0)}, operation="ADD").outputs[0]
    # ---- global Earth: continents, oceans, deserts, polar ice
    cont = t.noise(p, 1 / 3600.0, 12.0, 0.62)
    land = t.ramp(cont, 0.505, 0.525)
    veg = t.ramp(t.noise(p, 1 / 1100.0, 8.0), 0.42, 0.58)
    ground = t.mix(veg, lin((168, 140, 96)), lin((46, 78, 40)))
    ground = t.mix(t.ramp(t.noise(p, 1 / 420.0, 9.0, 0.7), 0.56, 0.68), ground, lin((104, 92, 74)))
    lat = t.math("ABSOLUTE", t.n("ShaderNodeSeparateXYZ", {0: pp}).outputs["X"])
    ice = t.ramp(t.math("ADD", lat, t.math("MULTIPLY", t.noise(p, 1 / 500.0), 1400.0)), R * 0.93, R * 1.0)
    ocean = t.mix(t.ramp(cont, 0.47, 0.505), lin((8, 28, 66)), lin((22, 74, 112)))
    glob_col = t.mix(ice, t.mix(land, ocean, ground), lin((230, 236, 242)))
    glob_rough = t.math("SUBTRACT", 0.9, t.math("MULTIPLY", t.math("SUBTRACT", 1.0, land), 0.62))
    # ---- local region: classification (vertex data) + photographic detail from CC0 scans
    oc = t.n("ShaderNodeTexCoord").outputs["Object"]
    camd = t.n("ShaderNodeCameraData").outputs["View Distance"]
    near3 = t.math("SUBTRACT", 1.0, t.ramp(camd, 0.8, 3.5))
    closeup = t.math("SUBTRACT", 1.0, t.ramp(camd, 0.04, 0.35))
    m3 = t.n("ShaderNodeSeparateColor", {0: t.attr("mask", "Color")}).outputs
    rock_m, snow_m, forest_m = m3[0], m3[1], m3[2]
    r1 = t.scan("cliff", oc, 1.15, 0.31)
    r2 = t.scan("rock", oc, 0.23, 0.9)
    r3 = t.scan("rock", oc, 0.031, 0.2)
    g1 = t.scan("grass", oc, 0.16, 0.5)
    g2 = t.scan("scree", oc, 0.47, 1.1)
    g3 = t.scan("meadow", oc, 0.0036, 0.0)
    f1 = t.scan("forest", oc, 0.07, 0.4)
    macro = t.noise(oc, 2.3, 7.0, 0.65)
    detail_r = t.math("MULTIPLY", t.math("POWER", r1, 0.55), t.math("POWER", r2, 0.7))
    detail_r = t.math("MULTIPLY", detail_r, t.math("ADD", 1.0, t.math("MULTIPLY", t.math("SUBTRACT", r3, 1.0), t.math("MULTIPLY", near3, 0.7))))
    detail_g = t.math("MULTIPLY", t.math("POWER", g1, 0.4), t.math("POWER", g2, 0.28))
    detail_g = t.math("MULTIPLY", detail_g, t.math("ADD", 1.0, t.math("MULTIPLY", t.math("SUBTRACT", g3, 1.0), t.math("MULTIPLY", closeup, 0.8))))
    detail = t.math("ADD", detail_g, t.math("MULTIPLY", t.math("SUBTRACT", detail_r, detail_g), rock_m))
    detail = t.math("ADD", detail, t.math("MULTIPLY", t.math("SUBTRACT", f1, detail), t.math("MULTIPLY", forest_m, 0.8)))
    detail = t.math("MINIMUM", t.math("MULTIPLY", detail, t.math("ADD", 0.55, t.math("MULTIPLY", macro, 0.9))), 2.4)
    detail = t.math("MULTIPLY", detail, 1.18)
    loc_col = t.scale_col(t.attr("col", "Color"), detail)
    # dry / lush patchiness so no slope is one flat green
    patch = t.math("MULTIPLY", t.ramp(t.noise(oc, 7.0, 8.0, 0.7), 0.5, 0.72), t.math("SUBTRACT", 1.0, rock_m))
    patch = t.math("MULTIPLY", patch, t.math("SUBTRACT", 1.0, forest_m))
    loc_col = t.mix(t.math("MULTIPLY", patch, 0.5), loc_col, t.scale_col(lin((112, 112, 72))[:3], detail))
    # snow: crisp, broken edges decided per pixel
    sv = t.math("ADD", snow_m, t.math("MULTIPLY", t.math("SUBTRACT", r2, 1.0), -0.12))
    sv = t.math("ADD", sv, t.math("MULTIPLY", t.math("SUBTRACT", t.noise(oc, 5.5, 10.0, 0.68), 0.5), 0.75))
    snow = t.ramp(sv, 0.47, 0.54)
    s1 = t.scan("snow", oc, 0.6, 0.15)
    snow_col = t.scale_col(lin((226, 232, 242))[:3], t.math("ADD", 0.5, t.math("MULTIPLY", s1, 0.5)))
    loc_col = t.mix(snow, loc_col, snow_col)
    local = t.math("MULTIPLY", t.attr("local"), glob["near_view"])
    base = t.mix(local, glob_col, loc_col)
    rough = t.math("MAXIMUM", glob_rough, t.math("MULTIPLY", local, 0.9))
    rk = t.math("MULTIPLY", local, t.math("SUBTRACT", 1.0, t.math("MULTIPLY", snow, 0.6)))
    rweight = t.math("MULTIPLY", rk, t.math("ADD", 0.22, t.math("MULTIPLY", rock_m, 0.78)))
    bump = t.n("ShaderNodeBump", {"Height": r1, "Distance": 0.06, "Strength": rweight})
    bump1 = t.n("ShaderNodeBump", {"Height": r2, "Distance": 0.014, "Strength": rweight, "Normal": bump.outputs[0]})
    bump1b = t.n("ShaderNodeBump", {"Height": g1, "Distance": 0.004, "Strength": t.math("MULTIPLY", local, 0.5), "Normal": bump1.outputs[0]})
    bump2 = t.n("ShaderNodeBump", {"Height": g3, "Distance": 0.00004, "Strength": closeup, "Normal": bump1b.outputs[0]})
    bsdf = t.n("ShaderNodeBsdfPrincipled", {"Base Color": base, "Roughness": rough, "Normal": bump2.outputs[0],
                                            "Specular IOR Level": 0.2})
    # ---- aerial perspective
    d = t.math("MAXIMUM", t.math("SUBTRACT", camd, 2.0), 0.0)
    haze = t.math("SUBTRACT", 1.0, t.math("POWER", 2.71828, t.math("MULTIPLY", d, -1.0 / haze_len)))
    haze = t.math("MULTIPLY", haze, glob["near_view"])
    emit = t.n("ShaderNodeEmission", {"Color": HAZE})
    mixed = t.n("ShaderNodeMixShader", {0: haze, 1: bsdf.outputs[0], 2: emit.outputs[0]})
    fade = t.math("MULTIPLY", t.attr("fade"), glob["near_view"])
    clear = t.n("ShaderNodeBsdfTransparent")
    final = t.n("ShaderNodeMixShader", {0: fade, 1: mixed.outputs[0], 2: clear.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": final.outputs[0]})
    return m

def lava():
    m, t = new_mat("molten_mantle")
    pos = t.n("ShaderNodeNewGeometry").outputs["Position"]
    n = t.noise(pos, 1 / 900.0, 10.0, 0.72)
    hot = t.ramp(n, 0.5, 0.64)
    col = t.mix(hot, lin((120, 22, 4)), lin((255, 176, 62)))
    strength = t.math("ADD", 0.08, t.math("MULTIPLY", t.math("POWER", hot, 2.0), 3.8))
    bsdf = t.n("ShaderNodeBsdfPrincipled", {"Base Color": lin((32, 22, 18)), "Roughness": 0.9,
                                            "Emission Color": col, "Emission Strength": strength})
    t.n("ShaderNodeOutputMaterial", {"Surface": bsdf.outputs[0]})
    return m

def simple(name, colour, rough=0.9, variation=0.6, scale=60.0, haze_len=48.0):
    m, t = new_mat(name)
    glob = t.glob()
    pos = t.n("ShaderNodeNewGeometry").outputs["Position"]
    rnd = t.n("ShaderNodeObjectInfo").outputs["Random"]
    k = t.math("ADD", 1 - variation / 2, t.math("MULTIPLY", t.math("ADD", t.noise(pos, scale), rnd), variation / 2))
    col = t.n("ShaderNodeVectorMath", {0: lin(colour)[:3], 3: k}, operation="SCALE").outputs[0]
    bsdf = t.n("ShaderNodeBsdfPrincipled", {"Base Color": col, "Roughness": rough, "Specular IOR Level": 0.2})
    camd = t.n("ShaderNodeCameraData").outputs["View Distance"]
    haze = t.math("SUBTRACT", 1.0, t.math("POWER", 2.71828, t.math("MULTIPLY", camd, -1.0 / haze_len)))
    haze = t.math("MULTIPLY", haze, glob["near_view"])
    emit = t.n("ShaderNodeEmission", {"Color": HAZE})
    mixed = t.n("ShaderNodeMixShader", {0: haze, 1: bsdf.outputs[0], 2: emit.outputs[0]})
    t.n("ShaderNodeOutputMaterial", {"Surface": mixed.outputs[0]})
    return m


def add_haze(m, haze_len=44.0, tint=1.0):
    """Give an imported (scanned) material the same aerial perspective as the terrain."""
    t = NT.__new__(NT)
    t.t = m.node_tree
    out = next(n for n in m.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    src = out.inputs["Surface"].links[0].from_socket
    if tint != 1.0:
        for b in [n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"]:
            if b.inputs["Base Color"].is_linked:
                col = b.inputs["Base Color"].links[0].from_socket
                m.node_tree.links.new(t.scale_col(col, tint), b.inputs["Base Color"])
    camd = t.n("ShaderNodeCameraData").outputs["View Distance"]
    haze = t.math("SUBTRACT", 1.0, t.math("POWER", 2.71828, t.math("MULTIPLY", camd, -1.0 / haze_len)))
    haze = t.math("MULTIPLY", haze, t.glob()["near_view"])
    emit = t.n("ShaderNodeEmission", {"Color": HAZE})
    mixed = t.n("ShaderNodeMixShader", {0: haze, 1: src, 2: emit.outputs[0]})
    m.node_tree.links.new(mixed.outputs[0], out.inputs["Surface"])
