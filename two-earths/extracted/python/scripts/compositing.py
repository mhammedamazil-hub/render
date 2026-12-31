"""Compositor graph (Blender 5.x node-group compositor, with 4.x fallbacks).

  VL_Space render -> bloom -> grain ------------------------------.
  PLATE clip -> fit ----------.                                   |
  VL_Live render (miniatures  |                                   |
   + shadow catchers) ->      |-> Alpha Over (factor = holdout)   |
   soften -> grain -----------'    -> push/zoom transform         |
  auto matte (+ manual roto mask) -> invert = holdout             |
                                   -> transition defocus ---------+-> SWITCH (hard cut)
                                                                       -> cloud VEIL (keyed)
                                                                       -> lens dispersion -> OUTPUT

The cut between space and plate is hidden in a cloud-coloured veil: the 3D
camera ends its dive inside Earth A's atmosphere volume, 60 km up and just
above the cloud shell, the veil peaks for two frames, and the plate arrives
already moving (push-in) and out of focus. The veil itself is a 2D element;
if it reads as a fade on your QC frame 4, shorten it or lower DIVE_END_ALT.
"""
from __future__ import annotations

import bpy

from . import config, rotoscoping, utils
from .utils import lk, new_node, set_in, set_opt, sock


def _tree(scene):
    scene.render.use_compositing = True
    if hasattr(scene, "compositing_node_group"):            # Blender 5.0+
        tree = bpy.data.node_groups.new("TwoEarths_Comp", "CompositorNodeTree")
        scene.compositing_node_group = tree
        tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        out = tree.nodes.new("NodeGroupOutput")
        out.location = (1900, 0)
        return tree, out.inputs[0]
    scene.use_nodes = True                                   # Blender 4.x
    tree = scene.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("CompositorNodeComposite")
    out.location = (1900, 0)
    return tree, out.inputs[0]


class _Mix:
    """Colour mix node that exists as ShaderNodeMix (5.x) or CompositorNodeMixRGB (4.x)."""

    def __init__(self, tree, blend="MIX", loc=None, name=None):
        self.node = new_node(tree, "ShaderNodeMix", "CompositorNodeMixRGB", loc=loc, name=name)
        n = self.node
        self.ok = n is not None
        if not self.ok:
            return
        if n.bl_idname == "ShaderNodeMix":
            n.data_type = "RGBA"
            n.blend_type = blend
            self.fac = sock(n.inputs, "Factor_Float", index=0)
            self.a = sock(n.inputs, "A_Color", index=6)
            self.b = sock(n.inputs, "B_Color", index=7)
            self.out = sock(n.outputs, "Result_Color", index=2)
        else:
            n.blend_type = blend
            self.fac, self.a, self.b, self.out = n.inputs[0], n.inputs[1], n.inputs[2], n.outputs[0]


def _math(tree, op, a=None, b=None, loc=None):
    n = new_node(tree, "ShaderNodeMath", "CompositorNodeMath", loc=loc)
    if n is None:
        return None
    n.operation = op
    n.use_clamp = True
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, bpy.types.NodeSocket):
            lk(tree, v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    return n.outputs[0]


def _set_blur(node, px, frame=None):
    size = sock(node.inputs, "Size")
    if hasattr(node, "size_x"):                              # 4.x: pixel size lives in properties
        node.size_x = node.size_y = int(round(px))
        if frame is not None:
            node.keyframe_insert("size_x", frame=frame)
            node.keyframe_insert("size_y", frame=frame)
    elif size is not None:                                   # 5.x: vector input in pixels
        try:
            size.default_value = (px, px)
        except Exception:  # noqa: BLE001
            size.default_value = px
        if frame is not None:
            size.keyframe_insert("default_value", frame=frame)


def _blur(tree, src, px, loc=None, name=None):
    node = new_node(tree, "CompositorNodeBlur", loc=loc, name=name)
    if node is None or src is None:
        return src, None
    set_opt(node, "filter_type", "GAUSS", ("Type",), "Gaussian")
    _set_blur(node, px)
    lk(tree, src, sock(node.inputs, "Image", index=0))
    return node.outputs[0], node


def _image_seq(tree, img, count, start, cyclic, loc, name):
    node = new_node(tree, "CompositorNodeImage", loc=loc, name=name)
    if node is None:
        return None
    node.image = img
    for attr, val in (("frame_duration", max(count, 1)), ("frame_start", start), ("frame_offset", 0),
                      ("use_cyclic", cyclic), ("use_auto_refresh", True)):
        try:
            setattr(node, attr, val)
        except Exception:  # noqa: BLE001
            utils.warn(f"image node: could not set {attr}")
    return node.outputs[0]


def _grain(tree, src, grain, factor, loc):
    if grain is None or src is None:
        return src
    mix = _Mix(tree, "OVERLAY", loc=loc)
    if not mix.ok:
        return src
    mix.fac.default_value = factor
    lk(tree, src, mix.a)
    lk(tree, grain, mix.b)
    return mix.out


def _key(socket, pairs):
    for frame, value in pairs:
        socket.default_value = value
        socket.keyframe_insert("default_value", frame=frame)


def build(scene, tl, meta, clip, mask=None):
    meta = meta or {}
    tree, out_socket = _tree(scene)
    fr = lambda n: max(1, int(round(n * tl.k)))            # noqa: E731 - frame counts authored at 24 fps
    veil_in, veil_out, push = fr(config.VEIL_IN_FRAMES), fr(config.VEIL_OUT_FRAMES), fr(config.PLATE_PUSH_FRAMES)

    rl_space = new_node(tree, "CompositorNodeRLayers", loc=(-1500, 520), name="RL_Space")
    rl_space.scene = scene
    rl_space.layer = "VL_Space"
    rl_live = new_node(tree, "CompositorNodeRLayers", loc=(-1500, -420), name="RL_Live")
    rl_live.scene = scene
    rl_live.layer = "VL_Live"

    grain_img, grain_count = rotoscoping.load_grain()
    grain = _image_seq(tree, grain_img, grain_count, 1, True, (-1500, 60), "GRAIN") if grain_img else None
    if grain is None:
        utils.warn("no grain plates - CG will be cleaner than the plate (run footage_analysis.py)")

    # ---- space branch: bloom on HDR highlights, then grain
    space = rl_space.outputs["Image"]
    glare = new_node(tree, "CompositorNodeGlare", loc=(-1150, 520), name="BLOOM")
    if glare is not None:
        set_opt(glare, "glare_type", "BLOOM", ("Type",), "Bloom")
        set_opt(glare, "quality", "HIGH", ("Quality",), "High")
        set_opt(glare, "threshold", 1.2, ("Threshold",), 1.2)
        set_in(glare, ("Strength",), 0.55)
        set_in(glare, ("Size",), 0.55)
        lk(tree, space, sock(glare.inputs, "Image", index=0))
        space = glare.outputs[0]
    space = _grain(tree, space, grain, 0.35, (-850, 520))

    # ---- live branch: CG softened to plate sharpness, plate-matched grain
    cg = rl_live.outputs["Image"]
    cg, _ = _blur(tree, cg, float(meta.get("cg_soften_px", 0.6)), (-1150, -420), "CG_SOFTEN")
    cg = _grain(tree, cg, grain, 0.5, (-850, -420))

    plate = None
    if clip is not None:
        mc = new_node(tree, "CompositorNodeMovieClip", loc=(-1500, -80), name="PLATE")
        mc.clip = clip
        fit = new_node(tree, "CompositorNodeScale", loc=(-1150, -80), name="PLATE_FIT")
        if fit is not None:
            set_opt(fit, "space", "RENDER_SIZE", ("Type",), "Render Size")
            set_opt(fit, "frame_method", "CROP", ("Frame Type",), "Crop")
            lk(tree, mc.outputs[0], sock(fit.inputs, "Image", index=0))
            plate = fit.outputs[0]
        else:
            plate = mc.outputs[0]

    # ---- holdout: auto matte (fingers in front) + manual roto fix-ups, inverted
    holdout = None
    matte_img, matte_count = rotoscoping.load_matte()
    matte = _image_seq(tree, matte_img, matte_count, tl.sc3_start, False, (-1500, -820), "MATTE") if matte_img else None
    if matte is not None:
        matte, _ = _blur(tree, matte, 1.3, (-1250, -820), "MATTE_EDGE")
    if mask is not None:
        mk = new_node(tree, "CompositorNodeMask", loc=(-1500, -1020), name="ROTO_MANUAL")
        if mk is not None:
            mk.mask = mask
            matte = _math(tree, "MAXIMUM", matte, mk.outputs[0], (-1000, -900)) if matte is not None else mk.outputs[0]
    if matte is not None:
        holdout = _math(tree, "SUBTRACT", 1.0, matte, (-800, -820))

    over = new_node(tree, "CompositorNodeAlphaOver", loc=(-500, -200), name="CG_OVER_PLATE")
    live = cg
    if over is not None:
        bg = sock(over.inputs, "Background", index=1)
        fg = sock(over.inputs, "Foreground", index=2)
        fac = sock(over.inputs, "Factor", "Fac", index=0)
        if plate is not None:
            lk(tree, plate, bg)
        else:
            bg.default_value = (0.0, 0.0, 0.0, 1.0)
        lk(tree, cg, fg)
        if holdout is not None:
            lk(tree, holdout, fac)
        live = over.outputs[0]

    # ---- plate move: arrives pushed-in, settles, then a gradual zoom-out for the whole shot
    xf = new_node(tree, "CompositorNodeTransform", loc=(-200, -200), name="PLATE_MOVE")
    if xf is not None:
        set_opt(xf, "filter_type", "BICUBIC", ("Interpolation",), "Bicubic")
        lk(tree, live, sock(xf.inputs, "Image", index=0))
        _key(sock(xf.inputs, "Scale", index=4), [
            (tl.sc3_start, config.PLATE_PUSH_SCALE),
            (tl.sc3_start + push, config.PLATE_HOLD_SCALE),
            (tl.sc3_end, 1.0)])
        live = xf.outputs[0]
    live, defocus = _blur(tree, live, 0.0, (60, -200), "TRANSITION_DEFOCUS")
    if defocus is not None:
        for frame, px in ((tl.sc3_start, 34.0), (tl.sc3_start + veil_out, 0.0),
                          (tl.sc3_end - veil_in, 0.0), (tl.sc3_end, 26.0)):
            _set_blur(defocus, px, frame)

    # ---- hard switch between the two worlds (keys on adjacent frames = no blend)
    result = space
    switch = _Mix(tree, "MIX", loc=(400, 100), name="SWITCH_space_live")
    if switch.ok:
        lk(tree, space, switch.a)
        lk(tree, live, switch.b)
        _key(switch.fac, [(1, 0.0), (tl.sc2_end, 0.0), (tl.sc3_start, 1.0), (tl.sc3_end, 1.0),
                          (tl.sc4_start, 0.0), (tl.end, 0.0)])
        result = switch.out

    # ---- cloud veil bridging both cuts
    veil = _Mix(tree, "MIX", loc=(700, 100), name="VEIL_cloud")
    if veil.ok:
        lk(tree, result, veil.a)
        veil.b.default_value = (*config.VEIL_COLOR, 1.0)
        _key(veil.fac, [(1, 0.0), (tl.sc2_end - veil_in, 0.0), (tl.sc2_end, 1.0), (tl.sc3_start, 1.0),
                        (tl.sc3_start + veil_out, 0.0), (tl.sc3_end - veil_in, 0.0), (tl.sc3_end, 1.0),
                        (tl.sc4_start, 1.0), (tl.sc4_start + veil_out, 0.0), (tl.end, 0.0)])
        result = veil.out

    lens = new_node(tree, "CompositorNodeLensdist", loc=(1000, 100), name="LENS")
    if lens is not None:
        set_in(lens, ("Dispersion",), 0.006)
        set_in(lens, ("Distortion", "Distort"), 0.0)
        set_opt(lens, "use_fit", True, ("Fit",), True)
        lk(tree, result, sock(lens.inputs, "Image", index=0))
        result = lens.outputs[0]

    lk(tree, result, out_socket)
    viewer = new_node(tree, "CompositorNodeViewer", loc=(1900, -200))
    if viewer is not None:
        lk(tree, result, viewer.inputs[0])

    utils.set_interpolation(tree, "LINEAR")
    utils.set_interpolation(tree, "CONSTANT", "SWITCH_space_live")
    utils.set_interpolation(tree, "BEZIER", "PLATE_MOVE")
    return tree
