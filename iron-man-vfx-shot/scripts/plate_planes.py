"""Puts the original footage INSIDE the .blend as the scene background.

Blender cannot pack movies or image sequences, so the workflow extracts the footage to
assets/plate/frame_NNNN.jpg. Each frame becomes its own packed image on an emission
plane parented to the solved camera, far behind the scene. Only the plane for the
current frame is visible (hide_render is keyed per frame). Cycles then renders the
suit, shadows and FX over the plate, with no external file references.
"""
import glob
import os
import bpy
from mathutils import Matrix

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLATE_DIR = os.path.join(ROOT, "assets", "plate")
N_FRAMES = 152
DIST = 200.0          # metres in front of the camera (clip_end is 500)
OVERSCAN = 1.03       # slightly bigger than the frame so no edge shows


def build(cam, col):
    files = sorted(glob.glob(os.path.join(PLATE_DIR, "frame_*.jpg")))
    if len(files) != N_FRAMES:
        raise RuntimeError(f"plate has {len(files)} frames, expected {N_FRAMES}")
    sc = bpy.context.scene
    # Shadow catchers would otherwise output alpha; the plates are the background now.
    sc.render.film_transparent = False

    W, H = sc.render.resolution_x, sc.render.resolution_y
    cd = cam.data
    hh = DIST * (cd.sensor_height / 2.0) / cd.lens      # half height at DIST (VERTICAL fit)
    hw = hh * W / H
    packed_total = 0
    for i, path in enumerate(files, start=1):
        img = bpy.data.images.load(path, check_existing=False)
        img.name = f"Plate_{i:04d}"
        img.pack()
        packed_total += 1 if img.packed_file else 0

        me = bpy.data.meshes.new(f"PlateQuad_{i:04d}")
        me.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new(name="UVMap")
        for loop, (u, v) in zip(uv.data, [(0, 0), (1, 0), (1, 1), (0, 1)]):
            loop.uv = (u, v)

        o = bpy.data.objects.new(f"Plate_{i:04d}", me)
        col.objects.link(o)
        o.parent = cam
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.location = (0.0, 0.0, -DIST)
        o.scale = (hw * OVERSCAN, hh * OVERSCAN, 1.0)
        o.visible_shadow = False

        mat = bpy.data.materials.new(f"PlateMat_{i:04d}")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = 1.0
        outn = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(tex.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], outn.inputs["Surface"])
        me.materials.append(mat)

        # visible only on its own frame: hidden before, shown on i, hidden after
        if i > 1:
            o.hide_render = True
            o.keyframe_insert("hide_render", frame=i - 1)
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=i)
        if i < N_FRAMES:
            o.hide_render = True
            o.keyframe_insert("hide_render", frame=i + 1)

    print(f"PLATES: {N_FRAMES} planes, {packed_total} packed images, half-size {hw:.2f}x{hh:.2f} m at {DIST} m")
    if packed_total != N_FRAMES:
        raise RuntimeError(f"only {packed_total} of {N_FRAMES} plate images were packed")
