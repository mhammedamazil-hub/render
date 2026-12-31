#!/usr/bin/env python3
"""Download the Earth texture set into python/assets/textures/.

Run with system Python or Blender's Python:
    python3 scripts/download_textures.py
    python3 scripts/download_textures.py --force

Source: Solar System Scope (https://www.solarsystemscope.com/textures/),
CC BY 4.0, derived from NASA Blue Marble data. Keep the attribution in your
video credits. For hero close-ups you can swap in NASA Blue Marble Next
Generation 21600x10800 maps from https://visibleearth.nasa.gov (public domain):
save them under the same file names listed in config.TEXTURE_SOURCES.
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts import config  # noqa: E402


def fetch(url: str, dest: str) -> bool:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (two-earths-pipeline)"})
    tmp = dest + ".part"
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r    {done / 1e6:6.1f} / {total / 1e6:.1f} MB", end="", flush=True)
        print()
        os.replace(tmp, dest)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"\n    FAILED: {exc}")
        if os.path.exists(tmp):
            os.remove(tmp)
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download existing files")
    args = ap.parse_args()

    config.TEXTURES.mkdir(parents=True, exist_ok=True)
    missing = 0
    for key, (fname, url) in config.TEXTURE_SOURCES.items():
        dest = str(config.TEXTURES / fname)
        if os.path.isfile(dest) and not args.force:
            print(f"[ok]   {key:7s} {fname}")
            continue
        print(f"[get]  {key:7s} {url}")
        if not fetch(url, dest):
            missing += 1
    if missing:
        print(f"\n{missing} file(s) could not be downloaded. Download them manually from")
        print("https://www.solarsystemscope.com/textures/ and save them with the names above.")
        print("The build still runs without them (procedural fallback), but it will NOT look photoreal.")
    else:
        print("\nAll textures present. Attribution: Solar System Scope (CC BY 4.0) / NASA Blue Marble.")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
