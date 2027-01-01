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

def grade(rgb, a):
    """Indoor (dim, greenish) -> open-air daylight with sun from camera-left."""
    lin = np.power(rgb, 2.2)
    lin *= np.array([1.02, 0.95, 1.01])          # neutralise green room cast
    lin *= 2.5                                   # ~ +1.2 stops
    out = np.power(lin / (1 + lin * 0.25), 1 / 2.2)
    soft = cv2.GaussianBlur(a, (0, 0), 7)
    gx = cv2.Sobel(soft, cv2.CV_32F, 1, 0, ksize=5)
    gy = cv2.Sobel(soft, cv2.CV_32F, 0, 1, ksize=5)
    norm = np.sqrt(gx * gx + gy * gy) + 1e-5
    edge = np.clip((1 - soft) * 2.2, 0, 1) * a
    sun = np.clip(gx / norm, 0, 1) * edge         # left-facing edges: warm key
    sky = np.clip(gy / norm, 0, 1) * edge         # upward edges: cool light off the incoming Earth
    out += sun[..., None] * np.array([0.13, 0.11, 0.08]) + sky[..., None] * np.array([0.10, 0.17, 0.28])
    h = rgb.shape[0]
    ramp = np.linspace(0, 1, h)[:, None, None]
    out *= 1.08 - 0.22 * ramp                     # feet receive less skylight
    return np.clip(out * 0.94 + 0.03, 0, 1)       # lifted blacks = aerial perspective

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
    for i in range(N):
        s = min(int(round(i / FPS * info["fps"])), len(frames) - 1)
        a = refine(load(s), load(s - 1), load(s + 1))
        rgb = frames[s][..., ::-1].astype(np.float32) / 255
        rgb = cv2.resize(rgb, (720, 1280), interpolation=cv2.INTER_LANCZOS4)
        rgb = np.clip(rgb + 0.35 * (rgb - cv2.GaussianBlur(rgb, (0, 0), 1.6)), 0, 1)
        a = cv2.resize(a, (720, 1280), interpolation=cv2.INTER_CUBIC)
        a = np.clip(cv2.GaussianBlur(a, (0, 0), 0.8), 0, 1)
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
