"""Matte refinement + live-action grade. Produces the RGBA card sequence used by Blender.

Timeline is 24 fps. Card frame i shows source time i/24 s (nearest source frame), so the
performance plays at its true speed: 0-6.0 s integrated shot, 6.0-7.33 s overlaps the pullback.
Only grading/edge work is applied: no pixel of the performer is generated or repainted.
"""
import json, os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "assets/generated_assets")
FPS, N = 24, 176

def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def refine(alpha, prev, nxt):
    # temporal median kills single-frame flicker, then tighten the soft halo
    a = np.median(np.stack([prev, alpha, nxt]), axis=0).astype(np.float32) / 255
    a = smooth(a, 0.3, 0.85)
    core = (a > 0.6).astype(np.uint8)
    cnt, lab, stats, _ = cv2.connectedComponentsWithStats(core)
    if cnt > 1:
        big = (lab == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
        a *= cv2.dilate(big, np.ones((7, 7), np.uint8))
    return a

def background_plate(frames, load):
    """Static camera: median of every pixel over the frames in which the matte says 'background'."""
    st = np.stack([frames[i] for i in range(0, len(frames), 3)]).astype(np.float32)[..., ::-1] / 255
    al = np.stack([cv2.dilate(load(i), np.ones((9, 9), np.uint8)) for i in range(0, len(frames), 3)])
    st[al > 12] = np.nan
    with np.errstate(all="ignore"):
        bg = np.nanmedian(st, axis=0)
    return bg.astype(np.float32)          # NaN where the wall was never uncovered

def remove_wall_shadow(a, src, bg):
    """His cast shadow on the room wall keeps the wall's colour, only darker: cut it out of the matte."""
    known = ~np.isnan(bg[..., 0])
    b = np.where(known[..., None], bg, 0)
    s1, s2 = cv2.GaussianBlur(src, (0, 0), 1.2), cv2.GaussianBlur(b, (0, 0), 1.2)
    l1, l2 = s1.sum(-1) + 1e-4, s2.sum(-1) + 1e-4
    chroma = np.abs(s1 / l1[..., None] - s2 / l2[..., None]).sum(-1)
    ratio = l1 / l2
    wall = known & (chroma < 0.04) & (ratio > 0.36) & (ratio < 1.1) & (l2 > 0.22)
    wall = cv2.morphologyEx(wall.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    soft = cv2.GaussianBlur(wall.astype(np.float32), (0, 0), 1.0)
    rows = np.where((a > 0.5).sum(1) > 2)[0]
    if len(rows):                   # trousers share the wall's colour, so only act above the waist
        f = (np.arange(a.shape[0]) - rows[0]) / max(rows[-1] - rows[0], 1)
        soft = soft * (1 - smooth(f, 0.46, 0.56))[:, None]
    return a * (1 - soft)

def garbage_matte(a, i):
    """Hand-drawn roto (360x640 coordinates) for card frames 1-29, where his wall shadow beside the
    torso fools the neural matte. Keyframed on the inner (body-side) edge."""
    if i >= 29:
        return a
    d = float(np.interp(i, [0, 6, 12, 18, 24, 28], [0, 3, 3, 6, 0, 0]))     # body drifts sideways
    left = [(100, 154), (150, 157), (180 + d, 172), (177 + d, 215), (172 + d, 262), (172 + d, 290), (100, 290)]
    right = [(345, 170), (302, 160), (284 + d * 0.3, 174), (281 + d * 0.3, 235), (287, 292), (294, 344), (345, 344)]
    m = np.zeros(a.shape, np.float32)
    for poly in (left, right):
        cv2.fillPoly(m, [np.int32(np.array(poly) * a.shape[1] / 360)], 1.0, cv2.LINE_AA)
    return a * (1 - cv2.GaussianBlur(m, (0, 0), 2.0))

def grade(rgb, a):
    """Indoor (dim, greenish) -> open-air daylight: warm sun from camera-left, cool sky fill."""
    lin = np.power(rgb, 2.2)
    lum = lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    lin = lum[..., None] + (lin - lum[..., None]) * 1.12
    lin = np.clip(lin, 0, None) * np.array([1.09, 0.93, 1.05], np.float32) * 3.0
    h, w = a.shape
    xs = np.where(a > 0.5)[1]
    cx, half = (xs.mean(), max(xs.std() * 2, 40)) if len(xs) else (w / 2, w / 4)
    # volume estimate from the matte: distance to the edge -> pseudo normals
    dist = cv2.distanceTransform((a > 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    hgt = cv2.GaussianBlur(np.sqrt(np.minimum(dist, 55)), (0, 0), 9)
    gx = cv2.Sobel(hgt, cv2.CV_32F, 1, 0, ksize=5) / 20
    gy = cv2.Sobel(hgt, cv2.CV_32F, 0, 1, ksize=5) / 20
    nx, ny = np.clip(-gx * 2.2, -1, 1), np.clip(-gy * 2.2, -1, 1)
    side = np.clip((cx - np.arange(w)[None, :]) / (2 * half), -0.5, 0.5)
    key = np.clip(-nx * 0.8 - ny * 0.35, 0, 1) + 0.45 * np.clip(side + 0.25, 0, 1)
    fill = np.clip(-ny, 0, 1)
    light = 0.90 + key[..., None] * np.array([0.52, 0.40, 0.27], np.float32) + fill[..., None] * np.array([0.08, 0.14, 0.26], np.float32)
    lin = lin * light
    out = np.power(lin / (1 + lin * 0.55), 1 / 2.2)
    ramp = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    out = out * (1.06 - 0.16 * ramp)
    # light wrap: bright sky bleeds slightly around the silhouette
    inner = np.clip((a - cv2.GaussianBlur(a, (0, 0), 3.5)) * 2.5, 0, 1)[..., None]
    out = out + inner * (np.array([0.62, 0.72, 0.84], np.float32) - out) * 0.22
    return np.clip(out * 0.965 + 0.022, 0, 1).astype(np.float32)

def main():
    info = json.load(open(os.path.join(GEN, "matte/source.json")))
    cap = cv2.VideoCapture(os.path.join(ROOT, "assets/original_footage.mp4"))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    load = lambda i: cv2.imread(os.path.join(GEN, f"matte/m_{min(max(i,0),len(frames)-1):04d}.png"), 0)
    out = os.path.join(GEN, "human_card")
    os.makedirs(out, exist_ok=True)
    meta = {"fps": FPS, "width": 720, "height": 1280, "frames": []}
    plate = background_plate(frames, load)
    for i in range(N):
        s = min(int(round(i / FPS * info["fps"])), len(frames) - 1)
        a = refine(load(s), load(s - 1), load(s + 1))
        src = frames[s][..., ::-1].astype(np.float32) / 255
        fg = cv2.imread(os.path.join(GEN, f"matte/fgr/f_{s:04d}.jpg"))[..., ::-1].astype(np.float32) / 255
        raw = load(s).astype(np.float32)[..., None] / 255
        t = smooth(raw, 0.9, 0.995)                 # original pixels inside, de-spilled colour on edges
        rgb = fg * (1 - t) + src * t
        rgb = cv2.resize(rgb, (720, 1280), interpolation=cv2.INTER_LANCZOS4)
        rgb = np.clip(rgb + 0.35 * (rgb - cv2.GaussianBlur(rgb, (0, 0), 1.6)), 0, 1)
        a = remove_wall_shadow(a, src, plate)
        n_, lab, stats, _ = cv2.connectedComponentsWithStats((a > 0.5).astype(np.uint8))
        if n_ > 1:
            big = (lab == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
            a = a * cv2.dilate(big, np.ones((5, 5), np.uint8))
        a = cv2.resize(a, (720, 1280), interpolation=cv2.INTER_CUBIC)
        a = np.clip(cv2.GaussianBlur(a, (0, 0), 0.8), 0, 1)
        a = garbage_matte(a, i)
        col = grade(rgb, a)
        rgba = np.dstack([col[..., ::-1], a])
        cv2.imwrite(os.path.join(out, f"h_{i+1:04d}.png"), (rgba * 255).astype(np.uint8))
        solid = a > 0.7
        rows = np.where(solid.sum(1) > 6)[0]
        meta["frames"].append({"source_frame": s, "top": int(rows[0]), "bottom": int(rows[-1])})
    json.dump(meta, open(os.path.join(GEN, "human_card.json"), "w"))
    print("cards", N, "top range", min(f["top"] for f in meta["frames"]), max(f["top"] for f in meta["frames"]),
          "bottom median", np.median([f["bottom"] for f in meta["frames"]]))

if __name__ == "__main__":
    main()
