"""Technical QA of the saved .blend (no rendering).
    blender -b ../iron_man_vfx.blend --python verify_scene.py
Writes ../test/qa_report.txt"""
import os
import numpy as np
import bpy
from bpy_extras.object_utils import world_to_camera_view

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sc = bpy.context.scene
arm = bpy.data.objects["Armor_Rig"]
meshes = [o for o in sc.objects if o.name.startswith("Armor_") and o.type == "MESH"]
cam = sc.camera
D = np.load(os.path.join(ROOT, "assets", "tracking_data.npz"))
out = []


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    out.append(s)


log("Blender", bpy.app.version_string, "| frames", sc.frame_start, "-", sc.frame_end,
    "| fps", sc.render.fps, "| res", sc.render.resolution_x, "x", sc.render.resolution_y)

# 1. camera: reproject tracked ground points through the actual Blender camera
obs, X, g = D["observations"], D["points"], D["ground"]
errs = []
for f in range(5, 153, 10):
    sc.frame_set(f)
    rows = obs[(obs[:, 1].astype(int) == f - 1)]
    rows = rows[g[rows[:, 0].astype(int)]]
    from mathutils import Vector
    for tid, _, x, y in rows:
        p = world_to_camera_view(sc, cam, Vector(X[int(tid)].tolist()))
        errs.append(np.hypot(p.x * 1080 - x, (1 - p.y) * 1920 - y))
errs = np.array(errs)
log(f"Camera: ground-track reprojection through Blender camera: median {np.median(errs):.2f}px, "
    f"90th pct {np.percentile(errs, 90):.2f}px over {len(errs)} observations")

# 2. animation: IK error, foot sliding, penetration, pops
ball, joints, ik = {"L": {}, "R": {}}, {}, []
minz = []
names = ["Hips", "Head", "LeftHand", "RightHand", "LeftFoot", "RightFoot", "LeftLeg", "RightLeg"]
for f in range(1, 153):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    P = arm.evaluated_get(dg).pose.bones
    for s, n in (("L", "Left"), ("R", "Right")):
        ball[s][f] = np.array(P[f"mixamorig:{n}ToeBase"].head)
        for end, c in (("Hand", "hand"), ("Foot", "foot")):
            ik.append(((P[f"mixamorig:{n}{end}"].head - P[f"CTRL_{c}.{s}"].head).length, f))
    joints[f] = np.array([P["mixamorig:" + n].head for n in names])
    if f % 2 == 1 or f == 126:
        z = 99
        for o in meshes:
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            co = np.empty(len(me.vertices) * 3, np.float32)
            me.vertices.foreach_get("co", co)
            z = min(z, float(co[2::3].min()))
            ev.to_mesh_clear()
        minz.append((z, f))
log(f"IK: max effector error {max(ik)[0] * 100:.1f} cm (frame {max(ik)[1]})")
planted = {"L": [(20, 46), (61, 78), (91, 108), (117, 125)], "R": [(18, 63), (76, 93), (106, 125)]}
worst = 0
for s, spans in planted.items():
    for a, b in spans:
        pts = np.array([ball[s][f] for f in range(a, b + 1)])
        worst = max(worst, float(np.linalg.norm(pts - pts.mean(0), axis=1).max()))
log(f"Foot sliding: max drift of a planted ball-of-foot {worst * 100:.1f} cm")
log(f"Ground: lowest armor vertex {min(minz)[0] * 100:.1f} cm (frame {min(minz)[1]}; 0 = paving)")
vel = [(float(np.linalg.norm(joints[f] - joints[f - 1], axis=1).max()), f) for f in range(19, 126)]
log(f"Continuity (frames 19-125): fastest joint moves {max(vel)[0] * 100:.1f} cm/frame at frame {max(vel)[1]}")


def angle(a, b, c):
    u, v = a - b, c - b
    return np.degrees(np.arccos(u @ v / np.linalg.norm(u) / np.linalg.norm(v)))


sc.frame_set(28)
P = arm.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones
h = lambda n: np.array(P["mixamorig:" + n].head)
log(f"Landing pose f28: planted knee angle {angle(h('RightUpLeg'), h('RightLeg'), h('RightFoot')):.0f} deg, "
    f"down-knee height {h('LeftLeg')[2] * 100:.0f} cm (joint centre), hands to planted knee "
    f"{np.linalg.norm(h('LeftHandMiddle1') - h('RightLeg')) * 100:.0f}/"
    f"{np.linalg.norm(h('RightHandMiddle1') - h('RightLeg')) * 100:.0f} cm")
sc.frame_set(152)
p = arm.evaluated_get(bpy.context.evaluated_depsgraph_get()).pose.bones["mixamorig:Hips"].head
v = world_to_camera_view(sc, cam, p)
log(f"Departure f152: altitude {p.z:.1f} m, screen position ({v.x:.2f}, {v.y:.2f}), depth {v.z:.1f} m")

# 3. file integrity
missing = [i.name for i in bpy.data.images if i.source in {"FILE", "MOVIE"} and not i.packed_file]
log("Unpacked images:", missing or "none")
external = []
external += [f"image:{i.name}" for i in bpy.data.images if i.source in {"FILE", "MOVIE", "SEQUENCE"} and not i.packed_file]
external += [f"sound:{x.name}" for x in bpy.data.sounds if not x.packed_file]
external += [f"movieclip:{m.name}" for m in bpy.data.movieclips]
external += [f"text-file:{t.name}" for t in bpy.data.texts if t.filepath]
external += [f"library:{l.name}" for l in bpy.data.libraries]
log("External references:", external or "none")
if external:
    raise SystemExit("external references remain: " + ", ".join(external))
log("NLA strips:", [s.name for t in arm.animation_data.nla_tracks for s in t.strips])
log("Compositor:", sc.compositing_node_group.name if sc.compositing_node_group else None,
    "| nodes:", len(sc.compositing_node_group.nodes))
log("Objects:", len(sc.objects), "| armor vertices:", sum(len(o.data.vertices) for o in meshes))

# 4. plate fidelity of the QA frame (if rendered): a region without CG must match the footage
tf = os.path.join(ROOT, "test", "test_frame.png")
if os.path.exists(tf):
    import sys
    if os.environ.get("VFX_PYLIBS"):
        sys.path.append(os.environ["VFX_PYLIBS"])
    try:
        import cv2
        cap = cv2.VideoCapture(os.path.join(ROOT, "assets", "footage.mp4"))
        cap.set(cv2.CAP_PROP_POS_FRAMES, 26)
        a = cap.read()[1][1200:1920].astype(float)
        b = cv2.imread(tf)[1200:1920].astype(float)
        log(f"Plate fidelity (lower third, QA frame 27): mean abs difference {np.abs(a - b).mean():.2f}/255")
    except ImportError:
        pass
open(os.path.join(ROOT, "test", "qa_report.txt"), "w").write("\n".join(out) + "\n")
