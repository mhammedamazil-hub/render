"""Choreography.  Every pose is evaluated in Python and keyed on the rig's controls
(IK targets, hips, spine/neck/head, fingers), then split into one action per scene
phase and assembled on an NLA track."""
import math
import bpy
from mathutils import Matrix, Vector

M = "mixamorig:"
FPS, N = 30, 152
IMPACT, LIFTOFF = 17, 126

# ----- layout in the solved world (metres, z up, camera near origin looking +Y) -----
KNEE_WORLD = Vector((-1.95, 4.25, 0.0))   # where the knee strikes on landing
PSI_LAND = 72.0                            # heading (deg): 0 = facing the camera side (-Y)
END_XY = Vector((0.50, 3.75, 0.0))       # where the walk ends / take-off spot

PHASES = [("A_Descent", 1, 16), ("B_Impact", 17, 22), ("B_Landing_Hold", 23, 36),
          ("C_GetUp", 37, 57), ("C_Walk", 58, 63), ("C_Walk_Comm_LookAround", 64, 104),
          ("C_Walk_Stop", 105, 111), ("D_Flight_Prep", 112, 125), ("D_Takeoff", 126, 137),
          ("D_Departure", 138, 152)]
MARKERS = [(1, "01 Descent"), (IMPACT, "02 Landing / 03 Impact"), (37, "04 Getting up"),
           (58, "05 Walking"), (64, "06 Comm gesture"), (72, "07 Looking around"),
           (112, "08 Flight prep"), (LIFTOFF, "09 Takeoff"), (138, "10 Departure")]


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def sm(a, b, f):
    t = clamp((f - a) / (b - a))
    return t * t * (3 - 2 * t)


def Rz(d):
    return Matrix.Rotation(math.radians(d), 3, "Z")


def Rx(d):
    return Matrix.Rotation(math.radians(d), 3, "X")


def loc(x_left, fwd, z):
    """character-local (left, forward, up) -> rest/armature axes (armor faces -Y)."""
    return Vector((x_left, -fwd, z))


def lerp(a, b, t):
    return a.lerp(b, t) if isinstance(a, Vector) else a + (b - a) * t


def curve(f, keys):
    """smooth piecewise interpolation through (frame, value) keys."""
    if f <= keys[0][0]:
        return keys[0][1]
    for (a, va), (b, vb) in zip(keys, keys[1:]):
        if f <= b:
            return lerp(va, vb, sm(a, b, f))
    return keys[-1][1]


# rest-pose measurements
HIP_OFF = Vector((0, 0, 0.06))     # hips bone head above the hip joints
TOE = Vector((0, -0.158, -0.120))  # ankle -> ball of foot


class Frame:
    """maps character-local points to the world (origin on the ground, heading, pitch)."""

    def __init__(self, origin, psi, pitch=0.0, pivot=None):
        self.o, self.psi, self.pitch = Vector(origin), psi, pitch
        self.pivot = pivot if pivot is not None else loc(0, 0, 1.0)

    @property
    def R(self):
        return Rz(self.psi) @ Rx(self.pitch)

    def p(self, v):
        return self.o + Rz(self.psi) @ (self.pivot + Rx(self.pitch) @ (v - self.pivot))

    def d(self, v):
        return (self.R @ v).normalized()


def walk_setup():
    O = KNEE_WORLD - Rz(PSI_LAND) @ loc(0.12, -0.12, 0)
    land = Frame(O, PSI_LAND)
    footR = land.p(loc(-0.12, 0.47, 0.127))
    d = (END_XY - footR); d.z = 0
    D = d.length
    d.normalize()
    psi_w = math.degrees(math.atan2(d.x, -d.y))
    left = Rz(psi_w) @ Vector((1, 0, 0))
    C0 = Vector((footR.x, footR.y, 0)) + left * 0.12
    return O, land, footR, d, D, psi_w, left, C0


O, LAND, FOOTR0, WDIR, WDIST, PSI_W, LEFT, C0 = walk_setup()
K = WDIST / 1.82



def plant(side, s, half=0.12):
    p = C0 + WDIR * s + LEFT * (half if side == "L" else -half)
    return Vector((p.x, p.y, 0.127))


FOOT0 = {"L": (LAND.p(loc(0.13, -0.53, 0.212)), PSI_LAND, 48.0),
         "R": (FOOTR0, PSI_LAND - 6, 0.0)}
# (side, lift frame, plant frame, target, heading)
STEPS = [("L", 46, 61, plant("L", 0.40 * K), PSI_W + 5), ("R", 63, 76, plant("R", 0.86 * K), PSI_W - 5),
         ("L", 78, 91, plant("L", 1.34 * K), PSI_W + 5), ("R", 93, 106, plant("R", 1.80 * K, 0.15), PSI_W - 8),
         ("L", 108, 117, plant("L", 1.83 * K, 0.16), PSI_W + 8)]


def foot_state(side, f):
    """(ankle world pos, heading, foot pitch, planted?)  Planted feet never move."""
    pos, psi, pitch = FOOT0[side]
    if side == "R" and f < IMPACT:
        return pos, psi, pitch, True
    for s, t0, t1, tgt, tpsi in STEPS:
        if s != side:
            continue
        # heel-off before the swing: rotate about the ball of the foot (no sliding)
        def raised(ff):
            h = 28.0 * sm(t0 - 6, t0, ff) if (pitch == 0.0 and ff > t0 - 6) else 0.0
            ball = pos + Rz(psi) @ TOE
            return (ball + Rz(psi) @ (Rx(h) @ (-TOE)), h) if h else (pos, pitch)
        if f <= t0:
            p, h = raised(f)
            return p, psi, h, True
        if f < t1:
            u = (f - t0) / (t1 - t0)
            start, h0 = raised(t0)
            e = u * u * (3 - 2 * u)
            p = start.lerp(tgt, e)
            p.z += 0.11 * math.sin(math.pi * u) ** 1.0
            ph = curve(u, [(0, h0), (0.3, 30.0), (0.75, -14.0), (1.0, 0.0)])
            return p, lerp(psi, tpsi, e), ph, False
        pos, psi, pitch = tgt, tpsi, 0.0
    return pos, psi, pitch, True


def mean_s(f):
    tot = 0.0
    for side in "LR":
        p = foot_state(side, f)[0]
        tot += (p - C0).dot(WDIR)
    return tot / 2


def pelvis_walk(f):
    """pelvis (hip-joint centre) while walking: smoothed between the feet."""
    w = [math.exp(-0.5 * (k / 4.0) ** 2) for k in range(-8, 9)]
    s = sum(wi * mean_s(f + k) for wi, k in zip(w, range(-8, 9))) / sum(w)
    L, R = foot_state("L", f), foot_state("R", f)
    sway = (0.028 if not R[3] else 0.0) - (0.028 if not L[3] else 0.0)
    # left swinging -> weight on the right (negative LEFT), and vice versa
    sway = curve(f, [(46, 0.0), (53, -0.03), (62, 0.0), (69, 0.03), (77, 0.0), (84, -0.03),
                     (92, 0.0), (99, 0.03), (107, 0.0), (113, -0.015), (119, 0.0)])
    p = C0 + WDIR * s + LEFT * sway
    z = 0.995 - 0.022 * (1 if 58 < f < 108 else 0) * (0.5 - 0.5 * math.cos((f - 61) * math.tau / 15.0))
    for side in "LR":                 # never over-extend a planted leg
        st = foot_state(side, f)
        if st[3]:
            hip = p + LEFT * (0.102 if side == "L" else -0.102)
            h = Vector((st[0].x - hip.x, st[0].y - hip.y)).length
            z = min(z, st[0].z + math.sqrt(max(0.893 ** 2 - h * h, 0.2)))
    return Vector((p.x, p.y, z))


def Z_SMOOTH(f):
    return sum(pelvis_walk(f + k).z for k in range(-2, 3)) / 5


def hand_R(fingers, palm, side, rest):
    """world rotation delta taking the rest hand to the given finger / palm directions."""
    f0, n0 = rest[side]
    f1 = fingers.normalized()
    n1 = (palm - f1 * palm.dot(f1)).normalized()
    A = Matrix((f0, n0, f0.cross(n0))).transposed()
    B = Matrix((f1, n1, f1.cross(n1))).transposed()
    return B @ A.transposed()


def hand_spec(fr, p, fingers, palm):
    return {"p": fr.p(p), "f": fr.d(fingers), "n": fr.d(palm)}


def body_pose(fr, J, feet, hands, spine, neck, head, curl, poles=None):
    """build a pose from a character-local description."""
    pose = {"hips": fr.p(J + HIP_OFF), "hipsR": fr.R, "spine": spine, "neck": neck, "head": head,
            "curl": curl, "toeL": 0.0, "toeR": 0.0}
    for sd, sx in (("L", 1), ("R", -1)):
        fp, fpitch = feet[sd]
        pose["foot" + sd] = (fr.p(fp), fr.R @ Rx(fpitch))
        pose["hand" + sd] = hand_spec(fr, *hands[sd])
        kn, el = (poles or {}).get(sd, (loc(sx * 0.16, 1.3, 0.6), loc(sx * 0.75, -0.8, 1.2)))
        pose["knee" + sd], pose["elbow" + sd] = fr.p(kn), fr.p(el)
    return pose


def blend(a, b, t):
    out = {}
    for k in a:
        x, y = a[k], b[k]
        if k == "hipsR":
            out[k] = x.to_quaternion().slerp(y.to_quaternion(), t).to_matrix()
        elif k.startswith("foot"):
            out[k] = (x[0].lerp(y[0], t), x[1].to_quaternion().slerp(y[1].to_quaternion(), t).to_matrix())
        elif k.startswith("hand"):
            out[k] = {"p": x["p"].lerp(y["p"], t), "f": x["f"].lerp(y["f"], t).normalized(),
                      "n": x["n"].lerp(y["n"], t).normalized()}
        elif isinstance(x, Vector):
            out[k] = x.lerp(y, t)
        elif isinstance(x, tuple):
            out[k] = tuple(lerp(i, j, t) for i, j in zip(x, y))
        else:
            out[k] = lerp(x, y, t)
    return out


# ---------------------------------------------------------------- landing pose
def landing_pose(fr, Jz, spine, breathe=0.0):
    hands = {"R": (loc(-0.155, 0.385, 0.665), loc(0.15, 0.85, -0.45), loc(0.1, -0.3, -1)),
             "L": (loc(-0.045, 0.385, 0.700), loc(-0.45, 0.80, -0.35), loc(0.0, -0.3, -1))}
    feet = {"R": (loc(-0.12, 0.47, 0.127), 0.0), "L": (loc(0.13, -0.53, 0.212), 48.0)}
    poles = {"R": (loc(-0.16, 1.4, 1.0), loc(-1.0, -0.4, 0.8)),
             "L": (loc(0.14, 0.7, -0.7), loc(1.0, 0.0, 0.45))}
    pose = body_pose(fr, loc(0, 0, Jz), feet, hands, (spine + breathe, -4.0, 0.0),
                     (-18.0, 0.0), (-19.0 - breathe, 0.0), 22.0, poles)
    pose["toeL"] = -48.0          # ball of the rear foot flat on the ground
    return pose


def descent_drop(f):
    t = clamp((IMPACT - f) / (IMPACT - 1))
    return Vector((0, 0, 6.2 * t ** 1.35)) + Vector((-0.15, 0.55, 0)) * t


def air_pose(f):
    fr = Frame(O + descent_drop(f), PSI_LAND, 9.0 * (1 - sm(8, IMPACT, f)))
    return body_pose(fr, loc(0, 0, 1.0),
                     {"R": (loc(-0.13, 0.14, 0.36), 12.0), "L": (loc(0.14, -0.22, 0.24), 48.0)},
                     {"R": (loc(-0.64, 0.06, 1.17), loc(-0.6, 0.15, -0.8), loc(0, 0, -1)),
                      "L": (loc(0.64, 0.02, 1.20), loc(0.6, 0.10, -0.8), loc(0, 0, -1))},
                     (8.0, 0.0, 0.0), (6.0, 0.0), (6.0, 0.0), 8.0)


def descent_pose(f):
    drop = descent_drop(f)
    s = sm(8, IMPACT, f)
    air = air_pose(f)
    land = landing_pose(Frame(O + drop, PSI_LAND), 0.60, 28.0)
    pose = blend(air, land, s)
    hands_blend(pose, air, land, f)
    return pose


def hands_blend(pose, air, land, f):
    """one continuous curve takes the hands from the flight brace onto the knee."""
    w = sm(10, 22, f)
    for sd in "LR":
        pose["hand" + sd] = blend({"hand": air["hand" + sd]}, {"hand": land["hand" + sd]}, w)["hand"]
        # keep the path outside the armor on the way in
        sx = 1 if sd == "L" else -1
        pose["hand" + sd]["p"] += Rz(PSI_LAND) @ loc(sx * 0.12, 0.08, 0.06) * math.sin(math.pi * w)


def walk_arm(fr, sd, f):
    sx = 1 if sd == "L" else -1
    pl = (foot_state("L", f)[0] - foot_state("R", f)[0]).dot(WDIR)
    pl = sum((foot_state("L", f - k)[0] - foot_state("R", f - k)[0]).dot(WDIR) for k in range(-2, 4)) / 6
    swing = -sx * clamp(pl * 0.36, -0.2, 0.2) * sm(48, 62, f) * (1 - sm(106, 118, f))
    p = loc(sx * 0.345, 0.02 + swing, 1.065 + 0.9 * swing * swing)
    return (p, loc(sx * 0.08, 0.15 + swing * 1.2, -1), loc(-sx, 0.1, 0))


def upright_pose(f):
    """standing / walking / talking / looking."""
    J = pelvis_walk(f)
    J.z = Z_SMOOTH(f)
    psi = curve(f, [(40, PSI_LAND), (60, PSI_W), (N, PSI_W)])
    fr = Frame((J.x, J.y, 0), psi)
    Jl = loc(0, 0, J.z)
    swing = (foot_state("L", f)[0] - foot_state("R", f)[0]).dot(WDIR)
    look = curve(f, [(70, 0.0), (80, -40.0), (85, -38.0), (94, 32.0), (98, 30.0), (107, 0.0)])
    spine = (5.0, -swing * 7.0 + look * 0.14, 0.0)
    pose = {"hips": J + Vector((0, 0, HIP_OFF.z)), "hipsR": Rz(psi + swing * 6.0),
            "spine": spine, "neck": (-2.0, look * 0.40), "curl": 28.0, "toeL": 0.0, "toeR": 0.0,
            "head": (-2.0 + 0.06 * abs(look), look * 0.55)}
    for sd, sx in (("L", 1), ("R", -1)):
        p, fpsi, pitch, _ = foot_state(sd, f)
        pose["foot" + sd] = (p, Rz(fpsi) @ Rx(pitch))
        pose["toe" + sd] = -max(pitch, 0.0) * (1 - sm(0.14, 0.24, p.z) if pitch < 40 else 1.0)
        fwd = Rz(fpsi) @ Vector((0, -1, 0))
        side = Rz(fpsi) @ Vector((sx, 0, 0))
        pose["knee" + sd] = p + fwd * 1.3 + side * 0.06 + Vector((0, 0, 0.45))
        hp = walk_arm(fr, sd, f)
        pole = loc(sx * 0.6, -0.9, 1.2)
        if sd == "R":            # hand to the helmet's ear: internal comms
            w = sm(64, 75, f) * (1 - sm(101, 113, f))
            if w > 0:
                ear = (loc(-0.272, 0.105, 1.665), loc(0.62, -0.42, 0.66), loc(1, -0.1, 0.0))
                mid = loc(-0.52, 0.22, 1.33)
                a, b = hp[0], ear[0]
                q = a * (1 - w) ** 2 + mid * 2 * w * (1 - w) + b * w * w
                hp = (q, hp[1].lerp(ear[1], w), hp[2].lerp(ear[2], w))
                pole = pole.lerp(loc(-1.1, 0.35, 1.15), w)
        pose["hand" + sd] = hand_spec(fr, *hp)
        pose["elbow" + sd] = fr.p(pole)
    return pose


def stance_frame():
    pl, pr = foot_state("L", LIFTOFF)[0], foot_state("R", LIFTOFF)[0]
    c = (pl + pr) / 2
    return Vector((c.x, c.y, 0))


def flight_local(fr, Jz, f, power):
    """arms-down thruster stance; 'power' 0..1 goes from braced stance to full flight."""
    feet = {}
    for sd, sx in (("L", 1), ("R", -1)):
        feet[sd] = (lerp(loc(sx * 0.155, 0.0, 0.127), loc(sx * 0.11, -0.06, 0.12), power),
                    62.0 * power)
    hands = {sd: (lerp(loc(sx * 0.46, 0.05, 1.04), loc(sx * 0.40, -0.10, 1.05), power),
                  loc(sx * 0.35, -0.1, -1), loc(-sx * 0.25, -0.35 - power * 0.3, -0.7))
             for sd, sx in (("L", 1), ("R", -1))}
    return body_pose(fr, loc(0, 0, Jz), feet, hands, (lerp(9.0, -5.0, power), 0.0, 0.0),
                     (lerp(4.0, -9.0, power), 0.0), (lerp(3.0, -14.0, power), 0.0),
                     lerp(14.0, 6.0, power))


def takeoff_path(f):
    keys = [(LIFTOFF - 1, (0, 0, 0)), (129, (0.0, 0.02, 0.16)), (132, (0.02, 0.12, 0.75)),
            (135, (0.10, 0.45, 1.75)), (138, (0.30, 1.15, 3.0)), (142, (0.85, 3.2, 4.8)),
            (146, (2.0, 7.0, 6.8)), (152, (4.6, 15.5, 10.2)), (156, (6.8, 23.0, 12.8))]
    pts = [(k, Vector(v)) for k, v in keys]
    if f <= pts[0][0]:
        return Vector()
    for i in range(len(pts) - 1):
        (a, pa), (b, pb) = pts[i], pts[i + 1]
        if f <= b:   # Catmull-Rom (non-uniform)
            m0 = (pb - pts[max(i - 1, 0)][1]) / (b - pts[max(i - 1, 0)][0]) * (b - a) if i else Vector()
            j = min(i + 2, len(pts) - 1)
            m1 = (pts[j][1] - pa) / (pts[j][0] - a) * (b - a)
            t = (f - a) / (b - a)
            return ((2 * t ** 3 - 3 * t * t + 1) * pa + (t ** 3 - 2 * t * t + t) * m0
                    + (-2 * t ** 3 + 3 * t * t) * pb + (t ** 3 - t * t) * m1)
    return pts[-1][1]


def pose_at(f):
    if f < IMPACT:
        return descent_pose(f)
    if f <= 40:
        Jz = curve(f, [(17, 0.60), (20, 0.515), (26, 0.55), (37, 0.55), (40, 0.57)])
        sp = curve(f, [(17, 28.0), (20, 45.0), (26, 38.0), (40, 39.0)])
        br = 1.2 * math.sin((f - 24) * 0.28) * sm(24, 28, f)
        pose = landing_pose(LAND, Jz, sp, br)
        if f < 22:
            hands_blend(pose, air_pose(f), pose, f)
        if f <= 36:
            return pose
    if f <= 60:                                   # get up: land pose -> walking
        land = landing_pose(LAND, curve(f, [(36, 0.55), (40, 0.57)]), 39.0)
        up = upright_pose(f)
        rise = sm(39, 58, f)
        out = blend(land, up, rise)
        for k in ("spine", "neck", "head"):
            out[k] = blend({"v": land[k]}, {"v": up[k]}, sm(40, 57, f))["v"]
        hw = sm(36, 50, f)                         # hands leave the knee first
        for sd, sx in (("L", 1), ("R", -1)):
            h = blend({"hand": land["hand" + sd]}, {"hand": up["hand" + sd]}, hw)["hand"]
            h["p"] = h["p"] + Rz(PSI_LAND) @ loc(sx * 0.17, 0.05, 0.08) * math.sin(math.pi * hw)
            out["hand" + sd] = h
        # feet follow the foot planner from the moment the rise starts
        if f >= 42:
            for sd in "LR":
                out["foot" + sd] = up["foot" + sd]
                out["toe" + sd] = up["toe" + sd]
                out["knee" + sd] = land["knee" + sd].lerp(up["knee" + sd], sm(42, 54, f))
        return out
    if f <= 111:
        return upright_pose(f)
    fr = Frame(stance_frame(), PSI_W)
    if f < LIFTOFF:
        Jz = curve(f, [(112, 0.99), (122, 0.855), (125, 0.93), (126, 1.0)])
        brace = flight_local(fr, Jz, f, 0.0)
        u = upright_pose(f)
        t = sm(111, 122, f)
        out = blend(u, brace, t)
        out["footL"], out["footR"] = u["footL"], u["footR"]    # stay planted
        out["toeL"], out["toeR"] = u["toeL"], u["toeR"]
        out["kneeL"], out["kneeR"] = u["kneeL"], u["kneeR"]
        return out
    off = takeoff_path(f)
    psi = curve(f, [(128, PSI_W), (148, 152.0)])
    pitch = curve(f, [(128, 0.0), (137, 12.0), (146, 48.0), (152, 62.0)])
    fr = Frame(stance_frame() + off, psi, pitch)
    pose = flight_local(fr, 1.0, f, sm(LIFTOFF, 136, f))
    if f < 130:                       # feet leave the ground without popping
        g = upright_pose(LIFTOFF - 1)
        for sd in "LR":
            p, R = pose["foot" + sd]
            gp, gR = g["foot" + sd]
            u = sm(LIFTOFF, 130, f)
            pose["foot" + sd] = ((gp + off).lerp(p, u), gR.to_quaternion().slerp(R.to_quaternion(), u).to_matrix())
    return pose


# ---------------------------------------------------------------- keying
def rest_hand_frames(arm):
    out = {}
    b = arm.data.bones
    for side, sd in (("Left", "L"), ("Right", "R")):
        h = b[M + side + "Hand"].head_local
        f0 = (b[M + side + "HandMiddle1"].head_local - h).normalized()
        across = b[M + side + "HandIndex1"].head_local - b[M + side + "HandPinky1"].head_local
        n0 = f0.cross(across).normalized()
        if (n0.x > 0) == (sd == "L"):
            n0 = -n0
        out[sd] = (f0, n0)
    return out


def apply_pose(arm, pose, rest, prev):
    bones = arm.data.bones

    def rest_m(n):
        return bones[n].matrix_local

    def put(name, pos, R, f_loc=True, f_rot=True):
        pb = arm.pose.bones[name]
        r = rest_m(name)
        des = Matrix.Translation(pos) @ (R @ r.to_3x3()).to_4x4()
        basis = r.inverted() @ des       # parent chain (CTRL_root) is identity
        if f_loc:
            pb.location = basis.to_translation()
        if f_rot:
            q = basis.to_quaternion()
            if name in prev:
                q.make_compatible(prev[name])
            prev[name] = q
            pb.rotation_quaternion = q

    def local_rot(name, D):
        r = rest_m(name).to_3x3()
        q = (r.inverted() @ D @ r).to_quaternion()
        if name in prev:
            q.make_compatible(prev[name])
        prev[name] = q
        arm.pose.bones[name].rotation_quaternion = q

    I = Matrix.Identity(3)
    put(M + "Hips", pose["hips"], pose["hipsR"])
    sp, sy, sr = pose["spine"]
    for n, w in (("Spine", 0.36), ("Spine1", 0.34), ("Spine2", 0.30)):
        local_rot(M + n, Rz(sy * w) @ Rx(sp * w))
    for n, key in (("Neck", "neck"), ("Head", "head")):
        local_rot(M + n, Rz(pose[key][1]) @ Rx(pose[key][0]))
    for side, sd in (("Left", "L"), ("Right", "R")):
        put("CTRL_foot." + sd, *pose["foot" + sd])
        # toe bone follows the foot control, so counter-rotate in the foot's frame
        local_rot(M + side + "ToeBase", Rx(pose["toe" + sd]))
        h = pose["hand" + sd]
        put("CTRL_hand." + sd, h["p"], hand_R(h["f"], h["n"], sd, rest))
        put("CTRL_knee." + sd, pose["knee" + sd], I, True, False)
        put("CTRL_elbow." + sd, pose["elbow" + sd], I, True, False)
        f0, n0 = rest[sd]
        axis = f0.cross(n0).normalized()          # rotating fingers toward the palm
        for fn in ("Index", "Middle", "Ring", "Pinky", "Thumb"):
            for j in (1, 2, 3):
                amt = pose["curl"] * (0.35 if fn == "Thumb" else 1.0) * (1.1 if j > 1 else 0.7)
                local_rot(f"{M}{side}Hand{fn}{j}", Matrix.Rotation(math.radians(amt), 3, axis))


def keyed_bones():
    out = [(M + "Hips", ("location", "rotation_quaternion"))]
    out += [(M + n, ("rotation_quaternion",)) for n in ("Spine", "Spine1", "Spine2", "Neck", "Head")]
    for side, sd in (("Left", "L"), ("Right", "R")):
        out += [(M + side + "ToeBase", ("rotation_quaternion",))]
        out += [("CTRL_foot." + sd, ("location", "rotation_quaternion")),
                ("CTRL_hand." + sd, ("location", "rotation_quaternion")),
                ("CTRL_knee." + sd, ("location",)), ("CTRL_elbow." + sd, ("location",))]
        out += [(f"{M}{side}Hand{fn}{j}", ("rotation_quaternion",))
                for fn in ("Index", "Middle", "Ring", "Pinky", "Thumb") for j in (1, 2, 3)]
    return out


def animate(arm):
    rest = rest_hand_frames(arm)
    prev = {}
    ad = arm.animation_data_create()
    actions = []
    for name, a, b in PHASES:
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        ad.action = act
        # one extra frame each side so motion blur / sub-frames stay continuous
        for f in range(max(1, a), min(N, b) + 1):
            apply_pose(arm, pose_at(f), rest, prev)
            for bn, paths in keyed_bones():
                for dp in paths:
                    arm.pose.bones[bn].keyframe_insert(dp, frame=f, group=bn)
        actions.append((name, a, b, act, ad.action_slot))
    ad.action = None
    track = ad.nla_tracks.new()
    track.name = "Performance"
    for name, a, b, act, slot in actions:
        st = track.strips.new(name, a, act)
        if slot:
            st.action_slot = slot
        st.action_frame_start, st.action_frame_end = a, b
        st.frame_end = b
        st.extrapolation = "HOLD_FORWARD"
        st.blend_type = "REPLACE"
    sc = bpy.context.scene
    for f, n in MARKERS:
        sc.timeline_markers.new(n, frame=f)
