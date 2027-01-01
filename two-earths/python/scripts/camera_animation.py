"""One continuous camera and the planetary gap, baked to keyframes on every frame.
The view axis is +Y the whole time; the 90-degree horizontal->vertical change is a physical,
quaternion-keyed roll while travelling forward (and its reverse on the way out)."""
import bpy, json, os
import numpy as np
from mathutils import Matrix, Vector, Quaternion, Euler
from config import *
from terrain_generation import smooth
from mountain_landscapes import hang_B

FAR = 84000.0
G_REF, G_SPACE = 9.0, 6000.0

def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * t * (t * (t * 6 - 15) + 10)

def lerp(a, b, t):
    return a + (b - a) * t

def seg(f, a, b):
    return (f - a) / (b - a)

def pchip(xs, ys, x):
    """Monotone cubic (no overshoot, continuous velocity)."""
    xs, ys = np.array(xs, float), np.array(ys, float)
    h, s = np.diff(xs), np.diff(ys) / np.diff(xs)
    m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        if s[i - 1] * s[i] > 0:
            m[i] = 2 / (1 / s[i - 1] + 1 / s[i])
    m[0] = s[0] * 0.5
    i = int(min(max(np.searchsorted(xs, x) - 1, 0), len(xs) - 2))
    t = (x - xs[i]) / h[i]
    return float((2*t**3 - 3*t*t + 1) * ys[i] + (t**3 - 2*t*t + t) * h[i] * m[i]
                 + (-2*t**3 + 3*t*t) * ys[i+1] + (t**3 - t*t) * h[i] * m[i+1])

def bez(p, t):
    p = [np.array(v) for v in p]
    u = 1 - t
    return u ** 3 * p[0] + 3 * u * u * t * p[1] + 3 * u * t * t * p[2] + t ** 3 * p[3]

class Rig:
    def __init__(self, ledge_z, ledge_y):
        self.tip_hang = float(hang_B(np.array([LEDGE_X]), np.array([LEDGE_D - HCAM_DIST + TIP_DIST]), False)[0])
        meta = json.load(open(os.path.join(GEN, "human_card.json")))
        tops = np.array([f["top"] for f in meta["frames"]], float)
        tops = np.clip(tops, 20, np.percentile(tops, 90))      # ignore matte dropouts
        k = np.hanning(11); k /= k.sum()
        self.tops = np.convolve(np.pad(tops, 5, "edge"), k, "valid")
        self.ledge_z = ledge_z
        self.hcam = np.array([LEDGE_X, ledge_y - HCAM_DIST, ledge_z + HCAM_UP])
        self.creep_end = np.array([0.0, 0.6, 1.72])
        self.path = [self.creep_end, (0.35, 2.4, 2.75), (LEDGE_X - 0.05, LEDGE_D - 1.2, ledge_z + 0.22), self.hcam]

    def gap_hands(self, f):
        i = int(min(max(f - SHOT["human"], 0), len(self.tops) - 1))
        hand_z = self.ledge_z + (CARD_CONTACT - self.tops[i]) / 1280 * CARD_H
        elev = (hand_z - self.hcam[2]) / HCAM_DIST
        drop = TIP_DIST ** 2 / (2 * R)
        return float(self.hcam[2] + elev * TIP_DIST + self.tip_hang + drop - 0.032)

    def push(self, t):
        """0 = end of creep, 1 = locked live-action position. Logarithmic approach to the ledge."""
        e = ease(t)
        dist_k = 1 - (np.exp(-5.2 * e) - np.exp(-5.2)) / (1 - np.exp(-5.2))
        s = lerp(e, dist_k, 0.75)
        return bez(self.path, s)

    def space_leg(self, u, gap_end):
        """u 0 = deep space, 1 = at the reference viewpoint."""
        # distance-to-contact keys (frame fraction, km), interpolated smoothly in log space
        us = [0.0, 0.22, 0.42, 0.58, 0.72, 0.86, 1.0]
        ds = [FAR, 70000, 50000, 14000, 1200, 45, 0.0]
        d = float(np.exp(pchip(us, np.log(np.array(ds) + 2), u)) - 2)
        gap = gap_end + (G_SPACE - gap_end) * (d / FAR) ** 0.7
        roll = np.radians(90) * float(smooth(np.log(d + 1), np.log(600), np.log(46000)))
        k = float(smooth(np.log(d + 1), 0, np.log(700)))
        z = lerp(CAM0[2], gap / 2, k)
        return d, gap, roll, z, k

    def state(self, f):
        S = SHOT
        g_h0 = self.gap_hands(S["human"])
        st = dict(roll=0.0, lens=REF_LENS, shift=REF_SHIFT, near=1.0, atmo=1.0, dof=False)
        if f <= S["arrive"]:
            u = seg(f, S["space"], S["arrive"])
            d, gap, roll, z, k = self.space_leg(u, G_REF)
            pos = np.array([0.0, -d, z])
            st.update(roll=roll, lens=lerp(REF_LENS, 45, k), shift=lerp(REF_SHIFT, 0, k))
        elif f <= S["push"]:
            t = ease(seg(f, S["arrive"], S["push"]))
            pos = np.array(CAM0) + (self.creep_end - np.array(CAM0)) * t
            gap = lerp(G_REF, 6.4, ease(seg(f, S["arrive"] + 40, S["push"])))
        elif f < S["human"]:
            t = seg(f, S["push"], S["human"] - 1)
            pos = self.push(t)
            gap = lerp(6.4, g_h0, ease(t))
            st.update(lens=lerp(REF_LENS, HUMAN_LENS, ease(t)), shift=lerp(REF_SHIFT, 0.073, ease(t)),
                      dof=t > 0.9)
        elif f < S["pull"]:
            pos, gap = self.hcam, self.gap_hands(f)
            st.update(lens=HUMAN_LENS, shift=0.073, dof=True)
        elif f <= S["space_back"]:
            # retrace: ledge -> valley viewpoint -> orbit, one continuous ease
            v = ease(seg(f, S["pull"], S["space_back"]))
            hold = self.gap_hands(min(f, S["human"] + 175))
            split = 0.36
            if v < split:
                t = 1 - v / split
                pos = self.push(t)
                gap = lerp(3.6, hold, smooth(t, 0.4, 1.0))
                st.update(lens=lerp(REF_LENS, HUMAN_LENS, ease(t)), shift=lerp(REF_SHIFT, 0.073, ease(t)))
            else:
                w = (v - split) / (1 - split)
                d = float(np.exp(lerp(np.log(2.0), np.log(FAR + 2), w)) - 2)
                gap = lerp(3.6, 2.5, w)
                roll = np.radians(90) * float(smooth(np.log(d + 1), np.log(600), np.log(46000)))
                k = float(smooth(np.log(d + 1), 0, np.log(700)))
                y = lerp(self.creep_end[1], 0, min(w * 6, 1)) - d
                pos = np.array([0.0, y, lerp(self.creep_end[2], gap / 2, k)])
                st.update(roll=roll, lens=lerp(REF_LENS, 45, k), shift=lerp(REF_SHIFT, 0, k))
        else:
            gap = lerp(2.5, 0.0, ease(seg(f, S["space_back"], S["impact"])))
            if f > S["impact"]:
                gap = -2600.0 * (1 - np.exp(-(f - S["impact"]) / 110.0))
            orbit = ease(seg(f, S["impact"] - 30, FRAME_END))
            d = lerp(FAR, 76000.0, orbit)
            pos = np.array([0.0, -d, gap / 2])
            st.update(roll=np.radians(90) - np.radians(14) * orbit, lens=45, shift=0.0)
        dist = abs(min(pos[1], 0.0))
        st["near"] = float(1 - smooth(np.log(dist + 1), np.log(18), np.log(260)))
        st["atmo"] = float(1 - smooth(np.log(dist + 1), np.log(20), np.log(700)))
        st.update(pos=pos, gap=float(gap))
        return st

def shake(f):
    """Camera shake as small rotations (visible at any distance) and, in the live shot, handheld sway.
    Impact: decaying 0.25-degree rattle starting just before contact. Live shot: ~0.02 deg, 1 cm drift."""
    t = f - SHOT["impact"]
    env = np.exp(-max(t + 6, 0) / 26.0) * (1.0 if t >= -6 else 0.0)
    rot = np.array([np.sin(f * 1.31) + 0.5 * np.sin(f * 2.9 + 1.0),
                    np.sin(f * 1.07 + 2.0) + 0.5 * np.sin(f * 3.1),
                    0.6 * np.sin(f * 0.83 + 4.0)]) * (0.0045 * env)
    live = 0.0 if not (SHOT["human"] <= f <= SHOT["human"] + 176) else 1.0
    rot += live * np.array([np.sin(f * 0.61), np.sin(f * 0.77 + 1.0), np.sin(f * 0.53 + 2.0)]) * 0.00035
    loc = live * np.array([np.sin(f * 0.47), np.sin(f * 0.59 + 2.0), np.sin(f * 0.41 + 1.0)]) * 0.00001
    return loc, rot

def quat(roll):
    base = Vector((0, 1, 0)).to_track_quat("-Z", "Y")
    # positive roll turns the camera's up vector to -X: lower world on the left, upper on the right
    return Quaternion((0, 1, 0), -roll) @ base

def build(scene, rig, planet_b, globals_tree):
    cam = bpy.data.cameras.new("cine_camera")
    cam.sensor_width, cam.sensor_fit = 36, "HORIZONTAL"
    cam.clip_start, cam.clip_end = 0.0004, 400000
    co = bpy.data.objects.new("CAMERA", cam)
    co.rotation_mode = "QUATERNION"
    scene.collection.objects.link(co)
    scene.camera = co
    prev = None
    track = []
    for f in range(1, FRAME_END + 1):
        s = rig.state(f)
        q = quat(s["roll"])
        if prev is not None:
            q.make_compatible(prev)
        prev = q.copy()
        loc, rot = shake(f)
        q = q @ Euler(tuple(float(v) for v in rot), "XYZ").to_quaternion()
        if prev is not None:
            q.make_compatible(prev)
        co.location, co.rotation_quaternion = Vector(s["pos"]) + Vector(loc), q
        cam.lens, cam.shift_y = s["lens"], s["shift"]
        co.keyframe_insert("location", frame=f)
        co.keyframe_insert("rotation_quaternion", frame=f)
        cam.keyframe_insert("lens", frame=f)
        cam.keyframe_insert("shift_y", frame=f)
        planet_b.location = (0, 0, s["gap"])
        planet_b.keyframe_insert("location", frame=f)
        for name, key in (("near_view", "near"), ("atmo", "atmo")):
            sock = globals_tree.nodes[name].outputs[0]
            sock.default_value = s[key]
            sock.keyframe_insert("default_value", frame=f)
        track.append([f, *[round(float(v), 5) for v in s["pos"]], round(s["gap"], 4),
                      round(float(np.degrees(s["roll"])), 3), round(s["lens"], 2)])
    cam.dof.use_dof = True
    cam.dof.focus_distance = HCAM_DIST
    for f, v in ((1, 1e7), (SHOT["human"] - 20, 1e7), (SHOT["human"], 2800.0), (SHOT["pull"], 2800.0), (SHOT["pull"] + 20, 1e7)):
        cam.dof.aperture_fstop = v
        cam.dof.keyframe_insert("aperture_fstop", frame=f)
    with open(os.path.join(ROOT, "camera_track.csv"), "w") as fh:
        fh.write("frame,x_km,y_km,z_km,gap_km,roll_deg,lens_mm\n")
        fh.writelines(",".join(map(str, r)) + "\n" for r in track)
    return co
