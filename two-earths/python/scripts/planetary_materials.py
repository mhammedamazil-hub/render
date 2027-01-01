"""Node materials. A shared node group holds the keyframed view state (no drivers, no scripts),
so SheepIt machines evaluate any frame independently."""
import bpy
from config import R

def lin(c):
    return tuple((v / 255.0) ** 2.2 for v in c) + (1.0,)

HAZE = lin((132, 172, 214))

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

    def glob(self):
        node = self.n("ShaderNodeGroup")
        node.node_tree = globals_group()
        return node.outputs

def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, NT(m.node_tree)

def planet_surface(name, seed, haze_len=48.0, emissive_core=False):
    m, t = new_mat(name)
    glob = t.glob()
    pp = t.attr("pp", "Vector")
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
    # ---- local region: classified vertex colours + two scales of procedural grain
    geo = t.n("ShaderNodeNewGeometry")
    grain = t.noise(geo.outputs["Position"], 14.0, 9.0, 0.68)
    fine = t.noise(geo.outputs["Position"], 900.0, 6.0, 0.65)
    camd = t.n("ShaderNodeCameraData").outputs["View Distance"]
    closeup = t.math("SUBTRACT", 1.0, t.ramp(camd, 0.03, 0.3))
    var = t.math("ADD", 0.45, t.math("MULTIPLY", grain, 1.1))
    var = t.math("MULTIPLY", var, t.math("ADD", 1.0, t.math("MULTIPLY", t.math("SUBTRACT", fine, 0.5), t.math("MULTIPLY", closeup, 1.4))))
    loc_col = t.n("ShaderNodeVectorMath", {0: t.attr("col", "Color"), 3: var}, operation="SCALE").outputs[0]
    local = t.math("MULTIPLY", t.attr("local"), glob["near_view"])
    base = t.mix(local, glob_col, loc_col)
    rough = t.math("MAXIMUM", glob_rough, t.math("MULTIPLY", local, 0.92))
    bump = t.n("ShaderNodeBump", {"Height": grain, "Distance": 0.035, "Strength": t.math("MULTIPLY", local, 0.75)})
    bump2 = t.n("ShaderNodeBump", {"Height": fine, "Distance": 0.0004, "Strength": closeup, "Normal": bump.outputs[0]})
    bsdf = t.n("ShaderNodeBsdfPrincipled", {"Base Color": base, "Roughness": rough, "Normal": bump2.outputs[0],
                                            "Specular IOR Level": 0.25})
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
