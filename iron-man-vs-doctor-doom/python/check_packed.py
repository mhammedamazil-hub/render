"""Check a saved .blend is self-contained: every image packed, no absolute paths.

    blender -b file.blend --python-exit-code 1 -P python/check_packed.py
"""
import sys

import bpy

images = list(bpy.data.images)
unpacked = [i.name for i in images if i.source == "FILE" and not i.packed_file]
absolute = [i.name for i in images if i.filepath.startswith("/")]
print(f"[check] images={len(images)} objects={len(bpy.data.objects)} "
      f"unpacked={len(unpacked)} absolute_paths={len(absolute)}")
if unpacked or absolute:
    print("[check] FAIL:", (unpacked + absolute)[:10])
    sys.exit(1)
print("[check] OK: self-contained")
