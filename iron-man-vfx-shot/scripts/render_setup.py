"""Lighting (environment reconstructed from the footage + soft overcast key), shadow
catcher and Cycles settings.

    blender -b ../iron_man_vfx.blend --python render_setup.py -- --test 30
renders the single QA frame.  Full animation:  blender -b ../iron_man_vfx.blend -a
"""
import math
import os
import sys
import numpy as np
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EW, EH = 1024, 512


def footage_environment():
    """Stitch an equirectangular environment from the video using the solved rotations,
    so the armor reflects the actual walls, gate, trees and paving."""
    import cv2
    D = np.load(os.path.join(ROOT, "assets", "tracking_data.npz"))
    f = float(D["f"])
    u, v = (np.arange(EW) + 0.5) / EW, (np.arange(EH) + 0.5) / EH
    phi, el = np.meshgrid((0.5 - u) * 2 * np.pi, (0.5 - v) * np.pi)
    d = np.stack([np.cos(el) * np.cos(phi), np.cos(el) * np.sin(phi), np.sin(el)], -1).reshape(-1, 3)
    acc = np.zeros((EW * EH, 3))
    wsum = np.zeros(EW * EH)
    cap = cv2.VideoCapture(os.path.join(ROOT, "assets", "footage.mp4"))
    i = 0
    while True:
        ok, im = cap.read()
        if not ok:
            break
        if i in (4, 20, 40, 56, 66, 76, 90, 105, 130, 138, 145, 151):
            c = d @ D["R"][i].T
            z = np.where(c[:, 2] > 0.2, c[:, 2], 1)
            x, y = f * c[:, 0] / z + 540, f * c[:, 1] / z + 960
            m = (c[:, 2] > 0.2) & (x > 1) & (x < 1078) & (y > 1) & (y < 1918)
            w = np.minimum.reduce([x[m] / 540, (1080 - x[m]) / 540, y[m] / 960, (1920 - y[m]) / 960]) + 0.02
            acc[m] += im[y[m].astype(int), x[m].astype(int), ::-1] / 255.0 * w[:, None]
            wsum[m] += w
        i += 1
    el_f, phi_f = el.ravel(), phi.ravel()
    srgb = acc / np.maximum(wsum, 1e-9)[:, None]
    lin = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    # unseen directions: overcast sky above, paving below, soft tree / wall band at horizon
    fill = np.zeros_like(lin)
    t = np.clip(el_f / (np.pi / 2), 0, 1)[:, None]
    fill[:] = np.array([0.95, 1.0, 1.08]) * (0.85 + 0.75 * t)
    band = 0.5 + 0.5 * np.sin(phi_f * 9) * np.sin(phi_f * 23 + 1.3)
    hz = (el_f > -0.02) & (el_f < 0.30)
    fill[hz] = np.array([0.08, 0.12, 0.06]) + band[hz, None] * 0.12
    wall = (el_f > -0.14) & (el_f <= 0.04)
    fill[wall] = [0.55, 0.57, 0.60]
    fill[el_f <= -0.14] = [0.24, 0.19, 0.16]
    a = cv2.GaussianBlur((np.clip(wsum / 0.25, 0, 1)).reshape(EH, EW).astype(np.float32), (0, 0), 8).reshape(-1, 1)
    a = a * (wsum > 0)[:, None]
    out = (lin * a + fill * (1 - a)).reshape(EH, EW, 3)
    out[:EH // 3] *= 1.35                           # LDR footage clips the sky; restore its energy
    img = bpy.data.images.new("Environment_from_footage", EW, EH, float_buffer=True)
    rgba = np.ones((EH, EW, 4), np.float32)
    rgba[..., :3] = out[::-1]
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = os.path.join(ROOT, "assets", "environment_from_footage.hdr")
    img.file_format = "HDR"
    img.save()
    img.source = "FILE"
    img.pack()
    return img


def lighting(col):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("OvercastCourtyard")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = footage_environment()
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = 0.88
    nt.links.new(env.outputs[0], bg.inputs["Color"])
    sun = bpy.data.lights.new("SoftSkyKey", "SUN")
    sun.energy = 2.3
    sun.angle = math.radians(24)          # overcast: broad, soft shadow
    sun.color = (1.0, 0.97, 0.93)
    s = bpy.data.objects.new("SoftSkyKey", sun)
    s.rotation_euler = (math.radians(38), math.radians(-22), 0)    # high, behind-left of camera
    col.objects.link(s)

    me = bpy.data.meshes.new("Ground_ShadowCatcher")
    me.from_pydata([(-14, -3, 0), (14, -3, 0), (14, 14, 0), (-14, 14, 0)], [], [(0, 1, 2, 3)])
    mat = bpy.data.materials.new("Paving_Bounce")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.27, 0.215, 0.18, 1)
    b.inputs["Roughness"].default_value = 0.8
    me.materials.append(mat)
    g = bpy.data.objects.new("Ground_ShadowCatcher", me)
    col.objects.link(g)
    g.is_shadow_catcher = True


def settings():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.device = "CPU"                      # switch to GPU in Preferences for speed
    c.samples = 96
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.015
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.transparent_max_bounces = 96
    c.max_bounces = 6
    sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
    sc.render.resolution_percentage = 100
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 1, 152
    sc.render.film_transparent = True
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.45
    sc.view_settings.view_transform = "Standard"     # keeps the plate pixel-identical
    sc.view_settings.look = "None"


def output_settings():
    """H.264 MP4 for the final animation."""
    r = bpy.context.scene.render
    r.image_settings.media_type = "VIDEO"
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format = "MPEG4"
    r.ffmpeg.codec = "H264"
    r.ffmpeg.constant_rate_factor = "HIGH"
    r.ffmpeg.audio_codec = "AAC"
    r.filepath = "//render/iron_man_vfx_"


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--test" in args:
        frame = int(args[args.index("--test") + 1])
        sc = bpy.context.scene
        if "--samples" in args:
            sc.cycles.samples = int(args[args.index("--samples") + 1])
        sc.frame_set(frame)
        r = sc.render
        if "--lowmem" in args:            # for machines with ~2 GB free RAM
            sc.cycles.use_auto_tile = True
            sc.cycles.tile_size = 256
            r.use_simplify = True
            sc.cycles.texture_limit_render = "1024"
            r.use_persistent_data = False
            r.use_sequencer = False
        r.image_settings.media_type = "IMAGE"
        r.image_settings.file_format = "PNG"
        r.filepath = os.path.join(ROOT, "test", "test_frame.png")
        bpy.ops.render.render(write_still=True)
