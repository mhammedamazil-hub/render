"""All shader networks: set materials, energy materials and character fixes."""
import glob
import os

import bpy

import config

_cache = {}


def reset_cache():
    _cache.clear()


def _new(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    return mat, nt, out


def _bsdf(nt, out, **values):
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.location = (300, 0)
    for k, v in values.items():
        b.inputs[k.replace("_", " ")].default_value = v
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return b


def _node(nt, kind, **attrs):
    n = nt.nodes.new(kind)
    for k, v in attrs.items():
        setattr(n, k, v)
    return n


def _noise(nt, coord, scale, detail=6.0, rough=0.6):
    n = _node(nt, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    nt.links.new(coord, n.inputs["Vector"])
    return n.outputs["Fac"]


def _ramp(nt, fac, stops):
    r = _node(nt, "ShaderNodeValToRGB")
    els = r.color_ramp.elements
    while len(els) < len(stops):
        els.new(0.5)
    for el, (pos, color) in zip(els, stops):
        el.position = pos
        el.color = (*color, 1.0) if len(color) == 3 else color
    nt.links.new(fac, r.inputs["Fac"])
    return r.outputs["Color"]


def _bump(nt, height, strength, distance=0.05, normal=None):
    b = _node(nt, "ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = distance
    nt.links.new(height, b.inputs["Height"])
    if normal is not None:
        nt.links.new(normal, b.inputs["Normal"])
    return b.outputs["Normal"]


def stone(name, dark, light, rough=(0.55, 0.85), scale=1.6, bump=0.55, metallic=0.0):
    """Weathered stone: world-space mottling, pitted bump, per-object tint."""
    if name in _cache:
        return _cache[name]
    mat, nt, out = _new(name)
    b = _bsdf(nt, out, Metallic=metallic)
    geo = _node(nt, "ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    info = _node(nt, "ShaderNodeObjectInfo")

    mottled = _noise(nt, pos, scale, 8.0, 0.65)
    mix = _node(nt, "ShaderNodeMath", operation="ADD")
    jitter = _node(nt, "ShaderNodeMath", operation="MULTIPLY_ADD")
    jitter.inputs[1].default_value = 0.22
    jitter.inputs[2].default_value = -0.11
    nt.links.new(info.outputs["Random"], jitter.inputs[0])
    nt.links.new(mottled, mix.inputs[0])
    nt.links.new(jitter.outputs[0], mix.inputs[1])
    color = _ramp(nt, mix.outputs[0], [(0.32, dark), (0.72, light)])
    nt.links.new(color, b.inputs["Base Color"])

    r = _node(nt, "ShaderNodeMapRange")
    r.inputs["From Min"].default_value = 0.35
    r.inputs["From Max"].default_value = 0.65
    r.inputs["To Min"].default_value = rough[0]
    r.inputs["To Max"].default_value = rough[1]
    nt.links.new(_noise(nt, pos, scale * 0.6, 4.0), r.inputs["Value"])
    nt.links.new(r.outputs["Result"], b.inputs["Roughness"])

    n1 = _bump(nt, _noise(nt, pos, scale * 4.0, 8.0, 0.7), bump, 0.04)
    vor = _node(nt, "ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
    vor.inputs["Scale"].default_value = scale * 0.9
    nt.links.new(pos, vor.inputs["Vector"])
    cracks = _ramp(nt, vor.outputs["Distance"], [(0.0, (0, 0, 0)), (0.025, (1, 1, 1))])
    nt.links.new(_bump(nt, cracks, bump * 0.45, 0.02, n1), b.inputs["Normal"])
    _cache[name] = mat
    return mat


def metal(name, color, rough=0.35, noise_scale=9.0, bump=0.15):
    if name in _cache:
        return _cache[name]
    mat, nt, out = _new(name)
    b = _bsdf(nt, out, Metallic=1.0)
    tc = _node(nt, "ShaderNodeTexCoord").outputs["Object"]
    wear = _noise(nt, tc, noise_scale, 8.0, 0.7)
    nt.links.new(_ramp(nt, wear, [(0.35, tuple(c * 0.35 for c in color)), (0.65, color)]),
                 b.inputs["Base Color"])
    mr = _node(nt, "ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = rough * 0.6
    mr.inputs["To Max"].default_value = min(1.0, rough * 1.6)
    nt.links.new(wear, mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
    nt.links.new(_bump(nt, _noise(nt, tc, noise_scale * 6, 4.0), bump, 0.01), b.inputs["Normal"])
    _cache[name] = mat
    return mat


def cloth(name, color):
    if name in _cache:
        return _cache[name]
    mat, nt, out = _new(name)
    b = _bsdf(nt, out, Roughness=0.9)
    b.inputs["Sheen Weight"].default_value = 0.04
    b.inputs["Specular IOR Level"].default_value = 0.15
    pos = _node(nt, "ShaderNodeNewGeometry").outputs["Position"]
    nt.links.new(_ramp(nt, _noise(nt, pos, 3.0), [(0.3, tuple(c * 0.45 for c in color)), (0.7, color)]),
                 b.inputs["Base Color"])
    nt.links.new(_bump(nt, _noise(nt, pos, 60.0, 2.0), 0.35, 0.01), b.inputs["Normal"])
    _cache[name] = mat
    return mat


def emission(name, color, strength):
    if name in _cache:
        return _cache[name]
    mat, nt, out = _new(name)
    e = _node(nt, "ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1.0)
    e.inputs["Strength"].default_value = strength
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    _cache[name] = mat
    return mat


def emission_value(mat):
    """The Strength socket of an emission material, for keyframing."""
    return next(n for n in mat.node_tree.nodes if n.type == "EMISSION").inputs["Strength"]


def glow(name, color, strength, edge=1.6, flicker=3.0):
    """Soft additive energy shell: emission that fades towards the silhouette
    and is broken up by animated noise."""
    if name in _cache:
        return _cache[name]
    mat, nt, out = _new(name)
    lw = _node(nt, "ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    face = _node(nt, "ShaderNodeMath", operation="SUBTRACT")
    face.inputs[0].default_value = 1.0
    nt.links.new(lw.outputs["Facing"], face.inputs[1])
    pw = _node(nt, "ShaderNodeMath", operation="POWER")
    pw.inputs[1].default_value = edge
    nt.links.new(face.outputs[0], pw.inputs[0])

    geo = _node(nt, "ShaderNodeNewGeometry")
    noise = _node(nt, "ShaderNodeTexNoise", noise_dimensions="4D")
    noise.inputs["Scale"].default_value = flicker
    noise.inputs["Detail"].default_value = 3.0
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    drv = noise.inputs["W"].driver_add("default_value").driver
    drv.type = "SCRIPTED"
    drv.expression = "frame / 7.0"  # simple expression: works without auto-run
    sharp = _ramp(nt, noise.outputs["Fac"], [(0.38, (0.05,) * 3), (0.68, (1, 1, 1))])

    mul = _node(nt, "ShaderNodeMath", operation="MULTIPLY")
    nt.links.new(pw.outputs[0], mul.inputs[0])
    nt.links.new(sharp, mul.inputs[1])
    stren = _node(nt, "ShaderNodeMath", operation="MULTIPLY")
    stren.inputs[1].default_value = strength
    nt.links.new(mul.outputs[0], stren.inputs[0])

    e = _node(nt, "ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1.0)
    nt.links.new(stren.outputs[0], e.inputs["Strength"])
    tr = _node(nt, "ShaderNodeBsdfTransparent")
    add = _node(nt, "ShaderNodeAddShader")
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(e.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    _cache[name] = mat
    return mat


def fog(name, density, color=(0.8, 0.86, 0.9), anisotropy=0.45):
    mat, nt, out = _new(name)
    v = _node(nt, "ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*color, 1.0)
    v.inputs["Anisotropy"].default_value = anisotropy
    pos = _node(nt, "ShaderNodeNewGeometry").outputs["Position"]
    # denser, wispy layer near the floor
    sep = _node(nt, "ShaderNodeSeparateXYZ")
    nt.links.new(pos, sep.inputs[0])
    low = _node(nt, "ShaderNodeMapRange")
    low.inputs["From Min"].default_value = 0.0
    low.inputs["From Max"].default_value = 2.2
    low.inputs["To Min"].default_value = density * 3.2
    low.inputs["To Max"].default_value = density
    nt.links.new(sep.outputs["Z"], low.inputs["Value"])
    wisp = _node(nt, "ShaderNodeMath", operation="MULTIPLY")
    nt.links.new(low.outputs["Result"], wisp.inputs[0])
    nt.links.new(_ramp(nt, _noise(nt, pos, 0.45, 3.0), [(0.35, (0.35,) * 3), (0.7, (1.6,) * 3)]),
                 wisp.inputs[1])
    nt.links.new(wisp.outputs[0], v.inputs["Density"])
    nt.links.new(v.outputs[0], out.inputs["Volume"])
    return mat


def smoke(name, color, density):
    """Animated-noise volume used for dust clouds (density keyed by caller)."""
    mat, nt, out = _new(name)
    v = _node(nt, "ShaderNodeVolumePrincipled")
    v.inputs["Color"].default_value = (*color, 1.0)
    v.inputs["Anisotropy"].default_value = 0.3
    tc = _node(nt, "ShaderNodeTexCoord").outputs["Object"]
    length = _node(nt, "ShaderNodeVectorMath", operation="LENGTH")
    nt.links.new(tc, length.inputs[0])
    fall = _node(nt, "ShaderNodeMapRange")
    fall.inputs["From Min"].default_value = 0.4
    fall.inputs["From Max"].default_value = 1.0
    fall.inputs["To Min"].default_value = 1.0
    fall.inputs["To Max"].default_value = 0.0
    nt.links.new(length.outputs["Value"], fall.inputs["Value"])
    puffs = _ramp(nt, _noise(nt, tc, 2.4, 6.0, 0.65), [(0.45, (0, 0, 0)), (0.68, (1, 1, 1))])
    m1 = _node(nt, "ShaderNodeMath", operation="MULTIPLY")
    nt.links.new(fall.outputs["Result"], m1.inputs[0])
    nt.links.new(puffs, m1.inputs[1])
    m2 = _node(nt, "ShaderNodeMath", operation="MULTIPLY")
    m2.name = "Density"
    m2.inputs[1].default_value = density
    nt.links.new(m1.outputs[0], m2.inputs[0])
    nt.links.new(m2.outputs[0], v.inputs["Density"])
    nt.links.new(v.outputs[0], out.inputs["Volume"])
    return mat


# -------------------------------------------------------------- characters ---
def tune_doom(meshes):
    """Keep the asset's own textures; only tidy settings for physically based
    lighting (the glTF was authored for a flat mobile viewer)."""
    seen = set()
    for obj in meshes:
        for mat in obj.data.materials:
            if mat is None or mat.name in seen or not mat.use_nodes:
                continue
            seen.add(mat.name)
            for n in mat.node_tree.nodes:
                if n.type != "BSDF_PRINCIPLED":
                    continue
                rough = n.inputs["Roughness"]
                if not rough.is_linked:
                    rough.default_value = max(0.38, min(rough.default_value, 0.7))


def _load(path):
    """Load a texture, downscaling very large maps into the cache once."""
    size = config.OPTIONS["texture_size"]
    cache_dir = os.path.join(config.PATHS["cache"], f"textures_{size}")
    small = os.path.join(cache_dir, os.path.basename(path))
    if os.path.exists(small):
        return bpy.data.images.load(small, check_existing=True)
    img = bpy.data.images.load(path, check_existing=True)
    w, h = img.size
    if size and max(w, h) > size:
        os.makedirs(cache_dir, exist_ok=True)
        f = size / max(w, h)
        img.scale(max(1, int(w * f)), max(1, int(h * f)))
        img.filepath_raw = small
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)
        return bpy.data.images.load(small, check_existing=True)
    return img


def wire_ironman(meshes, tex_dir):
    """The FBX carries material slots but no texture links; connect the PBR
    maps that ship beside it."""
    prefix = "For_Substance_Low_Polly_"
    stems = {"Red Part": "Red_Part", "Silver Part": "Silver_Part", "Gold Part": "Gold_Part",
             "Arc Reactor": "Arc_Reactor", "Lights": "Lights"}

    def find(stem, kind):
        hits = glob.glob(os.path.join(tex_dir, f"{prefix}{stem}_{kind}*"))
        return hits[0] if hits else None

    used = {m for o in meshes for m in o.data.materials if m}
    for mat in used:
        base = mat.name.split(".")[0]
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (600, 0)
        b = _bsdf(nt, out)
        if base == "Glass":
            b.inputs["Base Color"].default_value = (0.6, 0.85, 1.0, 1.0)
            b.inputs["Roughness"].default_value = 0.05
            b.inputs["Emission Color"].default_value = (0.45, 0.8, 1.0, 1.0)
            b.inputs["Emission Strength"].default_value = 3.0
            continue
        stem = stems.get(base)
        if stem is None:
            raise RuntimeError(f"Unexpected Iron Man material: {mat.name}")
        linked = []
        for kind, socket, data in (("BaseCo", "Base Color", False), ("Metall", "Metallic", True),
                                   ("Roughn", "Roughness", True), ("Normal", "Normal", True)):
            path = find(stem, kind)
            if not path:
                continue
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = _load(path)
            tex.location = (-400, -280 * len(linked))
            if data:
                tex.image.colorspace_settings.name = "Non-Color"
            if kind == "Normal":
                nm = nt.nodes.new("ShaderNodeNormalMap")
                nt.links.new(tex.outputs["Color"], nm.inputs["Color"])
                nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
            else:
                nt.links.new(tex.outputs["Color"], b.inputs[socket])
            linked.append(kind)
            if kind == "BaseCo" and base in ("Lights", "Arc Reactor"):
                nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
                b.inputs["Emission Strength"].default_value = 9.0 if base == "Lights" else 1.8
        if "BaseCo" not in linked:
            raise RuntimeError(f"No base colour texture found for {mat.name} in {tex_dir}")
        b.inputs["Coat Weight"].default_value = 0.35
        b.inputs["Coat Roughness"].default_value = 0.12
        print(f"[materials] {mat.name}: wired {linked}")
