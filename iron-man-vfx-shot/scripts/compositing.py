"""Compositor: original footage + CG (armor, shadows, FX) with softness matching,
a gentle grade and a small bloom on the repulsors.  Audio goes to the sequencer."""
import os
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build():
    sc = bpy.context.scene
    nt = bpy.data.node_groups.new("VFX_Composite", "CompositorNodeTree")
    nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    sc.compositing_node_group = nt
    sc.render.use_compositing = True
    N = nt.nodes
    L = nt.links

    def node(t, x, y, label):
        n = N.new(t)
        n.location, n.label = (x, y), label
        return n

    plate = bpy.data.images.load(os.path.join(ROOT, "assets", "footage.mp4"))
    plate.name = "Plate_footage.mp4"
    plate.pack()
    src = node("CompositorNodeImage", -700, 250, "Original footage")
    src.image = plate
    src.frame_duration, src.frame_start, src.frame_offset = 152, 1, 0
    src.use_auto_refresh = True

    rl = node("CompositorNodeRLayers", -700, -200, "CG render (transparent film)")

    soft = node("CompositorNodeBlur", -450, -200, "Match lens softness")
    soft.inputs["Size"].default_value = (1.1, 1.1)
    L.new(rl.outputs["Image"], soft.inputs["Image"])

    # gain only: a lift/offset would also add light to the transparent (premultiplied) pixels
    # and brighten the whole plate
    grade = node("CompositorNodeColorBalance", -250, -200, "Match phone grade")
    gain = [s for s in grade.inputs if s.name == "Gain" and s.type == "RGBA"][0]
    gain.default_value = (0.99, 0.985, 0.985, 1)
    L.new(soft.outputs["Image"], grade.inputs["Image"])

    sat = node("CompositorNodeHueSat", -50, -200, "Overcast desaturation")
    sat.inputs["Saturation"].default_value = 0.93
    L.new(grade.outputs["Image"], sat.inputs["Image"])

    over = node("CompositorNodeAlphaOver", 200, 100, "CG over plate")
    L.new(src.outputs["Image"], over.inputs["Background"])
    L.new(sat.outputs["Image"], over.inputs["Foreground"])

    glare = node("CompositorNodeGlare", 450, 100, "Repulsor bloom")
    glare.inputs["Type"].default_value = "Bloom"
    glare.inputs["Threshold"].default_value = 1.25
    glare.inputs["Strength"].default_value = 0.35
    glare.inputs["Size"].default_value = 0.45
    L.new(over.outputs["Image"], glare.inputs["Image"])

    out = node("NodeGroupOutput", 700, 100, "Final")
    L.new(glare.outputs["Image"], out.inputs[0])

    # original audio on the sequencer (muxed into the final MP4)
    sed = sc.sequence_editor_create()
    try:
        snd = sed.strips.new_sound("Original_audio", os.path.join(ROOT, "assets", "footage_audio.wav"), 1, 1)
        snd.sound.pack()
    except Exception as ex:
        print("audio strip skipped:", ex)
    sc.render.use_sequencer = False
