"""Camera tracking / solve.  Run:  blender -b --python camera_tracking.py
Needs opencv-python-headless + scipy visible to Blender's Python (see requirements.txt).

1. KLT feature tracks over every frame (forward/backward verified).
2. Tracks are written into a Blender MovieClip and Blender's libmv solver is run.
3. A ground-plane constrained bundle adjustment (focal + 6DoF per frame) is run on the
   same tracks; this is the solve used by the scene, because feet must stay locked to z=0.
Output: assets/tracking_data.npz + assets/tracking_data.json
"""
import os, sys, json
if os.environ.get("VFX_PYLIBS"):
    sys.path.append(os.environ["VFX_PYLIBS"])
import bpy, cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO = os.path.join(ROOT, "assets", "footage.mp4")
W, H = 1080, 1920
CAM_HEIGHT = 1.50          # hand-held phone height (metres) -> fixes world scale
F0 = 1560.0                # initial focal (px) from tile vanishing points
REF = 100                  # reference frame (1-based)
VP1, VP2 = (2292.0, 408.0), (-882.0, 567.0)   # tile-grid vanishing points at REF
# lowest wall/gate base line (pixel y) per key frame: features below it are ground
HORIZ_F = [1, 5, 45, 57, 65, 77, 121, 137, 152]
HORIZ_Y = [700, 590, 570, 540, 660, 730, 730, 790, 840]


def read_video():
    cap = cv2.VideoCapture(VIDEO)
    out = []
    while True:
        ok, im = cap.read()
        if not ok:
            break
        out.append(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
    return out


def track(frames):
    N = len(frames)
    lk = dict(winSize=(25, 25), maxLevel=5,
              criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 0.01))
    tracks, active = [], []
    for i in range(N):
        if i > 0 and active:
            p0 = np.float32([tracks[t][i - 1] for t in active]).reshape(-1, 1, 2)
            p1, s1, _ = cv2.calcOpticalFlowPyrLK(frames[i - 1], frames[i], p0, None, **lk)
            pb, s2, _ = cv2.calcOpticalFlowPyrLK(frames[i], frames[i - 1], p1, None, **lk)
            err = np.linalg.norm((pb - p0).reshape(-1, 2), axis=1)
            keep = []
            for t, p, a, b, e in zip(active, p1.reshape(-1, 2), s1.ravel(), s2.ravel(), err):
                if a and b and e < 0.8 and 8 < p[0] < W - 8 and 8 < p[1] < H - 8:
                    tracks[t][i] = p
                    keep.append(t)
            active = keep
        if len(active) < 320:
            mask = np.full((H, W), 255, np.uint8)
            for t in active:
                x, y = tracks[t][i]
                cv2.circle(mask, (int(x), int(y)), 45, 0, -1)
            new = cv2.goodFeaturesToTrack(frames[i], 420 - len(active), 0.008, 40,
                                          mask=mask, blockSize=7)
            if new is not None:
                for p in new.reshape(-1, 2):
                    tracks.append({i: p})
                    active.append(len(tracks) - 1)
    return [t for t in tracks if len(t) >= 6]


def is_ground(frame1, p):
    x, y = p
    if y < np.interp(frame1, HORIZ_F, HORIZ_Y) + 25:
        return False
    if frame1 >= 68:    # raised cream ledge in the lower right is not ground level
        lim = 1920 - (x - 430) * (640 / 650.0)
        if x > 430 and y > lim:
            return False
    return True


def ref_rotation(f):
    """world->camera (OpenCV) rotation of the reference frame from the two tile VPs."""
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]])
    d1 = np.linalg.solve(K, [*VP1, 1]); d1 /= np.linalg.norm(d1)
    d2 = np.linalg.solve(K, [*VP2, 1]); d2 /= np.linalg.norm(d2)
    up = np.cross(d1, d2); up /= np.linalg.norm(up)
    if up[1] > 0:
        up = -up
    fwd = np.array([0, 0, 1.0]); fwd -= up * fwd.dot(up); fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    return np.column_stack([right, fwd, up])   # columns = world X,Y,Z in camera coords


def rodr(rv, X):
    th = np.linalg.norm(rv, axis=1)[:, None]
    k = rv / np.maximum(th, 1e-12)
    c, s = np.cos(th), np.sin(th)
    return X * c + np.cross(k, X) * s + k * np.sum(k * X, 1)[:, None] * (1 - c)


def solve(tracks, N):
    f = F0
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]])
    C0 = np.array([0, 0, CAM_HEIGHT])
    R = ref_rotation(f)
    poses = {REF - 1: (cv2.Rodrigues(R)[0].ravel(), -R @ C0)}
    ground = [sum(is_ground(i + 1, p) for i, p in t.items()) > 0.8 * len(t) for t in tracks]
    X = [None] * len(tracks)

    def intersect(i, p):
        rv, tv = poses[i]
        R = cv2.Rodrigues(rv)[0]
        d = R.T @ np.linalg.solve(K, [p[0], p[1], 1]); C = -R.T @ tv
        if d[2] > -0.04:
            return None
        P = C - d * C[2] / d[2]
        return P if np.linalg.norm(P[:2]) < 14 else None

    order = list(range(REF - 1, -1, -1)) + list(range(REF, N))
    for i in order:
        if i not in poses:
            prev = i + 1 if i < REF - 1 else i - 1
            ids = [j for j, t in enumerate(tracks) if ground[j] and i in t and X[j] is not None]
            obj = np.array([X[j] for j in ids]); img = np.array([tracks[j][i] for j in ids], float)
            rv, tv = [a.copy() for a in poses[prev]]
            if len(ids) < 8:   # motion blur: rotation-only step from all shared tracks
                both = [t for t in tracks if i in t and prev in t]
                Ki = np.linalg.inv(K)
                if len(both) < 3:   # nothing shared: keep previous pose, BA smoothing extrapolates
                    both, ids = [], []
                    poses[i] = (rv, tv)
                    print("no shared tracks at frame", i + 1)
                    continue
                a = np.array([Ki @ [*t[prev], 1] for t in both]); a /= np.linalg.norm(a, axis=1)[:, None]
                b = np.array([Ki @ [*t[i], 1] for t in both]); b /= np.linalg.norm(b, axis=1)[:, None]
                U, _, Vt = np.linalg.svd(b.T @ a)
                dR = U @ np.diag([1, 1, np.linalg.det(U @ Vt)]) @ Vt
                Rp = cv2.Rodrigues(rv)[0]; C = -Rp.T @ tv
                rv = cv2.Rodrigues(dR @ Rp)[0].ravel(); tv = -(dR @ Rp) @ C
                ids = []
            for it in range(3 if ids else 0):
                ok, rv, tv = cv2.solvePnP(obj, img, K, None, rv.reshape(3, 1), tv.reshape(3, 1), True,
                                          flags=cv2.SOLVEPNP_ITERATIVE)
                pr = cv2.projectPoints(obj, rv, tv, K, None)[0].reshape(-1, 2)
                e = np.linalg.norm(pr - img, axis=1)
                good = e < max(3.0, np.percentile(e, 75))
                if good.sum() < 8:
                    break
                obj, img = obj[good], img[good]
            poses[i] = (rv.ravel(), tv.ravel())
        for j, t in enumerate(tracks):
            if ground[j] and i in t and X[j] is None:
                X[j] = intersect(i, t[i])

    # non-ground points (wall, gate, trees): initialise 9 m down the first ray
    for j, t in enumerate(tracks):
        if X[j] is None:
            ground[j] = False
            i = min(t, key=lambda k: abs(k - (REF - 1)))
            rv, tv = poses[i]; R = cv2.Rodrigues(rv)[0]
            d = np.linalg.solve(K, [t[i][0], t[i][1], 1]); d /= np.linalg.norm(d)
            X[j] = -R.T @ tv + R.T @ d * 9.0
    X = np.array(X); ground = np.array(ground)
    ci, pi, uv = [], [], []
    for j, t in enumerate(tracks):
        for i, p in t.items():
            ci.append(i); pi.append(j); uv.append(p)
    ci, pi, uv = np.array(ci), np.array(pi), np.array(uv, float)
    P = np.array([np.r_[poses[i][0], poses[i][1]] for i in range(N)])
    use = np.ones(len(ci), bool)

    for rnd in range(3):
        nP = len(X)
        dim = np.where(ground, 2, 3)
        off = 1 + 6 * N + np.r_[0, np.cumsum(dim)[:-1]]
        ref_sm = P[REF - 1].copy()
        C_init = np.array([-cv2.Rodrigues(p[:3])[0].T @ p[3:] for p in P])
        x0 = np.r_[f, P.ravel(), np.concatenate([X[j][:dim[j]] for j in range(nP)])]
        c, p_, o = ci[use], pi[use], uv[use]
        zidx = off + 2
        X0 = X.copy()
        ng = np.where(~ground)[0]

        def fun(x):
            ff = x[0]; cam = x[1:1 + 6 * N].reshape(N, 6)
            Xw = np.zeros((nP, 3))
            Xw[:, 0] = x[off]; Xw[:, 1] = x[off + 1]
            Xw[ng, 2] = x[zidx[ng]]
            Xc = rodr(cam[c, :3], Xw[p_]) + cam[c, 3:]
            z = np.maximum(Xc[:, 2], 0.2)
            res = (ff * Xc[:, :2] / z[:, None] + [W / 2, H / 2] - o).ravel()
            # priors: reference pose/scale, focal, smooth hand motion, far-point depth
            C = -rodr(-cam[:, :3], cam[:, 3:])
            pri = [(cam[REF - 1] - ref_sm) * 2000.0,
                   [(ff - F0) * 0.15],
                   ((C[2:] - 2 * C[1:-1] + C[:-2]) * 250).ravel(),
                   ((C - C_init[REF - 1]) * 6.0).ravel(),
                   ((cam[2:, :3] - 2 * cam[1:-1, :3] + cam[:-2, :3]) * 60).ravel(),
                   ((Xw[ng] - X0[ng]) * 0.6).ravel()]
            return np.r_[res, np.concatenate(pri)]

        nres = len(fun(x0))
        S = lil_matrix((nres, len(x0)), dtype=np.int8)
        rows = np.arange(len(c))
        for k in range(2):
            S[2 * rows + k, 0] = 1
            for a in range(6):
                S[2 * rows + k, 1 + 6 * c + a] = 1
            for a in range(3):
                m = a < dim[p_]
                S[2 * rows[m] + k, off[p_[m]] + a] = 1
        r = 2 * len(c)
        S[r:r + 6, 1 + 6 * (REF - 1): 1 + 6 * REF] = 1; r += 6
        S[r, 0] = 1; r += 1
        for i in range(N - 2):
            S[r:r + 3, 1 + 6 * i: 1 + 6 * (i + 3)] = 1; r += 3
        for i in range(N):
            S[r:r + 3, 1 + 6 * i: 1 + 6 * (i + 1)] = 1; r += 3
        for i in range(N - 2):
            S[r:r + 3, 1 + 6 * i: 1 + 6 * (i + 3)] = 1; r += 3
        for j in ng:
            for a in range(3):
                S[r, off[j] + a] = 1; r += 1
        sol = least_squares(fun, x0, jac_sparsity=S, loss="soft_l1", f_scale=1.5,
                            x_scale="jac", max_nfev=40, ftol=1e-5, verbose=0)
        x = sol.x; f = x[0]; P = x[1:1 + 6 * N].reshape(N, 6).copy()
        for j in range(nP):
            X[j][:dim[j]] = x[off[j]: off[j] + dim[j]]
        res = fun(x)[:2 * len(c)].reshape(-1, 2)
        e = np.linalg.norm(res, axis=1)
        print(f"BA round {rnd}: f={f:.1f}px median={np.median(e):.2f}px "
              f"rms(inliers<4px)={np.sqrt(np.mean(e[e < 4] ** 2)):.2f}px inliers={np.mean(e < 4) * 100:.1f}%")
        full = np.zeros(len(ci)); full[use] = e
        # ground points that don't fit the plane are reclassified as free 3D
        for j in np.where(ground)[0]:
            m = (pi == j) & use
            if m.any() and np.median(full[m]) > 3.0:
                ground[j] = False
        use = use & (full < (8 if rnd == 0 else 4))
    full_res = e
    per_frame = [float(np.median(e[c == i])) if (c == i).any() else 0 for i in range(N)]
    return f, P, X, ground, full_res, per_frame


def blender_solve(tracks, N):
    """Put the tracks in Blender's tracking system and run libmv."""
    info = {"attempted": True}
    clip = bpy.data.movieclips.load(VIDEO)
    tr = clip.tracking
    cam = tr.camera
    cam.sensor_width = 36.0
    cam.focal_length_pixels = F0
    good = sorted(tracks, key=len, reverse=True)[:220]
    for n, t in enumerate(good):
        bt = tr.tracks.new(name=f"Ftr_{n:03d}", frame=min(t) + 1)
        for i, p in sorted(t.items()):
            m = bt.markers.insert_frame(i + 1)
            m.co = (p[0] / W, 1.0 - p[1] / H)
    tr.objects.active.keyframe_a, tr.objects.active.keyframe_b = 55, 100
    tr.settings.use_keyframe_selection = True
    tr.settings.use_tripod_solver = False
    try:
        win = bpy.context.window_manager.windows[0]
        area = max(win.screen.areas, key=lambda a: a.width * a.height)
        area.type = "CLIP_EDITOR"
        area.spaces.active.clip = clip
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=win, area=area, region=region):
            r = bpy.ops.clip.solve_camera()
        info.update(result=str(r), valid=bool(tr.reconstruction.is_valid),
                    average_error_px=float(tr.reconstruction.average_error),
                    cameras=len(tr.reconstruction.cameras))
    except Exception as ex:
        info.update(valid=False, error=str(ex))
    print("Blender libmv solve:", info)
    return info


def main():
    frames = read_video()
    N = len(frames)
    print("frames", N)
    tracks = track(frames)
    print("tracks", len(tracks))
    libmv = blender_solve(tracks, N)
    f, P, X, ground, res, per_frame = solve(tracks, N)
    Rs = np.array([cv2.Rodrigues(p[:3])[0] for p in P])
    C = np.array([-R.T @ p[3:] for R, p in zip(Rs, P)])
    tp = np.array([(j, i, p[0], p[1]) for j, t in enumerate(tracks) for i, p in t.items()], np.float32)
    np.savez_compressed(os.path.join(ROOT, "assets", "tracking_data.npz"),
                        f=f, R=Rs, C=C, points=X, ground=ground, observations=tp)
    with open(os.path.join(ROOT, "assets", "tracking_data.json"), "w") as fh:
        json.dump({"focal_px": float(f), "lens_mm_vertical36": float(f * 36 / H),
                   "resolution": [W, H], "fps": 30, "frames": N,
                   "camera_height_assumed_m": CAM_HEIGHT,
                   "tracks": len(tracks), "ground_tracks": int(ground.sum()),
                   "median_reprojection_px": float(np.median(res)),
                   "per_frame_median_px": per_frame, "blender_libmv": libmv,
                   "world_to_camera_opencv": [{"frame": i + 1, "R": Rs[i].tolist(),
                                               "position": C[i].tolist()} for i in range(N)]}, fh)
    for i in range(0, N, 8):
        fw = Rs[i].T @ [0, 0, 1]
        print(i + 1, "pos", C[i].round(2), "yaw", round(float(np.degrees(np.arctan2(fw[0], fw[1]))), 1),
              "pitch", round(float(np.degrees(np.arcsin(fw[2]))), 1), "err", round(per_frame[i], 2))


main()
