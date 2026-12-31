"""One camera per shot, bound with timeline markers, aimed through targets."""
import math
import random

import bpy
from mathutils import Vector

import config
import utils

# shot: (lens mm, f-stop or None, [(frame, camera position, look-at)])
T = config.THRONE_Y
CAMERAS = {
    "S1_establishing": (24, None, [
        (1, (-1.6, -8.6, 4.6), (0.0, T, 3.3)),
        (60, (-0.7, -3.6, 3.0), (0.0, T, 2.6)),
        (120, (0.0, 3.8, 1.95), (0.0, T, 2.05)),
    ]),
    "S2a_breach": (28, None, [
        (121, (3.1, 2.6, 1.35), (0.0, -10.0, 2.8)),
        (150, (3.0, 2.4, 1.35), (0.0, -10.0, 2.8)),
        (196, (3.3, 1.6, 1.5), (0.0, -2.6, 2.0)),
    ]),
    "S2b_landing": (40, 2.8, [
        (197, (-3.3, 3.4, 0.55), (0.0, 0.1, 1.45)),
        (206, (-3.2, 3.3, 0.55), (0.0, 0.1, 0.85)),
        (264, (-2.3, 3.6, 0.95), (0.0, 0.2, 1.35)),
    ]),
    "S3a_doom_looks": (70, 2.2, [
        (265, (1.65, T - 4.2, 1.95), (0.0, T - 0.25, 2.30)),
        (312, (1.05, T - 3.5, 2.05), (0.0, T - 0.25, 2.36)),
    ]),
    "S3b_two_shot": (21, None, [
        (313, (-1.6, -2.7, 2.35), (0.2, 4.6, 1.7)),
        (348, (-3.4, -1.3, 2.4), (0.0, 3.3, 1.7)),
        (384, (-5.4, 2.4, 2.2), (0.0, 3.5, 1.65)),
    ]),
    "S4_doom_magic": (38, 2.8, [
        (385, (-1.9, T - 6.0, 1.15), (0.0, T - 0.6, 2.05)),
        (430, (-1.4, T - 5.2, 1.20), (0.0, T - 1.1, 2.50)),
        (480, (0.55, T - 4.7, 1.30), (0.0, T - 1.15, 2.62)),
    ]),
    "S5_repulsors": (40, 2.8, [
        (481, (-3.5, 2.3, 1.25), (0.0, 0.35, 1.35)),
        (520, (-3.0, 1.8, 1.45), (0.0, 0.55, 1.45)),
        (552, (-2.6, 1.9, 1.55), (0.0, 0.65, 1.50)),
    ]),
    "S6a_beams": (20, None, [
        (553, (-5.3, 3.8, 2.0), (0.0, 3.8, 2.05)),
        (600, (-5.0, 3.6, 2.2), (0.0, 3.8, 2.05)),
        (648, (-4.6, 2.3, 2.5), (0.0, 4.0, 2.1)),
    ]),
    "S6b_finale": (19, None, [
        (649, (5.0, 2.0, 0.55), (0.0, 3.8, 2.15)),
        (690, (4.8, 3.4, 0.60), (0.0, 3.9, 2.20)),
        (720, (5.1, 4.5, 0.95), (0.0, 3.8, 2.30)),
    ]),
    "S7_aftermath": (24, None, [
        (721, (5.1, 4.5, 0.95), (0.0, 3.8, 2.30)),
        (900, (3.2, 2.2, 1.45), (0.0, 3.6, 1.95)),
        (1080, (0.0, -3.6, 4.1), (0.0, 3.0, 1.85)),
    ]),
}

# (frame, strength, decay frames) - camera shake
SHAKES = [(config.IMPACT, 0.16, 26), (config.TOUCHDOWN, 0.09, 16), (config.CLASH, 0.11, 30),
          (649, 0.035, 72)]


def _shake(frame, rng):
    amp = 0.0
    for f0, a, dur in SHAKES:
        if f0 <= frame < f0 + dur:
            amp = max(amp, a * (1.0 - (frame - f0) / dur) ** 1.5)
    return Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))) * amp


def _sample(keyframes, frame):
    """Catmull-Rom style easing through the shot's keys."""
    for (f0, p0, t0), (f1, p1, t1) in zip(keyframes, keyframes[1:]):
        if f0 <= frame <= f1:
            u = (frame - f0) / max(1, f1 - f0)
            u = u * 0.55 + utils.smooth01(u) * 0.45
            return Vector(p0).lerp(Vector(p1), u), Vector(t0).lerp(Vector(t1), u)
    last = keyframes[-1]
    return Vector(last[1]), Vector(last[2])


def build():
    scene = bpy.context.scene
    scene.timeline_markers.clear()
    cameras = []
    rng = random.Random(3)
    for name, start, end in config.SHOTS:
        lens, fstop, keyframes = CAMERAS[name]
        data = bpy.data.cameras.new(name)
        data.lens = lens
        data.sensor_width = 36
        cam = bpy.data.objects.new(f"CAM_{name}", data)
        target = utils.empty(f"TGT_{name}", "Cameras")
        utils.link(cam, "Cameras")
        con = cam.constraints.new("TRACK_TO")
        con.target = target
        con.track_axis = "TRACK_NEGATIVE_Z"
        con.up_axis = "UP_Y"
        for frame in range(start, end + 1):
            pos, look = _sample(keyframes, frame)
            jitter = _shake(frame, rng)
            cam.location = pos + jitter * 0.5
            target.location = look + jitter
            cam.keyframe_insert("location", frame=frame)
            target.keyframe_insert("location", frame=frame)
        if fstop:
            data.dof.use_dof = True
            data.dof.focus_object = target
            data.dof.aperture_fstop = fstop
        marker = scene.timeline_markers.new(name, frame=start)
        marker.camera = cam
        cameras.append(cam)
    scene.camera = cameras[0]
    return cameras


def camera_for_frame(frame):
    scene = bpy.context.scene
    markers = sorted(scene.timeline_markers, key=lambda m: m.frame)
    cam = markers[0].camera
    for m in markers:
        if m.frame <= frame:
            cam = m.camera
    return cam
