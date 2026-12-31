"""Cycles shaders for TWO EARTHS.

Earth surface  : image maps (day / specular / normal / night) + procedural detail,
                 procedural fallback when maps are missing.
Clouds         : alpha shell that casts real shadows on the surface.
Atmosphere     : heterogeneous volume, Rayleigh + Mie with exponential falloff.
Collision      : world-space contact-plane clip, travelling melt front ("FX_heat"),
                 molten interface, ejecta / dust volumes, cooling debris.
Animated controls are Value nodes with fixed names (FX_*) keyed by simulations.py.
"""
from __future__ import annotations

import bpy

from . import config, utils


# ------------------------------------------------------------------ node builder
class NB:
    def __init__(self, nt):
        self.nt = nt

    def n(self, type_, **props):
        node = self.nt.nodes.new(type_)
        for k, v in props.items():
            setattr(node, k, v)
        return node

    def link(self, a, b):
        return self.nt.links.new(a, b)

    def feed(self, inp, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.link(v, inp)
        elif v is not None:
            inp.default_value = v

    def math(self, op, a, b=None, clamp=False):
        node = self.n("ShaderNodeMath", operation=op)
        node.use_clamp = clamp
        self.feed(node.inputs[0], a)
        if b is not None:
            self.feed(node.inputs[1], b)
        return node.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        node = self.n("ShaderNodeVectorMath", operation=op)
        self.feed(node.inputs[0], a)
        if b is not None:
            self.feed(node.inputs[1], b)
        if scale is not None:
            self.feed(utils.sock(node.inputs, "Scale", index=3), scale)
        return node

    def map_range(self, v, fmin, fmax, tmin=0.0, tmax=1.0, smooth=True):
        node = self.n("ShaderNodeMapRange")
        node.clamp = True
        if smooth:
            node.interpolation_type = "SMOOTHSTEP"
        self.feed(node.inputs["Value"], v)
        self.feed(node.inputs["From Min"], fmin)
        self.feed(node.inputs["From Max"], fmax)
        self.feed(node.inputs["To Min"], tmin)
        self.feed(node.inputs["To Max"], tmax)
        return node.outputs[0]

    def value(self, name, default):
        node = self.n("ShaderNodeValue")
        node.name = name
        node.label = name
        node.outputs[0].default_value = default
        return node.outputs[0]

    def noise(self, vector, scale, detail=6.0, rough=0.55, distortion=0.0, w=None):
        node = self.n("ShaderNodeTexNoise")
        if w is not None:
            node.noise_dimensions = "4D"
            self.feed(node.inputs["W"], w)
        self.feed(node.inputs["Vector"], vector)
        node.inputs["Scale"].default_value = scale
        node.inputs["Detail"].default_value = detail
        node.inputs["Roughness"].default_value = rough
        node.inputs["Distortion"].default_value = distortion
        return node                                  # outputs[0] = factor, outputs[1] = colour

    def image(self, img, vector, interpolation="Cubic"):
        node = self.n("ShaderNodeTexImage")
        node.image = img
        node.interpolation = interpolation
        self.link(vector, node.inputs["Vector"])
        return node

    def mix_color(self, fac, a, b, blend="MIX"):
        node = self.n("ShaderNodeMix")
        node.data_type = "RGBA"
        node.blend_type = blend
        self.feed(utils.sock(node.inputs, "Factor_Float", index=0), fac)
        self.feed(utils.sock(node.inputs, "A_Color", index=6), a)
        self.feed(utils.sock(node.inputs, "B_Color", index=7), b)
        return utils.sock(node.outputs, "Result_Color", index=2)

    def mix_shader(self, fac, a, b):
        node = self.n("ShaderNodeMixShader")
        self.feed(node.inputs[0], fac)
        self.link(a, node.inputs[1])
        self.link(b, node.inputs[2])
        return node.outputs[0]

    def add_shader(self, a, b):
        node = self.n("ShaderNodeAddShader")
        self.link(a, node.inputs[0])
        self.link(b, node.inputs[1])
        return node.outputs[0]

    def sep_x(self, vec):
        node = self.n("ShaderNodeSeparateXYZ")
        self.link(vec, node.inputs[0])
        return node.outputs[0]

    def blackbody(self, temp):
        node = self.n("ShaderNodeBlackbody")
        self.feed(node.inputs[0], temp)
        return node.outputs[0]

    def emission(self, color, strength):
        node = self.n("ShaderNodeEmission")
        self.feed(node.inputs["Color"], color)
        self.feed(node.inputs["Strength"], strength)
        return node.outputs[0]


def new_material(name):
    old = bpy.data.materials.get(name)
    if old:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True          # no-op (deprecated) on 5.x, required on 4.x
    except Exception:  # noqa: BLE001
        pass
    mat.node_tree.nodes.clear()
    return mat, NB(mat.node_tree)


# -------------------------------------------------------------- shared sub-graphs
def _clip_mask(nb, geo, clip_sign):
    """1 where the body has crossed the contact plane x = 0 (world space)."""
    x = nb.sep_x(geo.outputs["Position"])
    return nb.math("GREATER_THAN", nb.math("MULTIPLY", x, float(clip_sign)), 0.0)


def _impact_cos(nb, geo, impact_sign):
    """cos(angle) between a shading point and the impact point, seen from the planet centre."""
    oi = nb.n("ShaderNodeObjectInfo")
    rel = nb.vmath("SUBTRACT", geo.outputs["Position"], oi.outputs["Location"]).outputs[0]
    nrm = nb.vmath("NORMALIZE", rel).outputs[0]
    return nb.math("MULTIPLY", nb.sep_x(nrm), float(impact_sign))


def _heat_mask(nb, cosang, coords, radius, offset=0.0, width=0.14):
    """0..1 mask that is 1 behind the travelling melt front. Front position = Value 'FX_heat'."""
    front = nb.nt.nodes.get("FX_heat")
    front = front.outputs[0] if front else nb.value("FX_heat", 2.0)
    n = nb.noise(coords, 1.3 * config.EARTH_RADIUS / radius, detail=8.0, rough=0.6).outputs[0]
    jitter = nb.math("MULTIPLY", nb.math("SUBTRACT", n, 0.5), 0.4)
    v = nb.math("ADD", cosang, jitter)
    lo = nb.math("ADD", front, offset - width)
    hi = nb.math("ADD", front, offset)
    return nb.map_range(v, lo, hi, 0.0, 1.0)


def _procedural_earth(nb, coords, radius):
    k = config.EARTH_RADIUS / radius
    n = nb.noise(coords, 0.26 * k, detail=12.0, rough=0.58, distortion=0.25).outputs[0]
    land = nb.map_range(n, 0.52, 0.56)
    veg = nb.noise(coords, 0.9 * k, detail=6.0).outputs[0]
    land_col = nb.mix_color(veg, (0.07, 0.11, 0.035, 1.0), (0.30, 0.24, 0.15, 1.0))
    color = nb.mix_color(land, (0.012, 0.045, 0.11, 1.0), land_col)
    ocean = nb.math("SUBTRACT", 1.0, land)
    return color, ocean


# ------------------------------------------------------------------ Earth surface
def build_earth_surface(name, tex, radius, clip_sign=0, impact_sign=0, night=None):
    night = config.NIGHT_LIGHTS_STRENGTH if night is None else night
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    tc = nb.n("ShaderNodeTexCoord")
    geo = nb.n("ShaderNodeNewGeometry")
    uv, obj = tc.outputs["UV"], tc.outputs["Object"]
    k = config.EARTH_RADIUS / radius

    day_img = utils.load_image(tex.get("day"), "sRGB")
    spec_img = utils.load_image(tex.get("spec"), "Non-Color")
    nrm_img = utils.load_image(tex.get("normal"), "Non-Color")
    night_img = utils.load_image(tex.get("night"), "sRGB")

    if day_img:
        color = nb.image(day_img, uv).outputs["Color"]
        ocean = nb.image(spec_img, uv).outputs["Color"] if spec_img else 0.35
    else:
        utils.warn(f"{name}: day map missing - procedural continents in use (NOT photoreal)")
        color, ocean = _procedural_earth(nb, obj, radius)

    hsv = nb.n("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.94
    nb.link(color, hsv.inputs["Color"])
    nb.link(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    # oceans glossy with fine wind-wave breakup, land rough
    wave = nb.noise(obj, 160.0 * k, detail=4.0).outputs[0]
    ocean_rough = nb.map_range(wave, 0.3, 0.7, 0.14, 0.26, smooth=False)
    if isinstance(ocean, float):
        bsdf.inputs["Roughness"].default_value = 0.55
    else:
        rough = nb.n("ShaderNodeMapRange")
        nb.link(ocean, rough.inputs["Value"])
        rough.inputs["To Min"].default_value = 0.86
        nb.link(ocean_rough, rough.inputs["To Max"])
        nb.link(rough.outputs[0], bsdf.inputs["Roughness"])

    # relief: normal map + procedural micro detail
    bump = nb.n("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    bump.inputs["Distance"].default_value = radius * 0.002
    detail = nb.noise(obj, 60.0 * k, detail=10.0, rough=0.65).outputs[0]
    nb.link(detail, bump.inputs["Height"])
    if nrm_img:
        nm = nb.n("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.8
        nb.link(nb.image(nrm_img, uv).outputs["Color"], nm.inputs["Color"])
        nb.link(nm.outputs["Normal"], bump.inputs["Normal"])
    nb.link(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # city lights only on the night side
    if night_img and night > 0.0:
        sun = nb.n("ShaderNodeCombineXYZ")
        for i, c in enumerate(config.unit(config.SUN_TO)):
            sun.inputs[i].default_value = c
        ndl = nb.vmath("DOT_PRODUCT", geo.outputs["Normal"], sun.outputs[0]).outputs["Value"]
        dark = nb.map_range(ndl, -0.15, 0.10, 1.0, 0.0)
        nb.link(nb.image(night_img, uv).outputs["Color"], bsdf.inputs["Emission Color"])
        nb.link(nb.math("MULTIPLY", dark, night), bsdf.inputs["Emission Strength"])

    shader = bsdf.outputs[0]
    if impact_sign:
        cosang = _impact_cos(nb, geo, impact_sign)
        molten = _heat_mask(nb, cosang, obj, radius)
        temp = nb.map_range(molten, 0.0, 1.0, 1300.0, 5400.0, smooth=False)
        crust = nb.noise(obj, 4.5 * k, detail=9.0, rough=0.7).outputs[0]
        variation = nb.map_range(crust, 0.35, 0.72, 0.12, 1.0)
        strength = nb.math("MULTIPLY", nb.math("MULTIPLY", molten, variation), 55.0)
        shader = nb.mix_shader(molten, shader, nb.emission(nb.blackbody(temp), strength))
    if clip_sign:
        shader = nb.mix_shader(_clip_mask(nb, geo, clip_sign), shader, nb.n("ShaderNodeBsdfTransparent").outputs[0])
    nb.link(shader, out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------------- clouds
def build_clouds(name, tex, radius, clip_sign=0, impact_sign=0):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    tc = nb.n("ShaderNodeTexCoord")
    geo = nb.n("ShaderNodeNewGeometry")
    uv, obj = tc.outputs["UV"], tc.outputs["Object"]
    k = config.EARTH_RADIUS / radius

    # slow evolving warp so cloud edges change over time (keyed: FX_cloud_time)
    t = nb.value("FX_cloud_time", 0.0)
    warp = nb.noise(obj, 0.8 * k, detail=3.0, w=t).outputs[1]
    centred = nb.vmath("SUBTRACT", warp, (0.5, 0.5, 0.5)).outputs[0]
    offset = nb.vmath("SCALE", centred, scale=0.006).outputs[0]
    warped_uv = nb.vmath("ADD", uv, offset).outputs[0]

    cloud_img = utils.load_image(tex.get("clouds"), "Non-Color")
    if cloud_img:
        dens = nb.image(cloud_img, warped_uv).outputs["Color"]
        alpha = nb.map_range(dens, 0.06, 0.78)
    else:
        dens = nb.noise(obj, 0.75 * k, detail=11.0, rough=0.62, distortion=0.5, w=t).outputs[0]
        alpha = nb.map_range(dens, 0.50, 0.72)

    if impact_sign:      # clouds are blown off ahead of the melt front
        vapor = _heat_mask(nb, _impact_cos(nb, geo, impact_sign), obj, radius, offset=0.30, width=0.22)
        alpha = nb.math("MULTIPLY", alpha, nb.math("SUBTRACT", 1.0, vapor))
    if clip_sign:
        alpha = nb.math("MULTIPLY", alpha, nb.math("SUBTRACT", 1.0, _clip_mask(nb, geo, clip_sign)))

    bsdf.inputs["Base Color"].default_value = (0.93, 0.94, 0.95, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    nb.link(alpha, bsdf.inputs["Alpha"])
    bump = nb.n("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.3
    bump.inputs["Distance"].default_value = radius * 0.004
    nb.link(dens, bump.inputs["Height"])
    nb.link(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nb.link(bsdf.outputs[0], out.inputs["Surface"])
    return mat


# --------------------------------------------------------------------- atmosphere
def atmosphere_top(radius):
    unit_km = 6371.0 / radius
    return radius + 7.0 * config.RAYLEIGH_SCALE_HEIGHT_KM * config.ATMO_EXAGGERATION / unit_km


def build_atmosphere_volume(name, radius, clip_sign=0, impact_sign=0):
    """Rayleigh + Mie single/multiple scattering volume with exponential density falloff."""
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    tc = nb.n("ShaderNodeTexCoord")
    geo = nb.n("ShaderNodeNewGeometry")
    obj = tc.outputs["Object"]
    unit_km = 6371.0 / radius                       # km represented by one Blender unit
    ex = config.ATMO_EXAGGERATION
    h_r = config.RAYLEIGH_SCALE_HEIGHT_KM * ex / unit_km
    h_m = config.MIE_SCALE_HEIGHT_KM * ex / unit_km
    beta_r = [c * unit_km / ex for c in config.RAYLEIGH_PER_KM]
    beta_m = config.MIE_PER_KM * unit_km / ex

    r = nb.vmath("LENGTH", obj).outputs["Value"]
    alt = nb.math("MAXIMUM", nb.math("SUBTRACT", r, radius), 0.0)
    d_r = nb.math("EXPONENT", nb.math("MULTIPLY", alt, -1.0 / h_r))
    d_m = nb.math("EXPONENT", nb.math("MULTIPLY", alt, -1.0 / h_m))
    gate = 1.0
    if clip_sign:
        gate = nb.math("SUBTRACT", 1.0, _clip_mask(nb, geo, clip_sign))

    ray = nb.n("ShaderNodeVolumeScatter")
    peak = max(beta_r)
    ray.inputs["Color"].default_value = (beta_r[0] / peak, beta_r[1] / peak, beta_r[2] / peak, 1.0)
    nb.link(nb.math("MULTIPLY", nb.math("MULTIPLY", d_r, peak), gate), ray.inputs["Density"])
    mie = nb.n("ShaderNodeVolumeScatter")
    mie.inputs["Color"].default_value = (0.96, 0.96, 0.96, 1.0)
    mie.inputs["Anisotropy"].default_value = config.MIE_ANISOTROPY
    nb.link(nb.math("MULTIPLY", nb.math("MULTIPLY", d_m, beta_m), gate), mie.inputs["Density"])
    shader = nb.add_shader(ray.outputs[0], mie.outputs[0])

    if impact_sign:      # incandescent shock ring racing through the air ahead of the melt front
        cosang = _impact_cos(nb, geo, impact_sign)
        ahead = _heat_mask(nb, cosang, obj, radius, offset=0.24, width=0.12)
        behind = _heat_mask(nb, cosang, obj, radius, offset=0.02, width=0.10)
        ring = nb.math("MULTIPLY", ahead, nb.math("SUBTRACT", 1.0, behind))
        glow = nb.math("MULTIPLY", nb.math("MULTIPLY", ring, d_r), nb.math("MULTIPLY", gate, 30.0 * peak / 33.0))
        shader = nb.add_shader(shader, nb.emission(nb.blackbody(4300.0), glow))
    nb.link(shader, out.inputs["Volume"])
    return mat


def build_atmosphere_shell(name, clip_sign=0):
    """Fast fallback (config.ATMO_MODE = 'SHELL'): additive fresnel rim, sun-masked."""
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    geo = nb.n("ShaderNodeNewGeometry")
    lw = nb.n("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    rim = nb.math("POWER", lw.outputs["Facing"], 2.2)
    sun = nb.n("ShaderNodeCombineXYZ")
    for i, c in enumerate(config.unit(config.SUN_TO)):
        sun.inputs[i].default_value = c
    ndl = nb.vmath("DOT_PRODUCT", geo.outputs["Normal"], sun.outputs[0]).outputs["Value"]
    lit = nb.map_range(ndl, -0.25, 0.35)
    strength = nb.math("MULTIPLY", nb.math("MULTIPLY", rim, lit), 1.4)
    if clip_sign:
        strength = nb.math("MULTIPLY", strength, nb.math("SUBTRACT", 1.0, _clip_mask(nb, geo, clip_sign)))
    glow = nb.emission((0.22, 0.48, 1.0, 1.0), strength)
    nb.link(nb.add_shader(nb.n("ShaderNodeBsdfTransparent").outputs[0], glow), out.inputs["Surface"])
    return mat


# -------------------------------------------------------------------------- stars
def build_star_dome(name, tex):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    tc = nb.n("ShaderNodeTexCoord")
    img = utils.load_image(tex.get("stars"), "sRGB")
    if img:
        col = nb.image(img, tc.outputs["UV"]).outputs["Color"]
        shader = nb.emission(col, 0.55)
    else:
        obj = tc.outputs["Object"]
        specks = nb.map_range(nb.noise(obj, 420.0, detail=2.0, rough=0.5).outputs[0], 0.745, 0.80)
        tint = nb.noise(obj, 60.0, detail=1.0).outputs[1]
        col = nb.mix_color(0.25, (1.0, 1.0, 1.0, 1.0), tint)
        shader = nb.emission(col, nb.math("MULTIPLY", nb.math("POWER", specks, 3.0), 5.0))
    nb.link(shader, out.inputs["Surface"])
    return mat


# ------------------------------------------------------------------ collision FX
def build_molten_interface(name="FX_MoltenInterface"):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    obj = nb.n("ShaderNodeTexCoord").outputs["Object"]
    n = nb.noise(obj, 3.0, detail=7.0, rough=0.65, w=nb.value("FX_time", 0.0)).outputs[0]
    temp = nb.map_range(n, 0.3, 0.7, 2600.0, 6400.0)
    amp = nb.map_range(n, 0.2, 0.8, 0.35, 1.0)
    strength = nb.math("MULTIPLY", amp, nb.value("FX_core", 0.0))
    nb.link(nb.emission(nb.blackbody(temp), strength), out.inputs["Surface"])
    return mat


def build_ejecta_volume(name="FX_Ejecta"):
    """Vaporised rock curtain: dense, self-luminous near the contact, cooling outward."""
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    obj = nb.n("ShaderNodeTexCoord").outputs["Object"]
    r = nb.vmath("LENGTH", obj).outputs["Value"]
    fall = nb.map_range(r, 0.55, 1.0, 1.0, 0.0)
    n = nb.noise(obj, 3.5, detail=8.0, rough=0.62, distortion=0.4, w=nb.value("FX_time", 0.0)).outputs[0]
    dens = nb.math("MULTIPLY", nb.math("MULTIPLY", fall, nb.map_range(n, 0.42, 0.70)), nb.value("FX_ejecta", 0.0))
    sc = nb.n("ShaderNodeVolumeScatter")
    sc.inputs["Color"].default_value = (0.42, 0.34, 0.28, 1.0)
    sc.inputs["Anisotropy"].default_value = 0.3
    nb.link(dens, sc.inputs["Density"])
    ab = nb.n("ShaderNodeVolumeAbsorption")
    ab.inputs["Color"].default_value = (0.10, 0.08, 0.07, 1.0)
    nb.link(nb.math("MULTIPLY", dens, 0.6), ab.inputs["Density"])
    temp = nb.map_range(r, 0.0, 1.0, 5600.0, 1300.0, smooth=False)
    heat = nb.math("MULTIPLY", nb.math("MULTIPLY", dens, nb.math("POWER", fall, 2.0)), 6.0)
    shader = nb.add_shader(nb.add_shader(sc.outputs[0], ab.outputs[0]), nb.emission(nb.blackbody(temp), heat))
    nb.link(shader, out.inputs["Volume"])
    return mat


def build_dust_volume(name="FX_Dust"):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    obj = nb.n("ShaderNodeTexCoord").outputs["Object"]
    r = nb.vmath("LENGTH", obj).outputs["Value"]
    fall = nb.map_range(r, 0.2, 1.0, 1.0, 0.0)
    n = nb.noise(obj, 2.2, detail=6.0, rough=0.6, w=nb.value("FX_time", 0.0)).outputs[0]
    dens = nb.math("MULTIPLY", nb.math("MULTIPLY", fall, nb.map_range(n, 0.35, 0.75)), nb.value("FX_dust", 0.0))
    sc = nb.n("ShaderNodeVolumeScatter")
    sc.inputs["Color"].default_value = (0.62, 0.52, 0.44, 1.0)
    sc.inputs["Anisotropy"].default_value = 0.5
    nb.link(dens, sc.inputs["Density"])
    nb.link(sc.outputs[0], out.inputs["Volume"])
    return mat


def build_shock_shell(name="FX_Shock"):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    lw = nb.n("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.12
    rim = nb.math("POWER", lw.outputs["Facing"], 4.0)
    glow = nb.emission((1.0, 0.78, 0.55, 1.0), nb.math("MULTIPLY", rim, nb.value("FX_shock", 0.0)))
    nb.link(nb.add_shader(nb.n("ShaderNodeBsdfTransparent").outputs[0], glow), out.inputs["Surface"])
    return mat


def _particle_heat(nb, cool_rate):
    pi = nb.n("ShaderNodeParticleInfo")
    age = nb.math("DIVIDE", pi.outputs["Age"], pi.outputs["Lifetime"], clamp=True)
    remaining = nb.math("SUBTRACT", 1.0, nb.math("MULTIPLY", age, cool_rate), clamp=True)
    return nb.math("POWER", remaining, 2.0)


def build_debris_rock(name="FX_DebrisRock"):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    heat = _particle_heat(nb, 2.4)
    bsdf.inputs["Base Color"].default_value = (0.035, 0.03, 0.028, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
    nb.link(nb.blackbody(nb.map_range(heat, 0.0, 1.0, 900.0, 3600.0, smooth=False)), bsdf.inputs["Emission Color"])
    nb.link(nb.math("MULTIPLY", heat, 25.0), bsdf.inputs["Emission Strength"])
    nb.link(bsdf.outputs[0], out.inputs["Surface"])
    return mat


def build_ember(name="FX_Ember"):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    heat = _particle_heat(nb, 1.3)
    col = nb.blackbody(nb.map_range(heat, 0.0, 1.0, 1100.0, 4800.0, smooth=False))
    nb.link(nb.emission(col, nb.math("MULTIPLY", heat, 90.0)), out.inputs["Surface"])
    return mat


# ----------------------------------------------------------------- live-action set
def build_shadow_catcher(name="LIVE_ShadowCatcher"):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.5, 0.42, 0.38, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.8
    nb.link(bsdf.outputs[0], out.inputs["Surface"])
    return mat


def build_env_dome(name, env_path, strength, fallback_rgb):
    """Blurred plate frame as surrounding light: colour-matched fill and reflections."""
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    img = utils.load_image(env_path, "sRGB")
    if img:
        col = nb.image(img, nb.n("ShaderNodeTexCoord").outputs["UV"], "Linear").outputs["Color"]
    else:
        col = (fallback_rgb[0], fallback_rgb[1], fallback_rgb[2], 1.0)
    nb.link(nb.emission(col, strength), out.inputs["Surface"])
    return mat


def build_dust_mote(name="LIVE_DustMote"):
    mat, nb = new_material(name)
    out = nb.n("ShaderNodeOutputMaterial")
    bsdf = nb.n("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.85, 0.82, 0.78, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.6
    nb.link(bsdf.outputs[0], out.inputs["Surface"])
    return mat
