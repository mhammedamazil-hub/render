"""Doctor Doom's sorcery: throne aura, hand orbs, swirls, arcs, rune circle, beams."""
import math

import bpy
from mathutils import Vector

import config
import effects
import materials
import utils

F = config.FIRE
END = config.FRAME_END


def _orb(name, anchor, core_mat, halo_mat, r_core, r_halo, scale_keys):
    for suffix, r, mat in (("core", r_core, core_mat), ("halo", r_halo, halo_mat)):
        o = utils.icosphere(f"{name}_{suffix}", r, (0, 0, 0), mat, "VFX", 3)
        o.visible_shadow = False
        o.parent = anchor
        utils.show_between(o, scale_keys[0][0], END)
        for frame, s in scale_keys:
            o.scale = (s, s, s)
            o.keyframe_insert("scale", frame=frame)


def _flicker_light(name, anchor, color, keys, size=0.09, seed=0.0, parent_offset=(0, 0, 0)):
    lamp = utils.light(name, "POINT", parent_offset, 0.0, color, "VFXLights", size)
    lamp.parent = anchor
    pts = dict(keys)
    frames = sorted(pts)
    for frame in range(frames[0], frames[-1] + 1, 2):
        for a, b in zip(frames, frames[1:]):
            if a <= frame <= b:
                e = utils.lerp(pts[a], pts[b], (frame - a) / max(1, b - a))
                break
        e *= 1.0 + 0.18 * math.sin(frame * 2.1 + seed) + 0.10 * math.sin(frame * 5.3 + seed * 3)
        lamp.data.energy = e
        lamp.data.keyframe_insert("energy", frame=frame)
    return lamp


def rune_circle():
    """Original sigil of rings and ticks that ignites under Doom's feet."""
    mat = materials.emission("RuneFloor", config.MAGIC_COLOR, 0.0)
    centre = Vector((0, config.DOOM_STAND.y, config.DAIS_H + 0.025))
    root = utils.empty("RuneRoot", "VFX", centre)

    def poly(pts, r=0.007):
        o = utils.curve_object("Rune", pts, r, mat, "VFX", resolution=1)
        o.parent = root
        utils.show_between(o, config.DOOM_STOOD, END)

    def circle(r, seg=72, phase=0.0):
        return [Vector((math.cos(phase + i * math.tau / seg) * r, math.sin(phase + i * math.tau / seg) * r, 0))
                for i in range(seg + 1)]

    poly(circle(1.12), 0.010)
    poly(circle(0.98))
    poly(circle(0.55))
    for k in range(3):
        poly(circle(0.98, 3, k * math.tau / 9))
    for k in range(36):
        a = k * math.tau / 36
        d = Vector((math.cos(a), math.sin(a), 0))
        poly([d * 0.99, d * (1.10 if k % 3 else 1.04)])
    for frame in range(config.DOOM_STOOD, END + 1, 4):
        root.rotation_euler.z = (frame - config.DOOM_STOOD) * 0.018
        root.keyframe_insert("rotation_euler", frame=frame)
    s = materials.emission_value(mat)
    for frame, v in ((config.DOOM_STOOD, 0.0), (470, 7.0), (F, 9.0), (F + 10, 16.0), (END, 9.0)):
        s.default_value = v
        s.keyframe_insert("default_value", frame=frame)


def build(poser, clash_anchor):
    green, core = config.MAGIC_COLOR, config.MAGIC_CORE
    core_mat = materials.emission("MagicCore", (0.18, 1.0, 0.22), 5.0)
    halo_mat = materials.glow("MagicHalo", green, 2.0, edge=2.2, flicker=9.0)
    mote = materials.emission("MagicMote", (0.02, 1.0, 0.08), 3.5)
    arc_mat = materials.emission("MagicArc", (0.08, 1.0, 0.16), 5.0)
    beam_core = materials.emission("MagicBeamCore", (0.2, 1.0, 0.22), 6.0)
    beam_glow = materials.glow("MagicBeamGlow", green, 1.5, edge=2.0, flicker=4.0)

    start = config.MAGIC_START
    strength = [(1, 0.0), (start, 0.0), (start + 24, 0.25), (480, 0.7), (540, 1.0), (END, 1.0)]
    anchors = []
    for i, side in enumerate(("Left", "Right")):
        a, _, _ = effects.palm_anchors(poser, "DOOM", side, offset=0.11)
        anchors.append(a)
        _orb(f"DoomOrb_{side}", a, core_mat, halo_mat, 0.035, 0.15,
             [(start, 0.05), (start + 30, 0.5), (470, 0.8), (525, 1.15), (F - 6, 1.35), (F + 6, 1.0), (END, 1.15)])
        effects.swirl(f"DoomSwirl_{side}", a, mote, 260, 0.55, 0.0045, 6.5, 0.9, seed=100 + i * 10) \
            .keys("Strength", strength).keys("Radius", [(start, 0.95), (480, 0.6), (F, 0.42), (END, 0.45)])
        effects.arcs(f"DoomArcs_{side}", a, arc_mat, 4, 0.24, 0.0022, seed=3 + i) \
            .keys("Strength", [(1, 0.0), (start + 20, 0.0), (480, 0.6), (540, 1.0), (F + 10, 0.7), (END, 0.7)])
        effects.fountain(f"DoomEmbers_{side}", a, mote, 120, 0.9, (0.2, 1.4), (0.003, 0.008),
                         gravity=-1.4, stretch=2.0, seed=130 + i * 7) \
            .keys("Strength", strength)
        _flicker_light(f"DoomHandLight_{side}", a, (0.12, 1.0, 0.2),
                       [(start, 0.0), (470, 45.0), (540, 85.0), (F, 130.0), (F + 12, 90.0), (END, 90.0)],
                       seed=i * 4.0, parent_offset=(0, -0.12, 0.04))

    # arc of power between the two hands while charging
    effects.arcs("DoomBridge", anchors[0], arc_mat, 3, 0.55, 0.0035, seed=17, target=anchors[1]) \
        .keys("Strength", [(1, 0.0), (470, 0.0), (500, 1.0), (F - 12, 1.0), (F - 4, 0.0)])

    # the attack: a thick ragged core, soft sheath and two helical strands per hand
    travel = [(1, 0.0), (F, 0.0), (config.CLASH, 1.0), (END, 1.0)]
    for i, a in enumerate(anchors):
        effects.beam(f"DoomBeamCore_{i}", a, clash_anchor, beam_core, 0.036, noise=0.085,
                     noise_scale=2.2, seed=i).keys("Progress", travel)
        effects.beam(f"DoomBeamGlow_{i}", a, clash_anchor, beam_glow, 0.17, noise=0.06,
                     noise_scale=1.6, seed=i).keys("Progress", travel)
        for k in range(2):
            effects.beam(f"DoomStrand_{i}_{k}", a, clash_anchor, arc_mat, 0.008, helix=0.22, twist=3.4,
                         speed=13.0, phase=k * math.pi + i, noise=0.05, seed=5 + k + i * 2,
                         resolution=130).keys("Progress", travel)

    # subtle aura while he sits on the throne
    throne_anchor = utils.empty("ThroneAura", "Anchors", config.SEAT_HIPS + Vector((0, -0.1, 0.1)))
    effects.swirl("ThroneMotes", throne_anchor, materials.emission("AuraMote", green, 8.0), 170, 1.35,
                  0.006, 0.55, 0.14, seed=300, stretch=1.5) \
        .keys("Strength", [(1, 0.8), (config.DOOM_RISE, 0.8), (config.DOOM_STOOD, 0.3), (END, 0.3)])
    for sx in (-1, 1):
        hand = Vector((sx * 0.62, config.THRONE_Y - 0.66, config.DAIS_H + config.SEAT_H + 0.62))
        lamp = utils.light("ThroneGlow", "POINT", hand, 0.0, (0.1, 1.0, 0.2), "VFXLights", 0.2)
        for frame, e in ((1, 9.0), (60, 16.0), (120, 9.0), (272, 12.0), (380, 26.0), (config.DOOM_STOOD, 0.0)):
            lamp.data.energy = e
            lamp.data.keyframe_insert("energy", frame=frame)
    rune_circle()
    return anchors
