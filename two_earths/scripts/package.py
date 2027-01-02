"""Build earth_incursion_sheepit.zip (everything needed to render on SheepIt).

Layout inside the zip mirrors the project root, so the blend's relative paths
(//assets/...) resolve after extraction:
  two_earths_cinematic.blend          (at zip root, per SheepIt upload)
  main.py, render_tests.py, README.md, camera_track.csv, scripts/
  assets/polyhaven/                   (sky.hdr, tex/, models/)
  assets/original_footage.mp4
  assets/generated_assets/human_card/ clouds/ *.json
The matte/ intermediates are not needed to render and are excluded.
"""
import os, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = ["two_earths_cinematic.blend", "main.py", "render_tests.py", "README.md", "camera_track.csv",
        "scripts", "assets/polyhaven", "assets/original_footage.mp4",
        "assets/generated_assets/human_card", "assets/generated_assets/clouds",
        "assets/generated_assets/human_card.json", "assets/generated_assets/tracking_report.json"]
out = os.path.join(ROOT, "earth_incursion_sheepit.zip")
if os.path.exists(out):
    os.remove(out)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
    for item in KEEP:
        p = os.path.join(ROOT, item)
        files = [p] if os.path.isfile(p) else [os.path.join(d, f) for d, _, fs in os.walk(p) if "__pycache__" not in d for f in fs]
        for f in sorted(files):
            z.write(f, os.path.relpath(f, ROOT))
print(out, round(os.path.getsize(out) / 1e6), "MB")
