"""Pose library and performance for both characters.

Each performance is a list of (frame, pose, placement) keys. The solver samples
it on every frame, adds breathing / tension, and bakes ordinary F-curves so the
result is fully editable in Blender.
"""
import math

from mathutils import Matrix, Vector

import config
from character_rigging import Poser, blend_specs
from utils import lerp, ramp, smooth01


def both(spec_left):
    """Mirror Left* entries to Right* (x -> -x)."""
    out = dict(spec_left)
    for k, v in spec_left.items():
        if k.startswith("Left"):
            r = "Right" + k[4:]
            if r not in out:
                if isinstance(v[0], (int, float)):
                    out[r] = (-v[0], v[1], v[2])
                else:
                    out[r] = tuple((-d[0], d[1], d[2]) for d in v)
    if "curl_L" in out:
        out.setdefault("curl_R", out["curl_L"])
    return out


def pose(base, **changes):
    out = dict(base)
    out.update(changes)
    return out


def torso(lean=0.0, twist=0.0, head_yaw=0.0, head_pitch=0.0):
    """Spine/neck/head chain. Positive lean = forward, yaw = character's left."""
    out = {}
    chain = (("Hips", 0.35, 0.3), ("Spine", 0.6, 0.55), ("Spine1", 0.8, 0.75), ("Spine2", 1.0, 1.0))
    for name, l, tw in chain:
        a, y = lean * l, twist * tw
        up = (0.0, -math.sin(a), math.cos(a))
        fwd = (math.sin(y) * math.cos(a), -math.cos(y) * math.cos(a), -math.sin(a))
        out[name] = (up, fwd)
    for name, w in (("Neck", 0.45), ("Head", 1.0)):
        y = twist + head_yaw * w
        p = head_pitch * w
        fwd = (math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), -math.sin(p))
        up = (math.sin(y) * math.sin(p), -math.cos(y) * math.sin(p), math.cos(p))
        out[name] = (up, fwd)
    return out


# ================================================================ DOCTOR DOOM
CLOAK_STARTS = (0, 7, 14, 21)   # four chains of seven bones


def cloak_name(i):
    return "Cloak" if i == 0 else f"Cloak.{i:03d}"


DOOM_SIT = dict(
    torso(lean=-0.06, head_yaw=-0.40, head_pitch=0.18),
    # left hand rests along the armrest
    LeftShoulder=(1, 0.05, -0.05), LeftArm=(0.42, 0.02, -0.90), LeftForeArm=(0.10, -0.99, -0.06),
    LeftHand=((0.0, -0.96, -0.28), (0.0, -0.28, -0.96)), curl_L=0.38,
    # right forearm on the other armrest, fingers clawed
    RightShoulder=(-1, 0.05, -0.05), RightArm=(-0.42, 0.04, -0.90), RightForeArm=(-0.08, -0.99, 0.02),
    RightHand=((0.02, -0.97, -0.22), (0.0, -0.22, -0.97)), curl_R=0.55,
    # wide, dominant sit
    LeftUpLeg=(0.24, -0.97, 0.02), LeftLeg=(0.04, -0.12, -0.99), LeftFoot=(0.12, -0.90, -0.42),
    RightUpLeg=(-0.24, -0.97, 0.02), RightLeg=(-0.05, 0.03, -0.99), RightFoot=(-0.14, -0.90, -0.40),
)

DOOM_SIT_LOOK = pose(DOOM_SIT, **torso(lean=0.06, head_pitch=0.10))
# a slow, dismissive lift of the right hand while he speaks to the intruder
DOOM_SIT_GESTURE = pose(DOOM_SIT_LOOK, **torso(lean=0.02, head_yaw=-0.08, head_pitch=0.02))
DOOM_SIT_GESTURE.update(RightArm=(-0.48, -0.30, -0.82), RightForeArm=(0.02, -0.80, 0.60),
                        RightHand=((0.10, -0.90, 0.42), (0.25, -0.35, 0.90)), curl_R=0.22)
DOOM_SIT_GRIP = pose(DOOM_SIT, **torso(lean=0.14, head_pitch=0.02))
DOOM_SIT_GRIP.update(curl_L=0.85, curl_R=0.9)

DOOM_PUSH = pose(DOOM_SIT, **torso(lean=0.48, head_pitch=-0.30))
DOOM_PUSH.update(
    LeftArm=(0.45, 0.30, -0.84), LeftForeArm=(0.05, -0.90, -0.42),
    RightArm=(-0.45, 0.30, -0.84), RightForeArm=(-0.05, -0.90, -0.42),
    LeftUpLeg=(0.22, -0.80, -0.55), RightUpLeg=(-0.22, -0.80, -0.55),
    LeftLeg=(0.03, 0.30, -0.95), RightLeg=(-0.03, 0.30, -0.95),
)

DOOM_STAND_POSE = dict(
    torso(head_pitch=0.08),
    **both(dict(
        LeftShoulder=(1, 0.02, 0.0), LeftArm=(0.34, 0.05, -0.94), LeftForeArm=(0.20, -0.18, -0.96),
        LeftHand=((0.08, -0.15, -0.98), (-1, 0, 0)), curl_L=0.55,
        LeftUpLeg=(0.12, -0.02, -0.99), LeftLeg=(0.04, 0.02, -1.0), LeftFoot=(0.16, -0.88, -0.45),
    )),
)

# hands drawn in low, palms up, gathering energy
DOOM_GATHER = dict(DOOM_STAND_POSE)
DOOM_GATHER.update(torso(lean=0.10, head_pitch=0.16))
DOOM_GATHER.update(both(dict(
    LeftArm=(0.62, -0.20, -0.76), LeftForeArm=(0.10, -0.95, 0.12),
    LeftHand=((0.05, -0.95, 0.30), (-0.15, -0.20, 0.97)), curl_L=0.45,
    LeftUpLeg=(0.20, -0.05, -0.98),
)))

# both hands raised high
DOOM_RAISE = dict(DOOM_STAND_POSE)
DOOM_RAISE.update(torso(lean=-0.10, head_pitch=-0.02))
DOOM_RAISE.update(both(dict(
    LeftShoulder=(1, 0, 0.25), LeftArm=(0.86, -0.30, 0.10), LeftForeArm=(0.05, -0.55, 0.83),
    LeftHand=((0.05, -0.30, 0.95), (-0.55, -0.83, -0.05)), curl_L=0.28,
    LeftUpLeg=(0.20, -0.05, -0.98),
)))

# thrusting the attack at Iron Man
DOOM_CAST = dict(DOOM_STAND_POSE)
DOOM_CAST.update(torso(lean=0.20, head_pitch=-0.08))
DOOM_CAST.update(both(dict(
    LeftShoulder=(1, -0.2, 0.05), LeftArm=(0.34, -0.94, -0.03), LeftForeArm=(-0.12, -0.99, 0.02),
    LeftHand=((0.10, -0.30, 0.95), (-0.10, -0.95, -0.30)), curl_L=0.22,
)))
DOOM_CAST.update(
    LeftUpLeg=(0.18, -0.42, -0.89), LeftLeg=(0.02, 0.08, -1.0),
    RightUpLeg=(-0.20, 0.30, -0.93), RightLeg=(-0.02, 0.22, -0.97),
)


def doom_keys():
    f = config
    seat = ("hips", config.SEAT_HIPS)
    stand = ("feet", config.DOOM_STAND)
    return [
        (1, DOOM_SIT, seat),
        (240, DOOM_SIT, seat),
        (f.DOOM_LOOK, DOOM_SIT, seat),
        (f.DOOM_LOOK + 28, DOOM_SIT_LOOK, seat),
        (322, DOOM_SIT_LOOK, seat),
        (346, DOOM_SIT_GESTURE, seat),
        (362, DOOM_SIT_GESTURE, seat),
        (382, DOOM_SIT_GRIP, seat),
        (f.DOOM_RISE, DOOM_SIT_GRIP, seat),
        (f.DOOM_RISE + 14, DOOM_PUSH, ("hips", config.SEAT_HIPS + Vector((0, -0.34, 0.10)))),
        (f.DOOM_STOOD, DOOM_STAND_POSE, stand),
        (440, DOOM_GATHER, stand),
        (456, DOOM_GATHER, stand),
        (480, DOOM_RAISE, stand),
        (540, DOOM_RAISE, stand),
        (f.FIRE - 8, DOOM_GATHER, stand),
        (f.FIRE + 4, DOOM_CAST, stand),
        (f.FRAME_END, DOOM_CAST, stand),
    ]


# =================================================================== IRON MAN
IM_FLY = dict(
    torso(lean=0.15, head_pitch=-1.05),
    **both(dict(
        LeftShoulder=(1, 0.05, 0), LeftArm=(0.30, 0.22, -0.93), LeftForeArm=(0.16, 0.14, -0.98),
        LeftHand=((0.1, 0.1, -0.99), (0, 1, 0)), curl_L=0.9,
    )),
    LeftUpLeg=(0.08, 0.02, -1.0), LeftLeg=(0.03, 0.08, -1.0), LeftFoot=(0.03, -0.30, -0.95),
    RightUpLeg=(-0.08, -0.10, -0.99), RightLeg=(-0.03, 0.30, -0.95), RightFoot=(-0.03, -0.15, -0.99),
)
# right fist leading as he punches through the wall
IM_PUNCH = dict(IM_FLY)
IM_PUNCH.update(RightArm=(-0.22, -0.12, 0.97), RightForeArm=(0.02, -0.08, 1.0),
                RightHand=((0.0, 0.0, 1.0), (0, -1, 0)), curl_R=1.3)

# brake with the palms down/forward
IM_BRAKE = dict(IM_FLY)
IM_BRAKE.update(torso(lean=-0.05, head_pitch=0.05))
IM_BRAKE.update(both(dict(
    LeftArm=(0.80, -0.15, -0.58), LeftForeArm=(0.55, -0.45, -0.70),
    LeftHand=((0.45, -0.75, -0.45), (0.0, -0.35, -0.94)), curl_L=0.05,
)))
IM_BRAKE.update(LeftUpLeg=(0.12, -0.55, -0.83), LeftLeg=(0.05, 0.45, -0.89),
                RightUpLeg=(-0.12, 0.05, -0.99), RightLeg=(-0.05, 0.50, -0.86))

# three point superhero landing
IM_LAND = dict(
    torso(lean=0.70, head_pitch=-0.05),
    LeftShoulder=(1, 0, 0), LeftArm=(0.75, 0.45, -0.48), LeftForeArm=(0.55, 0.35, -0.75),
    LeftHand=((0.4, 0.3, -0.86), (-0.8, 0, -0.5)), curl_L=0.9,
    RightShoulder=(-1, -0.15, -0.1), RightArm=(-0.18, -0.45, -0.87), RightForeArm=(0.05, -0.10, -0.99),
    RightHand=((0.0, -0.1, -0.99), (0.0, 1.0, 0.0)), curl_R=1.35,
    LeftUpLeg=(0.22, -0.97, -0.05), LeftLeg=(0.0, 0.12, -0.99), LeftFoot=(0.1, -0.92, -0.36),
    RightUpLeg=(-0.14, 0.10, -0.98), RightLeg=(-0.04, 0.985, -0.16), RightFoot=(-0.02, 0.45, -0.89),
)
IM_LAND_UP = dict(IM_LAND)
IM_LAND_UP.update(torso(lean=0.45, head_pitch=-0.45))

IM_STAND = dict(
    torso(head_pitch=-0.02),
    **both(dict(
        LeftShoulder=(1, 0, 0), LeftArm=(0.36, 0.02, -0.93), LeftForeArm=(0.22, -0.16, -0.96),
        LeftHand=((0.1, -0.12, -0.99), (-1, 0, 0)), curl_L=0.75,
        LeftUpLeg=(0.14, -0.03, -0.99), LeftLeg=(0.05, 0.03, -1.0), LeftFoot=(0.2, -0.87, -0.45),
    )),
)
IM_STAND_LOOK = pose(IM_STAND, **torso(head_pitch=-0.12))

# raises a clenched fist and tilts his head: the challenge
IM_CHALLENGE = pose(IM_STAND, **torso(lean=0.05, head_yaw=0.16, head_pitch=-0.10))
IM_CHALLENGE.update(RightArm=(-0.34, -0.45, -0.83), RightForeArm=(0.22, -0.66, 0.72),
                    RightHand=((0.15, -0.45, 0.88), (0.85, 0.50, 0.10)), curl_R=1.35)

IM_READY = dict(IM_STAND)
IM_READY.update(torso(lean=0.12, head_pitch=-0.14))
IM_READY.update(both(dict(
    LeftArm=(0.55, -0.10, -0.83), LeftForeArm=(0.22, -0.82, -0.53),
    LeftHand=((0.1, -0.95, -0.25), (-1, 0, 0)), curl_L=0.65,
)))
IM_READY.update(
    LeftUpLeg=(0.18, -0.38, -0.91), LeftLeg=(0.04, 0.10, -0.99),
    RightUpLeg=(-0.20, 0.24, -0.95), RightLeg=(-0.03, 0.24, -0.97),
)

# arms extended, palms open towards Doom
IM_AIM = dict(IM_READY)
IM_AIM.update(torso(lean=0.14, head_pitch=-0.12))
IM_AIM.update(both(dict(
    LeftShoulder=(1, -0.2, 0.05), LeftArm=(0.20, -0.98, 0.02), LeftForeArm=(-0.04, -1.0, 0.04),
    LeftHand=((0.04, -0.22, 0.975), (-0.03, -0.975, -0.22)), curl_L=0.06,
)))
IM_RECOIL = dict(IM_AIM)
IM_RECOIL.update(torso(lean=0.24, head_pitch=-0.2))


def ironman_keys():
    f = config
    s = config.IRONMAN_STAND
    ground = ("feet", s)

    def air(x, y, z, pitch):
        return ("air", Vector((x, y, z)), pitch)

    return [
        (1, IM_PUNCH, air(0, -40, 4.0, 1.35)),
        (f.IMPACT - 26, IM_PUNCH, air(0, -23, 3.6, 1.35)),
        (f.IMPACT, IM_PUNCH, air(0, config.ROOM_FRONT_Y, 3.1, 1.30)),
        (f.IMPACT + 14, IM_FLY, air(0, -6.4, 3.2, 1.05)),
        (f.IMPACT + 34, IM_BRAKE, air(0, -2.0, 2.3, 0.25)),
        (f.TOUCHDOWN - 7, IM_BRAKE, air(0, s.y - 0.15, 1.15, 0.05)),
        (f.TOUCHDOWN, IM_LAND, ground),
        (f.TOUCHDOWN + 18, IM_LAND, ground),
        (f.TOUCHDOWN + 27, IM_LAND_UP, ground),
        (f.IM_STOOD, IM_STAND, ground),
        (300, IM_STAND_LOOK, ground),
        (322, IM_STAND_LOOK, ground),
        (342, IM_CHALLENGE, ground),
        (360, IM_CHALLENGE, ground),
        (380, IM_READY, ground),
        (f.REPULSOR_CHARGE - 16, IM_READY, ground),
        (f.REPULSOR_CHARGE + 8, IM_AIM, ground),
        (f.FIRE - 2, IM_AIM, ground),
        (f.FIRE + 6, IM_RECOIL, ground),
        (f.FRAME_END, IM_RECOIL, ground),
    ]


# ==================================================================== BAKING
GROUND_BONES = ["LeftToeBase", "RightToeBase", "LeftFoot", "RightFoot",
                "LeftLeg", "RightLeg", "LeftHand", "RightHand", "RightHandMiddle1"]


def _placement(poser, posed, place, yaw, height_pad):
    """World location of the character root for one key."""
    rot = Matrix.Rotation(yaw, 3, "Z")
    kind = place[0]
    if kind == "hips":
        return place[1] - rot @ poser.point(posed, "Hips"), 0.0
    if kind == "feet":
        low = min(poser.lowest(posed, ["LeftToeBase", "RightToeBase"]) - height_pad["toe"],
                  poser.lowest(posed, ["LeftFoot", "RightFoot"]) - height_pad["ankle"],
                  poser.lowest(posed, ["LeftLeg", "RightLeg"]) - height_pad["knee"],
                  poser.lowest(posed, ["LeftHand", "RightHand", "RightHandMiddle1"]) - height_pad["hand"])
        return place[1] + Vector((0, 0, -low)), 0.0
    # airborne: place the chest-centre, pitch the body forward about it
    pitch = place[2]
    pivot = Vector((0, 0, poser.ch.height * 0.55))
    tilt = Matrix.Rotation(pitch, 3, "X")  # +X rotation tips the head forward (-Y)
    return place[1] - rot @ (tilt @ pivot), pitch


def _breathe(spec, frame, amp, phase):
    """Subtle life: chest rise, head drift and hand tension."""
    out = dict(spec)
    w = math.sin(frame / config.FPS * 1.7 + phase)
    w2 = math.sin(frame / config.FPS * 0.9 + phase * 2.3)
    for name, gain in (("Spine1", 0.6), ("Spine2", 1.0), ("Head", -0.5)):
        if name in out:
            up, fwd = out[name]
            out[name] = ((up[0] + amp * 0.4 * w2 * gain, up[1] + amp * w * gain, up[2]), fwd)
    for side, sgn in (("Left", 1), ("Right", -1)):
        v = out.get(side + "Arm")
        if v:
            out[side + "Arm"] = (v[0] + sgn * amp * 0.5 * w, v[1], v[2])
    return out


def bake(character, keyframes, yaw, phase, poser=None):
    poser = poser or Poser(character)
    scale = character.height / 2.0
    # joint heights above the floor when a sole/knee/fist is touching it
    pad = {"toe": 0.04 * scale, "ankle": 0.15 * scale, "knee": 0.11 * scale, "hand": 0.10 * scale}

    solved = []
    for frame, spec, place in keyframes:
        spec = {k: v for k, v in spec.items() if v is not None}
        _, posed = poser.solve(spec)
        loc, pitch = _placement(poser, posed, place, yaw, pad)
        solved.append((frame, spec, loc, pitch))

    root = character.root
    root.rotation_mode = "XYZ"
    idx = 0
    for frame in range(config.FRAME_START, config.FRAME_END + 1):
        while idx < len(solved) - 2 and frame > solved[idx + 1][0]:
            idx += 1
        f0, s0, l0, p0 = solved[idx]
        f1, s1, l1, p1 = solved[idx + 1]
        u = min(1.0, max(0.0, (frame - f0) / max(1, f1 - f0)))
        flying = frame < config.TOUCHDOWN - 7 and character.name == "IRONMAN"
        t = u if flying else smooth01(u)
        spec = blend_specs(s0, s1, smooth01(u))
        spec = _breathe(spec, frame, 0.012, phase)
        if character.name == "DOOM":
            spec = _wind(spec, frame)
        quats, _ = poser.solve(spec)
        poser.key(quats, frame)
        root.location = l0.lerp(l1, t)
        root.rotation_euler = (lerp(p0, p1, smooth01(u)), 0.0, yaw)
        root.keyframe_insert("location", frame=frame)
        root.keyframe_insert("rotation_euler", frame=frame)
    return poser


def _wind(spec, frame):
    """Billow the cloak once Doom is up, with a gust when the attacks launch."""
    grow = ramp(frame, config.DOOM_STOOD, 500)
    gust = ramp(frame, config.FIRE, config.CLASH + 10)
    if grow <= 0.0:
        return spec
    out = dict(spec)
    for c, i0 in enumerate(CLOAK_STARTS):
        for j in range(7):
            name = cloak_name(i0 + j)
            v = out.get(name)
            if v is None:
                continue
            w = j / 6.0
            wave = math.sin(frame * 0.16 - j * 0.8 + c * 1.3)
            flick = math.sin(frame * 0.55 - j + c * 2.0)
            back = w * (grow * (0.10 + 0.14 * wave) + gust * (0.45 + 0.18 * flick))
            out[name] = (v[0] + w * grow * 0.10 * flick, v[1] + back, v[2])
    return out


def _rest_cloak(poser, spec_dict):
    """Give standing poses explicit cloak directions (the rig's rest drape)."""
    for i0 in CLOAK_STARTS:
        for j in range(7):
            name = cloak_name(i0 + j)
            if name in poser.local_axes:
                bone = poser.bones[name]
                aim = bone.matrix_local.to_3x3() @ poser.local_axes[name][0]
                spec_dict[name] = tuple(poser.rot_to_char @ aim)


def _seated_cloak(spec_dict):
    """While seated, gather the cloak behind the legs so it drapes on the seat."""
    for c, i0 in enumerate(CLOAK_STARTS):
        for j in range(7):
            name = cloak_name(i0 + j)
            side = (-0.5, -0.2, 0.2, 0.5)[c]
            if j < 3:
                spec_dict[name] = (side * 0.3, 0.22, -0.97)
            elif j == 3:
                spec_dict[name] = (side * 0.6, -0.15, -0.95)
            else:
                spec_dict[name] = (side * 0.7, -0.55, -0.30)


def animate(doom, ironman):
    doom_poser = Poser(doom)
    for spec in (DOOM_PUSH, DOOM_STAND_POSE, DOOM_GATHER, DOOM_RAISE, DOOM_CAST):
        _rest_cloak(doom_poser, spec)
    for spec in (DOOM_SIT, DOOM_SIT_LOOK, DOOM_SIT_GESTURE, DOOM_SIT_GRIP):
        _seated_cloak(spec)
    bake(doom, doom_keys(), yaw=0.0, phase=0.0, poser=doom_poser)
    iron_poser = bake(ironman, ironman_keys(), yaw=math.pi, phase=1.9)
    return doom_poser, iron_poser
