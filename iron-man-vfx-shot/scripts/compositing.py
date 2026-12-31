"""Compositor: original footage + CG (armor, shadows, FX) with softness matching,
a small bloom on the repulsors (the plate is part of the render).  Audio goes to the sequencer."""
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

    # The plate is now a scene background (plate_planes.py), so the render already holds
    # the full frame. The compositor only adds the repulsor bloom.
    rl = N.new("CompositorNodeRLayers")
    rl.location = (-400, 0)
    glare = N.new("CompositorNodeGlare")
    glare.location = (0, 0)
    glare.inputs["Type"].default_value = "Bloom"
    glare.inputs["Threshold"].default_value = 1.25
    glare.inputs["Strength"].default_value = 0.35
    glare.inputs["Size"].default_value = 0.45
    L.new(rl.outputs["Image"], glare.inputs["Image"])
    out = N.new("NodeGroupOutput")
    out.location = (400, 0)
    L.new(glare.outputs["Image"], out.inputs[0])

    # original audio on the sequencer (muxed into the final MP4)
    sed = sc.sequence_editor_create()
    try:
        snd = sed.strips.new_sound("Original_audio", os.path.join(ROOT, "assets", "footage_audio.wav"), 1, 1)
        snd.sound.pack()
    except Exception as ex:
        print("audio strip skipped:", ex)
    sc.render.use_sequencer = False
