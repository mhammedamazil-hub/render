"""Build earth_incursion_sheepit.zip (everything needed to render, plus sources)."""
import os, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = ["two_earths_cinematic.blend", "main.py", "render_tests.py", "README.md", "camera_track.csv",
        "scripts", "assets/original_footage.mp4", "assets/generated_assets"]
out = os.path.join(ROOT, "earth_incursion_sheepit.zip")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
    for item in KEEP:
        p = os.path.join(ROOT, item)
        files = [p] if os.path.isfile(p) else [os.path.join(d, f) for d, _, fs in os.walk(p) if "__pycache__" not in d for f in fs]
        for f in sorted(files):
            z.write(f, os.path.relpath(f, ROOT))
print(out, round(os.path.getsize(out) / 1e6), "MB")
