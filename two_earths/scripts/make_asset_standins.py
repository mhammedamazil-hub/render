"""Procedural stand-ins for the Poly Haven CC0 assets that fetch.py downloads
(sandbox proxy blocks api.polyhaven.com, and the assets were not in work.zip).

Generates, with the exact filenames the build scripts expect:
  assets/polyhaven/sky.hdr                     (gradient sky, Radiance HDR)
  assets/polyhaven/tex/{rock,cliff,grass,meadow,forest,snow,scree}_diff.jpg
  (+ flat _nor/_rough jpgs to mirror fetch.py's layout)
Diffuse maps are tileable sine-octave noise in the palette of the real scan;
planetary_materials.scan() only uses them as a mean-normalised detail
multiplier.  Drop the real Poly Haven files over these at any time - the
build scripts are unchanged.

Run with system Python:  python scripts/make_asset_standins.py
"""
import math, os
import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PH = os.path.join(ROOT, "assets/polyhaven")
SIZE = 1024


def tile_noise(rng, octaves):
    """Tileable fractal field in [0,1] from summed integer-frequency sines."""
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    x /= SIZE
    y /= SIZE
    out = np.zeros((SIZE, SIZE), np.float32)
    amp_sum = 0.0
    for freq, amp in octaves:
        for _ in range(3):
            fx, fy = rng.integers(max(1, freq // 2), freq + 1, 2)
            ph = rng.uniform(0, 2 * np.pi)
            out += amp * (0.5 + 0.5 * np.sin(2 * np.pi * (fx * x + fy * y) + ph))
            amp_sum += amp
    return out / amp_sum


def mix_pal(field, dark, light):
    d = np.array(dark, np.float32)
    l = np.array(light, np.float32)
    return d[None, None, :] * (1 - field[..., None]) + l[None, None, :] * field[..., None]


def make_tex(name, dark, light, seed, strata=0.0, speckle=None):
    rng = np.random.default_rng(seed)
    f = tile_noise(rng, [(4, 0.45), (12, 0.3), (36, 0.16), (96, 0.09)])
    f2 = tile_noise(rng, [(24, 0.5), (72, 0.3), (180, 0.2)])
    field = np.clip(0.72 * f + 0.28 * f2, 0, 1)
    if strata:  # cliff banding
        yy = (np.arange(SIZE, dtype=np.float32) / SIZE)[:, None]
        field = np.clip(field + strata * np.sin(2 * np.pi * (9 * yy + 0.35 * f)), 0, 1)
    img = mix_pal(field, dark, light)
    if speckle:  # (colour, threshold on fine noise, strength)
        col, thr, w = speckle
        m = np.clip((f2 - thr) / 0.08, 0, 1)[..., None] * w
        img = img * (1 - m) + np.array(col, np.float32)[None, None, :] * m
    img += (rng.random(img.shape).astype(np.float32) - 0.5) * 7.0     # grain
    texdir = os.path.join(PH, "tex")
    os.makedirs(texdir, exist_ok=True)
    cv2.imwrite(os.path.join(texdir, f"{name}_diff.jpg"),
                np.clip(img, 0, 255).astype(np.uint8)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
    nor = np.full((256, 256, 3), (128, 128, 255), np.uint8)
    rough = np.full((256, 256, 3), 215, np.uint8)
    cv2.imwrite(os.path.join(texdir, f"{name}_nor.jpg"), nor, [cv2.IMWRITE_JPEG_QUALITY, 92])
    cv2.imwrite(os.path.join(texdir, f"{name}_rough.jpg"), rough, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print("tex", name)


def write_hdr(path, w=1024, h=512):
    """Minimal Radiance HDR (new RLE) gradient sky with a soft sun glow."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = 1.0 - (yy + 0.5) / h                       # 1 top .. 0 bottom
    elev = (v - 0.5) * 2                            # -1 .. 1
    zen = np.array([0.30, 0.44, 0.68], np.float32) * 1.5
    hor = np.array([0.82, 0.88, 0.94], np.float32) * 1.35
    gnd = np.array([0.16, 0.13, 0.10], np.float32)
    t = np.clip((elev + 0.04) / 0.30, 0, 1)[..., None]
    img = hor[None, None, :] * (1 - t) + zen[None, None, :] * t
    img = np.where((elev < -0.04)[..., None], gnd[None, None, :], img)
    dx = (xx / w - 0.72) * 2                        # sun glow upper-right of centre
    dy = (v - 0.78) * 2
    glow = np.exp(-(dx * dx + dy * dy) * 6.0)[..., None] * np.array([1.4, 1.25, 1.0], np.float32)
    img = img + glow * t
    # to RGBE
    mx = img.max(-1)
    mant, expo = np.frexp(np.maximum(mx, 1e-32))
    scale = mant * 256.0 / np.maximum(mx, 1e-32)
    rgbe = np.zeros((h, w, 4), np.uint8)
    rgbe[..., 0] = np.clip(img[..., 0] * scale, 0, 255)
    rgbe[..., 1] = np.clip(img[..., 1] * scale, 0, 255)
    rgbe[..., 2] = np.clip(img[..., 2] * scale, 0, 255)
    rgbe[..., 3] = np.clip(expo + 128, 0, 255)

    def rle_channel(data):
        out = bytearray()
        i = 0
        while i < len(data):
            run = 1
            while i + run < len(data) and data[i + run] == data[i] and run < 127:
                run += 1
            if run >= 4:
                out += bytes([128 + run, data[i]])
                i += run
            else:
                start = i
                i += 1
                while i < len(data) and i - start < 127:
                    if i + 3 < len(data) and data[i] == data[i + 1] == data[i + 2] == data[i + 3]:
                        break
                    i += 1
                out += bytes([i - start]) + bytes(data[start:i])
        return bytes(out)

    with open(path, "wb") as fh:
        fh.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        fh.write(f"-Y {h} +X {w}\n".encode())
        for row in rgbe:
            fh.write(bytes([2, 2, w >> 8, w & 255]))
            for ch in range(4):
                fh.write(rle_channel(row[:, ch]))
    print("hdr", path, os.path.getsize(path))


def main():
    os.makedirs(os.path.join(PH, "tex"), exist_ok=True)
    make_tex("rock", (92, 84, 74), (172, 158, 140), 11)
    make_tex("cliff", (102, 100, 97), (184, 176, 164), 12, strata=0.10)
    make_tex("grass", (58, 90, 42), (132, 162, 86), 13)
    make_tex("meadow", (92, 116, 56), (176, 178, 100), 14, speckle=((214, 196, 120), 0.72, 0.5))
    make_tex("forest", (46, 68, 40), (108, 126, 76), 15, speckle=((92, 74, 48), 0.68, 0.55))
    make_tex("snow", (206, 220, 238), (250, 252, 255), 16)
    make_tex("scree", (112, 108, 100), (196, 186, 170), 17, speckle=((74, 72, 66), 0.70, 0.6))
    write_hdr(os.path.join(PH, "sky.hdr"))


if __name__ == "__main__":
    main()
