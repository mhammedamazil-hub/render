"""Finishing: bloom around energy, filmic grade, lens falloff."""
import bpy


def build():
    scene = bpy.context.scene
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    new = nt.nodes.new
    rl = new("CompositorNodeRLayers")

    bloom = new("CompositorNodeGlare")
    bloom.glare_type = "FOG_GLOW"
    bloom.quality = "HIGH"
    bloom.threshold = 1.3
    bloom.size = 8
    bloom.mix = -0.45

    streak = new("CompositorNodeGlare")
    streak.glare_type = "STREAKS"
    streak.streaks = 2
    streak.angle_offset = 0.0
    streak.threshold = 6.0
    streak.fade = 0.88
    streak.mix = -0.9

    lens = new("CompositorNodeLensdist")
    lens.inputs["Dispersion"].default_value = 0.008
    lens.use_fit = True

    grade = new("CompositorNodeColorBalance")
    grade.correction_method = "LIFT_GAMMA_GAIN"
    grade.lift = (0.975, 1.0, 1.02)
    grade.gamma = (1.0, 1.0, 1.0)
    grade.gain = (1.06, 1.02, 1.0)

    # vignette from a blurred ellipse (resolution independent)
    mask = new("CompositorNodeEllipseMask")
    mask.width = 0.92
    mask.height = 0.80
    blur = new("CompositorNodeBlur")
    blur.filter_type = "FAST_GAUSS"
    blur.use_relative = True
    blur.factor_x = 22
    blur.factor_y = 22
    amount = new("CompositorNodeMapRange")
    amount.inputs["To Min"].default_value = 0.55
    amount.inputs["To Max"].default_value = 1.0
    vig = new("CompositorNodeMixRGB")
    vig.blend_type = "MULTIPLY"
    out = new("CompositorNodeComposite")

    link = nt.links.new
    link(rl.outputs["Image"], bloom.inputs["Image"])
    link(bloom.outputs["Image"], streak.inputs["Image"])
    link(streak.outputs["Image"], lens.inputs["Image"])
    link(lens.outputs["Image"], grade.inputs["Image"])
    link(mask.outputs["Mask"], blur.inputs["Image"])
    link(blur.outputs["Image"], amount.inputs["Value"])
    link(grade.outputs["Image"], vig.inputs[1])
    link(amount.outputs["Value"], vig.inputs[2])
    link(vig.outputs["Image"], out.inputs["Image"])
