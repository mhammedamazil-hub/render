"""Ray-marched cumulus / overcast sprites (RGBA PNG) with real self-shadowing. Run once with system Python:
    python scripts/make_clouds.py
"""
import os
import numpy as np
import cv2

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets/generated_assets/clouds")
NX, NY, NZ = 512, 224, 96

def noise3(shape, cells, rng):
    """Smooth periodic value noise sampled on a grid."""
    g = rng.random([c for c in cells]).astype(np.float32)
    out = g
    for ax, n in enumerate(shape):
        c = cells[ax]
        x = np.arange(n) * c / n
        i = np.floor(x).astype(int)
        f = (x - i).astype(np.float32)
        f = f * f * (3 - 2 * f)
        sh = [1, 1, 1]
        sh[ax] = n
        f = f.reshape(sh)
        out = np.take(out, i % c, ax) * (1 - f) + np.take(out, (i + 1) % c, ax) * f
    return out

def cloud(seed, flat=False):
    rng = np.random.default_rng(seed)
    shape = (NY, NX, NZ)
    y, x, z = np.meshgrid(np.linspace(1, 0, NY, dtype=np.float32), np.linspace(-1, 1, NX, dtype=np.float32),
                          np.linspace(-1, 1, NZ, dtype=np.float32), indexing="ij")
    body = np.full(shape, -1.0, np.float32)
    n_blobs = 26
    for i in range(n_blobs):
        cx = rng.uniform(-0.68, 0.68)
        r = rng.uniform(0.13, 0.34) * (1 - 0.55 * abs(cx))
        cy = 0.24 + rng.uniform(0, 0.38) * (1 - abs(cx)) * (0.3 if flat else 1)
        d = np.sqrt(((x - cx) / (r * 1.25)) ** 2 + ((y - cy) / (r * 1.35)) ** 2 + ((z - rng.uniform(-0.3, 0.3)) / (r * 2.2)) ** 2)
        body = np.maximum(body, 1 - d)
    fb = sum(a * noise3(shape, (c, int(c * 2.3), c), rng) for c, a in ((6, 0.5), (12, 0.27), (24, 0.15), (48, 0.08)))
    dens = np.clip(np.maximum(body, -0.6) * 2.6 + (fb - 0.5) * 3.0, 0, 1)
    dens *= np.clip((y - 0.14) / 0.09, 0, 1)                      # flat condensation base
    dens *= np.clip((1 - np.abs(x)) / 0.15, 0, 1) * np.clip((1 - y) / 0.1, 0, 1)
    # light from upper left, slightly toward the viewer: accumulate optical depth along it
    tau = np.zeros(shape, np.float32)
    step = dens
    for k in range(1, 14):
        dy, dx, dz = 3 * k, -2 * k, -2 * k          # rows up = -, but array row 0 is the top
        s = np.roll(step, (dy, -dx, -dz), (0, 1, 2))
        s[:dy] = 0
        tau += s
    light = np.exp(-tau * 0.34) * 0.78 + 0.22 * np.exp(-tau * 0.07)
    height = np.clip((y - 0.15) / 0.6, 0, 1)
    amb = np.array([0.50, 0.57, 0.68], np.float32) + height[..., None] * np.array([0.20, 0.18, 0.15], np.float32)
    col = amb * 0.74 + light[..., None] * np.array([0.52, 0.50, 0.46], np.float32)
    # front-to-back compositing along z
    T = np.ones((NY, NX), np.float32)
    acc = np.zeros((NY, NX, 3), np.float32)
    for k in range(NZ):
        a = 1 - np.exp(-dens[:, :, k] * 0.16)
        acc += (T * a)[..., None] * col[:, :, k]
        T *= 1 - a
    alpha = 1 - T
    rgb = np.clip(acc / np.maximum(alpha, 1e-4)[..., None], 0, 1)
    rgba = np.dstack([rgb[..., ::-1], cv2.GaussianBlur(alpha, (0, 0), 0.8)])
    return (rgba * 255).astype(np.uint8)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for i in range(6):
        cv2.imwrite(os.path.join(OUT, f"cloud_{i}.png"), cloud(100 + i * 7, flat=i >= 4))
    sheet = np.full((224 * 2, 512 * 3, 3), (180, 150, 120), np.float32)
    for i in range(6):
        c = cv2.imread(os.path.join(OUT, f"cloud_{i}.png"), -1).astype(np.float32)
        a = c[..., 3:] / 255
        r, k = i // 3, i % 3
        sheet[r * 224:(r + 1) * 224, k * 512:(k + 1) * 512] = c[..., :3] * a + sheet[r * 224:(r + 1) * 224, k * 512:(k + 1) * 512] * (1 - a)
    cv2.imwrite(os.path.join(OUT, "..", "cloud_sheet.jpg"), sheet)
