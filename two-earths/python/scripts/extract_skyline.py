"""Measure the target still's skylines from its pixels (sky is blue; silhouettes are the sky boundary).

Writes assets/reference/skyline.json: for every column, the lower edge of the hanging range (upper) and
the top of the lower ridges (lower), plus a preview overlay.
"""
import json, os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "assets/reference/target_frame.png")
OUT = os.path.join(ROOT, "assets/reference")

def sky_mask(bgr):
    """Blue sky plus low-saturation bright cloud. Mountains are darker or green/brown."""
    b, g, r = [bgr[..., i].astype(np.int32) for i in range(3)]
    blue = (b - r > 28) & (b > 120)
    mn, mx = np.minimum(np.minimum(r, g), b), np.maximum(np.maximum(r, g), b)
    cloud = (mn > 168) & (mx - mn < 34) & (np.arange(bgr.shape[0])[:, None] > 300)
    return blue | cloud

def runs_first(mask_col, min_run, start=0):
    """First index >= start where mask stays True for min_run rows."""
    n = len(mask_col)
    ok = np.convolve(mask_col[start:].astype(int), np.ones(min_run, int), "valid") == min_run
    idx = np.nonzero(ok)[0]
    return start + int(idx[0]) if len(idx) else None

def chunks(curve, w, size=168, step=140):
    pts = [(x, int(curve[x])) for x in range(0, w, 6)]
    out = []
    for a in range(0, w, step):
        seg = [p for p in pts if a <= p[0] <= a + size]
        if len(seg) >= 3:
            out.append(seg)
    return out

def write_specs(upper, lower, w):
    """Ridge specs in the reconstruction's format. Lower ridges: depth from screen height (lower on screen is
    nearer). Upper (hanging) ridges: a fixed 20 km and the same chunking."""
    def depth_lower(py):
        # fitted to the hand-measured ridges: ~5.5 km at screen row 434, ~2.2 km at row 600
        return float(np.exp(4.08 - 0.00548 * py))
    specs = {"lower": [], "upper": []}
    for i, seg in enumerate(chunks(lower, w)):
        py = np.mean([p[1] for p in seg])
        d = float(np.clip(depth_lower(py), 0.9, 12.0))
        specs["lower"].append({"name": f"skyline_{i}", "depth": d, "front": 0.8 * d / 5.5 + 0.3,
                               "back": 0.8 * d / 5.5 + 0.3, "pts": seg})
    for i, seg in enumerate(chunks(upper, w)):
        specs["upper"].append({"name": f"hang_{i}", "depth": 20.0, "front": 4.0, "back": 3.0, "pts": seg})
    json.dump(specs, open(os.path.join(OUT, "skyline_specs.json"), "w"))
    print("specs", len(specs["lower"]), len(specs["upper"]))

def main():
    bgr = cv2.imread(REF)
    h, w = bgr.shape[:2]
    sky = sky_mask(bgr)
    sky = cv2.medianBlur(sky.astype(np.uint8) * 255, 5) > 0
    upper, lower = [], []
    for x in range(w):
        col = sky[:, x]
        top_sky = runs_first(col, 10)             # first sustained sky = gap under the hanging range
        if top_sky is None:
            upper.append(0); lower.append(h - 1); continue
        # the hanging range ends where sustained sky begins
        upper.append(max(top_sky - 1, 0))
        # lower ridges start where sustained non-sky begins after the gap
        non = ~col
        nxt = runs_first(non, 10, start=top_sky)
        lower.append(nxt if nxt is not None else h - 1)
    upper, lower = np.array(upper), np.array(lower)
    xs = np.arange(0, w, 8)
    data = {"width": w, "height": h, "upper_edge": [[int(x), int(upper[x])] for x in xs],
            "lower_ridge": [[int(x), int(lower[x])] for x in xs]}
    json.dump(data, open(os.path.join(OUT, "skyline.json"), "w"))
    write_specs(upper, lower, w)
    vis = bgr.copy()
    for x in range(w):
        vis[min(upper[x], h - 1), x] = (0, 0, 255)
        vis[min(lower[x], h - 1), x] = (0, 255, 0)
    cv2.imwrite(os.path.join(OUT, "skyline_overlay.png"), vis)
    print("columns", w, "upper range", upper.min(), upper.max(), "lower range", lower.min(), lower.max())

if __name__ == "__main__":
    main()
