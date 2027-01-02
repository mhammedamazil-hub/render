"""Vectorised, seeded noise + adaptive polar planet grid (deterministic on every machine)."""
import numpy as np
from config import R

def _hash(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF).astype(np.float32) / 65535.0

def vnoise(x, y, seed=0):
    xi, yi = np.floor(x), np.floor(y)
    fx, fy = (x - xi).astype(np.float32), (y - yi).astype(np.float32)
    xi, yi = xi.astype(np.int64), yi.astype(np.int64)
    fx = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    fy = fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    a, b = _hash(xi, yi, seed), _hash(xi + 1, yi, seed)
    c, d = _hash(xi, yi + 1, seed), _hash(xi + 1, yi + 1, seed)
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy

def fbm(x, y, octaves=5, seed=0, gain=0.5):
    out, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        ang = 0.6 * o
        ca, sa = np.cos(ang), np.sin(ang)
        k = 2.03 ** o
        out = out + amp * vnoise((ca * x - sa * y) * k, (sa * x + ca * y) * k, seed + o * 17)
        tot += amp
        amp *= gain
    return out / tot

def ridged(x, y, octaves=5, seed=0):
    """Erosion-like ridged multifractal: sharp crests, V-shaped gullies."""
    out, amp, tot, prev = 0.0, 1.0, 0.0, 1.0
    for o in range(octaves):
        k = 2.11 ** o
        n = 1.0 - np.abs(vnoise(x * k + o * 7.3, y * k - o * 3.1, seed + o * 31) * 2 - 1)
        n = n * n
        out = out + amp * n * prev
        prev = np.clip(n * 1.6, 0, 1)
        tot += amp
        amp *= 0.52
    return out / tot

def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def radii(band, fine):
    r, out = 0.05, []
    while r < np.pi * R - 45:
        out.append(r)
        step = r * (fine if band[0] < r < band[1] else 0.035 if r < band[0] else 0.014 if r < 60 else 0.035)
        r += min(step, 150.0)
    return np.array(out)

def angles(front, back, half=np.radians(40)):
    """Azimuth from +Y; dense inside the camera's field of view."""
    f = np.linspace(-half, half, front, endpoint=False)
    b = np.linspace(half, 2 * np.pi - half, back, endpoint=False)
    return np.concatenate([f, b])

def polar_xy(front, back, band=(1.4, 12.0), fine=0.006):
    r, a = radii(band, fine), angles(front, back)
    rr, aa = np.meshgrid(r, a, indexing="ij")
    return rr, aa, rr * np.sin(aa), rr * np.cos(aa)

def to_sphere(x, y, h, cx=0.0, cy=0.0):
    """Tangent-plane arc coordinates + altitude -> position on a sphere touching the origin."""
    s = np.hypot(x, y)
    th = s / R
    inv = np.where(s > 1e-9, 1.0 / np.maximum(s, 1e-9), 0.0)
    rad = R + h
    st = np.sin(th)
    X = rad * st * x * inv
    Y = rad * st * y * inv
    # expanded form avoids cancellation near the contact point
    Z = h * np.cos(th) - 2 * R * np.sin(th / 2) ** 2
    return np.stack([X, Y, Z], axis=-1)
