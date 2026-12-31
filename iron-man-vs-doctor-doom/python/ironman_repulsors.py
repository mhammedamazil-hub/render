"""Palm repulsors. Deliberately unlike the sorcery: cold white-blue, straight,
tight and mechanical, with concentric charge rings and pressure pulses."""
import math

import bmesh
import bpy
from mathutils import Vector

import config
import effects
import materials
import utils
from doctor_doom_magic import _flicker_light, _orb

F = config.FIRE
END = config.FRAME_END
C = config.REPULSOR_CHARGE


def _torus(name, radius, thickness, mat):
    pts = [Vector((math.cos(a) * radius, math.sin(a) * radius, 0))
           for a in (i * math.tau / 48 for i in range(49))]
    return utils.curve_object(name, pts, thickness, mat, "VFX", resolution=2)


def _palm_hardware(anchor, normals, side, core_mat, ring_mat):
    """Flat emitter disc and counter-rotating rings lying in the palm plane."""
    holder = utils.empty(f"Repulsor_{side}", "VFX")
    holder.parent = anchor
    holder.rotation_mode = "QUATERNION"
    prev = None
    for frame in range(C - 20, END + 1):
        q = normals[frame].to_track_quat("Z", "Y")
        if prev:
            q.make_compatible(prev)
        prev = q
        holder.rotation_quaternion = q
        holder.keyframe_insert("rotation_quaternion", frame=frame)
    disc = utils.cylinder("PalmDisc", 0.052, 0.012, (0, 0, -0.035), core_mat, "VFX", 32)
    disc.parent = holder
    disc.visible_shadow = False
    utils.show_between(disc, C - 6, END)
    for k, (r, z) in enumerate(((0.065, -0.02), (0.095, 0.02), (0.125, 0.06))):
        ring = _torus(f"ChargeRing{k}", r, 0.0035, ring_mat)
        ring.parent = holder
        ring.visible_shadow = False
        utils.show_between(ring, C + k * 9, END)
        for frame in range(C + k * 9, END + 1, 2):
            grow = utils.ramp(frame, C + k * 9, C + k * 9 + 10)
            pulse = 1.0 + 0.10 * math.sin(frame * 0.9 - k * 2.0)
            ring.location = (0, 0, z)
            ring.scale = (grow * pulse,) * 3
            ring.keyframe_insert("scale", frame=frame)


def _pulses(name, src, dst, mat, count=5):
    """Pressure rings travelling down the beam."""
    for k in range(count):
        ring = _torus(f"{name}_{k}", 0.13, 0.008, mat)
        ring.visible_shadow = False
        ring.rotation_mode = "QUATERNION"
        utils.show_between(ring, config.CLASH, END)
        for frame in range(config.CLASH, END + 1):
            a, b = src[frame], dst
            u = ((frame - config.CLASH) / 14.0 + k / count) % 1.0
            ring.location = a.lerp(b, u * 0.93)
            ring.rotation_quaternion = (b - a).to_track_quat("Z", "Y")
            s = 0.6 + 0.8 * u
            ring.scale = (s, s, s)
            for path in ("location", "rotation_quaternion", "scale"):
                ring.keyframe_insert(path, frame=frame)


def build(poser, clash_anchor):
    blue, white = config.REPULSOR_COLOR, config.REPULSOR_CORE
    core_mat = materials.emission("RepulsorCore", white, 9.0)
    ring_mat = materials.emission("RepulsorRing", (0.08, 0.4, 1.0), 3.5)
    mote = materials.emission("RepulsorMote", (0.12, 0.45, 1.0), 4.5)
    halo = materials.glow("RepulsorHalo", (0.06, 0.35, 1.0), 2.4, edge=2.6, flicker=14.0)
    beam_core = materials.emission("RepulsorBeamCore", white, 8.0)
    beam_mid = materials.glow("RepulsorBeamMid", (0.08, 0.42, 1.0), 3.0, edge=1.2, flicker=2.0)
    beam_glow = materials.glow("RepulsorBeamGlow", (0.04, 0.25, 1.0), 1.4, edge=2.6, flicker=1.2)

    for i, side in enumerate(("Left", "Right")):
        a, positions, normals = effects.palm_anchors(poser, "IRON", side, offset=0.085)
        _orb(f"RepulsorOrb_{side}", a, core_mat, halo, 0.028, 0.11,
             [(C - 6, 0.05), (C + 20, 0.55), (C + 42, 1.0), (F - 2, 1.25), (F + 6, 0.9), (END, 1.0)])
        _palm_hardware(a, normals, side, core_mat, ring_mat)
        effects.swirl(f"RepulsorCharge_{side}", a, mote, 130, 0.42, 0.0035, 1.2, 2.6, seed=400 + i * 9, stretch=7.0) \
            .keys("Strength", [(1, 0.0), (C - 4, 0.0), (C + 16, 0.8), (F, 1.0), (F + 10, 0.35), (END, 0.35)])
        _flicker_light(f"RepulsorLight_{side}", a, (0.35, 0.65, 1.0),
                       [(C - 6, 0.0), (C + 36, 50.0), (F, 110.0), (F + 12, 75.0), (END, 75.0)],
                       size=0.05, seed=i * 3.0, parent_offset=(0, 0.12, 0))
        travel = [(1, 0.0), (F, 0.0), (config.CLASH, 1.0), (END, 1.0)]
        effects.beam(f"RepulsorBeamCore_{i}", a, clash_anchor, beam_core, 0.030).keys("Progress", travel)
        effects.beam(f"RepulsorBeamMid_{i}", a, clash_anchor, beam_mid, 0.065).keys("Progress", travel)
        effects.beam(f"RepulsorBeamGlow_{i}", a, clash_anchor, beam_glow, 0.19).keys("Progress", travel)
        _pulses(f"Pulse_{side}", positions, config.CLASH_POINT, ring_mat, 4)


def build_clash():
    """Where the two attacks meet. Returns the anchor both beam sets aim at."""
    F0, END_ = config.CLASH, config.FRAME_END
    pos = {}
    for frame in range(1, END_ + 1):
        t = frame / config.FPS
        push = utils.ramp(frame, F0, F0 + 24)
        wobble = Vector((0.07 * math.sin(t * 13.0), 0.45 * math.sin(t * 2.6) + 0.10 * math.sin(t * 8.0),
                         0.06 * math.sin(t * 17.0))) * push
        pos[frame] = config.CLASH_POINT + wobble
    anchor = effects.anchor("ClashPoint", pos)

    hot = materials.emission("ClashCore", (0.6, 1.0, 0.85), 11.0)
    green = materials.glow("ClashGreen", config.MAGIC_COLOR, 2.4, edge=1.6, flicker=4.0)
    blue = materials.glow("ClashBlue", config.REPULSOR_COLOR, 1.3, edge=1.8, flicker=6.5)
    grow = [(F0, 0.1), (F0 + 5, 1.35), (F0 + 14, 0.85), (620, 1.05), (660, 1.3), (700, 1.65), (END_, 2.0)]
    _orb("Clash", anchor, hot, green, 0.15, 0.55, grow)
    shell = utils.icosphere("ClashShell", 0.82, (0, 0, 0), blue, "VFX", 3)
    shell.parent = anchor
    shell.visible_shadow = False
    utils.show_between(shell, F0, END_)
    for frame, s in grow:
        shell.scale = (s * 1.05, s * 0.8, s * 1.05)
        shell.keyframe_insert("scale", frame=frame)

    spark_g = materials.emission("SparkGreen", (0.04, 1.0, 0.1), 6.0)
    spark_b = materials.emission("SparkBlue", (0.1, 0.42, 1.0), 7.0)
    spark_w = materials.emission("SparkWhite", (1.0, 0.7, 0.35), 8.0)
    on = [(1, 0.0), (F0 - 1, 0.0), (F0 + 2, 1.0), (END_, 1.0)]
    effects.fountain("ClashSparksGreen", anchor, spark_g, 360, 0.75, (2.0, 8.0), (0.004, 0.011),
                     bias=(0, -0.6, 0), gravity=7.0, seed=500).keys("Strength", on)
    effects.fountain("ClashSparksBlue", anchor, spark_b, 360, 0.65, (2.0, 9.0), (0.004, 0.010),
                     bias=(0, 0.6, 0), gravity=7.0, seed=520).keys("Strength", on)
    effects.fountain("ClashSparksHot", anchor, spark_w, 200, 1.2, (1.0, 5.5), (0.003, 0.008),
                     gravity=9.0, stretch=7.0, seed=540).keys("Strength", on)
    effects.arcs("ClashArcsG", anchor, materials.emission("ClashArcG", (0.08, 1.0, 0.18), 7.0), 6, 1.0,
                 0.0045, seed=61).keys("Strength", on)
    effects.arcs("ClashArcsB", anchor, materials.emission("ClashArcB", (0.16, 0.5, 1.0), 8.0), 5, 0.85,
                 0.0035, seed=91).keys("Strength", on)

    # expanding shock rings, facing down the line of fire
    ring_mat = materials.glow("Shockwave", (0.5, 0.95, 0.85), 3.0, edge=0.4, flicker=3.0)
    for n, start in enumerate((F0, F0 + 34, 649, 690)):
        ring = _torus(f"Shock{n}", 1.0, 0.028, ring_mat)
        ring.parent = anchor
        ring.rotation_euler = (math.pi / 2, 0, 0)
        ring.visible_shadow = False
        utils.show_between(ring, start, min(END_, start + 20))
        for frame, s in ((start, 0.15), (start + 7, 2.0), (start + 20, 3.6)):
            ring.scale = (s, s, max(0.05, 1.0 - (frame - start) / 22.0))
            ring.keyframe_insert("scale", frame=frame)

    flash = [(F0 - 1, 0.0), (F0 + 3, 900.0), (F0 + 16, 260.0), (640, 300.0), (700, 420.0), (END_, 520.0)]
    _flicker_light("ClashLightG", anchor, (0.2, 1.0, 0.35), flash, 0.5, 1.0, (0.25, 0.35, 0.1))
    _flicker_light("ClashLightB", anchor, (0.35, 0.65, 1.0), flash, 0.5, 4.0, (-0.25, -0.35, -0.1))
    return anchor
