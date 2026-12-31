"""Turns assets/tracking_data.npz into: an animated Blender camera, the tracks inside a
MovieClip (visible in the Movie Clip Editor), a 3D point cloud, and holdout proxies for
the reconstructed environment."""
import os
import numpy as np
import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1080, 1920


def load():
    return np.load(os.path.join(ROOT, "assets", "tracking_data.npz"))


def build_camera(col):
    D = load()
    f = float(D["f"])
    cam = bpy.data.cameras.new("SolvedCamera")
    cam.sensor_fit = "VERTICAL"
    cam.sensor_height = 36.0
    cam.lens = f * 36.0 / H
    cam.clip_start, cam.clip_end = 0.05, 500
    o = bpy.data.objects.new("SolvedCamera", cam)
    col.objects.link(o)
    o.rotation_mode = "QUATERNION"
    flip = np.diag([1.0, -1.0, -1.0])
    prev = None
    for i, (R, C) in enumerate(zip(D["R"], D["C"])):
        q = Matrix((R.T @ flip).tolist()).to_quaternion()
        if prev:
            q.make_compatible(prev)
        prev = q
        o.location, o.rotation_quaternion = C, q
        o.keyframe_insert("location", frame=i + 1)
        o.keyframe_insert("rotation_quaternion", frame=i + 1)
    bpy.context.scene.camera = o
    return o


def build_clip(cam):
    """movie clip with the 2D tracks + background preview on the camera."""
    D = load()
    clip = bpy.data.movieclips.load(os.path.join(ROOT, "assets", "footage.mp4"))
    clip.name = "Footage_Tracked"
    clip.frame_start = 1
    tc = clip.tracking.camera
    tc.sensor_width = 36.0 * W / H
    tc.focal_length_pixels = float(D["f"])
    obs = D["observations"]
    ids, counts = np.unique(obs[:, 0].astype(int), return_counts=True)
    ground = D["ground"]
    for n, tid in enumerate(ids[np.argsort(-counts)][:300]):
        rows = obs[obs[:, 0].astype(int) == tid]
        t = clip.tracking.tracks.new(name=f"{'Ground' if ground[tid] else 'Env'}_{n:03d}",
                                     frame=int(rows[0, 1]) + 1)
        for _, i, x, y in rows:
            t.markers.insert_frame(int(i) + 1).co = (x / W, 1 - y / H)
    import plate_pack
    bg = cam.data.background_images.new()
    bg.source = "IMAGE"
    bg.image = plate_pack.load_plate_sequence("Plate_camera_bg")
    bg.image_user.frame_start = 1
    bg.image_user.frame_duration = plate_pack.N_FRAMES
    bg.image_user.use_auto_refresh = True
    bg.alpha = 1.0
    bg.display_depth = "BACK"
    cam.data.show_background_images = True
    bpy.context.scene.active_clip = clip
    return clip


def build_point_cloud(col):
    D = load()
    X, g = D["points"], D["ground"]
    for name, mask in (("TrackedPoints_Ground", g), ("TrackedPoints_Environment", ~g)):
        pts = X[mask]
        pts = pts[np.linalg.norm(pts, axis=1) < 30]
        me = bpy.data.meshes.new(name)
        me.from_pydata(pts.tolist(), [], [])
        o = bpy.data.objects.new(name, me)
        o.hide_render = True
        col.objects.link(o)


def unproject(D, frame, u, v, plane_point, plane_normal):
    f = float(D["f"])
    R, C = D["R"][frame - 1], D["C"][frame - 1]
    d = R.T @ np.array([(u - W / 2) / f, (v - H / 2) / f, 1.0])
    t = np.dot(np.array(plane_point) - C, plane_normal) / np.dot(d, plane_normal)
    return C + d * t


def environment_proxies(col):
    """Holdout geometry rebuilt from frame 101: boundary walls/gate and the raised ledge.
    They hide any CG that goes behind the real objects and never render themselves."""
    D = load()
    up = (0, 0, 1)
    mat = bpy.data.materials.new("Proxy_Viewport")
    mat.diffuse_color = (0.1, 0.6, 0.9, 0.3)

    def add(name, verts, faces):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(v) for v in verts], [], faces)
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        col.objects.link(o)
        o.is_holdout = True
        o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
        o.display_type = "WIRE"

    # wall base / top pixel pairs in frame 101 (left wall, pillar, gate leaves, right wall)
    spans = [("Wall_Left", [(0, 690, 532), (395, 650, 515)]),
             ("Pillar", [(395, 668, 440), (515, 660, 440)]),
             ("Gate", [(515, 655, 470), (875, 590, 470)])]
    for name, pts in spans:
        base = [unproject(D, 101, u, vb, (0, 0, 0), up) for u, vb, _ in pts]
        nrm = np.cross(base[1] - base[0], up)
        top = [unproject(D, 101, u, vt, base[i], nrm) for i, (u, _, vt) in enumerate(pts)]
        add(name, [base[0], base[1], top[1], top[0]], [(0, 1, 2, 3)])
    ledge = [(620, 1915), (940, 1425), (1079, 1395), (1079, 1915)]
    top = [unproject(D, 101, u, v, (0, 0, 0.16), up) for u, v in ledge]
    bot = [np.array([p[0], p[1], 0.0]) for p in top]
    add("Foreground_Ledge", top + bot, [(0, 1, 2, 3), (0, 4, 5, 1), (1, 5, 6, 2), (3, 7, 4, 0)])
