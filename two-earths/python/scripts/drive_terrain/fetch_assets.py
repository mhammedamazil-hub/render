"""Download the open data the scene is built from into blender/assets/.

- Elevation: AWS Terrain Tiles (terrarium PNG), real Alpine relief.
- Textures: Poly Haven (CC0).
Usage: python blender/fetch_assets.py   (needs pillow + numpy)
"""
import io
import json
import math
import os
import urllib.request

import numpy as np
from PIL import Image

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
UA = {"User-Agent": "two-earths-remake/1.0"}
ZOOM = 12
REGIONS = {"allgau": (47.36, 10.33), "bernese": (46.54, 7.97)}
TEXTURES = {"rock": "rock_face_03", "grass": "aerial_grass_rock", "scree": "aerial_rocks_02"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
        return r.read()


def dem(name, lat, lon, span=4):
    n = 2 ** ZOOM
    cx = int((lon + 180) / 360 * n)
    cy = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    out = np.zeros((256 * span, 256 * span), np.float32)
    for j in range(span):
        for i in range(span):
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{ZOOM}/{cx - span // 2 + i}/{cy - span // 2 + j}.png"
            a = np.asarray(Image.open(io.BytesIO(get(url))).convert("RGB"), np.float32)
            out[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    np.save(os.path.join(ASSETS, f"dem_{name}.npy"), out)
    print(name, out.shape, float(out.min()), float(out.max()))


def texture(key, slug):
    files = json.loads(get(f"https://api.polyhaven.com/files/{slug}"))
    url = files["Diffuse"]["2k"]["jpg"]["url"]
    with open(os.path.join(ASSETS, f"tex_{key}.jpg"), "wb") as f:
        f.write(get(url))
    print(key, url)


if __name__ == "__main__":
    os.makedirs(ASSETS, exist_ok=True)
    for name, (lat, lon) in REGIONS.items():
        dem(name, lat, lon)
    for key, slug in TEXTURES.items():
        texture(key, slug)
