"""Fallback matting pass used when the RVM .onnx model cannot be fetched
(the sandbox proxy only allows github.com / pypi.org, and GitHub *release
assets* redirect to a blocked host).

Uses MediaPipe's selfie-segmentation instead (person model bundled inside the
mediapipe==0.10.21 wheel on PyPI):  pip install mediapipe==0.10.21 attrs "protobuf==4.25.8"
Alpha = model mask, sharpened, largest-component cleaned, holes filled, then a
temporal median.  Output format is identical to segmentation.py
(matte/m_####.png + matte/fgr/f_####.jpg + matte/source.json), so tracking.py
and rotoscoping.py run unchanged.  Re-run segmentation.py with the real RVM
model on a machine with internet access to replace these mattes.

If mediapipe is unavailable, set SEG_FALLBACK_GRABCUT=1 for a per-frame
GrabCut seeded with a central-body prior rectangle (lower quality).

Run with system Python:  python scripts/segmentation_fallback.py
"""
import json, os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def largest_solid(a):
    core = (a > 0.35).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(core)
    if n <= 1:
        return a
    big = (lab == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
    inv = (1 - big).astype(np.uint8)
    n2, lab2 = cv2.connectedComponents(inv)
    border = set(np.unique(np.concatenate([lab2[0], lab2[-1], lab2[:, 0], lab2[:, -1]])))
    filled = big.copy()
    for k in range(1, n2):
        if k not in border:
            filled[lab2 == k] = 1
    return a * cv2.dilate(filled, np.ones((5, 5), np.uint8)).astype(np.float32)


def grabcut_refine(bgr, alpha):
    """GrabCut seeded by the model mask (sure-FG core / sure-BG outside dilation),
    run at half resolution.  Removes model leakage (e.g. window behind the torso)."""
    h, w = bgr.shape[:2]
    small = cv2.resize(bgr, (w // 2, h // 2))
    a = cv2.resize(alpha, (w // 2, h // 2))
    core = cv2.erode((a > 0.72).astype(np.uint8), np.ones((5, 5), np.uint8))
    outer = cv2.dilate((a > 0.30).astype(np.uint8), np.ones((9, 9), np.uint8))
    mask = np.full(a.shape, cv2.GC_PR_BGD, np.uint8)
    mask[a > 0.45] = cv2.GC_PR_FGD
    mask[outer == 0] = cv2.GC_BGD
    mask[core == 1] = cv2.GC_FGD
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(small, mask, None, bgd, fgd, 4, cv2.GC_INIT_WITH_MASK)
    out = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 1.0, 0.0).astype(np.float32)
    return cv2.resize(out, (w, h))


def pose_silhouette(landmarks, w, h):
    """Tight person silhouette from skeleton capsules (generous radii).
    Intersecting this with the segmentation mask removes model leakage such
    as the window panel behind the torso.  Returns None if pose is unusable."""
    lm = landmarks.landmark
    P = {i: np.array([lm[i].x * w, lm[i].y * h]) for i in range(33)}
    vis = {i: lm[i].visibility for i in (11, 12, 23, 24)}
    if min(vis.values()) < 0.25:
        return None
    u = np.linalg.norm(P[11] - P[12])                    # shoulder width, px
    if u < 12:
        u = np.linalg.norm(P[23] - P[24]) * 1.4
    if u < 12:
        return None
    canvas = np.zeros((h, w), np.float32)

    def limb(a, b, r):
        cv2.line(canvas, tuple(np.int32(a)), tuple(np.int32(b)), 1.0, int(max(3, 2 * r)), cv2.LINE_AA)

    def dot(c, r):
        cv2.circle(canvas, tuple(np.int32(c)), int(max(2, r)), 1.0, -1, cv2.LINE_AA)

    torso = np.array([P[11], P[12], P[24], P[23]], np.int32)
    cv2.fillPoly(canvas, [torso], 1.0, cv2.LINE_AA)
    neck = (P[11] + P[12]) / 2
    head = (P[7] + P[8]) / 2 if lm[7].visibility > 0.3 and lm[8].visibility > 0.3 else P[0]
    limb(neck, head, 0.24 * u)
    dot(head, 0.46 * u)
    if lm[0].visibility > 0.3:
        dot(P[0], 0.40 * u)
    for s, e, wr, pinky, idx in ((11, 13, 15, 17, 19), (12, 14, 16, 18, 20)):
        limb(P[s], P[e], 0.21 * u)
        limb(P[e], P[wr], 0.17 * u)
        dot(P[wr], 0.19 * u)
        for j in (pinky, idx):
            if lm[j].visibility > 0.2:
                limb(P[wr], P[j], 0.12 * u)
    for hp, kn, an, ft in ((23, 25, 27, 31), (24, 26, 28, 32)):
        limb(P[hp], P[kn], 0.27 * u)
        limb(P[kn], P[an], 0.21 * u)
        limb(P[an], P[ft], 0.14 * u)
    k = max(3, int(u * 0.10)) | 1
    canvas = cv2.dilate(canvas, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    sil = np.clip(cv2.GaussianBlur(canvas, (0, 0), 2.0) * 1.2, 0, 1)
    # solid body core: the selfie mask drops kneeling trousers (it is trained on
    # upper-body framing), so the skeleton interior is trusted as foreground
    kc = max(3, int(u * 0.22)) | 1
    core = cv2.erode((sil > 0.6).astype(np.float32), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kc, kc)))
    return sil, core


def grabcut_alpha(bgr):
    h, w = bgr.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    mask[:] = cv2.GC_PR_BGD
    rect = (int(w * 0.30), int(h * 0.16), int(w * 0.42), int(h * 0.70))
    x, y, rw, rh = rect
    mask[y:y + rh, x:x + rw] = cv2.GC_PR_FGD
    mask[y + rh // 4:y + 3 * rh // 4, x + rw // 4:x + 3 * rw // 4] = cv2.GC_FGD
    mask[:int(h * 0.08), :] = cv2.GC_BGD
    mask[:, :int(w * 0.08)] = cv2.GC_BGD
    mask[:, int(w * 0.92):] = cv2.GC_BGD
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(bgr, mask, None, bgd, fgd, 4, cv2.GC_INIT_WITH_MASK)
    return np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 1.0, 0.0).astype(np.float32)


def main():
    out = os.path.join(ROOT, "assets/generated_assets/matte")
    os.makedirs(os.path.join(out, "fgr"), exist_ok=True)
    cap = cv2.VideoCapture(os.path.join(ROOT, "assets/original_footage.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    h, w = frames[0].shape[:2]
    print("frames", len(frames), w, h, "fps", fps)

    alphas = []
    if os.environ.get("SEG_FALLBACK_GRABCUT"):
        for i, f in enumerate(frames):
            a = grabcut_alpha(f)
            a = cv2.GaussianBlur(a, (0, 0), 1.2)
            alphas.append(largest_solid(a))
            if i % 40 == 0:
                print("grabcut", i, flush=True)
    else:
        import mediapipe as mp
        last_pose = None
        last_core = None
        with mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1) as seg, \
                mp.solutions.pose.Pose(static_image_mode=False, model_complexity=1,
                                       smooth_landmarks=True) as pose:
            for i, f in enumerate(frames):
                rgb = cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
                res = seg.process(rgb)
                a = res.segmentation_mask.astype(np.float32)
                a = np.clip(a * 1.5 - 0.25, 0, 1)          # sharpen soft model edges
                pres = pose.process(rgb)
                if pres.pose_landmarks is not None:
                    got = pose_silhouette(pres.pose_landmarks, w, h)
                    if got is not None:
                        last_pose, last_core = got
                if last_pose is not None:
                    # cut window/headboard leakage, but keep skeleton core solid
                    a = np.maximum(a * last_pose, last_core * 0.95)
                a = grabcut_refine(f, a)
                alphas.append(a)
                if i % 40 == 0:
                    print("matted", i, flush=True)
    for i, f in enumerate(frames):
        a = np.median(np.stack([alphas[max(i - 1, 0)], alphas[i], alphas[min(i + 1, len(frames) - 1)]]), axis=0)
        a = largest_solid(a)
        a = np.clip(cv2.GaussianBlur(a, (0, 0), 0.7), 0, 1)
        cv2.imwrite(os.path.join(out, f"fgr/f_{i:04d}.jpg"), f, [cv2.IMWRITE_JPEG_QUALITY, 97])
        cv2.imwrite(os.path.join(out, f"m_{i:04d}.png"), (a * 255).astype(np.uint8))
    json.dump({"fps": fps, "frames": len(frames), "width": w, "height": h},
              open(os.path.join(out, "source.json"), "w"))
    print("matted", len(frames), "frames at", fps)


if __name__ == "__main__":
    main()
